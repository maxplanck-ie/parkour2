import itertools
import json

from common.utils import get_date_range
from django.apps import apps
from django.db import transaction
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response

from .serializers import RunsSerializer, SequencesSerializer

Request = apps.get_model("request", "Request")
Library = apps.get_model("library", "Library")
Sample = apps.get_model("sample", "Sample")
Flowcell = apps.get_model("flowcell", "Flowcell")
Lane = apps.get_model("flowcell", "Lane")

# Keys of an uploaded entry that a staff member may edit. Lane, pool, request, protocol and
# the like come from the database and are not part of the entry.
RUN_EDITABLE_FIELDS = {
    "cluster_pf",
    "reads_pf",
    "undetermined_indices",
    "aligned_spike_in",
    "read_1",
    "read_2",
    "phix_alignment_rate",
    "gb_yield",
    "percent_pf",
    "percent_occupied",
    "pmg_shift",
    "polony_density",
    "custom_recipe",
    "sequencer_side",
    "lane_loading_format",
    "run_outcome",
    "facility_comment",
}
SEQUENCES_EDITABLE_FIELDS = {
    "reads_pf_sequenced",
    "confident_reads",
    "optical_duplicates",
    "dupped_reads",
    "mapped_reads",
    "insert_size",
    "fragment_p10",
    "fragment_q1",
    "fragment_median",
    "fragment_q3",
    "fragment_p90",
    "fragments_total",
    "peak_count",
    "frip",
    "peak_genome_coverage",
    "uniq_mapped",
    "facility_comment",
}
MAX_TEXT_LENGTH = 2000


def edit_entry_field(request, pk, json_field, key_field, editable_fields):
    """Set one field of one entry of Flowcell.<json_field> (the entry whose `key_field`
    equals request.data["key"]). The save goes through simple_history."""
    key = request.data.get("key")
    field = request.data.get("field")
    value = request.data.get("value")

    def fail(message, status=400):
        return Response({"success": False, "message": message}, status)

    if field not in editable_fields:
        return fail(f'Field "{field}" cannot be edited.')
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not (value is None or is_number or isinstance(value, str)):
        return fail("The value must be text, a number or empty.")
    if isinstance(value, str) and len(value) > MAX_TEXT_LENGTH:
        return fail(f"The text is longer than {MAX_TEXT_LENGTH} characters.")

    with transaction.atomic():
        flowcell = get_object_or_404(
            Flowcell.objects.select_for_update().filter(archived=False), pk=pk
        )
        for entry in getattr(flowcell, json_field) or []:
            if entry.get(key_field) == key:
                entry[field] = value
                break
        else:
            return fail(f'No row "{key}" on flowcell {flowcell.flowcell_id}.', 404)
        flowcell.save(update_fields=[json_field])
    return Response({"success": True})


class RunStatisticsViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAdminUser]
    serializer_class = RunsSerializer

    def get_queryset(self):
        request_qs = Request.objects.filter(archived=False).only("name")

        libraries_qs = (
            Library.objects.filter(~Q(status=-1))
            .select_related(
                "read_length",
                "library_protocol",
                "analysis_type",
            )
            .prefetch_related(
                Prefetch("request", queryset=request_qs, to_attr="fetched_request")
            )
            .only(
                "read_length__name",
                "library_protocol__name",
                "analysis_type__name",
            )
        )

        samples_qs = (
            Sample.objects.filter(~Q(status=-1))
            .select_related(
                "read_length",
                "library_protocol",
                "analysis_type",
            )
            .prefetch_related(
                Prefetch("request", queryset=request_qs, to_attr="fetched_request")
            )
            .only(
                "read_length__name",
                "library_protocol__name",
                "analysis_type__name",
            )
        )

        lanes_qs = (
            Lane.objects.select_related("pool")
            .prefetch_related(
                Prefetch(
                    "pool__libraries",
                    queryset=libraries_qs,
                    to_attr="fetched_libraries",
                ),
                Prefetch(
                    "pool__samples",
                    queryset=samples_qs,
                    to_attr="fetched_samples",
                ),
            )
            .only(
                "name",
                "phix",
                "loading_concentration",
                "pool__name",
                "pool__libraries",
                "pool__samples",
            )
        )

        queryset = (
            Flowcell.objects.filter(archived=False)
            .exclude(
                matrix__isnull=True,
            )
            .select_related(
                "sequencer",
            )
            .prefetch_related(
                Prefetch("lanes", queryset=lanes_qs, to_attr="fetched_lanes"),
            )
            .order_by("-create_time")
        )

        return queryset

    def list(self, request):
        now = timezone.now()
        start = request.query_params.get("start", now)
        end = request.query_params.get("end", now)
        start, end = get_date_range(start, end, "%Y-%m-%dT%H:%M:%S")

        queryset = self.filter_queryset(self.get_queryset()).filter(
            create_time__gte=start,
            create_time__lte=end,
        )

        serializer = self.get_serializer(queryset, many=True)
        data = list(itertools.chain(*serializer.data))
        return Response(data)

    @action(methods=["post"], detail=False)
    def upload(self, request):
        flowcell_id = request.data.get("flowcell_id", "")
        matrix = request.data.get("matrix", "")

        try:
            flowcell = Flowcell.objects.filter(archived=False).get(
                flowcell_id=flowcell_id
            )
        except (ValueError, Flowcell.DoesNotExist):
            return Response(
                {
                    "success": False,
                    "message": f'Flowcell with id "{flowcell_id}" doesn\'t exist.',
                },
                400,
            )

        try:
            matrix = json.loads(matrix)
        except ValueError:
            return Response(
                {
                    "success": False,
                    "message": "Invalid matrix data.",
                },
                400,
            )

        # Update pre-existing information
        currentMatrix = list()
        if flowcell.matrix:
            currentMatrix = flowcell.matrix

        found = dict()
        for idx, entry in enumerate(currentMatrix):
            found[entry["name"]] = idx
        for entry in matrix:
            if entry["name"] in found:
                currentMatrix[found[entry["name"]]] = entry
            else:
                currentMatrix.append(entry)

        flowcell.matrix = currentMatrix
        flowcell.save(update_fields=["matrix"])
        return Response({"success": True})

    @action(methods=["patch"], detail=True, url_path="cell")
    def edit_cell(self, request, pk=None):
        return edit_entry_field(request, pk, "matrix", "name", RUN_EDITABLE_FIELDS)


class SequencesStatisticsViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAdminUser]
    serializer_class = SequencesSerializer

    def get_queryset(self):
        libraries_qs = (
            Library.objects.filter(~Q(status=-1))
            .select_related(
                "library_protocol",
                "analysis_type",
            )
            .only(
                "name",
                "barcode",
                "library_protocol__name",
                "analysis_type__name",
            )
        )

        samples_qs = (
            Sample.objects.filter(~Q(status=-1))
            .select_related(
                "library_protocol",
                "analysis_type",
            )
            .only(
                "name",
                "barcode",
                "library_protocol__name",
                "analysis_type__name",
            )
        )

        requests_qs = (
            Request.objects.filter(archived=False)
            .prefetch_related(
                Prefetch(
                    "libraries",
                    queryset=libraries_qs,
                    to_attr="fetched_libraries",
                ),
                Prefetch(
                    "samples",
                    queryset=samples_qs,
                    to_attr="fetched_samples",
                ),
            )
            .only(
                "name",
                "libraries",
                "samples",
            )
        )

        lanes_qs = (
            Lane.objects.select_related("pool")
            .prefetch_related(
                Prefetch(
                    "pool__libraries",
                    queryset=Library.objects.only("barcode"),
                    to_attr="fetched_libraries",
                ),
                Prefetch(
                    "pool__samples",
                    queryset=Sample.objects.only("barcode"),
                    to_attr="fetched_samples",
                ),
            )
            .only(
                "name",
                "pool__name",
                "pool__libraries",
                "pool__samples",
            )
            .order_by("name")
        )

        queryset = (
            Flowcell.objects.filter(archived=False)
            .exclude(
                sequences__isnull=True,
            )
            .select_related(
                "sequencer",
            )
            .prefetch_related(
                Prefetch(
                    "lanes",
                    queryset=lanes_qs,
                    to_attr="fetched_lanes",
                ),
                Prefetch(
                    "requests",
                    queryset=requests_qs,
                    to_attr="fetched_requests",
                ),
            )
            .order_by("-create_time")
        )

        return queryset

    def list(self, request):
        now = timezone.now()
        start = request.query_params.get("start", now)
        end = request.query_params.get("end", now)
        start, end = get_date_range(start, end, "%Y-%m-%dT%H:%M:%S")

        queryset = self.filter_queryset(self.get_queryset()).filter(
            create_time__gte=start,
            create_time__lte=end,
        )

        serializer = self.get_serializer(queryset, many=True)
        data = list(itertools.chain(*serializer.data))
        return Response(data)

    @action(methods=["post"], detail=False)
    def upload(self, request):
        flowcell_id = request.data.get("flowcell_id", "")
        sequences = request.data.get("sequences", "")
        flowcell = get_object_or_404(Flowcell, flowcell_id=flowcell_id)

        try:
            sequences = json.loads(sequences)
        except ValueError:
            return Response(
                {
                    "success": False,
                    "message": "Invalid sequences data.",
                },
                400,
            )

        # Update pre-existing sequence information
        currentSequences = list()
        if flowcell.sequences:
            currentSequences = flowcell.sequences

        found = dict()
        for idx, entry in enumerate(currentSequences):
            found[entry["barcode"]] = idx
        for entry in sequences:
            if entry["barcode"] in found:
                currentSequences[found[entry["barcode"]]] = entry
            else:
                currentSequences.append(entry)

        flowcell.sequences = currentSequences
        flowcell.save(update_fields=["sequences"])
        return Response({"success": True})

    @action(methods=["patch"], detail=True, url_path="cell")
    def edit_cell(self, request, pk=None):
        return edit_entry_field(
            request, pk, "sequences", "barcode", SEQUENCES_EDITABLE_FIELDS
        )
