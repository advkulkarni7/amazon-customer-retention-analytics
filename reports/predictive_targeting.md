# Prediction and targeting (Phase 9)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `fbf5a26b53f5`, generated 2026-12-24 by `python run_pipeline.py` (stage `predictive_targeting`). Aggregates only. Every table states its category-label version (D-046): merged gift-card labels for the main figures, original labels as the basis of the reproduction checks.

## 1. Design and cautions

- **Objectives:** (A) return to the category within the 12 calendar months after the October snapshot; (B) return to the category in the November–December after the snapshot.
- **Population:** relationships (account × eligible category) inactive for at least 90 days at the snapshot. Models on all eligible relationships are methodological context only.
- **Time design:** fitted on 2019-10-31 and checked on 2020-10-31 (validation; the calibration map is fitted here). The 2021-10-31 figures come from models refitted on 2019-10-31 + 2020-10-31. The training and calibration code refuses any snapshot whose outcomes run past the evaluation snapshot. **The 2021 evaluation is a retrospective benchmark, not a blind holdout:** the 2021 results were seen while the specification was written (D-019).
- **Models:** logistic regression, L2 penalty, C = 1.0, no tuning. Counts and amounts are log1p-transformed; every feature is standardized with the training rows' mean and spread. Baselines: recency (more recent = more likely to return) and the category's historical repeat share (share of its shoppers in the 12-month history with at least two purchase-days).
- **Ranking metrics with ties:** at a volume cut-off inside a group of tied scores, the group counts in proportion to the places it fills (expected precision across ties, A4); AUC counts ties as one half.
- **Intervals:** 95% customer-cluster bootstrap (2,000 resamples of accounts with replacement; every relationship of a drawn account comes along).
- **Survey answers are never features.** Account sharing is used only to audit performance by account type.
- **Cautions.** A high predicted probability of returning, or of lapsing, is not evidence that a campaign would change behaviour: accounts most likely to lapse may also be the hardest to influence, and none of this measures incremental response. Inactivity is not churn: participants held active accounts when the data were collected (selection bias), so return rates describe this sample.

## 2. Features

| Group | Features (log1p-transformed marked *) |
| --- | --- |
| Behavioral | recency_days*, purchase_days_12m*, spending_12m*, account_recency_days*, customer_purchase_days_12m*, active_months_12m* |
| Category | category_shoppers*, category_avg_purchase_days*, category_repeat_share |
| Extended history (earlier 10 months) | earlier_purchase_days*, earlier_spending* |
| Seasonal (holiday) | holiday_purchase_days*, previous_holiday_purchase, holiday_only, category_holiday_share |

Models: behavioral; behavioral + category; extended history (behavioral + category + extended); seasonal (behavioral + category + seasonal). Category features come from the snapshot's own 12-month history.

## 3. Annual return (2021 retrospective benchmark)

**merged gift-card labels:** 136,948 inactive relationships of 4,713 accounts; 39,528 returned within 12 months (28.86%; non-return 71.14%).

| Model | AUC (95% CI) | Average precision | Top 10%: non-return precision (95% CI) | Within-category AUC (categories) |
| --- | ---: | ---: | ---: | ---: |
| Recency only | 0.560 (0.555 to 0.564) | 0.332 | 76.43% (75.6%–77.2%) | 0.555 (324) |
| Category repeat rate | 0.660 (0.656 to 0.664) | 0.417 | 88.84% (88.3%–89.5%) | – |
| Behavioral | 0.651 (0.646 to 0.656) | 0.452 | 84.54% (83.8%–85.3%) | 0.644 (324) |
| Behavioral + category | 0.719 (0.716 to 0.723) | 0.523 | 91.58% (91.1%–92.1%) | 0.647 (324) |
| Extended history | 0.729 (0.725 to 0.732) | 0.537 | 92.17% (91.7%–92.7%) | 0.662 (324) |
| Seasonal (behavioral + category + holiday) | 0.719 (0.715 to 0.723) | 0.523 | 91.65% (91.1%–92.2%) | 0.647 (324) |

**original labels:** 137,402 inactive relationships of 4,717 accounts; 39,527 returned within 12 months (28.77%; non-return 71.23%).

| Model | AUC (95% CI) | Average precision | Top 10%: non-return precision (95% CI) | Within-category AUC (categories) |
| --- | ---: | ---: | ---: | ---: |
| Recency only | 0.559 (0.555 to 0.563) | 0.330 | 76.43% (75.6%–77.3%) | 0.555 (325) |
| Category repeat rate | 0.657 (0.653 to 0.661) | 0.412 | 88.84% (88.2%–89.5%) | – |
| Behavioral | 0.650 (0.645 to 0.655) | 0.449 | 84.56% (83.9%–85.3%) | 0.644 (325) |
| Behavioral + category | 0.717 (0.713 to 0.721) | 0.517 | 91.53% (91.0%–92.0%) | 0.646 (325) |
| Extended history | 0.727 (0.723 to 0.730) | 0.531 | 92.13% (91.6%–92.6%) | 0.662 (325) |
| Seasonal (behavioral + category + holiday) | 0.717 (0.713 to 0.720) | 0.518 | 91.60% (91.0%–92.1%) | 0.646 (325) |

Paired AUC differences on the same relationships (A3):

| Labels | Relationships | Comparison | AUC gain (95% CI) |
| --- | --- | --- | --- |
| original labels | accounts without uncategorized earlier purchases (14,959) | Extended history − Behavioral + category | 0.0082 (0.0051 to 0.0114) |
| original labels | all relationships (137,402) | Extended history − Behavioral + category | 0.0097 (0.0085 to 0.0109) |
| merged gift-card labels | accounts without uncategorized earlier purchases (14,883) | Extended history − Behavioral + category | 0.0079 (0.0049 to 0.0109) |
| merged gift-card labels | all relationships (136,948) | Extended history − Behavioral + category | 0.0096 (0.0085 to 0.0108) |

Validation (2020-10-31, models fitted on 2019-10-31; merged gift-card labels): Recency only 0.555; Category repeat rate 0.651; Behavioral 0.643; Behavioral + category 0.710; Extended history 0.720; Seasonal (behavioral + category + holiday) 0.710.

**What the annual results show (merged gift-card labels):**

- The customer behavioral model alone (0.651) does not beat the one-number category repeat-rate baseline (0.660); adding category features lifts the AUC to 0.719.
- Adding ten earlier months of history: 0.719 → 0.729, paired gain 0.0096 (95% CI 0.0085 to 0.0108): a small but clear gain.
- Adding holiday features: 0.719 → 0.719 — no change in ranking.

## 4. Holiday return (2021 retrospective benchmark)

**merged gift-card labels:** 136,948 inactive relationships of 4,713 accounts; 12,267 returned in November–December (8.96%; non-return 91.04%).

| Model | AUC (95% CI) | Average precision | Top 10%: holiday return rate (95% CI) | Lift | Mean predicted (calibrated) | Within-category AUC (categories) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recency only | 0.541 (0.535 to 0.547) | 0.104 | 11.79% (11.1%–12.5%) | 1.32 | – | 0.542 (103) |
| Category repeat rate | 0.656 (0.651 to 0.662) | 0.151 | 17.39% (16.7%–18.2%) | 1.94 | – | – |
| Behavioral | 0.653 (0.647 to 0.660) | 0.178 | 22.53% (21.6%–23.5%) | 2.51 | 10.42% (9.19%) | 0.642 (103) |
| Behavioral + category | 0.713 (0.707 to 0.718) | 0.213 | 25.32% (24.4%–26.2%) | 2.83 | 11.36% (9.09%) | 0.645 (103) |
| Extended history | 0.720 (0.715 to 0.725) | 0.221 | 26.08% (25.1%–27.0%) | 2.91 | 11.40% (9.37%) | 0.660 (103) |
| Seasonal (behavioral + category + holiday) | 0.725 (0.719 to 0.730) | 0.227 | 26.71% (25.8%–27.7%) | 2.98 | 11.44% (10.28%) | 0.647 (103) |

**original labels:** 137,402 inactive relationships of 4,717 accounts; 12,260 returned in November–December (8.92%; non-return 91.08%).

| Model | AUC (95% CI) | Average precision | Top 10%: holiday return rate (95% CI) | Lift | Mean predicted (calibrated) | Within-category AUC (categories) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recency only | 0.540 (0.534 to 0.547) | 0.103 | 11.73% (11.1%–12.4%) | 1.31 | – | 0.542 (105) |
| Category repeat rate | 0.653 (0.647 to 0.659) | 0.148 | 16.68% (15.9%–17.4%) | 1.87 | – | – |
| Behavioral | 0.652 (0.646 to 0.659) | 0.175 | 22.20% (21.4%–23.2%) | 2.49 | 10.40% (9.18%) | 0.641 (105) |
| Behavioral + category | 0.709 (0.704 to 0.714) | 0.208 | 24.73% (23.8%–25.6%) | 2.77 | 11.31% (9.10%) | 0.644 (105) |
| Extended history | 0.717 (0.712 to 0.722) | 0.215 | 25.55% (24.7%–26.5%) | 2.86 | 11.37% (9.40%) | 0.658 (105) |
| Seasonal (behavioral + category + holiday) | 0.722 (0.716 to 0.727) | 0.222 | 26.19% (25.2%–27.1%) | 2.94 | 11.40% (10.29%) | 0.646 (105) |

Paired AUC differences on the same relationships (A3):

| Labels | Relationships | Comparison | AUC gain (95% CI) |
| --- | --- | --- | --- |
| original labels | accounts without uncategorized earlier purchases (14,959) | Extended history − Behavioral + category | 0.0036 (-0.0000 to 0.0076) |
| original labels | accounts without uncategorized earlier purchases (14,959) | Seasonal (behavioral + category + holiday) − Behavioral + category | 0.0197 (0.0125 to 0.0269) |
| original labels | all relationships (137,402) | Extended history − Behavioral + category | 0.0079 (0.0064 to 0.0093) |
| original labels | all relationships (137,402) | Seasonal (behavioral + category + holiday) − Behavioral + category | 0.0124 (0.0103 to 0.0145) |
| merged gift-card labels | accounts without uncategorized earlier purchases (14,883) | Extended history − Behavioral + category | 0.0035 (-0.0001 to 0.0071) |
| merged gift-card labels | accounts without uncategorized earlier purchases (14,883) | Seasonal (behavioral + category + holiday) − Behavioral + category | 0.0188 (0.0116 to 0.0255) |
| merged gift-card labels | all relationships (136,948) | Extended history − Behavioral + category | 0.0079 (0.0065 to 0.0094) |
| merged gift-card labels | all relationships (136,948) | Seasonal (behavioral + category + holiday) − Behavioral + category | 0.0122 (0.0102 to 0.0141) |

Validation (2020-10-31, models fitted on 2019-10-31; merged gift-card labels): Recency only 0.535; Category repeat rate 0.655; Behavioral 0.640; Behavioral + category 0.705; Extended history 0.711; Seasonal (behavioral + category + holiday) 0.716.

**What the holiday results show (merged gift-card labels):**

- The customer behavioral model alone (0.653) does not beat the one-number category repeat-rate baseline (0.656); adding category features lifts the AUC to 0.713.
- Adding ten earlier months of history: 0.713 → 0.720, paired gain 0.0079 (95% CI 0.0065 to 0.0094): a small but clear gain.
- Adding holiday features: 0.713 → 0.725, paired gain 0.0122 (95% CI 0.0102 to 0.0141): a small but clear gain.

## 5. Calibration

A Platt map (logit-linear) is fitted on the 2020-10-31 predictions of the model trained on 2019-10-31 and applied (i) to that frozen model's 2021 predictions and (ii), transferred, to the refitted model's 2021 predictions. 2021 outcomes play no part in it.

| Objective | Model | Observed rate | Mean predicted (refit) | Mean predicted (map transferred) | Brier (refit) | Brier (map transferred) | Brier (frozen 2019 model + map) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| annual | Behavioral | 28.86% | 32.69% | 29.47% | 0.1923 | 0.1910 | 0.1916 |
| annual | Behavioral + category | 28.86% | 34.93% | 29.28% | 0.1820 | 0.1783 | 0.1802 |
| annual | Extended history | 28.86% | 35.04% | 30.08% | 0.1796 | 0.1759 | 0.1780 |
| annual | Seasonal (behavioral + category + holiday) | 28.86% | 35.00% | 29.47% | 0.1822 | 0.1783 | 0.1802 |
| holiday | Behavioral | 8.96% | 10.42% | 9.19% | 0.0790 | 0.0787 | 0.0789 |
| holiday | Behavioral + category | 8.96% | 11.36% | 9.09% | 0.0775 | 0.0767 | 0.0771 |
| holiday | Extended history | 8.96% | 11.40% | 9.37% | 0.0772 | 0.0764 | 0.0769 |
| holiday | Seasonal (behavioral + category + holiday) | 8.96% | 11.44% | 10.28% | 0.0768 | 0.0762 | 0.0766 |

By decile of predicted probability (extended-history annual model; seasonal holiday model; merged labels): mean predicted / observed.

| Objective | Version | D1 | D2 | D3 | D4 | D5 | D6 | D7 | D8 | D9 | D10 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| annual | frozen 2019 model, 2020 map | 10.4% / 7.8% | 15.5% / 12.1% | 19.2% / 16.3% | 22.9% / 19.4% | 26.9% / 22.9% | 31.4% / 27.0% | 36.8% / 31.5% | 43.6% / 37.7% | 53.3% / 48.2% | 72.0% / 65.9% |
| annual | refit, 2020 map transferred | 9.3% / 7.8% | 13.6% / 12.0% | 16.8% / 16.3% | 20.1% / 19.1% | 23.6% / 22.7% | 27.7% / 26.8% | 32.7% / 31.8% | 39.2% / 38.1% | 48.9% / 47.9% | 68.8% / 66.2% |
| annual | refit, uncalibrated | 11.9% / 7.8% | 17.1% / 12.0% | 21.0% / 16.3% | 24.8% / 19.1% | 28.8% / 22.7% | 33.3% / 26.8% | 38.8% / 31.8% | 45.6% / 38.1% | 55.4% / 47.9% | 73.8% / 66.2% |
| holiday | frozen 2019 model, 2020 map | 2.8% / 1.9% | 4.2% / 3.0% | 5.3% / 3.9% | 6.4% / 4.8% | 7.7% / 6.2% | 9.3% / 7.4% | 11.3% / 9.2% | 14.0% / 11.5% | 18.3% / 15.1% | 31.1% / 26.6% |
| holiday | refit, 2020 map transferred | 2.6% / 1.9% | 3.9% / 2.9% | 4.9% / 4.0% | 6.0% / 4.8% | 7.2% / 6.1% | 8.6% / 7.5% | 10.5% / 9.2% | 13.0% / 11.4% | 17.0% / 15.0% | 29.1% / 26.7% |
| holiday | refit, uncalibrated | 2.9% / 1.9% | 4.3% / 2.9% | 5.5% / 4.0% | 6.6% / 4.8% | 8.0% / 6.1% | 9.6% / 7.5% | 11.7% / 9.2% | 14.5% / 11.4% | 19.0% / 15.0% | 32.2% / 26.7% |

## 6. Context: models on all eligible relationships

Methodological context only: these populations include relationships bought days before the snapshot, which are easier to rank, so the figures are higher and must not be quoted as win-back results.

| Objective | Labels | Model | Relationships | AUC |
| --- | --- | --- | ---: | ---: |
| annual | merged gift-card labels | Recency only | 198,782 | 0.612 |
| annual | merged gift-card labels | Category repeat rate | 198,782 | 0.686 |
| annual | merged gift-card labels | Behavioral | 198,782 | 0.700 |
| annual | merged gift-card labels | Behavioral + category | 198,782 | 0.753 |
| annual | merged gift-card labels | Extended history | 198,782 | 0.761 |
| annual | merged gift-card labels | Seasonal (behavioral + category + holiday) | 198,782 | 0.753 |
| annual | original labels | Recency only | 199,340 | 0.612 |
| annual | original labels | Category repeat rate | 199,340 | 0.683 |
| annual | original labels | Behavioral | 199,340 | 0.699 |
| annual | original labels | Behavioral + category | 199,340 | 0.751 |
| annual | original labels | Extended history | 199,340 | 0.759 |
| annual | original labels | Seasonal (behavioral + category + holiday) | 199,340 | 0.750 |
| holiday | merged gift-card labels | Recency only | 198,782 | 0.632 |
| holiday | merged gift-card labels | Category repeat rate | 198,782 | 0.698 |
| holiday | merged gift-card labels | Behavioral | 198,782 | 0.723 |
| holiday | merged gift-card labels | Behavioral + category | 198,782 | 0.762 |
| holiday | merged gift-card labels | Extended history | 198,782 | 0.767 |
| holiday | merged gift-card labels | Seasonal (behavioral + category + holiday) | 198,782 | 0.769 |
| holiday | original labels | Recency only | 199,340 | 0.632 |
| holiday | original labels | Category repeat rate | 199,340 | 0.694 |
| holiday | original labels | Behavioral | 199,340 | 0.721 |
| holiday | original labels | Behavioral + category | 199,340 | 0.760 |
| holiday | original labels | Extended history | 199,340 | 0.764 |
| holiday | original labels | Seasonal (behavioral + category + holiday) | 199,340 | 0.766 |

## 7. Performance by account sharing (audit)

Account sharing comes from the survey, answered after the evaluation year, so it is used only to check whether the models work equally well for both account types, never as a feature.

| Objective | Model | Accounts | Relationships | Observed rate | AUC | Top 10% | Mean predicted (calibrated) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| annual | Extended history – individual | 3,277 | 76,546 | 26.56% | 0.726 | 93.09% | 33.32% (28.48%) |
| annual | Extended history – shared | 1,436 | 60,402 | 31.78% | 0.728 | 90.76% | 37.21% (32.11%) |
| annual | Recency only – individual | 3,277 | 76,546 | 26.56% | 0.558 | 78.34% | – |
| annual | Recency only – shared | 1,436 | 60,402 | 31.78% | 0.562 | 74.13% | – |
| annual | Seasonal (behavioral + category + holiday) – individual | 3,277 | 76,546 | 26.56% | 0.716 | 92.58% | 33.33% (27.96%) |
| annual | Seasonal (behavioral + category + holiday) – shared | 1,436 | 60,402 | 31.78% | 0.719 | 90.07% | 37.13% (31.37%) |
| holiday | Extended history – individual | 3,277 | 76,546 | 8.24% | 0.722 | 24.25% | 10.73% (8.80%) |
| holiday | Extended history – shared | 1,436 | 60,402 | 9.87% | 0.716 | 28.20% | 12.25% (10.10%) |
| holiday | Recency only – individual | 3,277 | 76,546 | 8.24% | 0.541 | 10.46% | – |
| holiday | Recency only – shared | 1,436 | 60,402 | 9.87% | 0.541 | 13.49% | – |
| holiday | Seasonal (behavioral + category + holiday) – individual | 3,277 | 76,546 | 8.24% | 0.726 | 24.70% | 10.77% (9.67%) |
| holiday | Seasonal (behavioral + category + holiday) – shared | 1,436 | 60,402 | 9.87% | 0.720 | 28.61% | 12.29% (11.04%) |

Top 10% is the non-return precision for the annual objective and the holiday return rate for the holiday objective, each within the account group.

## 8. Targeting policy (win-back, annual objective)

Candidates are restricted before ranking: relationships inactive for 90+ days in eligible categories. Each approach ranks by the likelihood of **not** returning. *One category per account:* each account's candidate the approach rates most likely to lapse (ties inside an account count at their average outcome; the concrete pick is random with a fixed seed), then accounts are ranked. **Population average:** the non-return rate with no ranking at all, shown with its interval in every table: over candidate relationships for the relationship columns, and over accounts (each account's average across its candidates) for the account columns. Replenishable categories come from the frozen Phase 3 typology (data to October 2021, before any 2021 outcome); the stricter set is replenishable under both gap measures (D-042). With 500 accounts, differences of a few points may be noise.

**Why the replenishable results lead (owner, Phase 9 approval; D-052).** When an approach may pick any of an account's categories, the best non-return predictor picks categories that people rarely rebuy. That is accurate non-return prediction, but not a sensible win-back list. The specification focuses actionable recommendations on replenishable categories, so they are the headline; all eligible categories are context.

The frozen typology has 83 replenishable categories, 54 of them replenishable under both gap measures. A category is a candidate only if it is eligible at the October 2021 snapshot (at least 100 shoppers in the 12 months before it), so each table gives the number of candidate categories.

Full grid (5%, 10%, 20%, both policies, both label versions): `data/processed/phase9/targeting_policy.csv` (local). Shown here: 10% of relationships, 10% of accounts and the fixed benchmark volume.

### 8.1 Headline: replenishable categories (frozen typology)

75 categories; 3,575 candidate accounts; 19,594 candidate relationships (merged gift-card labels).

| Non-return precision (95% CI) | 10% of relationships | 10% of accounts | 500 accounts | 500 accounts: vs recency |
| --- | ---: | ---: | ---: | ---: |
| **Population average (no ranking)** | 62.3% (61.1%–63.4%) | 64.9% (63.8%–66.0%) | 64.9% (63.8%–66.0%) | – |
| Recency only | 73.7% (71.5%–76.1%) | 71.9% (67.5%–76.3%) | 72.1% (68.0%–75.6%) | – |
| Category repeat rate | 69.8% (67.4%–71.8%) | 69.1% (64.6%–73.4%) | 69.7% (66.0%–73.4%) | -2.4 pts (-7.5 to +3.0) |
| Behavioral | 78.0% (75.7%–80.2%) | 79.4% (74.5%–83.1%) | 78.5% (74.9%–82.0%) | +6.4 pts (+1.9 to +11.7) |
| Behavioral + category | 83.0% (80.5%–84.9%) | 85.2% (81.5%–89.1%) | 85.6% (82.6%–88.6%) | +13.5 pts (+9.1 to +18.8) |
| Extended history | 83.5% (81.4%–85.7%) | 88.3% (84.9%–91.3%) | 88.2% (85.0%–90.8%) | +16.1 pts (+11.5 to +20.8) |

### 8.2 Headline, stricter set: replenishable under both gap measures

50 categories; 2,752 candidate accounts; 10,296 candidate relationships (merged gift-card labels).

| Non-return precision (95% CI) | 10% of relationships | 10% of accounts | 500 accounts | 500 accounts: vs recency |
| --- | ---: | ---: | ---: | ---: |
| **Population average (no ranking)** | 66.1% (64.4%–67.7%) | 66.9% (65.5%–68.3%) | 66.9% (65.5%–68.3%) | – |
| Recency only | 77.9% (74.8%–81.0%) | 76.3% (71.5%–81.2%) | 75.3% (71.9%–79.3%) | – |
| Category repeat rate | 75.2% (71.9%–78.4%) | 76.3% (71.2%–80.8%) | 77.0% (73.4%–80.7%) | +1.7 pts (-3.4 to +6.4) |
| Behavioral | 81.2% (77.8%–84.2%) | 79.3% (74.9%–84.7%) | 79.0% (75.2%–82.6%) | +3.7 pts (-1.2 to +8.2) |
| Behavioral + category | 84.6% (81.4%–87.5%) | 89.1% (84.7%–92.4%) | 86.2% (83.0%–89.2%) | +10.9 pts (+6.0 to +15.0) |
| Extended history | 85.7% (82.4%–88.5%) | 90.9% (87.3%–94.2%) | 87.0% (84.2%–90.2%) | +11.7 pts (+7.2 to +16.0) |

### 8.3 Four-category benchmark

4 categories; 1,937 candidate accounts; 2,600 candidate relationships (merged gift-card labels).

| Non-return precision (95% CI) | 10% of relationships | 10% of accounts | 500 accounts | 500 accounts: vs recency |
| --- | ---: | ---: | ---: | ---: |
| **Population average (no ranking)** | 51.0% (49.0%–52.9%) | 50.9% (48.9%–53.1%) | 50.9% (48.9%–53.1%) | – |
| Recency only | 65.6% (59.9%–71.5%) | 66.1% (58.2%–72.2%) | 62.2% (58.1%–66.9%) | – |
| Category repeat rate | 50.6% (47.4%–53.9%) | 50.6% (47.4%–53.9%) | 50.6% (47.4%–53.9%) | -11.6 pts (-16.2 to -7.0) |
| Behavioral | 70.4% (64.6%–75.9%) | 71.8% (64.4%–77.8%) | 67.6% (63.2%–72.0%) | +5.4 pts (+0.7 to +10.3) |
| Behavioral + category | 69.6% (64.0%–75.3%) | 70.2% (64.0%–77.3%) | 67.0% (62.8%–71.4%) | +4.8 pts (-0.0 to +9.6) |
| Extended history | 71.9% (66.9%–77.9%) | 71.2% (65.0%–77.8%) | 68.2% (64.0%–72.4%) | +6.0 pts (+0.9 to +10.7) |

Four-category benchmark, 500 accounts, both label versions (population average: original labels 50.9% (48.9%–53.0%); merged gift-card labels 50.9% (48.9%–53.1%)):

| Approach | Original labels | Merged gift-card labels |
| --- | ---: | ---: |
| Recency only | 62.2% (57.9%–66.6%) | 62.2% (58.1%–66.9%) |
| Category repeat rate | 50.6% (47.4%–53.9%) | 50.6% (47.4%–53.9%) |
| Behavioral | 67.4% (63.4%–71.8%) | 67.6% (63.2%–72.0%) |
| Behavioral + category | 66.6% (62.6%–71.0%) | 67.0% (62.8%–71.4%) |
| Extended history | 68.2% (64.0%–72.2%) | 68.2% (64.0%–72.4%) |

### 8.4 Context: all eligible categories

Context only, not a win-back result: with every eligible category available, the approaches can pick categories that are rarely rebought.

595 categories; 4,713 candidate accounts; 136,948 candidate relationships (merged gift-card labels).

| Non-return precision (95% CI) | 10% of relationships | 10% of accounts | 500 accounts | 500 accounts: vs recency |
| --- | ---: | ---: | ---: | ---: |
| **Population average (no ranking)** | 71.1% (70.6%–71.6%) | 75.8% (75.3%–76.3%) | 75.8% (75.3%–76.3%) | – |
| Recency only | 76.4% (75.6%–77.2%) | 77.5% (74.0%–81.0%) | 77.9% (74.4%–81.3%) | – |
| Category repeat rate | 88.8% (88.2%–89.5%) | 92.2% (89.6%–94.5%) | 92.3% (89.8%–94.4%) | +14.4 pts (+10.2 to +18.4) |
| Behavioral | 84.5% (83.8%–85.3%) | 90.0% (87.1%–92.6%) | 89.6% (87.0%–92.4%) | +11.7 pts (+7.4 to +16.3) |
| Behavioral + category | 91.6% (91.1%–92.1%) | 96.2% (94.3%–97.7%) | 95.8% (94.2%–97.6%) | +17.9 pts (+14.3 to +21.8) |
| Extended history | 92.2% (91.7%–92.7%) | 97.9% (96.2%–98.9%) | 97.6% (96.0%–98.8%) | +19.7 pts (+16.1 to +23.2) |

**Category-type mix of the 500 accounts selected (one category each; merged gift-card labels; concrete list with the fixed seed).** Accounts whose pick is of each type, and the non-return rate of those picks. Counts under 30 accounts are withheld, with one more cell withheld where needed so they cannot be derived from the total.

| Approach | Holiday-seasonal | Replenishable | Infrequent | Other |
| --- | ---: | ---: | ---: | ---: |
| Recency only | 75 (15.0%); non-return 73.3% | 50 (10.0%); non-return 74.0% | 115 (23.0%); non-return 89.6% | 260 (52.0%); non-return 75.4% |
| Category repeat rate | 90 (18.0%); non-return 94.4% | 0 | 410 (82.0%); non-return 92.0% | 0 |
| Behavioral | 78 (15.6%); non-return 91.0% | 36 (7.2%); non-return 83.3% | 105 (21.0%); non-return 96.2% | 281 (56.2%); non-return 87.5% |
| Behavioral + category | withheld | withheld | 315 (63.0%); non-return 95.6% | 103 (20.6%); non-return 96.1% |
| Extended history | 85 (17.0%); non-return 98.8% | 0 | 313 (62.6%); non-return 97.4% | 102 (20.4%); non-return 97.1% |

Most frequent picks of the extended-history model in this list (names only): electric water boiler, air fryer, duffel bag, computer add on, license plate attachment.

**What the targeting results show (merged gift-card labels):**

- **Headline** – replenishable categories (75 categories): extended history reaches 88.2% at 500 accounts against 72.1% for recency (+16.1 pts; its interval excludes zero); the population average is 64.9% (63.8%–66.0%). The category repeat rate (69.7%) does not beat recency here.
- **Headline, stricter set** – replenishable under both gap measures (50 categories): extended history reaches 87.0% at 500 accounts against 75.3% for recency (+11.7 pts; its interval excludes zero); the population average is 66.9% (65.5%–68.3%).
- Four-category benchmark (4 categories): extended history reaches 68.2% at 500 accounts against 62.2% for recency (+6.0 pts; its interval excludes zero); the population average is 50.9% (48.9%–53.1%). The category repeat rate (50.6%) does not beat recency here.
- Context – all eligible categories (595 categories): extended history reaches 97.6% at 500 accounts against 77.9% for recency (+19.7 pts; its interval excludes zero); the population average is 75.8% (75.3%–76.3%). This is accurate non-return prediction, not a win-back list: 0 of its 500 picks are replenishable, and most are categories that are rarely rebought.

## 9. Holiday model: one category per shopper

Each shopper's candidate with the highest predicted holiday return; shoppers ranked by it. Expected returns count ties at their average. Population average: the holiday return rate averaged over each shopper's candidates, with no ranking.

**Merged gift-card labels:** population average 7.37% (7.12%–7.63%) across 4,713 shoppers.

| Approach | Volume | Shoppers | Holiday returns | Rate (95% CI) |
| --- | --- | ---: | ---: | ---: |
| Recency only | top 500 shoppers | 500 | 62.3 | 12.45% (10.15%–14.92%) |
| Recency only | top 1,000 shoppers | 1,000 | 120.1 | 12.01% (10.32%–13.83%) |
| Recency only | all shoppers | 4,713 | 458.6 | 9.73% (8.95%–10.51%) |
| Behavioral + category | top 500 shoppers | 500 | 235.0 | 47.00% (42.60%–51.40%) |
| Behavioral + category | top 1,000 shoppers | 1,000 | 420.0 | 42.00% (39.10%–45.20%) |
| Behavioral + category | all shoppers | 4,713 | 1,125.0 | 23.87% (22.72%–25.12%) |
| Seasonal (behavioral + category + holiday) | top 500 shoppers | 500 | 241.0 | 48.20% (43.80%–52.80%) |
| Seasonal (behavioral + category + holiday) | top 1,000 shoppers | 1,000 | 447.0 | 44.70% (41.60%–47.80%) |
| Seasonal (behavioral + category + holiday) | all shoppers | 4,713 | 1,215.0 | 25.78% (24.57%–27.01%) |

**Original labels:** population average 7.32% (7.06%–7.57%) across 4,717 shoppers.

| Approach | Volume | Shoppers | Holiday returns | Rate (95% CI) |
| --- | --- | ---: | ---: | ---: |
| Recency only | top 500 shoppers | 500 | 59.5 | 11.90% (9.56%–14.36%) |
| Recency only | top 1,000 shoppers | 1,000 | 116.6 | 11.66% (9.92%–13.39%) |
| Recency only | all shoppers | 4,717 | 451.0 | 9.56% (8.79%–10.34%) |
| Behavioral + category | top 500 shoppers | 500 | 226.0 | 45.20% (40.80%–49.60%) |
| Behavioral + category | top 1,000 shoppers | 1,000 | 406.0 | 40.60% (37.60%–43.60%) |
| Behavioral + category | all shoppers | 4,717 | 1,072.0 | 22.73% (21.56%–23.93%) |
| Seasonal (behavioral + category + holiday) | top 500 shoppers | 500 | 233.0 | 46.60% (41.80%–51.00%) |
| Seasonal (behavioral + category + holiday) | top 1,000 shoppers | 1,000 | 433.0 | 43.30% (40.10%–46.40%) |
| Seasonal (behavioral + category + holiday) | all shoppers | 4,717 | 1,164.0 | 24.68% (23.47%–25.93%) |

## 10. September sensitivity (12-month models)

Refitted on September 2019 + 2020 and evaluated on September 2021 (merged gift-card labels); extended-history features are not available for September 2019 (D-005).

| Objective | Model | Relationships (September) | AUC September | AUC October |
| --- | --- | ---: | ---: | ---: |
| annual | Recency only | 138,303 | 0.561 | 0.560 |
| annual | Category repeat rate | 138,303 | 0.660 | 0.660 |
| annual | Behavioral | 138,303 | 0.651 | 0.651 |
| annual | Behavioral + category | 138,303 | 0.719 | 0.719 |
| annual | Seasonal (behavioral + category + holiday) | 138,303 | 0.719 | 0.719 |
| holiday | Recency only | 138,303 | 0.544 | 0.541 |
| holiday | Category repeat rate | 138,303 | 0.657 | 0.656 |
| holiday | Behavioral | 138,303 | 0.653 | 0.653 |
| holiday | Behavioral + category | 138,303 | 0.713 | 0.713 |
| holiday | Seasonal (behavioral + category + holiday) | 138,303 | 0.725 | 0.725 |

The largest September–October AUC difference is 0.003: the choice of month does not change the comparison.

## 11. Phase 9 checks

| Check | Result | Detail |
| --- | --- | --- |
| training and calibration refuse the evaluation snapshot's outcomes | pass | LeakageError raised |
| no survey field is a model feature | pass | none |
| every snapshot relationship has features | pass | 2,237,509 of 2,237,509 |
| category shopper counts match point-in-time eligibility | pass | 0 categories differ |
| predicted probabilities are finite and strictly between 0 and 1 | pass | 0 invalid |
| one category per account in every targeting list | pass | 0 repeated accounts |
| calibration maps are fitted on validation-year predictions only | pass | 16 maps; 0 fitted elsewhere |

Not validated here: any causal or incremental effect of contacting these accounts (Phase 11 sizes an experiment for that). Earlier precision figures from models on all eligible relationships are not win-back results.

