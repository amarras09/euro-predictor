"""Glue: ratings -> domestic + European simulations -> 2027-28 qualification & coefficient projections."""
import datetime as dt
from collections import Counter, defaultdict

import numpy as np

from .config import (TARGET, cl_entry_stage, load_associations, load_club_base, load_overrides,
                     norm, slots_for_rank)
from .domestic import simulate_league
from .europe import COMPS, EuroSim
from .model import Ratings, goal_means, league_goal_means, outcome_probs

NOISE_SD = 40.0      # per-simulation rating uncertainty
CL_LP, CL_Q, EL, ECL, NONE = 4, 3, 2, 1, 0


def _alloc_assoc(order, slots, direct, eps, cup, exclude):
    """Assign European places for one association. Returns {team_id: code}."""
    c, e, u = slots
    if eps:
        if direct < c:
            direct += 1
        else:
            c += 1; direct += 1
    order = [t for t in order if t not in exclude]
    res = {}
    for i, t in enumerate(order[:c]):
        res[t] = CL_LP if i < direct else CL_Q
    left = {EL: e, ECL: u}
    cup_comp = EL if e > 0 else ECL
    if cup is not None and cup in order and cup not in res and left[cup_comp] > 0:
        res[cup] = cup_comp; left[cup_comp] -= 1
    for t in order:
        if t in res:
            continue
        if left[EL] > 0:
            res[t] = EL; left[EL] -= 1
        elif left[ECL] > 0:
            res[t] = ECL; left[ECL] -= 1
        else:
            break
    return res


def run(ds, prev=None, sims=5000, seed=7, horizon_days=8, today=None):
    rng = np.random.default_rng(seed)
    assoc = load_associations()
    ov = load_overrides()
    club_base = load_club_base()
    matches = ds["matches"]
    teams = {str(k): v for k, v in ds["teams"].items()}
    name_to_id = defaultdict(dict)
    for tid, t in teams.items():
        name_to_id[t.get("assoc")][norm(t["name"])] = tid

    # ---------------------------------------------------------------- ratings
    all_teams = dict(teams)
    if prev:
        for k, v in prev["teams"].items():
            all_teams.setdefault(str(k), v)
    R = Ratings(assoc, all_teams, club_base)
    if prev:
        R.process(prev["matches"])
        R.regress(0.25)
        prev_league_teams = defaultdict(set)
        for m in prev["matches"]:
            if m["comp"] not in COMPS:
                prev_league_teams[m["comp"]].update((str(m["home"]), str(m["away"])))
        for tid, t in teams.items():   # promoted clubs: start a bit below the league base
            ac = t.get("assoc")
            if ac in prev_league_teams and prev_league_teams[ac] and tid not in prev_league_teams[ac]:
                R.r[tid] = R.start_rating(tid) - 60
    R.process(matches)

    tids = sorted(teams)
    col = {t: i for i, t in enumerate(tids)}
    R0 = np.array([R.get(t) for t in tids])
    Rs = (R0[None, :] + rng.normal(0, NOISE_SD, (sims, len(tids)))).astype(np.float64)
    mus = league_goal_means(matches)

    # ---------------------------------------------------------------- domestic leagues
    by_league = defaultdict(list)
    for m in matches:
        if m["comp"] not in COMPS:
            by_league[m["comp"]].append(m)
    leagues = {}
    for code, ms in by_league.items():
        ids = sorted({str(m["home"]) for m in ms} | {str(m["away"]) for m in ms})
        ded = {}
        for nm, pts in ov.get("point_deductions", {}).get(code, {}).items():
            tid = name_to_id[code].get(norm(nm))
            if tid:
                ded[tid] = pts
        out = simulate_league(code, assoc[code], ms, ids, Rs[:, [col[t] for t in ids]],
                              mus.get(code, (1.48, 1.18)), ded, rng)
        out["ids"] = ids
        # cup winner per simulation
        fixed = ov.get("cup_winners", {}).get(code)
        fid = name_to_id[code].get(norm(fixed)) if fixed else None
        if fid:
            out["cup"] = np.full(sims, ids.index(fid))
        else:
            w = np.exp((Rs[:, [col[t] for t in ids]] - Rs[:, [col[t] for t in ids]].max(1, keepdims=True)) / 110.0)
            w /= w.sum(1, keepdims=True)
            u = rng.random((sims, 1))
            out["cup"] = (w.cumsum(1) < u).sum(1).clip(0, len(ids) - 1)
        leagues[code] = out

    # ---------------------------------------------------------------- Europe
    euro = EuroSim(matches, col, mus.get("EURO", (1.45, 1.2)), rng)
    entered = defaultdict(set)
    for t in euro.entered:
        ac = teams.get(t, {}).get("assoc")
        if ac:
            entered[ac].add(t)
    base4 = {c: sum(a["coeff_base_2022_26"]) for c, a in assoc.items()}
    codes = list(assoc)
    season_coef = np.zeros((sims, len(codes)))
    club_rows = {}   # team -> list of season club points
    winners = {c: Counter() for c in COMPS}
    finalists = {c: Counter() for c in COMPS}
    holders = []
    club_season = defaultdict(lambda: np.zeros(sims))
    for s in range(sims):
        res, apts, cpts = euro.run(Rs[s])
        tot = defaultdict(float)
        for t, v in apts.items():
            ac = teams.get(t, {}).get("assoc")
            if ac:
                tot[ac] += v
        for j, c in enumerate(codes):
            n = len(entered.get(c, ()))
            season_coef[s, j] = tot[c] / n if n else 0.0
        h = {}
        for c in COMPS:
            if res[c]:
                winners[c][res[c]["winner"]] += 1
                for f in res[c]["finalists"]:
                    finalists[c][f] += 1
                h[c] = res[c]["winner"]
        holders.append(h)
        for t, v in cpts.items():
            club_season[t][s] = v

    # European Performance Spots for 2027-28: two best 2026-27 season coefficients
    eligible = np.array([assoc[c]["in_uefa"] and assoc[c]["has_league"] for c in codes])
    sc = np.where(eligible[None, :], season_coef, -1)
    top2 = np.argsort(-sc, axis=1)[:, :2]
    eps_count = Counter()
    for row in top2:
        for j in row:
            eps_count[codes[j]] += 1

    # five-year ranking 2022-27 -> places in 2028-29
    five = np.array([base4[c] for c in codes])[None, :] + season_coef
    ranks5 = np.argsort(np.argsort(-five, axis=1), axis=1) + 1

    # ---------------------------------------------------------------- projected club coefficients
    base_by_team = {}
    for row in club_base:
        for tid, t in teams.items():
            if t.get("assoc") == row["assoc"] and norm(t["name"]) in row["names"]:
                base_by_team[tid] = row["base"]
    code_idx = {c: j for j, c in enumerate(codes)}
    club_proj = {}
    for t in set(club_season) | set(base_by_team):
        ac = teams.get(t, {}).get("assoc")
        if ac not in code_idx:
            continue
        val = base_by_team.get(t, 0.0) + club_season.get(t, np.zeros(sims))
        floor = 0.2 * five[:, code_idx[ac]]
        club_proj[t] = np.maximum(val, floor)
    # ---------------------------------------------------------------- 2027-28 allocation
    alloc = defaultdict(lambda: np.zeros(sims, dtype=np.int8))
    title_spot = Counter()
    for s in range(sims):
        eps = {codes[j] for j in top2[s]}
        h = holders[s]
        per = {}
        for code, L in leagues.items():
            a = assoc[code]
            if not a["in_uefa"]:
                continue
            order = [L["ids"][i] for i in L["order"][s]]
            rank = a["rank_2728"]
            direct = sum(1 for p in range(1, 7) if cl_entry_stage(rank, p) == "League phase")
            per[code] = (order, slots_for_rank(rank), direct, code in eps, L["ids"][L["cup"][s]])
        result = {code: _alloc_assoc(*args, exclude=set()) for code, args in per.items()}
        coef_s = lambda t: club_proj[t][s] if t in club_proj else 0.0
        for comp, lvl in (("UCL", CL_LP), ("UEL", CL_LP), ("UECL", EL)):
            t = h.get(comp)
            if not t:
                continue
            ac = teams.get(t, {}).get("assoc")
            got = result.get(ac, {}).get(t, NONE) if ac else NONE
            if comp in ("UCL", "UEL") and got == CL_LP:
                # holder already in via the league: UEFA "rebalancing" promotes a qualifier instead
                if comp == "UCL":   # best-coefficient champion from the champions path
                    cands = [per[c][0][0] for c in per if per[c][0] and result[c].get(per[c][0][0]) == CL_Q]
                else:               # best-coefficient club from any qualifying path
                    cands = [x for c in result for x, v in result[c].items() if v == CL_Q]
                if cands:
                    best = max(cands, key=coef_s)
                    result[teams[best]["assoc"]][best] = CL_LP
                continue
            if got < lvl or (lvl == CL_LP and got == CL_Q):
                if ac in per:
                    result[ac] = _alloc_assoc(*per[ac], exclude={t})
                result.setdefault(ac or "?", {})[t] = lvl
                title_spot[t] += 1
        for code, r in result.items():
            for t, v in r.items():
                alloc[t][s] = v

    lvl_counts = {k: float(np.mean(sum((v == lvl).astype(int) for v in alloc.values())))
                  for k, lvl in (("cl_lp", CL_LP), ("cl_qual", CL_Q), ("uel", EL), ("uecl", ECL))}

    # ---------------------------------------------------------------- club coefficients & pots
    pots = defaultdict(lambda: np.zeros(5))
    for s in range(sims):
        lp = [t for t, v in alloc.items() if v[s] == CL_LP]
        qual = [t for t, v in alloc.items() if v[s] == CL_Q]
        qual.sort(key=lambda t: -(Rs[s, col[t]] + rng.normal(0, 60)))
        field = lp + qual[:max(0, 36 - len(lp))]
        holder = holders[s].get("UCL")
        coef = lambda t: club_proj[t][s] if t in club_proj else 0.0
        rest = sorted([t for t in field if t != holder], key=coef, reverse=True)
        ordered = ([holder] if holder in field else []) + rest
        for i, t in enumerate(ordered[:36]):
            pots[t][min(i // 9, 3)] += 1

    # ---------------------------------------------------------------- package results
    nm = lambda t: teams.get(t, {}).get("name", t)
    pct = lambda x: round(100.0 * x, 1)
    out_assoc = []
    for j, code in enumerate(codes):
        a = assoc[code]
        entry = {"code": code, "name": a["name"], "rank_2728": a["rank_2728"],
                 "coeff_2728": a["coeff_2728"], "slots_2728": slots_for_rank(a["rank_2728"]),
                 "in_uefa": a["in_uefa"], "calendar_year": a["calendar_year"],
                 "eps_prob": pct(eps_count[code] / sims),
                 "season_coef": {"mean": round(float(season_coef[:, j].mean()), 3),
                                 "p10": round(float(np.percentile(season_coef[:, j], 10)), 3),
                                 "p90": round(float(np.percentile(season_coef[:, j], 90)), 3),
                                 "clubs": len(entered.get(code, ()))},
                 "five_year": {"mean": round(float(five[:, j].mean()), 3),
                               "rank_mode": int(Counter(ranks5[:, j]).most_common(1)[0][0]),
                               "rank_p10": int(np.percentile(ranks5[:, j], 10)),
                               "rank_p90": int(np.percentile(ranks5[:, j], 90))}}
        entry["five_year"]["slots_2829"] = slots_for_rank(entry["five_year"]["rank_mode"])
        L = leagues.get(code)
        if L:
            ids = L["ids"]; n = len(ids)
            posc = np.zeros((n, n))
            for p in range(n):
                np.add.at(posc[:, p], L["order"][:, p], 1)
            rows = []
            for i, t in enumerate(ids):
                al = alloc.get(t, np.zeros(sims, dtype=np.int8))
                rows.append({"id": t, "name": nm(t), "rating": round(float(R0[col[t]])),
                             "played": int(L["current"]["played"][i]), "pts": int(L["current"]["points"][i]),
                             "gd": int(L["current"]["gd"][i]), "xpts": round(L["exp_points"][i], 1),
                             "pos": [pct(x / sims) for x in posc[i]],
                             "title": pct(posc[i, 0] / sims),
                             "cl": pct((al >= CL_Q).mean()), "cl_lp": pct((al == CL_LP).mean()),
                             "el": pct((al == EL).mean()), "ecl": pct((al == ECL).mean()),
                             "cup": pct((L["cup"] == i).mean())})
            rows.sort(key=lambda r: (-r["pts"], -r["gd"], -r["xpts"]))
            entry["league"] = {"name": ds.get("leagues", {}).get(code, {}).get("name", ""),
                               "remaining": L["remaining"], "teams": rows}
        out_assoc.append(entry)

    europe = {}
    for c in COMPS:
        europe[c] = {"win": [{"team": nm(t), "assoc": teams.get(t, {}).get("assoc"), "p": pct(v / sims),
                              "final": pct(finalists[c][t] / sims)} for t, v in winners[c].most_common(16)]}

    clubs = []
    for t, v in club_proj.items():
        pc = pots.get(t, np.zeros(5))
        clubs.append({"team": nm(t), "assoc": teams[t]["assoc"], "coef": round(float(v.mean()), 2),
                      "season": round(float(club_season.get(t, np.zeros(1)).mean()), 2),
                      "base": base_by_team.get(t, 0.0),
                      "pots": [pct(float(x) / sims) for x in pc[:4]]})
    clubs.sort(key=lambda r: -r["coef"])

    today = today or dt.date.today()
    lim = (today + dt.timedelta(days=horizon_days)).isoformat()
    upcoming = []
    for m in sorted(matches, key=lambda x: (x["date"], x["comp"])):
        if m["played"] or not (today.isoformat() <= m["date"] <= lim):
            continue
        h, a = str(m["home"]), str(m["away"])
        euro_m = m["comp"] in COMPS
        mu = mus.get("EURO" if euro_m else m["comp"], (1.48, 1.18))
        lh, la = goal_means(R.get(h), R.get(a), mu[0], mu[1], neutral=m.get("stage") == "F")
        hw, dr, aw, sc_ = outcome_probs(float(lh), float(la))
        upcoming.append({"date": m["date"], "comp": m["comp"], "home": nm(h), "away": nm(a),
                         "h": pct(hw), "d": pct(dr), "a": pct(aw), "score": sc_})

    played = sum(1 for m in matches if m["played"])
    return {"meta": {"generated": ds.get("generated"), "source": ds.get("source"), "sims": sims,
                     "target": TARGET, "played": played, "fixtures": len(matches),
                     "missing": ds.get("missing", []), "warmup": bool(prev), "places_per_sim": lvl_counts},
            "associations": out_assoc, "europe": europe, "clubs": clubs[:80], "upcoming": upcoming}
