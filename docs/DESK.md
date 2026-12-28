# The desk: bettors and the risk officer (Phase 3 step 4)

Paper betting only. Nothing here claims an edge: every agent is measured by CLV and calibration against the market.

## Bettors
| Agent | Uses a view? | What it does | When it runs |
|---|---|---|---|
| `bettor_shopper` | no | best moneyline price among the 4 US books vs consensus fair probability (>= 1% and <= 8% edge) | after each morning snapshot (automatic) |
| `bettor_shopper_spread` | no | same, spreads, only prices AT the consensus line | same |
| `bettor_shopper_total` | no | same, totals, only prices AT the consensus line | same |
| `bettor_sharp` (+ `_spread`, `_total`) | no | best US-book price vs PINNACLE's de-vigged fair probability (HoopsAPI, same moment), >= 1% and <= 8% edge, spreads and totals only at Pinnacle's line | after the morning HoopsAPI snapshot (automatic) |
| `bettor_sides` | yes | acts only on a desk meeting that ended `approved`; bets the best moneyline price at the shifted probability | manually: `python scripts\run_desk.py --place` |
| `control_picks` | no | one FORCED pick per game: the least bad price among moneyline, spread and total; flat 10 pesos; a baseline, excluded from the gates | after each morning snapshot (automatic) |
| `control_coin` | no | pipeline check, flat 10 pesos, excluded from the gates | automatic |

Not built, on purpose: a "contrarian" bettor and a view-driven totals bettor. Our own test (decision 33) found no evidence
that fading market moves or reading totals beats the closing price, so there is nothing for them to act on. They can be
added when the value-add test (step 5) shows a reason.

## Risk officer (`risk.py`, plain rules)
It can only veto or shrink a stake, never enlarge one. Real bettors only (control bets bypass it).
1. Kill switch: no new bets while bankroll < 80% of the start.
2. Never hold both sides of the same market of one game.
3. Open stakes on one game (all agents, all markets) <= 3% of bankroll.
4. Open stakes overall <= 10% of bankroll.
Per-bet (2%) and per-day (5%) caps stay in `kelly.py`. Numbers: `config/oddsapi.yaml`, `risk:` block (initial, untuned).

## Honest expectations
- With a zero shift the books' margin makes every bet negative, so `bettor_sides` will rarely bet.
- The shopper family bets only on stale or off-market prices. CLV for the shopper family is mostly a price effect; report it
  separately from any model-based agent before using it for a gate decision.
- Same-line shopping only: comparing prices across different lines needs a points-to-probability model, which we do not have.

## Value-add test (step 5): `python scripts\agent_report.py`
Read-only. Thresholds in `config/gates.yaml`.
- Per bettor: graded bets, ROI, average CLV with a bootstrap 95% interval, and a verdict. An agent is judged only after
  300 graded bets; before that the verdict says "not enough data". A verdict of "SWITCH OFF recommended" needs average CLV
  below zero with an interval that excludes zero. Nothing switches itself off: a person edits the config.
- The desk: on finished games, the log loss of the shifted probability vs the market's, paired on the same games.
- Gate checklist: graded bets, CLV, calibration slope (logistic recalibration, point estimate 0.8 to 1.2 and interval
  containing 1.0), leakage tests. Profit with negative CLV triggers a warning.
Deferred: the "blind-spot penalty" (higher edge threshold and smaller stakes for games with data-quality warnings) is not
built; it needs evidence of which blind spots matter, which the first weeks of data will show.

## Gates (changed 2026-12-26, user's decision)
- Private Telegram: 100 graded real bets (was 300), positive average CLV, calibration, no leakage failures.
- Any real money: stays at 300. CLV has low variance per bet (about 4 percentage points, so 100 bets give a standard error
  near 0.4 points), but profit is nearly pure noise at 100 bets and the calibration slope needs more data.
- `control_picks` bets do not count toward either gate: they are forced and pay the margin by design.
