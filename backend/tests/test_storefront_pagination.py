# backend/tests/test_storefront_pagination.py
# Tests for storefront pagination and the category filter (Danovan Golding, Iteration 4).
#
# What is tested:
#   - The Storefronts page shows 4 storefronts per page, and a new page starts at the 5th.
#   - Previous / Next move between pages and are disabled at the first / last page.
#   - The page number is kept in the URL (?page=2) so Back returns to the same page.
#   - A category card on All Categories (?category=Vintage) filters the storefront list,
#     the Clear button removes the filter, and search stays inside the chosen category.
#   - The Storefronts and Explore Brands pages contain the controls the script needs.
#
# The paging logic lives in static/js/storefront.js, which runs in the browser. The behaviour
# tests run that real file under Node.js with a small fake page and fake storefront data,
# so they need no browser and no database. They are skipped if Node.js isn't installed.
# The page tests at the bottom use the Flask test client like the other tests here.

import json
import os
import re
import shutil
import subprocess
import sys

import pytest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for path in (PROJECT_ROOT, BACKEND_ROOT):
    if path not in sys.path:
        sys.path.append(path)

STOREFRONT_JS = os.path.join(PROJECT_ROOT, "static", "js", "storefront.js")
NODE = shutil.which("node")

# A tiny fake browser page for storefront.js: just the elements and calls it uses.
# It loads the real script, waits for it to "fetch" the storefronts, then performs the
# requested clicks and prints what the page shows after each step as JSON.
HARNESS = r"""
const fs = require('fs');
const scenario = JSON.parse(process.argv[2]);

function el(id) {
  return {
    id, children: [], textContent: '', disabled: false, hidden: false, style: {}, className: '',
    listeners: {}, value: '',
    addEventListener(type, fn) { this.listeners[type] = fn; },
    replaceChildren(...kids) { this.children = kids; },
    append(...kids) { this.children.push(...kids); },
    appendChild(kid) { this.children.push(kid); },
    querySelector() { return el('inner'); },
    scrollIntoView() {},
    classList: { add() {}, remove() {}, toggle() {} },
    set innerHTML(html) { this.html = html; },
    get innerHTML() { return this.html || ''; },
  };
}

const els = {};
for (const id of ['storefrontGrid', 'prevPageBtn', 'nextPageBtn', 'pageIndicator',
                  'categoryFilterBar', 'searchInput']) els[id] = el(id);

let url = '/storefronts' + (scenario.query || '');
global.window = {
  location: {
    get search() { return url.includes('?') ? url.slice(url.indexOf('?')) : ''; },
    pathname: '/storefronts', origin: 'http://localhost', href: '',
  },
};
global.history = { replaceState(_state, _title, next) { url = next; } };
global.document = {
  getElementById: id => els[id] || null,
  querySelector: () => null,
  createElement: () => el('new'),
  addEventListener() {},
};
global.fetch = async () => ({ ok: true, json: async () => scenario.stores });

function snapshot() {
  const grid = els.storefrontGrid.children;
  const cards = grid.map(c => (c.innerHTML.match(/storefront-name">([^<]*)</) || [])[1]).filter(Boolean);
  const message = grid.length && !cards.length ? grid[0].textContent : null;
  const bar = els.categoryFilterBar;
  return {
    url,
    indicator: els.pageIndicator.textContent,
    cards,
    message,
    prevDisabled: els.prevPageBtn.disabled,
    nextDisabled: els.nextPageBtn.disabled,
    filterShown: !bar.hidden,
    filterText: bar.hidden ? null : (bar.children[0] || {}).textContent,
  };
}

eval(fs.readFileSync(scenario.script, 'utf8'));

setTimeout(() => {
  const states = [snapshot()];
  for (const action of scenario.actions || []) {
    if (action === 'next') els.nextPageBtn.listeners.click();
    else if (action === 'prev') els.prevPageBtn.listeners.click();
    else if (action === 'clear') els.categoryFilterBar.children[1].listeners.click();
    else if (action.startsWith('search:')) {
      els.searchInput.value = action.slice(7);
      els.searchInput.listeners.input();
    }
    states.push(snapshot());
  }
  console.log(JSON.stringify(states));
}, 50);
"""


def make_stores(categories):
    """One fake storefront per entry, named Store 1, Store 2, ... with that category text."""
    return [
        {"id": i + 1, "brand_name": f"Store {i + 1}", "categories": cats, "item_count": 1}
        for i, cats in enumerate(categories)
    ]


# 9 storefronts: 6 Streetwear, 2 Vintage, 1 Retro
NINE = make_stores(["Streetwear", "Streetwear", "Vintage", "Streetwear", "Retro",
                    "Streetwear", "Vintage", "Streetwear", "Streetwear"])


@pytest.fixture
def run_page(tmp_path):
    """Runs storefront.js with the given storefronts, URL query and clicks; returns each state."""
    if not NODE:
        pytest.skip("Node.js is not installed, so the storefront.js behaviour tests can't run.")
    harness = tmp_path / "harness.js"
    harness.write_text(HARNESS, encoding="utf-8")

    def run(stores, query="", actions=()):
        scenario = {"script": STOREFRONT_JS, "stores": stores, "query": query, "actions": list(actions)}
        result = subprocess.run([NODE, str(harness), json.dumps(scenario)],
                                capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout.strip().splitlines()[-1])

    return run


# ---------------------------------------------------------------- paging

def test_first_page_shows_four_storefronts(run_page):
    page = run_page(NINE)[0]
    assert page["cards"] == ["Store 1", "Store 2", "Store 3", "Store 4"]
    assert page["indicator"] == "Page 1 of 3"
    assert page["prevDisabled"] is True
    assert page["nextDisabled"] is False


def test_next_and_previous_move_between_pages(run_page):
    first, second, third, back = run_page(NINE, actions=["next", "next", "prev"])
    assert second["cards"] == ["Store 5", "Store 6", "Store 7", "Store 8"]
    assert second["indicator"] == "Page 2 of 3"
    assert second["prevDisabled"] is False and second["nextDisabled"] is False
    assert third["cards"] == ["Store 9"]
    assert third["indicator"] == "Page 3 of 3"
    assert third["nextDisabled"] is True
    assert back["indicator"] == "Page 2 of 3"


def test_next_does_nothing_past_the_last_page(run_page):
    last = run_page(NINE, actions=["next", "next", "next"])[-1]
    assert last["indicator"] == "Page 3 of 3"
    assert last["cards"] == ["Store 9"]


@pytest.mark.parametrize("count, pages", [(1, 1), (4, 1), (5, 2), (8, 2), (9, 3)])
def test_a_new_page_starts_after_every_four_storefronts(run_page, count, pages):
    page = run_page(make_stores(["Casual"] * count))[0]
    assert page["indicator"] == f"Page 1 of {pages}"
    assert len(page["cards"]) == min(count, 4)
    assert page["nextDisabled"] is (pages == 1)


def test_page_number_is_kept_in_the_url(run_page):
    after_next = run_page(NINE, actions=["next"])[-1]
    assert after_next["url"] == "/storefronts?page=2"
    reopened = run_page(NINE, query="?page=3")[0]
    assert reopened["indicator"] == "Page 3 of 3"
    assert reopened["cards"] == ["Store 9"]


def test_page_number_past_the_end_shows_the_last_page(run_page):
    page = run_page(NINE, query="?page=99")[0]
    assert page["indicator"] == "Page 3 of 3"


def test_no_storefronts_shows_one_empty_page(run_page):
    page = run_page([])[0]
    assert page["indicator"] == "Page 1 of 1"
    assert page["message"] == "No storefronts yet."
    assert page["prevDisabled"] is True and page["nextDisabled"] is True


# ---------------------------------------------------------------- category filter

def test_category_link_shows_only_that_category(run_page):
    page = run_page(NINE, query="?category=Streetwear")[0]
    assert page["cards"] == ["Store 1", "Store 2", "Store 4", "Store 6"]
    assert page["indicator"] == "Page 1 of 2"          # 6 Streetwear stores = 2 pages
    assert page["filterShown"] is True
    assert page["filterText"] == "Category: Streetwear"


def test_paging_works_inside_a_category(run_page):
    second = run_page(NINE, query="?category=Streetwear", actions=["next"])[-1]
    assert second["cards"] == ["Store 8", "Store 9"]
    assert second["indicator"] == "Page 2 of 2"
    assert second["url"] == "/storefronts?category=Streetwear&page=2"


def test_category_matches_any_of_a_stores_categories_and_ignores_case(run_page):
    stores = make_stores(["Casual, Vintage", "Retro", ["Accessories", "Vintage"]])
    page = run_page(stores, query="?category=vintage")[0]
    assert page["cards"] == ["Store 1", "Store 3"]


def test_clear_removes_the_category_filter(run_page):
    cleared = run_page(NINE, query="?category=Streetwear&page=2", actions=["clear"])[-1]
    assert cleared["filterShown"] is False
    assert cleared["indicator"] == "Page 1 of 3"
    assert cleared["cards"] == ["Store 1", "Store 2", "Store 3", "Store 4"]
    assert cleared["url"] == "/storefronts"


def test_search_stays_inside_the_category_and_restarts_at_page_one(run_page):
    searched = run_page(NINE, query="?category=Streetwear", actions=["next", "search:Store 1"])[-1]
    assert searched["cards"] == ["Store 1"]               # Store 1 is Streetwear; no others match
    assert searched["indicator"] == "Page 1 of 1"
    assert searched["filterShown"] is True


def test_empty_category_says_so(run_page):
    page = run_page(NINE, query="?category=Athleisure")[0]
    assert page["message"] == "No storefronts in Athleisure yet."
    assert page["indicator"] == "Page 1 of 1"


def test_card_text_is_escaped_not_run_as_html(run_page):
    page = run_page(make_stores(["Casual"]) + [{"id": 2, "brand_name": "<img src=x onerror=alert(1)>",
                                                 "categories": "Casual", "item_count": 1}])[0]
    assert page["cards"][1] == "&lt;img src=x onerror=alert(1)&gt;"


# ---------------------------------------------------------------- the pages themselves

@pytest.fixture
def client():
    from app import create_app
    app = create_app()
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    return app.test_client()


@pytest.mark.parametrize("path", ["/storefronts", "/explore_brands"])
def test_pages_have_the_pagination_controls(client, path):
    html = client.get(path).get_data(as_text=True)
    for element_id in ('id="prevPageBtn"', 'id="nextPageBtn"', 'id="pageIndicator"', 'id="storefrontGrid"'):
        assert element_id in html
    assert "js/storefront.js" in html


def test_storefront_page_has_the_category_filter_bar(client):
    html = client.get("/storefronts?category=Vintage").get_data(as_text=True)
    assert 'id="categoryFilterBar"' in html


def test_category_link_opens_the_storefront_page(client):
    response = client.get("/storefronts?category=Vintage")
    assert response.status_code == 200
    assert "Storefronts" in response.get_data(as_text=True)


def test_category_cards_match_the_categories_sellers_can_pick():
    # The filter compares names exactly, so every card on All Categories must be a category a
    # seller can choose when creating a storefront, and the other way round.
    with open(os.path.join(PROJECT_ROOT, "templates", "all_categories.html"), encoding="utf-8") as f:
        cards = set(re.findall(r'\["([^"]+)",\s*"', f.read()))
    with open(os.path.join(PROJECT_ROOT, "templates", "create_storefront.html"), encoding="utf-8") as f:
        choices = set(re.findall(r'name="categories" value="([^"]+)"', f.read()))
    assert cards, "no category cards found on All Categories"
    assert cards == choices
