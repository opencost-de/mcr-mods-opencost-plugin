#!/usr/bin/env python3
"""Schema and derivation guard for the openCost plugin.

Two stages, both must pass:

  1. DERIVATION - runs src/main/resources/xsl/intern2exchange.xsl over the
     fixtures and compares the result with the expected documents. This is the
     half that catches "valid but wrong": a transform that drops too much still
     produces a VALID exchange document, so validation cannot see the damage.
  2. VALIDATION - validates the fixtures under t/ against the schemas shipped
     in src/main/resources/xsd/.

There is no Maven test phase in this project, so this script IS the test suite:
run it after touching any XSD or XSL, and before a commit that claims they
still behave.

    python3 t/check.py          # exit 0 = all verdicts as expected

Requires python3-xmlschema (XSD 1.1) and python3-lxml (XSLT). The intern schema
is XSD 1.1 (xs:redefine + xs:extension + xs:assert), so XMLSchema11 is
mandatory: an XSD 1.0 validator does not fail loudly, it silently reports ZERO
global elements and every document then "fails" for the wrong reason.
"""

import sys
from pathlib import Path

try:
    import xmlschema
    # Documented entry point; `from lxml import etree` works too, but type
    # checkers read it from a stub module that hides the XSLT classes.
    from lxml.etree import (XSLT, XSLTApplyError, XSLTParseError,
                            _ProcessingInstruction, Comment, QName,
                            parse, tostring, fromstring)
except ImportError as exc:
    sys.exit(f"{exc.name} is missing "
             "(try: dnf install python3-xmlschema python3-lxml)")

ROOT = Path(__file__).resolve().parent.parent
XSD = ROOT / "src" / "main" / "resources" / "xsd"
XSL_DIR = ROOT / "src" / "main" / "resources" / "xsl"

EXCHANGE = XSD / "opencost.xsd"
INTERN = XSD / "opencost_intern.xsd"
INTERN_TO_EXCHANGE = XSL_DIR / "intern2exchange.xsl"

OPENCOST_NS = "https://opencost.de"

# Element names that exist ONLY in the storage format: the four children the
# xs:redefine block in opencost_types_intern.xsd adds to publication_type, and
# the intern leaves of amount_paid (same 11 names in the publication and the
# contract type). `fund` is listed because it lives under intern-only
# `eligible` and would be an orphan if its parent were stripped alone.
INTERN_ONLY = {
    "manuscript_id", "categories", "approval", "eligible", "fund",
    "payment_status", "payment_method", "payment_model",
    "original_currency", "original_amount", "paying_unit", "gl_account",
    "cost_centre", "transfer_reference", "comment", "processing_date",
}

# (input, expected, why) - derivation cases, run BEFORE validation
DERIVATIONS = [
    (
        ROOT / "t/fixtures/intern-full.xml",
        ROOT / "t/fixtures/intern-full-exchange.xml",
        "every intern field is stripped, everything else is kept verbatim",
    ),
    (
        ROOT / "t/fixtures/exchange-only.xml",
        ROOT / "t/fixtures/exchange-only.xml",
        "idempotence: an exchange document comes back unchanged",
    ),
]

# (fixture, schema, expect_valid, why)
CASES = [
    (
        ROOT / "t/fixtures/exchange-only.xml",
        EXCHANGE,
        True,
        "a plain exchange document is valid exchange",
    ),
    (
        ROOT / "t/fixtures/exchange-only.xml",
        INTERN,
        True,
        "Round A: intern accepts a document with no intern fields",
    ),
    (
        ROOT / "t/fixtures/intern-full.xml",
        INTERN,
        True,
        "the full internal shape is valid storage",
    ),
    (
        ROOT / "t/fixtures/intern-full.xml",
        EXCHANGE,
        False,
        "GOLDEN RULE: intern fields must not leak into exchange/OAI",
    ),
    (
        ROOT / "t/invalid/gate-a-partial.xml",
        INTERN,
        False,
        "Gate A rejects a partial set of intern fields",
    ),
    (
        ROOT / "t/invalid/contract-missing.xml",
        INTERN,
        False,
        "contract-based payment requires part_of_contract",
    ),
    (
        ROOT / "t/fixtures/eligible-multi-fund.xml",
        INTERN,
        True,
        "eligible is a publication-level list of repeatable fund references",
    ),
    (
        ROOT / "t/invalid/eligible-bad-fund.xml",
        INTERN,
        False,
        "fund must be a member of the closed eligible_id_type vocabulary",
    ),
    (
        ROOT / "t/fixtures/intern-full-exchange.xml",
        EXCHANGE,
        True,
        "the expected derivation is itself a valid exchange document",
    ),
]


def canonical(tree):
    """Whitespace- and comment-insensitive form of a document.

    Only whitespace-only text nodes are dropped, so a space INSIDE a value
    (e.g. "payment completed") still matters. Comments are dropped because they
    are annotations, not data - the transform copies a comment along with its
    parent element, and indentation cannot be told apart from real content in a
    mixed-content-free schema.
    """
    clone = fromstring(tostring(tree.getroot()))
    for el in clone.iter():
        for child in list(el):
            if child.tag is Comment or isinstance(child, _ProcessingInstruction):
                el.remove(child)
        if el.text is not None and not el.text.strip():
            el.text = None
        if el.tail is not None and not el.tail.strip():
            el.tail = None
    return clone


def tree_problems(tree):
    """Why `tree` is not a clean exchange document; empty list means clean."""
    problems = []
    for el in tree.iter():
        if el.tag is Comment:
            continue
        qname = QName(el)
        if qname.localname in INTERN_ONLY:
            problems.append(f"intern element <{qname.localname}> left in the output")
        elif qname.namespace != OPENCOST_NS:
            problems.append(f"foreign element {{{qname.namespace}}}"
                            f"{qname.localname} (only openCost may survive)")
    return problems


def derivation_stage():
    """Run the stylesheet and compare. Returns (failures, results)."""
    try:
        transform = XSLT(parse(str(INTERN_TO_EXCHANGE)))
    except XSLTParseError as exc:
        print(f"FAIL cannot compile {INTERN_TO_EXCHANGE.name}: {exc}")
        return 1, []

    failures = 0
    results = []
    width = max(len(c[0].name) for c in DERIVATIONS) + 2
    for source, expected_path, why in DERIVATIONS:
        for path in (source, expected_path):
            if not path.is_file():
                sys.exit(f"missing file: {path}")

        try:
            result = transform(parse(str(source)))
        except XSLTApplyError as exc:
            # A match pattern that stops matching the schema (e.g. a renamed
            # intern element) fails here. It must count as FAIL, never as a
            # crash that skips the rest of the suite.
            print(f"FAIL {source.name:<{width}} -> {expected_path.name:<26} "
                  f"transform failed: {exc}")
            failures += 1
            results.append((source, None))
            continue

        expected = canonical(parse(str(expected_path)))
        got = canonical(result.getroot().getroottree())

        if tostring(got) == tostring(expected):
            equal = "yes"
            if expected_path.resolve() == source.resolve():
                equal = "yes (same document)"
        else:
            equal = "NO"

        problems = tree_problems(result.getroot().getroottree())
        ok = equal != "NO" and not problems
        print(f"{'ok  ' if ok else 'FAIL'} {source.name:<{width}} -> "
              f"{expected_path.name:<26} equals {equal:<18} "
              f"{'clean' if not problems else 'PROBLEMS'}  {why}")
        if not ok:
            failures += 1
            for problem in problems:
                print(f"     {problem}")
            if equal == "NO":
                print("     --- expected ---")
                print(tostring(expected, pretty_print=True).decode())
                print("     --- got ---")
                print(tostring(got, pretty_print=True).decode())
        results.append((source, result))
    return failures, results


def load(path):
    if not path.is_file():
        sys.exit(f"missing file: {path}")
    schema = xmlschema.XMLSchema11(str(path))
    # An XSD 1.1 schema that silently produced no global elements would make
    # every document invalid for the wrong reason. Catch that here, once.
    if path == INTERN and "data" not in schema.elements:
        sys.exit(f"{path} declares no global element 'data' - broken schema")
    return schema


def main():
    schemas = {EXCHANGE: load(EXCHANGE), INTERN: load(INTERN)}

    print(f"== derivation ({INTERN_TO_EXCHANGE.name}) ==")
    failures, results = derivation_stage()

    # The DERIVED documents must validate too. Equality against a fixture that
    # nobody validated would only prove the stylesheet is consistent with
    # itself; validation is the half that proves the OUTPUT is exchange data.
    print()
    print(f"== derived output vs {EXCHANGE.name} ==")
    width = max(len(s.name) for s, r in results) + 9
    for source, result in results:
        if result is None:
            failures += 1
            print(f"FAIL derived {source.name:<{width}} - no output to validate")
            continue
        payload = tostring(result)
        is_valid = schemas[EXCHANGE].is_valid(payload)
        print(f"{'ok  ' if is_valid else 'FAIL'} derived {source.name:<{width}} "
              f"expected valid   got {'valid' if is_valid else 'invalid'}")
        if not is_valid:
            failures += 1
            for err in schemas[EXCHANGE].iter_errors(payload):
                print(f"     {err.reason}")

    print()
    print(f"== fixture validation ==")
    width = max(len(c[0].name) for c in CASES) + 2
    for fixture, schema_path, expect_valid, why in CASES:
        is_valid = schemas[schema_path].is_valid(str(fixture))
        ok = is_valid == expect_valid
        wanted = "valid" if expect_valid else "invalid"
        got = "valid" if is_valid else "invalid"
        mark = "ok  " if ok else "FAIL"
        print(f"{mark} {fixture.name:<{width}} vs {schema_path.name:<22} "
              f"expected {wanted:<8} got {got:<8} {why}")
        if not ok:
            failures += 1

    print()
    total = len(DERIVATIONS) + len(results) + len(CASES)
    if failures:
        print(f"{failures} of {total} checks FAILED")
        return 1
    print(f"all {total} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
