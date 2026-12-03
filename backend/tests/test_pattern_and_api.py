from __future__ import annotations

from datetime import date, timedelta
import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import AppSettings, save_settings
from app.db import (
    get_conn,
    init_db,
    record_odds_snapshot,
    upsert_match,
    upsert_match_context_factors,
    upsert_news_injury,
)
from app.main import app
from app.services.calibration_engine import run_calibration_backtest
from app.services.learning_engine import (
    evaluate_finished_predictions,
    get_learning_overview,
    log_prediction_snapshot,
)
from app.services.pattern_engine import analyze_match_patterns


def test_pattern_matching_and_prediction_scale(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("MAC_ONCESI_DB_PATH", str(db_file))
    monkeypatch.setenv("MAC_ONCESI_DATA_DIR", str(tmp_path))
    init_db(db_file)

    today = date.today()
    today_str = today.isoformat()

    with get_conn(db_file) as conn:
        # Insert 6 finished football matches in the last 5 days with ~1.65 home fav + high over25
        for idx in range(1, 7):
            d_str = (today - timedelta(days=idx % 5 + 1)).isoformat()
            mid = f"test:hist:{idx}"
            upsert_match(
                conn,
                {
                    "id": mid,
                    "source": "test",
                    "sport": "football",
                    "league": "Türkiye - Süper Lig",
                    "match_date": d_str,
                    "kickoff_time": "20:00",
                    "home_team": f"EvTakım{idx}",
                    "away_team": f"DepTakım{idx}",
                    "status": "finished",
                    "home_score": 2,
                    "away_score": 1,
                    "ht_home_score": 1,
                    "ht_away_score": 0,
                },
            )
            record_odds_snapshot(
                conn, mid, "mackolik_iddaa", "1X2", home_odd=1.65, draw_odd=3.70, away_odd=4.60
            )
            record_odds_snapshot(
                conn, mid, "mackolik_iddaa", "OU_2_5", over_odd=1.68, under_odd=2.05, line_value=2.5
            )

        # Insert upcoming target match today with similar odds & opening drop
        target_id = "test:target:1"
        upsert_match(
            conn,
            {
                "id": target_id,
                "source": "test",
                "sport": "football",
                "league": "Türkiye - Süper Lig",
                "match_date": today_str,
                "kickoff_time": "20:00",
                "home_team": "Galatasaray",
                "away_team": "Fenerbahçe",
                "status": "scheduled",
            },
        )
        record_odds_snapshot(
            conn, target_id, "mackolik_iddaa", "1X2", home_odd=1.80, draw_odd=3.50, away_odd=4.20
        )
        record_odds_snapshot(
            conn, target_id, "mackolik_iddaa", "1X2", home_odd=1.66, draw_odd=3.65, away_odd=4.55
        )
        record_odds_snapshot(
            conn, target_id, "mackolik_iddaa", "OU_2_5", over_odd=1.70, under_odd=2.02, line_value=2.5
        )
        upsert_news_injury(
            conn,
            {
                "match_id": target_id,
                "team": "Fenerbahçe",
                "kind": "injury",
                "player_name": "Test Oyuncu",
                "severity": "high",
                "title": "Test Oyuncu sakat",
                "snippet": "Maç kadrosunda yok.",
                "source": "Test",
            },
        )

        analysis_7d = analyze_match_patterns(conn, target_id, lookback_days=7)

    assert analysis_7d["empirical"]["sample_size"] == 6
    assert analysis_7d["empirical"]["home_win_pct"] == 100.0
    assert analysis_7d["empirical"]["over25_pct"] == 100.0
    assert analysis_7d["odds_features"]["home_drift_pct"] < 0
    assert len(analysis_7d["prediction_scale"]) >= 5
    assert analysis_7d["top_pick"] is not None
    assert "home_deep_stats" in analysis_7d
    assert "away_deep_stats" in analysis_7d


def test_api_settings_masking_and_matches_endpoint(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "api_test.db"
    monkeypatch.setenv("MAC_ONCESI_DB_PATH", str(db_file))
    monkeypatch.setenv("MAC_ONCESI_DATA_DIR", str(tmp_path))
    init_db(db_file)
    save_settings(AppSettings(groq_api_key="gsk_test_1234567890abcdef"))

    client = TestClient(app)
    res_health = client.get("/api/health")
    assert res_health.status_code == 200
    assert res_health.json()["status"] == "ok"

    res_settings = client.get("/api/settings")
    assert res_settings.status_code == 200
    data = res_settings.json()
    assert data["has_groq_key"] is True
    assert "1234567890" not in data["groq_api_key_masked"]
    assert data["groq_api_key_masked"].startswith("gsk_te")


def test_upset_equation_and_calibration_backtest(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "upset_cal.db"
    monkeypatch.setenv("MAC_ONCESI_DB_PATH", str(db_file))
    monkeypatch.setenv("MAC_ONCESI_DATA_DIR", str(tmp_path))
    init_db(db_file)

    today = date.today()
    with get_conn(db_file) as conn:
        # 6 finished matches where strong favorites frequently dropped points when upset risk was high
        for idx in range(1, 7):
            d_str = (today - timedelta(days=idx + 1)).isoformat()
            mid = f"cal:hist:{idx}"
            is_upset = idx % 2 == 0
            upsert_match(
                conn,
                {
                    "id": mid,
                    "source": "test",
                    "sport": "football",
                    "league": "Türkiye - Süper Lig",
                    "match_date": d_str,
                    "kickoff_time": "20:00",
                    "home_team": "Beşiktaş" if is_upset else f"EvFav{idx}",
                    "away_team": "Kasımpaşa" if is_upset else f"DepDog{idx}",
                    "status": "finished",
                    "home_score": 1 if is_upset else 2,
                    "away_score": 2 if is_upset else 0,
                },
            )
            record_odds_snapshot(
                conn, mid, "mackolik_iddaa", "1X2", home_odd=1.55, draw_odd=4.00, away_odd=5.20
            )
            if is_upset:
                upsert_match_context_factors(
                    conn,
                    mid,
                    {
                        "is_post_international": 1,
                        "home_intl_players": 10,
                        "away_intl_players": 2,
                        "weather_fav_penalty": 0.65,
                        "home_need_score": 5.0,
                        "away_need_score": 9.0,
                    },
                )

        # Upcoming Besiktas vs Kasimpasa with full upset context
        target_id = "cal:target:bjk_kas"
        upsert_match(
            conn,
            {
                "id": target_id,
                "source": "test",
                "sport": "football",
                "league": "Türkiye - Süper Lig",
                "match_date": today.isoformat(),
                "kickoff_time": "20:00",
                "home_team": "Beşiktaş",
                "away_team": "Kasımpaşa",
                "status": "scheduled",
            },
        )
        record_odds_snapshot(
            conn, target_id, "mackolik_iddaa", "1X2", home_odd=1.55, draw_odd=4.00, away_odd=5.20
        )

        # Baseline without extra weather/intl context (bogey pair alone still detects Kasimpasa!)
        base_an = analyze_match_patterns(conn, target_id, lookback_days=14)
        base_home_prob = next(
            s["probability"] for s in base_an["prediction_scale"] if "MS 1" in s["market"]
        )

        # Now add post-international break + heavy weather + relegation motivation for Kasimpasa
        upsert_match_context_factors(
            conn,
            target_id,
            {
                "is_post_international": 1,
                "home_intl_players": 11,
                "away_intl_players": 2,
                "weather_city": "İstanbul",
                "weather_temp_c": 4.0,
                "weather_precip_mm": 5.0,
                "weather_wind_kmh": 35.0,
                "weather_fav_penalty": 0.71,
                "home_need_score": 5.0,
                "away_need_score": 9.2,
            },
        )
        upset_an = analyze_match_patterns(conn, target_id, lookback_days=14)
        upset_home_prob = next(
            s["probability"] for s in upset_an["prediction_scale"] if "MS 1" in s["market"]
        )

        assert upset_an["upset_equation"]["upset_risk_score"] > base_an["upset_equation"]["upset_risk_score"]
        assert upset_home_prob < base_home_prob

        cal_res = run_calibration_backtest(conn, lookback_days=30, sport="football", apply_best=True)
        assert cal_res["sample_matches"] == 6
        assert len(cal_res["grid"]) == 7

    client = TestClient(app)
    ctx_resp = client.post(
        "/api/matches/cal:target:bjk_kas/context",
        json={"home_intl_players": 12, "is_post_international": True},
    )
    assert ctx_resp.status_code == 200
    assert ctx_resp.json()["context_factors"]["home_intl_players"] == 12

    cal_resp = client.post(
        "/api/calibration/run",
        json={"lookback_days": 30, "sport": "football", "apply_best": True},
    )
    assert cal_resp.status_code == 200
    assert cal_resp.json()["best"]["w_upset"] >= 0.05


def test_prediction_logging_and_self_learning_grading(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "learn.db"
    monkeypatch.setenv("MAC_ONCESI_DB_PATH", str(db_file))
    monkeypatch.setenv("MAC_ONCESI_DATA_DIR", str(tmp_path))
    init_db(db_file)

    today_str = date.today().isoformat()
    with get_conn(db_file) as conn:
        upsert_match(
            conn,
            {
                "id": "learn:m1",
                "source": "test",
                "sport": "football",
                "league": "Türkiye - Süper Lig",
                "match_date": today_str,
                "kickoff_time": "20:00",
                "home_team": "Galatasaray",
                "away_team": "Antalyaspor",
                "status": "scheduled",
            },
        )
        log_prediction_snapshot(
            conn,
            match_id="learn:m1",
            sport="football",
            match_date=today_str,
            top_pick={"market": "MS 1 (Ev Sahibi)", "probability": 70.0, "odd": 1.35},
            upset_risk_score=18.0,
            weights_used={"w_market": 0.5, "w_pattern": 0.3, "w_upset": 0.2},
        )
        # Match finishes 3-1 -> MS 1 prediction should grade as 'won'
        upsert_match(
            conn,
            {
                "id": "learn:m1",
                "source": "test",
                "sport": "football",
                "league": "Türkiye - Süper Lig",
                "match_date": today_str,
                "home_team": "Galatasaray",
                "away_team": "Antalyaspor",
                "status": "finished",
                "home_score": 3,
                "away_score": 1,
            },
        )
        ev = evaluate_finished_predictions(conn)
        assert ev["graded"] == 1
        assert ev["hits"] == 1

        ov = get_learning_overview(conn)
        assert ov["stats"]["won"] == 1
        assert ov["stats"]["accuracy_pct"] == 100.0

    client = TestClient(app)
    resp = client.get("/api/learning/overview")
    assert resp.status_code == 200
    assert resp.json()["stats"]["won"] == 1

    pred_resp = client.get(f"/api/predictions?date={today_str}&outcome=won")
    assert pred_resp.status_code == 200
    pdata = pred_resp.json()
    assert pdata["summary"]["won"] == 1
    assert pdata["summary"]["avg_winning_odd"] == 1.35
    assert pdata["summary"]["roi_pct"] == 35.0


def test_public_web_mode_byok_isolation_and_admin_guard(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "web_mode.db"
    monkeypatch.setenv("MAC_ONCESI_DB_PATH", str(db_file))
    monkeypatch.setenv("MAC_ONCESI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PUBLIC_WEB_MODE", "1")
    monkeypatch.setenv("ADMIN_SECRET", "gizli-yonetici-123")
    init_db(db_file)
    save_settings(AppSettings(groq_api_key="gsk_server_should_stay_hidden"))

    client = TestClient(app)

    # Server key must never be exposed in PUBLIC_WEB_MODE
    s_res = client.get("/api/settings")
    assert s_res.status_code == 200
    s_data = s_res.json()
    assert s_data["public_web_mode"] is True
    assert s_data["admin_protected"] is True
    assert s_data["has_groq_key"] is False
    assert s_data["groq_api_key_masked"] == ""

    # Unauthenticated visitor cannot modify shared server settings or bogey pairs
    forbid_res = client.post("/api/settings", json={"default_lookback_days": 14})
    assert forbid_res.status_code == 403

    forbid_bogey = client.post(
        "/api/bogey-pairs",
        json={"team_a": "A", "team_b": "B", "upset_team": "B"},
    )
    assert forbid_bogey.status_code == 403

    # Admin with valid X-Admin-Token can update shared settings, yet groq_api_key is never persisted
    ok_res = client.post(
        "/api/settings",
        headers={"X-Admin-Token": "gizli-yonetici-123"},
        json={"default_lookback_days": 14, "groq_api_key": "gsk_attempt_persist"},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["default_lookback_days"] == 14
    assert ok_res.json()["has_groq_key"] is False

