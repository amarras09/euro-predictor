"""Synthetic season with fictional clubs, for testing the pipeline without an API key.
Results are random - never read anything into them."""
import datetime as dt
import json

import numpy as np

from .config import load_associations, slots_for_rank
from .model import goal_means, league_base

SUFFIX = ["United", "City", "Athletic", "Rovers", "Sporting", "Dynamo", "Olympic", "Real", "Rapid",
          "Racing", "Wanderers", "Albion", "Union", "Spartans", "Lions", "Rangers", "Academy", "Town",
          "Victoria", "Stars"]
SIZE = {"ENG": 20, "ITA": 20, "ESP": 20, "GER": 18, "FRA": 18, "POR": 18, "NED": 18, "TUR": 18,
        "SCO": 12, "SUI": 12, "AUT": 12, "DEN": 12, "BEL": 16, "CYP": 14, "ISR": 14, "GRE": 14,
        "SVK": 12, "WAL": 12, "NIR": 12, "CRO": 10, "SVN": 10, "MNE": 10, "GEO": 10, "LTU": 10,
        "LVA": 10, "EST": 10, "IRL": 10, "FRO": 10, "ISL": 12, "FIN": 12, "AND": 8, "SMR": 16}


def _rr(n):
    """Circle-method single round robin: list of rounds of (i, j)."""
    t = list(range(n)) + ([None] if n % 2 else [])
    m = len(t)
    rounds = []
    for r in range(m - 1):
        pairs = []
        for k in range(m // 2):
            a, b = t[k], t[m - 1 - k]
            if a is not None and b is not None:
                pairs.append((a, b) if r % 2 == 0 else (b, a))
        rounds.append(pairs)
        t = [t[0]] + [t[-1]] + t[1:-1]
    return rounds


def build(today=dt.date(2026, 11, 28), seed=3):
    rng = np.random.default_rng(seed)
    assoc = load_associations()
    teams, matches, true = {}, [], {}
    mid = [1]

    def play(h, a, date, comp, stage="LEAGUE", rnd=""):
        mid[0] += 1
        played = date <= today
        hg = ag = None
        if played:
            lh, la = goal_means(true[h], true[a], 1.5, 1.2, neutral=stage == "F")
            hg, ag = int(rng.poisson(lh)), int(rng.poisson(la))
        matches.append({"id": mid[0], "comp": comp, "round": rnd, "stage": stage, "date": date.isoformat(),
                        "home": h, "away": a, "hg": hg, "ag": ag, "played": played,
                        "winner": None, "pens": False, "status": "FT" if played else "NS"})

    tid = 1000
    league_ids = {}
    for code, a in assoc.items():
        if not a["has_league"]:
            continue
        n = SIZE.get(code, 16 if a["rank_2728"] <= 30 else 12)
        ids = []
        for i in range(n):
            tid += 1
            teams[str(tid)] = {"name": f"{a['name']} {SUFFIX[i % len(SUFFIX)]}" + (f" {i // 20 + 2}" if i >= 20 else ""),
                               "assoc": code}
            true[str(tid)] = league_base(a["coeff_2728"]) + rng.normal(0, 85) + (60 if i < 2 else 0)
            ids.append(str(tid))
        league_ids[code] = ids
        rounds_target = a.get("split", {}).get("regular_rounds") or (2 * (n - 1) if n > 12 else 3 * (n - 1) if n > 10 else 4 * (n - 1))
        base = _rr(n)
        sched = []
        cyc = 0
        while len(sched) < rounds_target:
            for r in base:
                sched.append([(x, y) if cyc % 2 == 0 else (y, x) for x, y in r])
                if len(sched) >= rounds_target:
                    break
            cyc += 1
        if a["calendar_year"]:
            start, end = dt.date(2026, 3, 7), dt.date(2026, 11, 15)
        else:
            start, end = dt.date(2026, 8, 8), dt.date(2027, 5, 15)
        step = (end - start).days / max(len(sched) - 1, 1)
        for k, r in enumerate(sched):
            d = start + dt.timedelta(days=int(k * step))
            for x, y in r:
                play(ids[x], ids[y], d, code, rnd=f"Regular Season - {k + 1}")

    # European competitions: league phase fields from the strongest clubs per association
    pools = {"UCL": [], "UEL": [], "UECL": []}
    for code, ids in league_ids.items():
        a = assoc[code]
        if not a["in_uefa"]:
            continue
        c, e, u = slots_for_rank(a["rank_2728"])
        ranked = sorted(ids, key=lambda t: -true[t])
        pools["UCL"] += ranked[:c]; pools["UEL"] += ranked[c:c + e]; pools["UECL"] += ranked[c + e:c + e + u]
    used = set()
    fields = {}
    for comp in ("UCL", "UEL", "UECL"):
        cand = sorted([t for t in pools[comp] if t not in used], key=lambda t: -true[t])
        extra = sorted([t for t in teams if t not in used and t not in cand and teams[t]["assoc"] != "RUS"],
                       key=lambda t: -true[t])
        f = (cand + extra)[:36]
        used.update(f)
        fields[comp] = f
    md = {"UCL": ["2026-09-16", "2026-09-30", "2026-10-21", "2026-11-04", "2026-11-25", "2026-12-09", "2027-01-20", "2027-01-28"],
          "UEL": ["2026-09-24", "2026-10-02", "2026-10-23", "2026-11-06", "2026-11-27", "2026-12-11", "2027-01-22", "2027-01-29"],
          "UECL": ["2026-10-02", "2026-10-23", "2026-11-06", "2026-11-27", "2026-12-11", "2026-12-18"]}
    for comp, f in fields.items():
        rounds = len(md[comp])
        seen = set()
        for r in range(rounds):
            for attempt in range(200):
                perm = list(rng.permutation(f))
                pairs = [(perm[i], perm[i + 1]) for i in range(0, 36, 2)]
                if not any(frozenset(p) in seen for p in pairs):
                    break
            for h, a_ in pairs:
                seen.add(frozenset((h, a_)))
                play(h, a_, dt.date.fromisoformat(md[comp][r]), comp, "LP", f"League Stage - {r + 1}")
    # summer qualifying ties among the remaining clubs (all played)
    rest = [t for t in teams if t not in used and teams[t]["assoc"] != "RUS"]
    rest.sort(key=lambda t: -true[t])
    qual = rest[:96]
    rng.shuffle(qual)
    for i in range(0, len(qual) - 1, 2):
        comp = ("UCL", "UEL", "UECL")[i % 3]
        play(qual[i], qual[i + 1], dt.date(2026, 7, 15), comp, "QUAL", "2nd Qualifying Round")
        play(qual[i + 1], qual[i], dt.date(2026, 7, 22), comp, "QUAL", "2nd Qualifying Round")
    for comp, f in fields.items():   # the league-phase clubs also played a qualifier or two
        for t in f[20:]:
            o = rest[int(rng.integers(96, len(rest)))]
            play(t, o, dt.date(2026, 8, 19), comp, "QUAL", "Play-offs")

    return {"generated": dt.datetime.utcnow().isoformat(timespec="minutes") + "Z",
            "source": "DEMO (fictional clubs, random results)", "season": 2026,
            "leagues": {c: {"league_id": 0, "name": "Demo league"} for c in league_ids},
            "teams": teams, "matches": matches, "missing": []}


if __name__ == "__main__":
    print(json.dumps(build())[:200])
