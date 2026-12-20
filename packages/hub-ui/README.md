# hub-ui

A reusable package (Django app optional) with the shared admin UI layer: a small vanilla-JS toolkit, one stylesheet
(on top of Bootstrap 5.3 and Bootstrap Icons), a few template components, and number reading and
formatting by a declared locale (Vietnamese `1.234.567,89` or en-US). Vietnamese is the language of the UI strings.

## Install

```
pip install "hub-ui @ git+https://github.com/nhonhoa/projectbrain@hub-ui-v2.6.0#subdirectory=packages/hub-ui"
pip install "hub-ui[django] @ git+https://github.com/nhonhoa/projectbrain@hub-ui-v2.6.0#subdirectory=packages/hub-ui"  # Django app
```

Since 0.5.0 Django is an optional extra (`[django]`): the JS/CSS and `hub_ui.static_dir()` work without it.

```python
INSTALLED_APPS = [
    # ...
    "django.contrib.staticfiles",
    "hub_ui",
]
```

## Base template

Bootstrap 5.3 and Bootstrap Icons must be loaded by your base template; `hub-ui.js` goes before page
content so inline page scripts can use it.

```django
{% load static %}
<link rel="stylesheet" href="{% static 'hub_ui/hub-ui-base.css' %}?v=1">   {# optional: the opinionated look #}
<link rel="stylesheet" href="{% static 'hub_ui/hub-ui.css' %}?v=1">        {# package components #}
<script src="{% static 'hub_ui/hub-ui.js' %}?v=1"></script>
...
{% include "hub_ui/ui_dialog.html" %}   {# once, in the base template #}
```

Two stylesheets, on purpose. `hub-ui-base.css` restyles plain Bootstrap (14px root font, blue navbar,
flat cards/buttons, hover-open dropdowns, `--hub-*` colour tokens): load it first for the full admin look
(this is what 0.2 gave you in one file). `hub-ui.css` holds only the components (`.hub-*`, `.sc-*`,
`.gt-*`, dialogs, pager) and falls back to built-in colours, so on its own it leaves the rest of a plain
Bootstrap page untouched. Override tokens (`--hub-primary`...) in your own CSS after the base file.

On pages that use type-ahead inputs (or `<select data-combobox>`, or the pagination page-size
picker) also load `<script src="{% static 'hub_ui/search-combobox.js' %}"></script>`.
Register your own data sources with `SearchCombobox.register(name, {...})`.
`search-combobox.js` stands alone (1.3.0+): no Bootstrap, icon font or `hub-ui.js` needed. On a page without
Bootstrap load `hub-ui.css` too: it styles `.sc-input`, `.sc-dropdown`, `.sc-item` at zero specificity, so
Bootstrap or your own CSS override them.

## What is inside

JS (`hub_ui/hub-ui.js`, all attached to `window`): `HubFmt` (number/date formatting),
`HubNumber` (number inputs, see "Numbers"), `HubState` (localStorage), `HubApi` (fetch with CSRF + errors),
`HubDom`, `HubFilterBar` (collapsible filter bar), `HubDate`, `HubPeriod` (month/range/day picker),
`HubTable` (viewport-fitting table, loading, empty state, sorting), `HubPager` (client-side pager),
`HubFrame` (loading state for iframes), `HubBusy` (waiting state of buttons and popups),
`HubLazyRows` (load the next chunk of a long list before the last row is reached).

JS (`hub_ui/hub-select.js`, 2.6.0): `HubSelect` (row selection with "select all", see below).

JS (`hub_ui/search-combobox.js`): `SearchCombobox` (`attach`, `picker`, `enhance`, `register`, `fromApi`).

CSS: `hub_ui/hub-ui-base.css` (look) and `hub_ui/hub-ui.css` (components).

JS (`hub_ui/ui-dialog.js`, 2.4.0): `UIDialog.alert/confirm/prompt/toast`. Plain script, no Django and no Bootstrap;
load it right after `hub-ui.js`. A non-Django app (FastAPI + Jinja...) mounts `hub_ui.static_dir()` and adds
`<script src="/hub-ui/static/hub-ui.js"></script>` then `<script src="/hub-ui/static/ui-dialog.js"></script>`.

Templates (`hub_ui/...`): `ui_dialog.html` (Django: only loads `ui-dialog.js`),
`empty_state.html`, `pagination.html`, `period_filter.html`, `date_range_filter.html`.

Client-side pager for lists built in JS (same look as `pagination.html`; Vietnamese labels, page
sizes, `x-y / total`):

```js
const pager = HubPager.attach(document.getElementById("pager"), {
    total: rows.length, pageSize: 50, page: 1, sizes: [50, 100, 300],
    onChange({ page, pageSize }) { render(page, pageSize); },   // fires on user clicks / size change
});
pager.set(filtered.length);          // new total (keeps page, clamped); pager.set(total, 1) to jump
const { offset, pageSize } = pager.get();   // rows.slice(offset, offset + pageSize)
```

Combobox look: the right edge always shows a chevron-down arrow (click opens/closes the list); an optional
field that has a value also shows an (x) just before the arrow (clears to empty, calls `onChange("")`); a
required field keeps only the arrow; a disabled field shows a dimmed arrow. On a `fetchItems`-only source
(suggestions appear only after typing) the arrow just focuses the input. The input gets `role="combobox"`,
`aria-expanded`, `aria-controls`; ArrowDown opens a closed list. `SearchCombobox.attach()` returns
`{isOpen, close, toggle}`. Gotchas: a `select[data-all-value]` / empty-less `<select>` counts as required (no
(x)); the `.sc-*` rules of 0.2.0 are frozen by `tests/test_css_split.py`, so add overrides after them instead
of editing them.

`<select data-combobox>` options filled by JS later are picked up automatically (placeholder, required,
disabled), or call `SearchCombobox.refresh(select)`. Free-text creation (TomSelect `create`):
`SearchCombobox.picker({..., create: true, onCreate: (text) => ({value: id, label: text})})`, or
`<select data-combobox data-create>`. `maxOptions` limits rendered suggestions.

`UIDialog.alert/confirm/prompt(message, {detail})`: `
` in `message` breaks lines, `detail` is an extra
small scrollable block; both are plain text (never parsed as HTML).

## Numbers

The project declares its number locale (`vi-VN` or `en-US`); the browser's or the machine's setting is never
used. Without a declaration `HubNumber` leaves inputs alone and everything else behaves as in 1.3.1.

```python
HUB_NUMBER_LOCALE = "vi-VN"                      # settings.py
```

```django
{% load hub_ui %}
<html lang="vi" {% hub_locale_attr %}>           {# non-Django: <html data-hub-locale="vi-VN"> #}
<input type="text" inputmode="decimal" name="qty" data-hub-number="3" value="{{ qty|hub_number:3 }}">
```

```python
from hub_ui.formatting import parse_number, format_number
parse_number(request.POST.get("qty"))            # Decimal, None when empty, ValueError when malformed
parse_number("1.234,5", locale="vi-VN")          # Decimal("1234.5"), no Django needed
format_number(Decimal("12.345"), 3)              # "12,345"
```

How text is read (Python and JS alike, shared cases in `tests/number_parse_cases.json`):

| Written | vi-VN | en-US | no locale (`parse_number`) |
|---|---|---|---|
| `1.234` | 1234 | 1.234 | 1.234 |
| `1,234` | 1.234 | 1234 | error |
| `1.234,5` | 1234.5 | error | error |
| `32.5` | 32.5 | 32.5 | 32.5 |
| `0.500` | 0.5 | 0.5 | 0.5 |
| `1.2.3`, `5k5`, `12,` | error | error | error |

`data-hub-number` (`"0"` = integer, `"3"` = up to 3 decimals, default 2), only with a locale: the text is not
rewritten while typing; on leaving the field or Enter it is rewritten with separators so the person sees the
value that was understood. A wrong value stays as typed, gets `is-invalid` and a validity message, so the
form cannot be submitted. Read and write with `HubNumber.get(el)` / `set(el, number)`; `check(el)` returns
`{value, text, error}`. The server still validates (a form with `novalidate` or `form.submit()` skips the
browser check, and negative numbers are accepted).

Prefill with the field's own decimal places: `hub_number` rounds to its argument (default 0).

Editing an already grouped value changes its meaning by the rule above: deleting the last digit of `1.250`
leaves `1.25`, which is 1.25 (shown as `1,25` once the field is left).

A new locale is one line in `NUMBER_LOCALES` of `hub_ui/formatting.py`, one in `hub-ui.js` and one in
`DECIMAL_MARKS` of `hub-grid.js` (a test compares the three).

## HubLazyRows: load the next chunk before the end

```js
const lazy = HubLazyRows.attach({
    list: tbody, row: "tr.row-link", scroller: ".table-responsive",   // scroller: selector, optional
    hasMore: () => more,
    load: () => fetchNextChunk().then(() => lazy.observe()),
});
lazy.observe();   // after every change of the rows: first page, appended chunk, reload
```

It watches the row 15 from the bottom (`prefetchRows`) with `rootMargin` `600px 0px` (`margin`), so loading starts
while the user still sees rows ahead. Guard `load` against double calls yourself (a `loading` flag) and stale
answers (a request counter). Where `scroller` does not scroll (a page that scrolls as a whole) the viewport is
the root. Without `IntersectionObserver` nothing happens.

## HubFrame: loading state for iframes

Every `<iframe>` on a page that loads `hub-ui.js` (also those inserted later) shows a spinner and "Đang tải…"
until it fires `load`. No setup, no CSS or Bootstrap needed; load the script in `<head>`. The indicator is the
iframe's own inline background image: the element is never wrapped, moved or re-created and `src` is not touched.

Opt out with `data-hub-frame="off"`. An iframe with its own inline background image is left alone.

Limits:

- It covers only the time until the iframe `load` event, not what the embedded page loads afterwards, and it
  does not come back on later navigations.
- An iframe that never gets a document keeps the spinner (no `src`, or a response that is a download). Opt out
  for hidden helper frames.
- A page that allows images only from listed sources (CSP `img-src`) must also allow `data:`.
- Iframes inside a shadow root are not seen. Iframes already on a fully loaded page are left alone.

## HubBusy: waiting state of buttons and popups

A button that calls the server shows that it is waiting instead of doing nothing, and cannot be clicked twice.

```js
await HubBusy.during(button, () => HubApi.post(url, body));   // on, then off when done or failed; returns the result
HubBusy.set(el, true); HubBusy.set(el, false);                // by hand; el = element, id or selector
HubBusy.isBusy(el);
const ok = await UIDialog.confirm("Chia sẻ?", { action: () => HubApi.post(url) });   // the dialog waits
const why = await UIDialog.prompt("Lý do?", { action: (text) => HubApi.post(url, { text }) });
```

- A button, `<a>` or `[role=button]` gets `data-hub-busy="button"`, `aria-busy="true"`, `.is-loading`,
  `.hub-busy-btn` (a spinner from `hub-ui.css` replaces its first icon; no Bootstrap or Tabler needed), and is
  disabled (`aria-disabled` on `<a>`; clicks are swallowed). Off restores the previous `disabled`. A button
  that already holds a `.spinner-border` (the filter bar's) keeps it (`data-hub-busy="inner"`). Any other
  element is a region: the `.hub-loading` overlay ("Đang tải...") for a popup body or a panel.
- `during(el, work)`: `work` is a promise or a function returning one. While `el` is busy a second call does
  not run `work` again and returns the running promise. The error is rethrown after the state is cleared.
- `UIDialog.confirm/prompt` with `action`: OK becomes busy, Cancel/Esc/Enter are locked until it settles; then
  the dialog closes and resolves `true` (prompt: the text, also passed to `action`), or rejects with the error.
  `UIDialog.actions === true` tells a page that the dialog understands `action`. `[data-hub-delete]` buttons
  and `HubApi.deleteItem` use it.
- Forms opt in with `data-hub-busy-submit` on the `<form>` or on one submit button: the button that submitted
  shows the waiting state one tick after `submit` (so its `name=value` is still sent), not when a handler
  called `preventDefault` or HTML validation blocked the submit, and it is cleared on Back/Forward (bfcache
  `pageshow`). It is not on by default: a submit that downloads a file or opens another tab leaves the page in
  place, so give those a timeout in ms, `data-hub-busy-submit="8000"`.
- An `<input type=submit>` has no `::before`: it is disabled and shows the progress cursor only.

## HubConfirm: UIDialog instead of native confirm()

Replaces every native `confirm()` without Bootstrap, the `bi` icon font or any app code: `UIDialog` and the
`.hub-dialog*` / `.hub-toast*` classes of `hub-ui.css` are enough.

```html
<!-- htmx: the hx-confirm question goes through UIDialog.confirm -->
<button hx-post="/xoa/1" hx-confirm="Xóa bản ghi?" data-hub-confirm-variant="danger" data-hub-confirm-ok="Xóa">Xóa</button>
<!-- plain form, or one submit button (the button's attribute wins over the form's) -->
<form method="post" data-hub-confirm="Áp dụng thay đổi?" data-hub-confirm-ok="Áp dụng" data-hub-confirm-variant="warning">
    <button name="apply" value="1">Áp dụng</button>
    <button name="apply" value="del" data-hub-confirm="Xóa hết?">Xóa</button>
</form>
```

- htmx (`htmx:confirm`, htmx 1.9.x): with a question and `window.UIDialog` present the event is cancelled and
  `UIDialog.confirm(question, {variant, okText})` runs; OK calls `issueRequest(true)`, Cancel does nothing. The
  element waits (`HubBusy.set`) until its own `htmx:afterRequest`. No question, or no `UIDialog` on the page:
  htmx behaves as before.
- Attributes: `data-hub-confirm="question"` (form or submit button/input), `data-hub-confirm-variant`
  (`info|success|warning|danger`; default `warning` for htmx, `danger` for forms), `data-hub-confirm-ok`
  (OK text, default "Đồng ý"). On a form the button's own attributes override the form's.
- Forms: handled in the capture phase of `submit`, before any other handler. The first submit is cancelled;
  on OK the form is submitted again with `requestSubmit(submitter)`, so the button's `name=value` is sent
  and `data-hub-busy-submit` marks the button on that confirmed submit only. Cancel does nothing. Without
  `requestSubmit` the button's name/value goes in a hidden input and `form.submit()` is used. Forms with
  `hx-get/post/put/patch/delete` are skipped (use `hx-confirm`). Without `UIDialog` a native `confirm()` is used.
- Keys: Esc cancels; Enter presses the focused button. A `danger` confirm opens with **Cancel** focused (a stray
  Enter does not destroy data); other variants focus OK.
- UIDialog and the toast no longer need Bootstrap: classes `.hub-dialog`, `.hub-dialog-box`, `.hub-dialog-icon`,
  `.hub-dialog-foot`, `.hub-dialog-btn(--primary|--danger|--secondary)`, `.hub-toast(--success|--info|--warning|--danger)`,
  inline SVG icons, and the `hidden` attribute instead of `d-none`. Theme with `--hub-primary`, `--hub-danger`,
  `--hub-success`, `--hub-warning`, `--hub-surface`, `--hub-line`... ids and the JS API are unchanged.

## HubSelect: row selection with "select all"

`hub-select.js` (2.6.0; standalone: no `hub-ui.js`, `hub-grid.js`, jQuery or CSS needed). Load it after `hub-grid.js`
when the table sits in a grid; the observer also initialises tables added to the page later.

```html
<div id="bar" hidden><span id="n"></span> <button>Ký</button></div>
<table data-hub-select="input.row-cb" data-hub-select-bar="#bar" data-hub-select-count="#n"
       data-hub-select-scope="filter" data-hub-select-ids-url="/invoices/api/ids/">
  <thead><tr><th data-hub-select-all></th>...</tr></thead>
  <tbody><tr><td><input type="checkbox" class="row-cb" value="123"></td>...</tr></tbody>
</table>
```

- `data-hub-select` = selector of the row checkboxes (value = `input.value`, always a string). The header cell
  `[data-hub-select-all]` gets the checkbox (unchecked / indeterminate / checked; a click on indeterminate selects
  everything). Mobile cards: any element with `data-hub-select-all data-hub-select-for="#tableId"` (or a checkbox
  with those attributes) drives the same table.
- `data-hub-select-bar` is hidden with the `hidden` attribute (plus inline `display: none`, so `d-flex` cannot show
  it) while nothing is selected; `data-hub-select-count` receives "Đã chọn N".
- `data-hub-select-scope="visible"` (default): select all = the rows that are shown and not disabled. Shown = no
  `hidden` / inline `display: none` on the checkbox or an ancestor, and, when the page has a layout, the checkbox has
  a box (`getClientRects().length > 0`), so rows hidden by a client-mode grid, `d-none` or a media query are skipped.
  A table layout and a card layout in one frame can share the checkbox class: twins with the same value are kept
  equal and counted once, and a (debounced) `resize` recounts. If the table itself has no box (jsdom, hidden tab)
  only the inline check applies. The state is the DOM: rows loaded later are not selected, a replaced `tbody` drops
  its ticks.
- `data-hub-select-scope="filter"`: select all = every row matching the current filter, loaded or not. The module
  `GET`s `data-hub-select-ids-url` (relative to the page) with the params of the grid around the table
  (`grid.params()`, `fixedParams` included; `data-hub-select-grid="#root"` names another grid root) and expects
  `{"ids": [...], "total": N}` (other fields ignored). The selection is a `Set` of strings: rows loaded later are
  ticked when their value is in it, unticking a row removes it, "select none" empties it. The count reads
  "Đã chọn N (theo bộ lọc)". The endpoint must apply the same filters as the list and return every matching id,
  not one page. Without an ids url the loaded rows go into the Set. A request that fails changes nothing and fires
  `hub-select:error`; an answer that arrives after the filters changed is ignored.
- A `hubgrid:change` of the surrounding grid (not the `initial` one) clears the selection in both scopes. A page
  change that is not a grid param (`after`, `offset`) keeps a filter-scope selection.
- API: `HubSelect.get(tableOrSelector)` -> array of strings; `HubSelect.clear(tableOrSelector)`;
  `HubSelect.init(root)`. Events on the table (they bubble): `hub-select:change` with `detail = {count, values,
  scope}` (not fired for the first paint) and `hub-select:error` with `detail = {error}`.

## HubGrid / HubDateRange

`hub-grid.js` + `hub-grid.css` (standalone: no `hub-ui.js` needed; uses `window.HubFmt` when present).
Column filters, sorting, column chooser, toolbar overflow and a mobile filter panel on top of a plain
`<table>`; Bootstrap 5 / Tabler classes, inline SVG icons, Vietnamese UI strings.

```html
<link rel="stylesheet" href="hub-grid.css"><script src="hub-grid.js"></script>
<div id="grid" data-hub-grid data-mode="client" data-store-key="orders">
  <div data-hub-grid-toolbar><div data-hub-grid-actions>
    <button class="btn btn-sm btn-outline-primary">Tải dữ liệu</button> ...
  </div></div>
  <table class="table table-sm"><thead><tr>
    <th data-rownum>#</th>
    <th data-key="time" data-filter="datetimerange" data-sort="date">Thời gian</th>
    <th data-key="store" data-filter="select" data-options='["CH01","CH02"]'>Cửa hàng</th>
    <th data-key="name" data-filter="text" data-sort>Tên</th>
    <th data-key="amount" data-filter="number" data-sort="num">Thành tiền</th>
    <th data-hide="no">Thao tác</th>
  </tr></thead><tbody>...</tbody><tfoot>...</tfoot></table>
</div>
```

Columns are read from the FIRST `thead tr` (single header row, no colspan in thead / data rows; tfoot may
use colspan). Cell value for client filter/sort: `td.dataset.value`, else trimmed text. Rows with class
`hub-empty-row` or attribute `data-hub-grid-skip` are ignored.

`th` attributes: `data-key`; `data-filter` = `text|number|select|date|daterange|datetimerange`;
`data-param` (default key), `data-param-from` / `data-param-to` (default `key_from` / `key_to`),
`data-param-op` (op parameter; without it the op menu is not offered in server mode); `data-ops`
(subset); `data-options` (JSON: strings, `[value,label]` or `{value,label}`), `data-all-label`
(default "Tất cả"), `data-all-value` (default ""; equal to it = no filter); `data-placeholder`;
`data-sort` (`text|num|date`; in server mode only columns that have it can sort); `data-hide="no"`;
`data-hidden` (hidden by default); `data-rownum` (client mode renumbers visible rows);
`data-value` (initial filter; ranges `"from|to"`; the URL wins). Text ops: contains (default),
notContains, equals, startsWith, endsWith; number ops: eq (default), ne, gt, gte, lt, lte.

Numbers depend on where they come from. Text people see or type (cell text, filter boxes) is Vietnamese
(on a page declaring `en-US` the two marks swap):
`250.000` = 250000, `1.234,5` = 1234.5. A dot that cannot group thousands stays a decimal point (`32.5`,
`0.125`). Machine values (`td` / `th` `data-value`, URL params, `setFilter`) follow `Number()`: `1.234` =
1.234; one that is not a machine number (`1.234.567`, `98,5`) is read as Vietnamese. Params always carry
machine numbers. Give cells whose text is not Vietnamese a `data-value`.

Root attributes / options (`HubGrid.init(root, opts)`; options win over attributes): `mode`
(`client`|`server`), `url` (`data-url`; URL sync on/off, default true in server mode), `urlMode`
(`data-url-mode`) and `loading` (`data-loading`), see "URL modes and loading state" below,
`storeKey` (`data-store-key`; hidden columns in localStorage `hub.grid.<key>.hidden`), `sortParam`
(`data-sort-param`, default `sort`), `defaultSort` (`-key`; marks the indicator, never sent as a param;
"no sort" returns to it), `resetParams` (removed from the URL on every change, e.g. `["after","offset"]`),
`fixedParams` (always merged, kept by `reset`), `onChange(state, params, grid)`, `toolbar`, `table`
(selector inside root, default `table`), `compactBelow` (px, default 768).

Events: `onChange(state, params, grid, {initial})` and `hubgrid:change` on the root (`detail = {state, params, grid, shown, total, initial}`);
fired only when the resulting params change. Instance: `state`, `params()`,
`setFilter(key, value, {op, value2, silent})`, `clear(key)`, `reset({silent})`,
`setOptions(key, options)`, `rebind()`, `apply()`, `isBusy()`, `destroy()`. Static: `HubGrid.init`,
`get(root)`, `anyBusy()` (focus in a control or a popover open: skip auto-refresh), `match(type, op, cell,
{value, value2})`, `toParams(columns, state, opts)`, `fromParams(columns, search, opts)`.

Reset button: a small funnel-with-x button (`.hub-grid-reset`, "Xóa tất cả bộ lọc") sits in the filter cell of the
`data-rownum` column (else the first filter-row cell with no control, else the toolbar). It is dim while the
state equals the defaults (`th data-value` values and `defaultSort`) and primary-coloured otherwise; a click
calls `grid.reset()` (`fixedParams` are kept, one change is emitted). In compact mode the panel starts with
the same icon-only button. Its title is "Xóa tất cả bộ lọc" when active, "Chưa có bộ lọc nào" otherwise. Hide it with `resetButton: false` / `data-reset-button="false"`.

Select filters are comboboxes: when `search-combobox.js` is loaded **before** `hub-grid.js`, each `select`
filter is enhanced with `SearchCombobox.enhance` (type-ahead, arrow, (x) to go back to "Tất cả"). The hidden
`<select>` still holds the value. Opt out with `selectCombobox: false` / `data-select-combobox="false"` (plain
`<select>`; also the behaviour when the script is not loaded). Note: a custom `data-all-value` other than `""`
makes the field required-style (arrow only, no (x)); "Tất cả" is then an ordinary list item.

Filter controls: text and number filters have an (x) inside the box at the right edge (`.hub-grid-fclear`,
"Xóa lọc"), shown while the box has text; a click clears that column (`grid.clear(key)`), Esc does the same.
They also have a funnel button (op menu + "Xóa lọc"), shown only when it offers operators: always in client
mode, in server mode only for a column with `data-param-op`. `clearButton: false` / `data-clear-button="false"`
gives the 1.1 controls (no (x), funnel always). Select and date
filters have neither (the "Tất cả" option and the popover's "Xóa" clear them). An active filter is shown by
`.hub-grid-f.is-active` (primary border and light tint). Controls keep a readable minimum width (select
84px, date 96px, range 130px, text/number 72px), so a narrow column makes the table wider instead of
cutting the text; a date input too narrow for its text shows an ellipsis and the full text as `title`.

Sticky header: make the WHOLE `thead` sticky (`thead { position: sticky; top: 0; z-index: 2 }`), not each
`th` with `top: 0`, so the header row and the filter row move together. All thead cells have an opaque
background (`--hub-grid-head-bg`, default `--hub-surface-2`/`#f8f9fa`) and separate rows with an inset
shadow instead of borders, so scrolled rows never show through between the two rows.

Keep the grid compact: mark rarely used columns `data-hidden` (hidden until the user ticks them in the gear
menu). This also holds for server-mode grids after the app replaces the table, and for columns that first
appear on a later rebind; a stored choice (`storeKey`) replaces it.

### URL modes and loading state (server mode)

Server mode defaults (since 1.0): `urlMode: "hash"`, `loading: true` - the page is rendered once and the app
loads the filtered data in the background. Client mode is unaffected (`urlMode` has no effect there, and
`loading` is a no-op). `url: false` turns URL sync off in every mode.

| `urlMode` | Where the state lives | What happens on a change | Use when |
|---|---|---|---|
| `"hash"` (default) | `location.hash` as a query string (`#name=dau&sort=-amt`); the query string is never touched | `history.replaceState` on the hash, then `onChange`; the app fetches data with `grid.params()` | list pages that load rows with fetch (no page reload) |
| `"query"` | the query string (`?name=dau`), as in 0.5 | `history.replaceState` on the query, then `onChange`; the app loads data itself | the server also reads the same query on a normal request, or you keep 0.5 behaviour |
| `"reload"` | the query string | `onChange`, then `location.assign()` to the URL with the new query (full page load) | pages rendered entirely by the server |

Hash mode details. Initial state is read from the hash; a hash without grid parameters counts as empty and the
query string is used instead (old `?status=pending` links keep working) - those grid params are then moved
out of the query into the hash (`replaceState`, other query params stay). When the initial state is not
empty, ONE change is emitted after `init` returns (microtask) with `initial: true` (`event.detail.initial` and
`onChange(state, params, grid, {initial: true})`), because the server-rendered first paint only knows the
query string. Apps must build their fetch URL from `grid.params()` and must NOT read `location.search` for
grid filters in hash mode. The hash holds only grid params (never `fixedParams`, which `params()` adds).
Do not use the same hash for anything else (tabs); a hash with no grid params is left alone until the first
change. `historyPush: true` (`data-history-push`) pushes a history entry per change instead of replacing,
and the grid listens to `hashchange`: back/forward re-read the state, update the controls and emit a change.

Loading state. In server mode with `loading: true` the grid enters the busy state when it emits a change:
the root gets `.is-loading` and `aria-busy="true"`; CSS shows a thin indeterminate bar on the bottom edge of
the filter row and dims `tbody` (opacity .5, no pointer events), without moving the layout (works with a
sticky `thead` and inside scroll containers). The state ends by itself when the table is replaced (rebind)
or rows are added to `tbody`, explicitly with `grid.loading(false)`, or after `loadingTimeout` ms
(default 15000). `grid.loading(true)` / `HubGrid.loading(rootOrGridOrSelector, on)` start it manually (for
app-driven refreshes); `grid.loading()` reads it. In `reload` mode the bar stays until the page unloads.
`HubGrid.anyBusy()` is unchanged (focus in a control or an open popover only).

```js
HubGrid.init(root, {mode: "server", onChange: (state, params) =>
    fetch("/rows?" + params).then(r => r.text()).then(html => { root.querySelector("tbody").innerHTML = html; })});
// keep the 0.5 behaviour: {urlMode: "query", loading: false}  (data-url-mode="query" data-loading="false")
```

Server pattern: the root stays, the app replaces the table (`root.innerHTML = html`). The grid notices
(MutationObserver), rebinds, keeps filter values and focus, and re-reads `data-options`:

```js
HubGrid.init(root, {mode: "server", resetParams: ["after"], onChange: (state, params) =>
    fetch("/rows?" + params).then(r => r.text()).then(html => { root.innerHTML = html; })});
if (!HubGrid.anyBusy()) refresh();   // in a polling loop
```

Toolbar: buttons inside `[data-hub-grid-actions]` that do not fit move (from the right) into a "…" menu.
Below `compactBelow` the filter controls move into a panel opened by a "Lọc" button with a badge.

`HubDateRange.open(anchor, {mode: "date"|"daterange"|"datetimerange", from, to, onApply(from, to),
onClear(), presets: true, min, max})`; values are `YYYY-MM-DD` / `YYYY-MM-DDTHH:MM:SS`. Pure helpers:
`HubDateRange.format(mode, from, to)` and `HubDateRange.parse("dd/mm/yyyy[ HH:mm[:ss]]")` (ISO or null).

## Use from a non-Django app

```
pip install "hub-ui @ git+https://github.com/nhonhoa/projectbrain@hub-ui-v2.6.0#subdirectory=packages/hub-ui"
```

```python
import hub_ui
from fastapi.staticfiles import StaticFiles
app.mount("/hub-ui/static", StaticFiles(directory=hub_ui.static_dir()))
# <script src="/hub-ui/static/hub-grid.js"></script>  <link href="/hub-ui/static/hub-grid.css" rel="stylesheet">
```

`hub_ui.static_dir()` returns the folder holding every JS/CSS file; importing `hub_ui` never imports
Django. Templates, template tags and the showcase need the `[django]` extra.

Number rounding (Python and JS alike): half away from zero on the decimal as written (`1.005` -> `1,01`,
`-2.5` -> `-3`), no `-0`, empty/non-numeric -> `""`.

Template tags (`{% load hub_ui %}`): filters `format_vnd`, `vn_number` (always Vietnamese), `hub_number`
(declared locale); tags `hub_locale_attr`, `query_replace`.

## Showcase page

One page with every control, static fake data, for opening the real thing. Mount it in the host
project's URLconf (it is only served when `DEBUG` is on or the user is staff, otherwise 404):

```python
urlpatterns += [path("hub-ui/", include("hub_ui.urls"))]   # -> /hub-ui/showcase/
```

`?w=768` (or the width buttons) shows the narrow layout. Bootstrap and Bootstrap Icons come from a CDN.
A new template or public JS module must be added to the page: `tests/test_showcase.py` fails otherwise.

### So ảnh trước và sau

Run the dev server, then before touching a shared control, with the old version installed:

```
python -m hub_ui.tools.showcase_snap http://127.0.0.1:8000/hub-ui/showcase/ shots/before
```

Change the control, bump the version, snapshot again into `shots/after`, and compare
`showcase-1280.png` and `showcase-768.png` by eye. The browser is found via the `CHROME` environment
variable or the usual Chrome/Edge install paths.

## Versioning

Semantic versions, one git tag per release: `hub-ui-vX.Y.Z`. Pin the tag in your requirements.
Never edit an installed copy of this package inside a consumer project: change it here, bump the
version, update `CHANGELOG.md`, tag, and upgrade the consumers.

## Tests

```
pip install -e . pytest
pytest -q
```

The number-formatting contract test runs the same recorded cases against the Python filters and
against `HubFmt` (needs `node`; skipped when missing). The reading cases and the `HubNumber` input tests need
`node` and `jsdom`.
