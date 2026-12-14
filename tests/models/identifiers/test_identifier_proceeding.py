import pytest

from caselawclient.models.identifiers import SupplementaryAttribute
from caselawclient.models.identifiers.collection import IdentifiersCollection
from caselawclient.models.identifiers.exceptions import IdentifierValidationException
from caselawclient.models.identifiers.proceeding import ProceedingIdentifier, ProceedingIdentifierSchema
from caselawclient.models.identifiers.unpacker import unpack_an_identifier_from_etree


class TestProceedingIdentifierSchemaImplementation:
    def test_proceeding_schema_configuration(self):
        schema = ProceedingIdentifierSchema

        assert schema.name == "Proceeding Identifier"
        assert schema.namespace == "proceeding"
        assert schema.human_readable is True
        assert schema.base_score_multiplier == 0.2
        assert schema.allow_editing is True
        assert schema.require_globally_unique is False
        assert schema.allow_multiple is True
        assert schema.document_types is None
        assert schema.supplementary_attributes == (SupplementaryAttribute(name="label", required=False),)

    @pytest.mark.parametrize(
        "value",
        [
            "CA-2024-001234",
            "UKSC 2023/0042",
            "EA-2022-000123-JOJ",
            "PT-2024-000001",
            "12345",
        ],
    )
    def test_validate_identifier_value_accepts_valid_values(self, value: str):
        assert ProceedingIdentifierSchema.validate_identifier_value(value) is True

    @pytest.mark.parametrize("value", ["", "   ", "\t\n"])
    def test_validate_identifier_value_rejects_empty_values(self, value: str):
        assert ProceedingIdentifierSchema.validate_identifier_value(value) is False
        with pytest.raises(IdentifierValidationException):
            ProceedingIdentifier(value=value)

    @pytest.mark.parametrize(
        ("value", "expected_slug"),
        [
            ("CA-2024-001234", "proceeding/ca-2024-001234"),
            ("UKSC 2023/0042", "proceeding/uksc-2023-0042"),
            ("  PT--2024 / 000001  ", "proceeding/pt-2024-000001"),
        ],
    )
    def test_compile_identifier_url_slug(self, value: str, expected_slug: str):
        assert ProceedingIdentifierSchema.compile_identifier_url_slug(value) == expected_slug


class TestProceedingIdentifier:
    def test_proceeding_identifier_with_and_without_label(self):
        with_label = ProceedingIdentifier(value="CA-2024-001234", label="Appeal number")
        without_label = ProceedingIdentifier(value="CA-2024-001234")

        assert with_label.label == "Appeal number"
        assert without_label.label is None
        assert with_label.same_as(without_label) is True

    def test_xml_roundtrip_with_label(self):
        original = ProceedingIdentifier(uuid="id-proc-1", value="CA-2024-001234", label="Case number")

        xml_tree = original.as_xml_tree
        label_element = xml_tree.find("label")
        assert label_element is not None
        assert label_element.text == "Case number"

        unpacked = unpack_an_identifier_from_etree(xml_tree)
        assert isinstance(unpacked, ProceedingIdentifier)
        assert unpacked.uuid == "id-proc-1"
        assert unpacked.value == "CA-2024-001234"
        assert unpacked.label == "Case number"

    def test_xml_roundtrip_without_label(self):
        original = ProceedingIdentifier(uuid="id-proc-2", value="CA-2024-001234")

        xml_tree = original.as_xml_tree
        assert xml_tree.find("label") is None

        unpacked = unpack_an_identifier_from_etree(xml_tree)
        assert isinstance(unpacked, ProceedingIdentifier)
        assert unpacked.uuid == "id-proc-2"
        assert unpacked.value == "CA-2024-001234"
        assert unpacked.label is None

    def test_multiple_non_deprecated_proceeding_identifiers_allowed_in_collection(self):
        identifiers = IdentifiersCollection()
        identifiers.add(ProceedingIdentifier(uuid="id-1", value="CA-2024-001234", label="Appeal number"))
        identifiers.add(ProceedingIdentifier(uuid="id-2", value="HC-2023-005678", label="Case number"))

        validation = identifiers.check_only_single_non_deprecated_identifier_where_multiples_not_allowed()
        assert validation.success is True
        assert validation.messages == []

    def test_proceeding_identifier_never_selected_as_preferred(self):
        identifiers = IdentifiersCollection()
        identifiers.add(ProceedingIdentifier(uuid="id-1", value="CA-2024-001234", label="Appeal number"))

        assert identifiers.preferred() is None
        assert identifiers.preferred(type=ProceedingIdentifier) is None
