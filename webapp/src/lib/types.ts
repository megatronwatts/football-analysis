export type Team = "home" | "away";

/** online: the box reported in within the last minute; signal: it sees a picture; live: Go Live is on. */
export interface Device { id: string; name: string; pod_id: string | null; created: number; online: boolean; signal: boolean; live: boolean }
export interface Me { email: string; name: string; username: string; bio: string; devices: Device[] }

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
export type Market = "result" | "next_goal";
export type BetStatus = "open" | "won" | "lost" | "void";

export interface Wallet { balance: number; claim_amount: number; can_claim: boolean; next_claim_at: number | null; currency: string }
export interface WalletItem { id: string; kind: string; label: string; note: string; amount: number; created: number; status: string; ref: string | null }

export interface GameCard {
  device_id: string; name: string; streamer: string; game: string; score: [number, number]; minute: string | null;
  stream_live: boolean; betting_open: boolean; bets: number; bettors: number; wagered: number;
}
export interface MarketOption { pick: string; label: string; odds: number }
export interface MarketOffer { title: string; open: boolean; reason: string; options: MarketOption[] }
export type Markets = Record<Market, MarketOffer>;

export interface Bet {
  id: string; device_id: string; game: string; market: Market; market_title: string; pick: string; pick_label: string;
  odds: number; stake: number; status: BetStatus; potential: number; payout: number; placed_at: number; settled_at: number | null;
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
}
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
  push: { bet_settled: boolean; wallet: boolean; game_live: boolean; rank: boolean };
  email: { bet_settled: boolean };
  sound: boolean; haptics: boolean; language: string; interests: string[];
}
export const GAME_NAMES = ["Football", "Basketball", "Tennis", "Car Racing", "WWE/Fighting", "Volleyball"];
