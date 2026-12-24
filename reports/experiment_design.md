# Experiment design: win-back reminder and discount test (proposal)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `6a25d3d38395`, generated 2026-12-24. **A proposal, not a result:** no experiment has been run and no outcome is reported. The panel supplies only planning inputs (observed control rates and purchase values); the treatment effects are assumptions the test would measure.

## 1. Question

Does a personalized reminder with a discount earn more contribution per customer than the same reminder without one, among accounts that have stopped buying a replenishable category? Secondary: does a reminder alone, or with a discount, beat business as usual?

## 2. Arms and primary comparison

- **A: business as usual** (control; no win-back message).
- **B: personalized reminder** for the selected category, without a discount.
- **C: personalized reminder with a discount** on the selected category.
- **Primary comparison: C vs B.** It isolates the discount, the costly part. **Primary outcome: incremental contribution per randomized customer** (margin on purchases in the outcome window, minus redeemed discounts and contact costs), averaged over everyone randomized.

## 3. Eligibility and the selected category

- Accounts with at least one replenishable category (frozen typology) last bought 90 or more days before the campaign date, in categories with at least 100 shoppers in the prior 12 months (the Phase 6 and 9 rules).
- **One selected category per account**, fixed before randomization: the eligible category the extended-history model rates least likely to return (Phase 9), so every arm is defined on the same category.
- Exclusions (contact suppression): accounts that opted out of marketing, accounts contacted by any campaign in the previous 30 days, accounts with an open service complaint, and employees and test accounts.

## 4. Randomization and stratification

- Customer-level randomization, equal allocation to A, B and C, with a fixed, logged seed.
- Stratified by model-score band (deciles of predicted return probability) and by the selected category's department, so arms are balanced on the targeting score and the product mix. Survey answers are never used.
- Randomization happens after eligibility and category selection; assignment is final (no re-randomization).

## 5. Timing and contact rules

- One message at the campaign start; outcomes counted for 60 days, the window used for the observed control rates. The discount expires at the end of the window.
- Avoid launching within two weeks of Prime Day, Prime Early Access or the November–December peak, or stratify by launch date if several waves run: the backtest window (November–December 2021) included the holidays.
- No other marketing about the selected category to any arm during the window; global frequency caps apply equally to all arms.

## 6. Outcomes

- **Primary:** contribution per randomized customer over the window (C vs B).
- **Conversion:** purchase in the selected category within the window.
- **Purchasing:** spending and purchase-days in the selected category; purchases in other categories (to detect substitution); discount redemption.
- **Guardrails (customer experience):** unsubscribe and complaint rates, returns of discounted items, customer-service contacts. A guardrail worse than control by a pre-set margin stops the arm.
- **Longer-term effects:** purchase-days and spending in the selected category at 6 and 12 months, full-price repurchase after the discount (coupon dependence), and continued inactivity, with a long-term holdout from A.

## 7. Analysis plan

- **Intent to treat:** every randomized account is analysed in its assigned arm, whether or not the message was delivered or opened; contribution per randomized customer is the mean over all of them.
- Differences in means with 95% intervals (unequal variances); conversion as a difference in proportions. Covariate adjustment for the stratification variables only, specified in advance.
- **Multiple testing:** the primary comparison (C vs B) is tested at α = 0.05. The 2 secondary comparisons (B vs A, C vs A) use the Holm correction at the same family level; conversion, purchasing and guardrail outcomes are reported with intervals as supporting evidence.
- Pre-registration of the outcomes, window, exclusions and analysis before launch.

## 8. Sample size, power and minimum detectable effect

Two-sided α = 0.05, power 80%; two-proportion sizes use the pooled variance under the null and no continuity correction, rounded up to whole accounts.

| Sizing | Outcome | Rates or difference | α | Accounts per arm | All 3 arms | Note |
| --- | --- | --- | --- | ---: | ---: | --- |
| owner's reference rates | purchase rate | 10.00% vs 12.00% | 0.050 | 3,841 (3,840.8 exact) | 11,523 | pooled variance under the null; rounded up to whole accounts |
| observed control rate at the top 10% | purchase rate | 3.35% vs 5.35% | 0.050 | 1,633 (1,632.4 exact) | 4,899 | 60-day observed rate; assumed lift |
| secondary comparison at the first Holm step | purchase rate | 3.35% vs 5.35% | 0.025 | 1,977 (1,977.0 exact) | 5,931 | alpha / 2 |
| contribution per randomized account, C vs B | contribution ($ per account) | −$0.0056 per account | 0.050 | 889,385 (889,384.0 exact) | 2,668,155 | observed spending mean and SD; margin 30%; C discount $2.00 |

The owner's reference (10% vs 12%) needs 3,840.8 accounts per arm, so 3,841 rounded up and 11,523 for three equal arms.

**The primary outcome is hard to power.** Under the planning assumptions (B's purchase rate equal to the observed control rate, i.e. the reminder alone adds nothing; C +2 pts above B; a $2.00 discount in C), C's extra purchases are almost exactly paid for by coupons to all of C's purchasers, so the expected contribution difference is −$0.0056 per account and detecting it would take 889,385 accounts per arm. That is a planning result in itself: the test can show whether the discount pays, but only a smaller discount or a larger lift than assumed would produce a difference a feasible test can detect. The table below gives the differences a test of a given size can detect.

| Arm size | Accounts per arm | Control rate | Detectable lift in purchase rate | Detectable difference in contribution per account |
| --- | ---: | ---: | ---: | ---: |
| owner's reference size (3,841 per arm) | 3,841 | 3.35% | +1.25 pts | $0.09 |
| all 3,575 panel candidates in 3 arms | 1,192 | 3.35% | +2.39 pts | $0.15 |

The research panel itself is far too small to run the test (1,192 accounts per arm); the design is meant for a retailer's own eligible customer base, with the panel's rates as planning inputs only.

## 9. A possible follow-up test

Phase 6 found that most shoppers who return to a category buy a different product from before. A later test could compare exact-product reminders with broader category recommendations, using the same design. No claim is made about which works better without that evidence.

