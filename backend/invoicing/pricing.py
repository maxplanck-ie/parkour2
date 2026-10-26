"""Price lookups for invoicing, either current or as of a past date."""

from bisect import bisect_right
from collections import defaultdict

from django.apps import apps

from .models import FixedCosts, LibraryPreparationCosts, SequencingCosts

QC_PROTOCOL_NAME = "Quality Control"


class _Table:
    """Prices of one cost model, keyed by a tuple of foreign keys."""

    def __init__(self, model, key_fields, historical):
        self.historical = historical
        self.gap = False
        rows = model.objects.filter(archived=False).values(*key_fields, "price")
        self.current = {tuple(r[f] for f in key_fields): r["price"] for r in rows}
        if not historical:
            return

        # key -> ([history_date, ...], [price or None, ...]) in time order
        self.history = defaultdict(lambda: ([], []))
        rows = model.history.order_by("history_date", "history_id").values(
            *key_fields, "price", "archived", "history_type", "history_date"
        )
        for r in rows:
            dates, prices = self.history[tuple(r[f] for f in key_fields)]
            dates.append(r["history_date"])
            gone = r["history_type"] == "-" or r["archived"]
            prices.append(None if gone else r["price"])

    def get(self, key, when):
        if not self.historical:
            return self.current.get(key, 0)
        if key in self.history:
            dates, prices = self.history[key]
            idx = bisect_right(dates, when)
            if idx:
                # None: archived or deleted on that date, priced 0 as today.
                return prices[idx - 1] or 0
        # No record in force on that date. It only matters if the price
        # exists today: then it was set before the history began.
        if key in self.current:
            self.gap = True
        return 0


class PriceBook:
    """Look up prices by key and date.

    ``historical=False``: current, non-archived prices; the date is ignored.
    ``historical=True``: the price in force on the given date, from the
    simple_history records. If a price that exists today has no record in
    force on that date, ``gap`` is set and it is priced as 0, so the caller
    can fall back to current prices.
    """

    def __init__(self, historical):
        self.historical = historical
        self._fixed = _Table(FixedCosts, ("sequencer_id",), historical)
        self._prep = _Table(
            LibraryPreparationCosts, ("library_protocol_id",), historical
        )
        self._seq = _Table(
            SequencingCosts, ("sequencer_id", "read_length_id"), historical
        )
        protocol = apps.get_model("library_sample_shared", "LibraryProtocol")
        self._qc_id = (
            protocol.objects.filter(name=QC_PROTOCOL_NAME)
            .values_list("pk", flat=True)
            .first()
        )

    @property
    def gap(self):
        return self._fixed.gap or self._prep.gap or self._seq.gap

    def fixed(self, sequencer_id, when):
        return self._fixed.get((sequencer_id,), when)

    def sequencing(self, sequencer_id, read_length_id, when):
        return self._seq.get((sequencer_id, read_length_id), when)

    def preparation(self, protocol_id, when):
        return self._prep.get((protocol_id,), when)

    def qc_preparation(self, when):
        """Price of the "Quality Control" protocol; None if it has none today."""
        if self._qc_id is None or (self._qc_id,) not in self._prep.current:
            return None
        return self.preparation(self._qc_id, when)
