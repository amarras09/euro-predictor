"""Monte Carlo of the rest of the 2026-27 Champions League, Europa League and Conference League:
league-phase tables, knockout brackets, winners, and UEFA coefficient points per club."""
from collections import defaultdict

import numpy as np

from .config import KO_BONUS, league_phase_bonus
from .model import expected, goal_means

COMPS = ("UCL", "UEL", "UECL")
KO_STAGES = ("KPO", "R16", "QF", "SF", "F")
NEXT = {"KPO": "R16", "R16": "QF", "QF": "SF", "SF": "F", "F": None}


def _pts(hg, ag):
    return (2.0 if hg > ag else 1.0 if hg == ag else 0.0), (2.0 if ag > hg else 1.0 if hg == ag else 0.0)


class EuroSim:
    def __init__(self, matches, tindex, mu, rng):
        """tindex: team id(str) -> column in the global rating matrix."""
        self.rng = rng
        self.mu = mu
        self.ti = tindex
        self.by = defaultdict(lambda: defaultdict(list))
        for m in matches:
            if m["comp"] in COMPS:
                self.by[m["comp"]][m["stage"]].append(m)
        # fixed points from games already played (association coefficient: qualifying = half)
        self.fixed_assoc = defaultdict(float)
        self.fixed_club = defaultdict(float)
        self.entered = set()
        for comp in COMPS:
            for stage, ms in self.by[comp].items():
                for m in ms:
                    h, a = str(m["home"]), str(m["away"])
                    self.entered.update((h, a))
                    if not m["played"]:
                        continue
                    ph, pa = _pts(m["hg"], m["ag"])
                    if stage == "QUAL":
                        self.fixed_assoc[h] += ph / 2; self.fixed_assoc[a] += pa / 2
                    elif stage != "LP":   # LP handled per simulation (needs the final table anyway)
                        self.fixed_assoc[h] += ph; self.fixed_assoc[a] += pa
                        self.fixed_club[h] += ph; self.fixed_club[a] += pa

    # ------------------------------------------------------------------ helpers
    def _game(self, h, a, R, neutral=False):
        lh, la = goal_means(R[self.ti[h]], R[self.ti[a]], self.mu[0], self.mu[1], neutral)
        return int(self.rng.poisson(lh)), int(self.rng.poisson(la))

    def _tie(self, legs, A, B, R, pts, nxt_teams):
        """legs: listed matches between A and B. Simulate the missing ones; return the winner."""
        agg = {A: 0, B: 0}
        played_all = True
        last = None
        homes = [str(m["home"]) for m in legs]
        games = []
        for m in sorted(legs, key=lambda x: x["date"]):
            h, a = str(m["home"]), str(m["away"])
            if m["played"]:
                hg, ag = m["hg"], m["ag"]
            else:
                hg, ag = self._game(h, a, R)
                played_all = False
                ph, pa = _pts(hg, ag)
                pts[h] += ph; pts[a] += pa
            games.append((h, a, hg, ag)); last = m
        if len(games) < 2:   # return leg not yet scheduled
            h, a = (B, A) if (games and games[0][0] == A) else (A, B)
            if not games:
                h, a = B, A   # first leg at lower seed
                hg, ag = self._game(h, a, R); games.append((h, a, hg, ag))
                ph, pa = _pts(hg, ag); pts[h] += ph; pts[a] += pa
                h, a = A, B
            hg, ag = self._game(h, a, R); games.append((h, a, hg, ag))
            ph, pa = _pts(hg, ag); pts[h] += ph; pts[a] += pa
            played_all = False
        for h, a, hg, ag in games:
            agg[h] += hg; agg[a] += ag
        if A in nxt_teams:
            return A
        if B in nxt_teams:
            return B
        if agg[A] != agg[B]:
            return A if agg[A] > agg[B] else B
        if played_all and last is not None and last.get("winner"):
            return str(last["home"]) if last["winner"] == "home" else str(last["away"])
        return A if self.rng.random() < expected(R[self.ti[A]] - R[self.ti[B]]) * 0.6 + 0.2 else B

    def _final(self, A, B, R, pts):
        listed = self.cur.get("F", [])
        m = listed[0] if listed else None
        if m and m["played"]:
            if m["hg"] != m["ag"]:
                return str(m["home"]) if m["hg"] > m["ag"] else str(m["away"])
            if m.get("winner"):
                return str(m["home"]) if m["winner"] == "home" else str(m["away"])
        hg, ag = self._game(A, B, R, neutral=True)
        ph, pa = _pts(hg, ag); pts[A] += ph; pts[B] += pa
        if hg != ag:
            return A if hg > ag else B
        return A if self.rng.random() < expected(R[self.ti[A]] - R[self.ti[B]]) * 0.6 + 0.2 else B

    def _listed_ties(self, stage):
        ties = defaultdict(list)
        for m in self.cur.get(stage, []):
            ties[frozenset((str(m["home"]), str(m["away"])))].append(m)
        return ties

    # ------------------------------------------------------------------ one competition
    def run_comp(self, comp, R, club_pts):
        self.cur = self.by[comp]
        lp = self.cur.get("LP", [])
        if not lp:
            return None
        teams = sorted({str(m["home"]) for m in lp} | {str(m["away"]) for m in lp})
        P = defaultdict(float); GD = defaultdict(float); GF = defaultdict(float)
        match_pts = defaultdict(float)
        for m in lp:
            h, a = str(m["home"]), str(m["away"])
            if m["played"]:
                hg, ag = m["hg"], m["ag"]
            else:
                hg, ag = self._game(h, a, R)
            P[h] += 3 if hg > ag else 1 if hg == ag else 0
            P[a] += 3 if ag > hg else 1 if hg == ag else 0
            GD[h] += hg - ag; GD[a] += ag - hg; GF[h] += hg; GF[a] += ag
            ph, pa = _pts(hg, ag); match_pts[h] += ph; match_pts[a] += pa
        table = sorted(teams, key=lambda t: (-P[t], -GD[t], -GF[t], self.rng.random()))
        pos = {t: i + 1 for i, t in enumerate(table)}
        for t in teams:
            club_pts[t] += match_pts[t] + league_phase_bonus(comp, pos[t])

        ko_pts = defaultdict(float)
        reached = defaultdict(int)
        # knockout play-offs: 9-24
        stage_teams = {s: {str(m[x]) for m in self.cur.get(s, []) for x in ("home", "away")} for s in KO_STAGES}
        ko_listed = self._listed_ties("KPO")
        if ko_listed:
            kpo = [(sorted(k, key=lambda t: pos.get(t, 99))[0], sorted(k, key=lambda t: pos.get(t, 99))[1], v)
                   for k, v in ko_listed.items()]
        else:
            kpo = []
            for k in range(4):
                hi = [table[8 + 2 * k], table[9 + 2 * k]]
                lo = [table[23 - 2 * k], table[22 - 2 * k]]
                if self.rng.random() < 0.5:
                    lo.reverse()
                kpo += [(hi[0], lo[0], []), (hi[1], lo[1], [])]
        kpo_w = [self._tie(legs, A, B, R, ko_pts, stage_teams["R16"]) for A, B, legs in kpo]

        r16_listed = self._listed_ties("R16")
        if r16_listed:
            r16 = [(min(k, key=lambda t: pos.get(t, 99)), max(k, key=lambda t: pos.get(t, 99)), v)
                   for k, v in r16_listed.items()]
            r16.sort(key=lambda x: pos.get(x[0], 99))
        else:
            # seeds (1,2) meet winners of ties 6,7 (15/16 v 17/18), (3,4) ties 4,5, (5,6) ties 2,3, (7,8) ties 0,1
            r16 = [None] * 8
            for g, (s1, s2) in enumerate([(0, 1), (2, 3), (4, 5), (6, 7)]):
                ws = [kpo_w[6 - 2 * g], kpo_w[7 - 2 * g]]
                if self.rng.random() < 0.5:
                    ws.reverse()
                r16[s1] = (table[s1], ws[0], []); r16[s2] = (table[s2], ws[1], [])
        rnd = [self._tie(legs, A, B, R, ko_pts, stage_teams["QF"]) for A, B, legs in r16]
        for t in [x[0] for x in r16] + [x[1] for x in r16]:
            reached[t] = 1
        # bracket: (1,8)(4,5)(2,7)(3,6) by seed order of the R16 list
        if len(rnd) == 8:
            rnd = [rnd[0], rnd[7], rnd[3], rnd[4], rnd[1], rnd[6], rnd[2], rnd[5]]
        for stage, nxt in (("QF", "SF"), ("SF", "F")):
            listed = self._listed_ties(stage)
            if listed:
                pairs = [tuple(k) + (v,) for k, v in listed.items()]
            else:
                pairs = [(rnd[i], rnd[i + 1], []) for i in range(0, len(rnd), 2)]
            for A, B, _ in pairs:
                reached[A] += 1; reached[B] += 1
            rnd = [self._tie(legs, A, B, R, ko_pts, stage_teams[nxt]) for A, B, legs in pairs]
        A, B = rnd[0], rnd[1]
        reached[A] += 1; reached[B] += 1
        champ = self._final(A, B, R, ko_pts)
        for t, k in reached.items():
            club_pts[t] += k * KO_BONUS[comp]
        for t, v in ko_pts.items():   # simulated KO match points (played ones are in fixed_*)
            club_pts[t] += v
        return {"winner": champ, "table": table, "finalists": (A, B), "reached": dict(reached)}

    def run(self, R):
        """One simulation. R: rating vector (global index). Returns club points & results."""
        club = defaultdict(float)
        res = {c: self.run_comp(c, R, club) for c in COMPS}
        assoc_pts = defaultdict(float, self.fixed_assoc)
        for t, v in club.items():
            assoc_pts[t] += v
        club_total = defaultdict(float, self.fixed_club)
        for t, v in club.items():
            club_total[t] += v
        return res, assoc_pts, club_total
