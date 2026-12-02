"""Simulated user-level data for both experiments, with known planted effects.

One row per user: random assignment (50/50), device, customer type, arrival day, purchase flag
and revenue (zero when the user did not buy). Same seed, same data.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C


def _lognormal_with_mean(rng: np.random.Generator, mean: np.ndarray, sigma: float) -> np.ndarray:
    """Log-normal draws whose expected value is `mean` (order values are right-skewed)."""
    return rng.lognormal(np.log(mean) - sigma**2 / 2, sigma)


def _population(rng: np.random.Generator, n: int) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "user_id": [f"u{i:06d}" for i in range(n)],
            "arm": np.where(rng.random(n) < 0.5, "control", "variant"),
            "device": rng.choice(list(C.DEVICE_MIX), size=n, p=list(C.DEVICE_MIX.values())),
            "customer": rng.choice(list(C.CUSTOMER_MIX), size=n, p=list(C.CUSTOMER_MIX.values())),
            "day": rng.integers(0, C.DAYS, n),
        }
    ).assign(week=lambda d: d["day"] // 7 + 1)


def simulate_exp1(seed: int = C.SEED, n_users: int | None = None) -> pd.DataFrame:
    """Test 1: the badge lifts conversion, mostly on mobile. Order values are not affected."""
    spec = C.EXP1
    rng = np.random.default_rng(seed)
    df = _population(rng, n_users or spec["n_users"])
    base = df["device"].map(spec["base_conv"]).to_numpy()
    lift = df["device"].map(spec["lift_conv"]).to_numpy()
    p = base + np.where(df["arm"] == "variant", lift, 0.0)
    df["converted"] = (rng.random(len(df)) < p).astype(int)
    aov = _lognormal_with_mean(rng, df["customer"].map(C.BASE_AOV).to_numpy(), C.AOV_SIGMA)
    df["revenue"] = np.where(df["converted"] == 1, np.round(aov, 2), 0.0)
    return df


def simulate_exp2(seed: int = C.SEED + 1, n_users: int | None = None) -> pd.DataFrame:
    """Test 2: the progress bar raises the order value, the effect fades over the weeks."""
    spec = C.EXP2
    rng = np.random.default_rng(seed)
    df = _population(rng, n_users or spec["n_users"])
    variant = (df["arm"] == "variant").to_numpy()
    p = spec["base_conv"] + np.where(variant, spec["lift_conv"], 0.0)
    df["converted"] = (rng.random(len(df)) < p).astype(int)
    aov_lift = df["week"].map(spec["aov_lift_by_week"]) * df["customer"].map(spec["aov_lift_mult"])
    mean = df["customer"].map(C.BASE_AOV).to_numpy() + np.where(variant, aov_lift.to_numpy(), 0.0)
    aov = _lognormal_with_mean(rng, mean, C.AOV_SIGMA)
    df["revenue"] = np.where(df["converted"] == 1, np.round(aov, 2), 0.0)
    return df


def true_effects() -> dict:
    """Planted effects, computed analytically. Only possible because the data is simulated."""
    e1, e2 = C.EXP1, C.EXP2
    conv_overall = sum(C.DEVICE_MIX[d] * e1["lift_conv"][d] for d in C.DEVICE_MIX)

    weeks = e2["aov_lift_by_week"]
    mean_week_lift = sum(weeks.values()) / len(weeks)
    mult = sum(C.CUSTOMER_MIX[c] * e2["aov_lift_mult"][c] for c in C.CUSTOMER_MIX)
    aov_control = sum(C.CUSTOMER_MIX[c] * C.BASE_AOV[c] for c in C.CUSTOMER_MIX)
    aov_lift = mean_week_lift * mult
    rpu_control = e2["base_conv"] * aov_control
    rpu_variant = (e2["base_conv"] + e2["lift_conv"]) * (aov_control + aov_lift)
    return {
        "exp1": {
            "conversion_overall": conv_overall,
            "conversion_mobile": e1["lift_conv"]["mobile"],
            "conversion_desktop": e1["lift_conv"]["desktop"],
        },
        "exp2": {
            "aov_overall": aov_lift,
            "rpu_overall": rpu_variant - rpu_control,
            "conversion_overall": e2["lift_conv"],
        },
    }
