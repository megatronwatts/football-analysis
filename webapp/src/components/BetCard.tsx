import { coins, clock, dayTime, signed } from "@/lib/format";
import type { Bet } from "@/lib/types";
import { StatusTag } from "./bits";

/** One bet, as on My Bets and in the Bettor Details pop-up. `onOpen` makes it a button; `compact` leaves out the live line. */
export function BetCard({ bet, onOpen, compact }: { bet: Bet; onOpen?: () => void; compact?: boolean }) {
  const open = bet.status === "open";
  const ret = open ? bet.potential : bet.status === "won" ? bet.payout - bet.stake : bet.status === "lost" ? -bet.stake : 0;
  const tone = open ? "" : bet.status === "won" ? "won-text" : bet.status === "lost" ? "lost-text" : "";
  const body = (
    <>
      <div className="bet-head">
        <span className="muted small-text">
          {bet.game} · {bet.streamer ? `@${bet.streamer}` : bet.stream}
          {open && bet.live?.minute ? ` · ${bet.live.minute}` : bet.status !== "open" ? " · FT" : ""}
        </span>
        <StatusTag status={bet.status} />
      </div>
      <h3>{bet.market_title}</h3>
      <p>{bet.pick_label}{bet.status === "lost" && " · Lost"}{bet.status === "void" && " · Refunded"}</p>
      <dl className="bet-figures">
        <div><dd>{bet.odds.toFixed(2)}</dd><dt>Odds</dt></div>
        <div><dd>🪙 {coins(bet.stake)}</dd><dt>Stake</dt></div>
        <div>
          <dd className={tone}>{open ? `🪙 ${coins(bet.potential)}` : bet.status === "void" ? "—" : `🪙 ${signed(ret)}`}</dd>
          <dt>{open ? "Potential return" : "Return"}</dt>
        </div>
        <div>
          <dd>{clock(open ? bet.placed_at : bet.settled_at ?? bet.placed_at)}</dd>
          <dt>{open ? "Placed at" : "Settled at"}</dt>
        </div>
      </dl>
      {!compact && open && bet.live && (
        <div className="bet-live">
          <b>Home {bet.live.score[0]} — {bet.live.score[1]} Away</b>
          <span>{bet.live.minute ?? ""} · In progress</span>
        </div>
      )}
    </>
  );
  return onOpen
    ? <button type="button" className="card bet-card" onClick={onOpen} aria-label={`${bet.market_title}: ${bet.pick_label}, ${bet.status}, ${dayTime(bet.placed_at)}`}>{body}</button>
    : <div className="card bet-card static">{body}</div>;
}
