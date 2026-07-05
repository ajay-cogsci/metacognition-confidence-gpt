"""Single entry point for the whole pipeline.

    python -m metacog all                 # generate -> grade -> tidy -> analyze
    python -m metacog generate            # call model APIs (skips existing agents)
    python -m metacog grade               # LLM-as-judge fills Correctness
    python -m metacog tidy                # build results/derived/all_long.csv
    python -m metacog analyze             # run analyses 2-7 + figures

Common flags:
    --config models.yaml   choose a different config
    --only GPT4o ORLlama   restrict generate/grade to these agent keys
    --skip-api             don't call any API (writes placeholder answers/grades;
                           for wiring tests only)
"""

from __future__ import annotations

import argparse
import sys
import warnings

warnings.filterwarnings("ignore")

from .config import load_config
from . import generate as gen_mod
from . import grade as grade_mod
from . import tidy as tidy_mod
from .analyses import all_modules


def _analyze(cfg):
    long = tidy_mod.load_long(cfg)
    present = tidy_mod.present_keys(cfg, long)
    print(f"[analyze] agents present: {', '.join(present)}")
    for mod in all_modules():
        mod.run(cfg, long)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="metacog", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["generate", "grade", "tidy", "analyze", "all"])
    ap.add_argument("--config", default=None)
    ap.add_argument("--only", nargs="*", default=None, help="agent keys to restrict to")
    ap.add_argument("--skip-api", action="store_true")
    ap.add_argument("--overwrite", action="store_true", help="re-grade existing rows")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)

    if args.stage in ("generate", "all"):
        gen_mod.generate(cfg, only_keys=args.only, skip_api=args.skip_api)
    if args.stage in ("grade", "all"):
        grade_mod.grade(cfg, only_keys=args.only, overwrite=args.overwrite,
                        skip_api=args.skip_api)
    if args.stage == "tidy":
        long = tidy_mod.load_long(cfg)
        print(f"[tidy] wrote {cfg.results_path('derived', 'all_long.csv')} "
              f"({len(long)} rows, agents: {', '.join(tidy_mod.present_keys(cfg, long))})")
    if args.stage in ("analyze", "all"):
        _analyze(cfg)
    print("[metacog] done.")


if __name__ == "__main__":
    sys.exit(main())
