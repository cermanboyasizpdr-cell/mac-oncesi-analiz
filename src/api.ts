import type {
  AppSettingsResponse,
  ArchiveOverview,
  BogeyPair,
  CalibrationResponse,
  LearningOverviewResponse,
  LiveTickerResponse,
  MatchDetailResponse,
  MatchLiveResponse,
  MatchSummary,
  PatternMatrixResponse,
  PredictionsLedgerResponse,
} from "./types";

const BASE =
  typeof window !== "undefined" && window.location.protocol === "tauri:"
    ? "http://127.0.0.1:8765"
    : "";

const GROQ_STORAGE_KEY = "mac_oncesi_browser_groq_v1";
const ADMIN_TOKEN_STORAGE_KEY = "mac_oncesi_admin_token_v1";

export interface BrowserGroqPrefs {
  apiKey: string;
  fastModel: string;
  analystModel: string;
}

export function getBrowserGroqPrefs(): BrowserGroqPrefs {
  if (typeof window === "undefined") {
    return { apiKey: "", fastModel: "", analystModel: "" };
  }
  try {
    const raw = window.localStorage.getItem(GROQ_STORAGE_KEY);
    if (!raw) return { apiKey: "", fastModel: "", analystModel: "" };
    const parsed = JSON.parse(raw) as Partial<BrowserGroqPrefs>;
    return {
      apiKey: (parsed.apiKey || "").trim(),
      fastModel: (parsed.fastModel || "").trim(),
      analystModel: (parsed.analystModel || "").trim(),
    };
  } catch {
    return { apiKey: "", fastModel: "", analystModel: "" };
  }
}

export function saveBrowserGroqPrefs(prefs: BrowserGroqPrefs): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(
    GROQ_STORAGE_KEY,
    JSON.stringify({
      apiKey: prefs.apiKey.trim(),
      fastModel: prefs.fastModel.trim(),
      analystModel: prefs.analystModel.trim(),
    })
  );
}

export function clearBrowserGroqPrefs(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(GROQ_STORAGE_KEY);
}

export function maskBrowserKey(key: string): string {
  const clean = (key || "").trim();
  if (!clean) return "";
  if (clean.length <= 10) return "*".repeat(clean.length);
  return `${clean.slice(0, 6)}...${clean.slice(-4)}`;
}

export function getAdminToken(): string {
  if (typeof window === "undefined") return "";
  return (window.localStorage.getItem(ADMIN_TOKEN_STORAGE_KEY) || "").trim();
}

export function setAdminToken(token: string): void {
  if (typeof window === "undefined") return;
  const clean = token.trim();
  if (clean) {
    window.localStorage.setItem(ADMIN_TOKEN_STORAGE_KEY, clean);
  } else {
    window.localStorage.removeItem(ADMIN_TOKEN_STORAGE_KEY);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const signal =
    init?.signal ??
    (typeof AbortSignal !== "undefined" && "timeout" in AbortSignal
      ? AbortSignal.timeout(30000)
      : undefined);

  const extraHeaders: Record<string, string> = {};
  const groqPrefs = getBrowserGroqPrefs();
  if (
    groqPrefs.apiKey &&
    (path.startsWith("/api/groq/") || path.endsWith("/ai-analyze"))
  ) {
    extraHeaders["X-Groq-Api-Key"] = groqPrefs.apiKey;
  }
  if (path.endsWith("/ai-analyze")) {
    if (groqPrefs.fastModel) extraHeaders["X-Groq-Fast-Model"] = groqPrefs.fastModel;
    if (groqPrefs.analystModel) extraHeaders["X-Groq-Analyst-Model"] = groqPrefs.analystModel;
  }
  const adminToken = getAdminToken();
  if (adminToken) {
    extraHeaders["X-Admin-Token"] = adminToken;
  }

  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...extraHeaders, ...(init?.headers || {}) },
    ...init,
    signal,
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () =>
    request<{ status: string; total_matches: number; finished_matches: number }>("/api/health"),

  verifyAdminToken: (token: string) =>
    request<{ ok: boolean }>("/api/admin/verify", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),

  getSettings: () => request<AppSettingsResponse>("/api/settings"),

  updateSettings: (payload: Record<string, unknown>) =>
    request<AppSettingsResponse>("/api/settings", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  testGroq: (apiKey?: string) =>
    request<{ ok: boolean; models: string[]; count: number }>("/api/groq/test", {
      method: "POST",
      body: JSON.stringify({ api_key: apiKey || null }),
    }),

  getGroqModels: () =>
    request<{ models: string[]; from_live_api: boolean }>("/api/groq/models"),

  syncDate: (date?: string) =>
    request<{ date: string; results: Array<{ adapter: string; status: string; count: number; message: string }> }>(
      "/api/sync/date",
      { method: "POST", body: JSON.stringify({ date: date || null }) }
    ),

  backfill: (days: number) =>
    request<{ days: number; total_upserted: number }>("/api/sync/backfill", {
      method: "POST",
      body: JSON.stringify({ days, include_today: true }),
    }),

  listMatches: (params: {
    date: string;
    sport: string;
    status?: string;
    search: string;
    only_with_odds: boolean;
  }) => {
    const qs = new URLSearchParams({
      date: params.date,
      sport: params.sport,
      status: params.status || "all",
      search: params.search,
      only_with_odds: String(params.only_with_odds),
    });
    return request<{ date: string; count: number; matches: MatchSummary[] }>(
      `/api/matches?${qs.toString()}`
    );
  },

  getLiveTicker: (date?: string, force = false) => {
    const qs = new URLSearchParams();
    if (date) qs.set("date", date);
    if (force) qs.set("force", "true");
    const q = qs.toString();
    return request<LiveTickerResponse>(`/api/live/ticker${q ? `?${q}` : ""}`);
  },

  getMatchLive: (matchId: string, force = false) =>
    request<MatchLiveResponse>(
      `/api/matches/${encodeURIComponent(matchId)}/live${force ? "?force=true" : ""}`
    ),

  getMatchAnalysis: (matchId: string, lookbackDays: number) =>
    request<MatchDetailResponse>(
      `/api/matches/${encodeURIComponent(matchId)}/analysis?lookback_days=${lookbackDays}`
    ),

  enrichMatch: (matchId: string) =>
    request<{ details: Record<string, unknown> }>(
      `/api/matches/${encodeURIComponent(matchId)}/enrich`,
      { method: "POST" }
    ),

  addManualNews: (
    matchId: string,
    payload: { team: string; kind: string; title: string; snippet: string; severity: string }
  ) =>
    request<{ ok: boolean }>(`/api/matches/${encodeURIComponent(matchId)}/news`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  addManualOdds: (
    matchId: string,
    payload: {
      market: string;
      home_odd?: number | null;
      draw_odd?: number | null;
      away_odd?: number | null;
      over_odd?: number | null;
      under_odd?: number | null;
    }
  ) =>
    request<{ ok: boolean }>(`/api/matches/${encodeURIComponent(matchId)}/odds`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runAIAnalysis: (matchId: string, lookbackDays: number) =>
    request<Pick<MatchDetailResponse, "ai_report" | "news_injuries">>(
      `/api/matches/${encodeURIComponent(matchId)}/ai-analyze`,
      {
        method: "POST",
        body: JSON.stringify({ lookback_days: lookbackDays, refresh_news: true }),
      }
    ),

  getArchiveOverview: (lookbackDays: number) =>
    request<ArchiveOverview>(`/api/archive/overview?lookback_days=${lookbackDays}`),

  updateMatchContext: (matchId: string, payload: Record<string, unknown>) =>
    request<{ ok: boolean }>(`/api/matches/${encodeURIComponent(matchId)}/context`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runCalibration: (lookbackDays: number, sport = "football", applyBest = true) =>
    request<CalibrationResponse>("/api/calibration/run", {
      method: "POST",
      body: JSON.stringify({ lookback_days: lookbackDays, sport, apply_best: applyBest }),
    }),

  getLatestCalibration: () =>
    request<{ run: CalibrationResponse | null }>("/api/calibration/latest"),

  getPatternMatrix: (lookbackDays: number) =>
    request<PatternMatrixResponse>(`/api/archive/patterns?lookback_days=${lookbackDays}`),

  listBogeyPairs: () => request<{ pairs: BogeyPair[] }>("/api/bogey-pairs"),

  addBogeyPair: (payload: {
    team_a: string;
    team_b: string;
    upset_team: string;
    bogey_strength: number;
    note: string;
  }) =>
    request<{ ok: boolean; pairs: BogeyPair[] }>("/api/bogey-pairs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getLearningOverview: () =>
    request<LearningOverviewResponse>("/api/learning/overview"),

  triggerLearningEvolution: () =>
    request<{ ran_calibration: boolean; summary?: string }>("/api/learning/evolve", {
      method: "POST",
    }),

  listPredictions: (params: { date: string; outcome: string; sport: string }) => {
    const qs = new URLSearchParams({
      date: params.date,
      outcome: params.outcome,
      sport: params.sport,
    });
    return request<PredictionsLedgerResponse>(`/api/predictions?${qs.toString()}`);
  },

  scanDayPredictions: (date: string, lookbackDays = 7) =>
    request<{ date: string; scanned: number; evaluated: { graded: number; hits: number } }>(
      `/api/predictions/scan-day?lookback_days=${lookbackDays}`,
      { method: "POST", body: JSON.stringify({ date }) }
    ),
};
