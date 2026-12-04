from common.admin import ArchivedFilter
from common.utils import set_archived
from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import (
    FixedCosts,
    LibraryPreparationCosts,
    SequencingCosts,
)


class ArchiveActionsMixin:
    """Archive/un-archive actions. Each change is a history row, so invoices
    of flowcells dated before the archiving keep the price in force then."""

    actions = ("mark_as_archived", "mark_as_non_archived")

    @admin.action(description="Mark as archived")
    def mark_as_archived(self, request, queryset):
        set_archived(queryset, True)

    @admin.action(description="Mark as non-archived")
    def mark_as_non_archived(self, request, queryset):
        set_archived(queryset, False)


@admin.register(FixedCosts)
class FixedCostsAdmin(ArchiveActionsMixin, SimpleHistoryAdmin):
    list_display = ("sequencer", "price_amount", "archived")
    list_filter = (ArchivedFilter,)


@admin.register(LibraryPreparationCosts)
class LibraryPreparationCostsAdmin(ArchiveActionsMixin, SimpleHistoryAdmin):
    search_fields = (
        "library_protocol__name",
        "price",
    )
    list_display = ("library_protocol", "price_amount", "archived")
    list_filter = (ArchivedFilter,)


@admin.register(SequencingCosts)
class SequencingCostsAdmin(ArchiveActionsMixin, SimpleHistoryAdmin):
    search_fields = (
        "sequencer__name",
        "read_length__name",
        "price",
    )
    list_display = ("sequencer", "read_length", "price_amount", "archived")
    list_filter = ("sequencer", "read_length", ArchivedFilter)
