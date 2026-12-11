import itertools
import re

from common.models import CostUnit, DateTimeMixin
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.validators import RegexValidator
from django.db import models
from library.models import Library
from sample.models import Sample
from django.utils.dateparse import parse_datetime
from simple_history.models import HistoricalRecords

DEFAULT_FILE_TYPE = "Other"
FILE_TYPE_MAX_LENGTH = 100
FILE_TYPE_PATTERN = r"^[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*$"
FILE_TYPE_REGEX = re.compile(FILE_TYPE_PATTERN)
file_type_validator = RegexValidator(
    regex=FILE_TYPE_PATTERN,
    message=(
        "Use letters and numbers separated by single underscores; spaces are not "
        "allowed."
    ),
)


def is_valid_file_type(value):
    return (
        isinstance(value, str)
        and len(value) <= FILE_TYPE_MAX_LENGTH
        and bool(FILE_TYPE_REGEX.fullmatch(value))
    )


def get_sentinel_user():
    return get_user_model().objects.get_or_create(username="deleted")[0]


def filepaths_default():
    return []


def metapaths_default():
    return {"nothing": None}


def approval_default():
    return {
        "TIMESTAMP": None,
        "TOKEN": None,
        "REMOTE_ADDR": None,
        "REMOTE_PORT": None,
        "HTTP_USER_AGENT": None,
        "HTTP_ACCEPT": None,
        "HTTP_ACCEPT_ENCODING": None,
        "HTTP_ACCEPT_LANGUAGE": None,
        "HTTP_FORWARDED": None,
        "HTTP_X_FORWARDED_FOR": None,
    }


class FileRequest(models.Model):
    name = models.CharField("Name", max_length=200)
    file = models.FileField(upload_to="request_files/%Y/%m/%d/")
    file_type = models.CharField(
        "File Type",
        max_length=FILE_TYPE_MAX_LENGTH,
        default=DEFAULT_FILE_TYPE,
        validators=[file_type_validator],
    )

    # Provenance. Empty on files uploaded before the history existed.
    sha256 = models.CharField("SHA-256", max_length=64, blank=True, default="")
    size = models.BigIntegerField("Size (bytes)", null=True, blank=True)
    content_type = models.CharField(max_length=255, blank=True, default="")
    uploaded_at = models.DateTimeField(null=True, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    upload_meta = models.JSONField(default=dict, blank=True)
    # The version this file replaced (same name and type, re-uploaded).
    replaces = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="replaced_by",
    )
    # Set when the file left the request after approval: kept, not deleted.
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    archive_meta = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.name


class FileRequestDeletion(models.Model):
    """Log of attachments hard-deleted while their request was still a draft."""

    request = models.ForeignKey(
        "Request", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    request_name = models.CharField(max_length=100, blank=True, default="")
    name = models.CharField("File name", max_length=200)
    stored_path = models.CharField(max_length=500, blank=True, default="")
    file_type = models.CharField(max_length=FILE_TYPE_MAX_LENGTH, blank=True)
    sha256 = models.CharField("SHA-256", max_length=64, blank=True, default="")
    size = models.BigIntegerField(null=True, blank=True)
    content_type = models.CharField(max_length=255, blank=True, default="")
    uploaded_at = models.DateTimeField(null=True, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    upload_meta = models.JSONField(default=dict, blank=True)
    deleted_at = models.DateTimeField(auto_now_add=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    delete_meta = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-deleted_at"]

    def __str__(self):
        return f"{self.name} ({self.sha256[:12]})"


class Request(DateTimeMixin):
    name = models.CharField("Name", max_length=100, blank=True)
    description = models.TextField(
        verbose_name="Description",
        default="Empty",
    )
    change_ownership_reason = models.TextField(
        verbose_name="Change Ownership Comment",
        blank=True,
        default="",
    )
    related_requests = models.ManyToManyField(
        "self",
        blank=True,
        symmetrical=False,
        related_name="related_to_requests",
    )
    token = models.CharField("Token", max_length=50, blank=True, null=True, unique=True)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="User",
        on_delete=models.SET(get_sentinel_user),
    )

    cost_unit = models.ForeignKey(
        CostUnit,
        verbose_name="Cost Unit",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )

    libraries = models.ManyToManyField(
        Library,
        related_name="request",
        blank=True,
    )

    samples = models.ManyToManyField(
        Sample,
        related_name="request",
        blank=True,
    )

    files = models.ManyToManyField(
        FileRequest,
        related_name="request",
        blank=True,
    )

    deep_seq_request = models.FileField(
        verbose_name="Deep Sequencing Request",
        upload_to="deep_sequencing_requests/%Y/%m/%d/",
        blank=True,
        null=True,
    )

    samples_submitted = models.BooleanField(
        verbose_name="Samples Submitted",
        default=False,
    )

    sequenced = models.BooleanField(
        verbose_name="Sequenced",
        default=False,
    )

    archived = models.BooleanField("Archived", default=False)

    history = HistoricalRecords(inherit=True, m2m_fields=[related_requests])

    filepaths = models.JSONField(null=False, default=filepaths_default)

    metapaths = models.JSONField(null=False, default=metapaths_default)
    approval = models.JSONField(null=False, default=approval_default)

    submitted_at = models.DateTimeField(
        "Submitted At",
        null=True,
        blank=True,
        help_text="Timestamp of the first record reaching Submitted (status 1)",
    )

    def __str__(self):
        return self.name

    @property
    def display_date(self):
        """Latest available request date: submission > approval > creation.

        Mirrors the Date column of complete_*_data_mv (common/sql.py).
        """
        if self.submitted_at:
            return self.submitted_at
        raw = (self.approval or {}).get("TIMESTAMP")
        try:
            approved = parse_datetime(raw) if isinstance(raw, str) else None
        except ValueError:
            approved = None
        return approved or self.create_time

    @property
    def records(self):
        return list(itertools.chain(self.samples.all(), self.libraries.all()))

    @property
    def total_sequencing_depth(self):
        return sum(x.sequencing_depth for x in self.records)

    @property
    def total_records_count(self):
        return len(self.records)

    @property
    def statuses(self):
        return [x.status for x in self.records]

    def save(self, *args, **kwargs):
        created = self.pk is None
        super().save(*args, **kwargs)

        if created:
            # Set name after getting an id
            self.name = f"{self.id}_{self.user.last_name}"
            if self.user.pi:
                self.name += "_" + self.user.pi.name
            self.save()

    def delete(self, *args, **kwargs):
        # Delete all libraries and samples
        self.libraries.all().delete()
        self.samples.all().delete()

        # Delete all files
        self.files.all().delete()

        super().delete(*args, **kwargs)
