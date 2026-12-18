from __future__ import annotations

import copy
import datetime
import logging
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from typing import TYPE_CHECKING, Any

from lxml import etree
from pydantic import ValidationError

from caselawclient.models.documents.body import DocumentBody
from caselawclient.models.documents.metadata.fields.collection import MetadataFieldsCollection
from caselawclient.models.documents.metadata.fields.field import MetadataField
from caselawclient.models.documents.metadata.fields.source import MetadataSource
from caselawclient.models.documents.versions import VersionType
from caselawclient.models.identifiers.collection import IdentifiersCollection
from caselawclient.models.utilities.aws import copy_assets
from caselawclient.types import DocumentURIString, SuccessFailureMessageTuple

if TYPE_CHECKING:
    from caselawclient.models.documents import Document

logger = logging.getLogger(__name__)

MERGED_PROPERTIES = (
    "source-organisation",
    "source-name",
    "source-email",
    "transfer-consignment-reference",
    "transfer-received-at",
    "parser-run-id",
)
""" MarkLogic properties describing where a document came from; when merging, a persisted source's values replace the target's. """


def _format_datetime(value: datetime.datetime) -> str:
    """Format a time for editors, e.g. ``17 December 2026 at 15:19 UTC``."""
    utc = value.astimezone(datetime.UTC)
    return f"{utc.day} {utc:%B %Y at %H:%M} UTC"


def _clone_metadata_fields(fields: MetadataFieldsCollection) -> MetadataFieldsCollection:
    cloned = MetadataFieldsCollection()
    for field in fields.values():
        cloned.add(
            MetadataField(
                name=field.name,
                value=field.value,
                source=field.source,
                id=field.id,
                timestamp=field.timestamp,
                rejected=field.rejected,
            )
        )
    return cloned


def _clone_identifiers(identifiers: IdentifiersCollection) -> IdentifiersCollection:
    cloned = IdentifiersCollection()
    for identifier in identifiers.values():
        cloned[identifier.uuid] = copy.copy(identifier)
    return cloned


def _clone_document_for_merge(document: Document) -> Document:
    body_xml = etree.tostring(document.body.content_as_xml_tree)
    clone = type(document)._assemble_from_body(  # noqa: SLF001
        DocumentBody(body_xml),
        document.api_client,
        uri=document.uri,
    )
    clone.metadata_fields = _clone_metadata_fields(document.metadata_fields)
    clone.identifiers = _clone_identifiers(document.identifiers)
    return clone


class DocumentMerge:
    """Merge a source document into an existing persisted target.

    Prefer ``document.merge_into(...)``; this class holds the implementation so
    ``Document`` stays focused on document state.
    """

    def __init__(self, source: Document) -> None:
        self.source = source

    def check_can_merge_into(self, target: Document) -> SuccessFailureMessageTuple:
        """Can ``source`` be merged into ``target``?

        Checks that need MarkLogic state only run when the source is persisted.
        """
        source = self.source
        messages: list[str] = []

        if source.uri == target.uri:
            messages.append("You cannot merge a document with itself")
        if source.is_version:
            messages.append("This document is a specific version, and cannot be used as a merge source")
        if target.is_version:
            messages.append("The target document is a specific version, and cannot be merged into")
        if type(source) is not type(target):
            messages.append(
                f"The type of {source.uri} ({type(source).document_noun}) does not match "
                f"the type of {target.uri} ({type(target).document_noun})"
            )

        # These queries only make sense for managed documents; MarkLogic errors if asked about a version's versions.
        if source._persisted and not source.is_version:  # noqa: SLF001
            if len(source.versions) > 1:
                messages.append("This document has more than one version")
            if source.has_ever_been_published:
                messages.append("This document has previously been published")
            if not source.safe_to_delete:
                messages.append("This document cannot be deleted because it is published")
            if not target.is_version and (age_failure := self._submission_age_failure(target)):
                messages.append(age_failure)

        return SuccessFailureMessageTuple(not messages, messages)

    def _submission_age_failure(self, target: Document) -> str | None:
        """Would merging replace ``target``'s latest court submission with an older one?

        Compares the persisted source's creation time (its submission time, as it must have a single version) with
        ``target.latest_submission_datetime``. Versions from editing, enrichment and the like are ignored: an edit
        to the target after the source arrived must not block the merge. Equal times are accepted.

        If the target has no recorded latest submission (a legacy document, or one only ever edited) the check is
        skipped; the editor still sees the full metadata diff before confirming the merge.
        """
        target_submitted = target.latest_submission_datetime
        if target_submitted is None:
            return None

        source_received = self.source.version_created_datetime
        if source_received >= target_submitted:
            return None

        return (
            f"{self.source.uri} was received on {_format_datetime(source_received)}, but {target.uri} has a newer "
            f"submission received on {_format_datetime(target_submitted)}. "
            "Merging would replace the newer submission with this older one."
        )

    def preview(self, target: Document) -> Document:
        """Return an unsaved copy of ``target`` showing the result of merging ``self.source`` into it.

        Does not acquire locks, mutate ``self.source`` or ``target``, or write to MarkLogic or S3.
        """
        preview_source = _clone_document_for_merge(self.source)
        preview_target = _clone_document_for_merge(target)
        DocumentMerge(preview_source)._apply_merge_to_target(preview_target)  # noqa: SLF001
        preview_target._write_resolved_metadata_to_body()  # noqa: SLF001
        preview_target._discard_cached_state()  # noqa: SLF001
        return preview_target

    def into(
        self,
        target_uri: DocumentURIString,
        message: str,
        *,
        version_type: VersionType = VersionType.SUBMISSION,
        automated: bool = False,
        payload: dict[str, Any] | None = None,
    ) -> Document:
        """
        Merge the source into the existing document at ``target_uri``, which becomes a new version of that document.

        The target must already be persisted, as MarkLogic's own versioning preserves its history. The source may
        be in memory only or already persisted. If persisted, its ingest properties (see ``MERGED_PROPERTIES``) replace
        the target's, its S3 assets are copied to the target, and it is deleted once everything else has succeeded; a
        failure before that point therefore leaves a duplicate rather than losing data.

        The target keeps all its identifiers and metadata claims; the source's are added to them. Where a schema
        allows only one non-deprecated identifier and the values differ, the target's is deprecated. Metadata held
        only in either document's body is turned into claims first, so neither body's values are lost; where the
        two disagree, the source wins. Newly synthesised target body claims are ranked below the source's DOCUMENT
        claims so an older stored source claim is not overwritten by a just-materialised target body value.

        This method holds an editing session for the whole merge. A persisted source is checked out first, unless the
        caller already holds one. The target is checked out and then loaded once; neither document is read again
        before those sessions end. Checks, the save and source cleanup all happen before the lock is released. A
        persisted source must still have a single version. Unsaved edits already on the source object are what get
        merged.

        :param target_uri: The URI of the existing document to merge into.
        :param message: Human-readable message describing the merge, stored on the new version.
        :param payload: Optional structured data stored on the version annotation. If omitted and the source is
            persisted, the payload of its latest version is used. If persisted, ``merged_from`` is added to it.

        :return: The updated target document.

        :raises DocumentNotFoundError: There is no document at ``target_uri``.
        :raises DocumentMergeNotPossibleError: The documents failed the checks required to merge them.
        """
        from caselawclient.models.documents import Document

        source = self.source
        if type(source) is Document:
            raise TypeError("Use a concrete document class such as Judgment or PressSummary to merge.")

        with ExitStack() as sessions:
            sessions.enter_context(self._source_lock())
            merge_payload = self._build_merge_payload(payload)
            target = sessions.enter_context(Document.open_for_editing(source.api_client, target_uri))
            self._merge_while_locked(
                target,
                message,
                version_type=version_type,
                automated=automated,
                payload=merge_payload,
            )

        target._discard_cached_state()  # noqa: SLF001

        return target

    @contextmanager
    def _source_lock(self) -> Iterator[None]:
        """Hold a checkout of a persisted source for the merge, without opening a second one.

        A caller who already loaded the source inside ``editing_session()`` keeps that session; this method
        does not check it in.
        """
        source = self.source
        if not source._persisted or source._editing_lock_held:  # noqa: SLF001
            yield
            return
        with source.editing_session():
            source._discard_cached_state()  # noqa: SLF001
            yield

    def _build_merge_payload(self, payload: dict[str, Any] | None) -> dict[str, Any]:
        source = self.source
        merge_payload: dict[str, Any] = dict(payload) if payload is not None else {}
        if not source._persisted:  # noqa: SLF001
            return merge_payload

        if payload is None:
            try:
                merge_payload = dict(source.structured_annotation.get("payload") or {})
            except ValidationError:
                logger.warning("Could not read the version annotation of %s; not inheriting its payload", source.uri)
        merge_payload["merged_from"] = source.uri
        return merge_payload

    def _merge_while_locked(
        self,
        target: Document,
        message: str,
        *,
        version_type: VersionType,
        automated: bool,
        payload: dict[str, Any],
    ) -> None:
        from caselawclient.models.documents.exceptions import DocumentMergeNotPossibleError

        source = self.source

        validation = self.check_can_merge_into(target)
        if not validation.success:
            raise DocumentMergeNotPossibleError(validation.messages)

        self._apply_merge_to_target(target)

        target.save(message, version_type=version_type, automated=automated, payload=payload)

        if source._persisted:  # noqa: SLF001
            self._hand_over_to(target)

    def _apply_merge_to_target(self, target: Document) -> None:
        self._materialise_body_claims_for_merge(target)

        target.body = self.source.body
        self._merge_identifiers_into(target)
        for metadata_field in self.source.metadata_fields.values():
            target.metadata_fields.add(metadata_field)

    def _materialise_body_claims_for_merge(self, target: Document) -> None:
        """Turn body-only metadata into claims on both documents, with the source winning ties.

        A claim is only taken from a body when materialisation adds one. Target first so that, when both sides
        synthesise a claim in this call, the source's later timestamp wins. Newly synthesised target DOCUMENT
        claims are then ranked just below any source DOCUMENT claim for the same field, so a pre-existing source
        claim is not beaten by a target body value that only became a claim during this merge.
        """
        source = self.source
        before_ids = set(target.metadata_fields)
        target._convert_body_claims_to_structured_metadata()  # noqa: SLF001
        newly_synthesised = [
            claim
            for claim_id, claim in target.metadata_fields.items()
            if claim_id not in before_ids and claim.source is MetadataSource.DOCUMENT
        ]

        source._convert_body_claims_to_structured_metadata()  # noqa: SLF001

        for claim in newly_synthesised:
            source_document_claims = [
                candidate
                for candidate in source.metadata_fields.by_name(claim.name)
                if candidate.source is MetadataSource.DOCUMENT and not candidate.rejected
            ]
            if not source_document_claims:
                continue
            earliest = min(candidate.timestamp for candidate in source_document_claims)
            claim.timestamp = earliest - datetime.timedelta(microseconds=1)

    def _merge_identifiers_into(self, target: Document) -> None:
        """
        Add the source's identifiers to ``target``'s, skipping any with the same value and schema.

        Where a schema permits only one non-deprecated identifier, the target's existing one is deprecated so the
        incoming one is preferred; nothing is removed.
        """
        for identifier in self.source.identifiers.values():
            if target.identifiers.contains(identifier):
                continue

            if not identifier.deprecated and not identifier.schema.allow_multiple:
                for existing in target.identifiers.values():
                    if existing.schema is identifier.schema:
                        existing.deprecated = True

            target.identifiers.add(identifier)

    def _hand_over_to(self, target: Document) -> None:
        """
        Move the persisted source's ingest properties and S3 assets to ``target``, then delete the source.

        Deletion is last, so a failure leaves a duplicate rather than losing data.
        """
        source = self.source
        for property_name in MERGED_PROPERTIES:
            value = source.api_client.get_property(source.uri, property_name)
            if value:
                source.api_client.set_property(target.uri, property_name, value)
        copy_assets(source.uri, target.uri, strict=True)
        source.delete()
