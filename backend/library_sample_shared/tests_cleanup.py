from datetime import timedelta
from io import StringIO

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
        output = self.run_command("--yes")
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
        self.run_command("--older-than-days", "400", "--yes")
        self.assertTrue(Library.objects.filter(pk=self.draft_library.pk).exists())
