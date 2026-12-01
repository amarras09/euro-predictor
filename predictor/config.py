"""Static configuration: the 55 UEFA associations, access-list slots and coefficient rules."""
import csv
import json
import os
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

SEASON = 2026          # API-Football season id for 2026-27 (calendar-year leagues: 2026)
TARGET = "2027-28"


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def load_associations():
    with open(os.path.join(DATA, "associations.json"), encoding="utf-8") as f:
        assoc = json.load(f)["associations"]
    return {a["code"]: a for a in assoc}


def load_overrides():
    with open(os.path.join(DATA, "overrides.json"), encoding="utf-8") as f:
        o = json.load(f)
    clean = lambda d: {k: v for k, v in d.items() if not k.startswith("_")}
    return {k: clean(v) if isinstance(v, dict) else v for k, v in o.items() if not k.startswith("_")}


def load_club_base():
    rows = []
    with open(os.path.join(DATA, "club_base_coefficients.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            names = [r["club"]] + [a for a in (r.get("aliases") or "").split(";") if a]
            rows.append({"club": r["club"], "assoc": r["assoc"], "base": float(r["base_2022_26"]),
                         "names": {norm(n) for n in names}})
    return rows


# ---------------------------------------------------------------- access list
def slots_for_rank(rank):
    """(Champions League, Europa League, Conference League) places for an association rank,
    default 2024-27-cycle access list (also used for 2027-28 until UEFA publishes changes).
    The domestic cup winner takes the first Europa League place (Conference League for ranks 34+)."""
    if rank <= 5:
        return 4, 2, 1
    if rank == 6:
        return 3, 2, 1
    if rank <= 12:
        return 2, 2, 1
    if rank <= 15:
        return 2, 1, 2
    if rank <= 33:
        return 1, 1, 2
    if rank <= 50:
        return 1, 0, 3
    return 1, 0, 2


def cl_entry_stage(rank, pos):
    """Champions League entry round for league position `pos` (1-based) before rebalancing."""
    direct = {1: 4, 2: 4, 3: 4, 4: 4, 5: 3, 6: 2}.get(rank, 1 if rank <= 10 else 0)
    if pos <= direct:
        return "League phase"
    if rank <= 9:
        return "Q3 (league path)"
    if pos >= 2:
        return "Q2 (league path)"
    if rank <= 14:
        return "Play-off (champions path)"
    if rank <= 24:
        return "Q2 (champions path)"
    return "Q1"


# ---------------------------------------------------------------- coefficient rules (Annex D)
def league_phase_bonus(comp, pos):
    """Bonus points for final league-phase position (1-36)."""
    top = {"UCL": 12.0, "UEL": 6.0, "UECL": 4.0}[comp]
    base = {"UCL": 6.0, "UEL": 0.0, "UECL": 0.0}[comp]
    step_late = {"UCL": 0.25, "UEL": 0.25, "UECL": 0.125}[comp]
    if pos <= 9:
        return top - 0.25 * (pos - 1)
    if pos <= 24:
        return top - 0.25 * 8 - step_late * (pos - 9)
    return base


KO_BONUS = {"UCL": 1.5, "UEL": 1.0, "UECL": 0.5}   # per round reached from the round of 16
