#!/usr/bin/env python3
"""boot-compare.py — guard G and the item-8 verdict (claim L on a second boot), rules fixed in logbook.md
(2026-12-19, "Item 8 PRE-REGISTRATION"). Writes nothing into the run directories.

  boot-compare.py --guard <run_dir>
      Guard G for one run: exit 0 if valid, 1 if not (prints the reason). Valid means instrument_valid
      (validity.txt, or the m3-aggregate.py fallback for older runs), 0 non-RLS packets on ran
      (ran_nonrls.txt), probe PDU packets per direction (rls_types.txt: RLS type 6, the dominant size) within
      ±5 % of 2450, and at most 50 other PDU packets in total (RRC system information: 25-26 on 2026-12-04).

  boot-compare.py --a1 <dirs...> --a2 <dirs...> [--b <dirs...>] [--out FILE]
      a1: condition A on boot 1 (m3_rep_2026-12-04_1..5); a2: condition A on boot 2; b: condition B
      (bypass) on boot 2. Prints and optionally writes the verdict:
        P1 every step of every valid a2 run within ±10 %;  P2 mean error per step over valid a2 within ±2 %;
        P3 at least 4 valid a2 runs.   PASS = P1 and P2 and P3; FAIL = not P1 or not P2;
        INCONCLUSIVE = P1 and P2 but not P3.
      Reported without a rule: boot difference (a2 − a1) of the mean error per step, flagged when
      |diff| > 1.0 percentage point; P1/P2 for b; the step-2 added delay of b minus a2 (predicted +0.185 ms
      from the bypass deduction, i.e. the difference of the two predictions).
"""
import argparse
import importlib.util
import json
import re
import statistics as st
import sys
from pathlib import Path

PDU_EXPECTED = 2450
PDU_TOL = 0.05
OTHER_PDU_MAX = 50   # non-probe PDU packets (RRC system information etc.): 25-26 per run on 2026-12-04
TOL_RUN = 10.0       # %, P1
TOL_MEAN = 2.0       # %, P2
MIN_VALID = 4        # P3
BOOT_FLAG_PP = 1.0   # percentage points, reported

_spec = importlib.util.spec_from_file_location("m3_aggregate", Path(__file__).with_name("m3-aggregate.py"))
m3agg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m3agg)


def guard(run):
    """(valid, reason)."""
    run = Path(run)
    ok, why = m3agg.instrument_validity(run)
    if not ok:
        return False, f"instrument: {why}"
    f = run / "ran_nonrls.txt"
    if not f.exists():
        return False, "ran_nonrls.txt missing"
    m = re.search(r":\s*(\d+)\s", f.read_text())
    if not m:
        return False, "ran_nonrls.txt unreadable"
    if int(m.group(1)) != 0:
        return False, f"{m.group(1)} non-RLS packets on ran"
    f = run / "rls_types.txt"
    if not f.exists():
        return False, "rls_types.txt missing"
    rows = {}   # source -> [(udp_bytes, packets)] of RLS type 6 (PDU transmission)
    for ln in f.read_text().splitlines()[1:]:
        p = ln.split()
        if len(p) >= 4 and p[1] == "6":
            rows.setdefault(p[0], []).append((int(p[2]), int(p[3])))
    if len(rows) != 2:
        return False, f"expected PDU rows from 2 sources (one per direction) in rls_types.txt, found {len(rows)}"
    probe = {src: max(r, key=lambda x: x[1]) for src, r in rows.items()}   # the probe is the dominant size
    sizes = {sz for sz, _ in probe.values()}
    pdu = [n for _, n in probe.values()]
    other = sum(n for src, r in rows.items() for sz, n in r if (sz, n) != probe[src])
    if len(sizes) != 1:
        return False, f"probe PDU size differs between directions: {sorted(sizes)}"
    bad = [n for n in pdu if abs(n - PDU_EXPECTED) > PDU_TOL * PDU_EXPECTED]
    if bad:
        return False, f"probe PDU packets {pdu}, outside {PDU_EXPECTED} ± {PDU_TOL:.0%}"
    if other > OTHER_PDU_MAX:
        return False, f"{other} non-probe PDU packets on ran (limit {OTHER_PDU_MAX}): something else crosses the queue"
    return True, f"probe PDU packets {pdu} ({sizes.pop()} B), {other} other PDU packets, 0 non-RLS"


def load(dirs, label, out):
    runs = []
    for d in sorted(dirs, key=lambda x: (len(x), x)):
        ok, why = guard(d)
        if not ok:
            out.append(f"  {label}: EXCLUDED {Path(d).name}: {why}")
            continue
        an = json.loads((Path(d) / "analysis.json").read_text())
        runs.append((Path(d).name, an))
    return runs


def per_step(runs):
    """[(errors %, added ms, ok flags)] per step."""
    n = len(runs[0][1]["steps"])
    return [([100 * r[1]["steps"][k]["err"] for r in runs], [r[1]["steps"][k]["added"] for r in runs],
             [abs(100 * r[1]["steps"][k]["err"]) <= TOL_RUN for r in runs]) for k in range(n)]


def criteria(runs, label, out):
    ps = per_step(runs)
    p1 = all(all(ok) for _, _, ok in ps)
    means = [st.mean(e) for e, _, _ in ps]
    p2 = all(abs(m) <= TOL_MEAN for m in means)
    out.append(f"  {label}: {len(runs)} valid runs: " + ", ".join(r[0] for r in runs))
    for k, (e, a, _) in enumerate(ps):
        sd = st.stdev(e) if len(e) > 1 else 0.0
        out.append(f"    step {k + 1}: error mean {means[k]:+.2f}% sd {sd:.2f} min {min(e):+.1f}% max {max(e):+.1f}%"
                   f" | added mean {st.mean(a):.3f} ms | predicted {runs[0][1]['steps'][k]['expected']:.3f} ms")
    out.append(f"    P1 (every step of every run within ±{TOL_RUN:.0f} %): {'yes' if p1 else 'NO'}")
    out.append(f"    P2 (mean error per step within ±{TOL_MEAN:.0f} %): {'yes' if p2 else 'NO'}")
    return p1, p2, means, ps


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--guard", metavar="RUN")
    ap.add_argument("--a1", nargs="+")
    ap.add_argument("--a2", nargs="+")
    ap.add_argument("--b", nargs="+", default=[])
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.guard:
        ok, why = guard(a.guard)
        print(f"guard G {Path(a.guard).name}: {'valid' if ok else 'INVALID'} ({why})")
        return 0 if ok else 1
    if not (a.a1 and a.a2):
        ap.error("--a1 and --a2 are required (or --guard RUN)")
    out = ["# Item 8: claim L on a second boot (rules: logbook.md, 2026-12-19 pre-registration)", ""]
    a1 = load(a.a1, "A boot 1", out)
    a2 = load(a.a2, "A boot 2", out)
    b = load(a.b, "B boot 2", out) if a.b else []
    if not a1 or not a2:
        out.append("no valid run in A boot 1 or A boot 2")
        print("\n".join(out))
        return 2
    out.append("Condition A, boot 2 (the criteria):")
    p1, p2, m2, ps2 = criteria(a2, "A boot 2", out)
    p3 = len(a2) >= MIN_VALID
    out.append(f"    P3 (at least {MIN_VALID} valid runs): {'yes' if p3 else 'NO'} ({len(a2)})")
    verdict = "PASS" if (p1 and p2 and p3) else ("FAIL" if not (p1 and p2) else "INCONCLUSIVE")
    out += ["", "Reported without a pass rule:", "Condition A, boot 1 (reference):"]
    _, _, m1, _ = criteria(a1, "A boot 1", out)
    out.append("Boot difference (A boot 2 − A boot 1), mean error per step:")
    for k, (x1, x2) in enumerate(zip(m1, m2)):
        d = x2 - x1
        flag = f"  > {BOOT_FLAG_PP:.1f} pp: LIMITATION for the paper" if abs(d) > BOOT_FLAG_PP else ""
        out.append(f"    step {k + 1}: {d:+.2f} pp{flag}")
    pooled = a1 + a2
    boots = set()
    for d in list(a.a1) + list(a.a2):
        s = Path(d) / "session.txt"
        if s.exists():
            boots |= {ln.split("=", 1)[1] for ln in s.read_text().splitlines() if ln.startswith("boot_id=")}
    out.append(f"Pooled A ({len(pooled)} runs, {len(boots)} distinct boot(s)):")
    for k, (e, _, _) in enumerate(per_step(pooled)):
        out.append(f"    step {k + 1}: error mean {st.mean(e):+.2f}% sd {st.stdev(e):.2f}")
    if b:
        out.append("Condition B (bypass), boot 2:")
        criteria(b, "B boot 2", out)
        ab = st.mean(r[1]["steps"][1]["added"] for r in b) - st.mean(r[1]["steps"][1]["added"] for r in a2)
        pr = b[0][1]["steps"][1]["expected"] - a2[0][1]["steps"][1]["expected"]
        out.append(f"    step 2 added delay, B − A: {ab:+.3f} ms (difference of the predictions {pr:+.3f} ms)")
    out += ["", f"VERDICT (claim L on boot 2): {verdict}"]
    text = "\n".join(out) + "\n"
    print(text, end="")
    if a.out:
        Path(a.out).write_text(text)
        print("written:", a.out)
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
