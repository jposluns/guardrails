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
the commit will record against its base (its sole parent, its first parent for a merge commit, or the empty
tree for a root commit), which the staged content governs, distinguishing changed items from contextual
references. Treat any supplied message as a draft: correct a claim that misstates a change the diff makes, and
for a claim about a change the diff does not make, complete that change only when the task in hand requires it
and otherwise remove the claim; report a corrected message, before committing, to whoever supplied it.
