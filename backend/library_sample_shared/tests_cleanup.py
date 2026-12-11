from datetime import datetime, timedelta, timezone as dt_timezone
from io import StringIO

from common.models import Organization, PrincipalInvestigator, User
from common.tests import BaseTestCase
from common.utils import get_random_name
from django.core.management import call_command
from django.utils import timezone
from library.models import Library
from library.tests import create_library
from library_preparation.models import LibraryPreparation
from request.models import Request
from sample.models import Sample
from sample.tests import create_sample


def age(model, obj, days):
    model.objects.filter(pk=obj.pk).update(
        create_time=timezone.now() - timedelta(days=days)
    )


class TestCleanupUnattachedRecords(BaseTestCase):
    def setUp(self):
        self.user = self.create_user()

        self.draft_library = create_library(get_random_name())
        self.recent_library = create_library(get_random_name())
        self.submitted_library = create_library(get_random_name(), status=2)
        self.attached_library = create_library(get_random_name())
        for lib in (self.draft_library, self.submitted_library, self.attached_library):
            age(Library, lib, 200)
        request = Request.objects.create(user=self.user)
        request.libraries.add(self.attached_library)

        self.draft_sample = create_sample(get_random_name())
        self.prepared_sample = create_sample(get_random_name())
        age(Sample, self.draft_sample, 200)
        age(Sample, self.prepared_sample, 200)
        LibraryPreparation.objects.create(sample=self.prepared_sample)

    def run_command(self, *args):
        out = StringIO()
        call_command("cleanup_unattached_records", *args, stdout=out)
        return out.getvalue()

    def test_dry_run_deletes_nothing(self):
        output = self.run_command()
        self.assertIn("Dry run", output)
        self.assertTrue(Library.objects.filter(pk=self.draft_library.pk).exists())
        self.assertTrue(Sample.objects.filter(pk=self.draft_sample.pk).exists())

    def test_deletes_only_old_unused_drafts(self):
        output = self.run_command("--rm-unsubmitted")
        self.assertIn("Deleted 2 records", output)
        # the abandoned drafts are gone
        self.assertFalse(Library.objects.filter(pk=self.draft_library.pk).exists())
        self.assertFalse(Sample.objects.filter(pk=self.draft_sample.pk).exists())
        # everything else stays: recent, submitted, attached, in use
        for model, obj in (
            (Library, self.recent_library),
            (Library, self.submitted_library),
            (Library, self.attached_library),
            (Sample, self.prepared_sample),
        ):
            self.assertTrue(model.objects.filter(pk=obj.pk).exists(), obj)

    def test_age_limit_is_configurable(self):
        self.run_command("--older-than-days", "400", "--rm-all")
        self.assertTrue(Library.objects.filter(pk=self.draft_library.pk).exists())


class TestCleanupSummary(BaseTestCase):
    """The dry run says how many go, per creation month and per PI of the creator."""

    def setUp(self):
        org = Organization.objects.create(name="Org")
        self.pi_a = PrincipalInvestigator.objects.create(name="PI A", organization=org)
        self.pi_b = PrincipalInvestigator.objects.create(name="PI B", organization=org)
        self.user_a = self.create_user(email="a@test.io")
        self.user_b = self.create_user(email="b@test.io")
        self.user_nopi = self.create_user(email="c@test.io")
        User.objects.filter(pk=self.user_a.pk).update(pi=self.pi_a)
        User.objects.filter(pk=self.user_b.pk).update(pi=self.pi_b)

    def draft(self, model, make, created, user):
        obj = make(get_random_name())
        model.objects.filter(pk=obj.pk).update(
            create_time=datetime(*created, tzinfo=dt_timezone.utc), created_by=user
        )
        return obj

    def run_command(self, *args):
        out = StringIO()
        call_command("cleanup_unattached_records", *args, stdout=out)
        return out.getvalue()

    def make_drafts(self):
        self.draft(Library, create_library, (2024, 3, 10), self.user_a)
        self.draft(Library, create_library, (2024, 3, 20), self.user_a)
        self.draft(Sample, create_sample, (2024, 3, 5), self.user_b)
        self.draft(Library, create_library, (2025, 7, 1), self.user_b)
        self.draft(Library, create_library, (2025, 7, 2), None)
        self.draft(Sample, create_sample, (2025, 8, 9), self.user_nopi)

    def row(self, out, label):
        """Numbers of a table row: libraries, samples, total (each <0, 0, >0), then delete."""
        for line in out.splitlines():
            if line.startswith(label):
                tokens = line[len(label) :].split()
                return [0 if t == "-" else int(t) for t in tokens[:10]]
        self.fail(f"no row {label!r} in:\n{out}")

    def test_dry_run_counts_by_year_month_and_pi(self):
        self.make_drafts()
        plain = self.run_command()
        self.assertIn("Unattached records, by creation year.", plain)
        self.assertNotIn("    2024-03 ", plain)
        out = self.run_command("--summary-per-month")
        self.assertIn("Unattached records, by creation year and month.", out)
        self.assertIn("Libraries", out)
        # [libraries <0 0 >0] [samples <0 0 >0] [total <0 0 >0] delete
        self.assertEqual(self.row(out, "  2024 "), [0, 2, 0, 0, 1, 0, 0, 3, 0, 3])
        self.assertEqual(self.row(out, "    2024-03 "), [0, 2, 0, 0, 1, 0, 0, 3, 0, 3])
        self.assertEqual(self.row(out, "  2025 "), [0, 2, 0, 0, 1, 0, 0, 3, 0, 3])
        self.assertEqual(self.row(out, "    2025-07 "), [0, 2, 0, 0, 0, 0, 0, 2, 0, 2])
        self.assertEqual(self.row(out, "    2025-08 "), [0, 0, 0, 0, 1, 0, 0, 1, 0, 1])
        self.assertIn("Unattached records, by PI of the creator.", out)
        self.assertEqual(self.row(out, "  PI A "), [0, 2, 0, 0, 0, 0, 0, 2, 0, 2])
        self.assertIn("2024: 2", out)
        self.assertEqual(self.row(out, "  PI B "), [0, 1, 0, 0, 1, 0, 0, 2, 0, 2])
        self.assertIn("2024: 1, 2025: 1", out)
        self.assertEqual(
            self.row(out, "  (creator not recorded) "), [0, 1, 0, 0, 0, 0, 0, 1, 0, 1]
        )
        self.assertEqual(
            self.row(out, "  (creator has no PI) "), [0, 0, 0, 0, 1, 0, 0, 1, 0, 1]
        )
        self.assertIn("their PI cannot be told.", out)
        self.assertEqual(Library.objects.count(), 4)  # a dry run deletes nothing

    def test_status_sub_columns_show_what_stays(self):
        """Failed (<0) and processed (>0) records and recent drafts are counted, not deleted."""
        self.make_drafts()
        failed = self.draft(Library, create_library, (2022, 3, 1), self.user_a)
        processed = self.draft(Sample, create_sample, (2022, 3, 2), self.user_a)
        Library.objects.filter(pk=failed.pk).update(status=-1)
        Sample.objects.filter(pk=processed.pk).update(status=2)
        recent = create_library(get_random_name())  # a draft newer than the age limit
        Library.objects.filter(pk=recent.pk).update(created_by=self.user_a)
        out = self.run_command("--summary-per-month")
        # 2022-03: one failed library and one processed sample; with no --rm-* option the
        # delete column shows what --rm-all would remove
        self.assertEqual(self.row(out, "    2022-03 "), [1, 0, 0, 0, 0, 1, 1, 0, 1, 2])
        this_month = f"{timezone.localtime():%Y-%m}"
        self.assertEqual(
            self.row(out, f"    {this_month} "), [0, 1, 0, 0, 0, 0, 0, 1, 0, 0]
        )
        # PI A: 2 old drafts, 1 failed, 1 processed, 1 recent draft
        self.assertEqual(self.row(out, "  PI A "), [1, 3, 0, 0, 0, 1, 1, 3, 1, 4])
        out = self.run_command("--rm-unsubmitted")
        self.assertIn("Deleted 6 records.", out)
        self.assertTrue(Library.objects.filter(pk=failed.pk).exists())
        self.assertTrue(Sample.objects.filter(pk=processed.pk).exists())
        self.assertTrue(Library.objects.filter(pk=recent.pk).exists())

    def test_nothing_to_delete(self):
        self.assertIn("No unattached records.", self.run_command())

    def test_deleting_run_skips_the_tables(self):
        self.make_drafts()
        out = self.run_command("--rm-unsubmitted")
        self.assertNotIn("by creation year and month", out)
        self.assertIn("Deleted 6 records.", out)
        self.assertEqual(Library.objects.count() + Sample.objects.count(), 0)

    def test_each_kind_is_removed_only_by_its_own_option(self):
        """Status below 0 (taken off a request by staff) and above 0 are facility history."""

        def make():
            failed = self.draft(Library, create_library, (2022, 3, 1), self.user_a)
            processed = self.draft(Sample, create_sample, (2022, 3, 2), self.user_a)
            draft = self.draft(Library, create_library, (2022, 3, 3), self.user_a)
            Library.objects.filter(pk=failed.pk).update(status=-1)
            Sample.objects.filter(pk=processed.pk).update(status=2)
            return failed, processed, draft

        failed, processed, draft = make()
        out = self.run_command()
        self.assertIn("nothing deleted", out)
        self.assertIn("--rm-unsubmitted", out)
        self.assertIn("[1]", out)
        self.assertIn("--rm-all  all of the above [3]", out)
        self.assertTrue(Library.objects.filter(pk=failed.pk).exists())

        self.run_command("--rm-failed")
        self.assertFalse(Library.objects.filter(pk=failed.pk).exists())
        self.assertTrue(Sample.objects.filter(pk=processed.pk).exists())
        self.assertTrue(Library.objects.filter(pk=draft.pk).exists())
        self.run_command("--rm-processed", "--rm-unsubmitted")
        self.assertFalse(Sample.objects.filter(pk=processed.pk).exists())
        self.assertFalse(Library.objects.filter(pk=draft.pk).exists())

    def test_rm_all_removes_the_three_kinds_but_not_recent_or_used_ones(self):
        failed, processed, draft = (
            self.draft(Library, create_library, (2022, 3, 1), self.user_a),
            self.draft(Sample, create_sample, (2022, 3, 2), self.user_a),
            self.draft(Library, create_library, (2022, 3, 3), self.user_a),
        )
        Library.objects.filter(pk=failed.pk).update(status=-1)
        Sample.objects.filter(pk=processed.pk).update(status=2)
        recent = create_library(get_random_name())
        out = self.run_command("--rm-all")
        self.assertIn("Deleted 3 records.", out)
        self.assertTrue(Library.objects.filter(pk=recent.pk).exists())
