"""Executive report: one self-contained HTML file (no CDN, no JavaScript) with inline SVG charts."""

from __future__ import annotations

import html
import math
from datetime import datetime, timezone

from . import config as C
from . import fmt

BLUE, GRAY, INK, SOFT, GRID = "#257de0", "#6b6b6b", "#191919", "#666666", "#e3e3e3"
VERDICT = {  # (text colour, tint): colour never says it alone, the label always comes with it
    "ship": ("#1E7A36", "#E3F4E8"), "iterate": ("#8A5F00", "#FBEFC7"),
    "stop": ("#B42626", "#FBE3E3"), "invalid": ("#B42626", "#FBE3E3"),
}

CSS = """
:root{--ink:#191919;--soft:#666;--line:#e3e3e3;--card:#fff;--page:#f7f7f5;--blue:#257de0}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1040px;margin:0 auto;padding:40px 28px 56px}
h1{font-size:32px;line-height:1.15;margin:0 0 6px;letter-spacing:-.01em}
h2{font-size:22px;margin:44px 0 6px;letter-spacing:-.01em}
h3{font-size:16px;margin:24px 0 8px}
p{margin:0 0 10px}.sub{color:var(--soft);font-size:15px}.small{font-size:13px;color:var(--soft)}
.tag{display:inline-block;border:1px solid var(--line);background:#fff;border-radius:999px;padding:2px 12px;font-size:13px;color:var(--soft);margin-bottom:12px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 22px}
.pill{display:inline-block;font-weight:650;font-size:14px;padding:3px 14px;border-radius:999px}
.big{font-size:44px;line-height:1.05;font-weight:650;letter-spacing:-.02em;margin:10px 0 2px}
.kicker{font-size:13px;font-weight:600;letter-spacing:.06em;color:var(--soft);text-transform:uppercase}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{padding:7px 10px;border-bottom:1px solid var(--line);text-align:right;font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left}td:not(:first-child){white-space:nowrap}th{color:var(--soft);font-weight:500;font-size:13px}
ul{margin:6px 0 0;padding-left:20px}li{margin:0 0 7px}
svg{max-width:100%;height:auto;display:block}svg text{font-family:inherit}
.row{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:12px 0 4px}
.kpi .v{font-size:26px;font-weight:650}
.ok{color:#1E7A36;font-weight:600}.warn{color:#8A5F00;font-weight:600}
@media (max-width:760px){.grid2,.row{grid-template-columns:1fr}.big{font-size:36px}}
@media print{body{background:#fff}.wrap{padding:0}.card{break-inside:avoid}}
"""


def esc(x) -> str:
    return html.escape(str(x))


# ---- SVG helpers --------------------------------------------------------------------------------
def _nice_ticks(lo: float, hi: float, target: int = 5) -> list[float]:
    span = hi - lo
    raw = span / target
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    first, last = math.floor(lo / step + 1e-9), math.ceil(hi / step - 1e-9)
    return [round(i * step, 10) for i in range(first, last + 1)]  # always covers [lo, hi]


def _scale(unit: str) -> float:
    return 100.0 if unit == "pp" else 1.0


def _show(v: float, unit: str, d: int | None = None) -> str:
    if unit == "pp":
        return fmt.num(v * 100, 2 if d is None else d)
    return fmt.num(v, 2 if d is None else d)


def forest_svg(rows: list[dict], unit: str, axis_title: str) -> str:
    """Effect with its 95% CI per segment. Filled dot = significant, hollow dot = not."""
    k = _scale(unit)
    lo = min(min(r["ci_low"] for r in rows) * k, 0)
    hi = max(max(r["ci_high"] for r in rows) * k, 0)
    pad = (hi - lo) * 0.08
    ticks = _nice_ticks(lo - pad, hi + pad)
    lo, hi = ticks[0], ticks[-1]
    W, left, right, top, rh = 900, 200, 250, 12, 46
    plot = W - left - right
    H = top + rh * len(rows) + 52
    X = lambda v: left + (v - lo) / (hi - lo) * plot  # noqa: E731
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(axis_title)} por segmento, con intervalo de confianza del 95%">']
    for t in ticks:
        zero = abs(t) < 1e-9
        out.append(f'<line x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{top}" y2="{top + rh * len(rows)}" '
                   f'stroke="{INK if zero else GRID}" stroke-width="{1.5 if zero else 1}"/>')
        out.append(f'<text x="{X(t):.1f}" y="{top + rh * len(rows) + 20}" text-anchor="middle" '
                   f'font-size="12" fill="{SOFT}">{fmt.num(t, 1 if abs(t) < 10 and t != int(t) else 0)}</text>')
    out.append(f'<text x="{left + plot / 2:.1f}" y="{H - 8}" text-anchor="middle" font-size="12.5" fill="{SOFT}">{esc(axis_title)}</text>')
    for i, r in enumerate(rows):
        y = top + rh * i + rh / 2
        sig = r["significant"]
        out.append(f'<text x="{left - 14}" y="{y + 5:.1f}" text-anchor="end" font-size="14" '
                   f'font-weight="{650 if r.get("total") else 400}" fill="{INK}">{esc(r["label"])}</text>')
        out.append(f'<line x1="{X(r["ci_low"] * k):.1f}" x2="{X(r["ci_high"] * k):.1f}" y1="{y:.1f}" y2="{y:.1f}" '
                   f'stroke="{BLUE if sig else GRAY}" stroke-width="2.5" stroke-linecap="round"/>')
        out.append(f'<circle cx="{X(r["diff"] * k):.1f}" cy="{y:.1f}" r="6.5" fill="{BLUE if sig else "#fff"}" '
                   f'stroke="{BLUE if sig else GRAY}" stroke-width="2.5"/>')
        est = fmt.signed(r["diff"] * k, 2) + (" pp" if unit == "pp" else "")
        tail = "significativo" if sig else "no significativo"
        out.append(f'<text x="{left + plot + 18}" y="{y - 2:.1f}" font-size="13.5" font-weight="600" fill="{INK}">{est}</text>')
        out.append(f'<text x="{left + plot + 18}" y="{y + 14:.1f}" font-size="12" fill="{SOFT}">'
                   f'[{fmt.num(r["ci_low"] * k, 2)}; {fmt.num(r["ci_high"] * k, 2)}] · {tail}</text>')
    out.append("</svg>")
    return "".join(out)


def weekly_svg(rows: list[dict], unit: str, axis_title: str) -> str:
    """Weekly effect with CI: is the lift stable or fading?"""
    k = _scale(unit)
    lo = min(min(r["ci_low"] for r in rows) * k, 0)
    hi = max(max(r["ci_high"] for r in rows) * k, 0)
    pad = (hi - lo) * 0.1
    ticks = _nice_ticks(lo - pad, hi + pad, 4)
    lo, hi = ticks[0], ticks[-1]
    W, H, left, right, top, bottom = 900, 280, 70, 30, 24, 48
    px, py = W - left - right, H - top - bottom
    X = lambda i: left + (i + 0.5) / len(rows) * px  # noqa: E731
    Y = lambda v: top + (1 - (v - lo) / (hi - lo)) * py  # noqa: E731
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(axis_title)} por semana, con intervalo de confianza del 95%">']
    for t in ticks:
        zero = abs(t) < 1e-9
        out.append(f'<line x1="{left}" x2="{W - right}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{INK if zero else GRID}" '
                   f'stroke-width="{1.5 if zero else 1}"/>')
        out.append(f'<text x="{left - 10}" y="{Y(t) + 4:.1f}" text-anchor="end" font-size="12" fill="{SOFT}">{fmt.num(t, 1 if t != int(t) else 0)}</text>')
    pts = " ".join(f"{X(i):.1f},{Y(r['diff'] * k):.1f}" for i, r in enumerate(rows))
    out.append(f'<polyline points="{pts}" fill="none" stroke="{BLUE}" stroke-width="2.5" stroke-linejoin="round"/>')
    for i, r in enumerate(rows):
        out.append(f'<line x1="{X(i):.1f}" x2="{X(i):.1f}" y1="{Y(r["ci_low"] * k):.1f}" y2="{Y(r["ci_high"] * k):.1f}" '
                   f'stroke="{BLUE}" stroke-width="2" opacity=".45"/>')
        out.append(f'<circle cx="{X(i):.1f}" cy="{Y(r["diff"] * k):.1f}" r="5.5" fill="{BLUE}" stroke="#fff" stroke-width="2"/>')
        out.append(f'<text x="{X(i):.1f}" y="{Y(r["ci_high"] * k) - 8:.1f}" text-anchor="middle" font-size="13" font-weight="600" '
                   f'fill="{INK}">{fmt.signed(r["diff"] * k, 2)}</text>')
        out.append(f'<text x="{X(i):.1f}" y="{H - 22}" text-anchor="middle" font-size="13" fill="{SOFT}">Semana {r["week"]}</text>')
    out.append(f'<text x="{left + px / 2:.1f}" y="{H - 4}" text-anchor="middle" font-size="12.5" fill="{SOFT}">{esc(axis_title)} (línea vertical = IC 95%)</text>')
    out.append("</svg>")
    return "".join(out)


# ---- HTML pieces ----------------------------------------------------------------------------------
def _val(metric: dict, x: float, d: int = 2) -> str:
    return fmt.pct(x, d) if metric["kind"] == "binary" else fmt.usd(x)


def _diff(metric: dict, e: dict) -> str:
    return fmt.pp(e["diff"]) if metric["unit"] == "pp" else fmt.usd(e["diff"], sign=True)


def _ci(metric: dict, e: dict) -> str:
    if metric["unit"] == "pp":
        return f"[{fmt.num(e['ci_low'] * 100, 2)}; {fmt.num(e['ci_high'] * 100, 2)}] pp"
    return f"[{fmt.usd(e['ci_low'])}; {fmt.usd(e['ci_high'])}]"


def _metric_row(role: str, e: dict) -> str:
    m = e["metric"]
    return (f"<tr><td>{esc(m['label'])} <span class='small'>({role})</span></td>"
            f"<td>{_val(m, e['mean_control'])}</td><td>{_val(m, e['mean_variant'])}</td>"
            f"<td><b>{_diff(m, e)}</b></td><td>{_ci(m, e)}</td><td>{fmt.pval(e['p_value'])}</td></tr>")


def _verdict_card(r: dict) -> str:
    d, p = r["decision"], r["primary"]
    colour, tint = VERDICT[d["verdict"]]
    m = p["metric"]
    big = fmt.pp(p["diff"]) if m["unit"] == "pp" else fmt.usd(p["diff"], sign=True)
    imp = r["impact"]["revenue"]
    return (
        f'<div class="card"><div class="kicker">{esc(r["short"])}</div>'
        f"<h3 style='margin:4px 0 10px'>{esc(r['name'])}</h3>"
        f'<span class="pill" style="color:{colour};background:{tint}">Decisión: {esc(d["label"])}</span>'
        f'<div class="big">{big}</div><div class="small">{esc(m["label"])} · IC 95% {_ci(m, p)}</div>'
        f"<p style='margin-top:12px'>{esc(d['reason'])}</p>"
        f"<p class='small'>Impacto mensual estimado (supuesto de tráfico): <b>{fmt.usd(imp[1], 0)}</b> "
        f"(IC {fmt.usd(imp[0], 0)} a {fmt.usd(imp[2], 0)}).</p></div>"
    )


def _design_table(r: dict) -> str:
    d = r["design"]
    if d["unit"] == "pp":
        rows = [
            ("Tasa base (control)", fmt.pct(d["baseline"], 2)),
            ("Efecto mínimo que valía la pena detectar", fmt.pp(d["planned_mde"])),
            ("Usuarios necesarios por grupo (α 5%, potencia 80%)", fmt.num(d["n_required"], 0)),
            ("Usuarios reales por grupo (el menor)", fmt.num(d["n_actual"], 0)),
            ("Efecto mínimo detectable con esa muestra", fmt.pp(d["achieved_mde"])),
        ]
    else:
        rows = [
            ("Ingreso base por usuario (control)", fmt.usd(d["baseline"])),
            ("Desvío estándar", fmt.usd(d["baseline_sd"])),
            ("Efecto mínimo que valía la pena detectar", fmt.usd(d["planned_mde"])),
            ("Usuarios necesarios por grupo (α 5%, potencia 80%)", fmt.num(d["n_required"], 0)),
            ("Usuarios reales por grupo (el menor)", fmt.num(d["n_actual"], 0)),
            ("Efecto mínimo detectable con esa muestra", fmt.usd(d["achieved_mde"])),
        ]
    body = "".join(f"<tr><td>{esc(a)}</td><td>{esc(b)}</td></tr>" for a, b in rows)
    srm = r["srm"]
    flag = "<span class='ok'>OK</span>" if srm["ok"] else "<span class='warn'>ALERTA</span>"
    return (f"<table>{body}</table><p class='small' style='margin-top:10px'>Chequeo de asignación (SRM): "
            f"control {fmt.num(r['n']['control'], 0)} · variante {fmt.num(r['n']['variant'], 0)} · "
            f"p {fmt.pval(srm['p_value'])} → {flag}</p>")


def _experiment_section(r: dict, insights: list[str]) -> str:
    m = r["primary"]["metric"]
    forest_rows = [{**r["primary"], "label": "Total", "total": True,
                    "significant": r["primary"]["p_value"] < C.ALPHA}] + r["segments"]
    unit = m["unit"]
    axis = ("Diferencia de conversión (variante − control), en puntos porcentuales" if unit == "pp"
            else "Diferencia de ingreso por usuario (variante − control), en US$")
    wk = r["weekly"]
    wm = wk["metric"]
    wk_axis = ("Diferencia de " + wm["label"].lower() + (", en puntos porcentuales" if wm["unit"] == "pp" else ", en US$"))
    metrics = (_metric_row("principal", r["primary"]) + _metric_row("guardrail", r["guardrail"])
               + "".join(_metric_row("secundaria", s) for s in r["secondary"]))
    bullets = "".join(f"<li>{esc(t)}</li>" for t in insights)
    return f"""
<h2>{esc(r['short'])}: {esc(r['name'])}</h2>
<p class="sub"><b>Hipótesis:</b> {esc(r['hypothesis'])}</p>
<div class="grid2">
  <div class="card"><h3 style="margin-top:0">Diseño y validez</h3>{_design_table(r)}</div>
  <div class="card"><h3 style="margin-top:0">Qué aprendimos</h3><ul>{bullets}</ul></div>
</div>
<div class="card" style="margin-top:16px"><h3 style="margin-top:0">Resultados</h3>
<table><tr><th>Métrica</th><th>Control</th><th>Variante</th><th>Diferencia</th><th>IC 95%</th><th>p</th></tr>{metrics}</table></div>
<div class="card" style="margin-top:16px"><h3 style="margin-top:0">Efecto por segmento</h3>
<p class="small">Punto lleno: significativo (los segmentos con p ajustado por Holm, por mirar cuatro a la vez). Punto vacío: no se distingue de cero.</p>
{forest_svg(forest_rows, unit, axis)}</div>
<div class="card" style="margin-top:16px"><h3 style="margin-top:0">¿El efecto se sostiene en el tiempo?</h3>
{weekly_svg(wk['rows'], wm['unit'], wk_axis)}</div>
"""


def _validation_table(rows: list[dict]) -> str:
    body = ""
    for v in rows:
        u = v["unit"]
        f = (lambda x: fmt.pp(x)) if u == "pp" else (lambda x: fmt.usd(x, sign=True))  # noqa: E731
        ok = "<span class='ok'>sí</span>" if v["covered"] else "<span class='warn'>no</span>"
        body += (f"<tr><td>{esc(v['label'])}</td><td>{f(v['truth'])}</td><td>{f(v['estimate'])}</td>"
                 f"<td>[{fmt.num(v['ci_low'] * (100 if u == 'pp' else 1), 2)}; {fmt.num(v['ci_high'] * (100 if u == 'pp' else 1), 2)}]</td>"
                 f"<td>{ok}</td></tr>")
    return ("<table><tr><th>Efecto</th><th>Verdad simulada</th><th>Estimado</th><th>IC 95%</th>"
            f"<th>El IC contiene la verdad</th></tr>{body}</table>")


def build_html(r1: dict, r2: dict, ins1: list[str], ins2: list[str], validation: list[dict],
               author: str = "") -> str:
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    by = f" · {esc(author)}" if author else ""
    covered = sum(v["covered"] for v in validation)
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>A/B testing: dos experimentos en una tienda online</title><style>{CSS}</style></head>
<body><div class="wrap">
<span class="tag">Datos simulados · semilla {C.SEED}</span>
<h1>A/B testing: ¿qué cambios hacen vender más a una tienda online?</h1>
<p class="sub">Dos experimentos de cuatro semanas en una tienda ficticia: diseño, chequeos de validez, análisis, insights y decisión.{by}</p>

<h2>Resumen ejecutivo</h2>
<div class="grid2">{_verdict_card(r1)}{_verdict_card(r2)}</div>
<div class="card" style="margin-top:16px">
<div class="kicker">Contexto de negocio</div>
<p style="margin-top:6px">La conversión de la tienda está estancada cerca de {fmt.pct(r1['primary']['mean_control'], 1)} y el ticket promedio no crece.
Se prueban dos palancas distintas: <b>generar confianza</b> en la ficha de producto (Test 1) y <b>subir el ticket</b> en el carrito (Test 2).
Cada test tiene una sola métrica principal, un guardrail y una regla de decisión definida antes de mirar los resultados:
se lanza si la métrica principal mejora con significancia (α = 5%) y el guardrail no empeora de forma significativa.</p></div>
{_experiment_section(r1, ins1)}
{_experiment_section(r2, ins2)}

<h2>¿El análisis recupera la verdad?</h2>
<p class="sub">Como los datos son simulados, se conocen los efectos reales. Un buen análisis tiene que devolverlos: {covered} de {len(validation)} intervalos de confianza contienen el efecto verdadero (con IC de 95% se espera acertar en cerca del 95% de los casos).</p>
<div class="card">{_validation_table(validation)}</div>

<h2>Método y límites</h2>
<div class="card"><ul>
<li><b>Pruebas:</b> z de dos proporciones para tasas; Welch para promedios, con bootstrap y Mann-Whitney como chequeo cuando la métrica tiene muchos ceros y cola larga.</li>
<li><b>Validez:</b> se verifica el reparto 50/50 (SRM) antes de interpretar nada. Con un SRM fallido, el resultado no se usa.</li>
<li><b>Muchas comparaciones:</b> los cuatro segmentos se corrigen con Holm. Los segmentos son pistas para el próximo test, no conclusiones.</li>
<li><b>Diferencia entre segmentos:</b> que uno sea significativo y otro no, no prueba que sean distintos. Se testea la diferencia de efectos de forma explícita.</li>
<li><b>Impacto en dinero:</b> usa volúmenes de tráfico supuestos ({fmt.num(C.MONTHLY_VISITORS, 0)} visitantes y {fmt.num(C.MONTHLY_CART_USERS, 0)} usuarios de carrito por mes). Es una proyección, no una medición.</li>
<li><b>No se hizo:</b> análisis secuencial (no se miró el resultado antes de terminar), ni se ajustó por el posible decaimiento del Test 2.</li>
</ul></div>
<p class="small" style="margin-top:20px">Generado el {generated}. Código y datos reproducibles con la semilla {C.SEED}.</p>
</div></body></html>"""
