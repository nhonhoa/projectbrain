---
title: Safe refactoring
summary: Moving code without changing behavior, one checked step at a time.
when: refactoring, moving code or splitting a large file
---
A refactor moves and organizes code. Behavior stays the same.

1. Before editing: list the symbols to move, find every import and caller, and run the tests to get
   a baseline pass count. No tests for the area: say so and agree on another check first.
2. Move first, delete later: copy into the new module, then turn the old one into a thin re-export
   so existing callers keep working. Each new file has its own imports.
3. One extraction per commit. Run the tests after each. Fewer passing than the baseline: revert that
   step and fix the cause, do not patch around it.
4. Do not mix in logic changes, renames or features. A bug found on the way gets noted and fixed in
   its own commit.
5. Check implicit behavior that a move can lose: import side effects, registration by import,
   decorators, shared caches, framework discovery by file location.
6. Remove the old facade only after a search shows no caller left.
