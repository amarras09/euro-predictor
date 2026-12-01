"""API-Football (api-sports.io) client: caching, daily-quota and per-minute throttling.

Free plan: 100 requests/day, ~10/minute. One weekly update uses about 58 requests
(1 league list + 54 domestic leagues + 3 UEFA competitions), plus a few one-off
team lookups the first time.
"""
import json
import os
import time
import urllib.parse
import urllib.request

BASE = "https://v3.football.api-sports.io"


class QuotaExhausted(Exception):
    pass


class ApiFootball:
    def __init__(self, key, cache_dir, min_interval=6.5, keep_spare=2):
        if not key:
            raise SystemExit("Set the API key: export API_FOOTBALL_KEY=... (free key at dashboard.api-football.com)")
        self.key = key
        self.cache_dir = cache_dir
        self.min_interval = min_interval
        self.keep_spare = keep_spare
        self.remaining = None
        self._last = 0.0
        self.calls = 0
        os.makedirs(cache_dir, exist_ok=True)

    def get(self, path, params, max_age_hours=0):
        """GET with on-disk cache. max_age_hours=0 forces a fresh call; None = cache forever."""
        name = path.strip("/").replace("/", "_") + "_" + "_".join(f"{k}-{v}" for k, v in sorted(params.items()))
        fn = os.path.join(self.cache_dir, name + ".json")
        if os.path.exists(fn):
            age_h = (time.time() - os.path.getmtime(fn)) / 3600
            if max_age_hours is None or age_h < max_age_hours:
                with open(fn, encoding="utf-8") as f:
                    return json.load(f)
        if self.remaining is not None and self.remaining <= self.keep_spare:
            if os.path.exists(fn):  # fall back to older cached copy
                with open(fn, encoding="utf-8") as f:
                    return json.load(f)
            raise QuotaExhausted(f"daily quota nearly used up ({self.remaining} left)")
        wait = self.min_interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        url = BASE + path + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"x-apisports-key": self.key})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    self._last = time.time()
                    rem = r.headers.get("x-ratelimit-requests-remaining")
                    if rem is not None:
                        self.remaining = int(rem)
                    body = json.loads(r.read().decode("utf-8"))
                break
            except Exception as e:  # network hiccup: back off and retry
                if attempt == 2:
                    raise
                time.sleep(10 * (attempt + 1))
        self.calls += 1
        errs = body.get("errors")
        if errs:
            msg = json.dumps(errs)
            if "limit" in msg.lower() or ("request" in msg.lower() and "day" in msg.lower()):
                self.remaining = 0
                if os.path.exists(fn):
                    with open(fn, encoding="utf-8") as f:
                        return json.load(f)
                raise QuotaExhausted(msg)
            raise RuntimeError(f"API error for {path} {params}: {msg}")
        with open(fn, "w", encoding="utf-8") as f:
            json.dump(body, f)
        return body
