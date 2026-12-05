"""Regression tests for the conservative runtime license policy."""
import runpy
from pathlib import Path
import unittest

policy = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/check_licenses.py"))
status = policy["license_status"]
check = policy["check_report"]


class LicenseTests(unittest.TestCase):
    def test_approved_spdx(self):
        for expression in ["MIT", "BSD-3-Clause", "Apache-2.0 AND (MIT OR ISC)"]:
            self.assertTrue(status({"license_expression": expression})[0])

    def test_fail_closed(self):
        for expression in ["GPL-3.0-only", "AGPL-3.0-only", "MIT OR GPL-3.0-only",
                           "MIT AND LicenseRef-Private", "MIT WITH Exception", "MIT OR",
                           "MIT BSD-3-Clause", "(MIT", "MIT +"]:
            self.assertFalse(status({"license_expression": expression, "license": "MIT"})[0])
        self.assertFalse(status({})[0])
        self.assertFalse(status({"classifier": ["License :: OSI Approved :: BSD License"]})[0])

    def test_legacy_and_conflicts(self):
        self.assertTrue(status({"license": "MIT License", "classifier": ["License :: OSI Approved :: MIT License"]})[0])
        self.assertFalse(status({"license": "MIT", "classifier": ["License :: Other/Proprietary License"]})[0])

    def test_transitive_failure(self):
        report = {"install": [
            {"requested": True, "metadata": {"name": "direct", "version": "1", "license_expression": "MIT"}},
            {"requested": False, "metadata": {"name": "transitive", "version": "2", "license_expression": "GPL-3.0-only"}},
        ]}
        self.assertEqual(check(report), ["transitive==2"])
