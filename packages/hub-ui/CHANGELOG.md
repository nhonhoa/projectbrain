# Changelog

## 2.6.0

### Added

- `hub_ui/hub-select.js`: `HubSelect`, a row-selection column with a "select all / none" checkbox in the header
  (standalone, loaded like `hub-grid.js`: `<script src=".../hub-select.js">`; no CSS file). Declared with attributes:
  `table[data-hub-select="<row checkbox selector>"]`, `th[data-hub-select-all]` (checkbox is inserted; any element
  with `data-hub-select-all` + `data-hub-select-for="#tableId"` outside the table drives the same table),
  `data-hub-select-bar="#id"` (shown with `hidden` only while something is selected), `data-hub-select-count="#id"`
  ("Đã chọn N"). Two scopes, `data-hub-select-scope`: `visible` (default; the shown, enabled rows; rows loaded later
  are not selected) and `filter` (every row matching the current filter, loaded or not: GET
  `data-hub-select-ids-url` with the params of the surrounding `HubGrid` (`grid.params()`), answer
  `{"ids": [...], "total": N}`; the selection is a Set of values, rows loaded later are ticked, count reads
  "Đã chọn N (theo bộ lọc)"). A `hubgrid:change` (not the initial one) clears the selection. API:
  `HubSelect.get(tableOrSelector)`, `HubSelect.clear(...)`, `HubSelect.init(root)`; events on the table
  `hub-select:change` (`detail {count, values, scope}`) and `hub-select:error` (`detail {error}`).
  A checkbox counts as shown when no `hidden` / inline `display: none` applies and, where the page has a layout
  (the table itself has a box), it has a box too (`getClientRects().length > 0`): a table layout and a card layout
  sharing one frame and one checkbox class, one hidden by `d-none` or a media query, no longer count a row twice
  (twins with the same value are kept equal and counted once; a debounced `resize` recounts). Without a layout
  (jsdom, hidden tab) only the inline check decides.
  Supersedes `HubDom.selectAll` / `syncBulkBar` (fixed element ids), which stay unchanged.

No change to existing modules.

## 2.5.1

### Fixed

- `HubLazyRows`: `scroller` also matches a descendant of `list` (a table whose scrolling box lives inside the
  container that is refreshed), not only an ancestor.

## 2.5.0

### Added

- `HubLazyRows` (`hub-ui.js`): lazy loading ahead of the end of a long list. `HubLazyRows.attach({list, row,
  scroller, hasMore, load, prefetchRows = 15, margin = "600px 0px"})` watches the row `prefetchRows` from the
  bottom with an `IntersectionObserver` and calls `load()` when it comes near, so the next chunk is already on
  its way before the user reaches the last row (no stall at the end). `observe()` re-targets after each change
  of the rows. The observer root is the closest `scroller` when it really scrolls, else the viewport.

No change to existing modules.

## 2.4.0

### Added

- `hub_ui/ui-dialog.js`: the whole `UIDialog` script (alert / confirm / prompt / toast, `action`, `detail`,
  `#ui-dialog*` selectors) as a static file, behaviour unchanged. Apps without Django (FastAPI + Jinja2...) load
  `hub-ui.js` then `ui-dialog.js`; no Bootstrap needed. `HubConfirm` (`data-hub-confirm`) and `HubBusy` pick it up.

### Changed

- `ui_dialog.html` now only loads `ui-dialog.js` (`{% static %}`). Django apps keep the same include, nothing to change.
- `HubBusy`: a waiting button also hides a Font Awesome first icon (`i.fa`, `i[class*="fa-"]`), like `.bi` / `svg`.

No API change.

## 2.3.1

### Fixed

- `UIDialog` and the toast now work over a native `<dialog>` opened with `showModal()`. That dialog sits in the
  browser's top layer and makes the rest of the page inert, so an overlay attached to `body` was hidden behind
  it and could not be clicked. The overlay and the toast are now attached inside the open modal dialog (the one
  holding the focus, else the last one). Escape in the overlay no longer reaches that dialog and closes it.
- Enter in the prompt input no longer also presses OK of a dialog opened right after it (for example an error
  alert after a rejected value): Enter's default action is now always prevented inside the dialog.
- `data-hub-confirm`: when the confirmed resubmit is blocked by form validation, the next submit asks again.

## 2.3.0

### Added

- `HubConfirm` in `hub-ui.js`: bridges htmx `hx-confirm` (`htmx:confirm`) to `UIDialog.confirm`; OK calls
  `issueRequest(true)` and the element waits (`HubBusy`) until its `htmx:afterRequest`. Without a question or
  without `UIDialog` htmx is left alone.
- `data-hub-confirm="question"` on a `<form>` or a submit button/input (button wins), with
  `data-hub-confirm-variant` (default `danger` for forms, `warning` for htmx) and `data-hub-confirm-ok`. The
  form is resubmitted with `requestSubmit(submitter)` after OK so the button's `name=value` is kept; works with
  `data-hub-busy-submit`; forms with `hx-*` request attributes are skipped.
- Showcase block `#sc-confirm`.

### Changed

- `UIDialog` and its toast no longer need Bootstrap or the `bi` icon font: own classes `.hub-dialog*` and
  `.hub-toast*` in `hub-ui.css`, inline SVG icons, the `hidden` attribute instead of `d-none`. Element ids,
  the API and `actions` are unchanged. Apps on Bootstrap: the look changes slightly (own buttons, toast colours).
- A `variant: "danger"` confirm opens with Cancel focused (was OK). Enter now presses the focused button
  (Enter on Cancel cancels) and no longer lets the key's click reach a dialog opened right after.

## 2.2.0

### Added

- `HubBusy` in `hub-ui.js`: `set(el, on)`, `during(el, promiseOrFn)`, `isBusy(el)`. A waiting button gets
  `data-hub-busy`, `aria-busy`, `.is-loading` and a spinner from `hub-ui.css` (`.hub-busy-btn`, no Bootstrap
  needed), is disabled and ignores repeated clicks; any other element gets the `.hub-loading` overlay.
- Forms opt in with `data-hub-busy-submit` (on the form or one submit button; a number = timeout in ms): the
  submitter waits one tick after `submit`, keeps its `name=value`, is not marked when the submit is cancelled or
  blocked by validation, and is cleared on bfcache `pageshow`.
- `UIDialog.confirm/prompt(message, {action})`: the dialog stays open with a waiting OK button until `action`
  settles, then resolves (prompt: the text) or rejects with its error; `UIDialog.actions === true`.
- Showcase block `#sc-busy`.

### Changed

- `HubFilterBar.busy` goes through `HubBusy` (adds `aria-busy`; turning it off restores the previous
  `disabled` instead of always enabling).
- `[data-hub-delete]` / `HubApi.deleteItem`: the confirm dialog stays open with a waiting button until the
  `DELETE` answers, and the clicked button waits too (option `button`). With an older `ui_dialog.html`
  (no `UIDialog.actions`) it asks first and calls afterwards, as before.

## 2.1.0

### Added

- `HubFrame` in `hub-ui.js`: a slow iframe shows a spinner and "Đang tải…" instead of a blank box, until its
  `load` event. It applies by itself to every iframe on every page loading `hub-ui.js`, including ones inserted
  later; opt out with `data-hub-frame="off"`. See README, "HubFrame", for the limits.
- Showcase block `#sc-frame`.

## 2.0.0

Numbers are read and written by a locale the project declares. **Without a declaration `HubNumber` no longer
touches inputs.** The browser's or operating system's locale is never used.

### Upgrading from 1.x

1. **To keep number inputs working, declare the locale**: Django `HUB_NUMBER_LOCALE = "vi-VN"` and
   `<html {% hub_locale_attr %}>` in the base template (`{% load hub_ui %}`); other apps write
   `<html data-hub-locale="vi-VN">`. Without it a `data-hub-number` input is a plain text box: nothing is
   grouped or validated, what is typed is what gets submitted, `HubNumber.get/set` use machine numbers
   (`1234.5`), so a prefilled `1.234.567` gives `get() === null`.
2. **Server code**: read submitted values with `hub_ui.formatting.parse_number(text)` (it raises
   `ValueError`; it never drops characters) and prefill inputs with `{{ value|hub_number:N }}`, N = the field's
   decimal places. A raw `{{ value }}` such as `12.345` means 12345 in a vi-VN input.
3. With a locale, `HubFmt.parseNumber` is strict: `"3.000 ₫"`, `"5k5"`, `"1.2.3"` give `null`. Do not use it
   to read decorated text.
4. With a locale, `HubNumber` accepts a leading `-` (it used to be stripped): check the sign on the server.
5. `HubNumber.clean` is removed; `onInput(el)` no longer rewrites the text. Page code that read `el.value`
   during typing now sees the raw text: use `HubNumber.get(el)`.

### Behaviour with a locale declared

- `HubNumber`: nothing is rewritten while typing. On leaving the field or Enter the value is rewritten with
  separators (`32.5` -> `32,5` in vi-VN). Malformed text, a fraction in a `data-hub-number="0"` field or too
  many decimals keeps the text, adds `is-invalid` and `setCustomValidity` (the form cannot be submitted);
  nothing is cut or rounded. A malformed prefilled value is flagged on load. Until 1.3.1 the field removed
  dots, so typing `32.5` gave `325`.
- Reading rule, vi-VN: `1.234` and `1.234.567` are thousands; a single dot that cannot group is a decimal
  point (`32.5`, `0.500`, `1234.567`); with a comma, the comma is the decimal mark (`1.234,5`). en-US mirrors
  it, so `32,5` is 32.5 there. A mark needs digits on both sides (`12,` and `,5` are errors).
- `HubTable` `num` sort reads cell text like `HubGrid`: `32.5` is 32,5 (was 325), units are ignored
  (`300 ₫` is 300, was 0).
- `HubFmt.number/vnd/decimal` and `HubGrid` cell and filter text follow the locale. For vi-VN nothing changes
  there. The server filters `format_vnd`, `vn_number` and `format_number_vn` are always Vietnamese.

### Added

- Python `parse_number(text, locale=None)`, `format_number(value, decimal_places=0, locale=None)`,
  `NUMBER_LOCALES` (`vi-VN`, `en-US`), `default_locale()`. Without a locale both functions use plain machine
  numbers.
- Template filter `hub_number`, tag `hub_locale_attr`.
- JS `HubFmt.locale()`, `HubFmt.locales`, a `locale` argument on `number/vnd/decimal/parseNumber`,
  `HubNumber.check(el)`, `commit(el)`, `mark(el, message)`.
- Shared cases `tests/number_parse_cases.json`, run by Python and JS.

## 1.3.1

Bug fixes.

- Security: `SearchCombobox` no longer parses suggestion text as HTML. `label`, `sub`, option text of
  `<select data-combobox>` and typed text in the "create" row are shown as plain text. Markup in
  `label` / `sub` / `createItem.label` (never a documented feature) now appears literally.
- `HubTable` `num` sort: `td[data-value]` is read as a machine number (`"32.5"` was sorted as 325). Cell
  text is still read the Vietnamese way, and so is a `data-value` that is not a machine number
  (`"1.234.567"`, `"98,5"`). A single-dot `data-value` such as `"1.234"` now means 1.234, not 1234.
- `HubGrid` compact mode: hiding a column hid the filter field of the column before it (or the reset
  button), because the reset button shifted the panel by one.
- `HubGrid` numbers: a cell showing `250.000` without `data-value` was sorted and filtered as 250.
  Behaviour change: text people see or type (cell text, filter boxes) now reads a dot-grouped integer as
  thousands, so typing `1.234` filters for 1234 and server params get `1234`. A cell that writes three
  decimals with a dot (`12.345`) needs `data-value`. `32.5` and `0.125` are still decimals.
- Machine values (`data-value`, URL params, `setFilter`) keep `Number()` semantics (`1.234` = 1.234). For a
  number filter, such a value shows in the box and in `state` as `1,234`; a typed `250.000` appears in
  `state` as `250000`, so `state` can be given back to `setFilter`. `data-value="1e3"` is now 1000.
- The static helpers `HubGrid.parseNumber`, `match` (cell and filter strings) and `toParams` (state values)
  read strings as visible text; pass a JS number for a machine value.

## 1.3.0

Additive: `SearchCombobox` (and so HubGrid select filters) works on a page without Bootstrap, without an
icon font and without `hub-ui.js`. Pages with Bootstrap look the same as in 1.2.

- Icons (clear, arrow) are inline SVG instead of Bootstrap Icons (`bi bi-*`).
- `stripVN` uses `HubFmt.stripVN` when `hub-ui.js` is loaded, else its own accent folding.
- Own classes next to the Bootstrap ones: `.sc-input` (the text box), `.sc-dropdown` (the list),
  `.sc-item` (+ `.is-active`, `.is-create`), `.sc-sub`. `hub-ui.css` styles them inside `:where()` (zero
  specificity), so Bootstrap and the app's CSS still win; colours of `.sc-clear`/`.sc-toggle` fall back
  when `--bs-*` variables are missing.

## 1.2.0

Additive (visual change: text/number filters get an (x); the funnel is hidden where it only held "Xóa lọc").
Opt out with `clearButton: false` / `data-clear-button="false"`.

- `HubGrid` text and number filters show an (x) inside the box at the right edge (`.hub-grid-fclear`,
  title "Xóa lọc") while the box has text; a click clears that column (`grid.clear(key)`) and refocuses the box.
  It follows programmatic changes (`setFilter`, URL state, Esc).
- The funnel button is shown only when it offers operators (client mode, or a server-mode column with
  `data-param-op`); a server-mode funnel holding only "Xóa lọc" is hidden (`hidden`, still in the DOM).
  `wrap.has-fbtn` marks a visible funnel; `wrap.has-fclear` a filter with the (x).

## 1.1.0

Additive (visual change: every combobox now shows an arrow; HubGrid select filters become comboboxes, opt out with `selectCombobox: false`).

- `HubGrid` select filters become `SearchCombobox` comboboxes when `search-combobox.js` is loaded before
  `hub-grid.js`. Opt out: `selectCombobox: false` / `data-select-combobox="false"`.
- `SearchCombobox.picker()` / `<select data-combobox>`: a chevron-down arrow is always shown at the right edge
  (click opens/closes the list; on a `fetchItems`-only source it just focuses the input). An optional field
  with a value shows the (x) clear button just before the arrow; a required field keeps only the arrow.
  ARIA combobox/listbox/option roles, `aria-expanded`, and ArrowDown opens a closed list.
  `attach()` now returns `{isOpen, close, toggle}`.

## 1.0.0

Major: the DEFAULT of server-mode `HubGrid` changed (client mode and everything else is unchanged).

Upgrade from 0.5: server-mode grids now default to `urlMode: "hash"` and `loading: true`. To keep 0.5
behaviour set `urlMode: "query", loading: false` (or `data-url-mode="query" data-loading="false"`).
Apps that read grid filters from `location.search` must switch to `grid.params()` or keep `urlMode: "query"`.

Added
- `urlMode` (`data-url-mode`): `"hash"` (default in server mode; state in `location.hash`, query untouched,
  query-string fallback with migration into the hash, one `initial` change after init, optional
  `historyPush` with `hashchange` support), `"query"` (0.5 behaviour), `"reload"` (`location.assign` to the
  URL with the new query).
- Loading state: `loading` (`data-loading`, default true in server mode), `loadingTimeout`,
  `grid.loading(on)`, `HubGrid.loading(rootOrGrid, on)`; `.is-loading` + `aria-busy`, a progress bar on the
  filter row and a dimmed `tbody`; ends on rebind / rows added / timeout.
- Reset-all-filters button (`.hub-grid-reset`, title "Xóa tất cả bộ lọc"): in the row-number filter cell, else the
  first filter-row cell without a control, else the toolbar; dim at the default state, primary when any
  filter/sort differs; click = `grid.reset()` (one change). In the compact panel the same icon-only button is the first item. Its title/aria-label is "Xóa tất cả bộ lọc" when something can be reset and "Chưa có bộ lọc nào" otherwise.
  New UI that is ON by default in 1.0: set `resetButton: false` / `data-reset-button="false"` to hide it.
  `reset()` now restores `th data-value` defaults (and `defaultSort`) instead of clearing them.
- `onChange` gets a 4th argument `{initial}`; `hubgrid:change` detail has `initial`.
- Showcase: urlMode selector, loading toggle and a simulated 700 ms fetch in the server demo.

## 0.5.0

Additive.

Added
- `HubGrid` and `HubDateRange` (`hub-grid.js`, `hub-grid.css`): standalone column filters (text, number,
  select, date, date range, date-time range), sorting, column chooser, toolbar "…" overflow, mobile filter
  panel; client and server modes, URL sync, rebind when the app replaces the table. See the README.
- HubGrid filter controls: funnel button only for text/number; select/date show activity via
  `.hub-grid-f.is-active`; per-type minimum widths and tighter padding; opaque thead cells
  (`--hub-grid-head-bg`) so a sticky thead has no gap.
- `hub_ui.static_dir()`: absolute path of the static folder, importable without Django.
- Showcase sections `#sc-grid` and `#sc-daterange`; node + jsdom tests (`tests/run_grid.js`).

Changed
- Django is now optional: `dependencies = []`, extras `django` and `test`. Install `hub-ui[django]` for
  the Django app (templates, tags, showcase view); behaviour for existing Django installs is unchanged.

## 0.4.0

Additive, plus one display fix found on the new showcase page.

Added
- Showcase page `hub_ui/showcase.html` with every control in a fixed block (`#sc-*`) on static fake data:
  base CSS, number formatting, `data-hub-number`, `SearchCombobox`, `HubTabs`, `HubFilterBar`,
  `HubDate`/`HubPeriod` + `period_filter.html`/`date_range_filter.html`, `HubTable` + `empty_state.html`,
  `HubPager` + `pagination.html`, `UIDialog`. `?w=768` narrows the frame.
- `hub_ui.urls` (`include("hub_ui.urls")`) serving `showcase/`; 404 unless `DEBUG` or a staff user.
- `hub_ui.tools.showcase_snap`: headless Chrome/Edge screenshots (1280 and 768 wide), standard library only.
- Test guard: every template in `hub_ui/templates/hub_ui/` must be included in the showcase and every public
  JS module must appear in its script, so a new control cannot ship without being on the page.

Fixed
- `hub-ui-base.css` (since 0.3.0): the white text rule now only targets `.navbar .navbar-brand` and
  `.navbar .nav-link`. Before, `.nav-tabs`/`.nav-pills` labels inside pages were white on white.

## 0.3.0

Upgrade: to keep the 0.2 look, add `hub_ui/hub-ui-base.css` BEFORE `hub_ui/hub-ui.css` in your base
template. Without the base file you get stock Bootstrap plus the package components only.

Added
- `hub-ui-base.css`: the opinionated look (tokens, `html`/`body`, navbar, `.nav-link`, `.btn-primary`,
  `.card`, dropdowns incl. hover-open and submenus, menu quick search, print font size).
- `HubPager` (hub-ui.js): client-side pager for lists rendered in JS, same markup/classes as
  `pagination.html`. `HubPager.attach(container, {total, pageSize, page, sizes, onChange})` returns
  `{set(total, page?), get()}`; pure helpers `HubPager.range()`, `pageList()`, `html()`.
- `SearchCombobox.refresh(selectEl)`; `enhance()` now also re-reads placeholder / required / disabled
  whenever the select's options change (MutationObserver) or its form resets.
- `SearchCombobox` free-text create on `picker()` and `enhance()`: `create: true | {label}` plus optional
  `onCreate(text)` (returns a value, `{value, label}`, or a Promise; `null`/`false` cancels). On a
  `<select data-combobox data-create>` the new option is added and selected.
- `maxOptions` (alias of `maxItems`) to limit rendered suggestions; `data-max-options` on selects.
- `picker().configure({required, placeholder})`.
- `UIDialog.alert/confirm/prompt` accept `detail`: a longer, small, scrollable plain-text block.
- Tests: CSS selector coverage against a frozen copy of the 0.2.0 stylesheet, node tests for
  `HubPager` and `UIDialog` text handling.

Changed
- `hub-ui.css` now contains ONLY package components (`.hub-*`, `.sc-*`, `.gt-*`, dialog overlays, pager
  support). Every `--hub-*` variable has a fallback, so it works without the base file. `.num` keeps
  `!important` deliberately (it must beat Bootstrap `.text-start` / table alignment).
- Printing: the `.navbar` hide rule and the 12px print font size moved to the base file.
- `UIDialog` message is assigned with `textContent` (was escaped `innerHTML`); line breaks were and are kept.

## 0.2.0

Changed (behavior) - number formatting is now one rule, identical in Python (`format_vnd`,
`vn_number`, `format_number_vn`) and JS (`HubFmt.number/vnd/decimal`). Re-check these outputs:

- Rounding is half away from zero on the decimal as written (floats via their shortest repr, never
  the binary value): `2.5` -> `3` (Python was `2`), `1234.5` -> `1.235` (Python was `1.234`),
  `0.5` -> `1` (Python was `0`), `-2.5` -> `-3`, `1.005` (2 dec) -> `1,01` (Python was `1,00`),
  `2.675` (2 dec) -> `2,68` (Python was `2,67`), `0.125` (2 dec) -> `0,13` (Python was `0,12`).
  JS results for these were already as above.
- A result that rounds to zero has no sign: `-0.4` -> `0` and `-0.004` (2 dec) -> `0,00`
  (was `-0` / `-0,00`); `-0.5` -> `-1` (Python was `-0`).
- Empty input gives `""` on both sides: Python `None` was `"0"` / `"0,00"` and is now `""`
  (`format_vnd(None)`, `vn_number` on a missing value); JS already gave `""`.
- Non-numeric input gives `""` on both sides (was the input echoed back: `"abc"` -> `"abc"`,
  also for `HubFmt.decimal`). `nan`/`inf` and Vietnamese-format strings (`"1.234,5"`) are non-numeric.
- Big numbers: pass strings (or `Decimal` / `int` in Python) for exact results; a JS number above 2^53
  has already lost precision before it is formatted.
- Tests: the contract cases have no `agree` flag any more; every case must match on both sides.

## 0.1.0

- First release, extracted from an existing Django project without behavior changes.
- Static: `hub_ui/hub-ui.js`, `hub_ui/hub-ui.css`, `hub_ui/search-combobox.js`.
- Templates: `ui_dialog.html`, `empty_state.html`, `pagination.html`, `period_filter.html`,
  `date_range_filter.html`.
- Template tags: `format_vnd`, `vn_number`, `query_replace`.
- Tests: tag/template tests and a Python-vs-`HubFmt` number-formatting contract test.
