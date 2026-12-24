---
applyTo: "**/*.html"
---

# HTML & Landing Page Review Focus

- **Accessibility:** Verify `lang="en"`, descriptive `alt` text on every non-decorative `<img>`, keyboard activation (`Enter` / `Space`) and `Escape`/backdrop close on interactive cards or `<dialog>` lightboxes, and visible focus outlines (`:focus-visible`).
- **Waitlist & UTM integrity:** Ensure `handleWaitlistSubmit` preserves `site_id`, `book_id`, `utm_source`, proper button disable/re-enable on network error, and safe DOM text assignment (`textContent`, never `innerHTML`).
- **Open Graph & SEO:** Confirm `og:image`, `og:title`, `og:description`, and canonical URLs point to valid `https://sinopepress.com/...` assets.
- **Responsive layout:** Flag fixed pixel widths that overflow narrow mobile viewports (`< 375px`) where Reddit and Meta ad clicks predominantly land.
