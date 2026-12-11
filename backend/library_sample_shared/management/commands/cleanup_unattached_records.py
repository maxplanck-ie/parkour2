from collections import Counter, defaultdict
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


NO_CREATOR = "(creator not recorded)"
NO_PI = "(creator has no PI)"


def pi_name(obj):
    """PI of the user who created the record (the only owner of an unattached one)."""
    user = obj.created_by
    if user is None:
        return NO_CREATOR
    return user.pi.name if user.pi_id else NO_PI


def summary_lines(plan):
    """Tables of what would be deleted: by creation year and month, and by PI of the creator.

    `plan` is [(model, records, kept)]. Counts are libraries and samples, one per barcode.
    """
    kinds = [model.__name__ for model, _records, _kept in plan]
    months = defaultdict(Counter)  # "YYYY-MM" -> {model name: count}
    pis = defaultdict(Counter)  # PI -> {model name: count}
    pi_years = defaultdict(Counter)  # PI -> {year: count}
    for model, records, _kept in plan:
        for obj in records:
            created = timezone.localtime(obj.create_time)
            months[f"{created:%Y-%m}"][model.__name__] += 1
            pis[pi_name(obj)][model.__name__] += 1
            pi_years[pi_name(obj)][f"{created:%Y}"] += 1
    if not months:
        return ["Nothing to delete."]

    def row(label, counts, width, extra=""):
        cells = "".join(f"{counts[kind]:>10}" for kind in kinds)
        return f"  {label:<{width}}{cells}{sum(counts.values()):>10}{extra}"

    plural = {"Library": "Libraries", "Sample": "Samples"}
    header = (
        "".join(f"{plural.get(kind, kind + 's'):>10}" for kind in kinds)
        + f"{'total':>10}"
    )
    lines = ["", "To delete, by creation year and month:", f"  {'':<8}{header}"]
    years = sorted({month[:4] for month in months})
    for year in years:
        in_year = [m for m in sorted(months) if m.startswith(year)]
        total = sum((months[m] for m in in_year), Counter())
        lines.append(row(year, total, 8))
        lines += [row(f"  {m}", months[m], 8) for m in in_year]
    width = max(len(name) for name in pis) + 2
    lines += [
        "",
        "To delete, by PI of the creator:",
        f"  {'':<{width}}{header}  per year",
    ]
    for name in sorted(pis, key=lambda n: (-sum(pis[n].values()), n)):
        per_year = ", ".join(f"{y}: {c}" for y, c in sorted(pi_years[name].items()))
        lines.append(row(name, pis[name], width, f"  {per_year}"))
    if NO_CREATOR in pis:
        lines.append(
            f"  {NO_CREATOR}: created before the creator was recorded; "
            "their PI cannot be told."
        )
    return lines


class Command(BaseCommand):
    help = (
        "Delete libraries and samples that were created but never added to a "
        "request (abandoned drafts of the Add Request dialog). Only records with "
        "status 0 that nothing refers to and that are older than "
        "--older-than-days are deleted. Failed records (status below 0, taken off a "
        "request by staff to be resequenced) and processed ones (status above 0) "
        "are part of what happened in the facility and are never deleted. Dry run "
        "unless --yes is given; the dry run also lists how many would go per "
        "creation year and month and per PI of the creator."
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
            candidates = unattached.filter(
                status=0, create_time__lt=cutoff
            ).select_related("created_by__pi")
            eligible = [obj for obj in candidates.iterator() if not is_in_use(obj)]
            failed = unattached.filter(status__lt=0).count()
            processed = unattached.filter(status__gt=0).count()
            in_use = candidates.count() - len(eligible)
            recent = unattached.filter(status=0, create_time__gte=cutoff).count()
            plan.append((model, eligible, failed + processed + in_use + recent))
            self.stdout.write(
                f"{model.__name__}: {len(eligible)} to delete (drafts, status 0, "
                f"older than {days} days, nothing refers to them). Kept: "
                f"{failed} failed (status below 0), {processed} processed "
                f"(status above 0), {in_use} old drafts that are in use, "
                f"{recent} drafts newer than {days} days."
            )

        if not options["yes"]:
            for line in summary_lines(plan):
                self.stdout.write(line)
            self.stdout.write("\nDry run: nothing deleted. Run again with --yes.")
            return

        with transaction.atomic():
            for _model, eligible, _kept in plan:
                for obj in eligible:
                    obj.delete()
        self.stdout.write(
            f"Deleted {sum(len(eligible) for _m, eligible, _k in plan)} records."
        )
