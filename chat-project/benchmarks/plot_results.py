"""
plot_results.py: turn benchmarks/results/*.csv into PNG charts for the design document (Member 4).

    python benchmarks/plot_results.py            # reads results/, writes results/*.png
"""
import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
COLORS = {"ws": "#2a6fdb", "sse": "#e07b39"}
LABELS = {"ws": "WebSocket", "sse": "REST + SSE"}


def read(name):
    path = os.path.join(RESULTS, name)
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def style(ax, title, ylabel, xlabel=None):
    ax.set_title(title, fontsize=11, loc="left")
    ax.set_ylabel(ylabel)
    if xlabel:
        ax.set_xlabel(xlabel)
    ax.grid(axis="y", alpha=.3)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def plot_latency(rows):
    if not rows:
        return None
    metrics = [("delivery", "Delivery (sender → recipient)"), ("ack_rtt", "ACK round trip")]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    for ax, (metric, title) in zip(axes, metrics):
        stats = ["median_ms", "p95_ms", "p99_ms"]
        protos = [r["proto"] for r in rows if r["metric"] == metric]
        width = 0.38
        for k, proto in enumerate(protos):
            r = next(x for x in rows if x["metric"] == metric and x["proto"] == proto)
            xs = [i + (k - 0.5) * width for i in range(len(stats))]
            ys = [float(r[s]) for s in stats]
            bars = ax.bar(xs, ys, width, color=COLORS[proto], label=LABELS[proto])
            ax.bar_label(bars, fmt="%.1f", fontsize=8, padding=2)
        ax.set_xticks(range(len(stats)), ["median", "p95", "p99"])
        style(ax, title, "ms")
    axes[0].legend(frameon=False)
    fig.tight_layout()
    return save(fig, "latency.png")


def plot_scalability(rows):
    if not rows:
        return None
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    for proto in ("ws", "sse"):
        pr = sorted((r for r in rows if r["proto"] == proto), key=lambda r: int(r["clients"]))
        if not pr:
            continue
        x = [int(r["clients"]) for r in pr]
        axes[0].plot(x, [float(r["throughput_msg_s"]) for r in pr], "o-", color=COLORS[proto], label=LABELS[proto])
        axes[1].plot(x, [float(r["p95_ms"]) for r in pr], "o-", color=COLORS[proto], label=LABELS[proto])
    style(axes[0], "Throughput", "delivered msg/s", "concurrent clients")
    style(axes[1], "Delivery latency p95", "ms", "concurrent clients")
    axes[0].legend(frameon=False)
    fig.tight_layout()
    return save(fig, "scalability.png")


def save(fig, name):
    path = os.path.join(RESULTS, name)
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def main():
    made = [p for p in (plot_latency(read("latency.csv")), plot_scalability(read("scalability.csv"))) if p]
    if not made:
        sys.exit("no CSVs in benchmarks/results/: run the benchmarks first")
    for p in made:
        print("wrote", p)


if __name__ == "__main__":
    main()
