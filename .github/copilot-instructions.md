# GitHub Copilot Code Review Instructions — kiln-validate-pages

`kiln-validate-pages` is the public GitHub Pages storefront (`https://sinopepress.com/`) for Sinope Press book previews and paid-validation waitlists (`Kiln → Lighthouse`).

Review strictly within the scope of the PR. Path-specific focus rules live under `.github/instructions/*.instructions.md`.

## Global Invariants (Always Enforce)

- **Public repo security & privacy:** This repository is public. Flag any committed secrets, tokens, emails of real waitlist subscribers, third-party ad-tracker cookies, or unsafe DOM sinks (`innerHTML` with untrusted input, `http://` mixed content).
- **Analytics & ad compliance:** Every catalog-linked edition page (`*/index.html`) must keep Lighthouse analytics (`https://lh.sinopepress.com/js/lighthouse.js`), the `/api/waitlist` endpoint with `data-book-id` and `utm_source` capture, the `Privacy Policy` disclosure (`id="privacy"`), and `hello@sinopepress.com`.
- **Custom domain & assets:** `CNAME` (`sinopepress.com`) and `.nojekyll` must never be altered or removed; web images must match their extension's real format and stay under the `3.0 MiB` budget (never commit 300-DPI print PDFs or print masters).
- **Third-party Actions:** All third-party GitHub Actions must be pinned to full 40-char commit SHAs with minimal `permissions`.

## Out of Scope (Do Not Flag)

- Legacy unlinked stubs (such as `black-mold/index.html`) unless explicitly modified by the PR.
- Copy/stylistic prose preferences that do not introduce factual errors, broken HTML, or missing privacy disclosures.
- Speculative build-system migrations (the repo is intentionally zero-dependency static HTML).

## Review Style

- Prioritize **broken links/assets, accessibility defects (keyboard navigation, missing `alt`, broken dialogs), XSS/mixed-content security bugs, and broken waitlist/UTM attribution** with a concrete failing scenario.
- Group related findings into one comment rather than posting near-duplicate threads.
