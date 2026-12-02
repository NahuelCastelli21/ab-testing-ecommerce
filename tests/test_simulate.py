import numpy as np

from abtest import simulate


def test_same_seed_same_data():
    a = simulate.simulate_exp1(seed=5, n_users=2_000)
    b = simulate.simulate_exp1(seed=5, n_users=2_000)
    assert a.equals(b)
    assert not a.equals(simulate.simulate_exp1(seed=6, n_users=2_000))


def test_structure_and_consistency():
    df = simulate.simulate_exp2(seed=1, n_users=5_000)
    assert set(df["arm"]) == {"control", "variant"}
    assert set(df["week"]) == {1, 2, 3, 4}
    assert ((df["revenue"] > 0) == (df["converted"] == 1)).all()
    assert abs((df["arm"] == "variant").mean() - 0.5) < 0.03


def test_planted_conversion_lift_is_recovered_within_noise():
    df = simulate.simulate_exp1(seed=11, n_users=200_000)
    rate = df.groupby("arm")["converted"].mean()
    truth = simulate.true_effects()["exp1"]["conversion_overall"]
    assert abs((rate["variant"] - rate["control"]) - truth) < 0.002


def test_planted_order_value_lift_is_recovered_within_noise():
    df = simulate.simulate_exp2(seed=12, n_users=300_000)
    buyers = df[df["converted"] == 1]
    lift = (buyers[buyers.arm == "variant"]["revenue"].mean()
            - buyers[buyers.arm == "control"]["revenue"].mean())
    assert abs(lift - simulate.true_effects()["exp2"]["aov_overall"]) < 0.6
    assert np.isfinite(lift)


def test_true_effects_are_internally_consistent():
    t = simulate.true_effects()
    assert abs(t["exp1"]["conversion_overall"] - (0.65 * 0.009 + 0.35 * 0.001)) < 1e-12
    assert t["exp2"]["rpu_overall"] > 0
