---
title: Fix the family, not one member
summary: A fix in one of several similar modules is checked against its siblings and placed at the right level.
when: fixing or extending one of several similar modules (providers, adapters, plugins, connectors)
---
1. Look sideways before coding: search the sibling modules for the same bug, workaround, constant or
   selector. Ask whether it comes from this member or from how this kind of module works.
2. Two or more have or need it, or it touches the contract with the host: put the mechanism in the
   shared layer and let each member declare only its data. One case with no second user: keep it
   local, do not generalize on speculation.
3. Keep the shared change backward compatible (optional settings with defaults) and test the shared
   part on its own.
4. Move every affected member to the shared version in the same change and run its tests.
5. Place each value at the right level: a mechanism in the shared layer, a fact about the external
   system in the module, a per-customer or operator choice in instance configuration.
6. Report what was generalized, who adopted it, who did not and why.
