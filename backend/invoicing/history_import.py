"""Import old price lists as dated history rows of the cost tables.

The facility keeps one price list (xlsx, sheets "Fixed Costs", "Preparation Costs" and
"Sequencing Costs", columns name and price) per period. Prices change per month (PriceBook counts a
history row from the first day of its month), so every row here is dated the first day of a month,
and PriceBook prices a flowcell with the list of its month.

Rows are written only where something happens:
- the first list an item appears in: a "+" row with its price;
- a later list with another price: a "~" row with the new price;
- the first list an archived item is missing from: a "~" row with archived=True;
- after the last list (`last_month`): one row, from the next month on, with the price and
  archived flag the cost table holds now, when they differ from the last list.
Every row says "Imported: <list>" in its change reason. A new run first deletes the rows of
earlier imports, so a corrected list converges, and the baseline rows of
common.history_baseline (the state as of the deploy day) stay untouched as the newest rows.

`plan_import` is pure (dicts in, rows out) and is what the tests exercise.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

KINDS = ("fixed", "prep", "seq")
SHEETS = {
    "Fixed Costs": "fixed",
    "Preparation Costs": "prep",
    "Sequencing Costs": "seq",
}
REASON = "Imported: "
MONTHS = {
    m: i + 1
    for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())
}


@dataclass(frozen=True)
class PriceList:
    label: str
    valid_from: date
    prices: dict  # kind -> {name: Decimal}


@dataclass(frozen=True)
class DbCost:
    kind: str
    pk: int
    name: str
    price: Decimal
    archived: bool


@dataclass(frozen=True)
class Row:
    kind: str
    pk: int
    name: str
    when: datetime
    price: Decimal
    archived: bool
    history_type: str
    reason: str


@dataclass
class Plan:
    rows: list = field(default_factory=list)
    unmatched: dict = field(default_factory=dict)  # kind -> [(name, label), ...]
    db_only: dict = field(default_factory=dict)  # kind -> count of costs in no list
    notes: list = field(default_factory=list)
    checks: list = field(
        default_factory=list
    )  # (kind, pk, name, when, price): PriceBook must agree


def normalize(name):
    """Case, "w/" vs "with" and punctuation do not make two names different."""
    text = re.sub(r"\bw/", "with ", str(name).casefold())
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def month_floor(day):
    return day.replace(day=1)


def next_month(day):
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1)


def list_month(path_name):
    """First day of the month in a file name such as Invoicing_Report_Jan_2025_Jan_2025.xls."""
    match = re.search(r"([A-Za-z]{3})[A-Za-z]*_(\d{4})", path_name)
    if not match or match.group(1).lower() not in MONTHS:
        raise ValueError(f"no month and year in {path_name!r}; pass --valid-from")
    return date(int(match.group(2)), MONTHS[match.group(1).lower()], 1)


def read_price_list(path):
    """{kind: {name: Decimal}} of one workbook (.xlsx; .xls too when xlrd is installed)."""
    path = str(path)
    if path.lower().endswith(".xls"):
        import xlrd  # optional: not a dependency; convert to .xlsx when it is missing

        sheets = {
            s.name: [[c.value for c in s.row(r)] for r in range(s.nrows)]
            for s in xlrd.open_workbook(path).sheets()
        }
    else:
        from openpyxl import load_workbook

        book = load_workbook(path, read_only=True, data_only=True)
        sheets = {
            ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in book
        }
        book.close()
    prices = {kind: {} for kind in KINDS}
    for title, rows in sheets.items():
        if title not in SHEETS:
            continue
        for row in rows[1:]:  # row 0 is the header
            name = str(row[0]).strip() if row and row[0] is not None else ""
            number = next(
                (
                    v
                    for v in row[1:]
                    if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool)
                ),
                None,
            )
            if name and number is not None:
                prices[SHEETS[title]][name] = Decimal(str(number)).quantize(
                    Decimal("0.01")
                )
    if not any(prices.values()):
        raise ValueError(f"{path}: none of the sheets {', '.join(SHEETS)} has prices")
    return prices


def _utc(day):
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def _match(names, db_by_name, aliases):
    """{list name: DbCost} and the names that match nothing."""
    by_norm = {normalize(n): c for n, c in db_by_name.items()}
    found, missing = {}, []
    for name in names:
        cost = (
            db_by_name.get(name)
            or db_by_name.get(aliases.get(name, ""))
            or by_norm.get(normalize(aliases.get(name, name)))
        )
        if cost is None:
            missing.append(name)
        else:
            found[name] = cost
    return found, missing


def plan_import(lists, db, aliases=None, last_month=None):
    """Rows to write. lists: [PriceList]; db: {kind: {name: DbCost}}; aliases: {list name: db name}."""
    aliases = aliases or {}
    plan = Plan()
    lists = sorted(lists, key=lambda lst: lst.valid_from)
    after = next_month(last_month) if last_month else None
    for kind in KINDS:
        db_by_name = db.get(kind, {})
        matched = {}  # DbCost -> {list index: price}
        for index, lst in enumerate(lists):
            found, missing = _match(lst.prices.get(kind, {}), db_by_name, aliases)
            plan.unmatched.setdefault(kind, []).extend((n, lst.label) for n in missing)
            for name, cost in found.items():
                matched.setdefault(cost, {})[index] = lst.prices[kind][name]
                noon = _utc(lst.valid_from) + timedelta(hours=12)
                plan.checks.append(
                    (kind, cost.pk, cost.name, noon, lst.prices[kind][name])
                )
        plan.db_only[kind] = len(db_by_name) - len(matched)
        for cost, series in sorted(matched.items(), key=lambda kv: kv[0].name):
            plan.rows += _item_rows(cost, series, lists, after, plan.notes)
    return plan


def _item_rows(cost, series, lists, after, notes):
    rows, previous, retired = [], None, False
    last = len(lists) - 1
    for index, lst in enumerate(lists):
        reason = f"{REASON}{lst.label}"
        if index in series:
            price = series[index]
            if previous is None:
                rows.append(
                    Row(
                        cost.kind,
                        cost.pk,
                        cost.name,
                        _utc(lst.valid_from),
                        price,
                        False,
                        "+",
                        reason,
                    )
                )
            elif retired or price != previous:
                rows.append(
                    Row(
                        cost.kind,
                        cost.pk,
                        cost.name,
                        _utc(lst.valid_from),
                        price,
                        False,
                        "~",
                        reason,
                    )
                )
            previous, retired = price, False
        elif previous is not None and not retired:
            if cost.archived:
                rows.append(
                    Row(
                        cost.kind,
                        cost.pk,
                        cost.name,
                        _utc(lst.valid_from),
                        previous,
                        True,
                        "~",
                        f"{REASON}missing from {lst.label}",
                    )
                )
                retired = True
            else:
                notes.append(
                    f"{cost.kind} {cost.name!r}: missing from {lst.label} but active now; no row written"
                )
    if previous is None:
        return rows
    if last in series:
        # the cost table is the newest truth: bring the history up to it after the last list
        differs = cost.price != previous or cost.archived
        if differs and after:
            rows.append(
                Row(
                    cost.kind,
                    cost.pk,
                    cost.name,
                    _utc(after),
                    cost.price,
                    cost.archived,
                    "~",
                    f"{REASON}state after {lists[last].label}",
                )
            )
        elif differs:
            notes.append(
                f"{cost.kind} {cost.name!r}: last list {previous}, cost table {cost.price}"
                f"{' (archived)' if cost.archived else ''}: pass --last-list-month to date the change"
            )
    return rows


# ---- database side -------------------------------------------------------------------------


def _models():
    from .models import FixedCosts, LibraryPreparationCosts, SequencingCosts

    return {
        "fixed": FixedCosts,
        "prep": LibraryPreparationCosts,
        "seq": SequencingCosts,
    }


def load_db_costs():
    """{kind: {name: DbCost}} of the cost tables. Names as the price lists write them."""
    models = _models()
    db = {kind: {} for kind in KINDS}
    for o in models["fixed"].objects.select_related("sequencer"):
        db["fixed"][o.sequencer.name if o.sequencer_id else f"(deleted {o.pk})"] = (
            DbCost(
                "fixed",
                o.pk,
                o.sequencer.name if o.sequencer_id else f"(deleted {o.pk})",
                o.price,
                o.archived,
            )
        )
    for o in models["prep"].objects.select_related("library_protocol"):
        name = o.library_protocol.name if o.library_protocol_id else f"(deleted {o.pk})"
        db["prep"][name] = DbCost("prep", o.pk, name, o.price, o.archived)
    for o in models["seq"].objects.select_related("sequencer", "read_length"):
        db["seq"][str(o)] = DbCost("seq", o.pk, str(o), o.price, o.archived)
    return db


def imported_outside(plan, lists):
    """Rows of earlier imports that a run with these lists deletes and does not rewrite.

    {kind: count} of "Imported:" history rows dated before the first list or after the last row the
    plan writes. It is what happens when only part of the lists is given: apply_plan replaces
    every earlier import, so the rows of the lists left out are lost.
    """
    first = _utc(min(lst.valid_from for lst in lists))
    last = max(
        [_utc(lst.valid_from) for lst in lists] + [row.when for row in plan.rows]
    )
    outside = {}
    for kind, model in _models().items():
        count = (
            model.history.model.objects.filter(history_change_reason__startswith=REASON)
            .exclude(history_date__range=(first, last))
            .count()
        )
        if count:
            outside[kind] = count
    return outside


def apply_plan(plan, now):
    """Write the planned rows. Run it inside a transaction. Returns {kind: rows written}."""
    from common.history_baseline import seed_baseline

    written = {}
    for kind, model in _models().items():
        historical = model.history.model
        # a new run replaces the rows of earlier imports; a cost left with no history at all gets
        # its baseline (state as of now) so the newest history row is the cost table again
        historical.objects.filter(history_change_reason__startswith=REASON).delete()
        seed_baseline(model, historical, now=now)
        kept = {f.attname for f in historical._meta.concrete_fields}
        copy = [f.attname for f in model._meta.concrete_fields if f.attname in kept]
        live = {o.pk: o for o in model.objects.all()}
        rows = []
        for row in (r for r in plan.rows if r.kind == kind):
            fields = {name: getattr(live[row.pk], name) for name in copy}
            fields.update(price=row.price, archived=row.archived)
            rows.append(
                historical(
                    **fields,
                    history_date=row.when,
                    history_type=row.history_type,
                    history_change_reason=row.reason,
                )
            )
        historical.objects.bulk_create(rows)
        written[kind] = len(rows)
    return written


def verify_plan(plan):
    """Problems found by asking PriceBook, the code invoicing uses, for every price in the lists."""
    from common.history_baseline import history_gaps

    from .pricing import PriceBook

    models = _models()
    live = {
        kind: {o.pk: o for o in model.objects.all()} for kind, model in models.items()
    }
    book = PriceBook()
    problems = []
    for kind, pk, name, when, expected in plan.checks:
        o = live[kind][pk]
        if kind == "fixed":
            got = book.fixed(o.sequencer_id, when)
        elif kind == "prep":
            got = book.preparation(o.library_protocol_id, when)
        else:
            got = book.sequencing(o.sequencer_id, o.read_length_id, when)
        if Decimal(str(got)) != expected:
            problems.append(
                f"{kind} {name!r} on {when.date()}: list says {expected}, PriceBook says {got}"
            )
    for kind, model in models.items():
        drift = history_gaps(model, model.history.model)["drift"]
        if drift:
            problems.append(
                f"{kind}: {drift} costs differ from their newest history row"
            )
    return problems
