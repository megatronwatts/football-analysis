import Link from "next/link";
import { Logo } from "@/components/Logo";
import { MobileNav } from "./MobileNav";
import { MobileFaq } from "./MobileFaq";
import { WaitlistForm } from "./WaitlistForm";

/*
 * Phone version of the public landing page, built from web/ui/mobileui (Light.png / Dark.png).
 * It has its own copy and sections (it is not a squashed desktop page). Shown below 1024 px wide; the desktop
 * page (app/page.tsx) is shown above. All sizes are scaled from the 860 px wide design (see landing-mobile.css).
 */
const M = "/landing/m/";
const L = "/landing/";

const CHAT = [
  { who: "Davrel", text: "backed Arsenal to score next", img: `${L}av-davrel.png` },
  { who: "Shank_comics", text: "Only 23 mins left, make una dey bet o", img: `${L}av-shank_comics.png` },
  { who: "Queen_Amara", text: "This free kick go enter, I dey watch", img: `${L}av-queen_amara.png` },
  { who: "Kola_FC", text: "backed Draw on the next corner", init: "KF", tone: "green" },
  { who: "Zainab_K", text: "Chelsea defence dey sleep today", init: "ZK", tone: "gold" },
  { who: "Ada_prince", text: "Carter, shoot am abeg", img: `${L}av-ada.png` },
];

const GAMES = [
  { name: "EA FC 26", sub: "Next free kick, next corner, next goal, match result", img: "g-fc26.jpg" },
  { name: "NBA 2K25", sub: "Basketball", img: "g-nba.jpg", live: true, trending: true },
  { name: "WWE 2K25", sub: "Wrestling", img: "g-wwe.jpg", live: true },
  { name: "Mortal Kombat 1", sub: "Fighting", img: "g-mk1.jpg", live: true },
  { name: "Forza Motorsport", sub: "Car racing", img: "g-forza.jpg" },
];

const FAQ = [
  { q: "Do I need a FastBox to use FastBet?", a: "Only if you stream games. To bet on a stream you just need your account and a link." },
  { q: "When is my bet settled?", a: "As soon as the moment is decided. If a game can't be verified or a stream drops, the bet may be voided and your stake refunded." },
  { q: "What games can I bet on?" },
  { q: "How do I place a bet?" },
  { q: "Does FastBox change how my game looks?" },
  { q: "How does the Fair Play Score work?" },
  { q: "What happens if I get a strike?" },
  { q: "Can I use FastBet on my phone?" },
];

const BETTORS: [number, string, string, string][] = [
  [1, "Ifeanyi_Mark", "₦182K", "68%"], [2, "Dave", "₦141K", "64%"], [3, "Queeneth", "₦118K", "61%"], [4, "Ada_prince", "₦86K", "59%"],
  [5, "Emeka_plays", "₦64K", "57%"], [6, "Kola_FC", "₦52K", "55%"], [7, "Zainab_K", "₦37K", "54%"], [8, "Obi_Dunks", "₦29K", "53%"],
];

const Chip = ({ children, dark }: { children: React.ReactNode; dark?: boolean }) => (
  <span className={`mp-chip${dark ? " mp-chip-dark" : ""}`}><i className="mp-dot" />{children}</span>
);
const LivePill = () => <span className="mp-pill-live"><i />LIVE 600</span>;
const Trending = () => (
  <span className="mp-pill-trend"><svg viewBox="0 0 16 16" width="1em" height="1em" aria-hidden="true"><path d="M8 14V2M3 7l5-5 5 5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>TRENDING</span>
);
const Expand = () => (
  <span className="mp-expand" aria-hidden="true"><svg viewBox="0 0 24 24" width="1em" height="1em"><path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg></span>
);

export function MobileLanding() {
  return (
    <div className="mp">
      <MobileNav />

      {/* hero */}
      <section className="mp-hero">
        <span className="mp-chip mp-chip-plain">Real-time live betting</span>
        <h1>The Game Decides. You Just <em>Cash the Moment.</em></h1>
        <p>Connect any console. Watch the game live. Place your bet in one tap and see it settle when the moment is decided.</p>
        <Link className="mp-btn mp-btn-red mp-btn-block" href="/signup">Get Early Access</Link>
        <a className="mp-btn mp-btn-line mp-btn-block" href="#mp-how">See How it Works</a>
        <img className="mp-hero-art mp-light-only" src={`${M}hero-light.jpg`} alt="" />
        <img className="mp-hero-art mp-dark-only" src={`${M}hero-dark.jpg`} alt="" />
      </section>

      {/* live betting */}
      <section className="mp-band" id="mp-live">
        <div className="mp-head">
          <Chip dark>Live betting</Chip>
          <h2><span className="mp-soft">Bet on the</span> Next Moment.</h2>
          <p>The match, the score, the markets and your stake sit on one screen.</p>
        </div>
        <div className="mp-mock">
          <div className="mp-mock-top"><Logo /><LivePill /></div>
          <div className="mp-mock-video"><img src={`${M}live-video.jpg`} alt="Arsenal against Chelsea on EA FC 26" /></div>
          <div className="mp-mock-teams">
            <div><b>@Carter</b><span>Arsenal</span></div>
            <div className="mp-score"><b>1 : 0</b><span>64&apos;</span></div>
            <div className="mp-right"><b>@Shank</b><span>Chelsea</span></div>
          </div>
          <div className="mp-bar"><b>Possession</b><div><span>55%</span><i style={{ ["--p" as string]: "55%" }} /><span>45%</span></div></div>
          <div className="mp-bar"><b>Momentum</b><div><span>62%</span><i style={{ ["--p" as string]: "62%" }} /><span>38%</span></div></div>
          <div className="mp-panel">
            <div className="mp-market"><b>Next free kick</b><span className="mp-hot">HOT</span></div>
            <div className="mp-odds">
              <span className="on"><small>Arsenal</small>1.85</span><span><small>Draw</small>1.65</span><span><small>Chelsea</small>1.95</span>
            </div>
            <div className="mp-stakes"><span>₦100</span><span>₦200</span><span className="on">₦500</span><span>₦1,000</span></div>
            <div className="mp-ret"><span>Returned if it wins</span><b>₦925</b></div>
            <div className="mp-ret"><span>Lost if it misses</span><b>₦500</b></div>
            <button type="button" className="mp-btn mp-btn-red mp-btn-block" tabIndex={-1}>Place Bet</button>
            <ul className="mp-chat">
              {CHAT.map((c) => (
                <li key={c.who}>
                  {c.img ? <img src={c.img} alt="" /> : <span className={`mp-ini ${c.tone}`}>{c.init}</span>}
                  <p><b>@{c.who}</b> {c.text}</p>
                </li>
              ))}
            </ul>
          </div>
        </div>
        <ol className="mp-steps4">
          <li><b>1</b>Watch the streamer&apos;s game as it happens.</li>
          <li><b>2</b>Pick a market: the next free kick, corner or goal.</li>
          <li><b>3</b>Set your stake and see the return before you confirm.</li>
          <li><b>4</b>The moment plays out and the bet settles.</li>
        </ol>
      </section>

      {/* how it works */}
      <section className="mp-sec" id="mp-how">
        <div className="mp-head">
          <Chip>How it works</Chip>
          <h2>Three Steps. <span className="mp-dk">One Tap.</span></h2>
        </div>
        <div className="mp-step">
          <b className="mp-num">1</b>
          <h3>Join a game</h3>
          <p>Open a live stream. You don&apos;t need a console or a FastBox to bet.</p>
          <div className="mp-card mp-step-card">
            <div className="mp-shot"><img src={`${M}g-nba.jpg`} alt="A live NBA 2K25 stream" /><LivePill /><Trending /></div>
            <div className="mp-scoreline"><b>@Leo 84</b><span>Q3</span><b>79 @Dunks</b></div>
            <a className="mp-btn mp-btn-red mp-btn-block" href="#mp-games">Join This Game</a>
          </div>
        </div>
        <div className="mp-step">
          <b className="mp-num">2</b>
          <h3>Pick a moment</h3>
          <p>Choose what happens next and enter your stake.</p>
          <div className="mp-card mp-markets">
            <div><span>Next corner kick</span><b>2.65</b><b>1.65</b><b>1.55</b></div>
            <div><span>Next free kick</span><b className="on">1.85</b><b>1.65</b><b>1.95</b></div>
            <div><span>Next throw-in</span><b>1.75</b><b>1.65</b><b>1.95</b></div>
            <div className="mp-stake-row"><span>Stake</span><b>₦500</b></div>
          </div>
        </div>
        <div className="mp-step">
          <b className="mp-num">3</b>
          <h3>Get settled</h3>
          <p>Win and the return goes to your wallet. Miss and you lose the stake.</p>
          <div className="mp-card mp-settled">
            <div><b>Arsenal free kick</b><em className="won">Won</em><span>Added to wallet</span><b>₦925</b></div>
            <div><b>Chelsea corner</b><em className="missed">Missed</em><span>Stake lost</span><b>₦200</b></div>
          </div>
        </div>
      </section>

      {/* supported games */}
      <section className="mp-sec" id="mp-games">
        <div className="mp-head">
          <Chip>Supported games</Chip>
          <h2>The Games You Love.<br /><span className="mp-dk">Now With Stakes.</span></h2>
          <p>Football, basketball, wrestling, fighting and racing.</p>
        </div>
        <div className="mp-filters" role="tablist" aria-label="Game types">
          <span className="on">All</span><span>Football</span><span>Basketball</span><span>Wrestling</span><span>Fighting</span><span>Racing</span>
        </div>
        <div className="mp-games">
          {GAMES.map((g) => (
            <article key={g.name} className="mp-card mp-game">
              <div className="mp-shot">
                <img src={`${M}${g.img}`} alt="" />
                {g.live && <LivePill />}
                {g.trending && <Trending />}
              </div>
              <h3>{g.name}</h3>
              <p>{g.sub}</p>
            </article>
          ))}
        </div>
      </section>

      {/* the device */}
      <section className="mp-sec" id="mp-device">
        <div className="mp-head">
          <Chip>The device</Chip>
          <h2>One Box. <span className="mp-dk">Any Console.</span></h2>
          <p>FastBox sits between your console and TV and turns your game into a live betting event. Only streamers need one.</p>
        </div>
        <div className="mp-card mp-box">
          <img src={`${M}fastbox.png`} alt="The FastBox: a small black box with HDMI in, HDMI out and USB-C power" />
          <p><span><b>IN</b> from your console</span><span><b>OUT</b> to your TV</span><span><b>USB-C</b> power</span></p>
        </div>
        <dl className="mp-feats">
          <div><dt>Set up once</dt><dd>Pair it over Bluetooth, join your Wi-Fi, then play.</dd></div>
          <div><dt>Any HDMI console</dt><dd>PS5, PS4, Xbox Series X|S, PC and Nintendo Switch.</dd></div>
          <div><dt>4K passthrough</dt><dd>Your own screen stays at full resolution.</dd></div>
          <div><dt>Reads the game</dt><dd>Follows play in real time so markets match what you see.</dd></div>
        </dl>
        <a className="mp-btn mp-btn-red mp-btn-wide" href="#" title="Not on sale yet">Get FastBox Updates</a>
      </section>

      {/* for streamers */}
      <section className="mp-sec" id="mp-streamers">
        <div className="mp-head">
          <Chip>For streamers</Chip>
          <h2>Your Stream. <span className="mp-dk">Their Stakes.</span></h2>
          <p>Play your game. FastBet puts live markets on your stream.</p>
        </div>
        <div className="mp-shot mp-stream">
          <img src={`${M}live-video.jpg`} alt="A streamer's football match with a live market on screen" />
          <span className="mp-tag-top"><b>@Carter is live</b> 600 watching</span>
          <span className="mp-tag-bottom"><b>Next goal</b> Arsenal <em>1.85</em></span>
          <Expand />
        </div>
        <div className="mp-lines">
          <div><h3>Just play</h3><p>Markets open when your game starts. You keep your hands on the pad.</p></div>
          <div><h3>Bets on screen</h3><p>Your audience sees live markets on your stream as they move.</p></div>
          <div><h3>A busier room</h3><p>Viewers have a reason to follow every corner and combo.</p></div>
        </div>
        <Link className="mp-btn mp-btn-line mp-btn-wide" href="/signup">Stream With FastBet</Link>
        <img className="mp-guys" src={`${M}guys.jpg`} alt="Two streamers shaking hands in a gaming room" />
      </section>

      {/* testimonials */}
      <section className="mp-sec">
        <div className="mp-head">
          <Chip>What people are saying</Chip>
          <h2>They Tried It. <span className="mp-dk">They Stayed.</span></h2>
        </div>
        <div className="mp-quotes">
          <article className="mp-card mp-q">
            <img className="mp-q-photo" src={`${M}t-emeka.jpg`} alt="" />
            <h3>Chukwuemeka Obi</h3><span>@Emeka_plays</span>
            <p>&quot;I went from averaging 200 viewers to over 1,400 in three weeks. My audience isn&apos;t just watching anymore, they&apos;re invested.&quot;</p>
          </article>
          <article className="mp-q mp-q-green">
            <header><span className="mp-ta">TA</span><div><h3>Tunde Ajayi</h3><span>@Tunde Wins</span></div></header>
            <p>&quot;I&apos;ve used every betting app out there. FastBet is the first one that actually feels live. I placed a bet, the game ended, and the money hit my account in seconds.&quot;</p>
          </article>
          <article className="mp-card mp-q mp-q-sm">
            <header><img src={`${M}a-amara.png`} alt="" /><div><h3>Amara Nwosu</h3><span>@Queen Amara</span></div></header>
            <p>&quot;Watching my friend play NBA 2K while betting on him in real time was so much fun.&quot;</p>
          </article>
          <article className="mp-card mp-q mp-q-sm">
            <header><img src={`${M}a-ada.png`} alt="" /><div><h3>Comfort Ada</h3><span>@Ada_prince</span></div></header>
            <p>&quot;The overlay is insane. My audience can see every bet live on stream.&quot;</p>
          </article>
        </div>
      </section>

      {/* rewards */}
      <section className="mp-sec" id="mp-rewards">
        <div className="mp-head">
          <Chip>Rewards</Chip>
          <h2>Good Players <span className="mp-dk">Win Twice.</span></h2>
          <p>FastBet rewards good players and removes bad actors automatically.</p>
        </div>
        <div className="mp-card mp-fps">
          <div className="mp-fps-top">
            <svg viewBox="0 0 120 120" width="100%" aria-label="Fair Play Score 87 out of 100" role="img">
              <circle cx="60" cy="60" r="52" fill="none" stroke="var(--mp-ring-bg)" strokeWidth="13" />
              <circle cx="60" cy="60" r="52" fill="none" stroke="var(--mp-ring)" strokeWidth="13" pathLength="100" strokeDasharray="87 13" transform="rotate(-90 60 60)" />
              <text x="60" y="72" textAnchor="middle">87</text>
            </svg>
            <p>Your Fair Play Score. Play fair and it goes up. Break the rules and it drops. It sets your tier and your limits, and others can see it.</p>
          </div>
          <div className="mp-seg"><i /><i /><i /><i className="on" /></div>
          <ul className="mp-tiers">
            <li><b>Newcomer</b><span>0 to 40</span><span>Sign up and place your first bet</span></li>
            <li><b>Regular</b><span>41 to 65</span><span>Bonus credits on a winning streak</span></li>
            <li><b>Trusted</b><span>66 to 85</span><span>Bigger bets and priority support</span></li>
            <li><b>Elite</b><span>86 to 100</span><span>Extra perks for top players</span></li>
          </ul>
        </div>
        <div className="mp-card mp-top">
          <h3>Top bettors this week</h3>
          <table>
            <thead><tr><th>#</th><th>Bettor</th><th>Total profit</th><th>Win rate</th></tr></thead>
            <tbody>
              {BETTORS.map(([n, who, profit, rate]) => (
                <tr key={who}><td>{n}</td><td>@{who}</td><td className="mp-profit">{profit}</td><td>{rate}</td></tr>
              ))}
            </tbody>
          </table>
          <small>Past results don&apos;t predict yours. Many bets lose.</small>
        </div>
        <div className="mp-lines mp-strikes">
          <div><h3>Strike 1: Warning</h3><p>Score drops and the account is flagged.</p></div>
          <div><h3>Strike 2: Suspension</h3><p>No betting or streaming for at least 7 days.</p></div>
          <div><h3>Strike 3: Ban</h3><p>The account is closed for good.</p></div>
        </div>
      </section>

      {/* responsible gambling */}
      <section className="mp-control">
        <h2>Stay in Control.</h2>
        <b>18+</b><p>FastBet is for adults only.</p>
        <b>Your limit</b><p>Set how much you can spend, and lower it whenever you like.</p>
        <b>24 hours</b><p>The wait before a higher limit takes effect.</p>
        <a href="#" title="Page not written yet">Read about responsible gambling</a>
      </section>

      {/* faq */}
      <section className="mp-faq" id="mp-faq">
        <Chip>FAQ</Chip>
        <h2>Got Questions?<br /><span className="mp-dk">We Have Answers.</span></h2>
        <MobileFaq items={FAQ} />
      </section>

      {/* call to action + footer */}
      <section className="mp-end">
        <div className="mp-cta">
          <h2>The Game Is Live Soon. Are You In?</h2>
          <p>Leave your email and we&apos;ll tell you when FastBet opens. You must be 18 or older.</p>
          <WaitlistForm />
        </div>
        <div className="mp-card mp-stat">
          <img src={`${M}cta-avatars.png`} alt="" />
          <b>1000+</b><span>Streamers and bettors</span>
        </div>
        <footer className="mp-foot">
          <Logo />
          <h2>Real-time <em>console</em> betting.<br />One <em>tap</em> to play,<br /><em>instant</em> to settle.</h2>
          <div className="mp-foot-cols">
            <div><h4>Product</h4><a href="#mp-how">How it works</a><a href="#mp-games">Games</a><a href="#mp-device">FastBox</a><a href="#mp-streamers">For streamers</a><a href="#mp-rewards">Rewards</a><a href="/leaderboard">Leaderboard</a></div>
            <div><h4>Help</h4><a href="#mp-faq">FAQ</a><a href="#" title="Page not written yet">About</a><a href="#" title="Page not written yet">Contact</a><a href="#" title="Page not written yet">Responsible gambling</a></div>
            <div><h4>Legal</h4><a href="#" title="Page not written yet">Terms of service</a><a href="#" title="Page not written yet">Privacy policy</a><a href="#" title="Page not written yet">Cookie policy</a></div>
          </div>
          <div className="mp-age"><span>18+</span><p>Betting involves risk and can be addictive. Only bet money you can afford to lose. Responsible gambling</p></div>
          <p className="mp-copy">© 2026 FastBet. All rights reserved.</p>
          <div className="mp-mark" aria-hidden="true">FASTBET</div>
        </footer>
      </section>
    </div>
  );
}
