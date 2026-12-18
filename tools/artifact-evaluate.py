#!/usr/bin/env python3
"""artifact-evaluate.py <artifact_dir> [--gaps-root DIR] [--results-root DIR] [--elapsed-s N]

Gate of the minimal artifact test (logbook 2026-12-18, "Item 5 plan", accepted the same day). Not paper data.
<artifact_dir>/runs.txt lists one line per claim: "<claim> <run_name>", claims L, I0, I100, I300.

  (L)    the m3-step run is instrument-valid and has 3 steps, each within +-10 % of its predicted added delay
         (analysis.json of tools/m3-analyze.py);
  (V)    every gap run is instrument-valid (validity.txt of tools/m4a-gap-run.sh), mode stick, the T_HO of its claim,
         8 HO events with that T_HO, D in both directions, no unterminated gap, no unassigned violation;
  (I-a)  per run and T_s in {0, 100, 300}: the number of switches with D > R + T_s (R = 40 ms) equals EXPECTED;
  (I-b)  T_HO > 0: window <= D <= window + 20 ms in both directions; T_HO = 0: D <= 20 ms in both directions.
         The paper's +10 ms check is printed for information only.
Overall PASS = L and V and I-a and I-b. Time over 30 min is reported apart (an item-5 failure, not a testbed one).
Writes <artifact_dir>/summary.txt and fig_artifact.svg (pure Python, no matplotlib); changes nothing else.
Exit code 0 on PASS, 1 on FAIL.
"""
import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
L_TOL = 0.10
BAND_MS = 20.0          # artifact band (accepted 2026-12-18)
PAPER_BAND_MS = 10.0    # C-14b of the paper, information only
R_MS = 40.0             # stick
T_S = (0, 100, 300)
N_EVENTS = 8
TIME_LIMIT_S = 1800
CLAIMS = {"I0": 0, "I100": 100, "I300": 300}
EXPECTED = {0: {0: 0, 100: 0, 300: 0}, 100: {0: 8, 100: 0, 300: 0}, 300: {0: 8, 100: 8, 300: 0}}


def read_kv(path):
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def valid(run_dir):
    p = run_dir / "validity.txt"
    return p.exists() and "instrument_valid=1" in p.read_text()


def eval_l(run_dir):
    why, lines = [], []
    if not valid(run_dir):
        why.append("(L) m3-step run not instrument-valid")
    a = run_dir / "analysis.json"
    if not a.exists():
        return why + ["(L) analysis.json missing"], lines
    steps = json.loads(a.read_text()).get("steps", [])
    if len(steps) != 3:
        why.append(f"(L) {len(steps)} steps, expected 3")
    for s in steps:
        err = s.get("err")
        ok = isinstance(err, (int, float)) and math.isfinite(err) and abs(err) <= L_TOL
        lines.append(f"  step {s.get('rate', 0) / 1e3:6.0f} kb/s: added {s.get('added', float('nan')):7.3f} ms, "
                     f"predicted {s.get('expected', float('nan')):7.3f} ms, error {100 * (err or 0):+5.1f} % "
                     f"{'OK' if ok else 'OUT OF +-10 %'}")
        if not ok:
            why.append(f"(L) step {s.get('rate')} b/s error {err}")
    return why, lines


def eval_i(run_dir, gaps_root, t_ho):
    why, info, points = [], [], []
    if not valid(run_dir):
        why.append("(V) gap run not instrument-valid")
    meta = read_kv(run_dir / "meta.txt")
    if meta.get("mode") != "stick":
        why.append(f"(V) mode {meta.get('mode')}, expected stick")
    try:
        if int(float(meta.get("t_ho_ms", "nan"))) != t_ho:
            why.append(f"(V) meta t_ho_ms {meta.get('t_ho_ms')}, expected {t_ho}")
    except ValueError:
        why.append(f"(V) meta t_ho_ms {meta.get('t_ho_ms')} unreadable")
    g = gaps_root / run_dir.name / "gaps.json"
    if not g.exists():
        return why + ["(V) gaps.json missing"], info, points
    g = json.loads(g.read_text())
    ev = g.get("switches", [])
    if len(ev) != N_EVENTS:
        why.append(f"(V) {len(ev)} events, expected {N_EVENTS}")
    if g.get("unassigned_violations"):
        why.append(f"(V) {len(g['unassigned_violations'])} unassigned violations")
    for e in ev:
        i = e.get("i")
        if e.get("event") != "HO" or abs(float(e.get("t_ho_ms", -1)) - t_ho) > 1e-6:
            why.append(f"(V) event {i}: {e.get('event')} T_HO {e.get('t_ho_ms')}, expected HO {t_ho}")
        d = e.get("D_ms", {})
        if len(d) != 2 or any(e.get("unterminated", {}).values()):
            why.append(f"(V) event {i}: D in {len(d)} directions or unterminated")
        w = float(e.get("window_ms", 0) or 0)
        for direc, v in d.items():
            if not (isinstance(v, (int, float)) and math.isfinite(v)):
                why.append(f"(V) event {i} {direc}: D not a number")
                continue
            points.append((t_ho, i, direc, v, w))
            if t_ho == 0:
                if v > BAND_MS:
                    why.append(f"(I-b) event {i} {direc}: D {v:.2f} ms > {BAND_MS:g} ms at T_HO 0")
                if v > PAPER_BAND_MS:
                    info.append(f"event {i} {direc}: D {v:.2f} ms > paper's {PAPER_BAND_MS:g} ms")
            else:
                if not (w <= v <= w + BAND_MS):
                    why.append(f"(I-b) event {i} {direc}: D {v:.2f} ms outside [{w:.2f}, {w + BAND_MS:.2f}]")
                if not (w <= v <= w + PAPER_BAND_MS):
                    info.append(f"event {i} {direc}: D {v:.2f} ms outside paper band [{w:.2f}, {w + PAPER_BAND_MS:.2f}]")
    counts = {}
    for ts in T_S:
        key = f"stick_Ts{ts}"
        if any(key not in e.get("violation", {}) for e in ev):
            why.append(f"(I-a) {key} missing in some event")
        counts[ts] = sum(1 for e in ev if e.get("violation", {}).get(key))
        if counts[ts] != EXPECTED[t_ho][ts]:
            why.append(f"(I-a) T_s {ts}: {counts[ts]}/{len(ev)} violate, expected {EXPECTED[t_ho][ts]}/{N_EVENTS}")
    return why, info, points, counts


def svg(points, path):
    """D per switch-direction against T_HO, with the artifact band and the R + T_s thresholds (log-free, linear)."""
    W, H, ml, mr, mt, mb = 640, 420, 70, 150, 30, 50
    ymax = 360.0
    xs = {0: 0, 100: 1, 300: 2}
    X = lambda t: ml + (xs[t] + 0.5) * (W - ml - mr) / 3
    Y = lambda v: H - mb - min(v, ymax) / ymax * (H - mt - mb)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="sans-serif" font-size="12">',
         f'<rect width="{W}" height="{H}" fill="white"/>',
         f'<text x="{W / 2 - 60}" y="18" font-size="14">C2 interruption D per switch (stick, R = 40 ms)</text>']
    for v in range(0, int(ymax) + 1, 50):
        o.append(f'<line x1="{ml}" x2="{W - mr}" y1="{Y(v)}" y2="{Y(v)}" stroke="#eee"/>'
                 f'<text x="{ml - 8}" y="{Y(v) + 4}" text-anchor="end">{v}</text>')
    for ts, col in ((0, "#c0392b"), (100, "#d68910"), (300, "#7d3c98")):
        o.append(f'<line x1="{ml}" x2="{W - mr}" y1="{Y(R_MS + ts)}" y2="{Y(R_MS + ts)}" stroke="{col}" '
                 f'stroke-dasharray="5,4"/><text x="{W - mr + 6}" y="{Y(R_MS + ts) + 4}" fill="{col}">R + T_s {ts} ms</text>')
    for t in xs:
        ws = [w for (th, _, _, _, w) in points if th == t]
        if t == 0:
            lo, hi = 0.0, BAND_MS
        elif ws:
            lo, hi = min(ws), max(ws) + BAND_MS
        else:
            continue
        o.append(f'<rect x="{X(t) - 40}" width="80" y="{Y(hi)}" height="{max(1, Y(lo) - Y(hi))}" fill="#2e86c1" '
                 f'fill-opacity="0.15"/>')
        o.append(f'<text x="{X(t)}" y="{H - mb + 18}" text-anchor="middle">T_HO {t} ms</text>')
    for (t, i, direc, v, _) in points:
        dx = -12 if direc.startswith("GCS") else 12
        o.append(f'<circle cx="{X(t) + dx + (i - 4.5) * 2}" cy="{Y(v)}" r="3" '
                 f'fill="{"#1f618d" if dx < 0 else "#117a65"}"><title>{direc} switch {i}: {v:.2f} ms</title></circle>')
    o.append(f'<text x="16" y="{(H - mb + mt) / 2}" transform="rotate(-90 16 {(H - mb + mt) / 2})" '
             f'text-anchor="middle">D (ms)</text>')
    ly = Y(R_MS + 200)  # between the T_s 100 and T_s 300 threshold labels
    o.append(f'<text x="{W - mr + 6}" y="{ly - 16}" fill="#1f618d">● GCS→drone</text>'
             f'<text x="{W - mr + 6}" y="{ly}" fill="#117a65">● drone→GCS</text>'
             f'<text x="{W - mr + 6}" y="{ly + 16}" fill="#2e86c1">▮ band (window+20 ms)</text>')
    o.append("</svg>")
    path.write_text("\n".join(o) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("artifact_dir")
    ap.add_argument("--results-root", default=str(ROOT / "results"))
    ap.add_argument("--gaps-root", default=str(ROOT / "results" / "analysis" / "c2gaps"))
    ap.add_argument("--elapsed-s", type=float, default=None)
    a = ap.parse_args(argv)
    adir, rroot, groot = Path(a.artifact_dir), Path(a.results_root), Path(a.gaps_root)
    runs = {}
    rt = adir / "runs.txt"
    if rt.exists():
        for line in rt.read_text().splitlines():
            if line.strip():
                c, r = line.split()[:2]
                runs[c] = r
    out, fails, points = [], [], []
    if "L" not in runs:
        fails.append("(L) no run listed")
    else:
        why, lines = eval_l(rroot / runs["L"])
        out += [f"(L) radio sets the delay: {'PASS' if not why else 'FAIL'}  [{runs['L']}]"] + lines
        fails += why
    for c, t in CLAIMS.items():
        if c not in runs:
            fails.append(f"({c}) no run listed")
            out.append(f"(I) T_HO {t} ms: FAIL  [no run]")
            continue
        r = eval_i(rroot / runs[c], groot, t)
        why, info, pts = r[0], r[1], r[2]
        counts = r[3] if len(r) > 3 else {}
        points += pts
        ds = [p[3] for p in pts]
        rng = f"D {min(ds):.2f}-{max(ds):.2f} ms" if ds else "no D"
        cnt = " ".join(f"T_s{ts}:{counts.get(ts, '?')}/{N_EVENTS}" for ts in T_S)
        out.append(f"(I) T_HO {t:3d} ms: {'PASS' if not why else 'FAIL'}  {rng}  violations {cnt}  [{runs[c]}]")
        out += [f"  paper band (info): {x}" for x in info[:4]] + (
            [f"  paper band (info): ... {len(info) - 4} more"] if len(info) > 4 else [])
        if not info:
            out.append(f"  paper band (info): every D within the paper's +{PAPER_BAND_MS:g} ms band")
        fails += [f"[{c}] {w}" for w in why]
    verdict = "PASS" if not fails else "FAIL"
    if fails:
        out += ["failures:"] + [f"  {f}" for f in fails]
    if a.elapsed_s is not None:
        m = a.elapsed_s / 60
        out.append(f"time: {m:.1f} min (limit {TIME_LIMIT_S / 60:.0f} min): "
                   f"{'OK' if a.elapsed_s <= TIME_LIMIT_S else 'OVER THE LIMIT (item-5 failure, not a testbed one)'}")
    out.append(f"ARTIFACT TEST: {verdict}")
    if points:
        svg(points, adir / "fig_artifact.svg")
        out.append(f"figure: {adir / 'fig_artifact.svg'}")
    text = "\n".join(out) + "\n"
    adir.mkdir(parents=True, exist_ok=True)
    (adir / "summary.txt").write_text(text)
    print(text, end="")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
