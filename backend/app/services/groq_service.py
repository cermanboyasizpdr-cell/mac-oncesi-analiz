from __future__ import annotations

import json
import sqlite3
from typing import Any

import httpx

from app.db import utc_now_iso


GROQ_BASE_URL = "https://api.groq.com/openai/v1"


def fetch_groq_models(api_key: str) -> list[str]:
    clean = (api_key or "").strip()
    if not clean:
        raise ValueError("Groq API anahtarı girilmemiş.")

    with httpx.Client(timeout=12.0) as client:
        resp = client.get(
            f"{GROQ_BASE_URL}/models",
            headers={"Authorization": f"Bearer {clean}"},
        )
        if resp.status_code == 401:
            raise ValueError("Groq API anahtarı geçersiz (401 Unauthorized).")
        resp.raise_for_status()
        data = resp.json().get("data") or []

    excluded_tokens = ("whisper", "guard", "tts", "playai", "orpheus", "safeguard")
    models = sorted(
        str(m["id"])
        for m in data
        if m.get("id") and not any(tok in str(m["id"]).lower() for tok in excluded_tokens)
    )
    return models


def resolve_valid_model(api_key: str, preferred: str, role: str = "analyst") -> str:
    """Ensure selected Groq model exists on the user's account; otherwise pick best available."""
    try:
        available = fetch_groq_models(api_key)
    except Exception:
        return preferred
    if not available:
        return preferred
    if preferred in available:
        return preferred

    priority = (
        ["openai/gpt-oss-20b", "llama-3.1-8b-instant", "qwen/qwen3.8-27b", "allam-2-7b"]
        if role == "fast"
        else ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "llama-3.3-70b-versatile", "openai/gpt-oss-20b"]
    )
    for cand in priority:
        if cand in available:
            return cand
    return available[0]


def _groq_chat(
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    json_mode: bool = False,
    temperature: float = 0.25,
) -> str:
    payload: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    with httpx.Client(timeout=45.0) as client:
        resp = client.post(
            f"{GROQ_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key.strip()}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        if resp.status_code == 401:
            raise ValueError("Groq API anahtarı geçersiz.")
        if resp.status_code == 429:
            raise ValueError("Groq API hız/kota sınırına ulaşıldı (429). Kısa süre sonra tekrar deneyin.")
        if resp.status_code >= 400:
            raise ValueError(f"Groq API hatası ({resp.status_code}): {resp.text[:250]}")
        data = resp.json()

    choices = data.get("choices") or []
    if not choices:
        raise ValueError("Groq API boş yanıt döndürdü.")
    return str(choices[0]["message"]["content"]).strip()


def summarize_news_and_injuries(
    api_key: str,
    model: str,
    home_team: str,
    away_team: str,
    news_items: list[dict[str, Any]],
) -> str:
    if not news_items:
        return "Bu maç için henüz çekilmiş sakatlık, ceza veya haber kaydı bulunmuyor."

    compact_items = [
        {
            "tur": it.get("kind"),
            "takim": it.get("team"),
            "onem": it.get("severity"),
            "baslik": it.get("title"),
            "ozet": (it.get("snippet") or "")[:220],
            "kaynak": it.get("source"),
        }
        for it in news_items[:18]
    ]

    system_prompt = (
        "Sen profesyonel bir spor veri editörüsün. Görevin yalnızca sana verilen ham haber ve sakatlık "
        "kayıtlarını Türkçe olarak kısa, net ve olgusal biçimde özetlemektir. Veride olmayan hiçbir oyuncu, "
        "sakatlık veya istatistik uydurma."
    )
    user_prompt = (
        f"Maç: {home_team} vs {away_team}\n\n"
        f"Ham Kayıtlar:\n{json.dumps(compact_items, ensure_ascii=False)}\n\n"
        "Lütfen 4-6 madde halinde en kritik sakatlık, ceza, kadro ve form haberlerini özetle."
    )
    return _groq_chat(api_key, model, system_prompt, user_prompt, json_mode=False, temperature=0.2)


def generate_prematch_report(
    api_key: str,
    model: str,
    match_row: dict[str, Any],
    analysis: dict[str, Any],
    news_summary: str,
) -> dict[str, Any]:
    grounded_context = {
        "mac": {
            "spor": match_row["sport"],
            "lig": match_row["league"],
            "tarih": match_row["match_date"],
            "saat": match_row["kickoff_time"],
            "ev_sahibi": match_row["home_team"],
            "deplasman": match_row["away_team"],
        },
        "oran_ozeti": {
            "ev_oran": analysis["odds_features"].get("home_odd"),
            "beraberlik_oran": analysis["odds_features"].get("draw_odd"),
            "dep_oran": analysis["odds_features"].get("away_odd"),
            "ust_2_5_oran": analysis["odds_features"].get("over_odd"),
            "alt_2_5_oran": analysis["odds_features"].get("under_odd"),
            "ev_oran_degisimi_yuzde": analysis["odds_features"].get("home_drift_pct"),
            "dep_oran_degisimi_yuzde": analysis["odds_features"].get("away_drift_pct"),
        },
        "ev_form_son5": analysis["home_form"],
        "deplasman_form_son5": analysis["away_form"],
        "derin_istatistikler": {
            "ev_ortalama": (analysis.get("home_deep_stats") or {}).get("averages"),
            "ev_yuzdeler": (analysis.get("home_deep_stats") or {}).get("rates"),
            "dep_ortalama": (analysis.get("away_deep_stats") or {}).get("averages"),
            "dep_yuzdeler": (analysis.get("away_deep_stats") or {}).get("rates"),
            "h2h_mac_sayisi": len(analysis.get("h2h_history") or []),
        },
        "geriye_donuk_pattern": {
            "pencere_gun": analysis["lookback_days"],
            "orneklem": analysis["empirical"],
            "bulgular": analysis["insights"],
            "en_benzer_maclar": [
                {
                    "tarih": m["match_date"],
                    "mac": f"{m['home_team']} {m['home_score']}-{m['away_score']} {m['away_team']}",
                    "benzerlik": m["similarity"],
                    "ms1": m["home_odd"],
                    "ms2": m["away_odd"],
                }
                for m in analysis["matched_matches"][:6]
            ],
        },
        "tahmin_skalasi": [
            {
                "pazar": s["market"],
                "oran": s["odd"],
                "model_olasilik_yuzde": s["probability"],
                "piyasa_ima_yuzde": s["market_implied"],
                "pattern_gerceklesme_yuzde": s["pattern_rate"],
                "deger_farki_yuzde": s["edge_pct"],
                "guven_skoru": s["confidence"],
                "karar": s["verdict"],
            }
            for s in analysis["prediction_scale"]
        ],
        "kalibre_agirliklar": analysis.get("weights_used"),
        "ters_sonuc_denklemi": analysis.get("upset_equation"),
        "hava_ve_motivasyon_baglami": analysis.get("context_factors"),
        "haber_ve_sakatlik_ozeti": news_summary,
    }

    system_prompt = (
        "Sen deneyimli bir spor veri analistisin. Sana verilen doğrulanmış istatistik, oran hareketi, "
        "geriye dönük pattern sonuçları, ters sonuç denklemi (ters takım H2H, milli maç dönüşü ve milli oyuncu sayısı, "
        "hava koşullarının favoriye etkisi, puana ihtiyaç/motivasyon) ve haber özetine dayanarak Türkçe maç öncesi analiz raporu üret.\n"
        "KESİN KURALLAR:\n"
        "1. Veride bulunmayan skor, oran, oyuncu veya haber uydurma. Eksik veri varsa bunu açıkça belirt.\n"
        "2. Yalnızca doğal, akıcı ve profesyonel Türkçe kullan. JSON alan adlarını (örn. edge, verdict, home_drift_pct, p_over) "
        "veya İngilizce terimleri (Both Teams to Score, over/under, drift) ASLA metnin içinde yazma; Türkçe karşılıklarını kullan.\n"
        "3. `tahmin_skalasi` tablosundaki olasılık ve güven skorlarıyla birebir tutarlı yorum yap; yüksek olasılıklı favoriyi ve sürpriz riskini ayrı ayrı değerlendir.\n"
        "Yanıtı YALNIZCA şu anahtarlara sahip geçerli bir JSON objesi olarak ver:\n"
        "{\n"
        '  "mac_hikayesi": "2-3 cümlelik genel çerçeve",\n'
        '  "kadro_ve_sakatlik_ozeti": "Haber ve eksiklerin maça etkisi",\n'
        '  "pattern_ve_oran_uyumu": "Son X gün pattern sonuçları ve oran hareketi yorumu",\n'
        '  "tahmin_skalasi_yorumu": "En mantıklı seçenek(ler) ve nedenleri",\n'
        '  "dikkat_edilecek_riskler": ["Risk 1", "Risk 2"],\n'
        '  "onerilen_yaklasim": "Güçlü Uyum / Kontrollü Değer / Pas Geç şeklinde kısa karar"\n'
        "}"
    )

    raw = _groq_chat(
        api_key,
        model,
        system_prompt,
        json.dumps(grounded_context, ensure_ascii=False),
        json_mode=True,
        temperature=0.25,
    )
    try:
        parsed = json.loads(raw)
    except Exception:
        parsed = {
            "mac_hikayesi": raw,
            "kadro_ve_sakatlik_ozeti": news_summary,
            "pattern_ve_oran_uyumu": "",
            "tahmin_skalasi_yorumu": "",
            "dikkat_edilecek_riskler": [],
            "onerilen_yaklasim": "İncele",
        }
    return parsed


def save_ai_report(
    conn: sqlite3.Connection,
    match_id: str,
    model_fast: str,
    model_analyst: str,
    news_summary: str,
    analyst_report: dict[str, Any],
) -> dict[str, Any]:
    created_at = utc_now_iso()
    conn.execute(
        """
        INSERT INTO ai_reports (
            match_id, model_fast, model_analyst, news_summary, analyst_report_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            match_id,
            model_fast,
            model_analyst,
            news_summary,
            json.dumps(analyst_report, ensure_ascii=False),
            created_at,
        ),
    )
    return {
        "match_id": match_id,
        "model_fast": model_fast,
        "model_analyst": model_analyst,
        "news_summary": news_summary,
        "analyst_report": analyst_report,
        "created_at": created_at,
    }
