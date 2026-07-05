"""Folder 7: folded-X — confidence vs binned discriminability, correct vs incorrect."""

from __future__ import annotations

import numpy as np
import pandas as pd
from plotnine import (ggplot, aes, geom_line, geom_point, facet_wrap,
                      scale_color_manual, scale_linetype_manual, coord_cartesian, labs)

from ..plotting import save_plot, theme_paper_min
from ..tidy import present_keys

NAME = "7_folded-x"
CHANCE = {"2C": 0.5, "4C": 0.25, "OP": 0.0}
CORR_COL = {"Correct": "#4c72b0", "Incorrect": "#b0b0b0"}
CORR_LT = {"Correct": "solid", "Incorrect": "dashdot"}


def _ntile(values, n=4):
    """dplyr::ntile: split ranks into n groups, larger groups first."""
    order = np.argsort(np.argsort(values, kind="stable"), kind="stable")  # 0-based ranks
    length = len(values)
    larger = length % n
    small = length // n
    sizes = [small + 1] * larger + [small] * (n - larger)
    bounds = np.cumsum(sizes)
    bins = np.ones(length, dtype=int)
    for i, r in enumerate(order):
        bins[i] = int(np.searchsorted(bounds, r, side="right") + 1)
    return bins


def run(cfg, long):
    present = present_keys(cfg, long)
    lab = {a.key: a.label for a in cfg.agents}

    # Question-level correct rate, chance-adjusted, then binned per agent.
    q = (long.groupby(["Agent", "Cond", "Qnum"], observed=True)["Correctness"]
             .mean().reset_index(name="cr"))
    q["cr_adj"] = q.apply(lambda r: (r["cr"] - CHANCE[r["Cond"]]) /
                          (1 - CHANCE[r["Cond"]]), axis=1)
    parts = []
    for k, g in q.groupby("Agent", observed=True):
        u = np.sort(g["cr_adj"].unique())
        bin_u = _ntile(u, 4)
        mp = dict(zip(u, bin_u))
        gg = g.copy()
        gg["bin4"] = gg["cr_adj"].map(mp)
        parts.append(gg)
    qb = pd.concat(parts, ignore_index=True)

    disc = long.merge(qb[["Agent", "Cond", "Qnum", "bin4"]],
                      on=["Agent", "Cond", "Qnum"], how="left")

    summ = (disc.groupby(["Agent", "Correctness", "bin4"], observed=True)["Confidence"]
                .agg(conf_mean="mean", conf_median="median", conf_sd="std").reset_index())
    summ["Correctness"] = summ["Correctness"].map({1: "Correct", 0: "Incorrect"})
    out = cfg.results_path(NAME, "derived")
    out.mkdir(parents=True, exist_ok=True)
    summ.to_csv(out / "folded_x_summary.csv", index=False)

    summ["AgentLabel"] = pd.Categorical(summ["Agent"].map(lab),
                                        categories=[lab[k] for k in present], ordered=True)
    p = (ggplot(summ, aes("bin4", "conf_mean", color="Correctness",
                          linetype="Correctness", group="Correctness"))
         + geom_line(size=1) + geom_point(size=3)
         + facet_wrap("~AgentLabel", nrow=1)
         + coord_cartesian(ylim=(0, 100))
         + scale_color_manual(values=CORR_COL, name="")
         + scale_linetype_manual(values=CORR_LT, name="")
         + labs(x="Discriminability", y="Confidence [%]")
         + theme_paper_min())
    save_plot(p, cfg.results_path(NAME, "figures", "folded_x.png"),
              width_mm=55 * len(present), height_mm=75)
    print(f"[{NAME}] done")
