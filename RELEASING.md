# Releasing AIQT Guardrails

This is the reproducible protocol for cutting a public release. It is deterministic: the same steps on
the same frozen content produce the same published artifacts and the same recorded digests.

## Integrity model

A release's integrity rests on a SHA-256 digest published through a channel independent of the download.
Each release records its artifact digests in `changelog.toml` under `[release.artifacts]` (held in this
GitHub repository), and the same digests appear on the evidence page. Because the recorded digest lives
in the repository, separate from the download host, an adopter can verify that what they downloaded
matches the authenticated reference even if the download host is compromised. Releases are not separately
signed; the independently published digest is the authenticated reference.

## Steps

Each pull request below, like every pull request into main, gets a Quality run only when a label is
added to it (the merge lane adds the `merge-train` label), and its heavy jobs run only when its head is
a `merge-train-*` branch of this repository, so "merged on green" means green on such a labelled train
pull request (CLAUDE.md, Gates and CI).

Every pull request below except the step 6a attestation pull request lands through the repository's
merge entry point, by squash only, from a checkout of this repository that holds the head commit:
`python3 -I -B tools/merge_pr.py --pr <N> --head <full head SHA> --base main --method squash
--expect-base <full SHA of the main commit the head was checked on> --train`
(add `--require-status local-quality` where that status is required). It binds every read and the merge
request to the repository the checkout's origin names, that pull request, main and that full head SHA;
reads the repository's allowed merge methods, refusing (exit 1) when squash is disabled and printing
a WARNING when merge commits or rebase merges are allowed too; refuses any method but squash and any base
but main; refuses (exit 1) when main is not at `--expect-base`; refuses (exit 1) the step 6a attestation
pull request (one that changes `.aiqt/core/releases.toml`), which step 6a lands instead; runs
`tools/ci-status.sh --main-health` and `tools/ci-status.sh <head> --require-base main` before the merge,
reads the settings, the pull request, the compare and the head commit again, sends one squash request
pinned to the head SHA whose commit title is the pull request title and number and whose message is its
body (an empty body is refused), requires a single-parent landing commit whose parent is `--expect-base`,
whose tree is the head's tree and whose message is that title and body, then runs
`tools/ci-status.sh --main-health --merge-commit <landing SHA>` and, when that is green, reads main's tip
again and requires it to contain the landing commit. Every `tools/ci-status.sh` run it starts is bound to
the same host and repository as its own reads (`--api-host github.com`, `GH_HOST=github.com`, `GH_REPO`
removed, `CI_STATUS_REPO` set to the validated repository). The request pins only the head: a base
that moves between the last read and the merge is caught after the landing, not prevented, unless branch
protection requires an up-to-date branch. Exit 1 is a refusal (or, after a merge, a landing property that
does not hold, a red main, or a main whose tip no longer contains the landing; one RESULT line per
property says which); exit 2 is cannot-evaluate (settings or state unreadable, or an interruption before
the request: nothing was merged) or, once the request was sent, an UNKNOWN OUTCOME (an interruption
included), or a main push run or main tip that cannot be evaluated: read the pull request to reconcile and
never resend.
Exit 0, with its `RESULT: LANDED:` line, confirms a landing that satisfies every post-merge check; it is
not the only exit that can follow a merge. Once the request was sent, a merge can also have happened on
exit 1 (a `MERGED:` line followed by `RESULT: LANDED, MAIN IS RED` or `RESULT: LANDED, NOT ON MAIN`, or a
`RESULT: MERGED ...` line naming a landing property that does not hold) and on exit 2 (an UNKNOWN OUTCOME,
or a `MERGED:` line followed by a post-merge read that cannot be evaluated); after any of them, read the
pull request to reconcile and never resend.
A WARNING means the hosting settings are wider than squash. It does not mean anything landed: the settings
let the run go on to its remaining checks, and the squash request is sent only when every check before it
passes. The maintainer disables the extra methods in the repository settings. The tool cannot stop a
merge made outside it (the web interface or the API) while those settings allow another method; its
BOUNDARY line says so.

The red-main repair route. While main is red the command above refuses every landing (its
`tools/ci-status.sh --main-health` gate exits 1), the train that fixes main included. That train lands by
the same command with `--repair-red-main` added, the only way this tool lands while main is red:
`python3 -I -B tools/merge_pr.py --pr <N> --head <full head SHA> --base main --method squash
--expect-base <full SHA of main's current tip> --train --repair-red-main`.
It lands only when all of these hold: the pull request is a merge-train pull request (`--train` is
required, `--not-train` with `--repair-red-main` is refused, and the head must be a `merge-train-*` branch
carrying the `merge-train` label); main's newest completed push run is red (`--main-health` exits 1: the
first completed Quality push run on main among the newest 500 runs listed concluded anything but success;
a newer push run still in progress neither passes nor blocks, and a schedule or workflow_dispatch run
never decides; a green main is refused, so land through the normal command instead); the train's own
Quality run on the exact head is green (`tools/ci-status.sh <head> --require-base main`, unchanged) and
the train's tree has a successful Quality run and no failed one within the window
`tools/ci-status.sh --match-tree --head <head>` reads (it exits 0); the pull request's base is main's
current tip (main's tip, read after the fresh reads, is `--expect-base`); and every other check of the
normal command passes unchanged, `--require-status` included when given. The tree match's window is
limited: it sees each run's latest attempt only (a failed attempt later re-run to success is not seen),
the newest 500 runs only, the trees of the newest 20 distinct head commits of completed Quality runs
only, and no schedule or workflow_dispatch run, so a failed run on the same tree outside that window does
not refuse; and it refuses a green train whose successful run is listed after a run on a further head
commit (past those 20), which can happen while main is red and trains are pushed often. The tip read
narrows the window before the request but does not close it: as on the normal command, the request pins
only the head, so a main that moves after that read is caught after the landing (`MERGED ONTO A MOVED
BASE`, exit 1), not prevented. The run prints a `MODE: REPAIR-RED-MAIN` line after its BOUNDARY line, a
`NOTE: REPAIR-RED-MAIN` line right after the main-health gate's own `RESULT: MAIN IS RED` output (shown
unchanged; its advice to merge nothing else onto main holds for every other pull request, not for this
repair train), and notes the mode on its `MERGED:` line. The post-merge `tools/ci-status.sh --main-health --merge-commit
<landing SHA>` still runs and reports: exit 0 only when main's push run for the repair is green, and
`RESULT: LANDED, MAIN IS RED` (exit 1) when the repair left main red. Without `--repair-red-main` nothing
changes: a red main is refused as before. Whether the train fixes what made main red is the caller's
judgment; the tool reads only that main's newest completed push run is red and that the train is green
within the windows above.

1. Freeze. On the release branch, confirm `python3 tools/gen_skill.py --check` is clean and the full
   `bash tools/run_all_checks.sh` is green at the freeze commit. That run FAILS when gitleaks is not on
   PATH or reports another version than the `Secrets (gitleaks)` step of `.github/workflows/quality.yml`
   pins (the gitleaks-pin gate), and on any CPython patch
   release other than the one `.aiqt/python-host.toml` names (the python-host-pin gate), so run it on that
   release; when the host interpreter has changed, first land one change that updates `python-host-patch`
   there and the `python-version` pin of every host-patch job (`opf-host-patch`,
   `git-fixture-env-core-host-patch` and the 43 config shard jobs
   `git-fixture-env-config-<lane>-shard-K-host-patch`) in `.github/workflows/quality.yml` together. After the freeze the
   release artifacts (the version-numbered `site/downloads/aiqt-<skill version>.zip`, which the site
   links to, and `site/downloads/aiqt-instructions.md`) and their generating inputs (the corpus and
   `tools/gen_skill.py`) do not change; `site/downloads/aiqt-skill.zip` is a stable "latest" alias kept
   byte-identical to the version-numbered copy (both are written from the same bytes, and `gen_skill
   --check` compares each to disk, so they cannot diverge). The skill plugin's copy of the skill,
   `plugin/aiqt/skills/aiqt/SKILL.md`, does not change after the freeze either: `gen_skill.py` writes it from
   the same bytes as `site/downloads/aiqt/SKILL.md` (the `SKILL.md` inside the zip), and `gen_skill --check`
   compares it with them on disk. The hooks plugin carries no copy: it declares `"dependencies": ["aiqt"]`, so
   installing it installs the skill plugin, and `gen_skill.py` (exit 2 on a normal run, exit 1 under `--check`)
   and conformance name a leftover `plugin/aiqt-hooks/skills/` tree and never delete it. The copy is pack
   content, not a separate release artifact
   (step 2). From the 1.1.1 pack release on, the release artifacts also include the two plugin archives,
   `site/downloads/aiqt-plugin-<V>.zip` and `site/downloads/aiqt-hooks-plugin-<V>.zip`, which
   `tools/build_plugin_release.py` packs from `plugin/aiqt/` and `plugin/aiqt-hooks/`; those plugin roots
   do not change after the freeze, and a released archive is never rewritten (the tool refuses bytes that
   differ from a recorded digest, exit 2). The
   release-metadata edits prescribed below (the recorded digests, the evidence fields, the attestation
   row with its regenerated branch-integrity artifacts, the tag key, the hosted marketplace,
   `SHA256SUMS` and latest-alias block that `build_plugin_release.py` renders from the recorded digests,
   and, at the first packaging release, the install page's hosted-catalog route that step 3 adds once
   those files exist) are the only changes permitted after this point. For the genesis (first recorded) release, the freeze pull request also carries the
   `demonstration` file that the step 5b first-pin evidence references: the gate resolves that reference
   in the candidate tree, so the file must be committed before the freeze. Its content is not defined
   here; it remains open under the first-release-evidence item.

   Fold the version declaration. Between cuts `changelog.toml` ends with an `[unreleased]` table whose
   `version` is the planned release N (a bare `X.Y.Z`), and the generators write `N-dev` into `VERSION`,
   `.aiqt/manifest.toml`, the announce snippet and the site version labels. The freeze pull request moves
   that table into a new last `[[release]]` with `version = N`, a real `date` (a quoted `YYYY-MM-DD`), a
   `title` and the collected `items`, deletes `[unreleased]`, and writes `.aiqt/release-cut.toml`
   (`operation = "append"`, `previous-version` the previous release, `next-version = N`, and the base
   changelog digest). The `python3 tools/gen_changelog.py` run that follows the fold makes `VERSION` the
   plain `N`, and the generator sweep below then turns every other one of those outputs back into the
   plain `N`. The declaration is a tracked path, so it needs an ownership class: `python3 tools/gen_manifest.py`
   refuses an unclassified tracked path (exit 2, "COMPLETENESS: ... carry no class, e.g.
   .aiqt/release-cut.toml"). The first cut that writes the declaration therefore also adds this row to
   `.aiqt/core/ownership.toml`, beside the `changelog.toml` row; it cannot land earlier, because the map
   refuses a row whose path is not tracked (exit 2, NO-STRAYS), and later cuts keep it, since the
   declaration stays tracked (the cut gate refuses a change that removes it):

   ```toml
   [[release-class]]
   path = ".aiqt/release-cut.toml"
   class = "pack-immutable"
   note = "The release-cut declaration tools/check_release_cut.py reads (RELEASING step 1). Added by the first cut that writes it and tracked from then on, since that gate refuses a change that removes it. Release metadata beside changelog.toml, whose digest it binds, and shipped like it."
   ```

   A cut that keeps a `.aiqt/pending-fixes.toml` list (optional; `tools/check_release_cut.py` refuses
   the cut while it lists an open item) adds, in the change that first tracks the list, this exclusion
   beside the other `[[exclusion]]` rows, and removes it in the change that deletes the list (a
   stale exclusion is refused too):

   ```toml
   [[exclusion]]
   path = ".aiqt/pending-fixes.toml"
   reason = "Repository-local hand-kept pending-fix list tools/check_release_cut.py reads on a cut; tracked, not shipped, like .aiqt/check-removals.toml. Added with the change that first tracks the list and removed with the change that deletes it."
   ```

   These are the rows `CUT_RECORD_OWNERSHIP_ROWS` and `PENDING_FIXES_OWNERSHIP_ROWS` in
   `tools/gen_manifest.py`, whose self-test stages a cut through manifest generation with them.
   `python3 -I -B tools/check_release_cut.py` refuses a cut that releases another version than the
   declared N or that keeps `[unreleased]`, and step 5b refuses a candidate whose manifest carries a `-dev`
   version or whose `changelog.toml` still carries `[unreleased]`.

   Then, before the version bump checklist below, run `python3 tools/gen_changelog.py`. It regenerates `VERSION`
   and `CHANGELOG.md` from the folded `changelog.toml`, so `VERSION` reads the plain `N` that the
   checklist's generators compare against. Until it runs, `VERSION` still says `N-dev` while
   `changelog.toml` has no `[unreleased]` table, and `python3 tools/gen_draft_site.py` refuses that (exit 2,
   "VERSION N-dev is a development version and there is no [unreleased] table").

   Version bump checklist. The skill and the two plugins are versioned independently before the 1.1.1
   pack release (skill 1.0.6 under pack release 1.0.5, and both plugins at 0.7.0 on main before the 1.1.1
   cut); from the 1.1.1 pack release on,
   the skill version and both plugin versions equal the pack version, so this checklist runs with each
   release cut, in this order:
     1. Set the version sources to the pack version: the `meta` `version` in
        `.aiqt/core/skill/skill-source.md` (spot a below) and the `[plugin]` `version` in
        `.aiqt/core/hooks/manifest.toml`. That one `[plugin]` value is also the source of the `aiqt` skill
        plugin's version and of both marketplace entry versions: `gen_hooks.py` renders all of them from it.
     2. Make the skill bump below (spots b to e, then `gen_skill.py` and the zip index changes).
     3. Run `python3 tools/gen_hooks.py`. It writes `plugin/aiqt-hooks/.claude-plugin/plugin.json`,
        `plugin/aiqt/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`.
     4. Continue with the install pages, the hand-written condensations and the generator sweep below.

   `gen_skill.build_outputs` enforces the skill rule: once `VERSION` is at or above
   `gen_skill.PACK_ALIGN_FIRST_VERSION` (1.1.1), a skill meta version that differs from `VERSION` fails
   closed (exit 2). The hooks plugin follows the same rule from the same release: `gen_hooks.py` fails
   closed (exit 2) when the `[plugin]` `version` in `.aiqt/core/hooks/manifest.toml` differs from `VERSION`,
   so the release cut also sets that value to the pack version and regenerates
   `plugin/aiqt-hooks/.claude-plugin/plugin.json`, `plugin/aiqt/.claude-plugin/plugin.json` and
   `.claude-plugin/marketplace.json` (all three carry that one version) with `python3 tools/gen_hooks.py`.
   `gen_hooks.py` also judges what it renders, in both modes: from 1.1.1 on it refuses (exit 2, nothing
   written) a skill plugin `plugin.json` version or a marketplace entry version that differs from `VERSION`,
   and in every tree state a marketplace entry version that differs from the `plugin.json` its source names. The root
   `VERSION` is the pack version only in this repository (the tree carrying `.aiqt/authoring.toml`), so the
   rule is a release-time rule of this repository and is enforced only here. A development `VERSION`
   (`X.Y.Z-dev`, main between cuts) skips the skill and hooks-plugin pack rules (and the two comparisons with
   `VERSION` above; the entry-against-`plugin.json` comparison still runs), and the `gen_changelog.py` run
   after the freeze's fold
   makes `VERSION` plain again, so the rule re-arms exactly at the cut; any other suffix still fails closed (exit 2); in an adopter's tree, where
   `VERSION` is the adopter's own, neither generator nor `conformance.py` re-checks it (a release ships only
   after this check passed). A deleted `.aiqt/authoring.toml` that the git index still tracks is refused
   (exit 2), not read as an adopter tree. Only the latest skill version is served: exactly
   one version-numbered zip sits under `site/downloads/`, and `gen_skill.py --check` reports a stale or
   missing one as latest-only drift. The concrete version-numbered
   filename `aiqt-<skill version>.zip` (the fleet standard's name of step 2, which
   `gen_skill.versioned_zip_basename` gives every skill version from 1.1.1 on; the zips published before,
   up to `aiqt-skill-1.0.6.zip`, keep their old name) is spelled as a literal in four places, kept consistent by a
   fail-closed version-match assertion in `gen_skill.build_outputs` plus `gen_skill.py`'s latest-only
   refusal and `--check` (each names a stale version-numbered zip; the generator never deletes it), not by
   true single-sourcing (`versioned_zip_basename` is only the shared
   filename SHAPE). To bump the skill version, edit all five spots below, then regenerate:
     - a. `.aiqt/core/skill/skill-source.md`: the `meta` `version` (the authoritative source the assertion
       and both generators read).
     - b. `tools/gen_skill.py`: the `ZIP_VERSIONED_PARTS` literal AND its matching `GENSRC_OUTPUTS` target
       (both spell the version-numbered basename).
     - c. `tools/check_portability.py`: the `BINARY_ALLOW` set (the version-numbered zip is a shipped
       binary allowed past the portability text scan).
     - d. `.aiqt/core/ownership.toml`: the `[checkout]` `binary` list (the version-numbered zip is a
       tracked binary artefact).
     - e. `docs/evidence.md`: the install-page sentence must name the new skill version. This check exists
       to catch a forgotten bump: `gen_skill.py --check` reports a stale or missing plain sentence, or a
       missing page, as drift. The page must mention "served from the" exactly once (any case, comments and
       markup included, counted with plain whitespace between the three words), in the one plain canonical
       sentence "served from the install page is <skill version>" on one line, lower-case, not inside an HTML
       comment, with no markup, link or entity between the phrase and the version, and the version followed
       only by a space, a tab, the line end or a `.` (that `.` followed only by a space, a tab, the line end
       or `<`; so `1.0.6.9` and `1.0.6<b>-rc1</b>` are refused). A second plain-whitespace mention (stale,
       styled, linked, commented or capitalized) is drift too. Deliberate markup or entities around or inside
       the phrase or the version are out of its scope and are not reliably detected (some forms pass, for
       example `1.0.6.<!---->9`, `served <b>from</b> the`, `served&nbsp;from the` or a whole sentence wrapped
       in `<b>`; some are refused, for example `**1.0.6**`). Known false
       refusal: a `<!--` earlier on the page, even inside an attribute value such as `title="<!--"`, counts
       as an open comment and refuses the plain sentence; reword that value. After editing it, regenerate the site with `python3 tools/gen_site.py` (otherwise
       `gen_site.py --check` reports `drift: site/evidence.html`).
   Run the bump in a normal git clone or worktree: `gen_skill.py` refuses (exit 2) any input or output
   with more than one hard link, so a hard-link-copied checkout (`cp -al`) is refused. For an input
   (`LICENSE`, `skill-source.md`, the hooks manifest, `docs/evidence.md`, `VERSION`) break the link by copying the
   file and moving the copy over it; never `git rm` an input.
   Then run `python3 tools/gen_skill.py`. The generator never deletes a file: this first run refuses
   (exit 2) and names the stale prior-version zip, `aiqt-<old>.zip` (at the 1.1.1 cut it is
   `aiqt-skill-1.0.6.zip`, the last zip published under the old name). Remove it yourself with
   `git rm site/downloads/aiqt-<old>.zip` (at the 1.1.1 cut, `git rm site/downloads/aiqt-skill-1.0.6.zip`),
   then rerun `python3 tools/gen_skill.py`, which repacks
   both zips (a surviving stale zip stays a `--check` latest-only drift), and stage the new zip with
   `git add site/downloads/aiqt-<new>.zip`. Note that from the 1.1.1 pack
   release on, the skill version equals the pack version (see the top of this checklist), so this bump
   happens with each release cut. A bump that misses spot a leaves
   the assertion firing (fail-closed exit 2); a bump that misses spot b, c, or d is caught by the relevant
   drift or portability gate; a bump that misses spot e is caught by `gen_skill.py --check`. Next,
   repoint the install pages' downloads at the new versioned filename, in four places that spell the
   skill version as literals (not derived from it): the download link in `site/draft-src/install.toml`;
   in `site/draft-src/install-details.toml`, the Skill `download` entry's `href`
   (`/downloads/aiqt-<skill version>.zip`), its `filename` (`aiqt-<skill version>.zip`) and
   the version prose in its `html`, which from the 1.1.1 pack release on is the ruled sentence "The Skill
   is version <pack version>, matching AIQT pack release <pack version>." with both numbers equal to
   `VERSION`; and the `/downloads/aiqt-<skill version>.zip` entry of `KEPT_LIVE_PATHS` in
   `tools/gen_draft_site.py`. Search `site/draft-src/` for the old skill version and update any other prose
   that names it: from the 1.1.1 pack release on, the teams and future pages name no separate chat Skill
   version. On a release `VERSION` at or above 1.1.1, `gen_draft_site.py` refuses (exit 2, "the
   unified-version site text does not hold") an install-details page without the ruled sentence in a string
   value (a TOML comment does not count), the old phrase "carries its own version" there, a ruled-form
   sentence naming another version on the install-details, teams or future page, and, on any of the three,
   another Skill version mention naming a version at or below `VERSION` (`chat Skill (1.0.6)`,
   `chat Skill (v1.0.6)`, `chat Skill, version 1.0.6,`, `chat Skill&nbsp;(1.0.6)`, `chat Skill 1.0.6` or
   `The Skill is version 1.0.6.`, in the raw text or the decoded TOML values). The ruled sentence passes on
   every one of the three pages, and a roadmap mention passes: "the 1.2.0 design", or a Skill version above
   `VERSION` such as "A later chat Skill (2.0) is planned.". Then run `python3 tools/gen_draft_site.py`,
   which must exit 0. Its exit 2 is a refusal whose message names the cause, so read the message, not
   the exit code alone: once `KEPT_LIVE_PATHS` names the new zip, a link left at the old zip is refused
   ("is not a site-relative href or a kept live path"); a new zip that `gen_skill.py` has not yet written
   is refused ("kept live path(s) with no target under site/"); and a `VERSION` still at `N-dev` is
   refused when `gen_changelog.py` has not run since the fold. Finally, set the `Version X.Y.Z` line in the two
   hand-written condensations (`site/downloads/aiqt-instructions-8k.md`, `-5k.md`) and
   re-bless them with `python3 tools/check_sized_instructions.py --update`. Before the generator sweep,
   confirm that both index changes are in place: `git rm site/downloads/aiqt-<old>.zip` (at the 1.1.1 cut,
   `aiqt-skill-1.0.6.zip`) and `git add site/downloads/aiqt-<new>.zip`. Otherwise `gen_manifest.py` refuses the untracked binary
   (exit 2, "is not a tracked in-scope path; fail-closed"). Stage the cut records the same way
   (`git add .aiqt/release-cut.toml .aiqt/core/ownership.toml`, plus `.aiqt/pending-fixes.toml` when the
   cut keeps one): `gen_manifest.py` reads the tracked set from the git index, so it refuses an unstaged
   declaration whose ownership row is in place (exit 2, "selector '.aiqt/release-cut.toml' matches no
   tracked in-scope path (NO-STRAYS)") rather than leaving it out of the manifest.

   Plugin release checklist (from the 1.1.1 pack release on). After `gen_skill.py` and `gen_hooks.py`
   have run on the folded tree, run `python3 -I -B tools/build_plugin_release.py`. With `VERSION` at the
   plain `N` it writes `site/downloads/aiqt-plugin-N.zip` and `site/downloads/aiqt-hooks-plugin-N.zip`
   (with a `-dev` `VERSION` it writes nothing). It refuses (exit 2, writing nothing) a plugin.json whose name
   or version does not match the marketplace entry and `N`, a dependency outside the marketplace or with a
   version other than exactly `N`, and a symlink, hard link, FIFO or other non-regular entry, a member name
   that is not ASCII or holds a backslash, a colon or a `..` component, a stray, or a `marketplace.json`
   member. A write error is also exit 2, and the tool then attempts a rollback; it does not guarantee
   one. A stale `*.tmp-build-plugin-release` file left by an interrupted run is refused before any file
   is renamed into place, so every file of the set keeps its earlier bytes; remove the stale file and
   rerun. When the error comes after some files were renamed into place, each new file is removed and
   each file that already existed (on the second run, the archives and `site/_redirects`) gets its
   earlier bytes back through a second write, and the message says "rolled back". When one of those
   restore writes or removals fails, the message says "rollback incomplete" and names each file it could
   not restore or remove. Such a file may hold this run's bytes or a truncated copy of its earlier bytes,
   so restore it from git (or remove it, if it is new) before you rerun. An interrupt or kill during the
   renames rolls nothing back, so check `git status` before you rerun. Add both
   archive paths to the `[checkout]` `binary` list in `.aiqt/core/ownership.toml` and to `BINARY_ALLOW` in
   `tools/check_portability.py`, keeping every earlier release's plugin archives in both (old archives stay
   published), and stage them with `git add site/downloads/aiqt-plugin-N.zip
   site/downloads/aiqt-hooks-plugin-N.zip`. The hosted marketplace (`site/marketplace.json`),
   `site/downloads/SHA256SUMS` and the latest-alias block in `site/_redirects` are written later, from the
   digests step 3 records. Then run every
   `tools/gen_*.py` generator, with `python3 tools/gen_manifest.py` last: besides the generators named
   above, the bump also changes the outputs of `python3 tools/gen_renderers.py` (`.aiqt/core/renderers.toml`)
   and `python3 tools/gen_gensrc.py` (`.aiqt/gensrc.json`). Finally run each generator with `--check`
   (again `gen_manifest.py --check` last); every one must exit 0.

   OPF declaration checklist (OPF-SPEC section 16.1). The reference tooling's declaration file is
   `opf/tools/opf-declaration.toml`, and the shipped-file digest is carried in
   `opf/tools/_opf_declaration.py` as `SHIPPED_DECLARATION_SHA256`. Its `release` is OPF's own release
   version in `opf/VERSION`, which moves independently of the pack release version in `VERSION`, so each
   change of OPF's version sets, in one change: `opf/VERSION`; `release` in that file;
   `SHIPPED_DECLARATION_BYTES` and `SHIPPED_DECLARATION_SHA256` in `_opf_declaration.py`; and the
   restatement below and in `opf/spec/OPF-QUICKSTART.md`. A change of the supported `spec_version`, homes generation or worklog
   storage generation changes its value in `_opf_store.py`, the matching field in
   `opf/tools/opf-declaration.toml`, `SHIPPED_DECLARATION_BYTES` and `SHIPPED_DECLARATION_SHA256` in
   `_opf_declaration.py`, and the restatement below and in `opf/spec/OPF-QUICKSTART.md`; it does not by
   itself touch `opf/VERSION` or `release`. `python3 -I -B
   tools/check_opf_declaration.py` must then exit 0. It refuses a restatement that differs from the file
   and a release other than the version in `opf/VERSION`; a pack release that leaves OPF's version
   unchanged changes none of these places. `RELEASE_IDENTITY` is read from `opf/VERSION` when the module
   loads, and a missing or malformed `opf/VERSION` leaves the build without one, so every gated verb
   refuses. Adoption is bound to OPF's own version: `python3 tools/gen_manifest.py` records `opf/VERSION`
   as the release manifest's `opf-version`, and the `opf adopt` trust gate checks the plan's release
   version against that `opf-version`, never the pack manifest's `release-version` (taken from the root
   `VERSION`), refusing a manifest that records none. This release declares:

   ```toml opf-declaration
   release = "1.0.5"
   spec_version = "1.2.0"
   homes = 1
   worklog = 1
   ```
2. Compute. From the repository root on the frozen tree of a pack release before 1.1.1, run
   `sha256sum site/downloads/aiqt-skill-<pre-1.1.1 skill version>.zip site/downloads/aiqt-instructions.md`
   (the one version-numbered zip present under `site/downloads/`). These two files are the release artifacts (the
   packaged skill and its instructions), matching the set named in
   the evidence page and the `changelog.toml` reserved-key example. The mapping exports under
   `site/downloads/` (`mappings.csv`, `mappings.json`) are reference data regenerated from the corpus and
   covered by the drift and reference-facts gates, so they are not part of the release-integrity set.
   Neither is the skill plugin's copy of the skill, `plugin/aiqt/skills/aiqt/SKILL.md` (the hooks plugin
   carries none): it is pack content recorded in `.aiqt/manifest.toml`, and
   `gen_skill --check` ties its bytes to
   `site/downloads/aiqt/SKILL.md`, the `SKILL.md` packed inside the recorded zip. From the 1.1.1 pack
   release on, compute over four files: `sha256sum site/downloads/aiqt-N.zip
   site/downloads/aiqt-instructions.md site/downloads/aiqt-plugin-N.zip
   site/downloads/aiqt-hooks-plugin-N.zip`. The skill archive carries the fleet standard's name,
   `aiqt-<version>.zip`, from that release on: `gen_skill.versioned_zip_basename` gives every skill version
   from 1.1.1 on that name, so the 1.1.1 freeze's skill bump (spot b) spells `aiqt-1.1.1.zip`, and the freeze
   adds its `/downloads/aiqt-latest.zip` 302 line to `site/_redirects`. The checksum gate refuses the older
   `aiqt-skill-N.zip` spelling there, and `python3 -I -B tools/build_plugin_release.py --check` fails (exit 1,
   check S0) when `gen_skill.versioned_zip_basename`, `build_plugin_release.skill_archive_name` and the
   `aiqt-N.zip` of the command above name different files, or when the checklists in step 1 (from the
   version bump checklist up to the OPF declaration checklist) name any `aiqt-skill-` zip other than a
   published pre-1.1.1 one such as `aiqt-skill-1.0.6.zip`. The hosted marketplace, `SHA256SUMS` and the
   latest aliases are not recorded: they are rendered from these digests.
3. Record. Add a `[release.artifacts]` sub-table to the latest `[[release]]` in `changelog.toml`,
   listing every release artifact from step 2 with its `sha256:<64 lowercase hex>` digest. This arms the
   artifact-checksum gate, which hashes the latest recorded release's artifacts and fails if any recorded
   digest does not match its file. Two things are this protocol's responsibility, not the gate's:
   recording the complete release-artifact set (the gate does not establish completeness), and the
   integrity of earlier releases' recorded digests (the gate checks only the latest recorded release, so
   rewriting an older release's table is outside its scope). From the 1.1.1 pack release on the gate
   does establish completeness (it refuses a table that is not exactly the four files of step 2, check
   C1) and re-hashes the plugin archives of earlier 1.1.1-or-later releases (R2); older skill zip and
   instruction digests stay outside its scope. Then run `python3 -I -B tools/build_plugin_release.py`
   again: it copies the recorded archive digests into `site/marketplace.json` (each plugin entry's
   source becomes `{"source": "archive", "url": "https://aiqt.ai/downloads/<plugin>-plugin-N.zip",
   "sha256": "<hex>"}`), writes `site/downloads/SHA256SUMS` (the versioned zips only, never an alias or
   `aiqt-instructions.md`), and points `/downloads/<plugin>-plugin-latest.zip` at the new archive with a
   302 in the generated block of `site/_redirects`, keeping every line outside that block (the skill's
   `/downloads/aiqt-latest.zip` line among them) byte for byte. Once the record carries both plugin
   archives, `build_plugin_release.py --check` also refuses (exit 1, check N3) a hosted entry version, an
   `X.Y.Z` segment of an archive URL path or an archive file name in `site/marketplace.json` other than
   `N`, so a hosted file left at the previous release fails until this second run renders it. Before the
   record (step 1) and with a `-dev` `VERSION`, N3 does not apply.

   At the first packaging release only (1.1.1), `site/marketplace.json` is a new tracked path, so give it
   its ownership class in the same change: add to `.aiqt/core/ownership.toml`, after the
   `site/downloads/**` row,

   ```toml
   [[release-class]]
   path = "site/marketplace.json"
   class = "pack-immutable"
   ```

   An exact `path` row is the narrowest selector the manifest rules allow: a `site/**` pattern would
   overlap the per-page rows (refused as an overlap) and an `[[exclusion]]` would drop a published file
   from the release manifest. The class is `pack-immutable`, the class of `site/_redirects`, because it is
   the only one the verifier's minimum-class table (`MINIMUM_CLASSES` in `tools/check_manifest.py`) allows
   outside `site/downloads/**`; `derived` is refused there ("weaker than the absolute minimum"). The row
   cannot land before the cut, because `gen_manifest.py` refuses an exact row naming an untracked path
   (NO-STRAYS);
   `site/downloads/SHA256SUMS` needs no row (the `site/downloads/**` row covers it) and is scanned as text by
   the portability gate (`TEXT_PATHS` in `tools/check_portability.py`). Later releases keep both and add
   nothing. Then stage the rendered files with `git add site/marketplace.json site/downloads/SHA256SUMS
   site/_redirects .aiqt/core/ownership.toml`, rerun `python3 tools/gen_manifest.py` (the new tracked
   files change the manifest), and require exit 0 from `python3 tools/gen_manifest.py --check`,
   `python3 -I -B tools/check_byte_canon.py` and `python3 -I -B tools/check_portability.py`.

   The install page names the hosted catalog only once `site/marketplace.json` is in the tree:
   `python3 tools/gen_draft_site.py` refuses (exit 2, "names ... (read as ...) but site/ holds no file at
   that path") a page that names a site path the site tree lacks, by its `aiqt.ai` address in any form (with
   or without `https://`, `http://` or `www.`, in its text or in an attribute) or as a root-relative path in
   its text (two or more segments, or one with a file extension), so before the first packaging release
   the page gives only the GitHub repository route. At that release only (1.1.1), after the second run
   above has written `site/marketplace.json` and `site/downloads/SHA256SUMS`, add the hosted route to the `plugin-install`
   block of `site/draft-src/install.toml`, before the repository route: the command `/plugin marketplace add`,
   one space, then the published catalog's address, which is `https://`, the host `aiqt.ai` and the path
   `/marketplace.json` written with nothing between them (the file `site/marketplace.json`, which the site
   serves at its root). Reword the block's note to name the published catalog, then run
   `python3 tools/gen_draft_site.py` (exit 0) and regenerate the manifest last as above. Later releases keep
   the route and change nothing there.
4. Evidence. Fill the "Built from" and "Checksum" fields on the evidence page with the release tag and
   the per-artifact digests, each digest reproduced verbatim. This reproduction is a manual step: the
   gate confirms only that each recorded digest string appears somewhere on the page (a best-effort
   staleness check), not that it is shown in the correct field or bound to its artifact, so place each
   digest in its proper Checksum field by hand. From the 1.1.1 pack release on the gate also requires
   each recorded file in one list item of exactly this form, outside any HTML comment, with the digest
   lowercase (check P1):
   `<li><code>/downloads/<file name></code> <code>sha256:<64 lowercase hex></code></li>`.
   The page lists the target release's files only, each exactly once: replace the previous release's list
   rather than adding to it. P1 refuses a second pairing for a file, so a previous release's line for the
   unversioned `aiqt-instructions.md` left beside the new one fails; earlier plugin archives stay
   published and listed in `SHA256SUMS`, not on this page. Then run `python3 -I -B
   tools/check_artifact_checksums.py` and keep its output as the step 4 evidence: it must print the
   `ARMED` line for release `N` and exit 0.
5. Verify. `python3 tools/check_artifact_checksums.py` must report armed and passing,
   `python3 -I -B tools/build_plugin_release.py --check` must pass, and
   `bash tools/run_all_checks.sh` must be green end to end. Steps 3, 4, and 5 land as one pull request,
   merged on green. Main stays frozen from this merge until step 6b has merged: the freeze covers the
   tag and BOTH post-release pull requests (6a and 6b), which is what makes the release-delta gate print
   its `release-delta: POST-RELEASE` line on each of them. Reopening development (step 8) declares a later
   version, so it waits for step 6b too. If the freeze is broken and a commit declaring
   a later version lands before step 6b, the step 6b gate prints its ordinary `PASS:` line instead of
   `POST-RELEASE`; treat that as evidence the freeze was broken and re-check the intervening commits, not
   as the step 6b 'exit 0' evidence.
   - 5b. Pre-tag check. Run `python3 tools/check_release_build.py --pre-tag --candidate-sha <full step 5
     merge SHA> --qa-path <QA object> --qa-sha256 <its SHA-256>` and require exit 0. For the genesis
     (first recorded) release only, that is, while `.aiqt/core/releases.toml` has no `[[release]]` row,
     add `--first-pin --evidence <evidence file>`: both are required there, and the gate accepts
     `--evidence` only together with `--first-pin`. Later releases omit both. The QA object and the
     evidence file live in the maintainer QA store, outside the tree. The evidence's `demonstration`
     reference must resolve in the candidate tree, so that file is committed before the freeze (step 1).
6. Tag. The release tag is `vX.Y.Z`, where `X.Y.Z` is the release's `changelog.toml` version (for a
   release at version X.Y.Z, the tag is exactly `vX.Y.Z`); the tag-monotonicity gate requires exactly this
   `v` + version form. Apply the annotated tag to the step 5 merge commit checked in step 5b and push it.
   - 6a. Attestation commit. Keep main frozen. Branch from the tag, append one fully attested
     `[[release]]` row to `.aiqt/core/releases.toml` with every required field (`version`, `tag`,
     `tag_object_sha`, `commit_sha`, `qa-sha256`, `qa-store-path`, and `attestation-timestamps`), then
     run `python3 tools/gen_manifest.py`, which regenerates `.aiqt/manifest.toml`,
     `.aiqt/release/root.txt`, and `.aiqt/release/announce-snippet.txt`. Commit only those four files.
     `python3 tools/check_release_build.py --post-tag --attestation-commit <full attestation commit SHA>
     --qa-path <QA object>` must exit 0 before the merge, and the release-delta gate
     (`python3 tools/check_release_delta.py`) must exit 0 with its `release-delta: POST-RELEASE` status
     line, which it prints only when the head changes nothing but the post-release paths from the
     tagged commit. The gate judges the repository found from the physical location of the running
     gate file, not the current directory, and it refuses (exit 2) a launch whose path does not
     resolve to a file on disk. By design it also refuses (exit 2) a tree that is not a git checkout
     but has, in its ancestry, a `.git` entry, a git-directory name (`HEAD`, `objects`, `refs`,
     `commondir`, `gitdir`), or an entry it cannot read; the message names the directory and the
     entry it found, or the entry it could not read; it also refuses (exit 2) when the gate module is
     imported and `main()` is called directly, with no arguments and no stage-1 hand-off recorded (the
     single-stage checkout gate never falls back to the current directory). Merge without rewriting the
     gated commit (no
     squash or rebase), so the commit post-tag certified lands unchanged and its parent stays the tagged
     commit.
   - 6b. Tag key. Only after 6a has merged, record `tag = "vX.Y.Z"` in that release's `changelog.toml`
     entry: place the line inside that release's `[[release]]` table, immediately after its `version`
     line and before any sub-table header such as `[release.artifacts]` (a line appended at the end of
     the file would land inside the last sub-table and the release-delta gate rejects it). Then run
     `python3 tools/gen_manifest.py`, and land both through a separate pull request, merged on
     green before step 7. On that pull request `python3 tools/check_release_delta.py` must again exit 0
     with `release-delta: POST-RELEASE` (main is still frozen here, per step 5, so no later version is
     declared and `POST-RELEASE` is the line to expect); in `changelog.toml` it accepts only the newest release's
     `tag = "vX.Y.Z"` key. The tag-monotonicity check arms from the recorded changelog `tag` key, not from
     the git tag alone, so pushing the git tag without landing the recorded key on the protected branch
     leaves that check dormant.
   - Why the order is fixed. Post-tag allows the attestation commit to change only the release row and
     the three regenerated branch-integrity artifacts from the tagged commit; `changelog.toml` is excluded
     from that attestation delta. A tag-key commit landed between the tag and the attestation row puts
     `changelog.toml` in the delta, and post-tag fails. The tag key cannot move into the step 5 pull
     request either: the tag does not exist yet at that point, so the tag-monotonicity check cannot
     resolve it.
7. Publish. The public flip is a separate, maintainer-owned step; nothing in steps 1 to 6 depends on it.
8. Reopen development. After step 6b has merged, one pull request adds an `[unreleased]` table at the end
   of `changelog.toml` with `version` set to the next planned release (a bare `X.Y.Z` above the release
   just cut; never write the `-dev` suffix, the generators add it) and runs every `tools/gen_*.py`
   generator, with `python3 tools/gen_manifest.py` last. `VERSION`, the manifest and the announce snippet
   then say `X.Y.Z-dev`, the snippet calls it a development build that is not a release, the site shows
   "Unreleased" beside the last published release, and `CHANGELOG.md` gains an "Unreleased" section. The
   release-delta gate leaves its post-release route and checks the declared version against the attested
   release. Once `releases.toml` has a row, it refuses (exit 2) a reopen while the newest `changelog.toml`
   release has no `releases.toml` row. At genesis (no row yet: the first recorded release before its
   step 6a attestation row has merged) it does not: its genesis route only binds the manifest to the
   `[unreleased]` version plus `-dev`, so a reopen landed before step 6a passes it, and waiting for step 6b
   is then this protocol's rule alone, not a gate's. A
   later pull request whose required version bump is larger than the declared version raises it; the
   version-monotonicity gate allows raising it and refuses lowering it or removing `[unreleased]` without a
   cut. Between step 6a and this pull request main shows the plain release version with a root that
   differs from the one published for the tag (6a regenerates the manifest), so verify a release against
   the root published for its tag, never against main.

## Note on the evidence "Built from" field

The evidence page names the release tag, whose name (`vX.Y.Z`) is determined by the release version and
so is known at step 4, before the tag is applied to the merge commit in step 6. Integrity does not depend
on the commit pointer: the digests attest the artifact bytes, which do not change between recording them
and tagging.
