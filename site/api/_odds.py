"""Betting markets, odds and settlement. Pure functions: no database, no network (tested on their own).

Decided by the score the worker reads from the scoreboard:
  result     Match result: home win / draw / away win, settled at full time.
  next_goal  Next goal: home scores next / away scores next / no more goals, settled by the next goal event,
             or at full time when there is none.
Decided by the set pieces the worker finds (gpu/set_pieces.py), up to the end of normal time:
  next_corner, next_throw_in, next_free_kick    home takes the next one / no more / away takes the next one.
These three are only offered while the worker says it can find them and none is going on, and they are never guessed: when
the worker is not certain what happened or whose it was, or when it happened within GRACE_S of the bet, the bet is refunded.

Odds come from a plain model: each side is expected to score GOALS_PER_TEAM goals over 90 minutes, scaled to
the minutes left, and the final goal difference follows from that and the current score. The price is 1/probability
less a MARGIN, so the house edge is visible and fixed. The odds therefore move as the score and the clock move,
which is what drives the "odds changed" step when a bet is placed.
"""
import json
import math
import re

GOALS_PER_TEAM = 1.3      # expected goals per side over 90 minutes in the model
MARGIN = 0.07
MIN_ODDS, MAX_ODDS = 1.05, 30.0
MAX_GOALS = 12

MARKETS = {
    "result": {"title": "Match result", "picks": {"home": "Home to win", "draw": "Draw", "away": "Away to win"}},
    "next_goal": {"title": "Next goal", "picks": {"home": "Home scores next", "none": "No more goals", "away": "Away scores next"}},
    "next_corner": {"title": "Next corner kick", "picks": {"home": "Home takes the next corner", "none": "No more corners", "away": "Away takes the next corner"}},
    "next_throw_in": {"title": "Next throw-in", "picks": {"home": "Home takes the next throw-in", "none": "No more throw-ins", "away": "Away takes the next throw-in"}},
    "next_free_kick": {"title": "Next free kick", "picks": {"home": "Home takes the next free kick", "none": "No more free kicks", "away": "Away takes the next free kick"}},
}
# market -> (the worker's event, what it is called, how many both sides together get in 90 minutes in the model)
PIECES = {"next_corner": ("corner", "corner", 6.0), "next_throw_in": ("throw_in", "throw-in", 3.5), "next_free_kick": ("free_kick", "free kick", 2.5)}
GRACE_S = 5.0             # a set piece this soon after the bet was already on its way
PIECES_CLOSE_MINUTE = 85  # the last minutes cannot be priced fairly (added time is unknown)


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


def piece_probabilities(per_match, minute):
    """Each side is as likely as the other; 'none' by the end of normal time (about four added minutes included)."""
    none = math.exp(-per_match * max(0.0, 94.0 - (minute or 0)) / 90.0)
    return {"home": (1 - none) / 2, "none": none, "away": (1 - none) / 2}


def piece_state(state, market):
    """(offered at all, open now, why not)"""
    sp = (state or {}).get("set_pieces") or {}
    if PIECES[market][0] not in (sp.get("markets") or []):
        return False, False, ""
    is_open, reason, _, _, minute = market_state(state)
    if not is_open:
        return True, False, reason
    if minute is None or minute >= PIECES_CLOSE_MINUTE or (state.get("period") or 0) > 2:
        return True, False, "This market closes near the end of normal time."
    if sp.get("busy") or sp.get("waiting") is not None:
        return True, False, "Betting opens when play resumes."
    return True, True, ""


def markets(state, only=None):
    """The offer for one game right now: {market: {title, open, reason, options: [{pick, label, odds}]}}."""
    is_open, reason, home, away, minute = market_state(state)
    probs = probabilities(home, away, minute)
    out = {}
    for key, p in zip(("result", "next_goal"), probs):
        meta = MARKETS[key]
        out[key] = {"title": meta["title"], "open": is_open, "reason": reason,
                    "options": [{"pick": pick, "label": label, "odds": _price(p[pick])} for pick, label in meta["picks"].items()]}
    for key, (_, _, per_match) in PIECES.items():
        offered, open_now, why = piece_state(state, key)
        if offered:
            p = piece_probabilities(per_match, minute)
            out[key] = {"title": MARKETS[key]["title"], "open": open_now, "reason": why,
                        "options": [{"pick": k, "label": label, "odds": _price(p[k])} for k, label in MARKETS[key]["picks"].items()]}
    return {k: m for k, m in out.items() if only is None or k in only}


def mark(state, market):
    """Kept with a set-piece bet: the worker's own clock when it was placed. None for the other markets."""
    sp = (state or {}).get("set_pieces") or {}
    return json.dumps({"run": sp.get("run"), "t": sp.get("now", 0)}) if market in PIECES else None


def odds_for(state, market, pick, only=None):
    """Current price, or None when the market is closed or unknown."""
    m = markets(state, only).get(market)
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


def settle_piece(bet, events, final, sp):
    """A set-piece bet, from the worker's event list and its `set_pieces` block (see gpu/worker.py)."""
    kind, name, _ = PIECES[bet["market"]]
    try:
        at = json.loads(bet.get("mark") or "")
        run, t0 = at["run"], float(at["t"])
    except (ValueError, KeyError, TypeError):
        return "void", "The details of this bet were incomplete."
    if not sp:
        return ("void", f"The {name}s of this game could not be followed.") if final else None
    if sp.get("run") != run:
        return "void", "The analysis restarted during the game."
    later = sorted((e for e in events or [] if isinstance(e.get("time"), (int, float)) and e["time"] >= t0), key=lambda e: e["time"])
    end = next((e["time"] for e in later if e.get("event") == "full_time" or (e.get("event") == "period_end" and (e.get("period") or 0) >= 2)
                or (e.get("event") == "period_start" and (e.get("period") or 0) >= 3)), None)
    hit = next((e for e in later if (end is None or e["time"] < end) and (e.get("event") == kind or kind in (e.get("maybe") or []))), None)
    waiting = sp.get("waiting")                         # the list is incomplete from this moment on
    upto = hit["time"] if hit else end
    if waiting is not None and (upto is None or waiting < upto):
        return ("void", f"It was not clear who took the next {name}.") if final else None
    if hit:
        if hit["time"] < t0 + GRACE_S:
            return "void", f"A {name} was already being given when you placed this bet." if hit.get("event") == kind else "Play stopped just as you placed this bet."
        if hit.get("event") != kind or kind in (hit.get("maybe") or []) or hit.get("team") not in ("home", "away"):
            return "void", f"It was not clear who took the next {name}."
        who = hit["team"]
        return ("won" if bet["pick"] == who else "lost"), f"{who.capitalize()} took the next {name}"
    if end is not None:
        return ("won" if bet["pick"] == "none" else "lost"), f"No more {name}s"
    return ("void", "The game stopped before normal time was over.") if final else None


def settle(bet, score, events, final, sp=None):
    """Decide one bet. -> (status, note) with status 'won' | 'lost' | 'void' (refund), or None when it cannot be decided yet.

    score: [home, away] now (final=False) or at the end (final=True); events: the worker's event list."""
    if bet["market"] in PIECES:
        return settle_piece(bet, events, final, sp)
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
