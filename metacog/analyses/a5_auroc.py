"""Folder 5: Type-2 AUROC (metacognitive sensitivity) per agent, + mixed ANOVA."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from plotnine import (ggplot, aes, geom_boxplot, geom_jitter, scale_y_continuous,
                      labs, position_jitterdodge)

from .. import stats
from ..plotting import save_plot, theme_paper_classic, fill_scale
from ..tidy import present_keys

NAME = "5_AUROC"
CONDS = ["2C", "4C", "OP"]


def _auc(sub):
    """Type-2 AUROC for one agent x condition x participant (score=confidence)."""
    y = sub["Correctness"].to_numpy()
    s = sub["Confidence"].to_numpy()
    if len(np.unique(y)) < 2 or np.var(s) == 0:
        return np.nan
    return roc_auc_score(y, s)


def run(cfg, long):
    present = present_keys(cfg, long)
    lab = {a.key: a.label for a in cfg.agents}

    rows = []
    for k in present:
        for c in CONDS:
            g = long[(long["Agent"] == k) & (long["Cond"] == c)]
            for aid, sub in g.groupby("AgentID", observed=True):
                rows.append(dict(Agent=k, Cond=c, AgentID=aid, AUC=_auc(sub)))
    auc = pd.DataFrame(rows)
    # "ALL" = pool of the three conditions' per-participant AUCs.
    auc_all = pd.concat([auc, auc.assign(Cond="ALL")], ignore_index=True)

    stat = (auc_all.groupby(["Agent", "Cond"], observed=True)["AUC"]
            .agg(n=lambda s: s.notna().sum(), AUC_mean="mean", AUC_sd="std")
            .reset_index())
    order = ["ALL"] + CONDS
    stat["Cond"] = pd.Categorical(stat["Cond"], categories=order, ordered=True)
    stat["AgentLabel"] = stat["Agent"].map(lab)
    stat = stat.sort_values(["Agent", "Cond"])
    out = cfg.results_path(NAME, "derived")
    out.mkdir(parents=True, exist_ok=True)
    stat.to_csv(out / "mean_sd.csv", index=False)

    # Plot.
    pdf = auc_all.dropna(subset=["AUC"]).copy()
    pdf["Cond"] = pd.Categorical(pdf["Cond"], categories=order, ordered=True)
    pdf["AgentLabel"] = pd.Categorical(pdf["Agent"].map(lab),
                                       categories=[lab[k] for k in present], ordered=True)
    p = (ggplot(pdf, aes("Cond", "AUC", fill="AgentLabel"))
         + geom_boxplot(outlier_shape="")
         + geom_jitter(position=position_jitterdodge(jitter_width=0.15, dodge_width=0.75),
                       alpha=0.25, size=1)
         + scale_y_continuous(limits=(0, 1))
         + fill_scale(cfg, [lab[k] for k in present], name="")
         + labs(x="Condition", y="AUROC2")
         + theme_paper_classic())
    save_plot(p, cfg.results_path(NAME, "figures", "auroc_box.png"),
              width_mm=40 + 22 * len(present), height_mm=85)

    # Mixed ANOVA on 2C/4C/OP.
    test = auc[auc["Cond"].isin(CONDS)].dropna(subset=["AUC"]).copy()
    test["subject"] = test["Agent"].astype(str) + "_" + test["AgentID"].astype(str)
    # keep only participants with all three conditions (balanced RM).
    keep = test.groupby("subject")["Cond"].nunique().loc[lambda s: s == 3].index
    dropped = test["subject"].nunique() - len(keep)
    test = test[test["subject"].isin(keep)]
    aov = stats.mixed_anova(test, dv="AUC", within="Cond", between="Agent",
                            subject="subject")
    anova_dir = cfg.results_path(NAME, "anova")
    anova_dir.mkdir(parents=True, exist_ok=True)
    aov.to_csv(anova_dir / "anova_auc.csv", index=False)
    with open(anova_dir / "anova_pairs.txt", "w") as fh:
        fh.write(f"# AUROC mixed ANOVA (dropped {dropped} subjects lacking a condition)\n")
        fh.write(stats.capture(aov))
        fh.write("\n\n# Agent pairwise (Bonferroni)\n")
        fh.write(stats.capture(stats.pairwise_bonf(test, "AUC", "Agent", "subject",
                                                   between="Agent")))
    print(f"[{NAME}] done (ANOVA dropped {dropped} subjects)")
