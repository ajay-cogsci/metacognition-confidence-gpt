"""Folder 2: correct rate & confidence by condition (means, boxplots, mixed ANOVA)."""

from __future__ import annotations

import pandas as pd
from plotnine import (ggplot, aes, geom_boxplot, geom_jitter, facet_wrap,
                      labs, coord_cartesian, position_jitter)

from .. import stats
from ..plotting import save_plot, theme_paper_min
from ..tidy import present_keys

NAME = "2_correct_rate_confidence"


def _metric(cfg, long, present, value_col, tag, ylab, ymax):
    lab = {a.key: a.label for a in cfg.agents}
    d = long.copy()
    d["Agent"] = pd.Categorical(d["Agent"], categories=present, ordered=True)

    # Agent-level and question-level means.
    al = (d.groupby(["Agent", "Cond", "AgentID"], observed=True)[value_col]
            .mean().reset_index(name="Mean"))
    ql = (d.groupby(["Agent", "Cond", "Qnum"], observed=True)[value_col]
            .mean().reset_index(name="Mean"))
    al_stat = (al.groupby(["Agent", "Cond"], observed=True)["Mean"]
                 .agg(mean_al="mean", sd_al="std").reset_index())
    ql_stat = (ql.groupby(["Agent", "Cond"], observed=True)["Mean"]
                 .agg(mean_ql="mean", sd_ql="std").reset_index())

    out = cfg.results_path(NAME, "derived")
    out.mkdir(parents=True, exist_ok=True)
    al.to_csv(out / f"{tag}_agent_long.csv", index=False)
    ql.to_csv(out / f"{tag}_question_long.csv", index=False)
    al_stat.to_csv(out / f"{tag}_agent_mean_sd.csv", index=False)
    ql_stat.to_csv(out / f"{tag}_question_mean_sd.csv", index=False)

    # Boxplot + jitter, one panel per agent.
    plot_df = al.copy()
    plot_df["AgentLabel"] = pd.Categorical(
        plot_df["Agent"].map(lab), categories=[lab[k] for k in present], ordered=True)
    p = (ggplot(plot_df, aes("Cond", "Mean"))
         + geom_boxplot(outlier_shape="")
         + geom_jitter(position=position_jitter(width=0.12), alpha=0.3, size=1)
         + facet_wrap("~AgentLabel", nrow=1)
         + labs(x="Condition", y=ylab, title="Agent mean")
         + coord_cartesian(ylim=(0, ymax))
         + theme_paper_min())
    save_plot(p, cfg.results_path(NAME, "figures", f"{tag}_agent_mean.png"),
              width_mm=60 * len(present), height_mm=75)

    # Mixed ANOVA on agent-level means (Cond within, Agent between).
    aov_df = al.copy()
    aov_df["subject"] = aov_df["Agent"].astype(str) + "_" + aov_df["AgentID"].astype(str)
    aov = stats.mixed_anova(aov_df, dv="Mean", within="Cond",
                            between="Agent", subject="subject")
    anova_dir = cfg.results_path(NAME, "anova")
    anova_dir.mkdir(parents=True, exist_ok=True)
    aov.to_csv(anova_dir / f"anova_{tag}.csv", index=False)

    # Post-hoc (Bonferroni) for the between (Agent) and within (Cond) effects.
    with open(anova_dir / f"pairs_{tag}.txt", "w") as fh:
        fh.write(stats.capture(aov))
        fh.write("\n\n# Agent (between) pairwise (Bonferroni)\n")
        fh.write(stats.capture(
            stats.pairwise_bonf(aov_df, "Mean", "Agent", "subject", between="Agent")))
        fh.write("\n\n# Cond (within) pairwise (Bonferroni)\n")
        fh.write(stats.capture(
            stats.pairwise_bonf(aov_df, "Mean", "Cond", "subject", within="Cond")))
    return al_stat, aov


def run(cfg, long):
    present = present_keys(cfg, long)
    _metric(cfg, long, present, "Correctness", "correct_rate", "Correct rate", 1.0)
    _metric(cfg, long, present, "Confidence", "confidence", "Confidence", 100.0)
    print(f"[{NAME}] done")
