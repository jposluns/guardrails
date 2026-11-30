---
corpus-id: sesres
origin: pack
family: aiqt
tier: 10
facet: TRUST
secondary: [PROGR]
slug: session-resume-from-handoff
map-iso-42001-broad: [8.1]
---

# Resume from the durable handoff

A session resumes from its durable handoff rather than starting cold, and works under a single named
operating mode.

On resume the session re-reads the steps of every recorded maintainer decision and takes each step
not recorded done as open work.
