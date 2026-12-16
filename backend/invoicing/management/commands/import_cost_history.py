import os
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from invoicing.history_import import (
    KINDS,
    imported_outside,
    PriceList,
    apply_plan,
    list_month,
    month_floor,
    load_db_costs,
    plan_import,
    read_price_list,
    verify_plan,
)

TITLES = {"fixed": "fixed costs", "prep": "preparation", "seq": "sequencing"}


def month(text):
    """YYYY-MM (or any YYYY-MM-DD, rounded down to its month) as the first day of the month."""
    try:
        return month_floor(date.fromisoformat(text if len(text) > 7 else f"{text}-01"))
    except ValueError as error:
        raise CommandError(f"{text!r} is not a month (YYYY-MM)") from error


def pairs(values, what):
    out = {}
    for value in values:
        if "=" not in value:
            raise CommandError(f"{what} needs NAME=VALUE, got {value!r}")
        key, val = value.split("=", 1)
        out[key.strip()] = val.strip()
    return out


class Command(BaseCommand):
    help = (
        "Import old price lists (.xlsx with the sheets Fixed Costs, Preparation Costs and "
        "Sequencing Costs) as dated history rows of the cost tables, so past months are priced "
        "with the list that was in force. Without --apply it does everything inside a "
        "transaction that is rolled back, including the PriceBook check, and prints the result."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "files", nargs="+", help="one price list per period, any order"
        )
        parser.add_argument(
            "--valid-from",
            action="append",
            default=[],
            metavar="FILE=YYYY-MM",
            help="month a list starts in, when its file name has none (default: the month in the name)",
        )
        parser.add_argument(
            "--last-list-month",
            metavar="YYYY-MM",
            help="last month the newest list was valid in; the cost table is the truth from the next month on",
        )
        parser.add_argument(
            "--alias",
            action="append",
            default=[],
            metavar="LIST NAME=DATABASE NAME",
            help="a name the lists spell differently from the database (repeatable)",
        )
        parser.add_argument(
            "--skip-unmatched",
            action="store_true",
            help="ignore names that match no cost",
        )
        parser.add_argument(
            "--show-rows",
            action="store_true",
            help="print every row that would be written",
        )
        parser.add_argument(
            "--apply", action="store_true", help="write the rows (default: dry run)"
        )

    def handle(
        self,
        *args,
        files,
        valid_from,
        last_list_month,
        alias,
        skip_unmatched,
        show_rows,
        apply,
        **options,
    ):
        starts = pairs(valid_from, "--valid-from")
        lists = []
        for path in files:
            label = os.path.basename(path)
            try:
                start = month(starts[label]) if label in starts else list_month(label)
                lists.append(PriceList(label, start, read_price_list(path)))
            except (ValueError, OSError) as error:
                raise CommandError(f"{path}: {error}") from error
        last = month(last_list_month) if last_list_month else None
        plan = plan_import(lists, load_db_costs(), pairs(alias, "--alias"), last)

        out = self.stdout.write
        for lst in sorted(lists, key=lambda x: x.valid_from):
            out(
                f"list {lst.label:50} valid from {lst.valid_from}  ({sum(len(v) for v in lst.prices.values())} prices)"
            )
        out(
            f"\n{'':12} {'rows +':>7} {'rows ~':>7} {'unmatched':>10} {'in no list':>11}"
        )
        for kind in KINDS:
            rows = [r for r in plan.rows if r.kind == kind]
            out(
                f"{TITLES[kind]:12} {sum(r.history_type == '+' for r in rows):>7} "
                f"{sum(r.history_type == '~' for r in rows):>7} {len(plan.unmatched.get(kind, [])):>10} "
                f"{plan.db_only.get(kind, 0):>11}"
            )
        unmatched = [
            (k, n, label) for k in KINDS for n, label in plan.unmatched.get(k, [])
        ]
        if unmatched:
            shown = sorted({(k, n) for k, n, _ in unmatched})
            out(
                "\nnames that match no cost (use --alias 'LIST NAME=DATABASE NAME' or --skip-unmatched):"
            )
            for k, n in shown:
                out(f"  {TITLES[k]}: {n}")
            if not skip_unmatched:
                raise CommandError(
                    f"{len(shown)} names match no cost; nothing was written"
                )
        for note in plan.notes:
            out(f"note: {note}")
        after = [r for r in plan.rows if r.reason.startswith("Imported: state after")]
        if after:
            archived = sum(r.archived for r in after)
            out(
                f"\nafter the last list ({after[0].when.date()}): {len(after)} costs take the state of the cost table ({archived} archived)"
            )
        if show_rows:
            out("\nkind | cost | date | type | price | archived | reason")
            for r in sorted(plan.rows, key=lambda r: (r.kind, r.name, r.when)):
                out(
                    f"{r.kind} | {r.name} | {r.when.date()} | {r.history_type} | {r.price} | {'A' if r.archived else '-'} | {r.reason}"
                )

        lost = imported_outside(plan, lists)
        if lost:
            counts = ", ".join(f"{TITLES[k]} {n}" for k, n in lost.items())
            out(
                f"\nWARNING: rows of earlier imports dated outside these lists are deleted and not "
                f"rewritten ({counts}). Give all lists of every earlier import in one run, or the "
                f"rows of the lists left out are lost."
            )
        with transaction.atomic():
            written = apply_plan(plan, timezone.now())
            problems = verify_plan(plan)
            if problems or not apply:
                transaction.set_rollback(True)
        out(f"\nrows {'written' if apply and not problems else 'planned'}: {written}")
        out(f"PriceBook check: {len(plan.checks)} prices, {len(problems)} problems")
        for problem in problems[:20]:
            out(f"  {problem}")
        if problems:
            raise CommandError("the check failed; nothing was written")
        out(
            "written"
            if apply
            else "dry run: rolled back, nothing was written; add --apply to write"
        )
