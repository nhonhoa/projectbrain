"""``pbrain map``: links.toml parsing, merge across sources, neighbours, CLI, page, hook, /map."""

import json
import threading
import urllib.request

from pbrain import hooks, linkmap, review
from pbrain.config import load

SHOP = """
[[system]]
id = "shop-app"
name = "Shop App"
group = "retail"
desc = "storefront"

[[system]]
id = "billing-api"
kind = "service"
where = "port 7818"

[[link]]
from = "shop-app"
to = ["billing-api", "auth-hub"]
via = "reconcile API"
kind = "api"

[[link]]
from = ["shop-app", "billing-api"]
to = "queue-box"
via = "events"
kind = "queue"
"""


def make(tmp_path, helpers, text=SHOP, shared=None):
    root = tmp_path / "shop-app"
    extends = ""
    if shared is not None:
        extends = f'extends = ["{shared.as_posix()}"]\n'
    helpers.write(root, "pbrain.toml", f'project = "shop-app"\n{extends}')
    (root / "links.toml").unlink(missing_ok=True)
    if text is not None:
        helpers.write(root, "links.toml", text)
    return load(root)


def test_parse_lists_and_auto_systems(tmp_path, helpers):
    data = linkmap.load(make(tmp_path, helpers))
    ids = {s["id"]: s for s in data["systems"]}
    assert set(ids) == {"shop-app", "billing-api", "auth-hub", "queue-box"}
    assert ids["billing-api"]["kind"] == "service" and ids["auth-hub"]["kind"] == "app"
    assert ids["shop-app"]["name"] == "Shop App" and ids["queue-box"]["name"] == "queue-box"
    assert len(data["links"]) == 4 and data["notes"] == []


def test_star_expands_to_apps(tmp_path, helpers):
    text = SHOP + '\n[[link]]\nfrom = "*"\nto = "billing-api"\nvia = "pay"\nkind = "api"\n'
    data = linkmap.load(make(tmp_path, helpers, text))
    pay = {k["from"] for k in data["links"] if k["via"] == "pay"}
    assert pay == {"shop-app", "auth-hub", "queue-box"}


def test_merge_first_definition_wins(tmp_path, helpers):
    shared = tmp_path / "knowledge"
    helpers.write(
        shared,
        "links.toml",
        '[[system]]\nid = "shop-app"\nname = "Other"\n[[system]]\nid = "crm"\nname = "CRM"\n'
        '[[link]]\nfrom = "crm"\nto = "shop-app"\nvia = "export"\nkind = "data"\n',
    )
    data = linkmap.load(make(tmp_path, helpers, shared=shared))
    names = {s["id"]: s["name"] for s in data["systems"]}
    assert names["shop-app"] == "Shop App" and names["crm"] == "CRM"
    assert ("crm", "export", "data") in linkmap.neighbours(data, "shop-app")["used_by"]


def test_hidden_system_and_its_links_are_dropped(tmp_path, helpers):
    text = SHOP + '\n[[system]]\nid = "queue-box"\nhide = true\n'
    data = linkmap.load(make(tmp_path, helpers, text))
    assert "queue-box" not in {s["id"] for s in data["systems"]}
    assert all("queue-box" not in (k["from"], k["to"]) for k in data["links"])
    assert data["hidden"] == ["queue-box"]


def test_package_named_only_in_a_link_becomes_a_package(tmp_path, helpers, monkeypatch):
    from pbrain import consumers

    report = {"package": "billing-api", "source": {"project": "kit"}, "consumers": []}
    monkeypatch.setattr(consumers, "registered_projects", lambda: [])
    monkeypatch.setattr(consumers, "find_sources", lambda projects: {"billing-api": {}})
    monkeypatch.setattr(consumers, "scan", lambda *a: [report, {**report, "package": "auth-hub"}])
    data = linkmap.add_packages(None, linkmap.load(make(tmp_path, helpers)))
    kinds = {s["id"]: s["kind"] for s in data["systems"]}
    assert kinds["auth-hub"] == "package"  # was only named in a link
    assert kinds["billing-api"] == "service"  # declared: kept as written


def test_bad_toml_is_a_note(tmp_path, helpers):
    data = linkmap.load(make(tmp_path, helpers, "[[system\nid ="))
    assert data["systems"] == [] and "ignored" in data["notes"][0]
    assert linkmap.session_line(make(tmp_path, helpers, "[[system\nid =")) == ""


def test_neighbours(tmp_path, helpers):
    data = linkmap.load(make(tmp_path, helpers))
    near = linkmap.neighbours(data, "billing-api")
    assert near["used_by"] == [("shop-app", "reconcile API", "api")]
    assert near["uses"] == [("queue-box", "events", "queue")]


def test_cli_text_and_json(tmp_path, helpers, run_cli):
    root = make(tmp_path, helpers).root
    code, out, _ = run_cli("--root", root, "map")
    assert code == 0 and "uses: billing-api (reconcile API)" in out
    code, out, _ = run_cli("--root", root, "map", "billing-api")
    assert "used by: shop-app (reconcile API)" in out and "uses: queue-box" in out
    code, out, _ = run_cli("--root", root, "map", "--json")
    assert len(json.loads(out)["links"]) == 4
    assert run_cli("--root", root, "map", "nope")[0] == 1


def test_html_is_self_contained(tmp_path, helpers, run_cli):
    root = make(tmp_path, helpers, SHOP + '\n[[system]]\nid = "x"\ndesc = "</script>"\n').root
    target = tmp_path / "out" / "map.html"
    code, out, _ = run_cli("--root", root, "map", "--html", target)
    page = target.read_text(encoding="utf-8")
    assert code == 0 and "reconcile API" in page and "billing-api" in page
    assert "<script src=" not in page and "https://" not in page
    assert page.count("</script>") == 2  # the data cannot close its own tag


def test_session_line(tmp_path, helpers, capsys):
    config = make(tmp_path, helpers)
    line = linkmap.session_line(config)
    assert line.startswith("Liên kết hệ thống: dùng billing-api (reconcile API)")
    assert "queue-box (events)" in line and line.endswith("Xem: pbrain map shop-app")
    assert hooks.session_start(config, {}) == 0
    assert "Liên kết hệ thống" in capsys.readouterr().out


def test_session_line_caps_and_absent(tmp_path, helpers):
    many = "".join(
        f'[[link]]\nfrom = "shop-app"\nto = "t{i}"\nvia = "v"\nkind = "api"\n' for i in range(7)
    )
    assert "+2" in linkmap.session_line(make(tmp_path, helpers, many))
    assert linkmap.session_line(make(tmp_path, helpers, None)) == ""
    other = '[[link]]\nfrom = "a"\nto = "b"\n'
    assert linkmap.session_line(make(tmp_path, helpers, other)) == ""


def test_serve_map_page(tmp_path, helpers):
    config = make(tmp_path, helpers)
    server = review.ReviewServer(("127.0.0.1", 0), [config], use_registry=False)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/map?project=0", timeout=10) as r:
            page = r.read().decode("utf-8")
        assert "reconcile API" in page and '"focus": "shop-app"' in page
    finally:
        server.shutdown()
        server.server_close()
