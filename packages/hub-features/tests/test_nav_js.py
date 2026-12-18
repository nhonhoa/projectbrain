import json
import shutil
import subprocess
from pathlib import Path

import pytest

import hub_features.nav as nav

STATIC = Path(nav.__file__).parent / "static" / "hub_features" / "nav"
SEARCH_JS = STATIC / "search.js"
ENTRIES = [
    {"label": "Order exports", "url": "/e/", "brief": "Export orders", "path": "Sales",
     "keywords": ["download"]},
    {"label": "Orders", "url": "/o/", "brief": "List orders", "path": "Sales", "keywords": ["purchase"]},
    {"label": "Café menu", "url": "/c/", "brief": "Drinks", "path": "Shop", "keywords": ["coffee"]},
    {"label": "Đồ chơi", "url": "/t/", "brief": "Toys", "path": "Shop", "keywords": ["toy", "gift"]},
    {"label": "Inventory", "url": "/i/", "brief": "Stock of orders", "path": "Stock",
     "keywords": ["warehouse"]},
]


QUERIES = {
    "cafe": 8, "CAFÉ": 8, "do choi": 8, "order stock": 8, "order zzz": 8, "order": 8,
    "purchase order": 8, "o": 2, "   ": 8,
}


@pytest.fixture(scope="module")
def found():
    """All queries answered by one node process (starting node is slow on some machines)."""
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    script = (
        "const s=require(process.argv[1]);const e=JSON.parse(process.argv[2]);"
        "const q=JSON.parse(process.argv[3]);"
        "console.log(JSON.stringify(q.map(([t,n])=>s.search(e,t,n).map(x=>x.label))))"
    )
    out = subprocess.run(
        ["node", "-e", script, str(SEARCH_JS), json.dumps(ENTRIES), json.dumps(list(QUERIES.items()))],
        capture_output=True, check=True,
    )
    return dict(zip(QUERIES, json.loads(out.stdout.decode("utf-8")), strict=True))


def test_normalize_strips_accents_and_d_stroke(found):
    assert found["cafe"] == ["Café menu"] and found["CAFÉ"] == ["Café menu"]
    assert found["do choi"] == ["Đồ chơi"]


def test_all_tokens_must_match(found):
    assert found["order stock"] == ["Inventory"]
    assert found["order zzz"] == []


def test_ranking_label_start_before_contains_before_other(found):
    assert found["order"] == ["Order exports", "Orders", "Inventory"]
    assert found["purchase order"][0] == "Orders"


def test_limit_and_empty_query(found):
    assert len(found["o"]) == 2
    assert found["   "] == []


def test_script_never_writes_html():
    text = SEARCH_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in text and "insertAdjacentHTML" not in text
