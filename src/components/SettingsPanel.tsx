import { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Lock, Save, Trash2 } from "lucide-react";
import {
  api,
  clearBrowserGroqPrefs,
  getAdminToken,
  getBrowserGroqPrefs,
  maskBrowserKey,
  saveBrowserGroqPrefs,
  setAdminToken,
} from "../api";
import type { AppSettingsResponse } from "../types";

interface Props {
  settings: AppSettingsResponse;
  onUpdated: (s: AppSettingsResponse) => void;
  onBrowserPrefsChanged: () => void;
}

export function SettingsPanel({ settings, onUpdated, onBrowserPrefsChanged }: Props) {
  const initialBrowser = getBrowserGroqPrefs();
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [storedBrowserKey, setStoredBrowserKey] = useState(initialBrowser.apiKey);
  const [fastModel, setFastModel] = useState(
    initialBrowser.fastModel || settings.groq_fast_model
  );
  const [analystModel, setAnalystModel] = useState(
    initialBrowser.analystModel || settings.groq_analyst_model
  );

  const [adapters, setAdapters] = useState<Record<string, boolean>>(settings.enabled_adapters);
  const [rssText, setRssText] = useState(settings.custom_rss_feeds.join("\n"));
  const [adminTokenInput, setAdminTokenInput] = useState(getAdminToken());
  const [models, setModels] = useState<string[]>([]);
  const [testing, setTesting] = useState(false);
  const [savingGroq, setSavingGroq] = useState(false);
  const [savingServer, setSavingServer] = useState(false);
  const [groqMsg, setGroqMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [serverMsg, setServerMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    void api.getGroqModels().then((res) => setModels(res.models));
  }, [storedBrowserKey]);

  const effectiveMaskedKey = storedBrowserKey
    ? maskBrowserKey(storedBrowserKey)
    : settings.has_groq_key
    ? settings.groq_api_key_masked
    : "";

  const handleTest = async () => {
    setTesting(true);
    setGroqMsg(null);
    try {
      const candidateKey = apiKeyInput.trim() || storedBrowserKey || undefined;
      const res = await api.testGroq(candidateKey);
      setModels(res.models);
      if (res.models.length > 0) {
        if (!res.models.includes(fastModel)) {
          setFastModel(
            res.models.find((m) => m.includes("20b") || m.includes("8b")) || res.models[0]
          );
        }
        if (!res.models.includes(analystModel)) {
          setAnalystModel(
            res.models.find((m) => m.includes("120b") || m.includes("70b") || m.includes("qwen")) ||
              res.models[0]
          );
        }
      }
      setGroqMsg({
        ok: true,
        text: `Groq bağlantısı doğrulandı (${res.count} aktif model).`,
      });
    } catch (e) {
      setGroqMsg({
        ok: false,
        text: e instanceof Error ? e.message : "Groq bağlantı testi başarısız.",
      });
    } finally {
      setTesting(false);
    }
  };

  const handleSaveBrowserGroq = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingGroq(true);
    setGroqMsg(null);
    try {
      const nextKey = apiKeyInput.trim() || storedBrowserKey;
      saveBrowserGroqPrefs({
        apiKey: nextKey,
        fastModel,
        analystModel,
      });
      setStoredBrowserKey(nextKey);
      setApiKeyInput("");
      onBrowserPrefsChanged();

      if (!settings.public_web_mode && nextKey) {
        const updated = await api.updateSettings({
          groq_api_key: nextKey,
          groq_fast_model: fastModel,
          groq_analyst_model: analystModel,
        });
        onUpdated(updated);
      }

      setGroqMsg({
        ok: true,
        text: "Kişisel Groq API anahtarınız ve model seçiminiz yalnızca bu tarayıcıya kaydedildi.",
      });
    } catch (e) {
      setGroqMsg({
        ok: false,
        text: e instanceof Error ? e.message : "Kaydedilemedi",
      });
    } finally {
      setSavingGroq(false);
    }
  };

  const handleClearBrowserGroq = () => {
    clearBrowserGroqPrefs();
    setStoredBrowserKey("");
    setApiKeyInput("");
    onBrowserPrefsChanged();
    setGroqMsg({
      ok: true,
      text: "Tarayıcıdaki Groq API anahtarı temizlendi.",
    });
  };

  const handleSaveServerSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingServer(true);
    setServerMsg(null);
    try {
      setAdminToken(adminTokenInput);
      const payload: Record<string, unknown> = {
        enabled_adapters: adapters,
        custom_rss_feeds: rssText
          .split("\n")
          .map((l) => l.trim())
          .filter(Boolean),
      };
      const updated = await api.updateSettings(payload);
      onUpdated(updated);
      setServerMsg({ ok: true, text: "Ortak sunucu ayarları güncellendi." });
    } catch (e) {
      setServerMsg({
        ok: false,
        text: e instanceof Error ? e.message : "Ortak ayarlar kaydedilemedi",
      });
    } finally {
      setSavingServer(false);
    }
  };

  const handleVerifyAdmin = async () => {
    setServerMsg(null);
    try {
      setAdminToken(adminTokenInput);
      await api.verifyAdminToken(adminTokenInput);
      setServerMsg({
        ok: true,
        text: "Yönetici anahtarı doğrulandı ve bu tarayıcıda aktif edildi.",
      });
    } catch (e) {
      setServerMsg({
        ok: false,
        text: e instanceof Error ? e.message : "Yönetici anahtarı geçersiz.",
      });
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="border-b border-[#232936] pb-4">
        <h1 className="text-lg font-bold text-[#edf1f7]">Ayarlar & Kişisel Groq API (BYOK)</h1>
        <p className="mt-0.5 text-xs text-[#8b95a7]">
          Girdiğiniz Groq API anahtarı sunucuya kaydedilmez; yalnızca kendi tarayıcınızda (
          <code className="text-[#c8f542]">localStorage</code>) saklanır ve diğer ziyaretçilerle
          paylaşılmaz.
        </p>
      </div>

      {/* Personal Browser-Only Groq Form */}
      <form
        onSubmit={handleSaveBrowserGroq}
        className="space-y-4 rounded-md border border-[#232936] bg-[#12161f] p-5"
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#edf1f7]">
            <KeyRound className="h-4 w-4 text-[#c8f542]" />
            Kişisel Groq API Bağlantınız
          </div>
          {effectiveMaskedKey && (
            <span className="flex items-center gap-1 font-mono text-[11px] text-[#4ade80]">
              <CheckCircle2 className="h-3.5 w-3.5" /> {effectiveMaskedKey}
            </span>
          )}
        </div>

        <div>
          <label className="text-xs font-medium text-[#edf1f7]">
            Groq API Anahtarı (console.groq.com)
          </label>
          <div className="mt-1.5 flex flex-wrap gap-2">
            <input
              type="password"
              placeholder={
                effectiveMaskedKey
                  ? "Değiştirmek için yeni gsk_... anahtarı girin"
                  : "gsk_..."
              }
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
              className="min-w-[200px] flex-1 rounded border border-[#232936] bg-[#0b0e13] px-3 py-2 font-mono text-xs text-[#edf1f7] outline-none focus:border-[#c8f542]"
            />
            <button
              type="button"
              onClick={handleTest}
              disabled={testing}
              className="rounded border border-[#232936] bg-[#181d28] px-3.5 py-2 text-xs font-medium text-[#edf1f7] hover:border-[#363f52] disabled:opacity-50"
            >
              {testing ? "Test Ediliyor..." : "Bağlantıyı Test Et"}
            </button>
            {storedBrowserKey && (
              <button
                type="button"
                onClick={handleClearBrowserGroq}
                title="Tarayıcıdan anahtarı sil"
                className="flex items-center gap-1 rounded border border-[#ef4444]/40 bg-[#ef4444]/10 px-3 py-2 text-xs font-medium text-[#ef4444] hover:bg-[#ef4444]/20"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Sil
              </button>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label className="text-xs font-medium text-[#edf1f7]">Haber Özetleyici Model</label>
            <select
              value={fastModel}
              onChange={(e) => setFastModel(e.target.value)}
              className="mt-1.5 w-full rounded border border-[#232936] bg-[#0b0e13] px-3 py-2 font-mono text-xs text-[#edf1f7]"
            >
              {[fastModel, ...models.filter((m) => m !== fastModel)].map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="text-xs font-medium text-[#edf1f7]">Baş Analist Model</label>
            <select
              value={analystModel}
              onChange={(e) => setAnalystModel(e.target.value)}
              className="mt-1.5 w-full rounded border border-[#232936] bg-[#0b0e13] px-3 py-2 font-mono text-xs text-[#edf1f7]"
            >
              {[analystModel, ...models.filter((m) => m !== analystModel)].map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
        </div>

        {groqMsg && (
          <div
            className={`rounded border px-3 py-2 text-xs ${
              groqMsg.ok
                ? "border-[#4ade80]/40 bg-[#4ade80]/10 text-[#4ade80]"
                : "border-[#ef4444]/40 bg-[#ef4444]/10 text-[#ef4444]"
            }`}
          >
            {groqMsg.text}
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={savingGroq}
            className="flex items-center gap-2 rounded bg-[#c8f542] px-4 py-2 text-xs font-semibold text-[#0b0e13] transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" />
            {savingGroq ? "Kaydediliyor..." : "Tarayıcıma Kaydet"}
          </button>
        </div>
      </form>

      {/* Shared Server Settings (Admin Protected in Public Web Mode) */}
      <form
        onSubmit={handleSaveServerSettings}
        className="space-y-4 rounded-md border border-[#232936] bg-[#12161f] p-5"
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#edf1f7]">
            <Lock className="h-4 w-4 text-[#8b95a7]" />
            Ortak Sunucu Ayarları (Veri Adaptörleri & RSS)
          </div>
          {settings.admin_protected && (
            <span className="rounded border border-[#f59e0b]/40 bg-[#f59e0b]/10 px-2 py-0.5 text-[11px] text-[#f59e0b]">
              Yönetici Korumalı
            </span>
          )}
        </div>

        {settings.public_web_mode && (
          <div>
            <label className="text-xs font-medium text-[#edf1f7]">
              Site Yönetici Anahtarı (Yalnızca site sahibi ortak ayarları değiştirebilir)
            </label>
            <div className="mt-1.5 flex gap-2">
              <input
                type="password"
                placeholder="Yönetici şifresi..."
                value={adminTokenInput}
                onChange={(e) => setAdminTokenInput(e.target.value)}
                className="flex-1 rounded border border-[#232936] bg-[#0b0e13] px-3 py-2 font-mono text-xs text-[#edf1f7] outline-none focus:border-[#c8f542]"
              />
              <button
                type="button"
                onClick={handleVerifyAdmin}
                className="rounded border border-[#232936] bg-[#181d28] px-3.5 py-2 text-xs font-medium text-[#edf1f7] hover:border-[#363f52]"
              >
                Doğrula
              </button>
            </div>
          </div>
        )}

        <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
          {[
            { id: "mackolik", label: "Mackolik" },
            { id: "espn", label: "ESPN" },
            { id: "sofascore", label: "Sofascore" },
            { id: "news_rss", label: "Haber RSS" },
          ].map((ad) => (
            <label
              key={ad.id}
              className="flex cursor-pointer items-center gap-2 rounded border border-[#232936] bg-[#0b0e13] px-3 py-2 text-xs text-[#edf1f7]"
            >
              <input
                type="checkbox"
                checked={Boolean(adapters[ad.id])}
                onChange={(e) =>
                  setAdapters((prev) => ({ ...prev, [ad.id]: e.target.checked }))
                }
                className="accent-[#c8f542]"
              />
              {ad.label}
            </label>
          ))}
        </div>

        <div>
          <label className="text-xs font-medium text-[#edf1f7]">Özel RSS Adresleri</label>
          <textarea
            value={rssText}
            onChange={(e) => setRssText(e.target.value)}
            rows={3}
            className="mt-1.5 w-full rounded border border-[#232936] bg-[#0b0e13] p-3 font-mono text-xs text-[#edf1f7]"
          />
        </div>

        {serverMsg && (
          <div
            className={`rounded border px-3 py-2 text-xs ${
              serverMsg.ok
                ? "border-[#4ade80]/40 bg-[#4ade80]/10 text-[#4ade80]"
                : "border-[#ef4444]/40 bg-[#ef4444]/10 text-[#ef4444]"
            }`}
          >
            {serverMsg.text}
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={savingServer}
            className="flex items-center gap-2 rounded border border-[#232936] bg-[#181d28] px-4 py-2 text-xs font-semibold text-[#edf1f7] transition-colors hover:border-[#363f52] disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" />
            {savingServer ? "Kaydediliyor..." : "Ortak Ayarları Güncelle"}
          </button>
        </div>
      </form>
    </div>
  );
}
