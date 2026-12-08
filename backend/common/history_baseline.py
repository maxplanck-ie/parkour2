"""Baseline rows for simple_history.

An object that has no history row at all (it predates history tracking, or was created by
queryset.update()/bulk_create/fixtures) gets its FIRST row only at its first change, and that row
holds the NEW values: the old ones are recorded nowhere, the history page shows no change, and
anything that reads "the value on date X" (invoicing's PriceBook) uses the new values for every
earlier date. A baseline row holds the values as they are now, so the first change is recorded
against it.

The functions work on real models and on the frozen models of a migration: pass an `apps`
registry or a (model, historical model) pair. Postgres only (DISTINCT ON), like the project.

What cannot be repaired here, only reported:
- starts_with_change: objects whose earliest history row is a change. The state before it was
  never recorded, so no row can be written without inventing data (backups or old price lists
  are the only source).
- drift: objects whose current values differ from their latest history row, because something
  changed them without history (queryset.update()). Not written: it is a policy choice.
Many-to-many history (m2m_fields) is not seeded: the baseline row has no m2m rows, so the first
change shows the existing members as added.
"""

BASELINE_REASON = "Baseline: state before history tracking"


def history_pairs(apps):
    """(model, historical model) for every model of `apps` that keeps a simple_history table."""
    for model in apps.get_models():
        try:
            historical = apps.get_model(
                model._meta.app_label, f"Historical{model.__name__}"
            )
        except LookupError:
            continue
        yield model, historical


def _fields(model, historical):
    """Attnames the historical model copies (excluded_fields, e.g. a password, are not there)."""
    kept = {f.attname for f in historical._meta.concrete_fields}
    return [f.attname for f in model._meta.concrete_fields if f.attname in kept]


def _missing(model, historical):
    pk = model._meta.pk.attname
    return model._base_manager.exclude(**{f"{pk}__in": historical.objects.values(pk)})


def _latest_rows(model, historical, fields):
    pk = model._meta.pk.attname
    return (
        historical.objects.order_by(pk, "-history_date", "-history_id")
        .distinct(pk)
        .values("history_type", *fields)
    )


def history_gaps(model, historical):
    """Read-only counts: {"no_history", "starts_with_change", "drift"}."""
    pk = model._meta.pk.attname
    fields = _fields(model, historical)
    earliest = (
        historical.objects.order_by(pk, "history_date", "history_id")
        .distinct(pk)
        .values_list("history_type", flat=True)
    )
    current = {row[pk]: row for row in model._base_manager.values(*fields)}
    drift = sum(
        1
        for row in _latest_rows(model, historical, fields).iterator()
        if row["history_type"] != "-"
        and row[pk] in current
        and any(current[row[pk]][f] != row[f] for f in fields)
    )
    return {
        "no_history": _missing(model, historical).count(),
        "starts_with_change": sum(1 for t in earliest.iterator() if t == "~"),
        "drift": drift,
    }


def seed_baseline(model, historical, *, now, batch_size=500):
    """Write a baseline row for every object without history. Returns how many."""
    fields = _fields(model, historical)
    created, batch = 0, []
    for obj in _missing(model, historical).iterator(chunk_size=batch_size):
        batch.append(
            historical(
                **{name: getattr(obj, name) for name in fields},
                history_date=now,
                history_type="+",
                history_change_reason=BASELINE_REASON,
            )
        )
        if len(batch) >= batch_size:
            historical.objects.bulk_create(batch)
            created, batch = created + len(batch), []
    if batch:
        historical.objects.bulk_create(batch)
        created += len(batch)
    return created
