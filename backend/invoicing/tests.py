import json
from datetime import timedelta

from common.tests import BaseAPITestCase, BaseTestCase
from common.utils import get_random_name
from django.urls import reverse
from django.utils import timezone
from flowcell.models import Flowcell, Lane
from flowcell.tests import create_flowcell, create_sequencer
from index_generator.tests import create_pool
from library.tests import create_library
from library_sample_shared.tests import create_library_protocol, create_read_length
from request.tests import create_request
from rest_framework import status

from .models import (
    FixedCosts,
    LibraryPreparationCosts,
    SequencingCosts,
)
from .pricing import PriceBook


def create_fixed_cost(sequencer, price):
    fixed_cost = FixedCosts(sequencer=sequencer, price=price)
    fixed_cost.save()
    return fixed_cost


def create_preparation_cost(library_protocol, price):
    preparation_cost = LibraryPreparationCosts(
        library_protocol=library_protocol,
        price=price,
    )
    preparation_cost.save()
    return preparation_cost


def create_sequencing_cost(sequencer, read_length, price):
    sequencing_cost = SequencingCosts(
        sequencer=sequencer,
        read_length=read_length,
        price=price,
    )
    sequencing_cost.save()
    return sequencing_cost


# Models


class TestFixedCostsModel(BaseTestCase):
    def setUp(self):
        self.sequencer = create_sequencer(get_random_name())
        self.cost = create_fixed_cost(self.sequencer, 10)

    def test_name(self):
        self.assertEqual(str(self.cost), self.sequencer.name)
        self.assertEqual(self.cost.price_amount, f"{self.cost.price} €")


class TestLibraryPreparationCostsModel(BaseTestCase):
    def setUp(self):
        self.library_protocol = create_library_protocol(get_random_name())
        self.cost = create_preparation_cost(self.library_protocol, 10)

    def test_name(self):
        self.assertEqual(str(self.cost), self.library_protocol.name)
        self.assertEqual(self.cost.price_amount, f"{self.cost.price} €")


class TestSequencingCostsModel(BaseTestCase):
    def setUp(self):
        self.sequencer = create_sequencer(get_random_name())
        self.read_length = create_read_length(get_random_name())
        self.cost = create_sequencing_cost(self.sequencer, self.read_length, 10)

    def test_name(self):
        self.assertEqual(
            str(self.cost), f"{self.sequencer.name} {self.read_length.name}"
        )
        self.assertEqual(self.cost.price_amount, f"{self.cost.price} €")


# Views


class TestFixedCostsViewSet(BaseAPITestCase):
    def setUp(self):
        self.create_user()
        self.login()

        sequencer = create_sequencer(get_random_name())
        self.cost = create_fixed_cost(sequencer, 10)

    def test_costs_list(self):
        """Ensure get fixed costs list behaves correctly."""
        response = self.client.get(reverse("fixed-costs-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        costs = [x["name"] for x in response.data]
        self.assertIn(str(self.cost), costs)

    def test_update_price(self):
        """Ensure update price behaves correctly."""
        response = self.client.patch(
            path=reverse("fixed-costs-detail", kwargs={"pk": self.cost.pk}),
            data=json.dumps({"price": 15}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        updated_cost = FixedCosts.objects.get(pk=self.cost.pk)
        self.assertEqual(updated_cost.price, 15)

    def test_non_staff(self):
        self.create_user("non-staff@test.io", "test", False)
        self.login("non-staff@test.io", "test")
        response = self.client.get(reverse("fixed-costs-list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class TestLibraryPreparationCostsViewSet(BaseAPITestCase):
    def setUp(self):
        self.create_user()
        self.login()

        library_protocol = create_library_protocol(get_random_name())
        self.cost = create_preparation_cost(library_protocol, 10)

    def test_costs_list(self):
        """Ensure get library preparation costs list behaves correctly."""
        response = self.client.get(reverse("library-preparation-costs-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        costs = [x["name"] for x in response.data]
        self.assertIn(str(self.cost), costs)

    def test_update_price(self):
        """Ensure update price behaves correctly."""
        response = self.client.put(
            path=reverse(
                "library-preparation-costs-detail", kwargs={"pk": self.cost.pk}
            ),
            data=json.dumps(
                {
                    "id": self.cost.pk,
                    "price": 15,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        updated_cost = LibraryPreparationCosts.objects.get(pk=self.cost.pk)
        self.assertEqual(updated_cost.price, 15)

    def test_non_staff(self):
        self.create_user("non-staff@test.io", "test", False)
        self.login("non-staff@test.io", "test")
        response = self.client.get(reverse("library-preparation-costs-list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class TestSequencingCostsViewSet(BaseAPITestCase):
    def setUp(self):
        self.create_user()
        self.login()

        sequencer = create_sequencer(get_random_name())
        read_length = create_read_length(get_random_name())
        self.cost = create_sequencing_cost(sequencer, read_length, 10)

    def test_costs_list(self):
        """Ensure get sequencing costs list behaves correctly."""
        response = self.client.get(reverse("sequencing-costs-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        costs = [x["name"] for x in response.data]
        self.assertIn(str(self.cost), costs)

    def test_update_price(self):
        """Ensure update price behaves correctly."""
        response = self.client.patch(
            path=reverse("sequencing-costs-detail", kwargs={"pk": self.cost.pk}),
            data=json.dumps({"price": 15}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        updated_cost = SequencingCosts.objects.get(pk=self.cost.pk)
        self.assertEqual(updated_cost.price, 15)

    def test_non_staff(self):
        self.create_user("non-staff@test.io", "test", False)
        self.login("non-staff@test.io", "test")
        response = self.client.get(reverse("sequencing-costs-list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class TestInvoicingViewSet(BaseAPITestCase):
    """Tests for the main Invoicing ViewSet."""

    def setUp(self):
        self.create_user()
        self.login()

    def test_list(self):
        response = self.client.get(reverse("invoicing-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class TestPriceBook(BaseTestCase):
    def setUp(self):
        self.sequencer = create_sequencer(get_random_name())
        self.cost = create_fixed_cost(self.sequencer, 100)
        self.created = timezone.now() - timedelta(days=60)
        # Pretend the first price was set 60 days ago, then raised 10 days ago.
        FixedCosts.history.filter(id=self.cost.pk).update(history_date=self.created)
        self.cost.price = 200
        self.cost.save()
        FixedCosts.history.filter(id=self.cost.pk, price=200).update(
            history_date=timezone.now() - timedelta(days=10)
        )

    def test_price_in_force_on_date(self):
        prices = PriceBook(historical=True)
        sid = self.sequencer.pk
        old = timezone.now() - timedelta(days=30)
        new = timezone.now() - timedelta(days=5)
        self.assertEqual(prices.fixed(sid, old), 100)
        self.assertEqual(prices.fixed(sid, new), 200)
        self.assertFalse(prices.gap)

    def test_current_prices_ignore_the_date(self):
        prices = PriceBook(historical=False)
        old = timezone.now() - timedelta(days=30)
        self.assertEqual(prices.fixed(self.sequencer.pk, old), 200)

    def test_gap_when_price_predates_history(self):
        prices = PriceBook(historical=True)
        before = self.created - timedelta(days=30)
        self.assertEqual(prices.fixed(self.sequencer.pk, before), 0)
        self.assertTrue(prices.gap)

    def test_archived_price_is_zero_not_a_gap(self):
        self.cost.archived = True
        self.cost.save()
        prices = PriceBook(historical=True)
        self.assertEqual(prices.fixed(self.sequencer.pk, timezone.now()), 0)
        self.assertFalse(prices.gap)


class TestInvoicingHistoricalPrices(BaseAPITestCase):
    def setUp(self):
        user = self.create_user()
        self.login()

        self.read_length = create_read_length(get_random_name())
        self.sequencer = create_sequencer(get_random_name(), lanes=1)
        library = create_library(get_random_name(), read_length=self.read_length)
        request = create_request(user)
        request.sequenced = True
        request.save()
        request.libraries.add(library)
        pool = create_pool(user)
        pool.libraries.add(library)
        flowcell = create_flowcell(get_random_name(), self.sequencer)
        flowcell.requests.add(request)
        lane = Lane(name="Lane 1", pool=pool)
        lane.save()
        flowcell.lanes.add(lane)

        self.flowcell_time = timezone.now() - timedelta(days=65)
        Flowcell.objects.filter(pk=flowcell.pk).update(create_time=self.flowcell_time)
        self.month = self.flowcell_time.strftime("%Y-%m")

        self.cost = create_fixed_cost(self.sequencer, 100)

    def get_fixed_costs(self, **params):
        response = self.client.get(
            reverse("invoicing-list"),
            {"start": self.month, "end": self.month, **params},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        return response, response.data[0]["fixed_costs"]

    def set_history_date(self, price, when):
        FixedCosts.history.filter(id=self.cost.pk, price=price).update(
            history_date=when
        )

    def test_flowcell_is_priced_with_the_price_in_force_at_its_date(self):
        self.set_history_date(100, self.flowcell_time - timedelta(days=5))
        self.cost.price = 200
        self.cost.save()  # raised after the flowcell ran

        response, historical = self.get_fixed_costs()
        self.assertEqual(historical, 100)
        self.assertNotIn("X-Price-Warning", response)

        response, current = self.get_fixed_costs(historical="false")
        self.assertEqual(current, 200)
        self.assertNotIn("X-Price-Warning", response)

    def test_falls_back_to_current_prices_with_warning_on_missing_history(self):
        # The only history record is newer than the flowcell.
        self.set_history_date(100, self.flowcell_time + timedelta(days=5))

        response, fixed_costs = self.get_fixed_costs()
        self.assertEqual(fixed_costs, 100)
        self.assertIn("X-Price-Warning", response)
