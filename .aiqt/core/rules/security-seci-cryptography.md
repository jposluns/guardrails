---
corpus-id: seccry
origin: pack
family: security
facet: SECI
secondary: [SECC]
slug: cryptography
map-cwe-tight: [CWE-295, CWE-327]
map-cwe-broad: [CWE-311]
map-nist-80053-tight: [SC-13]
map-nist-80053-broad: [SC-8, SC-28]
map-nist-ssdf-broad: [PW.5.1]
map-iso-23894-broad: [A.8, A.11]
map-owasp-web-tight: [A04]
map-owasp-asvs-tight: [V11]
map-owasp-asvs-broad: [V12]
map-owasp-proactive-tight: [C2]
map-owasp-cheatsheet-tight: [cryptographic-storage]
map-owasp-cheatsheet-broad: [transport-layer-security]
map-csa-ccm-tight: [CEK-04]
map-csa-ccm-broad: [CEK-03]
map-csa-aicm-tight: [CEK-04]
map-csa-aicm-broad: [CEK-03]
---

# Sound cryptography

Cryptography uses current, approved algorithms and correct parameters, with no weak, deprecated, or
home-grown schemes. Data is protected in transit and at rest to the strength its sensitivity requires.
Protection in transit is never defeated by disabling its verification: certificate and hostname validation
stay on, and code never disables TLS peer verification or accepts a self-signed or mismatched certificate
to work around a connection error.

Where an organization selects an integrity-hashing algorithm and no external mandate applies,
SHA-512 or BLAKE2b is recommended. Where an organization selects a message authentication code
(MAC) and no external mandate applies, HMAC-SHA-512 or KMAC256 is recommended.

SHA-256 for integrity hashing and HMAC-SHA-256 for MACs remain acceptable when they meet the
applicable requirements and use correct parameters. These recommendations do not require
migration from SHA-256 or HMAC-SHA-256 or make an otherwise compliant use non-compliant.

Where an external specification or mandate determines the algorithm, this recommendation does
not override that requirement. Historical SHA-256 evidence retains its labels and recorded digests.

Hybrid post-quantum key exchange is recommended, not required, where the stack supports it, for example
X25519MLKEM768 in TLS and mlkem768x25519-sha256 in SSH. Pure ML-KEM key exchange is an approved option,
not a defect. A home-grown combiner of classical and post-quantum key material is never acceptable.
Hybrid key exchange protects only traffic encrypted with keys from a hybrid exchange; it gives no
protection to traffic protected by a classical exchange, including traffic recorded before hybrid key
exchange was in use, and does
not protect signatures or stored data. This rule adds no requirement to adopt post-quantum signatures or
certificates for now. Where an external specification or mandate applies, it takes precedence over this
paragraph.
