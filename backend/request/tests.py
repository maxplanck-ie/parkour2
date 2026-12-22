import io
import json
import os
import re
import shutil
import tempfile
import zipfile
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from common.models import Organization, PrincipalInvestigator
from common.tests import BaseTestCase
from common.utils import get_random_name
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles.finders import find as find_static
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile

# from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from library.tests import create_library
from sample.tests import create_sample

from .serializers import RequestSerializer
from .views import RequestViewSet
from .models import FileRequest, FileRequestDeletion, Request, is_valid_file_type
from .submission_forms import (
    load_submission_forms,
    normalize_submission_form_name,
    submission_form_date,
    submission_form_is_new,
    submission_form_static_path,
)

User = get_user_model()


def create_request(user, save=True):
    request = Request(user=user, description=get_random_name())
    if save:
        request.save()
    return request


# Models


class TestRequestModel(TestCase):
    def setUp(self):
        self.org = Organization(name=get_random_name())
        self.org.save()

        self.pi = PrincipalInvestigator(
            name=get_random_name(),
            organization=self.org,
        )
        self.pi.save()

        self.user = User.objects.create_user(
            first_name="Foo",
            last_name="Bar",
            email="foo@bar.io",
            password="foo-foo",
            organization=self.org,
            pi=self.pi,
        )

    def test_create_request(self):
        request = create_request(self.user)
        self.assertEqual(str(request), request.name)
        self.assertEqual(
            request.name,
            "{}_{}_{}".format(
                request.pk,
                self.user.last_name,
                self.user.pi.name,
            ),
        )

    def test_delete_request(self):
        """
        Ensure all dependent libraries,
        samples and uploaded files are deleted, too.
        """
        request = Request(user=self.user)
        request.save()

        library = create_library(get_random_name())
        sample = create_sample(get_random_name())
        Library = library.__class__
        Sample = sample.__class__

        request.libraries.add(library)
        request.samples.add(sample)
        request.delete()

        # TODO: create and delete files

        self.assertEqual(Library.objects.filter(pk=library.pk).count(), 0)
        self.assertEqual(Sample.objects.filter(pk=sample.pk).count(), 0)

    def test_total_records_count(self):
        request = Request(user=self.user)
        request.save()

        library = create_library(get_random_name())
        sample = create_sample(get_random_name())

        request.libraries.add(library)
        request.samples.add(sample)

        request = Request.objects.get(pk=request.pk)
        self.assertEqual(request.total_records_count, 2)


class FileRequestTest(TestCase):
    def setUp(self):
        tmp_file = tempfile.NamedTemporaryFile()
        self.file = FileRequest(name="File", file=tmp_file)
        tmp_file.close()

    def test_file_name(self):
        self.assertTrue(isinstance(self.file, FileRequest))
        self.assertEqual(self.file.__str__(), self.file.name)

    def test_file_type_defaults_and_validation(self):
        self.assertEqual(self.file.file_type, "Other")
        self.assertTrue(is_valid_file_type("Custom_Quality_Report"))
        self.assertFalse(is_valid_file_type("Custom Quality Report"))
        self.assertFalse(is_valid_file_type("Custom__Quality_Report"))
        self.assertFalse(is_valid_file_type("A" * 101))


class RequestMilestoneSignalsTest(TestCase):
    def setUp(self):
        self.org = Organization(name=get_random_name())
        self.org.save()

        self.pi = PrincipalInvestigator(
            name=get_random_name(),
            organization=self.org,
        )
        self.pi.save()

        self.user = User.objects.create_user(
            first_name="Foo",
            last_name="Bar",
            email="foo@bar.io",
            password="foo-foo",
            organization=self.org,
            pi=self.pi,
        )

        self.request = Request(user=self.user)
        self.request.save()

        self.library = create_library(get_random_name())
        self.sample = create_sample(get_random_name())
        self.request.libraries.add(self.library)
        self.request.samples.add(self.sample)

    def test_submitted_timestamp_set_once(self):
        first_event_time = timezone.now()

        with patch("request.signals.timezone.now", return_value=first_event_time):
            self.library.status = 1
            self.library.save()

        self.request.refresh_from_db()
        self.assertEqual(self.request.submitted_at, first_event_time)

        later_event_time = first_event_time + timedelta(hours=1)
        with patch("request.signals.timezone.now", return_value=later_event_time):
            self.sample.status = 1
            self.sample.save()

        self.request.refresh_from_db()
        self.assertEqual(
            self.request.submitted_at,
            first_event_time,
            "Submitted milestone should only be set by the first record reaching status 1",
        )


class RequestRelatedRequestsHistoryTest(TestCase):
    def setUp(self):
        self.org = Organization(name=get_random_name())
        self.org.save()

        self.pi = PrincipalInvestigator(
            name=get_random_name(),
            organization=self.org,
        )
        self.pi.save()

        self.user = User.objects.create_user(
            first_name="Foo",
            last_name="Bar",
            email="foo-history@bar.io",
            password="foo-foo",
            organization=self.org,
            pi=self.pi,
        )

        self.request_a = create_request(self.user)
        self.request_b = create_request(self.user)

    def test_related_requests_add_appears_in_history(self):
        self.request_a.related_requests.add(self.request_b)

        newest, previous = self.request_a.history.all()[:2]
        delta = newest.diff_against(previous)

        self.assertIn("related_requests", delta.changed_fields)

    def test_related_requests_remove_appears_in_history(self):
        self.request_a.related_requests.add(self.request_b)
        self.request_a.related_requests.remove(self.request_b)

        newest, previous = self.request_a.history.all()[:2]
        delta = newest.diff_against(previous)

        self.assertIn("related_requests", delta.changed_fields)

    def test_target_request_add_appears_in_history(self):
        self.request_a.related_requests.add(self.request_b)

        newest, previous = self.request_b.history.all()[:2]
        delta = newest.diff_against(previous)

        self.assertIn("related_requests", delta.changed_fields)

    def test_target_request_remove_appears_in_history(self):
        self.request_a.related_requests.add(self.request_b)
        self.request_a.related_requests.remove(self.request_b)

        newest, previous = self.request_b.history.all()[:2]
        delta = newest.diff_against(previous)

        self.assertIn("related_requests", delta.changed_fields)


class TestApprovalFlow(BaseTestCase):
    """solicit_approval (email a PI a one-time link) and the ApproveViewSet
    endpoint that link points at (AllowAny -- the PI never logs in) are
    marked `# pragma: no cover` in request/views.py, but both are plain
    Django/DRF logic and fully testable without a browser."""

    def setUp(self):
        self.org = Organization(name=get_random_name())
        self.org.save()

        self.pi = PrincipalInvestigator(
            name=get_random_name(),
            organization=self.org,
            email="pi@test.io",
        )
        self.pi.save()

        self.owner = User.objects.create_user(
            first_name="Foo",
            last_name="Bar",
            email="owner@test.io",
            password="foo-foo",
            organization=self.org,
            pi=self.pi,
        )

        self.staff = self.create_user()
        self.login()

        self.request = create_request(self.owner)
        self.library = create_library(get_random_name(), status=0)
        self.request.libraries.add(self.library)

    def _solicit(self, **overrides):
        payload = {
            "subject": "Please approve",
            "message": "Kindly approve this request.",
            "include_records": "true",
        }
        payload.update(overrides)
        return self.client.post(
            f"/api/requests/{self.request.pk}/solicit_approval/", payload
        )

    def test_solicit_approval_emails_pi_and_sets_token(self):
        response = self._solicit()
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["error"], "")

        self.request.refresh_from_db()
        self.assertTrue(self.request.token)

        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertIn(self.pi.email, sent.to)
        html = sent.alternatives[0][0]
        self.assertIn(f"token={self.request.token}", html)
        self.assertIn(f"pk={self.request.id}", html)

    def _master(self, email, **kwargs):
        return User.objects.create_user(
            first_name="Mas",
            last_name="Ter",
            email=email,
            password="foo-foo",
            organization=self.org,
            pi=kwargs.pop("pi", self.pi),
            is_pi=kwargs.pop("is_pi", True),
            **kwargs,
        )

    def test_solicit_approval_also_emails_active_master_delegates(self):
        master = self._master("master@test.io")
        inactive = self._master("inactive@test.io", is_active=False)
        not_master = self._master("plain@test.io", is_pi=False)
        self.pi.delegate_users.add(master, inactive, not_master)

        self.assertTrue(self._solicit().json()["success"])

        sent = mail.outbox[0]
        self.assertIn(self.pi.email, sent.to)
        self.assertIn("master@test.io", sent.to)
        self.assertNotIn("inactive@test.io", sent.to)
        self.assertNotIn("plain@test.io", sent.to)

    def test_solicit_approval_skips_delegate_with_the_pi_email(self):
        same_person = self._master(self.pi.email.upper())
        other = self._master("master@test.io")
        self.pi.delegate_users.add(same_person, other)

        self.assertTrue(self._solicit().json()["success"])

        sent = mail.outbox[0]
        self.assertEqual([a.lower() for a in sent.to].count(self.pi.email.lower()), 1)
        self.assertIn("master@test.io", sent.to)

    def test_solicit_approval_rejects_pi_without_email_even_with_delegates(self):
        self.pi.email = "Unset"
        self.pi.save()
        self.pi.delegate_users.add(self._master("master@test.io"))

        with self.assertLogs("db", "ERROR"):
            response = self._solicit()
        self.assertFalse(response.json()["success"])
        self.assertEqual(len(mail.outbox), 0)

    def test_solicit_approval_rejects_archived_pi(self):
        self.pi.archived = True
        self.pi.save()

        with self.assertLogs("db", "ERROR"):
            response = self._solicit()
        body = response.json()
        self.assertFalse(body["success"])
        self.assertIn("no longer enrolled", body["error"])
        self.assertEqual(len(mail.outbox), 0)

    def test_solicit_approval_rejects_pi_without_email(self):
        self.pi.email = "Unset"
        self.pi.save()

        with self.assertLogs("db", "ERROR"):
            response = self._solicit()
        body = response.json()
        self.assertFalse(body["success"])
        self.assertIn("no e-mail address", body["error"])
        self.assertEqual(len(mail.outbox), 0)

    def test_solicit_approval_rejects_when_a_record_already_progressed(self):
        self.library.status = 1
        self.library.save()

        with self.assertLogs("db", "ERROR"):
            response = self._solicit()
        body = response.json()
        self.assertFalse(body["success"])
        self.assertIn("Not all records have status of zero", body["error"])
        self.assertEqual(len(mail.outbox), 0)

    def test_approve_this_valid_token_advances_status_and_emails_owner_and_pi(self):
        self._solicit()
        self.request.refresh_from_db()
        token = self.request.token

        response = self.client.get(
            "/api/approve/this/", {"pk": self.request.pk, "token": token}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/danke")

        self.library.refresh_from_db()
        self.assertEqual(self.library.status, 1)

        self.request.refresh_from_db()
        self.assertIsNone(self.request.token)
        self.assertEqual(self.request.approval["TOKEN"], token)

        # The solicitation email plus one approval-confirmation email each
        # to the owner and the PI (they have distinct addresses here).
        self.assertEqual(len(mail.outbox), 3)
        approval_recipients = {
            recipient for sent in mail.outbox[1:] for recipient in sent.to
        }
        self.assertIn(self.owner.email, approval_recipients)
        self.assertIn(self.pi.email, approval_recipients)

    def test_approve_this_wrong_token_shows_expired_page(self):
        self._solicit()

        with self.assertLogs("db", "ERROR"):
            response = self.client.get(
                "/api/approve/this/",
                {"pk": self.request.pk, "token": "not-the-token"},
            )
        self.assertEqual(response.status_code, 400)

        self.library.refresh_from_db()
        self.assertEqual(self.library.status, 0)

    def test_approve_this_rejects_once_a_record_already_progressed(self):
        self._solicit()
        self.request.refresh_from_db()
        token = self.request.token

        self.library.status = 1
        self.library.save()

        with self.assertLogs("db", "ERROR"):
            response = self.client.get(
                "/api/approve/this/", {"pk": self.request.pk, "token": token}
            )
        self.assertEqual(response.status_code, 400)

    def test_approve_this_rejects_unsolicited_request_without_valid_token(self):
        # Never solicited: stored token is NULL. Missing, empty and non-ASCII
        # query tokens must all be rejected, not matched against None.
        self.assertIsNone(self.request.token)

        for params in ({}, {"token": ""}, {"token": "é"}):
            with self.subTest(params=params):
                with self.assertLogs("db", "ERROR"):
                    response = self.client.get(
                        "/api/approve/this/", {"pk": self.request.pk, **params}
                    )
                self.assertEqual(response.status_code, 400)

                self.library.refresh_from_db()
                self.assertEqual(self.library.status, 0)

    def test_approve_this_rejects_unsolicited_request_without_records(self):
        empty_request = create_request(self.owner)

        with self.assertLogs("db", "ERROR"):
            response = self.client.get("/api/approve/this/", {"pk": empty_request.pk})
        self.assertEqual(response.status_code, 400)

        empty_request.refresh_from_db()
        self.assertIsNone(empty_request.approval["TIMESTAMP"])


# Views


class TestApproveEndpointIsTokenOnly(BaseTestCase):
    """Only the token link is anonymous; no other method or route is open."""

    def test_anonymous_cannot_create_or_list_requests(self):
        user = self.create_user("someone@bar.io", "foo-foo", is_staff=False)
        before = Request.objects.count()
        response = self.client.post(
            "/api/approve/",
            data=json.dumps(
                {
                    "user": user.pk,
                    "records": [{"pk": create_library(get_random_name()).pk}],
                }
            ),
            content_type="application/json",
        )
        self.assertIn(response.status_code, (404, 405))
        self.assertEqual(Request.objects.count(), before)
        self.assertIn(self.client.get("/api/approve/").status_code, (404, 405))

    def test_this_is_still_anonymous(self):
        """The approval link stays reachable without a session (bad token: 4xx)."""
        response = self.client.get("/api/approve/this/", {"pk": 1, "token": "x"})
        self.assertNotIn(response.status_code, (401, 403, 404, 405))


class TestRequests(BaseTestCase):
    def setUp(self):
        self.user = self.create_user()
        self.non_staff = self.create_user("non-staff@test.io", "test", False)
        self.login()

    def test_request_list(self):
        """Ensure get request list behaves correctly."""
        request1 = create_request(self.user)
        request2 = create_request(self.non_staff)
        response = self.client.get("/api/requests/")
        self.assertEqual(response.status_code, 200)
        requests = [x["name"] for x in response.json()["results"]]
        self.assertIn(request1.name, requests)
        self.assertIn(request2.name, requests)

    def test_upload_files_persists_selected_file_types(self):
        response = self.client.post(
            "/api/requests/upload_files/",
            {
                "files": [
                    SimpleUploadedFile("design.pdf", b"design"),
                    SimpleUploadedFile("qc.pdf", b"qc"),
                ],
                "file_types": json.dumps(
                    ["Experimental_Design", "RNA_FragmentSize_QC"]
                ),
            },
        )

        self.assertEqual(response.status_code, 200)
        uploaded = FileRequest.objects.filter(
            pk__in=response.json()["fileIds"]
        ).order_by("pk")
        self.assertEqual(
            list(uploaded.values_list("file_type", flat=True)),
            ["Experimental_Design", "RNA_FragmentSize_QC"],
        )

    def test_upload_files_rejects_missing_file_type(self):
        response = self.client.post(
            "/api/requests/upload_files/",
            {
                "files": [SimpleUploadedFile("design.pdf", b"design")],
                "file_types": json.dumps([]),
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["success"])

    def test_upload_files_requires_file_types_field(self):
        response = self.client.post(
            "/api/requests/upload_files/",
            {"files": [SimpleUploadedFile("legacy.pdf", b"legacy")]},
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["success"])

    def test_upload_files_rejects_other_without_a_custom_name(self):
        response = self.client.post(
            "/api/requests/upload_files/",
            {
                "files": [SimpleUploadedFile("other.pdf", b"other")],
                "file_types": json.dumps(["Other"]),
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["success"])

    def test_request_list_non_existing_page(self):
        request = create_request(self.user)
        response = self.client.get("/api/requests/", {"page": -1})
        self.assertEqual(response.status_code, 200)
        requests = [x["name"] for x in response.json()]
        self.assertIn(request.name, requests)

    def test_request_list_non_staff(self):
        """Ensure a non-staff user gets only their requests."""
        self.login("non-staff@test.io", "test")
        request1 = create_request(self.non_staff)
        request2 = create_request(self.user)

        response = self.client.get("/api/requests/")
        requests = [x["name"] for x in response.json()["results"]]
        self.assertEqual(response.status_code, 200)
        self.assertIn(request1.name, requests)
        self.assertNotIn(request2.name, requests)

    def test_search(self):
        """Ensure search behaves correctly."""
        request1 = create_request(self.user)
        request2 = create_request(self.user)
        request3 = create_request(self.user)
        name1 = get_random_name()
        name2 = get_random_name()
        request1.name = name1
        request2.description = name1
        request3.description = name2
        request1.save()
        request2.save()
        request3.save()

        response = self.client.get("/api/requests/", {"query": name1})
        self.assertEqual(response.status_code, 200)

        requests = [x["name"] for x in response.json()["results"]]
        self.assertIn(request1.name, requests)
        self.assertIn(request2.name, requests)
        self.assertNotIn(request3.name, requests)

    def test_single_request(self):
        """Ensure get single request behaves correctly."""
        request = create_request(self.user)
        response = self.client.get(f"/api/requests/{request.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(request.name, response.json()["name"])

    def test_single_request_invalid_id(self):
        """Ensure error is thrown if the id does not exist."""
        response = self.client.get("/api/requests/-1/")
        self.assertEqual(response.status_code, 404)

    def test_restrict_permissions_true_for_non_staff_once_processing_starts(self):
        """Ensure a non-staff owner's request locks once any of its
        libraries leaves status 0 (Incoming)."""
        self.login("non-staff@test.io", "test")
        request = create_request(self.non_staff)
        library = create_library(get_random_name(), status=1)
        request.libraries.add(library)

        response = self.client.get(f"/api/requests/{request.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["restrict_permissions"])

    def test_restrict_permissions_false_for_non_staff_while_still_incoming(self):
        """Ensure a non-staff owner's request stays unlocked while every
        library is still at status 0 (Incoming)."""
        self.login("non-staff@test.io", "test")
        request = create_request(self.non_staff)
        library = create_library(get_random_name(), status=0)
        request.libraries.add(library)

        response = self.client.get(f"/api/requests/{request.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["restrict_permissions"])

    def test_restrict_permissions_always_false_for_staff(self):
        """Ensure staff users are never locked out, regardless of status."""
        request = create_request(self.user)
        library = create_library(get_random_name(), status=1)
        request.libraries.add(library)

        response = self.client.get(f"/api/requests/{request.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["restrict_permissions"])

    def test_create_request(self):
        """Ensure create request behaves correctly."""
        library = create_library(get_random_name())
        sample = create_sample(get_random_name())
        Library = library.__class__
        response = self.client.post(
            "/api/requests/",
            {
                "data": json.dumps(
                    {
                        "description": get_random_name(),
                        "records": [
                            {
                                "pk": library.pk,
                                "record_type": "Library",
                            },
                            {
                                "pk": sample.pk,
                                "record_type": "Sample",
                            },
                        ],
                        # 'files': [],
                    }
                )
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()["success"])
        self.assertEqual(Library.objects.get(pk=library.pk).request.filter().count(), 1)

    def test_create_request_no_records(self):
        """
        Ensure error is thrown if no records are provided when
        creating a new request.
        """
        response = self.client.post(
            "/api/requests/",
            {
                "data": json.dumps(
                    {
                        "description": get_random_name(),
                        "records": [],
                        # 'files': [],
                    }
                )
            },
        )
        data = response.json()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(data["success"])
        self.assertEqual(data["message"], "Invalid payload.")

    def test_update_request(self):
        """Ensure update request behaves correctly."""
        request = create_request(self.user)
        new_description = get_random_name()
        library = create_library(get_random_name())
        sample = create_sample(get_random_name())
        request.libraries.add(library)
        self.assertNotIn(sample, request.samples.all())

        response = self.client.post(
            f"/api/requests/{request.pk}/edit/",
            {
                "data": json.dumps(
                    {
                        "description": new_description,
                        "records": [
                            {
                                "pk": library.pk,
                                "record_type": "Library",
                            },
                            {
                                "pk": sample.pk,
                                "record_type": "Sample",
                            },
                        ],
                        # 'files': [],
                    }
                ),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        updated_request = Request.objects.get(pk=request.pk)
        self.assertEqual(updated_request.description, new_description)
        self.assertIn(sample, updated_request.samples.all())

    def test_update_request_persists_file_type(self):
        request = create_request(self.user)
        library = create_library(get_random_name())
        request.libraries.add(library)
        request_file = FileRequest.objects.create(name="fragment-qc.pdf")

        response = self.client.post(
            f"/api/requests/{request.pk}/edit/",
            {
                "data": json.dumps(
                    {
                        "description": request.description,
                        "records": [
                            {"pk": library.pk, "record_type": "Library"},
                        ],
                        "files": [request_file.pk],
                        "file_types": {
                            str(request_file.pk): "RNA_FragmentSize_QC",
                        },
                    }
                )
            },
        )

        self.assertEqual(response.status_code, 200)
        request_file.refresh_from_db()
        self.assertEqual(request_file.file_type, "RNA_FragmentSize_QC")

    def test_update_request_rejects_invalid_file_type(self):
        request = create_request(self.user)
        library = create_library(get_random_name())
        request.libraries.add(library)
        request_file = FileRequest.objects.create(name="custom.txt")

        response = self.client.post(
            f"/api/requests/{request.pk}/edit/",
            {
                "data": json.dumps(
                    {
                        "description": request.description,
                        "records": [
                            {"pk": library.pk, "record_type": "Library"},
                        ],
                        "files": [request_file.pk],
                        "file_types": {
                            str(request_file.pk): "Custom File Type",
                        },
                    }
                )
            },
        )

        self.assertEqual(response.status_code, 400)
        request_file.refresh_from_db()
        self.assertEqual(request_file.file_type, "Other")

    def test_update_request_reassign_user_as_staff(self):
        """Ensure staff can reassign request ownership and PI."""
        org = Organization(name=get_random_name())
        org.save()
        pi_original = PrincipalInvestigator(name="Deepseq", organization=org)
        pi_original.save()
        user_original = User.objects.create_user(
            email="sarah@test.io",
            password="foo-foo",
            first_name="Sarah",
            last_name="Deepseq",
            organization=org,
            pi=pi_original,
            is_staff=False,
        )
        user_original.save()

        pi_new = PrincipalInvestigator(name="Cisse", organization=org)
        pi_new.save()
        user_new = User.objects.create_user(
            email="ahmed@test.io",
            password="foo-foo",
            first_name="Ahmed",
            last_name="Cisse",
            organization=org,
            pi=pi_new,
            is_staff=False,
        )
        user_new.save()

        request = Request(user=user_original)
        request.save()
        library = create_library(get_random_name())
        sample = create_sample(get_random_name())
        request.libraries.add(library)
        request.samples.add(sample)

        response = self.client.post(
            f"/api/requests/{request.pk}/edit/",
            {
                "data": json.dumps(
                    {
                        "description": get_random_name(),
                        "records": [
                            {
                                "pk": library.pk,
                                "record_type": "Library",
                            },
                            {
                                "pk": sample.pk,
                                "record_type": "Sample",
                            },
                        ],
                        "user": user_new.pk,
                    }
                ),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        updated_request = Request.objects.get(pk=request.pk)
        self.assertEqual(updated_request.user.pk, user_new.pk)
        self.assertEqual(
            updated_request.name,
            f"{request.pk}_{user_new.last_name}_{user_new.pi.name}",
        )

    def test_search_users_staff(self):
        """Ensure staff can search users for reassignment."""
        org = Organization(name=get_random_name())
        org.save()
        pi = PrincipalInvestigator(name="Cisse", organization=org)
        pi.save()
        User.objects.create_user(
            email="ahmed@test.io",
            password="foo-foo",
            first_name="Ahmed",
            last_name="Cisse",
            organization=org,
            pi=pi,
            is_staff=False,
        )

        response = self.client.get("/api/requests/search_users/", {"query": "Ahmed"})
        self.assertEqual(response.status_code, 200)
        results = response.json()
        self.assertTrue(any(user["email"] == "ahmed@test.io" for user in results))

    def test_search_users_staff_full_name(self):
        """Ensure staff can search users by first and last name together."""
        user = User.objects.create_user(
            email="saurabh@test.io",
            password="foo-foo",
            first_name="Saurabh",
            last_name="Dome",
            is_staff=False,
        )

        response = self.client.get(
            "/api/requests/search_users/", {"query": "Saurabh Dome"}
        )
        self.assertEqual(response.status_code, 200)
        results = response.json()
        self.assertTrue(any(item["id"] == user.pk for item in results))

    def test_search_related_requests_staff_sees_all(self):
        """Ensure staff users can search all requests when selecting related projects."""
        org = Organization(name=get_random_name())
        org.save()
        pi1 = PrincipalInvestigator(name="PI1", organization=org)
        pi1.save()
        pi2 = PrincipalInvestigator(name="PI2", organization=org)
        pi2.save()
        user1 = User.objects.create_user(
            email="user1@test.io",
            password="foo-foo",
            first_name="User",
            last_name="One",
            organization=org,
            pi=pi1,
            is_staff=False,
        )
        user1.save()
        user2 = User.objects.create_user(
            email="user2@test.io",
            password="foo-foo",
            first_name="User",
            last_name="Two",
            organization=org,
            pi=pi2,
            is_staff=False,
        )
        request1 = create_request(user1)
        request2 = create_request(user2)

        response = self.client.get(
            "/api/requests/search_related_requests/",
            {"ids": f"{request1.pk},{request2.pk}"},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(any(item["name"] == request1.name for item in data))
        self.assertTrue(any(item["name"] == request2.name for item in data))

    def test_search_related_requests_pi_sees_same_pi_requests(self):
        """Ensure PI accounts can search requests from users with the same PI."""
        org = Organization(name=get_random_name())
        org.save()
        pi = PrincipalInvestigator(name="PIGroup", organization=org)
        pi.save()
        user_a = User.objects.create_user(
            email="usera@test.io",
            password="foo-foo",
            first_name="User",
            last_name="A",
            organization=org,
            pi=pi,
            is_staff=False,
        )
        user_a.save()
        user_b = User.objects.create_user(
            email="userb@test.io",
            password="foo-foo",
            first_name="User",
            last_name="B",
            organization=org,
            pi=pi,
            is_staff=False,
        )
        user_b.save()
        other_pi = PrincipalInvestigator(name="OtherPI", organization=org)
        other_pi.save()
        user_other = User.objects.create_user(
            email="other@test.io",
            password="foo-foo",
            first_name="User",
            last_name="Other",
            organization=org,
            pi=other_pi,
            is_staff=False,
        )
        user_other.save()

        request_a = create_request(user_a)
        request_b = create_request(user_b)
        create_request(user_other)

        pi_user = self.create_user(
            email="pi@test.io",
            password="foo-foo",
            is_staff=False,
        )
        pi_user.pi = pi
        pi_user.is_pi = True
        pi_user.save()
        self.login("pi@test.io", "foo-foo")

        request_other = create_request(user_other)

        response = self.client.get(
            "/api/requests/search_related_requests/",
            {"ids": f"{request_a.pk},{request_b.pk},{request_other.pk}"},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(any(item["name"] == request_a.name for item in data))
        self.assertTrue(any(item["name"] == request_b.name for item in data))
        self.assertFalse(any(item["name"] == request_other.name for item in data))

    def test_search_related_requests_non_staff_sees_only_own(self):
        """Ensure regular users can only search their own requests."""
        org = Organization(name=get_random_name())
        org.save()
        pi = PrincipalInvestigator(name="UserPI", organization=org)
        pi.save()
        other_pi = PrincipalInvestigator(name="OtherPI", organization=org)
        other_pi.save()

        current_user = self.create_user(
            email="normal@test.io",
            password="foo-foo",
            is_staff=False,
        )
        current_user.pi = pi
        current_user.organization = org
        current_user.save()

        other_user = User.objects.create_user(
            email="other@test.io",
            password="foo-foo",
            first_name="Other",
            last_name="User",
            organization=org,
            pi=other_pi,
            is_staff=False,
        )
        other_user.save()

        own_request = create_request(current_user)
        create_request(other_user)

        self.login("normal@test.io", "foo-foo")
        response = self.client.get(
            "/api/requests/search_related_requests/",
            {"query": own_request.name},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(any(item["name"] == own_request.name for item in data))
        self.assertFalse(any(item["name"] != own_request.name for item in data))

    def _edit_related_payload(self, request, related_ids):
        """Build an /edit/ payload that links `related_ids` to `request`.

        Includes a real library record so the payload is otherwise valid;
        this way a rejection can only come from the related_requests check.
        """
        library = create_library(get_random_name())
        request.libraries.add(library)
        return {
            "data": json.dumps(
                {
                    "description": get_random_name(),
                    "records": [{"pk": library.pk, "record_type": "Library"}],
                    "related_requests": list(related_ids),
                }
            ),
        }

    def test_edit_non_staff_cannot_link_out_of_scope_request(self):
        """A regular user must not link a related project they cannot see."""
        own_request = create_request(self.non_staff)
        other_request = create_request(self.user)

        self.login("non-staff@test.io", "test")
        response = self.client.post(
            f"/api/requests/{own_request.pk}/edit/",
            self._edit_related_payload(own_request, [other_request.pk]),
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["success"])
        self.assertIn("related_requests", response.json()["errors"])
        own_request.refresh_from_db()
        self.assertFalse(own_request.related_requests.exists())
        # The bidirectional sync must not have touched the victim either.
        self.assertFalse(other_request.related_requests.exists())

    def test_edit_non_staff_can_link_own_request(self):
        """A regular user may link two of their own projects."""
        own_request = create_request(self.non_staff)
        own_other = create_request(self.non_staff)

        self.login("non-staff@test.io", "test")
        response = self.client.post(
            f"/api/requests/{own_request.pk}/edit/",
            self._edit_related_payload(own_request, [own_other.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        own_request.refresh_from_db()
        self.assertTrue(own_request.related_requests.filter(pk=own_other.pk).exists())

    def test_edit_pi_scope_for_related_requests(self):
        """A PI user may link same-PI projects but not other PIs' projects."""
        org = Organization(name=get_random_name())
        org.save()
        pi = PrincipalInvestigator(name="EditPI", organization=org)
        pi.save()
        other_pi = PrincipalInvestigator(name="EditOtherPI", organization=org)
        other_pi.save()

        same_pi_user = User.objects.create_user(
            email="samepi@test.io",
            password="foo-foo",
            first_name="Same",
            last_name="Pi",
            organization=org,
            pi=pi,
            is_staff=False,
        )
        other_pi_user = User.objects.create_user(
            email="otherpi@test.io",
            password="foo-foo",
            first_name="Other",
            last_name="Pi",
            organization=org,
            pi=other_pi,
            is_staff=False,
        )

        pi_user = self.create_user("pi-edit@test.io", "foo-foo", is_staff=False)
        pi_user.pi = pi
        pi_user.organization = org
        pi_user.is_pi = True
        pi_user.save()

        pi_request = create_request(pi_user)
        same_pi_request = create_request(same_pi_user)
        other_pi_request = create_request(other_pi_user)

        self.login("pi-edit@test.io", "foo-foo")

        allowed = self.client.post(
            f"/api/requests/{pi_request.pk}/edit/",
            self._edit_related_payload(pi_request, [same_pi_request.pk]),
        )
        self.assertEqual(allowed.status_code, 200)
        pi_request.refresh_from_db()
        self.assertTrue(
            pi_request.related_requests.filter(pk=same_pi_request.pk).exists()
        )

        forbidden = self.client.post(
            f"/api/requests/{pi_request.pk}/edit/",
            self._edit_related_payload(pi_request, [other_pi_request.pk]),
        )
        self.assertEqual(forbidden.status_code, 400)
        pi_request.refresh_from_db()
        self.assertFalse(
            pi_request.related_requests.filter(pk=other_pi_request.pk).exists()
        )

    def test_edit_staff_can_link_any_request(self):
        """Staff may link any two projects regardless of ownership."""
        staff_request = create_request(self.user)
        foreign_request = create_request(self.non_staff)

        response = self.client.post(
            f"/api/requests/{staff_request.pk}/edit/",
            self._edit_related_payload(staff_request, [foreign_request.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        staff_request.refresh_from_db()
        self.assertTrue(
            staff_request.related_requests.filter(pk=foreign_request.pk).exists()
        )

    def test_search_users_non_staff(self):
        """Ensure non-staff users cannot access the user search endpoint."""
        self.login("non-staff@test.io", "test")
        response = self.client.get("/api/requests/search_users/", {"query": "Ahmed"})
        self.assertEqual(response.status_code, 403)

    def test_update_request_no_records(self):
        """
        Ensure error is thrown if no records are provided when
        updating a request.
        """
        request = create_request(self.user)
        library = create_library(get_random_name())
        request.libraries.add(library)

        response = self.client.post(
            f"/api/requests/{request.pk}/edit/",
            {
                "data": json.dumps(
                    {
                        "description": get_random_name(),
                        "records": [],
                        # 'files': [],
                    }
                ),
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["success"])

    def test_update_request_invalid_id(self):
        """Ensure error is thrown if the id does not exist."""
        response = self.client.post("/api/requests/-1/edit/", {"data": json.dumps({})})
        self.assertEqual(response.status_code, 404)

    def test_samples_submitted(self):
        """Ensure set samples_submitted behaves correctly."""
        request = create_request(self.user)
        response = self.client.post(
            f"/api/requests/{request.pk}/samples_submitted/",
            {"data": json.dumps({"result": True})},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        request = Request.objects.get(pk=request.pk)
        self.assertTrue(request.samples_submitted)

    def test_delete_request(self):
        """Ensure delete request behaves correctly."""
        request = create_request(self.user)
        response = self.client.delete(f"/api/requests/{request.pk}/")
        self.assertEqual(response.status_code, 204)

    def test_delete_request_invalid_id(self):
        """Ensure error is thrown if the id does not exist."""
        response = self.client.delete("/api/requests/-1/")
        self.assertEqual(response.status_code, 404)

    def _edit_request(self, req, library, **changes):
        data = {
            "description": req.description,
            "records": [{"pk": library.pk, "record_type": "Library"}],
        }
        data.update(changes)
        return self.client.post(
            f"/api/requests/{req.pk}/edit/", {"data": json.dumps(data)}
        )

    def _locked_request(self, user):
        """A request whose records were submitted (no status 0 left)."""
        req = create_request(user)
        library = create_library(get_random_name(), status=2)
        req.libraries.add(library)
        return req, library

    def test_owner_edits_locked_request_only_related_projects(self):
        req, library = self._locked_request(self.non_staff)
        other = create_request(self.non_staff)
        self.client.login(email="non-staff@test.io", password="test")

        denied = self._edit_request(req, library, description="changed")
        self.assertEqual(denied.status_code, 409)
        req.refresh_from_db()
        self.assertNotEqual(req.description, "changed")

        related = self._edit_request(req, library, related_requests=[other.pk])
        self.assertEqual(related.status_code, 200, related.content)
        self.assertIn(other, req.related_requests.all())

    def test_pi_cannot_edit_locked_group_request(self):
        org = Organization.objects.create(name=get_random_name())
        pi = PrincipalInvestigator.objects.create(
            name=get_random_name(), organization=org
        )
        pi_user = self.create_user("pi2@bar.io", "foo-foo", is_staff=False)
        self.non_staff.pi = pi
        self.non_staff.save()
        pi_user.pi = pi
        pi_user.is_pi = True
        pi_user.save()
        req, library = self._locked_request(self.non_staff)
        self.client.login(email="pi2@bar.io", password="foo-foo")

        response = self._edit_request(req, library, description="changed")
        self.assertEqual(response.status_code, 409)

    def test_staff_can_always_edit(self):
        req, library = self._locked_request(self.non_staff)
        response = self._edit_request(req, library, description="staff edit")
        self.assertEqual(response.status_code, 200)
        req.refresh_from_db()
        self.assertEqual(req.description, "staff edit")

    def test_owner_edits_open_request_but_not_staff_only_fields(self):
        req = create_request(self.non_staff)
        library = create_library(get_random_name(), status=0)
        req.libraries.add(library)
        self.client.login(email="non-staff@test.io", password="test")
        before = (req.filepaths, req.metapaths)

        response = self._edit_request(
            req,
            library,
            description="new text",
            sequenced=True,
            filepaths=[{"data": "/x"}],
            metapaths={"a": 1},
        )
        self.assertEqual(response.status_code, 200)
        req.refresh_from_db()
        self.assertEqual(req.description, "new text")
        self.assertFalse(req.sequenced)
        self.assertEqual((req.filepaths, req.metapaths), before)

    def test_upload_deep_sequencing_request_is_gone(self):
        """Approval happens through the emailed token, not by uploading a file."""
        req = create_request(self.non_staff)
        library = create_library(get_random_name(), status=0)
        req.libraries.add(library)
        self.client.login(email="non-staff@test.io", password="test")
        response = self.client.post(
            f"/api/requests/{req.pk}/upload_deep_sequencing_request/",
            {"file": SimpleUploadedFile("signed.pdf", b"%PDF-1.4")},
        )
        self.assertEqual(response.status_code, 404)
        library.refresh_from_db()
        self.assertEqual(library.status, 0)

    def test_upload_files_requires_csrf_token(self):
        """A cross-site page cannot upload as the logged-in user."""
        from django.test import Client, override_settings

        with tempfile.TemporaryDirectory() as media:
            with override_settings(MEDIA_ROOT=media):
                client = Client(enforce_csrf_checks=True)
                client.login(email="non-staff@test.io", password="test")

                def post(**extra):
                    return client.post(
                        "/api/requests/upload_files/",
                        {
                            "files": SimpleUploadedFile("a.txt", b"x"),
                            "file_types": json.dumps(["Custom_Report"]),
                        },
                        **extra,
                    )

                self.assertEqual(post().status_code, 403)
                self.assertEqual(FileRequest.objects.count(), 0)

                token = client.get("/login/").cookies["csrftoken"].value
                ok = post(HTTP_X_CSRFTOKEN=token)
                self.assertEqual(ok.status_code, 200, ok.content)
                self.assertTrue(ok.json()["success"])

    def test_get_files_after_upload_hides_other_users_files(self):
        from django.test import override_settings

        with tempfile.TemporaryDirectory() as media:
            with override_settings(MEDIA_ROOT=media):
                other = self.create_user("other@bar.io", "foo-foo", is_staff=False)
                own = FileRequest.objects.create(
                    name="own.txt", file=SimpleUploadedFile("own.txt", b"x")
                )
                foreign = FileRequest.objects.create(
                    name="foreign.txt", file=SimpleUploadedFile("foreign.txt", b"x")
                )
                fresh = FileRequest.objects.create(
                    name="fresh.txt", file=SimpleUploadedFile("fresh.txt", b"x")
                )
                create_request(self.non_staff).files.add(own)
                create_request(other).files.add(foreign)
                ids = json.dumps([own.pk, foreign.pk, fresh.pk])

                def names():
                    response = self.client.get(
                        "/api/requests/get_files_after_upload/", {"file_ids": ids}
                    )
                    self.assertTrue(response.json()["success"])
                    return sorted(f["name"] for f in response.json()["data"])

                self.client.login(email="non-staff@test.io", password="test")
                self.assertEqual(names(), ["fresh.txt", "own.txt"])

                self.login()  # staff
                self.assertEqual(names(), ["foreign.txt", "fresh.txt", "own.txt"])

    def _pi_group(self, *users):
        org = Organization.objects.create(name=get_random_name())
        pi = PrincipalInvestigator.objects.create(
            name=get_random_name(), organization=org
        )
        for user in users:
            user.pi = pi
            user.save()
        return pi

    def test_cost_units_of_other_users_are_not_listed(self):
        from common.models import CostUnit

        other = self.create_user("other@bar.io", "foo-foo", is_staff=False)
        colleague = self.create_user("colleague@bar.io", "foo-foo", is_staff=False)
        pi_user = self.create_user("pi3@bar.io", "foo-foo", is_staff=False)
        pi_user.is_pi = True
        pi = self._pi_group(self.non_staff, colleague, pi_user)
        mine = CostUnit.objects.create(name="MINE", pi=pi)
        theirs = CostUnit.objects.create(name="THEIRS", pi=pi)
        self.non_staff.cost_unit.add(mine)
        other.cost_unit.add(theirs)
        colleague.cost_unit.add(theirs)

        def listed(email, password, user):
            self.client.login(email=email, password=password)
            response = self.client.get("/api/cost_units/", {"user_id": user.pk})
            self.assertEqual(response.status_code, 200)
            body = response.json()
            rows = (
                body["results"]
                if isinstance(body, dict) and "results" in body
                else body
            )
            return [row["name"] for row in rows]

        self.assertEqual(listed("non-staff@test.io", "test", self.non_staff), ["MINE"])
        self.assertEqual(listed("non-staff@test.io", "test", other), [])
        self.assertEqual(listed("pi3@bar.io", "foo-foo", colleague), ["THEIRS"])
        self.assertEqual(listed("pi3@bar.io", "foo-foo", other), [])
        self.login()  # staff
        self.assertEqual(listed("test@test.io", "foo-bar", other), ["THEIRS"])

    def test_openapi_schema_requires_login(self):
        self.client.logout()
        self.assertIn(self.client.get("/openapi/schema/").status_code, (401, 403))
        self.assertIn(
            self.client.get("/openapi/schema/swagger-ui/").status_code, (401, 403)
        )
        self.login()
        self.assertEqual(self.client.get("/openapi/schema/").status_code, 200)

    def test_media_of_unknown_path_is_404_for_pi_accounts(self):
        pi_user = self.create_user("pi4@bar.io", "foo-foo", is_staff=False)
        pi_user.is_pi = True
        self._pi_group(pi_user)
        self.client.login(email="pi4@bar.io", password="foo-foo")
        self.assertEqual(self.client.get("/media/nothing/here.pdf").status_code, 404)

    def test_media_hands_the_file_to_the_web_server_percent_encoded(self):
        """The web server decodes the X-Accel-Redirect URI, but a raw non-ASCII
        header value (latin-1) never matches the UTF-8 file name on disk."""
        name = "request_files/2018/11/05/Request_Schönberger #1.pdf"
        with (
            tempfile.TemporaryDirectory() as media,
            override_settings(MEDIA_ROOT=media),
        ):
            req = create_request(self.non_staff)
            req.files.add(
                FileRequest.objects.create(
                    name="x.pdf", file=SimpleUploadedFile("x.pdf", b"%PDF")
                )
            )
            FileRequest.objects.filter(pk=req.files.first().pk).update(file=name)

            response = self.client.get(f"/media/{quote(name)}")  # staff
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, b"")
            self.assertEqual(
                response["X-Accel-Redirect"],
                "/protected_media/request_files/2018/11/05/"
                "Request_Sch%C3%B6nberger%20%231.pdf",
            )
            self.assertEqual(response["Content-Type"], "application/pdf")
            self.assertIn("filename*=utf-8''", response["Content-Disposition"])

    def test_media_requires_login(self):
        self.client.logout()
        response = self.client.get("/media/request_files/2018/11/05/a.pdf")
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("X-Accel-Redirect", response)

    def test_put_metapaths_validates_the_payload(self):
        req = create_request(self.non_staff)
        self.client.login(email="non-staff@test.io", password="test")
        url = f"/api/requests/{req.pk}/put_metapaths/"

        def post(body):
            return self.client.post(
                url, json.dumps(body), content_type="application/json"
            )

        self.assertEqual(post({"home": "/data/mine"}).status_code, 200)
        req.refresh_from_db()
        self.assertEqual(req.metapaths, {"home": "/data/mine"})
        self.assertEqual(post({"a": {"nested": "x"}}).status_code, 400)
        self.assertEqual(post({"a": "x" * 501}).status_code, 400)
        self.assertEqual(post({str(i): "x" for i in range(51)}).status_code, 400)
        self.assertEqual(post(["not", "a", "dict"]).status_code, 400)
        req.refresh_from_db()
        self.assertEqual(req.metapaths, {"home": "/data/mine"})

    def test_solicit_approval_limits_text_and_rate(self):
        from unittest import mock

        from django.core.cache import cache
        from rest_framework.throttling import ScopedRateThrottle

        cache.clear()
        req = create_request(self.non_staff)
        self.client.login(email="non-staff@test.io", password="test")
        url = f"/api/requests/{req.pk}/solicit_approval/"
        long_text = self.client.post(url, {"subject": "s" * 151, "message": "m"})
        self.assertEqual(long_text.status_code, 400)
        cache.clear()
        with mock.patch.dict(
            ScopedRateThrottle.THROTTLE_RATES, {"solicit_approval": "2/hour"}
        ):
            codes = [
                self.client.post(url, {"subject": "s", "message": "m"}).status_code
                for _ in range(3)
            ]
        self.assertEqual(codes[2], 429)
        self.assertNotIn(429, codes[:2])
        cache.clear()

    def test_staff_download_actions_enforce_csrf(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.login(email="test@test.io", password="foo-bar")
        for url in (
            "/api/flowcells/download_benchtop_protocol/",
            "/api/flowcells/download_sample_sheet/",
            "/api/pooling/download_benchtop_protocol/",
            "/api/pooling/download_pooling_template/",
            "/api/library_preparation/download_benchtop_protocol/",
        ):
            self.assertEqual(client.post(url, {}).status_code, 403, url)

    def test_galaxy_actions_of_the_metadata_exporter_are_gone(self):
        for url in (
            "/api/metadata_exporter/get_galaxy_status/",
            "/api/metadata_exporter/1/upload/",
        ):
            self.assertIn(self.client.post(url, {}).status_code, (404, 405), url)

    def _library_payload(self, reference, name):
        return {
            "name": name,
            "organism": reference.organism.pk,
            "measured_value": 1.0,
            "read_length": reference.read_length.pk,
            "sequencing_depth": 1,
            "library_protocol": reference.library_protocol.pk,
            "analysis_type": reference.analysis_type.pk,
            "index_type": reference.index_type.pk,
            "index_reads": 0,
            "mean_fragment_size": 1,
        }

    def _create_library_as(self, email, password):
        """Create a library through the API, as the front end does."""
        from library.models import Library

        self.client.login(email=email, password=password)
        reference = create_library(get_random_name())
        response = self.client.post(
            "/api/libraries/",
            {"data": json.dumps([self._library_payload(reference, get_random_name())])},
        )
        self.assertEqual(response.status_code, 201, response.content)
        return Library.objects.get(pk=response.json()["data"][0]["pk"])

    def _attach_as(self, email, password, library):
        self.client.login(email=email, password=password)
        return self.client.post(
            "/api/requests/",
            {
                "data": json.dumps(
                    {
                        "description": get_random_name(),
                        "records": [{"pk": library.pk, "record_type": "Library"}],
                    }
                )
            },
        )

    def test_only_the_creator_can_attach_an_unattached_record(self):
        self.create_user("other@bar.io", "foo-foo", is_staff=False)
        library = self._create_library_as("non-staff@test.io", "test")
        self.assertEqual(library.created_by_id, self.non_staff.pk)

        stolen = self._attach_as("other@bar.io", "foo-foo", library)
        self.assertEqual(stolen.status_code, 400)
        self.assertEqual(library.request.count(), 0)

        own = self._attach_as("non-staff@test.io", "test", library)
        self.assertEqual(own.status_code, 201, own.content)
        self.assertEqual(library.request.count(), 1)

    def test_records_without_a_creator_are_staff_only_to_attach(self):
        legacy = create_library(get_random_name())
        self.assertIsNone(legacy.created_by_id)
        refused = self._attach_as("non-staff@test.io", "test", legacy)
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(legacy.request.count(), 0)

        allowed = self._attach_as("test@test.io", "foo-bar", legacy)  # staff
        self.assertEqual(allowed.status_code, 201, allowed.content)
        self.assertEqual(legacy.request.count(), 1)

    def test_creator_reaches_own_unattached_record(self):
        self.create_user("other@bar.io", "foo-foo", is_staff=False)
        library = self._create_library_as("non-staff@test.io", "test")
        url = f"/api/libraries/{library.pk}/"

        self.assertEqual(self.client.get(url).status_code, 200)
        edit = self.client.post(
            "/api/libraries/edit/",
            {
                "data": json.dumps(
                    [
                        {
                            "pk": library.pk,
                            **self._library_payload(library, "renamed_by_owner"),
                        }
                    ]
                )
            },
        )
        self.assertEqual(edit.status_code, 200, edit.content)
        library.refresh_from_db()
        self.assertEqual(library.name, "renamed_by_owner")

        self.client.login(email="other@bar.io", password="foo-foo")
        self.assertEqual(self.client.get(url).status_code, 404)
        self.login()  # staff
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_put_and_patch_are_not_available(self):
        """The default PUT/PATCH would bypass `edit` (e.g. to reassign `user`)."""
        other = self.create_user("other@bar.io", "foo-foo", is_staff=False)
        mine = create_request(self.non_staff)
        library = create_library(get_random_name())
        mine.libraries.add(library)
        self.client.login(email="non-staff@test.io", password="test")
        body = json.dumps(
            {
                "user": other.pk,
                "description": "x",
                "records": [{"pk": library.pk, "record_type": "Library"}],
            }
        )
        for method in (self.client.put, self.client.patch):
            response = method(
                f"/api/requests/{mine.pk}/", body, content_type="application/json"
            )
            self.assertEqual(response.status_code, 405)
        mine.refresh_from_db()
        self.assertEqual(mine.user_id, self.non_staff.pk)

    def test_owner_deletes_open_request_but_not_a_locked_one(self):
        """Status 0 = still editable; once records advance, only staff delete."""
        open_request = create_request(self.non_staff)
        open_request.libraries.add(create_library(get_random_name(), status=0))
        locked = create_request(self.non_staff)
        locked.libraries.add(create_library(get_random_name(), status=2))
        self.client.login(email="non-staff@test.io", password="test")

        self.assertEqual(
            self.client.delete(f"/api/requests/{open_request.pk}/").status_code, 204
        )
        self.assertEqual(
            self.client.delete(f"/api/requests/{locked.pk}/").status_code, 409
        )
        self.assertTrue(Request.objects.filter(pk=locked.pk).exists())

        self.login()  # staff
        self.assertEqual(
            self.client.delete(f"/api/requests/{locked.pk}/").status_code, 204
        )

    def test_get_records(self):
        """Ensure get request's records behaves correctly."""
        request = create_request(self.user)
        library = create_library(get_random_name())
        sample = create_sample(get_random_name())
        request.libraries.add(library)
        request.samples.add(sample)

        response = self.client.get(f"/api/requests/{request.pk}/get_records/")
        self.assertEqual(response.status_code, 200)
        records = [x["name"] for x in response.json()]
        self.assertIn(library.name, records)
        self.assertIn(sample.name, records)

    def test_get_records_and_contact_details_scoped_to_visible_requests(self):
        """A non-staff user gets 404 for another user's request, 200 for own."""
        owner = self.create_user("owner@bar.io", "foo-foo", is_staff=False)
        other = self.create_user("other@bar.io", "foo-foo", is_staff=False)
        own_request = create_request(owner)
        foreign_request = create_request(other)
        foreign_request.samples.add(create_sample(get_random_name()))

        self.client.login(email="owner@bar.io", password="foo-foo")
        for action in ("get_records", "get_contact_details"):
            own = self.client.get(f"/api/requests/{own_request.pk}/{action}/")
            foreign = self.client.get(f"/api/requests/{foreign_request.pk}/{action}/")
            self.assertEqual(own.status_code, 200, action)
            self.assertEqual(foreign.status_code, 404, action)

        self.login()
        staff = self.client.get(
            f"/api/requests/{foreign_request.pk}/get_contact_details/"
        )
        self.assertEqual(staff.status_code, 200)

    def test_pi_gets_group_contact_details_not_other_groups(self):
        """A PI account reaches requests of its group only."""
        org = Organization.objects.create(name=get_random_name())
        pi_a = PrincipalInvestigator.objects.create(
            name=get_random_name(), organization=org
        )
        pi_b = PrincipalInvestigator.objects.create(
            name=get_random_name(), organization=org
        )
        pi_user = self.create_user("pi@bar.io", "foo-foo", is_staff=False)
        member = self.create_user("member@bar.io", "foo-foo", is_staff=False)
        outsider = self.create_user("out@bar.io", "foo-foo", is_staff=False)
        for user, pi in ((pi_user, pi_a), (member, pi_a), (outsider, pi_b)):
            user.pi = pi
            user.save()
        pi_user.is_pi = True
        pi_user.save()
        group_request = create_request(member)
        other_request = create_request(outsider)

        self.client.login(email="pi@bar.io", password="foo-foo")
        for action in ("get_records", "get_contact_details"):
            group = self.client.get(f"/api/requests/{group_request.pk}/{action}/")
            other = self.client.get(f"/api/requests/{other_request.pk}/{action}/")
            self.assertEqual(group.status_code, 200, action)
            self.assertEqual(other.status_code, 404, action)

    def _records_payload(self, library=None, files=None):
        data = {
            "description": get_random_name(),
            "records": (
                [{"pk": library.pk, "record_type": "Library"}] if library else []
            ),
        }
        if files:
            data["files"] = [f.pk for f in files]
        return {"data": json.dumps(data)}

    def test_cannot_attach_records_of_another_request(self):
        """Create/edit refuse libraries and files that belong to another request."""
        other = self.create_user("other@bar.io", "foo-foo", is_staff=False)
        foreign_request = create_request(other)
        foreign_library = create_library(get_random_name())
        foreign_file = FileRequest.objects.create(name="foreign.pdf")
        foreign_request.libraries.add(foreign_library)
        foreign_request.files.add(foreign_file)

        mine = create_request(self.non_staff)
        own_library = create_library(get_random_name())
        mine.libraries.add(own_library)
        self.client.login(email="non-staff@test.io", password="test")

        create = self.client.post(
            "/api/requests/", self._records_payload(foreign_library)
        )
        self.assertEqual(create.status_code, 400)

        edit_lib = self.client.post(
            f"/api/requests/{mine.pk}/edit/", self._records_payload(foreign_library)
        )
        self.assertEqual(edit_lib.status_code, 400)

        edit_file = self.client.post(
            f"/api/requests/{mine.pk}/edit/",
            self._records_payload(own_library, [foreign_file]),
        )
        self.assertEqual(edit_file.status_code, 400)

        self.assertEqual(foreign_library.request.count(), 1)
        self.assertEqual(foreign_file.request.count(), 1)
        self.assertEqual(list(mine.libraries.all()), [own_library])

    def test_edit_keeps_own_records(self):
        """Re-submitting the request's own records and files still works."""
        mine = create_request(self.non_staff)
        library = create_library(get_random_name())
        request_file = FileRequest.objects.create(name="own.pdf")
        mine.libraries.add(library)
        mine.files.add(request_file)
        self.client.login(email="non-staff@test.io", password="test")

        response = self.client.post(
            f"/api/requests/{mine.pk}/edit/",
            self._records_payload(library, [request_file]),
        )
        self.assertEqual(response.status_code, 200)

    def test_get_contact_details_unknown_request(self):
        response = self.client.get("/api/requests/999999/get_contact_details/")
        self.assertEqual(response.status_code, 404)

    def test_get_files(self):
        """Ensure get request's files behaves correctly."""
        pass


class RequestEmailFlowsTest(BaseTestCase):
    """Covers the QA sections left unfinished on Vikunja #418: approval
    email without records, general user email (with/without failed
    records), and the message-safety/HTML-escaping check."""

    def setUp(self):
        self.org = Organization(name=get_random_name())
        self.org.save()
        self.pi = PrincipalInvestigator(
            name="Approving PI", organization=self.org, email="pi@test.io"
        )
        self.pi.save()
        self.user = User.objects.create_user(
            email="requester@test.io",
            password="foo-foo",
            first_name="Req",
            last_name="Uester",
            organization=self.org,
            pi=self.pi,
            is_staff=True,
        )
        self.user.save()
        self.login("requester@test.io", "foo-foo")

        self.request = create_request(self.user)
        self.library = create_library(get_random_name())
        self.request.libraries.add(self.library)
        mail.outbox = []

    def test_solicit_approval_without_records(self):
        """XLS 'REQUEST-APPROVAL EMAIL FLOW' / 'APPROVAL EMAIL WITHOUT RECORDS'."""
        response = self.client.post(
            f"/api/requests/{self.request.pk}/solicit_approval/",
            {
                "subject": "please approve",
                "message": "kindly approve this",
                "include_records": "false",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].alternatives[0][0]
        self.assertIn("Security notice", body)
        self.assertIn("Approve request", body)
        self.assertIn("kindly approve this", body)
        self.assertNotIn("Libraries and samples", body)

    def test_solicit_approval_with_records(self):
        """Sanity check: records table still renders when included."""
        response = self.client.post(
            f"/api/requests/{self.request.pk}/solicit_approval/",
            {
                "subject": "please approve",
                "message": "kindly approve this",
                "include_records": "true",
            },
        )
        self.assertEqual(response.status_code, 200)
        body = mail.outbox[0].alternatives[0][0]
        self.assertIn("Libraries and samples", body)
        self.assertIn(self.library.name, body)

    def test_send_email_general_message(self):
        """XLS 'GENERAL USER EMAIL FLOW'."""
        response = self.client.post(
            f"/api/requests/{self.request.pk}/send_email/",
            {
                "subject": "hello",
                "message": "just checking in",
                "include_failed_records": "false",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        body = mail.outbox[0].alternatives[0][0]
        self.assertIn("New message", body)
        self.assertIn(self.user.full_name, body)
        self.assertIn("just checking in", body)
        self.assertNotIn("Failed libraries and samples", body)

    def test_send_email_with_failed_records(self):
        """XLS 'GENERAL EMAIL WITH FAILED RECORDS'."""
        failed_library = create_library(get_random_name(), status=-1)
        self.request.libraries.add(failed_library)
        response = self.client.post(
            f"/api/requests/{self.request.pk}/send_email/",
            {
                "subject": "issue found",
                "message": "please check the failed library",
                "include_failed_records": "true",
            },
        )
        self.assertEqual(response.status_code, 200)
        body = mail.outbox[0].alternatives[0][0]
        self.assertIn("Failed libraries and samples", body)
        self.assertIn(failed_library.name, body)
        self.assertIn(failed_library.barcode, body)
        # Only the failed record should be listed, not the status=0 one.
        self.assertNotIn(self.library.name, body)
        # Empty facility comments render as an empty cell, not "None".
        self.assertNotIn("None</td>", body)

    def test_send_email_message_html_is_escaped(self):
        """XLS 'MESSAGE-SAFETY CHECK' (general email)."""
        unsafe_message = "First line\n<b>Formatting test</b>\nLast line"
        response = self.client.post(
            f"/api/requests/{self.request.pk}/send_email/",
            {
                "subject": "safety check",
                "message": unsafe_message,
                "include_failed_records": "false",
            },
        )
        self.assertEqual(response.status_code, 200)
        body = mail.outbox[0].alternatives[0][0]
        self.assertIn("&lt;b&gt;Formatting test&lt;/b&gt;", body)
        self.assertNotIn("<b>Formatting test</b>", body)
        self.assertIn("First line", body)
        self.assertIn("Last line", body)

    def test_solicit_approval_message_html_is_escaped(self):
        """XLS 'MESSAGE-SAFETY CHECK' (approval-request email)."""
        unsafe_message = "First line\n<b>Formatting test</b>\nLast line"
        response = self.client.post(
            f"/api/requests/{self.request.pk}/solicit_approval/",
            {
                "subject": "please approve",
                "message": unsafe_message,
                "include_records": "false",
            },
        )
        self.assertEqual(response.status_code, 200)
        body = mail.outbox[0].alternatives[0][0]
        self.assertIn("&lt;b&gt;Formatting test&lt;/b&gt;", body)
        self.assertNotIn("<b>Formatting test</b>", body)
        self.assertIn("First line", body)
        self.assertIn("Last line", body)


# class GenerateDeepSeqRequestTest(TestCase):
#     def setUp(self):
#         user = User.objects.create_user(email='foo@bar.io', password='foo-foo')
#         user.save()

#         library = Library.get_test_library('Library')
#         sample = Sample.get_test_sample('Sample')
#         library.save()
#         sample.save()

#         self.request = Request(user=user)
#         self.request.save()

#         self.request.libraries.add(library)
#         self.request.samples.add(sample)

#     def test_generate(self):
#         self.client.login(email='foo@bar.io', password='foo-foo')
#         response = self.client.post(
#             reverse('generate_deep_sequencing_request'), {
#                 'request_id': self.request.pk,
#             },
#         )
#         self.assertEqual(response.status_code, 200)
#         self.assertEqual(
#             response.get('Content-Disposition'),
#             'attachment; filename="%s_Deep_Sequencing_Request.pdf"' %
#             self.request.name,
#         )

#     def test_missing_or_empty_request_id(self):
#         self.client.login(email='foo@bar.io', password='foo-foo')
#         response = self.client.post(reverse('generate_deep_sequencing_request'))
#         self.assertEqual(response.status_code, 200)
#         self.assertJSONEqual(
#             str(response.content, encoding='utf-8'),
#             {'success': False},
#         )


# class UploadDeepSeqRequestTest(TestCase):
#     def setUp(self):
#         user = User.objects.create_user(email='foo@bar.io', password='foo-foo')
#         user.save()

#         library = Library.get_test_library('Library')
#         sample = Sample.get_test_sample('Sample')
#         library.save()
#         sample.save()

#         self.request = Request(user=user)
#         self.request.save()

#         self.request.libraries.add(library)
#         self.request.samples.add(sample)

#     def test_upload(self):
#         self.client.login(email='foo@bar.io', password='foo-foo')
#         tmp_file = tempfile.NamedTemporaryFile()
#         with open(tmp_file.name, 'rb') as fp:
#             response = self.client.post(
#                 reverse('upload_deep_sequencing_request'),
#                 {'request_id': self.request.pk, 'file': fp},
#                 format='multipart'
#             )
#         tmp_file.close()
#         self.assertEqual(response.status_code, 200)

#     def test_missing_file(self):
#         self.client.login(email='foo@bar.io', password='foo-foo')
#         response = self.client.post(reverse('upload_deep_sequencing_request'), {
#             'request_id': self.request.pk
#         }, format='multipart')
#         self.assertEqual(response.status_code, 200)

#     def test_exception(self):
#         """ Empty or non-existing request_id. """
#         self.client.login(email='foo@bar.io', password='foo-foo')

#         tmp_file = tempfile.NamedTemporaryFile()
#         with open(tmp_file.name, 'rb') as fp:
#             response = self.client.post(
#                 reverse('upload_deep_sequencing_request'),
#                 {'request_id': '', 'file': fp},
#                 format='multipart'
#             )
#         tmp_file.close()
#         self.assertEqual(response.status_code, 200)


# class GeneratePDFTest(TestCase):
#     def setUp(self):
#         user = User.objects.create_user(email='foo@bar.io', password='foo-foo')
#         user.save()

#         self.request = Request(user=user)
#         self.request.save()

#     def test_generate_deep_sequencing_request(self):
#         self.client.login(email='foo@bar.io', password='foo-foo')
#         response = self.client.get(
#             reverse('generate_deep_sequencing_request'), {
#                 'request_id': self.request.pk
#             }
#         )
#         self.assertEqual(response.status_code, 200)


# Views - Download endpoints


class TestRequestDownloadEndpoints(BaseTestCase):
    """Tests for request download endpoints."""

    def setUp(self):
        user = self.create_user()
        self.user = user
        self.request = create_request(user)

    def test_submission_forms_list(self):
        self.login()
        response = self.client.get("/api/requests/submission_forms/")
        self.assertEqual(response.status_code, 200)
        ids = [form["id"] for form in response.json()]
        self.assertIn("relacs", ids)
        self.assertEqual(len(ids), len(load_submission_forms()))

    def test_every_listed_submission_form_file_follows_naming_rule(self):
        for form_id, form in load_submission_forms().items():
            path = submission_form_static_path(form)
            self.assertTrue(find_static(path), f"{form_id}: {path} not found")
            name = os.path.basename(path)
            self.assertIsNotNone(
                submission_form_date(path),
                f"{form_id}: {name} has no valid YYYYMMDD_ prefix",
            )
            self.assertIsNone(
                re.search(r"\s", name), f"{form_id}: {name} contains whitespace"
            )

    def test_no_unregistered_dated_files_in_docs(self):
        """A dated file nobody lists is an old version that should be deleted."""
        docs = os.path.join(settings.BASE_DIR, "static", "docs")
        registered = {f["file"] for f in load_submission_forms().values()}
        dated = {f for f in os.listdir(docs) if submission_form_date(f)}
        self.assertEqual(dated - registered, set())

    def _run_publish(self, docs, *args):
        from django.core.management import call_command

        with patch("request.submission_forms.docs_path", return_value=docs):
            call_command("publish_submission_form", *args, stdout=io.StringIO())

    def _docs_copy(self):
        src = Path(settings.BASE_DIR) / "static" / "docs"
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        for f in src.glob("2*_*"):
            shutil.copy(f, tmp / f.name)
        shutil.copy(src / "forms.json", tmp / "forms.json")
        return tmp

    def test_publish_replace_swaps_file_and_keeps_id_and_label(self):
        docs = self._docs_copy()
        upload = docs.parent / "Submission guidelines 2027.pdf"
        upload.write_bytes(b"new")
        self.addCleanup(upload.unlink)
        self._run_publish(
            docs, str(upload), "--replace", "guidelines", "--date", "20270105"
        )
        with patch("request.submission_forms.docs_path", return_value=docs):
            forms = load_submission_forms()
        self.assertEqual(
            forms["guidelines"]["file"], "20270105_Submission_guidelines_2027.pdf"
        )
        self.assertEqual(forms["guidelines"]["label"], "Submission guidelines 2026")
        self.assertTrue((docs / "20270105_Submission_guidelines_2027.pdf").exists())
        self.assertFalse((docs / "20261125_Submission_guidelines_2026.pdf").exists())
        self.assertEqual(len(forms), 5)

    def test_publish_new_adds_entry_but_refuses_a_twin_or_taken_id(self):
        from django.core.management.base import CommandError

        docs = self._docs_copy()
        upload = docs.parent / "Brand new form.xlsx"
        upload.write_bytes(b"x")
        self.addCleanup(upload.unlink)
        self._run_publish(
            docs,
            str(upload),
            "--new",
            "brand_new",
            "--label",
            "Brand new",
            "--date",
            "20270105",
        )
        with patch("request.submission_forms.docs_path", return_value=docs):
            self.assertEqual(
                load_submission_forms()["brand_new"]["file"],
                "20270105_Brand_new_form.xlsx",
            )
        twin = docs.parent / "RELACS submission form.xlsx"
        twin.write_bytes(b"x")
        self.addCleanup(twin.unlink)
        with self.assertRaisesRegex(CommandError, "--replace relacs"):
            self._run_publish(
                docs,
                str(twin),
                "--new",
                "relacs2",
                "--label",
                "R",
                "--date",
                "20270106",
            )
        with self.assertRaisesRegex(CommandError, "exists"):
            self._run_publish(
                docs,
                str(upload),
                "--new",
                "relacs",
                "--label",
                "R",
                "--date",
                "20270107",
            )

    def test_normalize_submission_form_name(self):
        day = date(2026, 11, 25)
        self.assertEqual(
            normalize_submission_form_name("My form (v2).XLSX", day),
            "20261125_My_form_v2.xlsx",
        )
        self.assertEqual(
            normalize_submission_form_name("/x/20200101_Old  name.pdf", day),
            "20261125_Old_name.pdf",
        )
        self.assertEqual(
            normalize_submission_form_name("Cut&Tag form.xlsx", day),
            "20261125_Cut&Tag_form.xlsx",
        )
        with self.assertRaises(ValueError):
            normalize_submission_form_name("().xlsx", day)

    def test_submission_forms_list_has_dates_and_new_flag(self):
        self.login()
        forms = {
            form["id"]: form
            for form in self.client.get("/api/requests/submission_forms/").json()
        }
        self.assertEqual(forms["relacs"]["date"], "2026-07-27")
        self.assertEqual(
            {i for i, f in forms.items() if f["for_libraries"]}, {"guidelines"}
        )
        self.assertEqual(
            forms["relacs"]["filename"], "20260727_RELACS_submission_form.xlsx"
        )
        self.assertIsInstance(forms["relacs"]["is_new"], bool)

    def test_submission_form_is_new_window(self):
        today = date(2026, 12, 1)
        self.assertTrue(submission_form_is_new(today, today))
        self.assertTrue(submission_form_is_new(today - timedelta(days=15), today))
        self.assertFalse(submission_form_is_new(today - timedelta(days=16), today))
        self.assertFalse(submission_form_is_new(today + timedelta(days=1), today))
        self.assertFalse(submission_form_is_new(None, today))

    def test_submission_form_date_parsing(self):
        self.assertEqual(
            submission_form_date("docs/20261125_X.xlsx").isoformat(), "2026-11-25"
        )
        self.assertIsNone(submission_form_date("docs/X.xlsx"))
        self.assertIsNone(submission_form_date("docs/20261340_X.xlsx"))

    def test_download_single_submission_form(self):
        self.login()
        response = self.client.get(
            "/api/requests/download_submission_forms/?forms=relacs"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn(
            "20260727_RELACS_submission_form.xlsx", response["Content-Disposition"]
        )
        self.assertGreater(len(b"".join(response.streaming_content)), 0)

    def test_download_several_submission_forms_as_zip(self):
        self.login()
        response = self.client.get(
            "/api/requests/download_submission_forms/?forms=relacs,s1"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("submission_forms.zip", response["Content-Disposition"])
        # Names come from the registry so a new version of a form
        # (publish_submission_form --replace) does not break this test.
        forms = load_submission_forms()
        with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as zf:
            self.assertEqual(
                sorted(zf.namelist()),
                sorted([forms["relacs"]["file"], forms["s1"]["file"]]),
            )

    def test_download_submission_forms_rejects_bad_input(self):
        self.login()
        base = "/api/requests/download_submission_forms/"
        self.assertEqual(self.client.get(base).status_code, 400)
        self.assertEqual(self.client.get(base + "?forms=nope").status_code, 404)
        self.assertEqual(self.client.get(base + "?forms=relacs,../x").status_code, 404)

    def test_display_date_precedence(self):
        """submission > approval > creation (same as the Date column)."""
        req = self.request
        self.assertEqual(req.display_date, req.create_time)
        req.approval = {"TIMESTAMP": "2024-03-04T05:06:07+00:00"}
        self.assertEqual(req.display_date.isoformat(), "2024-03-04T05:06:07+00:00")
        req.approval = {"TIMESTAMP": "garbage"}
        self.assertEqual(req.display_date, req.create_time)
        req.approval = {"TIMESTAMP": "2024-03-04T05:06:07+00:00"}
        req.submitted_at = timezone.now()
        self.assertEqual(req.display_date, req.submitted_at)

    def test_download_deep_sequencing_request_pdf(self):
        """
        Test that deep sequencing request PDF download endpoint returns 200,
        correct content-type (application/pdf), and non-empty body.
        """
        self.login()

        # Add a library and sample to the request for complete data
        library = create_library(get_random_name(), status=1)
        sample = create_sample(get_random_name(), status=1)
        self.request.libraries.add(library)
        self.request.samples.add(sample)

        # Use direct API path for the detail action
        response = self.client.get(
            f"/api/requests/{self.request.pk}/download_deep_sequencing_request/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("application/pdf", response["Content-Type"])
        # Check that response has content and looks like a PDF
        self.assertGreater(len(response.content), 0)
        # PDF files start with %PDF
        self.assertTrue(response.content.startswith(b"%PDF"))


class FileHistoryTest(BaseTestCase):
    """Provenance of attachments: checksums, hard-delete log, archived versions."""

    def setUp(self):
        self.user = self.create_user()
        self.login()
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.request_obj = create_request(self.user)
        self.library = create_library(get_random_name())
        self.request_obj.libraries.add(self.library)

    def _upload(self, name, content, file_type="Biosafety"):
        response = self.client.post(
            "/api/requests/upload_files/",
            {
                "files": [SimpleUploadedFile(name, content)],
                "file_types": json.dumps([file_type]),
            },
        )
        self.assertEqual(response.status_code, 200)
        return FileRequest.objects.get(pk=response.json()["fileIds"][0])

    def _save_files(self, *files):
        response = self.client.post(
            f"/api/requests/{self.request_obj.pk}/edit/",
            {
                "data": json.dumps(
                    {
                        "description": self.request_obj.description,
                        "records": [{"pk": self.library.pk, "record_type": "Library"}],
                        "files": [f.pk for f in files],
                    }
                )
            },
        )
        self.assertEqual(response.status_code, 200, response.content)

    def _approve(self):
        self.library.status = 1
        self.library.save()

    def test_upload_records_checksum_and_metadata(self):
        file = self._upload("form.pdf", b"abc")
        self.assertEqual(
            file.sha256,
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )
        self.assertEqual(file.size, 3)
        self.assertEqual(file.uploaded_by, self.user)
        self.assertIsNotNone(file.uploaded_at)
        self.assertEqual(file.upload_meta["USER"]["id"], self.user.pk)
        self.assertIn("REMOTE_ADDR", file.upload_meta)
        self.assertIn("HTTP_USER_AGENT", file.upload_meta)

    def test_draft_removal_hard_deletes_and_logs(self):
        file = self._upload("form.pdf", b"abc")
        self._save_files(file)
        path = file.file.path
        self.assertTrue(os.path.exists(path))

        # The disk file goes only after the commit.
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            self._save_files()
        self.assertFalse(FileRequest.objects.filter(pk=file.pk).exists())
        self.assertTrue(os.path.exists(path))
        for callback in callbacks:
            callback()
        self.assertFalse(os.path.exists(path))
        log = FileRequestDeletion.objects.get()
        self.assertEqual(log.name, "form.pdf")
        self.assertEqual(log.sha256, file.sha256)
        self.assertEqual(log.deleted_by, self.user)
        self.assertEqual(log.request, self.request_obj)
        self.assertEqual(log.delete_meta["USER"]["id"], self.user.pk)
        history = self.client.get(f"/api/requests/{self.request_obj.pk}/file_history/")
        self.assertEqual(history.json()["deleted"][0]["sha256"], file.sha256)

    def test_removal_after_approval_archives_the_file(self):
        old = self._upload("form.pdf", b"v1")
        self._save_files(old)
        self._approve()
        new = self._upload("form.pdf", b"v2")

        self._save_files(new)

        old.refresh_from_db()
        new.refresh_from_db()
        self.assertIsNotNone(old.archived_at)
        self.assertEqual(old.archived_by, self.user)
        self.assertTrue(os.path.exists(old.file.path))
        self.assertEqual(new.replaces, old)
        self.assertEqual(FileRequestDeletion.objects.count(), 0)
        # The old version stays attached to the request, hidden from the files.
        self.assertIn(old, self.request_obj.files.all())
        files = self.client.get(f"/api/requests/{self.request_obj.pk}/get_files/")
        self.assertEqual([f["id"] for f in files.json()], [new.pk])
        history = self.client.get(
            f"/api/requests/{self.request_obj.pk}/file_history/"
        ).json()
        self.assertEqual([v["pk"] for v in history["versions"]], [old.pk])
        self.assertEqual(history["versions"][0]["replaced_by"], new.pk)
        self.assertEqual(history["versions"][0]["sha256"], old.sha256)

    def test_archived_files_survive_later_saves(self):
        old = self._upload("form.pdf", b"v1")
        self._save_files(old)
        self._approve()
        self._save_files()
        self._save_files()
        old.refresh_from_db()
        self.assertIn(old, self.request_obj.files.all())
        self.assertIsNotNone(old.archived_at)

    def test_removal_after_approval_without_replacement(self):
        old = self._upload("form.pdf", b"v1")
        self._save_files(old)
        self._approve()

        self._save_files()

        old.refresh_from_db()
        self.assertIsNotNone(old.archived_at)
        self.assertEqual(old.replaced_by.count(), 0)
        history = self.client.get(
            f"/api/requests/{self.request_obj.pk}/file_history/"
        ).json()
        self.assertIsNone(history["versions"][0]["replaced_by"])

    def test_locked_request_ignores_archived_files(self):
        """A non-staff owner re-saving an approved request unchanged is not
        a 'files' change just because an old version is attached."""
        owner = self.create_user("owner@test.io", "test", False)
        request_obj = create_request(owner)
        old = FileRequest.objects.create(
            name="old.pdf", archived_at=timezone.now(), archived_by=owner
        )
        request_obj.files.add(old)
        changed = RequestViewSet._changed_locked_fields(
            request_obj, {"records": [], "files": []}
        )
        self.assertNotIn("files", changed)

    def test_update_requires_the_http_request_in_the_serializer_context(self):
        serializer = RequestSerializer(self.request_obj)
        with self.assertRaises(KeyError):
            serializer.update(self.request_obj, {})
