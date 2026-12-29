# CLAUDE.md: AIQT Guardrails

**Version 0.2.40** (this file carries its own version, independent of the pack's SemVer release
version; bump it on every substantive change to this file).

This repository AUTHORS the portable AIQT Guardrails pack and the aiqt.ai site, and it dogfoods the
pack's own rules. It is not a corpus. This file is the operating governance for the orchestrator that
works here; the maintainer's private work method, account references, and host-local paths live in a
machine-local `CLAUDE.local.md` that is never committed here.

The portable rules this repo operates under are indexed in `.claude/RULES-INDEX.md` and carried in full under `.claude/rules/`
(generated from `.aiqt/core/rules/`), which loads into a Claude Code session automatically. The rest of
this file is the repo-specific operating governance that sits on top of those rules.

**Apex principle (highest precedence):** (Accuracy = Integrity = Quality = Trust) > Progress > Speed >
Cost. The four facets are one non-negotiable top tier; a gain in progress, speed, or cost never justifies
a loss on it. Its full rule is the first entry in the rule index (`.claude/RULES-INDEX.md`).

<!-- RULES-INDEX:BEGIN (generated) -->
## AIQT rule index

The rule corpus is indexed in [.claude/RULES-INDEX.md](.claude/RULES-INDEX.md), grouped by facet in AIQT priority order, and the full rule text loads from `.claude/rules/`. Both are generated from `.aiqt/core/rules/` (by `tools/gen_claude.py` and `tools/gen_rules.py`) and drift-gated in CI; do not hand-edit this block or the index file.
<!-- RULES-INDEX:END -->

## Project identity and product

AIQT Guardrails is a portable governance pack for AI coding assistants, published to aiqt.ai under the
Apache License 2.0 (except vendored third-party material, which remains under its own terms). This repo is its sole author going forward; `grc_library` is the frozen dogfood adopter with
a provenance pin. The pack ships a portable core plus generated platform adapters, versioned in SemVer
(first public release 1.0.5), with a per-file UTC Date for currency.

## Operating decisions (repo-specific)

These are this repo's operating specifics. The portable rules they rest on are in the rule index (`.claude/RULES-INDEX.md`); only
what is particular to this repo (and has no source rule) lives here.

- **Confirmed defects are recorded.** Every confirmed defect gets a row in the operational
  `open-findings` register the moment it is confirmed, and leaves only via FIXED, ROUTED, REFUTED, or
  ACCEPTED. Severity is graded after the fix decision.
- **Verification floor.** The first round of review and the gate use two model families; fix rounds
  between them use one. Each fix round has a fresh fixer and a separate fresh verifier that carries
  every open finding forward. At the first round in which the fix-round family reports no high or
  medium finding, the gate runs: both families review the whole change against its base on that
  pinned head, and the second family confirms each carried finding itself; for the highest-assurance
  changes the gate keeps a blind refute lens. A medium or higher finding at the gate returns the
  change to fix rounds. After the gate, a low-only fix uses one family, unless it changes normative,
  published or false text, which gets a two-family review of that fix. Exceptions: work that must use
  the security route, and managed-host network, SSH and firewall work, use two families in every
  round; for release-integrity work the gate re-derives digests, file lists and rows, and any fix
  that changes one gets a two-family review; a fix to guard decision logic gets a two-family review;
  normative rule text gets the first round, the gate and a two-family review of any later fix. A
  third family joins only at a gate, for normative rule text or a named critical change, with its
  need recorded before the review is dispatched; it is never a standing reviewer. If a family a
  round needs is unavailable (an outage or an exhausted rate limit; a budget choice never counts),
  the change waits for it; nothing proceeds without it. Quick, purely-bookkeeping changes need no
  standing verifier; the
  mechanical gates suffice.
- **Sole orchestrator.** ONE orchestrator is the sole writer and merge authority for this repo.
- **Change tracking.** The public `CHANGELOG.md` carries user-facing release notes per release,
  generated from `changelog.toml` and drift-gated; every change is recorded in detail in the operational
  record.

## Versioning and publication discipline

The pack uses SemVer, single-sourced in `changelog.toml`; the root `VERSION` file is generated from it and
drift-gated. At a release it is the `version` on the latest `[[release]]`; between release cuts main
declares the planned next release in an `[unreleased]` table and `VERSION` is that version plus `-dev`
(`X.Y.Z-dev`), which the cut folds back to the plain release version (`RELEASING.md`). The release-delta gate
(`tools/check_release_delta.py`) computes the minimum required bump over the governance surface. Releases
ship with a per-file manifest and a published ROOT digest, and those hashes are also published
independently on posluns.dev. By validating them you can identify whether the file you downloaded is the
same one we intended you to have.

## Gates and CI

CI runs a `Quality` workflow of deterministic gates: a project secret scan plus gitleaks, a
leak-denylist check, an en/em dash check, an internal-link check, a site-integrity check, roadmap,
changelog, rules, agents, and CLAUDE.md drift checks (generated files must match their sources), a
version format and single-source check, a rule-placement check, a standards-mappings check, an
adopter-conformance suite, an enforceability-ledger drift gate with a bidirectional roster-reconciliation check, and a standards-currency self-test. `tools/run_all_checks.sh` is the local mirror. Read CI status with `tools/ci-status.sh` (which
reads `actions/runs`, needing Actions: Read; under `--wait` it also reads pull requests: `pulls`, for
which a private repository's token also needs Pull requests: Read, and `commits/<sha>/pulls`, expected
to need the same (not verified live); see the script's header), never `gh pr checks` (a fine-grained token cannot read
the Checks API), and never read the combined `state` of `commits/<sha>/status` as a green signal (for
Actions it always reads pending). The opt-in `--pr <n> --require-status local-quality` reads only that
context's own entries (`commits/<sha>/statuses` and `commits/<sha>/status`, never the combined state),
pins the posting account to the `CI_STATUS_STATUS_CREATOR` environment value, and prints `MERGE-SHA` on
success; see the script's header for its states and exits. The script also offers
`--match-tree [--head <rev>] [--require-job-success <job name>]...`, which succeeds only on a completed
successful run of `.github/workflows/quality.yml` whose head commit's TREE equals the queried commit's
tree (each run's tree is read from `git/commits/<sha>`, expected to need Contents: Read, not verified
live), with optional per-job success requirements: every job of each name given concluded success in that
run, so a skipped job never counts, and it refuses the tree when any completed run of that file on a commit
with the same tree, within its read window, concluded anything but success, since a later pass never
erases an earlier failure. A scheduled or manual run of that file (event `schedule` or `workflow_dispatch`)
is advisory and is left out of this read (except under `--train-base`, below): its success is never the
accepted run and its failure never refuses the tree. That window is up to 5 listing pages, all read in full, with trees read for the
newest 20 distinct head commits of the runs the read lists (without `--train-base`, the completed runs of that file other than
advisory runs; under it, the runs named below) (when the read lists no successful run, no tree is read and the read refuses): a non-success run on one of those commits with the same
tree refuses wherever it is listed, a run on any further commit is not compared, and no successful run
listed after the first such run is accepted, so no accepted run is older than one not compared (the
success and no-match result lines state the window). With `--train-base <branch>` a successful run
counts only when the listing records it as a first attempt (`run_attempt` 1) and either a push run on
that branch or a `pull_request` run from a `merge-train-*` branch of this repository whose pull
request targets that branch and whose head commit contains the queried commit's first parent (the
compare read `<parent>...<head>`: that parent its base commit and merge base, `behind_by` 0; a queried
commit with no first parent admits no such run); any other successful run is passed over. That pull
request is the one the listing records on the run or, where its list is empty (seen on one run after
its pull request was merged, 2026-12-27) and the branch name after `merge-train-` holds only A-Z, a-z,
0-9, dot, underscore and hyphen, the only one in any state listed from that branch, if it is merged, its
head is the run's and its events show no change of its base: two reads of the pull request as it is now
(`pulls?state=all&head=<owner>:<branch>` and `issues/<n>/events`), expected to need no further
permission on a public repository (not verified live). Under the
option, among the runs the read compares, a completed run on the same tree that did not succeed refuses
whatever its event (a scheduled or manual run included), branch or attempt, and so does a run of that
file on the same tree whose `run_attempt` is not exactly 1 (absent included), whatever its status or
conclusion, since the listing does not show an earlier attempt. So under the option the runs whose head
commits fill that 20-commit window are the completed runs of that file that did not succeed, whatever
their event (advisory runs included), the successful first-attempt runs of the two kinds above (a
`pull_request` run whether or not its head then contains that parent and, where its list is empty,
whatever those two reads then find), and the runs whose `run_attempt`
is not exactly 1, whatever their status (one still in progress included); any other successful run is
not listed and fills none of it. The gate roster grows
toward the full pack roster (portability, dogfood and adapter parity, version monotonicity).

Quality runs on a pull request only when a label is added to it: `quality.yml` triggers on the `labeled`
pull-request type alone, and `tools/check_ci_parity.py` holds its types to exactly `[labeled]`. The merge
lane applies the `merge-train` label to the train pull request after each push it makes there; adding a
label the pull request already carries fires no `labeled` event (GitHub's behaviour, not verified live
here), so to run again on the same head it removes the label and adds it back. A member pull request's
open, push, reopen, retarget or title/body edit schedules no Quality run, so a member head gets no Quality
run at all; `msg-leaks.yml` still runs on every pull request into main and every push to main. Since the
maintainer's decision of 2026-10-27, a member head's evidence is its named suites plus every
generated-file `--check` and the manifest check, run locally before its push, a process rule, not enforced
per head; the full roster is first proven on the train tree by the train pull request's Quality run.
Whenever the full `tools/run_all_checks.sh` runs, it FAILS when gitleaks is not on PATH or reports another
version than the `Secrets (gitleaks)` step of `quality.yml` pins (`tools/check_gitleaks_pin.py`; its live
leg is local-only, and CI runs its self-test). Behind the trigger, as a second layer, the 53 heavy jobs
(`opf-tooling-a`, `opf-tooling-b`, `opf-tooling-c`, `selftest-execution-a`, `selftest-execution-b`,
`selftest-execution-c`, the `git-fixture-env-core` canary,
the 45 host jobs and `byte-canon-matrix`) carry one pinned job-level `if:`: they run on a push unless the
push dedupe below proves its tree, on a `workflow_dispatch` or `schedule` run of `refs/heads/main`, and
on a pull request whose head is a `merge-train-*` branch of this repository unless the site fast lane
below reads it as site-only; every other job runs in every run. A
label added to any other pull request into main starts a run whose heavy jobs are skipped, so its
`Quality gates` fails by design, and a change merges only by riding a train: a squash merge, through
`tools/merge_pr.py` (squash only; RELEASING.md, Steps), of an
up-to-date, labelled `merge-train-*` pull request, whose run is the full suite (or the site fast
lane below for a site-only train, one of the two skips `Quality gates` accepts), and the push to `main`
runs the full suite again unless the push dedupe below proves its tree (the other accepted skip). A
newer run of the same pull request cancels its superseded run; a push run has a
concurrency group of its own and is never cancelled. `tools/check_ci_parity.py` and
`tools/check_python_host_pin.py` accept exactly the pinned `concurrency` block and `if:` line.

The push dedupe (PR-A0 of the CI spend plan, under the maintainer's ruling of 2026-12-13 for its option
(A), relayed as "option 1 for now, and we will revisit after 1.2.0 releases"). On a push only, the
`scope` job's step right after the checkout, before Python setup, the decision and any step that runs
the checkout's own code, first requires the pushed `HEAD`'s first parent (`git --no-replace-objects
rev-parse`) to be exactly the push event's before commit (`github.event.before`), so a push whose
`HEAD`'s first parent is another commit (several commits pushed one on another, for example), an empty
or all-zero before commit, or a `HEAD` with no first parent writes `proven=false` without any read. A
two-parent merge commit whose first parent is the before commit passes this check although it brings
the commits of its second parent, and is read like any other push. Only then does it extract the base tree's copy of `tools/ci-status.sh`
(`git --no-replace-objects show HEAD^1:...`, as the decision extracts its tool; no readable copy writes
`proven=false`), which is then the copy on the `main` the push moved from, and run it as
`--match-tree --head HEAD --train-base main --api-host github.com` with one `--require-job-success`
for the name of every heavy job (each `byte-canon-matrix` leg included). It writes `proven=true` only
when that read exits 0; every other exit and every other event write `proven=false`, and the step never
fails on the read, so doubt runs the full suite. The read exits 0 only when, within its window (above),
a completed successful first-attempt run of `quality.yml` on a commit with the pushed tree is a push run
on `main` or a `pull_request` run from a `merge-train-*` branch of this repository whose pull
request (as above, recorded or found by the two reads) targets `main` and whose head commit contains
the pushed `HEAD`'s first parent (the compare
read), every job of each required name concluded success in that run (a skipped job never counts, so a
site-only train's run proves nothing), and no run of that file on a commit with that tree, among the
runs it compares, either completed without success, whatever its event (a superseded run cancelled on
the same head is such a run, so that merge's push runs the full suite), or is recorded with a
`run_attempt` other than 1. Against the unconditional push run it replaces, that code covers: a merge
from a head that was behind its base when its run ran (the head must contain the pushed `HEAD`'s first
parent), except after a force-push of `main` or for a run that tested a base newer than that parent,
reductions (3) and (4) below; a failed earlier attempt of a re-run
run, and a failed scheduled or manual run, on the tree, among the runs it compares (each refuses); and a
push whose `HEAD`'s first parent is not the before commit (no read; a merge commit whose first parent is
the before commit is read, with the base copy on the `main` the push moved from). What the read does
NOT establish, each a reduction against that push run that the maintainer authorized: (1) to (3) by the
maintainer's ruling of 2026-12-14 on these reductions, except the page-shift case in (1), which that
ruling did not name, and the page-shift case and (4), each by name, by the maintainer's later ruling that day:
(1) a failed run on the same tree that the read does not compare: one past its window (5 listing pages;
the newest 20 head commits), or one a page shift between page reads skips (a residual of the
`--match-tree` read that predates the push dedupe); (2) the second sample: the heavy jobs no longer run
again at push time on the same tree, so a flaky pass, or a change of runner image or of the newest
`3.14` between the train run and the push, is not re-tested; (3) a force-push of `main`: every earlier
base a `pull_request` run could have tested is an ancestor of the pushed `HEAD`'s first parent only
while `main` is never force-pushed, which the read does not check, so after a force-push a run whose head contains that parent may have
tested a merge with another tree and still prove it; (4) a `pull_request` run that started after the
push: the read checks neither when a run started nor which base its merge used, so a run whose head
contains that parent but that tested a merge with a base newer than that parent may have tested a
merge with another tree and still prove it. One limit is in neither ruling: for a run whose list is
empty, a base changed after the run is seen only if the pull request's events name it, and a second
pull request only if it still carries the run's branch name (THE REQUEST READ in the script). The read
of a push that lands a change of the script runs the copy that stood on `main` before that push. The
heavy jobs' pinned `if:` skips them on `proven=true`; `Quality gates` accepts those skips only on a push
and fails any run of another event that carries `proven=true`. The `scope` job grants itself only `actions: read` and `contents: read`, on every
event; of its steps only the dedupe step's `env:` sets `GH_TOKEN` (whether the checkout and setup actions
use the job token through their own inputs is not established here). `tools/check_ci_parity.py` pins
the step with the rest of the job (`SCOPE_JOB`, the step order included), and its live run also holds
each heavy job's `name:` to the names the read requires and the `byte-canon-matrix` job to the pinned
`strategy:` block (a missing block included) and `runs-on: ${{ matrix.os }}`.

The site fast lane (maintainer's recorded decision, 2026-11-03). Eligibility: the heavy jobs wait
for a `scope` job (every other job runs in parallel with it), whose step right after Python setup
(only the push dedupe step, which runs no checkout code, and the checkout and setup precede it),
before any step that runs the pull request's own code, extracts and runs the base
tree's copy of `tools/ci_site_scope.py` (`git --no-replace-objects show HEAD^1:...` into the
runner's temporary directory; a base with no readable copy decides false). The decision is true
only when the run is a pull request whose head is a `merge-train-*` branch of this repository,
the checked-out HEAD is the documented two-parent test merge (HEAD's raw commit object, read
with `git --no-replace-objects cat-file commit HEAD`, must record exactly two parents, the second
equal to the event's head SHA; GitHub-documented behaviour, not verified live here), and every
path it changes, read with replacement objects disabled against `HEAD^1` (the first parent that
object records), is in the site allowlist: under `site/`, or exactly one of the
three files a site-only change regenerates (`.aiqt/manifest.toml`, `.aiqt/release/root.txt`,
`.aiqt/release/announce-snippet.txt`), except any site-tree file a skippable heavy suite reads as
a verdict input (none today).
A HEAD with any other parent count, a git failure, or an unparseable commit header decides
false. The decision reads HEAD's raw parents and ignores both `info/grafts` and replace refs;
the extraction (`git --no-replace-objects show HEAD^1:...`) disables replace refs only, and git
resolves its `HEAD^1` through a grafts file, so under one the extracted revision and the
revision the diff is read against can differ; a fresh CI checkout has no grafts file. Running
the base tree's copy first means an ordinary train cannot repoint the decision by editing the tool or by acting in an earlier step of that job; a
same-repository train can still edit the workflow itself, which no pull_request workflow covers,
so this ordering is merge-lane discipline, not isolation from a hostile train.

Checks kept for a site-only train: every always-run job still runs.
`tools/check_opf_declaration.py`, which decodes every `.md` and `.html` file in the tree, also
runs (live gate and self-test) in the always-run `site` job; and `tools/check_python_floor.py`
(which reads `site/development.html` and `site/install/index.html`) runs live in the always-run
registry job in every run. What the fast lane deliberately gives up for a site-only train is
every check in the 53 heavy jobs named above: every step of those jobs is skipped. Of their commands, only the
child-status probe (`tools/_child_status.py`), the opf-declaration live gate and its
`selftest-execution` suite, and `tools/check_byte_canon.py` (live gate and self-test) also run,
as the same command, in an always-run job. Every other command in those jobs runs nowhere else
in CI on such a train, among them the OPF tooling live gates and self-tests of the three
`opf-tooling-*` jobs (for example `check_opf_homes.py`, `check_opf_doctor.py`,
`check_opf_drift.py` and `check_opf_record.py`), the `opf.py` self-test,
`tools/check_selftest_execution.py --self-test` and the other `selftest-execution` suites,
`tools/check_entry_guard.py`, `tools/check_child_status_coverage.py`, every git-fixture-env
suite, and `tools/check_python_host_pin.py` beyond the registry job's `--jobs-only` run. It also
gives up the skipped jobs' host, configuration and platform repetitions: the host-patch jobs'
exact host Python, the config lanes' hostile git configurations, and `byte-canon-matrix`'s
platforms.

Failure behaviour: `Quality gates` accepts a skipped heavy job only with an eligible true
decision: the scope job wrote `site_only=true` and the run is such a merge-train pull request
(the gates step re-checks the event, head ref and head repository before accepting a skip), or
the scope job wrote `proven=true` and the run is a push (the push dedupe above). On a
true decision the heavy jobs skip (their pinned `if:` reads the scope output). The decision
classifies the train's aggregate change, every path changed over the base, not the pull requests
it carries; nothing routes pull requests to trains, so a train that mixes a site-only pull
request with any other change takes the full lane. Everything else is
fail-closed: an empty changed-path list, any path outside the allowlist, a rename out of those
trees, a HEAD that is not the two-parent test merge, or any error reading the diff decides false.
On a non-train or fork head the decision is also false, and there the heavy jobs are skipped by
their own `if:` and `Quality gates` FAILS: such a run is red, never a fast pass, and it does not
run the full suite. A heavy job that is skipped, fails, is cancelled, or reports no result
outside a true decision or a proven push still fails `Quality gates`. Adding a NEW site file regenerates
`.gitattributes`, which is outside the allowlist, so such a change takes the full suite. Likewise an
edit to a link-preview card input (`site/draft/assets/baseline/palettes.css`, `fonts.css`, the fonts it
loads, `logos/aiqt-card.svg`) fails `tools/render_og_cards.py --check` in the always-run `site` job
until someone re-renders locally with Chrome (`python3 tools/render_og_cards.py`, which CI cannot run)
and commits the card and `tools/og-cards/cards.sha256`; that record is outside the allowlist, so such a
change takes the full suite too. A push
to `main` NEVER takes the fast lane: on a push the scope job writes `site_only=false` without
reading any diff, so a push runs every heavy job unless the push dedupe proves its tree, and a
push after a site-only train merges runs everything unless another run the push dedupe accepts
already proved that same tree (the train's own run skipped its heavy jobs, so it proves nothing); that holds only
while the scope job itself succeeds, and a failed scope job turns the run red through `Quality
gates` (never into a pass). `tools/check_ci_parity.py` pins the scope job's whole body
(`SCOPE_JOB`, the step order included), the heavy jobs' `if:` line and the gates step, so none of
this wiring can drift unreviewed; that pin is a consistency check within this reviewed
repository, not an authorization (the maintainer's recorded decision is the authorization).
Every `actions/checkout` step in `.github/workflows` sets `persist-credentials: false`, so the job token
stays out of the checkout's git config (no job pushes or fetches after its checkout);
`tools/check_ci_parity.py` reads each workflow file there as parsed YAML and refuses a checkout step
without it; a workflow outside that reader's conservative YAML subset is cannot-evaluate (exit 2),
never skipped.
On every read of a commit's own runs (a rev or HEAD, with or without `--require-base` and `--wait`),
`tools/ci-status.sh` requires a completed successful run of the required workflow file on that commit
(`.github/workflows/quality.yml` by default; `--require-base <branch> --require-workflow <path>` requires
the file at that path instead, and `--require-workflow` is refused without `--require-base`), other than
an advisory run (a run of any workflow
whose event is `schedule` or `workflow_dispatch`: it is listed and named on a NOTE line, never counts as
that run, never refuses the commit and keeps no `--wait` polling), so a head with none (a member head)
reads as missing (exit 1), never as passing. Such a read also refuses a commit with any non-success run other
than an advisory one, a cancelled one included, so a cancelled run on a live head (a label added while its run is in progress, the `merge-train` label
re-applied included, or a push back to an earlier head) needs a new head commit, labelled again.
A merge-lane read of a commit's CI is `tools/ci-status.sh <sha> --require-base main` (with `--pr <n> --require-status local-quality` where that is required), the same read `tools/merge_pr.py` runs before it merges.
`--match-tree` (matched by tree; see the script's THE TREE MATCH) and `--main-health` are separate reads
with their own rules, not these.
Before a merge, `tools/ci-status.sh --main-health` reads main's own health from the newest completed push run of `.github/workflows/quality.yml` on `main` (exit 0 success, 1 red, 2 cannot evaluate, advisory runs only named); it reads no commit of the checkout, that newest run alone decides (an older run that did not succeed, on the same commit included, refuses nothing) and runs of other workflow files are passed over. After a merge `--main-health --merge-commit <full sha>` waits, bounded by `CI_STATUS_TIMEOUT`, for main's push run on that merge commit and exits 1 loudly when it is red (see the script's THE MAIN HEALTH).

The maintainer authorized on 2026-10-25 what member heads no longer get from CI; each still runs once, on
the train head: every Quality job. Since the maintainer's decision of 2026-10-27, the train pull
request's Quality run on the identical tree, not the local mirror, is the standing full evidence for the
gates in token parity with `tools/run_all_checks.sh` (gitleaks included) and the host-patch suites;
neither a member head's local subset nor the train's fast pre-push subset runs the full roster, and
nothing in this repository enforces either subset. The fast pre-push subset is a check run on the
maintainer's host before a train is pushed and is defined outside this repository; the train pull
request's Quality run is the evidence. Whenever the full local runner runs, its local
gitleaks-pin leg stays its own requirement. The CI-only pull-request legs
(branch-root and version monotonicity against the base), the hostile `core.autocrlf` byte-canon legs on
ubuntu and macOS, setup-python's resolution of `3.14` on the runner, evaluation of the merge ref against
current main in a clean clone, and CI evidence for each intermediate member commit have no member-head
substitute.

CI runs two Python legs. 45 required jobs in `.github/workflows/quality.yml` run on the exact patch
release the maintainer host runs, named in `.aiqt/python-host.toml`, on `runs-on: ubuntu-24.04`:
`opf-host-patch` runs the OPF tooling self-test, `git-fixture-env-core-host-patch` runs the core
git-fixture-env suite, and each of the combined, malformed and system config suites runs as N shard
jobs, `git-fixture-env-config-<lane>-shard-K-host-patch` running
`tools/check_selftest_execution.py --suite git-fixture-env-config-<lane> --shard K/N` for K = 1 to N
(N = 12, 12 and 19, the counts that file's `SHARD_COUNTS` registers; 43 shard jobs). The host jobs run
in parallel, so the host leg takes about as long as its longest job rather than the sum. Before a shard
runs, the gate lists the lane and every shard and refuses unless the shards partition the lane, and
`Quality gates` requires every shard job (its `needs:` and `HEAVY_RESULTS`), so outside the site fast lane a config suite passes
in CI only when all N of its shards pass; on a site-only train the fast lane skips the shard jobs with the other heavy
jobs, and that accepted skip is not a pass of the suite. The counts were sized from CI run 43600403087 (combined
112.8, malformed 113.5 and system 148.5 minutes) so that each shard's share of its lane plus its N + 1
shard listings (15.4 s each, from one measured listing) is estimated at about 13 minutes (an estimate: shards balance member counts, not measured durations); a shard is never
shorter than its longest member, and every shard repeats the lane's controls. The local runner runs
the same N shard lines per config suite, one `run_gate` line each, and no plain `--suite` line for it.
Each shard line first runs its lane's N + 1 listings, so the 43 lines run 692 listings (12 times 13,
12 times 13 and 19 times 20), an estimated 178 minutes at the one 15.4 s measurement above if run one
after another. `tools/run_all_checks.sh` therefore starts its gates in the background, at most
`RUN_ALL_CHECKS_WIDTH` at once (a positive integer of at most 9 digits, with no sign and no leading
zero; any other value exits 2 before any gate; 1 runs them one at a time as before). Unset, the width is
the number `nproc` prints divided by 4, rounded down, and below 2 runs them one at a time: a config shard
gate runs up to 4 suite members at once and `tools/selftest_git_fixture_env.py` records members reaching
their fixed bounds under load, so the default aims to keep running members near that number. It is no
bound: a member can start more processes, one config shard gate still runs up to 4 members when `nproc`
prints less than 4, and `nproc` prints the processing units available to the runner, which an
`OMP_NUM_THREADS` or `OMP_THREAD_LIMIT` setting or a CPU affinity mask can make differ from the CPU count
(set `RUN_ALL_CHECKS_WIDTH` then). That share is an estimate; no load or time was measured at any width.
It runs baseline-pin alone, prints each gate's output and failure in roster order, keeps each background
gate in the runner's process group (so the gate recorder's timeout SIGKILL to that group reaches it), and on
SIGINT or SIGTERM sends SIGTERM to that whole group when it leads it, otherwise to each started gate's
own process not yet collected, waits, and exits 130 or 143 with no RESULT line (a process a gate starts
outlives that stop when the runner does not lead its group, a process a gate moves to another process
group or session stops only if that gate stops it, and a signal arriving while a gate runs in the
foreground takes effect once that gate ends); how much shorter a run gets was not measured.
`tools/check_ci_parity.py` (its SHARDS rule) reports, on either side, a plain line, an extra or other-N
shard line and, while either side runs a shard line of the suite, a missing one, and it reports a local
shard line run twice. These host jobs are the ONLY CI run of the OPF tooling self-test and of the combined, malformed and system
git-fixture-env suites; `git-fixture-env-core` stays on `3.14` as the one canary of those suites. Every
other job there that sets up Python pins `3.14` (the Quality gates job sets up none); with `check-latest`
off, setup-python may resolve that pin to a 3.14 already on the runner rather than the newest patch release.
Every other job in `quality.yml` stays required, `opf-tooling-a`, `opf-tooling-b` and `opf-tooling-c`
(every OPF gate and direct self-test on `3.14`, split by a local timing that stopped each step at 20
seconds; live balance unconfirmed) among them. Under the maintainer's 2026-10-27 authorization this reverses the earlier decision that
the host jobs' CI time was a cost accepted for running those suites twice: the `3.14` copies of the OPF
tooling self-test and of the three config suites are gone, and the local runner's
`opf.py --self-test-group` lines have no CI counterpart (CI runs the whole self-test once, on the host
patch). An edit to a pull request's title or body starts no Quality run. A passing local suite on the host
patch then predicts a required CI leg; a failure on the `3.14` canary alone is diagnostic evidence of a
patch-release difference, not proof that the change is innocent. The newest-patch early warning (which
once caught a change that passed every local suite and failed only in CI on a newer patch release) now
rests on the `git-fixture-env-core` canary and on the `3.14` setup of every non-host job; for the OPF
tooling self-test and the three config suites it is covered nowhere. The runner image is pinned beside the patch: on 2026-10-12 the
setup-python versions manifest listed Linux x64 builds of 3.14.4 for Ubuntu 22.04 and 24.04 only, so
`ubuntu-latest` moving to an image without one would fail every host job, and moving them off ubuntu-24.04
(or its retirement) needs a host patch with a build for the new image. `tools/check_python_host_pin.py`
holds the workflow's top-level keys (only `name`, `on`, `permissions`, the pinned `concurrency` block and
`jobs`) and each host job whole (no job key but `name`, `runs-on`, `steps` and the pinned `if:`, that
runner, the checkout step as written, one setup-python pin, the gate itself as the next step, the
job's suite) and fails when the running interpreter is another release, so `tools/run_all_checks.sh` FAILS
on any patch release other than the one the file names. When the host interpreter changes, update
`python-host-patch` in `.aiqt/python-host.toml` and the `python-version` pin of every host job in
`quality.yml` together, in one change.

The git-side gate record (rule gatdis) binds a passing check run to the tree being committed. Install it once
per clone with `python3 -I -B .aiqt/core/hooks/scripts/aiqt_hooks.py gate-record install` (it writes
pre-commit, pre-merge-commit and pre-push stubs into the common git directory's hooks directory, never sets
`core.hooksPath`, and refuses next to the OPF pre-commit stub, printing the manual chaining step). Then: stage
everything the commit holds, run `python3 -I -B .aiqt/core/hooks/scripts/aiqt_hooks.py gate-record run`
(it runs the set HEAD's committed `.aiqt/gate-record.toml` names, `bash tools/run_all_checks.sh`, on a
working tree that matches the index, and appends a record bound to the index tree and the HEAD commit), and
commit. The hooks refuse a tree whose last record is missing, failed, for another tree, for another parent
commit or for another set, or that has an earlier failed run, and read the set from the commit the change is
built on; an orphan branch must keep the default branch's set and verifier. After `git commit --amend`, record
the tree on its real parent (`git reset --soft HEAD^`, run the recorder, commit) before pushing. pre-push
accepts a tip with no record here only when the remote it is pushed to already has that commit (read with
`git ls-remote` of the push URL; an unreadable remote cannot be evaluated).
`tools/doctor.py --require-gate-record` reports a missing or disabled stub. In every clone, stubs or not, the
gate-weakening hook denies a check and git in one Bash command outside a short list of exact shapes, and git
commit-tree, send-pack and http-push in any command (a quoted git commit, tag or merge message may name them);
run a check and git as two calls.

## Git and writing conventions

- Commits are authored `Jeff Posluns <jeff@posluns.ca>`, with NO AI author, committer, or co-author
  trailer.
- Oxford English; prefer `-ize`/`-ization`. **Never use en dashes or em dashes**; use hyphens, commas,
  colons, semicolons, or parentheses. Sentence-case headings. Console messages to the maintainer carry
  a `[YYYY-MM-DDTHH:MMZ]` UTC prefix and never render a wall of diff lines.

## Scope note

This file is a generated-adapter governance file: a hand-authored repo-specific layer wrapping one small
generated block that points to the generated rule index (`.claude/RULES-INDEX.md`, produced by `tools/gen_claude.py` from `.aiqt/core/rules/` and
drift-gated in CI, so it cannot diverge from the pack). The full rule text loads from `.claude/rules/`;
this file adds only what is particular to operating this repo. It will grow toward the full published-pack
governance (the complete gate/hook roster, the SemVer and publication discipline in full) as those land.
