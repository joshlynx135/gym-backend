import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def summarize(title: str, report: Path) -> str:
    if not report.exists():
        return f"### {title}\n\nNo report was produced.\n"

    root = ET.parse(report).getroot()
    suites = [root] if root.tag == "testsuite" else list(root)
    totals = {
        name: sum(int(suite.get(name, 0)) for suite in suites) for name in ("tests", "failures", "errors", "skipped")
    }
    seconds = sum(float(suite.get("time", 0)) for suite in suites)
    passed = totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
    verdict = "passed" if totals["failures"] + totals["errors"] == 0 else "FAILED"

    lines = [
        f"### {title}: {verdict}",
        "",
        "| Tests | Passed | Failed | Errors | Skipped | Time |",
        "|---|---|---|---|---|---|",
        f"| {totals['tests']} | {passed} | {totals['failures']} | {totals['errors']} "
        f"| {totals['skipped']} | {seconds:.1f} s |",
        "",
    ]
    for case in root.iter("testcase"):
        for kind in ("failure", "error"):
            problem = case.find(kind)
            if problem is not None:
                message = (problem.get("message") or kind).strip() or kind
                lines.append(f"- `{case.get('classname')}::{case.get('name')}`: {message.splitlines()[0]}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(summarize(sys.argv[1], Path(sys.argv[2])), end="")
