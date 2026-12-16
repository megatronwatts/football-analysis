"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Avatar } from "@/components/bits";
import { Modal } from "@/components/Modal";
import { SplitBar } from "@/components/SplitBar";
import { api, ApiError } from "@/lib/api";
import { ago, coins } from "@/lib/format";
import { cue } from "@/lib/feedback";
import type { Activity, Bet, GameDetail, LiveState, Market, Markets, Totals } from "@/lib/types";
import { walletChanged } from "@/lib/useWallet";

const CHIPS = [100, 200, 500, 1000, 5000, 10000, 20000, 50000];
const COLS = ["Home", "Draw / No goal", "Away"];
const ORDER: Record<Market, string[]> = { result: ["home", "draw", "away"], next_goal: ["home", "none", "away"] };

type Slip = { market: Market; pick: string; odds: number };
type Phase = "edit" | "placing" | "changed" | "short" | "closed";

export default function GamePage() {
  const { id } = useParams<{ id: string }>();
  const [game, setGame] = useState<GameDetail | null>(null);
  const [markets, setMarkets] = useState<Markets | null>(null);
  const [state, setState] = useState<LiveState | null>(null);
  const [totals, setTotals] = useState<Totals | null>(null);
  const [activity, setActivity] = useState<Activity | null>(null);
  const [problem, setProblem] = useState("");
  const [slip, setSlip] = useState<Slip | null>(null);
  const [stake, setStake] = useState("1000");
  const [phase, setPhase] = useState<Phase>("edit");
  const [newOdds, setNewOdds] = useState(0);
  const [info, setInfo] = useState("");
  const [placed, setPlaced] = useState<Bet | null>(null);
  const [result, setResult] = useState<Bet | null>(null);
  const [videoUrl, setVideoUrl] = useState("");
  const knownOpen = useRef<Set<string>>(new Set());

  // The game: who is streaming, the view URLs for the picture, my open bets, the balance. Renewed every few seconds.
  const loadGame = useCallback(async () => {
    try {
      const g = await api<GameDetail>(`/api/games/${encodeURIComponent(id)}`);
      setGame(g);
      setMarkets(g.markets);
      setProblem("");
      const now = new Set(g.my_open.map((b) => b.id));
      // a bet I had open is gone from the open list: it settled while I was watching
      for (const old of knownOpen.current) {
        if (!now.has(old)) {
          api<Bet>(`/api/bets/${old}`).then((b) => {
            if (b.status === "won" || b.status === "lost") { setResult(b); cue(b.status); }
            walletChanged(); window.dispatchEvent(new Event("fb:notes"));
          }).catch(() => {});
        }
      }
      knownOpen.current = now;
    } catch (e) {
      setProblem(e instanceof ApiError && e.status === 404 ? "missing" : (e as Error).message);
    }
  }, [id]);

  useEffect(() => { loadGame(); const t = setInterval(loadGame, 6000); return () => clearInterval(t); }, [loadGame]);

  // The prices move with the score and the clock, so they are re-read often.
  useEffect(() => {
    if (!game?.live) return;
    const t = setInterval(() => {
      api<{ markets: Markets }>(`/api/games/${encodeURIComponent(id)}/markets`).then((m) => setMarkets(m.markets)).catch(() => {});
    }, 3000);
    return () => clearInterval(t);
  }, [id, game?.live]);

  useEffect(() => {
    const load = () => api<Activity>(`/api/games/${encodeURIComponent(id)}/activity`).then(setActivity).catch(() => {});
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [id]);

  // The picture and the live numbers come straight from the worker (the URLs carry a short-lived view pass).
  const stateUrl = game?.state_url ?? "";
  const summaryUrl = game?.summary_url ?? "";
  const streamUrl = game?.stream_url ?? "";
  useEffect(() => {
    if (!stateUrl) return;
    let stop = false;
    const tick = () => fetch(stateUrl).then((r) => (r.ok ? r.json() : null)).then((s) => { if (!stop && s) setState(s); }).catch(() => {});
    tick();
    const t = setInterval(tick, 2000);
    return () => { stop = true; clearInterval(t); };
  }, [stateUrl]);
  useEffect(() => {
    if (!summaryUrl) return;
    let stop = false;
    const tick = () => fetch(summaryUrl).then((r) => (r.ok ? r.json() : null)).then((s) => { if (!stop && s) setTotals(s.stats ?? null); }).catch(() => {});
    tick();
    const t = setInterval(tick, 10_000);
    return () => { stop = true; clearInterval(t); };
  }, [summaryUrl]);
  useEffect(() => {
    setVideoUrl((old) => (!streamUrl ? "" : old.split("?")[0] === streamUrl.split("?")[0] ? old : streamUrl));
  }, [streamUrl]);

  const amount = Math.floor(Number(stake) || 0);
  const validAmount = !!game && amount >= game.min_stake && amount <= game.max_stake;
  const potential = slip ? Math.round(amount * slip.odds) : 0;
  const slipOffer = slip && markets ? markets[slip.market] : null;
  const closed = !!slipOffer && !slipOffer.open;

  const choose = (market: Market, pick: string, odds: number) => {
    if (slip?.market === market && slip.pick === pick) return setSlip(null);
    setSlip({ market, pick, odds }); setPhase("edit"); setInfo("");
  };

  const send = async (price: number) => {
    if (!slip) return;
    setPhase("placing");
    try {
      const r = await api<{ bet: Bet; balance: number }>(`/api/games/${encodeURIComponent(id)}/bets`, {
        method: "POST", body: { market: slip.market, pick: slip.pick, stake: amount, odds: price },
      });
      cue("placed");
      setPlaced(r.bet); setSlip(null); setPhase("edit");
      setTimeout(() => setPlaced(null), 6000);
      walletChanged(); loadGame();
    } catch (e) {
      const err = e as ApiError;
      cue("error");
      if (err.code === "odds_changed") { setNewOdds(Number(err.data.odds)); setPhase("changed"); }
      else if (err.code === "insufficient_balance") setPhase("short");
      else if (err.code === "market_closed") setPhase("closed");
      else { setInfo(err.message); setPhase("edit"); }
    }
  };

  const acceptNewOdds = () => { if (slip) { setSlip({ ...slip, odds: newOdds }); send(newOdds); } };

  if (problem === "missing") {
    return (
      <div className="stack"><h1>Game not found</h1><p className="muted">This game does not exist any more.</p>
        <Link className="btn" href="/games">Browse Games</Link></div>
    );
  }
  if (!game) return problem ? <p className="error" role="alert">{problem}</p> : <div className="spinner" aria-label="Loading" />;

  const sc = state?.score ?? game.score;
  const momentum = typeof state?.stats?.momentum === "number" ? state.stats.momentum : null;
  const chance = state?.analysis_active && state.shot_likelihood != null && state.possession ? state.shot_likelihood * 100 : null;
  const poss = totals?.possession_pct;

  return (
    <div className="bet-view">
      {placed && (
        <div className="toast" role="status">
          <b>✓ Bet Placed</b>
          <span>🪙 {coins(placed.stake)} on {placed.pick_label}. Potential return 🪙 {coins(placed.potential)}.</span>
        </div>
      )}
      <div className="live-main">
        <section className="card">
          <div className="row between wrap">
            <h2>Game Feed <span className={`pill ${game.live && state?.stream_live ? "ok dot" : ""}`}>
              {!game.live ? "Offline" : state?.stream_live ? "LIVE" : "Connecting…"}</span></h2>
            <span className="muted">{game.game} · {game.name} · @{game.streamer}</span>
          </div>
          <div className="video">
            {videoUrl ? (
              // eslint-disable-next-line @next/next/no-img-element -- an MJPEG stream
              <img src={videoUrl} alt="Live game video" onError={() => { setVideoUrl(""); setTimeout(() => setVideoUrl(streamUrl), 3000); }} />
            ) : <p>{game.live ? "Waiting for the picture…" : "This game is not live right now."}</p>}
          </div>
        </section>

        <section className="card">
          <div className="row between"><h2>Players</h2><span className="muted">Home vs Away</span></div>
          <div className="scoreboard">
            <span className="side home-side row"><Avatar name={game.streamer} size={40} /></span>
            <b>{sc[0]}</b>
            <span className="clock"><i>—</i>{state?.minute || state?.clock || game.minute || "–"}</span>
            <b>{sc[1]}</b>
            <span className="side away-side">Away</span>
          </div>
          <p className="muted center small-text">@{game.streamer} streams this game</p>
          <SplitBar icon="⚽" label="Possession" home={poss?.home ?? null} away={poss?.away ?? null} />
          <SplitBar icon="🚀" label="Momentum" home={momentum === null ? null : (momentum + 1) * 50} away={momentum === null ? null : (1 - momentum) * 50} />
          <SplitBar icon="🎯" label="Likely to Score" home={chance !== null && state?.possession === "home" ? chance : null}
            away={chance !== null && state?.possession === "away" ? chance : null} />
        </section>
      </div>

      <div className="live-side">
        <section className="card">
          <div className="row between wrap">
            <h2>Live Bet Options <span className="muted">(Markets)</span></h2>
            <span className="muted small-text">Balance 🪙 {coins(game.balance)}</span>
          </div>
          {!game.live && <p className="notice">This game is not live, so betting is closed. <Link className="link" href="/games">Browse live games</Link></p>}
          {game.own && game.live && <p className="notice">This is your own stream. You can watch it, but you can&apos;t bet on it.</p>}
          <div className="market-head" aria-hidden="true">{COLS.map((c) => <span key={c}>{c}</span>)}</div>
          {markets && (Object.keys(markets) as Market[]).map((key) => {
            const m = markets[key];
            const byPick = Object.fromEntries(m.options.map((o) => [o.pick, o]));
            const here = slip?.market === key;
            return (
              <div key={key} className={`market ${here ? "active" : ""} ${m.open ? "" : "shut"}`}>
                <div className="market-row">
                  <span>{m.title}</span>
                  <div className="odds-row">
                    {ORDER[key].map((p) => {
                      const o = byPick[p];
                      return (
                        <button key={p} type="button" className={`odds ${here && slip?.pick === p ? "sel" : ""}`}
                          disabled={!m.open || game.own} aria-pressed={here && slip?.pick === p}
                          aria-label={`${m.title}: ${o.label}, odds ${o.odds.toFixed(2)}`}
                          onClick={() => choose(key, p, o.odds)}>{o.odds.toFixed(2)}</button>
                      );
                    })}
                  </div>
                </div>

                {here && slip && (
                  <div className="slip">
                    <div className="row between">
                      <span><b>{m.title}</b> · {byPick[slip.pick].label} @ <b className="slip-odds">{slip.odds.toFixed(2)}</b></span>
                      <button className="link muted" aria-label="Close bet slip" onClick={() => setSlip(null)}>✕</button>
                    </div>

                    {(closed || phase === "closed") ? (
                      <div className="slip-msg">
                        <span aria-hidden="true">🔒</span><b>Market closed</b>
                        <p className="muted small-text">{slipOffer?.reason || "Betting on this market has closed."} New markets open as the game continues.</p>
                      </div>
                    ) : phase === "changed" ? (
                      <div className="slip-msg warn">
                        <span aria-hidden="true">⚠</span><b>Odds Changed</b>
                        <p><s>{slip.odds.toFixed(2)}</s> → <b>{newOdds.toFixed(2)}</b></p>
                        <p className="muted small-text">Your 🪙 {coins(amount)} now returns 🪙 {coins(Math.round(amount * newOdds))} if {byPick[slip.pick].label.toLowerCase()}.</p>
                        <div className="row"><button className="btn block" onClick={() => { setPhase("edit"); setSlip(null); }}>Decline</button>
                          <button className="btn primary block" onClick={acceptNewOdds}>Accept New Odds</button></div>
                      </div>
                    ) : phase === "short" ? (
                      <div className="slip-msg bad">
                        <span aria-hidden="true">⚠</span><b>Insufficient Balance</b>
                        <p className="muted small-text">Your wallet has 🪙 {coins(game.balance)} but your stake is 🪙 {coins(amount)}. Get more play coins to continue.</p>
                        <Link className="btn primary block" href="/wallet">Get Play Coins</Link>
                        <button className="link" onClick={() => setPhase("edit")}>Change stake</button>
                      </div>
                    ) : (
                      <>
                        <label className="sr-only" htmlFor="stake">Stake in play coins</label>
                        <div className="with-action">
                          <input id="stake" inputMode="numeric" value={stake} placeholder="Enter stake"
                            onChange={(e) => setStake(e.target.value.replace(/[^0-9]/g, ""))} />
                          <span className="suffix" aria-hidden="true">🪙</span>
                        </div>
                        <div className="row between small-text"><span className="muted">Potential Winnings</span><b className="won-text">🪙 {coins(potential)}</b></div>
                        <div className="chip-grid">
                          {CHIPS.map((c) => <button key={c} type="button" className="chip-amt" onClick={() => setStake(String(c))}>{coins(c)}</button>)}
                        </div>
                        {info && <p className="error small-text" role="alert">{info}</p>}
                        {!validAmount && stake !== "" && <p className="muted small-text">Stakes run from {coins(game.min_stake)} to {coins(game.max_stake)}.</p>}
                        <button className="btn primary block" disabled={!validAmount || phase === "placing"} onClick={() => send(slip.odds)}>
                          {phase === "placing" ? "Placing Your Bet…" : "Place Bet"}
                        </button>
                      </>
                    )}
                  </div>
                )}
                {!m.open && game.live && !here && <small className="muted">{m.reason}</small>}
              </div>
            );
          })}
          <p className="muted small-text">Odds move with the score and the clock. Play coins only: no real money is used.</p>
        </section>

        {game.my_open.length > 0 && (
          <section className="card">
            <h2>Your open bets</h2>
            <ul className="plain">
              {game.my_open.map((b) => (
                <li key={b.id} className="row between"><span>{b.market_title}: {b.pick_label} @ {b.odds.toFixed(2)}</span><b>🪙 {coins(b.stake)}</b></li>
              ))}
            </ul>
            <Link className="link" href="/bets">See all my bets</Link>
          </section>
        )}

        <section className="card">
          <h2>Betting Activity</h2>
          <dl className="stats">
            <div><dd>🪙 {coins(activity?.wagered ?? 0)}</dd><dt>Wagered</dt></div>
            <div><dd>{coins(activity?.bets ?? 0)}</dd><dt>Bets</dt></div>
            <div><dd>{coins(activity?.bettors ?? 0)}</dd><dt>Bettors</dt></div>
          </dl>
          <ul className="feed">
            {activity?.recent.length ? activity.recent.map((r, i) => (
              <li key={i}><span><Avatar name={r.username} size={22} /></span>
                <span><b>@{r.username}</b> just placed 🪙 {coins(r.stake)} on {r.pick_label.toLowerCase()} <small className="muted">{ago(r.placed_at)}</small></span></li>
            )) : <li className="muted">No bets on this game yet.</li>}
          </ul>
        </section>
      </div>

      {result && (
        <Modal title={result.status === "won" ? "You Won!" : "Better Luck Next Time"} onClose={() => setResult(null)}>
          <div className="center">
            <div className="hero-icon big" aria-hidden="true">{result.status === "won" ? "🏆" : "💸"}</div>
            <p className={`big-number ${result.status === "won" ? "won-text" : "lost-text"}`}>
              🪙 {result.status === "won" ? `+${coins(result.payout)}` : `−${coins(result.stake)}`}
            </p>
            <p className="muted">{result.status === "won" ? `${result.pick_label}: your return has been added to your wallet.` : `Unfortunately ${result.pick_label.toLowerCase()} did not come in.`}</p>
          </div>
          {result.status === "won"
            ? <Link className="btn primary block" href="/bets" onClick={() => setResult(null)}>View My Bets</Link>
            : <button className="btn primary block" onClick={() => setResult(null)}>Bet Again</button>}
        </Modal>
      )}
    </div>
  );
}
