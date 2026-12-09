from nse_toolkit.engine import _score_date_pair

COLS = [
    "Future Index Long",
    "Future Index Short",
    "Future Stock Long",
    "Future Stock Short",
    "Option Index Call Long",
    "Option Index Put Long",
    "Option Index Call Short",
    "Option Index Put Short",
    "Option Stock Call Long",
    "Option Stock Put Long",
    "Option Stock Call Short",
    "Option Stock Put Short",
]


def _row(**overrides):
    row = {col: 0 for col in COLS}
    row.update(overrides)
    return row


def test_0812_participant_scores_and_verdict():
    zero = _row()
    fii_today = _row(
        **{
            "Future Index Long": 2330,
            "Option Index Call Long": 72277,
            "Option Index Put Long": 65148,
        }
    )
    pro_today = _row(
        **{
            "Future Index Short": 1578,
            "Option Index Call Short": 112498,
            "Option Index Put Long": 1529,
        }
    )
    dii_today = _row(
        **{
            "Future Index Short": 139,
            "Option Index Call Long": 180,
            "Option Index Put Long": 6347,
        }
    )
    client_today = _row(
        **{
            "Option Index Call Long": 40040,
            "Option Index Put Short": 73025,
        }
    )

    ps = _score_date_pair(
        fii_today, zero, pro_today, zero, dii_today, zero, client_today, zero,
        "08-12-2026", "07-12-2026", 0.0,
    )

    assert ps["fii_raw_score"] == 0
    assert ps["pro_raw_score"] == -25
    assert ps["dii_raw_score"] == -21
    assert ps["weighted_clipped_before_adjustments"] == -23.4
    assert ps["retail_confirmation_score"] == -5
    assert ps["smart_money_score"] == -28.4
    assert "building the floor" in ps["retail_confirmation_message"]
    assert "Pro desks are writing index calls" in ps["action_desc"]