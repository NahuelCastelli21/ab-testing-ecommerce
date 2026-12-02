import json
import re

from abtest import cli


def test_full_run_writes_results_and_a_self_contained_report(tmp_path):
    results = cli.run(tmp_path, author="Ana <b>")
    html = (tmp_path / "reports" / "report.html").read_text(encoding="utf-8")

    assert (tmp_path / "data" / "exp1_users.csv").exists()
    saved = json.loads((tmp_path / "reports" / "results.json").read_text(encoding="utf-8"))
    assert saved["exp1"]["decision"]["verdict"] == results["exp1"]["decision"]["verdict"]

    assert "Datos simulados" in html and "Resumen ejecutivo" in html
    assert not re.search(r'(src|href)="https?://', html)  # nothing loaded from the network
    assert "<script" not in html  # no JavaScript at all
    assert "Ana <b>" not in html and "Ana &lt;b&gt;" in html  # author is escaped
    assert html.count("<svg") == 4  # a forest plot and a weekly chart per test


def test_run_is_deterministic(tmp_path):
    a = cli.run(tmp_path / "a")
    b = cli.run(tmp_path / "b")
    assert a["exp1"]["primary"]["diff"] == b["exp1"]["primary"]["diff"]
    assert a["exp2"]["primary"]["p_value"] == b["exp2"]["primary"]["p_value"]
