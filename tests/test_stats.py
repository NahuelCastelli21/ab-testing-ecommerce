import numpy as np
from scipy import stats as sps

from abtest import stats


def test_ztest_matches_chi_square_without_correction():
    r = stats.two_proportion_ztest(320, 10_000, 380, 10_000)
    chi2 = sps.chi2_contingency([[320, 9_680], [380, 9_620]], correction=False)
    assert abs(r["p_value"] - chi2.pvalue) < 1e-9
    assert abs(r["diff"] - 0.006) < 1e-12
    assert r["ci_low"] < r["diff"] < r["ci_high"]


def test_welch_matches_scipy():
    rng = np.random.default_rng(1)
    a, b = rng.normal(10, 3, 400), rng.normal(10.8, 5, 500)
    r = stats.welch_ttest(a, b)
    ref = sps.ttest_ind(b, a, equal_var=False)
    assert abs(r["p_value"] - ref.pvalue) < 1e-9
    assert abs(r["stat"] - ref.statistic) < 1e-9
    assert r["ci_low"] < r["diff"] < r["ci_high"]


def test_holm_known_example():
    adjusted = stats.holm_adjust([0.01, 0.04, 0.03, 0.005])
    assert np.allclose(adjusted, [0.03, 0.06, 0.06, 0.02])
    raw = [0.01, 0.04, 0.03, 0.005]
    assert all(a >= p for a, p in zip(adjusted, raw, strict=True))
    assert max(stats.holm_adjust([0.9, 0.8])) <= 1.0


def test_sample_size_and_power_agree():
    n = stats.sample_size_two_proportions(0.032, 0.005)
    assert stats.power_two_proportions(0.032, 0.037, n) >= 0.80
    assert stats.power_two_proportions(0.032, 0.037, int(n * 0.9)) < 0.80


def test_mde_is_the_inverse_of_power():
    mde = stats.mde_two_proportions(0.05, 20_000)
    assert abs(stats.power_two_proportions(0.05, 0.05 + mde, 20_000) - 0.80) < 1e-3


def test_means_sample_size_and_mde_agree():
    n = stats.sample_size_two_means(30.0, 1.0)
    assert abs(stats.mde_two_means(30.0, n) - 1.0) < 0.01


def test_srm_detects_a_broken_split():
    assert stats.srm_check(5_000, 5_020)["ok"]
    broken = stats.srm_check(5_000, 5_700)
    assert not broken["ok"] and broken["p_value"] < 0.001


def test_bootstrap_is_reproducible_and_covers_the_difference():
    rng = np.random.default_rng(3)
    a, b = rng.normal(5, 2, 800), rng.normal(5.5, 2, 800)
    first = stats.bootstrap_diff_means(a, b, n_boot=500, seed=7)
    assert first == stats.bootstrap_diff_means(a, b, n_boot=500, seed=7)
    assert first[0] < b.mean() - a.mean() < first[1]


def test_mann_whitney_probability_of_superiority():
    r = stats.mann_whitney([1, 2, 3, 4], [5, 6, 7, 8])
    assert r["prob_superiority"] == 1.0 and r["p_value"] < 0.05


def test_difference_of_effects():
    same = {"diff": 0.01, "se": 0.002}
    assert stats.difference_of_effects(same, same)["p_value"] == 1.0
    far = stats.difference_of_effects({"diff": 0.02, "se": 0.002}, {"diff": 0.0, "se": 0.002})
    assert far["p_value"] < 0.001
