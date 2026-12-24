# Campaign economics (Phase 11)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `6a25d3d38395`, generated 2026-12-24 by `python run_pipeline.py` (stage `campaign_economics`). Aggregates only. Observed inputs use merged gift-card labels (D-046).

**Simulated results, not realized savings.** Every financial figure below is what a campaign *would* earn if the labelled assumptions held. Margin, contact cost, discount, redemption and treatment effect are assumptions; only the control purchase rate and the purchase value are observed, with no new intervention. A high predicted lapse probability is not evidence that a reminder or coupon would change behaviour: the experiment design (`reports/experiment_design.md`) is how the treatment effect would be measured.

## 1. The calculator

For N targeted accounts with control purchase rate p_c and treatment purchase rate p_t, purchase value V, margin m, discount d, redemption r and contact cost c:

- incremental purchases = N(p_t − p_c); incremental spending = incremental purchases × V; contribution before costs = incremental spending × m
- coupon cost = N·p_t·r·d (every treated purchaser who redeems is paid, including those who would have bought anyway); contact cost = N·c
- net incremental contribution = contribution before costs − coupon cost − contact cost; marketing ROI = net ÷ (coupon + contact cost)
- break-even treatment rate p_t* = (p_c·V·m + c) ÷ (V·m − r·d), none when V·m ≤ r·d; break-even lift = p_t* − p_c

Test scenarios (inputs in `config.yaml`; the first is the owner's worked example):

| Scenario | N | c | V | m | d | r | p_c → p_t | Purchases (control → treated) | Incremental purchases | Incremental spending | Contribution before costs | Coupons | Contact | Net | ROI | Break-even p_t |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Owner's worked example | 4,000 | $0.05 | $40.00 | 30% | $5.00 | 100% | 10.0% → 12.0% | 400 → 480 | 80 | $3,200.00 | $960.00 | $2,400.00 | $200.00 | −$1,640.00 | −0.63 | 17.86% |
| Reminder without a discount | 4,000 | $0.05 | $40.00 | 30% | $0.00 | 100% | 10.0% → 11.0% | 400 → 440 | 40 | $1,600.00 | $480.00 | $0.00 | $200.00 | $280.00 | 1.40 | 10.42% |
| Partial redemption | 2,500 | $0.10 | $25.00 | 35% | $3.00 | 60% | 5.0% → 8.0% | 125 → 200 | 75 | $1,875.00 | $656.25 | $360.00 | $250.00 | $46.25 | 0.08 | 7.73% |
| Large lift | 10,000 | $0.02 | $60.00 | 25% | $4.00 | 90% | 8.0% → 15.0% | 800 → 1,500 | 700 | $42,000.00 | $10,500.00 | $5,400.00 | $200.00 | $4,900.00 | 0.88 | 10.70% |
| No break-even (discount above contribution) | 1,000 | $0.05 | $15.00 | 30% | $5.00 | 100% | 4.0% → 6.0% | 40 → 60 | 20 | $300.00 | $90.00 | $300.00 | $50.00 | −$260.00 | −0.74 | none |

## 2. Observed inputs (no new intervention; 60-day outcome window)

**Control purchase rate by targeting depth.** The Phase 9 replenishable backtest at 2021-10-31: 3,575 accounts with an inactive (90+ days) replenishable category; each account's category it is least likely to return to (extended-history model), accounts ranked from least to most likely to return. The control rate is the share that bought in that category within 60 days after the snapshot, the same window as the experiment's outcome (95% Wilson intervals). The 5%, 10%, 20% depths are the specification's volumes; the deeper ones show where accounts that would have bought anyway come in.

| Depth | Accounts targeted | Control rate, 60 days (95% CI) | Rate among accounts added | 12-month return rate (context) | Mean predicted 12-month return (model) |
| --- | ---: | ---: | ---: | ---: | ---: |
| top 5% | 179 | 3.91% (1.9%–7.9%) | 3.91% | 12.3% | 13.8% |
| top 10% | 358 | 3.35% (1.9%–5.8%) | 2.79% | 11.7% | 15.8% |
| top 20% | 715 | 4.20% (3.0%–5.9%) | 5.04% | 14.0% | 18.3% |
| top 50% | 1,788 | 5.15% (4.2%–6.3%) | 5.78% | 17.5% | 23.0% |
| top 100% | 3,575 | 6.35% (5.6%–7.2%) | 7.55% | 23.9% | 31.2% |

**Purchase value:** $16.91 mean spending per customer-category purchase-day in replenishable categories from 2020-11-01 to 2021-10-31 (91,138 purchase-days by 3,893 accounts; median $12.83, standard deviation $16.88). Nominal dollars of that period.

**Assumptions (labelled):** contact cost $0.05 per account, margin 30%, redemption 100% (all from the owner's worked example); discounts $0.00, $2.00, $5.00 per coupon ($0 = a reminder without a discount); treatment effects +1 pt, +2 pts, +3 pts, +5 pts in the purchase rate.

## 3. Break-even

Each extra purchase contributes V·m = $5.07. A coupon redeemed on it costs r·d, and coupons also go to every treated account that would have bought anyway, so the break-even lift (in percentage points of the purchase rate) grows with the control rate. "Unreachable" means the break-even rate is above 100%.

| Depth | Control rate | Break-even lift, d = $0.00 (0% of V·m) | Break-even lift, d = $2.00 (39% of V·m) | Break-even lift, d = $5.00 (99% of V·m) |
| --- | ---: | ---: | ---: | ---: |
| top 5% | 3.91% | +0.99 pts | +4.17 pts | unreachable (p_t* > 100%) |
| top 10% | 3.35% | +0.99 pts | +3.81 pts | unreachable (p_t* > 100%) |
| top 20% | 4.20% | +0.99 pts | +4.36 pts | unreachable (p_t* > 100%) |
| top 50% | 5.15% | +0.99 pts | +4.98 pts | unreachable (p_t* > 100%) |
| top 100% | 6.35% | +0.99 pts | +5.76 pts | unreachable (p_t* > 100%) |

## 4. Profit sensitivity: net incremental contribution by targeting capacity and assumed effect

Rows are targeting depths (accounts targeted); columns are assumed treatment effects. Control rates are observed at each depth, so the curve bends as deeper targeting reaches accounts with higher control rates.

**Discount $0.00** (reminder without a discount)

| Depth (accounts) | Effect +1 pt | Effect +2 pts | Effect +3 pts | Effect +5 pts |
| --- | ---: | ---: | ---: | ---: |
| top 5% (179) | $0 ($0.00/acct) | $9 ($0.05/acct) | $18 ($0.10/acct) | $36 ($0.20/acct) |
| top 10% (358) | $0 ($0.00/acct) | $18 ($0.05/acct) | $37 ($0.10/acct) | $73 ($0.20/acct) |
| top 20% (715) | $1 ($0.00/acct) | $37 ($0.05/acct) | $73 ($0.10/acct) | $146 ($0.20/acct) |
| top 50% (1,788) | $1 ($0.00/acct) | $92 ($0.05/acct) | $183 ($0.10/acct) | $364 ($0.20/acct) |
| top 100% (3,575) | $3 ($0.00/acct) | $184 ($0.05/acct) | $365 ($0.10/acct) | $728 ($0.20/acct) |

**Discount $2.00**

| Depth (accounts) | Effect +1 pt | Effect +2 pts | Effect +3 pts | Effect +5 pts |
| --- | ---: | ---: | ---: | ---: |
| top 5% (179) | −$17 (−$0.10/acct) | −$12 (−$0.07/acct) | −$6 (−$0.04/acct) | $5 ($0.03/acct) |
| top 10% (358) | −$31 (−$0.09/acct) | −$20 (−$0.06/acct) | −$9 (−$0.02/acct) | $13 ($0.04/acct) |
| top 20% (715) | −$74 (−$0.10/acct) | −$52 (−$0.07/acct) | −$30 (−$0.04/acct) | $14 ($0.02/acct) |
| top 50% (1,788) | −$218 (−$0.12/acct) | −$164 (−$0.09/acct) | −$109 (−$0.06/acct) | $1 ($0.00/acct) |
| top 100% (3,575) | −$523 (−$0.15/acct) | −$413 (−$0.12/acct) | −$303 (−$0.08/acct) | −$84 (−$0.02/acct) |

**Discount $5.00**

| Depth (accounts) | Effect +1 pt | Effect +2 pts | Effect +3 pts | Effect +5 pts |
| --- | ---: | ---: | ---: | ---: |
| top 5% (179) | −$44 (−$0.24/acct) | −$44 (−$0.24/acct) | −$44 (−$0.24/acct) | −$43 (−$0.24/acct) |
| top 10% (358) | −$78 (−$0.22/acct) | −$77 (−$0.22/acct) | −$77 (−$0.22/acct) | −$77 (−$0.21/acct) |
| top 20% (715) | −$185 (−$0.26/acct) | −$185 (−$0.26/acct) | −$184 (−$0.26/acct) | −$183 (−$0.26/acct) |
| top 50% (1,788) | −$548 (−$0.31/acct) | −$547 (−$0.31/acct) | −$546 (−$0.31/acct) | −$543 (−$0.30/acct) |
| top 100% (3,575) | −$1,311 (−$0.37/acct) | −$1,309 (−$0.37/acct) | −$1,306 (−$0.37/acct) | −$1,301 (−$0.36/acct) |

Full grid with coupon and contact costs, ROI and break-even: `data/processed/phase11/economics_sensitivity.csv` (local) and the workbook `excel/campaign_economics.xlsx`.

## 5. What the results show

- **Observed control rates rise only modestly with depth:** 3.91% at the top 5% and 6.35% at the top 100%; accounts added in the last band return at 7.55%. Within the specification's volumes the rate stays low because the model picks each account's least likely category: few targeted accounts would have bought anyway within 60 days.
- **A reminder without a discount** breaks even with a lift of +0.99 pts at every depth: with no coupon, the lift only has to pay for contacts (contact cost ÷ contribution per purchase).
- **A $2.00 coupon** breaks even with a lift of +4.17 pts at the top 5% and +5.76 pts at the top 100%: the coupon takes 39% of each purchase's $5.07 contribution, and the rise with depth is the coupon paid to accounts that would have bought anyway.
- **A $5.00 coupon** takes 99% of the $5.07 contribution of each purchase at the observed purchase value, so no achievable lift breaks even (the break-even rate is above 100% or does not exist).
- **Discount $2.00, assumed effect +2 pts:** net contribution per targeted account is −$0.07 at the top 5% and −$0.12 at the top 100%; coupon cost per incremental purchase rises from $5.91 to $8.35.
- **The profit curve bends** (discount $2.00, effect +5 pts): net contribution peaks at the top 20% ($14) and falls to −$84 at the top 100%, as deeper targeting pays coupons to accounts that would have bought anyway.
- **The owner's worked example loses money** because its coupons go to all 480 treated purchasers, not only the 80 extra ones: it breaks even at a treatment rate of 17.86%, against the assumed 12%.

## 6. Excel workbook

`excel/campaign_economics.xlsx`: inputs (assumptions in blue on yellow, observed inputs in green), the test scenarios, the full sensitivity grid, the profit curve with a chart, break-even and the experiment sizing, all as live formulas, plus a cross-check sheet against the Python values. Excel recalculated the workbook and all 558 outputs agree with Python (money to the cent; rates to 1e-9; sample sizes exactly). The workbook's own cross-check reads: "All 556 outputs agree".

## 7. Phase 11 checks

| Check | Result | Detail |
| --- | --- | --- |
| targeting depths reproduce the Phase 9 targeting lists | pass | 1,752 listed accounts compared; 0 differ |
| every reported targeting depth has at least 30 accounts | pass | 5 depths; smallest 179 |
| net contribution = contribution - coupons - contacts in every scenario | pass | 65 scenarios; 0 differ |
| net contribution is zero at every break-even rate | pass | 19 break-even rates; largest |net| $1.46e-11 |
| each purchase-rate sample size reaches the target power and one account fewer does not | pass | 3 sizings; 0 fail (power 80%) |
| Excel and Python agree to the cent | pass | 558 outputs compared after Excel recalculated the workbook; 0 differ |

Not claimed: any realized saving, any causal effect of a reminder or a coupon, or that the panel's rates hold for a retailer's full customer base.

