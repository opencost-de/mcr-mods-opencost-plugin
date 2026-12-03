#!/usr/bin/env python3
"""Schema guard for the openCost plugin.

Validates the fixtures under t/ against the schemas shipped in
src/main/resources/xsd/. There is no Maven test phase in this project, so this
script IS the test suite: run it after touching any XSD, and before a commit
that claims the schemas still behave.

    python3 t/check.py          # exit 0 = all verdicts as expected

Requires python3-xmlschema. The intern schema is XSD 1.1 (xs:redefine +
xs:extension + xs:assert), so XMLSchema11 is mandatory: an XSD 1.0 validator
does not fail loudly, it silently reports ZERO global elements and every
document then "fails" for the wrong reason.
"""

import sys
from pathlib import Path

try:
    import xmlschema
except ImportError:
    sys.exit("python3-xmlschema is missing (try: dnf install python3-xmlschema)")

ROOT = Path(__file__).resolve().parent.parent
XSD = ROOT / "src" / "main" / "resources" / "xsd"

EXCHANGE = XSD / "opencost.xsd"
INTERN = XSD / "opencost_intern.xsd"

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
]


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

    failures = 0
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
    if failures:
        print(f"{failures} of {len(CASES)} checks FAILED")
        return 1
    print(f"all {len(CASES)} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
