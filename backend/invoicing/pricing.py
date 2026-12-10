"""Price lookups for invoicing: the price in force on a given date.

Prices come from the simple_history records of the cost models. Every price
change (including the first one) is a history row, so the price in force on a
date is the latest row at or before it. A date before the first row gets the
first row's price: nothing earlier is known, and that is what invoicing used
before history existed. Archived rows are priced 0, as before.

Prices change per month: a row counts from the first day of the month it was
written in (Europe/Berlin, the month invoicing uses), so a price changed on the
15th is the price of that whole month, and of every flowcell in it. The row
keeps its real time in the history; only the lookup rounds it down. When there
are several rows in one month, the last one is the price of the month.
"""

from bisect import bisect_right
from collections import defaultdict

from django.utils import timezone

from .models import FixedCosts, LibraryPreparationCosts, SequencingCosts


def month_start(moment):
    """First instant of the (local) month `moment` falls in, as an aware datetime."""
    local = timezone.localtime(moment) if timezone.is_aware(moment) else moment
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


class _Table:
    """Prices of one cost model, keyed by a tuple of foreign key ids."""

    def __init__(self, model, key_fields):
        # key -> ([history_date, ...], [price, ...]) in time order
        self.history = defaultdict(lambda: ([], []))
        rows = model.history.order_by("history_date", "history_id").values(
            *key_fields, "price", "archived", "history_type", "history_date"
        )
        for row in rows:
            dates, prices = self.history[tuple(row[f] for f in key_fields)]
            dates.append(month_start(row["history_date"]))
            gone = row["history_type"] == "-" or row["archived"]
            prices.append(0 if gone else row["price"])

        # Rows that have no history at all (fixtures, queryset.update())
        # are priced as they are today, archived or not: nothing in the
        # history ever marked them archived.
        self.current = {}
        rows = model.objects.all().values(*key_fields, "price", "archived")
        for row in rows:
            key = tuple(row[f] for f in key_fields)
            if key not in self.history:
                self.current[key] = 0 if row["archived"] else row["price"]

    def get(self, key, when):
        if when is not None and when.tzinfo is None:
            from datetime import timezone as _tz

            when = when.replace(tzinfo=_tz.utc)
        if key not in self.history:
            return self.current.get(key, 0)
        dates, prices = self.history[key]
        idx = bisect_right(dates, when)
        if idx == 0:
            # Query date is before first history record: return first price.
            return prices[0]
        return prices[idx - 1]


class PriceBook:
    """Prices of all cost models, looked up by key and date."""

    def __init__(self):
        self._fixed = _Table(FixedCosts, ("sequencer_id",))
        self._prep = _Table(LibraryPreparationCosts, ("library_protocol_id",))
        self._seq = _Table(SequencingCosts, ("sequencer_id", "read_length_id"))

    def fixed(self, sequencer_id, when):
        return self._fixed.get((sequencer_id,), when)

    def sequencing(self, sequencer_id, read_length_id, when):
        return self._seq.get((sequencer_id, read_length_id), when)

    def preparation(self, protocol_id, when):
        return self._prep.get((protocol_id,), when)

    def preparation_by_name(self, name, when):
        """Price of the protocol called ``name``; None if it has no price."""
        protocol_id = (
            LibraryPreparationCosts.objects.filter(library_protocol__name=name)
            .values_list("library_protocol_id", flat=True)
            .first()
        )
        if protocol_id is None:
            return None
        return self.preparation(protocol_id, when)


def _aware(value):
    """Naive datetimes are local (Berlin) wall-clock time, like the month the view builds."""
    return timezone.make_aware(value) if timezone.is_naive(value) else value


def _table_periods(model, key_fields, start, end):
    """Price periods of one cost model inside [start, end].

    Returns {key: [(valid_from, valid_to, price), ...]}. Periods that are
    archived or deleted (priced 0) are left out, so costs archived later
    still list the prices they had in the months before.
    """
    start, end = _aware(start), _aware(end)
    rows = {}
    qs = model.history.order_by("history_date", "history_id").values(
        *key_fields, "price", "archived", "history_type", "history_date"
    )
    for row in qs:
        key = tuple(row[f] for f in key_fields)
        gone = row["history_type"] == "-" or row["archived"]
        rows.setdefault(key, []).append(
            (month_start(row["history_date"]), row["price"], gone)
        )

    periods = {}
    for key, items in rows.items():
        # several rows in one month: the last one is the price of the month
        items = list({item[0]: item for item in items}.values())
        # Index in force at start; before the first row, the first row's
        # price applies (same rule as PriceBook.get).
        first = max(bisect_right([i[0] for i in items], start) - 1, 0)
        out = []
        for idx in range(first, len(items)):
            date, price, gone = items[idx]
            if idx > first and date > end:
                break
            valid_from = start if idx == first else date
            nxt = items[idx + 1][0] if idx + 1 < len(items) else None
            valid_to = nxt if nxt is not None and nxt <= end else end
            if not gone:
                out.append((valid_from, valid_to, price))
        if out:
            periods[key] = out

    # Rows without any history: priced as they are today.
    for row in model.objects.all().values(*key_fields, "price", "archived"):
        key = tuple(row[f] for f in key_fields)
        if key not in rows and not row["archived"]:
            periods[key] = [(start, end, row["price"])]
    return periods


def price_periods(start, end):
    """All price periods in [start, end], per cost section (see views)."""
    from flowcell.models import Sequencer
    from library_sample_shared.models import LibraryProtocol, ReadLength

    def names(model):
        return dict(model.objects.values_list("pk", "name"))

    sequencers = names(Sequencer)
    read_lengths = names(ReadLength)
    protocols = names(LibraryProtocol)
    gone = "(deleted)"

    result = {"fixed_costs": [], "preparation_costs": [], "sequencing_costs": []}
    for (seq_id,), items in _table_periods(
        FixedCosts, ("sequencer_id",), start, end
    ).items():
        name = sequencers.get(seq_id, gone)
        result["fixed_costs"] += [(name, *i) for i in items]
    for (proto_id,), items in _table_periods(
        LibraryPreparationCosts, ("library_protocol_id",), start, end
    ).items():
        name = protocols.get(proto_id, gone)
        result["preparation_costs"] += [(name, *i) for i in items]
    for (seq_id, rl_id), items in _table_periods(
        SequencingCosts, ("sequencer_id", "read_length_id"), start, end
    ).items():
        name = f"{sequencers.get(seq_id, gone)} {read_lengths.get(rl_id, gone)}"
        result["sequencing_costs"] += [(name, *i) for i in items]
    for rows in result.values():
        rows.sort(key=lambda r: (r[0], r[1]))
    return result
