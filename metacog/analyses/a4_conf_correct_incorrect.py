"""Folder 4: confidence for correct vs incorrect responses (bars + 3-way mixed ANOVA).

Also produces the combined long file conceptually used by folders 5-7 (here they
all read the same in-memory long DataFrame, so no intermediate file is needed).
"""

from __future__ import annotations

import pandas as pd
from plotnine import (ggplot, aes, geom_col, geom_errorbar, facet_wrap, labs,
                      coord_cartesian, position_dodge, scale_fill_manual)

from .. import stats
from ..plotting import save_plot, theme_paper_min
from ..tidy import present_keys

NAME = "4_conf_correct_vs_incorrect"
# Correct / Incorrect fill (shared across agents so the facet reads cleanly).
CORR_FILL = {"Correct": "#4c72b0", "Incorrect": "#c0c0c0"}


def run(cfg, long):
    present = present_keys(cfg, long)
    lab = {a.key: a.label for a in cfg.agents}

    # Agent-level cell means: mean confidence per (Agent, AgentID, Cond, Correctness).
    cell = (long.groupby(["Agent", "AgentID", "Cond", "Correctness"], observed=True)
                ["Confidence"].mean().reset_index(name="conf_mean"))

    # Summary for the bar chart.
    stat = (cell.groupby(["Agent", "Cond", "Correctness"], observed=True)["conf_mean"]
                .agg(mean="mean", sd="std",
                     se=lambda s: s.std() / (len(s) ** 0.5), n="count").reset_index())
    stat["Correctness"] = stat["Correctness"].map({1: "Correct", 0: "Incorrect"})
    stat["AgentLabel"] = pd.Categorical(stat["Agent"].map(lab),
                                        categories=[lab[k] for k in present], ordered=True)
    out = cfg.results_path(NAME, "derived")
    out.mkdir(parents=True, exist_ok=True)
    stat.to_csv(out / "mean_sd_se_agent_mean.csv", index=False)

    p = (ggplot(stat, aes("Cond", "mean", fill="Correctness"))
         + geom_col(position=position_dodge(width=0.8))
         + geom_errorbar(aes(ymin="mean-sd", ymax="mean+sd"),
                         width=0.2, position=position_dodge(width=0.8))
         + facet_wrap("~AgentLabel", nrow=1)
         + coord_cartesian(ylim=(0, 100))
         + scale_fill_manual(values=CORR_FILL, name=None)
         + labs(x="Condition", y="Confidence")
         + theme_paper_min())
    save_plot(p, cfg.results_path(NAME, "figures", "agent_mean.png"),
              width_mm=55 * len(present), height_mm=75)

    # 3-way mixed ANOVA: Agent (between), Correctness x Cond (within).
    # Listwise-drop subjects lacking any Correctness x Cond cell (matches afex).
    cell = cell.copy()
    cell["subject"] = cell["Agent"].astype(str) + "_" + cell["AgentID"].astype(str)
    complete = (cell.groupby("subject")["conf_mean"].count()
                .loc[lambda s: s == cell["Cond"].nunique() * 2].index)
    dropped = cell["subject"].nunique() - len(complete)
    cell_c = cell[cell["subject"].isin(complete)].copy()

    aov = stats.splitplot_anova(cell_c, dv="conf_mean", between="Agent",
                                within=["Correctness", "Cond"], subject="subject")
    anova_dir = cfg.results_path(NAME, "anova")
    anova_dir.mkdir(parents=True, exist_ok=True)
    aov.to_csv(anova_dir / "anova.csv", index=False)
    with open(anova_dir / "anova_pairs.txt", "w") as fh:
        fh.write(f"# 3-way split-plot ANOVA (dropped {dropped} subjects with "
                 f"incomplete cells)\n")
        fh.write(stats.capture(aov))
        fh.write("\n\n# Correct vs Incorrect within each Agent x Cond (Bonferroni)\n")
        ph = stats.pairwise_bonf(cell_c, "conf_mean", "Correctness", "subject",
                                 within="Correctness")
        fh.write(stats.capture(ph))
    print(f"[{NAME}] done (ANOVA dropped {dropped} incomplete subjects)")
