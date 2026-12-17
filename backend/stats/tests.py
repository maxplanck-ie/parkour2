import json

from common.tests import BaseTestCase
from common.utils import get_random_name
from django.apps import apps
from flowcell.tests import create_flowcell, create_sequencer
from index_generator.tests import create_pool
from library.tests import create_library
from request.tests import create_request
from sample.tests import create_sample

Flowcell = apps.get_model("flowcell", "Flowcell")
Lane = apps.get_model("flowcell", "Lane")


class TestRunStatistics(BaseTestCase):
    def setUp(self):
        self.user = self.create_user()
        self.login()

    def test_flowcell_list(self):
        library1 = create_library(get_random_name(), 4)
        library2 = create_library(get_random_name(), 4)
        sample1 = create_sample(get_random_name(), 4)
        sample2 = create_sample(get_random_name(), 4)

        request = create_request(self.user)
        request.libraries.add(library1)
        request.libraries.add(library2)
        request.samples.add(sample1)
        request.samples.add(sample2)

        pool = create_pool(self.user)
        pool.libraries.add(library1)
        pool.libraries.add(library2)
        pool.samples.add(sample1)
        pool.samples.add(sample2)

        sequencer = create_sequencer(get_random_name(), lanes=8)
        flowcell = create_flowcell(get_random_name(), sequencer)

        lanes = []
        matrix = []
        for i in range(8):
            name = f"Lane {i + 1}"
            lane = Lane(name=name, pool=pool)
            lane.save()

            lanes.append(lane.pk)
            matrix.append({"name": name, "read_1": i + 1, "aligned_spike_in": i + 0.5})

        flowcell.lanes.add(*lanes)
        flowcell.matrix = matrix
        flowcell.save()

        response = self.client.get("/api/run_statistics/")
        data = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(data), 8)
        self.assertEqual(data[0]["name"], "Lane 1")
        self.assertEqual(data[0]["sequencer"], flowcell.sequencer.name)
        self.assertEqual(data[0]["read_length"], library1.read_length.name)
        self.assertEqual(data[0]["read_1"], 1)
        self.assertEqual(data[0]["aligned_spike_in"], 0.5)

    def test_upload_flowcell_matrix(self):
        sequencer = create_sequencer(get_random_name(), lanes=8)
        flowcell = create_flowcell(get_random_name(), sequencer)

        matrix = [
            {
                "name": "Lane 1",
                "density": None,
                "cluster_pf": None,
                "reads_pf": None,
                "undetermined_indices": None,
                "aligned_spike_in": None,
                "read_1": None,
                "read_2": None,
                "read_3": None,
                "read_4": None,
            },
            {
                "name": "Lane 2",
            },
        ]

        response = self.client.post(
            "/api/run_statistics/upload/",
            {
                "flowcell_id": flowcell.flowcell_id,
                "matrix": json.dumps(matrix),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        updated_flowcell = Flowcell.objects.get(pk=flowcell.pk)
        self.assertEqual(updated_flowcell.matrix, matrix)

    def test_upload_flowcell_matrix_invalid_flowcell_id(self):
        flowcell_id = get_random_name()
        response = self.client.post(
            "/api/run_statistics/upload/",
            {
                "flowcell_id": flowcell_id,
            },
        )
        data = response.json()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(data["success"])
        self.assertEqual(
            data["message"],
            f'Flowcell with id "{flowcell_id}" doesn\'t exist.',
        )

    def test_upload_flowcell_matrix_invalid_matrix(self):
        sequencer = create_sequencer(get_random_name(), lanes=8)
        flowcell = create_flowcell(get_random_name(), sequencer)

        response = self.client.post(
            "/api/run_statistics/upload/",
            {
                "flowcell_id": flowcell.flowcell_id,
            },
        )

        data = response.json()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(data["success"])
        self.assertEqual(data["message"], "Invalid matrix data.")

    def _patch_cell(self, flowcell, payload):
        return self.client.patch(
            f"/api/run_statistics/{flowcell.pk}/cell/",
            json.dumps(payload),
            content_type="application/json",
        )

    def test_edit_cell(self):
        flowcell = create_flowcell(
            get_random_name(), create_sequencer(get_random_name())
        )
        flowcell.matrix = [{"name": "Lane 1", "read_1": 1}, {"name": "Lane 2"}]
        flowcell.save()

        response = self._patch_cell(
            flowcell, {"key": "Lane 2", "field": "facility_comment", "value": "ok"}
        )
        self.assertEqual(response.status_code, 200)
        self._patch_cell(flowcell, {"key": "Lane 1", "field": "read_1", "value": 2.5})
        self._patch_cell(flowcell, {"key": "Lane 1", "field": "read_1", "value": None})

        flowcell.refresh_from_db()
        self.assertEqual(
            flowcell.matrix,
            [
                {"name": "Lane 1", "read_1": None},
                {"name": "Lane 2", "facility_comment": "ok"},
            ],
        )
        latest = flowcell.history.latest()
        self.assertEqual(latest.history_user, self.user)
        self.assertEqual(latest.prev_record.matrix[0]["read_1"], 2.5)

    def test_edit_cell_rejected(self):
        flowcell = create_flowcell(
            get_random_name(), create_sequencer(get_random_name())
        )
        flowcell.matrix = [{"name": "Lane 1", "run_outcome": "ok"}]
        flowcell.save()

        for payload, status in [
            ({"key": "Lane 1", "field": "name", "value": "x"}, 400),
            ({"key": "Lane 1", "field": "phix", "value": 1}, 400),
            ({"key": "Lane 1", "field": "run_outcome", "value": ["a"]}, 400),
            ({"key": "Lane 1", "field": "run_outcome", "value": "x" * 2001}, 400),
            ({"key": "Lane 9", "field": "run_outcome", "value": "x"}, 404),
        ]:
            self.assertEqual(self._patch_cell(flowcell, payload).status_code, status)

        flowcell.refresh_from_db()
        self.assertEqual(flowcell.matrix, [{"name": "Lane 1", "run_outcome": "ok"}])


class TestSequencesStatistics(BaseTestCase):
    def setUp(self):
        self.user = self.create_user()
        self.login()

    def test_flowcell_list(self):
        library1 = create_library(get_random_name(), 4)
        library2 = create_library(get_random_name(), 4)
        sample1 = create_sample(get_random_name(), 4)
        sample2 = create_sample(get_random_name(), 4)

        request = create_request(self.user)
        request.libraries.add(library1)
        request.libraries.add(library2)
        request.samples.add(sample1)
        request.samples.add(sample2)

        pool = create_pool(self.user)
        pool.libraries.add(library1)
        pool.libraries.add(library2)
        pool.samples.add(sample1)
        pool.samples.add(sample2)

        sequencer = create_sequencer(get_random_name(), lanes=8)
        flowcell = create_flowcell(get_random_name(), sequencer)
        sequences = [
            {"barcode": library1.barcode},
            {"barcode": library2.barcode},
            {"barcode": sample1.barcode},
            {"barcode": sample2.barcode},
        ]

        lanes = []
        for i in range(8):
            name = f"Lane {i + 1}"
            lane = Lane(name=name, pool=pool)
            lane.save()
            lanes.append(lane.pk)

        flowcell.lanes.add(*lanes)
        flowcell.sequences = sequences
        flowcell.save()

        response = self.client.get("/api/sequences_statistics/")
        data = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(data), 4)
        self.assertEqual(data[0]["sequencer"], flowcell.sequencer.name)

    def test_upload_flowcell_sequences(self):
        sequencer = create_sequencer(get_random_name(), lanes=8)
        flowcell = create_flowcell(get_random_name(), sequencer)

        sequences = [
            {"barcode": "barcode"},
            {"barcode": "barcode"},
        ]

        response = self.client.post(
            "/api/sequences_statistics/upload/",
            {
                "flowcell_id": flowcell.flowcell_id,
                "sequences": json.dumps(sequences),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        updated_flowcell = Flowcell.objects.get(pk=flowcell.pk)
        self.assertEqual(updated_flowcell.sequences, sequences)

    def test_upload_flowcell_sequences_invalid_flowcell_id(self):
        flowcell_id = get_random_name()
        response = self.client.post(
            "/api/sequences_statistics/upload/",
            {
                "flowcell_id": flowcell_id,
            },
        )
        data = response.json()
        self.assertEqual(response.status_code, 404)
        self.assertEqual(data["detail"], "No Flowcell matches the given query.")

    def test_upload_flowcell_sequences_invalid_data(self):
        sequencer = create_sequencer(get_random_name(), lanes=8)
        flowcell = create_flowcell(get_random_name(), sequencer)

        response = self.client.post(
            "/api/sequences_statistics/upload/",
            {
                "flowcell_id": flowcell.flowcell_id,
            },
        )

        data = response.json()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(data["success"])
        self.assertEqual(data["message"], "Invalid sequences data.")

    def test_download_report_endpoint_removed(self):
        response = self.client.post("/api/sequences_statistics/download_report/")
        # The action is gone; the router now matches this URL as a detail
        # route, where POST is not allowed.
        self.assertEqual(response.status_code, 405)

    def test_edit_cell(self):
        flowcell = create_flowcell(
            get_random_name(), create_sequencer(get_random_name())
        )
        flowcell.sequences = [{"barcode": "A1"}, {"barcode": "B2", "frip": 0.1}]
        flowcell.save()

        response = self.client.patch(
            f"/api/sequences_statistics/{flowcell.pk}/cell/",
            json.dumps({"key": "B2", "field": "facility_comment", "value": "redo"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)

        flowcell.refresh_from_db()
        self.assertEqual(
            flowcell.sequences,
            [
                {"barcode": "A1"},
                {"barcode": "B2", "frip": 0.1, "facility_comment": "redo"},
            ],
        )
