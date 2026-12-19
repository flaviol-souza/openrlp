"""common.py — shared style and data access for the paper figures (tools/figures/).

Figures are generated from the raw data and the analysis outputs, never typed by hand: re-run
`python3 tools/figures/make_all.py` after any change to the experiment. Outputs: PDF (paper) and PNG (preview).
"""
import csv
import json
import os
import re
from importlib import util
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RESULTS = Path(os.environ.get("C2_RESULTS", ROOT / "results"))   # C2_RESULTS: another data root (tools/reproduce.sh)
C2GAPS = Path(os.environ.get("C2_C2GAPS", RESULTS / "analysis" / "c2gaps"))   # tools/reproduce.sh regenerates it
DEFAULT_OUT = RESULTS / "figures"
PREFIX = "m4a_gap_c1"
R_MS = {"stick": 40.0, "waypoints": 1000.0}
TS_GRID = (0, 100, 300, 1000)

# simple, clean, print-friendly; colour-blind-safe palette (Okabe-Ito)
C = {"blue": "#0072B2", "orange": "#E69F00", "green": "#009E73", "red": "#D55E00", "grey": "#7F7F7F",
     "purple": "#CC79A7", "sky": "#56B4E9"}


def style():
    plt.rcParams.update({
        "font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9, "legend.fontsize": 8,
        "xtick.labelsize": 8, "ytick.labelsize": 8, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": "#E5E5E5", "grid.linewidth": 0.6, "axes.axisbelow": True,
        "legend.frameon": False, "figure.dpi": 150, "savefig.bbox": "tight", "pdf.fonttype": 42,
        "lines.linewidth": 1.2,
    })


def save(fig, out_dir, name):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(out_dir / f"{name}.{ext}")
    plt.close(fig)
    print(f"wrote {out_dir / name}.pdf and .png")


def kv(path, key):
    p = Path(path)
    m = re.search(rf"^{key}=(.*)$", p.read_text(), re.M) if p.exists() else None
    return m.group(1).strip() if m else ""


def valid_runs(prefix=PREFIX):
    """Step-C runs of the prefix with instrument_valid=1 (validity.txt), as Path objects."""
    runs = []
    for d in sorted(RESULTS.glob(f"{prefix}_*_t*_*")):
        v = d / "validity.txt"
        if d.is_dir() and "_down_" not in d.name and v.exists() and "instrument_valid=1" in v.read_text():
            runs.append(d)
    return runs


def gaps(run):
    return json.loads((C2GAPS / run.name / "gaps.json").read_text())


def read_csv(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def load_tool(name, file):
    spec = util.spec_from_file_location(name, ROOT / "tools" / file)
    mod = util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
