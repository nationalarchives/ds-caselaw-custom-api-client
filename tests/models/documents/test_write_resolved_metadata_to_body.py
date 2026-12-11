"""Tests for writing resolved metadata claims into Akoma Ntoso body XML."""

import datetime
from datetime import UTC
from unittest.mock import patch
from uuid import uuid4

from caselawclient.factories import JudgmentFactory, PressSummaryFactory
from caselawclient.models.documents.body import FRBR_WORK_XPATH, NAME_XPATH, DocumentBody
from caselawclient.models.documents.body_metadata import BodyMetadataWriteBack
from caselawclient.models.documents.metadata.fields.field import (
    MetadataDateValue,
    MetadataField,
    MetadataStringValue,
)
from caselawclient.models.documents.metadata.fields.source import MetadataSource
from caselawclient.types import DocumentURIString
from caselawclient.xml_helpers import DEFAULT_NAMESPACES
from tests.models.documents.body_metadata.fixtures import (
    FRBRWORK_NAME_VALUE_XPATH,
    add_editor_title,
    akn_child_local_names,
    doc_press_summary_body,
    judgment_body_with_valid_identification,
    judgment_with_identification,
    valid_frbr_triple_inner,
)


def _add_editor_date(document, date: datetime.date = datetime.date(2023, 1, 1)) -> None:
    document.metadata_fields.add(
        MetadataField(
            name="date",
            value=MetadataDateValue(date),
            source=MetadataSource.EDITOR,
            id=str(uuid4()),
            timestamp=datetime.datetime(2025, 1, 1, tzinfo=UTC),
        )
    )


def _add_editor_court(document, court: str = "UKSC") -> None:
    document.metadata_fields.add(
        MetadataField(
            name="court",
            value=MetadataStringValue(court),
            source=MetadataSource.EDITOR,
            id=str(uuid4()),
            timestamp=datetime.datetime(2025, 1, 1, tzinfo=UTC),
        )
    )


def _sync_resolved_metadata_to_body(document) -> None:
    assert BodyMetadataWriteBack().sync(document)


def _assert_write_back_noops(document) -> None:
    assert BodyMetadataWriteBack().sync(document) is False


class TestWriteResolvedIdentificationToBody:
    def test_write_resolved_title_updates_frbrname(self, mock_api_client):
        body = judgment_body_with_valid_identification(title="Original title")
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        _add_editor_date(document)
        add_editor_title(document, "Resolved title")

        _sync_resolved_metadata_to_body(document)

        assert document.body.name == "Resolved title"
        assert document.body.get_xpath_match_string(FRBRWORK_NAME_VALUE_XPATH) == "Resolved title"

    def test_write_back_updates_frbr_uris_dates_author_and_references(self, mock_api_client):
        body = judgment_body_with_valid_identification(title="Original title")
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        _add_editor_date(document, datetime.date(2025, 6, 15))
        _add_editor_court(document, "UKSC")
        add_editor_title(document, "Resolved title")

        _sync_resolved_metadata_to_body(document)

        uri_path = document.uri.lstrip("/")
        expected_uris = [
            f"https://caselaw.nationalarchives.gov.uk/id/{uri_path}",
            f"https://caselaw.nationalarchives.gov.uk/{uri_path}",
            f"https://caselaw.nationalarchives.gov.uk/{uri_path}/data.xml",
        ]
        work_after = document.body.get_xpath_nodes(FRBR_WORK_XPATH)[0]
        assert akn_child_local_names(work_after) == ["FRBRthis", "FRBRuri", "FRBRdate", "FRBRauthor", "FRBRname"]
        assert (
            document.body.get_xpath_match_strings(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification//akn:FRBRthis/@value"
            )
            == expected_uris
        )
        assert (
            document.body.get_xpath_match_strings(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification//akn:FRBRuri/@value"
            )
            == expected_uris
        )
        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRdate/@date"
            )
            == "2025-06-15"
        )
        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRExpression/akn:FRBRdate/@date"
            )
            == "2025-06-15"
        )
        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRauthor/@href"
            )
            == "#uksc"
        )
        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRExpression/akn:FRBRauthor/@href"
            )
            == "#uksc"
        )
        assert document.body.get_xpath_nodes(
            "/akn:akomaNtoso/akn:*/akn:meta/akn:references/akn:TLCOrganization[@eId='tna']"
        )
        assert document.body.get_xpath_nodes(
            "/akn:akomaNtoso/akn:*/akn:meta/akn:references/akn:TLCOrganization[@eId='uksc']"
        )

    def test_write_back_includes_frbrnumber_from_ncn(self, mock_api_client):
        from caselawclient.models.identifiers.neutral_citation import NeutralCitationNumber

        body = judgment_body_with_valid_identification(title="Original title")
        document = JudgmentFactory.build(
            uri=DocumentURIString("ewca/civ/2003/547"),
            api_client=mock_api_client,
            body=body,
        )
        document.identifiers.add(NeutralCitationNumber("[2003] EWCA Civ 547"))
        _add_editor_date(document, datetime.date(2003, 4, 15))
        _add_editor_court(document, "EWCA-Civil")
        add_editor_title(document, 'THE QUEEN ON THE APPLICATION OF "B" v ASHWORTH HOSPITAL AUTHORITY')

        _sync_resolved_metadata_to_body(document)

        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRnumber/@value"
            )
            == "547"
        )
        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRauthor/@href"
            )
            == "#ewca-civil"
        )
        work = document.body.get_xpath_nodes(FRBR_WORK_XPATH)[0]
        assert akn_child_local_names(work) == [
            "FRBRthis",
            "FRBRuri",
            "FRBRdate",
            "FRBRauthor",
            "FRBRnumber",
            "FRBRname",
        ]

    def test_write_back_omits_work_and_expression_author_when_court_missing(self, mock_api_client):
        body = judgment_body_with_valid_identification(title="Original title")
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        _add_editor_date(document, datetime.date(2025, 6, 15))

        _sync_resolved_metadata_to_body(document)

        assert (
            document.body.get_xpath_nodes(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRauthor"
            )
            == []
        )
        assert (
            document.body.get_xpath_nodes(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRExpression/akn:FRBRauthor"
            )
            == []
        )
        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRManifestation/akn:FRBRauthor/@href"
            )
            == "#tna"
        )

    def test_suppressed_title_removes_frbrname(self, mock_api_client):
        body = judgment_body_with_valid_identification(title="Original title")
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        _add_editor_date(document)
        document.metadata_fields.add(
            MetadataField(
                name="title",
                value=MetadataStringValue("Editor title"),
                source=MetadataSource.EDITOR,
                id=str(uuid4()),
                timestamp=datetime.datetime(2025, 1, 1, tzinfo=UTC),
                rejected=True,
            )
        )

        _sync_resolved_metadata_to_body(document)

        assert (
            document.body.get_xpath_nodes("/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRname")
            == []
        )

    def test_write_back_skips_when_no_resolved_date(self, mock_api_client):
        body = judgment_body_with_valid_identification(title="Body-only title")
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        original_xml = body.content_as_xml

        _assert_write_back_noops(document)
        assert body.content_as_xml == original_xml

    def test_whitespace_only_title_omits_frbrname(self, mock_api_client):
        body = judgment_body_with_valid_identification(title="   ")
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        _add_editor_date(document)

        assert BodyMetadataWriteBack().sync(document) is True
        assert (
            document.body.get_xpath_nodes("/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRname")
            == []
        )
        assert document.body.name == ""

    def test_save_writes_frbr_uris_into_xml(self, mock_api_client):
        body = judgment_body_with_valid_identification(title="Original title")
        document = JudgmentFactory.build(uri=DocumentURIString("uksc/2024/1234"), api_client=mock_api_client, body=body)

        with patch.object(document.api_client, "document_exists", return_value=True):
            document.save(message="Sync FRBR URIs")

        xml_tree = mock_api_client.update_locked_document_xml.call_args[0][1]
        expected_uris = [
            "https://caselaw.nationalarchives.gov.uk/id/uksc/2024/1234",
            "https://caselaw.nationalarchives.gov.uk/uksc/2024/1234",
            "https://caselaw.nationalarchives.gov.uk/uksc/2024/1234/data.xml",
        ]
        assert (
            xml_tree.xpath(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification//akn:FRBRthis/@value",
                namespaces=DEFAULT_NAMESPACES,
            )
            == expected_uris
        )
        assert (
            xml_tree.xpath(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification//akn:FRBRuri/@value",
                namespaces=DEFAULT_NAMESPACES,
            )
            == expected_uris
        )

    def test_save_writes_resolved_title_into_xml(self, mock_api_client):
        body = judgment_body_with_valid_identification(title="Original title")
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        add_editor_title(document, "Saved title")

        with patch.object(document.api_client, "document_exists", return_value=True):
            document.save(message="Sync title to XML")

        xml_tree = mock_api_client.update_locked_document_xml.call_args[0][1]
        title_value = xml_tree.xpath(NAME_XPATH, namespaces=DEFAULT_NAMESPACES)[0]
        assert title_value == "Saved title"

    def test_save_on_insert_writes_resolved_title_into_xml(self, mock_api_client):
        from caselawclient.models.judgments import Judgment

        body = judgment_body_with_valid_identification(title="Original title")
        with patch.object(mock_api_client, "document_exists", return_value=False):
            document = Judgment.from_xml(body, mock_api_client, uri=DocumentURIString("test/new-doc"))
            add_editor_title(document, "Inserted title")
            document.save(message="Insert with title sync")

        xml_tree = mock_api_client.insert_document_xml.call_args[0][1]
        title_value = xml_tree.xpath(NAME_XPATH, namespaces=DEFAULT_NAMESPACES)[0]
        assert title_value == "Inserted title"


class TestSaveMaterialisesBeforeWriteBack:
    def test_save_materialises_body_claims_before_writing_resolved_metadata_to_body(self, mock_api_client):
        """On save(), body-claim materialisation runs before write-back (patched hooks record call order)."""
        body = judgment_body_with_valid_identification(title="Body title")
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        call_order: list[str] = []
        original_materialise = document._convert_body_claims_to_structured_metadata  # noqa: SLF001
        original_write_back = document._write_resolved_metadata_to_body  # noqa: SLF001

        def track_materialise() -> None:
            call_order.append("materialise")
            original_materialise()

        def track_write_back() -> None:
            call_order.append("write_back")
            original_write_back()

        document.metadata.title.materialise_body_claims()
        add_editor_title(document, "Editor title")

        with (
            patch.object(document, "_convert_body_claims_to_structured_metadata", side_effect=track_materialise),
            patch.object(document, "_write_resolved_metadata_to_body", side_effect=track_write_back),
            patch.object(document.api_client, "document_exists", return_value=True),
            patch.object(document.api_client, "update_locked_document_xml"),
        ):
            document.save(message="Ordered save")

        assert call_order == ["materialise", "write_back"]
        document_claims = document.metadata_fields.by_name("title")
        assert any(
            claim.source is MetadataSource.DOCUMENT and claim.value == MetadataStringValue("Body title")
            for claim in document_claims
        )
        assert document.body.name == "Editor title"


class TestMetadataWriteBackSupport:
    def test_content_as_xml_updates_after_title_write_back(self, mock_api_client):
        body = judgment_body_with_valid_identification(title="Original title")
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        _ = document.body.content_as_xml
        _add_editor_date(document)
        add_editor_title(document, "Updated title")

        _sync_resolved_metadata_to_body(document)

        assert "Updated title" in document.body.content_as_xml
        assert "Original title" not in document.body.content_as_xml

    def test_press_summary_without_meta_creates_full_identification(self, mock_api_client):
        body = doc_press_summary_body()
        assert body.supports_metadata_write_back is True
        document = PressSummaryFactory.build(
            uri=DocumentURIString("uksc/2024/1/press-summary/1"),
            api_client=mock_api_client,
            body=body,
        )
        _add_editor_date(document, datetime.date(2024, 2, 10))
        add_editor_title(document, "Press Summary Title")

        _sync_resolved_metadata_to_body(document)

        assert document.body.name == "Press Summary Title"
        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:doc/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRuri/@value"
            )
            == "https://caselaw.nationalarchives.gov.uk/id/uksc/2024/1/press-summary/1"
        )
        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:doc/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRdate/@name"
            )
            == "release"
        )

    def test_tribunal_sets_frbrdate_name_to_decision(self, mock_api_client):
        body = judgment_body_with_valid_identification(title="Tribunal Decision")
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        _add_editor_date(document, datetime.date(2024, 5, 1))
        _add_editor_court(document, "EAT")

        _sync_resolved_metadata_to_body(document)

        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRdate/@name"
            )
            == "decision"
        )
        assert (
            document.body.get_xpath_match_string(
                "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRExpression/akn:FRBRdate/@name"
            )
            == "decision"
        )

    def test_replaces_manifestation_only_identification(self, mock_api_client):
        triple = """
                    <FRBRManifestation>
                      <FRBRthis value=""/>
                    </FRBRManifestation>
        """
        body = DocumentBody(judgment_with_identification(triple_inner=triple, source=None))
        assert body.supports_metadata_write_back is True
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        _add_editor_date(document, datetime.date(2024, 4, 1))
        add_editor_title(document, "New title")

        _sync_resolved_metadata_to_body(document)
        assert document.body.name == "New title"

    def test_write_title_inserts_frbrname_in_schema_order(self, mock_api_client):
        body = DocumentBody(
            judgment_with_identification(
                triple_inner="""
                    <FRBRWork>
                      <FRBRthis value="https://example/id/work"/>
                      <FRBRuri value="https://example/id/work"/>
                      <FRBRdate date="2023-01-01" name="judgment"/>
                      <FRBRauthor href="#court"/>
                      <FRBRcountry value="GB-UKM"/>
                    </FRBRWork>
                    <FRBRExpression>
                      <FRBRthis value="https://example/expression"/>
                      <FRBRuri value="https://example/expression"/>
                      <FRBRdate date="2023-01-01" name="judgment"/>
                      <FRBRauthor href="#tna"/>
                      <FRBRlanguage language="eng"/>
                    </FRBRExpression>
                    <FRBRManifestation>
                      <FRBRthis value="https://example/data.xml"/>
                      <FRBRuri value="https://example/data.xml"/>
                      <FRBRdate date="2023-01-01" name="judgment"/>
                      <FRBRauthor href="#tna"/>
                      <FRBRformat value="application/xml"/>
                    </FRBRManifestation>
        """
            )
        )
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        _add_editor_date(document)
        _add_editor_court(document, "UKSC")
        add_editor_title(document, "Ordered title")

        _sync_resolved_metadata_to_body(document)

        work = document.body.get_xpath_nodes(FRBR_WORK_XPATH)[0]
        child_names = akn_child_local_names(work)
        assert child_names.index("FRBRauthor") < child_names.index("FRBRname")
        assert document.body.name == "Ordered title"

    def test_replaces_multiple_frbrname_elements(self, mock_api_client):
        triple = valid_frbr_triple_inner().replace(
            '<FRBRcountry value="GB-UKM"/>',
            '<FRBRcountry value="GB-UKM"/>\n                      <FRBRname value="first"/>\n'
            '                      <FRBRname value="second"/>',
            1,
        )
        body = DocumentBody(judgment_with_identification(triple_inner=triple))
        document = JudgmentFactory.build(api_client=mock_api_client, body=body)
        _add_editor_date(document)
        add_editor_title(document, "New title")

        _sync_resolved_metadata_to_body(document)
        assert document.body.name == "New title"
        assert (
            len(
                document.body.get_xpath_nodes(
                    "/akn:akomaNtoso/akn:*/akn:meta/akn:identification/akn:FRBRWork/akn:FRBRname"
                )
            )
            == 1
        )
