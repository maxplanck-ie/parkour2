from common.history_baseline import history_gaps, history_pairs, seed_baseline
from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone


class Command(BaseCommand):
    help = (
        "Write a baseline history row for every object that has no history, in every model "
        "that keeps a history table (the release migration did this once; run it again after "
        "bulk imports or fixtures). Also reports objects whose history starts with a change "
        "and objects that differ from their latest history row; those are not written. "
        "Safe to run twice."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true", help="only report, write nothing"
        )
        parser.add_argument(
            "--model",
            action="append",
            default=[],
            metavar="app_label.ModelName",
            help="limit to this model (repeatable)",
        )

    def handle(self, *args, dry_run, model, **options):
        pairs = {m._meta.label: (m, h) for m, h in history_pairs(apps)}
        unknown = [name for name in model if name not in pairs]
        if unknown:
            raise CommandError(
                f"no history model for {', '.join(unknown)}; known: {', '.join(sorted(pairs))}"
            )
        now = timezone.now()
        header = f"{'model':45} {'no history':>10} {'starts w/ change':>17} {'drift':>6}  written"
        self.stdout.write(header)
        for label in model or sorted(pairs):
            m, h = pairs[label]
            gaps = history_gaps(m, h)
            written = 0
            if gaps["no_history"] and not dry_run:
                written = seed_baseline(m, h, now=now)
            self.stdout.write(
                f"{label:45} {gaps['no_history']:>10} {gaps['starts_with_change']:>17} "
                f"{gaps['drift']:>6}  {written}"
            )
        if dry_run:
            self.stdout.write("dry run: nothing was written")
