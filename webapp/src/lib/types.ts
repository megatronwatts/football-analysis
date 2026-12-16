export type Team = "home" | "away";

/** online: the box reported in within the last minute; signal: it sees a picture; live: Go Live is on. */
export interface Device { id: string; name: string; pod_id: string | null; created: number; online: boolean; signal: boolean; live: boolean }
export interface Me { email: string; name: string; devices: Device[] }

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

export interface LiveState {
  stream_live: boolean;
  analysis_active: boolean;
  phase: string | null;
  period_name: string | null;
  score: [number, number] | null;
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
  events?: MatchEvent[];
  stats?: Totals;
}
