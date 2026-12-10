import datetime
import os

import pytest
from bs4 import BeautifulSoup

from caselawclient.factories import DocumentBodyFactory
from caselawclient.models.documents import (
    DocumentBody,
)
from caselawclient.models.documents.body import (
    UnparsableDate,
)
from caselawclient.models.documents.metadata.fields.field import MetadataPartyValue
from caselawclient.types import DocumentCategory


class TestDocumentBody:
    def test_document_parsed(self):
        body = DocumentBody(b"""
            <akomaNtoso>Parsing succeeded</akomaNtoso>
        """)

        assert body.failed_to_parse is False

    def test_document_failed_to_parse(self):
        body = DocumentBody(b"""
            <error>Parsing failed</error>
        """)

        assert body.failed_to_parse is True

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_name(self, opening_tag, closing_tag):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <identification>
                            <FRBRWork>
                                <FRBRname value="Test Claimant v Test Defendant"/>
                            </FRBRWork>
                        </identification>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.name == "Test Claimant v Test Defendant"

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_court(self, opening_tag, closing_tag):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <proprietary>
                            <uk:court>Court of Testing</uk:court>
                        </proprietary>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.court == "Court of Testing"

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_jurisdiction(self, opening_tag, closing_tag):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <proprietary>
                            <uk:jurisdiction>SoftwareTesting</uk:jurisdiction>
                        </proprietary>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.jurisdiction == "SoftwareTesting"

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_categories(self, opening_tag, closing_tag):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <proprietary>
                            <uk:category>Breach of code of standards</uk:category>
                            <uk:category parent="Breach of code of standards">Standards not met</uk:category>
                            <uk:category>Appeals</uk:category>
                            <uk:category parent="Appeals">Registration variation</uk:category>
                        </proprietary>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.categories == [
            DocumentCategory(
                name="Breach of code of standards", subcategories=[DocumentCategory(name="Standards not met")]
            ),
            DocumentCategory(name="Appeals", subcategories=[DocumentCategory(name="Registration variation")]),
        ]

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_judges(self, opening_tag, closing_tag):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <header>
                        <p><judge refersTo="#judge-one">Judge One</judge></p>
                        <p><judge refersTo="#judge-two">Judge Two</judge></p>
                        <p><judge refersTo="#judge-one">Judge One</judge></p>
                        <p><judge>   </judge></p>
                    </header>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.judges == ["Judge One", "Judge Two"]

    def test_judges_empty_when_absent(self):
        body = DocumentBody(
            b"""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <judgment>
                    <header><p>No judges here</p></header>
                </judgment>
            </akomaNtoso>
        """
        )

        assert body.judges == []

    def test_judges_ignores_judges_outside_header(self):
        body = DocumentBody(
            b"""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <judgment>
                    <header>
                        <p><judge>Header Judge</judge></p>
                    </header>
                    <judgmentBody>
                        <decision>
                            <p>As <judge>Body Judge</judge> noted earlier...</p>
                        </decision>
                    </judgmentBody>
                </judgment>
            </akomaNtoso>
        """
        )

        assert body.judges == ["Header Judge"]

    def test_judges_flattens_nested_inline_markup(self):
        body = DocumentBody(
            b"""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <judgment>
                    <header>
                        <p><judge>Lord <span>Justice</span> Smith</judge></p>
                        <p><judge>Mrs Justice <i>Jones</i> &amp; Co</judge></p>
                    </header>
                </judgment>
            </akomaNtoso>
        """
        )

        assert body.judges == ["Lord Justice Smith", "Mrs Justice Jones & Co"]

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_parties(self, opening_tag, closing_tag):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <proprietary>
                            <uk:party role="Claimant">Jerry</uk:party>
                            <uk:party role="Defendant">Tom</uk:party>
                            <uk:party role="Claimant">Jerry</uk:party>
                            <uk:party>   </uk:party>
                            <uk:party>Unnamed Role</uk:party>
                        </proprietary>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.parties == [
            MetadataPartyValue(name="Jerry", role="Claimant"),
            MetadataPartyValue(name="Tom", role="Defendant"),
            MetadataPartyValue(name="Unnamed Role"),
        ]

    def test_parties_empty_when_absent(self):
        body = DocumentBody(
            b"""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <judgment>
                    <meta><proprietary/></meta>
                </judgment>
            </akomaNtoso>
        """
        )

        assert body.parties == []

    def test_parties_ignores_parties_outside_proprietary(self):
        body = DocumentBody(
            b"""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
                xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
                <judgment>
                    <meta>
                        <proprietary>
                            <uk:party role="Claimant">Meta Party</uk:party>
                        </proprietary>
                    </meta>
                    <header>
                        <p><uk:party role="Defendant">Header Party</uk:party></p>
                    </header>
                </judgment>
            </akomaNtoso>
        """
        )

        assert body.parties == [MetadataPartyValue(name="Meta Party", role="Claimant")]

    def test_parties_flattens_nested_inline_markup(self):
        body = DocumentBody(
            b"""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
                xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
                <judgment>
                    <meta>
                        <proprietary>
                            <uk:party role="Claimant">Acme <span>Ltd</span></uk:party>
                        </proprietary>
                    </meta>
                </judgment>
            </akomaNtoso>
        """
        )

        assert body.parties == [MetadataPartyValue(name="Acme Ltd", role="Claimant")]

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_category(self, opening_tag, closing_tag):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <proprietary>
                            <uk:category>Breach of code of standards</uk:category>
                        </proprietary>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.category == "Breach of code of standards"

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_case_number(self, opening_tag, closing_tag):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <proprietary>
                            <uk:caseNumber>2010/1/dis</uk:caseNumber>
                        </proprietary>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.case_number == "2010/1/dis"

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_court_and_jurisdiction_with_jurisdiction(
        self,
        opening_tag,
        closing_tag,
    ):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <proprietary>
                            <uk:court>UKFTT-CourtOfTesting</uk:court>
                            <uk:jurisdiction>SoftwareTesting</uk:jurisdiction>
                        </proprietary>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.court_and_jurisdiction_identifier_string == "UKFTT-CourtOfTesting/SoftwareTesting"

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_court_and_jurisdiction_without_jurisdiction(
        self,
        opening_tag,
        closing_tag,
    ):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <proprietary>
                            <uk:court>CourtOfTesting</uk:court>
                        </proprietary>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.court_and_jurisdiction_identifier_string == "CourtOfTesting"

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_date_as_string(self, opening_tag, closing_tag):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <identification>
                            <FRBRWork>
                                <FRBRdate date="2023-02-03"/>
                            </FRBRWork>
                        </identification>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        assert body.document_date_as_string == "2023-02-03"
        assert body.document_date_as_date == datetime.date(2023, 2, 3)

    @pytest.mark.parametrize(
        "opening_tag, closing_tag",
        [
            ("judgment", "judgment"),
            ('doc name="pressSummary"', "doc"),
        ],
    )
    def test_bad_date_as_string(self, opening_tag, closing_tag):
        body = DocumentBody(
            f"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <{opening_tag}>
                    <meta>
                        <identification>
                            <FRBRWork>
                                <FRBRdate date="kitten"/>
                            </FRBRWork>
                        </identification>
                    </meta>
                </{closing_tag}>
            </akomaNtoso>
        """.encode()
        )

        with pytest.warns(UnparsableDate):
            assert body.document_date_as_date is None
        with pytest.warns(DeprecationWarning):
            assert body.document_date_as_string == ""

    def test_absent_date_as_string(self):
        body = DocumentBody(b"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
            </akomaNtoso>
        """)

        assert body.document_date_as_string == ""
        assert body.document_date_as_date is None

    def test_dates(self, mock_api_client):
        body = DocumentBody(b"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <judgment>
                    <meta>
                        <identification>
                            <FRBRManifestation>
                                <FRBRdate date="2024-08-31T16:41:01" name="tna-enriched"/>
                                <FRBRdate date="2023-08-31T16:41:01" name="tna-enriched"/>
                                <FRBRdate date="2025-08-31T16:41:01" name="transform"/>
                                <FRBRdate date="2026-08-31T16:41:01" name="transform"/>
                            </FRBRManifestation>
                        </identification>
                    </meta>
                </judgment>
            </akomaNtoso>
        """)

        assert body.enrichment_datetime and body.enrichment_datetime.year == 2024
        assert body.transformation_datetime and body.transformation_datetime.year == 2026
        latest_manifestation_datetime = body.get_latest_manifestation_datetime()
        assert latest_manifestation_datetime and latest_manifestation_datetime.year == 2026
        assert body.get_latest_manifestation_type() == "transform"
        assert [x.year for x in body.get_manifestation_datetimes("tna-enriched")] == [2024, 2023]

    def test_document_with_no_dates(self, mock_api_client):
        body = DocumentBody(b"""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
                xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <judgment>
                    <meta>
                        <identification>
                            <FRBRManifestation>
                            </FRBRManifestation>
                        </identification>
                    </meta>
                </judgment>
            </akomaNtoso>
        """)

        assert body.enrichment_datetime is None
        assert body.transformation_datetime is None
        assert body.get_latest_manifestation_datetime() is None
        assert body.get_manifestation_datetimes("any") == []

    def test_content_html_for_standard_judgment(self):
        """Run our HTML XSLT on a judgment to make sure it's formatting as we expect."""

        with open(
            os.path.join(os.path.dirname(os.path.realpath(__file__)), "xslt", "test_standard_judgment.xml"), "r"
        ) as file:
            xml_document = file.read()

        with open(
            os.path.join(os.path.dirname(os.path.realpath(__file__)), "xslt", "test_standard_judgment.html"), "r"
        ) as file:
            target_html = file.read()
            prettified_target_html = BeautifulSoup(target_html, features="html.parser").prettify()

        body = DocumentBody(xml_document.encode())
        transformed_html = body.content_html("https://test.caselaw.nationalarchives.gov.uk/d-a1b2c3")
        assert transformed_html
        prettified_transformed_html = BeautifulSoup(transformed_html, features="html.parser").prettify()

        assert prettified_transformed_html == prettified_target_html

    def test_content_html_omits_non_web_image_formats(self):
        """WMF/EMF cannot be rendered by browsers or by Pillow on Linux (WeasyPrint)."""
        body = DocumentBodyFactory.build("""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
                xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
                <judgment name="decision">
                    <meta/>
                    <header>
                        <p><img src="crest.png" style="width:10pt;height:10pt"/></p>
                        <p><img src="photo.avif"/></p>
                        <p><img src="diagram.wmf" style="width:10pt;height:10pt"/></p>
                        <p><img src="chart.EMF"/></p>
                        <p>Visible text</p>
                    </header>
                    <judgmentBody>
                        <decision><p/></decision>
                    </judgmentBody>
                </judgment>
            </akomaNtoso>
        """)

        html = body.content_html("https://assets.example/d-a1b2c3")
        assert html
        assert "crest.png" in html
        assert "photo.avif" in html
        assert ".wmf" not in html.lower()
        assert ".emf" not in html.lower()

    def test_content_markdown_for_standard_judgment(self):
        """Run our Markdown XSLT on a judgment to make sure it's formatting as we expect."""

        with open(
            os.path.join(os.path.dirname(os.path.realpath(__file__)), "xslt", "test_standard_judgment.xml"), "r"
        ) as file:
            xml_document = file.read()

        with open(
            os.path.join(os.path.dirname(os.path.realpath(__file__)), "xslt", "test_standard_judgment.md"), "r"
        ) as file:
            target_markdown = file.read()

        body = DocumentBody(xml_document.encode())
        transformed_markdown = body.content_markdown("https://test.caselaw.nationalarchives.gov.uk/d-a1b2c3")
        assert transformed_markdown == target_markdown

    def test_content_markdown_returns_none_without_content(self):
        body = DocumentBodyFactory.build("""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <judgment name="decision">
                    <meta/>
                    <header><p/></header>
                    <judgmentBody><decision><p/></decision></judgmentBody>
                </judgment>
            </akomaNtoso>
        """)

        assert body.content_markdown("https://assets.example/d-a1b2c3") is None

    def test_content_markdown_omits_non_web_image_formats(self):
        body = DocumentBodyFactory.build("""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
                xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
                <judgment name="decision">
                    <meta/>
                    <header>
                        <p><img src="crest.png" alt="Court crest"/></p>
                        <p><img src="photo.avif"/></p>
                        <p><img src="diagram.wmf"/></p>
                        <p><img src="chart.EMF"/></p>
                        <p>Visible text</p>
                    </header>
                    <judgmentBody>
                        <decision><p/></decision>
                    </judgmentBody>
                </judgment>
            </akomaNtoso>
        """)

        markdown = body.content_markdown("https://assets.example/d-a1b2c3")
        assert markdown
        assert "![Court crest](https://assets.example/d-a1b2c3/crest.png)" in markdown
        assert "![](https://assets.example/d-a1b2c3/photo.avif)" in markdown
        assert ".wmf" not in markdown.lower()
        assert ".emf" not in markdown.lower()

    def test_content_markdown_structure_and_formatting(self):
        body = DocumentBodyFactory.build("""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
                xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
                <judgment name="decision">
                    <meta/>
                    <judgmentBody>
                        <decision>
                            <level eId="lvl_1">
                                <num>I.</num>
                                <heading>Introduction</heading>
                                <level eId="lvl_1_1">
                                    <heading>Background</heading>
                                    <paragraph eId="para_1">
                                        <num>1.</num>
                                        <content>
                                            <p>
                                                <span style="font-weight:bold">Bold</span><span style="font-weight:bold">merged</span>,
                                                <span style="font-style:italic">italic</span>,
                                                <span style="vertical-align:super">2</span>,
                                                <ref href="https://www.legislation.gov.uk/ukpga/1996/18">ERA 1996</ref>,
                                                <ref href="#local">local ref</ref>.<authorialNote marker="1"><p>Main footnote.</p></authorialNote>
                                            </p>
                                            <block name="embeddedStructure">
                                                <embeddedStructure>
                                                    <level><content><p>Quoted text.</p></content></level>
                                                </embeddedStructure>
                                            </block>
                                        </content>
                                    </paragraph>
                                </level>
                            </level>
                        </decision>
                    </judgmentBody>
                    <attachments>
                        <attachment>
                            <doc name="annex">
                                <mainBody>
                                    <p>Annex text.<authorialNote marker="2"><p>Annex footnote.</p></authorialNote></p>
                                </mainBody>
                            </doc>
                        </attachment>
                    </attachments>
                </judgment>
            </akomaNtoso>
        """)

        markdown = body.content_markdown("https://assets.example/d-a1b2c3")
        assert markdown == (
            "# I. Introduction\n\n"
            "## Background\n\n"
            "1\\. **Boldmerged**, *italic*, <sup>2</sup>, [ERA 1996](https://www.legislation.gov.uk/ukpga/1996/18), local ref.[^1]\n\n"
            "> Quoted text.\n\n"
            "---\n\n"
            "Annex text.[^2]\n\n"
            "[^1]: Main footnote.\n\n"
            "[^2]: Annex footnote.\n"
        )

    def test_content_markdown_tables(self):
        body = DocumentBodyFactory.build("""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
                <judgment name="decision">
                    <meta/>
                    <judgmentBody>
                        <decision>
                            <table>
                                <tr><th>Col A</th><th>Col B</th></tr>
                                <tr><td><p>Line 1<br/>Line 2</p></td><td><p>Pipe | here</p></td></tr>
                            </table>
                            <table>
                                <tr><td><p>No header</p></td><td><p>Cell 2</p></td></tr>
                            </table>
                        </decision>
                    </judgmentBody>
                </judgment>
            </akomaNtoso>
        """)

        markdown = body.content_markdown("https://assets.example/d-a1b2c3")
        assert markdown == (
            "| Col A | Col B |\n"
            "| --- | --- |\n"
            "| Line 1<br>Line 2 | Pipe \\| here |\n\n"
            "|  |  |\n"
            "| --- | --- |\n"
            "| No header | Cell 2 |\n"
        )

    def test_actual_content_header(self):
        body = DocumentBodyFactory.build("""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0" xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
            <judgment name="decision">
                <meta/>
                <header>
                    <p><span>a</span></p>
                </header>
                <judgmentBody>
                <decision>
                <p/>
                </decision>
                </judgmentBody>
            </judgment>
            </akomaNtoso>""")
        assert body.has_content

    def test_actual_content_judgment_body(self):
        body = DocumentBodyFactory.build("""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0" xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
            <judgment name="decision">
                <meta/>
                <header/>
                <judgmentBody>
                <decision>
                    <p><span>a</span></p>
                </decision>
                </judgmentBody>
            </judgment>
            </akomaNtoso>""")
        assert body.has_content

        def test_actual_content_preface(self):
            body = DocumentBodyFactory.build("""
                <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0" xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
                <doc name="pressSummary">
                    <meta/>
                    <preface>
                        <p><span>a</span></p>
                    </preface>
                    <mainBody>
                        <p/>
                    </mainBody>
                </doc>
                </akomaNtoso>""")
            assert body.has_content

    def test_no_actual_content(self):
        body = DocumentBodyFactory.build("""
            <akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0" xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
            <judgment name="decision">
                <meta/><header/>
                <judgmentBody>
                <decision>
                <p/>
                </decision>
                </judgmentBody>
            </judgment>
            </akomaNtoso>""")

        assert not (body.has_content)

    def test_minimal_xml_behaves_ok(self):
        body = DocumentBodyFactory.build("""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"/>
            """)
        assert not (body.has_content)
        assert not body.has_external_data

    def test_uk_party(self):
        body = DocumentBodyFactory.build("""
            <akomaNtoso xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn">
                <sometag>
                    <uk:party type='example'>someone</uk:party>
                </sometag>
            </akomaNtoso>""")
        assert body.has_external_data
