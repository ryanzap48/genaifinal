"""Combine every run in results/ into tables, statistics and plots.

Usage:
    python analyze.py                      # every run in results/
    python analyze.py --model gemini-3.5-flash-lite   # only runs from one model
    python analyze.py --results results --out results/analysis

Reads from each run folder: settings.json, metrics.csv, resources.csv, actions.csv
Writes to the output folder:
    run_summary.csv          one row per run
    condition_summary.csv    mean and SD across seeds for each condition
    action_mix.csv           share of each action by condition and archetype
    final_wealth.csv         average final wealth by condition and archetype
    anova.txt                two-way ANOVA: cooperation ratio x memory
    gini_over_time.png, coop_share_over_time.png, final_outcomes.png
"""
import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")                      # save plots to files without opening windows
import matplotlib.pyplot as plt
import pandas as pd

# one fixed colour per cooperation ratio, in order (colour follows the condition, never its rank)
COLORS = ["#257de0", "#f47230", "#00b894", "#8e5cd9", "#d6457a", "#7a8a99"]
TEXT, TEXT_LIGHT, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT_LIGHT,
    "xtick.color": TEXT_LIGHT, "ytick.color": TEXT_LIGHT, "axes.grid": True,
    "grid.color": GRID, "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "axes.titlesize": 11,
})


# =====================================================================
# Loading
# =====================================================================
def load_runs(results_dir, model=None):
    """Return (metrics, resources, actions) DataFrames for every complete run."""
    metrics, resources, actions = [], [], []

    for folder in sorted(os.listdir(results_dir)):
        path = os.path.join(results_dir, folder)
        settings_path = os.path.join(path, "settings.json")
        if not os.path.exists(settings_path):
            continue                                     # not a run folder (e.g. analysis/)

        with open(settings_path) as f:
            settings = json.load(f)
        if model and settings["model"] != model:
            continue

        metrics_path = os.path.join(path, "metrics.csv")
        if not os.path.exists(metrics_path):
            print(f"skipping {folder}: no metrics.csv (stopped before finishing a round)")
            continue
        m = pd.read_csv(metrics_path)
        
        if len(m) < settings["n_rounds"]:
            print(f"skipping {folder}: only {len(m)} of {settings['n_rounds']} rounds finished")
            continue

        # older versions of the simulator named these columns differently
        m = m.rename(columns={"coop_action": "coop_actions", "comp_action": "comp_actions"})
        if "coop_share" not in m.columns:
            total = m["coop_actions"] + m["comp_actions"]
            m["coop_share"] = m["coop_actions"] / total.where(total > 0)

        r = pd.read_csv(os.path.join(path, "resources.csv"))
        a = pd.read_csv(os.path.join(path, "actions.csv"))

        # label every row with the run's conditions
        for df in (m, r, a):
            df["run"] = folder
            df["model"] = settings["model"]
            df["seed"] = settings["seed"]
            df["coop_ratio"] = settings["coop_ratio"]
            df["memory"] = "on" if settings["memory_on"] else "off"
        metrics.append(m)
        resources.append(r)
        actions.append(a)

    if not metrics:
        raise SystemExit(f"No complete runs found in {results_dir}")
    print(f"Loaded {len(metrics)} runs")
    return pd.concat(metrics), pd.concat(resources), pd.concat(actions)


# =====================================================================
# Tables
# =====================================================================
def summarize_runs(metrics):
    """One row per run: final Gini, overall cooperation share, totals."""
    rows = []
    for run, m in metrics.groupby("run"):
        m = m.sort_values("round")
        coop, comp = m["coop_actions"].sum(), m["comp_actions"].sum()
        row = {
            "run": run,
            "model": m["model"].iloc[0],
            "seed": m["seed"].iloc[0],
            "coop_ratio": m["coop_ratio"].iloc[0],
            "memory": m["memory"].iloc[0],
            "final_gini": m["gini"].iloc[-1],
            "mean_gini": m["gini"].mean(),
            "coop_actions": coop,
            "comp_actions": comp,
            "coop_share": coop / (coop + comp) if coop + comp else None,
        }
        # totals of any extra count columns the simulator saved
        for col in ["steals", "steals_succeeded", "trades_accepted", "gift_offers",
                    "invalid", "hungry"]:
            if col in m.columns:
                row[col] = m[col].sum()
        rows.append(row)
    return pd.DataFrame(rows)


def summarize_conditions(runs):
    """Mean and standard deviation across seeds for each condition."""
    summary = runs.groupby(["coop_ratio", "memory"]).agg(
        n_seeds=("seed", "count"),
        final_gini_mean=("final_gini", "mean"),
        final_gini_sd=("final_gini", "std"),
        coop_share_mean=("coop_share", "mean"),
        coop_share_sd=("coop_share", "std"),
    )
    for col in ["steals", "trades_accepted", "gift_offers", "invalid", "hungry"]:
        if col in runs.columns:
            summary[f"{col}_mean"] = runs.groupby(["coop_ratio", "memory"])[col].mean()
    return summary.reset_index().round(3)


def action_mix(actions):
    """Share of each action type, by condition and archetype."""
    counts = actions.groupby(["coop_ratio", "memory", "archetype", "action"]).size()
    shares = counts / counts.groupby(["coop_ratio", "memory", "archetype"]).transform("sum")
    return shares.unstack("action", fill_value=0).round(3).reset_index()


def final_wealth(resources):
    """Average wealth at the last round, by condition and archetype."""
    last = resources[resources["round"] == resources.groupby("run")["round"].transform("max")]
    return (last.groupby(["coop_ratio", "memory", "archetype"])["wealth"]
                .agg(["mean", "std", "count"]).round(2).reset_index())


def anova(runs):
    """Two-way ANOVA: does cooperation ratio, memory, or their combination change the outcome?"""
    try:
        import statsmodels.api as sm
        from statsmodels.formula.api import ols
    except ImportError:
        return "statsmodels is not installed: pip install statsmodels\n"

    if runs.groupby(["coop_ratio", "memory"])["seed"].count().min() < 2:
        return "Need at least 2 seeds in every condition to run an ANOVA.\n"

    text = []
    for outcome in ["final_gini", "coop_share"]:
        data = runs.dropna(subset=[outcome])
        model = ols(f"{outcome} ~ C(coop_ratio) * C(memory)", data=data).fit()
        table = sm.stats.anova_lm(model, typ=2)
        text.append(f"=== {outcome} ===\n{table.round(4)}\n")
    text.append("Rows: C(coop_ratio) = effect of personality mix, C(memory) = effect of memory,\n"
                "C(coop_ratio):C(memory) = whether memory matters more for some mixes.\n"
                "PR(>F) below 0.05 is the usual cut-off for a statistically significant effect.\n")
    return "\n".join(text)


# =====================================================================
# Plots
# =====================================================================
def plot_over_time(metrics, column, ylabel, title, path, note="", ylim=None):
    """Two panels (memory off / on), one line per cooperation ratio, mean ± 1 SD across seeds."""
    ratios = sorted(metrics["coop_ratio"].unique())
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)

    for ax, memory in zip(axes, ["off", "on"]):
        sub = metrics[metrics["memory"] == memory]
        for i, ratio in enumerate(ratios):
            by_round = sub[sub["coop_ratio"] == ratio].groupby("round")[column]
            if by_round.ngroups == 0:
                continue
            mean = by_round.mean()
            sd = by_round.std().fillna(0)
            color = COLORS[i % len(COLORS)]
            ax.fill_between(mean.index, mean - sd, mean + sd, color=color, alpha=0.12, linewidth=0)
            ax.plot(mean.index, mean.values, color=color, linewidth=2, label=f"coop ratio {ratio}")
        ax.set_title(f"Memory {memory}", loc="left")
        ax.set_xlabel("Round")
        if ylim:
            ax.set_ylim(*ylim)

    axes[0].set_ylabel(ylabel)
    axes[0].legend(loc="best")
    fig.suptitle(f"{title}  (line = mean across seeds, band = ±1 SD){note}",
                 x=0.01, ha="left", color=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_final_outcomes(runs, path, note=""):
    """Each dot is one seed; the large marker is the mean (hollow = memory off, filled = memory on)."""
    ratios = sorted(runs["coop_ratio"].unique())
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    panels = [("final_gini", "Final Gini coefficient"),
              ("coop_share", "Share of social actions that were cooperative")]

    for ax, (column, title) in zip(axes, panels):
        for i, ratio in enumerate(ratios):
            color = COLORS[i % len(COLORS)]
            for j, memory in enumerate(["off", "on"]):
                values = runs[(runs["coop_ratio"] == ratio) & (runs["memory"] == memory)][column].dropna()
                if values.empty:
                    continue
                x = i + (j - 0.5) * 0.3
                ax.scatter([x] * len(values), values, s=18, color=color, alpha=0.45, zorder=2)
                ax.scatter([x], [values.mean()], s=90, linewidths=2, edgecolors=color, zorder=3,
                           facecolors=color if memory == "on" else "white")
        ax.set_xticks(range(len(ratios)), [f"coop ratio {r}" for r in ratios])
        ax.set_title(title, loc="left")
        ax.grid(axis="x", visible=False)
    axes[1].set_ylim(0, 1)

    legend = [
        plt.Line2D([], [], marker="o", ls="", mfc="white", mec=TEXT_LIGHT, mew=2, ms=9, label="memory off (mean)"),
        plt.Line2D([], [], marker="o", ls="", mfc=TEXT_LIGHT, mec=TEXT_LIGHT, ms=9, label="memory on (mean)"),
        plt.Line2D([], [], marker="o", ls="", color=TEXT_LIGHT, alpha=0.45, ms=5, label="one seed"),
    ]
    axes[0].legend(handles=legend, loc="best")
    if note:
        fig.suptitle(f"Final outcomes by condition{note}", x=0.01, ha="left", color=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


# =====================================================================
# Main
# =====================================================================
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results", help="folder containing the run folders")
    parser.add_argument("--out", default=None, help="where to save the analysis")
    parser.add_argument("--model", default=None, help="only analyze runs from this model")
    args = parser.parse_args()

    out = args.out or os.path.join(args.results, "analysis")
    os.makedirs(out, exist_ok=True)

    metrics, resources, actions = load_runs(args.results, args.model)
    runs = summarize_runs(metrics)
    conditions = summarize_conditions(runs)

    runs.to_csv(os.path.join(out, "run_summary.csv"), index=False)
    conditions.to_csv(os.path.join(out, "condition_summary.csv"), index=False)
    action_mix(actions).to_csv(os.path.join(out, "action_mix.csv"), index=False)
    final_wealth(resources).to_csv(os.path.join(out, "final_wealth.csv"), index=False)
    with open(os.path.join(out, "anova.txt"), "w") as f:
        f.write(anova(runs))

    # label plots made from the fake model so they can never be mistaken for results
    note = "  [FAKE MODEL - NOT RESULTS]" if set(metrics["model"]) == {"fake"} else ""
    plot_over_time(metrics, "gini", "Gini coefficient of wealth", "Wealth inequality over time",
                   os.path.join(out, "gini_over_time.png"), note)
    plot_over_time(metrics, "coop_share", "Cooperative share", "Cooperative share of social actions",
                   os.path.join(out, "coop_share_over_time.png"), note, ylim=(0, 1))
    plot_final_outcomes(runs, os.path.join(out, "final_outcomes.png"), note)

    print("\nCondition summary:")
    print(conditions.to_string(index=False))
    print(f"\nSaved tables and plots to {out}/")


if __name__ == "__main__":
    main()