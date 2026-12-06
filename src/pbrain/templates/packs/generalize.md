---
title: Fix the family, not one member
summary: A fix in one of several similar modules is checked against its siblings and placed at the right level.
when: fixing or extending one of several similar modules (providers, adapters, plugins, connectors)
---
1. Look sideways before coding: search the sibling modules for the same bug, workaround, constant or
   selector. Ask whether it comes from this member or from how this kind of module works.
2. Members of one kind share one business, so generic first: put the mechanism in the shared layer
   and let each member declare only its data. Keep it local only when it cannot be generalized
   (a fact about one external system). The shared layer answers "not available" by default
   (a typed result or a capability check), and only the members that have the feature implement
   it; callers ask the capability, never the member's name. For large generic work write a short
   plan first: a table of what each sibling does today.
3. Keep the shared change backward compatible (optional settings with defaults) and test the shared
   part on its own.
4. Move every affected member to the shared version in the same change and run its tests.
5. Place each value at the right level: a mechanism in the shared layer, a fact about the external
   system in the module, a per-customer or operator choice in instance configuration.
6. Report what was generalized, who adopted it, who did not and why.
7. The members are plugins of a plugin kit (PDK)? Also follow the `pdk` pack: it fixes the four
   levels and the kit contract.
