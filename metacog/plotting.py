"""Shared plotnine styling so Python figures match the original ggplot visuals."""

from __future__ import annotations

from pathlib import Path

from plotnine import (
    scale_fill_manual, scale_color_manual, scale_shape_manual,
    theme_minimal, theme_classic, theme, element_text, element_rect, element_blank,
)


def mm(x):
    """Millimetres -> inches (ggsave uses mm; plotnine uses inches)."""
    return x / 25.4


def save_plot(p, path, width_mm=180, height_mm=None, dpi=300):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    h = height_mm if height_mm is not None else width_mm * 0.55
    p.save(str(path), width=mm(width_mm), height=mm(h), dpi=dpi, verbose=False)
    return path


def _subset(mapping, labels):
    return {k: v for k, v in mapping.items() if k in set(labels)}


def fill_scale(cfg, labels, **kw):
    return scale_fill_manual(values=_subset(cfg.color_map(), labels), **kw)


def color_scale(cfg, labels, **kw):
    return scale_color_manual(values=_subset(cfg.color_map(), labels), **kw)


def shape_scale(cfg, labels, **kw):
    return scale_shape_manual(values=_subset(cfg.shape_map(), labels), **kw)


def theme_paper_min():
    return theme_minimal() + theme(
        plot_title=element_text(ha="center", color="grey", size=14),
        axis_title=element_text(size=14),
        axis_text=element_text(size=12),
        legend_text=element_text(size=12),
        legend_title=element_blank(),
    )


def theme_paper_classic():
    return theme_classic() + theme(
        legend_title=element_blank(),
        legend_background=element_rect(fill="white", color="none"),
    )
