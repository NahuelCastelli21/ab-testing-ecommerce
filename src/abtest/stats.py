"""Statistical building blocks. Each function is small, pure and covered by tests."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

from . import config as C


# ---- design: sample size, power, minimum detectable effect -----------------------------------------
def sample_size_two_proportions(p1: float, mde: float, alpha: float = C.ALPHA,
                                power: float = C.POWER) -> int:
    """Users needed PER ARM to detect an absolute lift `mde` over baseline rate `p1`."""
    p2 = p1 + mde
    pbar = (p1 + p2) / 2
    za, zb = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    n = (za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    return math.ceil(n / mde**2)


def power_two_proportions(p1: float, p2: float, n: int, alpha: float = C.ALPHA) -> float:
    """Probability of detecting the difference p2 - p1 with `n` users per arm."""
    pbar = (p1 + p2) / 2
    za = stats.norm.ppf(1 - alpha / 2)
    se0 = math.sqrt(2 * pbar * (1 - pbar) / n)
    se1 = math.sqrt((p1 * (1 - p1) + p2 * (1 - p2)) / n)
    return float(stats.norm.cdf((abs(p2 - p1) - za * se0) / se1))


def mde_two_proportions(p1: float, n: int, alpha: float = C.ALPHA, power: float = C.POWER) -> float:
    """Smallest absolute lift detectable with `n` users per arm (bisection on the power curve)."""
    lo, hi = 1e-6, 1 - p1 - 1e-6
    for _ in range(60):
        mid = (lo + hi) / 2
        if power_two_proportions(p1, p1 + mid, n, alpha) < power:
            lo = mid
        else:
            hi = mid
    return hi


def sample_size_two_means(sd: float, mde: float, alpha: float = C.ALPHA,
                          power: float = C.POWER) -> int:
    za, zb = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    return math.ceil(2 * ((za + zb) * sd / mde) ** 2)


def mde_two_means(sd: float, n: int, alpha: float = C.ALPHA, power: float = C.POWER) -> float:
    za, zb = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    return (za + zb) * sd * math.sqrt(2 / n)


# ---- validity check ---------------------------------------------------------------------------------
def srm_check(n_control: int, n_variant: int, expected_ratio: float = 0.5) -> dict:
    """Sample Ratio Mismatch: did the traffic split come out as designed? (chi-square)"""
    total = n_control + n_variant
    chi2, p = stats.chisquare(
        [n_control, n_variant], [total * expected_ratio, total * (1 - expected_ratio)]
    )
    return {"chi2": float(chi2), "p_value": float(p), "ok": bool(p >= C.SRM_THRESHOLD)}


# ---- hypothesis tests (every effect is variant minus control) ------------------------------------
def two_proportion_ztest(x_c: int, n_c: int, x_v: int, n_v: int, alpha: float = C.ALPHA) -> dict:
    """Pooled z-test for the p-value, unpooled standard error for the confidence interval."""
    p_c, p_v = x_c / n_c, x_v / n_v
    diff = p_v - p_c
    pooled = (x_c + x_v) / (n_c + n_v)
    se0 = math.sqrt(pooled * (1 - pooled) * (1 / n_c + 1 / n_v))
    z = diff / se0 if se0 > 0 else 0.0
    se = math.sqrt(p_c * (1 - p_c) / n_c + p_v * (1 - p_v) / n_v)
    zc = stats.norm.ppf(1 - alpha / 2)
    return {
        "mean_control": p_c, "mean_variant": p_v, "diff": diff, "se": se,
        "ci_low": diff - zc * se, "ci_high": diff + zc * se,
        "p_value": float(2 * stats.norm.sf(abs(z))), "stat": z,
    }


def welch_ttest(control, variant, alpha: float = C.ALPHA) -> dict:
    """Welch's t-test: difference of means without assuming equal variances."""
    a, b = np.asarray(control, float), np.asarray(variant, float)
    n_c, n_v = len(a), len(b)
    v_c, v_v = a.var(ddof=1) / n_c, b.var(ddof=1) / n_v
    se = math.sqrt(v_c + v_v)
    diff = b.mean() - a.mean()
    df = (v_c + v_v) ** 2 / (v_c**2 / (n_c - 1) + v_v**2 / (n_v - 1))
    t = diff / se if se > 0 else 0.0
    tc = stats.t.ppf(1 - alpha / 2, df)
    return {
        "mean_control": float(a.mean()), "mean_variant": float(b.mean()), "diff": float(diff),
        "se": se, "ci_low": float(diff - tc * se), "ci_high": float(diff + tc * se),
        "p_value": float(2 * stats.t.sf(abs(t), df)), "stat": float(t),
    }


def mann_whitney(control, variant) -> dict:
    """Rank test, robust to skew. Reports P(variant > control) as the effect size."""
    a, b = np.asarray(control, float), np.asarray(variant, float)
    u, p = stats.mannwhitneyu(b, a, alternative="two-sided")
    return {"p_value": float(p), "prob_superiority": float(u / (len(a) * len(b)))}


def bootstrap_diff_means(control, variant, n_boot: int = 2000, alpha: float = C.ALPHA,
                         seed: int = 0) -> tuple[float, float]:
    """Percentile bootstrap interval for the difference of means (no distribution assumed)."""
    rng = np.random.default_rng(seed)
    a, b = np.asarray(control, float), np.asarray(variant, float)
    diffs = np.empty(n_boot)
    for i in range(n_boot):
        diffs[i] = rng.choice(b, len(b)).mean() - rng.choice(a, len(a)).mean()
    lo, hi = np.quantile(diffs, [alpha / 2, 1 - alpha / 2])
    return float(lo), float(hi)


# ---- many comparisons -------------------------------------------------------------------------------
def holm_adjust(p_values) -> list[float]:
    """Holm-Bonferroni adjusted p-values: controls the family-wise error across segments."""
    p = np.asarray(p_values, float)
    m = len(p)
    adjusted = np.empty(m)
    running = 0.0
    for rank, idx in enumerate(np.argsort(p)):
        running = max(running, (m - rank) * p[idx])
        adjusted[idx] = min(1.0, running)
    return adjusted.tolist()


def difference_of_effects(effect_a: dict, effect_b: dict) -> dict:
    """Do two segments have different effects? z-test on the gap between their effects."""
    gap = effect_a["diff"] - effect_b["diff"]
    se = math.sqrt(effect_a["se"] ** 2 + effect_b["se"] ** 2)
    z = gap / se if se > 0 else 0.0
    return {"gap": gap, "z": z, "p_value": float(2 * stats.norm.sf(abs(z)))}
