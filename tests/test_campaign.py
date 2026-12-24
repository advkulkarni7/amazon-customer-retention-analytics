"""Phase 11 on synthetic fixtures: the campaign economics stage runs, writes its tables and passes its checks.
The fixture is too small for most models, so the observed-input tables may be empty; the calculator, test
scenarios and the owner's reference sizing do not depend on them."""

import duckdb
import pytest
import yaml

from run_pipeline import main
from src.config import DEFAULT_CONFIG_PATH, load_config


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    text = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    text = text.replace("analysis_source: kaggle", "analysis_source: harvard")
    text = text.replace("analysis_source_status: provisional", "analysis_source_status: canonical")
    cfg = yaml.safe_load(text)
    cfg["modeling"]["bootstrap_resamples"] = 20
    folder = tmp_path_factory.mktemp("phase11")
    (folder / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    assert main(["--fixtures", "--config", str(folder / "config.yaml"), "--database", str(folder / "f.duckdb")]) == 0
    con = duckdb.connect(str(folder / "f.duckdb"), read_only=True)
    yield con
    con.close()


def test_phase11_checks_pass(db):
    results = db.execute("SELECT check_name, passed FROM meta.analysis_checks WHERE phase = 11").fetchall()
    assert len(results) >= 5 and all(p for _, p in results), results


def test_every_test_scenario_is_computed(db):
    cfg = load_config()
    names = [r[0] for r in db.execute("SELECT scenario FROM mart.economics_scenarios ORDER BY scenario_order").fetchall()]
    assert names == [t["name"] for t in cfg["economics"]["test_scenarios"]]
    net, contribution, coupons, contact = db.execute(
        "SELECT net_contribution, contribution_before_costs, coupon_cost, contact_cost_total FROM mart.economics_scenarios "
        "WHERE scenario_order = 1").fetchone()
    assert net == pytest.approx(contribution - coupons - contact)


def test_reference_sizing_uses_three_arms(db):
    per_arm, arms, total = db.execute("SELECT accounts_per_arm, arms, accounts_all_arms FROM mart.experiment_sizing "
                                      "WHERE sizing_order = 1").fetchone()
    assert arms == 3 and total == 3 * per_arm


def test_assumptions_and_observations_are_labelled(db):
    kinds = {r[0] for r in db.execute("SELECT DISTINCT kind FROM mart.economics_inputs").fetchall()}
    assert "assumption" in kinds and kinds <= {"assumption", "observed"}
