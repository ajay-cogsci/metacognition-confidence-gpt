"""Folder 3: correlation of correct rate vs confidence (Pearson, slope LM, scatter)."""

from __future__ import annotations

import pandas as pd
from plotnine import (ggplot, aes, geom_point, geom_smooth, geom_text,
                      scale_x_continuous, scale_y_continuous, labs, facet_wrap)

from .. import stats
from ..plotting import save_plot, theme_paper_min, fill_scale, color_scale, shape_scale
from ..tidy import present_keys

NAME = "3_correlation_corr_conf"


def _means(long, by):
    cr = long.groupby(["Agent", *by], observed=True)["Correctness"].mean()
    cf = long.groupby(["Agent", *by], observed=True)["Confidence"].mean()
    return pd.DataFrame({"Mean_CR": cr, "Mean_conf": cf}).reset_index()


def _level(cfg, long, present, by, level_name, tag):
    lab = {a.key: a.label for a in cfg.agents}
    m = _means(long, by)
    m = m[m["Agent"].isin(present)].copy()

    out = cfg.results_path(NAME, "derived")
    out.mkdir(parents=True, exist_ok=True)
    m.to_csv(out / f"{tag}_mean.csv", index=False)

    # Pearson per agent.
    pear_lines = [f"## {level_name}-level"]
    for k in present:
        d = m[m["Agent"] == k]
        r, p, n = stats.pearson(d["Mean_CR"], d["Mean_conf"])
        pear_lines.append(f"# {k}: r={r:.4f}, p={p:.3e}, n={n}")
    (out / f"pearson_{tag}.txt").write_text("\n".join(pear_lines) + "\n")

    # Slope LM: Mean_conf ~ Mean_CR * Agent (Agent ordered by config -> ref = first).
    m["Agent"] = pd.Categorical(m["Agent"], categories=present, ordered=True)
    model = stats.ols_interaction(m, "Mean_conf", "Mean_CR", "Agent")
    betas = {k: stats.slope_of(m[m["Agent"] == k], "Mean_conf", "Mean_CR")
             for k in present}
    with open(out / f"lm_{tag}.txt", "w") as fh:
        fh.write(f"## {level_name}-level: Mean_conf ~ Mean_CR * Agent\n")
        fh.write(str(model.summary()))
        fh.write("\n\n# Per-agent slopes (Mean_conf ~ Mean_CR):\n")
        for k, b in betas.items():
            fh.write(f"  {k}: beta = {b:.4f}\n")

    # Scatter with per-agent regression lines + beta labels.
    plot_df = m.copy()
    plot_df["AgentLabel"] = pd.Categorical(
        plot_df["Agent"].map(lab), categories=[lab[k] for k in present], ordered=True)
    labels = [lab[k] for k in present]
    y0, dy = 95, 100 / max(len(present), 1) * 0.9
    beta_df = pd.DataFrame({
        "AgentLabel": pd.Categorical(labels, categories=labels, ordered=True),
        "Mean_CR": 0.03,
        "Mean_conf": [y0 - dy * i for i in range(len(present))],
        "lab": [f"β={betas[k]:.1f}" for k in present],
    })
    p = (ggplot(plot_df, aes("Mean_CR", "Mean_conf"))
         + geom_point(aes(fill="AgentLabel", shape="AgentLabel"),
                      size=2.7, stroke=0.3, alpha=0.4)
         + geom_smooth(aes(color="AgentLabel"), method="lm", se=False, size=0.8)
         + geom_text(beta_df, aes(label="lab", color="AgentLabel"),
                     ha="left", va="top", size=9, show_legend=False)
         + fill_scale(cfg, labels, name="")
         + color_scale(cfg, labels, name="")
         + shape_scale(cfg, labels, name="")
         + scale_x_continuous(limits=(0, 1)) + scale_y_continuous(limits=(0, 100))
         + labs(title=f"{level_name}-level mean", x="Correct rate", y="Confidence [%]")
         + theme_paper_min())
    save_plot(p, cfg.results_path(NAME, "figures", f"scatter_{tag}.png"),
              width_mm=110, height_mm=100)
    return betas


def run(cfg, long):
    present = present_keys(cfg, long)
    _level(cfg, long, present, ["Cond", "Qnum"], "Stimulus", "s")
    _level(cfg, long, present, ["Cond", "AgentID"], "Agent", "a")
    print(f"[{NAME}] done")
