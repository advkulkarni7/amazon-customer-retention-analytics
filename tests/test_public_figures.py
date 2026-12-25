"""Phase 13: every number quoted in the public documents traces to docs/public_figures.csv (or config.yaml).

The document check runs on the committed figures file, so it needs no real data; a further test recomputes the
figures from the real database, when it exists, and confirms the committed file is current."""

from pathlib import Path

import duckdb
import pytest

from src.config import PROJECT_ROOT, load_config
from src.public_figures import FIGURES, FIGURES_PATH, PUBLIC_DOCUMENTS, check_documents, compute, display, read_figures

DATABASE = PROJECT_ROOT / "database" / "amazon_analytics.duckdb"
TABLEAU_PUBLIC = "https://public.tableau.com/app/profile/advait.kulkarni1696/viz/AmazonCustomerRetentionAnalytics/ExecutiveOverview"  # D-071


@pytest.fixture(scope="module")
def figures():
    return read_figures(FIGURES_PATH)


def test_figures_file_is_complete_and_labelled(figures):
    ids = [f["figure_id"] for f in figures]
    assert len(ids) == len(set(ids)) == len(FIGURES)
    assert ids == [f.id for f in FIGURES]
    for f in figures:
        assert f["display"] and f["value"] and f["source"].startswith("SELECT"), f["figure_id"]
        assert f["label_version"] and "Kaggle copy" in f["provisional_note"], f["figure_id"]
        assert display(float(f["value"]), f["format"]) == f["display"], f["figure_id"]


def test_every_number_in_the_public_documents_traces_to_a_figure_or_a_parameter(figures):
    problems = check_documents(figures, load_config(), [PROJECT_ROOT / p for p in PUBLIC_DOCUMENTS])
    assert problems == [], "\n".join(problems)


def test_documents_quote_the_owner_required_figures(figures):
    """Resume bullets and README: audited raw beside analyzed counts; replenishable targeting with its population."""
    bullets = (PROJECT_ROOT / "docs" / "resume_bullets.md").read_text(encoding="utf-8")
    for fid in ("raw_records", "raw_participants", "analyzed_records", "analyzed_shoppers", "analysis_months",
                "tgt_rep_extended", "tgt_rep_recency", "tgt_rep_population"):
        assert f"<!--fig:{fid}-->" in bullets, fid
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    walkthrough = (PROJECT_ROOT / "docs" / "walkthrough_script.md").read_text(encoding="utf-8")
    case_study = (PROJECT_ROOT / "docs" / "case_study.md").read_text(encoding="utf-8")
    for text in (bullets, readme):
        assert "71.2" not in text and "77.6" not in text       # the unrestricted comparison the spec rules out
    for text in (bullets, readme, walkthrough, case_study):
        assert "laceholder" not in text
    for text in (readme, case_study):                           # the interactive dashboards are on Tableau Public (D-071)
        assert f"]({TABLEAU_PUBLIC})" in text
    pages = ("01_overview", "02_retention", "03_churn", "04_seasonality", "05_segments", "06_targeting",
             "07_methodology")
    assert all(f"](dashboards/screenshots/{p}.png)" in readme for p in pages)
    assert "](dashboards/tableau/amazon_customer_retention_dashboards.twbx)" in readme and "Tableau Desktop" in readme


def test_checker_catches_a_wrong_or_untraced_number(tmp_path, figures):
    cfg = load_config()
    shown = {f["figure_id"]: f["display"] for f in figures}
    doc = tmp_path / "doc.md"
    doc.write_text(f"Flags {shown['h1_flagged_share']}<!--fig:h1_flagged_share--> of accounts after 90 days.\n",
                   encoding="utf-8")
    assert check_documents(figures, cfg, [doc]) == []          # tagged figure plus a configured parameter
    doc.write_text("Flags 97.9%<!--fig:h1_flagged_share--> of accounts.\n", encoding="utf-8")
    assert any("should read" in p for p in check_documents(figures, cfg, [doc]))
    doc.write_text("The model reached 91.7% precision.\n", encoding="utf-8")
    assert any("untraced" in p for p in check_documents(figures, cfg, [doc]))
    doc.write_text("See 12%<!--fig:no_such_figure-->.\n", encoding="utf-8")
    assert any("unknown figure" in p for p in check_documents(figures, cfg, [doc]))


@pytest.mark.skipif(not DATABASE.is_file(), reason="real database not built yet")
def test_committed_figures_match_the_database(figures):
    con = duckdb.connect(str(DATABASE), read_only=True)
    try:
        current = {f["figure_id"]: f["display"] for f in compute(con, load_config())}
    finally:
        con.close()
    stale = {f["figure_id"]: (f["display"], current[f["figure_id"]]) for f in figures
             if current.get(f["figure_id"]) != f["display"]}
    assert not stale, stale
