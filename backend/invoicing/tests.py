import json

from common.tests import BaseAPITestCase, BaseTestCase
from common.utils import get_random_name
from django.urls import reverse
from flowcell.tests import create_sequencer
from library_sample_shared.tests import create_library_protocol, create_read_length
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


# Historical pricing


class TestPriceBook(BaseTestCase):
    """PriceBook reads prices from simple_history as of a given date."""

    def setUp(self):
        from datetime import datetime, timezone as dt_timezone
        from invoicing.pricing import PriceBook

        self.sequencer = create_sequencer("NovaSeq SP (XP)")
        self.read_length = create_read_length("2x150")
        self.protocol = create_library_protocol("TruSeq Stranded mRNA")
        self.qc_protocol = create_library_protocol("Quality Control")

        # Initial prices
        self.fixed_cost = create_fixed_cost(self.sequencer, "340.00")
        self.seq_cost = create_sequencing_cost(
            self.sequencer, self.read_length, "1415.39"
        )
        self.prep_cost = create_preparation_cost(self.protocol, "124.35")
        self.qc_cost = create_preparation_cost(self.qc_protocol, "86.32")

        self.price_book = PriceBook()
        self.base_date = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)

    def test_fixed_price_current(self):
        price = self.price_book.fixed(self.sequencer.pk, self.base_date)
        self.assertEqual(str(price), "340.00")

    def test_sequencing_price_current(self):
        price = self.price_book.sequencing(
            self.sequencer.pk, self.read_length.pk, self.base_date
        )
        self.assertEqual(str(price), "1415.39")

    def test_preparation_price_current(self):
        price = self.price_book.preparation(self.protocol.pk, self.base_date)
        self.assertEqual(str(price), "124.35")

    def test_qc_price_by_name(self):
        price = self.price_book.preparation_by_name("Quality Control", self.base_date)
        self.assertEqual(str(price), "86.32")

    def test_price_history_updates(self):
        """Changing a price records a history row and PriceBook uses the right one by date."""
        from datetime import datetime, timezone as dt_timezone

        # Price change via save() records history
        old_price = str(self.fixed_cost.price)
        self.fixed_cost.price = "400.00"
        self.fixed_cost.save()
        self.price_book = PriceBook()

        before_change = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        after_change = datetime(2026, 12, 31, tzinfo=dt_timezone.utc)

        # Before change -> old price
        self.assertEqual(
            str(self.price_book.fixed(self.sequencer.pk, before_change)), old_price
        )
        # After change -> new price
        self.assertEqual(
            str(self.price_book.fixed(self.sequencer.pk, after_change)), "400.00"
        )

    def test_sequencing_price_history_updates(self):
        from datetime import datetime, timezone as dt_timezone

        old_price = str(self.seq_cost.price)
        self.seq_cost.price = "1500.00"
        self.seq_cost.save()
        self.price_book = PriceBook()

        before_change = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        after_change = datetime(2026, 12, 31, tzinfo=dt_timezone.utc)

        self.assertEqual(
            str(
                self.price_book.sequencing(
                    self.sequencer.pk, self.read_length.pk, before_change
                )
            ),
            old_price,
        )
        self.assertEqual(
            str(
                self.price_book.sequencing(
                    self.sequencer.pk, self.read_length.pk, after_change
                )
            ),
            "1500.00",
        )

    def test_preparation_price_history_updates(self):
        from datetime import datetime, timezone as dt_timezone

        old_price = str(self.prep_cost.price)
        self.prep_cost.price = "130.00"
        self.prep_cost.save()
        self.price_book = PriceBook()

        before_change = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        after_change = datetime(2026, 12, 31, tzinfo=dt_timezone.utc)

        self.assertEqual(
            str(self.price_book.preparation(self.protocol.pk, before_change)), old_price
        )
        self.assertEqual(
            str(self.price_book.preparation(self.protocol.pk, after_change)), "130.00"
        )

    def test_missing_key_returns_zero(self):
        other_sequencer = create_sequencer("Other")
        self.assertEqual(self.price_book.fixed(other_sequencer.pk, self.base_date), 0)
        self.assertEqual(
            self.price_book.sequencing(
                self.sequencer.pk, create_read_length("2x75").pk, self.base_date
            ),
            0,
        )
        self.assertEqual(
            self.price_book.preparation(
                create_library_protocol("Other").pk, self.base_date
            ),
            0,
        )

    def test_archived_price_returns_zero(self):
        """Archiving a price means it was not billable in that period."""
        from datetime import datetime, timezone as dt_timezone

        self.fixed_cost.archived = True
        self.fixed_cost.save()
        self.price_book = PriceBook()

        after_archive = datetime(2026, 12, 31, tzinfo=dt_timezone.utc)
        price = self.price_book.fixed(self.sequencer.pk, after_archive)
        self.assertEqual(str(price), "0")


class TestInvoicingHistoricalPrices(BaseAPITestCase):
    """Invoicing serializer uses PriceBook for historical cost calculation."""

    def setUp(self):
        from datetime import datetime, timezone as dt_timezone
        from django.contrib.auth import get_user_model
        from flowcell.models import Flowcell
        from index_generator.tests import create_pool
        from library.models import Library
        from request.models import Request
        from request.tests import create_request

        self.create_user()
        self.login()
        User = get_user_model()
        self.user = User.objects.first()
        self.sequencer = create_sequencer("NovaSeq SP (XP)")
        self.read_length = create_read_length("2x150")
        self.protocol = create_library_protocol("TruSeq Stranded mRNA")
        self.qc_protocol = create_library_protocol("Quality Control")

        # Prices
        create_fixed_cost(self.sequencer, "340.00")
        create_sequencing_cost(self.sequencer, self.read_length, "1415.39")
        create_preparation_cost(self.protocol, "124.35")
        create_preparation_cost(self.qc_protocol, "86.32")

        # Request with flowcell in January 2026
        self.request = create_request(self.user)
        self.request.sequenced = True
        self.request.save()

        self.flowcell = Flowcell.objects.create(
            flowcell_id="HISTFC001",
            sequencer=self.sequencer,
        )
        Flowcell.objects.filter(pk=self.flowcell.pk).update(
            create_time=datetime(2026, 1, 15, tzinfo=dt_timezone.utc)
        )
        self.flowcell.refresh_from_db()
        self.flowcell.requests.add(self.request)

        self.pool = create_pool(self.user)
        self.flowcell.lanes.create(name="1", pool=self.pool)

        self.library = Library.objects.create(
            library_protocol=self.protocol,
            read_length=self.read_length,
            sequencing_depth=100,
        )
        self.request.libraries.add(self.library)
        self.pool.libraries.add(self.library)

    def test_invoicing_uses_price_at_flowcell_date(self):
        """Invoice for Jan 2026 uses prices in force on flowcell date, not today."""
        from django.urls import reverse

        # Change price AFTER the flowcell date (records history via save)
        fixed = FixedCosts.objects.get(sequencer=self.sequencer)
        fixed.price = "500.00"
        fixed.save()

        # Query Jan 2026
        response = self.client.get(
            reverse("invoicing-list"),
            {"start": "2026-01", "end": "2026-01"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertGreater(len(response.data), 0, f"no rows: {response.data}")

        row = next(r for r in response.data if r["request"] == self.request.name)
        # Fixed cost should be old price (340), not new (500)
        self.assertEqual(row["fixed_costs"], 340.00)
        # Total reflects old fixed cost
        self.assertIn("total_costs", row)

    def test_preparation_billed_once_when_flowcells_span_months(self):
        """A request with a library on a later-month flowcell pays prep once."""
        from datetime import datetime, timezone as dt_timezone
        from django.urls import reverse
        from flowcell.models import Flowcell
        from index_generator.tests import create_pool
        from library.models import Library

        flowcell = Flowcell.objects.create(
            flowcell_id="HISTFC002", sequencer=self.sequencer
        )
        Flowcell.objects.filter(pk=flowcell.pk).update(
            create_time=datetime(2026, 2, 3, tzinfo=dt_timezone.utc)
        )
        flowcell.requests.add(self.request)
        pool = create_pool(self.user)
        flowcell.lanes.create(name="1", pool=pool)
        library = Library.objects.create(
            library_protocol=self.protocol,
            read_length=self.read_length,
            sequencing_depth=100,
        )
        self.request.libraries.add(library)
        pool.libraries.add(library)

        def prep(start, end):
            response = self.client.get(
                reverse("invoicing-list"), {"start": start, "end": end}
            )
            row = next(r for r in response.data if r["request"] == self.request.name)
            return row["preparation_costs"]

        # 2 libraries x Quality Control price, in the month of the first flowcell
        from decimal import Decimal

        two_preps = Decimal("172.64")
        self.assertEqual(prep("2026-01", "2026-01"), two_preps)
        self.assertEqual(prep("2026-02", "2026-02"), 0)
        self.assertEqual(prep("2026-01", "2026-02"), two_preps)

    def _prep_by_month(self, request, start, end):
        response = self.client.get(
            reverse("invoicing-list"), {"start": start, "end": end}
        )
        row = next(r for r in response.data if r["request"] == request.name)
        return row["preparation_costs"]

    def _load_flowcell(self, request, flowcell_id, day, pool):
        from datetime import datetime, timezone as dt_timezone
        from flowcell.models import Flowcell

        flowcell = Flowcell.objects.create(
            flowcell_id=flowcell_id, sequencer=self.sequencer
        )
        Flowcell.objects.filter(pk=flowcell.pk).update(
            create_time=datetime(*day, tzinfo=dt_timezone.utc)
        )
        flowcell.requests.add(request)
        flowcell.lanes.create(name="1", pool=pool)

    def test_preparation_all_libraries_in_first_month_remainder_free(self):
        """4 libraries, 2 sequenced in Jan and 2 in Feb: Jan bills all 4, Feb 0."""
        from decimal import Decimal
        from index_generator.tests import create_pool
        from library.models import Library

        # setUp: 1 library on the Jan flowcell. Add 1 more there, 2 in Feb.
        extra_jan = Library.objects.create(
            library_protocol=self.protocol,
            read_length=self.read_length,
            sequencing_depth=100,
        )
        self.request.libraries.add(extra_jan)
        self.pool.libraries.add(extra_jan)

        feb_pool = create_pool(self.user)
        for _ in range(2):
            library = Library.objects.create(
                library_protocol=self.protocol,
                read_length=self.read_length,
                sequencing_depth=100,
            )
            self.request.libraries.add(library)
            feb_pool.libraries.add(library)
        self._load_flowcell(self.request, "HISTFC003", (2026, 2, 3), feb_pool)

        four_preps = 4 * Decimal("86.32")
        prep = self._prep_by_month
        self.assertEqual(prep(self.request, "2026-01", "2026-01"), four_preps)
        self.assertEqual(prep(self.request, "2026-02", "2026-02"), 0)
        self.assertEqual(prep(self.request, "2026-01", "2026-02"), four_preps)

    def test_preparation_all_samples_in_first_month_remainder_free(self):
        """Samples only (no libraries): 4 samples, 2 in Jan and 2 in Feb."""
        from decimal import Decimal
        from index_generator.tests import create_pool
        from request.tests import create_request
        from sample.tests import create_sample

        request = create_request(self.user)
        request.sequenced = True
        request.save()

        jan_pool = create_pool(self.user)
        feb_pool = create_pool(self.user)
        for i, pool in enumerate([jan_pool, jan_pool, feb_pool, feb_pool]):
            sample = create_sample(f"split_sample_{i}")
            sample.library_protocol = self.protocol
            sample.read_length = self.read_length
            sample.save()
            request.samples.add(sample)
            pool.samples.add(sample)
        self._load_flowcell(request, "HISTFC004", (2026, 1, 20), jan_pool)
        self._load_flowcell(request, "HISTFC005", (2026, 2, 3), feb_pool)

        four_preps = 4 * Decimal("124.35")
        prep = self._prep_by_month
        self.assertEqual(prep(request, "2026-01", "2026-01"), four_preps)
        self.assertEqual(prep(request, "2026-02", "2026-02"), 0)
        self.assertEqual(prep(request, "2026-01", "2026-02"), four_preps)


class TestInvoicingPricesPeriods(BaseAPITestCase):
    """/api/invoicing_prices/: prices per period, archived costs included."""

    def setUp(self):
        from datetime import datetime, timezone as dt_timezone

        self.create_user()
        self.login()
        self.sequencer = create_sequencer("TestSeq")
        self.read_length = create_read_length("2x150")
        self.fixed = create_fixed_cost(self.sequencer, 100)
        self.seq = create_sequencing_cost(self.sequencer, self.read_length, 200)
        self.utc = dt_timezone.utc
        self.datetime = datetime

    def _set_history(self, model, obj, *dates):
        """Date the history rows of obj (oldest first)."""
        rows = list(model.history.filter(id=obj.pk).order_by("history_id"))
        self.assertEqual(len(rows), len(dates))
        for row, date in zip(rows, dates):
            model.history.filter(history_id=row.history_id).update(history_date=date)

    def _get(self, start, end=None):
        response = self.client.get(
            reverse("invoicing-prices-list"), {"start": start, "end": end or start}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.json()

    def test_costs_archived_later_still_listed_for_earlier_month(self):
        d = self.datetime
        self.fixed.archived = True
        self.fixed.save()
        self._set_history(
            FixedCosts,
            self.fixed,
            d(2026, 1, 1, tzinfo=self.utc),
            d(2026, 6, 10, tzinfo=self.utc),
        )
        self.fixed.refresh_from_db()
        self.assertTrue(self.fixed.archived)  # stays archived

        april = self._get("2026-04")["fixed_costs"]
        self.assertEqual(len(april), 1)
        self.assertEqual(april[0]["name"], "TestSeq")
        self.assertEqual(april[0]["price"], 100.0)
        self.assertEqual(april[0]["valid_from"], "2026-04-01")
        self.assertEqual(april[0]["valid_to"], "2026-04-30")
        # After the archiving the price is not billable: not listed.
        self.assertEqual(self._get("2026-07")["fixed_costs"], [])

    def test_price_change_inside_month_is_the_price_of_the_whole_month(self):
        """Prices change per month: a change on the 16th counts from the 1st."""
        d = self.datetime
        self.seq.price = "250.00"
        self.seq.save()
        self._set_history(
            SequencingCosts,
            self.seq,
            d(2026, 1, 1, tzinfo=self.utc),
            d(2026, 5, 16, tzinfo=self.utc),
        )
        may = self._get("2026-05")["sequencing_costs"]
        self.assertEqual(
            [(r["name"], r["price"], r["valid_from"], r["valid_to"]) for r in may],
            [("TestSeq 2x150", 250.0, "2026-05-01", "2026-05-31")],
        )
        april = self._get("2026-04")["sequencing_costs"]
        self.assertEqual(
            [(r["price"], r["valid_to"]) for r in april], [(200.0, "2026-04-30")]
        )

    def test_requires_admin(self):
        self.client.logout()
        response = self.client.get(reverse("invoicing-prices-list"))
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestPriceChangesPerMonth(BaseTestCase):
    """A history row counts from the first day of its (Berlin) month."""

    def setUp(self):
        self.sequencer = create_sequencer("TestSeq")
        self.cost = create_fixed_cost(self.sequencer, "100.00")

    def _at(self, *args):
        from datetime import datetime, timezone as dt_timezone

        return datetime(*args, tzinfo=dt_timezone.utc)

    def _history(self, *dates):
        """Date the history rows of the cost, oldest first."""
        rows = list(FixedCosts.history.filter(id=self.cost.pk).order_by("history_id"))
        self.assertEqual(len(rows), len(dates))
        for row, date in zip(rows, dates):
            FixedCosts.history.filter(history_id=row.history_id).update(
                history_date=date
            )

    def _price(self, when):
        return str(PriceBook().fixed(self.sequencer.pk, when))

    def _change_to(self, price):
        self.cost.price = price
        self.cost.save()

    def test_a_change_on_the_15th_is_the_price_of_the_whole_month(self):
        self._change_to("120.00")
        self._history(self._at(2026, 3, 2, 12), self._at(2026, 5, 15, 10))
        self.assertEqual(self._price(self._at(2026, 4, 30, 12)), "100.00")
        # before the 15th, even in the first hours of the month (UTC midnight is 02:00 in Berlin)
        self.assertEqual(self._price(self._at(2026, 5, 1, 0, 30)), "120.00")
        self.assertEqual(self._price(self._at(2026, 5, 14, 12)), "120.00")
        self.assertEqual(self._price(self._at(2026, 5, 31, 12)), "120.00")
        self.assertEqual(self._price(self._at(2026, 6, 2, 12)), "120.00")

    def test_the_last_change_of_a_month_is_the_price_of_the_month(self):
        self._change_to("120.00")
        self._change_to("130.00")
        self._history(
            self._at(2026, 3, 2), self._at(2026, 5, 15), self._at(2026, 5, 20)
        )
        self.assertEqual(self._price(self._at(2026, 5, 3)), "130.00")
        self.assertEqual(self._price(self._at(2026, 4, 3)), "100.00")

    def test_the_month_is_the_berlin_month(self):
        """31 May 22:30 UTC is 1 June 00:30 in Berlin: the change belongs to June."""
        self._change_to("120.00")
        self._history(self._at(2026, 3, 2), self._at(2026, 5, 31, 22, 30))
        self.assertEqual(self._price(self._at(2026, 5, 31, 12)), "100.00")
        self.assertEqual(self._price(self._at(2026, 6, 1, 12)), "120.00")

    def test_an_archiving_counts_for_the_whole_month_too(self):
        self.cost.archived = True
        self.cost.save()
        self._history(self._at(2026, 3, 2), self._at(2026, 6, 10))
        self.assertEqual(self._price(self._at(2026, 5, 31, 12)), "100.00")
        self.assertEqual(self._price(self._at(2026, 6, 1, 12)), "0")
