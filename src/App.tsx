import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  BarChart3,
  CheckSquare,
  Database,
  Info,
  Radio,
  RefreshCw,
  Search,
  Settings,
  Sparkles,
} from "lucide-react";
import { api, getBrowserGroqPrefs } from "./api";
import { ArchivePanel } from "./components/ArchivePanel";
import { InfoPanel } from "./components/InfoPanel";
import { MatchDetailPanel } from "./components/MatchDetailPanel";
import { PredictionsPanel } from "./components/PredictionsPanel";
import { SettingsPanel } from "./components/SettingsPanel";
import { TeamCrest } from "./components/TeamCrest";
import type {
  AppSettingsResponse,
  LiveTickerResponse,
  MatchDetailResponse,
  MatchSummary,
} from "./types";

type Tab = "studio" | "predictions" | "archive" | "info" | "settings";

function todayIso(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function App() {
  const [tab, setTab] = useState<Tab>("studio");
  const [selectedDate, setSelectedDate] = useState<string>(todayIso());
  const [sportFilter, setSportFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [onlyWithOdds, setOnlyWithOdds] = useState<boolean>(false);
  const [search, setSearch] = useState<string>("");
  const [matches, setMatches] = useState<MatchSummary[]>([]);
  const [selectedMatchId, setSelectedMatchId] = useState<string | null>(null);
  const [detail, setDetail] = useState<MatchDetailResponse | null>(null);
  const [lookbackDays, setLookbackDays] = useState<number>(7);
  const [syncing, setSyncing] = useState<boolean>(false);
  const [loadingDetail, setLoadingDetail] = useState<boolean>(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [settings, setSettings] = useState<AppSettingsResponse | null>(null);
  const [backendReady, setBackendReady] = useState<boolean>(false);
  const [syncToast, setSyncToast] = useState<string | null>(null);
  const [autoLive, setAutoLive] = useState<boolean>(true);
  const [ticker, setTicker] = useState<LiveTickerResponse | null>(null);
  const [prefsVersion, setPrefsVersion] = useState<number>(0);
  const [mobileShowDetail, setMobileShowDetail] = useState<boolean>(false);
  const detailSeqRef = useRef<number>(0);

  const hasEffectiveGroqKey = useMemo(() => {
    void prefsVersion;
    return Boolean(getBrowserGroqPrefs().apiKey || settings?.has_groq_key);
  }, [prefsVersion, settings?.has_groq_key]);

  const loadMatches = useCallback(async () => {
    try {
      const res = await api.listMatches({
        date: selectedDate,
        sport: sportFilter,
        status: statusFilter,
        search,
        only_with_odds: onlyWithOdds,
      });
      setMatches(res.matches);
      if (res.matches.length > 0 && !selectedMatchId) {
        setSelectedMatchId(res.matches[0].id);
      }
    } catch {
      // Backend may still be booting
    }
  }, [selectedDate, sportFilter, statusFilter, search, onlyWithOdds, selectedMatchId]);

  const loadDetail = useCallback(
    async (matchId: string, days = lookbackDays, silent = false) => {
      const seq = ++detailSeqRef.current;
      if (!silent) {
        setLoadingDetail(true);
        setDetailError(null);
      }
      try {
        const res = await api.getMatchAnalysis(matchId, days);
        if (seq === detailSeqRef.current) {
          setDetail(res);
          setDetailError(null);
        }
      } catch (e) {
        if (seq === detailSeqRef.current && !silent) {
          setDetailError(e instanceof Error ? e.message : "Maç detayı yüklenemedi");
        }
      } finally {
        if (seq === detailSeqRef.current && !silent) {
          setLoadingDetail(false);
        }
      }
    },
    [lookbackDays]
  );

  const refreshLiveTicker = useCallback(async (force = false) => {
    if (!backendReady) return;
    try {
      const t = await api.getLiveTicker(todayIso(), force);
      setTicker(t);
      if (selectedDate === todayIso() || statusFilter === "live") {
        await loadMatches();
      }
    } catch {
      // ignore transient polling errors
    }
  }, [backendReady, selectedDate, statusFilter, loadMatches]);

  useEffect(() => {
    let active = true;
    const boot = async () => {
      try {
        await api.health();
        if (!active) return;
        setBackendReady(true);
        const s = await api.getSettings();
        if (!active) return;
        setSettings(s);
        setLookbackDays(s.default_lookback_days || 7);
      } catch {
        setTimeout(boot, 1000);
      }
    };
    void boot();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (backendReady) {
      void loadMatches();
    }
  }, [backendReady, loadMatches]);

  useEffect(() => {
    if (backendReady && selectedMatchId) {
      void loadDetail(selectedMatchId, lookbackDays);
    }
  }, [backendReady, selectedMatchId, lookbackDays, loadDetail]);

  useEffect(() => {
    if (!backendReady) return;
    void refreshLiveTicker();
    if (!autoLive) return;
    const id = setInterval(() => {
      void refreshLiveTicker();
    }, 20000);
    return () => clearInterval(id);
  }, [backendReady, autoLive, refreshLiveTicker]);

  const handleSyncDate = async () => {
    setSyncing(true);
    setSyncToast(null);
    try {
      const res = await api.syncDate(selectedDate);
      const summary = res.results.map((r) => `${r.adapter}: ${r.count}`).join(" | ");
      setSyncToast(summary);
      await loadMatches();
      if (selectedDate === todayIso()) {
        const t = await api.getLiveTicker(todayIso());
        setTicker(t);
      }
    } catch (e) {
      setSyncToast(e instanceof Error ? e.message : "Senkronizasyon hatası");
    } finally {
      setSyncing(false);
    }
  };

  // Group fixtures by league (FotMob/Sofascore ledger style)
  const groupedLeagues = useMemo(() => {
    const groups: Array<{ league: string; items: MatchSummary[] }> = [];
    const map = new Map<string, MatchSummary[]>();
    for (const m of matches) {
      const arr = map.get(m.league);
      if (arr) {
        arr.push(m);
      } else {
        const next = [m];
        map.set(m.league, next);
        groups.push({ league: m.league, items: next });
      }
    }
    return groups;
  }, [matches]);

  const formatMinute = (m: MatchSummary) => {
    if (m.status === "finished") return "MS";
    if (m.status === "scheduled") return m.kickoff_time || "—";
    const d = m.status_detail || "";
    if (!d) return "CANLI";
    if (d.includes("'") || d.includes("P") || d === "IY") return d;
    return `${d}'`;
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#0b0e13] text-[#edf1f7]">
      {/* Fixed Slim Navigation Rail */}
      <aside className="flex w-14 shrink-0 flex-col items-center justify-between border-r border-[#232936] bg-[#0b0e13] py-3">
        <div className="flex flex-col items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded border border-[#232936] bg-[#12161f] font-mono text-xs font-bold text-[#c8f542]">
            MÖ
          </div>

          <nav className="mt-2 flex flex-col gap-1.5">
            <button
              onClick={() => setTab("studio")}
              title="Maç Analiz Masası"
              className={`rounded p-2.5 transition-colors ${
                tab === "studio"
                  ? "bg-[#181d28] text-[#c8f542]"
                  : "text-[#8b95a7] hover:bg-[#12161f] hover:text-[#edf1f7]"
              }`}
            >
              <BarChart3 className="h-4 w-4" />
            </button>
            <button
              onClick={() => setTab("predictions")}
              title="Tahminler & Tutanlar"
              className={`rounded p-2.5 transition-colors ${
                tab === "predictions"
                  ? "bg-[#181d28] text-[#c8f542]"
                  : "text-[#8b95a7] hover:bg-[#12161f] hover:text-[#edf1f7]"
              }`}
            >
              <CheckSquare className="h-4 w-4" />
            </button>
            <button
              onClick={() => setTab("archive")}
              title="Arşiv & Pattern Matrisi"
              className={`rounded p-2.5 transition-colors ${
                tab === "archive"
                  ? "bg-[#181d28] text-[#c8f542]"
                  : "text-[#8b95a7] hover:bg-[#12161f] hover:text-[#edf1f7]"
              }`}
            >
              <Database className="h-4 w-4" />
            </button>
            <button
              onClick={() => setTab("info")}
              title="Nasıl Çalışır & Uyarılar"
              className={`rounded p-2.5 transition-colors ${
                tab === "info"
                  ? "bg-[#181d28] text-[#c8f542]"
                  : "text-[#8b95a7] hover:bg-[#12161f] hover:text-[#edf1f7]"
              }`}
            >
              <Info className="h-4 w-4" />
            </button>
            <button
              onClick={() => setTab("settings")}
              title="Ayarlar & Groq API"
              className={`rounded p-2.5 transition-colors ${
                tab === "settings"
                  ? "bg-[#181d28] text-[#c8f542]"
                  : "text-[#8b95a7] hover:bg-[#12161f] hover:text-[#edf1f7]"
              }`}
            >
              <Settings className="h-4 w-4" />
            </button>
          </nav>
        </div>

        <div
          title={hasEffectiveGroqKey ? "Groq API Bağlı" : "Groq API Bağlı Değil"}
          className={`h-2.5 w-2.5 rounded-full ${
            hasEffectiveGroqKey ? "bg-[#4ade80]" : "bg-[#f59e0b]"
          }`}
        />
      </aside>

      {/* Main Content */}
      {tab === "studio" && (
        <div className="flex flex-1 flex-col overflow-hidden">
          {/* Top Broadcast Live Ticker Strip */}
          <div className="flex h-9 shrink-0 items-center justify-between gap-3 border-b border-[#232936] bg-[#12161f] px-3 text-xs">
            <div className="flex min-w-0 flex-1 items-center gap-2 overflow-x-auto">
              <span className="flex shrink-0 items-center gap-1.5 font-mono text-[11px] font-bold text-[#c8f542]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#c8f542]" />
                CANLI {ticker?.live_count ?? 0}
              </span>
              <span className="text-[#232936]">|</span>

              <div className="flex items-center gap-1.5 overflow-x-auto">
                {(ticker?.recent_events || []).slice(0, 6).map((ev) => (
                  <button
                    key={ev.event_id}
                    onClick={() => {
                      setSelectedDate(todayIso());
                      setSelectedMatchId(ev.match_id);
                      setMobileShowDetail(true);
                    }}
                    className="shrink-0 rounded-xs border border-[#232936] bg-[#0b0e13] px-2 py-0.5 text-[11px] text-[#edf1f7] transition-colors hover:border-[#363f52]"
                  >
                    <span className="mr-1.5 font-mono font-semibold text-[#c8f542]">
                      {ev.minute}
                    </span>
                    <span className="tabular-nums">
                      {ev.home_team} {ev.home_score}-{ev.away_score} {ev.away_team}
                    </span>
                  </button>
                ))}
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-3">
              <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-[#8b95a7]">
                <input
                  type="checkbox"
                  checked={autoLive}
                  onChange={(e) => setAutoLive(e.target.checked)}
                  className="accent-[#c8f542]"
                />
                Oto-Canlı
              </label>
              <button
                onClick={() => void refreshLiveTicker(true)}
                className="flex items-center gap-1 rounded border border-[#232936] bg-[#181d28] px-2 py-0.5 text-[11px] text-[#edf1f7] hover:border-[#363f52]"
              >
                <Radio className="h-3 w-3 text-[#c8f542]" />
                Güncelle
              </button>
            </div>
          </div>

          <div className="flex flex-1 overflow-hidden">
            {/* Fixture Ledger Sidebar */}
            <section
              className={`${
                mobileShowDetail ? "hidden md:flex" : "flex"
              } w-full shrink-0 flex-col border-r border-[#232936] bg-[#12161f] md:w-[360px]`}
            >
              <div className="space-y-2.5 border-b border-[#232936] p-3">
                <div className="flex items-center justify-between">
                  <h1 className="text-xs font-semibold text-[#edf1f7]">
                    Bülten <span className="font-mono text-[#8b95a7]">({matches.length})</span>
                  </h1>
                  <button
                    onClick={handleSyncDate}
                    disabled={syncing}
                    className="flex items-center gap-1.5 rounded bg-[#c8f542] px-2.5 py-1 text-[11px] font-semibold text-[#0b0e13] transition-opacity hover:opacity-90 disabled:opacity-50"
                  >
                    <RefreshCw className={`h-3 w-3 ${syncing ? "animate-spin" : ""}`} />
                    {syncing ? "Çekiliyor" : "Bülteni Çek"}
                  </button>
                </div>

                <div className="flex gap-1.5">
                  <input
                    type="date"
                    value={selectedDate}
                    onChange={(e) => {
                      setSelectedDate(e.target.value);
                      setSelectedMatchId(null);
                    }}
                    className="rounded border border-[#232936] bg-[#0b0e13] px-2 py-1 font-mono text-[11px] text-[#edf1f7]"
                  />
                  <div className="relative flex-1">
                    <Search className="absolute left-2 top-1.5 h-3.5 w-3.5 text-[#8b95a7]" />
                    <input
                      placeholder="Takım / lig..."
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      className="w-full rounded border border-[#232936] bg-[#0b0e13] py-1 pl-7 pr-2 text-xs text-[#edf1f7] outline-none focus:border-[#c8f542]"
                    />
                  </div>
                </div>

                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <div className="flex rounded border border-[#232936] bg-[#0b0e13]">
                    {[
                      { id: "all", label: "Tümü" },
                      { id: "football", label: "Futbol" },
                      { id: "basketball", label: "Basket" },
                    ].map((s) => (
                      <button
                        key={s.id}
                        onClick={() => setSportFilter(s.id)}
                        className={`px-2 py-1 font-medium ${
                          sportFilter === s.id ? "bg-[#181d28] text-[#c8f542]" : "text-[#8b95a7]"
                        }`}
                      >
                        {s.label}
                      </button>
                    ))}
                  </div>

                  <button
                    onClick={() => setStatusFilter((s) => (s === "live" ? "all" : "live"))}
                    className={`rounded border px-2 py-1 font-medium ${
                      statusFilter === "live"
                        ? "border-[#c8f542]/50 bg-[#c8f542]/15 text-[#c8f542]"
                        : "border-[#232936] bg-[#0b0e13] text-[#8b95a7]"
                    }`}
                  >
                    ● Canlı
                  </button>

                  <label className="flex cursor-pointer items-center gap-1 text-[#8b95a7]">
                    <input
                      type="checkbox"
                      checked={onlyWithOdds}
                      onChange={(e) => setOnlyWithOdds(e.target.checked)}
                      className="accent-[#c8f542]"
                    />
                    Oranlı
                  </label>
                </div>

                {syncToast && (
                  <div className="rounded border border-[#232936] bg-[#0b0e13] px-2 py-1 font-mono text-[10px] text-[#4ade80]">
                    {syncToast}
                  </div>
                )}
              </div>

              {/* League-grouped match rows */}
              <div className="flex-1 overflow-y-auto">
                {groupedLeagues.length === 0 ? (
                  <div className="p-6 text-center text-xs text-[#8b95a7]">
                    Bu filtre için maç kaydı yok.
                  </div>
                ) : (
                  groupedLeagues.map((grp) => (
                    <div key={grp.league}>
                      <div className="sticky top-0 z-10 border-y border-[#232936] bg-[#0b0e13] px-3 py-1.5 text-[11px] font-semibold text-[#8b95a7]">
                        {grp.league}
                      </div>
                      <div className="divide-y divide-[#232936]/60">
                        {grp.items.map((m) => {
                          const mainOdds = m.odds["1X2"]?.latest || m.odds["ML"]?.latest;
                          const active = m.id === selectedMatchId;
                          const isLive = m.status === "live";
                          const redH = m.red_cards?.home || 0;
                          const redA = m.red_cards?.away || 0;

                          return (
                            <button
                              key={m.id}
                              onClick={() => {
                                setSelectedMatchId(m.id);
                                setMobileShowDetail(true);
                              }}
                              className={`flex w-full items-center gap-2.5 px-3 py-2 text-left transition-colors ${
                                active ? "bg-[#181d28]" : "hover:bg-[#181d28]/60"
                              }`}
                            >
                              {/* Left time / minute column */}
                              <div className="w-11 shrink-0 text-center font-mono text-[11px] tabular-nums">
                                <span
                                  className={
                                    isLive
                                      ? "font-bold text-[#c8f542]"
                                      : m.status === "finished"
                                      ? "text-[#8b95a7]"
                                      : "text-[#edf1f7]"
                                  }
                                >
                                  {formatMinute(m)}
                                </span>
                              </div>

                              {/* Center stacked teams (FotMob-style) */}
                              <div className="min-w-0 flex-1 space-y-1">
                                <div className="flex items-center justify-between gap-2 text-xs">
                                  <span className="flex min-w-0 items-center gap-1.5 truncate font-medium text-[#edf1f7]">
                                    <TeamCrest name={m.home_team} size={16} />
                                    <span className="truncate">{m.home_team}</span>
                                    {redH > 0 && (
                                      <span className="inline-block h-2.5 w-1.5 rounded-[1px] bg-[#ef4444]" />
                                    )}
                                  </span>
                                  {m.status !== "scheduled" && (
                                    <span className="font-mono font-bold tabular-nums text-[#edf1f7]">
                                      {m.home_score ?? 0}
                                    </span>
                                  )}
                                </div>

                                <div className="flex items-center justify-between gap-2 text-xs">
                                  <span className="flex min-w-0 items-center gap-1.5 truncate font-medium text-[#edf1f7]">
                                    <TeamCrest name={m.away_team} size={16} />
                                    <span className="truncate">{m.away_team}</span>
                                    {redA > 0 && (
                                      <span className="inline-block h-2.5 w-1.5 rounded-[1px] bg-[#ef4444]" />
                                    )}
                                  </span>
                                  {m.status !== "scheduled" && (
                                    <span className="font-mono font-bold tabular-nums text-[#edf1f7]">
                                      {m.away_score ?? 0}
                                    </span>
                                  )}
                                </div>
                              </div>

                              {/* Right mini odds / AI indicator */}
                              <div className="flex shrink-0 flex-col items-end gap-1">
                                {m.has_ai_report && (
                                  <Sparkles className="h-3 w-3 text-[#c8f542]" />
                                )}
                                {mainOdds && (
                                  <span className="font-mono text-[10px] tabular-nums text-[#8b95a7]">
                                    {mainOdds.home_odd}
                                  </span>
                                )}
                              </div>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </section>

            {/* Match Analysis Workbench */}
            <main
              className={`${
                mobileShowDetail ? "flex" : "hidden md:flex"
              } flex-1 flex-col overflow-y-auto bg-[#0b0e13]`}
            >
              <div className="flex items-center border-b border-[#232936] bg-[#12161f] px-4 py-2 md:hidden">
                <button
                  onClick={() => setMobileShowDetail(false)}
                  className="flex items-center gap-1.5 text-xs font-medium text-[#c8f542]"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Bültene Dön
                </button>
              </div>
              {loadingDetail && !detail ? (
                <div className="flex h-full items-center justify-center text-xs text-[#8b95a7]">
                  Veriler yükleniyor...
                </div>
              ) : detailError && !detail ? (
                <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center text-xs">
                  <span className="text-[#ef4444]">{detailError}</span>
                  <button
                    onClick={() => {
                      if (selectedMatchId) void loadDetail(selectedMatchId, lookbackDays);
                    }}
                    className="rounded border border-[#232936] bg-[#12161f] px-3 py-1.5 text-[#edf1f7] hover:border-[#363f52]"
                  >
                    Tekrar Dene
                  </button>
                </div>
              ) : detail ? (
                <MatchDetailPanel
                  detail={detail}
                  lookbackDays={lookbackDays}
                  hasGroqKey={hasEffectiveGroqKey}
                  onChangeLookback={(d) => setLookbackDays(d)}
                  onReload={async () => {
                    if (selectedMatchId) {
                      await loadDetail(selectedMatchId, lookbackDays, true);
                    }
                    await loadMatches();
                  }}
                  onOpenSettings={() => setTab("settings")}
                />
              ) : (
                <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-xs text-[#8b95a7]">
                  <BarChart3 className="h-8 w-8 text-[#232936]" />
                  <p>Analiz için sol bültenden bir maç seçin.</p>
                </div>
              )}
            </main>
          </div>
        </div>
      )}

      {tab === "predictions" && (
        <main className="flex-1 overflow-y-auto bg-[#0b0e13] p-6">
          <PredictionsPanel
            defaultDate={selectedDate}
            lookbackDays={lookbackDays}
            onSelectMatch={(matchId, matchDate) => {
              setSelectedDate(matchDate);
              setSelectedMatchId(matchId);
              setMobileShowDetail(true);
              setTab("studio");
            }}
          />
        </main>
      )}

      {tab === "archive" && (
        <main className="flex-1 overflow-y-auto bg-[#0b0e13] p-6">
          <ArchivePanel onSynced={loadMatches} />
        </main>
      )}

      {tab === "info" && (
        <main className="flex-1 overflow-y-auto bg-[#0b0e13] p-6">
          <InfoPanel />
        </main>
      )}

      {tab === "settings" && settings && (
        <main className="flex-1 overflow-y-auto bg-[#0b0e13] p-6">
          <SettingsPanel
            settings={settings}
            onUpdated={(updated) => setSettings(updated)}
            onBrowserPrefsChanged={() => setPrefsVersion((v) => v + 1)}
          />
        </main>
      )}
    </div>
  );
}

export default App;
