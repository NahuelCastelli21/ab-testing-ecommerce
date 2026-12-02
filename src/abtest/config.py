"""Scenario, experiment definitions and the pre-registered decision rules.

Everything that defines the business case lives here, so the case can be changed in one place.
The effects below are PLANTED in the simulated data ("known truth"): that is what lets the report
check whether the analysis recovers them.
"""

from __future__ import annotations

SEED = 2026
ALPHA = 0.05  # two-sided
POWER = 0.80
DAYS = 28  # both tests ran for four full weeks

# ---- shared population of the (fictional) store ------------------------------------------------
DEVICE_MIX = {"mobile": 0.65, "desktop": 0.35}
CUSTOMER_MIX = {"nuevo": 0.60, "recurrente": 0.40}
BASE_AOV = {"nuevo": 48.0, "recurrente": 58.0}  # average order value, USD
AOV_SIGMA = 0.55  # log-normal spread: order values are right-skewed

# ---- Test 1: trust badge on the product page -> conversion ---------------------------------------
EXP1 = {
    "key": "exp1",
    "short": "Test 1",
    "name": "Sello de envío gratis y garantía en la ficha de producto",
    "hypothesis": (
        "Si mostramos el envío gratis y la garantía en la ficha de producto, baja la "
        "desconfianza del visitante y sube la tasa de conversión."
    ),
    "n_users": 48_000,
    "base_conv": {"mobile": 0.028, "desktop": 0.039},
    "lift_conv": {"mobile": 0.009, "desktop": 0.001},  # absolute points, the planted effect
    "planned_mde": 0.005,  # smallest lift worth detecting: +0.5 points of conversion
    "aov_guardrail_margin": 2.0,  # the average order may not drop by more than USD 2
}

# ---- Test 2: free-shipping progress bar in the cart -> revenue per cart user ---------------------
EXP2 = {
    "key": "exp2",
    "short": "Test 2",
    "name": "Barra de progreso hacia el envío gratis en el carrito",
    "hypothesis": (
        "Si el carrito muestra cuánto falta para el envío gratis, el cliente agrega productos "
        "para llegar y sube el ticket promedio, sin que caiga la tasa de compra."
    ),
    # Sized for the MDE below: baseline revenue per cart user has sd ~ USD 31.7, which needs
    # ~15,800 users per arm (see stats.sample_size_two_means), so 16,000 per arm are planned.
    "n_users": 32_000,
    "base_conv": 0.38,
    "lift_conv": -0.002,  # practically no change in purchase rate
    "aov_lift_by_week": {1: 5.0, 2: 3.6, 3: 2.4, 4: 1.8},  # novelty effect: the lift fades
    "aov_lift_mult": {"nuevo": 0.5, "recurrente": 1.7},  # returning customers react more
    "planned_mde_rpu": 1.0,  # smallest lift worth detecting: USD 1.00 per cart user
    "conv_guardrail_margin": 0.01,  # purchase rate may not drop by more than 1 point
}

# ---- business translation (assumptions, not measurements) -----------------------------------------
MONTHLY_VISITORS = 400_000  # all store visitors per month (Test 1 scope)
MONTHLY_CART_USERS = 90_000  # visitors that reach the cart per month (Test 2 scope)

# ---- pre-registered decision rule (written BEFORE looking at results) -----------------------------
# Ship  : no SRM, primary metric significant with the whole CI above zero, guardrail not violated.
# Don't : primary metric significantly negative, or guardrail violated.
# Iterate: anything else (no evidence either way): extend or redesign the test.
SRM_THRESHOLD = 0.001
