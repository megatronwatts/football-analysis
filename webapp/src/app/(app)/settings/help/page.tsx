export const metadata = { title: "Help & Legal" };

export default function Help() {
  return (
    <>
      <h1>Help &amp; Legal</h1>
      <section className="card">
        <h2>How play coins work</h2>
        <ul className="plain-list">
          <li>Every account starts with 5,000 play coins, and you can claim more once a day in your wallet.</li>
          <li>Play coins have no cash value. They can&apos;t be bought, sold or withdrawn, and no real money is involved anywhere.</li>
          <li>A bet takes its stake from your wallet straight away. A win pays back stake × odds; a loss pays nothing.</li>
        </ul>
      </section>
      <section className="card">
        <h2>How bets are decided</h2>
        <ul className="plain-list">
          <li><b>Match result</b> is decided by the final score.</li>
          <li><b>Next goal</b> is decided by who scores next, or &quot;No more goals&quot; if nobody does before full time.</li>
          <li>Scores are read from the streamer&apos;s scoreboard by the analysis server. If a stream ends before a bet can be decided, the stake is refunded.</li>
          <li>You can&apos;t bet on your own stream. Odds move with the score and the clock; if they change while you place a bet, you are asked to accept the new price.</li>
        </ul>
      </section>
      <section className="card">
        <h2>Terms of Service &amp; Privacy Policy</h2>
        <p className="muted">These documents have not been published yet.</p>
      </section>
    </>
  );
}
