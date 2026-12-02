"""Analysis of one experiment: design, validity check, primary test, guardrail, segments,
weekly stability, robustness, business impact and a pre-registered decision."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import config as C
from . import fmt, stats

DEVICES = ("mobile", "desktop")
CUSTOMERS = ("nuevo", "recurrente")
DIMENSIONS = {"device": DEVICES, "customer": CUSTOMERS}
DIM_LABELS = {"mobile": "Mobile", "desktop": "Desktop", "nuevo": "Clientes nuevos",
              "recurrente": "Clientes recurrentes"}


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    column: str
    kind: str  # "binary" (rate) or "mean" (average)
    unit: str  # "pp" or "usd": how to show a difference
    only_buyers: bool = False


# ---- one effect (variant minus control) ---------------------------------------------------------------
def effect(df: pd.DataFrame, metric: Metric) -> dict:
    d = df[df["converted"] == 1] if metric.only_buyers else df
    a = d.loc[d["arm"] == "control", metric.column].to_numpy()
    b = d.loc[d["arm"] == "variant", metric.column].to_numpy()
    if metric.kind == "binary":
        res = stats.two_proportion_ztest(int(a.sum()), len(a), int(b.sum()), len(b))
    else:
        res = stats.welch_ttest(a, b)
    base = res["mean_control"]
    res.update(
        n_control=len(a), n_variant=len(b),
        rel_lift=res["diff"] / base if base else None,
        rel_low=res["ci_low"] / base if base else None,
        rel_high=res["ci_high"] / base if base else None,
    )
    return res


def _fmt_diff(e: dict, unit: str) -> str:
    return fmt.pp(e["diff"]) if unit == "pp" else fmt.usd(e["diff"], sign=True)


def _fmt_ci(e: dict, unit: str) -> str:
    if unit == "pp":
        return f"{fmt.num(e['ci_low'] * 100, 2)} a {fmt.num(e['ci_high'] * 100, 2)} pp"
    return f"{fmt.usd(e['ci_low'])} a {fmt.usd(e['ci_high'])}"


# ---- decision ---------------------------------------------------------------------------------------
def decide(primary: dict, guardrail_ok: bool, srm_ok: bool) -> dict:
    """The rule is fixed in config.py before looking at any result."""
    if not srm_ok:
        return {"verdict": "invalid", "label": "No decidir",
                "reason": "La asignación de tráfico no salió como se diseñó (SRM): hay que revisar el experimento."}
    significant = primary["p_value"] < C.ALPHA
    if significant and primary["ci_low"] > 0 and guardrail_ok:
        return {"verdict": "ship", "label": "Lanzar",
                "reason": "La métrica principal mejora con significancia y no se viola el guardrail."}
    if (significant and primary["ci_high"] < 0) or not guardrail_ok:
        return {"verdict": "stop", "label": "No lanzar",
                "reason": "La métrica principal empeora o se viola el guardrail."}
    return {"verdict": "iterate", "label": "Iterar",
            "reason": "No hay evidencia suficiente en ningún sentido: extender o rediseñar el test."}


# ---- generic analysis -------------------------------------------------------------------------------
def _segments(df: pd.DataFrame, primary: Metric) -> tuple[list[dict], dict]:
    rows = []
    for dim, levels in DIMENSIONS.items():
        for level in levels:
            e = effect(df[df[dim] == level], primary)
            rows.append({"dim": dim, "level": level, "label": DIM_LABELS[level], **e})
    adjusted = stats.holm_adjust([r["p_value"] for r in rows])
    for r, p_adj in zip(rows, adjusted, strict=True):
        r["p_holm"] = p_adj
        r["significant"] = p_adj < C.ALPHA
    heterogeneity = {}
    for dim, (first, second) in DIMENSIONS.items():
        a = next(r for r in rows if r["dim"] == dim and r["level"] == first)
        b = next(r for r in rows if r["dim"] == dim and r["level"] == second)
        heterogeneity[dim] = {"levels": [first, second],
                              **stats.difference_of_effects(a, b)}
    return rows, heterogeneity


def _weekly(df: pd.DataFrame, metric: Metric) -> tuple[list[dict], dict]:
    rows = []
    for week in sorted(df["week"].unique()):
        rows.append({"week": int(week), **effect(df[df["week"] == week], metric)})
    early = effect(df[df["week"] <= 2], metric)
    late = effect(df[df["week"] >= 3], metric)
    return rows, {"early": early, "late": late, **stats.difference_of_effects(early, late)}


def _analyze(df: pd.DataFrame, cfg: dict, primary: Metric, guardrail: Metric, margin: float,
             secondary: list[Metric], weekly_metric: Metric) -> dict:
    n_c, n_v = int((df["arm"] == "control").sum()), int((df["arm"] == "variant").sum())
    srm = stats.srm_check(n_c, n_v)

    primary_effect = effect(df, primary)
    guardrail_effect = effect(df, guardrail)
    # Violated only if the metric is significantly WORSE. Whether the CI also rules out a drop
    # bigger than the accepted margin ("conclusive") depends on sample size and is reported apart.
    guardrail_ok = not guardrail_effect["ci_high"] < 0
    guardrail_conclusive = guardrail_effect["ci_low"] > -margin
    segments, heterogeneity = _segments(df, primary)
    weekly, novelty = _weekly(df, weekly_metric)

    return {
        "key": cfg["key"], "short": cfg["short"], "name": cfg["name"],
        "hypothesis": cfg["hypothesis"],
        "n": {"control": n_c, "variant": n_v},
        "srm": srm,
        "primary": {"metric": primary.__dict__, **primary_effect},
        "guardrail": {"metric": guardrail.__dict__, "margin": margin, "ok": bool(guardrail_ok),
                      "conclusive": bool(guardrail_conclusive), **guardrail_effect},
        "secondary": [{"metric": m.__dict__, **effect(df, m)} for m in secondary],
        "segments": segments,
        "heterogeneity": heterogeneity,
        "weekly": {"metric": weekly_metric.__dict__, "rows": weekly, "novelty": novelty},
        "decision": decide(primary_effect, guardrail_ok, srm["ok"]),
    }


def analyze_exp1(df: pd.DataFrame) -> dict:
    cfg = C.EXP1
    primary = Metric("conversion", "Tasa de conversión", "converted", "binary", "pp")
    guardrail = Metric("aov", "Ticket promedio (compradores)", "revenue", "mean", "usd", True)
    rpu = Metric("rpu", "Ingreso por visitante", "revenue", "mean", "usd")
    res = _analyze(df, cfg, primary, guardrail, cfg["aov_guardrail_margin"], [rpu], primary)

    n_arm = min(res["n"].values())
    p1 = res["primary"]["mean_control"]
    res["design"] = {
        "baseline": p1, "planned_mde": cfg["planned_mde"], "unit": "pp",
        "n_required": stats.sample_size_two_proportions(p1, cfg["planned_mde"]),
        "n_actual": n_arm,
        "power_at_mde": stats.power_two_proportions(p1, p1 + cfg["planned_mde"], n_arm),
        "achieved_mde": stats.mde_two_proportions(p1, n_arm),
    }
    aov = res["guardrail"]["mean_control"]
    diff = res["primary"]
    res["impact"] = {
        "scope": C.MONTHLY_VISITORS, "scope_label": "visitantes por mes",
        "orders": [diff[k] * C.MONTHLY_VISITORS for k in ("ci_low", "diff", "ci_high")],
        "revenue": [diff[k] * C.MONTHLY_VISITORS * aov for k in ("ci_low", "diff", "ci_high")],
    }
    return res


def analyze_exp2(df: pd.DataFrame) -> dict:
    cfg = C.EXP2
    primary = Metric("rpu", "Ingreso por usuario en el carrito", "revenue", "mean", "usd")
    guardrail = Metric("conversion", "Tasa de compra", "converted", "binary", "pp")
    aov = Metric("aov", "Ticket promedio (compradores)", "revenue", "mean", "usd", True)
    res = _analyze(df, cfg, primary, guardrail, cfg["conv_guardrail_margin"], [aov], aov)

    control = df.loc[df["arm"] == "control", "revenue"].to_numpy()
    variant = df.loc[df["arm"] == "variant", "revenue"].to_numpy()
    n_arm = min(res["n"].values())
    sd = float(control.std(ddof=1))
    res["design"] = {
        "baseline": res["primary"]["mean_control"], "baseline_sd": sd,
        "planned_mde": cfg["planned_mde_rpu"], "unit": "usd",
        "n_required": stats.sample_size_two_means(sd, cfg["planned_mde_rpu"]),
        "n_actual": n_arm,
        "achieved_mde": float(stats.mde_two_means(sd, n_arm)),
    }
    boot_low, boot_high = stats.bootstrap_diff_means(control, variant, seed=C.SEED)
    res["robustness"] = {
        "bootstrap_ci": [boot_low, boot_high],
        "mann_whitney": stats.mann_whitney(control, variant),
        "zero_share": float((control == 0).mean()),
    }
    d = res["primary"]
    res["impact"] = {
        "scope": C.MONTHLY_CART_USERS, "scope_label": "usuarios que llegan al carrito por mes",
        "orders": None,
        "revenue": [d[k] * C.MONTHLY_CART_USERS for k in ("ci_low", "diff", "ci_high")],
    }
    return res


# ---- check against the planted truth ----------------------------------------------------------------
def validate_against_truth(exp1: dict, exp2: dict, truth: dict) -> list[dict]:
    seg1 = {r["level"]: r for r in exp1["segments"]}
    aov2 = exp2["secondary"][0]
    rows = [
        ("Test 1 · conversión total", truth["exp1"]["conversion_overall"], exp1["primary"], "pp"),
        ("Test 1 · conversión en mobile", truth["exp1"]["conversion_mobile"], seg1["mobile"], "pp"),
        ("Test 1 · conversión en desktop", truth["exp1"]["conversion_desktop"], seg1["desktop"], "pp"),
        ("Test 2 · ingreso por usuario", truth["exp2"]["rpu_overall"], exp2["primary"], "usd"),
        ("Test 2 · ticket promedio", truth["exp2"]["aov_overall"], aov2, "usd"),
        ("Test 2 · tasa de compra", truth["exp2"]["conversion_overall"], exp2["guardrail"], "pp"),
    ]
    return [
        {"label": label, "truth": t, "estimate": e["diff"], "ci_low": e["ci_low"],
         "ci_high": e["ci_high"], "covered": bool(e["ci_low"] <= t <= e["ci_high"]), "unit": unit}
        for label, t, e, unit in rows
    ]


# ---- insights, written from the numbers -----------------------------------------------------------
def _verb(x: float, up: str, down: str) -> str:
    return up if x >= 0 else down


def insights_exp1(r: dict) -> list[str]:
    p, g = r["primary"], r["guardrail"]
    seg = {s["level"]: s for s in r["segments"]}
    het = r["heterogeneity"]["device"]
    out = [
        f"La conversión pasa de {fmt.pct(p['mean_control'], 2)} a {fmt.pct(p['mean_variant'], 2)}: "
        f"{fmt.pp(p['diff'])} (IC 95%: {_fmt_ci(p, 'pp')}; p {fmt.pval(p['p_value'])}), "
        f"un {fmt.num(p['rel_lift'] * 100, 0)}% relativo."
    ]
    m, d = seg["mobile"], seg["desktop"]
    if het["p_value"] < C.ALPHA:
        out.append(
            f"El efecto no es parejo: en mobile es {fmt.pp(m['diff'])} y en desktop {fmt.pp(d['diff'])}; "
            f"la diferencia entre dispositivos es significativa (p {fmt.pval(het['p_value'])})."
        )
    elif m["significant"] != d["significant"]:
        win, lose = (m, d) if m["significant"] else (d, m)
        out.append(
            f"En {win['label'].lower()} el efecto es significativo ({fmt.pp(win['diff'])}, IC {_fmt_ci(win, 'pp')}) "
            f"y en {lose['label'].lower()} no ({fmt.pp(lose['diff'])}, IC {_fmt_ci(lose, 'pp')}). Ojo: eso no prueba "
            f"que los dispositivos respondan distinto, porque la prueba de diferencia da "
            f"p {fmt.pval(het['p_value'])}. Para afirmarlo haría falta un test pensado para ese segmento."
        )
    else:
        out.append(
            f"Mobile ({fmt.pp(m['diff'])}) y desktop ({fmt.pp(d['diff'])}) responden de forma parecida "
            f"(diferencia con p {fmt.pval(het['p_value'])})."
        )
    if not g["ok"]:
        out.append(f"Alerta: el ticket promedio empeora de forma significativa ({_fmt_diff(g, 'usd')}, "
                   f"IC {_fmt_ci(g, 'usd')}).")
    elif g["conclusive"]:
        out.append(f"El ticket promedio no se resiente: {_fmt_diff(g, 'usd')} (IC {_fmt_ci(g, 'usd')}), "
                   f"dentro del margen aceptado de {fmt.usd(g['margin'])}.")
    else:
        out.append(
            f"No se detecta daño en el ticket promedio ({_fmt_diff(g, 'usd')}), pero con pocos compradores "
            f"el IC ({_fmt_ci(g, 'usd')}) no descarta una caída mayor al margen de {fmt.usd(g['margin'])}. "
            "Conviene monitorear el ticket después del lanzamiento."
        )
    imp = r["impact"]
    out.append(
        f"Con {fmt.num(imp['scope'], 0)} {imp['scope_label']} (supuesto), serían unos "
        f"{fmt.num(imp['orders'][1], 0)} pedidos más por mes y {fmt.usd(imp['revenue'][1], 0)} de "
        f"ingresos (IC {fmt.usd(imp['revenue'][0], 0)} a {fmt.usd(imp['revenue'][2], 0)})."
    )
    return out


def insights_exp2(r: dict) -> list[str]:
    p, g = r["primary"], r["guardrail"]
    aov = r["secondary"][0]
    seg = {s["level"]: s for s in r["segments"]}
    nov = r["weekly"]["novelty"]
    rob = r["robustness"]
    out = [
        f"Cada usuario que llega al carrito deja {fmt.usd(abs(p['diff']))} "
        f"{_verb(p['diff'], 'más', 'menos')}: de {fmt.usd(p['mean_control'])} a "
        f"{fmt.usd(p['mean_variant'])} (IC 95%: {_fmt_ci(p, 'usd')}; p {fmt.pval(p['p_value'])})."
    ]
    conv_flat = g["ci_low"] <= 0 <= g["ci_high"]
    out.append(
        f"La mejora viene del ticket, no de más compras: el ticket promedio "
        f"{_verb(aov['diff'], 'sube', 'baja')} {fmt.usd(abs(aov['diff']))} (IC {_fmt_ci(aov, 'usd')}) y la tasa "
        f"de compra {'no cambia de forma detectable' if conv_flat else 'cambia'} "
        f"({fmt.pp(g['diff'])}, IC {_fmt_ci(g, 'pp')})."
    )
    early, late = nov["early"], nov["late"]
    trend = (f"El efecto sobre el ticket fue {fmt.usd(early['diff'], sign=True)} en las semanas 1-2 y "
             f"{fmt.usd(late['diff'], sign=True)} en las semanas 3-4")
    if nov["p_value"] < C.ALPHA and late["diff"] < early["diff"]:
        out.append(f"{trend}: decae de forma significativa (p {fmt.pval(nov['p_value'])}). Parte de la "
                   "mejora es efecto novedad, así que el impacto de largo plazo será menor al promedio del test.")
    elif late["diff"] < early["diff"]:
        out.append(f"{trend}. Hay una tendencia a decaer, pero no es concluyente "
                   f"(p {fmt.pval(nov['p_value'])}): conviene seguir midiendo antes de proyectar.")
    else:
        out.append(f"{trend}: no se ve señal de que el efecto se apague.")
    n, rc = seg["nuevo"], seg["recurrente"]
    het = r["heterogeneity"]["customer"]
    if het["p_value"] < C.ALPHA:
        out.append(f"Los clientes recurrentes responden más: {fmt.usd(rc['diff'], sign=True)} por usuario "
                   f"contra {fmt.usd(n['diff'], sign=True)} en nuevos (la diferencia es significativa, "
                   f"p {fmt.pval(het['p_value'])}). Es una pista para segmentar, no una conclusión cerrada: "
                   "se miraron cuatro segmentos.")
    else:
        out.append(f"Recurrentes ({fmt.usd(rc['diff'], sign=True)}) y nuevos ({fmt.usd(n['diff'], sign=True)}) "
                   f"se mueven en la misma dirección; no se puede afirmar que difieran (p {fmt.pval(het['p_value'])}).")
    boot_ok = rob["bootstrap_ci"][0] > 0
    mw_ok = rob["mann_whitney"]["p_value"] < C.ALPHA
    zeros = fmt.num(rob["zero_share"] * 100, 0)
    boot = f"bootstrap (IC {fmt.usd(rob['bootstrap_ci'][0])} a {fmt.usd(rob['bootstrap_ci'][1])})"
    if boot_ok and mw_ok:
        out.append(f"El resultado es robusto: {boot} y Mann-Whitney (p {fmt.pval(rob['mann_whitney']['p_value'])}) "
                   f"coinciden, aunque {zeros}% de los usuarios no compra.")
    elif boot_ok:
        out.append(
            f"Chequeo de robustez: el {boot} confirma el resultado sin asumir normalidad. Mann-Whitney no "
            f"alcanza significancia (p {fmt.pval(rob['mann_whitney']['p_value'])}), algo esperable: compara "
            f"rangos, no promedios, y con {zeros}% de ceros suele ser poco sensible a un cambio de ticket."
        )
    else:
        out.append(f"Atención: el {boot} no confirma el resultado de Welch; hay que tomarlo con cautela.")
    imp = r["impact"]
    out.append(
        f"Con {fmt.num(imp['scope'], 0)} {imp['scope_label']} (supuesto), serían unos "
        f"{fmt.usd(imp['revenue'][1], 0)} más por mes (IC {fmt.usd(imp['revenue'][0], 0)} a "
        f"{fmt.usd(imp['revenue'][2], 0)}), antes de descontar el posible decaimiento."
    )
    return out
