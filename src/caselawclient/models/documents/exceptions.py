class CannotPublishUnpublishableDocument(Exception):
    """A document which has failed publication safety checks in `Document.is_publishable` cannot be published."""


class CannotRestoreDocument(Exception):
    """Base class for reasons why a previous version of a document cannot be restored."""


class CannotRestorePublishedDocument(CannotRestoreDocument):
    """A document which is currently published cannot have a previous version restored."""


class CannotRestoreDocumentWithoutConsignmentReference(CannotRestoreDocument):
    """A document cannot be restored when no TDR consignment reference is available, as its S3 assets cannot be located."""


class CannotEnrichUnenrichableDocument(Exception):
    """A document which cannot be enriched (see `Document.can_enrich`) tried to be sent to enrichment"""


class DocumentNotSafeForDeletion(Exception):
    """A document which is not safe for deletion cannot be deleted."""


class DocumentNotReparseable(Exception):
    """A document which isn't reparseable cannot be reparsed."""


class DocumentNotPersistedError(Exception):
    """A document constructed with from_xml must be saved before MarkLogic-backed operations are available."""


class DocumentAlreadyExistsError(Exception):
    """A document URI passed to from_xml already exists in MarkLogic."""


class DocumentNotLockedForEditingError(Exception):
    """A persisted document mutation was attempted without an active editing session."""


class DocumentEditingSessionAlreadyActiveError(Exception):
    """``editing_session`` was entered while a session is already active on this document."""


class DocumentMergeNotPossibleError(Exception):
    """A document failed the checks required to merge it into an existing document."""

    def __init__(self, messages: list[str]) -> None:
        self.messages = messages
        super().__init__("; ".join(messages))


class UnparsableDecisionDateError(Exception):
    """Save cannot rewrite body XML while the work decision date is present but unparsable."""
