import { useCallback, useEffect, useState } from "react";
import { RefreshCw, ScanSearch } from "lucide-react";
import { api } from "../api";
import type { PredictionsLedgerResponse } from "../types";
import { TeamCrest } from "./TeamCrest";

interface Props {
  defaultDate: string;
  lookbackDays: number;
  onSelectMatch: (matchId: string, matchDate: string) => void;
}

export function PredictionsPanel({ defaultDate, lookbackDays, onSelectMatch }: Props) {
  const [dateFilter, setDateFilter] = useState<string>(defaultDate);
  const [allDates, setAllDates] = useState<boolean>(false);
  const [sportFilter, setSportFilter] = useState<string>("all");
  const [outcomeFilter, setOutcomeFilter] = useState<string>("all");
  const [data, setData] = useState<PredictionsLedgerResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [scanning, setScanning] = useState<boolean>(false);
  const [toast, setToast] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listPredictions({
        date: allDates ? "all" : dateFilter,
        outcome: outcomeFilter,
        sport: sportFilter,
      });
      setData(res);
    } finally {
      setLoading(false);
    }
  }, [allDates, dateFilter, outcomeFilter, sportFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleScanDay = async () => {
    setScanning(true);
    setToast(null);
    try {
      const res = await api.scanDayPredictions(dateFilter, lookbackDays);
      setToast(
        `${res.date} bülteninde ${res.scanned} maç tarandı • ${res.evaluated.graded} sonuç puanlandı (${res.evaluated.hits} isabet).`
      );
      setAllDates(false);
      await load();
    } catch (e) {
      setToast(e instanceof Error ? e.message : "Tarama başarısız");
    } finally {
      setScanning(false);
    }
  };

  const sum = data?.summary;

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      {/* Header Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#232936] pb-4">
        <div>
          <h1 className="text-lg font-bold text-[#edf1f7]">
            Gün İçi Tahminler, Oranlar & Tutanlar Karnesi
          </h1>
          <p className="mt-0.5 text-xs text-[#8b95a7]">
            Modelin ürettiği tahminleri, seçilen pazar oranlarını, canlı/bitmiş skorları ve isabet
            performansını takip eder
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={handleScanDay}
            disabled={scanning}
            className="flex items-center gap-1.5 rounded bg-[#c8f542] px-3 py-1.5 text-xs font-semibold text-[#0b0e13] transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            <ScanSearch className={`h-3.5 w-3.5 ${scanning ? "animate-pulse" : ""}`} />
            {scanning ? "Taranıyor..." : "Günün Bültenini Tara"}
          </button>

          <button
            onClick={() => void load()}
            disabled={loading}
            className="flex items-center gap-1.5 rounded border border-[#232936] bg-[#181d28] px-3 py-1.5 text-xs font-medium text-[#edf1f7] hover:border-[#363f52]"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-[#8b95a7] ${loading ? "animate-spin" : ""}`} />
            Yenile
          </button>
        </div>
      </div>

      {/* Filters Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#232936] bg-[#12161f] px-4 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            value={dateFilter}
            disabled={allDates}
            onChange={(e) => setDateFilter(e.target.value)}
            className="rounded border border-[#232936] bg-[#0b0e13] px-2.5 py-1 font-mono text-[#edf1f7] disabled:opacity-40"
          />
          <label className="flex cursor-pointer items-center gap-1.5 text-[#8b95a7]">
            <input
              type="checkbox"
              checked={allDates}
              onChange={(e) => setAllDates(e.target.checked)}
              className="accent-[#c8f542]"
            />
            Tüm Günler
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded border border-[#232936] bg-[#0b0e13]">
            {[
              { id: "all", label: "Tümü" },
              { id: "won", label: "Tutanlar" },
              { id: "pending", label: "Bekleyen" },
              { id: "lost", label: "Kaybeden" },
            ].map((o) => (
              <button
                key={o.id}
                onClick={() => setOutcomeFilter(o.id)}
                className={`px-2.5 py-1 font-medium ${
                  outcomeFilter === o.id
                    ? "bg-[#181d28] text-[#c8f542]"
                    : "text-[#8b95a7] hover:text-[#edf1f7]"
                }`}
              >
                {o.label}
              </button>
            ))}
          </div>

          <div className="flex rounded border border-[#232936] bg-[#0b0e13]">
            {[
              { id: "all", label: "Tümü" },
              { id: "football", label: "Futbol" },
              { id: "basketball", label: "Basket" },
            ].map((s) => (
              <button
                key={s.id}
                onClick={() => setSportFilter(s.id)}
                className={`px-2.5 py-1 font-medium ${
                  sportFilter === s.id
                    ? "bg-[#181d28] text-[#edf1f7]"
                    : "text-[#8b95a7] hover:text-[#edf1f7]"
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {toast && (
        <div className="rounded border border-[#4ade80]/40 bg-[#4ade80]/10 px-4 py-2 text-xs text-[#4ade80]">
          {toast}
        </div>
      )}

      {/* Summary Strip */}
      <div className="grid grid-cols-2 divide-y divide-[#232936] rounded-md border border-[#232936] bg-[#12161f] md:grid-cols-4 md:divide-x md:divide-y-0">
        <div className="p-4">
          <div className="text-[11px] text-[#8b95a7]">Toplam Tahmin</div>
          <div className="mt-1 font-mono text-xl font-bold tabular-nums text-[#edf1f7]">
            {sum?.total ?? 0}
          </div>
          <div className="mt-1 font-mono text-[11px] text-[#8b95a7]">
            {sum?.pending ?? 0} sonuç bekliyor
          </div>
        </div>

        <div className="p-4">
          <div className="text-[11px] text-[#8b95a7]">Tutan / Kaybeden</div>
          <div className="mt-1 font-mono text-xl font-bold tabular-nums text-[#4ade80]">
            {sum?.won ?? 0} / {sum?.lost ?? 0}
          </div>
          <div className="mt-1 font-mono text-[11px] text-[#c8f542]">
            İsabet: {sum?.hit_rate_pct !== null && sum?.hit_rate_pct !== undefined ? `%${sum.hit_rate_pct}` : "-"}
          </div>
        </div>

        <div className="p-4">
          <div className="text-[11px] text-[#8b95a7]">Tutan Ortalama Oran</div>
          <div className="mt-1 font-mono text-xl font-bold tabular-nums text-[#60a5fa]">
            {sum?.avg_winning_odd ? `@${sum.avg_winning_odd}` : "-"}
          </div>
          <div className="mt-1 text-[11px] text-[#8b95a7]">Kazanan seçimler</div>
        </div>

        <div className="p-4">
          <div className="text-[11px] text-[#8b95a7]">1 Birim Sabit Getiri (ROI)</div>
          <div
            className={`mt-1 font-mono text-xl font-bold tabular-nums ${
              (sum?.roi_pct ?? 0) >= 0 ? "text-[#4ade80]" : "text-[#ef4444]"
            }`}
          >
            {sum?.roi_pct !== null && sum?.roi_pct !== undefined
              ? `${sum.roi_pct > 0 ? "+" : ""}%${sum.roi_pct}`
              : "-"}
          </div>
          <div className="mt-1 font-mono text-[11px] text-[#8b95a7]">
            Net: {sum?.net_units !== null && sum?.net_units !== undefined ? `${sum.net_units > 0 ? "+" : ""}${sum.net_units} br` : "-"}
          </div>
        </div>
      </div>

      {/* Ledger Table */}
      <div className="rounded-md border border-[#232936] bg-[#12161f]">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#232936] text-[#8b95a7]">
              <tr>
                <th className="px-4 py-2.5 font-medium">Tarih / Saat</th>
                <th className="px-3 py-2.5 font-medium">Maç & Lig</th>
                <th className="px-3 py-2.5 font-medium">Verilen Tahmin</th>
                <th className="px-3 py-2.5 font-medium">Tahmin Oranı</th>
                <th className="px-3 py-2.5 font-medium">Maç Oranları (1/X/2)</th>
                <th className="px-3 py-2.5 font-medium">Olasılık / Sürpriz</th>
                <th className="px-3 py-2.5 font-medium">Skor</th>
                <th className="px-4 py-2.5 text-right font-medium">Sonuç</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#232936]/70">
              {(data?.predictions || []).length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-xs text-[#8b95a7]">
                    Bu filtre için kayıtlı tahmin yok. Yukarıdaki{" "}
                    <strong>"Günün Bültenini Tara"</strong> butonuyla bugünkü tüm oranlı maçlara
                    tahmin üretebilirsiniz.
                  </td>
                </tr>
              ) : (
                data!.predictions.map((p) => {
                  const isLive = p.match_status === "live";
                  const outBadge =
                    p.outcome === "won"
                      ? "border-[#4ade80]/40 bg-[#4ade80]/15 text-[#4ade80]"
                      : p.outcome === "lost"
                      ? "border-[#ef4444]/40 bg-[#ef4444]/15 text-[#ef4444]"
                      : isLive
                      ? "border-[#c8f542]/40 bg-[#c8f542]/15 text-[#c8f542]"
                      : "border-[#232936] bg-[#181d28] text-[#8b95a7]";

                  const outText =
                    p.outcome === "won"
                      ? "TUTTU"
                      : p.outcome === "lost"
                      ? "YATTI"
                      : isLive
                      ? `CANLI ${p.status_detail || ""}`
                      : "BEKLİYOR";

                  return (
                    <tr
                      key={p.id}
                      onClick={() => onSelectMatch(p.match_id, p.match_date)}
                      className="cursor-pointer transition-colors hover:bg-[#181d28]"
                    >
                      <td className="px-4 py-2.5 font-mono tabular-nums text-[#8b95a7]">
                        <div>{p.match_date.slice(5)}</div>
                        <div className="text-[11px] text-[#edf1f7]">{p.kickoff_time}</div>
                      </td>

                      <td className="px-3 py-2.5">
                        <div className="flex items-center gap-2 font-medium text-[#edf1f7]">
                          <TeamCrest name={p.home_team} size={18} />
                          <span>
                            {p.home_team} - {p.away_team}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-[#8b95a7]">{p.league}</div>
                      </td>

                      <td className="px-3 py-2.5 font-semibold text-[#edf1f7]">{p.market}</td>

                      <td className="px-3 py-2.5 font-mono font-bold tabular-nums text-[#c8f542]">
                        {p.odd ? `@${p.odd}` : "-"}
                      </td>

                      <td className="px-3 py-2.5 font-mono text-[11px] tabular-nums text-[#8b95a7]">
                        {p.odds_line.home
                          ? `${p.odds_line.home} / ${p.odds_line.draw || "-"} / ${p.odds_line.away}`
                          : "-"}
                        {p.odds_line.over25 && (
                          <div className="text-[10px]">
                            2.5Ü: {p.odds_line.over25} • A: {p.odds_line.under25}
                          </div>
                        )}
                      </td>

                      <td className="px-3 py-2.5 font-mono tabular-nums">
                        <span className="text-[#edf1f7]">%{p.predicted_prob}</span>
                        <span className="ml-2 text-[11px] text-[#f59e0b]">
                          Risk %{p.upset_risk_score}
                        </span>
                      </td>

                      <td className="px-3 py-2.5 font-mono font-semibold tabular-nums text-[#edf1f7]">
                        {p.match_status === "scheduled" || p.home_score === null
                          ? "-"
                          : `${p.home_score}-${p.away_score}`}
                        {p.ht_home_score !== null && (
                          <span className="ml-1 text-[10px] font-normal text-[#8b95a7]">
                            ({p.ht_home_score}-{p.ht_away_score})
                          </span>
                        )}
                      </td>

                      <td className="px-4 py-2.5 text-right">
                        <span
                          className={`inline-block rounded-xs border px-2 py-0.5 font-mono text-[10px] font-bold ${outBadge}`}
                        >
                          {outText}
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
