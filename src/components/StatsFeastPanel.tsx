import type { MatchAnalysis, Sport, TeamDeepStats } from "../types";

interface Props {
  sport: Sport;
  homeTeam: string;
  awayTeam: string;
  analysis: MatchAnalysis;
}

function CenterSplitBar({
  label,
  homeVal,
  awayVal,
  suffix = "",
}: {
  label: string;
  homeVal: number | null | undefined;
  awayVal: number | null | undefined;
  suffix?: string;
}) {
  if (homeVal === null || homeVal === undefined || awayVal === null || awayVal === undefined) {
    return null;
  }
  const hAbs = Math.abs(homeVal);
  const aAbs = Math.abs(awayVal);
  const maxVal = Math.max(hAbs, aAbs, 1);
  const hPct = Math.round((hAbs / maxVal) * 100);
  const aPct = Math.round((aAbs / maxVal) * 100);

  return (
    <div className="border-b border-[#232936]/70 py-2.5 last:border-b-0">
      <div className="mb-1.5 flex items-center justify-between text-xs">
        <span className="font-mono font-semibold tabular-nums text-[#edf1f7]">
          {homeVal}
          {suffix}
        </span>
        <span className="text-[11px] text-[#8b95a7]">{label}</span>
        <span className="font-mono font-semibold tabular-nums text-[#edf1f7]">
          {awayVal}
          {suffix}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-1.5">
        <div className="flex h-1.5 justify-end overflow-hidden rounded-xs bg-[#181d28]">
          <div className="h-full bg-[#4ade80]" style={{ width: `${hPct}%` }} />
        </div>
        <div className="flex h-1.5 justify-start overflow-hidden rounded-xs bg-[#181d28]">
          <div className="h-full bg-[#60a5fa]" style={{ width: `${aPct}%` }} />
        </div>
      </div>
    </div>
  );
}

function RecentFormTable({ teamName, deep }: { teamName: string; deep: TeamDeepStats }) {
  const resTag = (r: "W" | "D" | "L") =>
    r === "W"
      ? "bg-[#4ade80]/15 text-[#4ade80] border-[#4ade80]/30"
      : r === "D"
      ? "bg-[#f59e0b]/15 text-[#f59e0b] border-[#f59e0b]/30"
      : "bg-[#ef4444]/15 text-[#ef4444] border-[#ef4444]/30";

  return (
    <div className="border border-[#232936] bg-[#12161f] rounded-md">
      <div className="flex items-center justify-between border-b border-[#232936] px-4 py-2.5">
        <span className="text-xs font-semibold text-[#edf1f7]">{teamName}</span>
        <span className="font-mono text-[11px] tabular-nums text-[#8b95a7]">
          {deep.games} maç • {deep.record?.wins ?? 0}G {deep.record?.draws ?? 0}B{" "}
          {deep.record?.losses ?? 0}M
        </span>
      </div>

      {deep.recent_matches.length === 0 ? (
        <div className="px-4 py-6 text-center text-xs text-[#8b95a7]">
          Arşivde son maç kaydı bulunmuyor.
        </div>
      ) : (
        <div className="divide-y divide-[#232936]/70">
          {deep.recent_matches.map((rm, idx) => (
            <div
              key={`${rm.date}-${idx}`}
              className="flex items-center justify-between gap-2 px-4 py-2 text-xs hover:bg-[#181d28]"
            >
              <div className="flex min-w-0 items-center gap-2">
                <span
                  className={`inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-xs border font-mono text-[10px] font-bold ${resTag(
                    rm.result
                  )}`}
                >
                  {rm.result === "W" ? "G" : rm.result === "D" ? "B" : "M"}
                </span>
                <span className="font-mono text-[11px] text-[#8b95a7]">{rm.date.slice(5)}</span>
                <span className="rounded-xs bg-[#181d28] px-1.5 py-0.5 text-[10px] text-[#8b95a7]">
                  {rm.venue}
                </span>
                <span className="truncate text-[#edf1f7]">{rm.opponent}</span>
              </div>
              <div className="shrink-0 font-mono font-semibold tabular-nums text-[#edf1f7]">
                {rm.score}
                {rm.ht_score && (
                  <span className="ml-1.5 text-[10px] font-normal text-[#8b95a7]">
                    ({rm.ht_score})
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function StatsFeastPanel({ sport, homeTeam, awayTeam, analysis }: Props) {
  const hd = analysis.home_deep_stats;
  const ad = analysis.away_deep_stats;
  const hasAnyDeep = hd.games > 0 || ad.games > 0;
  const hasMatchStats = Boolean(analysis.stats?.home || analysis.stats?.away);
  const hasQuarters = (analysis.quarters || []).length > 0;

  if (!hasAnyDeep && !hasMatchStats && !hasQuarters && analysis.h2h_history.length === 0) {
    return (
      <div className="rounded-md border border-[#232936] bg-[#12161f] p-8 text-center text-xs text-[#8b95a7]">
        Bu maç veya takımlar için henüz istatistik arşivi oluşmamış. Arşiv sekmesinden geçmiş
        günleri çekebilirsiniz.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Match header legend */}
      <div className="flex items-center justify-between border-b border-[#232936] pb-3">
        <div className="flex items-center gap-2 text-xs">
          <span className="h-2.5 w-2.5 rounded-xs bg-[#4ade80]" />
          <span className="font-semibold text-[#edf1f7]">{homeTeam}</span>
        </div>
        <span className="text-xs font-medium text-[#8b95a7]">Karşılaştırmalı İstatistikler</span>
        <div className="flex items-center gap-2 text-xs">
          <span className="font-semibold text-[#edf1f7]">{awayTeam}</span>
          <span className="h-2.5 w-2.5 rounded-xs bg-[#60a5fa]" />
        </div>
      </div>

      {/* Live / Match-level ESPN stats */}
      {hasMatchStats && (
        <div className="rounded-md border border-[#232936] bg-[#12161f] p-4">
          <div className="mb-2 text-xs font-semibold text-[#edf1f7]">Maç İstatistikleri</div>
          <div className="grid grid-cols-1 gap-x-8 md:grid-cols-2">
            <CenterSplitBar
              label="Toplam Şut"
              homeVal={analysis.stats?.home?.totalShots}
              awayVal={analysis.stats?.away?.totalShots}
            />
            <CenterSplitBar
              label="İsabetli Şut"
              homeVal={analysis.stats?.home?.shotsOnTarget}
              awayVal={analysis.stats?.away?.shotsOnTarget}
            />
            <CenterSplitBar
              label="Korner"
              homeVal={analysis.stats?.home?.wonCorners}
              awayVal={analysis.stats?.away?.wonCorners}
            />
            <CenterSplitBar
              label="Topla Oynama"
              homeVal={analysis.stats?.home?.possessionPct}
              awayVal={analysis.stats?.away?.possessionPct}
              suffix="%"
            />
          </div>
        </div>
      )}

      {hasQuarters && (
        <div className="rounded-md border border-[#232936] bg-[#12161f] p-4">
          <div className="mb-3 text-xs font-semibold text-[#edf1f7]">Periyot Skorları</div>
          <div className="grid grid-cols-4 gap-2 text-center text-xs">
            {analysis.quarters.map((q) => (
              <div key={q.period} className="rounded border border-[#232936] bg-[#0b0e13] py-2">
                <div className="text-[10px] text-[#8b95a7]">{q.period}</div>
                <div className="mt-0.5 font-mono font-semibold tabular-nums text-[#edf1f7]">
                  {q.home} - {q.away}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {hasAnyDeep && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="rounded-md border border-[#232936] bg-[#12161f] px-4 py-3">
            <div className="mb-1 border-b border-[#232936] pb-2 text-xs font-semibold text-[#edf1f7]">
              Hücum, Savunma & Devre Ortalamaları
            </div>
            <CenterSplitBar
              label={sport === "football" ? "Maç Başı Gol" : "Maç Başı Sayı"}
              homeVal={hd.averages.scored}
              awayVal={ad.averages.scored}
            />
            <CenterSplitBar
              label={sport === "football" ? "Yenilen Gol" : "Yenilen Sayı"}
              homeVal={hd.averages.conceded}
              awayVal={ad.averages.conceded}
            />
            <CenterSplitBar
              label="İlk Yarı Atılan"
              homeVal={hd.averages.ht_scored}
              awayVal={ad.averages.ht_scored}
            />
            <CenterSplitBar
              label="İkinci Yarı Atılan"
              homeVal={hd.averages.sh_scored}
              awayVal={ad.averages.sh_scored}
            />
            <CenterSplitBar
              label="Ort. Şut"
              homeVal={hd.averages.shots}
              awayVal={ad.averages.shots}
            />
            <CenterSplitBar
              label="Ort. İsabetli Şut"
              homeVal={hd.averages.shots_on_target}
              awayVal={ad.averages.shots_on_target}
            />
            <CenterSplitBar
              label="Ort. Korner"
              homeVal={hd.averages.corners}
              awayVal={ad.averages.corners}
            />
            <CenterSplitBar
              label="Ort. Topla Oynama"
              homeVal={hd.averages.possession}
              awayVal={ad.averages.possession}
              suffix="%"
            />
            <CenterSplitBar
              label="İç Saha Galibiyet % vs Deplasman %"
              homeVal={hd.splits?.home?.win_pct}
              awayVal={ad.splits?.away?.win_pct}
              suffix="%"
            />
          </div>

          <div className="rounded-md border border-[#232936] bg-[#12161f] px-4 py-3">
            <div className="mb-1 border-b border-[#232936] pb-2 text-xs font-semibold text-[#edf1f7]">
              Skor & Gol Eğilim Yüzdeleri
            </div>
            <CenterSplitBar
              label="Genel Galibiyet"
              homeVal={hd.rates?.win_pct}
              awayVal={ad.rates?.win_pct}
              suffix="%"
            />
            {sport === "football" && (
              <>
                <CenterSplitBar
                  label="İY 0.5 Üst"
                  homeVal={hd.rates?.ht_over05_pct}
                  awayVal={ad.rates?.ht_over05_pct}
                  suffix="%"
                />
                <CenterSplitBar
                  label="1.5 Üst"
                  homeVal={hd.rates?.over15_pct}
                  awayVal={ad.rates?.over15_pct}
                  suffix="%"
                />
                <CenterSplitBar
                  label="2.5 Üst"
                  homeVal={hd.rates?.over25_pct}
                  awayVal={ad.rates?.over25_pct}
                  suffix="%"
                />
                <CenterSplitBar
                  label="3.5 Üst"
                  homeVal={hd.rates?.over35_pct}
                  awayVal={ad.rates?.over35_pct}
                  suffix="%"
                />
                <CenterSplitBar
                  label="KG Var"
                  homeVal={hd.rates?.btts_pct}
                  awayVal={ad.rates?.btts_pct}
                  suffix="%"
                />
              </>
            )}
            <CenterSplitBar
              label="Gol Yemediği Maç"
              homeVal={hd.rates?.clean_sheet_pct}
              awayVal={ad.rates?.clean_sheet_pct}
              suffix="%"
            />
            <CenterSplitBar
              label="Skor Üretemediği Maç"
              homeVal={hd.rates?.failed_to_score_pct}
              awayVal={ad.rates?.failed_to_score_pct}
              suffix="%"
            />
          </div>
        </div>
      )}

      {hasAnyDeep && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <RecentFormTable teamName={homeTeam} deep={hd} />
          <RecentFormTable teamName={awayTeam} deep={ad} />
        </div>
      )}

      {analysis.h2h_history.length > 0 && (
        <div className="rounded-md border border-[#232936] bg-[#12161f]">
          <div className="border-b border-[#232936] px-4 py-2.5 text-xs font-semibold text-[#edf1f7]">
            İki Takım Arasındaki Arşiv Maçları (H2H)
          </div>
          <div className="divide-y divide-[#232936]/70">
            {analysis.h2h_history.map((h, i) => (
              <div
                key={i}
                className="flex items-center justify-between px-4 py-2 text-xs hover:bg-[#181d28]"
              >
                <span className="font-mono text-[#8b95a7]">{h.match_date}</span>
                <span className="text-[#edf1f7]">
                  {h.home_team} - {h.away_team}
                </span>
                <span className="font-mono font-semibold tabular-nums text-[#c8f542]">
                  {h.home_score}-{h.away_score}
                  {h.ht_home_score !== null && ` (${h.ht_home_score}-${h.ht_away_score})`}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
