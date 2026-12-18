---
title: One menu registry for navbar, guide and feature search
summary: Every page is declared once in a menu registry that drives the navbar, the user guide and a permission-filtered quick search.
when: adding, moving or renaming a page or route in a web app with a navigation menu, user guide or feature search
---
A Django project uses the shared package `hub-features` (sub-app `hub_features.nav`), installed from
its tag (`pip install "hub-features @ git+https://github.com/nhonhoa/projectbrain@hub-features-vX.Y.Z#subdirectory=packages/hub-features"`;
the package README has the exact setup). Do not write a second menu builder, guide page or search
box. Other stacks follow the same rules with their own code.

1. Declare every user-facing page once, in one data registry (a list of nodes in code), never as
   markup in the layout template. Each node carries: `label`, an optional short `menu_label`,
   `icon`, the route name, the permission code it needs (none for a page every signed-in user
   may open), `brief` (one sentence, shown in search results), `desc` (2-4 sentences, shown on the
   guide page), `keywords` (synonyms and the words users actually type) and optional `children`.
   Group nodes have only `label`, `icon` and `children`.
2. A new page is not done until its node is in the registry with `brief`, `desc` and `keywords`:
   that is what puts it in the navbar, the guide and the search for the users allowed to open it.
3. Build three views from the same registry with the same permission set, computed once per
   request: the navbar (tree), the user-guide page (one section per group, each entry with its
   description, a link and an anchor) and the quick-search index (flat: label, url, brief, path,
   keywords; leave `desc` out to keep it small).
4. Filter on the server. The page and the embedded search index contain only entries the user may
   open, so nothing hidden is left to unhide in the browser. A parent the user may not open but
   with allowed children stays as a non-clickable label; a group with no allowed entry disappears.
5. The menu only hides; the route itself still checks permission (middleware or decorator mapping
   route name to permission codes, deny by default). Hiding a link is not access control.
6. Keep the permission catalog (code -> routes) and the menu registry linked by tests, not by
   discipline: every named route is either in the catalog or on an explicit public list; every
   catalog code appears in the menu; every menu code exists; every route name resolves; every node
   has `brief`, `desc` and `keywords`; keywords are normalised; the layout template holds no
   hardcoded menu link; every public page is in the registry or on an exemption list with a reason.
   With `hub_features.nav` this is one test calling `hub_features.nav.testing.assert_nav_consistent`.
7. Quick search: normalise both sides the same way (lower case, strip diacritics, language-specific
   letters such as Vietnamese `đ` -> `d`), split the query into words and require all of them.
   Rank label prefix > label contains > keyword prefix > other text, show a short top list, and
   give it a keyboard shortcut (Ctrl/Cmd+K), arrow keys, Enter and Esc. Escape every text before
   inserting it into the page, even registry text.
8. Write `keywords` in the form users type (for Vietnamese: without accents) and include the
   business synonyms people use for that page, not only the words of its title.
