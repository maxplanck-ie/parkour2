import random
import string

from django.utils import timezone


def set_archived(queryset, archived):
    """Set ``archived`` on rows of queryset that are not there yet.

    QuerySet.update() sends no signals, so simple_history would log nothing.
    History-tracked models go through bulk_update_with_history instead; others
    fall back to a plain update().
    """
    from simple_history.utils import bulk_update_with_history

    if not hasattr(queryset.model, "history"):
        return queryset.update(archived=archived)
    objs = list(queryset.exclude(archived=archived))
    for obj in objs:
        obj.archived = archived
    bulk_update_with_history(objs, queryset.model, ["archived"])
    return len(objs)


def update_with_history(queryset, **fields):
    """QuerySet.update() that also logs history rows for tracked models.

    Python values only (no F()/Func expressions). Untracked models fall back
    to a plain update().
    """
    from simple_history.utils import bulk_update_with_history

    if not hasattr(queryset.model, "history"):
        return queryset.update(**fields)
    objs = list(queryset)
    for obj in objs:
        for name, value in fields.items():
            setattr(obj, name, value)
    bulk_update_with_history(objs, queryset.model, list(fields))


def get_random_name(len=10):
    """Generate a random string of a given length."""
    return "".join(
        random.SystemRandom().choice(string.ascii_lowercase + string.digits)
        for _ in range(len)
    )


def get_date_range(start, end, format):
    now = timezone.now()

    try:
        start = (
            timezone.datetime.strptime(start, format) if type(start) is str else start
        )
    except ValueError:
        start = now
    finally:
        start = start.replace(hour=0, minute=0)

    try:
        end = timezone.datetime.strptime(end, format) if type(end) is str else end
    except ValueError:
        end = now
    finally:
        end = end.replace(hour=23, minute=59)

    if start > end:
        start = end.replace(hour=0, minute=0)

    return (start, end)


def retrieve_group_items(request, queryset):
    if request.user.pi is None:
        return queryset.filter(user=request.user)

    return queryset.filter(user__pi=request.user.pi)


def transliterate_name(name):
    """
    Transliterate a name the same way dissectBCL's `umlautDestroyer` does when
    it turns a Parkour project/PI name into an on-disk folder name (Illumina
    does this too: "Foertsch" -> "Fortsch"). Keep this in lockstep with
    dissectBCL's `dissectBCL.misc.umlautDestroyer` - anywhere Parkour hands a
    name to dissectBCL/BigRedButton for matching against a filesystem path
    (e.g. `internal_pis`) must use this exact transformation, or an accented/
    spaced name (e.g. PI "Cissé", "AlHaj Abed") will never match the
    already-transliterated folder-derived token and silently fall through to
    external/default handling.
    """
    replacements = {
        "ü": "u",
        "é": "e",
        "è": "e",
        "á": "a",
        "à": "a",
        "Ü": "U",
        "ä": "a",
        "Ä": "A",
        "ö": "o",
        "Ö": "O",
        "ß": "ss",
        "'": "",
    }
    for src, dst in replacements.items():
        name = name.replace(src, dst)
    return name.replace(" ", "")


def cast_index_number(index_number):
    """convert "0004v3" or "0004V3" to "0004" and so on"""
    return (
        int(index_number.lower().split("v")[0])
        if "v" in index_number.lower()
        else int(index_number)
    )
