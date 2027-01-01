"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { BOX } from "@/components/Logo";
import { Modal } from "@/components/Modal";
import { Pitch } from "@/components/Pitch";
import { SplitBar } from "@/components/SplitBar";
import { ReactionLayer, Chat } from "@/components/Social";
import { ShareLink } from "@/components/ShareLink";
import { Totals } from "@/components/Totals";
import { api } from "@/lib/api";
import { duration, eventLabel, num, PERIOD, shown, teamName, when } from "@/lib/format";
import { money } from "@/lib/money";
import { useLive } from "@/lib/useLive";
import { useMoney } from "@/lib/money";
import type { Activity, MatchRow, Prefs, Shape, StreamStats, StreamSummary } from "@/lib/types";

const ZONE = { defensive_third: "Own third", middle_third: "Middle third", final_third: "Final third" };
const SHAPE: [string, keyof Shape][] = [
  ["Defensive line height", "line_height"], ["Block height", "block_height"], ["Length", "length"],
  ["Width", "width"], ["Compactness", "compactness"],
];

export default function Live() {
  const { id } = useParams<{ id: string }>();
  const { session, state, totals, problem } = useLive(id);
  const [video, setVideo] = useState(true);
  const [videoUrl, setVideoUrl] = useState("");
  const [ending, setEnding] = useState<"" | "confirm" | "working" | "ended">("");
  const [endError, setEndError] = useState("");
  const [finalScore, setFinalScore] = useState("");
  const [saved, setSaved] = useState<boolean | null>(null);
  const [history, setHistory] = useState<MatchRow[] | null>(null);

  const [summary, setSummary] = useState<StreamSummary | null>(null);
  const [activity, setActivity] = useState<Activity | null>(null);
  const [link, setLink] = useState("");
  const { cur, naira } = useMoney();

  useEffect(() => {
    const load = () => api<Activity>(`/api/games/${encodeURIComponent(id)}/activity?currency=${cur}`).then(setActivity).catch(() => {});
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [id, cur]);
  useEffect(() => {
    Promise.all([api<Prefs>("/api/me/prefs"), api<StreamStats>("/api/me/streaming")]).then(([p, s]) =>
      setLink(`${window.location.origin}/games/${encodeURIComponent(id)}${p.visibility === "invite" ? `?invite=${s.invite}` : ""}`)).catch(() => {});
  }, [id]);

  const ready = session?.status === "ready";
  const streamUrl = ready ? session.stream_url ?? "" : "";

  // Keep the running video stream when only the view pass changes; restart it if it dropped.
  useEffect(() => {
    setVideoUrl((old) => (!streamUrl ? "" : old.split("?")[0] === streamUrl.split("?")[0] ? old : streamUrl));
  }, [streamUrl]);

  useEffect(() => {
    api<MatchRow[]>(`/api/devices/${encodeURIComponent(id)}/matches`).then(setHistory).catch(() => setHistory([]));
  }, [id]);

  const stop = async () => {
    setEndError("");
    setFinalScore(state?.score ? `${state.score[0]} – ${state.score[1]}` : "");
    setEnding("working");
    try {
      const r = await api<{ saved?: boolean; summary?: StreamSummary | null }>(`/api/devices/${encodeURIComponent(id)}/stop`, { method: "POST" });
      setSaved(!!r.saved);
      setSummary(r.summary ?? null);
      setEnding("ended");
    } catch (err) {
      setEndError((err as Error).message);
      setEnding("confirm");
    }
  };

  if (problem === "not-yours") {
    return (
      <div className="stack">
        <h1>Not on your account</h1>
        <p className="muted">This {BOX} is not registered to you.</p>
        <Link className="btn" href="/devices">My {BOX}es</Link>
      </div>
    );
  }

  const live = !!state?.stream_live;
  const active = !!state?.analysis_active;
  const stats = state?.stats ?? null;
  const status = problem === "unreachable" ? "Server not answering, retrying…"
    : !session ? "Connecting…"
      : session.status === "starting" ? "Analysis server starting… (1–3 min)"
        : session.status !== "ready" ? `Offline · plug in the ${BOX} and switch on the console`
          : !state ? "Connecting…"
            : !live ? "Box connected, no picture right now"
              : active ? "LIVE · play on" : `LIVE · ${(state.phase ?? "").replace(/_/g, " ")}`;

  const possession = totals?.possession_pct;
  const momentum = typeof stats?.momentum === "number" ? stats.momentum : null;
  const chance = active && state?.shot_likelihood != null && state.possession ? state.shot_likelihood * 100 : null;

  return (
    <div className="live-view">
      {ending === "confirm" && (
        <Modal title="End Stream" onClose={() => setEnding("")}>
          <div className="center"><h3>End Your Stream?</h3>
            <p className="muted">Any bets still open on this session will be settled based on the final result shown on screen. Bets that cannot be decided are refunded.</p></div>
          {endError && <p className="error" role="alert">{endError}</p>}
          <div className="row"><button className="btn block" onClick={() => setEnding("")}>Keep Streaming</button>
            <button className="btn primary block" onClick={stop}>Yes, End Stream</button></div>
        </Modal>
      )}
      {ending === "working" && (
        <Modal title="Ending stream" onClose={() => {}} dismissible={false}>
          <div className="spinner" aria-label="Stopping" />
          <p className="muted center">Stopping the analysis server…</p>
        </Modal>
      )}
      {ending === "ended" && (
        <Modal title="End Stream" onClose={() => setEnding("")}>
          <h3 className="center">Stream Ended</h3>
          <dl className="facts boxed">
            {summary && <><div><dt>Duration</dt><dd>{duration(summary.duration)}</dd></div>
              <div><dt>Peak Viewers</dt><dd>{summary.peak_viewers.toLocaleString("en-US")}</dd></div>
              <div><dt>Total Wagered</dt><dd>{money((naira ? summary.cash : summary.play).wagered, cur)}</dd></div></>}
            <div><dt>{BOX}</dt><dd>{session?.name ?? id}</dd></div>
            {finalScore && <div><dt>Score when it ended</dt><dd>{finalScore}</dd></div>}
          </dl>
          <p className="muted">
            {saved ? "The match was saved. Find it under Games."
              : "The analysis server is stopped. No match was saved: nothing had been analysed yet."}
          </p>
          <Link className="btn primary block" href="/dashboard">Done</Link>
        </Modal>
      )}
      <div className="live-main">
        <section className="card">
          <div className="row between wrap">
            <h2>Game Feed {live && !!activity?.viewers && <span className="pill small">{activity.viewers} watching</span>}</h2>
            <span className={`pill ${live && !problem ? "ok dot" : ""}`} role="status">{status}</span>
            <label className="check inline">
              <input type="checkbox" checked={video} onChange={(e) => setVideo(e.target.checked)} /> Video
            </label>
          </div>
          <div className="video">
            {video && videoUrl ? (
              // eslint-disable-next-line @next/next/no-img-element -- an MJPEG stream, not a picture
              <img src={videoUrl} alt="Live match video"
                onError={() => { setVideoUrl(""); setTimeout(() => setVideoUrl(streamUrl), 3000); }} />
            ) : (
              <p>{video ? "The picture shows here while your box is streaming." : "Video is off."}</p>
            )}
            {activity?.reactions_on && <ReactionLayer counts={activity.reactions} />}
          </div>
          {ready && <button className="btn small" onClick={() => setEnding("confirm")}>End Stream</button>}
        </section>

        {session?.live && link && <section className="card"><ShareLink url={link} text="Watch my game live on FastBet" /></section>}

        <section className="card">
          <div className="row between wrap">
            <h2>Match</h2>
            <span className="muted">{session?.name}</span>
          </div>
          <div className="scoreboard">
            <span className="side home-side" title={state?.home_team?.name ?? undefined}>{state?.home_team?.code ?? "Home"}</span>
            <b>{state?.score?.[0] ?? "–"}</b>
            <span className="clock">
              <i>—</i>
              {state?.minute || state?.clock || "–"}
              <small>{PERIOD[state?.period_name ?? ""] ?? ""}</small>
            </span>
            <b>{state?.score?.[1] ?? "–"}</b>
            <span className="side away-side" title={state?.away_team?.name ?? undefined}>{state?.away_team?.code ?? "Away"}</span>
          </div>
          <SplitBar icon="⚽" label="Possession" home={possession?.home ?? null} away={possession?.away ?? null} />
          <SplitBar icon="🚀" label="Momentum"
            home={momentum === null ? null : (momentum + 1) * 50}
            away={momentum === null ? null : (1 - momentum) * 50} />
          <SplitBar icon="🎯" label="Likely to score (team on the ball)"
            home={chance !== null && state?.possession === "home" ? chance : null}
            away={chance !== null && state?.possession === "away" ? chance : null} />
        </section>

        <section className="card">
          <div className="row between wrap">
            <h2>Pitch</h2>
            <span className="muted">
              {state?.home_attacks_right == null ? "" : `Home attacks ${state.home_attacks_right ? "→" : "←"}`}
            </span>
          </div>
          <Pitch state={state} />
        </section>

        <section className="card">
          <h2>Match totals</h2>
          <Totals totals={totals} />
        </section>
      </div>

      <div className="live-side">
        <section className="card">
          <h2>Betting Activity</h2>
          <dl className="stats">
            <div><dd>{money(activity?.wagered ?? 0, cur)}</dd><dt>Wagered</dt></div>
            <div><dd>{activity?.bets ?? 0}</dd><dt>Bets</dt></div>
            <div><dd>{activity?.bettors ?? 0}</dd><dt>Bettors</dt></div>
          </dl>
          <Chat id={id} activity={activity} cur={cur} live={!!session?.live} moderate onChange={(a) => setActivity((old) => (old ? { ...old, ...a } : old))} />
        </section>

        <section className="card">
          <h2>Right now</h2>
          <dl className="facts">
            <div><dt>On the ball</dt><dd>{active ? teamName(state?.possession) : "–"}</dd></div>
            <div><dt>Ball in</dt><dd>{active && stats?.ball_zone ? ZONE[stats.ball_zone] : "–"}</dd></div>
            <div><dt>Pressure on ball</dt><dd>{active ? num(state?.pressure, 2) : "–"}</dd></div>
            <div><dt>Nearest defender</dt>
              <dd>{active && stats?.nearest_defender_m != null ? `${num(stats.nearest_defender_m)} m` : "–"}</dd></div>
            <div><dt>Pressing (home / away)</dt>
              <dd>{stats?.pressing?.home ? `${stats.pressing.home.within_15m} / ${stats.pressing.away.within_15m}` : "–"}</dd></div>
          </dl>
        </section>

        <section className="card">
          <h2>Events</h2>
          <ul className="feed">
            {shown(state?.events).length
              ? shown(state?.events).slice(-150).reverse().map((e, i) => (
                <li key={shown(state?.events).length - i} className={e.event === "goal" || e.event === "full_time" ? "big" : ""}>
                  <span>{e.minute || e.timestamp || ""}</span>{eventLabel(e)}
                </li>
              ))
              : <li className="muted">Nothing yet</li>}
          </ul>
        </section>

        <section className="card">
          <h2>Team shape (m)</h2>
          <table>
            <thead><tr><th scope="col"><span className="sr-only">Measure</span></th><th scope="col">Home</th><th scope="col">Away</th></tr></thead>
            <tbody>
              {SHAPE.map(([label, key]) => (
                <tr key={key}><th scope="row">{label}</th><td>{num(stats?.shape?.home?.[key])}</td><td>{num(stats?.shape?.away?.[key])}</td></tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className="card">
          <h2>Past matches</h2>
          <ul className="feed">
            {history === null ? <li className="muted">Loading…</li>
              : history.length === 0 ? <li className="muted">No finished matches saved yet</li>
                : history.map((m) => (
                  <li key={m.id}>
                    <Link className="row between grow" href={`/matches/${m.id}`}>
                      <span>{when(m.created)}</span><b>{m.score ? m.score.replace("-", " : ") : "–"}</b>
                    </Link>
                  </li>
                ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
