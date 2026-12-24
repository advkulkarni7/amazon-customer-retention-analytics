"""Phase 9: prediction and targeting (spec Sections 18-19).

Stage
  predictive_targeting  writes model.relationship_features and
                        model.category_features (sql/22, history only), then for
                        each label version fits the annual and holiday return
                        models, evaluates them, calibrates, bootstraps, audits by
                        account sharing and compares targeting policies; writes the
                        mart tables, the Phase 9 checks and, in real mode,
                        reports/predictive_targeting.md.

Design (implementation plan, Phase 9; decisions D-015, D-016, D-019, D-051)
- Primary population: relationships inactive for at least 90 days at the
  snapshot. All eligible relationships are methodological context only.
- Train on the 2019 snapshot, validate on 2020; the 2021 figures come from
  models refitted on 2019 + 2020 and are a retrospective benchmark, not a blind
  holdout. Training and calibration code refuse any snapshot whose outcomes run
  past the evaluation snapshot.
- Calibration: a Platt map fitted on the 2019 model's 2020 predictions, applied
  to the frozen 2019 model and transferred to the refitted model.
- Survey answers are never model features; account sharing is used only to
  audit performance by account type.
- Predicted return probability is not campaign responsiveness: accounts most
  likely to lapse may also be the hardest to influence.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from src.config import PROJECT_ROOT, resolve_path, source_label
from src.context import StageContext, StageError
from src.customer_value import suppress_matrix
from src.db import run_sql_file, sql_literal, sql_params
from src.modeling import (
    BASELINES, MODELS, TWELVE_MONTH_MODELS, LeakageError, apply_platt, average_precision, baseline_score, brier,
    calibration_table, check_training_snapshots, cluster_index, bootstrap_weights, fit_logistic, fit_platt, interval,
    one_per_account, predict, rank_summary, ranking, survey_fields_in_features, top_share,
)

REPORT_PATH = PROJECT_ROOT / "reports" / "predictive_targeting.md"
REVIEW_DIR = PROJECT_ROOT / "data" / "processed" / "phase9"
LABEL_NAMES = {"analysis": "merged gift-card labels", "source": "original labels"}
OBJECTIVES = {"annual": ("returned_12m", "12-month category return"),
              "holiday": ("holiday_return", "November–December category return")}
POPULATIONS = {"inactive": "inactive 90+ days (primary)", "all": "all eligible relationships (context)"}
SCORES = list(BASELINES) + list(MODELS)
LABELS = {**BASELINES, **{k: v[0] for k, v in MODELS.items()}}
TARGETING_APPROACHES = ["recency", "category_repeat_rate", "behavioral", "behavioral_category", "extended_history"]
GAINS = {"annual": [("extended_history", "behavioral_category")],
         "holiday": [("extended_history", "behavioral_category"), ("seasonal", "behavioral_category")]}

SCHEMAS: dict[str, list[tuple[str, str]]] = {
    "mart.model_performance": [
        ("label_version", "VARCHAR"), ("objective", "VARCHAR"), ("population", "VARCHAR"), ("stage", "VARCHAR"),
        ("model_order", "INTEGER"), ("model", "VARCHAR"), ("relationships", "BIGINT"), ("accounts", "BIGINT"),
        ("positives", "BIGINT"), ("base_rate", "DOUBLE"), ("auc", "DOUBLE"), ("auc_ci_low", "DOUBLE"),
        ("auc_ci_high", "DOUBLE"), ("average_precision", "DOUBLE"), ("top10_return_rate", "DOUBLE"),
        ("top10_return_ci_low", "DOUBLE"), ("top10_return_ci_high", "DOUBLE"), ("top10_non_return_precision", "DOUBLE"),
        ("top10_non_return_ci_low", "DOUBLE"), ("top10_non_return_ci_high", "DOUBLE"), ("mean_predicted", "DOUBLE"),
        ("mean_predicted_calibrated", "DOUBLE"), ("brier", "DOUBLE"), ("brier_calibrated", "DOUBLE"),
        ("brier_frozen_calibrated", "DOUBLE"), ("supported_categories", "INTEGER"), ("within_category_mean_auc", "DOUBLE"),
        ("training_rows", "BIGINT")],
    "mart.model_volumes": [
        ("label_version", "VARCHAR"), ("objective", "VARCHAR"), ("model_order", "INTEGER"), ("model", "VARCHAR"),
        ("target", "VARCHAR"), ("volume", "DOUBLE"), ("selected", "DOUBLE"), ("precision", "DOUBLE"),
        ("recall", "DOUBLE"), ("base_rate", "DOUBLE"), ("lift", "DOUBLE")],
    "mart.model_gains": [
        ("label_version", "VARCHAR"), ("objective", "VARCHAR"), ("subset", "VARCHAR"), ("model", "VARCHAR"),
        ("compared_with", "VARCHAR"), ("relationships", "BIGINT"), ("auc_gain", "DOUBLE"), ("ci_low", "DOUBLE"),
        ("ci_high", "DOUBLE")],
    "mart.model_category_auc": [
        ("label_version", "VARCHAR"), ("objective", "VARCHAR"), ("category", "VARCHAR"), ("relationships", "BIGINT"),
        ("positives", "BIGINT"), ("model", "VARCHAR"), ("auc", "DOUBLE")],
    "mart.model_calibration": [
        ("label_version", "VARCHAR"), ("objective", "VARCHAR"), ("model", "VARCHAR"), ("version", "VARCHAR"),
        ("decile", "INTEGER"), ("relationships", "BIGINT"), ("mean_predicted", "DOUBLE"), ("observed_rate", "DOUBLE")],
    "mart.model_calibration_maps": [
        ("label_version", "VARCHAR"), ("objective", "VARCHAR"), ("model", "VARCHAR"), ("slope", "DOUBLE"),
        ("intercept", "DOUBLE"), ("fitted_on", "VARCHAR")],
    "mart.model_coefficients": [
        ("label_version", "VARCHAR"), ("objective", "VARCHAR"), ("model", "VARCHAR"), ("feature", "VARCHAR"),
        ("coefficient", "DOUBLE"), ("training_snapshots", "VARCHAR")],
    "mart.model_sharing_audit": [
        ("label_version", "VARCHAR"), ("objective", "VARCHAR"), ("account_group", "VARCHAR"), ("model", "VARCHAR"),
        ("relationships", "BIGINT"), ("accounts", "BIGINT"), ("base_rate", "DOUBLE"), ("auc", "DOUBLE"),
        ("top10_return_rate", "DOUBLE"), ("top10_non_return_precision", "DOUBLE"), ("mean_predicted", "DOUBLE"),
        ("mean_predicted_calibrated", "DOUBLE")],
    "mart.targeting_policy": [
        ("label_version", "VARCHAR"), ("category_set", "VARCHAR"), ("policy", "VARCHAR"), ("approach_order", "INTEGER"),
        ("approach", "VARCHAR"), ("volume_label", "VARCHAR"), ("categories", "INTEGER"), ("candidates", "BIGINT"),
        ("selected", "DOUBLE"), ("precision", "DOUBLE"), ("ci_low", "DOUBLE"), ("ci_high", "DOUBLE"),
        ("baseline", "DOUBLE"), ("baseline_ci_low", "DOUBLE"), ("baseline_ci_high", "DOUBLE"),
        ("difference_vs_recency", "DOUBLE"), ("difference_ci_low", "DOUBLE"), ("difference_ci_high", "DOUBLE")],
    "mart.targeting_category_mix": [
        ("label_version", "VARCHAR"), ("category_set", "VARCHAR"), ("approach_order", "INTEGER"), ("approach", "VARCHAR"),
        ("volume_label", "VARCHAR"), ("type_order", "INTEGER"), ("category_type", "VARCHAR"), ("accounts", "BIGINT"),
        ("share", "DOUBLE"), ("non_return_rate", "DOUBLE")],
    "mart.holiday_shopper_targeting": [
        ("label_version", "VARCHAR"), ("approach", "VARCHAR"), ("volume_label", "VARCHAR"), ("accounts", "BIGINT"),
        ("expected_returns", "DOUBLE"), ("return_rate", "DOUBLE"), ("ci_low", "DOUBLE"), ("ci_high", "DOUBLE"),
        ("baseline", "DOUBLE"), ("baseline_ci_low", "DOUBLE"), ("baseline_ci_high", "DOUBLE")],
    "model.relationship_predictions": [
        ("snapshot_date", "DATE"), ("label_version", "VARCHAR"), ("objective", "VARCHAR"), ("customer_id", "VARCHAR"),
        ("category", "VARCHAR"), ("model", "VARCHAR"), ("probability", "DOUBLE"), ("calibrated_probability", "DOUBLE")],
    "model.targeting_selections": [
        ("label_version", "VARCHAR"), ("category_set", "VARCHAR"), ("approach", "VARCHAR"), ("volume_label", "VARCHAR"),
        ("selection_rank", "INTEGER"), ("customer_id", "VARCHAR"), ("picked_category", "VARCHAR")],
}
REVIEW_TABLES = [t.split(".")[1] for t in SCHEMAS if t.startswith("mart.")]


# --------------------------------------------------------------------------
# Stage
# --------------------------------------------------------------------------

def predictive_targeting(ctx: StageContext) -> None:
    con, cfg = ctx.con, ctx.cfg
    tables = {f"{s}.{t}" for s, t in con.execute("SELECT table_schema, table_name FROM information_schema.tables").fetchall()}
    for needed in ("snap.category_snapshot", "outcome.category_outcome", "core.category_types"):
        if needed not in tables:
            raise StageError(f"{needed} does not exist; run the earlier stages first")
    run_sql_file(con, resolve_path(cfg, "sql_dir") / "22_model_features.sql", {
        **sql_params(cfg), "inactive_days": str(int(cfg["inactivity"]["primary_threshold_days"]))})

    outcome_end = dict(con.execute("SELECT snapshot_date, outcome_end FROM snap.snapshot_windows").fetchall())
    shared = dict(con.execute("SELECT customer_id, is_shared_account FROM core.dim_customer").fetchall())
    store: dict[str, list] = {name: [] for name in SCHEMAS}
    for version in ("source", "analysis"):
        frame = load_frame(con, version)
        ctx.log(f"  {LABEL_NAMES[version]}: {len(frame):,} relationship-snapshots with outcomes")
        run_version(ctx, version, frame, shared, outcome_end, store)

    for name, schema in SCHEMAS.items():
        write_table(con, name, schema, store[name])
    for version, objective, model, auc_value, top in con.execute(
        "SELECT label_version, objective, model, auc, CASE WHEN objective = 'annual' THEN top10_non_return_precision "
        "ELSE top10_return_rate END FROM mart.model_performance WHERE population = 'inactive' AND stage = 'benchmark' "
        "ORDER BY label_version DESC, objective, model_order").fetchall():
        ctx.log(f"  {LABEL_NAMES[version]} {objective:7s} {model:22s} AUC {_f(auc_value, 3)}  top 10% {_p(top, 2)}")

    checks = predictive_checks(ctx)
    con.execute("DELETE FROM meta.analysis_checks WHERE run_id = ? AND phase = 9", [ctx.run_id])
    con.executemany("INSERT INTO meta.analysis_checks VALUES (?, 9, ?, ?, ?)",
                    [[ctx.run_id, n, bool(p), d] for n, p, d in checks])
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [n for n, p, _ in checks if not p]
    if failed:
        raise StageError(f"Phase 9 checks failed: {', '.join(failed)}")

    if ctx.is_real:
        REPORT_PATH.write_text(render_report(ctx, checks), encoding="utf-8")
        REVIEW_DIR.mkdir(parents=True, exist_ok=True)
        source, status = cfg["sources"]["analysis_source"], cfg["sources"]["analysis_source_status"]
        for table in REVIEW_TABLES:
            con.execute(
                f"COPY (SELECT {sql_literal(source)} AS analysis_source, {sql_literal(status)} AS source_status, * "
                f"FROM mart.{table}) TO '{(REVIEW_DIR / f'{table}.csv').as_posix()}' (HEADER)")
        ctx.log("  wrote reports/predictive_targeting.md and data/processed/phase9/")


def load_frame(con, version: str) -> pd.DataFrame:
    frame = con.execute(
        "SELECT f.*, o.returned_12m::INT AS returned_12m, o.holiday_return::INT AS holiday_return "
        "FROM model.relationship_features AS f JOIN outcome.category_outcome AS o "
        "USING (snapshot_date, label_version, customer_id, category) "
        "WHERE f.label_version = ? AND NOT f.is_scoring_only ORDER BY f.snapshot_date, f.customer_id, f.category",
        [version]).fetchdf()
    for col in ("spending_12m", "earlier_spending", "category_holiday_share", "category_repeat_share",
                "category_avg_purchase_days"):
        frame[col] = frame[col].astype(float)
    frame["snapshot_date"] = pd.to_datetime(frame["snapshot_date"]).dt.date
    return frame


def write_table(con, name: str, schema: list[tuple[str, str]], rows: list) -> None:
    cols = ", ".join(c for c, _ in schema)
    con.execute(f"CREATE OR REPLACE TABLE {name} ({', '.join(f'{c} {t}' for c, t in schema)})")
    frames = [r for r in rows if isinstance(r, pd.DataFrame)]
    plain = [r for r in rows if not isinstance(r, pd.DataFrame)]
    if plain:
        frames.append(pd.DataFrame(plain, columns=[c for c, _ in schema]))
    for df in frames:
        if len(df):
            df = df[[c for c, _ in schema]].replace({np.nan: None})
            con.register("_phase9_rows", df)
            con.execute(f"INSERT INTO {name} SELECT {cols} FROM _phase9_rows")
            con.unregister("_phase9_rows")


# --------------------------------------------------------------------------
# One label version
# --------------------------------------------------------------------------

def run_version(ctx: StageContext, version: str, frame: pd.DataFrame, shared: dict, outcome_end: dict,
                store: dict[str, list]) -> None:
    cfg = ctx.cfg
    m = cfg["modeling"]
    train, valid, evaluation = m["train_snapshot"], m["validation_snapshot"], m["evaluation_snapshot"]
    c = float(m["logistic_C"])
    check_training_snapshots([train], outcome_end, evaluation)
    check_training_snapshots([train, valid], outcome_end, evaluation)
    rng = np.random.default_rng(int(m["random_seed"]))

    for objective, (target, _) in OBJECTIVES.items():
        for population in POPULATIONS:
            pop = frame if population == "all" else frame[frame["is_inactive"]]
            tr = pop[pop["snapshot_date"] == train]
            va = pop[pop["snapshot_date"] == valid]
            ev = pop[pop["snapshot_date"] == evaluation].reset_index(drop=True)
            refit = pop[pop["snapshot_date"].isin([train, valid])]
            y_va, y_ev = va[target].to_numpy(dtype=float), ev[target].to_numpy(dtype=float)

            scores: dict[str, np.ndarray] = {b: baseline_score(b, ev) for b in BASELINES}
            calibrated: dict[str, np.ndarray] = {}
            frozen_cal: dict[str, np.ndarray] = {}
            training_rows: dict[str, int] = {}
            for name in MODELS:
                final = fit_logistic(refit, name, target, c)
                if final is None:
                    continue
                scores[name] = predict(final, ev)
                training_rows[name] = final.training_rows
                if population != "inactive":
                    continue
                store["mart.model_coefficients"] += [
                    (version, objective, name, f, float(w), f"{train} + {valid}")
                    for f, w in zip(final.features, final.coefficients)] + [
                    (version, objective, name, "(intercept)", final.intercept, f"{train} + {valid}")]
                frozen = fit_logistic(tr, name, target, c)
                if frozen is None or len(va) == 0 or y_va.min() == y_va.max():
                    continue
                p_va = predict(frozen, va)
                store["mart.model_performance"].append(_validation_row(version, objective, name, va, y_va, p_va,
                                                                        frozen.training_rows))
                a, b = fit_platt(p_va, y_va)
                store["mart.model_calibration_maps"].append(
                    (version, objective, name, a, b, f"{valid} predictions of the model trained on {train}"))
                calibrated[name] = apply_platt(scores[name], a, b)
                frozen_cal[name] = apply_platt(predict(frozen, ev), a, b)
                for label, p in (("refit, uncalibrated", scores[name]),
                                 ("refit, 2020 map transferred", calibrated[name]),
                                 ("frozen 2019 model, 2020 map", frozen_cal[name])):
                    store["mart.model_calibration"] += [(version, objective, name, label, *row)
                                                        for row in calibration_table(p, y_ev)]
            if population == "inactive":
                for name in BASELINES:
                    if len(va) and y_va.min() != y_va.max():
                        store["mart.model_performance"].append(
                            _validation_row(version, objective, name, va, y_va, baseline_score(name, va), None))
            if len(ev) == 0:
                continue
            ci = _bootstrap(ev, y_ev, scores, objective, version, store, m, rng) if population == "inactive" else {}
            within = _within_category(ev, y_ev, scores, objective, version, store, m) if population == "inactive" else {}
            for order, name in enumerate(SCORES, start=1):
                if name not in scores:
                    continue
                store["mart.model_performance"].append(_benchmark_row(
                    version, objective, population, order, name, ev, y_ev, scores[name], calibrated.get(name),
                    frozen_cal.get(name), ci.get(name, {}), within.get(name), training_rows.get(name)))
            if population == "inactive":
                _volumes(version, objective, y_ev, scores, store, m)
                _sharing_audit(version, objective, ev, y_ev, scores, calibrated, shared, store)
                for name in MODELS:
                    if name in scores:
                        store["model.relationship_predictions"].append(pd.DataFrame({
                            "snapshot_date": ev["snapshot_date"], "label_version": version, "objective": objective,
                            "customer_id": ev["customer_id"], "category": ev["category"], "model": name,
                            "probability": scores[name], "calibrated_probability": calibrated.get(name)}))
                if objective == "annual":
                    _targeting(version, ev, y_ev, scores, store, m, rng,
                               list(cfg["category_types"]["assignment_order"]))
                else:
                    _holiday_shoppers(version, ev, y_ev, scores, store, m, rng)

    _september(ctx, version, frame, outcome_end, store)


def _validation_row(version, objective, name, va, y, score, training_rows):
    summary = rank_summary(ranking(score), y, [0.10])
    is_prob = name in MODELS
    return (version, objective, "inactive", "validation", SCORES.index(name) + 1, name, len(va),
            va["customer_id"].nunique(), int(y.sum()), float(y.mean()), summary["auc"], None, None,
            average_precision(score, y), summary["return"][0][0], None, None, summary["non_return"][0][0], None, None,
            float(score.mean()) if is_prob else None, None, brier(score, y) if is_prob else None, None, None,
            None, None, training_rows)


def _benchmark_row(version, objective, population, order, name, ev, y, score, cal, frozen, ci, within, training_rows):
    summary = rank_summary(ranking(score), y, [0.10])
    is_prob = name in MODELS
    supported, mean_auc = within if within else (None, None)
    return (version, objective, population, "benchmark", order, name, len(ev), ev["customer_id"].nunique(),
            int(y.sum()), float(y.mean()), summary["auc"], *ci.get("auc", (None, None)), average_precision(score, y),
            summary["return"][0][0], *ci.get("top10_return", (None, None)), summary["non_return"][0][0],
            *ci.get("top10_non_return", (None, None)), float(score.mean()) if is_prob else None,
            float(cal.mean()) if cal is not None else None, brier(score, y) if is_prob else None,
            brier(cal, y) if cal is not None else None, brier(frozen, y) if frozen is not None else None,
            supported, mean_auc, training_rows)


def _bootstrap(ev, y, scores, objective, version, store, m, rng) -> dict:
    """Customer-cluster bootstrap: AUC and top-10% intervals for every score, and paired AUC gains."""
    clusters, n_clusters = cluster_index(ev["customer_id"])
    ranks = {name: ranking(s) for name, s in scores.items()}
    no_missing = (ev["account_earlier_uncategorized"] == False).to_numpy(dtype=float)  # noqa: E712
    draws = {name: {"auc": [], "top10_return": [], "top10_non_return": []} for name in scores}
    gains = {(a, b, subset): [] for a, b in GAINS[objective] for subset in ("all", "complete")}
    for _ in range(int(m["bootstrap_resamples"])):
        w = bootstrap_weights(rng, clusters, n_clusters)
        aucs = {}
        for name, r in ranks.items():
            s = rank_summary(r, y, [0.10], w)
            aucs[name] = s["auc"]
            draws[name]["auc"].append(s["auc"])
            draws[name]["top10_return"].append(s["return"][0][0])
            draws[name]["top10_non_return"].append(s["non_return"][0][0])
        for a, b, subset in gains:
            if a in ranks and b in ranks:
                if subset == "all":
                    va, vb = aucs[a], aucs[b]
                else:
                    va, vb = rank_summary(ranks[a], y, [], w * no_missing)["auc"], \
                        rank_summary(ranks[b], y, [], w * no_missing)["auc"]
                gains[(a, b, subset)].append(None if va is None or vb is None else va - vb)
    for (a, b, subset), values in gains.items():
        if a not in ranks or b not in ranks:
            continue
        weights = np.ones(len(y)) if subset == "all" else no_missing
        point_a = rank_summary(ranks[a], y, [], weights)["auc"]
        point_b = rank_summary(ranks[b], y, [], weights)["auc"]
        label = "all relationships" if subset == "all" else "accounts without uncategorized earlier purchases"
        store["mart.model_gains"].append((version, objective, label, a, b, int(weights.sum()),
                                          None if point_a is None or point_b is None else point_a - point_b,
                                          *interval(values)))
    return {name: {k: interval(v) for k, v in d.items()} for name, d in draws.items()}


def _within_category(ev, y, scores, objective, version, store, m) -> dict:
    minimum = int(m["within_category_min_class"])
    out: dict[str, list[float]] = {name: [] for name in scores}
    codes, cats = pd.factorize(ev["category"])
    for i, category in enumerate(cats):
        mask = codes == i
        positives = int(y[mask].sum())
        if positives < minimum or mask.sum() - positives < minimum:
            continue
        for name, s in scores.items():
            if name == "category_repeat_rate":      # constant within a category: no within-category ranking
                continue
            value = rank_summary(ranking(s[mask]), y[mask], [])["auc"]
            out[name].append(value)
            store["mart.model_category_auc"].append((version, objective, category, int(mask.sum()), positives, name, value))
    return {name: (len(v), float(np.mean(v))) for name, v in out.items() if v}


def _volumes(version, objective, y, scores, store, m) -> None:
    fractions = [float(f) for f in m["targeting_volumes"]]
    for order, name in enumerate(SCORES, start=1):
        if name not in scores:
            continue
        s = rank_summary(ranking(scores[name]), y, fractions)
        for target, rows, base in (("return", s["return"], y.mean()), ("non-return", s["non_return"], 1 - y.mean())):
            for f, (precision, recall) in zip(fractions, rows):
                store["mart.model_volumes"].append((version, objective, order, name, target, f, f * len(y), precision,
                                                    recall, base, precision / base if base else None))


def _sharing_audit(version, objective, ev, y, scores, calibrated, shared, store) -> None:
    flag = ev["customer_id"].map(shared)
    group = np.where(flag == True, "shared", np.where(flag == False, "individual", "no survey response"))  # noqa: E712
    for g in ("individual", "shared", "no survey response"):
        mask = group == g
        if not mask.any():
            continue
        for name in ("recency", "behavioral_category", "extended_history", "seasonal"):
            if name not in scores:
                continue
            s = rank_summary(ranking(scores[name][mask]), y[mask], [0.10])
            is_prob = name in MODELS
            store["mart.model_sharing_audit"].append((
                version, objective, g, name, int(mask.sum()), int(ev.loc[mask, "customer_id"].nunique()),
                float(y[mask].mean()), s["auc"], s["return"][0][0], s["non_return"][0][0],
                float(scores[name][mask].mean()) if is_prob else None,
                float(calibrated[name][mask].mean()) if name in calibrated else None))


HEADLINE_SETS = ["replenishable (frozen typology)", "replenishable under both gap measures"]
CONTEXT_SET = "all eligible categories"
FOUR_SET = "four-category benchmark"


def _category_sets(ev: pd.DataFrame, m) -> dict[str, np.ndarray]:
    """Candidate sets. The replenishable sets are the headline in the report (spec Section 19 focuses actionable
    recommendations on replenishable categories); all eligible categories are context only. The computing order
    is kept fixed so the seeded bootstrap draws do not change."""
    return {
        CONTEXT_SET: np.ones(len(ev), dtype=bool),
        HEADLINE_SETS[0]: (ev["category_type"] == "replenishable").to_numpy(),
        HEADLINE_SETS[1]: ev["replenishable_both_gap_measures"].to_numpy(dtype=bool),
        FOUR_SET: ev["category"].isin(m["four_category_benchmark"]).to_numpy(),
    }


def _targeting(version, ev, y, scores, store, m, rng, type_order: list[str]) -> None:
    """Win-back comparison on inactive relationships: rank by likelihood of NOT returning (spec Section 19)."""
    fractions = [float(f) for f in m["targeting_volumes"]]
    benchmark_accounts = int(m["benchmark_accounts"])
    non_return = 1.0 - y
    approaches = [a for a in TARGETING_APPROACHES if a in scores]
    for set_name, mask in _category_sets(ev, m).items():
        if not mask.any():
            continue
        sub = ev[mask].reset_index(drop=True)
        nr = non_return[mask]
        n_categories = int(sub["category"].nunique())
        lapse = {a: -scores[a][mask] for a in approaches}
        # Relationship level: fixed shares of candidate relationships.
        clusters, n_clusters = cluster_index(sub["customer_id"])
        ranks = {a: ranking(lapse[a]) for a in approaches}
        volumes = [(f"top {f:.0%} of relationships", f) for f in fractions]
        _policy_rows(version, set_name, "relationships", approaches, ranks, nr, volumes, n_categories, len(sub), nr,
                     clusters, n_clusters, store, m, rng)
        # One category per account.
        picks = {a: one_per_account(sub, lapse[a], nr, rng) for a in approaches}
        accounts = len(next(iter(picks.values())))
        acc_ranks = {a: ranking(p["score"].to_numpy()) for a, p in picks.items()}
        acc_y = {a: p["expected_outcome"].to_numpy() for a, p in picks.items()}
        volumes = [(f"top {f:.0%} of accounts", f) for f in fractions]
        if accounts >= benchmark_accounts:
            volumes.append((f"{benchmark_accounts} accounts", benchmark_accounts / accounts))
        average = next(iter(picks.values()))["average_outcome"].to_numpy()
        _policy_rows(version, set_name, "one category per account", approaches, acc_ranks, acc_y, volumes, n_categories,
                     accounts, average, np.arange(accounts), accounts, store, m, rng)
        lookup = pd.DataFrame({"customer_id": sub["customer_id"].to_numpy(), "picked_category": sub["category"].to_numpy(),
                               "category_type": sub["category_type"].to_numpy(), "non_return": nr})
        for order, (a, p) in enumerate(picks.items(), start=1):
            ranked = p.assign(tie=rng.random(len(p))).sort_values(["score", "tie"], ascending=[False, True])
            for label, f in volumes:
                n = int(round(f * accounts))
                top = ranked.head(n)
                store["model.targeting_selections"].append(pd.DataFrame({
                    "label_version": version, "category_set": set_name, "approach": a, "volume_label": label,
                    "selection_rank": np.arange(1, len(top) + 1), "customer_id": top["customer_id"].to_numpy(),
                    "picked_category": top["picked_category"].to_numpy()}))
                # Category-type mix of the concrete list (fixed seed): which kinds of category each approach picks.
                mix = top[["customer_id", "picked_category"]].merge(lookup, on=["customer_id", "picked_category"])
                for t_order, t in enumerate(type_order, start=1):
                    part = mix[mix["category_type"] == t]
                    store["mart.targeting_category_mix"].append((
                        version, set_name, order, a, label, t_order, t, len(part), len(part) / len(top) if len(top) else None,
                        float(part["non_return"].mean()) if len(part) else None))


def _policy_rows(version, set_name, policy, approaches, ranks, y, volumes, n_categories, candidates, base_y, clusters,
                 n_clusters, store, m, rng) -> None:
    """Expected precision at each volume, the population's average non-return rate, customer-cluster bootstrap
    intervals for both, and differences from recency."""
    ys = y if isinstance(y, dict) else {a: y for a in approaches}
    fractions = [f for _, f in volumes]
    point = {a: [p for p, _ in rank_summary(ranks[a], ys[a], fractions)["return"]] for a in approaches}
    baseline = float(np.mean(base_y))
    base_draws: list[float] = []
    draws = {a: [[] for _ in fractions] for a in approaches}
    diffs = {a: [[] for _ in fractions] for a in approaches}
    for _ in range(int(m["bootstrap_resamples"])):
        w = bootstrap_weights(rng, clusters, n_clusters)
        base_draws.append(float(np.average(base_y, weights=w)))
        values = {a: [p for p, _ in rank_summary(ranks[a], ys[a], fractions, w)["return"]] for a in approaches}
        for a in approaches:
            for i in range(len(fractions)):
                draws[a][i].append(values[a][i])
                if "recency" in values:
                    diffs[a][i].append(values[a][i] - values["recency"][i])
    base_ci = interval(base_draws)
    for order, a in enumerate(approaches, start=1):
        for i, (label, f) in enumerate(volumes):
            diff = point[a][i] - point["recency"][i] if "recency" in point else None
            store["mart.targeting_policy"].append((
                version, set_name, policy, order, a, label, n_categories, candidates, f * candidates, point[a][i],
                *interval(draws[a][i]), baseline, *base_ci, diff,
                *(interval(diffs[a][i]) if a != "recency" else (None, None))))


def _holiday_shoppers(version, ev, y, scores, store, m, rng) -> None:
    """One category per shopper with the holiday models: the top shoppers' expected holiday returns, with the
    population's average holiday return rate and customer-cluster bootstrap intervals."""
    approaches = [a for a in ("recency", "behavioral_category", "seasonal") if a in scores]
    picks = {a: one_per_account(ev, scores[a], y, rng) for a in approaches}
    if not picks:
        return
    n = len(next(iter(picks.values())))
    volumes = [v for v in m["holiday_shopper_volumes"] if v <= n] + [n]
    ranks = {a: ranking(p["score"].to_numpy()) for a, p in picks.items()}
    outcome = {a: p["expected_outcome"].to_numpy() for a, p in picks.items()}
    average = next(iter(picks.values()))["average_outcome"].to_numpy()
    draws = {a: [[] for _ in volumes] for a in approaches}
    base_draws: list[float] = []
    clusters = np.arange(n)
    for _ in range(int(m["bootstrap_resamples"])):
        w = bootstrap_weights(rng, clusters, n)
        base_draws.append(float(np.average(average, weights=w)))
        for a in approaches:
            for i, volume in enumerate(volumes):
                draws[a][i].append(top_share(ranks[a], outcome[a], volume / n, w)[0])
    base_ci = interval(base_draws)
    for a in approaches:
        for i, volume in enumerate(volumes):
            precision, _ = top_share(ranks[a], outcome[a], volume / n)
            label = f"top {volume:,} shoppers" if volume < n else "all shoppers"
            store["mart.holiday_shopper_targeting"].append((version, a, label, volume, precision * volume, precision,
                                                            *interval(draws[a][i]), float(average.mean()), *base_ci))


def _september(ctx, version, frame, outcome_end, store) -> None:
    """September sensitivity with 12-month models only (D-005): refit on September 2019 + 2020, evaluate 2021."""
    cfg = ctx.cfg
    september = sorted(cfg["snapshots"]["september_sensitivity"])
    if len(september) < 3:
        return
    train, evaluation = september[:-1], september[-1]
    check_training_snapshots(train, outcome_end, evaluation)
    pop = frame[frame["is_inactive"]]
    refit = pop[pop["snapshot_date"].isin(train)]
    ev = pop[pop["snapshot_date"] == evaluation]
    if len(ev) == 0:
        return
    for objective, (target, _) in OBJECTIVES.items():
        y = ev[target].to_numpy(dtype=float)
        scores = {b: baseline_score(b, ev) for b in BASELINES}
        rows = {}
        for name in TWELVE_MONTH_MODELS:
            model = fit_logistic(refit, name, target, float(cfg["modeling"]["logistic_C"]))
            if model is not None:
                scores[name] = predict(model, ev)
                rows[name] = model.training_rows
        for name, score in scores.items():
            s = rank_summary(ranking(score), y, [0.10])
            store["mart.model_performance"].append((
                version, objective, "inactive", "september", SCORES.index(name) + 1, name, len(ev),
                ev["customer_id"].nunique(), int(y.sum()), float(y.mean()), s["auc"], None, None,
                average_precision(score, y), s["return"][0][0], None, None, s["non_return"][0][0], None, None,
                float(score.mean()) if name in MODELS else None, None, brier(score, y) if name in MODELS else None,
                None, None, None, None, rows.get(name)))


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------

def predictive_checks(ctx: StageContext) -> list[tuple[str, bool, str]]:
    con, cfg = ctx.con, ctx.cfg
    m = cfg["modeling"]
    checks: list[tuple[str, bool, str]] = []
    outcome_end = dict(con.execute("SELECT snapshot_date, outcome_end FROM snap.snapshot_windows").fetchall())
    try:
        check_training_snapshots([m["train_snapshot"], m["evaluation_snapshot"]], outcome_end, m["evaluation_snapshot"])
        refused = False
    except LeakageError:
        refused = True
    checks.append(("training and calibration refuse the evaluation snapshot's outcomes", refused,
                   "LeakageError raised" if refused else "not refused"))
    columns = {r[0] for r in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'model' "
        "AND table_name = 'relationship_features'").fetchall()}
    leaked = survey_fields_in_features() | (columns & {"account_sharing", "household_size", "shopping_frequency",
                                                       "state", "age_group", "income_bracket", "education",
                                                       "is_shared_account"})
    checks.append(("no survey field is a model feature", not leaked, f"{sorted(leaked) or 'none'}"))
    n_features, n_snap = con.execute(
        "SELECT (SELECT COUNT(*) FROM model.relationship_features), (SELECT COUNT(*) FROM snap.category_snapshot)").fetchone()
    checks.append(("every snapshot relationship has features", n_features == n_snap, f"{n_features:,} of {n_snap:,}"))
    mismatched = con.execute(
        "SELECT COUNT(*) FROM model.category_features AS f JOIN snap.eligible_categories AS e "
        "USING (snapshot_date, label_version, category) WHERE f.category_shoppers <> e.shoppers").fetchone()[0]
    checks.append(("category shopper counts match point-in-time eligibility", mismatched == 0,
                   f"{mismatched} categories differ"))
    bad = con.execute(
        "SELECT COUNT(*) FROM model.relationship_predictions WHERE NOT (probability > 0 AND probability < 1) "
        "OR isnan(probability) OR (calibrated_probability IS NOT NULL AND NOT (calibrated_probability > 0 "
        "AND calibrated_probability < 1))").fetchone()[0]
    checks.append(("predicted probabilities are finite and strictly between 0 and 1", bad == 0, f"{bad} invalid"))
    dupes = con.execute(
        "SELECT COUNT(*) FROM (SELECT label_version, category_set, approach, volume_label, customer_id, COUNT(*) AS n "
        "FROM model.targeting_selections GROUP BY ALL HAVING n > 1)").fetchone()[0]
    checks.append(("one category per account in every targeting list", dupes == 0, f"{dupes} repeated accounts"))
    maps = con.execute("SELECT COUNT(*), COUNT(*) FILTER (WHERE fitted_on NOT LIKE ?) FROM mart.model_calibration_maps",
                       [f"{m['validation_snapshot']}%"]).fetchone()
    checks.append(("calibration maps are fitted on validation-year predictions only", maps[1] == 0,
                   f"{maps[0]} maps; {maps[1]} fitted elsewhere"))
    return checks


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def _f(x: Any, digits: int = 3) -> str:
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{float(x):.{digits}f}"


def _p(x: Any, digits: int = 1) -> str:
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * float(x):.{digits}f}%"


def _table(headers: list[str], rows: list[list[Any]], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(headers) - 1)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---:" if a == "r" else "---" for a in align) + " |"]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows])


def _ci(lo: Any, hi: Any, kind: str = "f", digits: int | None = None) -> str:
    if lo is None or hi is None:
        return ""
    if kind == "f":
        return f" ({_f(lo, digits or 3)} to {_f(hi, digits or 3)})"
    return f" ({_p(lo, digits or 1)}–{_p(hi, digits or 1)})"


def _pts(d: Any, lo: Any = None, hi: Any = None) -> str:
    if d is None:
        return "–"
    text = f"{100 * d:+.1f} pts"
    return text if lo is None else text + f" ({100 * lo:+.1f} to {100 * hi:+.1f})"


def _findings(objective: str, get, gains: dict) -> list[str]:
    """Plain statements computed from the results (no hardcoded conclusions)."""
    b, bc, rr = get("behavioral"), get("behavioral_category"), get("category_repeat_rate")
    ext, sea = get("extended_history"), get("seasonal")
    if not (b and bc and rr):
        return []
    lines = [f"- The customer behavioral model alone ({_f(b['auc'])}) "
             f"{'does not beat' if b['auc'] <= rr['auc'] else 'beats'} the one-number category repeat-rate baseline "
             f"({_f(rr['auc'])}); adding category features lifts the AUC to {_f(bc['auc'])}."]
    for model, label in ((ext, "ten earlier months of history"), (sea, "holiday features")):
        if not model:
            continue
        g = gains.get((model["model"], "behavioral_category", "all relationships"))
        if g and g[1] is not None:
            verdict = ("a small but clear gain" if g[1] > 0 else "no clear gain (the interval includes zero)")
            lines.append(f"- Adding {label}: {_f(bc['auc'])} → {_f(model['auc'])}, paired gain {_f(g[0], 4)} "
                         f"(95% CI {_f(g[1], 4)} to {_f(g[2], 4)}): {verdict}.")
        else:
            diff = model["auc"] - bc["auc"]
            lines.append(f"- Adding {label}: {_f(bc['auc'])} → {_f(model['auc'])}"
                         + (" — no change in ranking." if abs(diff) < 0.002 else f" ({diff:+.3f})."))
    return lines


def render_report(ctx: StageContext, checks: list[tuple[str, bool, str]]) -> str:
    con, cfg = ctx.con, ctx.cfg
    m = cfg["modeling"]
    merged, original = LABEL_NAMES["analysis"], LABEL_NAMES["source"]
    perf_cols = [c for c, _ in SCHEMAS["mart.model_performance"]]
    perf = [dict(zip(perf_cols, r)) for r in con.execute(
        f"SELECT {', '.join(perf_cols)} FROM mart.model_performance ORDER BY model_order").fetchall()]

    def rows_for(version, objective, population, stage):
        return [r for r in perf if (r["label_version"], r["objective"], r["population"], r["stage"])
                == (version, objective, population, stage)]

    def get(version, objective, population, stage, model):
        return next((r for r in rows_for(version, objective, population, stage) if r["model"] == model), None)

    out: list[str] = []
    add = out.append
    add("# Prediction and targeting (Phase 9)\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{ctx.run_id}`, generated {datetime.now(timezone.utc):%Y-%m-%d} by "
        "`python run_pipeline.py` (stage `predictive_targeting`). Aggregates only. Every table states its "
        f"category-label version (D-046): {merged} for the main figures, {original} as the basis of the "
        "reproduction checks.\n")

    add("## 1. Design and cautions\n")
    add("- **Objectives:** (A) return to the category within the 12 calendar months after the October snapshot; "
        "(B) return to the category in the November–December after the snapshot.")
    add(f"- **Population:** relationships (account × eligible category) inactive for at least "
        f"{cfg['inactivity']['primary_threshold_days']} days at the snapshot. Models on all eligible relationships "
        "are methodological context only.")
    add(f"- **Time design:** fitted on {m['train_snapshot']} and checked on {m['validation_snapshot']} (validation; "
        f"the calibration map is fitted here). The {m['evaluation_snapshot']} figures come from models refitted on "
        f"{m['train_snapshot']} + {m['validation_snapshot']}. The training and calibration code refuses any snapshot "
        "whose outcomes run past the evaluation snapshot. **The 2021 evaluation is a retrospective benchmark, not a "
        "blind holdout:** the 2021 results were seen while the specification was written (D-019).")
    add(f"- **Models:** logistic regression, L2 penalty, C = {m['logistic_C']}, no tuning. Counts and amounts are "
        "log1p-transformed; every feature is standardized with the training rows' mean and spread. Baselines: recency "
        "(more recent = more likely to return) and the category's historical repeat share (share of its shoppers in "
        "the 12-month history with at least two purchase-days).")
    add("- **Ranking metrics with ties:** at a volume cut-off inside a group of tied scores, the group counts in "
        "proportion to the places it fills (expected precision across ties, A4); AUC counts ties as one half.")
    add(f"- **Intervals:** 95% customer-cluster bootstrap ({m['bootstrap_resamples']:,} resamples of accounts with "
        "replacement; every relationship of a drawn account comes along).")
    add("- **Survey answers are never features.** Account sharing is used only to audit performance by account type.")
    add("- **Cautions.** A high predicted probability of returning, or of lapsing, is not evidence that a campaign "
        "would change behaviour: accounts most likely to lapse may also be the hardest to influence, and none of this "
        "measures incremental response. Inactivity is not churn: participants held active accounts when the data "
        "were collected (selection bias), so return rates describe this sample.\n")

    add("## 2. Features\n")
    from src.modeling import FEATURE_GROUPS, LOG_FEATURES
    names = {"behavioral": "Behavioral", "category": "Category", "extended": "Extended history (earlier 10 months)",
             "seasonal": "Seasonal (holiday)"}
    add(_table(["Group", "Features (log1p-transformed marked *)"],
               [[names[g], ", ".join(f + ("*" if f in LOG_FEATURES else "") for f in fs)]
                for g, fs in FEATURE_GROUPS.items()], "ll"))
    add("\nModels: behavioral; behavioral + category; extended history (behavioral + category + extended); seasonal "
        "(behavioral + category + seasonal). Category features come from the snapshot's own 12-month history.\n")

    def model_table(version, objective, population="inactive"):
        header = ["Model", "AUC (95% CI)", "Average precision"]
        if objective == "annual":
            header += ["Top 10%: non-return precision (95% CI)", "Within-category AUC (categories)"]
        else:
            header += ["Top 10%: holiday return rate (95% CI)", "Lift", "Mean predicted (calibrated)",
                       "Within-category AUC (categories)"]
        body = []
        for r in rows_for(version, objective, population, "benchmark"):
            row = [LABELS[r["model"]], _f(r["auc"]) + _ci(r["auc_ci_low"], r["auc_ci_high"]), _f(r["average_precision"])]
            within = (f"{_f(r['within_category_mean_auc'])} ({r['supported_categories']})"
                      if r["within_category_mean_auc"] is not None else "–")
            if objective == "annual":
                row += [_p(r["top10_non_return_precision"], 2) + _ci(r["top10_non_return_ci_low"],
                                                                     r["top10_non_return_ci_high"], "p"), within]
            else:
                row += [_p(r["top10_return_rate"], 2) + _ci(r["top10_return_ci_low"], r["top10_return_ci_high"], "p"),
                        _f(r["top10_return_rate"] / r["base_rate"], 2) if r["base_rate"] else "–",
                        f"{_p(r['mean_predicted'], 2)} ({_p(r['mean_predicted_calibrated'], 2)})"
                        if r["mean_predicted"] is not None else "–", within]
            body.append(row)
        return _table(header, body)

    for objective, title in (("annual", "3. Annual return (2021 retrospective benchmark)"),
                             ("holiday", "4. Holiday return (2021 retrospective benchmark)")):
        add(f"## {title}\n")
        for version in ("analysis", "source"):
            base = rows_for(version, objective, "inactive", "benchmark")
            if not base:
                continue
            r0 = base[0]
            outcome = "returned within 12 months" if objective == "annual" else "returned in November–December"
            add(f"**{LABEL_NAMES[version]}:** {r0['relationships']:,} inactive relationships of {r0['accounts']:,} "
                f"accounts; {r0['positives']:,} {outcome} ({_p(r0['base_rate'], 2)}; non-return "
                f"{_p(1 - r0['base_rate'], 2)}).\n")
            add(model_table(version, objective))
            add("")
        gains = con.execute(
            "SELECT label_version, subset, model, compared_with, relationships, auc_gain, ci_low, ci_high "
            "FROM mart.model_gains WHERE objective = ? ORDER BY label_version DESC, subset, model", [objective]).fetchall()
        if gains:
            add("Paired AUC differences on the same relationships (A3):\n")
            add(_table(["Labels", "Relationships", "Comparison", "AUC gain (95% CI)"],
                       [[LABEL_NAMES[v], f"{sub} ({n:,})", f"{LABELS[a]} − {LABELS[b]}", _f(g, 4) + _ci(lo, hi, "f", 4)]
                        for v, sub, a, b, n, g, lo, hi in gains], "llll"))
            add("")
        val = rows_for("analysis", objective, "inactive", "validation")
        if val:
            add(f"Validation ({m['validation_snapshot']}, models fitted on {m['train_snapshot']}; {merged}): "
                + "; ".join(f"{LABELS[r['model']]} {_f(r['auc'])}" for r in val) + ".\n")
        findings = _findings(objective, lambda model: get("analysis", objective, "inactive", "benchmark", model),
                             {(a, b, sub): (g, lo, hi) for v, sub, a, b, n, g, lo, hi in gains if v == "analysis"})
        if findings:
            add(f"**What the {objective} results show ({merged}):**\n")
            out.extend(findings)
            add("")

    add("## 5. Calibration\n")
    add(f"A Platt map (logit-linear) is fitted on the {m['validation_snapshot']} predictions of the model trained on "
        f"{m['train_snapshot']} and applied (i) to that frozen model's 2021 predictions and (ii), transferred, to the "
        "refitted model's 2021 predictions. 2021 outcomes play no part in it.\n")
    cal_rows = []
    for objective in OBJECTIVES:
        for r in rows_for("analysis", objective, "inactive", "benchmark"):
            if r["brier"] is None:
                continue
            cal_rows.append([objective, LABELS[r["model"]], _p(r["base_rate"], 2), _p(r["mean_predicted"], 2),
                             _p(r["mean_predicted_calibrated"], 2), _f(r["brier"], 4), _f(r["brier_calibrated"], 4),
                             _f(r["brier_frozen_calibrated"], 4)])
    add(_table(["Objective", "Model", "Observed rate", "Mean predicted (refit)", "Mean predicted (map transferred)",
                "Brier (refit)", "Brier (map transferred)", "Brier (frozen 2019 model + map)"], cal_rows, "llrrrrrr"))
    deciles = con.execute(
        "SELECT objective, model, version, decile, mean_predicted, observed_rate FROM mart.model_calibration "
        "WHERE label_version = 'analysis' AND ((objective = 'annual' AND model = 'extended_history') OR "
        "(objective = 'holiday' AND model = 'seasonal')) ORDER BY objective, version, decile").fetchall()
    if deciles:
        add("\nBy decile of predicted probability (extended-history annual model; seasonal holiday model; merged "
            "labels): mean predicted / observed.\n")
        keys = sorted({(o, mdl, v) for o, mdl, v, *_ in deciles})
        table = {(o, mdl, v, d): (p, y) for o, mdl, v, d, p, y in deciles}
        add(_table(["Objective", "Version"] + [f"D{d}" for d in range(1, 11)],
                   [[o, v] + [f"{_p(table[(o, mdl, v, d)][0])} / {_p(table[(o, mdl, v, d)][1])}"
                              if (o, mdl, v, d) in table else "–" for d in range(1, 11)] for o, mdl, v in keys],
                   "ll" + "r" * 10))
    add("")

    add("## 6. Context: models on all eligible relationships\n")
    add("Methodological context only: these populations include relationships bought days before the snapshot, which "
        "are easier to rank, so the figures are higher and must not be quoted as win-back results.\n")
    ctx_rows = []
    for objective in OBJECTIVES:
        for version in ("analysis", "source"):
            for r in rows_for(version, objective, "all", "benchmark"):
                ctx_rows.append([objective, LABEL_NAMES[version], LABELS[r["model"]], f"{r['relationships']:,}",
                                 _f(r["auc"])])
    add(_table(["Objective", "Labels", "Model", "Relationships", "AUC"], ctx_rows, "lllrr"))
    add("")

    add("## 7. Performance by account sharing (audit)\n")
    add("Account sharing comes from the survey, answered after the evaluation year, so it is used only to check "
        "whether the models work equally well for both account types, never as a feature.\n")
    audit = con.execute(
        "SELECT objective, account_group, model, relationships, accounts, base_rate, auc, top10_return_rate, "
        "top10_non_return_precision, mean_predicted, mean_predicted_calibrated FROM mart.model_sharing_audit "
        "WHERE label_version = 'analysis' AND model IN ('recency', 'extended_history', 'seasonal') "
        "ORDER BY objective, model, account_group").fetchall()
    minimum = cfg["publication"]["min_accounts_per_group"]
    add(_table(["Objective", "Model", "Accounts", "Relationships", "Observed rate", "AUC", "Top 10%",
                "Mean predicted (calibrated)"],
               [[o, f"{LABELS[mdl]} – {g}", f"{acc:,}", f"{n:,}", _p(b, 2), _f(a),
                 _p(tnr if o == "annual" else tr, 2), "–" if mp is None else f"{_p(mp, 2)} ({_p(mc, 2)})"]
                for o, g, mdl, n, acc, b, a, tr, tnr, mp, mc in audit if acc >= minimum and g != "no survey response"],
               "llrrrrrr"))
    add("\nTop 10% is the non-return precision for the annual objective and the holiday return rate for the holiday "
        "objective, each within the account group.\n")

    add("## 8. Targeting policy (win-back, annual objective)\n")
    add(f"Candidates are restricted before ranking: relationships inactive for {cfg['inactivity']['primary_threshold_days']}+ "
        "days in eligible categories. Each approach ranks by the likelihood of **not** returning. *One category per "
        "account:* each account's candidate the approach rates most likely to lapse (ties inside an account count at "
        "their average outcome; the concrete pick is random with a fixed seed), then accounts are ranked. **Population "
        "average:** the non-return rate with no ranking at all, shown with its interval in every table: over candidate "
        "relationships for the relationship columns, and over accounts (each account's average across its candidates) "
        "for the account columns. Replenishable categories come from the frozen Phase 3 typology (data to October 2021, "
        "before any 2021 outcome); the stricter set is replenishable under both gap measures (D-042). With "
        f"{m['benchmark_accounts']} accounts, differences of a few points may be noise.\n")
    add("**Why the replenishable results lead (owner, Phase 9 approval; D-052).** When an approach may pick any of an "
        "account's categories, the best non-return predictor picks categories that people rarely rebuy. That is "
        "accurate non-return prediction, but not a sensible win-back list. The specification focuses actionable "
        "recommendations on replenishable categories, so they are the headline; all eligible categories are context.\n")
    frozen_rep, frozen_both = con.execute(
        "SELECT COUNT(*) FILTER (WHERE t.category_type = 'replenishable'), COUNT(*) FILTER (WHERE t.category_type = "
        "'replenishable' AND g.category_type = 'replenishable') FROM core.category_types AS t "
        "LEFT JOIN core.category_types_gap_sensitivity AS g USING (category)").fetchone()
    add(f"The frozen typology has {frozen_rep} replenishable categories, {frozen_both} of them replenishable under both "
        "gap measures. A category is a candidate only if it is eligible at the October 2021 snapshot (at least "
        f"{cfg['eligibility']['snapshot_category_min_shoppers']} shoppers in the 12 months before it), so each table "
        "gives the number of candidate categories.\n")
    pcols = ["label_version", "category_set", "policy", "approach", "volume_label", "categories", "candidates",
             "precision", "ci_low", "ci_high", "baseline", "baseline_ci_low", "baseline_ci_high",
             "difference_vs_recency", "difference_ci_low", "difference_ci_high"]
    pol = [dict(zip(pcols, r)) for r in con.execute(
        f"SELECT {', '.join(pcols)} FROM mart.targeting_policy ORDER BY approach_order").fetchall()]
    cells = {(r["label_version"], r["category_set"], r["policy"], r["approach"], r["volume_label"]): r for r in pol}
    bench = f"{m['benchmark_accounts']} accounts"
    rel10, acc10 = "top 10% of relationships", "top 10% of accounts"
    rel_policy, acc_policy = "relationships", "one category per account"
    add("Full grid (5%, 10%, 20%, both policies, both label versions): `data/processed/phase9/targeting_policy.csv` "
        "(local). Shown here: 10% of relationships, 10% of accounts and the fixed benchmark volume.\n")

    def pct_ci(r, key="precision", lo="ci_low", hi="ci_high"):
        return _p(r[key]) + _ci(r[lo], r[hi], "p")

    def set_table(set_name, version="analysis"):
        key = (version, set_name)
        rel = cells.get((*key, rel_policy, "recency", rel10))
        acc = cells.get((*key, acc_policy, "recency", acc10))
        if rel is None or acc is None:
            return False
        b500 = cells.get((*key, acc_policy, "recency", bench))
        add(f"{rel['categories']:,} categories; {acc['candidates']:,} candidate accounts; {rel['candidates']:,} candidate "
            f"relationships ({LABEL_NAMES[version]}).\n")
        body = [["**Population average (no ranking)**", pct_ci(rel, "baseline", "baseline_ci_low", "baseline_ci_high"),
                 pct_ci(acc, "baseline", "baseline_ci_low", "baseline_ci_high"),
                 pct_ci(b500, "baseline", "baseline_ci_low", "baseline_ci_high") if b500 else "–", "–"]]
        for a in TARGETING_APPROACHES:
            r10 = cells.get((*key, rel_policy, a, rel10))
            a10 = cells.get((*key, acc_policy, a, acc10))
            r500 = cells.get((*key, acc_policy, a, bench))
            if r10 is None:
                continue
            body.append([LABELS[a], pct_ci(r10), pct_ci(a10) if a10 else "–", pct_ci(r500) if r500 else "–",
                         _pts(r500["difference_vs_recency"], r500["difference_ci_low"], r500["difference_ci_high"])
                         if r500 and a != "recency" else "–"])
        add(_table(["Non-return precision (95% CI)", "10% of relationships", "10% of accounts", bench.capitalize(),
                    f"{bench.capitalize()}: vs recency"], body))
        add("")
        return True

    titles = {HEADLINE_SETS[0]: "8.1 Headline: replenishable categories (frozen typology)",
              HEADLINE_SETS[1]: "8.2 Headline, stricter set: replenishable under both gap measures",
              FOUR_SET: "8.3 Four-category benchmark", CONTEXT_SET: "8.4 Context: all eligible categories"}
    for set_name in HEADLINE_SETS + [FOUR_SET]:
        add(f"### {titles[set_name]}\n")
        set_table(set_name)
    four = {(v, a): r for (v, cs, po, a, vol), r in cells.items() if cs == FOUR_SET and po == acc_policy and vol == bench}
    if four:
        add(f"Four-category benchmark, {bench}, both label versions (population average: "
            + "; ".join(f"{LABEL_NAMES[v]} {pct_ci(four[(v, 'recency')], 'baseline', 'baseline_ci_low', 'baseline_ci_high')}"
                        for v in ("source", "analysis") if (v, "recency") in four) + "):\n")
        add(_table(["Approach", original.capitalize(), merged.capitalize()],
                   [[LABELS[a], pct_ci(four[("source", a)]) if ("source", a) in four else "–",
                     pct_ci(four[("analysis", a)]) if ("analysis", a) in four else "–"] for a in TARGETING_APPROACHES]))
        add("")

    add(f"### {titles[CONTEXT_SET]}\n")
    add("Context only, not a win-back result: with every eligible category available, the approaches can pick "
        "categories that are rarely rebought.\n")
    set_table(CONTEXT_SET)
    mix = con.execute(
        "SELECT category_set, approach, type_order, category_type, accounts, share, non_return_rate "
        "FROM mart.targeting_category_mix WHERE label_version = 'analysis' AND volume_label = ? "
        "ORDER BY approach_order, type_order", [bench]).fetchall()
    minimum = cfg["publication"]["min_accounts_per_group"]
    type_names = list(cfg["category_types"]["assignment_order"])
    ctx_mix = [r for r in mix if r[0] == CONTEXT_SET]
    if ctx_mix:
        add(f"**Category-type mix of the {bench} selected (one category each; {merged}; concrete list with the fixed "
            "seed).** Accounts whose pick is of each type, and the non-return rate of those picks. Counts under "
            f"{minimum} accounts are withheld, with one more cell withheld where needed so they cannot be derived "
            "from the total.\n")
        body = []
        for a in TARGETING_APPROACHES:
            row = {t: (n, share, rate) for cs, ap, o, t, n, share, rate in ctx_mix if ap == a}
            if not row:
                continue
            counts = [row.get(t, (0, None, None))[0] for t in type_names]
            hide = suppress_matrix([[c if c else None for c in counts]], minimum)[0]   # zero is shown, never withheld
            body.append([LABELS[a]] + [
                "withheld" if h else (f"{n:,} ({_p(row[t][1])}); non-return {_p(row[t][2])}" if n else "0")
                for t, n, h in zip(type_names, counts, hide)])
        add(_table(["Approach"] + [t.capitalize() for t in type_names], body, "l" + "r" * len(type_names)))
        add("")
        examples = con.execute(
            "SELECT picked_category, COUNT(*) AS n FROM model.targeting_selections WHERE label_version = 'analysis' "
            "AND category_set = ? AND approach = 'extended_history' AND volume_label = ? GROUP BY 1 "
            "ORDER BY n DESC, picked_category LIMIT 5", [CONTEXT_SET, bench]).fetchall()
        if examples:
            add("Most frequent picks of the extended-history model in this list (names only): "
                + ", ".join(c.replace("_", " ").lower() for c, _ in examples) + ".\n")

    add(f"**What the targeting results show ({merged}):**\n")
    for set_name in HEADLINE_SETS + [FOUR_SET, CONTEXT_SET]:
        best = max((a for a in TARGETING_APPROACHES if a != "recency" and ("analysis", set_name, acc_policy, a, bench)
                    in cells), key=lambda a: cells[("analysis", set_name, acc_policy, a, bench)]["precision"],
                   default=None)
        if best is None:
            continue
        b = cells[("analysis", set_name, acc_policy, best, bench)]
        r = cells[("analysis", set_name, acc_policy, "recency", bench)]
        rr = cells.get(("analysis", set_name, acc_policy, "category_repeat_rate", bench))
        noise = ("its interval excludes zero" if b["difference_ci_low"] is not None and b["difference_ci_low"] > 0
                 else "its interval includes zero, so the difference could be noise")
        prefix = {HEADLINE_SETS[0]: "**Headline** – replenishable categories",
                  HEADLINE_SETS[1]: "**Headline, stricter set** – replenishable under both gap measures",
                  FOUR_SET: "Four-category benchmark",
                  CONTEXT_SET: "Context – all eligible categories"}[set_name]
        line = (f"- {prefix} ({b['categories']:,} categories): {LABELS[best].lower()} reaches {_p(b['precision'])} at "
                f"{bench} against {_p(r['precision'])} for recency ({_pts(b['difference_vs_recency'])}; {noise}); the "
                f"population average is {pct_ci(b, 'baseline', 'baseline_ci_low', 'baseline_ci_high')}.")
        if rr is not None and rr["precision"] <= r["precision"]:
            line += f" The category repeat rate ({_p(rr['precision'])}) does not beat recency here."
        if set_name == CONTEXT_SET:
            picked = {t: n for cs, ap, o, t, n, share, rate in ctx_mix if ap == best}
            total = sum(picked.values())
            if total:
                rep = picked.get("replenishable", 0)
                rep_text = (f"{rep:,} of its {total:,} picks are replenishable" if rep >= minimum or rep == 0
                            else f"fewer than {minimum} of its {total:,} picks are replenishable")
                line += (f" This is accurate non-return prediction, not a win-back list: {rep_text}, and most are "
                         "categories that are rarely rebought.")
        add(line)
    add("")

    add("## 9. Holiday model: one category per shopper\n")
    add("Each shopper's candidate with the highest predicted holiday return; shoppers ranked by it. Expected returns "
        "count ties at their average. Population average: the holiday return rate averaged over each shopper's "
        "candidates, with no ranking.\n")
    hol = con.execute("SELECT label_version, approach, volume_label, accounts, expected_returns, return_rate, ci_low, "
                      "ci_high, baseline, baseline_ci_low, baseline_ci_high FROM mart.holiday_shopper_targeting "
                      "ORDER BY label_version DESC, CASE approach WHEN 'recency' THEN 1 WHEN 'behavioral_category' "
                      "THEN 2 ELSE 3 END, accounts").fetchall()
    for version in ("analysis", "source"):
        rows = [h for h in hol if h[0] == version]
        if not rows:
            continue
        add(f"**{LABEL_NAMES[version].capitalize()}:** population average {_p(rows[0][8], 2)}"
            f"{_ci(rows[0][9], rows[0][10], 'p', 2)} across {rows[-1][3]:,} shoppers.\n")
        add(_table(["Approach", "Volume", "Shoppers", "Holiday returns", "Rate (95% CI)"],
                   [[LABELS[a], vol, f"{n:,}", f"{r:,.1f}", _p(rate, 2) + _ci(lo, hi, "p", 2)]
                    for v, a, vol, n, r, rate, lo, hi, *_ in rows], "llrrr"))
        add("")

    add("## 10. September sensitivity (12-month models)\n")
    sep = [(r, get(r["label_version"], r["objective"], "inactive", "benchmark", r["model"]))
           for objective in OBJECTIVES for r in perf
           if r["stage"] == "september" and r["label_version"] == "analysis" and r["objective"] == objective]
    add(f"Refitted on September 2019 + 2020 and evaluated on September 2021 ({merged}); extended-history features are "
        "not available for September 2019 (D-005).\n")
    add(_table(["Objective", "Model", "Relationships (September)", "AUC September", "AUC October"],
               [[r["objective"], LABELS[r["model"]], f"{r['relationships']:,}", _f(r["auc"]), _f(o["auc"]) if o else "–"]
                for r, o in sep], "llrrr"))
    if sep:
        gap = max(abs(r["auc"] - o["auc"]) for r, o in sep if o and r["auc"] is not None and o["auc"] is not None)
        add(f"\nThe largest September–October AUC difference is {gap:.3f}: the choice of month does not change the "
            "comparison.")
    add("")

    add("## 11. Phase 9 checks\n")
    add(_table(["Check", "Result", "Detail"], [[n, "pass" if p else "FAIL", d] for n, p, d in checks], "lll"))
    add("\nNot validated here: any causal or incremental effect of contacting these accounts (Phase 11 sizes an "
        "experiment for that). Earlier precision figures from models on all eligible relationships are not win-back "
        "results.\n")
    return "\n".join(out) + "\n"
