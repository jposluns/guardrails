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
whose passes both return a proper verdict, as verifier-delivery-completeness defines one, is recommended
for every change, critical or not, where two are available. A family is the vendor of the model observed
to run the pass, never of the model or route requested, and a second family from any vendor counts. When
a second model family is not available, fall back to two independent, differently-primed passes in
separate clean contexts and record the reduction: the fallback keeps work moving but is not the equal of
two families and supplies no acceptance or convergence, which wait for the two-family pass once a second
family becomes available. Under this recommendation, unavailable means unreachable, not merely
unbudgeted. A third family is added only for a named change whose real need is recorded before that
family's leg is sent; a rule that always adds a third is not such a need. None of this is a hard gate for
an adopter: it is a recommendation.
