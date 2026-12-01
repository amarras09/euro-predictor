"""Team strength model: one Elo scale for every club in Europe.

* Start: each club gets its league's base rating, derived from the association coefficient
  (so a mid-table Premier League side starts far above a mid-table Maltese side), plus a bump
  for clubs with a strong five-year UEFA club coefficient.
* Optional warm-up on the 2025-26 season, then 25% regression to the league base.
* Every 2026-27 result updates the ratings (goal-difference weighted). European results also
  shift the rest of that club's league a little ("league spill-over"), so cross-border results
  move whole leagues relative to each other.
* Scores are simulated with a Poisson model whose goal expectations depend on the rating gap.
"""
import math
from collections import defaultdict

import numpy as np

from .config import norm

HOME_ADV = 60.0
K_DOM = 20.0
K_EURO = 30.0
SPILL = 0.5
GOAL_C = 0.95          # sensitivity of goal expectation to rating gap (per 400 Elo)
DEFAULT_MU = (1.48, 1.18)


def league_base(coeff):
    return 1500.0 + 190.0 * math.log(max(coeff, 1.0) / 30.0)


def gd_mult(gd):
    gd = abs(gd)
    return 1.0 if gd <= 1 else 1.5 if gd == 2 else (11.0 + gd) / 8.0


def expected(dr):
    return 1.0 / (1.0 + 10 ** (-dr / 400.0))


def goal_means(r_home, r_away, mu_h, mu_a, neutral=False):
    """Poisson goal expectations. Home advantage lives in mu_h > mu_a (set equal when neutral)."""
    x = (r_home - r_away) / 400.0
    if neutral:
        m = (mu_h + mu_a) / 2
        mu_h = mu_a = m
    return mu_h * np.exp(GOAL_C * x), mu_a * np.exp(-GOAL_C * x)


def outcome_probs(lh, la, maxg=10):
    k = np.arange(maxg + 1)
    fact = np.array([math.factorial(i) for i in k], dtype=float)
    ph = np.exp(-lh) * lh ** k / fact
    pa = np.exp(-la) * la ** k / fact
    m = np.outer(ph, pa)
    hw, dr, aw = np.tril(m, -1).sum(), np.trace(m), np.triu(m, 1).sum()
    i, j = np.unravel_index(np.argmax(m), m.shape)
    return float(hw), float(dr), float(aw), f"{i}-{j}"


class Ratings:
    def __init__(self, assoc, teams, club_base=None):
        self.assoc = assoc
        self.teams = teams                       # id(str) -> {name, assoc}
        self.base = {c: league_base(a["coeff_2728"]) for c, a in assoc.items()}
        self.r = {}
        bonus = {}
        for row in club_base or []:
            bonus[(row["assoc"], frozenset(row["names"]))] = 25.0 * math.log(1 + row["base"] / 20.0)
        self._bonus = bonus
        for tid in teams:
            self.r[tid] = self.start_rating(tid)

    def start_rating(self, tid):
        t = self.teams.get(tid, {})
        b = self.base.get(t.get("assoc"), 1300.0)
        n = norm(t.get("name", ""))
        for (ac, names), v in self._bonus.items():
            if ac == t.get("assoc") and n in names:
                return b + v
        return b

    def members(self):
        m = defaultdict(list)
        for tid, t in self.teams.items():
            if t.get("assoc"):
                m[t["assoc"]].append(tid)
        return m

    def process(self, matches, euro_comps=("UCL", "UEL", "UECL")):
        members = self.members()
        for m in sorted((x for x in matches if x["played"]), key=lambda x: (x["date"], x["id"])):
            h, a = str(m["home"]), str(m["away"])
            for t in (h, a):
                if t not in self.r:
                    self.r[t] = self.start_rating(t)
            euro = m["comp"] in euro_comps
            neutral = m.get("stage") == "F"
            dr = self.r[h] - self.r[a] + (0 if neutral else HOME_ADV)
            gd = m["hg"] - m["ag"]
            score = 1.0 if gd > 0 else 0.5 if gd == 0 else 0.0
            k = (K_EURO if euro else K_DOM) * gd_mult(gd)
            d = k * (score - expected(dr))
            self.r[h] += d
            self.r[a] -= d
            if euro:
                for t, delta in ((h, d), (a, -d)):
                    ac = self.teams.get(t, {}).get("assoc")
                    others = [o for o in members.get(ac, []) if o != t]
                    if others:
                        share = delta * SPILL / len(others)
                        for o in others:
                            self.r[o] += share

    def regress(self, frac=0.25):
        for tid in self.r:
            b = self.start_rating(tid)
            self.r[tid] = b + (1 - frac) * (self.r[tid] - b)

    def get(self, tid):
        tid = str(tid)
        if tid not in self.r:
            self.r[tid] = self.start_rating(tid)
        return self.r[tid]


def league_goal_means(matches):
    """Average home/away goals per competition from played matches (shrunk to a default)."""
    acc = defaultdict(lambda: [0, 0, 0])
    for m in matches:
        if m["played"]:
            key = "EURO" if m["comp"] in ("UCL", "UEL", "UECL") else m["comp"]
            a = acc[key]
            a[0] += m["hg"]; a[1] += m["ag"]; a[2] += 1
    out = {}
    for k, (h, a, n) in acc.items():
        w = n / (n + 60.0)
        out[k] = (w * h / max(n, 1) + (1 - w) * DEFAULT_MU[0], w * a / max(n, 1) + (1 - w) * DEFAULT_MU[1])
    return out
