---
title: Creating and changing endpoints and tools
summary: Reuse or extend an existing endpoint or tool before adding one; one business rule has one implementation; a generated catalog makes growth visible.
when: adding, changing, renaming or removing an HTTP endpoint, route, API view or MCP tool
---
An endpoint is a promise to callers and a cost to keep. Adding one "to be safe" is not safe: it
leaves two paths to keep in step. Decide in this order and stop at the first that works.

1. **Find first.** Before writing a route, list the existing ones (the route catalog below, or the
   framework's route dump) and search by resource noun and by the response fields you need. Say in
   the change description what you found: "existing X, reused / extended / not enough because Y".
2. **Use it as it is.** The data or action may already exist: call it, filter on the client, add a
   caller. Missing from an SDK or docs is not a reason for a new route.
3. **Extend it, additively.** Add an optional query or body field, an optional response field, or a
   `kind` / `scope` / `period` value on the same endpoint. Old callers see no change.
4. **New endpoint only if** the resource is new, or the audience, auth scope or lifecycle differs.
   Write the reason next to the route in the catalog.
5. **One resource, one path.** Do not add a route per button, page, period or scope: names ending
   in `-year`, `-month`, `-all`, `/list`, `/save`, `/delete`, or a second prefix for the same
   verbs, mean a parameter or an HTTP method is missing. No alias of the same view under two paths
   (with and without `/api`, legacy copy); rename once and keep the old path as a dated redirect.
6. **A second surface for another audience** (admin UI versus public API) calls the same service
   function; only auth and shape differ. Never copy the logic.
7. **Route catalog, checked by a test.** Generate the list of routes (method, path, view, auth,
   audience: `public`, `internal`, `ui-only`) from the app itself and commit it. A test fails when the
   app and the file differ, so a new route is a visible diff someone reads. Each entry has an owner
   and its callers (SDK function, page, service) or the word `external`. An entry with no caller and
   no documentation is a removal candidate; review them on each release.
8. **Public endpoints follow the SDK rules** (`pbrain packs show sdk`): version prefix, additive
   changes only, stable error codes, unknown request fields rejected, no secret in the path or query.
   `ui-only` and `internal` JSON may change with its page but is never documented as a contract.
9. **Changing or removing.** Rename or reshape = add the new, mark the old deprecated with a date and
   a pointer, keep it one minor release, remove when its logs show no calls. Delete the route, its
   catalog entry, its docs and its SDK function in one change.
10. **Naming.** Plural nouns for resources, kebab-case, the verb is the HTTP method; an action that is
    not CRUD is a sub-resource verb (`/orders/{id}/cancel`), the same pattern everywhere in the repo.
11. **One business rule, one implementation (SSOT).** Two endpoints that do the same business are not
    both kept: pick the owner (the one with the wider contract or more callers), make the other call
    it (or redirect to it) and delete the copied logic. Do this when you find the duplicate, in the
    same change or the next one, not "later": note the pair in the catalog until it is done. Keep
    behavior identical first (tests on both paths before and after), then retire the old path by rule 9.
12. **MCP tools are endpoints.** Every rule above applies to a tool: the catalog lists tools with
    their wrapped service or endpoint; a tool calls the same service function as the endpoint
    instead of its own logic; a new variant is an optional parameter, not a second tool with a
    similar name; a tool without a caller or a doc is a removal candidate.
    Tools register in one registry (a dict, not an if-chain on names); the catalog, the counts in
    docs and the tool list in tests are generated from it and a test fails when they differ.
    Mark each tool read-only or destructive; a destructive one takes an explicit `confirm`. Keep
    schemas plain (no unions) for the weakest client. One package, one source: never copy a tool
    package into another repo, consume it.
13. **A change that reaches another project's client is agreed with that client.** Before it goes
    live, write a change note per route (who calls it, which fields they read, what changes: nothing,
    results, or behind a flag), send it to the owner of each consumer, and have them run their own
    integration against the new version. A behavior change that improves results still ships behind a
    flag, off by default, with a before/after table of sample inputs. Deprecation headers and the
    sunset clock start after each consumer confirms, not before; remove only when their logs also show
    no calls.
