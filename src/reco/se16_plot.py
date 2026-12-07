"""Plot the three standalone rankers across the SR 16 evaluation cohorts."""

import argparse
import json
from pathlib import Path

from src.reco.eval import EVIDENCE, METRICS, np, plt


LABELS = {
    "popularity": "Популярність",
    "dense": "Контент",
    "graph": "Граф",
}
COHORTS = {
    "warm": "Теплі",
    "new_user": "Нові корист.",
    "new_document": "Нові док.",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, default=EVIDENCE / "metrics.json")
    parser.add_argument("--output", type=Path, default=Path("docs/se16/metrics.png"))
    args = parser.parse_args()
    results = json.loads(args.metrics.read_text(encoding="utf-8"))["cohorts"]

    fig, axes = plt.subplots(2, 3, figsize=(10, 5.5), layout="constrained")
    positions = np.arange(len(COHORTS))
    width = 0.24
    for index, (ranker, label) in enumerate(LABELS.items()):
        offset = (index - 1) * width
        for ax, metric in zip(axes.flat, METRICS):
            values = [results[cohort]["rankers"][ranker][metric]["value"] for cohort in COHORTS]
            ax.bar(positions + offset, values, width, label=label)
            ax.set_xticks(positions, list(COHORTS.values()), fontsize=8)
            ax.set_title(metric + (", біти" if metric == "novelty@5" else ""))
            if metric != "novelty@5":
                ax.set_ylim(0, 1.05)
        hits = results["new_document"]["target_hit@5"][ranker]
        axes.flat[-1].bar(offset, hits, width)
    axes.flat[-1].set(title="Hit@5 нових документів", xticks=[], ylim=(0, 1.05))
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncols=len(LABELS))
    fig.savefig(args.output, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
