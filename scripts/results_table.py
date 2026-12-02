#!/usr/bin/env python3
"""Print the README results table from the committed example reports.

    python3 scripts/results_table.py            # print the table and the claim list
    python3 scripts/results_table.py --write    # rewrite them inside README.md and examples/README.md

Every number in the table is read from examples/*/run*/report.json, and the
claim list is the output of scripts/check_expectations.py.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START, END = "<!-- results:start -->", "<!-- results:end -->"


def load(subject_dir, run):
    path = os.path.join(ROOT, "examples", subject_dir, run, "report.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def signature(rep):
    """What must be equal for two runs to count as the same result: the
    status of every oracle on every step, and each step's transition status."""
    return [(s["id"], s["status"], sorted((k, v["status"]) for k, v in s["oracles"].items()))
            for s in rep["steps"]]


def cell(rep):
    if rep is None:
        return "not run"
    o, s = rep["summary"]["oracle_results"], rep["summary"]
    return "%d fail / %d pass / %d cannot-judge, exit %d" % (o["fail"], o["pass"], o["cannot_judge"], s["exit_code"])


def differences(a, b):
    out = []
    for sa, sb in zip(signature(a), signature(b)):
        if sa != sb:
            out.append(sa[0])
    return out


def observed(rep):
    """What the device looked like after each step (not a verdict)."""
    out = []
    for s in rep["steps"]:
        o = s.get("observed_after") or {}
        act = o.get("activity") or {}
        out.append((s["id"], o.get("display_size"), o.get("display_rotation"),
                    (o.get("device_state") or {}).get("name"), act.get("bounds"), act.get("windowing_mode")))
    return out


def observed_differences(a, b):
    return [x[0] for x, y in zip(observed(a), observed(b)) if x != y]


def table():
    with open(os.path.join(ROOT, "examples", "subjects.json"), encoding="utf-8") as f:
        subjects = json.load(f)
    lines = ["| Subject | App | Run 1 | Run 2 | Test IDs failed (run 1) | Steps exercised / blocked / not exercised (run 1) | Same check results in both runs? |",
             "|---|---|---|---|---|---|---|"]
    for sub in subjects:
        r1, r2 = load(sub["dir"], "run1"), load(sub["dir"], "run2")
        if r1 is None:
            continue
        failed = ", ".join("`%s`" % t for t in r1["summary"]["tests_failed"]) or "none"
        s = r1["summary"]
        steps = "%d / %d / %d" % (s["steps_exercised"], s["steps_blocked_by_app"], s["steps_not_exercised"])
        if r2 is None:
            same = "only one run"
        else:
            diff = differences(r1, r2)
            if diff or len(r1["steps"]) != len(r2["steps"]):
                same = "**no**, results differ in " + ", ".join("`%s`" % d for d in diff)
            else:
                same = "yes"
                odiff = observed_differences(r1, r2)
                if odiff:
                    same += ", but the device ended in a different state in " + ", ".join(
                        "`%s`" % d for d in odiff)
        lines.append("| [%s](examples/%s/run1/report.md) | %s | %s | %s | %s | %s | %s |" % (
            sub["subject"], sub["dir"], sub["what"], cell(r1), cell(r2), failed, steps, same))
    return "\n".join(lines)


XSTART, XEND = "<!-- expectations:start -->", "<!-- expectations:end -->"


def expectations():
    """Output of scripts/check_expectations.py as text."""
    import contextlib
    import importlib.util
    import io
    spec = importlib.util.spec_from_file_location(
        "check_expectations", os.path.join(ROOT, "scripts", "check_expectations.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        mod.main()
    return out.getvalue().strip()


def fill(path, start, end, text):
    with open(path, encoding="utf-8") as f:
        doc = f.read()
    a, b = doc.index(start) + len(start), doc.index(end)
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc[:a] + "\n" + text + "\n" + doc[b:])


def between(path, start, end):
    with open(path, encoding="utf-8") as f:
        doc = f.read()
    return doc[doc.index(start) + len(start):doc.index(end)].strip()


def main():
    if "--write" in sys.argv:
        fill(os.path.join(ROOT, "README.md"), START, END, table())
        fill(os.path.join(ROOT, "README.md"), XSTART, XEND, expectations())
        fill(os.path.join(ROOT, "examples", "README.md"), XSTART, XEND, expectations())
    else:
        print(table())
        print()
        print(expectations())


if __name__ == "__main__":
    main()
