---
corpus-id: vrfdiv
origin: pack
family: aiqt
tier: 10
facet: QUALI
slug: verifier-diversity
map-nist-airmf-broad: [MEASURE 1.3, MEASURE 2.1]
map-nist-80053-broad: [SA-11(3)]
map-nist-ssdf-broad: [PW.7.1]
map-iso-42001-broad: [A.6.2.4]
---

# Verifier diversity

Diversify the verification so it surfaces different failure classes: running it across two model families
is recommended where two are available, and a second family from any vendor counts. When a second model
family is not available, fall back to two independent, differently-primed passes in separate clean
contexts, which is the accepted fallback and not the equal of two families; record the reduction and run
the two-family pass once a second family becomes available. Unavailable means unreachable, not merely
unbudgeted: cost never buys the reduction. For a critical change, the recommendation is two families
whose passes both return a proper verdict, as verifier-delivery-completeness defines one. A third family
is added only for a particular change that shows a real need for it; a standing rule that always adds a
third family is not such a need. None of this is a hard gate for an adopter: it is a recommendation.
