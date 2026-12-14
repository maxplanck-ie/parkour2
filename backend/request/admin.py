from common.admin import ArchivedFilter
from common.utils import set_archived
from django.contrib import admin
from django_admin_listfilter_dropdown.filters import RelatedDropdownFilter
from request.models import FileRequest, FileRequestDeletion, Request
from simple_history.admin import SimpleHistoryAdmin


@admin.register(FileRequest)
class FileRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "file_type", "file", "sha256", "archived_at")
    list_editable = ("file_type",)
    search_fields = ("name", "file_type", "file", "sha256")
    list_filter = ("file_type",)
    ordering = ("-id",)
    # The audit trail must not be editable.
    readonly_fields = (
        "file",
        "sha256",
        "size",
        "content_type",
        "uploaded_at",
        "uploaded_by",
        "upload_meta",
        "replaces",
        "archived_at",
        "archived_by",
        "archive_meta",
    )


@admin.register(FileRequestDeletion)
class FileRequestDeletionAdmin(admin.ModelAdmin):
    """Read-only log of hard-deleted attachments."""

    list_display = ("id", "name", "request_name", "sha256", "deleted_by", "deleted_at")
    search_fields = ("name", "request_name", "sha256")
    ordering = ("-deleted_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Request)
class RequestAdmin(SimpleHistoryAdmin):
    list_display = (
        "name",
        "user",
        "request_uploaded",
        "samples_submitted",
        "sequenced",
        "archived",
    )
    list_select_related = True

    search_fields = ("name", "user__first_name", "user__last_name", "user__email")

    filter_horizontal = (
        "libraries",
        "samples",
        "files",
    )

    list_filter = (("user", RelatedDropdownFilter), "sequenced", ArchivedFilter)

    actions = (
        "mark_as_archived",
        "mark_as_non_archived",
    )

    @admin.action(description="Mark as archived")
    def mark_as_archived(self, request, queryset):
        set_archived(queryset, True)

    @admin.action(description="Mark as non-archived")
    def mark_as_non_archived(self, request, queryset):
        set_archived(queryset, False)

    @admin.display(boolean=True)
    def request_uploaded(self, obj):
        return obj.deep_seq_request.name != ""
