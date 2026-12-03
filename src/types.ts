export type Sport = "football" | "basketball";

export interface OddsSnapshot {
  home_odd: number | null;
  draw_odd: number | null;
  away_odd: number | null;
  over_odd: number | null;
  under_odd: number | null;
  line_value: number | null;
  captured_at: string;
}

export interface MarketOddsSummary {
  bookmaker: string;
  opening: OddsSnapshot | null;
  latest: OddsSnapshot | null;
  snapshots_count: number;
}

export interface MatchSummary {
  id: string;
  source: string;
  sport: Sport;
  country: string;
  league: string;
  match_date: string;
  kickoff_time: string;
  home_team: string;
  away_team: string;
  status: "scheduled" | "live" | "finished";
  status_detail: string;
  home_score: number | null;
  away_score: number | null;
  ht_home_score: number | null;
  ht_away_score: number | null;
  red_cards?: { home: number; away: number } | null;
  odds: Record<string, MarketOddsSummary>;
  news_count: number;
  has_ai_report: boolean;
}

export interface TeamForm {
  games: number;
  ppg: number | null;
  win_rate: number | null;
  avg_scored: number | null;
  avg_conceded: number | null;
  over25_rate: number | null;
  btts_rate: number | null;
  wdl: string[];
}

export interface PredictionScaleItem {
  market: string;
  odd: number | null;
  probability: number;
  market_implied: number | null;
  pattern_rate: number | null;
  edge_pct: number | null;
  confidence: number;
  verdict: "Güçlü Uyum" | "Orta Değer" | "Riskli" | "Pas Geç";
}

export interface HistoricalMatchedGame {
  id: string;
  match_date: string;
  league: string;
  home_team: string;
  away_team: string;
  home_score: number;
  away_score: number;
  ht_score: string | null;
  similarity: number;
  home_odd: number | null;
  draw_odd: number | null;
  away_odd: number | null;
  over_odd: number | null;
  under_odd: number | null;
  total_points: number;
}

export interface MatchContextFactors {
  match_id: string;
  bogey_score: number;
  bogey_note: string;
  is_post_international: number;
  home_intl_players: number;
  away_intl_players: number;
  weather_city: string;
  weather_temp_c: number | null;
  weather_precip_mm: number | null;
  weather_wind_kmh: number | null;
  weather_fav_penalty: number;
  home_need_score: number;
  away_need_score: number;
  home_league_rank: number | null;
  away_league_rank: number | null;
  notes: string;
}

export interface UpsetEquationComponent {
  key: string;
  label: string;
  weight: number;
  score: number;
  detail: string;
}

export interface UpsetEquation {
  favorite_side: "home" | "away" | "balanced";
  raw_pressure: number;
  upset_risk_score: number;
  shift_home: number;
  shift_draw: number;
  shift_away: number;
  shift_over: number;
  components: UpsetEquationComponent[];
}

export interface TeamDeepStats {
  games: number;
  record?: { wins: number; draws: number; losses: number };
  averages: {
    scored?: number;
    conceded?: number;
    total_per_game?: number;
    ht_scored?: number | null;
    ht_conceded?: number | null;
    sh_scored?: number | null;
    sh_conceded?: number | null;
    shots?: number | null;
    shots_on_target?: number | null;
    corners?: number | null;
    possession?: number | null;
    fouls?: number | null;
    quarters_avg?: number[];
  };
  rates?: {
    win_pct?: number;
    draw_pct?: number;
    loss_pct?: number;
    clean_sheet_pct?: number;
    failed_to_score_pct?: number;
    over15_pct?: number;
    over25_pct?: number;
    over35_pct?: number;
    btts_pct?: number;
    ht_over05_pct?: number | null;
  };
  splits?: {
    home?: { games: number; win_pct: number | null; avg_scored: number | null; avg_conceded: number | null };
    away?: { games: number; win_pct: number | null; avg_scored: number | null; avg_conceded: number | null };
  };
  recent_matches: Array<{
    date: string;
    venue: string;
    opponent: string;
    score: string;
    ht_score: string | null;
    result: "W" | "D" | "L";
    gf: number;
    ga: number;
  }>;
}

export interface MatchAnalysis {
  match_id: string;
  lookback_days: number;
  weights_used: {
    w_market: number;
    w_pattern: number;
    w_upset: number;
  };
  overall_alignment: number;
  top_pick: PredictionScaleItem | null;
  odds_features: {
    has_main_odds: boolean;
    home_odd: number | null;
    draw_odd: number | null;
    away_odd: number | null;
    p_home: number | null;
    p_draw: number | null;
    p_away: number | null;
    home_drift_pct: number | null;
    away_drift_pct: number | null;
    over_odd: number | null;
    under_odd: number | null;
    line_value: number | null;
    p_over: number | null;
    p_under: number | null;
  };
  odds_summary: Record<string, MarketOddsSummary>;
  home_form: TeamForm;
  away_form: TeamForm;
  home_deep_stats: TeamDeepStats;
  away_deep_stats: TeamDeepStats;
  h2h_history: Array<{
    match_date: string;
    league: string;
    home_team: string;
    away_team: string;
    home_score: number;
    away_score: number;
    ht_home_score: number | null;
    ht_away_score: number | null;
  }>;
  injury_impact: {
    home_impact: number;
    away_impact: number;
    injury_items: number;
  };
  context_factors: MatchContextFactors;
  upset_equation: UpsetEquation;
  empirical: {
    sample_size: number;
    reliability: string;
    home_win_pct?: number | null;
    draw_pct?: number | null;
    away_win_pct?: number | null;
    over25_pct?: number | null;
    under25_pct?: number | null;
    btts_yes_pct?: number | null;
    avg_total_goals?: number | null;
    avg_total_points?: number | null;
    avg_home_margin?: number | null;
  };
  insights: string[];
  prediction_scale: PredictionScaleItem[];
  matched_matches: HistoricalMatchedGame[];
  stats: Record<string, Record<string, number>>;
  records: Record<string, string>;
  quarters: Array<{ period: string; home: number; away: number }>;
}

export interface NewsInjuryItem {
  id: number;
  match_id: string;
  team: string;
  kind: "injury" | "suspension" | "news";
  player_name: string;
  severity: "high" | "medium" | "low";
  title: string;
  snippet: string;
  source: string;
  url: string;
  published_at: string;
}

export interface AIReportData {
  model_fast: string;
  model_analyst: string;
  news_summary: string;
  analyst_report: {
    mac_hikayesi?: string;
    kadro_ve_sakatlik_ozeti?: string;
    pattern_ve_oran_uyumu?: string;
    tahmin_skalasi_yorumu?: string;
    dikkat_edilecek_riskler?: string[];
    onerilen_yaklasim?: string;
  };
  created_at: string;
}

export interface MatchDetailResponse {
  match: MatchSummary & { status_detail: string };
  analysis: MatchAnalysis;
  news_injuries: NewsInjuryItem[];
  ai_report: AIReportData | null;
}

export interface PatternBandRow {
  band: string;
  n: number;
  ms1_pct?: number;
  msx_pct?: number;
  ms2_pct?: number;
  over25_pct?: number;
  btts_pct?: number;
  ht_over05_pct?: number | null;
}

export interface PatternMatrixResponse {
  lookback_days: number;
  football_total: number;
  football_bands: PatternBandRow[];
  ht_ft_total: number;
  ht_ft_distribution: Array<{ pattern: string; count: number; pct: number }>;
  basketball_patterns: {
    n: number;
    home_win_pct: number | null;
    avg_total_pts: number | null;
    high_tempo_165_pct: number | null;
    ht_leader_hold_pct: number | null;
  };
}

export interface BogeyPair {
  id: number;
  team_a: string;
  team_b: string;
  upset_team: string;
  bogey_strength: number;
  note: string;
}

export interface LiveEventItem {
  event_id: number;
  match_id: string;
  league: string;
  home_team: string;
  away_team: string;
  clock_time: string;
  home_score: number;
  away_score: number;
  minute: string;
}

export interface LiveTickerResponse {
  date: string;
  live_count: number;
  live_matches: Array<{
    id: string;
    sport: Sport;
    league: string;
    home_team: string;
    away_team: string;
    status_detail: string;
    home_score: number | null;
    away_score: number | null;
    ht_home_score: number | null;
    ht_away_score: number | null;
    red_cards: { home: number; away: number };
  }>;
  recent_events: LiveEventItem[];
}

export interface MatchLiveResponse {
  match: {
    id: string;
    status: "scheduled" | "live" | "finished";
    status_detail: string;
    home_score: number | null;
    away_score: number | null;
    ht_home_score: number | null;
    ht_away_score: number | null;
    red_cards: { home: number; away: number };
    quarters: Array<{ period: string; home: number; away: number }>;
    stats: Record<string, Record<string, number>>;
  };
  espn_live: {
    espn_event_id?: string;
    clock_detail?: string;
    key_events?: Array<{
      minute: string;
      type: string;
      team: string;
      text: string;
      is_goal: boolean;
    }>;
    leaders?: Array<{ team: string; items: string[] }>;
  };
  mackolik_events: LiveEventItem[];
}

export interface PredictionLedgerItem {
  id: number;
  match_id: string;
  sport: Sport;
  match_date: string;
  kickoff_time: string;
  league: string;
  home_team: string;
  away_team: string;
  match_status: "scheduled" | "live" | "finished";
  status_detail: string;
  home_score: number | null;
  away_score: number | null;
  ht_home_score: number | null;
  ht_away_score: number | null;
  market: string;
  predicted_prob: number;
  odd: number | null;
  upset_risk_score: number;
  outcome: "pending" | "won" | "lost";
  odds_line: {
    home: number | null;
    draw: number | null;
    away: number | null;
    over25: number | null;
    under25: number | null;
  };
  created_at: string;
}

export interface PredictionsLedgerResponse {
  summary: {
    total: number;
    won: number;
    lost: number;
    pending: number;
    hit_rate_pct: number | null;
    avg_winning_odd: number | null;
    roi_pct: number | null;
    net_units: number | null;
  };
  predictions: PredictionLedgerItem[];
}

export interface LearningOverviewResponse {
  stats: {
    total_logged: number;
    won: number;
    lost: number;
    pending: number;
    accuracy_pct: number | null;
  };
  recent_predictions: Array<{
    id: number;
    match_id: string;
    home_team: string;
    away_team: string;
    home_score: number | null;
    away_score: number | null;
    league: string;
    match_date: string;
    market: string;
    predicted_prob: number;
    odd: number | null;
    outcome: "pending" | "won" | "lost";
  }>;
  learning_history: Array<{
    id: number;
    run_date: string;
    finished_pool: number;
    graded_count: number;
    hits_count: number;
    brier_score: number | null;
    upset_catch_rate: number | null;
    summary: string;
  }>;
  emerging_bogey_teams: Array<{
    team: string;
    away_upsets_vs_fav: number;
  }>;
}

export interface CalibrationGridRow {
  label: string;
  w_market: number;
  w_pattern: number;
  w_upset: number;
  brier_score: number;
  hit_rate: number;
  upset_catch_rate: number;
}

export interface CalibrationResponse {
  lookback_days: number;
  sample_matches: number;
  total_upsets?: number;
  baseline_fav_hit_rate: number;
  best?: CalibrationGridRow;
  best_w_market?: number;
  best_w_pattern?: number;
  best_w_upset?: number;
  brier_score?: number;
  hit_rate?: number;
  upset_catch_rate?: number;
  grid: CalibrationGridRow[];
}

export interface AppSettingsResponse {
  has_groq_key: boolean;
  groq_api_key_masked: string;
  groq_fast_model: string;
  groq_analyst_model: string;
  public_web_mode?: boolean;
  admin_protected?: boolean;
  enabled_adapters: Record<string, boolean>;
  custom_rss_feeds: string[];
  default_lookback_days: number;
  calibration: {
    w_market: number;
    w_pattern: number;
    w_upset: number;
    last_calibrated_at: string;
    sample_matches: number;
    best_brier_score: number | null;
    upset_catch_rate: number | null;
  };
}

export interface ArchiveOverview {
  counts: Array<{ sport: string; status: string; cnt: number }>;
  odds_snapshots: number;
  recent_syncs: Array<{
    id: number;
    adapter: string;
    target_date: string;
    status: string;
    matches_upserted: number;
    message: string;
    ran_at: string;
  }>;
  window_stats: {
    lookback_days: number;
    football_finished: number;
    football_over25_pct: number | null;
    football_btts_pct: number | null;
    football_strong_fav_count: number;
    football_strong_fav_win_pct: number | null;
    basketball_finished: number;
    basketball_home_win_pct: number | null;
    basketball_avg_total_pts: number | null;
  };
}
