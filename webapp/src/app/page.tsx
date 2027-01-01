import type { Metadata } from "next";
import Link from "next/link";
import { Logo } from "@/components/Logo";
import { Faq } from "@/components/landing/Faq";
import { LandingNav } from "@/components/landing/LandingNav";
import { MobileLanding } from "@/components/landing/MobileLanding";
import "./landing.css";
import "./landing-mobile.css";

export const metadata: Metadata = {
  title: "FastBet: real-time console betting",
  description: "Plug in the FastBox, watch any live game and place your bet in one tap. Settlement is instant and automatic.",
};

const L = "/landing/";

/* ---- small inline icons (24px grid, drawn with currentColor) ---- */
const I = ({ d, fill = false }: { d: string; fill?: boolean }) => (
  <svg viewBox="0 0 24 24" width="1em" height="1em" aria-hidden="true" fill={fill ? "currentColor" : "none"}
    stroke={fill ? "none" : "currentColor"} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={d} fillRule="evenodd" /></svg>
);
const bolt = "M13 2 4 14h7l-1 8 9-12h-7z";
const pad = "M6 12h4M8 10v4M15 11h.01M18 13h.01M7 6h10a5 5 0 0 1 5 5v2a4 4 0 0 1-7 2.6L14 14h-4l-1 1.6A4 4 0 0 1 2 13v-2a5 5 0 0 1 5-5z";
const screen = "M3 5h18v11H3zM8 20h8M12 16v4";
const padSolid = "M7 6h10a5 5 0 0 1 5 5v3a3 3 0 0 1-5.4 1.8L15 14H9l-1.600 1.800A3 3 0 0 1 2 14v-3a5 5 0 0 1 5-5zM7 9v1H6v2h1v1h2v-1h1v-2H9V9zM15.500 10.500a1 1 0 1 0 0 2 1 1 0 0 0 0-2zM18 12.500a1 1 0 1 0 0 2 1 1 0 0 0 0-2z";
const screenSolid = "M3 5h18v11H3zM8 19h8v2H8zM11 16h2v3h-2z";
const sync = "M20 7a8 8 0 0 0-14-2L4 7M4 3v4h4M4 17a8 8 0 0 0 14 2l2-2M20 21v-4h-4";
const sprout = "M12 21v-9M12 12c0-4-3-6-7-6 0 4 3 6 7 6zM12 14c0-3 2-5 6-5 0 3-2 5-6 5z";
const award = "M12 3a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM8.5 12.5 7 21l5-3 5 3-1.5-8.5";
const crown = "M3 8l4 4 5-7 5 7 4-4-2 11H5z";
const up = "M12 19V5M5 12l7-7 7 7";
const down = "M12 5v14M5 12l7 7 7-7";
const eye = "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z";
const warn = "M12 3 2 20h20zM12 10v5M12 18h.01";
const lock = "M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4";
const ban = "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM5.6 5.6l12.8 12.8";

const Social = ({ name }: { name: "in" | "fb" | "ig" | "x" }) => (
  <a href="#" className="lp-social" aria-label={{ in: "LinkedIn", fb: "Facebook", ig: "Instagram", x: "X" }[name]} title="Not linked yet">
    <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {name === "in" && <path d="M5 9v10M5 5.2v.1M10 19V9m0 4c0-2 1.5-4 4-4s3.5 1.700 3.500 4V19" />}
      {name === "fb" && <path d="M14 20v-8h3l.5-3H14V7.500C14 6.500 14.600 6 15.500 6H17.500V3.300C17 3.200 16 3 15 3c-2.500 0-4 1.500-4 4v2H8v3h3v8" />}
      {name === "ig" && <><rect x="4" y="4" width="16" height="16" rx="4.500" /><circle cx="12" cy="12" r="3.600" /><path d="M16.800 7.200h.01" /></>}
      {name === "x" && <path d="M5 4l14 16M19 4 5 20" />}
    </svg>
  </a>
);

const FAQ = [
  { q: "Do I need the HDMI device to use FastBet?", a: "If you're a streamer hosting a game, yes. If you're a bettor joining a stream, you just need a link. No device required." },
  { q: "How fast is the payout after a game ends?", a: "Instant. The moment the game ends, every bet is settled and payouts are processed automatically." },
  { q: "What games can I bet on?" },
  { q: "How do I place a bet?" },
  { q: "Does the device affect my game or display quality?" },
  { q: "How does the Fair Play Score work?" },
  { q: "What happens if I get a strike?" },
  { q: "Is FastBet available on mobile?" },
];

const CHAT = [
  { who: "Davrel", text: "backed Arsenal to score next", img: "davrel" },
  { who: "Shank_comics", text: "Only 23 mins left, make una dey bet o", img: "shank_comics" },
  { who: "Queen_Amara", text: "This free kick go enter, I dey watch", img: "queen_amara" },
  { who: "Kola_FC", text: "backed Draw on the next corner", init: "KF", tone: "green" },
  { who: "Zainab_K", text: "Chelsea defence dey sleep today", init: "ZK", tone: "gold" },
  { who: "Ada_prince", text: "Carter, shoot am abeg", img: "ada" },
];

const BETTORS = [
  ["1.", "Ifeanyi_Mark", "Gold", "₦182K", "68%"], ["2.", "Dave", "Gold", "₦141K", "64%"], ["3.", "Queeneth", "Gold", "₦118K", "61%"],
  ["4.", "Ada_prince", "Silver", "₦86K", "59%"], ["5.", "Emeka_plays", "Silver", "₦64K", "57%"], ["6.", "Kola_FC", "Silver", "₦52K", "55%"],
  ["7.", "Zainab_K", "Bronze", "₦37K", "54%"], ["8.", "Obi_Dunks", "Bronze", "₦29K", "53%"],
];

export default function Landing() {
  return (
    <>
    <MobileLanding />
    <div className="lp lp-desk">
      <LandingNav />

      {/* ============================== hero ============================== */}
      <section className="lp-hero">
        <picture className="lp-hero-art" aria-hidden="true">
          <img className="lp-light-only" src={`${L}hero-light.jpg`} alt="" />
          <img className="lp-dark-only" src={`${L}hero-dark.jpg`} alt="" />
        </picture>
        <div className="lp-wrap">
          <span className="lp-chip lp-chip-plain">Real-time live betting</span>
          <h1>The Game Decides.<br />You Just <em>Watch.</em></h1>
          <p>Connect any console. Watch the game live. Place your bet in one tap and get paid on the spot, no delays, no disputes, just fast bets</p>
          <div className="lp-hero-cta">
            <Link className="lp-btn lp-btn-red" href="/signup">Get Early Access</Link>
            <a className="lp-btn lp-btn-line" href="#how-it-works">See How it Works</a>
          </div>
        </div>
      </section>

      {/* ============================ live betting ============================ */}
      <section className="lp-band" id="live-games">
        <div className="lp-wrap">
          <div className="lp-head">
            <span className="lp-chip"><i className="lp-dot" />Live betting</span>
            <h2>Bet on the Next Moment.</h2>
            <p>The match, the score, the markets and your stake sit<br />on one screen.</p>
          </div>
          <div className="lp-mock">
            <div className="lp-mock-top">
              <Logo />
              <span className="lp-live-pill"><i />LIVE 600</span>
              <span className="lp-mock-title">EA FC 26: Arsenal vs Chelsea</span>
            </div>
            <div className="lp-mock-main">
              <img className="lp-mock-video" src={`${L}live-video.jpg`} alt="Arsenal against Chelsea on EA FC 26" />
              <div className="lp-mock-teams">
                <div className="lp-player"><img src={`${L}av-carter.png`} alt="" /><div><b>@Carter</b><span>Arsenal</span></div></div>
                <div className="lp-score"><b>1:0</b><span>64&apos;</span></div>
                <div className="lp-player right"><div><b>@Shank</b><span>Chelsea</span></div><img src={`${L}av-shank.png`} alt="" /></div>
              </div>
              <div className="lp-mock-bar"><b>Possession</b><div><span>55%</span><i style={{ ["--p" as string]: "55%" }} /><span>45%</span></div></div>
              <div className="lp-mock-bar"><b>Momentum</b><div><span>62%</span><i style={{ ["--p" as string]: "62%" }} /><span>38%</span></div></div>
            </div>
            <aside className="lp-mock-side">
              <div className="lp-market"><b>Next free kick</b><span className="lp-hot">HOT</span></div>
              <div className="lp-odds">
                <span className="on"><small>Arsenal</small>1.85</span><span><small>Draw</small>1.65</span><span><small>Chelsea</small>1.95</span>
              </div>
              <div className="lp-stakes"><span>₦100</span><span>₦200</span><span className="on">₦500</span><span>₦1,000</span></div>
              <div className="lp-ret"><span>Returned if it wins</span><b>₦925</b></div>
              <div className="lp-ret"><span>Lost if it misses</span><b>₦500</b></div>
              <button type="button" className="lp-btn lp-btn-red lp-place" tabIndex={-1}>Place Bet</button>
              <ul className="lp-chat">
                {CHAT.map((c) => (
                  <li key={c.who}>
                    {c.img ? <img src={`${L}av-${c.img}.png`} alt="" /> : <span className={`lp-ini ${c.tone}`}>{c.init}</span>}
                    <p><b>@{c.who}</b> {c.text}</p>
                  </li>
                ))}
              </ul>
            </aside>
          </div>
          <ol className="lp-steps4">
            <li><b>1</b>Watch the streamer&apos;s game as it happens.</li>
            <li><b>2</b>Pick a market: the next free kick, corner or goal.</li>
            <li><b>3</b>Set your stake and see the return before you confirm.</li>
            <li><b>4</b>The moment plays out and the bet settles.</li>
          </ol>
        </div>
      </section>

      {/* ============================== how it works ============================== */}
      <section className="lp-sec" id="how-it-works">
        <div className="lp-wrap">
          <div className="lp-head">
            <span className="lp-chip"><i className="lp-dot" />How it works</span>
            <h2>Three Steps. <span className="lp-dk">One Tap.</span></h2>
            <p>FastBet takes you from console to cash out automatically.</p>
          </div>
          <div className="lp-3">
            <article className="lp-card lp-step">
              <div className="lp-imgbox"><img className="lp-light-only" src={`${L}device-illus-light.jpg`} alt="A console connected through the FastBox to a display" /><img className="lp-dark-only" src={`${L}device-illus-dark.jpg`} alt="A console connected through the FastBox to a display" /></div>
              <h3>Plug in the device</h3>
            </article>
            <article className="lp-card lp-step"><div className="lp-imgbox lp-ph">Image</div><h3>Game goes live</h3></article>
            <article className="lp-card lp-step"><div className="lp-imgbox lp-ph">Image</div><h3>Bet, watch, get paid</h3></article>
          </div>
        </div>
      </section>

      {/* ============================== supported games ============================== */}
      <section className="lp-sec" id="games">
        <div className="lp-wrap">
          <div className="lp-head">
            <span className="lp-chip"><i className="lp-dot" />Supported games</span>
            <h2>The Games You Love.<br /><span className="lp-dk">Now With Stakes.</span></h2>
            <p>Every game is carefully selected and tested,<br />with more games added regularly.</p>
          </div>
          <div className="lp-3">
            {[["fc25", "EA FC 25", "Football"], ["2k25", "NBA 2K25", "Basketball"], ["forza", "Forza Motorsport", "Car Racing"]].map(([k, n, t]) => (
              <article key={k} className="lp-card lp-game">
                <img src={`${L}game-${k}.jpg`} alt={`${n} cover`} />
                <div className="lp-game-name"><b>{n}</b><span><i className="lp-dot sm" />{t}</span></div>
                <ul className="lp-plat">{["PS5", "PS4", "PS3", "Xbox Series", "X/S"].map((p) => <li key={p}>{p}</li>)}</ul>
              </article>
            ))}
          </div>
          <div className="lp-center"><a className="lp-btn lp-btn-red lp-btn-wide" href="#" title="More games are not listed yet">See More</a></div>
        </div>
      </section>

      {/* ============================== the device ============================== */}
      <section className="lp-sec">
        <div className="lp-wrap">
          <div className="lp-head">
            <span className="lp-chip"><i className="lp-dot" />The device</span>
            <h2>One Box. <span className="lp-dk">Infinite Games.</span></h2>
            <p>Every game you play becomes a live betting event<br />when you plug in the FastBox™.</p>
          </div>
          <div className="lp-device">
            <img src={`${L}device-photo.jpg`} alt="The FastBox, a small black box with two USB-style ports" />
            <p className="lp-call c1">Connects directly to your console or any HDMI source</p>
            <p className="lp-call c2">Game feed passes through with no delay to your display</p>
            <p className="lp-call c3">Recognizes when a game starts and opens FastBet instantly</p>
            <p className="lp-call c4">PS5, Xbox, PC, Switch — if it has HDMI, it works</p>
          </div>
          <div className="lp-card lp-feats">
            {[[bolt, "Plug and play", "Zero setup, just plug in and start playing."], [padSolid, "Any console", "Works with PS5, Xbox Series X, PC and Nintendo Switch."],
              [screenSolid, "Full 4K passthrough", "Your game display stays at full resolution, always."], [sync, "Always in sync", "FastBet reads the game in real time, it sees what you see."]].map(([d, t, x]) => (
              <div key={t}><span className="lp-ico"><I d={d} fill={d !== sync} /></span><h3>{t}</h3><p>{x}</p></div>
            ))}
          </div>
          <div className="lp-center"><a className="lp-btn lp-btn-red lp-btn-wide" href="#" title="Not on sale yet">Purchase FastBox™</a></div>
        </div>
      </section>

      {/* ============================== for streamers ============================== */}
      <section className="lp-sec" id="for-streamers">
        <div className="lp-wrap">
          <div className="lp-head">
            <span className="lp-chip"><i className="lp-dot" />For streamers</span>
            <h2>Your stream. <span className="lp-dk">Their stakes.</span></h2>
            <p>The more your audience bets on your stream,<br />the bigger you grow.</p>
          </div>
          <div className="lp-bento">
            <article className="lp-tile t-pad">
              <img className="lp-light-only" src={`${L}ctl-light.jpg`} alt="" /><img className="lp-dark-only" src={`${L}ctl-dark.jpg`} alt="" />
              <h3>Play your game, we handle the rest</h3>
              <p>FastBet opens automatically when your game starts, just plug in and keep playing.</p>
            </article>
            <article className="lp-tile t-pink"><div><h3>Live overlay on your stream</h3><p>Your audience sees every live bet on your stream in real time.</p></div><img src={`${L}st-bars.jpg`} alt="" /></article>
            <article className="lp-tile t-yellow"><div><h3>More engagement, more clout</h3><p>FastBet turns passive viewers into active participants, with real money on the line.</p></div><img src={`${L}st-people.jpg`} alt="" /></article>
            <article className="lp-tile t-photo"><img src={`${L}st-guys.jpg`} alt="Two streamers shaking hands in a gaming room" /></article>
            <article className="lp-tile t-mint"><div><h3>Instant payout when you win</h3><p>The moment the game ends, every bet settles and every payout lands instantly.</p></div><img src={`${L}st-money.jpg`} alt="" /></article>
          </div>
        </div>
      </section>

      {/* ============================== testimonials ============================== */}
      <section className="lp-sec">
        <div className="lp-wrap">
          <div className="lp-head">
            <span className="lp-chip"><i className="lp-dot" />What people are saying</span>
            <h2>They Tried It. <span className="lp-dk">They Stayed.</span></h2>
            <p>Here&apos;s what the FastBet community has to say.</p>
          </div>
          <div className="lp-3 lp-testi">
            <article className="lp-card lp-q">
              <img className="lp-q-photo" src={`${L}t-emeka.jpg`} alt="" />
              <h3>Chukwuemeka Obi</h3><span className="lp-handle">@Emeka_plays</span>
              <i className="lp-qm" aria-hidden="true">“</i>
              <p>&quot;I went from averaging 200 viewers to over 1,400 in three weeks. My audience isn&apos;t just watching anymore, they&apos;re invested.&quot;</p>
            </article>
            <article className="lp-card lp-q lp-q-green">
              <img className="lp-squig" src={`${L}t-squiggle.jpg`} alt="" />
              <div className="lp-q-chip"><img src={`${L}av-tunde.png`} alt="" /><div><b>Tunde Ajayi</b><span>@Tunde Wins</span></div></div>
              <i className="lp-qm" aria-hidden="true">“</i>
              <p>&quot;I&apos;ve used every betting app out there. FastBet is the first one that actually feels live. I placed a bet, the game ended, and the money hit my account in seconds.&quot;</p>
            </article>
            <div className="lp-q-col">
              <article className="lp-card lp-q lp-q-sm"><header><img src={`${L}av-amara.png`} alt="" /><div><h3>Amara Nwosu</h3><span className="lp-handle">@Queen Amara</span></div></header><i className="lp-qm" aria-hidden="true">“</i><p>&quot;Watching my friend play NBA 2K while betting on him in real time was so much fun.&quot;</p></article>
              <article className="lp-card lp-q lp-q-sm"><header><img src={`${L}av-ada2.png`} alt="" /><div><h3>Comfort Ada</h3><span className="lp-handle">@Ada_prince</span></div></header><i className="lp-qm" aria-hidden="true">“</i><p>&quot;The overlay is insane. My audience can see every bet live on stream.&quot;</p></article>
            </div>
          </div>
        </div>
      </section>

      {/* ============================== rewards ============================== */}
      <section className="lp-sec" id="rewards">
        <div className="lp-wrap">
          <div className="lp-head">
            <span className="lp-chip"><i className="lp-dot" />Rewards</span>
            <h2>Good Players Win Twice.</h2>
            <p>FastBet rewards good players and removes bad actors<br />automatically.</p>
          </div>
          <div className="lp-rw">
            <article className="lp-card lp-fps">
              <div className="lp-fps-top">
                <svg viewBox="0 0 120 120" width="128" height="128" aria-label="Fair Play Score 87 out of 100" role="img">
                  <circle cx="60" cy="60" r="52" fill="none" stroke="var(--lp-ring-bg)" strokeWidth="9" />
                  <circle cx="60" cy="60" r="52" fill="none" stroke="var(--lp-ring)" strokeWidth="9" strokeLinecap="butt" pathLength="100" strokeDasharray="87 13" transform="rotate(-90 60 60)" />
                  <text x="60" y="68" textAnchor="middle">87</text>
                </svg>
                <div>
                  <h3>Your Fair Play Score</h3>
                  <p>Every user has a visible score that updates automatically. It determines your tier, your limits and your rewards. Play fair and it goes up. Break the rules and it drops. It sets your tier and your limits, and others can see it.</p>
                </div>
              </div>
              <div className="lp-pills"><span><I d={up} />Good behaviour raises it</span><span><I d={down} />Bad behaviour drops it</span><span><I d={eye} />Publicly visible</span></div>
              <div className="lp-seg"><i /><i /><i /><i className="on" /></div>
              <ul className="lp-tiers">
                {[[sprout, "Newcomer", "0 to 40", "Sign up and place your first bet"], [bolt, "Regular", "41 to 65", "Bonus credits on a winning streak"],
                  [award, "Trusted", "66 to 85", "Bigger bets and priority support"], [crown, "Elite", "86 to 100", "Extra perks for top players"]].map(([d, n, r, t]) => (
                  <li key={n}><span className="lp-ico sm"><I d={d} /></span><b>{n}</b><span>{r}</span><span>{t}</span></li>
                ))}
              </ul>
            </article>
            <article className="lp-card lp-top">
              <h3>Top bettors this week</h3>
              <table>
                <thead><tr><th>#</th><th>Bettor</th><th>Tier</th><th>Total profit</th><th>Win rate</th></tr></thead>
                <tbody>
                  {BETTORS.map(([n, who, tier, profit, rate]) => (
                    <tr key={who}><td>{n}</td><td>@{who}</td><td><span className={`lp-tier ${tier.toLowerCase()}`}>{tier}</span></td><td className="lp-profit">{profit}</td><td>{rate}</td></tr>
                  ))}
                </tbody>
              </table>
            </article>
          </div>

          <h3 className="lp-h3">Strikes &amp; Suspension</h3>
          <p className="lp-sub">You get strikes for each bad behaviour. 3 strikes will get you banned.</p>
          <div className="lp-3 lp-strikes">
            {[[warn, "01", "Warning", "Score drops. Behaviour flagged permanently on your account.", "Account flagged"],
              [lock, "02", "Suspension", "Temporary ban. Betting and streaming restricted for minimum 7 days.", "Restricted access"],
              [ban, "03", "Permanent Ban", "Account closed. All bets cancelled. No reinstatement. No appeal.", "Banned forever"]].map(([d, n, t, x, tag]) => (
              <article key={n} className="lp-card"><span className="lp-sico"><I d={d} fill={n === "01" || n === "02"} /></span><strong>{n}</strong><h4>{t}</h4><p>{x}</p><span className="lp-tag">{tag}</span></article>
            ))}
          </div>
          <h3 className="lp-h3">What Triggers a Strike</h3>
          <div className="lp-triggers">{["Fraudulent payments", "Abusive conduct", "Repeated disputes", "Platform exploitation"].map((t) => <span key={t}>{t}</span>)}</div>
          <div className="lp-center"><Link className="lp-btn lp-btn-dark lp-btn-wide" href="/signup">Sign Up</Link></div>
        </div>
      </section>

      {/* ============================== FAQ ============================== */}
      <section className="lp-sec lp-faq" id="faq">
        <div className="lp-wrap lp-faq-grid">
          <div>
            <span className="lp-chip"><i className="lp-dot" />FAQ</span>
            <h2>Got questions? We Have Answers.</h2>
            <p>Everything you need to know about FastBet, the FastBox™ and how it all works.</p>
            <img className="lp-faq-img" src={`${L}faq-room.png`} alt="Friends playing a basketball game on a large TV" />
          </div>
          <Faq items={FAQ} />
        </div>
      </section>

      {/* ============================== call to action + footer ============================== */}
      <section className="lp-end">
        <div className="lp-cta">
          <div className="lp-cta-main">
            <div>
              <h2>The game is live.<br />Are you in?</h2>
              <p>FastBet is a real-time console betting platform. Plug in the FastBox™, watch any live game, and place your bet in one tap.</p>
            </div>
            <div className="lp-cta-art" aria-hidden="true">
              <Link className="lp-cta-btn" href="/signup" tabIndex={-1}>Sign Up to FastBet</Link>
              <span className="chip a">14 games live</span><span className="chip b">₦3.2M wagered</span>
              <span className="chip c">2000+ bettors online</span><span className="chip d">Instant payouts</span>
              <svg className="arr a" viewBox="0 0 16 16" width="16" height="16"><path d="M1 1 15 6.500 8.500 8.500 6.500 15z" fill="#fff" /></svg>
              <svg className="arr b" viewBox="0 0 16 16" width="16" height="16"><path d="M1 1 15 6.500 8.500 8.500 6.500 15z" fill="#fff" /></svg>
              <svg className="arr c" viewBox="0 0 16 16" width="16" height="16"><path d="M1 1 15 6.500 8.500 8.500 6.500 15z" fill="#fff" /></svg>
              <svg className="arr d" viewBox="0 0 16 16" width="16" height="16"><path d="M1 1 15 6.500 8.500 8.500 6.500 15z" fill="#fff" /></svg>
            </div>
          </div>
          <div className="lp-cta-side">
            <img src={`${L}cta-avatars.png`} alt="" />
            <div><b>1000+</b><p>Used by thousands of streamers and bettors</p></div>
          </div>
        </div>

        <footer className="lp-foot">
          <div className="lp-foot-l">
            <Logo />
            <h2>Real-time<br /><em>console</em> betting.<br />One <em>tap</em> to play,<br /><em>instant</em> to settle.</h2>
            <img src={`${L}footer-guy.png`} alt="" />
          </div>
          <div className="lp-foot-r">
            <p className="lp-foot-blurb">FastBet is a real-time console betting platform. Plug in the FastBox™, watch any live game, and place your bet in one tap. Settlement is instant and automatic.</p>
            <div className="lp-foot-cols">
              <div><h4>Quick Links</h4><a href="#for-streamers">For Streamers</a><a href="#how-it-works">How it works</a><a href="#live-games">Live games</a><a href="#rewards">Rewards</a></div>
              <div><h4>Help</h4><a href="#" title="Page not written yet">About us</a><a href="#faq">FAQ</a></div>
              <div><h4>Legal</h4><a href="#" title="Page not written yet">Cookie policy</a><Link href="/legal/terms">Terms of service</Link><Link href="/legal/responsible-gambling">Responsible gambling</Link></div>
            </div>
            <div className="lp-socials"><Social name="in" /><Social name="fb" /><Social name="ig" /><Social name="x" /></div>
            <div className="lp-age"><span>18+</span><p>Betting involves risk and can be addictive. Only bet money you can afford to lose. Responsible gambling</p></div>
            <div className="lp-copy"><span>© 2026 FastBet. All rights reserved.</span><Link href="/legal/privacy">Privacy policy</Link></div>
            <div className="lp-mark" aria-hidden="true">FASTBET</div>
          </div>
        </footer>
      </section>
    </div>
    </>
  );
}
