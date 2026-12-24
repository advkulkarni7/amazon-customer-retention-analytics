# Campaign economics (Phase 11)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `cb66bc248ae1`, generated 2026-12-24 by `python run_pipeline.py` (stage `campaign_economics`). Aggregates only. Observed inputs use merged gift-card labels (D-046).

**Simulated results, not realized savings.** Every financial figure below is what a campaign *would* earn if the labelled assumptions held. Margin, contact cost, discount, redemption and treatment effect are assumptions; only the control purchase rate and the purchase value are observed, with no new intervention. A high predicted lapse probability is not evidence that a reminder or coupon would change behaviour: the experiment design (`reports/experiment_design.md`) is how the treatment effect would be measured. Money is shown **per 1,000 targeted accounts**, because totals on a research panel of a few thousand accounts say little about a retailer's scale.

## 1. Headline: the lift a campaign needs to break even

Break-even lift = the increase in the purchase rate, in percentage points, at which the extra contribution pays for coupons and contacts. Each extra purchase contributes V·m = $5.07 (observed purchase value × assumed margin). Coupons go to every treated purchaser, including those who would have bought anyway, so with a coupon the break-even lift grows with the control rate. "Unreachable" means the break-even rate is above 100%.

| Depth | Observed control rate | Reminder, no discount (0% of V·m) | Discount $2.00 (39% of V·m) | Discount $5.00 (99% of V·m) |
| --- | ---: | ---: | ---: | ---: |
| top 5% | 3.91% | +0.99 pts | +4.17 pts | unreachable (p_t* > 100%) |
| top 10% | 3.35% | +0.99 pts | +3.81 pts | unreachable (p_t* > 100%) |
| top 20% | 4.20% | +0.99 pts | +4.36 pts | unreachable (p_t* > 100%) |
| top 50% | 5.15% | +0.99 pts | +4.98 pts | unreachable (p_t* > 100%) |
| top 100% | 6.35% | +0.99 pts | +5.76 pts | unreachable (p_t* > 100%) |

## 2. Observed inputs (no new intervention; 60-day outcome window)

**Control purchase rate by targeting depth.** The Phase 9 replenishable backtest at 2021-10-31: 3,575 accounts with an inactive (90+ days) replenishable category; each account's category it is least likely to return to (extended-history model), accounts ranked from least to most likely to return. The control rate is the share that bought in that category within 60 days after the snapshot, the same window as the experiment's outcome. Intervals: 95% bootstrap (2,000 resamples of the targeted accounts). The 5%, 10%, 20% depths are the specification's volumes; 50% and 100% show the deep end.

| Depth | Accounts targeted | Purchases within 60 days | Control rate (95% CI) | Rate among accounts added | 12-month return rate (context) |
| --- | ---: | ---: | ---: | ---: | ---: |
| top 5% | 179 | 7 | 3.91% (1.7%–6.7%) | 3.91% | 12.3% |
| top 10% | 358 | 12 | 3.35% (1.7%–5.3%) | 2.79% | 11.7% |
| top 20% | 715 | 30 | 4.20% (2.8%–5.7%) | 5.04% | 14.0% |
| top 50% | 1,788 | 92 | 5.15% (4.2%–6.2%) | 5.78% | 17.5% |
| top 100% | 3,575 | 227 | 6.35% (5.5%–7.2%) | 7.55% | 23.9% |

**Within 5%–20% the pattern is inconclusive.** The rates rest on 7, 12, 30 purchases among 179, 358, 715 accounts, and their intervals overlap, so the differences between them are noise. The calculator uses each depth's observed rate as it stands.

**Purchase value:** $16.91 mean spending per customer-category purchase-day in replenishable categories from 2020-11-01 to 2021-10-31 (91,138 purchase-days by 3,893 accounts; median $12.83, standard deviation $16.88). Nominal dollars of that period.

**Assumptions (labelled):** contact cost $0.05 per account, margin 30%, redemption 100% (all from the owner's worked example); discounts $0.00, $2.00, $5.00 per coupon ($0 = a reminder without a discount); treatment effects +1 pt, +2 pts, +3 pts, +5 pts in the purchase rate.

## 3. Net incremental contribution per 1,000 targeted accounts

Rows are targeting depths; columns are assumed treatment effects; each depth uses its observed control rate. Per 1,000 accounts the figures scale to any campaign size under the same rates and assumptions.

**Reminder without a discount**

| Depth | Effect +1 pt | Effect +2 pts | Effect +3 pts | Effect +5 pts |
| --- | ---: | ---: | ---: | ---: |
| top 5% | $1 | $51 | $102 | $204 |
| top 10% | $1 | $51 | $102 | $204 |
| top 20% | $1 | $51 | $102 | $204 |
| top 50% | $1 | $51 | $102 | $204 |
| top 100% | $1 | $51 | $102 | $204 |

**Discount $2.00**

| Depth | Effect +1 pt | Effect +2 pts | Effect +3 pts | Effect +5 pts |
| --- | ---: | ---: | ---: | ---: |
| top 5% | −$97 | −$67 | −$36 | $25 |
| top 10% | −$86 | −$56 | −$25 | $37 |
| top 20% | −$103 | −$72 | −$42 | $20 |
| top 50% | −$122 | −$91 | −$61 | $1 |
| top 100% | −$146 | −$116 | −$85 | −$23 |

**Discount $5.00**

| Depth | Effect +1 pt | Effect +2 pts | Effect +3 pts | Effect +5 pts |
| --- | ---: | ---: | ---: | ---: |
| top 5% | −$245 | −$244 | −$243 | −$242 |
| top 10% | −$217 | −$216 | −$215 | −$214 |
| top 20% | −$259 | −$258 | −$258 | −$256 |
| top 50% | −$307 | −$306 | −$305 | −$304 |
| top 100% | −$367 | −$366 | −$365 | −$364 |

Full grid (totals and per 1,000 accounts: incremental purchases, contribution, coupon and contact costs, ROI, break-even): `data/processed/phase11/economics_sensitivity.csv` (local) and the workbook `excel/campaign_economics.xlsx`.

## 4. What the results show

- **A reminder without a discount** needs a lift of +0.99 pts to break even at every depth: with no coupon, the lift only has to pay for contacts (contact cost ÷ contribution per purchase).
- **A $2.00 coupon** needs a lift of +3.81 pts to +4.36 pts at the 5%, 10%, 20% depths: the coupon takes 39% of each purchase's $5.07 contribution and is also paid to accounts that would have bought anyway.
- **A $5.00 coupon** takes 99% of the $5.07 contribution of each purchase at the observed purchase value, so no achievable lift breaks even.
- **Control rates within the specification's volumes are inconclusive:** 3.9% at the top 5% (7 of 179 accounts); 3.4% at the top 10% (12 of 358 accounts); 4.2% at the top 20% (30 of 715 accounts). Counts this small cannot show whether the rate changes between these depths.
- **Per 1,000 accounts at the top 10%, assumed effect +2 pts:** reminder only $51; $2.00 coupon −$56; $5.00 coupon −$216 net incremental contribution.
- **The owner's worked example loses money** because its coupons go to all 480 treated purchasers, not only the 80 extra ones: it breaks even at a treatment rate of 17.86%, against the assumed 12%.

## 5. The calculator and test scenarios

For N targeted accounts with control purchase rate p_c and treatment purchase rate p_t, purchase value V, margin m, discount d, redemption r and contact cost c:

- incremental purchases = N(p_t − p_c); incremental spending = incremental purchases × V; contribution before costs = incremental spending × m
- coupon cost = N·p_t·r·d (every treated purchaser who redeems is paid, including those who would have bought anyway); contact cost = N·c
- net incremental contribution = contribution before costs − coupon cost − contact cost; marketing ROI = net ÷ (coupon + contact cost)
- break-even treatment rate p_t* = (p_c·V·m + c) ÷ (V·m − r·d), none when V·m ≤ r·d; break-even lift = p_t* − p_c

Test scenarios (inputs in `config.yaml`; the first is the owner's worked example; totals, since each scenario states its own N):

| Scenario | N | c | V | m | d | r | p_c → p_t | Purchases (control → treated) | Incremental purchases | Incremental spending | Contribution before costs | Coupons | Contact | Net | ROI | Break-even p_t |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Owner's worked example | 4,000 | $0.05 | $40.00 | 30% | $5.00 | 100% | 10.0% → 12.0% | 400 → 480 | 80 | $3,200.00 | $960.00 | $2,400.00 | $200.00 | −$1,640.00 | −0.63 | 17.86% |
| Reminder without a discount | 4,000 | $0.05 | $40.00 | 30% | $0.00 | 100% | 10.0% → 11.0% | 400 → 440 | 40 | $1,600.00 | $480.00 | $0.00 | $200.00 | $280.00 | 1.40 | 10.42% |
| Partial redemption | 2,500 | $0.10 | $25.00 | 35% | $3.00 | 60% | 5.0% → 8.0% | 125 → 200 | 75 | $1,875.00 | $656.25 | $360.00 | $250.00 | $46.25 | 0.08 | 7.73% |
| Large lift | 10,000 | $0.02 | $60.00 | 25% | $4.00 | 90% | 8.0% → 15.0% | 800 → 1,500 | 700 | $42,000.00 | $10,500.00 | $5,400.00 | $200.00 | $4,900.00 | 0.88 | 10.70% |
| No break-even (discount above contribution) | 1,000 | $0.05 | $15.00 | 30% | $5.00 | 100% | 4.0% → 6.0% | 40 → 60 | 20 | $300.00 | $90.00 | $300.00 | $50.00 | −$260.00 | −0.74 | none |

## 6. Excel workbook

`excel/campaign_economics.xlsx`: inputs (assumptions in blue on yellow, observed inputs in green), the test scenarios, the full sensitivity grid with money per 1,000 targeted accounts, the profit curve per 1,000 accounts with a chart, break-even and the experiment sizing, all as live formulas, plus a cross-check sheet against the Python values. Excel recalculated the workbook and all 638 outputs agree with Python (money to the cent; rates to 1e-9; sample sizes exactly). The workbook's own cross-check reads: "All 636 outputs agree".

## 7. Phase 11 checks

| Check | Result | Detail |
| --- | --- | --- |
| targeting depths reproduce the Phase 9 targeting lists | pass | 1,752 listed accounts compared; 0 differ |
| every reported targeting depth has at least 30 accounts | pass | 5 depths; smallest 179 |
| net contribution = contribution - coupons - contacts in every scenario | pass | 65 scenarios; 0 differ |
| net contribution is zero at every break-even rate | pass | 19 break-even rates; largest |net| $1.46e-11 |
| each purchase-rate sample size reaches the target power and one account fewer does not | pass | 3 sizings; 0 fail (power 80%) |
| Excel and Python agree to the cent | pass | 638 outputs compared after Excel recalculated the workbook; 0 differ |

Not claimed: any realized saving, any causal effect of a reminder or a coupon, or that the panel's rates hold for a retailer's full customer base.

