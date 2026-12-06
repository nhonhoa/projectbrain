---
title: Plugin kit (PDK) and plugins
summary: Contract, compatibility, tests, isolation and placement rules for a host that loads plugins and the kit its authors use.
when: building or changing a plugin development kit (PDK), a plugin or provider, or the host code that loads plugins
---
The kit is for people outside the host who write plugins (providers, solvers, adapters); the host
loads them. A plugin never imports host code, and the kit never imports a web framework.

1. **Contract.** One abstract base class, required methods marked `@abstractmethod`. Capabilities
   come from the base class or from the manifest, not both. Metadata lives only in a manifest file
   (key, name, version, `api_version`, dependencies without URLs); unknown manifest fields are
   rejected, with a hint for the likely typo (a key that is derived from the base class says so). Configuration is a typed model that forbids extra fields, secrets typed as secret
   strings; the host builds its form from the schema. One folder per plugin, folder name = key,
   loaded under its own namespace; a duplicate key is rejected, never "last one wins". The key
   pattern is defined once, in the kit.
2. **Compatibility.** Check at every load: same major, plugin minor not newer than the host's. A
   mismatch fails that plugin only. `api_version` of the contract is separate from the package
   version; changing the contract changes it, and a test pins the contract surface (class names,
   method signatures).
3. **Tests without the host.** The kit ships a fake context (no database, no framework), contract
   tests every plugin must pass (manifest, schema, no secret leaking through `describe` or logs,
   declared capabilities), fake HTTP, sample data, a stand-in plugin that implements every branch
   (it is also the example), and a pytest plugin that loads the plugin folder. The `validate` command runs the same checks as those tests.
4. **Release.** The kit is its own package with tags and a CHANGELOG that records `api_version`
   changes, installable without the host. A packaged plugin (zip) is installed after checking path
   traversal, symlinks and size; the old version is backed up and the sha256 recorded.
5. **Isolation.** Each error class of the kit has one fixed host reaction (transient: retry with
   backoff; configuration or authentication: pause that instance; unsolvable: next step). Every
   call into a plugin has a time limit that works even when the plugin blocks. Unexpected errors
   and import failures, including `SystemExit`, never crash the host. Secrets are encrypted per
   instance, handed only to that plugin, masked in logs and error messages; the UI shows only
   "set" or "not set". Missing optional external configuration returns empty or waits; it never
   crashes or blocks other flows.
6. **Where a value belongs.**

   | Level | What goes there |
   |---|---|
   | Kit | mechanisms shared by plugins, and the contract with the host |
   | Plugin | facts about the external system, the same for every customer (URLs, selectors, texts) |
   | Instance | what differs per customer or account, or what an operator tunes (credentials, limits) |
   | Host settings | defaults and limits across all plugins and instances |

   If two customers of the same external system could ever need different values, it is instance
   configuration; otherwise it is the plugin's. Never copy a plugin fact into instance configuration
   (copies drift and each instance breaks alone when the system changes). Never hard-code a
   per-customer choice in plugin code. Anything that touches the external system without an account
   (probing pages, collecting samples) goes through the plugin definition, never an instance.
   Changing instance data in a live system is an operational action: report old and new values.
7. **Fixing one plugin.** Look at its siblings first (see the `generalize` pack). When the problem is
   shared, put the mechanism in the kit, let each plugin declare only data, and move every affected
   plugin in the same change. Kit changes stay backward compatible: optional attributes with
   defaults, never a new required attribute on the host-contract protocol. Document the change in
   the kit's reference.
8. **Host and plugin behavior.**
   - A plugin is a stateless singleton: per-instance data arrives through the context and the
     config, never through module state.
   - The host calls a plugin only through one dispatcher (a capability call), not by reaching into
     its classes.
   - Capabilities are required or optional. A required one is an abstract method: a plugin without
     it does not load, and the host never meets an error for it at call time (throwing for a
     required feature is a bug). An optional one is declared by the plugin; the host asks whether it
     exists before it shows or calls anything, so a plugin without it simply has no related screens,
     menu entries or actions on its instance, and existing plugins need no change. The base method
     of an optional capability returns one typed "not available" result only as a last guard.
     Callers ask the capability, never which plugin it is (no `if key == "..."` in the host).
   - A plugin that receives webhooks verifies the signature, deduplicates, queues the work and
     acknowledges fast; inbound handling is idempotent.
   - Behavior of an external system you could not verify is marked (`TODO(verify)`) and tested
     against a fake until a real check is done.
   - Plugin tests never depend on the folder name; they resolve the plugin from the test file's
     own path.
   - A plugin that runs in a separate process (worker, connector) needs the same kit version on
     both sides, checked at start.
9. **Documentation.** "Write a plugin in 3 steps": `new <key>` generates a working plugin with its
   test; fill in the required methods; run `validate` and pytest, then `pack`. At least one example
   plugin runs in CI.
