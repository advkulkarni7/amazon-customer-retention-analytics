"""The GitHub Pages project page (index.html) and the layout of the documents it links to (D-070).

Every number on the page is checked against docs/public_figures.csv with the other public documents
(tests/test_public_figures.py); these tests cover what is specific to the page: the required figures, the dashboards,
links that resolve in the repository, no third-party resources, and the HTML side of the number check."""

import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from src.config import PROJECT_ROOT, load_config
from src.public_figures import check_documents, html_text, read_figures

PAGE = PROJECT_ROOT / "index.html"
LAYOUT = PROJECT_ROOT / "_layouts" / "default.html"
PAGES = ("01_overview", "02_retention", "03_churn", "04_seasonality", "05_segments", "06_targeting",
         "07_methodology")
LINK_HOSTS = {"github.com", "doi.org", "public.tableau.com"}   # external sites the page may link to (never load from)
TABLEAU_PUBLIC = "https://public.tableau.com/app/profile/advait.kulkarni1696/viz/AmazonCustomerRetentionAnalytics/ExecutiveOverview"  # D-071


class Collector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[tuple[str, str, str]] = []      # (tag, attribute, value)
        self.ids: set[str] = set()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name == "id" and value:
                self.ids.add(value)
            if name in ("href", "src") and value is not None:
                self.links.append((tag, name, value))


@pytest.fixture(scope="module")
def page():
    return PAGE.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def parsed(page):
    c = Collector()
    c.feed(page)
    return c


def test_page_quotes_the_required_figures(page):
    """Audited raw beside analyzed counts, the targeting comparison with its population, and the unsuccessful
    hypotheses, as in the README."""
    for fid in ("raw_records", "raw_participants", "analyzed_records", "analyzed_shoppers", "analysis_months",
                "h1_flagged_share", "h1_active_elsewhere_share", "tgt_rep_extended", "tgt_rep_recency",
                "tgt_rep_population", "auc_behavioral", "auc_repeat_rate"):
        assert f"<!--fig:{fid}-->" in page, fid
    text = html_text(page)
    assert "Hypotheses that did not hold" in text
    assert "Selection bias" in text and "Inactivity is not churn" in text and "Kaggle" in text
    assert "laceholder" not in page and "71.2" not in page and "77.6" not in page


def test_page_shows_every_dashboard_and_the_workbook(parsed):
    targets = {v for _, _, v in parsed.links}
    for p in PAGES:
        assert f"dashboards/screenshots/{p}.png" in targets, p
    assert "dashboards/tableau/amazon_customer_retention_dashboards.twbx" in targets


def test_page_links_the_interactive_dashboards(page):
    """The hero and the dashboards section open the Tableau Public viz in a new tab (D-071)."""
    links = re.findall(r'<a\b[^>]*href="' + re.escape(TABLEAU_PUBLIC) + r'"[^>]*>([^<]*)</a>', page)
    assert len(links) >= 2 and all(text == "Open the interactive dashboards" for text in links), links
    for tag in re.findall(r'<a\b[^>]*href="' + re.escape(TABLEAU_PUBLIC) + r'"[^>]*>', page):
        assert 'target="_blank"' in tag and 'rel="noopener"' in tag, tag


def test_relative_links_resolve_in_the_repository(parsed):
    """A link to a Markdown document uses the .html name GitHub Pages gives it; fragments name an id on the page."""
    for tag, attr, value in parsed.links:
        parts = urlsplit(value)
        if parts.scheme:
            continue
        if not parts.path or parts.path == "./":
            assert not parts.fragment or parts.fragment in parsed.ids, value
            continue
        target = PROJECT_ROOT / parts.path
        if target.suffix == ".html" and target.name != "index.html":
            target = target.with_suffix(".md")
        assert target.is_file(), f"{tag} {attr}={value}"


def test_page_loads_nothing_from_other_sites(parsed):
    """Styles, scripts and images are served from the repository; external links go only to GitHub and the DOI."""
    for tag, attr, value in parsed.links:
        parts = urlsplit(value)
        if not parts.scheme:
            continue
        assert parts.scheme == "https", value
        assert tag == "a" and attr == "href", f"{tag} loads {value}"
        assert parts.hostname in LINK_HOSTS, value


def test_page_holds_no_local_paths_or_addresses(page):
    assert not re.search(r"(?<![A-Za-z])[A-Za-z]:[\\/]|/Users/|AppData|@[\w-]+\.(?:edu|com|org)\b", page)


def test_layout_links_back_to_the_page_and_loads_only_local_styles():
    layout = LAYOUT.read_text(encoding="utf-8")
    assert "{{ '/' | relative_url }}" in layout and "{{ content }}" in layout
    assert "{{ '/assets/css/site.css' | relative_url }}" in layout
    assert not re.search(r"<(?:script|link)[^>]+(?:src|href)=\"https?://", layout)
    config = (PROJECT_ROOT / "_config.yml").read_text(encoding="utf-8")
    assert "theme:" not in config                         # the layout replaces the theme


def test_html_check_reads_visible_text_only(tmp_path):
    figures = read_figures()
    cfg = load_config()
    shown = {f["figure_id"]: f["display"] for f in figures}
    doc = tmp_path / "page.html"
    good = (f"<html><head><title>T</title><style>.a {{ width: 1234px; }}</style></head><body>"
            f"<p class=\"v\">{shown['h1_flagged_share']}<!--fig:h1_flagged_share--></p>"
            f"<img src=\"a.png\" width=\"1400\" height=\"1600\"><!-- note 4242 -->"
            f"<script>var n = 5150;</script><p>after 90 days &amp; more</p></body></html>")
    doc.write_text(good, encoding="utf-8")
    assert check_documents(figures, cfg, [doc]) == []
    doc.write_text(good.replace("after 90 days", "after 91.7% of days"), encoding="utf-8")
    assert any("untraced" in p for p in check_documents(figures, cfg, [doc]))
    doc.write_text(good.replace(shown["h1_flagged_share"] + "<!--", "97.9%<!--"), encoding="utf-8")
    assert any("should read" in p for p in check_documents(figures, cfg, [doc]))
