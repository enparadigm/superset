# Fix: duplicate CTA link in report/alert emails

## Problem

Every Superset Report/Alert email rendered **two** CTA buttons, both using the
same label text (`EMAIL_REPORTS_CTA`), so recipients saw what looked like one
duplicated button with no visible distinction between them (e.g. AU Bank's
"Review and Update of Collaterals" report — subject showed both buttons as
identical-looking "ExploreinSharpsellAdmin" text):

1. **Stock Superset link** — `self._content.url`, pointing at the report's
   own chart/dashboard Explore page.
2. **Sharpsell CTA link** — `app.config["SHARPSELL_ADMIN_ANALYTICS_URL"]`,
   pointing at the tenant's admin-panel analytics page, added in commit
   `1c1af43a73` ("added sharpsell CTA to email notifs").

That commit appended the new admin link **next to** the existing stock link
instead of replacing it, so both rendered unconditionally in every email.

AU Bank explicitly asked (via Naman Handa, Dec 2026) to show only one
hyperlink, pointing to the admin login page — i.e. drop link 1, keep link 2.

## Fix

`superset/reports/notifications/email.py` — removed the stock link line from
the email body, leaving only `cta_html` (the Sharpsell admin-analytics link):

```diff
               <body>
                 <div>{description}</div>
                 <br>
-                <b><a href="{self._content.url}">{call_to_action}</a></b><p></p>
                 {cta_html}
                 {html_table}
                 {img_tag}
               </body>
```

## Scope / impact

This file is shared by every tenant built on top of this image lineage, not
just AU Bank — at last check, 241 tenants' Parameter Store config
(`NON_CREDS`) carry `SHARPSELL_ADMIN_ANALYTICS_URL`, implying this same
duplicate-link behavior is present fleet-wide, not an AU Bank-only issue.

**Before shipping this**: confirm no tenant actually relies on the removed
stock Explore/dashboard link in their report emails — this change removes it
for everyone sharing this codebase, not just AU Bank.

## Branch

This fix is applied on `email-link-remove-upgrade/6.1.0`, branched from
`upgrade/6.1.0` (Sharpsell's in-progress carry-forward of custom patches onto
Superset 6.1.0). The same two-link bug was present, unfixed, on
`upgrade/6.1.0` as well as on the currently-deployed
`v1.0.14-clickhouse-upload-perf` (and descendant hotfix tags) lineage that
AU Bank and other tenants currently run — this branch only fixes the 6.1.0
carry-forward; the older deployed lineage would need the same change applied
separately if fixed there too.

**Not yet committed** — changes are in the working tree only, pending review.
