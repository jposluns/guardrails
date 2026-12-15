# TODO

Forward-looking backlog of planned enhancements for the guardrails AIQT pack. This file is an
index-only roadmap (one row per open item, in priority bands); the per-item detail lives in the
maintainer's private backlog, joined by the stable id, and is not part of this
public repository (the detail does not need public visibility). Items are added when identified and
rotated out when completed. Historical change detail lives in [`CHANGELOG.md`](CHANGELOG.md).

This file is for information only. It is not part of the rules the pack ships, so the pack's
automated checks on rule content, metadata and version numbers do not apply to it.

**This file is GENERATED from the maintainer's private backlog; do not edit it by hand.**

---

## How items are numbered and formatted

Items are grouped into five priority bands by work type: **P1** fix errors and prevent recurrence;
**P2** fill significant gaps; **P3** tooling; **P4** adopter experience; **P5** future direction.
Within a band, rows run in a deliberate order; a row's **position** is the queue order, not its number.

The row is `| ID | Status | Item | Tags |`. The `Status` cell shows how far the item has progressed, in
plain words:

- `In progress (#NNN)`: work on the item is under review in the named open pull requests.
- `Partly done`: part of the item's work is merged; the rest is still open.
- `Planned`: planning or design has started; no implementation is merged or under review yet.
- `Not started`: queued; no work has started.

The `Item` cell carries a one-line title with its `(severity, effort)` tag. The `Tags` cell carries
`[public]` (every row in this file) plus any of these tags: `[tooling]` the pack's own tools and
the OPF (operational files) framework; `[adopter]` affects projects that adopt the pack; `[future]` an idea under
consideration, no dates yet; `[release]` a step in cutting a release; `[1.1.1]` must merge before the
release 1.1.1 cut begins; `[1.1.1 cut]` a step of the release 1.1.1 cut itself, done in order at the cut
once every `[1.1.1]` item has merged; `[docs]` a documentation change; `[corpus]` the pack's rule
content; `[BLOCKED: ...]` waiting on the named dependency or decision.

**The id is a permanent identity, never recycled, and decoupled from the display band:** an item keeps
its id when it rebands, so one id maps to exactly one item across the whole history of the file. A
closed item's id retires with it and is never reused; items are never renumbered when the file is
reorganized.

**Effort scale**: **XS** single-line / single-cell; **S** single-section add; **M** multi-file bounded;
**L** new artefact + propagation; **XL** new domain / pack-wide reshape (may split). Severity is
`H[critical]` / `H` / `M` / `L` / `FYI`.

---

## Priority 1 - Fix errors and prevent recurrence

Fix errors and prevent their recurrence. Worked first.

| ID | Status | Item | Tags |
| --- | --- | --- | --- |
| FIX-SITE-FAMILY-FOOTER-7 | Not started | aiqt.ai footer lacks the seventh project card and loads assets from the draft path (S, S) | `[public]` |
| MODE-CANONICAL-SOURCE | Partly done | Hooks that depend on the operating mode read both a configured canonical mode file and the session record, and treat the mode as unattended when either says so (reading one configured file already works) (H, S) | `[public]` `[tooling]` |
| FIX-411-REBUILD-CHILD-CONTRACT | Planned | Gates run loaded code in a child under the shared fail-closed contract (M, M) | `[public]` `[tooling]` |

## Priority 2 - Fill significant gaps

Fill significant gaps: strengthen capabilities that exist but are too thin to rely on in practice, and add the significant capabilities that are missing.

| ID | Status | Item | Tags |
| --- | --- | --- | --- |
| MAPPINGS-FIT-SWEEP | Not started | Published framework mappings: remove or downgrade weak and over-labelled fits, then judge the rest (M, M) | `[public]` `[corpus]` |
| GD-152 | Not started | A portable way for an adopting project to track review findings to an outcome: queue them, bring overdue ones back at the start of a session, and escalate any left unhandled (M, L) | `[public]` |
| PYTHON-FLOOR-U7 | Not started | Python 3.14 floor: the release note, written into the changelog in step 1 of the 1.1.1 cut (M, XS) | `[public]` `[adopter]` `[release]` `[1.1.1 cut]` |
| AIQT-INSTRUCTION-BUDGET | In progress (#392) | Cut the pack's instructions that load in every session from 112,222 to at most 90,000 characters: decide where each rule's detail belongs, move that detail into the layer loaded only on demand, then make the size check enforce the 90,000 limit (H, L) | `[public]` |
| TOOL-MERGE-TRAIN | In progress (#390) | Merge-train tool: after each merge, bring every open pull request up to date with main, regenerate the generated release files, rerun its checks and push the result (M, S) | `[public]` `[tooling]` |
| SEED-TRACKER-LABEL-ADOPTER-SHAPES | Not started | Adopters declare their own work-label shapes for the internal-names gate, with an added-lines mode for review packs (M, M) | `[public]` `[adopter]` |

## Priority 3 - Tooling

Tooling: the pack's operational-files framework, migration and adoption machinery, and internal apparatus.

| ID | Status | Item | Tags |
| --- | --- | --- | --- |
| PREVIEW-FLEET-PORT | Planned | Port ten more generally useful hooks to the .preview/ channel, separate from the hooks already published there (M, L) | `[public]` `[tooling]` |
| VER-1 | Partly done | Release and version process for adopting projects: the remaining steps for tagging releases so adopters can pin a version and verify it (the core version checks are merged) (H, XL) | `[public]` |
| REL-1 | Planned | Cut release 1.1.1 (version tag, published digest and short changelog) in eight steps, the rows that follow, done in order (H, M) | `[public]` `[release]` `[1.1.1 cut]` `[BLOCKED: waits for every item tagged 1.1.1 (not 1.1.1 cut) to merge]` |
| REL-111-DECLARE | Planned | Release 1.1.1 cut, step 1, before the freeze: prepare the cut on main, writing the changelog entry's items into `[unreleased]`; the cut declaration, the fold of `[unreleased]` into the 1.1.1 release (which sets the plain version) and the id-history relabel land together in the freeze pull request (REL-111-PUBLISH; RELEASING.md step 1 puts the declaration and the fold in the freeze pull request, but does not yet name the relabel, and the runbook item covers it), never under this row, because a fold that lands without the relabel leaves the relabel out of reach for good; retire 1.1.0, which is skipped: confirm that no public text still promises a feature for 1.1.0, crediting to 1.1.1 what main ships and describing the rest as 1.2.0 (the development assistant's setup wizard, install doctor and per-agent files are decided for 1.2.0), across README.md, roadmap.toml and disclosure.toml (which generate ROADMAP.md and DISCLOSURE.md), the site/draft-src/ sources of the generated site pages (disclosure.toml there generates site/disclosure/index.html, teams.toml site/teams/index.html, home.toml site/index.html), the hand-written site/tech-details.html, docs/development.md (which generates site/development.html), tools/check_overclaim.py and .aiqt/core/gates/manifest.toml; IN_DEVELOPMENT_VERSIONS in tools/check_site_versions.py already reads {"1.2.0"}; keep every entry in .aiqt/core/id-history.toml that records the release in which an id first appeared at 1.1.0 until the freeze (every entry records 1.1.0 today; an id added before the cut records 1.1.0 too, and the version-monotonicity check refuses another version, exit 2), since REL-111-PUBLISH relabels them all to 1.1.1 in the freeze change, the one change that check allows it in; the text that names 1.0.5 as the current release (docs/evidence.md, which generates site/evidence.html, and the Skill sentence in site/draft-src/install-details.toml, which generates site/install/details/index.html) changes in the freeze pull request under REL-111-PUBLISH, never under this row, since main still carries the unreleased 1.1.1-dev until the fold (H, L) | `[public]` `[release]` `[1.1.1 cut]` |
| REL-111-PUBLISH | Planned | Release 1.1.1 cut, step 2, one pull request covering RELEASING.md steps 1 to 5 (RELEASING.md itself differs: step 5 lands steps 3, 4 and 5 as one pull request and step 1 names a separate freeze pull request; that runbook difference is left to the maintainer): in one change, declare the cut and fold `[unreleased]` into the 1.1.1 release (RELEASING.md step 1), and relabel every `[[born]]` row of .aiqt/core/id-history.toml from 1.1.0 to 1.1.1, which the version-monotonicity check allows only in that same change (RELEASING.md step 1 does not name the relabel; that gap is left to the maintainer); keep the first-pin demonstration .aiqt/release/first-pin-demonstration.toml current (tools/gen_first_pin_demo.py generates it; it is tracked on main already, and the freeze pull request changes it only when the generator sweep rewrites it), which the pre-tag check of REL-111-QA-PRETAG reads; freeze the release content with every check passing, regenerate the manifest, record the artifact digests in changelog.toml, fill the Built from and Checksum fields on the evidence page (edit docs/evidence.md, regenerate site/evidence.html with tools/gen_site.py, then regenerate the manifest), and confirm the artifact checksum check is armed and passing (the release files, four from 1.1.1 on: the skill zip site/downloads/aiqt-skill-1.1.1.zip, the instructions file site/downloads/aiqt-instructions.md and the two plugin archives site/downloads/aiqt-plugin-1.1.1.zip and site/downloads/aiqt-hooks-plugin-1.1.1.zip (RELEASING.md steps 2 and 3); the skill and both plugins take the pack version, 1.1.1, and the Version line of the two short instruction files, site/downloads/aiqt-instructions-8k.md and -5k.md, follows it); in the same pull request, replace the text that names 1.0.5 as the current release: docs/evidence.md (its release heading, Version line, test-status text and the artefact line, which names the two 1.0.5 files and must name the four 1.1.1 files), regenerated into site/evidence.html with tools/gen_site.py, and the Skill sentence in site/draft-src/install-details.toml, which becomes "The Skill is version 1.1.1, matching AIQT pack release 1.1.1." (the version bump checklist of RELEASING.md step 1 states only that Skill sentence; RELEASING.md does not yet state the evidence page's release heading, Version line, test-status text or artefact line edits, and the runbook item covers them) (H, M) | `[public]` `[release]` `[1.1.1 cut]` |
| REL-111-QA-PRETAG | Not started | Release 1.1.1 cut, step 3, before tagging: QA, an independent review of the release candidate (the step 2 merge commit), passes and its result is recorded as an attestation, a TOML object bound to that commit with one passing result from each of the three required reviewer families, in the exact shape the QA attestation object schema of tools/check_release_build.py defines (RELEASING.md step 5b gives the pre-tag command, not that shape), which the release record later identifies by its digest; then the pre-tag check (tools/check_release_build.py --pre-tag) passes, including the first-release evidence it requires (--first-pin --evidence): it relies on .aiqt/release/first-pin-demonstration.toml, tracked on main and kept current in the freeze pull request under REL-111-PUBLISH (RELEASING.md step 1 says only that the genesis release's freeze pull request carries the demonstration file the step 5b evidence references and that the file must be committed before the freeze; it does not yet name this path, and the runbook item covers it), and on an evidence file kept outside the tree that names the step 2 merge commit, in the keys FIRST_PIN_EVIDENCE_KEYS in tools/check_release_build.py requires (RELEASING.md step 5b names only its demonstration reference); every attestation time must be earlier than the tag's date (H, S) | `[public]` `[release]` `[1.1.1 cut]` |
| REL-111-TAG | Not started | Release 1.1.1 cut, step 4 (RELEASING.md step 6): apply the annotated tag v1.1.1 to the step 2 merge commit and push it; the release-build check lets only the highest release tag lack its row in the record of released versions, and the historical v1.0.5 tag has no row and cannot be given one (1.0.5 had no QA attestation), so by the maintainer's ruling of 2026-12-07 the release-build check exempts it only as its pinned tag object and commit, and still refuses every other tag without a row; RELEASING.md step 6 does not yet state the exemption, and the runbook item covers it (H, XS) | `[public]` `[release]` `[1.1.1 cut]` |
| REL-111-ATTEST | Not started | Release 1.1.1 cut, step 5 (RELEASING.md step 6a), after tagging and before the tag key: on a branch from the tag, add the release and its QA attestation (the recorded review result from step 3) to the record of released versions (.aiqt/core/releases.toml), which the post-tag check (tools/check_release_build.py --post-tag) verifies, and land that commit unchanged, with the tagged commit as its parent (no squash or rebase): this is the one pull request that lands as a merge commit, through the repository's merge tool in its release-cut merge-commit mode (tools/merge_pr.py --method merge --release-cut-tag v1.1.1), with merge commits allowed in the repository settings for that landing; the docstring of tools/merge_pr.py lists the conditions the tool checks in that mode (RELEASING.md step 6a does not name the tool or its mode, and the RELEASING.md introduction still says the tool refuses the step 6a attestation pull request; that runbook difference is left to the maintainer) (H, XS) | `[public]` `[release]` `[1.1.1 cut]` |
| REL-111-TAG-KEY | Not started | Release 1.1.1 cut, step 6 (RELEASING.md step 6b), a separate pull request, only after REL-111-ATTEST has merged: record the tag v1.1.1 in the release's changelog.toml entry, which brings v1.1.1 into the check that release tags only increase, and regenerate the manifest, so the pull request changes exactly four files: changelog.toml, .aiqt/manifest.toml, .aiqt/release/root.txt and .aiqt/release/announce-snippet.txt; landed before the attestation, it would put changelog.toml in the change the post-tag check allows, and that check would refuse it (H, XS) | `[public]` `[release]` `[1.1.1 cut]` |
| REL-111-ANNOUNCE | Not started | Release 1.1.1 cut, step 7: publish the release reference as of the tag, never main's (the version and root lines of .aiqt/release/announce-snippet.txt at v1.1.1, and the artifact digests changelog.toml records), through a channel independent of the download host, which the maintainer names in the announcement, and tell the adopters waiting for a named release its tag and digest (the independent channel is the requirement of the Integrity model at the top of RELEASING.md; RELEASING.md step 7 names only the maintainer-owned public flip) (H, XS) | `[public]` `[release]` `[1.1.1 cut]` |
| REL-111-REOPEN | Not started | Release 1.1.1 cut, step 8, last (RELEASING.md step 8), only after REL-111-TAG-KEY has merged: reopen development in one pull request that adds an `[unreleased]` table at the end of changelog.toml with its version set to the next planned release (one of the three versions that immediately follow 1.1.1, that is 1.1.2, 1.2.0 or 2.0.0, written bare, never with the -dev suffix; the version-monotonicity check (M6) refuses any other planned version, 1.1.3 for one, exit 1) and runs every tools/gen_*.py generator, with tools/gen_manifest.py last; once the tag key and the attestation row are on main, the version-monotonicity check (M7) refuses any change that leaves main on the plain release without opening `[unreleased]` (exit 1), so other pull requests fail until this one lands (H, XS) | `[public]` `[release]` `[1.1.1 cut]` |
| ADVISORY-GATES-REBUILD | Not started | Rebuild the warning-only checks for timer restore and file-path classification, and the check that keeps their wording free of absolute guarantees, on current main after the 1.1.1 release (starting over: an earlier attempt, closed pull request #241, was not merged) (M, L) | `[public]` `[tooling]` |
| EN-2 | Planned | New protective hooks: detect hidden or look-alike Unicode characters that make code read differently from how it runs, turn a repeated assistant mistake into a new guardrail, and guard configuration changes (M, L) | `[public]` |
| EN-5 | Partly done | Hooks that enforce the pack's written rules automatically: publish the plugin that packages them for adopting projects, with instructions to install and turn it on (the hooks and a first version of the plugin are merged) (H, M) | `[public]` |
| S4 | Planned | A hook that asks for confirmation before a command deletes or overwrites credentials (M, L) | `[public]` `[adopter]` `[BLOCKED: waits for a shared component that reads shell commands the way the shell does]` |
| WAIT-UTIL-RULE | Not started | Hooks that enforce the rule on doing ready work while waiting for a result, a rule that already ships (starting over after the 1.1.1 release: an earlier attempt, closed pull request #206, was not merged) (H, L) | `[public]` `[corpus]` |

## Priority 4 - Adopter experience

Adopter experience: capability and guidance for organizations adopting the pack. Scheduled deliberately, after the fix/gap/tooling tiers.

| ID | Status | Item | Tags |
| --- | --- | --- | --- |
| PACK-HOOKS-PROMOTE | Not started | Promote the .preview/ hooks into the pack's hook set (M, L) | `[public]` `[adopter]` |
| DEV-1 | Planned | Development assistant, planned for the 1.2.0 release: a skill that installs the pack into a project, with a setup wizard, a doctor command that checks the install, and the instruction file each coding assistant expects (H, L) | `[public]` `[adopter]` |
| DEV-2 | Planned | A skill that adopting projects can use to review work for quality (M, M) | `[public]` `[adopter]` |
| TOOL-1 | Planned | A `/aiqt` command to manage the pack in a project, and a catalog of outside tools that work with it, each reviewed before it is listed (M, M) | `[public]` `[adopter]` |
| ADOPT-TEMPLATE | Not started | A template for adopters to propose a new guardrail to the pack (L, S) | `[public]` `[adopter]` |
| DOC-CNTDEF | Not started | Adopter guidance: copy the continue-by-default rule file into your project and point your configuration at it; do not paraphrase it (L, S) | `[public]` |
| DOC-RECORDS-STORE | Not started | Adopter guidance: configuring the pack's hooks so an assistant may write to a separate private records repository beside the code repository (the operational-files specification already describes that repository layout) (M, S) | `[public]` |

## Priority 5 - Future direction

Future direction: planned work and ideas under consideration, no dates yet. Picked deliberately, never from the routine queue.

| ID | Status | Item | Tags |
| --- | --- | --- | --- |
| PHANTOM-WAIT-LAYER-A | Not started | Idea: record confirmed wake-ups so the check that runs when an assistant ends its turn can tell a real wait from a claimed one (starting over: an earlier version, closed pull request #190, was not merged) (FYI, M) | `[public]` `[future]` |
| TEAMS-1 | Not started | Teams web console: governance activity across projects without a terminal (planned; no dates yet) (FYI, XL) | `[public]` `[future]` |
| ENT-1 | Not started | Enterprise management: central policy, shared configuration, cross-team reporting (planned; no dates yet) (FYI, XL) | `[public]` `[future]` |
| CWE-RULE-SPLITS | Not started | Review six suggested security-rule splits (M, M) | `[public]` `[corpus]` |

---

## Notes on maintenance

- Items are added, updated and moved between bands in the maintainer's private backlog, and this file
  is regenerated from it; it is never edited by hand. A row's position is its queue order, and an item
  keeps its id when it moves.
- When an item is completed, it is closed in the backlog and its row drops from this file at the next
  regeneration (no strikethroughs, no `[done]` suffixes).
