#!/usr/bin/env python3
"""paper-excerpts.py — verbatim excerpts of logbook.md (and README.en.md) for the paper (paper/inputs/excerpts/).

  paper-excerpts.py write [--commit REV]   write paper/inputs/excerpts/*.md from the files at REV (default HEAD)
  paper-excerpts.py check                  every block is byte-identical to its source lines, at the recorded
                                           commit and in the working tree; exit 1 on any difference

Each block is a whole logbook entry (from its "## " heading to the line before the next heading, trailing blank
lines dropped), a README section, or one line found by its exact start. Nothing is summarised or edited. Each
file starts with a table of its sources: entry (date and title), line range and commit.
Read only: it reads the repository and writes only under paper/inputs/excerpts/.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "paper" / "inputs" / "excerpts"
LB = "logbook.md"


def E(title):            # a whole logbook entry, found by the start of its heading ("## <date> — <title>")
    return ("entry", LB, title)


def L(start):            # one logbook line, found by its exact start
    return ("line", LB, start)


SPEC = {
    "s2-definitions": ("Step C pre-registration (definitions of D, R, T_s, violation, the C-3b prediction) and result", [
        E("2026-12-15 — Step C pre-registration"),
        E("2026-12-15 — Step C result"),
    ]),
    "s4-controls": ("V2, its infeasibility, amendment V2'; R3, R3b (T_HO = 0 defect) and R3b2; the 2026-12-18 deviation; data releases (item 6)", [
        E("2026-12-16 — V2 criteria pre-registration"),
        E("2026-12-16 — Correction to the V2 preregistration"),
        E("2026-12-16 — R3 runner and synthetic v2 plan"),
        E("2026-12-16 — R3 first attempt stopped"),
        E("2026-12-16 — R3 actuator regression PASSES"),
        E("2026-12-16 — V2 runner implemented"),
        E("2026-12-16 — V2 first attempt stopped"),
        E("2026-12-16 — V2 live attempts 191045 and 192105"),
        E("2026-12-16 — V2 NOT PASSED"),
        E("2026-12-16 — Amendment V2'"),
        E("2026-12-16 — V2' tooling implemented"),
        E("2026-12-16 — V2' gate PASSES"),
        E("2026-12-18 — Deviation: the V2' tooling"),
        E("2026-12-18 — R3b pre-registration"),
        E("2026-12-18 — R3b tooling"),
        E("2026-12-18 — R3b result"),
        E("2026-12-18 — R3b2 result"),
        E("2026-12-19 — Item 6 plan (DRAFT"),
        E("2026-12-19 — Item 6 plan ACCEPTED"),
        E("2026-12-19 — Item 6 steps 6-1 to 6-4"),
        E("2026-12-19 — Item 6, gate 6-5 attempt 1"),
        E("2026-12-19 — Item 6, gate 6-5 attempt 2"),
    ]),
    "s5-artifact": ("Item 4 (clean VM, failed attempts included), item 5 (artifact test, both tool defects included), item 6 (identical reproduction)", [
        E("2026-12-18 — v1 checklist item 4"),
        E("2026-12-18 — installer: apt step tolerant"),
        E("2026-12-18 — `compose/clean-images.sh`"),
        E("2026-12-18 — item 4: test VM on the lab host"),
        E("2026-12-18 — item 4: VirtualBox fails"),
        E("2026-12-18 — item 4: clean-VM attempts 1 and 2"),
        E("2026-12-18 — item 4 CLOSED"),
        E("2026-12-18 — sizing: tested minimum"),
        E("2026-12-18 — item 4 evidence archived"),
        E("2026-12-18 — Item 5 plan:"),
        E("2026-12-18 — Item 5 plan ACCEPTED"),
        E("2026-12-18 — Item 5 tools built"),
        E("2026-12-18 — Item 5, closing run 1 of 2"),
        E("2026-12-19 — Item 5, closing run 2 of 2"),
        E("2026-12-19 — Item 5, closing run 3 (same VM, after the fix)"),
        E("2026-12-19 — Item 5, closing run 3 (clean VM"),
        E("2026-12-19 — Item 5, closing run 4 (same VM"),
        E("2026-12-19 — Item 5, closing run 4 (VM"),
        E("2026-12-19 — Item 6 plan (DRAFT"),
        E("2026-12-19 — Item 6 plan ACCEPTED"),
        E("2026-12-19 — Item 6 steps 6-1 to 6-4"),
        E("2026-12-19 — Item 6, gate 6-5 attempt 1"),
        E("2026-12-19 — Item 6, gate 6-5 attempt 2"),
    ]),
    "s5-instrument": ("C-14b (rule and result) and the outlier classification (M3 and item 9)", [
        L("**C-14b Validation of the instrument.**"),
        L("**C-14b:** 320 switch-directions checked"),
        E("2026-12-04 — M3: outliers, transient and 5 repetitions"),
        E("2026-12-19 — Item 9 plan (DRAFT"),
        E("2026-12-19 — Item 9 plan ACCEPTED"),
        E("2026-12-19 — Item 9, reproduction gate"),
    ]),
    "s5-claimL": ("Item 8 complete: pre-registration, P2 FAIL, option (1), reproduction gate", [
        E("2026-12-19 — Item 8 PRE-REGISTRATION"),
        E("2026-12-19 — Item 8 pre-registration ACCEPTED"),
        E("2026-12-19 — Item 8: false STOP"),
        E("2026-12-19 — Item 8 RESULT"),
        E("2026-12-19 — Item 8, option (1)"),
        E("2026-12-19 — Item 8, reproduction gate"),
    ]),
    "s5-claimI": ("Step C result", [
        E("2026-12-15 — Step C result"),
    ]),
    "s5-demo": ("Items 10 and 10b: what the demo shows, acceptance criteria, fixes", [
        E("2026-12-19 — Item 10 plan (DRAFT"),
        E("2026-12-19 — Item 10 plan ACCEPTED"),
        E("2026-12-19 — Item 10 build"),
        E("2026-12-19 — Item 10 acceptance"),
        E("2026-12-19 — Item 10b plan (DRAFT"),
        E("2026-12-19 — Item 10b plan ACCEPTED"),
        E("2026-12-19 — Item 10b build"),
        E("2026-12-19 — Item 10b fix: live monitor crashed"),
        E("2026-12-19 — Item 10b: owner's T3"),
        E("2026-12-19 — Item 10b fix: the live monitor watched"),
        E("2026-12-19 — Item 10b fix: \"Plan\""),
        E("2026-12-19 — Item 10b: monitor changes"),
        E("2026-12-19 — README in English; demo figure"),
        E("2026-12-19 — v1: item 10 CLOSED"),
    ]),
    "s6-model-finding": ("Claim S: scope, viability check STOP, post-hoc note (the 'violate' class is empty at T_HO = 40 ms)", [
        E("2026-12-21 — v1 scope amended"),
        E("2026-12-21 — Claim S offline viability check"),
        E("2026-12-21 — Post-hoc note on the claim S STOP"),
    ]),
    "s7-limitations": ("README Known limitations; M4a step 4 (not passed); the sequence of the M4a isolation rules", [
        ("section", "README.en.md", "Known limitations"),
        E("2026-12-14 — M4a step 4: acceptance rules"),
        E("2026-12-14 — M4a step 4: tools built"),
        E("2026-12-14 — M4a step 4: S4-4' approved"),
        E("2026-12-14 — M4a step 4: two session attempts"),
        E("2026-12-14 — M4a step 4 result"),
        E("2026-12-04 — M4a step 2: isolation criterion"),
        E("2026-12-04 — M4a step 2: test tooling prepared"),
        E("2026-12-05 — M4a step 2 result"),
        E("2026-12-05 — Step 2: verdict kept"),
        E("2026-12-05 — M4a step 2, rule 2 (DRAFT"),
        E("2026-12-05 — M4a step 2, rule 2: tooling"),
        E("2026-12-05 — M4a step 2, rule 2 result"),
        E("2026-12-07 — Step 2: stop iterating rules"),
        E("2026-12-07 — M4a step 2, rule 3 (confirmatory"),
        E("2026-12-07 — Rule 3 tooling written"),
        E("2026-12-12 — Status: the 2026-12-07 start"),
        E("2026-12-12 — M4a step 2, rule 3 result"),
        E("2026-12-12 — How to report the rule-3 result"),
    ]),
}


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], check=True, capture_output=True, text=True).stdout


def locate(lines, kind, key):
    """1-based inclusive (start, end) of one block in a list of lines (with their line ends)."""
    if kind == "line":
        hits = [i for i, l in enumerate(lines) if l.startswith(key)]
        if len(hits) != 1:
            raise SystemExit(f"line start {key!r}: {len(hits)} matches, need 1")
        return hits[0] + 1, hits[0] + 1
    head = "## " + key if kind == "section" else "## " + key
    hits = [i for i, l in enumerate(lines) if l.startswith(head)]
    if len(hits) != 1:
        raise SystemExit(f"heading {head!r}: {len(hits)} matches, need 1")
    s = e = hits[0]
    while e + 1 < len(lines) and not re.match(r"## ", lines[e + 1]):
        e += 1
    while e > s and not lines[e].strip():
        e -= 1
    return s + 1, e + 1


def entry_of(lines, n):
    for i in range(n - 1, -1, -1):
        if lines[i].startswith("## "):
            return lines[i][3:].strip()
    return "(no heading)"


BEGIN = re.compile(r"^<!-- BEGIN (\S+):(\d+)-(\d+) @([0-9a-f]+) -->\n$")


def write(rev):
    full = git("rev-parse", rev).strip()
    src = {}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (theme, blocks) in SPEC.items():
        head = [f"# {name}: {theme}\n\n",
                "Verbatim excerpts, generated by `tools/paper-excerpts.py write`; checked by `tools/paper-excerpts.py check`.\n",
                "Text between a BEGIN and an END marker is a byte-for-byte copy of the source lines; nothing is summarised.\n\n",
                "| # | Source entry (date — title) | File | Lines | Commit |\n|---|---|---|---|---|\n"]
        body = []
        for k, (kind, f, key) in enumerate(blocks, 1):
            if f not in src:
                src[f] = git("show", f"{full}:{f}").splitlines(keepends=True)
            lines = src[f]
            s, e = locate(lines, kind, key)
            title = entry_of(lines, s) if f == LB else f"README section: {key}"
            head.append(f"| {k} | {title.replace('|', '/')} | `{f}` | {s}–{e} | `{full[:12]}` |\n")
            body.append(f"\n<!-- BEGIN {f}:{s}-{e} @{full} -->\n")
            body.extend(lines[s - 1:e])
            body.append(f"<!-- END {f}:{s}-{e} -->\n")
        (OUT / f"{name}.md").write_text("".join(head) + "".join(body))
        print(f"wrote {OUT / name}.md ({len(blocks)} blocks)")


def check():
    bad, n = 0, 0
    cache = {}
    for p in sorted(OUT.glob("*.md")):
        lines = p.read_text().splitlines(keepends=True)
        i = 0
        while i < len(lines):
            m = BEGIN.match(lines[i])
            if not m:
                i += 1
                continue
            f, s, e, rev = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
            j = lines.index(f"<!-- END {f}:{s}-{e} -->\n", i)
            block = lines[i + 1:j]
            for label, key in (("commit", (rev, f)), ("working tree", (None, f))):
                if key not in cache:
                    cache[key] = (git("show", f"{rev}:{f}") if rev else (ROOT / f).read_text()).splitlines(keepends=True)
                if cache[key][s - 1:e] != block:
                    print(f"DIFF {p.name}: {f}:{s}-{e} differs from the {label}")
                    bad += 1
            n += 1
            i = j + 1
    print(f"{n} blocks checked, {bad} differences")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "write":
        rev = sys.argv[sys.argv.index("--commit") + 1] if "--commit" in sys.argv else "HEAD"
        write(rev)
    elif len(sys.argv) == 2 and sys.argv[1] == "check":
        sys.exit(check())
    else:
        sys.exit(__doc__)
