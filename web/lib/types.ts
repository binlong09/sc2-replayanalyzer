export interface PlayerInfo {
  pid: number;
  name: string;
  race: string;
  mmr: number | null;
  apm: number | null;
  result: "win" | "loss" | "unknown";
}

export interface GameEvent {
  time_s: number;
  gameloop: number;
  pid: number;
  kind:
    | "unit"
    | "building_started"
    | "building_done"
    | "morph"
    | "upgrade"
    | "ability"
    | "kill"
    | "supply_block";
  name: string;
  target?: string;
  end_time_s?: number;
  supply?: number;
  caster?: string;
}

export interface Finding {
  code: string;
  pid: number;
  start_s: number;
  end_s: number;
  severity: "minor" | "moderate" | "major";
  message: string;
  data?: Record<string, unknown>;
}

export interface TimeseriesRow {
  time_s: number;
  supply: number;
  supply_cap: number;
  workers_active: number;
  minerals_floated: number;
  gas_floated: number;
  mineral_income: number;
  gas_income: number;
  army_value: number;
}

export interface Report {
  replay: string;
  replay_hash: string;
  map: string;
  played_at: string;
  game_length_s: number;
  base_build: number | null;
  winner_pid: number | null;
  players: PlayerInfo[];
  events: GameEvent[];
  findings: Finding[];
  timeseries: Record<string, TimeseriesRow[]>;
}

export interface GameRow {
  hash: string;
  map: string;
  played_at: string;
  game_length_s: number;
  base_build: number | null;
  winner_pid: number | null;
  players: PlayerInfo[];
  findingCounts: Record<string, number>; // severity -> count (all players)
}
