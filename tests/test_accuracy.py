import json

import pytest

from nse_toolkit.engine import assess_run_quality, detect_flow_divergence, detect_index_rolls
from nse_toolkit.evaluate import metrics
from nse_toolkit.fetcher import _nearest_expiry
from nse_toolkit.prerender import DataQualityError, _check_data_dates, render_kpis


def _strike(strike, ce_oi=100000, pe_oi=100000, ce_doi=0, pe_doi=0):
    return {
        "strike": strike,
        "ce_oi": ce_oi,
        "ce_change_oi": ce_doi,
        "ce_vol": 0,
        "ce_ltp": 0,
        "ce_iv": 15,
        "pe_oi": pe_oi,
        "pe_change_oi": pe_doi,
        "pe_vol": 0,
        "pe_ltp": 0,
        "pe_iv": 15,
    }


def _index(strikes, ltp=25000, expiry="30-Jun-2026"):
    return {"ltp": ltp, "expiry": expiry, "strikes": strikes}


def test_prerender_uses_engine_score():
    html = render_kpis({}, None, {"smart_money_score": -28.4, "date": "08-12-2026"})
    assert "Bearish" in html
    assert "Score -28.4" in html
    assert "111,697" not in html


def test_prerender_date_mismatch_raises():
    with pytest.raises(DataQualityError):
        _check_data_dates({"date": "08-12-2026"}, "09-12-2026")


def test_nearest_expiry_prefers_earliest():
    assert _nearest_expiry(["30-Jun-2026", "29-Jul-2026"]) == "30-Jun-2026"
    assert _nearest_expiry(["2026-07-29", "2026-06-30"]) == "2026-06-30"
    assert _nearest_expiry(["not-a-date"]) is None


def test_magnet_is_max_pain():
    strikes = [_strike(s) for s in range(24000, 26001, 50)]
    result = detect_index_rolls({"NIFTY": _index(strikes)})
    assert result["NIFTY"]["magnet_basis"] == "MAX_PAIN"
    assert result["NIFTY"]["magnet_strike"] == result["NIFTY"]["max_pain"]


def test_divergence_requires_near_atm_band():
    strikes = [_strike(s, ce_doi=(20000 if s == 24950 else 0)) for s in range(24000, 26001, 50)]
    summary = {"fii_ce_net_short_change": 0, "fii_pe_net_short_change": 0}
    result = detect_flow_divergence({"NIFTY": _index(strikes)}, summary)
    hits = [d for d in result if d["strike"] == 24950]
    assert hits and hits[0]["type"] == "CE_BUILDING_ABOVE"
    assert hits[0]["confidence"] in {"high", "medium"}


def test_quality_refuses_date_mismatch():
    issues = assess_run_quality(
        {"date": "08-12-2026"},
        {"timestamp": "2026-12-09T12:00:00Z", "stocks": {"NIFTY": {}}},
    )
    assert any("!=" in i for i in issues)


def test_quality_accepts_matching_session():
    assert assess_run_quality(
        {"date": "09-12-2026"},
        {"timestamp": "2026-12-09T12:00:00Z", "stocks": {"NIFTY": {}}},
    ) == []


def test_metrics_uses_directional_calls():
    rows = [
        {"score": 20, "direction": 1},
        {"score": -20, "direction": -1},
        {"score": 0, "direction": 1},
    ]
    m = metrics(rows)
    assert m["calls"] == 2
    assert m["correct_calls"] == 2
    assert m["call_accuracy"] == 1.0


def test_roll_basis_labels_prior_snapshot(tmp_path):
    def doi(strike):
        if strike == 25000:
            return {"ce_doi": -5000, "pe_doi": -5000}
        if strike == 25050:
            return {"ce_doi": 3000, "pe_doi": 3000}
        return {"ce_doi": 0, "pe_doi": 0}

    strikes = [_strike(s, **doi(s)) for s in range(24000, 26001, 50)]
    prior = tmp_path / "2026-12-08.json"
    prior.write_text(json.dumps({"stocks": {"NIFTY": {"expiry": "30-Jun-2026", "strikes": strikes}}}))
    result = detect_index_rolls({"NIFTY": _index(strikes)}, history_dir=str(tmp_path))
    assert result["NIFTY"]["resistance_roll_basis"] == "prior_snapshot"
    assert result["NIFTY"]["support_roll_basis"] == "prior_snapshot"


def test_roll_basis_daily_change_without_history():
    strikes = [_strike(s) for s in range(24000, 26001, 50)]
    result = detect_index_rolls({"NIFTY": _index(strikes)})
    assert result["NIFTY"]["resistance_roll_basis"] == "daily_change"