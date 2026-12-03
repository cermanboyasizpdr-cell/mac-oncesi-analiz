import { useEffect, useState } from "react";
import { SlidersHorizontal } from "lucide-react";
import { api } from "../api";
import type { MatchContextFactors, UpsetEquation } from "../types";

interface Props {
  matchId: string;
  homeTeam: string;
  awayTeam: string;
  weightsUsed: { w_market: number; w_pattern: number; w_upset: number };
  upsetEquation: UpsetEquation;
  contextFactors: MatchContextFactors;
  onSaved: () => Promise<void>;
}

export function UpsetEquationCard({
  matchId,
  homeTeam,
  awayTeam,
  weightsUsed,
  upsetEquation,
  contextFactors,
  onSaved,
}: Props) {
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);

  const [bogeyScore, setBogeyScore] = useState(String(contextFactors.bogey_score ?? 0));
  const [bogeyNote, setBogeyNote] = useState(contextFactors.bogey_note ?? "");
  const [isPostIntl, setIsPostIntl] = useState(Boolean(contextFactors.is_post_international));
  const [homeIntl, setHomeIntl] = useState(String(contextFactors.home_intl_players ?? 0));
  const [awayIntl, setAwayIntl] = useState(String(contextFactors.away_intl_players ?? 0));
  const [homeNeed, setHomeNeed] = useState(String(contextFactors.home_need_score ?? 5));
  const [awayNeed, setAwayNeed] = useState(String(contextFactors.away_need_score ?? 5));
  const [tempC, setTempC] = useState(
    contextFactors.weather_temp_c !== null ? String(contextFactors.weather_temp_c) : ""
  );
  const [precipMm, setPrecipMm] = useState(
    contextFactors.weather_precip_mm !== null ? String(contextFactors.weather_precip_mm) : ""
  );
  const [windKmh, setWindKmh] = useState(
    contextFactors.weather_wind_kmh !== null ? String(contextFactors.weather_wind_kmh) : ""
  );

  useEffect(() => {
    setBogeyScore(String(contextFactors.bogey_score ?? 0));
    setBogeyNote(contextFactors.bogey_note ?? "");
    setIsPostIntl(Boolean(contextFactors.is_post_international));
    setHomeIntl(String(contextFactors.home_intl_players ?? 0));
    setAwayIntl(String(contextFactors.away_intl_players ?? 0));
    setHomeNeed(String(contextFactors.home_need_score ?? 5));
    setAwayNeed(String(contextFactors.away_need_score ?? 5));
    setTempC(contextFactors.weather_temp_c !== null ? String(contextFactors.weather_temp_c) : "");
    setPrecipMm(
      contextFactors.weather_precip_mm !== null ? String(contextFactors.weather_precip_mm) : ""
    );
    setWindKmh(
      contextFactors.weather_wind_kmh !== null ? String(contextFactors.weather_wind_kmh) : ""
    );
  }, [contextFactors]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.updateMatchContext(matchId, {
        bogey_score: parseFloat(bogeyScore) || 0,
        bogey_note: bogeyNote,
        is_post_international: isPostIntl,
        home_intl_players: parseInt(homeIntl, 10) || 0,
        away_intl_players: parseInt(awayIntl, 10) || 0,
        home_need_score: parseFloat(homeNeed) || 5,
        away_need_score: parseFloat(awayNeed) || 5,
        weather_temp_c: tempC ? parseFloat(tempC) : null,
        weather_precip_mm: precipMm ? parseFloat(precipMm) : null,
        weather_wind_kmh: windKmh ? parseFloat(windKmh) : null,
      });
      setEditing(false);
      await onSaved();
    } finally {
      setSaving(false);
    }
  };

  const risk = upsetEquation.upset_risk_score;
  const riskColor =
    risk >= 60 ? "text-[#ef4444]" : risk >= 42 ? "text-[#f59e0b]" : "text-[#4ade80]";

  return (
    <div className="rounded-md border border-[#232936] bg-[#12161f]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#232936] px-4 py-3">
        <div>
          <h3 className="text-sm font-semibold text-[#edf1f7]">Ters Sonuç Denklemi</h3>
          <div className="mt-0.5 font-mono text-[11px] tabular-nums text-[#8b95a7]">
            Piyasa %{Math.round(weightsUsed.w_market * 100)} / Pattern %
            {Math.round(weightsUsed.w_pattern * 100)} / Ters %{Math.round(weightsUsed.w_upset * 100)}
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-right">
            <div className="text-[10px] text-[#8b95a7]">Sürpriz Riski</div>
            <div className={`font-mono text-base font-bold tabular-nums ${riskColor}`}>
              %{risk}
            </div>
          </div>
          <button
            onClick={() => setEditing((v) => !v)}
            className="flex items-center gap-1.5 rounded border border-[#232936] bg-[#181d28] px-2.5 py-1.5 text-xs font-medium text-[#edf1f7] transition-colors hover:border-[#363f52]"
          >
            <SlidersHorizontal className="h-3.5 w-3.5 text-[#8b95a7]" />
            Parametreler
          </button>
        </div>
      </div>

      <div className="divide-y divide-[#232936]/70">
        {upsetEquation.components.map((c) => {
          const pct = Math.max(0, Math.min(100, Math.round((c.score + 0.3) * 80)));
          return (
            <div key={c.key} className="px-4 py-2.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-[#edf1f7]">{c.label}</span>
                <div className="flex items-center gap-3 font-mono tabular-nums">
                  <span className="text-[11px] text-[#8b95a7]">
                    w:%{Math.round(c.weight * 100)}
                  </span>
                  <span
                    className={`font-semibold ${
                      c.score > 0.25
                        ? "text-[#f59e0b]"
                        : c.score < 0
                        ? "text-[#4ade80]"
                        : "text-[#edf1f7]"
                    }`}
                  >
                    {c.score > 0 ? "+" : ""}
                    {c.score}
                  </span>
                </div>
              </div>
              <div className="mt-1.5 h-1 w-full overflow-hidden rounded-xs bg-[#181d28]">
                <div
                  className={`h-full ${c.score > 0.25 ? "bg-[#f59e0b]" : "bg-[#60a5fa]"}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
              <div className="mt-1 text-[11px] text-[#8b95a7]">{c.detail}</div>
            </div>
          );
        })}
      </div>

      {editing && (
        <form
          onSubmit={handleSave}
          className="space-y-3 border-t border-[#232936] bg-[#0b0e13] p-4 text-xs"
        >
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div>
              <label className="text-[#8b95a7]">Ters Takım Skoru (-1 Dep / +1 Ev)</label>
              <input
                type="number"
                step="0.05"
                min="-1"
                max="1"
                value={bogeyScore}
                onChange={(e) => setBogeyScore(e.target.value)}
                className="mt-1 w-full rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 font-mono text-[#edf1f7]"
              />
            </div>

            <div className="flex items-end pb-1.5">
              <label className="flex cursor-pointer items-center gap-2 text-[#edf1f7]">
                <input
                  type="checkbox"
                  checked={isPostIntl}
                  onChange={(e) => setIsPostIntl(e.target.checked)}
                  className="accent-[#c8f542]"
                />
                Milli Ara Sonrası Maç
              </label>
            </div>

            <div>
              <label className="text-[#8b95a7]">{homeTeam} Milli Oyuncu</label>
              <input
                type="number"
                min="0"
                max="26"
                value={homeIntl}
                onChange={(e) => setHomeIntl(e.target.value)}
                className="mt-1 w-full rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 font-mono text-[#edf1f7]"
              />
            </div>

            <div>
              <label className="text-[#8b95a7]">{awayTeam} Milli Oyuncu</label>
              <input
                type="number"
                min="0"
                max="26"
                value={awayIntl}
                onChange={(e) => setAwayIntl(e.target.value)}
                className="mt-1 w-full rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 font-mono text-[#edf1f7]"
              />
            </div>

            <div>
              <label className="text-[#8b95a7]">{homeTeam} Puana İhtiyaç (0-10)</label>
              <input
                type="number"
                step="0.5"
                min="0"
                max="10"
                value={homeNeed}
                onChange={(e) => setHomeNeed(e.target.value)}
                className="mt-1 w-full rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 font-mono text-[#edf1f7]"
              />
            </div>

            <div>
              <label className="text-[#8b95a7]">{awayTeam} Puana İhtiyaç (0-10)</label>
              <input
                type="number"
                step="0.5"
                min="0"
                max="10"
                value={awayNeed}
                onChange={(e) => setAwayNeed(e.target.value)}
                className="mt-1 w-full rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 font-mono text-[#edf1f7]"
              />
            </div>

            <div>
              <label className="text-[#8b95a7]">Sıcaklık (°C) / Yağış (mm)</label>
              <div className="mt-1 flex gap-1.5">
                <input
                  type="number"
                  step="0.5"
                  placeholder="°C"
                  value={tempC}
                  onChange={(e) => setTempC(e.target.value)}
                  className="w-1/2 rounded border border-[#232936] bg-[#12161f] px-2 py-1.5 font-mono text-[#edf1f7]"
                />
                <input
                  type="number"
                  step="0.5"
                  placeholder="mm"
                  value={precipMm}
                  onChange={(e) => setPrecipMm(e.target.value)}
                  className="w-1/2 rounded border border-[#232936] bg-[#12161f] px-2 py-1.5 font-mono text-[#edf1f7]"
                />
              </div>
            </div>

            <div>
              <label className="text-[#8b95a7]">Rüzgar (km/s)</label>
              <input
                type="number"
                step="1"
                placeholder="km/s"
                value={windKmh}
                onChange={(e) => setWindKmh(e.target.value)}
                className="mt-1 w-full rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 font-mono text-[#edf1f7]"
              />
            </div>
          </div>

          <div className="flex items-center gap-2">
            <input
              placeholder="Ters eşleşme notu (örn. Kasımpaşa Beşiktaş'a ters)"
              value={bogeyNote}
              onChange={(e) => setBogeyNote(e.target.value)}
              className="flex-1 rounded border border-[#232936] bg-[#12161f] px-2.5 py-1.5 text-[#edf1f7]"
            />
            <button
              type="submit"
              disabled={saving}
              className="rounded bg-[#c8f542] px-3.5 py-1.5 font-semibold text-[#0b0e13] transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              {saving ? "Hesaplanıyor..." : "Güncelle"}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
