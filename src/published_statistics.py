"""Statistics published in the dataset paper, recomputed from the analysis copy (owner's request, D-062).

Stage
  published_statistics  computes, with the paper's own definitions, the statistics in
                        Berke et al. (2024), Scientific Data 11:491: the approved
                        survey fields of Table 2 and the account-usage rows of Table 5
                        (counts over all 5,027 respondents, read from stg.survey, which
                        holds only the seven approved fields), Tables 7-12 (purchases
                        per user, spend per user, unit prices, top products and
                        categories, gift-card purchases) and the number of users with a
                        non-gift-card purchase in January 2018 - October 2022.
                        Writes mart.published_statistics. The comparison with the
                        published values belongs to the test suite; the pipeline
                        never reads them.

Definitions (from the paper's text and the authors' notebook
data-analysis/descriptive-statistics-and-validation.ipynb):
- a purchase is a row of the purchase file, over the whole file (every date);
- Table 8 "total spend per user" is the sum of unit prices (quantity is not applied);
- Tables 10 and 11 count rows as purchases and price x quantity as spend; Table 10
  excludes gift cards, Table 11 does not;
- gift cards, text rule: a title containing "gift card", "gift code", "digital code" or
  "amazon reload" (case-insensitive); code rule: the same, or Category = GIFT_CARD.
Both gift-card rules are kept because the paper uses them in different places. The text's
40,368 gift-card purchases count the code rule within January 2018 - October 2022, beside
all-date totals (1,850,717 purchases, 3,220 users) in the same sentence (D-063).
`published_values` says how many published values each statistic stands for (a survey row
is a count and a percent); their sum is the number of published values checked.
"""

from __future__ import annotations

from src.context import StageContext, StageError

GC_TEXT = "regexp_matches(lower(coalesce(title, '')), 'gift card|gift code|digital code|amazon reload')"
GC_CODE = f"(category = 'GIFT_CARD' OR {GC_TEXT})"
SURVEY_FIELDS = {"table 2": ["age_group", "income_bracket", "education"],
                 "table 5": ["account_sharing", "household_size", "shopping_frequency"]}


def _distribution(table_ref: str, sql: str, quantiles=(0.25, 0.5, 0.75)) -> str:
    """pandas describe(): count, mean, sample standard deviation, min, linear-interpolated quantiles, max."""
    stats = ([("count", "COUNT(v)"), ("mean", "AVG(v)"), ("std", "STDDEV_SAMP(v)"), ("min", "MIN(v)")]
             + [(f"p{round(x * 100)}", f"QUANTILE_CONT(v, {x})") for x in quantiles] + [("max", "MAX(v)")])
    return "(" + " UNION ALL ".join(f"SELECT '{table_ref}' AS table_ref, '{name}' AS statistic, '' AS label, "
                                    f"CAST({expr} AS DOUBLE) AS value FROM ({sql}) AS t(v)" for name, expr in stats) + ")"


def published_statistics(ctx: StageContext) -> None:
    con, cfg = ctx.con, ctx.cfg
    source = cfg["sources"]["analysis_source"]
    raw = f"raw.{source}_purchases"
    tables = {f"{s}.{t}" for s, t in con.execute("SELECT table_schema, table_name FROM information_schema.tables").fetchall()}
    for needed in (raw, "stg.survey"):
        if needed not in tables:
            raise StageError(f"{needed} does not exist; run audit_raw and clean_purchases first")
    start, end = cfg["analysis"]["start_date"].isoformat(), cfg["analysis"]["end_date"].isoformat()
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE paper_purchases AS
        SELECT "Survey ResponseID" AS user_id, TRY_CAST("Order Date" AS DATE) AS order_date,
               TRY_CAST("Purchase Price Per Unit" AS DOUBLE) AS price, TRY_CAST("Quantity" AS DOUBLE) AS quantity,
               "Title" AS title, "ASIN/ISBN (Product Code)" AS product, "Category" AS category
        FROM {raw}""")
    parts = [
        _distribution("table 7", "SELECT COUNT(*) FROM paper_purchases GROUP BY user_id"),
        _distribution("table 8", "SELECT SUM(price) FROM paper_purchases GROUP BY user_id"),
        _distribution("table 9", "SELECT price FROM paper_purchases"),
        _distribution("table 12", f"SELECT COUNT(order_date) FROM paper_purchases WHERE {GC_CODE} GROUP BY user_id",
                      (0.25, 0.5, 0.75, 0.99)),
    ]
    con.execute("CREATE OR REPLACE TABLE mart.published_statistics (table_ref VARCHAR, statistic VARCHAR, "
                "label VARCHAR, value DOUBLE, published_values INTEGER)")
    for part in parts:
        # Tables 7-9 do not print a count; Table 12 does.
        con.execute(f"INSERT INTO mart.published_statistics SELECT *, CASE WHEN statistic = 'count' AND "
                    f"table_ref <> 'table 12' THEN 0 ELSE 1 END FROM {part}")
    # Tables 10 and 11: top 5 by distinct users (ties broken by product code or category name).
    tops = {
        "table 10": f"""SELECT product AS key, COUNT(DISTINCT user_id) AS users, COUNT(*) AS purchases,
                               SUM(price * quantity) AS spend
                        FROM paper_purchases WHERE NOT {GC_TEXT} AND product IS NOT NULL GROUP BY product""",
        "table 11": """SELECT category AS key, COUNT(DISTINCT user_id) AS users, COUNT(*) AS purchases,
                              SUM(price * quantity) AS spend
                       FROM paper_purchases WHERE category IS NOT NULL GROUP BY category""",
    }
    for table_ref, sql in tops.items():
        con.execute(f"""
            INSERT INTO mart.published_statistics
            WITH top AS (SELECT *, ROW_NUMBER() OVER (ORDER BY users DESC, key) AS r FROM ({sql}) QUALIFY r <= 5)
            SELECT '{table_ref}', 'rank ' || r || ' users', key, users, 1 FROM top
            UNION ALL SELECT '{table_ref}', 'rank ' || r || ' purchases', key, purchases, 1 FROM top
            UNION ALL SELECT '{table_ref}', 'rank ' || r || ' spend', key, spend, 1 FROM top""")
    # Gift-card totals under both rules, and users with a non-gift-card purchase in the analysis window.
    # Published in the text: 3,220 gift-card users (code rule, every date), 5,014 users without gift cards (title
    # rule, analysis window) and 40,368 gift-card purchases (code rule, analysis window; D-063).
    for rule, cond in (("text rule", GC_TEXT), ("code rule", GC_CODE)):
        code = 1 if rule == "code rule" else 0
        con.execute(f"""
            INSERT INTO mart.published_statistics
            SELECT 'text', 'gift-card purchases, {rule}', '', COUNT(*), 0 FROM paper_purchases WHERE {cond}
            UNION ALL
            SELECT 'text', 'gift-card purchases {start} to {end}, {rule}', '', COUNT(*), {code}
            FROM paper_purchases WHERE {cond} AND order_date BETWEEN DATE '{start}' AND DATE '{end}'
            UNION ALL
            SELECT 'text', 'gift-card users, {rule}', '', COUNT(DISTINCT user_id), {code}
            FROM paper_purchases WHERE {cond}
            UNION ALL
            SELECT 'text', 'users without gift cards {start} to {end}, {rule}', '', COUNT(DISTINCT user_id), {1 - code}
            FROM paper_purchases WHERE NOT {cond} AND order_date BETWEEN DATE '{start}' AND DATE '{end}'""")
    # Survey counts: approved fields only, from the staging table that holds nothing else.
    for table_ref, fields in SURVEY_FIELDS.items():
        for field in fields:
            # Each survey row is published as a count and a percent.
            con.execute(f"""INSERT INTO mart.published_statistics
                            SELECT '{table_ref}', '{field}', CAST({field} AS VARCHAR), COUNT(*), 2
                            FROM stg.survey GROUP BY {field}""")
        con.execute(f"INSERT INTO mart.published_statistics SELECT '{table_ref}', 'respondents', '', COUNT(*), 0 "
                    "FROM stg.survey")
    n = con.execute("SELECT COUNT(*) FROM mart.published_statistics").fetchone()[0]
    for table_ref, statistic, label, value in con.execute(
            "SELECT table_ref, statistic, label, value FROM mart.published_statistics "
            "WHERE table_ref IN ('table 7', 'table 8', 'text') "
            "ORDER BY table_ref, statistic").fetchall():
        ctx.log(f"  {table_ref:9s} {statistic:55s} {value:,.2f}")
    checked = con.execute("SELECT SUM(published_values) FROM mart.published_statistics").fetchone()[0]
    ctx.log(f"  {n} statistics written to mart.published_statistics, standing for {checked} published values "
            "(compared with the paper by the tests)")
