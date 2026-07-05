"""Analyses ported 1:1 from the R scripts (folders 2-7)."""

import importlib

_MODULES = [
    "a2_correct_confidence",
    "a3_correlation",
    "a4_conf_correct_incorrect",
    "a5_auroc",
    "a6_meta_i",
    "a7_folded_x",
]


def all_modules():
    """Import and return the analysis modules that exist, in order."""
    mods = []
    for name in _MODULES:
        try:
            mods.append(importlib.import_module(f"{__name__}.{name}"))
        except ModuleNotFoundError:
            pass
    return mods
