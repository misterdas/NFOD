from nse_toolkit.engine import retail_put_verdict


def test_put_confirmation_wording_and_score():
    msg, score = retail_put_verdict(-73025, -65148)
    assert msg == (
        "RETAIL PUT CONFIRMATION: Retail is net short puts while FIIs are net long puts, "
        "building the floor."
    )
    assert score == -5


def test_put_confirmation_boundary_is_strict():
    msg, score = retail_put_verdict(-25000, -65148)
    assert msg is None
    assert score == 0


def test_put_confirmation_requires_fii_long_puts():
    msg, score = retail_put_verdict(-73025, 10000)
    assert msg is None
    assert score == 0