"""Command line entry point.

    python run.py --smoke      about 30 works, a minute or two
    python run.py              the full run (downloads once, then uses the cache)
"""

from __future__ import annotations

import argparse
import sys

from recordmatch.pipeline import DEFAULT_SUBJECTS, SMOKE_SUBJECTS, run


def main(argv=None):
    parser = argparse.ArgumentParser(description="Group library edition records into works and measure it.")
    parser.add_argument("--smoke", action="store_true", help="tiny run: about 30 works")
    parser.add_argument("--subjects", nargs="+", help="Open Library subjects to sample works from")
    parser.add_argument("--works-per-subject", type=int, help="works to take per subject (default 100)")
    parser.add_argument("--max-editions-per-work", type=int, help="sample at most this many editions of a work (default 20)")
    parser.add_argument("--max-block-size", type=int, default=300, help="skip blocking keys shared by more records than this")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--rps", type=float, default=1.0, help="maximum requests per second to Open Library")
    parser.add_argument("--offline", action="store_true", help="use only cached responses, fail instead of downloading")
    parser.add_argument("--dev", action="store_true", help="development run: report on validation works, leave the test works untouched")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out-dir", help="where to write results.json and report.txt (default out/full or out/smoke)")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    config = {
        "smoke": args.smoke,
        "subjects": args.subjects or (SMOKE_SUBJECTS if args.smoke else DEFAULT_SUBJECTS),
        "works_per_subject": args.works_per_subject or (15 if args.smoke else 100),
        "max_editions_per_work": args.max_editions_per_work or (8 if args.smoke else 20),
        "max_block_size": args.max_block_size,
        "seed": args.seed,
        "rps": min(args.rps, 3.0),
        "offline": args.offline,
        "dev": args.dev,
        "data_dir": args.data_dir,
        "out_dir": args.out_dir or ("out/smoke" if args.smoke else ("out/dev" if args.dev else "out/full")),
    }

    def log(message):
        print(message, flush=True)

    _results, text = run(config, log)
    print()
    print(text)
    print("wrote %s/results.json and %s/report.txt" % (config["out_dir"], config["out_dir"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
