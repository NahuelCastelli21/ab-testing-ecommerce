# A/B testing on a (simulated) e-commerce store

Two end-to-end A/B experiments, from business hypothesis to a ship / don't-ship decision:
sample-size design, validity checks, the right statistical test for each metric,
segment analysis with multiple-testing control, and a self-contained executive report.

> **All data is simulated.** Effects are planted with a fixed seed so the analysis can be
> checked against a known truth (see *Validation*). Monthly traffic used for the money
> estimates is an assumption, not a measurement. Nothing here was tested on real customers.

![report](docs/report-preview.png)

## The business case

A mid-size online store wants to increase revenue without more ad spend. Two ideas, two tests,
each run for four weeks with a 50/50 random split:

| | Test 1 - Trust badge | Test 2 - Free-shipping progress bar |
|---|---|---|
| Change | "Free shipping + warranty" badge on the product page | "You are US$ X away from free shipping" bar in the cart |
| Hypothesis | Less distrust, more visitors buy | Customers add items to reach the threshold, so the basket grows |
| Primary metric | Conversion rate | Revenue per cart user |
| Guardrail | Average order value must not drop > US$ 2 | Purchase rate must not drop > 1 pp |
| Smallest lift worth detecting | +0.5 pp | +US$ 1.00 per user |
| Users | 48,000 | 32,000 |

## Method

- **Design before data**: baseline, minimum detectable effect, alpha = 0.05, power = 0.80, sample size per arm.
- **Validity first**: Sample Ratio Mismatch check (chi-square, threshold 0.001). If it fails, the verdict is *invalid*.
- **Right test per metric**: two-proportion z-test for conversion; Welch t-test for revenue per user,
  with percentile bootstrap and Mann-Whitney as robustness checks (62% of users have zero revenue).
- **Segments** (device, new vs returning): Holm-Bonferroni correction, plus a direct test of
  *difference of effects* - one segment significant and another not does not prove they differ.
- **Novelty effect**: weeks 1-2 vs weeks 3-4.
- **Pre-registered decision rule** (in `config.py`, written before looking at results):
  ship / iterate / stop / invalid, using the primary metric and the guardrail.
- **Business translation**: monthly impact with a confidence interval, under stated traffic assumptions.

## Results

| | Test 1 | Test 2 |
|---|---|---|
| Primary effect | conversion 3.23% -> 3.82% (+0.59 pp, 95% CI 0.26 to 0.92, p < 0.001) | revenue/user US$ 19.68 -> 20.94 (+1.25, CI 0.53 to 1.97, p < 0.001) |
| SRM | OK | OK |
| Guardrail | no harm detected, but inconclusive (few buyers): monitor after launch | purchase rate unchanged, conclusive |
| Verdict | **Ship** | **Ship** |

Insights the analysis surfaces (and that a headline p-value would hide):

1. **Test 1** works on mobile (+0.81 pp) but not detectably on desktop - yet the difference between devices is *not* significant (p = 0.097), so it is a lead, not a conclusion.
2. **Test 2** grows the basket, not the purchase rate: average order +US$ 3.19.
3. The Test 2 lift **decays** (+US$ 4.84 in weeks 1-2, +US$ 1.47 in weeks 3-4, p = 0.005): part of it is novelty, so long-run impact will be below the test average.
4. **Returning customers** respond more than new ones (p = 0.018) - a hypothesis for the next test, since four segments were examined.
5. Mann-Whitney is not significant while bootstrap and Welch agree; the report explains why (rank test, mostly zeros).

## Validation

The report checks its own analysis: 6 of 6 confidence intervals contain the planted true effect.

## Run it

```bash
pip install -e ".[dev]"
abtest run --author "Your Name"   # writes data/*.csv, reports/results.json, reports/report.html
pytest -q                          # 22 tests
ruff check .
```

Open `reports/report.html` in any browser: it is one file, no JavaScript, no CDN.
Publish it with GitHub Pages (Settings -> Pages -> branch `main`, folder `/`) at
`https://<user>.github.io/<repo>/reports/report.html`.

## Project layout

```
src/abtest/config.py     scenario, planted effects, decision rule
src/abtest/simulate.py   user-level data generator (seeded)
src/abtest/stats.py      tests, CIs, power / sample size, SRM, Holm, bootstrap
src/abtest/analysis.py   per-experiment analysis, decision, insights, validation
src/abtest/report.py     HTML report with inline SVG charts
src/abtest/cli.py        `abtest run`
tests/                   statistics checked against scipy, simulation, decision logic, end to end
```

## Limitations and next steps

- Simulated data: real data brings tracking issues, bots, interference between tests and seasonality.
- The two tests are analysed independently; running both at once would need an interaction check.
- Fixed-horizon tests: no peeking. A sequential design would allow early stopping.
- Next: CUPED variance reduction, a Bayesian read-out, and a launch holdout to measure long-run effect.
