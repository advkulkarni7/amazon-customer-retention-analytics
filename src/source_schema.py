"""Expected column layouts of the source files.

The purchase columns are documented in the data descriptor's sample rows
(Berke et al.; arXiv 2404.13172, Appendix D). Survey columns are confirmed
against the real files in Phase 1.
"""

PURCHASE_COLUMNS = (
    "Order Date",
    "Purchase Price Per Unit",
    "Quantity",
    "Shipping Address State",
    "Title",
    "ASIN/ISBN (Product Code)",
    "Category",
    "Survey ResponseID",
)

SURVEY_KEY = "Survey ResponseID"
