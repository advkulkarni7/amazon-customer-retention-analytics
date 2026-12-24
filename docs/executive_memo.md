# Executive memo: a 90-day inactivity rule mislabels most "inactive" customers

**To:** Retention and CRM leadership · **Re:** win-back targeting policy · **Basis:** Open e-commerce 1.0 purchase histories (Kaggle mirror; Harvard comparison pending, D-031), January 2018 – October 2022, 5,015<!--fig:analyzed_shoppers--> shoppers. Figures are provisional and use merged gift-card labels.

## The question

Should a retailer treat a customer who has not bought in a category for 90 days as lapsing, and send a win-back offer?

## What we found

- **The rule fires on almost everyone.** At the October 2021 snapshot it flags 98.1%<!--fig:h1_flagged_share--> of eligible accounts, yet 89.8%<!--fig:h1_active_elsewhere_share--> of the flagged accounts bought something else in the same 90 days, about the same as the 90.0%<!--fig:h1_active_overall_share--> of all accounts active overall. Category silence is mostly a purchase cycle, not disengagement.
- **One clock does not fit every category.** Seasonal categories come back once a year: 76<!--fig:calendar_skipped_jan_oct--> of 84<!--fig:calendar_next_holiday_returners--> repeat calendar buyers skipped the whole January–October period. Rarely-rebought goods may never come back, by design.
- **Lapse risk can be ranked, in the categories that matter.** For replenishable categories, an extended-history model picks lapsed relationships with 88.2%<!--fig:tgt_rep_extended--> precision against 72.1%<!--fig:tgt_rep_recency--> for a recency rule (population average 64.9%<!--fig:tgt_rep_population-->). This is lapse prediction, not proof that an offer would work.
- **Discounts are expensive at this basket size.** At $16.91<!--fig:purchase_value--> per purchase and an assumed 30% margin, a reminder alone pays if it lifts the purchase rate by +0.99 pts<!--fig:be_reminder-->; a $2 coupon needs +3.81 pts<!--fig:be_coupon2-->, because the coupon also goes to customers who would have bought anyway; a $5 coupon can never pay. Per 1,000 targeted accounts with an assumed 2-point lift, a reminder nets $51<!--fig:net1000_reminder--> while a $2 coupon comes to −$56<!--fig:net1000_coupon2--> (simulated, not savings).

## Recommendation

1. **Retire the universal 90-day rule.** Judge inactivity against each category's own cycle, and check account-level activity before calling anyone inactive.
2. **Focus win-back on replenishable categories**, ranked by the lapse model, and leave seasonal and rarely-rebought categories out of win-back lists.
3. **Lead with reminders, not discounts,** and **run the proposed three-arm test** (business as usual, reminder, reminder with discount) before any rollout. Sized for a 10% vs 12% purchase rate, it needs 3,841<!--fig:experiment_per_arm--> accounts per arm, 11,523<!--fig:experiment_total--> in all ([experiment design](../reports/experiment_design.md)).

## Caveats

The sample is volunteers who held active accounts when the data were collected, so return rates run high and permanent churn is never observed. The 2021 model results are a retrospective benchmark. Campaign figures are simulations under labelled assumptions; only a controlled test can measure the effect of an offer.
