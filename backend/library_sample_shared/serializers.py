from rest_framework.serializers import (
    ListSerializer,
    ModelSerializer,
    SerializerMethodField,
)

from .models import (
    ConcentrationMethod,
    IndexI5,
    IndexI7,
    IndexType,
    LibraryProtocol,
    AnalysisType,
    Organism,
    ReadLength,
)


class OrganismSerializer(ModelSerializer):
    class Meta:
        model = Organism
        fields = ("id", "name", "allowed_secondary_organisms")
        read_only_fields = fields


class ReadLengthSerializer(ModelSerializer):
    class Meta:
        model = ReadLength
        fields = ("id", "name", "archived")


class ConcentrationMethodSerializer(ModelSerializer):
    class Meta:
        model = ConcentrationMethod
        fields = ("id", "name")


class IndexTypeSerializer(ModelSerializer):
    index_reads = SerializerMethodField()

    class Meta:
        model = IndexType
        fields = (
            "id",
            "name",
            "index_reads",
            "is_dual",
            "format",
            "archived",
            "read_type",
        )

    def get_index_reads(self, obj):
        return 2 if obj.is_dual else 1


class IndexBaseSerializer(ModelSerializer):
    name = SerializerMethodField()

    class Meta:
        fields = (
            "id",
            "name",
            "prefix",
            "number",
            "index_id",
            "index",
        )

    def get_name(self, obj):
        return f"{obj.index_id} - {obj.index}"


class IndexI7Serializer(IndexBaseSerializer):
    class Meta(IndexBaseSerializer.Meta):
        model = IndexI7


class IndexI5Serializer(IndexBaseSerializer):
    class Meta(IndexBaseSerializer.Meta):
        model = IndexI5


class LibraryProtocolSerializer(ModelSerializer):
    class Meta:
        model = LibraryProtocol
        fields = "__all__"


class AnalysisTypeSerializer(ModelSerializer):
    library_protocol = SerializerMethodField()

    class Meta:
        model = AnalysisType
        fields = ("id", "name", "library_protocol")

    def get_library_protocol(self, obj):
        return AnalysisType.objects.filter(archived=False, pk=obj.pk).values_list(
            "library_protocol__id", flat=True
        )


class LibrarySampleBaseListSerializer(ListSerializer):
    def update(self, instance, validated_data):
        # Maps for id->instance and id->data item.
        object_mapping = {obj.pk: obj for obj in instance}
        data_mapping = {item["pk"]: item for item in validated_data}

        # Perform updates
        ret = []
        for obj_id, data in data_mapping.items():
            obj = object_mapping.get(obj_id, None)
            if obj is not None:
                ret.append(self.child.update(obj, data))
        return ret

    # def delete(self, instance):
    #     pass


class LibrarySampleBaseSerializer(ModelSerializer):
    request_id = SerializerMethodField()
    request_name = SerializerMethodField()
    library_protocol_name = SerializerMethodField()
    analysis_type_name = SerializerMethodField()
    read_length_name = SerializerMethodField()
    organism_name = SerializerMethodField()
    secondary_organism_name = SerializerMethodField()

    class Meta:
        list_serializer_class = LibrarySampleBaseListSerializer
        fields = (
            "request_id",
            "request_name",
            "name",
            "barcode",
            "status",
            "create_time",
            "library_protocol",
            "library_protocol_name",
            "analysis_type",
            "analysis_type_name",
            "volume",
            "organism",
            "read_length",
            "read_length_name",
            "sequencing_depth",
            "organism_name",
            "secondary_organism",
            "secondary_organism_name",
            "comments",
        )
        extra_kwargs = {"barcode": {"required": False}}

    def get_request_id(self, obj):
        # `.first()`: records created but not yet attached to a request have none
        request = obj.request.first()
        return request.pk if request else None

    def get_request_name(self, obj):
        request = obj.request.first()
        return request.name if request else None

    def get_library_protocol_name(self, obj):
        return obj.library_protocol.name if obj.library_protocol_id else None

    def get_analysis_type_name(self, obj):
        return obj.analysis_type.name if obj.analysis_type_id else None

    def get_read_length_name(self, obj):
        return obj.read_length.name if obj.read_length_id else None

    def get_organism_name(self, obj):
        return obj.organism.name if obj.organism_id else None

    def get_secondary_organism_name(self, obj):
        return obj.secondary_organism.name if obj.secondary_organism_id else None
