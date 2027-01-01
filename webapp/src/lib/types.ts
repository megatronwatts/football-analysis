export type Team = "home" | "away";

/** online: the box reported in within the last minute; signal: it sees a picture; live: Go Live is on. */
export interface Device { id: string; name: string; pod_id: string | null; created: number; online: boolean; signal: boolean; live: boolean;
  version?: string | null; latest?: string | null; can_restart?: boolean; can_update?: boolean; update_available?: boolean; command?: "restart" | "update" | null; note?: string }
export interface Me { email: string; name: string; username: string; bio: string; email_verified?: boolean; mail_ready?: boolean; devices: Device[] }

export type BoxStatus = "none" | "stopped" | "starting" | "ready";

export interface Session {
  device_id: string;
  name: string;
  status: BoxStatus;
  online: boolean;
  signal: boolean;
  live: boolean;
  view_expires?: number;
  state_url?: string;
  summary_url?: string;
  stream_url?: string;
}

export interface MatchRow { id: string; created: number; score: string | null }

export interface MatchEvent {
  event: string;
  team?: Team;
  score?: string;
  minute?: string;
  timestamp?: string;
  time?: number;
  name?: string;
  unseen?: boolean;
  joined_late?: boolean;
  from?: string;
  to?: string;
}

export interface Marker { id: number; x: number; y: number; vx: number; vy: number }
export interface Minimap { home?: Marker[]; away?: Marker[]; ball?: [number, number] | null }
export interface Shape { line_height?: number; block_height?: number; length?: number; width?: number; compactness?: number }

export interface LiveStats {
  ball_zone?: "defensive_third" | "middle_third" | "final_third";
  nearest_defender_m?: number | null;
  pressing?: Record<Team, { within_15m: number }>;
  momentum?: number;
  shape?: Partial<Record<Team, Shape>>;
  carrier_id?: number;
}

/** Team read off the scoreboard (3-letter code), once the reader has settled on it. */
export interface TeamInfo { code: string; name: string | null }

export interface LiveState {
  stream_live: boolean;
  analysis_active: boolean;
  phase: string | null;
  period_name: string | null;
  score: [number, number] | null;
  home_team?: TeamInfo | null;
  away_team?: TeamInfo | null;
  clock: string | null;
  minute: string | null;
  possession: Team | null;
  pressure: number | null;
  shot_likelihood: number | null;
  stats: LiveStats | null;
  minimap?: Minimap | null;
  home_attacks_right?: boolean | null;
  events: MatchEvent[];
}

type Pair<T = number> = Partial<Record<Team, T>>;

export interface Totals {
  per_minute_note?: string;
  possession_pct?: Pair;
  field_tilt_pct?: Pair;
  passes?: Pair<{ attempted: number; completion_pct: number }>;
  dangerous_attacks?: Pair;
  balls_won_high?: Pair;
  turnovers?: Pair;
  ppda?: Pair<number | null>;
  avg_pressure_applied?: Pair;
  avg_shape?: Pair<{ line_height_m?: number }>;
  distance_km_minimap?: Pair;
  best_shots?: { team: Team; likelihood: number }[];
}

export interface MatchDetail {
  id: string;
  device_id: string;
  created: number;
  score: [number, number] | null;
  home_team?: TeamInfo | null;
  away_team?: TeamInfo | null;
  events?: MatchEvent[];
  stats?: Totals;
}

// ---- play-coin betting (no real money anywhere) ----
export type Market = "result" | "next_goal" | "next_corner" | "next_throw_in" | "next_free_kick";
export type BetStatus = "open" | "won" | "lost" | "void";

export interface Wallet { balance: number; claim_amount: number; can_claim: boolean; next_claim_at: number | null; currency: string }
export interface WalletItem { id: string; kind: string; label: string; note: string; amount: number; created: number; status: string; ref: string | null }

export interface GameCard {
  device_id: string; name: string; streamer: string; game: string; score: [number, number]; minute: string | null;
  stream_live: boolean; betting_open: boolean; bets: number; bettors: number; wagered: number;
  viewers?: number; invite_only?: boolean; since?: number; home?: string | null; away?: string | null;
}
export interface MarketOption { pick: string; label: string; odds: number }
export interface MarketOffer { title: string; open: boolean; reason: string; options: MarketOption[] }
/** The set-piece markets are only there when the game can be followed closely enough. */
export type Markets = Partial<Record<Market, MarketOffer>>;

export interface Bet {
  id: string; device_id: string; game: string; market: Market; market_title: string; pick: string; pick_label: string;
  odds: number; stake: number; currency?: string; status: BetStatus; potential: number; payout: number; placed_at: number; settled_at: number | null;
  minute_at_bet: string | null; note: string; stream: string; streamer: string | null;
  live?: { score: [number, number]; minute: string | null };
  timeline?: { label: string; at?: number; tone: "ok" | "warn" | "bad" | "muted"; note: string }[];
  final_score?: string | null;
}
export interface GameDetail extends GameCard {
  live: boolean; status: "ready" | "starting" | "offline"; own: boolean; markets: Markets; balance: number; my_open: Bet[];
  min_stake: number; max_stake: number; state_url?: string; summary_url?: string; stream_url?: string; view_expires?: number;
}
export interface Activity {
  wagered: number; bets: number; bettors: number;
  recent: { username: string; stake: number; pick_label: string; market_title: string; placed_at: number }[];
  viewers?: number; reactions_on?: boolean; reactions?: Record<Team, Record<Emoji, number>>;
  comments?: { id: string; username: string; body: string; created: number }[];
}
export type Emoji = "fire" | "love" | "clap" | "zap" | "wow";
export const EMOJI: [Emoji, string, string][] = [["fire", "🔥", "Fire"], ["love", "❤️", "Love"], ["clap", "👏", "Clap"], ["zap", "⚡", "Electric"], ["wow", "🤩", "Wow"]];

export type Visibility = "public" | "invite";
export interface Schedule { id: string; game: string; starts_at: number; visibility: Visibility; interested: number; reminded: boolean; own: boolean; streamer: string }
export interface StreamStats { streams: number; viewers: number; most_played: string | null; invite: string }
export interface StreamSummary { duration: number; peak_viewers: number; play: { wagered: number }; cash: { wagered: number } }

// ---- Naira wallet (every amount in kobo) ----
export interface CashWallet {
  balance_kobo: number; kyc: string; age_confirmed: boolean; excluded_until: number | null; withdrawn_kobo: number; kyc_free_withdrawal_kobo: number;
  limits: { daily_deposit_kobo: number; weekly_deposit_kobo: number; daily_stake_kobo: number | null; pending: Record<string, number> | null; pending_effective: number | null };
}
export interface Deposit { id: string; amount_kobo: number; status: "pending" | "succeeded" | "failed"; created: number; checkout_url?: string;
  transfer?: { bank_name: string; account_number: string; account_name: string; reference: string } }
export interface Withdrawal { id: string; amount_kobo: number; status: "pending" | "processing" | "paid" | "rejected" | "failed"; bank_name: string; account_last4: string; account_name: string; reason: string; created: number }
export interface BankAccount { id: string; bank_name: string; account_last4: string; account_name: string; is_default: boolean }
export interface BetsResponse {
  summary: { wagered: number; won: number; win_rate: number };
  counts: { all: number; settled: number; active: number };
  bets: Bet[];
}

export interface BoardRow { rank: number; username: string; name: string; wagered: number; won: number; tier: "Gold" | "Silver" | "Bronze"; win_rate: number }
export interface Board { podium: BoardRow[]; rows: BoardRow[]; total: number; page: number; per_page: number; me: BoardRow | null; me_username: string }
export interface Bettor {
  username: string; name: string; bio: string; tier: BoardRow["tier"]; rank: number | null; week_rank: number | null;
  total_won: number; win_rate: number; bets_placed: number; best_odds: number; biggest_win: number; recent: Bet[]; you: boolean;
}

export type NoteCategory = "bets" | "games" | "wallet";
export interface Note {
  id: string; kind: string; category: NoteCategory; title: string; body: string; amount: number | null; ref: string | null;
  created: number; is_read: boolean;
}
export interface Notes { unread: Record<"all" | NoteCategory, number>; items: Note[] }

export interface Prefs {
  push: { bet_settled: boolean; wallet: boolean; game_live: boolean; rank: boolean; reminder: boolean };
  email: { bet_settled: boolean; wallet: boolean };
  sound: boolean; haptics: boolean; language: string; interests: string[];
  watch: string[]; default_stake: number; confirm_bet: boolean; public_profile: boolean;
  visibility: Visibility; schedule_ahead: boolean; auto_start: boolean; reactions: boolean; stream_setup: boolean; stream_game: string;
  role: "" | "bettor" | "streamer"; email_2fa: boolean;
}
export const GAME_NAMES = ["Football", "Basketball", "Tennis", "Car Racing", "WWE/Fighting", "Volleyball"];
