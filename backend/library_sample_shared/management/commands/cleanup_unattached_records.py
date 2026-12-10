from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from library.models import Library
from sample.models import Sample


def is_in_use(obj):
    """True if anything other than the record's own history refers to it.

    Covers every reverse relation: requests, pools, pooling and library
    preparation. Records that are in use are never cleaned up.
    """
    for rel in obj._meta.related_objects:
        if rel.related_model._meta.model_name.startswith("historical"):
            continue
        accessor = rel.get_accessor_name()
        if not accessor:
            continue
        value = getattr(obj, accessor, None)
        if rel.one_to_one:
            if value is not None:
                return True
        elif value.exists():
            return True
    return False


class Command(BaseCommand):
    help = (
        "Delete libraries and samples that were created but never added to a "
        "request (abandoned drafts of the Add Request dialog). Only records with "
        "status 0 that nothing refers to and that are older than "
        "--older-than-days are deleted. Dry run unless --yes is given."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--older-than-days",
            type=int,
            default=90,
            help="Only records created more than this many days ago (default 90).",
        )
        parser.add_argument(
            "--yes",
            action="store_true",
            help="Actually delete. Without it the command only reports.",
        )

    def handle(self, *args, **options):
        days = options["older_than_days"]
        if days < 1:
            raise CommandError("--older-than-days must be at least 1.")
        cutoff = timezone.now() - timedelta(days=days)

        plan = []
        for model in (Library, Sample):
            unattached = model.objects.filter(request__isnull=True)
            candidates = unattached.filter(status=0, create_time__lt=cutoff)
            eligible = [obj for obj in candidates.iterator() if not is_in_use(obj)]
            plan.append((model, eligible, unattached.count() - len(eligible)))
            self.stdout.write(
                f"{model.__name__}: {len(eligible)} to delete, "
                f"{unattached.count() - len(eligible)} unattached kept "
                f"(status above 0, in use, or newer than {days} days)."
            )

        if not options["yes"]:
            self.stdout.write("Dry run: nothing deleted. Run again with --yes.")
            return

        with transaction.atomic():
            for _model, eligible, _kept in plan:
                for obj in eligible:
                    obj.delete()
        self.stdout.write(
            f"Deleted {sum(len(eligible) for _m, eligible, _k in plan)} records."
        )
