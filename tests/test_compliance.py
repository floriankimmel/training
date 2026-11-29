from training.compliance import compliance, percent


def test_bands():
    assert compliance(60, 60, planned=True, past=True) == "green"
    assert compliance(60, 48, planned=True, past=True) == "green"     # 80 %
    assert compliance(60, 40, planned=True, past=True) == "yellow"    # 67 %
    assert compliance(60, 80, planned=True, past=True) == "yellow"    # 133 %
    assert compliance(60, 20, planned=True, past=True) == "orange"
    assert compliance(60, 100, planned=True, past=True) == "orange"


def test_missing_and_unplanned():
    assert compliance(60, 0, planned=True, past=True) == "red"
    assert compliance(60, None, planned=True, past=False) == "planned"
    assert compliance(None, 30, planned=False, past=True) == "unplanned"
    assert compliance(None, 0, planned=False, past=True) == "rest"
    assert compliance(None, 25, planned=True, past=True) == "green"


def test_percent():
    assert percent(60, 45) == 75 and percent(None, 10) is None
