import datetime
import json
from typing import Any, Generic, TypeAlias, TypeVar, cast
from unittest.mock import Mock
from xml.sax.saxutils import escape

from caselawclient.Client import MarklogicApiClient
from caselawclient.identifier_resolution import IdentifierResolution, IdentifierResolutions
from caselawclient.models.documents import Document
from caselawclient.models.documents.body import DocumentBody
from caselawclient.models.identifiers import Identifier
from caselawclient.models.identifiers.collection import IdentifiersCollection
from caselawclient.models.identifiers.fclid import FindCaseLawIdentifier
from caselawclient.models.identifiers.neutral_citation import NeutralCitationNumber
from caselawclient.models.judgments import Judgment
from caselawclient.models.press_summaries import PressSummary
from caselawclient.responses.search_result import SearchResult, SearchResultMetadata
from caselawclient.types import DocumentURIString

T = TypeVar("T")

_ATTR_ESCAPES = {'"': "&quot;", "'": "&apos;"}


def _escape_xml_attr(value: str) -> str:
    """Escape a value for inclusion in a double-quoted XML attribute."""
    return escape(value, _ATTR_ESCAPES)


def build_document_body_xml(
    *,
    name: str = "Judgment v Judgement",
    court: str = "Court of Testing",
    jurisdiction: str = "",
    document_date_as_string: str | None = "2023-02-03",
    case_number: str = "",
) -> str:
    frbr_date_line = (
        f'                            <FRBRdate date="{_escape_xml_attr(document_date_as_string)}"/>\n'
        if document_date_as_string
        else ""
    )
    doc_date_xml = (
        f' <docDate date="{_escape_xml_attr(document_date_as_string)}" refersTo="#judgment">'
        f"{_escape_xml_attr(document_date_as_string)}</docDate>"
        if document_date_as_string
        else ""
    )
    return f"""<akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0" xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
            <judgment name="decision">
                <meta>
                    <identification>
                        <FRBRWork>
                            <FRBRname value="{_escape_xml_attr(name)}"/>
{frbr_date_line}                        </FRBRWork>
                    </identification>
                    <proprietary>
                        <uk:court>{escape(court)}</uk:court>
                        <uk:jurisdiction>{escape(jurisdiction)}</uk:jurisdiction>
                        <uk:caseNumber>{escape(case_number)}</uk:caseNumber>
                    </proprietary>
                </meta>
                <header><p>Header contains text{doc_date_xml}</p></header>
                <judgmentBody>
                <decision>
                <p>This is a document.</p>
                </decision>
                </judgmentBody>
            </judgment>
            </akomaNtoso>"""


class DocumentBodyFactory:
    @classmethod
    def build(cls, xml_string: str | None = None, **kwargs: Any) -> DocumentBody:
        if xml_string is None:
            xml_string = build_document_body_xml(
                name=kwargs.get("name", "Judgment v Judgement"),
                court=kwargs.get("court", "Court of Testing"),
                jurisdiction=kwargs.get("jurisdiction", ""),
                document_date_as_string=kwargs.get("document_date_as_string", "2023-02-03"),
                case_number=kwargs.get("case_number", ""),
            )

        return DocumentBody(
            xml_bytestring=xml_string.encode(encoding="utf-8"),
        )


class DocumentFactory:
    # "name_of_attribute": "default value"
    PARAMS_MAP: dict[str, Any] = {
        "is_published": False,
        "is_sensitive": False,
        "is_anonymised": False,
        "is_failure": False,
        "source_name": "Example Uploader",
        "source_email": "uploader@example.com",
        "consignment_reference": "TDR-12345",
        "first_published_datetime": None,
        "latest_published_datetime": None,
        "has_ever_been_published": False,
        "assigned_to": "",
        "versions": [],
    }

    TargetClass: TypeAlias = Document

    @classmethod
    def build(
        cls,
        uri: DocumentURIString | None = None,
        api_client: MarklogicApiClient | None = None,
        identifiers: list[Identifier] | None = None,
        editing_lock_held: bool = True,
        **kwargs: Any,
    ) -> TargetClass:
        def _fake_linked_documents(*args: Any, **kwargs: Any) -> list["Document"]:
            return [document]

        if uri is None:
            uri = DocumentURIString("test/2023/123")

        if not api_client:
            api_client = Mock(spec=MarklogicApiClient)
            api_client.get_property_as_node.return_value = None

        body = kwargs.pop("body") if "body" in kwargs else DocumentBodyFactory.build()
        document = cls.TargetClass._assemble_from_body(body, api_client, uri=uri)  # noqa: SLF001
        document._initialise_metadata_fields()  # noqa: SLF001
        document._persisted = True  # noqa: SLF001
        document._editing_lock_held = editing_lock_held  # noqa: SLF001

        if identifiers is None:
            document.identifiers = IdentifiersCollection()
            document.identifiers.add(FindCaseLawIdentifier(value="tn4t35ts"))
        else:
            document.identifiers = IdentifiersCollection()
            for identifier in identifiers:
                document.identifiers.add(identifier)

        setattr(document, "linked_documents", _fake_linked_documents)  # noqa: B010

        for param_name, default_value in cls.PARAMS_MAP.items():
            value = kwargs.get(param_name, default_value)
            setattr(document, param_name, value)

        return document


class JudgmentFactory(DocumentFactory):
    TargetClass: TypeAlias = Judgment
    PARAMS_MAP = DocumentFactory.PARAMS_MAP | {
        "neutral_citation": "[2023] Test 123",
    }


class PressSummaryFactory(DocumentFactory):
    TargetClass: TypeAlias = PressSummary
    PARAMS_MAP = DocumentFactory.PARAMS_MAP | {
        "neutral_citation": "[2023] Test 123",
    }


class SimpleFactory(Generic[T]):
    TargetClass: type[T]
    # "name_of_attribute": "default value"
    PARAMS_MAP: dict[str, Any]

    @classmethod
    def build(cls, **kwargs: Any) -> T:
        mock_object = Mock(spec=cls.TargetClass, autospec=True)

        for param, default in cls.PARAMS_MAP.items():
            if param in kwargs:
                setattr(mock_object.return_value, param, kwargs[param])
            else:
                setattr(mock_object.return_value, param, default)

        return cast(T, mock_object())


class SearchResultMetadataFactory(SimpleFactory[SearchResultMetadata]):
    TargetClass = SearchResultMetadata
    # "name_of_attribute": "default value"
    PARAMS_MAP = {
        "author": "Fake Name",
        "author_email": "fake.email@gov.invalid",
        "consignment_reference": "TDR-2023-ABC",
        "submission_datetime": datetime.datetime(2023, 2, 3, 9, 12, 34, tzinfo=datetime.UTC),
        "editor_status": "New",
    }


class IdentifierResolutionFactory:
    @classmethod
    def build(
        self,
        resolution_uuid: str | None = None,
        document_uri: str | None = None,
        identifier_slug: str | None = None,
        published: bool | None = True,
        namespace: str | None = None,
        value: str | None = None,
    ) -> IdentifierResolution:
        raw_resolution = {
            "documents.compiled_url_slugs.identifier_uuid": resolution_uuid or "24b9a384-8bcf-4f20-996a-5c318f8dc657",
            "documents.compiled_url_slugs.document_uri": document_uri or "/ewca/civ/2003/547.xml",
            "documents.compiled_url_slugs.identifier_slug": identifier_slug or "ewca/civ/2003/54721",
            "documents.compiled_url_slugs.document_published": published,
            "documents.compiled_url_slugs.identifier_namespace": namespace or "ukncn",
            "documents.compiled_url_slugs.identifier_value": value or "[2003] EWCA 54721 (Civ)",
        }
        return IdentifierResolution.from_marklogic_output(json.dumps(raw_resolution))


class IdentifierResolutionsFactory:
    @classmethod
    def build(self, resolutions: list[IdentifierResolution] | None = None) -> IdentifierResolutions:
        if resolutions is None:
            resolutions = [IdentifierResolutionFactory.build()]
        return IdentifierResolutions(resolutions)


class SearchResultFactory(SimpleFactory[SearchResult]):
    TargetClass = SearchResult
    PARAMS_MAP = {
        "uri": "d-a1b2c3",
        "name": "Judgment v Judgement",
        "neutral_citation": "[2025] UKSC 123",
        "court": "Court of Testing",
        "date": datetime.datetime(2023, 2, 3, tzinfo=datetime.UTC),
        "transformation_date": "2023-02-03 12:34:00+00:00",
        "metadata": SearchResultMetadataFactory.build(),
        "is_failure": False,
        "matches": None,
        "slug": "uksc/2025/1",
        "content_hash": "ed7002b439e9ac845f22357d822bac1444730fbdb6016d3ec9432297b9ec9f73",
        "identifiers": IdentifiersCollection(
            {
                "id-1": NeutralCitationNumber("[2025] UKSC 123", "id-1"),
                "id-2": FindCaseLawIdentifier("bcdfghjk", "id-2"),
            }
        ),
    }
