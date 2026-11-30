from authtools.models import AbstractEmailUser
from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords


attachment_file_type_validator = RegexValidator(
    r"^[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*$",
    "Use letters and numbers separated by single underscores; spaces are not allowed.",
)


def get_deleted_org():
    return Organization.objects.get_or_create(name="deleted ORG")[0]


def get_deleted_pi():
    return PrincipalInvestigator.objects.get_or_create(name="deleted PI")[0]


class Organization(models.Model):
    name = models.CharField("Name", max_length=100)
    archived = models.BooleanField("Archived", default=False)
    history = HistoricalRecords()

    def __str__(self):
        return self.name


class PrincipalInvestigator(models.Model):
    name = models.CharField("Name", max_length=100)
    organization = models.ForeignKey(
        Organization, on_delete=models.SET(get_deleted_org)
    )
    email = models.EmailField("E-Mail Address", default="Unset")
    deliver_to = models.CharField(
        "Delivery directory",
        max_length=100,
        blank=True,
        default="",
        validators=[
            RegexValidator(
                r"^[a-z]+$",
                "Only lowercase a-z characters are allowed, or leave empty.",
            )
        ],
        help_text=(
            "IT filesystem directory token to deliver to when it differs from "
            "the PI name (e.g. 'cisse' for PI 'Cissé'). Leave empty to use the "
            "PI name."
        ),
    )
    delegate_users = models.ManyToManyField(
        "common.User",
        verbose_name="Approval delegates",
        related_name="delegate_for_pis",
        blank=True,
        help_text=(
            "Master (PI) accounts under this PI that also receive the request "
            "approval e-mails. Set by an admin."
        ),
    )
    archived = models.BooleanField("Archived", default=False)
    history = HistoricalRecords(m2m_fields=["delegate_users"])

    class Meta:
        verbose_name = "Principal Investigator"
        verbose_name_plural = "Principal Investigators"
        ordering = ["organization__name", "name"]

    def __str__(self):
        return f"{self.name} ({self.organization.name})"


class CostUnit(models.Model):
    name = models.CharField("Name", max_length=100)
    archived = models.BooleanField("Archived", default=False)
    history = HistoricalRecords()
    pi = models.ForeignKey(
        PrincipalInvestigator,
        verbose_name="Principal Investigator",
        on_delete=models.SET(get_deleted_pi),
    )

    class Meta:
        verbose_name = "Cost Unit"
        verbose_name_plural = "Cost Units"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.pi.organization.name}: {self.pi.name})"


class AttachmentFileType(models.Model):
    name = models.CharField(
        "Name",
        max_length=100,
        unique=True,
        validators=[attachment_file_type_validator],
        help_text="Use letters and numbers separated by single underscores.",
    )
    archived = models.BooleanField("Archived", default=False)
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Attachment File Type"
        verbose_name_plural = "Attachment File Types"
        ordering = ["name"]

    def __str__(self):
        return self.name


class User(AbstractEmailUser):
    history = HistoricalRecords(
        m2m_fields=["cost_unit"],
        excluded_fields=["password", "last_login"],
    )

    first_name = models.CharField("First name", max_length=50)
    last_name = models.CharField("Last name", max_length=50)
    phone = models.CharField("Phone", max_length=50, null=True, blank=True)

    organization = models.ForeignKey(
        Organization,
        verbose_name="Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    pi = models.ForeignKey(
        PrincipalInvestigator,
        verbose_name="Principal Investigator",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    is_pi = models.BooleanField("PI Account", default=False)

    cost_unit = models.ManyToManyField(
        CostUnit,
        verbose_name="Cost Unit",
        blank=True,
    )

    class Meta:
        db_table = "auth_user"
        ordering = ["last_name", "first_name"]

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def facility(self):
        if self.pi is None:
            membership = None
        elif self.pi.name == settings.BIOINFO:
            membership = "Bioinfo"
        elif self.pi.name == settings.DEEPSEQ:
            membership = "DeepSeq"
        else:
            membership = None
        return membership

    @property
    def paperless_approval(self):
        """
        Deprecated. Paperless approval is the only way from now on.
        """
        return True

    def __str__(self):
        this_user_email = self.email
        if not '"' in this_user_email:
            # email addresses are valid with more than one 'at' symbol, only if enquoted,
            # we avoid the following in such cases. See: https://stackoverflow.com/a/12355882
            if this_user_email.split("@")[1] == settings.SERVER_EMAIL.split("@")[1]:
                this_user_email = this_user_email.split("@")[0] + "@~"
        if self.phone is not None:
            this_user = (
                f"{self.first_name} {self.last_name} ({self.phone} | {this_user_email})"
            )
        else:
            this_user = f"{self.first_name} {self.last_name} ({this_user_email})"
        return this_user


class Duty(models.Model):
    main_name = models.ForeignKey(
        User,
        on_delete=models.deletion.CASCADE,
        related_name="main_name",
        verbose_name="Responsible Person",
    )
    backup_name = models.ForeignKey(
        User,
        on_delete=models.deletion.CASCADE,
        related_name="backup_name",
        verbose_name="Backup Person",
        null=True,
        blank=True,
    )
    start_date = models.DateTimeField(
        "Start Date",
        default=timezone.now,
    )
    end_date = models.DateTimeField(
        "End Date",
        null=True,
        blank=True,
    )
    platform = models.CharField(
        "Platform",
        choices=[("short", "Short"), ("long", "Long"), ("shortlong", "Short + Long")],
        default="short",
        max_length=15,
    )
    comment = models.TextField(
        "Comment",
        max_length=2500,
        null=True,
        blank=True,
    )
    archived = models.BooleanField("Archived", default=False)
    history = HistoricalRecords()

    class Meta:
        db_table = "duty"
        verbose_name = "Duty"
        verbose_name_plural = "Duties"
        ordering = ["end_date", "start_date"]


class DateTimeMixin(models.Model):
    create_time = models.DateTimeField("Create Time", auto_now_add=True)
    update_time = models.DateTimeField("Update Time", auto_now=True)

    class Meta:
        abstract = True


class LibrariesAndSamplesTemplate(models.Model):
    name = models.CharField("File Name", max_length=200)
    file = models.FileField(upload_to="templates/libraries_and_samples/")
    uploaded_at = models.DateTimeField("Uploaded At", auto_now_add=True)
    history = HistoricalRecords()

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Libraries & Samples Template"
        verbose_name_plural = "Templates ➜ Libraries & Samples"


class IncomingLibrariesSamplesTemplate(models.Model):
    name = models.CharField("File Name", max_length=200)
    file = models.FileField(upload_to="templates/incoming_libraries_samples/")
    uploaded_at = models.DateTimeField("Uploaded At", auto_now_add=True)
    history = HistoricalRecords()

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Incoming Libraries/Samples Template"
        verbose_name_plural = "Templates ➜ Incoming Libraries/Samples"


class LibraryPreparationTemplate(models.Model):
    name = models.CharField("File Name", max_length=200)
    file = models.FileField(upload_to="templates/library_preparation/")
    uploaded_at = models.DateTimeField("Uploaded At", auto_now_add=True)
    history = HistoricalRecords()

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Library Preparation Template"
        verbose_name_plural = "Templates ➜ Library Preparation"


class PoolingTemplate(models.Model):
    name = models.CharField("File Name", max_length=200)
    file = models.FileField(upload_to="templates/pooling/")
    uploaded_at = models.DateTimeField("Uploaded At", auto_now_add=True)
    history = HistoricalRecords()

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Pooling Template"
        verbose_name_plural = "Templates ➜ Pooling"


class LoadFlowcellsTemplate(models.Model):
    name = models.CharField("File Name", max_length=200)
    file = models.FileField(upload_to="templates/load_flowcells/")
    uploaded_at = models.DateTimeField("Uploaded At", auto_now_add=True)
    history = HistoricalRecords()

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Load Flowcells Template"
        verbose_name_plural = "Templates -> Load Flowcells"


class RunStatisticsTemplate(models.Model):
    name = models.CharField("File Name", max_length=200)
    file = models.FileField(upload_to="templates/run_statistics/")
    uploaded_at = models.DateTimeField("Uploaded At", auto_now_add=True)
    history = HistoricalRecords()

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Runs Statistics Template"
        verbose_name_plural = "Templates -> Runs Statistics"


class SequencesStatisticsTemplate(models.Model):
    name = models.CharField("File Name", max_length=200)
    file = models.FileField(upload_to="templates/sequences_statistics/")
    uploaded_at = models.DateTimeField("Uploaded At", auto_now_add=True)
    history = HistoricalRecords()

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Sequenced Samples Statistics Template"
        verbose_name_plural = "Templates -> Sequenced Samples Statistics"


class InvoicingTemplate(models.Model):
    name = models.CharField("File Name", max_length=200)
    file = models.FileField(upload_to="templates/invoicing/")
    uploaded_at = models.DateTimeField("Uploaded At", auto_now_add=True)
    history = HistoricalRecords()

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Invoicing Template"
        verbose_name_plural = "Templates -> Invoicing"


class BgSmokeTest(models.Model):
    """Throwaway model for blue/green migration testing; never referenced by code."""

    note = models.CharField(max_length=100, default="")
    created = models.DateTimeField(auto_now_add=True)
