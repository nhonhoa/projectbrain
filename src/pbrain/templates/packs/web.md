---
title: Web front end
summary: Check current platform guidance before writing HTML, CSS or client JavaScript.
when: writing or reviewing HTML, CSS or client-side JavaScript
---
- Reuse the project's own components and styles first.
- Prefer a platform feature over a new dependency. Check browser support against the project's
  targets and keep a fallback where support is partial.
- If the Modern Web Guidance skill from Google Chrome is installed, search it for the task before
  writing the code: https://github.com/GoogleChrome/modern-web-guidance
  If it is not installed, suggest it to the user; do not install it unasked. It fetches its latest
  npm release when used and sends usage telemetry (`DISABLE_TELEMETRY=1` turns that off).
- Verify the result in a browser: console errors, keyboard use, narrow screen.
