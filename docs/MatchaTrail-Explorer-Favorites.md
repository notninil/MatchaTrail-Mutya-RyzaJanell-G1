# Explorer Favorites

SDD F-06 is implemented as an Explorer-only personal list of cafes. BR-11 is enforced by the existing unique user/cafe constraint. Save and Remove are CSRF-protected POST actions. A save requires one of the signed-in Explorer's visits to the cafe; removal uses only the Explorer's own association. Repeated saves and removals are safe. The selected ticket page is preserved through a local redirect.

Tickets show Save or Remove by cafe. The overview has a collapsible Saved cafes section, with a count, an empty-state hint, and eight cafes per page ordered by cafe name then primary key. The section stays open when paging or removing from the overview.

Visit edits or deletion leave Favorites intact. Existing inactive cafes remain visible and removable. Permanent account or cafe deletion cascades the association through Django. Cafe cascade differs from the original SDD draft's cafe deletion restriction for Favorites. Check-in deletion protection and Review semantics are unchanged.

The schema and showcase seed stay unchanged. Tests cover roles, forged IDs, CSRF, idempotence, concurrency, private retrieval, lifecycle, pagination, query bounds and preserved visit data.
