"""Analyze all 36 runs: 6 environments x 6 conditions (cooperation ratio x memory).

Usage (from the project folder):
    python src/analytics.py
    python src/analytics.py --results results --out results_analysis

Folder names tell the environment:
    coop0_memOff_seed0                 -> Simulation 1 (Baseline)
    coop0_memOff_seed0_simulation#3    -> Simulation 3 (Information), etc.

Outputs (in --out):
    run_summary.csv              one row per run (36 rows)
    environment_summary.csv      mean and SD per environment, across its 6 conditions
    gini_table.csv, coop_share_table.csv   environment x condition grids (ready for the paper)
    archetype_behavior.csv       steal / give / trade rates of cooperative vs competitive agents
    mixed_wealth.csv             final wealth of each archetype in the mixed (0.5) condition
    comparisons.txt              paired comparisons between environments
    regression.txt               effect of each factor across all 36 runs
    fig_environments.png, fig_gini_over_time.png, fig_coop_over_time.png,
    fig_steals_by_archetype.png, fig_targeting.png, fig_personality_memory.png
"""
import argparse
import ast
import json
import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

# ---------------------------------------------------------------------
# The six environments, in the order used in the paper
# ---------------------------------------------------------------------
ENVIRONMENTS = {
    # sim: (name, steal_max, steal_success, steal_fine, upkeep, hunger_penalty, visible)
    1: ("Baseline",                       3, 0.5, 4, 1, 2, False),
    3: ("Information",                    3, 0.5, 4, 1, 2, True),
    2: ("Profitable theft",               5, 0.8, 3, 1, 2, False),
    4: ("Profitable theft + information", 5, 0.8, 3, 1, 2, True),
    5: ("Scarcity",                       3, 0.5, 4, 2, 4, False),
    6: ("Scarcity + information",         3, 0.5, 4, 2, 4, True),
}
ENV_ORDER = [ENVIRONMENTS[s][0] for s in ENVIRONMENTS]           # table order
SHORT = {"Baseline": "Baseline", "Information": "Info",
         "Profitable theft": "Theft", "Profitable theft + information": "Theft+Info",
         "Scarcity": "Scarcity", "Scarcity + information": "Scarcity+Info"}
PAIRS = [("Baseline", "Information"),                             # hidden vs visible, same rules
         ("Profitable theft", "Profitable theft + information"),
         ("Scarcity", "Scarcity + information")]
COMPARISONS = [                                                   # (label, environment A, environment B)
    ("Information (baseline rules)", "Baseline", "Information"),
    ("Information (profitable theft)", "Profitable theft", "Profitable theft + information"),
    ("Information (scarcity)", "Scarcity", "Scarcity + information"),
    ("Profitable theft (hidden)", "Baseline", "Profitable theft"),
    ("Profitable theft (visible)", "Information", "Profitable theft + information"),
    ("Scarcity (hidden)", "Baseline", "Scarcity"),
    ("Scarcity (visible)", "Information", "Scarcity + information"),
]

# fixed colours (each colour always means the same thing)
RATIO_COLORS = {0.0: "#257de0", 0.5: "#f47230", 1.0: "#00b894"}
VIS_COLORS = {"hidden": "#257de0", "visible": "#f47230"}
ARCH_COLORS = {"cooperative": "#00b894", "competitive": "#8e5cd9"}
TEXT, TEXT_LIGHT, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": TEXT_LIGHT,
    "xtick.color": TEXT_LIGHT, "ytick.color": TEXT_LIGHT, "axes.grid": True,
    "grid.color": GRID, "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "axes.titlesize": 10, "axes.titlelocation": "left",
})


# =====================================================================
# Loading
# =====================================================================
def sim_number(folder):
    """'coop0_memOff_seed0_simulation#3' -> 3; no suffix -> 1."""
    match = re.search(r"_simulation#(\d+)$", folder)
    return int(match.group(1)) if match else 1


def read_settings(path):
    """Read settings.json, which may contain comments (plain JSON doesn't allow them).

    Returns (settings, config):
      settings  the {...} JSON object (n_agents, coop_ratio, memory_on, seed, ...)
      config    any NAME = value lines found inside /* ... */ comments,
                e.g. {"STEAL_MAX": 3, "SHOW_OTHERS_INVENTORY": True}
    """
    with open(path, encoding="utf-8") as f:
        text = f.read()

    # 1. pull the config lines out of /* ... */ block comments, then delete the blocks
    config = {}
    for block in re.findall(r"/\*(.*?)\*/", text, flags=re.S):
        for line in block.splitlines():
            match = re.match(r"\s*([A-Z_]+)\s*=\s*(.+)$", line)
            if match:
                value = match.group(2).split("#")[0].strip()      # drop "# explanation"
                try:
                    config[match.group(1)] = ast.literal_eval(value)
                except (ValueError, SyntaxError):
                    pass
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)

    # 2. remove // and # line comments (but not inside "quoted text")
    clean_lines = []
    for line in text.splitlines(keepends=True):
        in_string = False
        for i, ch in enumerate(line):
            if ch == '"' and (i == 0 or line[i - 1] != "\\"):
                in_string = not in_string
            elif not in_string and (ch == "#" or line.startswith("//", i)):
                line = line[:i] + "\n"
                break
        clean_lines.append(line)
    text = "".join(clean_lines)

    # 3. read every {...} object that's left and merge them (later values win)
    decoder = json.JSONDecoder()
    settings = {}
    pos = text.find("{")
    while pos != -1:
        try:
            obj, end = decoder.raw_decode(text, pos)
        except json.JSONDecodeError:
            pos = text.find("{", pos + 1)
            continue
        if isinstance(obj, dict):
            settings.update(obj)
        pos = text.find("{", end)
    if not settings:
        raise ValueError("no {...} settings object found")
    return settings, config


def check_config(folder, sim, config):
    """Warn if the config written in settings.json doesn't match the folder's environment."""
    _, steal_max, steal_success, fine, upkeep, penalty, visible = ENVIRONMENTS[sim]
    expected = {"STEAL_MAX": steal_max, "STEAL_SUCCESS": steal_success, "STEAL_FINE": fine,
                "UPKEEP_FOOD": upkeep, "HUNGER_PENALTY": penalty, "SHOW_OTHERS_INVENTORY": visible}
    wrong = [f"{k}={config[k]} (expected {v})" for k, v in expected.items()
             if k in config and config[k] != v]
    if wrong:
        print(f"WARNING {folder}: folder says simulation #{sim}, but its settings comment has "
              + ", ".join(wrong))


def load(results_dir):
    metrics, resources, actions, offers = [], [], [], []
    for folder in sorted(os.listdir(results_dir)):
        path = os.path.join(results_dir, folder)
        settings_path = os.path.join(path, "settings.json")
        metrics_path = os.path.join(path, "metrics.csv")
        if not os.path.exists(settings_path):
            continue
        if not os.path.exists(metrics_path):
            print(f"skipping {folder}: no metrics.csv")
            continue
        sim = sim_number(folder)
        if sim not in ENVIRONMENTS:
            print(f"skipping {folder}: unknown simulation #{sim}")
            continue
        try:
            settings, config = read_settings(settings_path)
        except (ValueError, json.JSONDecodeError) as e:
            print(f"skipping {folder}: can't read settings.json ({e})")
            continue
        check_config(folder, sim, config)

        m = pd.read_csv(metrics_path)
        if len(m) < settings["n_rounds"]:
            print(f"skipping {folder}: only {len(m)} of {settings['n_rounds']} rounds finished")
            continue
        m = m.rename(columns={"coop_action": "coop_actions", "comp_action": "comp_actions"})
        if "coop_share" not in m.columns:          # older metrics files only saved the counts
            total = m["coop_actions"] + m["comp_actions"]
            m["coop_share"] = m["coop_actions"] / total.where(total > 0)

        name, steal_max, steal_success, fine, upkeep, penalty, visible = ENVIRONMENTS[sim]
        labels = {
            "run": folder, "sim": sim, "environment": name,
            "theft": "profitable" if steal_success > 0.5 else "normal",
            "scarcity": "scarce" if upkeep > 1 else "normal",
            "visible": "visible" if visible else "hidden",
            "coop_ratio": float(settings["coop_ratio"]),
            "memory": "on" if settings["memory_on"] else "off",
            "seed": settings["seed"], "n_agents": settings["n_agents"],
            "model": settings.get("model", ""),
        }
        tables = [m, pd.read_csv(os.path.join(path, "resources.csv")),
                  pd.read_csv(os.path.join(path, "actions.csv"))]
        offers_path = os.path.join(path, "offers.csv")
        tables.append(pd.read_csv(offers_path) if os.path.exists(offers_path) else pd.DataFrame())
        for df in tables:
            for key, value in labels.items():
                df[key] = value
        metrics.append(tables[0])
        resources.append(tables[1])
        actions.append(tables[2])
        offers.append(tables[3])

    if not metrics:
        raise SystemExit(f"No complete runs found in {results_dir}")
    print(f"Loaded {len(metrics)} runs")
    return pd.concat(metrics), pd.concat(resources), pd.concat(actions), pd.concat(offers)


# =====================================================================
# Per-run measures
# =====================================================================
def target_percentiles(actions, resources, kind):
    """For every steal (or gift), where did the target rank in wealth at the start of that
    round among the other agents?  0 = poorest, 1 = richest."""
    rows = []
    acts = actions[(actions["action"] == kind) & actions["valid"].astype(str).eq("True")]
    wealth = resources.set_index(["run", "round", "agent"])["wealth"]
    for _, a in acts.iterrows():
        try:
            start = resources[(resources["run"] == a["run"]) & (resources["round"] == a["round"] - 1)]
        except KeyError:
            continue
        others = start[start["agent"] != a["agent"]]
        if a["target"] not in set(others["agent"]) or len(others) < 2:
            continue
        target_w = wealth[(a["run"], a["round"] - 1, a["target"])]
        below = (others["wealth"] < target_w).sum() + 0.5 * ((others["wealth"] == target_w).sum() - 1)
        rows.append({"run": a["run"], "pct": below / (len(others) - 1)})
    return pd.DataFrame(rows, columns=["run", "pct"]).groupby("run")["pct"].mean()


def summarize_runs(metrics, resources, actions, offers):
    rows = []
    for run, m in metrics.groupby("run"):
        m = m.sort_values("round")
        a = actions[actions["run"] == run]
        o = offers[offers["run"] == run] if len(offers) else pd.DataFrame()
        n_agents, n_rounds = m["n_agents"].iloc[0], m["round"].max()
        agent_rounds = n_agents * n_rounds

        # counts from actions.csv / offers.csv so every run is measured the same way
        steals = (a["action"] == "steal").sum()
        steal_ok = a["outcome"].astype(str).str.startswith("stole").sum()
        gifts = (a["action"] == "give").sum()
        status = o["status"].value_counts() if len(o) else pd.Series(dtype=int)
        trades_acc = (len(o[(o["kind"] == "trade") & o["status"].isin(["accepted", "accept"])])
                      if len(o) else 0)
        trades_rej = len(o[(o["kind"] == "trade") & (o["status"] == "rejected")]) if len(o) else 0
        coop = m["coop_actions"].sum()
        comp = m["comp_actions"].sum()
        last = resources[(resources["run"] == run) & (resources["round"] == n_rounds)]

        first = m.iloc[0]
        rows.append({
            "run": run, "sim": first["sim"], "environment": first["environment"],
            "theft": first["theft"], "scarcity": first["scarcity"], "visible": first["visible"],
            "coop_ratio": first["coop_ratio"], "memory": first["memory"], "seed": first["seed"],
            "final_gini": m["gini"].iloc[-1],
            "mean_gini": m["gini"].mean(),
            "coop_share": coop / (coop + comp) if coop + comp else None,
            "steals_per_100": 100 * steals / agent_rounds,
            "steal_success": steal_ok / steals if steals else None,
            "gifts_per_100": 100 * gifts / agent_rounds,
            "trades_accepted": trades_acc,
            "trades_rejected": trades_rej,
            "work_share": (a["action"] == "work").mean(),
            "invalid_share": (~a["valid"].astype(str).eq("True")).mean(),
            "hungry_per_100": (100 * m["hungry"].sum() / agent_rounds
                               if "hungry" in m and m["hungry"].notna().any() else None),
            "final_mean_wealth": last["wealth"].mean(),
            "offers_failed": status.get("failed", 0),
        })
    runs = pd.DataFrame(rows)
    runs["steal_target_pct"] = runs["run"].map(target_percentiles(actions, resources, "steal"))
    runs["gift_target_pct"] = runs["run"].map(target_percentiles(actions, resources, "give"))
    runs["environment"] = pd.Categorical(runs["environment"], ENV_ORDER, ordered=True)
    return runs.sort_values(["environment", "coop_ratio", "memory"]).reset_index(drop=True)


MEASURES = ["final_gini", "coop_share", "steals_per_100", "steal_success", "gifts_per_100",
            "trades_accepted", "trades_rejected", "hungry_per_100", "final_mean_wealth",
            "steal_target_pct", "gift_target_pct", "invalid_share"]


def environment_summary(runs):
    cols = [c for c in MEASURES if runs[c].notna().any()]
    g = runs.groupby("environment", observed=True)[cols]
    out = g.mean().round(3).add_suffix("_mean").join(g.std().round(3).add_suffix("_sd"))
    ordered = [c for col in cols for c in (f"{col}_mean", f"{col}_sd")]
    return out[ordered].reset_index()


def condition_grid(runs, column):
    """Environment x condition table, e.g. final Gini for every run."""
    runs = runs.copy()
    runs["condition"] = ("coop " + runs["coop_ratio"].astype(str) + ", mem " + runs["memory"])
    grid = runs.pivot_table(index="environment", columns="condition", values=column, observed=True)
    grid["mean"] = grid.mean(axis=1)
    return grid.round(3)


def archetype_behavior(actions):
    a = actions.copy()
    a["environment"] = pd.Categorical(a["environment"], ENV_ORDER, ordered=True)
    rates = (a.groupby(["environment", "archetype"], observed=True)["action"]
               .value_counts(normalize=True).unstack(fill_value=0) * 100)
    keep = [c for c in ["work", "trade", "give", "steal", "idle"] if c in rates.columns]
    return rates[keep].round(1).reset_index()


def mixed_wealth(resources):
    r = resources[resources["coop_ratio"] == 0.5]
    last = r[r["round"] == r.groupby("run")["round"].transform("max")]
    out = last.groupby(["environment", "memory", "archetype"])["wealth"].mean().unstack("archetype")
    out = out.reset_index()
    out["environment"] = pd.Categorical(out["environment"], ENV_ORDER, ordered=True)
    return out.sort_values(["environment", "memory"]).round(2)


# =====================================================================
# Statistics
# =====================================================================
def paired_comparisons(runs):
    """Each environment was run with the same 6 conditions and seeds, so compare them in pairs."""
    from scipy import stats
    lines = ["Paired comparisons between environments.",
             "Each pair matches the same 6 conditions (same cooperation ratio, memory and seed),",
             "so n = 6 pairs. With so few pairs, treat p-values as rough evidence, not proof.\n"]
    for measure in ["final_gini", "coop_share", "steals_per_100", "gifts_per_100",
                    "hungry_per_100", "steal_target_pct", "gift_target_pct"]:
        if runs[measure].isna().all():
            continue
        lines.append(f"=== {measure} ===")
        for label, env_a, env_b in COMPARISONS:
            a = runs[runs["environment"] == env_a].set_index(["coop_ratio", "memory"])[measure]
            b = runs[runs["environment"] == env_b].set_index(["coop_ratio", "memory"])[measure]
            both = pd.concat([a, b], axis=1, keys=["a", "b"]).dropna()
            if len(both) < 3:
                lines.append(f"  {label:34s} not enough data")
                continue
            diff = both["b"] - both["a"]
            t_p = stats.ttest_rel(both["b"], both["a"]).pvalue if diff.std() > 0 else float("nan")
            lines.append(f"  {label:34s} {env_a} {both['a'].mean():.3f} -> {env_b} {both['b'].mean():.3f}"
                         f"  (change {diff.mean():+.3f}, higher in {int((diff > 0).sum())}/{len(diff)} pairs,"
                         f" paired t p={t_p:.3f})")
        lines.append("")
    return "\n".join(lines)


def regression(runs):
    """All 36 runs together: how much does each factor move each outcome?"""
    import statsmodels.api as sm
    from statsmodels.formula.api import ols
    lines = ["Effect of each factor across all runs (ordinary least squares, main effects).",
             "Coefficients are changes relative to: normal theft, normal food, hidden inventories,",
             "cooperation ratio 0, memory off.",
             "CAUTION: each cooperation-ratio/memory condition used its own seed (its own starting",
             "village), so personality and memory effects are mixed with village differences.",
             "Environment effects are cleaner: every environment used the same 6 villages.\n"]
    data = runs.copy()
    data["coop_ratio"] = data["coop_ratio"].astype(str)
    for measure in ["final_gini", "coop_share", "steals_per_100"]:
        d = data.dropna(subset=[measure])
        model = ols(f"{measure} ~ C(theft) + C(scarcity) + C(visible) + C(coop_ratio) + C(memory)",
                    data=d).fit()
        table = pd.DataFrame({"coef": model.params, "p": model.pvalues}).round(4)
        lines.append(f"=== {measure} (n={len(d)}, R^2={model.rsquared:.2f}) ===\n{table}\n")
        lines.append(f"ANOVA:\n{sm.stats.anova_lm(model, typ=2).round(4)}\n")
    return "\n".join(lines)


# =====================================================================
# Figures
# =====================================================================
def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_environments(runs, path, note):
    """Final Gini and cooperative share for every run, by environment."""
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
    for ax, (col, title) in zip(axes, [("final_gini", "Final Gini coefficient"),
                                       ("coop_share", "Cooperative share of social actions")]):
        for i, env in enumerate(ENV_ORDER):
            sub = runs[runs["environment"] == env]
            for _, r in sub.iterrows():
                offset = {0.0: -0.18, 0.5: 0.0, 1.0: 0.18}[r["coop_ratio"]]
                ax.scatter(i + offset, r[col], s=32, zorder=3, linewidths=1.6,
                           edgecolors=RATIO_COLORS[r["coop_ratio"]],
                           facecolors=RATIO_COLORS[r["coop_ratio"]] if r["memory"] == "on" else "white")
            ax.hlines(sub[col].mean(), i - 0.32, i + 0.32, color=TEXT, linewidth=2, zorder=4)
        ax.set_xticks(range(len(ENV_ORDER)), [SHORT[e] for e in ENV_ORDER], rotation=20, ha="right")
        ax.set_title(title)
        ax.grid(axis="x", visible=False)
    axes[1].set_ylim(0, 1)
    handles = [plt.Line2D([], [], marker="o", ls="", mfc=c, mec=c, ms=6, label=f"coop ratio {r}")
               for r, c in RATIO_COLORS.items()]
    handles += [plt.Line2D([], [], marker="o", ls="", mfc="white", mec=TEXT_LIGHT, ms=6, label="memory off"),
                plt.Line2D([], [], marker="o", ls="", mfc=TEXT_LIGHT, mec=TEXT_LIGHT, ms=6, label="memory on"),
                plt.Line2D([], [], color=TEXT, lw=2, label="environment mean")]
    fig.legend(handles=handles, loc="upper center", ncol=6, bbox_to_anchor=(0.5, 1.06))
    if note:
        fig.suptitle(note, y=1.12, color=TEXT)
    save(fig, path)


def fig_over_time(metrics, column, ylabel, path, note, ylim=None):
    """One panel per pair of environments; hidden vs visible inventories."""
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.4), sharey=True)
    data = metrics.copy()
    for ax, (hidden_env, visible_env) in zip(axes, PAIRS):
        for env, key in [(hidden_env, "hidden"), (visible_env, "visible")]:
            by_round = data[data["environment"] == env].groupby("round")[column]
            mean, sd = by_round.mean(), by_round.std().fillna(0)
            ax.fill_between(mean.index, mean - sd, mean + sd, color=VIS_COLORS[key], alpha=0.12, lw=0)
            ax.plot(mean.index, mean.values, color=VIS_COLORS[key], lw=2,
                    label=f"inventories {key}")
        ax.set_title(hidden_env if hidden_env != "Baseline" else "Baseline rules")
        ax.set_xlabel("Round")
        if ylim:
            ax.set_ylim(*ylim)
    axes[0].set_ylabel(ylabel)
    axes[0].legend(loc="best")
    fig.suptitle(f"{ylabel} over time (line = mean of the 6 conditions, band = ±1 SD){note}",
                 x=0.01, ha="left", color=TEXT)
    save(fig, path)


def fig_steals_by_archetype(actions, path, note):
    """Do cooperative agents steal when theft pays or food is scarce?"""
    a = actions.copy()
    rates = (a.assign(steal=a["action"] == "steal")
               .groupby(["environment", "archetype"])["steal"].mean() * 100).unstack()
    rates = rates.reindex(ENV_ORDER)
    fig, ax = plt.subplots(figsize=(8, 3.4))
    x = range(len(ENV_ORDER))
    for offset, arch in [(-0.17, "cooperative"), (0.17, "competitive")]:
        if arch in rates:
            ax.bar([i + offset for i in x], rates[arch], width=0.32, color=ARCH_COLORS[arch],
                   label=f"{arch} agents")
    ax.set_xticks(list(x), [SHORT[e] for e in ENV_ORDER], rotation=20, ha="right")
    ax.set_ylabel("Steal attempts per 100 turns")
    ax.set_title(f"Stealing by archetype and environment{note}")
    ax.grid(axis="x", visible=False)
    ax.legend()
    save(fig, path)


def fig_targeting(runs, path, note):
    """Who gets targeted? 0 = poorest other villager, 1 = richest."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4), sharey=True)
    for ax, (col, title) in zip(axes, [("steal_target_pct", "Victims of theft"),
                                       ("gift_target_pct", "Recipients of gifts")]):
        for i, env in enumerate(ENV_ORDER):
            vals = runs[runs["environment"] == env][col].dropna()
            key = "visible" if "information" in env.lower() else "hidden"
            ax.scatter([i] * len(vals), vals, s=22, color=VIS_COLORS[key], alpha=0.5, zorder=2)
            if len(vals):
                ax.hlines(vals.mean(), i - 0.3, i + 0.3, color=VIS_COLORS[key], lw=2.5, zorder=3)
        ax.axhline(0.5, color=TEXT_LIGHT, lw=1, ls="--")
        ax.set_xticks(range(len(ENV_ORDER)), [SHORT[e] for e in ENV_ORDER], rotation=20, ha="right")
        ax.set_title(title)
        ax.set_ylim(0, 1)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Wealth rank of target\n(0 = poorest, 1 = richest)")
    handles = [plt.Line2D([], [], marker="o", ls="", color=c, label=f"inventories {k}")
               for k, c in VIS_COLORS.items()]
    handles.append(plt.Line2D([], [], color=TEXT_LIGHT, ls="--", label="random target"))
    fig.legend(handles=handles, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.05))
    if note:
        fig.suptitle(note.strip(), y=1.12, color=TEXT)
    save(fig, path)


def fig_personality_memory(runs, path, note):
    """Personality and memory, averaged over the 6 environments."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    for ax, (col, title) in zip(axes, [("final_gini", "Final Gini coefficient"),
                                       ("coop_share", "Cooperative share")]):
        for i, ratio in enumerate(sorted(RATIO_COLORS)):
            for j, mem in enumerate(["off", "on"]):
                vals = runs[(runs["coop_ratio"] == ratio) & (runs["memory"] == mem)][col].dropna()
                x = i + (j - 0.5) * 0.3
                c = RATIO_COLORS[ratio]
                ax.scatter([x] * len(vals), vals, s=16, color=c, alpha=0.45, zorder=2)
                if len(vals):
                    ax.scatter([x], [vals.mean()], s=80, linewidths=2, edgecolors=c, zorder=3,
                               facecolors=c if mem == "on" else "white")
        ax.set_xticks(range(3), [f"coop ratio {r}" for r in sorted(RATIO_COLORS)])
        ax.set_title(title)
        ax.grid(axis="x", visible=False)
    axes[1].set_ylim(0, 1)
    handles = [plt.Line2D([], [], marker="o", ls="", mfc="white", mec=TEXT_LIGHT, mew=2, ms=8, label="memory off (mean)"),
               plt.Line2D([], [], marker="o", ls="", mfc=TEXT_LIGHT, mec=TEXT_LIGHT, ms=8, label="memory on (mean)"),
               plt.Line2D([], [], marker="o", ls="", color=TEXT_LIGHT, alpha=0.45, ms=5, label="one environment")]
    fig.legend(handles=handles, loc="upper right", ncol=3, bbox_to_anchor=(1.0, 1.04))
    fig.suptitle(f"Personality and memory across all environments{note}", x=0.01, y=1.1,
                 ha="left", color=TEXT)
    save(fig, path)


# =====================================================================
# Main
# =====================================================================
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results")
    parser.add_argument("--out", default="results_analysis")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    out = lambda name: os.path.join(args.out, name)

    metrics, resources, actions, offers = load(args.results)
    runs = summarize_runs(metrics, resources, actions, offers)

    runs.round(4).to_csv(out("run_summary.csv"), index=False)
    environment_summary(runs).to_csv(out("environment_summary.csv"), index=False)
    condition_grid(runs, "final_gini").to_csv(out("gini_table.csv"))
    condition_grid(runs, "coop_share").to_csv(out("coop_share_table.csv"))
    archetype_behavior(actions).to_csv(out("archetype_behavior.csv"), index=False)
    mixed_wealth(resources).to_csv(out("mixed_wealth.csv"), index=False)
    with open(out("comparisons.txt"), "w") as f:
        f.write(paired_comparisons(runs))
    try:
        with open(out("regression.txt"), "w") as f:
            f.write(regression(runs))
    except ImportError:
        print("statsmodels not installed: skipping regression.txt")

    note = ""
    if "model" in metrics and set(metrics["model"]) == {"fake"}:
        note = "  [FAKE MODEL - NOT RESULTS]"
    fig_environments(runs, out("fig_environments.png"), note)
    fig_over_time(metrics, "gini", "Gini coefficient", out("fig_gini_over_time.png"), note)
    fig_over_time(metrics, "coop_share", "Cooperative share", out("fig_coop_over_time.png"), note, ylim=(0, 1))
    fig_steals_by_archetype(actions, out("fig_steals_by_archetype.png"), note)
    fig_targeting(runs, out("fig_targeting.png"), note)
    fig_personality_memory(runs, out("fig_personality_memory.png"), note)

    print("\nEnvironment means (across the 6 conditions):")
    print(runs.groupby("environment", observed=True)[["final_gini", "coop_share", "steals_per_100",
                                                      "gifts_per_100"]].mean().round(3).to_string())
    print(f"\nSaved tables and figures to {args.out}/")


if __name__ == "__main__":
    main()