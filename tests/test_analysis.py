from abtest import analysis, simulate


def _prim(p, lo, hi):
    return {"p_value": p, "ci_low": lo, "ci_high": hi}


def test_decision_rule_table():
    assert analysis.decide(_prim(0.001, 0.1, 0.5), True, True)["verdict"] == "ship"
    assert analysis.decide(_prim(0.001, -0.5, -0.1), True, True)["verdict"] == "stop"
    assert analysis.decide(_prim(0.4, -0.1, 0.3), True, True)["verdict"] == "iterate"
    assert analysis.decide(_prim(0.001, 0.1, 0.5), False, True)["verdict"] == "stop"
    # a broken traffic split invalidates everything, however good the result looks
    assert analysis.decide(_prim(0.0001, 0.1, 0.5), True, False)["verdict"] == "invalid"


def test_exp1_analysis_shape_and_values():
    df = simulate.simulate_exp1(seed=3, n_users=30_000)
    r = analysis.analyze_exp1(df)
    assert r["n"]["control"] + r["n"]["variant"] == 30_000
    assert r["srm"]["ok"]
    assert len(r["segments"]) == 4
    assert all(0 <= s["p_holm"] <= 1 and s["p_holm"] >= s["p_value"] for s in r["segments"])
    assert r["design"]["n_required"] > 0 and len(r["weekly"]["rows"]) == 4
    assert r["impact"]["orders"][0] < r["impact"]["orders"][1] < r["impact"]["orders"][2]


def test_exp2_analysis_has_robustness_checks():
    df = simulate.simulate_exp2(seed=4, n_users=20_000)
    r = analysis.analyze_exp2(df)
    lo, hi = r["robustness"]["bootstrap_ci"]
    assert lo < r["primary"]["diff"] < hi
    assert 0.5 < r["robustness"]["zero_share"] < 0.7
    assert analysis.insights_exp2(r) and analysis.insights_exp1(analysis.analyze_exp1(
        simulate.simulate_exp1(seed=3, n_users=30_000)))


def test_guardrail_flags_significant_harm():
    df = simulate.simulate_exp1(seed=5, n_users=40_000)
    df.loc[(df.arm == "variant") & (df.converted == 1), "revenue"] *= 0.5  # halve order values
    r = analysis.analyze_exp1(df)
    assert not r["guardrail"]["ok"]
    assert r["decision"]["verdict"] == "stop"


def test_validation_against_truth_returns_one_row_per_effect():
    r1 = analysis.analyze_exp1(simulate.simulate_exp1(seed=3, n_users=30_000))
    r2 = analysis.analyze_exp2(simulate.simulate_exp2(seed=4, n_users=20_000))
    rows = analysis.validate_against_truth(r1, r2, simulate.true_effects())
    assert len(rows) == 6 and all("covered" in row for row in rows)
