import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Bot,
  Plus,
  Radio,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { api } from "../api";
import type { MatchDetailResponse, MatchLiveResponse, PredictionScaleItem } from "../types";
import { StatsFeastPanel } from "./StatsFeastPanel";
import { TeamCrest } from "./TeamCrest";
import { UpsetEquationCard } from "./UpsetEquationCard";

interface Props {
  detail: MatchDetailResponse;
  lookbackDays: number;
  hasGroqKey: boolean;
  onChangeLookback: (days: number) => void;
  onReload: () => Promise<void>;
  onOpenSettings: () => void;
}

type WorkbenchTab = "overview" | "stats" | "history" | "ai";

const VERDICT_STYLE: Record<PredictionScaleItem["verdict"], string> = {
  "Güçlü Uyum": "border-[#4ade80]/40 bg-[#4ade80]/10 text-[#4ade80]",
  "Orta Değer": "border-[#60a5fa]/40 bg-[#60a5fa]/10 text-[#60a5fa]",
  Riskli: "border-[#f59e0b]/40 bg-[#f59e0b]/10 text-[#f59e0b]",
  "Pas Geç": "border-[#232936] bg-[#181d28] text-[#8b95a7]",
};

export function MatchDetailPanel({
  detail,
  lookbackDays,
  hasGroqKey,
  onChangeLookback,
  onReload,
  onOpenSettings,
}: Props) {
  const { match, analysis, news_injuries, ai_report } = detail;
  const [subTab, setSubTab] = useState<WorkbenchTab>("overview");
  const [enriching, setEnriching] = useState(false);
  const [aiLoading, setAiLoading] = useState(false);
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveData, setLiveData] = useState<MatchLiveResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showOddsForm, setShowOddsForm] = useState(false);
  const [showNewsForm, setShowNewsForm] = useState(false);

  const [odd1, setOdd1] = useState("");
  const [oddx, setOddx] = useState("");
  const [odd2, setOdd2] = useState("");
  const [oddOver, setOddOver] = useState("");
  const [oddUnder, setOddUnder] = useState("");

  const [newsTitle, setNewsTitle] = useState("");
  const [newsSnippet, setNewsSnippet] = useState("");
  const [newsKind, setNewsKind] = useState("injury");
  const [newsTeam, setNewsTeam] = useState(match.home_team);

  const refreshLive = async (silent = false) => {
    const targetId = match.id;
    if (!silent) setLiveLoading(true);
    try {
      const res = await api.getMatchLive(targetId, !silent);
      if (res.match.id !== targetId) return;
      setLiveData(res);
      if (
        res.match.home_score !== match.home_score ||
        res.match.away_score !== match.away_score ||
        res.match.status !== match.status
      ) {
        await onReload();
      }
    } catch {
      // ignore transient polling error
    } finally {
      if (!silent) setLiveLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    setLiveData(null);
    if (match.status === "live") {
      void api.getMatchLive(match.id, false).then((res) => {
        if (active) setLiveData(res);
      }).catch(() => {});
    }
    if (match.status !== "live") {
      return () => {
        active = false;
      };
    }
    const id = setInterval(() => {
      if (active) void refreshLive(true);
    }, 15000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [match.id, match.status]);

  const handleEnrich = async () => {
    setError(null);
    setEnriching(true);
    try {
      await api.enrichMatch(match.id);
      await onReload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Veri çekilemedi");
    } finally {
      setEnriching(false);
    }
  };

  const handleAI = async () => {
    setError(null);
    setAiLoading(true);
    try {
      await api.runAIAnalysis(match.id, lookbackDays);
      await onReload();
      setSubTab("ai");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Groq AI analizi başarısız");
    } finally {
      setAiLoading(false);
    }
  };

  const handleSaveManualOdds = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      if (odd1 && odd2) {
        await api.addManualOdds(match.id, {
          market: match.sport === "football" && oddx ? "1X2" : "ML",
          home_odd: parseFloat(odd1),
          draw_odd: oddx ? parseFloat(oddx) : null,
          away_odd: parseFloat(odd2),
        });
      }
      if (oddOver && oddUnder) {
        await api.addManualOdds(match.id, {
          market: match.sport === "football" ? "OU_2_5" : "TOTAL",
          over_odd: parseFloat(oddOver),
          under_odd: parseFloat(oddUnder),
        });
      }
      setShowOddsForm(false);
      await onReload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Oran kaydedilemedi");
    }
  };

  const handleSaveManualNews = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newsTitle.trim()) return;
    setError(null);
    try {
      await api.addManualNews(match.id, {
        team: newsTeam,
        kind: newsKind,
        title: newsTitle.trim(),
        snippet: newsSnippet.trim(),
        severity: newsKind === "news" ? "medium" : "high",
      });
      setNewsTitle("");
      setNewsSnippet("");
      setShowNewsForm(false);
      await onReload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Haber eklenemedi");
    }
  };

  const of = analysis.odds_features;
  const effectiveStatus = liveData?.match.status ?? match.status;
  const effectiveDetail = liveData?.match.status_detail ?? match.status_detail;
  const effectiveHomeScore = liveData?.match.home_score ?? match.home_score;
  const effectiveAwayScore = liveData?.match.away_score ?? match.away_score;
  const effectiveHtHome = liveData?.match.ht_home_score ?? match.ht_home_score;
  const effectiveHtAway = liveData?.match.ht_away_score ?? match.ht_away_score;
  const redCards = liveData?.match.red_cards ??
    (analysis.stats as Record<string, { home?: number; away?: number }>)?.red_cards ?? {
      home: 0,
      away: 0,
    };

  const formatMinuteBadge = (det: string) => {
    if (!det) return "CANLI";
    if (det.includes("'") || det.includes("P") || det === "IY" || det === "MS") return det;
    return `${det}'`;
  };

  return (
    <div className="flex flex-col">
      {/* Broadcast Match Header */}
      <div className="border-b border-[#232936] bg-[#12161f] px-6 py-4">
        {/* Top Meta & Actions Row */}
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2 text-[#8b95a7]">
            <span className="font-medium text-[#edf1f7]">{match.league}</span>
            <span>•</span>
            <span className="font-mono tabular-nums">
              {match.match_date} {match.kickoff_time}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Lookback Segmented Bar */}
            <div className="flex border border-[#232936] bg-[#0b0e13] rounded">
              {[
                { label: "3G", val: 3 },
                { label: "7G", val: 7 },
                { label: "30G", val: 30 },
                { label: "Tümü", val: 0 },
              ].map((opt) => (
                <button
                  key={opt.val}
                  onClick={() => onChangeLookback(opt.val)}
                  className={`px-2.5 py-1 font-mono text-[11px] font-medium transition-colors ${
                    lookbackDays === opt.val
                      ? "bg-[#181d28] text-[#c8f542]"
                      : "text-[#8b95a7] hover:text-[#edf1f7]"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <button
              onClick={() => void refreshLive(false)}
              disabled={liveLoading}
              className="flex items-center gap-1.5 rounded border border-[#232936] bg-[#181d28] px-2.5 py-1.5 text-xs font-medium text-[#edf1f7] transition-colors hover:border-[#363f52] disabled:opacity-50"
            >
              <Radio
                className={`h-3.5 w-3.5 ${
                  effectiveStatus === "live" ? "text-[#c8f542]" : "text-[#8b95a7]"
                } ${liveLoading ? "animate-spin" : ""}`}
              />
              Canlı Yenile
            </button>

            <button
              onClick={handleEnrich}
              disabled={enriching}
              className="flex items-center gap-1.5 rounded border border-[#232936] bg-[#181d28] px-2.5 py-1.5 text-xs font-medium text-[#edf1f7] transition-colors hover:border-[#363f52] disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 text-[#8b95a7] ${enriching ? "animate-spin" : ""}`} />
              Haber, Hava & Puan Çek
            </button>

            <button
              onClick={handleAI}
              disabled={aiLoading}
              className="flex items-center gap-1.5 rounded bg-[#c8f542] px-3 py-1.5 text-xs font-semibold text-[#0b0e13] transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              <Sparkles className={`h-3.5 w-3.5 ${aiLoading ? "animate-pulse" : ""}`} />
              {aiLoading ? "Groq Hazırlıyor..." : "Groq AI Rapor"}
            </button>
          </div>
        </div>

        {/* Center Broadcast Scoreboard */}
        <div className="my-4 grid grid-cols-[1fr_auto_1fr] items-center gap-4">
          <div className="flex items-center justify-end gap-3 text-right">
            <div>
              <div className="flex items-center justify-end gap-2 text-lg font-bold tracking-tight text-[#edf1f7]">
                {(redCards.home ?? 0) > 0 && (
                  <span className="rounded-xs bg-[#ef4444]/20 px-1.5 py-0.5 font-mono text-[10px] text-[#ef4444]">
                    🟥 {redCards.home}
                  </span>
                )}
                <span>{match.home_team}</span>
              </div>
              {analysis.home_form.games > 0 && (
                <div className="mt-0.5 font-mono text-[11px] text-[#8b95a7]">
                  Form: {analysis.home_form.wdl.join("")} ({analysis.home_form.ppg} P)
                </div>
              )}
            </div>
            <TeamCrest name={match.home_team} size={36} />
          </div>

          <div className="min-w-[116px] text-center">
            {effectiveStatus === "scheduled" ? (
              <div>
                <div className="font-mono text-xl font-bold tabular-nums text-[#edf1f7]">
                  {match.kickoff_time || "—"}
                </div>
                <div className="text-[11px] text-[#8b95a7]">Başlamadı</div>
              </div>
            ) : (
              <div>
                <div className="font-mono text-2xl font-bold tabular-nums text-[#edf1f7]">
                  {effectiveHomeScore ?? 0} - {effectiveAwayScore ?? 0}
                </div>
                <div className="mt-0.5 flex items-center justify-center gap-1.5 font-mono text-[11px]">
                  {effectiveStatus === "live" ? (
                    <span className="font-semibold text-[#c8f542]">
                      ● {formatMinuteBadge(effectiveDetail)}
                    </span>
                  ) : (
                    <span className="text-[#8b95a7]">MS</span>
                  )}
                  {effectiveHtHome !== null && (
                    <span className="text-[#8b95a7]">
                      (İY {effectiveHtHome}-{effectiveHtAway})
                    </span>
                  )}
                </div>
              </div>
            )}
          </div>

          <div className="flex items-center justify-start gap-3 text-left">
            <TeamCrest name={match.away_team} size={36} />
            <div>
              <div className="flex items-center gap-2 text-lg font-bold tracking-tight text-[#edf1f7]">
                <span>{match.away_team}</span>
                {(redCards.away ?? 0) > 0 && (
                  <span className="rounded-xs bg-[#ef4444]/20 px-1.5 py-0.5 font-mono text-[10px] text-[#ef4444]">
                    🟥 {redCards.away}
                  </span>
                )}
              </div>
              {analysis.away_form.games > 0 && (
                <div className="mt-0.5 font-mono text-[11px] text-[#8b95a7]">
                  Form: {analysis.away_form.wdl.join("")} ({analysis.away_form.ppg} P)
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Odds & Match Alignment Strip */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#232936] pt-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[#8b95a7]">Oranlar:</span>
            {of.has_main_odds ? (
              <div className="flex items-center gap-1 font-mono tabular-nums">
                <span className="rounded-xs border border-[#232936] bg-[#0b0e13] px-2 py-0.5 text-[#edf1f7]">
                  1: {of.home_odd}
                  {of.home_drift_pct !== null && of.home_drift_pct !== 0 && (
                    <span
                      className={`ml-1 text-[10px] ${
                        of.home_drift_pct < 0 ? "text-[#4ade80]" : "text-[#ef4444]"
                      }`}
                    >
                      {of.home_drift_pct > 0 ? "+" : ""}
                      {of.home_drift_pct}%
                    </span>
                  )}
                </span>
                {of.draw_odd && (
                  <span className="rounded-xs border border-[#232936] bg-[#0b0e13] px-2 py-0.5 text-[#edf1f7]">
                    X: {of.draw_odd}
                  </span>
                )}
                <span className="rounded-xs border border-[#232936] bg-[#0b0e13] px-2 py-0.5 text-[#edf1f7]">
                  2: {of.away_odd}
                </span>
                {of.over_odd && of.under_odd && (
                  <span className="rounded-xs border border-[#232936] bg-[#0b0e13] px-2 py-0.5 text-[#8b95a7]">
                    2.5 A/Ü: {of.under_odd} / {of.over_odd}
                  </span>
                )}
              </div>
            ) : (
              <span className="text-[#8b95a7]">Açılmamış</span>
            )}
            <button
              onClick={() => setShowOddsForm((v) => !v)}
              className="text-[11px] font-medium text-[#60a5fa] hover:underline"
            >
              + Oran Düzenle
            </button>
          </div>

          <div className="flex items-center gap-4 font-mono text-xs tabular-nums">
            <span className="text-[#8b95a7]">
              Örneklem: <strong className="text-[#edf1f7]">{analysis.empirical.sample_size}</strong> (
              {analysis.empirical.reliability})
            </span>
            <span className="text-[#8b95a7]">
              Uyum: <strong className="text-[#c8f542]">%{analysis.overall_alignment}</strong>
            </span>
          </div>
        </div>

        {/* Manual Odds Form */}
        {showOddsForm && (
          <form
            onSubmit={handleSaveManualOdds}
            className="mt-3 grid grid-cols-2 gap-2 border-t border-[#232936] pt-3 text-xs md:grid-cols-6"
          >
            <input
              placeholder="MS 1"
              value={odd1}
              onChange={(e) => setOdd1(e.target.value)}
              className="rounded border border-[#232936] bg-[#0b0e13] px-2.5 py-1.5 font-mono text-[#edf1f7]"
            />
            {match.sport === "football" && (
              <input
                placeholder="MS X"
                value={oddx}
                onChange={(e) => setOddx(e.target.value)}
                className="rounded border border-[#232936] bg-[#0b0e13] px-2.5 py-1.5 font-mono text-[#edf1f7]"
              />
            )}
            <input
              placeholder="MS 2"
              value={odd2}
              onChange={(e) => setOdd2(e.target.value)}
              className="rounded border border-[#232936] bg-[#0b0e13] px-2.5 py-1.5 font-mono text-[#edf1f7]"
            />
            <input
              placeholder="2.5 Üst"
              value={oddOver}
              onChange={(e) => setOddOver(e.target.value)}
              className="rounded border border-[#232936] bg-[#0b0e13] px-2.5 py-1.5 font-mono text-[#edf1f7]"
            />
            <input
              placeholder="2.5 Alt"
              value={oddUnder}
              onChange={(e) => setOddUnder(e.target.value)}
              className="rounded border border-[#232936] bg-[#0b0e13] px-2.5 py-1.5 font-mono text-[#edf1f7]"
            />
            <button
              type="submit"
              className="rounded bg-[#c8f542] px-3 py-1.5 font-semibold text-[#0b0e13]"
            >
              Kaydet
            </button>
          </form>
        )}

        {error && (
          <div className="mt-3 flex items-center justify-between rounded border border-[#ef4444]/40 bg-[#ef4444]/10 px-3 py-2 text-xs text-[#ef4444]">
            <span>{error}</span>
            {!hasGroqKey && (
              <button onClick={onOpenSettings} className="underline">
                Ayarlara Git
              </button>
            )}
          </div>
        )}

        {/* Underline Sub-Tabs */}
        <div className="-mb-4 mt-4 flex gap-6 border-t border-[#232936] pt-1 text-xs">
          {[
            { id: "overview" as const, label: "Tahmin & Ters Sonuç" },
            { id: "stats" as const, label: "İstatistik Şöleni" },
            {
              id: "history" as const,
              label: `Benzer Maçlar (${analysis.matched_matches.length})`,
            },
            {
              id: "ai" as const,
              label: `Haberler & Groq AI (${news_injuries.length})`,
            },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setSubTab(t.id)}
              className={`border-b-2 py-2.5 font-medium transition-colors ${
                subTab === t.id
                  ? "border-[#c8f542] text-[#edf1f7]"
                  : "border-transparent text-[#8b95a7] hover:text-[#edf1f7]"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* Tab Body */}
      <div className="space-y-5 p-6">
        {/* Live Events Strip when live or ESPN events exist */}
        {liveData &&
          ((liveData.espn_live?.key_events?.length || 0) > 0 ||
            (liveData.espn_live?.leaders?.length || 0) > 0 ||
            liveData.mackolik_events.length > 0) && (
            <div className="rounded-md border border-[#232936] bg-[#12161f] p-4">
              <div className="mb-2.5 flex items-center gap-2 text-xs font-semibold text-[#c8f542]">
                <Radio className="h-3.5 w-3.5" />
                Canlı Maç Olayları
              </div>

              {(liveData.espn_live?.key_events?.length || 0) > 0 && (
                <div className="grid grid-cols-1 gap-1.5 md:grid-cols-2">
                  {liveData.espn_live.key_events!.map((ke, i) => (
                    <div
                      key={i}
                      className="flex items-center justify-between rounded border border-[#232936] bg-[#0b0e13] px-3 py-1.5 text-xs"
                    >
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-semibold text-[#c8f542]">
                          {ke.minute || "-"}
                        </span>
                        <span className="text-[#edf1f7]">{ke.text}</span>
                      </div>
                      <span className="text-[10px] text-[#8b95a7]">{ke.team}</span>
                    </div>
                  ))}
                </div>
              )}

              {(liveData.espn_live?.leaders?.length || 0) > 0 && (
                <div className="mt-2.5 grid grid-cols-1 gap-2 md:grid-cols-2">
                  {liveData.espn_live.leaders!.map((ld, i) => (
                    <div
                      key={i}
                      className="rounded border border-[#232936] bg-[#0b0e13] px-3 py-2 text-xs"
                    >
                      <div className="font-semibold text-[#edf1f7]">{ld.team}</div>
                      <div className="mt-1 text-[#8b95a7]">{ld.items.join(" • ")}</div>
                    </div>
                  ))}
                </div>
              )}

              {liveData.mackolik_events.length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-2">
                  {liveData.mackolik_events.map((ev) => (
                    <span
                      key={ev.event_id}
                      className="rounded border border-[#232936] bg-[#0b0e13] px-2.5 py-1 font-mono text-[11px] text-[#edf1f7]"
                    >
                      <strong className="text-[#c8f542]">{ev.minute}</strong> {ev.home_team}{" "}
                      {ev.home_score}-{ev.away_score} {ev.away_team}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}

        {subTab === "overview" && (
          <>
            {/* Pattern Summary Line */}
            <div className="rounded-md border border-[#232936] bg-[#12161f] px-4 py-3 text-xs text-[#edf1f7]">
              {analysis.insights.map((line, i) => (
                <div key={i} className="py-0.5">
                  • {line}
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
              {/* Tahmin Skalası Ledger */}
              <div className="rounded-md border border-[#232936] bg-[#12161f]">
                <div className="flex items-center justify-between border-b border-[#232936] px-4 py-3">
                  <h3 className="text-sm font-semibold text-[#edf1f7]">Tahmin Skalası</h3>
                  <span className="font-mono text-[11px] text-[#8b95a7]">
                    {analysis.empirical.sample_size} benzer maç
                  </span>
                </div>

                <div className="divide-y divide-[#232936]/70">
                  {analysis.prediction_scale.map((item) => (
                    <div key={item.market} className="px-4 py-3">
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-[#edf1f7]">{item.market}</span>
                          {item.odd && (
                            <span className="rounded-xs border border-[#232936] bg-[#0b0e13] px-1.5 py-0.5 font-mono text-[11px] text-[#8b95a7]">
                              @{item.odd}
                            </span>
                          )}
                        </div>
                        <span
                          className={`rounded-xs border px-2 py-0.5 text-[11px] font-medium ${
                            VERDICT_STYLE[item.verdict]
                          }`}
                        >
                          {item.verdict} • {item.confidence}
                        </span>
                      </div>

                      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-xs bg-[#181d28]">
                        <div
                          className="h-full bg-[#4ade80]"
                          style={{ width: `${Math.min(100, item.probability)}%` }}
                        />
                      </div>

                      <div className="mt-2 flex flex-wrap gap-4 font-mono text-[11px] tabular-nums text-[#8b95a7]">
                        <span>
                          Model: <strong className="text-[#edf1f7]">%{item.probability}</strong>
                        </span>
                        {item.market_implied !== null && (
                          <span>Piyasa: %{item.market_implied}</span>
                        )}
                        {item.pattern_rate !== null && <span>Pattern: %{item.pattern_rate}</span>}
                        {item.edge_pct !== null && (
                          <span
                            className={item.edge_pct >= 0 ? "text-[#4ade80]" : "text-[#ef4444]"}
                          >
                            Değer: {item.edge_pct > 0 ? "+" : ""}
                            {item.edge_pct}%
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Ters Sonuç Denklemi */}
              <UpsetEquationCard
                matchId={match.id}
                homeTeam={match.home_team}
                awayTeam={match.away_team}
                weightsUsed={analysis.weights_used}
                upsetEquation={analysis.upset_equation}
                contextFactors={analysis.context_factors}
                onSaved={onReload}
              />
            </div>
          </>
        )}

        {subTab === "stats" && (
          <StatsFeastPanel
            sport={match.sport}
            homeTeam={match.home_team}
            awayTeam={match.away_team}
            analysis={analysis}
          />
        )}

        {subTab === "history" && (
          <div className="rounded-md border border-[#232936] bg-[#12161f]">
            <div className="border-b border-[#232936] px-4 py-3 text-sm font-semibold text-[#edf1f7]">
              Eşleşen Geçmiş Maçlar ({analysis.matched_matches.length})
            </div>
            {analysis.matched_matches.length === 0 ? (
              <div className="p-8 text-center text-xs text-[#8b95a7]">
                Seçili pencere içinde eşleşen bitmiş maç bulunamadı.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#232936] text-[#8b95a7]">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Tarih</th>
                      <th className="px-4 py-2.5 font-medium">Lig</th>
                      <th className="px-4 py-2.5 font-medium">Maç</th>
                      <th className="px-4 py-2.5 font-medium">Skor</th>
                      <th className="px-4 py-2.5 font-medium">Oranlar (1/X/2)</th>
                      <th className="px-4 py-2.5 text-right font-medium">Benzerlik</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#232936]/70">
                    {analysis.matched_matches.map((m) => (
                      <tr key={m.id} className="hover:bg-[#181d28]">
                        <td className="px-4 py-2.5 font-mono text-[#8b95a7]">{m.match_date}</td>
                        <td className="px-4 py-2.5 text-[#8b95a7]">{m.league}</td>
                        <td className="px-4 py-2.5 font-medium text-[#edf1f7]">
                          {m.home_team} - {m.away_team}
                        </td>
                        <td className="px-4 py-2.5 font-mono font-semibold tabular-nums text-[#4ade80]">
                          {m.home_score}-{m.away_score}
                          {m.ht_score && (
                            <span className="ml-1.5 text-[10px] font-normal text-[#8b95a7]">
                              ({m.ht_score})
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-[#8b95a7]">
                          {m.home_odd ? `${m.home_odd} / ${m.draw_odd || "-"} / ${m.away_odd}` : "-"}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono font-semibold text-[#60a5fa]">
                          %{m.similarity}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {subTab === "ai" && (
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            {/* News & Injuries */}
            <div className="rounded-md border border-[#232936] bg-[#12161f]">
              <div className="flex items-center justify-between border-b border-[#232936] px-4 py-3">
                <h3 className="text-sm font-semibold text-[#edf1f7]">
                  Sakatlıklar, Cezalılar & Haberler ({news_injuries.length})
                </h3>
                <button
                  onClick={() => setShowNewsForm((v) => !v)}
                  className="flex items-center gap-1 rounded border border-[#232936] bg-[#181d28] px-2.5 py-1 text-xs text-[#edf1f7] hover:border-[#363f52]"
                >
                  <Plus className="h-3.5 w-3.5" /> Not Ekle
                </button>
              </div>

              {showNewsForm && (
                <form
                  onSubmit={handleSaveManualNews}
                  className="space-y-2 border-b border-[#232936] bg-[#0b0e13] p-4 text-xs"
                >
                  <div className="grid grid-cols-2 gap-2">
                    <select
                      value={newsTeam}
                      onChange={(e) => setNewsTeam(e.target.value)}
                      className="rounded border border-[#232936] bg-[#12161f] px-2 py-1.5 text-[#edf1f7]"
                    >
                      <option value={match.home_team}>{match.home_team}</option>
                      <option value={match.away_team}>{match.away_team}</option>
                    </select>
                    <select
                      value={newsKind}
                      onChange={(e) => setNewsKind(e.target.value)}
                      className="rounded border border-[#232936] bg-[#12161f] px-2 py-1.5 text-[#edf1f7]"
                    >
                      <option value="injury">Sakatlık</option>
                      <option value="suspension">Cezalı</option>
                      <option value="news">Haber / Rotasyon</option>
                    </select>
                  </div>
                  <input
                    placeholder="Başlık"
                    value={newsTitle}
                    onChange={(e) => setNewsTitle(e.target.value)}
                    className="w-full rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 text-[#edf1f7]"
                  />
                  <textarea
                    placeholder="Detay (isteğe bağlı)"
                    value={newsSnippet}
                    onChange={(e) => setNewsSnippet(e.target.value)}
                    rows={2}
                    className="w-full rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 text-[#edf1f7]"
                  />
                  <button
                    type="submit"
                    className="rounded bg-[#c8f542] px-3 py-1.5 font-semibold text-[#0b0e13]"
                  >
                    Ekle
                  </button>
                </form>
              )}

              <div className="max-h-[460px] divide-y divide-[#232936]/70 overflow-y-auto">
                {news_injuries.length === 0 ? (
                  <div className="p-8 text-center text-xs text-[#8b95a7]">
                    Henüz kayıt yok. "Haber, Hava & Puan Çek" butonunu kullanabilirsiniz.
                  </div>
                ) : (
                  news_injuries.map((item) => (
                    <div key={item.id} className="px-4 py-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-1.5 font-semibold text-[#edf1f7]">
                          {item.kind !== "news" && (
                            <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-[#ef4444]" />
                          )}
                          {item.title}
                        </span>
                        <span className="shrink-0 font-mono text-[10px] text-[#8b95a7]">
                          {item.source}
                        </span>
                      </div>
                      {item.snippet && <p className="mt-1 text-[#8b95a7]">{item.snippet}</p>}
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* Groq AI Report */}
            <div className="rounded-md border border-[#232936] bg-[#12161f]">
              <div className="flex items-center justify-between border-b border-[#232936] px-4 py-3">
                <h3 className="flex items-center gap-2 text-sm font-semibold text-[#edf1f7]">
                  <Bot className="h-4 w-4 text-[#c8f542]" />
                  Groq Analist Raporu
                </h3>
                {!hasGroqKey && (
                  <button
                    onClick={onOpenSettings}
                    className="rounded border border-[#f59e0b]/40 bg-[#f59e0b]/10 px-2.5 py-1 text-xs text-[#f59e0b]"
                  >
                    API Anahtarı Bağla
                  </button>
                )}
              </div>

              {ai_report ? (
                <div className="space-y-4 p-4 text-xs leading-relaxed">
                  <div className="rounded border border-[#232936] bg-[#0b0e13] p-3">
                    <div className="mb-1 font-mono text-[11px] text-[#8b95a7]">
                      Haber Özeti • {ai_report.model_fast}
                    </div>
                    <p className="whitespace-pre-line text-[#edf1f7]">{ai_report.news_summary}</p>
                  </div>

                  <div className="space-y-2.5 text-[#edf1f7]">
                    <div className="flex items-center justify-between border-b border-[#232936] pb-2">
                      <span className="font-mono text-[11px] text-[#8b95a7]">
                        Analiz • {ai_report.model_analyst}
                      </span>
                      {ai_report.analyst_report.onerilen_yaklasim && (
                        <span className="rounded-xs border border-[#4ade80]/40 bg-[#4ade80]/10 px-2 py-0.5 font-semibold text-[#4ade80]">
                          {ai_report.analyst_report.onerilen_yaklasim}
                        </span>
                      )}
                    </div>

                    {ai_report.analyst_report.mac_hikayesi && (
                      <p>
                        <strong className="text-[#edf1f7]">Maç Hikayesi: </strong>
                        <span className="text-[#8b95a7]">{ai_report.analyst_report.mac_hikayesi}</span>
                      </p>
                    )}
                    {ai_report.analyst_report.kadro_ve_sakatlik_ozeti && (
                      <p>
                        <strong className="text-[#edf1f7]">Kadro & Eksikler: </strong>
                        <span className="text-[#8b95a7]">
                          {ai_report.analyst_report.kadro_ve_sakatlik_ozeti}
                        </span>
                      </p>
                    )}
                    {ai_report.analyst_report.pattern_ve_oran_uyumu && (
                      <p>
                        <strong className="text-[#edf1f7]">Pattern & Oran Uyumu: </strong>
                        <span className="text-[#8b95a7]">
                          {ai_report.analyst_report.pattern_ve_oran_uyumu}
                        </span>
                      </p>
                    )}
                    {ai_report.analyst_report.tahmin_skalasi_yorumu && (
                      <p>
                        <strong className="text-[#edf1f7]">Tahmin Skalası Yorumu: </strong>
                        <span className="text-[#8b95a7]">
                          {ai_report.analyst_report.tahmin_skalasi_yorumu}
                        </span>
                      </p>
                    )}
                    {ai_report.analyst_report.dikkat_edilecek_riskler &&
                      ai_report.analyst_report.dikkat_edilecek_riskler.length > 0 && (
                        <div className="rounded border border-[#f59e0b]/30 bg-[#f59e0b]/10 p-3 text-[#f59e0b]">
                          <div className="flex items-center gap-1.5 font-semibold">
                            <AlertTriangle className="h-3.5 w-3.5" /> Dikkat Edilecek Riskler
                          </div>
                          <ul className="mt-1 list-disc pl-4 text-[#edf1f7]">
                            {ai_report.analyst_report.dikkat_edilecek_riskler.map((r, idx) => (
                              <li key={idx}>{r}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                  </div>
                </div>
              ) : (
                <div className="p-8 text-center text-xs text-[#8b95a7]">
                  Henüz AI raporu üretilmedi. Üstteki <strong>"Groq AI Rapor"</strong> butonuyla
                  kendi Groq anahtarınız üzerinden rapor oluşturabilirsiniz.
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
