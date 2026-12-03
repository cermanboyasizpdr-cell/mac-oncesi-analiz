import { useEffect, useState } from "react";
import { Download, Plus, RefreshCw } from "lucide-react";
import { api } from "../api";
import type {
  ArchiveOverview,
  BogeyPair,
  CalibrationResponse,
  LearningOverviewResponse,
  PatternMatrixResponse,
} from "../types";

interface Props {
  onSynced: () => Promise<void>;
}

export function ArchivePanel({ onSynced }: Props) {
  const [overview, setOverview] = useState<ArchiveOverview | null>(null);
  const [patternMatrix, setPatternMatrix] = useState<PatternMatrixResponse | null>(null);
  const [bogeyPairs, setBogeyPairs] = useState<BogeyPair[]>([]);
  const [lookback, setLookback] = useState(7);
  const [loading, setLoading] = useState(false);
  const [backfillDays, setBackfillDays] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [calibration, setCalibration] = useState<CalibrationResponse | null>(null);
  const [calibrating, setCalibrating] = useState(false);
  const [calError, setCalError] = useState<string | null>(null);
  const [learning, setLearning] = useState<LearningOverviewResponse | null>(null);
  const [evolving, setEvolving] = useState(false);

  const [teamA, setTeamA] = useState("");
  const [teamB, setTeamB] = useState("");
  const [upsetTeam, setUpsetTeam] = useState("");
  const [bogeyNote, setBogeyNote] = useState("");

  const load = async (days = lookback) => {
    setLoading(true);
    try {
      const [data, latestCal, matrix, pairs, learn] = await Promise.all([
        api.getArchiveOverview(days),
        api.getLatestCalibration(),
        api.getPatternMatrix(days),
        api.listBogeyPairs(),
        api.getLearningOverview(),
      ]);
      setOverview(data);
      setPatternMatrix(matrix);
      setBogeyPairs(pairs.pairs);
      setLearning(learn);
      if (latestCal.run) {
        setCalibration(latestCal.run);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(lookback);
  }, [lookback]);

  const handleBackfill = async (days: number) => {
    setBackfillDays(days);
    setMessage(null);
    try {
      const res = await api.backfill(days);
      setMessage(`Son ${res.days} gün arşivden çekildi: ${res.total_upserted} maç güncellendi.`);
      await load(lookback);
      await onSynced();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Arşiv çekme sırasında hata oluştu");
    } finally {
      setBackfillDays(null);
    }
  };

  const handleCalibrate = async (days: number) => {
    setCalibrating(true);
    setCalError(null);
    try {
      const res = await api.runCalibration(days, "football", true);
      setCalibration(res);
      await onSynced();
    } catch (e) {
      setCalError(e instanceof Error ? e.message : "Kalibrasyon başarısız");
    } finally {
      setCalibrating(false);
    }
  };

  const handleEvolve = async () => {
    setEvolving(true);
    setMessage(null);
    try {
      const res = await api.triggerLearningEvolution();
      setMessage(res.summary || "Günlük öğrenme ve tahmin değerlendirmesi tamamlandı.");
      await load(lookback);
      await onSynced();
    } finally {
      setEvolving(false);
    }
  };

  const handleAddBogey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!teamA.trim() || !teamB.trim() || !upsetTeam.trim()) return;
    const res = await api.addBogeyPair({
      team_a: teamA.trim(),
      team_b: teamB.trim(),
      upset_team: upsetTeam.trim(),
      bogey_strength: 0.65,
      note: bogeyNote.trim(),
    });
    setBogeyPairs(res.pairs);
    setTeamA("");
    setTeamB("");
    setUpsetTeam("");
    setBogeyNote("");
  };

  const ws = overview?.window_stats;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Header Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#232936] pb-4">
        <div>
          <h1 className="text-lg font-bold text-[#edf1f7]">Arşiv, Pattern Matrisi & Kalibrasyon</h1>
          <p className="mt-0.5 text-xs text-[#8b95a7]">
            Geçmiş maç sonuçları ve oran snapshot havuzu üzerinde pencere analizi ve ağırlık optimizasyonu
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded border border-[#232936] bg-[#12161f]">
            {[3, 7, 14, 30].map((d) => (
              <button
                key={d}
                onClick={() => setLookback(d)}
                className={`px-3 py-1.5 font-mono text-xs font-medium ${
                  lookback === d ? "bg-[#181d28] text-[#c8f542]" : "text-[#8b95a7] hover:text-[#edf1f7]"
                }`}
              >
                {d}G
              </button>
            ))}
          </div>

          {[3, 7, 14, 30].map((d) => (
            <button
              key={d}
              onClick={() => handleBackfill(d)}
              disabled={backfillDays !== null}
              className="flex items-center gap-1.5 rounded border border-[#232936] bg-[#181d28] px-3 py-1.5 text-xs font-medium text-[#edf1f7] hover:border-[#363f52] disabled:opacity-50"
            >
              {backfillDays === d ? (
                <RefreshCw className="h-3.5 w-3.5 animate-spin text-[#c8f542]" />
              ) : (
                <Download className="h-3.5 w-3.5 text-[#8b95a7]" />
              )}
              Son {d}G Çek
            </button>
          ))}
        </div>
      </div>

      {message && (
        <div className="rounded border border-[#4ade80]/40 bg-[#4ade80]/10 px-4 py-2 text-xs text-[#4ade80]">
          {message}
        </div>
      )}

      {/* Compact Data Strip */}
      {!loading && overview && (
        <div className="grid grid-cols-2 divide-y divide-[#232936] rounded-md border border-[#232936] bg-[#12161f] md:grid-cols-4 md:divide-x md:divide-y-0">
          <div className="p-4">
            <div className="text-[11px] text-[#8b95a7]">Biten Futbol ({lookback}G)</div>
            <div className="mt-1 font-mono text-xl font-bold tabular-nums text-[#edf1f7]">
              {ws?.football_finished ?? 0}
            </div>
            <div className="mt-1 font-mono text-[11px] text-[#4ade80]">
              2.5Ü %{ws?.football_over25_pct ?? "-"} • KG %{ws?.football_btts_pct ?? "-"}
            </div>
          </div>

          <div className="p-4">
            <div className="text-[11px] text-[#8b95a7]">Güçlü Favori (≤1.85)</div>
            <div className="mt-1 font-mono text-xl font-bold tabular-nums text-[#60a5fa]">
              %{ws?.football_strong_fav_win_pct ?? "-"}
            </div>
            <div className="mt-1 font-mono text-[11px] text-[#8b95a7]">
              {ws?.football_strong_fav_count ?? 0} maç örneklemi
            </div>
          </div>

          <div className="p-4">
            <div className="text-[11px] text-[#8b95a7]">Biten Basketbol ({lookback}G)</div>
            <div className="mt-1 font-mono text-xl font-bold tabular-nums text-[#edf1f7]">
              {ws?.basketball_finished ?? 0}
            </div>
            <div className="mt-1 font-mono text-[11px] text-[#f59e0b]">
              Ev %{patternMatrix?.basketball_patterns.home_win_pct ?? "-"} • İY Koruma %
              {patternMatrix?.basketball_patterns.ht_leader_hold_pct ?? "-"}
            </div>
          </div>

          <div className="p-4">
            <div className="text-[11px] text-[#8b95a7]">Oran Kayıt Havuzu</div>
            <div className="mt-1 font-mono text-xl font-bold tabular-nums text-[#c8f542]">
              {overview.odds_snapshots}
            </div>
            <div className="mt-1 font-mono text-[11px] text-[#8b95a7]">
              Basket 165+ Tempo: %{patternMatrix?.basketball_patterns.high_tempo_165_pct ?? "-"}
            </div>
          </div>
        </div>
      )}

      {/* Pattern Matrix & HT/FT */}
      {patternMatrix && (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
          <div className="rounded-md border border-[#232936] bg-[#12161f] xl:col-span-2">
            <div className="border-b border-[#232936] px-4 py-3 text-sm font-semibold text-[#edf1f7]">
              Oran Bandı Pattern Matrisi (Son {lookback} Gün)
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#232936] text-[#8b95a7]">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Oran Bandı</th>
                    <th className="px-3 py-2.5 font-medium">Maç</th>
                    <th className="px-3 py-2.5 font-medium">MS 1</th>
                    <th className="px-3 py-2.5 font-medium">MS X</th>
                    <th className="px-3 py-2.5 font-medium">MS 2</th>
                    <th className="px-3 py-2.5 font-medium">2.5 Üst</th>
                    <th className="px-3 py-2.5 font-medium">KG Var</th>
                    <th className="px-4 py-2.5 font-medium">İY 0.5Ü</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#232936]/70">
                  {patternMatrix.football_bands.map((b) => (
                    <tr key={b.band} className="hover:bg-[#181d28]">
                      <td className="px-4 py-2.5 font-medium text-[#edf1f7]">{b.band}</td>
                      <td className="px-3 py-2.5 font-mono tabular-nums text-[#8b95a7]">{b.n}</td>
                      <td className="px-3 py-2.5 font-mono tabular-nums text-[#4ade80]">
                        {b.n ? `%${b.ms1_pct}` : "-"}
                      </td>
                      <td className="px-3 py-2.5 font-mono tabular-nums text-[#8b95a7]">
                        {b.n ? `%${b.msx_pct}` : "-"}
                      </td>
                      <td className="px-3 py-2.5 font-mono tabular-nums text-[#f59e0b]">
                        {b.n ? `%${b.ms2_pct}` : "-"}
                      </td>
                      <td className="px-3 py-2.5 font-mono tabular-nums text-[#60a5fa]">
                        {b.n ? `%${b.over25_pct}` : "-"}
                      </td>
                      <td className="px-3 py-2.5 font-mono tabular-nums text-[#edf1f7]">
                        {b.n ? `%${b.btts_pct}` : "-"}
                      </td>
                      <td className="px-4 py-2.5 font-mono tabular-nums text-[#8b95a7]">
                        {b.ht_over05_pct !== undefined && b.ht_over05_pct !== null
                          ? `%${b.ht_over05_pct}`
                          : "-"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-md border border-[#232936] bg-[#12161f]">
            <div className="border-b border-[#232936] px-4 py-3 text-sm font-semibold text-[#edf1f7]">
              İY / MS Dağılımı ({patternMatrix.ht_ft_total} maç)
            </div>
            <div className="space-y-2.5 p-4">
              {patternMatrix.ht_ft_distribution.map((item) => (
                <div key={item.pattern} className="space-y-1 text-xs">
                  <div className="flex justify-between font-mono tabular-nums">
                    <span className="font-semibold text-[#edf1f7]">{item.pattern}</span>
                    <span className="text-[#8b95a7]">
                      %{item.pct} ({item.count})
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-xs bg-[#181d28]">
                    <div
                      className="h-full bg-[#60a5fa]"
                      style={{ width: `${Math.min(100, item.pct)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Calibration */}
      <div className="rounded-md border border-[#232936] bg-[#12161f]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#232936] px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold text-[#edf1f7]">
              Geriye Dönük Ağırlık Kalibrasyonu (%30 / %70 Optimizasyonu)
            </h3>
            <p className="text-[11px] text-[#8b95a7]">
              En düşük Brier skorunu ve en yüksek sürpriz yakalama oranını veren katsayıları otomatik seçer
            </p>
          </div>
          <div className="flex gap-2">
            {[7, 14, 30].map((d) => (
              <button
                key={d}
                onClick={() => handleCalibrate(d)}
                disabled={calibrating}
                className="flex items-center gap-1.5 rounded bg-[#c8f542] px-3 py-1.5 text-xs font-semibold text-[#0b0e13] transition-opacity hover:opacity-90 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${calibrating ? "animate-spin" : ""}`} />
                {d}G Kalibre Et
              </button>
            ))}
          </div>
        </div>

        {calError && (
          <div className="border-b border-[#ef4444]/30 bg-[#ef4444]/10 px-4 py-2 text-xs text-[#ef4444]">
            {calError}
          </div>
        )}

        {calibration && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#232936] text-[#8b95a7]">
                <tr>
                  <th className="px-4 py-2.5 font-medium">
                    Profil (Örneklem: {calibration.sample_matches} maç • Saf Favori Baz: %
                    {calibration.baseline_fav_hit_rate})
                  </th>
                  <th className="px-4 py-2.5 font-medium">Brier Skoru</th>
                  <th className="px-4 py-2.5 font-medium">Genel İsabet</th>
                  <th className="px-4 py-2.5 font-medium">Sürpriz Yakalama</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#232936]/70">
                {calibration.grid.map((row, idx) => (
                  <tr
                    key={row.label}
                    className={idx === 0 ? "bg-[#c8f542]/10" : "hover:bg-[#181d28]"}
                  >
                    <td className="px-4 py-2.5 font-medium text-[#edf1f7]">
                      {row.label}
                      {idx === 0 && (
                        <span className="ml-2 rounded-xs bg-[#c8f542] px-1.5 py-0.5 text-[10px] font-bold text-[#0b0e13]">
                          Aktif
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 font-mono tabular-nums text-[#edf1f7]">
                      {row.brier_score}
                    </td>
                    <td className="px-4 py-2.5 font-mono tabular-nums text-[#4ade80]">
                      %{row.hit_rate}
                    </td>
                    <td className="px-4 py-2.5 font-mono tabular-nums text-[#f59e0b]">
                      %{row.upset_catch_rate}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Daily Self-Learning & Prediction Ledger */}
      {learning && (
        <div className="rounded-md border border-[#232936] bg-[#12161f]">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#232936] px-4 py-3">
            <div>
              <h3 className="text-sm font-semibold text-[#edf1f7]">
                Günlük Kendini Geliştirme Döngüsü & Tahmin Karnesi
              </h3>
              <p className="text-[11px] text-[#8b95a7]">
                Her yeni gün açılışında dünkü maçları kapatır, kayıtlı tahminleri puanlar ve
                ağırlıkları büyüyen veri havuzuna göre yeniden kalibre eder
              </p>
            </div>
            <button
              onClick={handleEvolve}
              disabled={evolving}
              className="flex items-center gap-1.5 rounded bg-[#c8f542] px-3 py-1.5 text-xs font-semibold text-[#0b0e13] transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${evolving ? "animate-spin" : ""}`} />
              {evolving ? "Öğreniyor..." : "Günlük Öğrenmeyi Çalıştır"}
            </button>
          </div>

          <div className="grid grid-cols-2 divide-y divide-[#232936] border-b border-[#232936] md:grid-cols-4 md:divide-x md:divide-y-0">
            <div className="p-3.5 text-xs">
              <div className="text-[#8b95a7]">Kaydedilen Tahmin</div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums text-[#edf1f7]">
                {learning.stats.total_logged}
              </div>
            </div>
            <div className="p-3.5 text-xs">
              <div className="text-[#8b95a7]">İsabet / Kayıp</div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums text-[#4ade80]">
                {learning.stats.won} / {learning.stats.lost}
              </div>
            </div>
            <div className="p-3.5 text-xs">
              <div className="text-[#8b95a7]">Gerçekleşen İsabet %</div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums text-[#c8f542]">
                {learning.stats.accuracy_pct !== null ? `%${learning.stats.accuracy_pct}` : "-"}
              </div>
            </div>
            <div className="p-3.5 text-xs">
              <div className="text-[#8b95a7]">Sonuç Bekleyen</div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums text-[#60a5fa]">
                {learning.stats.pending}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 divide-y divide-[#232936] xl:grid-cols-2 xl:divide-x xl:divide-y-0">
            <div className="p-4">
              <div className="mb-2 text-xs font-semibold text-[#edf1f7]">
                Öğrenme Geçmişi ({learning.learning_history.length})
              </div>
              {learning.learning_history.length === 0 ? (
                <div className="text-xs text-[#8b95a7]">
                  Henüz günlük evrim kaydı oluşmadı; sağ üstten tetikleyebilirsiniz.
                </div>
              ) : (
                <div className="max-h-48 space-y-1.5 overflow-y-auto text-xs">
                  {learning.learning_history.map((h) => (
                    <div
                      key={h.id}
                      className="rounded border border-[#232936] bg-[#0b0e13] px-3 py-2"
                    >
                      <div className="font-mono text-[10px] text-[#8b95a7]">{h.run_date}</div>
                      <div className="mt-0.5 text-[#edf1f7]">{h.summary}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="p-4">
              <div className="mb-2 text-xs font-semibold text-[#edf1f7]">
                Yeni Keşfedilen Deplasman Sürpriz Takımları (Son 14G)
              </div>
              {learning.emerging_bogey_teams.length === 0 ? (
                <div className="text-xs text-[#8b95a7]">
                  Son 14 günde favorilere karşı 2+ sürpriz yapan deplasman takımı henüz yok.
                </div>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {learning.emerging_bogey_teams.map((t) => (
                    <span
                      key={t.team}
                      className="rounded border border-[#232936] bg-[#0b0e13] px-2.5 py-1 text-xs text-[#edf1f7]"
                    >
                      {t.team}{" "}
                      <strong className="font-mono text-[#f59e0b]">
                        ({t.away_upsets_vs_fav} sürpriz)
                      </strong>
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Bogey Pairs + Sync History */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <div className="rounded-md border border-[#232936] bg-[#12161f]">
          <div className="border-b border-[#232936] px-4 py-3 text-sm font-semibold text-[#edf1f7]">
            Ters Takım (Bogey) Eşleşme Kuralları ({bogeyPairs.length})
          </div>
          <form
            onSubmit={handleAddBogey}
            className="grid grid-cols-2 gap-2 border-b border-[#232936] bg-[#0b0e13] p-3 text-xs"
          >
            <input
              placeholder="Favori Takım"
              value={teamA}
              onChange={(e) => setTeamA(e.target.value)}
              className="rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 text-[#edf1f7]"
            />
            <input
              placeholder="Rakip Takım"
              value={teamB}
              onChange={(e) => setTeamB(e.target.value)}
              className="rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 text-[#edf1f7]"
            />
            <input
              placeholder="Ters Sonuç Üreten"
              value={upsetTeam}
              onChange={(e) => setUpsetTeam(e.target.value)}
              className="rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 text-[#edf1f7]"
            />
            <div className="flex gap-2">
              <input
                placeholder="Kısa not"
                value={bogeyNote}
                onChange={(e) => setBogeyNote(e.target.value)}
                className="flex-1 rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 text-[#edf1f7]"
              />
              <button
                type="submit"
                className="flex items-center gap-1 rounded bg-[#181d28] border border-[#232936] px-3 py-1.5 font-semibold text-[#edf1f7] hover:border-[#363f52]"
              >
                <Plus className="h-3.5 w-3.5" /> Ekle
              </button>
            </div>
          </form>
          <div className="max-h-64 divide-y divide-[#232936]/70 overflow-y-auto">
            {bogeyPairs.map((p) => (
              <div key={p.id} className="px-4 py-2.5 text-xs">
                <div className="flex items-center justify-between font-medium text-[#edf1f7]">
                  <span>
                    {p.team_a} vs {p.team_b}
                  </span>
                  <span className="font-mono text-[11px] text-[#f59e0b]">
                    Ters: {p.upset_team}
                  </span>
                </div>
                {p.note && <div className="mt-0.5 text-[11px] text-[#8b95a7]">{p.note}</div>}
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-md border border-[#232936] bg-[#12161f]">
          <div className="border-b border-[#232936] px-4 py-3 text-sm font-semibold text-[#edf1f7]">
            Son Veri Çekme Kayıtları
          </div>
          <div className="max-h-80 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#232936] text-[#8b95a7]">
                <tr>
                  <th className="px-4 py-2 font-medium">Kaynak</th>
                  <th className="px-3 py-2 font-medium">Tarih</th>
                  <th className="px-3 py-2 font-medium">Adet</th>
                  <th className="px-4 py-2 font-medium">Durum</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#232936]/70">
                {(overview?.recent_syncs || []).map((log) => (
                  <tr key={log.id} className="hover:bg-[#181d28]">
                    <td className="px-4 py-2 font-mono uppercase text-[#edf1f7]">
                      {log.adapter}
                    </td>
                    <td className="px-3 py-2 font-mono text-[#8b95a7]">{log.target_date}</td>
                    <td className="px-3 py-2 font-mono text-[#edf1f7]">{log.matches_upserted}</td>
                    <td className="px-4 py-2 text-[#8b95a7]">{log.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
