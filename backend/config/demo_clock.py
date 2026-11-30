import datetime as dt

from django.utils import timezone


def freeze_today(today: str) -> None:
    """Make `timezone.now()` return the current local time of day on `today`.

    Only config/settings/demo.py calls this.
    """
    day = dt.date.fromisoformat(today)
    real_now = timezone.now

    def frozen_now():
        local = timezone.localtime(real_now())
        return local.replace(year=day.year, month=day.month, day=day.day).astimezone(
            dt.timezone.utc
        )

    timezone.now = frozen_now
