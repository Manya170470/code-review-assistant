"""Turn a pytest JUnit XML report into a Markdown summary for the GitHub Actions job page."""
import sys
import xml.etree.ElementTree as ET


def summarize(path: str) -> str:
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    total = sum(int(s.get("tests", 0)) for s in suites)
    failed = sum(int(s.get("failures", 0)) + int(s.get("errors", 0)) for s in suites)
    skipped = sum(int(s.get("skipped", 0)) for s in suites)
    secs = sum(float(s.get("time", 0)) for s in suites)
    out = ["## 🧪 Test results", "",
           f"**{total - failed - skipped} passed**, **{failed} failed**, {skipped} skipped in {secs:.2f}s", ""]
    bad = [tc for tc in root.iter("testcase") if tc.find("failure") is not None or tc.find("error") is not None]
    if bad:
        out += ["| Failing test | Message |", "|---|---|"]
        for tc in bad:
            node = tc.find("failure") if tc.find("failure") is not None else tc.find("error")
            msg = (node.get("message") or "").splitlines()[0] if node.get("message") else ""
            out.append(f"| `{tc.get('classname')}::{tc.get('name')}` | {msg} |")
    return "\n".join(out)


if __name__ == "__main__":
    print(summarize(sys.argv[1]))
