"""Command line:

  python -m predictor update        # download latest results (needs API_FOOTBALL_KEY) + predict + build page
  python -m predictor warmup        # one-off: download 2025-26 results to warm up ratings (resumable)
  python -m predictor predict       # re-run predictions on the saved data, no downloads
  python -m predictor demo          # fictional data, to see how everything works
"""
import argparse
import json
import os
import time

from . import report, simulate
from .fetch import fetch_all, fetch_previous_season

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    p = argparse.ArgumentParser(prog="predictor")
    p.add_argument("command", choices=["update", "warmup", "predict", "demo"])
    p.add_argument("--sims", type=int, default=int(os.environ.get("SIMS", 5000)))
    p.add_argument("--data", default=os.path.join(ROOT, "data"))
    p.add_argument("--site", default=os.path.join(ROOT, "site"))
    a = p.parse_args()
    os.makedirs(a.data, exist_ok=True)
    cur = os.path.join(a.data, "season_2026_27.json")
    prev_f = os.path.join(a.data, "season_2025_26.json")
    cache = os.path.join(a.data, "cache")

    if a.command == "warmup":
        fetch_previous_season(cache, prev_f)
        if not os.path.exists(cur):
            os.makedirs(a.site, exist_ok=True)
            with open(os.path.join(a.site, "index.html"), "w", encoding="utf-8") as f:
                f.write("<!DOCTYPE html><meta name=viewport content='width=device-width'><title>Europe 2027-28 predictor</title>"
                        "<p style='font-family:system-ui;padding:20px'>Ratings warm-up done. "
                        "The first predictions appear after the next update run.</p>")
            return
        a.command = "predict"
    if a.command == "demo":
        from .demo import build
        import datetime as dt
        ds = build()
        today = dt.date(2026, 11, 28)
        prev = None
        out_name = "demo.html"
    else:
        today = None
        if a.command == "update":
            fetch_all(cache, cur)
        with open(cur, encoding="utf-8") as f:
            ds = json.load(f)
        prev = None
        if os.path.exists(prev_f):
            with open(prev_f, encoding="utf-8") as f:
                prev = json.load(f)
        out_name = "index.html"

    t0 = time.time()
    res = simulate.run(ds, prev=prev, sims=a.sims, today=today)
    print(f"Simulated {a.sims} seasons in {time.time() - t0:.0f}s")
    os.makedirs(a.site, exist_ok=True)
    with open(os.path.join(a.site, out_name.replace(".html", ".json")), "w", encoding="utf-8") as f:
        json.dump(res, f)
    path = os.path.join(a.site, out_name)
    report.write(res, path)
    print(f"Page written: {path}")


if __name__ == "__main__":
    main()
