# Europe 2027-28 predictor

Follows the top division of all 55 UEFA associations plus the Champions League, Europa League and
Conference League. Every week it pulls the new results, updates one Europe-wide team rating, simulates
the rest of 2026-27 thousands of times and predicts:

* **2027-28 qualification:** the chance each club starts in the UCL (league phase or qualifying), the UEL or the UECL.
  This uses the access list (places per country from the 2021-26 ranking), cup-winner pass-down,
  European Performance Spots and title-holder rebalancing.
* **Coefficients:** the 2026-27 country coefficients and who gets the two extra UCL places (EPS) in 2027-28;
  the projected 2022-27 five-year ranking and the places it gives in 2028-29; projected club coefficients
  and the 2027-28 UCL pot chances.
* **Leagues:** final-position chances, title odds and projected points for all 54 leagues (Liechtenstein has no league).
* **Europe 2026-27:** chances to reach the final and to win each competition.
* **Matches:** home/draw/away chances and the most likely score for the next 8 days.

The output is one phone-friendly page (`site/index.html`).

## Set it up so it runs by itself every week (GitHub, free)

1. Get a free API key at <https://dashboard.api-football.com> (free plan: 100 requests/day, every league).
2. On GitHub, create a new repository and upload this folder's contents, including the hidden `.github` folder.
3. Go to **Settings → Secrets and variables → Actions → New repository secret**. Name it `API_FOOTBALL_KEY` and paste the key.
4. Go to **Settings → Pages → Source** and choose **GitHub Actions**.
5. Go to **Actions → Weekly predictions → Run workflow**:
   * Day 1: run it with mode **warmup**. This downloads 2025-26 results once, so ratings start from last season's form.
   * Day 2: run it with mode **update**. Your page goes live at `https://<you>.github.io/<repo>/`.
6. After that it runs by itself every Tuesday morning. Each run uses about 58 API requests and takes about 10 minutes.

## Run it on your own computer

```bash
pip install numpy
export API_FOOTBALL_KEY=your_key      # Windows: set API_FOOTBALL_KEY=your_key
python -m predictor warmup            # once (needs a second day if the quota runs out)
python -m predictor update            # each week, then open site/index.html
python -m predictor predict           # re-simulate without downloading (for example after editing overrides)
python -m predictor demo              # fictional data, no key needed -> site/demo.html
```

Use `--sims 20000` for smoother percentages. 5000 runs take about 30 seconds.

## Things you can correct by hand (`predictor/data/overrides.json`)

* `cup_winners`: once a domestic cup final is played, enter the winner, e.g. `"ENG": "Chelsea"`.
  Until then, cups are simulated from team strength.
* `point_deductions`: e.g. `"ITA": {"Juventus": 10}`.
* `team_association`: clubs playing in Europe that are not in a top division you follow.
* `league_ids`: forces the right API-Football league if auto-discovery picks a wrong one. Check the first run's log for `!` lines.

`predictor/data/club_base_coefficients.csv` holds the 2022-23 to 2025-26 club coefficient totals. Only the top 25 clubs
are included. Paste more rows from UEFA's club ranking to make the pot predictions sharper.
`predictor/data/associations.json` holds the 2027-28 ranking, the season coefficients and the league formats
(championship splits). Check the `split` entries each season.

## How the model works

* **Ratings.** All clubs share one Elo scale. Each league starts from a base set by its UEFA coefficient. The top
  clubs get a bump based on their club coefficient. With warm-up, 2025-26 results are processed and then
  regressed 25% toward the base. Every result moves ratings, weighted by goal difference. A European result also
  shifts the rest of that club's league slightly, so cross-border results move whole leagues.
* **Scores.** Goals are Poisson-distributed, with expected goals set by the rating gap and the league's own
  scoring rate. Each simulated season adds random rating noise to reflect uncertainty.
* **Season simulation.** Remaining league fixtures are simulated, including championship splits (with halved
  points where a league uses them). European league phases are completed, then knockout brackets are drawn and
  played as two-legged ties.
* **Coefficient points** follow UEFA Annex D: 2/1 points per win/draw (half in qualifying), the league-phase position
  bonus table, and knockout bonuses (1.5/1/0.5 per round from the round of 16).

### Known simplifications

Head-to-head tiebreakers, domestic European play-offs (Netherlands, Belgium, Denmark, etc.), the cap of five UCL clubs
per country, and exact knockout bracket paths are approximated. The 2027-28 access list is assumed to match the 2024-27
cycle until UEFA publishes its 2027-30 regulations.
