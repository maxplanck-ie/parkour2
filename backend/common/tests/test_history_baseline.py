import importlib
from datetime import datetime, timedelta, timezone as dt_timezone
from io import StringIO

from common.history_baseline import (
    BASELINE_REASON,
    _missing,
    history_gaps,
    history_pairs,
    seed_baseline,
)
from common.tests import BaseTestCase
from django.apps import apps
from django.core.management import CommandError, call_command
from django.utils import timezone
from flowcell.models import Sequencer
from flowcell.tests import create_sequencer
from invoicing.models import FixedCosts, LibraryPreparationCosts, SequencingCosts
from invoicing.pricing import PriceBook
from invoicing.tests import (
    create_fixed_cost,
    create_preparation_cost,
    create_sequencing_cost,
)
from library_sample_shared.tests import create_library_protocol, create_read_length


def run_command(*args):
    out = StringIO()
    call_command("seed_history_baseline", *args, stdout=out)
    return out.getvalue()


def forget_history(*models):
    """Objects as they are on hosts where they predate history tracking."""
    for model in models:
        model.history.all().delete()


class TestHistoryBaseline(BaseTestCase):
    def setUp(self):
        self.long_ago = datetime(2020, 1, 1, tzinfo=dt_timezone.utc)
        self.sequencer = create_sequencer("NovaSeq SP (XP)")
        self.read_length = create_read_length("2x150")
        self.protocol = create_library_protocol("ATAC-seq")
        self.fixed = create_fixed_cost(self.sequencer, "340.00")
        self.seq = create_sequencing_cost(self.sequencer, self.read_length, "1404.69")
        self.prep = create_preparation_cost(self.protocol, "74.24")

    def test_first_price_edit_keeps_old_price_for_earlier_dates(self):
        forget_history(FixedCosts, SequencingCosts, LibraryPreparationCosts)
        run_command()
        for model, obj, old, new in (
            (FixedCosts, self.fixed, "340.00", "350.00"),
            (SequencingCosts, self.seq, "1404.69", "1500.00"),
            (LibraryPreparationCosts, self.prep, "74.24", "74.26"),
        ):
            baseline = model.history.get(id=obj.pk)
            self.assertEqual(baseline.history_type, "+")
            self.assertEqual(baseline.history_change_reason, BASELINE_REASON)
            self.assertEqual(str(baseline.price), old)
            obj.price = new
            obj.save()
            self.assertEqual(model.history.filter(id=obj.pk).count(), 2)

        book = PriceBook()
        later = timezone.now() + timedelta(days=1)
        self.assertEqual(str(book.fixed(self.sequencer.pk, self.long_ago)), "340.00")
        self.assertEqual(str(book.fixed(self.sequencer.pk, later)), "350.00")
        rl = self.read_length.pk
        self.assertEqual(
            str(book.sequencing(self.sequencer.pk, rl, self.long_ago)), "1404.69"
        )
        self.assertEqual(str(book.sequencing(self.sequencer.pk, rl, later)), "1500.00")
        self.assertEqual(
            str(book.preparation(self.protocol.pk, self.long_ago)), "74.24"
        )
        self.assertEqual(str(book.preparation(self.protocol.pk, later)), "74.26")

    def test_without_baseline_the_first_edit_rewrites_the_past(self):
        """The bug: with no history row, the first edit is the only one and holds the new price."""
        forget_history(LibraryPreparationCosts)
        self.prep.price = "74.26"
        self.prep.save()
        self.assertEqual(
            LibraryPreparationCosts.history.filter(id=self.prep.pk).count(), 1
        )
        price = PriceBook().preparation(self.protocol.pk, self.long_ago)
        self.assertEqual(str(price), "74.26")

    def test_every_history_model_gets_a_baseline(self):
        """Not only prices: every model that keeps a history table is covered."""
        self.create_user()
        pairs = list(history_pairs(apps))
        self.assertGreater(len(pairs), 20)
        for _, historical in pairs:
            historical.objects.all().delete()
        have_rows = [m for m, _ in pairs if m._base_manager.exists()]
        self.assertGreaterEqual(
            len(have_rows), 6
        )  # costs, sequencer, read length, user, ...
        run_command()
        for model, historical in pairs:
            self.assertFalse(
                _missing(model, historical).exists(),
                f"{model._meta.label} still has objects without history",
            )
            for hist_row in historical.objects.all():
                self.assertEqual(hist_row.history_type, "+")

    def test_user_baseline_has_no_password(self):
        user = self.create_user()
        historical = type(user).history.model
        self.assertNotIn("password", {f.name for f in historical._meta.concrete_fields})
        historical.objects.all().delete()
        run_command("--model", "common.User")
        row = historical.objects.get(id=user.pk)
        self.assertEqual(row.email, user.email)

    def test_idempotent_and_leaves_existing_history_alone(self):
        forget_history(FixedCosts)
        run_command()
        run_command()
        self.assertEqual(FixedCosts.history.filter(id=self.fixed.pk).count(), 1)
        self.fixed.price = "360.00"
        self.fixed.save()
        before = FixedCosts.history.filter(id=self.fixed.pk).count()
        run_command()
        self.assertEqual(FixedCosts.history.filter(id=self.fixed.pk).count(), before)

    def test_archived_flag_is_kept(self):
        forget_history(FixedCosts)
        FixedCosts.objects.filter(pk=self.fixed.pk).update(archived=True)
        run_command("--model", "invoicing.FixedCosts")
        self.assertTrue(FixedCosts.history.get(id=self.fixed.pk).archived)
        self.assertEqual(str(PriceBook().fixed(self.sequencer.pk, self.long_ago)), "0")

    def test_dry_run_writes_nothing(self):
        forget_history(FixedCosts)
        out = run_command("--dry-run")
        self.assertIn("dry run: nothing was written", out)
        self.assertEqual(FixedCosts.history.count(), 0)

    def test_history_that_starts_with_a_change_is_reported_not_invented(self):
        self.fixed.price = "350.00"
        self.fixed.save()
        FixedCosts.history.filter(id=self.fixed.pk, history_type="+").delete()
        gaps = history_gaps(FixedCosts, FixedCosts.history.model)
        self.assertEqual(gaps["starts_with_change"], 1)
        self.assertEqual(gaps["no_history"], 0)
        run_command("--model", "invoicing.FixedCosts")
        self.assertEqual(FixedCosts.history.filter(id=self.fixed.pk).count(), 1)

    def test_drift_is_reported_not_written(self):
        FixedCosts.objects.filter(pk=self.fixed.pk).update(price="999.00")
        gaps = history_gaps(FixedCosts, FixedCosts.history.model)
        self.assertEqual(gaps["drift"], 1)
        run_command("--model", "invoicing.FixedCosts")
        self.assertEqual(FixedCosts.history.filter(id=self.fixed.pk).count(), 1)

    def test_unknown_model_is_an_error(self):
        with self.assertRaises(CommandError):
            run_command("--model", "invoicing.Nope")

    def test_migration_seeds_with_frozen_models(self):
        """The release migration runs the same code on the migration state."""
        forget_history(FixedCosts, Sequencer)
        migration = importlib.import_module(
            "sample.migrations.0026_seed_history_baseline"
        )
        migration.seed_history_baseline(apps, None)
        self.assertEqual(FixedCosts.history.filter(id=self.fixed.pk).count(), 1)
        self.assertEqual(Sequencer.history.filter(id=self.sequencer.pk).count(), 1)

    def test_seed_baseline_returns_the_number_written(self):
        forget_history(FixedCosts)
        written = seed_baseline(
            FixedCosts, FixedCosts.history.model, now=timezone.now()
        )
        self.assertEqual(written, 1)
