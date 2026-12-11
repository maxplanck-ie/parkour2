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


STATUS_GROUPS = ("<0", "0", ">0")  # failed, draft, processed
PLURAL = {"Library": "Libraries", "Sample": "Samples"}


def status_group(status):
    return "<0" if status < 0 else (">0" if status > 0 else "0")


def summary_lines(plan, days):
    """Tables of every unattached record: by creation year and month, and by PI of the creator.

    `plan` is [(model, eligible, unattached)]: all unattached records of the model, and the
    ones a run with --yes deletes. Libraries, samples and the total are each split by status
    (<0 failed, 0 draft, >0 processed); the last column is what would be deleted. Counts are
    one per barcode.
    """
    kinds = [model.__name__ for model, _eligible, _unattached in plan]
    months = defaultdict(
        Counter
    )  # "YYYY-MM" -> {(kind, status group) or ("delete", ""): n}
    pis = defaultdict(Counter)
    pi_years = defaultdict(Counter)  # PI -> {year: records to delete}
    for model, eligible, unattached in plan:
        deletable = {obj.pk for obj in eligible}
        for obj in unattached:
            created = timezone.localtime(obj.create_time)
            keys = [
                (model.__name__, status_group(obj.status)),
                ("Total", status_group(obj.status)),
            ]
            if obj.pk in deletable:
                keys.append(("delete", ""))
                pi_years[pi_name(obj)][f"{created:%Y}"] += 1
            for table, key in ((months, f"{created:%Y-%m}"), (pis, pi_name(obj))):
                table[key].update(keys)
    if not months:
        return ["", "No unattached records."]

    def cells(counts):
        blocks = []
        for kind in kinds + ["Total"]:
            blocks.append(
                "".join(f"{counts[(kind, g)] or '-':>6}" for g in STATUS_GROUPS)
            )
        return "  ".join(blocks) + f"  {counts[('delete', '')] or '-':>7}"

    def header(width):
        titles = [PLURAL.get(kind, kind + "s") for kind in kinds] + ["Total"]
        top = "  ".join(f"{title:^18}" for title in titles) + f"  {'':>7}"
        sub = "  ".join("".join(f"{g:>6}" for g in STATUS_GROUPS) for _ in titles)
        return [f"  {'':<{width}}{top}", f"  {'':<{width}}{sub}  {'delete':>7}"]

    legend = (
        "Status: <0 failed (taken off a request by staff), 0 draft, >0 processed. "
        f"'delete' = drafts older than {days} days that nothing refers to: what --yes deletes."
    )
    lines = ["", "Unattached records, by creation year and month.", legend]
    lines += header(8)
    for year in sorted({month[:4] for month in months}):
        in_year = [m for m in sorted(months) if m.startswith(year)]
        total = sum((months[m] for m in in_year), Counter())
        lines.append(f"  {year:<8}{cells(total)}")
        lines += [f"    {m:<6}{cells(months[m])}" for m in in_year]
    width = max(len(name) for name in pis) + 2
    lines += ["", "Unattached records, by PI of the creator.", legend]
    lines += [
        line + ("  to delete, per year" if i == 1 else "")
        for i, line in enumerate(header(width))
    ]
    for name in sorted(
        pis, key=lambda n: (-pis[n][("delete", "")], -sum(pis[n].values()), n)
    ):
        per_year = ", ".join(f"{y}: {c}" for y, c in sorted(pi_years[name].items()))
        lines.append(f"  {name:<{width}}{cells(pis[name])}  {per_year}")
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
            unattached = list(
                model.objects.filter(request__isnull=True).select_related(
                    "created_by__pi"
                )
            )
            candidates = [
                obj
                for obj in unattached
                if obj.status == 0 and obj.create_time < cutoff
            ]
            eligible = [obj for obj in candidates if not is_in_use(obj)]
            failed = sum(obj.status < 0 for obj in unattached)
            processed = sum(obj.status > 0 for obj in unattached)
            recent = sum(
                obj.status == 0 and obj.create_time >= cutoff for obj in unattached
            )
            plan.append((model, eligible, unattached))
            self.stdout.write(
                f"{model.__name__}: {len(eligible)} to delete (drafts, status 0, "
                f"older than {days} days, nothing refers to them). Kept: "
                f"{failed} failed (status below 0), {processed} processed "
                f"(status above 0), {len(candidates) - len(eligible)} old drafts that "
                f"are in use, {recent} drafts newer than {days} days."
            )

        if not options["yes"]:
            for line in summary_lines(plan, days):
                self.stdout.write(line)
            self.stdout.write("\nDry run: nothing deleted. Run again with --yes.")
            return

        with transaction.atomic():
            for _model, eligible, _unattached in plan:
                for obj in eligible:
                    obj.delete()
        self.stdout.write(
            f"Deleted {sum(len(eligible) for _m, eligible, _u in plan)} records."
        )
