"""Folder 6: information-theoretic metacognition (meta-I / meta-Ir2).

Ports the R entropy computation exactly: for each agent x participant x condition
set, sweep the confidence cutoff 0..100 and keep the maximum meta-I (and the
corresponding meta-Ir2). Then boxplots + mixed ANOVA over 2C/4C/OP.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from plotnine import (ggplot, aes, geom_boxplot, geom_jitter, geom_histogram,
                      facet_wrap, scale_y_continuous, coord_cartesian, labs,
                      position_jitterdodge)

from .. import stats
from ..plotting import save_plot, theme_paper_min, theme_paper_classic, fill_scale
from ..tidy import present_keys

NAME = "6_meta_I"
COND_SETS = {"2C": ["2C"], "4C": ["4C"], "OP": ["OP"], "All": ["2C", "4C", "OP"]}


def _ef(num, den):
    """-p log2 p for p = num/den (0 if num == 0)."""
    if num == 0:
        return 0.0
    p = num / den
    return -p * np.log2(p)


def _efc(n1, n2):
    """Conditional entropy factor over two counts."""
    tot = n1 + n2
    c1 = -(n1 / tot) * np.log2(n1 / tot) if n1 > 0 else 0.0
    c2 = -(n2 / tot) * np.log2(n2 / tot) if n2 > 0 else 0.0
    return c1 + c2


def _meta_i_at(conf, judge, cutoff):
    high = conf > cutoff
    c_all = len(conf)
    c_h = int(high.sum()); c_l = c_all - c_h
    c_c = int((judge == 1).sum()); c_ic = c_all - c_c
    c_h_c = int(((judge == 1) & high).sum()); c_h_ic = c_h - c_h_c
    c_l_c = int(((judge == 1) & ~high).sum()); c_l_ic = c_l - c_l_c
    ent_r = _ef(c_c, c_all) + _ef(c_ic, c_all)
    ent_h = _efc(c_h_c, c_h_ic)
    ent_l = _efc(c_l_c, c_l_ic)
    meta_i = ent_r - (c_h / c_all) * ent_h - (c_l / c_all) * ent_l
    meta_ir2 = meta_i / ent_r if ent_r > 0 else np.nan
    return meta_i, meta_ir2


def _sweep(conf, judge):
    vals = [_meta_i_at(conf, judge, c) for c in range(0, 101)]
    mi = np.array([v[0] for v in vals])
    mir2 = np.array([v[1] for v in vals])
    max_mi = float(np.nanmax(mi)) if np.isfinite(mi).any() else np.nan
    max_mir2 = float(np.nanmax(mir2)) if np.isfinite(mir2).any() else np.nan
    return max_mi, max_mir2


def build_table(cfg, long, present):
    rows = []
    for k in present:
        ak = long[long["Agent"] == k]
        for aid, sub in ak.groupby("AgentID", observed=True):
            for cond, members in COND_SETS.items():
                d = sub[sub["Cond"].isin(members)]
                conf = d["Confidence"].to_numpy()
                judge = d["Correctness"].to_numpy()
                mi, mir2 = _sweep(conf, judge)
                rows.append(dict(Agent=k, AgentID=aid, Cond=cond,
                                 meta_I=mi, meta_Ir2=mir2))
    return pd.DataFrame(rows)


def run(cfg, long):
    present = present_keys(cfg, long)
    lab = {a.key: a.label for a in cfg.agents}
    tbl = build_table(cfg, long, present)
    out = cfg.results_path(NAME, "derived")
    out.mkdir(parents=True, exist_ok=True)
    tbl.to_csv(out / "max_meta_I_table.csv", index=False)

    order = ["All", "2C", "4C", "OP"]
    pdf = tbl.copy()
    pdf["Cond"] = pd.Categorical(pdf["Cond"], categories=order, ordered=True)
    pdf["AgentLabel"] = pd.Categorical(pdf["Agent"].map(lab),
                                       categories=[lab[k] for k in present], ordered=True)

    # Histogram per agent.
    ph = (ggplot(pdf, aes("meta_I", fill="Cond"))
          + geom_histogram(breaks=list(np.arange(0, 0.85, 0.05)), alpha=0.4,
                           position="identity")
          + facet_wrap("~AgentLabel", nrow=1)
          + coord_cartesian(ylim=(0, 50))
          + labs(x="meta-I", y="Count", fill="Condition"))
    save_plot(ph, cfg.results_path(NAME, "figures", "meta_I_histogram.png"),
              width_mm=55 * len(present), height_mm=75)

    # Boxplots meta_I and meta_Ir2.
    for metric, ylab in (("meta_I", "meta-I"), ("meta_Ir2", "meta-Ir2")):
        pb = (ggplot(pdf.dropna(subset=[metric]), aes("Cond", metric, fill="AgentLabel"))
              + geom_boxplot(outlier_shape="")
              + geom_jitter(position=position_jitterdodge(jitter_width=0.15,
                                                          dodge_width=0.75),
                            alpha=0.4, size=1)
              + scale_y_continuous(limits=(0, 1))
              + fill_scale(cfg, [lab[k] for k in present], name="")
              + labs(title=ylab, x="Condition", y=ylab)
              + theme_paper_classic())
        save_plot(pb, cfg.results_path(NAME, "figures", f"box_{metric}.png"),
                  width_mm=40 + 22 * len(present), height_mm=85)

    # Mixed ANOVA over 2C/4C/OP for each metric.
    anova_dir = cfg.results_path(NAME, "anova")
    anova_dir.mkdir(parents=True, exist_ok=True)
    for metric in ("meta_I", "meta_Ir2"):
        t = tbl[tbl["Cond"].isin(["2C", "4C", "OP"])].dropna(subset=[metric]).copy()
        t["subject"] = t["Agent"].astype(str) + "_" + t["AgentID"].astype(str)
        keep = t.groupby("subject")["Cond"].nunique().loc[lambda s: s == 3].index
        t = t[t["subject"].isin(keep)]
        aov = stats.mixed_anova(t, dv=metric, within="Cond", between="Agent",
                                subject="subject")
        aov.to_csv(anova_dir / f"anova_{metric}.csv", index=False)
        with open(anova_dir / f"anova_pairs_{metric}.txt", "w") as fh:
            fh.write(stats.capture(aov))
    print(f"[{NAME}] done")
