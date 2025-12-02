#!/usr/bin/env python3
"""
Test Results Parser

This script parses test execution outputs to extract structured test results.

Input:
    - stdout_file: Path to the file containing standard output from test execution
    - stderr_file: Path to the file containing standard error from test execution

Output:
    - JSON file containing parsed test results with structure:
      {
          "tests": [
              {
                  "name": "test_name",
                  "status": "PASSED|FAILED|SKIPPED|ERROR"
              },
              ...
          ]
      }
"""

import dataclasses
import json
import sys
from enum import Enum
from pathlib import Path
from typing import List


class TestStatus(Enum):
    """The test status enum."""

    PASSED = 1
    FAILED = 2
    SKIPPED = 3
    ERROR = 4


@dataclasses.dataclass
class TestResult:
    """The test result dataclass."""

    name: str
    status: TestStatus

### DO NOT MODIFY THE CODE ABOVE ###
### Implement the parsing logic below ###


def parse_test_output(stdout_content: str, stderr_content: str) -> List[TestResult]:
    """
    Parse the test output content and extract test results.

    Args:
        stdout_content: Content of the stdout file
        stderr_content: Content of the stderr file

    Returns:
        List of TestResult objects

    Note to implementer:
        - Implement the parsing logic here
        - Use regular expressions or string parsing to extract test results
        - Create TestResult objects for each test found
    """
    import re

    # Vitest ~2.x default reporter (stdout). Symbols: ✓ pass, × fail, ↓ skip, ❯ file with failures.
    detail_re = re.compile(
        r"^\s{3}([✓×✗↓])\s+(.+?)\s+(\d+)ms\s*$"
    )
    fail_heading_re = re.compile(r"^ FAIL\s+(.+)$")
    # e.g. " ✓ x.test.ts (2 tests | 1 skipped) 1ms" or " ↓ a.ts (15 tests | 15 skipped)" (no ms on all-skip)
    file_line_re = re.compile(
        r"^ ([✓❯↓])\s+(.+?)\s+\(([^)]+)\)(?:\s+(\d+)ms)?\s*$"
    )
    starts_with_test_file = re.compile(
        r"^[\w./-]+\.(?:m?[jt]sx?)\s*>"
    )

    def parse_file_counts(inner: str) -> tuple[int, int, int, int]:
        """Return (total, failed, skipped, passed_explicit) from Vitest's (…) segment."""
        parts = [p.strip() for p in inner.split("|")]
        total = failed = skipped = passed = 0
        for p in parts:
            toks = p.split()
            if len(toks) >= 2 and toks[1] == "tests":
                total = int(toks[0])
            elif p.endswith("failed") and toks[0].isdigit():
                failed = int(toks[0])
            elif p.endswith("skipped") and toks[0].isdigit():
                skipped = int(toks[0])
            elif p.endswith("passed") and toks[0].isdigit():
                passed = int(toks[0])
        if passed == 0 and total > 0:
            passed = total - failed - skipped
        return total, failed, skipped, passed

    def belongs_to_file(test_name: str, file_path: str) -> bool:
        fp = file_path.strip()
        return test_name == fp or test_name.startswith(fp + " >")

    def qualify_title(title: str, current_file):
        """Detail lines often omit `file.ts >`; FAIL blocks use full titles — align keys."""
        t = title.strip()
        if not current_file:
            return t
        if starts_with_test_file.match(t):
            return t
        if t.startswith(current_file + " >"):
            return t
        return f"{current_file} > {t}"

    # name -> TestResult; track current file from Vitest per-file header lines.
    by_name: dict[str, TestResult] = {}
    current_file = None

    for line in stdout_content.splitlines():
        fl = file_line_re.match(line)
        if fl:
            _sym, path, _inner, _ms = fl.groups()
            current_file = path.strip()
            continue
        dm = detail_re.match(line)
        if dm:
            sym, title, _ms = dm.groups()
            title = qualify_title(title, current_file)
            if sym == "✓":
                by_name[title] = TestResult(title, TestStatus.PASSED)
            elif sym in ("×", "✗"):
                by_name[title] = TestResult(title, TestStatus.FAILED)
            elif sym == "↓":
                by_name[title] = TestResult(title, TestStatus.SKIPPED)
            continue
        fh = fail_heading_re.match(line)
        if fh:
            title = fh.group(1).strip()
            by_name[title] = TestResult(title, TestStatus.FAILED)

    file_rows: list[tuple[str, int, int, int, int]] = []
    for line in stdout_content.splitlines():
        m = file_line_re.match(line)
        if not m:
            continue
        _sym, path, inner, _ms = m.groups()
        total, failed, skipped, passed = parse_file_counts(inner)
        if total <= 0:
            continue
        file_rows.append((path.strip(), total, failed, skipped, passed))

    # Fill anonymous pass/skip/fail slots so before/after runs share stable keys per file.
    for path, total, failed, skipped, passed in file_rows:
        explicit_pass = sum(
            1
            for n, r in by_name.items()
            if r.status == TestStatus.PASSED and belongs_to_file(n, path)
        )
        explicit_skip = sum(
            1
            for n, r in by_name.items()
            if r.status == TestStatus.SKIPPED and belongs_to_file(n, path)
        )
        explicit_fail = sum(
            1
            for n, r in by_name.items()
            if r.status == TestStatus.FAILED and belongs_to_file(n, path)
        )

        for i in range(1, max(0, passed - explicit_pass) + 1):
            name = f"{path}::__pass_{i}"
            if name not in by_name:
                by_name[name] = TestResult(name, TestStatus.PASSED)
        for i in range(1, max(0, skipped - explicit_skip) + 1):
            name = f"{path}::__skip_{i}"
            if name not in by_name:
                by_name[name] = TestResult(name, TestStatus.SKIPPED)
        for i in range(1, max(0, failed - explicit_fail) + 1):
            name = f"{path}::__fail_{i}"
            if name not in by_name:
                by_name[name] = TestResult(name, TestStatus.FAILED)

    # Hard runner failure: no per-test signal but stderr shows vitest/node blew up
    if not by_name and stderr_content.strip():
        if re.search(r"\b(Error|ERROR|ELIFECYCLE)\b", stderr_content):
            return [
                TestResult(
                    "__runner__::error",
                    TestStatus.ERROR,
                )
            ]

    return sorted(by_name.values(), key=lambda r: r.name)


### Implement the parsing logic above ###
### DO NOT MODIFY THE CODE BELOW ###


def export_to_json(results: List[TestResult], output_path: Path) -> None:
    """
    Export the test results to a JSON file.

    Args:
        results: List of TestResult objects
        output_path: Path to the output JSON file
    """
    json_results = {
        'tests': [
            {'name': result.name, 'status': result.status.name} for result in results
        ]
    }

    with open(output_path, 'w') as f:
        json.dump(json_results, f, indent=2)


def main(stdout_path: Path, stderr_path: Path, output_path: Path) -> None:
    """
    Main function to orchestrate the parsing process.

    Args:
        stdout_path: Path to the stdout file
        stderr_path: Path to the stderr file
        output_path: Path to the output JSON file
    """
    # Read input files
    with open(stdout_path) as f:
        stdout_content = f.read()
    with open(stderr_path) as f:
        stderr_content = f.read()

    # Parse test results
    results = parse_test_output(stdout_content, stderr_content)

    # Export to JSON
    export_to_json(results, output_path)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        print('Usage: python parsing.py <stdout_file> <stderr_file> <output_json>')
        sys.exit(1)

    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))