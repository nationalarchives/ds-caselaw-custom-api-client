<?xml version="1.0" encoding="utf-8"?>

<xsl:transform xmlns:xsl="http://www.w3.org/1999/XSL/Transform" version="2.0"
	xpath-default-namespace="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
	xmlns:uk="https://caselaw.nationalarchives.gov.uk/akn"
	xmlns:xs="http://www.w3.org/2001/XMLSchema"
	exclude-result-prefixes="uk xs">

<xsl:output method="text" encoding="utf-8" />

<xsl:strip-space elements="*" />
<xsl:preserve-space elements="p block span a ref num heading tocItem courtType date docDate docTitle docType docketNumber judge lawyer neutralCitation party role" />

<xsl:param name="image-prefix" as="xs:string" />

<xsl:variable name="blank-line" as="xs:string" select="'&#10;&#10;'" />


<!-- escaping -->

<xsl:function name="uk:escape" as="xs:string">
	<xsl:param name="text" as="xs:string" />
	<xsl:sequence select="replace($text, '([\\`*_\[\]&lt;|])', '\\$1')" />
</xsl:function>

<!-- characters which only have a meaning at the start of a line, where they would turn a paragraph into a list, heading or quote -->
<xsl:function name="uk:escape-block-start" as="xs:string">
	<xsl:param name="text" as="xs:string" />
	<xsl:sequence select="replace(replace($text, '^([#&gt;+\-])', '\\$1'), '^(\d+)([.)])(\s|$)', '$1\\$2$3')" />
</xsl:function>

<xsl:function name="uk:tidy-edges" as="xs:string">
	<xsl:param name="text" as="xs:string" />
	<xsl:sequence select="replace($text, '^\s+|\s+$', '')" />
</xsl:function>

<xsl:function name="uk:tidy" as="xs:string">
	<xsl:param name="text" as="xs:string" />
	<xsl:sequence select="uk:tidy-edges(replace($text, ' {2,}', ' '))" />
</xsl:function>

<!-- Markdown only recognises emphasis and links when the delimiters touch the text, so any surrounding whitespace has to sit outside them -->
<xsl:function name="uk:wrap-trimmed" as="xs:string">
	<xsl:param name="text" as="xs:string" />
	<xsl:param name="open" as="xs:string" />
	<xsl:param name="close" as="xs:string" />
	<xsl:variable name="core" as="xs:string" select="uk:tidy-edges($text)" />
	<xsl:sequence select="
		if ($core = '') then $text
		else concat(substring-before($text, $core), $open, $core, $close, substring-after($text, $core))" />
</xsl:function>


<!-- inline styles -->

<xsl:function name="uk:has-style" as="xs:boolean">
	<xsl:param name="e" as="element()" />
	<xsl:param name="property" as="xs:string" />
	<xsl:param name="values" as="xs:string" />
	<xsl:sequence select="matches($e/@style, concat('(^|;)\s*', $property, '\s*:\s*(', $values, ')\s*(;|$)'))" />
</xsl:function>

<!-- Word documents are often split into many adjacent runs of the same style, and Markdown would show `**a****b**` literally.
     Emphasis is therefore written with these placeholders, so adjacent runs can be merged before they become real delimiters. -->
<xsl:variable name="bold-mark" as="xs:string" select="'&#xE001;'" />
<xsl:variable name="italic-mark" as="xs:string" select="'&#xE002;'" />

<xsl:function name="uk:render-emphasis" as="xs:string">
	<xsl:param name="text" as="xs:string" />
	<xsl:variable name="merged" as="xs:string"
		select="replace(replace($text, concat($bold-mark, $bold-mark), ''), concat($italic-mark, $italic-mark), '')" />
	<xsl:sequence select="replace(replace($merged, $bold-mark, '**'), $italic-mark, '*')" />
</xsl:function>

<xsl:function name="uk:apply-inline-styles" as="xs:string">
	<xsl:param name="e" as="element()" />
	<xsl:param name="text" as="xs:string" />
	<xsl:param name="is-bold" as="xs:boolean" />
	<xsl:param name="is-italic" as="xs:boolean" />
	<xsl:variable name="italicised" as="xs:string"
		select="if ($is-italic) then uk:wrap-trimmed($text, $italic-mark, $italic-mark) else $text" />
	<xsl:variable name="emboldened" as="xs:string"
		select="if ($is-bold) then uk:wrap-trimmed($italicised, $bold-mark, $bold-mark) else $italicised" />
	<xsl:sequence select="
		if (uk:has-style($e, 'vertical-align', 'super')) then uk:wrap-trimmed($emboldened, '&lt;sup&gt;', '&lt;/sup&gt;')
		else if (uk:has-style($e, 'vertical-align', 'sub')) then uk:wrap-trimmed($emboldened, '&lt;sub&gt;', '&lt;/sub&gt;')
		else $emboldened" />
</xsl:function>

<!-- Whether an ancestor is already bold or italic is tunnelled down, so nested runs don't repeat the delimiters -->
<xsl:template name="inline-content">
	<xsl:param name="in-bold" as="xs:boolean" select="false()" tunnel="yes" />
	<xsl:param name="in-italic" as="xs:boolean" select="false()" tunnel="yes" />
	<xsl:variable name="is-bold" as="xs:boolean" select="uk:has-style(., 'font-weight', 'bold|bolder|[6-9]00')" />
	<xsl:variable name="is-italic" as="xs:boolean" select="uk:has-style(., 'font-style', 'italic|oblique')" />
	<xsl:variable name="content">
		<xsl:apply-templates>
			<xsl:with-param name="in-bold" select="$in-bold or $is-bold" tunnel="yes" />
			<xsl:with-param name="in-italic" select="$in-italic or $is-italic" tunnel="yes" />
		</xsl:apply-templates>
	</xsl:variable>
	<xsl:value-of select="uk:apply-inline-styles(., string($content), $is-bold and not($in-bold), $is-italic and not($in-italic))" />
</xsl:template>

<xsl:template match="span | neutralCitation | docType | docTitle | courtType | docketNumber | docDate | date | party | role | judge | lawyer | heading">
	<xsl:call-template name="inline-content" />
</xsl:template>

<xsl:template match="text()">
	<xsl:value-of select="uk:escape(replace(., '\s+', ' '))" />
</xsl:template>

<xsl:template match="marker[@name='tab']">
	<xsl:text> </xsl:text>
</xsl:template>

<!-- inside table cells a line break has to be written as HTML, as a Markdown row cannot span lines -->
<xsl:template match="br">
	<xsl:param name="line-break" as="xs:string" select="'\&#10;'" tunnel="yes" />
	<xsl:value-of select="$line-break" />
</xsl:template>

<xsl:template match="num" />

<xsl:template match="meta" />


<!-- links and images -->

<xsl:function name="uk:link-destination" as="xs:string">
	<xsl:param name="href" as="xs:string" />
	<xsl:sequence select="replace(replace(iri-to-uri($href), '\(', '%28'), '\)', '%29')" />
</xsl:function>

<!-- only absolute links are kept; the rest are references into the original document which have no meaning in Markdown -->
<xsl:template match="a | ref">
	<xsl:variable name="content">
		<xsl:call-template name="inline-content" />
	</xsl:variable>
	<xsl:choose>
		<xsl:when test="matches(@href, '^https?://')">
			<xsl:value-of select="uk:wrap-trimmed(string($content), '[', concat('](', uk:link-destination(@href), ')'))" />
		</xsl:when>
		<xsl:otherwise>
			<xsl:value-of select="$content" />
		</xsl:otherwise>
	</xsl:choose>
</xsl:template>

<xsl:template match="img">
	<!-- Only emit MDN common web image formats (omit WMF/EMF etc.), as for the HTML transform.
	     https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Formats/Image_types#common_image_file_types -->
	<xsl:if test="matches(@src, '\.(apng|avif|gif|jpe?g|jfif|pjpeg|pjp|png|svg|webp)$', 'i')">
		<xsl:value-of select="concat('![', uk:escape(string(@alt)), '](', iri-to-uri(concat($image-prefix, '/', @src)), ')')" />
	</xsl:if>
</xsl:template>


<!-- footnotes -->

<xsl:template match="authorialNote">
	<xsl:value-of select="concat('[^', @marker, ']')" />
</xsl:template>

<xsl:template match="authorialNote" mode="definition">
	<xsl:variable name="text">
		<xsl:for-each select="p">
			<xsl:call-template name="inline-content" />
			<xsl:text> </xsl:text>
		</xsl:for-each>
	</xsl:variable>
	<xsl:value-of select="concat('[^', @marker, ']: ', uk:tidy(string($text)), $blank-line)" />
</xsl:template>


<!-- blocks -->

<xsl:template name="block">
	<xsl:param name="text" as="xs:string" />
	<xsl:if test="$text != ''">
		<xsl:value-of select="concat($text, $blank-line)" />
	</xsl:if>
</xsl:template>

<xsl:function name="uk:text-blocks" as="element()*">
	<xsl:param name="container" as="element()" />
	<xsl:sequence select="$container//(p | tocItem | block[not(@name = 'embeddedStructure')])[not(ancestor::authorialNote)]" />
</xsl:function>

<!-- the number of a paragraph is written at the start of its first block of text -->
<xsl:function name="uk:leading-number" as="xs:string?">
	<xsl:param name="block" as="element()" />
	<xsl:variable name="numbered" as="element()?" select="$block/ancestor::*[num][1]" />
	<xsl:if test="exists($numbered/(self::paragraph | self::subparagraph | self::blockContainer | self::level[not(heading)]))
		and uk:text-blocks($numbered)[1] is $block">
		<xsl:sequence select="uk:escape(normalize-space($numbered/num))" />
	</xsl:if>
</xsl:function>

<xsl:template match="p | tocItem | block">
	<xsl:variable name="content">
		<xsl:call-template name="inline-content" />
	</xsl:variable>
	<xsl:variable name="text" as="xs:string" select="uk:tidy(string($content))" />
	<xsl:call-template name="block">
		<xsl:with-param name="text" select="uk:escape-block-start(string-join((uk:leading-number(.), $text)[. != ''], ' '))" />
	</xsl:call-template>
</xsl:template>

<xsl:template match="level[heading]">
	<xsl:variable name="heading">
		<xsl:apply-templates select="heading" />
	</xsl:variable>
	<xsl:variable name="depth" as="xs:integer" select="min((count(ancestor-or-self::level), 6))" />
	<xsl:call-template name="block">
		<xsl:with-param name="text" select="string-join((
			string-join(for $i in 1 to $depth return '#', ''),
			uk:escape(normalize-space(num)),
			uk:tidy(string($heading)))[. != ''], ' ')" />
	</xsl:call-template>
	<xsl:apply-templates select="* except (num, heading)" />
</xsl:template>

<xsl:template match="block[@name='embeddedStructure']">
	<xsl:apply-templates select="*" />
</xsl:template>

<xsl:template match="embeddedStructure">
	<xsl:variable name="quoted">
		<xsl:apply-templates />
	</xsl:variable>
	<xsl:for-each select="tokenize(replace(string($quoted), '\s+$', ''), '\n')">
		<xsl:value-of select="if (. = '') then '&gt;' else concat('&gt; ', .)" />
		<xsl:text>&#10;</xsl:text>
	</xsl:for-each>
	<xsl:text>&#10;</xsl:text>
</xsl:template>

<xsl:template match="coverPage | header | preface">
	<xsl:apply-templates />
	<xsl:text>---</xsl:text>
	<xsl:value-of select="$blank-line" />
</xsl:template>

<xsl:template match="attachment/doc">
	<xsl:text>---</xsl:text>
	<xsl:value-of select="$blank-line" />
	<xsl:apply-templates />
</xsl:template>


<!-- tables -->

<xsl:function name="uk:table-row" as="xs:string">
	<xsl:param name="cells" as="xs:string*" />
	<xsl:param name="column-count" as="xs:integer" />
	<xsl:variable name="padding" as="xs:string*" select="for $i in 1 to ($column-count - count($cells)) return ''" />
	<xsl:sequence select="concat('| ', string-join(($cells, $padding), ' | '), ' |', '&#10;')" />
</xsl:function>

<xsl:template match="tr" mode="row">
	<xsl:param name="column-count" as="xs:integer" />
	<xsl:variable name="cells" as="xs:string*">
		<xsl:for-each select="th | td">
			<xsl:variable name="content">
				<xsl:apply-templates>
					<xsl:with-param name="line-break" select="'&lt;br&gt;'" tunnel="yes" />
				</xsl:apply-templates>
			</xsl:variable>
			<xsl:sequence select="replace(uk:tidy(string($content)), '\s*\n\s*', '&lt;br&gt;')" />
		</xsl:for-each>
	</xsl:variable>
	<xsl:value-of select="uk:table-row($cells, $column-count)" />
</xsl:template>

<!-- Markdown tables must have a header row, so a table without one is given an empty header. Row and column spans are not supported. -->
<xsl:template match="table[tr]">
	<xsl:variable name="column-count" as="xs:integer" select="max(for $row in tr return count($row/*))" />
	<xsl:variable name="header-row" as="element()?" select="tr[1][th]" />
	<xsl:value-of select="if (exists($header-row)) then () else uk:table-row((), $column-count)" />
	<xsl:apply-templates select="$header-row" mode="row">
		<xsl:with-param name="column-count" select="$column-count" />
	</xsl:apply-templates>
	<xsl:value-of select="uk:table-row(for $i in 1 to $column-count return '---', $column-count)" />
	<xsl:apply-templates select="tr except $header-row" mode="row">
		<xsl:with-param name="column-count" select="$column-count" />
	</xsl:apply-templates>
	<xsl:text>&#10;</xsl:text>
</xsl:template>


<!-- document -->

<xsl:template match="/">
	<xsl:variable name="markdown">
		<xsl:apply-templates />
		<xsl:apply-templates select="//authorialNote" mode="definition" />
	</xsl:variable>
	<xsl:value-of select="concat(uk:tidy-edges(uk:render-emphasis(string($markdown))), '&#10;')" />
</xsl:template>

</xsl:transform>
