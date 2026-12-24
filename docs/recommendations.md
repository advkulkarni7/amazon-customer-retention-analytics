# Business recommendations

Provisional: based on the Kaggle mirror of doi:10.7910/DVN/YGLYDY; the comparison with the Harvard original is pending (D-031). Merged gift-card labels. Each recommendation names its evidence and what would confirm it. None claims a realized saving or a causal effect.

## 1. Replace the universal 90-day inactivity rule with category-aware rules

**Evidence.** A 90-day category rule flags 98.1%<!--fig:h1_flagged_share--> of eligible accounts, and 89.8%<!--fig:h1_active_elsewhere_share--> of those are still buying elsewhere ([snapshots and inactivity](../reports/snapshots_inactivity.md)). Precision and recall shift steadily as the threshold moves from 30 to 270 days, with no threshold that suits every category ([sensitivity analysis](../reports/sensitivity_analysis.md)).

**Action.** Define "overdue" per category from its purchase cycle (the median gap, or a shopper's own rhythm where there are enough purchases), and require no recent purchase anywhere before treating an account as inactive.

**Confirm by** tracking, after rollout, how many accounts flagged as overdue return without contact.

## 2. Keep seasonal and rarely-rebought categories out of win-back lists

**Evidence.** Calendar buyers return a year later, not after 90 days: 76<!--fig:calendar_skipped_jan_oct--> of 84<!--fig:calendar_next_holiday_returners--> repeat buyers skipped January–October ([seasonality](../reports/seasonality.md)). When a model may pick any category, it picks rarely-rebought goods, which is accurate lapse prediction but not a sensible win-back list ([prediction and targeting](../reports/predictive_targeting.md), D-052).

**Action.** Time seasonal reminders to the season; do not send lapse offers for categories that are rarely rebought.

## 3. Rank replenishable lapses with the model, and test before scaling

**Evidence.** In replenishable categories the extended-history model reaches 88.2%<!--fig:tgt_rep_extended--> non-return precision at 500 accounts, against 72.1%<!--fig:tgt_rep_recency--> for recency and a 64.9%<!--fig:tgt_rep_population--> population average; the gain is +16.1 pts<!--fig:tgt_rep_gain--> with a bootstrap lower bound of +11.5 pts<!--fig:tgt_rep_gain_low-->.

**Caution.** The accounts most likely to lapse may also be the hardest to win back. The ranking finds them; only a randomized test shows whether contacting them helps.

## 4. Prefer reminders to discounts at this basket size

**Evidence (simulated).** With $16.91<!--fig:purchase_value--> per purchase and an assumed 30% margin, a reminder needs a lift of +0.99 pts<!--fig:be_reminder--> to break even; a $2 coupon needs +3.81 pts<!--fig:be_coupon2-->; a $5 coupon takes 99%<!--fig:coupon5_share--> of a purchase's contribution ([campaign economics](../reports/campaign_economics.md); [workbook](../excel/campaign_economics.xlsx)).

**Action.** Start with reminders. If discounts are tested, keep them small relative to the purchase value.

## 5. Run the three-arm experiment

**Design.** Business as usual, reminder, and reminder with discount, randomized at customer level within model-score bands; primary comparison reminder-with-discount against reminder, on contribution per randomized customer ([experiment design](../reports/experiment_design.md)).

**Size.** 3,841<!--fig:experiment_per_arm--> accounts per arm for a 10% vs 12% purchase rate (11,523<!--fig:experiment_total--> in all). The contribution outcome needs far more, because the discount nearly cancels the margin on the extra purchases: the design report shows the differences a test of a given size can detect.

## 6. Test product reminders against category recommendations

**Evidence.** Only 14.8%<!--fig:exact_product_share--> of returners rebought a product from their history.

**Action.** Use the same design to compare reminders for the exact past product with broader category recommendations. No claim is made about which works better until that test runs.

## 7. Use simple, category-aware demand baselines for planning

**Evidence.** An equal blend of last year's month and a 3-month moving average reaches 15.2%<!--fig:forecast_blend_wape--> WAPE for January–October 2022 across 315<!--fig:forecast_categories--> categories; choosing a method per category type on 2021 reaches 14.4%<!--fig:forecast_type_wape--> ([forecasting](../reports/forecasting.md)).

**Action.** Use seasonal baselines for holiday-seasonal categories and moving averages for replenishable ones, and watch for level shifts such as 2020, when every lagged method under-forecast.
