"""Monte Carlo of the remainder of a domestic league season (incl. championship splits)."""
import math
from collections import defaultdict

import numpy as np

from .model import goal_means


def _rank(pts, gd, gf, rng):
    """Return (S, n) team-index order, best first. Ties: points, goal diff, goals, random
    (head-to-head rules are not modelled)."""
    key = pts * 1e7 + (gd + 1000) * 1e3 + gf + rng.random(pts.shape) * 0.5
    return np.argsort(-key, axis=1, kind="stable")


def _sim_games(hi, ai, R, mu, rng):
    """hi, ai: (S, N) team-index arrays (or (N,) broadcast). R: (S, n) ratings."""
    S = R.shape[0]
    hi = np.broadcast_to(hi, (S,) + np.shape(hi)[-1:])
    ai = np.broadcast_to(ai, (S,) + np.shape(ai)[-1:])
    rh = np.take_along_axis(R, hi, axis=1)
    ra = np.take_along_axis(R, ai, axis=1)
    lh, la = goal_means(rh, ra, mu[0], mu[1])
    return rng.poisson(lh), rng.poisson(la), hi, ai


def _accumulate(n, S, hi, ai, hg, ag):
    pts = np.zeros((S, n)); gd = np.zeros((S, n)); gf = np.zeros((S, n))
    hp = np.where(hg > ag, 3, np.where(hg == ag, 1, 0))
    ap = np.where(ag > hg, 3, np.where(hg == ag, 1, 0))
    rows = np.repeat(np.arange(S)[:, None], hi.shape[1], axis=1)
    np.add.at(pts, (rows, hi), hp); np.add.at(pts, (rows, ai), ap)
    np.add.at(gd, (rows, hi), hg - ag); np.add.at(gd, (rows, ai), ag - hg)
    np.add.at(gf, (rows, hi), hg); np.add.at(gf, (rows, ai), ag)
    return pts, gd, gf


def simulate_league(code, cfg, matches, team_ids, Rsim, mu, deductions, rng):
    """team_ids: list of str ids in this league. Rsim: (S, n) ratings incl. per-sim noise.
    Returns dict with order (S, n) [team index], current table and expected points."""
    S, n = Rsim.shape
    idx = {t: i for i, t in enumerate(team_ids)}
    ms = sorted(matches, key=lambda m: (m["date"], m["id"]))

    split = cfg.get("split")
    R_reg = split["regular_rounds"] if split else None
    count = defaultdict(int)
    reg, post = [], []
    for m in ms:
        h, a = str(m["home"]), str(m["away"])
        if h not in idx or a not in idx:
            continue
        is_reg = not split or (count[h] < R_reg and count[a] < R_reg)
        count[h] += 1; count[a] += 1
        (reg if is_reg else post).append(m)

    def base_table(games):
        p = np.zeros(n); g = np.zeros(n); f = np.zeros(n); pl = np.zeros(n)
        for m in games:
            if not m["played"]:
                continue
            h, a = idx[str(m["home"])], idx[str(m["away"])]
            hg, ag = m["hg"], m["ag"]
            p[h] += 3 if hg > ag else 1 if hg == ag else 0
            p[a] += 3 if ag > hg else 1 if hg == ag else 0
            g[h] += hg - ag; g[a] += ag - hg; f[h] += hg; f[a] += ag
            pl[h] += 1; pl[a] += 1
        return p, g, f, pl

    p0, g0, f0, pl0 = base_table(reg)
    for name_id, d in deductions.items():
        if name_id in idx:
            p0[idx[name_id]] -= d
    todo = [m for m in reg if not m["played"]]
    pts, gd, gf = np.tile(p0, (S, 1)), np.tile(g0, (S, 1)), np.tile(f0, (S, 1))
    if todo:
        hi = np.array([idx[str(m["home"])] for m in todo])[None, :]
        ai = np.array([idx[str(m["away"])] for m in todo])[None, :]
        hg, ag, H, A = _sim_games(hi, ai, Rsim, mu, rng)
        dp, dg, dfor = _accumulate(n, S, H, A, hg, ag)
        pts += dp; gd += dg; gf += dfor
    order = _rank(pts, gd, gf, rng)

    current = {"points": p0.tolist(), "gd": g0.tolist(), "gf": f0.tolist(), "played": pl0.tolist()}
    exp_pts = pts.mean(axis=0)

    if split and n > split["top_group"]:
        t = split["top_group"]
        top = order[:, :t]                                  # (S, t) team indices
        reg_pts = pts.copy()
        if split["halve_points"]:
            reg_pts = np.ceil(reg_pts / 2.0)
        sp = np.zeros((S, n)); sg = np.zeros((S, n)); sf = np.zeros((S, n))
        listed = [m for m in post if all(str(m[s]) in idx for s in ("home", "away"))]
        top_fixed = set(int(i) for i in np.unique(top)) if len(np.unique(top)) == t else None
        if listed and top_fixed is not None:
            # split fixtures already published: play them as listed
            for m in listed:
                h, a = idx[str(m["home"])], idx[str(m["away"])]
                if h not in top_fixed or a not in top_fixed:
                    continue
                if m["played"]:
                    hg, ag = m["hg"], m["ag"]
                    sp[:, h] += 3 if hg > ag else 1 if hg == ag else 0
                    sp[:, a] += 3 if ag > hg else 1 if hg == ag else 0
                    sg[:, h] += hg - ag; sg[:, a] += ag - hg
                else:
                    hg, ag, H, A = _sim_games(np.array([[h]]), np.array([[a]]), Rsim, mu, rng)
                    dp, dg, dfor = _accumulate(n, S, H, A, hg, ag)
                    sp += dp; sg += dg
        else:
            # generate the championship-group round robin between "slots" of the top group
            pairs = []
            for i in range(t):
                for j in range(i + 1, t):
                    if split["round_robins"] >= 2:
                        pairs += [(i, j), (j, i)]
                    else:
                        pairs.append((i, j) if rng.random() < 0.5 else (j, i))
            hs = np.array([p[0] for p in pairs]); as_ = np.array([p[1] for p in pairs])
            H = top[:, hs]; A = top[:, as_]
            hg, ag, H, A = _sim_games(H, A, Rsim, mu, rng)
            dp, dg, dfor = _accumulate(n, S, H, A, hg, ag)
            sp += dp; sg += dg
        tot = reg_pts + sp
        key_top = np.take_along_axis(tot, top, 1) * 1e7 + np.take_along_axis(gd + sg, top, 1) * 1e3 \
            + rng.random(top.shape) * 0.5
        top_sorted = np.take_along_axis(top, np.argsort(-key_top, axis=1), axis=1)
        order = np.concatenate([top_sorted, order[:, t:]], axis=1)
        exp_pts = (pts + sp).mean(axis=0)

    remaining = len(todo) + sum(1 for m in post if not m["played"])
    return {"order": order, "current": current, "exp_points": exp_pts.tolist(), "remaining": remaining}
