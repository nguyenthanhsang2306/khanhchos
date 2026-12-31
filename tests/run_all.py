#!/usr/bin/env python3
"""Unified test runner for KhanhChos Xiaozhi ESP32-S3-CAM N16R8 QA suites.

Runs standard unittest suites under tests/ and emits tests/reports/test_summary.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = Path(__file__).resolve().parent
SUMMARY_PATH = TESTS_DIR / "reports" / "test_summary.json"

SUITES_CORE = [
    "tests.test_hardware_pins",
    "tests.test_state_machine_parity",
    "tests.test_ws_protocol",
    "tests.test_mechanical_cad",
    "tests.test_firmware_overlay",
]
SUITE_BROWSER = "tests.test_browser_e2e"


class _StructuredResult(unittest.TextTestResult):
    def __init__(self, stream, descriptions, verbosity):
        super().__init__(stream, descriptions, verbosity)
        self.records: list[dict[str, Any]] = []
        self.failed_methods: set[str] = set()
        self.subtest_failures = 0
        self.subtest_errors = 0

    def addSuccess(self, test):
        super().addSuccess(test)
        self.records.append({"test": test.id(), "status": "PASS", "detail": ""})

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.records.append({"test": test.id(), "status": "SKIP", "detail": str(reason)})

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.failed_methods.add(test.id())
        self.records.append({"test": test.id(), "status": "FAIL", "detail": self._exc_info_to_string(err, test)})

    def addError(self, test, err):
        super().addError(test, err)
        self.failed_methods.add(test.id())
        self.records.append({"test": test.id(), "status": "ERROR", "detail": self._exc_info_to_string(err, test)})

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            is_fail = issubclass(err[0], test.failureException)
            status = "FAIL" if is_fail else "ERROR"
            self.failed_methods.add(test.id())
            if is_fail:
                self.subtest_failures += 1
            else:
                self.subtest_errors += 1
            self.records.append(
                {
                    "test": subtest.id(),
                    "status": status,
                    "detail": self._exc_info_to_string(err, subtest),
                    "is_subtest": True,
                }
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run KhanhChos Xiaozhi QA test suites.")
    parser.add_argument("--skip-browser", action="store_true", help="Skip Playwright browser E2E suite")
    parser.add_argument("--quiet", action="store_true", help="Reduced console verbosity")
    parser.add_argument("--failfast", action="store_true", help="Stop on first failure/error")
    args = parser.parse_args(argv)

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    module_names = list(SUITES_CORE)
    if not args.skip_browser:
        module_names.append(SUITE_BROWSER)

    loader = unittest.TestLoader()
    master_suite = unittest.TestSuite()
    for mod in module_names:
        master_suite.addTests(loader.loadTestsFromName(mod))

    runner = unittest.TextTestRunner(
        verbosity=1 if args.quiet else 2,
        failfast=args.failfast,
        resultclass=_StructuredResult,
    )
    t0 = time.perf_counter()
    result: _StructuredResult = runner.run(master_suite)  # type: ignore[assignment]
    elapsed_sec = round(time.perf_counter() - t0, 3)

    pass_count = sum(1 for r in result.records if r["status"] == "PASS")
    skip_count = sum(1 for r in result.records if r["status"] == "SKIP")
    setup_skip_count = sum(
        1 for r in result.records if r["status"] == "SKIP" and r["test"].startswith(("setUpClass ", "setUpModule "))
    )
    method_skip_count = skip_count - setup_skip_count
    fail_count = len(result.failures)
    err_count = len(result.errors)

    summary = {
        "schema_version": "1.0.0",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": sys.version,
        "skip_browser": bool(args.skip_browser),
        "suites_loaded": module_names,
        "elapsed_sec": elapsed_sec,
        "tests_run": result.testsRun,
        "passed": pass_count,
        "skipped": skip_count,
        "method_skipped": method_skip_count,
        "setup_skipped": setup_skip_count,
        "failures": fail_count,
        "errors": err_count,
        "failed_methods": len(result.failed_methods),
        "subtest_failures": result.subtest_failures,
        "subtest_errors": result.subtest_errors,
        "overall_ok": result.wasSuccessful(),
        "results": result.records,
    }
    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_PATH.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"\n[run_all] tests_run={result.testsRun} passed={pass_count} skipped={skip_count} "
        f"failures={fail_count} errors={err_count} elapsed={elapsed_sec}s"
    )
    print(f"[run_all] Summary written: {SUMMARY_PATH}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
