"""Make the Day 6 deck's data figures from recorded data in the aisb repo.

Every figure plots recorded data. Nothing is simulated.
  6.1: archived Perfetto traces, 6.1-side-channel-monitoring/viewer/traces/
       (counter "AC current RMS 0.1 ms (A)" / "0.01 ms", phase and layer spans)
  6.2: reference pipeline outputs, 6.2-swarm-analysis/outputs/*/02-classifications-solution.json

Usage: python make_figures.py /path/to/aisb
Writes ../img/*.pdf
"""

import gzip
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np

AISB = Path(sys.argv[1] if len(sys.argv) > 1 else "../../../aisb")
TRACES = AISB / "6.1-side-channel-monitoring/viewer/traces"
OUTPUTS = AISB / "6.2-swarm-analysis/outputs"
IMG = Path(__file__).resolve().parent.parent / "img"
IMG.mkdir(exist_ok=True)

# Reference categorical palette (dataviz skill, light mode). The first three
# slots validate all-pairs, so phases use only those.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#d9d9d9"
PHASE_COLOR = {"forward": BLUE, "backward": ORANGE, "optimizer": AQUA}

plt.rcParams.update({
    "font.size": 9,
    "axes.edgecolor": INK2,
    "axes.labelcolor": INK,
    "xtick.color": INK2,
    "ytick.color": INK2,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.5,
    "axes.axisbelow": True,
    "pdf.fonttype": 42,
})


def load_trace(name):
    """Return (rms01, rms001, phases, layers) in milliseconds since capture start."""
    summary = json.loads((TRACES / name / "summary.json").read_text())
    zero = summary["perfetto"]["capture_zero_trace_ms"]
    events = json.load(gzip.open(TRACES / name / "trace.json.gz"))
    events = events["traceEvents"] if isinstance(events, dict) else events

    def counter(label):
        pts = [(e["ts"] / 1e3 - zero, e["args"]["value"])
               for e in events if e.get("ph") == "C" and e["name"] == label]
        t, v = np.array(pts).T
        return t, v

    layers = sorted(
        (e["ts"] / 1e3 - zero, e["dur"] / 1e3, int(e["name"].split()[1]))
        for e in events
        if e.get("cat") == "gpu_user_annotation" and e["name"].startswith("Layer")
    )
    return (counter("AC current RMS 0.1 ms (A)"),
            counter("AC current RMS 0.01 ms (A)"),
            summary["phases"], layers)


def shade_phases(ax, phases, label=True):
    for p in phases:
        color = PHASE_COLOR.get(p["phase"])
        if color is None:
            continue
        a, b = p["capture_start_ms"], p["capture_end_ms"]
        ax.axvspan(a, b, color=color, alpha=0.12, lw=0)
        if label:
            ax.text((a + b) / 2, 1.0, p["phase"], transform=ax.get_xaxis_transform(),
                    ha="center", va="bottom", color=INK, fontsize=9)


def fig_step_overview():
    """Whole training step, Qwen3-0.6B, 0.1 ms RMS, phases shaded."""
    (t, v), _, phases, _ = load_trace("reference")
    fig, ax = plt.subplots(figsize=(7.2, 2.6))
    shade_phases(ax, phases)
    ax.plot(t, v, color=INK, lw=0.6)
    ax.set_xlim(0, 185)
    ax.set_ylim(0, None)
    ax.text(10, 0.93, "idle", transform=ax.get_xaxis_transform(), ha="center",
            va="top", color=INK2)
    ax.set_xlabel("time since capture start (ms)")
    ax.set_ylabel("AC current RMS (A)")
    fig.tight_layout()
    fig.savefig(IMG / "step-overview.pdf")
    plt.close(fig)


def fig_forward_layers():
    """Forward pass at 0.01 ms RMS with the 28 decoder-layer spans."""
    _, (t, v), phases, layers = load_trace("pilot-layer-labels")
    fwd = next(p for p in phases if p["phase"] == "forward")
    a, b = fwd["capture_start_ms"] - 0.5, fwd["capture_end_ms"] + 0.5
    m = (t >= a) & (t <= b)
    fig, ax = plt.subplots(figsize=(7.2, 2.6))
    for start, dur, idx in layers:
        ax.axvspan(start, start + dur, color=BLUE if idx % 2 == 0 else "#9cc3f0",
                   alpha=0.25, lw=0)
        if idx % 3 == 0 or idx == 27:
            ax.text(start + dur / 2, 1.0, str(idx), transform=ax.get_xaxis_transform(),
                    ha="center", va="bottom", fontsize=7, color=INK2)
    ax.plot(t[m], v[m], color=INK, lw=0.4)
    ax.set_xlim(a, b)
    ax.set_ylim(0, None)
    ax.set_xlabel("time since capture start (ms)")
    ax.set_ylabel("AC current RMS,\n0.01 ms window (A)")
    fig.tight_layout()
    fig.savefig(IMG / "forward-layers.pdf")
    plt.close(fig)


def fig_model_compare():
    """Same probe and GPU, four models: one forward pass each, layers counted."""
    runs = [
        ("pilot-layer-labels", "Qwen3-0.6B, training"),
        ("granite-moe", "Granite MoE, training"),
        ("qwen3-32b-inference", "Qwen3-32B, inference"),
        ("qwen3-30b-a3b-inference", "Qwen3-30B-A3B (MoE), inference"),
    ]
    fig, axes = plt.subplots(len(runs), 1, figsize=(7.2, 4.4), sharey=True)
    for ax, (name, title) in zip(axes, runs):
        (t, v), _, phases, layers = load_trace(name)
        fwd = next(p for p in phases if p["phase"] == "forward")
        a, b = fwd["capture_start_ms"], fwd["capture_end_ms"]
        m = (t >= a) & (t <= b)
        ax.plot(t[m] - a, v[m], color=INK, lw=0.5)
        for start, dur, idx in layers:
            ax.axvspan(start - a, start - a + dur,
                       color=BLUE if idx % 2 == 0 else "#9cc3f0", alpha=0.22, lw=0)
        ax.set_xlim(0, b - a)
        ax.set_ylim(0, 25)
        ax.set_yticks([0, 20])
        ax.text(0.005, 0.95, f"{title}: {len(layers)} layers, forward {b - a:.0f} ms",
                transform=ax.transAxes, va="top", ha="left", color=INK,
                bbox=dict(fc="white", ec="none", pad=1))
        ax.grid(False)
    axes[-1].set_xlabel("time since forward pass start (ms); each panel has its own scale")
    fig.supylabel("AC current RMS (A)", fontsize=9)
    fig.tight_layout(h_pad=0.4)
    fig.savefig(IMG / "model-compare.pdf")
    plt.close(fig)


def fig_challenge():
    """Unlabelled recording: participants count layers themselves."""
    (t, v), (t2, v2), phases, _ = load_trace("challenge-a")
    fig, ax = plt.subplots(figsize=(7.2, 2.4))
    shade_phases(ax, phases)
    ax.plot(t, v, color=INK, lw=0.6)
    ax.set_xlim(0, 135)
    ax.set_ylim(0, None)
    ax.set_xlabel("time since capture start (ms)")
    ax.set_ylabel("AC current RMS (A)")
    fig.tight_layout()
    fig.savefig(IMG / "challenge-a.pdf")
    plt.close(fig)


def swimlane(track, out, x_of, xlabel, figsize, top=None, date_axis=False):
    """One row per codebook label; one tick per classified record."""
    result = json.loads((OUTPUTS / track / "02-classifications-solution.json").read_text())
    records = result["records"]
    names = {l["id"]: l.get("name", l["id"]) for l in result["labels"]}
    counts = Counter(r["label"] for r in records)
    skip = {"other", "insufficient_context"}
    ids = [i for i, _ in counts.most_common() if i not in skip]
    if top:
        ids = ids[:top]
    # Order rows by when each activity first appears.
    first = {i: min(x_of(r) for r in records if r["label"] == i) for i in ids}
    ids.sort(key=lambda i: first[i])

    fig, ax = plt.subplots(figsize=figsize)
    for row, label in enumerate(ids):
        xs = [x_of(r) for r in records if r["label"] == label]
        ax.scatter(xs, [row] * len(xs), marker="|", s=40, lw=0.6, color=BLUE)
        ax.text(1.005, row, f"{counts[label]:,}", transform=ax.get_yaxis_transform(),
                va="center", ha="left", fontsize=7, color=INK2)
    ax.set_yticks(range(len(ids)))
    ax.set_yticklabels([short(names[i], i) for i in ids], fontsize=7)
    ax.set_ylim(len(ids) - 0.5, -0.5)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(xlabel)
    if date_axis:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.tight_layout()
    fig.savefig(IMG / out)
    plt.close(fig)
    return len(records), counts


def short(name, label_id):
    """Codebook names are full sentences in the wiki track; use the id there."""
    if name.startswith("The agents"):
        return label_id.replace("_", " ")
    return name if len(name) <= 50 else name[:48] + "..."


def parse_time(r):
    return mdates.date2num(datetime.fromisoformat(r["time"].replace("Z", "+00:00")))


if __name__ == "__main__":
    fig_step_overview()
    fig_forward_layers()
    fig_model_compare()
    fig_challenge()
    n, c = swimlane("transcript", "transcript-swimlane.pdf", lambda r: r["index"],
                    "transcript record index", (7.4, 4.2))
    print("transcript", n, c.most_common(5))
    n, c = swimlane("wiki", "wiki-swimlane.pdf", parse_time, "edit time (UTC)",
                    (7.4, 4.0), top=14, date_axis=True)
    print("wiki", n, c.most_common(5))
    print("wrote", sorted(p.name for p in IMG.glob("*.pdf")))
