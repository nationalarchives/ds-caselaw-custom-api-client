import re

from caselawclient.types import DocumentIdentifierSlug

from . import Identifier, IdentifierSchema, SupplementaryAttribute


class ProceedingIdentifierSchema(IdentifierSchema):
    """
    Identifier schema describing a Proceeding Identifier (e.g. case number, appeal number).
    """

    name = "Proceeding Identifier"
    namespace = "proceeding"
    human_readable = True
    base_score_multiplier = 0.2

    allow_editing = True
    require_globally_unique = False
    allow_multiple = True
    document_types = None

    supplementary_attributes = (SupplementaryAttribute(name="label", required=False),)

    @classmethod
    def validate_identifier_value(cls, value: str) -> bool:
        return bool(value and value.strip())

    @classmethod
    def compile_identifier_url_slug(cls, value: str) -> DocumentIdentifierSlug:
        slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
        return DocumentIdentifierSlug(f"proceeding/{slug}")


class ProceedingIdentifier(Identifier):
    schema = ProceedingIdentifierSchema
    label: str | None

    def __init__(
        self,
        value: str,
        uuid: str | None = None,
        deprecated: bool = False,
        label: str | None = None,
    ) -> None:
        super().__init__(value=value, uuid=uuid, deprecated=deprecated)
        self.label = label
