import os
import tempfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import StringIO

from common.tests import BaseTestCase
from django.core.management import CommandError, call_command
from django.utils import timezone as dj_timezone
from flowcell.tests import create_sequencer
from library_sample_shared.tests import create_library_protocol, create_read_length
from openpyxl import Workbook

from .history_import import list_month, normalize, read_price_list
from .models import FixedCosts, LibraryPreparationCosts, SequencingCosts
from .pricing import PriceBook
from .tests import create_fixed_cost, create_preparation_cost, create_sequencing_cost


def day(y, m, d=15):
    return datetime(y, m, d, tzinfo=timezone.utc)


class TestHelpers(BaseTestCase):
    def test_list_month(self):
        self.assertEqual(
            list_month("Invoicing_Report_Jan_2025_Jan_2025.xls"), date(2025, 1, 1)
        )
        self.assertEqual(list_month("costs_Jan_2026_Jan_2026.xlsx"), date(2026, 1, 1))
        self.assertEqual(list_month("Costs_Feb_2026_Mar_2026.xls"), date(2026, 2, 1))
        with self.assertRaises(ValueError):
            list_month("prices.xlsx")

    def test_normalize(self):
        self.assertEqual(
            normalize("Illumina Stranded Total RNA w/ Ribo-Zero Plus"),
            normalize("Illumina Stranded Total RNA with Ribo-Zero Plus"),
        )
        self.assertEqual(
            normalize("Illumina Stranded mRNA Prep, Ligation"),
            normalize("Illumina Stranded mRNA Prep -- Ligation"),
        )
        self.assertNotEqual(normalize("NovaSeq S1"), normalize("NovaSeq S2"))


class TestImportCostHistory(BaseTestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.cur = create_sequencer("Cur Seq")
        self.old = create_sequencer("Old Seq")
        self.rl = create_read_length("2x150")
        self.kit = create_library_protocol("Kit with Ribo")
        self.fixed_cur = create_fixed_cost(
            self.cur, "200.00"
        )  # list said 180, then 190
        self.fixed_old = create_fixed_cost(self.old, "340.00")
        self.fixed_old.archived = True
        self.fixed_old.save()  # through save(): its history says archived, as after the baseline
        self.prep = create_preparation_cost(self.kit, "55.00")
        self.seq = create_sequencing_cost(self.cur, self.rl, "1000.00")

    def write(self, name, fixed=None, prep=None, seq=None, seq_columns=2):
        book = Workbook()
        book.remove(book.active)
        for title, header, data in (
            ("Fixed Costs", "Sequencer", fixed),
            ("Preparation Costs", "Library Protocol", prep),
            ("Sequencing Costs", "Sequencer + Read Length", seq),
        ):
            sheet = book.create_sheet(title)
            sheet.append(
                [header, "Price"]
                + ([None] if title == "Sequencing Costs" and seq_columns == 3 else [])
            )
            for item, price in (data or {}).items():
                sheet.append(
                    [item, price]
                    + (
                        [None]
                        if title == "Sequencing Costs" and seq_columns == 3
                        else []
                    )
                )
        book.create_sheet("Notes").append(["not a price sheet", 123])
        path = os.path.join(self.dir.name, name)
        book.save(path)
        return path

    def lists(self, feb_cur=190):
        jan = self.write(
            "Invoicing_Report_Jan_2025_Jan_2025.xlsx",
            fixed={"Cur Seq": 180, "Old Seq": 340},
            prep={"Kit w/ Ribo": 50},
            seq={"Cur Seq 2x150": 900},
        )
        feb = self.write(
            "Invoicing_Report_Feb_2025_Feb_2025.xlsx",
            fixed={"Cur Seq": feb_cur},
            prep={"Kit w/ Ribo": 50},
            seq={"Cur Seq 2x150": 900},
        )
        return [jan, feb]

    def run_command(self, *args):
        out = StringIO()
        call_command("import_cost_history", *args, stdout=out)
        return out.getvalue()

    def history(self):
        return {
            m: m.history.count()
            for m in (FixedCosts, LibraryPreparationCosts, SequencingCosts)
        }

    def test_read_price_list_ignores_other_sheets_and_extra_columns(self):
        path = self.write(
            "a_Jan_2025.xlsx",
            fixed={"Cur Seq": 180.5},
            seq={"X 2x50": 10},
            seq_columns=3,
        )
        prices = read_price_list(path)
        self.assertEqual(prices["fixed"], {"Cur Seq": Decimal("180.50")})
        self.assertEqual(prices["seq"], {"X 2x50": Decimal("10.00")})
        self.assertEqual(prices["prep"], {})

    def test_dry_run_writes_nothing(self):
        before = self.history()
        out = self.run_command(*self.lists(), "--last-list-month", "2025-06")
        self.assertIn("dry run: rolled back", out)
        self.assertIn("PriceBook check: 7 prices, 0 problems", out)
        self.assertEqual(self.history(), before)

    def test_apply_prices_each_month_with_its_list(self):
        out = self.run_command(*self.lists(), "--last-list-month", "2025-06", "--apply")
        self.assertIn("0 problems", out)
        book = PriceBook()
        s = self.cur.pk
        self.assertEqual(str(book.fixed(s, day(2025, 1))), "180.00")
        self.assertEqual(str(book.fixed(s, day(2025, 2))), "190.00")
        self.assertEqual(str(book.fixed(s, day(2025, 6))), "190.00")
        # after the last list the cost table (200) is the truth
        self.assertEqual(str(book.fixed(s, day(2025, 7))), "200.00")
        self.assertEqual(
            str(book.fixed(s, dj_timezone.now() + timedelta(days=1))), "200.00"
        )
        # the item missing from the February list and archived now: priced until January only
        self.assertEqual(str(book.fixed(self.old.pk, day(2025, 1))), "340.00")
        self.assertEqual(str(book.fixed(self.old.pk, day(2025, 2))), "0")
        self.assertEqual(str(book.fixed(self.old.pk, day(2025, 8))), "0")
        # name variants and the other two cost types
        self.assertEqual(str(book.preparation(self.kit.pk, day(2025, 1))), "50.00")
        self.assertEqual(str(book.preparation(self.kit.pk, day(2025, 8))), "55.00")
        self.assertEqual(
            str(book.sequencing(self.cur.pk, self.rl.pk, day(2025, 2))), "900.00"
        )
        self.assertEqual(
            str(book.sequencing(self.cur.pk, self.rl.pk, day(2025, 8))), "1000.00"
        )

    def test_rows_are_marked_and_the_newest_row_is_the_cost_table(self):
        self.run_command(*self.lists(), "--last-list-month", "2025-06", "--apply")
        rows = list(
            FixedCosts.history.filter(id=self.fixed_cur.pk).order_by(
                "history_date", "history_id"
            )
        )
        self.assertEqual(
            [
                (r.history_date.date().isoformat(), r.history_type, str(r.price))
                for r in rows[:3]
            ],
            [
                ("2025-01-01", "+", "180.00"),
                ("2025-02-01", "~", "190.00"),
                ("2025-07-01", "~", "200.00"),
            ],
        )
        self.assertTrue(
            all(r.history_change_reason.startswith("Imported: ") for r in rows[:3])
        )
        self.assertEqual((str(rows[-1].price), rows[-1].archived), ("200.00", False))
        self.assertEqual(
            rows[-1].history_type, "+"
        )  # the baseline of common.history_baseline or creation
        old = FixedCosts.history.filter(id=self.fixed_old.pk).order_by(
            "history_date", "history_id"
        )
        self.assertIn("missing from", [r.history_change_reason for r in old][1])

    def test_running_it_again_replaces_its_own_rows(self):
        args = ("--last-list-month", "2025-06", "--apply")
        self.run_command(*self.lists(), *args)
        first = self.history()
        self.run_command(*self.lists(), *args)
        self.assertEqual(self.history(), first)
        # a corrected list converges instead of piling up rows
        self.run_command(*self.lists(feb_cur=195), *args)
        self.assertEqual(self.history(), first)
        self.assertEqual(str(PriceBook().fixed(self.cur.pk, day(2025, 3))), "195.00")

    def test_costs_without_any_history_get_their_baseline_first(self):
        for model in (FixedCosts, LibraryPreparationCosts, SequencingCosts):
            model.history.all().delete()
        self.run_command(*self.lists(), "--last-list-month", "2025-06", "--apply")
        newest = (
            FixedCosts.history.filter(id=self.fixed_cur.pk)
            .order_by("history_date", "history_id")
            .last()
        )
        self.assertEqual(
            newest.history_change_reason, "Baseline: state before history tracking"
        )
        self.assertEqual(str(newest.price), "200.00")

    def test_without_the_end_date_the_difference_is_reported_not_guessed(self):
        out = self.run_command(*self.lists(), "--apply")
        self.assertIn("pass --last-list-month", out)
        # no row after the last list: the baseline (200) starts on the deploy day
        self.assertEqual(str(PriceBook().fixed(self.cur.pk, day(2025, 8))), "190.00")

    def test_unmatched_names_stop_the_import_until_aliased_or_skipped(self):
        path = self.write(
            "x_Jan_2025.xlsx",
            fixed={"Cur Seq": 180, "Nope Seq": 5},
            prep={"Kit Alias": 60},
        )
        before = self.history()
        with self.assertRaisesMessage(CommandError, "names match no cost"):
            self.run_command(path, "--apply")
        self.assertEqual(self.history(), before)
        out = self.run_command(
            path, "--alias", "Kit Alias=Kit with Ribo", "--skip-unmatched", "--apply"
        )
        self.assertIn("Nope Seq", out)
        self.assertEqual(
            str(PriceBook().preparation(self.kit.pk, day(2025, 1))), "60.00"
        )

    def test_a_file_without_a_month_needs_valid_from(self):
        path = self.write("prices.xlsx", fixed={"Cur Seq": 180})
        with self.assertRaisesMessage(CommandError, "--valid-from"):
            self.run_command(path)
        out = self.run_command(path, "--valid-from", "prices.xlsx=2025-03", "--apply")
        self.assertIn("valid from 2025-03-01", out)
        self.assertEqual(str(PriceBook().fixed(self.cur.pk, day(2025, 3))), "180.00")

    def test_show_rows_lists_what_would_be_written(self):
        out = self.run_command(
            *self.lists(), "--last-list-month", "2025-06", "--show-rows"
        )
        self.assertIn(
            "fixed | Cur Seq | 2025-02-01 | ~ | 190.00 | - | Imported: Invoicing_Report_Feb_2025_Feb_2025.xlsx",
            out,
        )
        self.assertIn(
            "fixed | Old Seq | 2025-02-01 | ~ | 340.00 | A | Imported: missing from",
            out,
        )
        self.assertIn("after the last list (2025-07-01)", out)

    def test_months_are_rounded_down_to_their_first_day(self):
        path = self.write("prices.xlsx", fixed={"Cur Seq": 180})
        out = self.run_command(
            path,
            "--valid-from",
            "prices.xlsx=2025-03-17",
            "--last-list-month",
            "2025-06-20",
            "--apply",
        )
        self.assertIn("valid from 2025-03-01", out)
        after = FixedCosts.history.get(
            id=self.fixed_cur.pk, history_change_reason__contains="state after"
        )
        self.assertEqual(after.history_date.date(), date(2025, 7, 1))
        self.assertEqual(str(after.price), "200.00")

    def test_a_bad_month_is_an_error(self):
        path = self.write("prices_Jan_2025.xlsx", fixed={"Cur Seq": 180})
        with self.assertRaisesMessage(CommandError, "is not a month"):
            self.run_command(path, "--last-list-month", "June")

    def test_warns_when_a_run_deletes_rows_of_lists_it_does_not_contain(self):
        jan, feb = self.lists()
        args = ("--last-list-month", "2025-06", "--apply")
        self.run_command(jan, feb, *args)
        # only January now: the February and "state after" rows of the first run would be lost
        out = self.run_command(jan, "--last-list-month", "2025-01", "--apply")
        self.assertIn("WARNING: rows of earlier imports dated outside", out)
        # all lists again: nothing lost, no warning
        out = self.run_command(jan, feb, *args)
        self.assertNotIn("WARNING", out)
        # an older list added later is inside the range of the full run too
        old = self.write(
            "Invoicing_Report_Dec_2024_Dec_2024.xlsx", fixed={"Cur Seq": 170}
        )
        out = self.run_command(old, jan, feb, *args)
        self.assertNotIn("WARNING", out)
