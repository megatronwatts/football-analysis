"""Betting markets, odds and settlement. Pure functions: no database, no network (tested on their own).

Play coins only. There are two markets, both decided by the score the worker reads from the scoreboard:
  result     Match result: home win / draw / away win, settled at full time.
  next_goal  Next goal: home scores next / away scores next / no more goals, settled by the next goal event,
             or at full time when there is none.
(The designs also show corner, free-kick and throw-in markets. The analysis does not detect those events,
so they cannot be settled and are not offered.)

Odds come from a plain model: each side is expected to score GOALS_PER_TEAM goals over 90 minutes, scaled to
the minutes left, and the final goal difference follows from that and the current score. The price is 1/probability
less a MARGIN, so the house edge is visible and fixed. The odds therefore move as the score and the clock move,
which is what drives the "odds changed" step when a bet is placed.
"""
import math
import re

GOALS_PER_TEAM = 1.3      # expected goals per side over 90 minutes in the model
MARGIN = 0.07
MIN_ODDS, MAX_ODDS = 1.05, 30.0
MAX_GOALS = 12

MARKETS = {
    "result": {"title": "Match result", "picks": {"home": "Home to win", "draw": "Draw", "away": "Away to win"}},
    "next_goal": {"title": "Next goal", "picks": {"home": "Home scores next", "none": "No more goals", "away": "Away scores next"}},
}


def parse_minute(minute, clock=None):
    """'64'' -> 64, '90+2'' -> 92, None -> None. Falls back to a clock such as '64:12'."""
    for v in (minute, clock):
        m = re.match(r"\s*(\d+)(?:\s*\+\s*(\d+))?", str(v or ""))
        if m:
            return int(m.group(1)) + int(m.group(2) or 0)
    return None


def _pmf(k, lam):
    return math.exp(-lam) * lam ** k / math.factorial(k)


def _price(p):
    if p <= 0:
        return MAX_ODDS
    return round(min(MAX_ODDS, max(MIN_ODDS, (1 - MARGIN) / p)), 2)


def probabilities(home, away, minute):
    """-> ({'result': {home, draw, away}, 'next_goal': {home, none, away}}) as probabilities."""
    left = max(0.0, 90.0 - (minute if minute is not None else 0)) / 90.0
    lam = GOALS_PER_TEAM * left
    lam = max(lam, 0.04)                                  # a late game is never priced as certain
    ph = [_pmf(k, lam) for k in range(MAX_GOALS + 1)]
    win = draw = lose = 0.0
    for gh, p1 in enumerate(ph):
        for ga, p2 in enumerate(ph):
            d = home - away + gh - ga
            if d > 0:
                win += p1 * p2
            elif d == 0:
                draw += p1 * p2
            else:
                lose += p1 * p2
    total = win + draw + lose
    none = math.exp(-2 * lam)
    return ({"home": win / total, "draw": draw / total, "away": lose / total},
            {"home": (1 - none) / 2, "none": none, "away": (1 - none) / 2})


def market_state(state):
    """What the worker's /state says about whether betting is possible: (open, reason, home, away, minute)."""
    if not state:
        return False, "The game is not connected right now.", 0, 0, None
    score = state.get("score") or [0, 0]
    home, away = int(score[0]), int(score[1])
    minute = parse_minute(state.get("minute"), state.get("clock"))
    if state.get("phase") == "full_time":
        return False, "The final whistle has gone.", home, away, minute
    if not state.get("stream_live"):
        return False, "No picture from the game right now.", home, away, minute
    if not state.get("analysis_active"):
        return False, "Betting opens when play resumes.", home, away, minute
    return True, "", home, away, minute


def markets(state):
    """The offer for one game right now: {market: {title, open, reason, options: [{pick, label, odds}]}}."""
    is_open, reason, home, away, minute = market_state(state)
    probs = probabilities(home, away, minute)
    out = {}
    for (key, meta), p in zip(MARKETS.items(), probs):
        out[key] = {"title": meta["title"], "open": is_open, "reason": reason,
                    "options": [{"pick": pick, "label": label, "odds": _price(p[pick])} for pick, label in meta["picks"].items()]}
    return out


def odds_for(state, market, pick):
    """Current price, or None when the market is closed or unknown."""
    m = markets(state).get(market)
    if not m or not m["open"]:
        return None
    return next((o["odds"] for o in m["options"] if o["pick"] == pick), None)


def goals_scored(state):
    sc = (state or {}).get("score") or [0, 0]
    return int(sc[0]) + int(sc[1])


def payout(stake, odds):
    """Total returned on a win (stake included): 1,000 at 1.85 returns 1,850."""
    return int(round(stake * odds))


def goal_sides(events):
    """The scoring side of each goal event, in order (score corrections are not goals)."""
    return [e.get("team") for e in (events or []) if e.get("event") == "goal" and e.get("team") in ("home", "away")]


def settle(bet, score, events, final):
    """Decide one bet. -> (status, note) with status 'won' | 'lost', or None when it cannot be decided yet.

    score: [home, away] now (final=False) or at the end (final=True); events: the worker's event list."""
    home, away = (int(score[0]), int(score[1])) if score else (0, 0)
    if bet["market"] == "result":
        if not final:
            return None
        actual = "home" if home > away else "away" if away > home else "draw"
        return ("won" if bet["pick"] == actual else "lost"), f"Final score {home}-{away}"
    if bet["market"] == "next_goal":
        sides = goal_sides(events)
        k = int(bet["goals_at_bet"])
        if len(sides) > k:
            actual = sides[k]
        elif home + away > k and not sides:            # no event list: fall back to the score alone
            actual = "home" if home > int((bet.get("score_at_bet") or "0-0").split("-")[0]) else "away"
        elif final:
            actual = "none"
        else:
            return None
        return ("won" if bet["pick"] == actual else "lost"), (f"{actual.capitalize()} scored next" if actual != "none" else "No more goals")
    return None


def tier(won):
    """Leaderboard tier from total play coins won."""
    return "Gold" if won >= 100_000 else "Silver" if won >= 20_000 else "Bronze"
