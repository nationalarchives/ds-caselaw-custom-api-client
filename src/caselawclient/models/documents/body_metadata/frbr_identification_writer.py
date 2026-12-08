"""Sync resolved metadata into ``meta/identification`` FRBR blocks."""

from __future__ import annotations

import copy
import datetime
import logging
from datetime import UTC
from typing import TYPE_CHECKING, cast

from ds_caselaw_utils.courts import CourtNotFoundException, InstitutionType, courts
from ds_caselaw_utils.types import CourtCode
from lxml import etree

from caselawclient.models.documents.metadata.fields.field import MetadataDateValue, MetadataStringValue
from caselawclient.models.identifiers.neutral_citation import NeutralCitationNumber
from caselawclient.xml_helpers import Element

from ..xml import XML
from .akn import (
    AKN_NS,
    DOC_ROOT_CHILDREN_ORDER,
    DOC_ROOT_XPATH,
    FCL_BASE,
    FRBR_MANIFESTATION_XPATH,
    IDENTIFICATION_SOURCE,
    IDENTIFICATION_XPATH,
    JUDGMENT_ROOT_CHILDREN_ORDER,
    META_XPATH,
    writable_akn_document_root_xpath,
)
from .xml_validation import FrbrIdentificationValidator, validate_frbr_identification_element

if TYPE_CHECKING:
    from caselawclient.models.documents import Document

logger = logging.getLogger(__name__)

_DEFAULT_AUTHOR_HREF = "#tna"
_DEFAULT_LANGUAGE = "eng"
_DEFAULT_FORMAT = "application/xml"
_DEFAULT_DECISION_DATE_NAME = "judgment"
_TNA_EID = "tna"
_TNA_HREF = "https://www.nationalarchives.gov.uk/"
_TNA_SHOW_AS = "The National Archives"
_REFERENCES_XPATH = f"{META_XPATH}/akn:references"
_META_CHILDREN_ORDER = (
    "identification",
    "publication",
    "classification",
    "lifecycle",
    "workflow",
    "analysis",
    "temporalData",
    "references",
    "notes",
    "proprietary",
    "presentation",
)


class FrbrIdentificationWriter:
    """Build and write the complete ``meta/identification`` FRBR block."""

    def __init__(self, identification_validator: FrbrIdentificationValidator | None = None) -> None:
        self._identification_validator = identification_validator

    def write(self, document: Document) -> bool:
        body = document.body
        if not body.supports_metadata_write_back:
            return False

        uri_path = document.uri.lstrip("/")
        if not uri_path:
            return False

        resolved_date = _resolve_date(document)
        if resolved_date is None:
            return False

        resolved_title = _resolve_title(document)
        resolved_court = _resolve_court_code(document)
        resolved_number = _resolve_frbr_number(document)
        resolved_country: str | None = None
        is_incomplete = resolved_country is None or resolved_court is None

        live_xml = body._xml  # noqa: SLF001
        trial_tree = copy.deepcopy(live_xml.xml_as_tree)
        trial_xml = XML(etree.tostring(trial_tree))

        try:
            _write_identification_block(
                trial_xml,
                uri_path=uri_path,
                decision_date=resolved_date,
                title=resolved_title,
                court_code=resolved_court,
                frbr_number=resolved_number,
                country=resolved_country,
            )
        except ValueError as exc:
            logger.warning(
                "Skipping FRBR identification write-back for %s: %s",
                document.uri,
                exc,
            )
            return False

        if not is_incomplete or self._identification_validator is not None:
            identification = trial_xml.get_single_xpath_node(IDENTIFICATION_XPATH)
            validate = self._identification_validator or validate_frbr_identification_element
            if invalid_reason := validate(identification):
                logger.warning(
                    "Skipping FRBR identification write-back for %s: %s",
                    document.uri,
                    invalid_reason,
                )
                return False
        else:
            logger.debug(
                "Bypassing FRBR identification validation on save for %s because identification is incomplete",
                document.uri,
            )

        try:
            _write_identification_block(
                live_xml,
                uri_path=uri_path,
                decision_date=resolved_date,
                title=resolved_title,
                court_code=resolved_court,
                frbr_number=resolved_number,
                country=resolved_country,
            )
        except ValueError as exc:
            logger.warning(
                "Skipping FRBR identification write-back for %s: %s",
                document.uri,
                exc,
            )
            return False

        body._invalidate_cached_properties(  # noqa: SLF001
            "name",
            "document_date_as_date",
            "document_date_as_string",
            "transformation_datetime",
            "enrichment_datetime",
        )
        return True


def _resolve_date(document: Document) -> datetime.date | None:
    resolved = document.metadata_fields.resolve("date")
    if resolved.value is None:
        return None
    return cast(MetadataDateValue, resolved.value).value


def _resolve_title(document: Document) -> str | None:
    resolved = document.metadata_fields.resolve("title")
    if resolved.value is None:
        return None
    title = cast(MetadataStringValue, resolved.value).value.strip()
    return title or None


def _resolve_court_code(document: Document) -> str | None:
    resolved = document.metadata_fields.resolve("court")
    if resolved.value is None:
        return None
    court_code = cast(MetadataStringValue, resolved.value).value.strip()
    return court_code or None


def _resolve_frbr_number(document: Document) -> str | None:
    ncns = document.identifiers.of_type(NeutralCitationNumber)
    if not ncns:
        return None
    for token in ncns[0].value.split():
        if token and token[0].isdigit():
            return token
    return None


def _write_identification_block(
    xml: XML,
    *,
    uri_path: str,
    decision_date: datetime.date,
    title: str | None,
    court_code: str | None,
    frbr_number: str | None,
    country: str | None,
) -> None:
    root_xpath = writable_akn_document_root_xpath(xml)
    if root_xpath is None:
        raise ValueError("FRBR identification write-back requires a single writable judgment or doc root")

    decision_date_name = _decision_date_name(root_xpath=root_xpath, court_code=court_code)
    manifestation_dates = _existing_manifestation_dates(xml)
    court_author_href = f"#{court_code.lower()}" if court_code else None

    meta = _ensure_meta_element(xml, root_xpath)
    new_identification = _build_identification_element(
        uri_path=uri_path,
        decision_date=decision_date,
        decision_date_name=decision_date_name,
        title=title,
        court_author_href=court_author_href,
        frbr_number=frbr_number,
        country=country,
        manifestation_dates=manifestation_dates,
    )

    existing_identifications = xml.get_xpath_nodes(IDENTIFICATION_XPATH)
    if existing_identifications:
        first = existing_identifications[0]
        insert_index = list(meta).index(first)
        for node in existing_identifications:
            meta.remove(node)
        meta.insert(insert_index, new_identification)
    else:
        meta.insert(0, new_identification)

    _ensure_tlc_organizations(xml, court_code=court_code)


def _ensure_meta_element(xml: XML, root_xpath: str) -> Element:
    meta_nodes = xml.get_xpath_nodes(META_XPATH)
    if len(meta_nodes) > 1:
        raise ValueError("Multiple meta elements under document root")
    if meta_nodes:
        return meta_nodes[0]
    child_order = DOC_ROOT_CHILDREN_ORDER if root_xpath == DOC_ROOT_XPATH else JUDGMENT_ROOT_CHILDREN_ORDER
    return xml.insert_element_in_child_order(root_xpath, "meta", AKN_NS, child_order)


def _ensure_references_element(xml: XML) -> Element:
    references_nodes = xml.get_xpath_nodes(_REFERENCES_XPATH)
    if references_nodes:
        return references_nodes[0]
    references = xml.insert_element_in_child_order(META_XPATH, "references", AKN_NS, _META_CHILDREN_ORDER)
    xml.set_element_attribute(references, "source", IDENTIFICATION_SOURCE)
    return references


def _ensure_tlc_organizations(xml: XML, *, court_code: str | None) -> None:
    references = _ensure_references_element(xml)
    _ensure_tlc_organization(
        xml,
        references,
        eid=_TNA_EID,
        href=_TNA_HREF,
        show_as=_TNA_SHOW_AS,
    )
    if court_code:
        court_eid = court_code.lower()
        try:
            court = courts.get_court_by_code(CourtCode(court_code.upper()))
            court_href = court.identifier_iri
            court_show_as = court.long_name
        except CourtNotFoundException:
            court_href = ""
            court_show_as = court_code.upper()
        _ensure_tlc_organization(
            xml,
            references,
            eid=court_eid,
            href=court_href,
            show_as=court_show_as,
        )


def _ensure_tlc_organization(
    xml: XML,
    references: Element,
    *,
    eid: str,
    href: str,
    show_as: str,
) -> None:
    if xml.get_xpath_nodes(f"{_REFERENCES_XPATH}/akn:TLCOrganization[@eId='{eid}']"):
        return
    references.append(_akn_element("TLCOrganization", eId=eid, href=href, showAs=show_as))


def _decision_date_name(*, root_xpath: str, court_code: str | None) -> str:
    if root_xpath == DOC_ROOT_XPATH:
        return "release"
    if court_code:
        try:
            court = courts.get_court_by_code(CourtCode(court_code.upper()))
            if court.type is InstitutionType.TRIBUNAL:
                return "decision"
        except CourtNotFoundException:
            pass
    return _DEFAULT_DECISION_DATE_NAME


def _existing_manifestation_dates(xml: XML) -> list[tuple[str, str]]:
    dates: list[tuple[str, str]] = []
    for node in xml.get_xpath_nodes(f"{FRBR_MANIFESTATION_XPATH}/akn:FRBRdate"):
        date_val = (node.get("date") or "").strip()
        if date_val:
            name_val = (node.get("name") or "transform").strip() or "transform"
            dates.append((date_val, name_val))
    if dates:
        return dates
    now_iso = datetime.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")
    return [(now_iso, "transform")]


def _akn_element(local_name: str, **attrib: str) -> Element:
    return etree.Element(f"{{{AKN_NS}}}{local_name}", attrib=attrib)


def _build_identification_element(
    *,
    uri_path: str,
    decision_date: datetime.date,
    decision_date_name: str,
    title: str | None,
    court_author_href: str | None,
    frbr_number: str | None,
    country: str | None,
    manifestation_dates: list[tuple[str, str]],
) -> Element:
    identification = _akn_element("identification", source=IDENTIFICATION_SOURCE)
    date_iso = decision_date.isoformat()

    work_uri = f"{FCL_BASE}/id/{uri_path}"
    work = _akn_element("FRBRWork")
    work.append(_akn_element("FRBRthis", value=work_uri))
    work.append(_akn_element("FRBRuri", value=work_uri))
    work.append(_akn_element("FRBRdate", date=date_iso, name=decision_date_name))
    if court_author_href:
        work.append(_akn_element("FRBRauthor", href=court_author_href))
    if country:
        work.append(_akn_element("FRBRcountry", value=country))
    if frbr_number:
        work.append(_akn_element("FRBRnumber", value=frbr_number))
    if title:
        work.append(_akn_element("FRBRname", value=title))
    identification.append(work)

    expression_uri = f"{FCL_BASE}/{uri_path}"
    expression = _akn_element("FRBRExpression")
    expression.append(_akn_element("FRBRthis", value=expression_uri))
    expression.append(_akn_element("FRBRuri", value=expression_uri))
    expression.append(_akn_element("FRBRdate", date=date_iso, name=decision_date_name))
    if court_author_href:
        expression.append(_akn_element("FRBRauthor", href=court_author_href))
    expression.append(_akn_element("FRBRlanguage", language=_DEFAULT_LANGUAGE))
    identification.append(expression)

    manifestation_uri = f"{FCL_BASE}/{uri_path}/data.xml"
    manifestation = _akn_element("FRBRManifestation")
    manifestation.append(_akn_element("FRBRthis", value=manifestation_uri))
    manifestation.append(_akn_element("FRBRuri", value=manifestation_uri))
    for date_val, name_val in manifestation_dates:
        manifestation.append(_akn_element("FRBRdate", date=date_val, name=name_val))
    manifestation.append(_akn_element("FRBRauthor", href=_DEFAULT_AUTHOR_HREF))
    manifestation.append(_akn_element("FRBRformat", value=_DEFAULT_FORMAT))
    identification.append(manifestation)

    return identification
