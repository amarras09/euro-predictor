"""Download 2026-27 results/fixtures for every UEFA top division and the three UEFA club
competitions, and normalise them into one dataset file."""
import datetime as dt
import json
import os

from .api import ApiFootball, QuotaExhausted
from .config import SEASON, load_associations, load_overrides, norm

UEFA_COMPS = {"UCL": 2, "UEL": 3, "UECL": 848}
FINISHED = {"FT", "AET", "PEN", "AWD", "WO"}


def classify_round(r):
    s = (r or "").lower()
    if "league stage" in s or "league phase" in s or "group" in s:
        return "LP"
    if "knockout round play" in s or "knockout play" in s:
        return "KPO"
    if "round of 16" in s or "8th finals" in s:
        return "R16"
    if "quarter" in s:
        return "QF"
    if "semi" in s:
        return "SF"
    if s.strip() == "final":
        return "F"
    return "QUAL"


def _norm_fixture(item, comp):
    fx, tm, gl, sc = item["fixture"], item["teams"], item["goals"], item.get("score", {})
    played = fx["status"]["short"] in FINISHED and gl["home"] is not None
    pen = (sc or {}).get("penalty") or {}
    winner = None
    if tm["home"].get("winner") is True:
        winner = "home"
    elif tm["away"].get("winner") is True:
        winner = "away"
    return {
        "id": fx["id"], "comp": comp, "round": item["league"].get("round", ""),
        "stage": classify_round(item["league"].get("round", "")) if comp in UEFA_COMPS else "LEAGUE",
        "date": fx["date"][:10], "home": tm["home"]["id"], "away": tm["away"]["id"],
        "hg": gl["home"] if played else None, "ag": gl["away"] if played else None,
        "played": played, "winner": winner if played else None,
        "pens": bool(pen.get("home") is not None and played),
        "status": fx["status"]["short"],
    }


def discover_leagues(api, assoc, overrides):
    body = api.get("/leagues", {"season": SEASON, "type": "league"}, max_age_hours=24 * 30)
    by_country = {}
    for it in body["response"]:
        by_country.setdefault(norm(it["country"]["name"]), []).append(it["league"])
    found = {}
    for code, a in assoc.items():
        if not a["has_league"]:
            continue
        if code in overrides.get("league_ids", {}):
            found[code] = {"league_id": int(overrides["league_ids"][code]), "name": "(override)"}
            continue
        cands = by_country.get(norm(a["api_country"]), [])
        pick = None
        for want in a["league_names"]:
            for lg in cands:
                if norm(lg["name"]) == norm(want):
                    pick = lg
                    break
            if pick:
                break
        if not pick:
            for want in a["league_names"]:
                pick = next((lg for lg in cands if norm(want) in norm(lg["name"])), None)
                if pick:
                    break
        if pick:
            found[code] = {"league_id": pick["id"], "name": pick["name"]}
        else:
            print(f"  ! {code}: no top league found for country '{a['api_country']}' "
                  f"(candidates: {[lg['name'] for lg in cands][:8]}). Set overrides.league_ids.{code}")
    return found


def fetch_previous_season(cache_dir, out_file, key=None):
    """One-off: 2025-26 (calendar leagues: 2025) results, used only to warm up team ratings.
    Resumable: if the daily quota runs out, run it again tomorrow."""
    key = key or os.environ.get("API_FOOTBALL_KEY")
    api = ApiFootball(key, os.path.join(cache_dir, "api"))
    assoc = load_associations()
    leagues = discover_leagues(api, assoc, load_overrides())
    matches, teams, done = [], {}, 0
    plan = [(c, i["league_id"]) for c, i in leagues.items()] + list(UEFA_COMPS.items())
    for code, lid in plan:
        try:
            body = api.get("/fixtures", {"league": lid, "season": SEASON - 1}, max_age_hours=None)
        except QuotaExhausted:
            print(f"  quota used up - {done}/{len(plan)} competitions cached, run again tomorrow")
            break
        done += 1
        for it in body["response"]:
            m = _norm_fixture(it, code)
            if m["played"]:
                matches.append(m)
            for side in ("home", "away"):
                t = it["teams"][side]
                rec = teams.setdefault(str(t["id"]), {"name": t["name"], "assoc": None})
                if code not in UEFA_COMPS:
                    rec["assoc"] = code
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump({"season": SEASON - 1, "complete": done == len(plan), "teams": teams, "matches": matches}, f)
    print(f"Previous season: {len(matches)} results from {done}/{len(plan)} competitions -> {out_file}")


def fetch_all(cache_dir, out_file, key=None):
    key = key or os.environ.get("API_FOOTBALL_KEY")
    api = ApiFootball(key, os.path.join(cache_dir, "api"))
    assoc = load_associations()
    ov = load_overrides()
    leagues = discover_leagues(api, assoc, ov)
    print(f"Found {len(leagues)} top divisions")

    teams, matches, missing = {}, [], []
    plan = [(code, info["league_id"]) for code, info in leagues.items()] + list(UEFA_COMPS.items())
    for code, lid in plan:
        try:
            body = api.get("/fixtures", {"league": lid, "season": SEASON}, max_age_hours=20)
        except QuotaExhausted as e:
            print(f"  ! quota exhausted before {code}: {e}. Cached data will be used for the rest.")
            missing.append(code)
            continue
        n = 0
        for it in body["response"]:
            m = _norm_fixture(it, code)
            matches.append(m)
            for side in ("home", "away"):
                t = it["teams"][side]
                rec = teams.setdefault(t["id"], {"name": t["name"], "assoc": None})
                if code not in UEFA_COMPS:
                    rec["assoc"] = code
            n += 1
        print(f"  {code:5s} league {lid}: {n} fixtures")

    # clubs in Europe that are not in a top division we fetched -> look up their country once
    name_map = {norm(k): v for k, v in ov.get("team_association", {}).items()}
    country_to_code = {norm(a["api_country"]): c for c, a in assoc.items()}
    country_to_code.update({norm(a["name"]): c for c, a in assoc.items()})
    for tid, t in teams.items():
        if t["assoc"]:
            continue
        if norm(t["name"]) in name_map:
            t["assoc"] = name_map[norm(t["name"])]
            continue
        try:
            body = api.get("/teams", {"id": tid}, max_age_hours=None)
            country = body["response"][0]["team"]["country"] if body["response"] else ""
            t["assoc"] = country_to_code.get(norm(country))
        except QuotaExhausted:
            pass
        if not t["assoc"]:
            print(f"  ! unknown association for {t['name']} (id {tid}); add it to overrides.team_association")

    ds = {"generated": dt.datetime.utcnow().isoformat(timespec="minutes") + "Z", "source": "API-Football",
          "season": SEASON, "leagues": leagues, "teams": {str(k): v for k, v in teams.items()},
          "matches": matches, "missing": missing, "api_calls": api.calls}
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(ds, f)
    print(f"Saved {len(matches)} fixtures, {len(teams)} teams -> {out_file} ({api.calls} API calls)")
    return ds
