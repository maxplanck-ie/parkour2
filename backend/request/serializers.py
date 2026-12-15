from django.conf import settings
from django.db import transaction
from rest_framework.exceptions import ValidationError
from rest_framework.serializers import ModelSerializer, SerializerMethodField

from .file_provenance import archive, hard_delete, is_draft
from .models import FileRequest, Request, is_valid_file_type


class RequestSerializer(ModelSerializer):
    user_full_name = SerializerMethodField()
    restrict_permissions = SerializerMethodField()
    deep_seq_request_name = SerializerMethodField()
    deep_seq_request_path = SerializerMethodField()
    completed = SerializerMethodField()
    files = SerializerMethodField()
    number_of_samples = SerializerMethodField()

    class Meta:
        model = Request
        fields = (
            "pk",
            "name",
            "user",
            "user_full_name",
            "create_time",
            "cost_unit",
            "description",
            "change_ownership_reason",
            "related_requests",
            "total_sequencing_depth",
            "restrict_permissions",
            "completed",
            "deep_seq_request_name",
            "deep_seq_request_path",
            "files",
            "sequenced",
            "number_of_samples",
            "filepaths",
            "metapaths",
        )

    def get_user_full_name(self, obj):
        return obj.user.full_name

    def get_number_of_samples(self, obj):
        return len(obj.statuses)

    def get_restrict_permissions(self, obj):
        """
        Don't allow the users to modify the requests and libraries/samples
        if they have reached status 1 or higher (or failed).
        """
        return True if not obj.user.is_staff and obj.statuses.count(0) == 0 else False

    def get_completed(self, obj):
        """Return True if request's libraries and samples are sequenced."""
        return obj.statuses.count(6) > 0

    def get_deep_seq_request_name(self, obj):
        return obj.deep_seq_request.name.split("/")[-1] if obj.deep_seq_request else ""

    def get_deep_seq_request_path(self, obj):
        return (
            settings.MEDIA_URL + obj.deep_seq_request.name
            if obj.deep_seq_request
            else ""
        )

    def get_files(self, obj):
        def safe_file_size(file_field):
            if not file_field:
                return None
            try:
                return file_field.size
            except (OSError, ValueError):
                return None

        files = [
            {
                "pk": file.pk,
                "name": file.name.split("/")[-1],
                "size": safe_file_size(file.file),
                "path": settings.MEDIA_URL + file.file.name,
                "file_type": file.file_type,
            }
            for file in obj.files.all()
            if file.archived_at is None
        ]
        return files

    def to_internal_value(self, data):
        internal_value = super().to_internal_value(data)

        records = data.get("records", [])
        if not records:
            raise ValidationError(
                {
                    "records": ["No libraries or samples are provided."],
                }
            )

        files = data.get("files", [])
        file_types = data.get("file_types", {})
        if not isinstance(file_types, dict):
            raise ValidationError(
                {"file_types": ["File types must be supplied as an object."]}
            )

        normalised_file_types = {}
        selected_file_ids = {str(file_id) for file_id in files}
        for file_id, file_type in file_types.items():
            file_id = str(file_id)
            file_type = str(file_type or "").strip()
            if file_id not in selected_file_ids:
                raise ValidationError(
                    {"file_types": [f"File {file_id} is not attached to this request."]}
                )
            if not is_valid_file_type(file_type):
                raise ValidationError(
                    {
                        "file_types": [
                            (
                                f"Invalid file type for file {file_id}. Use at most 100 "
                                "letters and numbers separated by single underscores."
                            )
                        ]
                    }
                )
            normalised_file_types[file_id] = file_type

        libraries = []
        samples = []
        for obj in records:
            if obj["record_type"] == "Library":
                libraries.append(int(obj["pk"]))
            elif obj["record_type"] == "Sample":
                samples.append(int(obj["pk"]))

        self._reject_attached_elsewhere(
            Request.libraries.through, "library_id", libraries, "records"
        )
        self._reject_attached_elsewhere(
            Request.samples.through, "sample_id", samples, "records"
        )
        self._reject_unowned_records(Request.libraries.field.related_model, libraries)
        self._reject_unowned_records(Request.samples.field.related_model, samples)
        try:
            file_ids = [int(file_id) for file_id in files]
        except (TypeError, ValueError):
            raise ValidationError({"files": ["File ids must be integers."]})
        self._reject_attached_elsewhere(
            Request.files.through, "filerequest_id", file_ids, "files"
        )

        internal_value.update(
            {
                "libraries": libraries,
                "samples": samples,
                "files": files,
                "_file_types": normalised_file_types,
            }
        )

        return internal_value

    def _reject_attached_elsewhere(self, through, field, ids, key):
        """Libraries, samples and files may only be attached to one request.

        Without this, anyone could attach another user's records (and then read,
        edit or delete them through their own request) by guessing their pks.
        """
        taken = through.objects.filter(**{f"{field}__in": ids})
        if self.instance is not None:
            taken = taken.exclude(request_id=self.instance.pk)
        if taken.exists():
            raise ValidationError(
                {key: ["Some selected items already belong to another request."]}
            )

    def _reject_unowned_records(self, model, ids):
        """A record not yet attached to any request can only be attached by the
        user who created it (or by staff). Records without a creator (created
        before the field existed) are staff-only."""
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or user.is_staff or not ids:
            return
        unowned = model.objects.filter(pk__in=ids, request__isnull=True).exclude(
            created_by=user
        )
        if unowned.exists():
            raise ValidationError(
                {"records": ["Some selected items were created by someone else."]}
            )

    @staticmethod
    def _apply_file_types(instance, file_types):
        attached_files = {
            str(file_obj.pk): file_obj
            for file_obj in instance.files.filter(archived_at__isnull=True)
        }
        for file_id, file_type in file_types.items():
            file_obj = attached_files.get(str(file_id))
            if file_obj and file_obj.file_type != file_type:
                file_obj.file_type = file_type
                file_obj.save(update_fields=["file_type"])

    def create(self, validated_data):
        file_types = validated_data.pop("_file_types", {})
        instance = super().create(validated_data)
        self._apply_file_types(instance, file_types)
        return instance

    @transaction.atomic
    def update(self, instance, validated_data):
        file_types = validated_data.pop("_file_types", {})
        # archive() and hard_delete() record who did it: the request is required.
        request = self.context["request"]
        all_files = list(instance.files.all())
        old_files = [f for f in all_files if f.archived_at is None]
        archived_files = [f for f in all_files if f.archived_at is not None]
        draft = is_draft(instance)
        instance.files.clear()

        # Update the request with new values
        instance = super().update(instance, validated_data)
        # Old versions stay attached, so access to them follows the request.
        instance.files.add(*archived_files)

        current = list(instance.files.filter(archived_at__isnull=True))
        removed = [f for f in old_files if f not in current]
        added = [f for f in current if f not in old_files]
        for file in removed:
            if draft:
                hard_delete(file, instance, request)
                continue
            # A new file with the same name and type is a new version of it.
            successor = next(
                (
                    a
                    for a in added
                    if a.replaces_id is None
                    and a.name == file.name
                    and a.file_type == file.file_type
                ),
                None,
            )
            archive(file, request, replaced_by=successor)
            instance.files.add(file)

        self._apply_file_types(instance, file_types)
        return instance


class RequestFileSerializer(ModelSerializer):
    size = SerializerMethodField()
    path = SerializerMethodField()

    class Meta:
        model = FileRequest
        fields = ("id", "name", "size", "path", "file_type")

    def get_size(self, obj):
        return obj.file.size

    def get_path(self, obj):
        return settings.MEDIA_URL + obj.file.name
