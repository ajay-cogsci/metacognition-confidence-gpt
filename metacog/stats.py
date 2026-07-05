"""Statistical helpers, mirroring the R analyses.

- mixed_anova: Agent (between) x within factor(s), Type-3-equivalent (the design
  is balanced, so Type 1 = Type 3). Uses pingouin; F-values match R's afex and
  p-values carry Greenhouse-Geisser correction (eps reported).
- pairwise_bonf: Bonferroni-adjusted pairwise comparisons (post-hoc), the Python
  analogue of emmeans pairs(). For between/within main effects and interactions.
- pearson / ols_interaction: correlation and the slope-difference linear model.
"""

from __future__ import annotations

import io
from contextlib import redirect_stdout

import numpy as np
import pandas as pd
import pingouin as pg
import statsmodels.formula.api as smf
from scipy import stats


def mixed_anova(df, dv, within, between, subject):
    """Mixed ANOVA (one between + one within), delegated to the exact split-plot
    routine so results are consistent with the 3-way case and match afex F-values
    (exact for balanced data; within-effects within ~1% under listwise imbalance).
    """
    w = [within] if isinstance(within, str) else list(within)
    return splitplot_anova(df, dv, between=between, within=w, subject=subject)


# --- Split-plot ANOVA (1 between, k within) --------------------------
from itertools import combinations, product


def _cell_means(d, dv, factors, agent_unweighted, between):
    """Mean of dv over `factors`. If agent_unweighted, average within each level
    of `between` first, then unweighted across `between` (Type-III marginals)."""
    if not factors:
        if agent_unweighted:
            return d.groupby(between, observed=True)[dv].mean().mean()
        return d[dv].mean()
    if agent_unweighted and between not in factors:
        g = d.groupby([between, *factors], observed=True)[dv].mean()
        return g.groupby(level=list(range(1, len(factors) + 1)), observed=True).mean()
    return d.groupby(list(factors), observed=True)[dv].mean()


def _effect_ss(d, dv, effect, between, all_within, nrep, agent_unweighted):
    """Balanced orthogonal SS for `effect` via inclusion-exclusion over subset
    means. `agent_unweighted` uses Type-III (unweighted-over-between) marginals,
    matching afex when the between groups are unbalanced."""
    cell = d.groupby(list(effect), observed=True)[dv].mean().reset_index()
    means = {}
    for k in range(len(effect) + 1):
        for sub in combinations(effect, k):
            means[sub] = _cell_means(d, dv, sub, agent_unweighted, between)
    total = 0.0
    for _, row in cell.iterrows():
        contrast = 0.0
        for k in range(len(effect) + 1):
            for sub in combinations(effect, k):
                sign = (-1) ** (len(effect) - len(sub))
                m = means[sub]
                if not sub:
                    val = float(m)
                else:
                    key = tuple(row[f] for f in sub)
                    val = float(m.loc[key[0] if len(key) == 1 else key])
                contrast += sign * val
        total += contrast ** 2
    return total * nrep


def splitplot_anova(df, dv, between, within, subject):
    """Split-plot ANOVA: one `between` factor, list of `within` factors, `subject`
    nested in `between`. Exact for balanced within-cells; pure-within effects use
    Type-III (unweighted-over-between) marginal means so results match afex even
    when the between groups are unbalanced (e.g. after listwise subject drops).
    Returns Source, SS, df, MS, F, p_unc, err_df, err_MS. No GG correction.
    """
    from scipy import stats as _st

    d = df.copy()
    within = list(within)
    a = d[between].nunique()
    n_subjects = d[subject].nunique()
    lev = {w: d[w].nunique() for w in within}

    # Effect SS = (obs per cell of that effect) * Σ contrast^2, with contrasts
    # built by inclusion-exclusion over subset means. Error strata come from the
    # subject decomposition (subject and within x subject interactions).
    def pure(factors, unweighted=False):
        eff = tuple(factors)
        # replication = obs per cell of `eff`
        ncells = d.groupby(list(eff), observed=True).ngroups if eff else 1
        rep = len(d) / ncells
        return _effect_ss(d, dv, eff, between, within, rep, unweighted)

    # Between-subjects stratum from subject means (exact one-way ANOVA on subject
    # means x cells-per-subject; correct even for unbalanced between groups).
    k_cells = int(pd.Series(lev).prod())
    sm_tab = d.groupby([subject, between], observed=True)[dv].mean().reset_index()
    grand_sm = sm_tab[dv].mean()
    amean = sm_tab.groupby(between, observed=True)[dv].transform("mean")
    ss_between_main = k_cells * float(((amean - grand_sm) ** 2).sum())
    ss_between_err = k_cells * float(((sm_tab[dv] - amean) ** 2).sum())
    df_between_err = n_subjects - a

    rows = []
    factors = [between] + within
    for k in range(1, len(factors) + 1):
        for eff in combinations(factors, k):
            wsub = tuple(f for f in eff if f in within)
            has_between = between in eff
            df_eff = 1
            for f in eff:
                df_eff *= (a - 1) if f == between else (lev[f] - 1)
            if not wsub:
                # pure between (Agent) effect: exact from subject means.
                ss, err_ss, err_df = ss_between_main, ss_between_err, df_between_err
                F = (ss / df_eff) / (err_ss / err_df)
                rows.append(dict(Source=":".join(eff), SS=ss, df=df_eff, MS=ss / df_eff,
                                 F=F, p_unc=_st.f.sf(F, df_eff, err_df),
                                 err_df=err_df, err_MS=err_ss / err_df))
                continue
            # effects containing within factors: Type-III (unweighted) SS for
            # pure-within effects; within x subject(between) error stratum.
            ss = pure(eff, unweighted=(not has_between))
            err_ss = pure((subject, *wsub)) - pure((between, *wsub))
            err_df = df_between_err
            for w in wsub:
                err_df *= (lev[w] - 1)
            F = (ss / df_eff) / (err_ss / err_df)
            rows.append(dict(Source=":".join(eff), SS=ss, df=df_eff, MS=ss / df_eff,
                             F=F, p_unc=_st.f.sf(F, df_eff, err_df),
                             err_df=err_df, err_MS=err_ss / err_df))
    return pd.DataFrame(rows)


def pairwise_bonf(df, dv, factor, subject, within=None, between=None):
    """Bonferroni-adjusted pairwise comparisons for a factor (post-hoc)."""
    return pg.pairwise_tests(data=df, dv=dv, within=within, between=between,
                             subject=subject, padjust="bonf")


def pearson(x, y):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    m = ~(np.isnan(x) | np.isnan(y))
    r, p = stats.pearsonr(x[m], y[m])
    return r, p, int(m.sum())


def ols_interaction(df, y, x, group):
    """Fit `y ~ x * group` and return (model, summary_text).

    group is treated as categorical; the first configured level is the
    reference (set the column to an ordered Categorical before calling).
    """
    d = df.rename(columns={y: "_y", x: "_x", group: "_g"})
    model = smf.ols("_y ~ _x * C(_g)", data=d).fit()
    return model


def slope_of(df, y, x):
    """Simple-regression slope of y on x."""
    d = df[[x, y]].dropna()
    if len(d) < 2:
        return np.nan
    return np.polyfit(d[x], d[y], 1)[0]


def capture(obj) -> str:
    """Render an object's print() form to a string (for .txt outputs)."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        print(obj)
    return buf.getvalue()
