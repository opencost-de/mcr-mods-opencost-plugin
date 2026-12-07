<?xml version="1.0" encoding="UTF-8"?>
<!--
  intern2exchange.xsl - derive an openCost EXCHANGE document from a STORAGE
  (intern) document.

  SCOPE
    Input  : one openCost document, i.e. the element <opencost:data> and below.
    Output : the same document with every intern-only field removed, so that it
             validates against xsd/opencost.xsd.
    Between the two formats nothing else differs: `publication_type` in
    opencost_types_intern.xsd adds exactly four children and
    `publication_amount_paid_type` / `contract_amount_paid_type` add the intern
    bookkeeping leaves. `contract_type` and `contract_cost_data_type` are NOT
    redefined, so a contract subtree passes through untouched.

  NOT IN SCOPE - deliberately
    - Removing a wrapping <mods:extension>. This stylesheet is a pure function on
      an openCost document; getting from /mycoreobject to that document is
      mods2opencost.xsl's job. An identity template over a mods: wrapper would
      produce <mods:extension> inside <opencost:data>, which is invalid - the
      t/ corpus catches that.
    - Rewriting @xsi:schemaLocation. It would have to point at opencost.xsd here,
      but the input usually carries none and the schema is resolved by catalog.
    - Removing empty CONTAINERS. `amounts_paid` and `dates` are MANDATORY inside
      an invoice in the exchange schema, and `amounts_paid` requires at least one
      `amount_paid`. Dropping a container that looks empty would turn a valid
      intern document into an invalid exchange one.

  XSLT 1.0 on purpose: the deployment may use Xalan, where a 2.0-only construct
  fails at compile time. Keep it free of xsl:function and friends.
-->
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
  xmlns:opencost="https://opencost.de" exclude-result-prefixes="opencost">

  <xsl:output method="xml" indent="yes" encoding="UTF-8"/>

  <!--
    Intern-only fields of <amount_paid>, in both the publication and the contract
    type (the two lists carry the same 11 names). They have no template of their
    own, so the identity template below cannot reach them.
  -->
  <xsl:template match="opencost:payment_status | opencost:payment_method
                     | opencost:payment_model | opencost:original_currency
                     | opencost:original_amount | opencost:paying_unit
                     | opencost:gl_account | opencost:cost_centre
                     | opencost:transfer_reference | opencost:comment
                     | opencost:processing_date"/>

  <!--
    Intern-only fields of <publication>: the four children that the xs:redefine
    block in opencost_types_intern.xsd adds. `eligible` is a container here
    (unlike the leaf strips above), which is fine: it is OPTIONAL in the intern
    type and does not exist in the exchange type at all, so removing it can never
    invalidate the result. `fund` disappears together with its parent.
  -->
  <xsl:template match="opencost:manuscript_id | opencost:categories
                     | opencost:approval | opencost:eligible"/>

  <!--
    Atomic types: keep only the exchange subset. Both children are xs:all, so the
    copy below is not required for validity - it is here so that the output order
    is the schema order regardless of what the editor wrote, and so that an
    intern field added to the schema later cannot leak through without a change
    to this file.
  -->
  <xsl:template match="opencost:amount_paid">
    <xsl:copy>
      <xsl:copy-of select="@*"/>
      <xsl:copy-of select="opencost:currency | opencost:amount
                         | opencost:cost_type | opencost:vat"/>
    </xsl:copy>
  </xsl:template>

  <xsl:template match="opencost:amount_invoice">
    <xsl:copy>
      <xsl:copy-of select="@*"/>
      <xsl:copy-of select="opencost:currency | opencost:amount"/>
    </xsl:copy>
  </xsl:template>

  <!--
    dates is xs:choice(invoice, paid?) | (paid, invoice?): any ONE of the two
    dates is enough. Re-emitted explicitly so the pair keeps a legal order even
    if a stored document has them the other way round. With neither child the
    identity is copied unchanged - there is nothing to reorder.
  -->
  <xsl:template match="opencost:dates">
    <xsl:copy>
      <xsl:copy-of select="@*"/>
      <xsl:choose>
        <xsl:when test="opencost:invoice">
          <xsl:copy-of select="opencost:invoice"/>
          <xsl:copy-of select="opencost:paid"/>
        </xsl:when>
        <xsl:when test="opencost:paid">
          <xsl:copy-of select="opencost:paid"/>
        </xsl:when>
      </xsl:choose>
    </xsl:copy>
  </xsl:template>

  <!-- identity for everything else; stripped elements have no template -->
  <xsl:template match="node()|@*">
    <xsl:copy>
      <xsl:apply-templates select="node()|@*"/>
    </xsl:copy>
  </xsl:template>

</xsl:stylesheet>
