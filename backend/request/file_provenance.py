"""Provenance of request attachments: checksums, who/when/from where, history.

Rules:
- Every upload records its SHA-256, size and a snapshot of the HTTP request.
- While a request is a draft (all its libraries and samples at status 0) a file
  taken off the request is hard-deleted, and the deletion is logged.
- After approval a file taken off the request is archived, never deleted: it
  stays attached to the request (so the same access rules apply) but is hidden
  from the current file list and shown in the file history.
"""

import hashlib
import logging

from django.conf import settings
from django.db import transaction
from django.utils import dateformat, timezone

from .models import FileRequest, FileRequestDeletion

logger = logging.getLogger(__name__)

# Headers kept as they come, besides the user and the connection details.
_HEADERS = (
    "user-agent",
    "accept",
    "accept-encoding",
    "accept-language",
    "referer",
    "origin",
    "host",
    "forwarded",
    "x-forwarded-for",
    "x-forwarded-proto",
    "x-real-ip",
    "sec-ch-ua",
    "sec-ch-ua-mobile",
    "sec-ch-ua-platform",
    "sec-fetch-site",
    "sec-fetch-mode",
    "sec-fetch-dest",
    "dnt",
)


def capture_meta(request):
    """Snapshot of a (logged in) HTTP request, to trace who did what from where."""
    user = getattr(request, "user", None)
    meta = {
        "TIMESTAMP": dateformat.format(timezone.now(), "c"),
        "REMOTE_ADDR": request.META.get("REMOTE_ADDR"),
        "REMOTE_PORT": request.META.get("REMOTE_PORT"),
        "METHOD": request.method,
        "PATH": request.path,
        "SCHEME": request.scheme,
    }
    for header in _HEADERS:
        meta["HTTP_" + header.upper().replace("-", "_")] = request.headers.get(header)
    if user is not None and user.is_authenticated:
        meta["USER"] = {
            "id": user.pk,
            "username": user.get_username(),
            "email": user.email,
            "full_name": getattr(user, "full_name", ""),
            "is_staff": user.is_staff,
            "pi_id": getattr(user, "pi_id", None),
        }
    # Only a hash of the session, enough to tell two sessions apart.
    session_key = getattr(getattr(request, "session", None), "session_key", None)
    if session_key:
        meta["SESSION_SHA256"] = hashlib.sha256(session_key.encode()).hexdigest()
    return meta


def sha256_of_stream(chunks):
    digest = hashlib.sha256()
    for chunk in chunks:
        digest.update(chunk)
    return digest.hexdigest()


def sha256_of_file(file_request):
    """Checksum of the stored file; None if it is gone."""
    try:
        with file_request.file.open("rb") as fh:
            return sha256_of_stream(iter(lambda: fh.read(1024 * 1024), b""))
    except (OSError, ValueError):
        return None


def new_file_request(uploaded, file_type, request):
    """Create a FileRequest from an uploaded file with its provenance."""
    sha256 = sha256_of_stream(uploaded.chunks())
    uploaded.seek(0)
    file_request = FileRequest(
        name=uploaded.name,
        file=uploaded,
        file_type=file_type,
        sha256=sha256,
        size=uploaded.size,
        content_type=getattr(uploaded, "content_type", "") or "",
        uploaded_at=timezone.now(),
        uploaded_by=request.user,
        upload_meta=capture_meta(request),
    )
    file_request.save()
    return file_request


def is_draft(request_obj):
    """True until the request is approved (all its records are still at 0)."""
    return all(status == 0 for status in request_obj.statuses)


def hard_delete(file_request, request_obj, request):
    """Remove the file from the database and the disk, and log it."""
    sha256 = file_request.sha256 or sha256_of_file(file_request) or ""
    stored_path = file_request.file.name
    try:
        size = (
            file_request.size
            if file_request.size is not None
            else (file_request.file.size)
        )
    except (OSError, ValueError):
        size = None
    FileRequestDeletion.objects.create(
        request=request_obj,
        request_name=request_obj.name,
        name=file_request.name,
        stored_path=stored_path,
        file_type=file_request.file_type,
        sha256=sha256,
        size=size,
        content_type=file_request.content_type,
        uploaded_at=file_request.uploaded_at,
        uploaded_by=file_request.uploaded_by,
        upload_meta=file_request.upload_meta,
        deleted_by=request.user,
        delete_meta=capture_meta(request),
    )
    logger.info(
        "Hard-deleted attachment %r (sha256 %s) of request %s by user %s",
        file_request.name,
        sha256,
        request_obj.pk,
        request.user.pk,
    )
    # The disk file goes only once the database change is committed.
    storage, name = file_request.file.storage, file_request.file.name
    file_request.delete()
    if name:
        transaction.on_commit(lambda: storage.delete(name))


def archive(file_request, request, replaced_by=None):
    """Keep the file as an old version; the caller keeps it attached."""
    if not file_request.sha256:
        file_request.sha256 = sha256_of_file(file_request) or ""
    file_request.archived_at = timezone.now()
    file_request.archived_by = request.user
    file_request.archive_meta = capture_meta(request)
    file_request.save(
        update_fields=["sha256", "archived_at", "archived_by", "archive_meta"]
    )
    if replaced_by is not None:
        replaced_by.replaces = file_request
        replaced_by.save(update_fields=["replaces"])


def _person(user):
    return (getattr(user, "full_name", "") or user.get_username()) if user else ""


def file_history_entry(file_request):
    """An archived version, as shown in the file history (no request metadata)."""
    successor = next(iter(file_request.replaced_by.all()), None)
    return {
        "pk": file_request.pk,
        "name": file_request.name,
        "file_type": file_request.file_type,
        "size": file_request.size,
        "sha256": file_request.sha256,
        "path": settings.MEDIA_URL + file_request.file.name,
        "uploaded_at": file_request.uploaded_at,
        "uploaded_by": _person(file_request.uploaded_by),
        "archived_at": file_request.archived_at,
        "archived_by": _person(file_request.archived_by),
        "replaced_by": successor.pk if successor else None,
    }


def deletion_entry(deletion):
    return {
        "pk": deletion.pk,
        "name": deletion.name,
        "file_type": deletion.file_type,
        "size": deletion.size,
        "sha256": deletion.sha256,
        "uploaded_at": deletion.uploaded_at,
        "uploaded_by": _person(deletion.uploaded_by),
        "deleted_at": deletion.deleted_at,
        "deleted_by": _person(deletion.deleted_by),
    }
