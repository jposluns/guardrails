---
corpus-id: chtrk1
origin: pack
family: aiqt
tier: 10
facet: TRUST
secondary: [INTEG]
slug: change-record
map-nist-airmf-broad: [MANAGE 4.1]
map-nist-80053-broad: [CM-3]
map-nist-ssdf-broad: [PO.3.3]
map-iso-42001-broad: [7.5.2, 7.5.3]
map-iso-23894-broad: [6.7]
---

# Change record

Every substantive change carries a record of what changed, when, and why, tied to the version it shipped in.
Backlog item numbers are permanent and never reused, even when a change is later reverted or superseded.

Before committing, reconcile every claim the commit message makes about what the commit changes with the diff
the commit will record against its parent, which the staged content governs, distinguishing changed items from
contextual references. Treat any supplied message as a draft: complete the change behind an unsupported claim
only when the task in hand requires it, and otherwise remove the claim; report a corrected message to whoever
supplied it.
