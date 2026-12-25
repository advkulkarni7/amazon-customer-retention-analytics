# Dashboard walkthrough script and recording plan

> **Status.** The seven pages are built: record from the packaged workbook, `dashboards/tableau/amazon_customer_retention_dashboards.twbx`, opened in Tableau Desktop (D-065). Do not record or share the video before the owner approves. Figures are provisional (Kaggle copy; Harvard comparison pending, D-031) and use merged gift-card labels; read them from the dashboards at recording time, and if they differ from this script, the dashboards win.

Target length: about two and a half minutes, spoken at a relaxed pace. Each section names the dashboard, what is on screen and what to say.

## Script

**0:00 – Executive Overview (KPI tiles, monthly trend).**
"This project asks a simple retention question: when a customer stops buying in a category for 90 days, are they really lapsing? The data are Amazon purchase histories volunteered by 5,015<!--fig:analyzed_shoppers--> U.S. shoppers: 1,737,058<!--fig:analyzed_records--> analyzed purchase records over 58<!--fig:analysis_months--> months, from an audited 1,850,717<!--fig:raw_records--> raw records. The volunteers all still had active accounts, so this is a sample, not Amazon's customer base."

**0:20 – Churn and Inactivity Diagnostics (Headline 1 band, threshold parameter).**
"Here is the 90-day rule applied to categories. It flags 98.1%<!--fig:h1_flagged_share--> of accounts. But 89.8%<!--fig:h1_active_elsewhere_share--> of those were buying something else in the same 90 days, about the same as the 90.0%<!--fig:h1_active_overall_share--> active overall." *(Move the Inactivity threshold control from 30 to 270 days.)* "Moving the threshold trades precision for recall, but no single number fits every category."

**0:50 – Seasonality and Demand Planning (signature return curves, seasonal heatmap).**
"That's because categories run on different clocks. These curves show the chance of coming back by days since the last purchase. Replenishable categories come back within weeks. Calendars come back a year later: 76<!--fig:calendar_skipped_jan_oct--> of 84<!--fig:calendar_next_holiday_returners--> repeat calendar buyers bought nothing in between, so a 90-day rule would call them lost." *(Point to the heatmap.)* "The heatmap shows which categories peak in November and December."

**1:15 – Predictive Targeting and Campaign Economics (targeting precision, replenishable set).**
"For the categories a win-back campaign should target, replenishables, a model using purchase history picks lapsed relationships with 88.2%<!--fig:tgt_rep_extended--> precision, against 72.1%<!--fig:tgt_rep_recency--> for a simple recency rule and a 64.9%<!--fig:tgt_rep_population--> population average. That finds who is lapsing. It doesn't prove an offer would bring them back."

**1:40 – Financial simulator (break-even band, per-1,000 view).**
"So would a campaign pay? The break-even band shows the lift each offer needs. A reminder needs about +0.99 pts<!--fig:be_reminder--> in the purchase rate. A $2 coupon needs +3.81 pts<!--fig:be_coupon2-->, because coupons also go to people who would have bought anyway. A $5 coupon never pays at this basket size." *(Change the Discount control and show the net per 1,000 accounts updating.)* "These are simulations with labelled assumptions, not savings."

**2:05 – Close (experiment design note, methodology page).**
"The recommendation: retire the universal 90-day rule, judge inactivity by each category's own cycle, lead with reminders, and run a three-arm test before scaling: business as usual, reminder, and reminder with discount. Everything here is reproducible from the pipeline, with tests, and every dashboard number traces back to the database."

## Recording plan

| Item | Plan |
|---|---|
| Prerequisites | The packaged workbook open in Tableau Desktop (the free edition is enough); the Harvard comparison passed or the D-031 wording approved; the owner's approval before the video is shared |
| Tool | Screen recorder with system audio off and a separate microphone track (for example the Windows Game Bar or OBS Studio) |
| Format | 1920 × 1080, 30 fps, MP4; record each page at 100% zoom in presentation mode; pages are 1400 × 1600 (Seasonality 1400 × 1800), so scroll slowly within a page |
| Preparation | Close notifications; set every parameter to its default; open the dashboards in the order of the script; keep the provisional footer visible |
| Takes | One rehearsal, then record section by section; keep each section under 30 seconds and join them in a simple editor |
| Captions | Add captions from this script; show the provisional label in the first and last frames |
| Checks before sharing | Every spoken number matches the dashboard on screen; no customer-level data or file paths visible; the video says "simulated" wherever money appears |
| Storage | Keep the recording out of the repository; link to it from the README only after the owner approves |
