"""Fail closed on unapproved runtime dependency license metadata."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
APPROVED = frozenset({"Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause",
                      "ISC", "PSF-2.0", "0BSD", "Zlib"})
# Exact legacy aliases only; ambiguous classifiers (e.g. generic BSD) are
# deliberately not sufficient. Review upstream evidence before expanding policy.
ALIASES = {"MIT License": "MIT", "Apache License 2.0": "Apache-2.0",
           "Apache Software License": "Apache-2.0",
           "BSD 3-Clause License": "BSD-3-Clause",
           "BSD 2-Clause License": "BSD-2-Clause",
           "ISC License": "ISC", "Python Software Foundation License": "PSF-2.0"}


def approved_expression(expression):
    # Conservative policy: every branch of AND/OR must be approved.
    # Reject exceptions, custom identifiers, malformed and ambiguous expressions.
    tokens = re.findall(r"[A-Za-z0-9.+-]+|[^\s]", expression)
    index = 0

    def term():
        nonlocal index
        if index >= len(tokens):
            return False
        token = tokens[index]
        index += 1
        if token == "(":
            if not compound() or index >= len(tokens) or tokens[index] != ")":
                return False
            index += 1
            return True
        return token in APPROVED

    def compound():
        nonlocal index
        if not term():
            return False
        while index < len(tokens) and tokens[index] in ("AND", "OR"):
            index += 1
            if not term():
                return False
        return True

    return bool(tokens) and compound() and index == len(tokens)


def license_status(metadata):
    expression = metadata.get("license_expression")
    if expression:
        return approved_expression(expression), expression
    # Legacy free-form field must itself explicitly identify an approved license.
    # Classifiers alone cannot reliably distinguish BSD variants or Apache versions.
    legacy = (metadata.get("license") or "").strip()
    if legacy:
        normalized = ALIASES.get(legacy, legacy)
        # Do not accept conflicting legacy license classifiers.
        classifiers = [c for c in metadata.get("classifier", [])
                       if c.startswith("License ::") and c != "License :: OSI Approved"]
        for classifier in classifiers:
            label = classifier.split(" :: ")[-1]
            if label not in (legacy, normalized, "BSD License" if normalized.startswith("BSD-") else "") and ALIASES.get(label) != normalized:
                return False, f"{legacy} / {classifier}"
        return approved_expression(normalized), legacy
    return False, "missing explicit license metadata"


def check_report(report):
    failures = []
    for entry in report["install"]:
        meta = entry["metadata"]
        ok, license_name = license_status(meta)
        name = f"{meta['name']}=={meta['version']}"
        print(f"{'PASS' if ok else 'FAIL'} {name}: {license_name}")
        if not ok:
            failures.append(name)
    return failures


def main():
    manifest = json.loads((ROOT / "custom_components/mailbox_mcp/manifest.json").read_text())
    requirements = manifest["requirements"]
    if not requirements:
        print("No integration-owned Python runtime dependencies.")
        return 0
    with tempfile.TemporaryDirectory() as temp:
        report = Path(temp) / "resolution.json"
        # Resolve transitive dependencies from scratch using wheels only.
        # Never install or execute the packages for this metadata check.
        subprocess.run([sys.executable, "-m", "pip", "install", "--dry-run",
                        "--ignore-installed", "--only-binary=:all:", "--report",
                        str(report), *requirements], check=True)
        failures = check_report(json.loads(report.read_text()))
    if failures:
        print("Manual license review required: " + ", ".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
