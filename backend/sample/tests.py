import json

from common.models import Organization, PrincipalInvestigator
from common.tests import BaseTestCase
from common.utils import get_random_name
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from library_sample_shared.models import (
    BarcodeCounter,
    LibraryProtocol,
    AnalysisType,
    Organism,
    ReadLength,
)
from request.models import Request

from .models import NucleicAcidType, Sample

User = get_user_model()


def create_sample(name, status=0, save=True, read_length=None, index_type=None):
    organism = Organism(name="Organism")
    organism.save()

    if read_length is None:
        read_length = ReadLength(name="Read Length")
        read_length.save()

    library_protocol = LibraryProtocol(
        name="Protocol",
        type="DNA",
        provider="-",
        catalog="-",
        explanation="-",
        input_requirements="-",
        typical_application="-",
    )
    library_protocol.save()

    analysis_type = AnalysisType(name="Library Type")
    analysis_type.save()
    analysis_type.library_protocol.add(library_protocol)

    nat = NucleicAcidType(name="Nucleic Acid Type")
    nat.save()

    sample = Sample(
        name=name,
        status=status,
        organism_id=organism.pk,
        measured_value=1.0,
        read_length_id=read_length.pk,
        sequencing_depth=1,
        library_protocol_id=library_protocol.pk,
        analysis_type_id=analysis_type.pk,
        nucleic_acid_type_id=nat.pk,
    )

    if index_type:
        sample.index_type = index_type

    if save:
        sample.save()

    return sample


# Models


class TestSampleModel(TestCase):
    def setUp(self):
        self.sample = create_sample(get_random_name(), save=False)

    def test_barcode_generation(self):
        """
        Ensure the barcode counter is incremented and is assigned to a
        new sample.
        """
        prev_counter = BarcodeCounter.load().last_id
        self.assertEqual(self.sample.barcode, "")
        self.sample.save()

        new_counter = BarcodeCounter.load().last_id
        self.assertEqual(new_counter, prev_counter + 1)

        barcode = timezone.now().strftime("%y") + "S"
        barcode += "0" * (6 - len(str(new_counter))) + str(new_counter)

        updated_sample = Sample.objects.get(pk=self.sample.pk)
        self.assertEqual(updated_sample.barcode, barcode)


class NucleicAcidTypeTest(TestCase):
    def setUp(self):
        self.nucleic_acid_type = NucleicAcidType(name="NAT")

    def test_nucleic_acid_type_name(self):
        self.assertTrue(isinstance(self.nucleic_acid_type, NucleicAcidType))
        self.assertEqual(
            self.nucleic_acid_type.__str__(),
            self.nucleic_acid_type.name,
        )


# Views


class TestNucleicAcidTypes(BaseTestCase):
    def setUp(self):
        self.create_user("foo@bar.io", "foo-foo")
        self.client.login(email="foo@bar.io", password="foo-foo")
        self.na_type = NucleicAcidType(name=self._get_random_name())
        self.na_type.save()

    def test_nucleic_acid_type_list(self):
        """Ensure get nucleic acid types behaves correctly."""
        response = self.client.get(reverse("nucleic-acid-type-list"))
        data = response.json()
        na_types = [x["name"] for x in data]
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.na_type.name, na_types)


class TestSamples(BaseTestCase):
    """Tests for samples."""

    def setUp(self):
        self.user = self.create_user("foo@bar.io", "foo-foo")
        self.client.login(email="foo@bar.io", password="foo-foo")

        self.sample = create_sample(self._get_random_name())
        self.request = Request(user=self.user)
        self.request.save()
        self.request.samples.add(self.sample)

    def test_single_sample(self):
        """Ensure get single sample behaves correctly."""
        response = self.client.get(
            reverse(
                "samples-detail",
                kwargs={"pk": self.sample.pk},
            )
        )
        data = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.sample.name, data["name"])

    def test_single_sample_without_request(self):
        """A sample not yet attached to any request is readable, not a 500."""
        orphan = create_sample(self._get_random_name())
        response = self.client.get(reverse("samples-detail", kwargs={"pk": orphan.pk}))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIsNone(data["request_id"])
        self.assertIsNone(data["request_name"])

    def test_single_sample_invalid_id(self):
        """Ensure error is thrown if the id does not exist."""
        response = self.client.get(
            reverse(
                "samples-detail",
                kwargs={"pk": -1},
            )
        )
        self.assertEqual(response.status_code, 404)

    def test_multiple_samples(self):
        """Ensure get multiple samples behaves correctly."""
        sample1 = create_sample(get_random_name())
        sample2 = create_sample(get_random_name())
        sample3 = create_sample(get_random_name())

        request = Request(user=self.user)
        request.save()
        request.samples.add(*[sample1.pk, sample2.pk, sample3.pk])

        response = self.client.get(
            reverse("samples-list"),
            {"request_id": request.pk, "ids": json.dumps([sample1.pk, sample2.pk])},
        )
        data = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data["success"])
        samples = [x["name"] for x in data["data"]]
        self.assertIn(sample1.name, samples)
        self.assertIn(sample2.name, samples)
        self.assertNotIn(sample3.name, samples)

    def test_multiple_sample_contains_invalid(self):
        """
        Ensure get multiple samples containing invalid ids behaves correctly.
        """
        sample = create_sample(get_random_name())

        request = Request(user=self.user)
        request.save()
        request.samples.add(sample)

        response = self.client.get(
            reverse("samples-list"),
            {"request_id": request.pk, "ids": json.dumps([sample.pk, "blah"])},
        )
        data = response.json()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(data["success"])
        self.assertEqual(data["message"], "Invalid payload.")

    def test_add_sample(self):
        """Ensure add sample behaves correctly."""
        name = self._get_random_name()
        response = self.client.post(
            reverse("samples-list"),
            {
                "data": json.dumps(
                    [
                        {
                            "name": name,
                            "organism": self.sample.organism.pk,
                            "measured_value": 1.0,
                            "read_length": self.sample.read_length.pk,
                            "sequencing_depth": 1,
                            "library_protocol": self.sample.library_protocol.pk,
                            "analysis_type": self.sample.analysis_type.pk,
                            "nucleic_acid_type": self.sample.nucleic_acid_type.pk,
                        }
                    ]
                )
            },
        )
        data = response.json()
        self.assertEqual(response.status_code, 201)
        self.assertTrue(data["success"])
        self.assertEqual(name, data["data"][0]["name"])
        self.assertEqual("Sample", data["data"][0]["record_type"])

    def test_add_sample_contains_invalid(self):
        """Ensure add sample containing invalid data behaves correctly."""
        name = self._get_random_name()
        response = self.client.post(
            reverse("samples-list"),
            {
                "data": json.dumps(
                    [
                        {
                            "name": name,
                            "organism": self.sample.organism.pk,
                            "measured_value": 1,
                            "read_length": self.sample.read_length.pk,
                            "sequencing_depth": 1,
                            "library_protocol": self.sample.library_protocol.pk,
                            "analysis_type": self.sample.analysis_type.pk,
                            "nucleic_acid_type": self.sample.nucleic_acid_type.pk,
                        },
                        {
                            "name": self._get_random_name(),
                            "measured_value": -3,
                            "sequencing_depth": 1,
                        },
                    ]
                )
            },
        )
        data = response.json()
        self.assertEqual(response.status_code, 201)
        self.assertTrue(data["success"])
        self.assertIn("Invalid payload. Some records cannot be added.", data["message"])
        self.assertEqual(len(data["data"]), 1)
        self.assertEqual(name, data["data"][0]["name"])

    def test_add_sample_invalid_json(self):
        """Ensure error is thrown if the JSON object is empty."""
        response = self.client.post(reverse("samples-list"), {})
        data = response.json()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(data["success"])
        self.assertIn("Invalid payload.", data["message"])

    def test_add_sample_invalid_data(self):
        """Ensure error is thrown if the JSON object contains invalid data."""
        response = self.client.post(
            reverse("samples-list"),
            {
                "data": json.dumps(
                    [
                        {
                            "name": self._get_random_name(),
                        }
                    ]
                )
            },
        )
        data = response.json()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(data["success"])
        self.assertIn("Invalid payload.", data["message"])

    def test_update_sample(self):
        """Ensure update sample behaves correctly."""
        sample = create_sample(self._get_random_name())
        new_name = self._get_random_name()

        response = self.client.post(
            reverse("samples-edit"),
            {
                "data": json.dumps(
                    [
                        {
                            "pk": sample.pk,
                            "name": new_name,
                            "organism": sample.organism.pk,
                            "measured_value": 1.0,
                            "read_length": sample.read_length.pk,
                            "sequencing_depth": 1,
                            "library_protocol": sample.library_protocol.pk,
                            "analysis_type": sample.analysis_type.pk,
                            "nucleic_acid_type": sample.nucleic_acid_type.pk,
                        }
                    ]
                )
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertEqual(Sample.objects.get(pk=sample.pk).name, new_name)

    def test_update_sample_contains_invalid(self):
        """Ensure update sample containing invalid data behaves correctly."""
        sample1 = create_sample(self._get_random_name())
        sample2 = create_sample(self._get_random_name())
        new_name1 = self._get_random_name()
        new_name2 = self._get_random_name()

        response = self.client.post(
            reverse("samples-edit"),
            {
                "data": json.dumps(
                    [
                        {
                            "pk": sample1.pk,
                            "name": new_name1,
                            "organism": sample1.organism.pk,
                            "measured_value": 1.0,
                            "read_length": sample1.read_length.pk,
                            "sequencing_depth": 1,
                            "library_protocol": sample1.library_protocol.pk,
                            "analysis_type": sample1.analysis_type.pk,
                            "nucleic_acid_type": sample1.nucleic_acid_type.pk,
                        },
                        {
                            "pk": sample2.pk,
                            "name": new_name2,
                            "sample_id": sample2.pk,
                            "measured_value": -3,
                            "sequencing_depth": 1,
                        },
                    ]
                )
            },
        )
        data = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data["success"])
        self.assertIn(
            "Invalid payload. Some records cannot be updated.", data["message"]
        )
        self.assertEqual(Sample.objects.get(pk=sample1.pk).name, new_name1)
        self.assertEqual(Sample.objects.get(pk=sample2.pk).name, sample2.name)

    def test_add_sample_rejects_name_ending_with_special_character(self):
        """Ensure add sample rejects names ending with special characters."""
        response = self.client.post(
            reverse("samples-list"),
            {
                "data": json.dumps(
                    [
                        {
                            "name": "260429_04_SM_CnT_T180_utx1_H3K27me3_rep1_",
                            "organism": self.sample.organism.pk,
                            "measured_value": 1.0,
                            "read_length": self.sample.read_length.pk,
                            "sequencing_depth": 1,
                            "library_protocol": self.sample.library_protocol.pk,
                            "analysis_type": self.sample.analysis_type.pk,
                            "nucleic_acid_type": self.sample.nucleic_acid_type.pk,
                        }
                    ]
                )
            },
        )
        data = response.json()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(data["success"])
        self.assertEqual(data["message"], "Invalid payload.")

    def test_update_sample_rejects_name_ending_with_special_character(self):
        """Ensure update sample rejects names ending with special characters."""
        sample = create_sample(self._get_random_name())

        response = self.client.post(
            reverse("samples-edit"),
            {
                "data": json.dumps(
                    [
                        {
                            "pk": sample.pk,
                            "name": "260429_04_SM_CnT_T180_utx1_H3K27me3_rep1_",
                            "organism": sample.organism.pk,
                            "measured_value": 1.0,
                            "read_length": sample.read_length.pk,
                            "sequencing_depth": 1,
                            "library_protocol": sample.library_protocol.pk,
                            "analysis_type": sample.analysis_type.pk,
                            "nucleic_acid_type": sample.nucleic_acid_type.pk,
                        }
                    ]
                )
            },
        )
        data = response.json()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(data["success"])
        self.assertEqual(data["message"], "Invalid payload.")
        self.assertEqual(Sample.objects.get(pk=sample.pk).name, sample.name)

    def test_delete_sample(self):
        """Ensure delete sample behaves correctly."""
        sample = create_sample(self._get_random_name())
        response = self.client.delete(
            reverse(
                "samples-detail",
                kwargs={"pk": sample.pk},
            )
        )
        self.assertEqual(response.status_code, 204)

    def test_delete_sample_incorrect_id(self):
        """Ensure error is thrown if the id does not exist."""
        response = self.client.delete(
            reverse(
                "samples-detail",
                kwargs={"pk": -1},
            )
        )
        self.assertEqual(response.status_code, 404)


class TestSampleObjectPermissions(BaseTestCase):
    """A non-staff user must only reach samples of their own requests."""

    def setUp(self):
        self.owner = self.create_user("owner@bar.io", "foo-foo", is_staff=False)
        self.other = self.create_user("other@bar.io", "foo-foo", is_staff=False)
        self.staff = self.create_user("staff@bar.io", "foo-foo", is_staff=True)

        self.own_sample = create_sample(self._get_random_name())
        self.foreign_sample = create_sample(self._get_random_name())
        Request(user=self.owner).save()
        Request(user=self.other).save()
        Request.objects.get(user=self.owner).samples.add(self.own_sample)
        Request.objects.get(user=self.other).samples.add(self.foreign_sample)

        self.client.login(email="owner@bar.io", password="foo-foo")

    def _edit(self, sample):
        return self.client.post(
            reverse("samples-edit"),
            {
                "data": json.dumps(
                    [
                        {
                            "pk": sample.pk,
                            "name": "hijacked",
                            "organism": sample.organism.pk,
                            "measured_value": 1.0,
                            "read_length": sample.read_length.pk,
                            "sequencing_depth": 1,
                            "library_protocol": sample.library_protocol.pk,
                            "analysis_type": sample.analysis_type.pk,
                            "nucleic_acid_type": sample.nucleic_acid_type.pk,
                        }
                    ]
                )
            },
        )

    def test_list_only_own_samples(self):
        response = self.client.get(reverse("samples-list"))
        pks = [item["pk"] for item in response.json()["data"]]
        self.assertEqual(pks, [self.own_sample.pk])

    def test_retrieve_own_and_foreign(self):
        own = self.client.get(
            reverse("samples-detail", kwargs={"pk": self.own_sample.pk})
        )
        foreign = self.client.get(
            reverse("samples-detail", kwargs={"pk": self.foreign_sample.pk})
        )
        self.assertEqual(own.status_code, 200)
        self.assertEqual(foreign.status_code, 404)

    def test_delete_foreign_sample(self):
        response = self.client.delete(
            reverse("samples-detail", kwargs={"pk": self.foreign_sample.pk})
        )
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Sample.objects.filter(pk=self.foreign_sample.pk).exists())

    def test_edit_foreign_sample(self):
        self._edit(self.foreign_sample)
        self.foreign_sample.refresh_from_db()
        self.assertNotEqual(self.foreign_sample.name, "hijacked")

    def test_staff_still_sees_everything(self):
        self.client.login(email="staff@bar.io", password="foo-foo")
        response = self.client.get(
            reverse("samples-detail", kwargs={"pk": self.foreign_sample.pk})
        )
        self.assertEqual(response.status_code, 200)


class TestSamplePiPermissions(BaseTestCase):
    """A PI account reaches the samples of its group, not of other groups."""

    def setUp(self):
        org = Organization.objects.create(name=self._get_random_name())
        pi_a = PrincipalInvestigator.objects.create(
            name=self._get_random_name(), organization=org
        )
        pi_b = PrincipalInvestigator.objects.create(
            name=self._get_random_name(), organization=org
        )
        self.pi_user = self.create_user("pi@bar.io", "foo-foo", is_staff=False)
        self.member = self.create_user("member@bar.io", "foo-foo", is_staff=False)
        self.outsider = self.create_user("out@bar.io", "foo-foo", is_staff=False)
        for user, pi in (
            (self.pi_user, pi_a),
            (self.member, pi_a),
            (self.outsider, pi_b),
        ):
            user.pi = pi
            user.save()
        self.pi_user.is_pi = True
        self.pi_user.save()

        self.group_sample = create_sample(self._get_random_name())
        self.other_sample = create_sample(self._get_random_name())
        Request.objects.create(user=self.member).samples.add(self.group_sample)
        Request.objects.create(user=self.outsider).samples.add(self.other_sample)

        self.client.login(email="pi@bar.io", password="foo-foo")

    def test_pi_list_only_group_samples(self):
        response = self.client.get(reverse("samples-list"))
        pks = [item["pk"] for item in response.json()["data"]]
        self.assertEqual(pks, [self.group_sample.pk])

    def test_pi_retrieve_group_and_other_group(self):
        group = self.client.get(
            reverse("samples-detail", kwargs={"pk": self.group_sample.pk})
        )
        other = self.client.get(
            reverse("samples-detail", kwargs={"pk": self.other_sample.pk})
        )
        self.assertEqual(group.status_code, 200)
        self.assertEqual(other.status_code, 404)
