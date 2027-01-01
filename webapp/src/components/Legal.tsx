import legal from "@/lib/legal.json";

export const LEGAL_TITLES: Record<string, string> = { faqs: "Frequently Asked Questions", terms: "Terms of Service", privacy: "Privacy Policy", "responsible-gambling": "Responsible Gambling" };

const FAQS: [string, string][] = [
  ["What is FastBet?", "FastBet is a real-time console betting platform. Streamers plug a FastBox into their console and broadcast their games; bettors watch live and bet on what happens next."],
  ["Is FastBet available outside Nigeria?", "FastBet is available beyond Nigeria as well, though features and payment options may vary by region."],
  ["What payment methods are supported?", "Bank transfer for both deposits and withdrawals, with more methods coming soon."],
  ["Can I use FastBet on both web and mobile?", "Yes, your account and wallet stay in sync across devices."],
  ["How fast are withdrawals?", "Our team checks each withdrawal first. Once it is approved it is sent to your bank, and you get a notification."],
  ["What happens to my bet if the streamer’s connection drops mid-game?", "The market is paused, and your stake is refunded if the stream ends before the bet can be decided."],
  ["How are bets decided?", "Match result is decided by the final score. Next goal is decided by who scores next, or “No more goals” if nobody does before full time. Scores are read from the streamer’s scoreboard. Next corner, throw-in and free kick are decided by who takes the next one before the end of normal time, or “No more” if nobody does. When it is not clear what happened or who took it, or it happened just as you placed the bet, your stake is refunded."],
  ["What counts as a free kick?", "A free kick given for a foul. Offsides and penalties do not count."],
  ["How do referral codes work?", "Your code is in Settings under Account. A friend enters it when signing up, or uses your invite link."],
  ["Can I bet on my own stream?", "No. You can watch it, but you can’t bet on it."],
  ["Can I change my username?", "Yes, in Settings under Account. Note that changing it may affect how other bettors find you on the leaderboard."],
  ["Is there a minimum or maximum bet amount?", "Yes, both a minimum and maximum apply per bet. They are shown on the bet slip."],
];

export function LegalBody({ topic }: { topic: string }) {
  if (topic === "faqs") return <div className="faqs">{FAQS.map(([q, a], i) => <details key={q} className="card" open={i === 0}><summary>{q}</summary><p className="muted">{a}</p></details>)}</div>;
  if (topic === "terms" || topic === "privacy") return (
    <div className="legal"><p className="muted small-text">Last updated 1 July 2026</p>
      {(legal[topic] as [string, string][]).map(([t, body], i) => <section key={t}><h2>{i + 1}. {t}</h2><p className="muted">{body}</p></section>)}</div>
  );
  return (
    <div className="legal">
      <p>FastBet wants betting to stay fun, not become a source of harm.</p>
      <section><h2>Know the signs</h2><p className="muted">Betting can become a problem when it starts affecting your finances, relationships, work, or mental health. Warning signs include betting more than you can afford to lose, chasing losses with bigger bets, hiding your betting from people close to you, or feeling anxious or irritable when you can’t bet.</p></section>
      <section><h2>Setting boundaries</h2><ul className="plain-list muted">
        <li>Decide on a betting budget for the week or month, separate from money set aside for essentials, and treat it as money you’re comfortable losing.</li>
        <li>Set a time limit for how long you spend on the platform in a sitting.</li>
        <li>Avoid betting when you’re stressed, upset, or under the influence of alcohol.</li>
        <li>Take regular breaks, even when things are going well.</li></ul></section>
      <section><h2>Tools available on FastBet</h2><ul className="plain-list muted">
        <li>Deposit and betting limits to cap how much you can add to your wallet or wager.</li>
        <li>A break from betting, from one day to five years, that cannot be cut short.</li>
        <li>Deactivate your account any time from Settings. Your data isn’t lost, and you can come back by logging in.</li></ul></section>
      <section><h2>If you need support</h2><p className="muted">If betting has stopped feeling fun, or you’re worried about your own or someone else’s betting, please talk to someone you trust or a health professional, and use the tools above to stop.</p></section>
      <section><h2>A note on odds and outcomes</h2><p className="muted">All betting carries risk, and the odds are designed so the platform keeps a margin over time. No amount of research or strategy guarantees a win. Bet for entertainment, not as a way to make money.</p></section>
    </div>
  );
}
