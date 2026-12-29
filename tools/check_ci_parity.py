#!/usr/bin/env python3
"""Check token-level parity between the local and CI quality-gate rosters.

The gate reads tools/run_all_checks.sh and the two CI workflows (CI_WORKFLOWS:
.github/workflows/quality.yml and .github/workflows/msg-leaks.yml) as data. It
executes none of them. Its checkout-credentials rule (CHECKOUT CREDENTIALS,
below) also reads every workflow file under .github/workflows, as parsed
YAML. Every path is absolute and derived from this file's
resolved repository root. The --self-test alone also runs a scratch copy of the runner
under bash, with stub python3 and gitleaks commands, to prove a failing gate is named
(GATE FAILED: <name> (exit <n>)) and listed (FAILED GATES: ...) before RESULT: FAIL.

Identity is the normalized command, including all script arguments. Python and shell
launcher words are removed. The recognized interpreter-only flags -I, -B, -E, -s,
-P, and -u, including glued forms such as -IB, do not affect identity. The value of a
runtime-derived flag (--base, --protected, --head) is masked as <ref:expression>,
preserving which expression supplied it, only in the CI workflow and only when it
is byte-for-byte one of the reviewed MASKED_REF_EXPRESSIONS AND its raw workflow
spelling, before shell de-quoting, is byte-for-byte that expression's one
reviewed spelling, its double-quoted form as quality.yml writes it; tokenization
removes quotes and escaping backslashes, so any other spelling that de-quotes
into a reviewed expression (a backslash-escaped, backslash-split,
adjacent-quoted or single-quoted one) hands the gate different bytes at runtime
and is cannot-evaluate (masked-spelling), never masked. A runtime-derived
value is exactly one that carries $ or a backquote: any other such value is
cannot-evaluate, never masked, a literal <ref:...> placeholder spelling included
(the placeholder is the OUTPUT of this masking, accepted back only from the
reviewed in-gate allowlist and its canonical identities, so a quoted <ref:...>
literal in a workflow never collapses into a masked identity), and a change
among the reviewed runtime spellings (including one making two refs identical,
a self-comparison) diverges; a value carrying neither character stays in
identity as a kept literal (a tilde, glob or brace word included), so two
different literals diverge. In the local runner every run_gate word is held to
a character allowlist that admits no expansion at all, so a runtime-derived
flag value there is refused, never masked. A ${{ }} GitHub expression anywhere
in a run: value is cannot-evaluate, not masked, read on the raw lines inside
the block scalar before shell-comment stripping (GitHub substitutes
expressions into the script text before the shell runs, comments included, so
a substituted value carrying a newline leaves the comment), so a whole-line or
trailing shell comment carrying one is refused too. The scalar extent is read
by a conservative subset of the YAML block-scalar rules: the content
indentation is the first non-empty line's; a leading blank line indented
past it is refused (scalar-blank-indent) because YAML rejects that layout,
while a later blank line stays inside the scalar wherever it falls; the
first non-empty line below the content indentation ends the scalar, a
comment line included, so a dedented YAML comment after the block is not
script text, and a dedented line that re-enters the step is refused
(step-structure); a tab on a scalar line is refused (yaml-tab) even where
YAML accepts one in content; and a folded run: scalar is refused
(folded-run), so the subset refuses, never passes, the layouts it does not
read. Every other argument remains
order-preserving and identity-relevant. Duplicates collapse because
comparison is set-based.

REQUIRED STATUS (multi-job shape). The CI member set is the union over every job,
so a gate moved from one job to another is still one member, and a gate dropped
from every job is still a local-only finding.
Job set: the rule reads the job set the way YAML does or refuses. Under jobs:, a
job id is read only from a plain key at indent 2 that GitHub accepts as a job id
(JOB_HEADER_RE) and that no YAML version reads as a boolean or null, and every
job's properties start at indent 4. A quoted, spaced, flow, complex or list key at
indent 2, a line at indent 1 or 3, a job body that starts deeper than indent 4, a
repeated top-level or job-level key, and a repeated job id are each cannot-evaluate
(exit 2), never skipped. Any top-level line ends the jobs: mapping.
Result masking: on any job, in a workflow of any size, each of continue-on-error,
uses, defaults and container (RESULT_MASKING_JOB_KEYS) is a required-status finding
(exit 1) whatever its value. The set is derived from GitHub's documented job-level
syntax (jobs.<job_id>.*). continue-on-error is documented as letting the run pass
when the job fails. uses hands the job's result to a reusable workflow this rule
does not read. defaults (run.shell) and container replace the program or image every
run: step executes in, so a gate command need not run at all. The other job keys
cannot turn a failing gate into a success result: if:, needs:, timeout-minutes,
concurrency and environment can only skip, cancel or fail a job, which Quality gates
reads as not success (the LANES rule still holds a job-level if: to its pinned
text and refuses a job-level concurrency:); a strategy matrix job's result is
failure when any leg fails (GitHub behaviour, not observed here); name, runs-on,
permissions, outputs, env, services,
with and secrets do not decide a result (with and secrets apply only under uses).
The step-level keys that could (continue-on-error, if:, timeout-minutes, and any
shell: other than the exact line shell: bash) are outside the recognized step keys
and stay cannot-evaluate, as does a gate command chained with || true.
Step shell: every step with a run: key carries exactly one STEP_SHELL_LINE
(shell: bash). GitHub's workflow syntax reference documents a step-level shell
(jobs.<job_id>.steps[*].shell) as overriding the job's default, and a job's
default as overriding a workflow default of the same name (the most specific
default wins). That a step shell also overrides a workflow's defaults.run.shell
is inferred from those two statements, not documented for that case. Without
the line, a top-level defaults: run: shell: true {0} would make every run:
step, this gate's own included, exit 0 without running its command (inferred
from GitHub's custom-shell syntax, not observed on Actions). A run: step
without the line is a required-status finding (exit 1); a second shell: line
in one step and a shell: line on a step with no run: key are cannot-evaluate.
A top-level defaults: key stays outside TOP_LEVEL_KEYS (cannot-evaluate) and a
job-level one stays a result-masking finding.
The line closes the defaults.run.shell route only. It does not close
defaults.run.working-directory at workflow or job level: a step shell does not
override it, and every gate is invoked by a relative path (python3 -I -B
tools/...), so a defaults block can still choose the directory each gate's
script is resolved in, and with it which file runs, this gate's own
invocation included. That route stays refused only where the local runner
runs this gate.
Any step key at indent 8 before a job's first step item (run:, uses:, env:,
with:, shell: or another) is cannot-evaluate (exit 2); YAML rejects that shape.
Aggregator: a workflow with more than one job must route every job into the one
aggregated status that workflow reports (each CI_WORKFLOWS file reports its own
required status). Exactly one job is named "Quality gates"
(REQUIRED_STATUS_NAME); its job-level if: is always() (GitHub reads a skipped
required job as passing, so without always() a failed or cancelled needed job would
skip it and the status would read green); its needs: lists every other job exactly
once and nothing else; and the job, from the line after its id, matches
REQUIRED_STATUS_JOB line for line, ignoring blank and whole-line comment lines and
reading the needs: key with its nested lines as one slot. The pin is the logic
check: the pinned step exits 0 only when every needed result is the word success,
and the self-test runs the pinned run: body under bash with all-success, failure,
cancelled, skipped, unknown, empty and unset results, and once with its exit 1
deleted, so a pin that could pass a failure fails the self-test. An exact pin was
chosen over a semantic reading because this gate does not model bash: any edit to
that job, harmless or not, is a finding until the pin and the workflow change
together under review. Each departure is a required-status finding (exit 1). A
needs: entry outside the recognized spellings (a block list of plain job ids, a
one-line flow list, or one plain scalar) is cannot-evaluate. A one-job workflow is
its own status and carries no aggregator rule, only the result-masking rule.
Not checked: the branch-protection setting itself (that Quality gates and
Message/metadata leaks are both required checks, and that no other job reports
either name through an expression in its name:); GitHub's evaluation of
needs.*.result, if: always(), cancellation and matrix results, which is
documented behaviour this gate does not observe;
step-shell precedence over defaults.run.shell (documented over a job default,
inferred over a workflow default), also not observed; defaults.run.working-directory
(Step shell, above); and the
runner image, runs-on labels, services and environment values (a job or step env:
can set a variable such as BASH_ENV that changes what an accepted gate command
does, and a trap that a BASH_ENV file sets can end a step with 0 at its exit 1
line). Inside a run: block the exact line exit 1 is accepted, because it asks for
a failing exit; every other exit spelling stays unclassified.
TWO WORKFLOWS. The CI side is the union of the named workflows in CI_WORKFLOWS:
quality.yml and msg-leaks.yml, which holds the message/metadata leak scan alone
so that only its one job re-runs on a PR title/body edit. A gate may run in
either file and is still one member. Each named workflow is required: a missing
or unreadable one is cannot-evaluate (exit 2), never an empty side. The
job-set, step-shell, result-masking and aggregator rules above apply to each
file on its own, so the one-job msg-leaks.yml is its own status; that branch
protection requires it beside Quality gates is not checked here. msg-leaks.yml
may run only that scan,
its self-test and the child-status probe (CHILD_STATUS_PROBE, the first step of
every job that runs Python) (MSG_LEAKS_WORKFLOW_MEMBERS): any other member there is a
relocation finding (exit 1), because a gate moved from quality.yml into
msg-leaks.yml leaves the aggregated Quality gates status silently and re-runs
on every PR metadata edit.
TRIGGER. The message/metadata leak scan (MSG_LEAKS_SCAN) reads the PR title and
body, so the workflow that runs it must list opened, synchronize, reopened and
edited (MSG_LEAKS_PULL_REQUEST_TYPES) in its pull_request types, and a workflow
that does not run it must not carry edited on pull_request or
pull_request_target (EDIT_EVENTS), because edited re-runs every job of that
workflow on a metadata-only change. quality.yml must list exactly
QUALITY_PULL_REQUEST_TYPES (labeled) on its pull_request event and carry no
pull_request_target, because a pull request run of it is scheduled only by the
label the merge lane applies to the train pull request, so a member head gets
no Quality run; a quality.yml whose on: block names no pull_request event, and
one with no top-level on: line at all, is a trigger finding too, because a
train head then gets no Quality run either (tools/ci-status.sh reads that as
missing, never as passing, but this rule names the cause). Each departure is a
trigger finding (exit
1). The rule reads the top-level on: block: an event key at indent 2 with no
value reads as GitHub's default types (opened, synchronize, reopened); types:
at indent 4 is a one-line flow list, one plain scalar, or a block list at
indent 6; and a one-line on: value naming events gives each its default types.
Every key this rule reads must be a PLAIN name whose colon is followed by a
space or ends the line: a quoted key, a key with whitespace before its colon,
a non-name spelling (an explicit '?' key, a tag such as !!str, or any other
character outside a plain name), and a colon directly followed by its value
(types:[...] or on:[...], which YAML reads as one plain scalar, never as a
key) are each cannot-evaluate (exit 2), on the top-level on: line itself, at
indent 2 and under an edit event alike (a bare on with no colon too; a plain
on: followed by a scalar, a one-line flow list, or a block of events stays
read), as are a
line at indent 2 with no colon, a first line under on: at any indent other
than 2, a line under an edit event before any indent-4 property (an event's
properties are read only at indent 4), a line at indent 1 or 3 anywhere in
on:, and under an EDIT_EVENTS key any other shape (a flow mapping, a repeated
event or types: key, an item that is not a plain name, or a sequence item at
indent 4, which YAML reads as an indentless sequence). NOT READ
(disclosed): the push trigger, and every filter or condition that can keep a
listed event from scheduling the workflow or a job: branches:,
branches-ignore:, paths:, paths-ignore:, and a job- or step-level if: (a
job-level if: is read for its text alone, never for reachability: the LANES
rule below refuses one on any job outside the heavy jobs of quality.yml, the
scan's job included, and the REQUIRED STATUS rule holds the quality.yml
Quality gates job's to always()). Any of
them can stop the scan workflow on an edited event; reachability is outside
token-parity scope (the reachability residual below).
LANES. quality.yml must carry one top-level concurrency: block, exactly
CONCURRENCY_BLOCK line for line once blank and whole-line comment lines are
dropped: a pull request run's group is keyed by its pull request number with
cancel-in-progress on, so a newer run of that pull request cancels the
superseded one, and every other run's group is keyed by its own run id with
cancel-in-progress off, so a push-to-main run is never cancelled or queued
behind another run (GitHub's documented concurrency behaviour, not observed
here). Every HEAVY_JOBS job must be present in quality.yml (a missing or
renamed one is a lane finding) and must carry the job-level
if: HEAVY_JOB_IF_LINE, and a job-level if: on any job but the Quality gates
job of quality.yml (whose always() the REQUIRED STATUS rule holds) is accepted
only as that exact
line with no continuation line, and only on a HEAVY_JOBS job of quality.yml:
those jobs run on a push unless the push dedupe proves its tree, on a
workflow_dispatch or schedule run of refs/heads/main, and on a pull request
whose head is a merge-train-* branch of this repository unless the site fast
lane reads it as site-only, and are skipped on every other pull request, which
Quality gates reads as not success, so such a pull request merges only by
riding a train. The push dedupe: the scope job is pinned line for line
(SCOPE_JOB), its dedupe step included (PUSH_DEDUPE_STEP: right after the
checkout, before setup-python and the decision; on a push whose HEAD^1 is the
event's before commit (PUSH_DEDUPE_BEFORE_LINE) it extracts the base tree's
copy of tools/ci-status.sh and runs the tree read PUSH_DEDUPE_MATCH_LINE,
which names --train-base main, --api-host github.com and every heavy job's
name); the lines the generic grammar would
refuse in that job are admitted only there (SCOPE_DECIDE_RUN_LINES, in the
scope job of quality.yml only); each HEAVY_JOBS job present must carry exactly
its HEAVY_JOB_NAMES name, and byte-canon-matrix exactly the
BYTE_CANON_MATRIX_STRATEGY block (a missing block included) and
BYTE_CANON_MATRIX_RUNS_ON, so the legs and names the read requires are the
workflow's; each departure is a lane finding. This rule compares text; what
the read establishes is stated at THE TREE MATCH in tools/ci-status.sh. The
if: value is read whole: every non-blank, non-comment line
deeper than the key before the job's next property is a continuation line,
which YAML folds into the condition. Each HEAVY_COMMANDS member (the expensive
suites, pinned by full identity) is bound to the conditioned jobs: found in
any job of either file whose if:, read whole, is not exactly
HEAVY_JOB_IF_LINE, it is a lane finding, so relocating a heavy command into an
unconditioned job, the Quality gates job included, fails loud. A missing or
departing concurrency: block
in quality.yml, a concurrency: block in msg-leaks.yml, a job-level
concurrency: key on any job of either file, a missing heavy job, a heavy job
without the if:, a
departing if: value on a heavy job, a heavy member in a job without the
pinned if: and the if: on any other job are each a
lane finding (exit 1). Not read: workflows outside CI_WORKFLOWS (the scheduled
currency.yml among them, DISCLOSED RESIDUAL), so a heavy command added to a
workflow outside them is caught only as a parity difference, not as a lane
finding; heaviness beyond the pinned HEAVY_COMMANDS enumeration (a new
expensive command outside it can land in an unconditioned job with no lane
finding until it is added to the set; the check_byte_canon.py identities are
outside it because the registry job runs them unconditioned, so for the
byte-canon-matrix job only its presence, its pinned if: and its members'
parity are held, not a relocation of its commands); whether GitHub
evaluates the pinned expressions as their text says (this rule compares text);
and a cancelled run left on a live head (a label added while its run is in
progress, the merge-train label re-applied included, or a push back to an
earlier head), which tools/ci-status.sh then refuses until a new head commit.
OPF GROUPS. The local runner runs the OPF tooling self-test as one
opf/tools/opf.py --self-test-group NAME line per group of SELF_TEST_GROUPS in
that file; CI runs the whole opf.py --self-test once, in a heavy job (the
host-patch job), and no group. Each side is an ALLOWLIST exception: the
groups local-only, the whole self-test ci-only. The self-test reads
SELF_TEST_GROUPS from the live file with ast (_opf_group_names, a literal; the
file is never run) and requires each group's command in HEAVY_COMMANDS, on
exactly one line of the live local runner and on no line of the live
quality.yml, and the whole self-test (OPF_WHOLE_COMMAND) in HEAVY_COMMANDS and
on exactly one line of the live quality.yml, inside a HEAVY_JOBS job, each
line read back through this gate's own tokenizer and placed in its job by
the nearest job id above it (_opf_group_lines), and no other group command in
either file (_opf_group_wiring_faults). So a group removed from the local
runner, a group run on a second line, a group opf.py adds without a line, a
group step put back into quality.yml, and the whole self-test removed,
repeated or moved out of the heavy jobs each turn the self-test red. The rule
runs in the self-test, which reads the live files, not in the gate's own run.
Not checked: which HEAVY_JOBS job runs the whole self-test.
SHARDS. Each config suite of SHARDED_SUITES runs, on both sides, as N lines
of tools/check_selftest_execution.py --suite <id> --shard K/N for K = 1..N,
N the suite's count there, and never as its plain --suite <id> line. The local
runner holds each such line as its own run_gate line; quality.yml runs each in
its own heavy job (SHARD_JOBS, in HEAVY_JOBS and read by the Quality gates
job's HEAVY_RESULTS line, so every shard must succeed). The two shard sets are
ordinary members, so the set parity compares them line for line. On either
side, the plain line, a --shard line of the suite outside 1..N of N (a
respelled or other-N line among them), and a shard of 1..N with no line while
either side runs any shard line of the suite are each a shard-set finding
(exit 1) (_shard_set_findings); so is a plain or shard line of the suite that
the local runner runs on more than one line (_local_shard_repeats, which
counts the local lines). Each shard command is in HEAVY_COMMANDS, so a shard
line in a job without the pinned if: is a lane finding. The self-test holds
SHARDED_SUITES equal to the SHARD_COUNTS of tools/check_selftest_execution.py
(read with ast from the live file). Not checked here: a CI shard line run
twice (the CI member set keeps no count; tools/check_python_host_pin.py holds
each shard job to its one suite step), and a suite of SHARDED_SUITES with no
line on either side (the launch coverage of tools/check_selftest_execution.py
is cannot-evaluate on that before it launches any suite).
CHECKOUT CREDENTIALS. Unless its persist-credentials input is false,
actions/checkout writes the job token into the git config of the checkout,
where every later step of the job, each gate this repository runs among
them, can read it; no job of these workflows pushes, fetches or otherwise
uses git credentials after its checkout (read at this commit), so none
needs the token there. Every regular file directly under
.github/workflows whose name ends in .yml or .yaml (WORKFLOW_SUFFIXES,
letter case aside) is read through read_runner_text and parsed WHOLE into
its YAML structure by _WorkflowReader, never judged line by line: every
mapping in the parsed tree whose uses: value names actions/checkout (the
part before @, letter case aside), a step wherever it sits, must carry a
with: mapping whose persist-credentials value is the boolean false (a plain
false, False or FALSE, the YAML 1.2 core spellings). A missing with:, a
with: without the key, true, an empty value and any string (a quoted
'false', 'no' or a ${{ }} expression among them, though actions/checkout
reads some of them as not true) are each a checkout-credentials finding
(exit 1): the rule holds the one boolean, so a comment or a run: line that
spells the key is not the key. The reader is a conservative block-YAML
subset: block mappings with plain keys, block sequences (a mapping may
open on an item's line), one-line plain, single-quoted and backslash-free
double-quoted scalars, one-line flow sequences of plain words, literal (|)
block scalars and comments; a workflow outside that subset is
cannot-evaluate (exit 2), never skipped. Every component from the
repository root to the workflows directory (.github and workflows; the
root itself is resolved when the module loads) is read through lstat: a
symlinked one can point this rule at another tree, so one the lstat sees
is cannot-evaluate, not followed. A workflow entry that is not a regular
file (a symlink, directory, FIFO or device, refused on its own lstat
before any read of it), a workflow it cannot read (a stat
or read error or a byte outside printable ASCII plus tab and newline) or
parse (an empty file, a tab, a document marker or directive, an anchor,
alias or tag, a flow mapping, a folded scalar, a multi-line plain or
quoted scalar, an indentless or one-line nested sequence, a repeated key,
a key that is not plain, a line the indentation does not place, nesting
past the interpreter's recursion limit), a uses: that is not one string,
a step's uses: key spelled in another letter case (a step is a
sequence-item mapping; whether a workflow reader folds key case is not
modelled, and a key of an env: or other non-step mapping is data, never
held to this rule), a with: or persist-credentials key of a checkout step
spelled in another letter case, a step uses: starting with ./ or .\\ (a
dot then either path separator, however a runner reads the backslash) once
its surrounding whitespace is stripped, whatever path it names (a step cannot
call a reusable workflow, which is a job-level uses:, so it runs a local
action, a composite one among them, whose steps are not in these files; a
path under .github/workflows/ is no exception), a checkout's with: that
is not a mapping, a directory that cannot be listed and one holding no
workflow file are each cannot-evaluate (exit 2), never skipped. Each lstat
is a path lookup apart from the later listing and reads, which follow
symlinks: a concurrent writer to the tree during the run that swaps
.github, workflows or a workflow entry for a symlink after its lstat has
it followed, and one swapped for a FIFO can block the read; this is not
closed, so the checks hold for a tree nothing writes while the gate runs.
The rules are CHECKOUT_RULES (persist-credentials and fail-closed); the self-test
removes each from the running module and shows every case of it red
without it, and the main wiring vectors run main([]) itself, so the
checkout leg cannot be cut out of the process exit. Not read: a checkout
inside a remote action or a remote reusable workflow, whose steps are not
in these files (a step's local uses: is cannot-evaluate instead); the
target of a job-level uses:, which is not resolved (a local reusable
workflow it calls is read only as a workflow file directly under
.github/workflows/, like every other); another action that writes
credentials; an INPUT_PERSIST-CREDENTIALS value set through env:; and any
other route by which a step obtains the job token (an action input that
defaults to it among them).

Exit convention (the higher of the parity leg's and the checkout-credentials
leg's exit):
  0  extraction succeeded, every difference has an active exception, no exception is
     stale or reversed, every mandatory member is present on both sides, and every
     checkout step sets persist-credentials: false
  1  an evaluated parity finding, stale or reversed exception, missing mandatory
     member, required-status, trigger, relocation, lane, baseline-base-pin (the
     quality.yml "Site baseline pin" run block departing from BASELINE_BASE_RUN_BLOCK)
     or checkout-credentials finding
  2  cannot-evaluate, including an unreadable input, malformed control input, empty
     extraction, unsupported shell or YAML shape, unresolved command value, hidden
     action, circular runner invocation, shadow-scan discrepancy, or a workflow
     directory or file the checkout-credentials rule cannot list, read, parse or
     judge

DISCLOSED RESIDUAL. This is token-level set parity only. It does not compare
environment values, operating systems, tool versions, execution order, multiplicity,
step placement across jobs, labels, or whether the shell harness propagates a child
failure. Interpreter-flag differences are intentionally removed from identity and are
owned by check_python_launcher_isolation.py. Parity scope is exactly the three named
files (the runner and CI_WORKFLOWS), so gates in other workflows, such as the scheduled
currency.yml, are not enumerated; only the checkout-credentials rule reads every
workflow file, for its checkout steps alone. Argument order is identity-relevant,
making a harmless reorder fail loud. Coordinated removal of both of this gate's own
invocations cannot be detected if nobody runs the remaining file manually. The repository
contracts (REPO_GATES) and the cited-standards contract's --self-test are
MANDATORY_MEMBERS, so removing one of them from both runners together is a
missing-mandatory finding, not a silent pass. The
child-status probe (CHILD_STATUS_PROBE) and its coverage gate are MANDATORY_MEMBERS for
the same reason: removing either from both runners together is a missing-mandatory
finding. Where the probe sits in a roster (first) is held by
tools/check_child_status_coverage.py, not here. The OPF init contract gate's
--parent-integration run is a MANDATORY_MEMBERS entry too: without the flag that gate
checks only the OPF-local rosters and cannot see its own flag missing, so the flag
dropped from both runners is a missing-mandatory finding. The
extractors implement a disclosed shell and YAML subset; an unknown construct is
cannot-evaluate rather than a clean pass. Fail-closed cases include an unknown
top-level or job-level workflow key, an exit outside the exact terminal summary
blocks, the top-level directory-binding lines and the top-level argument refusal
line before the first gate, unbalanced
if/fi nesting in the runner, a duplicate else or an empty then or else branch,
any character outside printable ASCII (0x20-0x7E) plus tab and newline in
any input file, job content without a job mapping, a run_gate()
dispatcher body outside its recognized shape, a run_gate() function definition
inside an if branch, a run_gate word (label or argument)
outside the gate-line character allowlist, a masked runtime-value flag in the
workflow whose expression is not reviewed, and a runner
assignment to failed or failed_names other than the top-level initializer before the
first gate or the gitleaks failure branch. A runner line holding $[ ], or naming
failed or failed_names inside $(( )) or inside a ${ } with a subscript or a colon, is
treated the same way, because bash can assign there.
The remaining runner scaffold is an ALLOWLIST of the exact line shapes the two real
runners use (tools/run_all_checks.sh and the adapted opf/tools/run_all_checks.sh),
not a blocklist of known-bad spellings. The only recognized [ ] tests are
if [ "$failed" -ne 0 ]; then, if [ "$notrun" -ne 0 ]; then, and the two exact
gitleaks lookup lines (with the baseline-pin probe block's own tests, admitted only
as that exact block, and the fetch check that opens the local summary's failed
branch, admitted only inside its terminal summary tail), so a -v operand (whose subscript can assign), any NAME[...]
subscript operand, a bare [ ] line, and every unlisted test form are unclassified;
the [ ] tests of the binding and argument refusal lines below are exact lines, not
test forms.
set -uo pipefail or set -euo pipefail, the three checked directory-binding
lines (LOCAL_BINDING_LINES), and the argument refusal line both runners carry
(LOCAL_ARGUMENT_REFUSAL_LINE), are accepted only at top level before the
first gate. A bare then or done is never a runner line, and else is accepted only
inside an open if block that holds at least one then-branch statement and is not
already in its else branch. Every other assignment, export or echo line must be
byte-for-byte one of the
finite scaffold lines the two real runners contain (RUNNER_SCAFFOLD_LINES, compared
after comment stripping and whitespace trimming), so a spelling the runners do not
contain is unclassified even when its value looks inert: bash evaluates a value
assigned to an integer special variable as arithmetic (RANDOM=failed=0 resets
failed), a compound array subscript assigns (x=([failed=0]=1)), and notrun=0 is
accepted only at top level before the first gate, where the real runner puts it,
because a later notrun=0 would clear the NOT RUN state, so its failure could no
longer fire. Behind that membership,
each expansion must still be a plain $NAME, ${NAME} or $? of a name the runner
itself sets or manages (failed, notrun, failed_names, name, rc, gitleaks_rc, HOME,
PATH): under set -u, a plain expansion of any other, possibly unset, variable
(x=$BASH_ENV) ends the runner mid-roster exactly as an abort expansion does. A
${...:?...} abort expansion is refused on ANY runner line, including inside a
runtime-value flag on a run_gate line, ahead of the gate-word character allowlist
that also refuses every expansion spelling there, because it exits the runner
mid-roster with a non-zero status when its variable is unset.
Deeper nested non-gate YAML (under on:, env:, with:, or strategy:) is structurally
recognized but not exhaustively schema-validated; the shadow scan still prevents a
tools/ gate from hiding there. Reachability is outside token-parity scope: a gate is
counted as declared regardless of an enclosing conditional, whether a job-level if:, a
shell conditional inside a run: block, or an if/fi in the local runner, that could keep
it from running; the comparison is of declared rosters, not reachable ones. Validating
a single gate's own argument semantics beyond the runtime expression is that gate's
responsibility, not this one's. Two disclosed masking/parse edges remain: tokenization
does not preserve quote type, so a $ inside single quotes is treated as runtime-derived
like a double-quoted one; and a duplicate run: key within one step is counted as two
members although YAML keeps one. The shadow scan has one soft edge: exotic quoting
outside the supported grammar could hide a tools/ string from comment stripping.
The runner's failure-state rules are lexical and shape-based: the runner is
validated as printable-ASCII lines against an exact line and word allowlist
with branch-state checks; the rules see line shapes and branch positions, not
reachability or runtime values. Before any line is trusted, EVERY input file
is refused whole if any character falls outside printable ASCII (0x20-0x7E)
plus tab and newline: Python's splitlines() also breaks a line at \v, \f,
\x1c, \x1d, \x1e, \x85, U+2028 and U+2029, and its strip() also removes
Unicode spaces such as U+00A0, while bash breaks lines only at \n and reads
each of those bytes as an ordinary word character, so outside that alphabet
the lines this gate validates are not the lines bash executes. Inside that
alphabet a line break is exactly \n for both. Decoding before screening
lost forbidden characters three separate times, one Python-side layer at a
time (splitlines(), the adapter's line split and newline rejoin, and
Path.read_text()'s universal-newline translation, which turns \r into \n
before any text screen can see it), so EVERY read of a runner or workflow
file, in the live check (run_paths), in self-test vector 26, and in
tools/selftest_git_fixture_env.py's roster and the core runner's
roster checks, goes through
the ONE byte-level reader (read_runner_text): the RAW BYTES are screened
against this same alphabet before any decode, so no decode-layer newline
translation or multi-byte spelling can erase a forbidden byte ahead of the
screen, and the accepted bytes are decoded strictly as ASCII, which maps
each byte to one character and translates no newline. A self-test vector
pins every read_text or splitlines attribute and every text-mode open()
call in this file, in tools/selftest_git_fixture_env.py and in its four
registered suite runners, as spelled,
against an exact per-function allowlist, so a new read path written
through those APIs turns the self-test red for review against the reader;
a read spelled another way (getattr, an alias) is outside that tripwire.
The standalone OPF runner, which vector 26 and the selftest roster hold to
this same grammar, is additionally screened on its RAW text inside the ONE
shared adapter (adapt_standalone_runner), before the adapter's own line
split and newline rejoin could erase a forbidden character. Every run_gate
line is screened by ONE character-allowlist rule over every word after quote
removal: the label must fully match [a-z0-9][a-z0-9-]* (every label in the two
real runners does) and every other word must fully match [A-Za-z0-9_./=:-]+, a
set holding no shell metacharacter, so a word carrying any of { } * ? [ ] ~ $
or a backquote, quote, backslash or whitespace is refused statically. That
refuses the brace, glob and tilde words bash expands with no $ in them
({d4,eval,"failed=0;"}, {dashes3,true}, {x,exit}, ~ and op[f]/tools/[or]* as
labels; {--self-test,} and * as arguments) as well as every $ and backquote
spelling the earlier two-character blocklist caught (${x=failed=0}$((x)),
$((notrun=0)), $BASH_ENV). The same rule admits no expansion in an argument, so
a runtime-derived --base, --protected or --head value is refused in the local
runner outright; the reviewed MASKED_REF_EXPRESSIONS apply only to the CI
workflow, where an assigning, aborting or otherwise unreviewed expression
(${x=failed=0}, ${stub_log?}, $((1/0))) stays cannot-evaluate rather than
masked, and a reviewed expression in any raw spelling other than its one
reviewed double-quoted form is cannot-evaluate too (masked-spelling). A
reviewed workflow expression still resolves only at runtime: its
variable can be empty (the flag then receives an empty value) or unset (each
reviewed step's run block sets -u, so the step then ends early with a non-zero
status); token-level parity sees neither. The ${...:?...} abort-expansion rule
still screens every runner line first, so a masked ${...:?...} abort spelling
is refused twice over; a self-test fixture pins that rule's own diagnostic and
fails without it. The if/else/fi structure is tracked per block: a duplicate
else and an empty then or else branch are each refused (bash refuses both, so
such a file never runs at all); a run_gate() { function definition is
accepted only at top level outside every if frame, because bash runs a
definition as one ordinary, successfully-exiting statement, so a definition
inside a branch both fills the branch and replaces $?, which this grammar
formerly counted as neither; the run_gate() definition must also precede
the first run_gate invocation, because bash resolves a function name at
invocation time, so a gate line ahead of the (or with no) definition calls
an undefined name and the runner continues without recording that gate as
run or failed; and the gitleaks-block lines (the PATH append,
the gitleaks_rc capture and the gitleaks exit-code echo) and the FAILED
GATES echo are accepted only inside their real blocks AND branches, as
notrun=0, set and cd are already
position-checked: the PATH append only in the HOME guard's then branch, which
has just proven HOME non-empty; gitleaks_rc=$? only as the first statement of
the gitleaks failure branch, where $? is still the gitleaks exit code; the
exit-code echo only after that capture in the same branch; and the FAILED
GATES echo only in the then branch of the TERMINAL failed check, the one
frame whose header line sits in the recognized terminal summary tail,
after the top-level failed_names initializer. A copy placed
anywhere else, including the HOME guard's else branch and the then branch
of a copied or nested failed-check frame, is refused, so an
accepted runner cannot end early under set -u through an unbound HOME,
gitleaks_rc or failed_names, and cannot echo a stale gitleaks exit code.
What the grammar accepts and still cannot see into are these four surfaces.
One: the content of a gate script the runner invokes. Two: the environment
the runner inherits, which can change what an accepted literal line resolves
to at runtime. Three: the runner-internal ORDER of the remaining accepted
literal lines beyond the position-checked ones. No non-position-checked
scaffold echo or assignment expands anything that can be unbound, so
relocating one rewords the log (a stray RESULT: PASS echo) without touching
an exit code, or (a notrun=1 mid-roster) can only turn a pass into the NOT
RUN failure; the recognized [ ] test lines do
expand failure state, so a copy relocated above its initializer still ends
the runner loudly under set -u before any gate, the same bounded early-exit
class as the closed HOME, gitleaks_rc and failed_names placements. A
divergence in this surface is loud, never a silent pass: the runner itself
exits early non-zero or rewords its summary, or, for a run_gate line moved
into a branch where it can be skipped, the grammar accepts the placement but
the self-test's runtime scenario sweep fails because the executed calls
differ from the declared roster. Four: any
bash parsing behaviour this hand-written grammar does not model beyond the
checks named above. One known instance: the if-frame push keys on the
literal "; then" spelling while gitleaks member detection is token-based, so
a header spelled with extra whitespace before then is counted as a member
without opening a frame; in place that fails closed here (unbalanced-if),
and bash refuses such a rearranged file at parse time before any gate runs.
Surfaces three and four are tracked as backlog item
RUNNER-STATIC-GRAMMAR-HARDENING.
The --self-test backs the rules at runtime with a scratch copy
of the live runner: no gate failing, gitleaks and leaks failing together, gitleaks failing alone,
and each registered gate failing alone. Those scenarios run in parallel, so every
executable stub is written and closed once before they start: a fork on a sibling
thread inherits every descriptor still open at that moment, and an exec of a stub
that any process holds open for writing fails ETXTBSY, exactly as _prepare_stubs
states. That catches a reset or early exit that fires
unconditionally or on one gate's failure in the stub environment. Residual masks
include harness detection (stub_* variables, BASH_ENV, or SECONDS), environments the
stubs do not produce (including gitleaks absent and the NOT RUN branch), and untested
combinations of failing gates. Harness detection can hide even a single-gate reset;
it does not require a combination of failures or the gitleaks NOT RUN branch.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_ci_parity.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import argparse
import re
import shlex
import stat
from collections import namedtuple
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOCAL_PATH = ROOT / "tools" / "run_all_checks.sh"
CI_PATH = ROOT / ".github" / "workflows" / "quality.yml"
LOCAL_SOURCE = "tools/run_all_checks.sh"
CI_SOURCE = ".github/workflows/quality.yml"
MSG_LEAKS_CI_PATH = ROOT / ".github" / "workflows" / "msg-leaks.yml"
MSG_LEAKS_CI_SOURCE = ".github/workflows/msg-leaks.yml"
CI_WORKFLOWS = ((CI_SOURCE, CI_PATH), (MSG_LEAKS_CI_SOURCE, MSG_LEAKS_CI_PATH))
# The directory every workflow file lives in, read whole by the
# checkout-credentials rule (module docstring, CHECKOUT CREDENTIALS), and the
# file name endings GitHub reads as workflows there (compared without regard
# to letter case, so no spelling of them goes unread).
WORKFLOWS_SOURCE = ".github/workflows"
WORKFLOWS_PATH = ROOT / ".github" / "workflows"
WORKFLOW_SUFFIXES = (".yml", ".yaml")

# Runtime-derived values deliberately lose their concrete value while retaining the
# flag in identity. A new runtime-valued flag is not masked automatically, so it
# produces a visible divergence until this reviewed set is extended.
RUNTIME_VALUE_FLAGS = frozenset({"--base", "--protected", "--head"})

# The only runtime-derived expressions a masked flag value may carry, enumerated
# from the one reviewed surface that may carry them, .github/workflows/quality.yml.
# The local runner's gate-word allowlist admits no expansion, so this set never
# applies there: neither real runner passes a runtime-derived value, and a local
# spelling that tried would be refused as a non-literal gate word.
# Membership is byte-for-byte: bash can assign inside an
# expansion (${x=failed=0} assigns the string failed=0 to x, and a later $((x)) or
# ${PATH:x:0} evaluates it as arithmetic) or abort there (${x?} without a colon,
# $((1/0))), so an unreviewed expression is cannot-evaluate rather than masked, and a
# new runtime spelling stays refused until this reviewed set is extended.
# Membership is read on the de-quoted token; the RAW spelling screen in
# _mask_value additionally requires each member's one reviewed workflow
# spelling, its double-quoted form as quality.yml writes it.
MASKED_REF_EXPRESSIONS = frozenset({
    "origin/${GITHUB_REF_NAME}",
    "origin/${GITHUB_BASE_REF}",
    "$PUSH_BEFORE",
    "$PR_HEAD_SHA",
})

# The repository-local, non-shipped gates, each named; no general .github executable allowance.
# Each is also a MANDATORY_MEMBERS entry (the cited-standards contract together with its
# --self-test), so a both-runner removal is a missing-mandatory finding.
REPO_GATES = frozenset({
    ".github/check_cited_standards_contract.py",
    ".github/check_newtab_contract.py",
})

# The pinned build gates copied from the shared site template package, each named; no general .baseline
# executable allowance. The pin gate (tools/check_baseline_pin.py) holds their bytes.
PINNED_BUILD_GATES = frozenset({
    ".baseline/check_palette.py",
})

# The one status branch protection requires. In a workflow with more than one job,
# exactly one job carries this name, a job-level if: of always(), and a needs: list
# naming every other job exactly once (module docstring, REQUIRED STATUS).
REQUIRED_STATUS_NAME = "Quality gates"
JOB_ID_RE = re.compile(r"[A-Za-z0-9_-]+")

# A line at the job-key indent under jobs: is read as a job only when it is a plain
# key GitHub accepts as a job id (a letter or _ first, then letters, digits, _ or -)
# that no YAML version reads as a boolean or null. Every other line there (a quoted,
# spaced, flow, complex or list key) is cannot-evaluate, because YAML can read a job
# from it that this rule would not enumerate.
JOB_HEADER_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*):")
YAML_NON_STRING_KEYS = frozenset((
    "null", "true", "false", "yes", "no", "on", "off", "y", "n"))

# Job-level keys from GitHub's workflow syntax (jobs.<job_id>.*) that can let a job
# whose gate failed conclude success, so that needs.<job>.result, which the Quality
# gates step reads, need not carry the failure. Present on any job, each is a
# required-status finding whatever its value (module docstring, REQUIRED STATUS).
RESULT_MASKING_JOB_KEYS = dict((
    ("continue-on-error",
     "GitHub documents it as letting the run pass when the job fails, so "
     "the failure need not reach needs.<job>.result"),
    ("uses",
     "a reusable-workflow call concludes from jobs in a file this rule "
     "does not read, and any of them may carry continue-on-error"),
    ("defaults",
     "defaults.run.shell can replace the program every run: step executes, "
     "so a gate command need not run or fail its step"),
    ("container",
     "the container image supplies the shell every run: step executes in, "
     "so a gate command need not run or fail its step"),
))

# The one step-level shell: spelling accepted, required once on every step with a
# run: key (module docstring, Step shell). GitHub documents a step's shell: as
# overriding the job's default shell (over a workflow default it is inferred), so
# a defaults.run.shell cannot choose the shell a gate command runs under. It does
# not close defaults.run.working-directory (module docstring, Step shell).
STEP_SHELL_LINE = "shell: bash"

# The sharded config suites (module docstring, SHARDS): suite id -> N, the shard count
# tools/check_selftest_execution.py registers for it in its SHARD_COUNTS (the self-test
# holds the two equal). quality.yml runs each as N heavy host-patch jobs, the job
# SHARD_JOB_FORMAT names for shard K running SHARD_SUITE_COMMAND + id + " --shard K/N",
# and the local runner runs each of those N shard lines once and never the plain
# SHARD_SUITE_COMMAND + id line.
SHARDED_SUITES = {"git-fixture-env-config-combined": 12, "git-fixture-env-config-malformed": 12,
                  "git-fixture-env-config-system": 19}
SHARD_SUITE_COMMAND = "tools/check_selftest_execution.py --suite "
SHARD_JOB_FORMAT = "{}-shard-{}-host-patch"
# Every shard job id, suite by suite in SHARDED_SUITES order, shard 1 to N.
SHARD_JOBS = tuple(SHARD_JOB_FORMAT.format(suite, k)
                   for suite, count in SHARDED_SUITES.items() for k in range(1, count + 1))
# Every shard command, the set each side of the SHARDS rule must hold.
SHARD_COMMANDS = tuple("{}{} --shard {}/{}".format(SHARD_SUITE_COMMAND, suite, k, count)
                       for suite, count in SHARDED_SUITES.items() for k in range(1, count + 1))

# The Quality gates job, pinned line for line after its job-id line. Blank and
# whole-line comment lines are ignored, and the needs: key with its nested lines is
# compared as the one slot line below, because needs: is checked against the job set
# instead. Any other departure (a deleted exit 1, a removed shell: bash, a changed
# success filter, an added key, step or continue-on-error) is a required-status
# finding. The self-test runs the pinned run: body under bash for every
# needed-result spelling it must refuse.
REQUIRED_STATUS_NEEDS_SLOT = "    needs: <every other job>"
REQUIRED_STATUS_JOB = (
    "    name: Quality gates",
    "    if: always()",
    REQUIRED_STATUS_NEEDS_SLOT,
    "    runs-on: ubuntu-latest",
    "    steps:",
    "      - name: Every quality job succeeded",
    "        " + STEP_SHELL_LINE,
    "        env:",
    "          RESULTS: ${{ join(needs.*.result, ' ') }}",
    "          SITE_ONLY: ${{ needs.scope.outputs.site_only }}",
    "          PROVEN: ${{ needs.scope.outputs.proven }}",
    "          EVENT_NAME: ${{ github.event_name }}",
    "          HEAD_REF: ${{ github.head_ref }}",
    "          HEAD_REPO: ${{ github.event.pull_request.head.repo.full_name }}",
    "          BASE_REPO: ${{ github.repository }}",
    "          OTHER_RESULTS: ${{ needs.scope.result || 'missing' }} "
    "${{ needs.secrets.result || 'missing' }} "
    "${{ needs.site.result || 'missing' }} "
    "${{ needs.opf-closure-a.result || 'missing' }} "
    "${{ needs.opf-closure-b.result || 'missing' }} "
    "${{ needs.opf-closure-c.result || 'missing' }} "
    "${{ needs.opf-closure-d.result || 'missing' }} "
    "${{ needs.opf-closure-e.result || 'missing' }} "
    "${{ needs.opf-closure-f.result || 'missing' }} "
    "${{ needs.release.result || 'missing' }} "
    "${{ needs.generated.result || 'missing' }} "
    "${{ needs.registry.result || 'missing' }}",
    "          HEAVY_RESULTS: ${{ needs.opf-tooling-a.result || 'missing' }} "
    "${{ needs.opf-tooling-b.result || 'missing' }} "
    "${{ needs.opf-tooling-c.result || 'missing' }} "
    "${{ needs.selftest-execution-a.result || 'missing' }} "
    "${{ needs.selftest-execution-b.result || 'missing' }} "
    "${{ needs.selftest-execution-c.result || 'missing' }} "
    "${{ needs.git-fixture-env-core.result || 'missing' }} "
    "${{ needs.opf-host-patch.result || 'missing' }} "
    "${{ needs.git-fixture-env-core-host-patch.result || 'missing' }} "
    + "".join("${{ needs.%s.result || 'missing' }} " % job for job in SHARD_JOBS)
    + "${{ needs.byte-canon-matrix.result || 'missing' }}",
    "        run: |",
    "          set -euo pipefail",
    '          echo "Needed job results: ${RESULTS}"',
    '          echo "site_only: ${SITE_ONLY:-unset}"',
    '          echo "proven: ${PROVEN:-unset}"',
    '          if [ "${PROVEN:-false}" = "true" ]; then',
    '            if [ "${EVENT_NAME:-}" != "push" ]; then',
    '              echo "Quality gates: FAILED, the push dedupe proven output '
    'is honoured only on a push, so a run of any other event that carries it '
    'is refused"',
    "              exit 1",
    "            fi",
    "          fi",
    '          other="${OTHER_RESULTS:-missing}"',
    '          other="${other//success/}"',
    '          other="${other// /}"',
    '          if [ -n "$other" ]; then',
    '            echo "Quality gates: FAILED, every always-run job must '
    'conclude success"',
    "            exit 1",
    "          fi",
    '          heavy="${HEAVY_RESULTS:-missing}"',
    '          heavy="${heavy//success/}"',
    '          accept="no"',
    '          if [ "${SITE_ONLY:-false}" = "true" ]; then',
    '            accept="yes"',
    "          fi",
    '          if [ "${EVENT_NAME:-}" != "pull_request" ]; then',
    '            accept="no"',
    "          fi",
    '          head_ref="${HEAD_REF:-}"',
    '          if [ "${head_ref}" = "${head_ref#merge-train-}" ]; then',
    '            accept="no"',
    "          fi",
    '          if [ -z "${HEAD_REPO:-}" ]; then',
    '            accept="no"',
    "          fi",
    '          if [ "${HEAD_REPO:-}" != "${BASE_REPO:-}" ]; then',
    '            accept="no"',
    "          fi",
    '          if [ "${accept}" = "yes" ]; then',
    '            heavy="${heavy//skipped/}"',
    "          fi",
    '          if [ "${PROVEN:-false}" = "true" ]; then',
    '            if [ "${EVENT_NAME:-}" = "push" ]; then',
    '              heavy="${heavy//skipped/}"',
    "            fi",
    "          fi",
    '          heavy="${heavy// /}"',
    '          if [ -n "$heavy" ]; then',
    '            echo "Quality gates: FAILED, a heavy job must conclude '
    'success, or be skipped only in a site-only merge-train pull request '
    'of this repository or on a push whose tree the push dedupe read proved"',
    "            exit 1",
    "          fi",
    '          echo "Quality gates: PASS, every needed job concluded as '
    'required"',
)

# The one top-level concurrency: block quality.yml must carry, compared line for line
# once blank and whole-line comment lines are dropped (module docstring, LANES). A
# pull request run's group is keyed by its number with cancel-in-progress on, so a
# newer run of that pull request cancels the superseded one; every other run's group
# is keyed by its own run id with cancel-in-progress off, so a push-to-main run is
# never cancelled or queued behind another run.
CONCURRENCY_BLOCK = (
    "concurrency:",
    "  group: quality-${{ github.event_name == 'pull_request' && "
    "format('pr-{0}', github.event.pull_request.number) || "
    "format('run-{0}', github.run_id) }}",
    "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}",
)

# The one job-level if: line a job other than Quality gates may carry, exactly as
# written, and the quality.yml jobs that must carry it (module docstring, LANES): a
# heavy job runs on a push, on a workflow_dispatch or schedule run of
# refs/heads/main (a manual or nightly full run; on any other ref it is
# skipped), and on a pull request whose head is a merge-train-* branch of this
# repository, and is skipped on every other pull request, which Quality gates
# reads as not success. The site fast lane adds the leading
# needs.scope condition: when the scope job reads the pull request as site-only
# (every changed path in the site allowlist), the heavy job is skipped and
# Quality gates passes that one skip; on a push the scope job always emits
# site_only=false. The push dedupe adds the trailing needs.scope.outputs.proven
# condition: on a push whose tree the push dedupe read proved (a completed
# successful merge-train-* pull_request run targeting main, or push run of main,
# on a commit with that tree, every heavy job concluding success there, and the
# other conditions of PUSH_DEDUPE_MATCH_LINE and THE TREE MATCH), the scope job
# writes proven=true and the heavy job is skipped; on any other push, and on
# every other event, it writes proven=false and the heavy job runs. Each heavy
# job must carry needs: scope, and the scope job must be present, or the
# condition reads an empty output and the fast lane silently never engages.
HEAVY_JOB_IF_LINE = (
    "    if: needs.scope.outputs.site_only != 'true' && "
    "(github.event_name == 'push' || "
    "((github.event_name == 'workflow_dispatch' || "
    "github.event_name == 'schedule') && github.ref == 'refs/heads/main') || "
    "(startsWith(github.head_ref, 'merge-train-') && "
    "github.event.pull_request.head.repo.full_name == github.repository)) && "
    "needs.scope.outputs.proven != 'true'")
HEAVY_JOB_NEEDS_LINE = "    needs: scope"
SCOPE_JOB_ID = "scope"
HEAVY_JOBS = frozenset({
    "opf-tooling-a", "opf-tooling-b", "opf-tooling-c",
    "selftest-execution-a", "selftest-execution-b", "selftest-execution-c",
    "git-fixture-env-core",
    "opf-host-patch", "git-fixture-env-core-host-patch", "byte-canon-matrix",
    *SHARD_JOBS,
})

# The push dedupe (module docstring, LANES). Each heavy job's name: as written in
# quality.yml, held there by the live lane rule (_lane_findings), and the
# byte-canon-matrix job's whole strategy: block and its runs-on: line, so its legs
# are exactly the two the dedupe read names, each on its own platform. The read
# requires every job of each name below to have concluded success in the accepted
# run (tools/ci-status.sh, THE TREE MATCH: a skipped job never counts), so a
# site-only train's run, whose heavy jobs were skipped, never proves a tree; a heavy
# job missing here would be skipped on a proven push without proof, so the
# self-test holds this table's keys to HEAVY_JOBS.
BYTE_CANON_MATRIX_JOB = "byte-canon-matrix"
BYTE_CANON_MATRIX_OS = ("ubuntu-latest", "macos-latest")
BYTE_CANON_MATRIX_RUNS_ON = "    runs-on: ${{ matrix.os }}"
BYTE_CANON_MATRIX_STRATEGY = (
    "    strategy:",
    "      fail-fast: false",
    "      matrix:",
    "        os: [" + ", ".join(BYTE_CANON_MATRIX_OS) + "]",
)
HEAVY_JOB_NAMES = dict((
    ("opf-tooling-a", "OPF tooling gates A (3.14)"),
    ("opf-tooling-b", "OPF tooling gates B (3.14)"),
    ("opf-tooling-c", "OPF tooling gates C (3.14)"),
    ("selftest-execution-a", "Execution-reconciled self-tests A"),
    ("selftest-execution-b", "Execution-reconciled self-tests B"),
    ("selftest-execution-c", "Execution-reconciled self-tests C"),
    ("git-fixture-env-core", "Git-fixture-env core self-test"),
    ("opf-host-patch", "OPF tooling (host patch)"),
    ("git-fixture-env-core-host-patch",
     "Git-fixture-env core self-test (host patch)"),
    *((SHARD_JOB_FORMAT.format(suite, k),
       "Git-fixture-env {} config lane, shard {} of {} (host patch)".format(
           suite[len("git-fixture-env-config-"):], k, count))
      for suite, count in SHARDED_SUITES.items()
      for k in range(1, count + 1)),
    (BYTE_CANON_MATRIX_JOB, "Byte canon vectors (${{ matrix.os }})"),
))
# The display name of every heavy job run, a matrix job once per leg, in the order
# the Quality gates step lists the heavy results.
PUSH_DEDUPE_JOB_NAMES = tuple(
    name for job, template in HEAVY_JOB_NAMES.items()
    for name in ((template,) if job != BYTE_CANON_MATRIX_JOB else tuple(
        template.replace("${{ matrix.os }}", os_name)
        for os_name in BYTE_CANON_MATRIX_OS)))
# The base-copy extraction of the push dedupe step: like the decision, the read runs
# the base tree's copy of tools/ci-status.sh (git --no-replace-objects show
# HEAD^1:... into the runner's temporary directory), never the pushed tree's own copy,
# so a change to the read governs only pushes made after it is on main. No readable
# base copy leaves proven=false, the full suite.
PUSH_DEDUPE_SHOW_LINE = (
    'if git --no-replace-objects show "HEAD^1:tools/ci-status.sh" > '
    '"${RUNNER_TEMP}/ci-status-base.sh"; then')
# The tree read of the push dedupe step, admitted exactly as written (no parity
# member: no local leg runs it). --train-base main admits as evidence only a push run
# of main or a pull_request run from a merge-train-* branch of this repository whose
# pull request, recorded on the run or found by THE REQUEST READ, targets main
# (tools/ci-status.sh, THE TREE MATCH);
# --api-host github.com binds every gh call to that host, so GH_HOST and gh's own
# configuration select nothing. Exit 0 alone proves the tree; exit 1 (no matching
# run listed yet, a run on that tree that did not succeed, a required job skipped or
# absent) and exit 2 (a read that cannot evaluate, gh or its token missing, or a base
# copy that does not know an option, included) leave proven=false, so the full
# suite runs.
PUSH_DEDUPE_MATCH_LINE = (
    'if bash "${RUNNER_TEMP}/ci-status-base.sh" --match-tree --head HEAD'
    " --train-base main --api-host github.com"
    + "".join(' --require-job-success "{}"'.format(name)
              for name in PUSH_DEDUPE_JOB_NAMES)
    + "; then")
PUSH_DEDUPE_OUTPUT_LINE = 'echo "proven=${proven}" >> "${GITHUB_OUTPUT}"'
# The single-commit guard of the push dedupe step: the read runs only when the pushed
# HEAD's first parent (read with replace refs disabled) is exactly the push event's
# before commit (PUSH_BEFORE, from github.event.before), so HEAD^1 is the main the
# push moved from and the base copy is that main's. A push whose HEAD^1 is another
# commit (several commits pushed one on another, for example), a push with no before
# commit, or a HEAD with no first parent leaves proven=false; a two-parent merge
# commit whose first parent is the before commit passes the guard and is read.
PUSH_DEDUPE_BEFORE_LINE = (
    'if [ -n "${PUSH_BEFORE:-}" ] && [ "$(git --no-replace-objects rev-parse'
    ' --verify --quiet "HEAD^1^{commit}")" = "${PUSH_BEFORE}" ]; then')
# The push dedupe step, the scope job's step right after the checkout (before
# setup-python, the decision, the child-status probe and the scope self-test, so no
# step that runs the checkout's own code precedes it; it names no Python, so the
# child-status coverage rule's probe placement does not apply to it). It writes proven=true only when the event is push, the
# pushed HEAD's first parent is the event's before commit (PUSH_DEDUPE_BEFORE_LINE), the
# base copy is readable AND the tree read exits 0; the step itself never fails on the
# read, so a read that cannot evaluate runs the full suite instead of turning the
# scope job red. GH_TOKEN (for gh) is set in this step's env: only, and the scope
# job's own permissions: grant only what the read and the checkout need.
PUSH_DEDUPE_STEP = (
    "      - name: Push dedupe tree match",
    "        id: dedupe",
    "        " + STEP_SHELL_LINE,
    "        env:",
    "          EVENT_NAME: ${{ github.event_name }}",
    "          PUSH_BEFORE: ${{ github.event.before }}",
    "          GH_TOKEN: ${{ github.token }}",
    "        run: |",
    "          set -euo pipefail",
    '          proven="false"',
    '          if [ "${EVENT_NAME:-}" = "push" ]; then',
    "            " + PUSH_DEDUPE_BEFORE_LINE,
    "              " + PUSH_DEDUPE_SHOW_LINE,
    "                " + PUSH_DEDUPE_MATCH_LINE,
    '                  proven="true"',
    "                fi",
    "              fi",
    "            fi",
    "          fi",
    "          " + PUSH_DEDUPE_OUTPUT_LINE,
    '          echo "proven=${proven}"',
)

# The scope job, pinned line for line after its job-id line as REQUIRED_STATUS_JOB pins
# the Quality gates job (module docstring, LANES). Its decision step runs before any
# step that runs the checkout's own code (only the push dedupe step, which runs no
# checkout code, precedes it, right after the checkout), and extracts the base tree's copy of
# tools/ci_site_scope.py (git --no-replace-objects show HEAD^1:... into the runner's
# temporary directory), so an ordinary train cannot repoint the decision from inside
# this job (a train that edits the workflow itself is outside what any pull_request
# workflow covers); when the base has no readable copy the step writes
# site_only=false, the full suite. The extracted tool then requires HEAD's raw commit
# object to record exactly two parents, the second equal to HEAD_SHA, and reads the
# diff against the first; the job's comments state that rule, and this pin compares
# the job's non-comment lines only, so it holds the lines that run the rule, not the
# comments that describe it. Any departure in the job body (outputs:, env:, a
# step, a run line, the step ORDER) is a lane finding, because those lines choose
# which copy of the tool decides, which inputs it reads and what runs before it. This
# pin is a consistency check within the reviewed repository, not an authorization.
SCOPE_JOB = (
    "    name: Site fast-lane scope",
    "    runs-on: ubuntu-latest",
    "    permissions:",
    "      actions: read",
    "      contents: read",
    "    outputs:",
    "      site_only: ${{ steps.decide.outputs.site_only }}",
    "      proven: ${{ steps.dedupe.outputs.proven }}",
    "    steps:",
    "      - uses: actions/checkout@v4",
    "        with:",
    "          fetch-depth: 0",
    "          fetch-tags: true",
    "          persist-credentials: false",
) + PUSH_DEDUPE_STEP + (
    "      - uses: actions/setup-python@v5",
    "        with:",
    "          python-version: '3.14'",
    "      - name: Site fast-lane scope decision",
    "        id: decide",
    "        " + STEP_SHELL_LINE,
    "        env:",
    "          EVENT_NAME: ${{ github.event_name }}",
    "          HEAD_REF: ${{ github.head_ref }}",
    "          HEAD_REPO: ${{ github.event.pull_request.head.repo.full_name }}",
    "          BASE_REPO: ${{ github.repository }}",
    "          HEAD_SHA: ${{ github.event.pull_request.head.sha }}",
    "        run: |",
    "          set -euo pipefail",
    '          decided="no"',
    '          if git --no-replace-objects show "HEAD^1:tools/ci_site_scope.py" > '
    '"${RUNNER_TEMP}/ci_site_scope_base.py"; then',
    '            python3 -I -B "${RUNNER_TEMP}/ci_site_scope_base.py" --ci-decide',
    '            decided="yes"',
    "          fi",
    '          if [ "${decided}" = "no" ]; then',
    '            echo "site_only=false" >> "${GITHUB_OUTPUT}"',
    '            echo "site_only=false (the base commit has no readable scope tool)"',
    "          fi",
    "      - name: Child exit status observable (after the scope decision)",
    "        " + STEP_SHELL_LINE,
    "        run: python3 -I -B tools/_child_status.py",
    "      - name: Site scope self-test",
    "        " + STEP_SHELL_LINE,
    "        run: python3 -I -B tools/ci_site_scope.py --self-test",
)
# The scope job's run lines that the generic grammar would refuse, admitted exactly
# as written because the SCOPE_JOB pin holds them in place: the decision's base-copy
# extraction (a git show with a redirect, replace refs disabled), the base-copy launch
# (a runtime-derived target path) and the fail-closed fallback write, and the push
# dedupe's single-commit guard, base-copy extraction, tree read and output write. Each git show line names
# its tool, so that path is recorded as this line's extraction origin for the shadow
# scan; no line contributes a parity member (the scope tool's self-test member comes
# from its own step, and no local leg runs --ci-decide or a tree read). They are
# admitted only in the scope job of quality.yml.
SCOPE_DECIDE_SHOW_LINE = (
    'if git --no-replace-objects show "HEAD^1:tools/ci_site_scope.py" > '
    '"${RUNNER_TEMP}/ci_site_scope_base.py"; then')
SCOPE_DECIDE_RUN_LINES = frozenset({
    SCOPE_DECIDE_SHOW_LINE,
    'python3 -I -B "${RUNNER_TEMP}/ci_site_scope_base.py" --ci-decide',
    'echo "site_only=false" >> "${GITHUB_OUTPUT}"',
    PUSH_DEDUPE_BEFORE_LINE,
    PUSH_DEDUPE_SHOW_LINE,
    PUSH_DEDUPE_MATCH_LINE,
    PUSH_DEDUPE_OUTPUT_LINE,
})

# The members that may run only in a job carrying the pinned HEAVY_JOB_IF_LINE
# (module docstring, LANES): each is an expensive suite the lowered-spend lanes
# keep off ordinary pull requests, named by its full identity so the rule holds
# wherever the command lands, a renamed or new job included. Heaviness is this
# pinned enumeration: the check_byte_canon.py identities are absent because the
# registry job also runs them unconditioned (the byte-canon-matrix job is heavy
# through its platform matrix, which the heavy-job presence rule holds instead).
HEAVY_COMMANDS = frozenset({
    "opf/tools/opf.py --self-test",
    "opf/tools/opf.py --self-test-group core",
    "opf/tools/opf.py --self-test-group adopt",
    "opf/tools/opf.py --self-test-group watchdog",
    "tools/check_selftest_execution.py --self-test",
    "tools/check_selftest_execution.py --suite orch-behaviour-selftest",
    "tools/check_selftest_execution.py --suite ci-status-behaviour-selftest",
    "tools/check_selftest_execution.py --suite instruction-budget-selftest",
    "tools/check_selftest_execution.py --suite brief-capability-selftest",
    "tools/check_selftest_execution.py --suite hook-latency-selftest",
    "tools/check_selftest_execution.py --suite entry-guard-selftest",
    "tools/check_selftest_execution.py --suite git-fixture-env-core",
    "tools/check_selftest_execution.py --suite git-fixture-env-config-combined",
    "tools/check_selftest_execution.py --suite git-fixture-env-config-malformed",
    "tools/check_selftest_execution.py --suite git-fixture-env-config-system",
    *SHARD_COMMANDS,
})

# The opf.py self-test groups (module docstring, OPF GROUPS): the file that names them in its
# SELF_TEST_GROUPS, the command prefix each group runs as on the local runner, and the whole
# self-test CI runs instead, once, in a heavy job.
OPF_TOOL = ROOT / "opf" / "tools" / "opf.py"
OPF_GROUP_COMMAND = "opf/tools/opf.py --self-test-group "
OPF_WHOLE_COMMAND = "opf/tools/opf.py --self-test"

MSG_LEAKS_SCAN = "tools/check_msg_leaks.py"  # the live scan (module docstring, TRIGGER)
# The child-status probe: the first step of every CI job that runs Python, msg-leaks.yml's one job
# included, so that workflow admits it beside its own scan.
CHILD_STATUS_PROBE = "tools/_child_status.py"
CHILD_STATUS_COVERAGE = "tools/check_child_status_coverage.py"
# The OPF init contract gate run with the flag that adds its parent-repository roster checks.
OPF_INIT_CONTRACT_PARENT = "opf/tools/check_opf_init_contract.py --parent-integration"
# The only members msg-leaks.yml may run (module docstring, TWO WORKFLOWS): its own scan, that
# scan's self-test and the child-status probe. Any other member there is a relocation finding,
# because that workflow's status is separate from the aggregated Quality gates and re-runs on every
# PR metadata edit, so a gate moved into it would leave the aggregated required check silently.
MSG_LEAKS_WORKFLOW_MEMBERS = frozenset(
    (MSG_LEAKS_SCAN, MSG_LEAKS_SCAN + " --self-test", CHILD_STATUS_PROBE))
EDIT_EVENTS = ("pull_request", "pull_request_target")
DEFAULT_PULL_REQUEST_TYPES = ("opened", "synchronize", "reopened")
MSG_LEAKS_PULL_REQUEST_TYPES = DEFAULT_PULL_REQUEST_TYPES + ("edited",)
# The only pull_request types quality.yml may list (module docstring, TRIGGER): a pull request run is
# scheduled by the label the merge lane applies to the train pull request, never by a member's open,
# push or reopen.
QUALITY_PULL_REQUEST_TYPES = ("labeled",)

ALLOWLIST = (
    {
        "side": "ci-only",
        "identity": "tools/check_msg_leaks.py",
        "reason": (
            "The live scan requires GITHUB_EVENT_NAME and GITHUB_EVENT_PATH; "
            "locally only its deterministic self-test runs."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": (
            "tools/check_release_cut.py --protected <ref:origin/${GITHUB_REF_NAME}> "
            "--base <ref:$PUSH_BEFORE>"
        ),
        "reason": (
            "The push CI job supplies its runtime-derived origin ref because "
            "origin/HEAD need not exist, plus the event's before OID to check "
            "every first-parent transition in the push. The bare leg runs locally and "
            "in pull_request CI, where GITHUB_BASE_REF binds the merge parent."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_release_cut.py --protected <ref:origin/${GITHUB_REF_NAME}>",
        "reason": (
            "A workflow_dispatch or schedule run has no pushed range, so the CI "
            "job supplies only its runtime-derived origin ref and the gate "
            "compares the checked-out tip with its first parent. The bare leg "
            "runs locally."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": (
            "tools/check_instruction_budget.py --change-shape --protected <ref:origin/${GITHUB_REF_NAME}> "
            "--base <ref:$PUSH_BEFORE>"
        ),
        "reason": (
            "The push CI job binds the change-shape base to the event's before "
            "OID and its runtime-derived origin ref, as the release-cut push leg "
            "does. The bare leg runs locally and in pull_request CI, where "
            "GITHUB_BASE_REF binds the merge parent."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": (
            "tools/check_selftest_removal.py --protected <ref:origin/${GITHUB_REF_NAME}> "
            "--base <ref:$PUSH_BEFORE>"
        ),
        "reason": (
            "The push CI job supplies its runtime-derived origin ref and the "
            "event's before OID, the base the release-cut derivation this gate "
            "imports requires on a push. The bare leg runs locally and in "
            "pull_request CI, where GITHUB_BASE_REF binds the merge parent."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_instruction_budget.py --change-shape --protected <ref:origin/${GITHUB_REF_NAME}>",
        "reason": (
            "A workflow_dispatch run (the Quality workflow has no schedule "
            "trigger today) has no pushed range, so the CI "
            "job supplies only its runtime-derived origin ref and the change-shape "
            "mode compares the checked-out tip with its first parent. The bare "
            "leg runs locally."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_selftest_removal.py --protected <ref:origin/${GITHUB_REF_NAME}>",
        "reason": (
            "A workflow_dispatch or schedule run has no pushed range, so the CI "
            "job supplies only its runtime-derived origin ref and the gate "
            "compares the checked-out tip with its first parent. The bare leg "
            "runs locally."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_version_monotonicity.py --base HEAD^1",
        "reason": (
            "On a pull_request the CI job checks out the test merge and "
            "compares it with its first parent HEAD^1, the target-branch "
            "commit the merge was made on, never the target branch fetched "
            "when the job runs, which can have moved on. The local runner "
            "has no test merge; the bare leg runs on both sides."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_version_monotonicity.py --base HEAD^",
        "reason": (
            "On every event but a pull request (a pull request always takes "
            "the HEAD^1 branch), the CI step uses the history-relative "
            "literal base HEAD^ when that revision resolves, and then "
            "the run judges the tip's own change only. When HEAD^ does not "
            "resolve (a root HEAD, or a shallow or broken-parent history), "
            "the step runs the bare leg instead, where the gate's own root "
            "detection decides. There is no local --base leg, so this "
            "literal form is CI-only by design."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_version_monotonicity.py --base <ref:$PUSH_BEFORE>",
        "reason": (
            "A push is also judged as one transition from the event's before "
            "OID, the tip the branch had before the push, to the pushed tip. "
            "That run compares those two endpoints only: a change an earlier "
            "commit of the push made and the tip keeps is judged inside the "
            "push's net change, in the tip's context, never against that "
            "commit's own parent; a change an earlier commit made and "
            "a later commit undoes leaves no net change there. The bare leg "
            "runs locally."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_must_deliver.py --base <ref:origin/${GITHUB_BASE_REF}>",
        "reason": (
            "CI derives the list ratchet's comparison base from trusted event "
            "context; the bare leg (default base: the merge base with "
            "origin/main) runs on both sides."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_baseline_pin.py --base HEAD^1",
        "reason": (
            "On a pull_request the CI job checks out the test merge and "
            "compares its pins with those at its first parent HEAD^1, the "
            "protected line the change merges into. The local runner has "
            "no test merge: it passes --local-base refs/remotes/origin/main "
            "only when the gate's --probe-local-base exits 0 silently, runs "
            "the gate without a base and fails the run (unless "
            "BASELINE_PIN_ALLOW_NO_BASE=1) when the probe reports a genuine "
            "absence, and fails the run on any other probe outcome."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_must_deliver.py --base <ref:$PUSH_BEFORE>",
        "reason": (
            "The push CI job compares the list with the list at the event's "
            "before OID, so a rule dropped in any commit of the push is caught; "
            "a missing or all-zero before OID fails the step closed. The bare "
            "leg (default base: the merge base with origin/main) runs on both "
            "sides."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_baseline_pin.py --base <ref:$PUSH_BEFORE>",
        "reason": (
            "On a push the CI job compares the pushed HEAD's pins with "
            "those at the event's before OID, the exact commit before the "
            "pushed range, which must be an ancestor of HEAD (a divergent "
            "push is cannot-evaluate); only those 2 endpoints are "
            "compared, so this is the range's net change, not each "
            "commit's. A push whose before SHA is missing or all zero "
            "never reaches the gate: the step prints a CANNOT EVALUATE "
            "line and exits 1 (not the gate's exit 2), which fails the "
            "job. The local runner has no push event: it passes "
            "--local-base refs/remotes/origin/main only when the gate's "
            "--probe-local-base exits 0 silently, runs the gate without a "
            "base and fails the run (unless BASELINE_PIN_ALLOW_NO_BASE=1) "
            "when the probe reports a genuine absence, and fails the "
            "run on any other probe outcome."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_must_deliver.py --base HEAD^",
        "reason": (
            "The CI else-branch (a workflow_dispatch run, which has neither a "
            "pull-request target ref nor a pushed range) uses the "
            "history-relative literal base HEAD^; there is no local --base "
            "leg, so this literal form is CI-only by design."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_baseline_pin.py --base HEAD^",
        "reason": (
            "A workflow_dispatch run has no pushed range, so the CI job "
            "compares HEAD's pins with those at its previous commit HEAD^, "
            "unprobed, that 1 commit's change. The local runner passes "
            "--local-base refs/remotes/origin/main only when the gate's "
            "--probe-local-base exits 0 silently, runs the gate without a "
            "base and fails the run (unless BASELINE_PIN_ALLOW_NO_BASE=1) "
            "when the probe reports a genuine absence, and fails the "
            "run on any other probe outcome."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "local-only",
        "identity": "tools/check_baseline_pin.py --local-base refs/remotes/origin/main",
        "reason": (
            "The local runner first runs check_baseline_pin.py "
            "--probe-local-base refs/remotes/origin/main, which takes the "
            "gate's own --local-base reads under its scrubbed git "
            "environment. When that probe exits 0 silently, the runner "
            "passes --local-base refs/remotes/origin/main, comparing HEAD's "
            "pins with those at the fork point of HEAD and that full ref "
            "(the git merge-base form of check_version_monotonicity.py's "
            "default base, which reads the shadowable short name "
            "origin/main instead). CI instead passes a --base derived from "
            "the event, the exact commit the change starts from."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "local-only",
        "identity": "tools/check_baseline_pin.py",
        "reason": (
            "When that probe exits 1 with nothing on stderr, which it does "
            "only when the clone genuinely lacks the ref and its ref store "
            "is shown readable and well formed (a broken loose ref, a "
            "broken packed-refs line, a dangling symbolic ref, a "
            "packed-refs that is not a regular readable file and a reftable "
            "store exit 2), the local runner prints a NOTE that the base "
            "comparison did "
            "not run and how to create the ref (git fetch origin "
            "main:refs/remotes/origin/main), runs the gate without a "
            "base and fails the run, unless the documented opt-out "
            "BASELINE_PIN_ALLOW_NO_BASE=1 is set in its environment; any "
            "other probe outcome fails the run. The parity grammar "
            "admits this bare gate line only as the absent branch of that "
            "exact probe block (BASELINE_PROBE_BLOCK), refuses a bare "
            "baseline-pin gate line anywhere else under any label, and the "
            "naming scenarios skip only that block's own line. CI never "
            "runs the gate without --base."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": (
            "tools/check_branch_root.py --protected <ref:origin/${GITHUB_BASE_REF}> --head <ref:$PR_HEAD_SHA> --max-lag 200"
        ),
        "reason": (
            "The pull_request CI job compares the PR head against its target "
            "branch, both runtime-derived from the event; a local run has no "
            "PR-head or target-ref context, so only the bare --max-lag staleness "
            "leg runs locally."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/check_branch_root.py --protected <ref:origin/${GITHUB_REF_NAME}> --max-lag 200",
        "reason": (
            "The CI job's leg for a push to main, a workflow_dispatch or a "
            "schedule run checks HEAD against the runtime-derived origin ref of "
            "the ref the run is for (on a push, a self-check of the protected "
            "line); there is no local equivalent of the protected-ref comparison."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "opf/tools/opf.py --self-test",
        "reason": (
            "The host-patch job runs the whole OPF tooling self-test on the "
            "host patch release, its one CI run; the local runner runs it as "
            "its named groups (--self-test-group), which opf.py holds to "
            "every registered self-test exactly once."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "ci-only",
        "identity": "tools/ci_build_bash.py --build",
        "reason": (
            "The bash 5.3 build, which runs only on the explicit --build, "
            "installs into RUNNER_TEMP and writes GITHUB_PATH, which only a CI "
            "runner provides; it gives the hooks behaviour self-test a bash "
            "the runner image need not ship, in the generated surfaces job "
            "and in each git-fixture-env config lane shard job (host patch), "
            "whose lanes rerun that self-test as a roster member. The local "
            "runner builds nothing: that self-test, and the config lanes that "
            "rerun it, use the host's bash and fail below 5.3, and only the "
            "build script's offline self-test runs locally."
        ),
        "backlog": "GD-123",
    },
    {
        "side": "local-only",
        "identity": "opf/tools/opf.py --self-test-group core",
        "reason": (
            "The local runner runs the OPF tooling self-test as its named "
            "groups; CI runs the whole opf.py --self-test once, in the "
            "host-patch job, and no group (module docstring, OPF GROUPS)."
        ),
        "backlog": (
            "documented in the OPF GROUPS rule of tools/check_ci_parity.py "
            "and the Gates and CI section of CLAUDE.md"
        ),
    },
    {
        "side": "local-only",
        "identity": "opf/tools/opf.py --self-test-group adopt",
        "reason": (
            "The local runner runs the OPF tooling self-test as its named "
            "groups; CI runs the whole opf.py --self-test once, in the "
            "host-patch job, and no group (module docstring, OPF GROUPS)."
        ),
        "backlog": (
            "documented in the OPF GROUPS rule of tools/check_ci_parity.py "
            "and the Gates and CI section of CLAUDE.md"
        ),
    },
    {
        "side": "local-only",
        "identity": "opf/tools/opf.py --self-test-group watchdog",
        "reason": (
            "The local runner runs the OPF tooling self-test as its named "
            "groups; CI runs the whole opf.py --self-test once, in the "
            "host-patch job, and no group (module docstring, OPF GROUPS)."
        ),
        "backlog": (
            "documented in the OPF GROUPS rule of tools/check_ci_parity.py "
            "and the Gates and CI section of CLAUDE.md"
        ),
    },
    {
        "side": "local-only",
        "identity": "tools/check_gitleaks_pin.py",
        "reason": (
            "The local run requires the gitleaks version quality.yml pins on "
            "PATH; the CI secrets job downloads that pinned binary and verifies "
            "its checksum before it scans, so only the gate's self-test runs in CI."
        ),
        "backlog": (
            "documented in the gitleaks-pin residue of "
            ".aiqt/core/gates/manifest.toml and the Gates and CI section of "
            "CLAUDE.md"
        ),
    },
    {
        "side": "local-only",
        "identity": "tools/check_branch_root.py --max-lag 200",
        "reason": (
            "The bare staleness leg is the only branch-root form that runs "
            "locally; CI always supplies a runtime-derived --protected ref, so "
            "the bare form is local-only by design."
        ),
        "backlog": "GD-123",
    },
)

MANDATORY_MEMBERS = frozenset({
    # The repository contracts are mandatory, so removing
    # one from BOTH runners together is a missing-mandatory finding (exit 1), never a
    # silent pass; a one-sided removal is already a local-only or ci-only finding.
    ".github/check_cited_standards_contract.py",
    ".github/check_cited_standards_contract.py --self-test",
    ".github/check_newtab_contract.py",
    "tools/check_ci_parity.py",
    "tools/check_ci_parity.py --self-test",
    "tools/check_git_option_table.py",
    "tools/check_git_option_table.py --self-test",
    # The child-status probe and its coverage gate: removing either from both rosters together would
    # leave every gate reading a lost child exit status as a pass, unseen.
    CHILD_STATUS_PROBE,
    CHILD_STATUS_COVERAGE,
    # The OPF init contract gate's parent-integration run: without the flag the gate checks only the
    # OPF-local rosters, and it cannot see its own flag missing, so both runners must carry it.
    OPF_INIT_CONTRACT_PARENT,
})

INTERPRETERS = frozenset({"python", "python3"})
SHELLS = frozenset({"bash", "sh"})

# The run_gate() dispatcher body carries no gate invocations, so its lines are not
# extracted; but it is validated against this exact expected shape rather than skipped
# blindly, so malformed or unexpected function-body shell is cannot-evaluate, not a pass.
EXPECTED_RUN_GATE_BODY = (
    'local name="$1"; shift',
    'echo "--- ${name} ---"',
    'if "$@"; then :; else',
    "local rc=$?",
    "failed=1",
    'failed_names="${failed_names:+${failed_names}, }${name}"',
    'echo "GATE FAILED: ${name} (exit ${rc})"',
    "fi",
    "echo",
)

# Recognized structural keys, so a genuinely unknown key at these levels is
# cannot-evaluate rather than silently ignored (honouring the fail-closed guarantee).
# Deeper nested non-gate YAML (under on:, env:, with:, strategy:) is not exhaustively
# schema-validated; the shadow scan still prevents any tools/* gate from hiding there.
# A top-level concurrency: key is recognized only to be held to CONCURRENCY_BLOCK by
# the lane rule (_lane_findings).
TOP_LEVEL_KEYS = frozenset({"name", "on", "permissions", "concurrency", "jobs"})
JOB_PROPERTY_KEYS = frozenset({
    "name", "runs-on", "steps", "strategy", "needs", "env", "permissions",
    "if", "timeout-minutes", "continue-on-error", "defaults", "outputs",
    "concurrency", "container", "services", "uses", "with", "secrets",
    "environment",
})

# opf/ accepted toward OPF-SELF-CONTAIN. The path boundary is an ALLOWLIST anchor
# (correct-by-construction), not a denylist lookbehind: the match must be preceded by
# start-of-string or one delimiter character that legitimately precedes a tool reference
# in the scanned shell/YAML (whitespace, quotes, ( ) , : = backtick ; [ ] { }), with an
# optional non-consumed leading "./". Because the allowlist admits only real delimiters,
# a mid-path segment is closed BY CONSTRUCTION: a parent leaves either a word char or a
# "/" before the match (evil/tools/, a/opf/tools/, xopf/tools/), and a dotted parent
# leaves a word char or "/" before the "./" (evil./tools/, evil/./tools/) -- none is a
# delimiter, so all are rejected. Two earlier denylist-lookbehind forms each leaked a new
# mid-path edge (the dot before "/"); the allowlist has no such gap to patch.
# DISCLOSED RESIDUAL: by construction a genuine tools/ or opf/tools/ reference glued
# behind a NON-delimiter prefix -- including a shell expansion such as ${DIR}/tools/x.py
# or a quote-glued "$ROOT"/tools/x.py -- stays OUTSIDE this shadow-scan net, because it
# is textually indistinguishable from the mid-path over-match class above, so no anchor
# can admit it while still rejecting evil/tools/; the covering control is that an actual
# gate invocation through such a value still fails closed at extraction (an unresolved
# command value / unclassified line), never a silent clean pass.
_TOOL_NONDELIM = r"[^\s'\"(),:=`;{}\[\]]"  # a char that is NOT a legitimate delimiter
TOOL_RE = re.compile(
    r"(?:(?<!" + _TOOL_NONDELIM + r")|(?<=(?<!" + _TOOL_NONDELIM + r")\./))"
    r"(?:(?:opf/)?tools/[A-Za-z0-9_.-]+\.(?:py|sh)|"
    + "|".join(re.escape(gate) for gate in sorted(REPO_GATES)) + r")\b"
)
PY_TARGET_RE = re.compile(r"^(?:opf/)?tools/[A-Za-z0-9_.-]+\.py$")
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
YAML_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*:\s*.*$")

Result = namedtuple("Result", "ok value code message")
Diagnostic = namedtuple("Diagnostic", "source line code message")
Extraction = namedtuple(
    "Extraction", "members origins diagnostics findings", defaults=((),))
Finding = namedtuple("Finding", "kind identity message")
ActiveException = namedtuple(
    "ActiveException", "side identity reason backlog")
Report = namedtuple(
    "Report",
    "code local_members ci_members local_only ci_only active findings diagnostics",
)


def _strip_comment(line):
    """Remove an unquoted comment while retaining quoted text for the shadow scan."""
    out = []
    quote = None
    escaped = False
    for char in line:
        if escaped:
            out.append(char)
            escaped = False
            continue
        if char == "\\" and quote != "'":
            out.append(char)
            escaped = True
            continue
        if quote:
            out.append(char)
            if char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            out.append(char)
            quote = char
            continue
        if char == "#" and (not out or out[-1] in " \t"):
            # A comment starts only at a word boundary (line start or after
            # whitespace); a mid-word # is a literal, as Bash and YAML treat it.
            break
        out.append(char)
    return "".join(out).rstrip()


def _tokenize(code):
    """Tokenize one supported shell command, preserving control operators."""
    try:
        lexer = shlex.shlex(
            code, posix=True, punctuation_chars="|&;<>")
        lexer.whitespace_split = True
        lexer.commenters = ""
        return Result(True, list(lexer), "", "")
    except ValueError as exc:
        return Result(
            False,
            None,
            "shell-syntax",
            "cannot tokenize command ({})".format(exc),
        )


def _raw_lexemes(code, tokens):
    """Recover each token's RAW spelling (quotes and escaping backslashes
    kept) from a command _tokenize already split, by walking the same shlex
    grammar (posix, whitespace_split, punctuation_chars "|&;<>"). The walk
    must reproduce the de-quoted token list byte-for-byte; where it cannot,
    the result is None and normalize grants no masked identity (a
    missing raw spelling fails closed), so a divergence between the two
    readers can refuse a mask but never grant one."""
    raws = []
    values = []
    raw = []
    value = []
    in_word = False
    kind = None
    quote = None
    escaped = False

    def emit():
        nonlocal in_word, kind
        if in_word:
            raws.append("".join(raw))
            values.append("".join(value))
            raw.clear()
            value.clear()
        in_word = False
        kind = None

    for char in code:
        if escaped:
            # Outside quotes a backslash escapes any character; inside
            # double quotes shlex (posix) unescapes only the quote and the
            # backslash itself and keeps the backslash ahead of anything
            # else.
            raw.append(char)
            if quote == '"' and char not in ('"', "\\"):
                value.append("\\")
            value.append(char)
            escaped = False
            continue
        if quote is not None:
            if char == "\\" and quote == '"':
                raw.append(char)
                escaped = True
                continue
            raw.append(char)
            if char == quote:
                quote = None
            else:
                value.append(char)
            continue
        if char == "\\":
            if kind == "punct":
                emit()
            raw.append(char)
            escaped = True
            in_word = True
            kind = "word"
            continue
        if char in ('"', "'"):
            if kind == "punct":
                emit()
            raw.append(char)
            quote = char
            in_word = True
            kind = "word"
            continue
        if char in " \t":
            emit()
            continue
        if char in "|&;<>":
            if kind == "word":
                emit()
            raw.append(char)
            value.append(char)
            in_word = True
            kind = "punct"
            continue
        if kind == "punct":
            emit()
        raw.append(char)
        value.append(char)
        in_word = True
        kind = "word"

    if quote is not None or escaped:
        return None
    emit()
    if values != list(tokens):
        return None
    return raws


def _operator(token):
    return bool(token) and all(char in "|&;<>()`" for char in token)


def _interpreter_flag(token):
    """Recognize only the disclosed, valueless interpreter flag set."""
    return bool(re.fullmatch(r"-[IBEsPu]+", token))


def _is_runtime_value(value):
    """A runtime-derived flag value is exactly one carrying $ or a backquote
    after tokenization. A tilde, glob or brace spelling carries neither, so it
    is NOT runtime-derived here: it stays in identity as a kept literal and two
    different literals diverge (bash would expand those spellings, which is why
    the local runner's word allowlist refuses them outright)."""
    return "$" in value or "`" in value


def _mask_value(value, masked_ok=False, raw=None):
    """Canonicalize a runtime-value-flag value as a Result. A runtime-derived value
    (one carrying $ or a backquote) is masked to <ref:expression>, preserving which
    expression supplied it so a change among runtime spellings (including a
    self-comparison) diverges; a literal stays in identity. The expression must be
    byte-for-byte one of MASKED_REF_EXPRESSIONS: bash can assign or abort inside an
    expansion, so an unreviewed expression is refused, never masked. The value's
    RAW workflow spelling, before shell de-quoting, must also be byte-for-byte
    the one reviewed spelling of that expression, its double-quoted form as
    quality.yml writes it. Tokenization removes quotes and escaping
    backslashes, so a backslash-escaped, backslash-split, adjacent-quoted
    ("$PUSH""_BEFORE") or single-quoted ('$PUSH_BEFORE') spelling de-quotes
    into a reviewed value while bash hands the gate different bytes at runtime;
    raw is that spelling (None where the caller recovered none, refused the same
    way), and every spelling other than the reviewed one is cannot-evaluate
    (masked-spelling), never masked. A <ref:...>
    placeholder is the OUTPUT of this masking, accepted back only on the canonical
    path (masked_ok=True: _validate_allowlist re-normalizing the reviewed in-gate
    allowlist identities), where a placeholder of a reviewed expression passes
    through unchanged so the form is idempotent there, which the allowlist
    canonical-identity check relies on; no raw spelling exists or is read on that
    path. A workflow value gets no placeholder
    reading: a <ref:...> spelling carrying $ or a backquote is
    screened like any other value and refused, because no whole placeholder is in
    MASKED_REF_EXPRESSIONS, so a quoted <ref:...> literal never collapses into the
    masked identity of the expression it names; one carrying neither character
    stays a kept literal, which no masked identity can equal (every reviewed
    expression carries $)."""
    if (masked_ok and value.startswith("<ref:") and value.endswith(">")
            and value[len("<ref:"):-1] in MASKED_REF_EXPRESSIONS):
        return Result(True, value, "", "")
    if _is_runtime_value(value):
        if value not in MASKED_REF_EXPRESSIONS:
            return Result(
                False,
                None,
                "masked-value",
                "runtime-derived flag value {!r} is outside the reviewed "
                "MASKED_REF_EXPRESSIONS allowlist".format(value),
            )
        if raw != '"' + value + '"':
            return Result(
                False,
                None,
                "masked-spelling",
                "flag value spelled {!r} de-quotes into the reviewed "
                "expression {!r} but is not its one reviewed raw spelling "
                "{!r}; quote and backslash removal happens before this "
                "screen, so only the byte-for-byte reviewed workflow "
                "spelling earns the masked identity".format(
                    raw, value, '"' + value + '"'),
            )
        return Result(True, "<ref:" + value + ">", "", "")
    return Result(True, value, "", "")


def normalize(tokens, masked_ok=False, raws=None):
    """Return a canonical gate identity or a cannot-evaluate Result. masked_ok=True
    is the allowlist-identity path, the one place a <ref:...> placeholder of a
    reviewed expression is accepted back (_mask_value). raws, where given, holds
    each token's raw spelling as _raw_lexemes recovered it, consulted only to
    grant a masked identity; with no raws a runtime-derived value
    in the reviewed set is refused (masked-spelling), never masked, so the
    grant fails closed."""
    tokens = list(tokens)
    if raws is not None and len(raws) != len(tokens):
        raws = None
    if not tokens:
        return Result(False, None, "empty-command", "gate command is empty")

    index = 0
    command = tokens[index]
    if command in INTERPRETERS:
        index += 1
        while index < len(tokens) and tokens[index].startswith("-"):
            if not _interpreter_flag(tokens[index]):
                return Result(
                    False,
                    None,
                    "interpreter-option",
                    "unsupported interpreter option {!r}".format(
                        tokens[index]),
                )
            index += 1
    elif command in SHELLS:
        index += 1

    if index >= len(tokens):
        return Result(
            False, None, "missing-target", "gate command has no target")

    target = tokens[index]
    index += 1
    if target.startswith("./"):
        target = target[2:]

    if target == "gitleaks":
        if index >= len(tokens) or tokens[index] != "dir":
            return Result(
                False,
                None,
                "gitleaks-shape",
                "gitleaks gate must use the dir subcommand",
            )
        canonical = ["gitleaks"]
    else:
        if "$" in target or "`" in target:
            return Result(
                False,
                None,
                "dynamic-target",
                "gate target must be a literal tools/*.py path",
            )
        if (target not in REPO_GATES and target not in PINNED_BUILD_GATES
                and not PY_TARGET_RE.fullmatch(target)
                or ".." in target.split("/")):
            return Result(
                False,
                None,
                "gate-target",
                "unsupported gate target {!r}; expected a literal "
                "tools/*.py path, {} or gitleaks dir".format(
                    target, " or ".join(sorted(REPO_GATES | PINNED_BUILD_GATES))),
            )
        canonical = [target]

    args = tokens[index:]
    raw_args = raws[index:] if raws is not None else None
    index = 0
    while index < len(args):
        token = args[index]

        if token in RUNTIME_VALUE_FLAGS:
            if index + 1 >= len(args):
                return Result(
                    False,
                    None,
                    "runtime-value",
                    "{} has no value".format(token),
                )
            value = args[index + 1]
            raw_value = (raw_args[index + 1]
                         if raw_args is not None else None)
            masked = _mask_value(value, masked_ok, raw_value)
            if not masked.ok:
                return masked
            canonical.extend((token, masked.value))
            index += 2
            continue

        matched_flag = None
        for flag in sorted(RUNTIME_VALUE_FLAGS):
            if token.startswith(flag + "="):
                matched_flag = flag
                break
        if matched_flag is not None:
            if token == matched_flag + "=":
                return Result(
                    False,
                    None,
                    "runtime-value",
                    "{} has an empty value".format(matched_flag),
                )
            value = token[len(matched_flag) + 1:]
            raw_value = None
            if raw_args is not None:
                raw_token = raw_args[index]
                prefix = matched_flag + "="
                # The reviewed equals-form spelling writes the flag and =
                # unquoted; quoting that reaches into them cannot be the
                # reviewed spelling, so the whole raw token (which never
                # matches a double-quoted expression) is passed instead.
                raw_value = (raw_token[len(prefix):]
                             if raw_token.startswith(prefix) else raw_token)
            masked = _mask_value(value, masked_ok, raw_value)
            if not masked.ok:
                return masked
            canonical.extend((matched_flag, masked.value))
            index += 1
            continue

        if (_operator(token) or "$(" in token
                or "$" in token or "`" in token):
            return Result(
                False,
                None,
                "dynamic-or-piped",
                "unmasked variable, substitution, pipeline, or redirection "
                "in gate command at {!r}".format(token),
            )
        canonical.append(token)
        index += 1

    # A whitespace-bearing token would make the space-joined identity ambiguous
    # (a quoted "a b" arg collides with two args a b), so it is outside the subset.
    if any(any(ch.isspace() for ch in token) for token in canonical):
        return Result(
            False,
            None,
            "whitespace-arg",
            "a gate argument contains whitespace, outside the parity grammar",
        )

    return Result(True, " ".join(canonical), "", "")


def _add_member(members, origins, line_number, normalized, job_members=None):
    members.add(normalized)
    script = normalized.split(" ", 1)[0]
    origins.setdefault(line_number, set()).add(script)
    if job_members is not None:
        job_members.add(normalized)


def _diagnostic(source, line, code, message):
    return Diagnostic(source, line, code, message)


def _dedupe_diagnostics(diagnostics):
    return tuple(sorted(
        set(diagnostics),
        key=lambda diagnostic: (
            diagnostic.source,
            diagnostic.line,
            diagnostic.code,
            diagnostic.message,
        ),
    ))


def _shadow_check(text, source, origins):
    """Require every uncommented tools path to be extracted on that same line."""
    diagnostics = []
    for line_number, raw in enumerate(text.splitlines(), 1):
        code = _strip_comment(raw)
        if not code.strip():
            continue
        expected = origins.get(line_number, set())
        for path in TOOL_RE.findall(code):
            if path == "tools/run_all_checks.sh":
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "circular-runner",
                    "invoking or sourcing tools/run_all_checks.sh makes "
                    "parity circular",
                ))
            elif path not in expected:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "shadow-miss",
                    "tools path {!r} was not extracted as a gate on this "
                    "line".format(path),
                ))
    return diagnostics


def _contains_unsafe_substitution(code):
    return "$(" in code or "`" in code


def _safe_simple(tokens):
    return not any(_operator(token) for token in tokens)


FAILURE_STATE_WORD_RE = re.compile(r"(?<![A-Za-z0-9_])failed(?:_names)?(?![A-Za-z0-9_])")

# ONE rule for every word of every run_gate line, applied to the shlex
# quote-removed tokens ahead of any other gate handling: a strict character
# ALLOWLIST with no shell metacharacters at all. Earlier rounds each blocked
# one expansion construct ($ and backquote last); bash also expands brace
# ({a,b}), glob (*, ?, [..]) and tilde (~) words that carry no $, so only a
# full-word allowlist is literal-only. The label alphabet is
# [a-z0-9][a-z0-9-]*, which every label in the two real runners already
# matches. The argument alphabet [A-Za-z0-9_./=:-]+ is derived from the
# complete word inventory of the two real runners' gate lines (letters,
# digits, _ . / and -) plus = and :, to which bash gives no expansion or
# globbing meaning inside an argument word; every brace, glob, tilde, dollar,
# backquote, quote, backslash, whitespace or other metacharacter spelling
# falls outside both alphabets and is refused statically.
GATE_LABEL_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
GATE_WORD_RE = re.compile(r"[A-Za-z0-9_./=:-]+")

# The only runner lines outside run_gate() that may assign failure state after the
# initializers; extract_local accepts each once, inside the gitleaks failure branch.
GITLEAKS_FAILURE_UPDATES = (
    "failed=1",
    'failed_names="${failed_names:+${failed_names}, }secrets (gitleaks)"',
)


# The only test lines the two real runners use outside run_gate(); every other
# [ ... ] test, bare or behind if, is outside the allowlist. This exact-shape set is
# what rejects a -v operand (whose subscript can assign), any NAME[...] subscript
# operand, and every unlisted operator or operand form.
# The HOME guard is the only block in which the real runner appends the
# user-local gitleaks directory to PATH; extract_local records its frame so
# the PATH append is accepted only in that guard's then branch, the one
# branch that has proven HOME non-empty.
HOME_GUARD_LINE = (
    'if ! command -v gitleaks >/dev/null 2>&1 && '
    '[ -n "${HOME:-}" ] && '
    '[ -x "$HOME/.local/bin/gitleaks" ]; then')

# The terminal failed check: its then branch is the one place the FAILED
# GATES echo is accepted, the way the gitleaks-block lines are bound to
# their real blocks. extract_local marks a frame as the failed check only
# when its header line sits in the recognized terminal summary tail, so a
# copied or nested frame spelling this same header does not host the echo.
FAILED_CHECK_LINE = 'if [ "$failed" -ne 0 ]; then'

RUNNER_TEST_LINES = frozenset({
    FAILED_CHECK_LINE,
    'if [ "$notrun" -ne 0 ]; then',
    HOME_GUARD_LINE,
    'if command -v gitleaks >/dev/null 2>&1; then',
})

# The gitleaks-block lines are position-checked the way notrun=0 and cd
# already are, never accepted by bare membership: each is accepted only
# inside its real block AND branch. Placed anywhere else, the PATH append
# outside the HOME guard's then branch and the exit-code echo without a
# prior gitleaks_rc capture each end the runner mid-roster under set -u
# through an unbound variable, and a gitleaks_rc=$? that is not the first
# statement of the gitleaks failure branch captures an unrelated or already
# replaced exit status.
PATH_APPEND_LINE = 'PATH="$PATH:$HOME/.local/bin"'
GITLEAKS_RC_LINE = "gitleaks_rc=$?"
GITLEAKS_FAILED_ECHO = (
    'echo "GATE FAILED: secrets (gitleaks) (exit ${gitleaks_rc})"')
# The FAILED GATES echo expands ${failed_names}, so it receives the same
# treatment: accepted only in the then branch of the TERMINAL failed check
# (the FAILED_CHECK_LINE frame whose header sits in the terminal summary
# tail), after the top-level failed_names initializer.
# Relocated above that initializer, ${failed_names} is unbound and set -u
# ends the runner at that line before the first gate.
FAILED_GATES_ECHO = 'echo "FAILED GATES: ${failed_names}"'

# The only non-gate, non-test scaffold lines the two real runners contain outside
# run_gate(), the failure-state initializers and updates, and the position-checked
# set/cd/notrun=0/exit shapes handled separately: enumerated from
# tools/run_all_checks.sh and from opf/tools/run_all_checks.sh as
# tools/selftest_git_fixture_env.py adapts it (its validated directory binding and
# terminal exit 0 are removed there). Acceptance is exact membership, never an
# assignment/export/echo pattern, so a spelling outside this finite set is
# unclassified: bash evaluates a value assigned to RANDOM, SRANDOM, OPTIND or
# HISTCMD as arithmetic (RANDOM=failed=0 resets failed), a compound array subscript
# assigns (x=([failed=0]=1)), and an expansion of an unset variable aborts under
# set -u (x=$BASH_ENV, echo "$stub_log"). notrun=0 is accepted only at top level
# before the first gate, because a later reset would clear the NOT RUN failure.
# The gitleaks-block lines (PATH_APPEND_LINE, GITLEAKS_RC_LINE and
# GITLEAKS_FAILED_ECHO) and FAILED_GATES_ECHO are deliberately NOT members
# here: extract_local accepts each of them only inside its real block and
# branch.
RUNNER_SCAFFOLD_LINES = frozenset({
    # tools/run_all_checks.sh
    "export PYTHONDONTWRITEBYTECODE=1",
    "notrun=1",
    "echo",
    'echo "--- secrets (gitleaks) ---"',
    'echo "PASS: gitleaks found no leaks"',
    'echo "MISSING: gitleaks is not on PATH locally, so its scan cannot run here, and the"',
    'echo "  gitleaks-pin gate below fails this run. Install the pinned version to fix it:"',
    'echo "  see the pinned version and checksum in .github/workflows/quality.yml"',
    'echo "RESULT: FAIL"',
    'echo "RESULT: FAIL: the gitleaks scan did NOT RUN locally (see above)"',
    'echo "RESULT: PASS"',
    # opf/tools/run_all_checks.sh (adapted): its distinct summary echoes
    'echo "OPF STANDALONE SUBSET: FAILED"',
    'echo "OPF STANDALONE SUBSET: OK"',
})

# The one conditional probe the local runner holds, admitted only as this exact
# reviewed block (compared line by line after comment stripping and whitespace
# trimming, contiguous, exactly once, at top level after the run_gate() definition and
# both failure-state initializers). The probe is the gate's own --probe-local-base
# (the --local-base reads under its scrubbed git environment: 0 usable, 1 only for a
# ref the clone genuinely lacks, 2 for anything else). The block passes --local-base
# only when it exits 0 with nothing on stderr (the probe function's trailing "." on
# stderr, removed after the capture, keeps a stderr of only line feeds from reading as
# nothing); exit 1 with nothing on stderr prints one NOTE line, runs the gate without
# the flag and fails the run under the baseline-pin name unless BASELINE_PROBE_OPT_OUT
# is exactly 1 (naming baseline-pin only when the bare gate's own failure has not
# already named it last); every other outcome fails the run under the baseline-pin name. Each
# failure goes through the same failed and failed_names updates run_gate() makes. Its two run_gate lines are parity members; the probe launch line
# (BASELINE_PROBE_LAUNCH, inside the block's baseline_probe function) is not a gate, and
# every line of the block other than the two run_gate lines is validated by this
# membership alone, so a block that differs in any line is classified line by line and
# refused. baseline_probe_problems runs the block under a probe stand-in for each probe
# outcome. The launch line's tools path (BASELINE_PROBE_SCRIPT) is recorded as
# accounted for on that line, so the shadow check passes it without a member.
BASELINE_PROBE_SCRIPT = "tools/check_baseline_pin.py"
BASELINE_PROBE_ARGS = (
    "-I -B " + BASELINE_PROBE_SCRIPT + " --probe-local-base refs/remotes/origin/main")
BASELINE_PROBE_GATE = (
    'run_gate "baseline-pin" python3 -I -B tools/check_baseline_pin.py '
    '--local-base refs/remotes/origin/main')
BASELINE_PROBE_ABSENT_GATE = (
    'run_gate "baseline-pin" python3 -I -B tools/check_baseline_pin.py')
BASELINE_PROBE_NOTE = (
    "NOTE: baseline-pin base comparison did NOT RUN: this clone has no "
    "refs/remotes/origin/main; create it with git fetch origin "
    "main:refs/remotes/origin/main")
# The one documented opt-out of the absent branch's failure: set to exactly 1 in the
# runner's environment, a genuine absence runs the gate bare without failing the run.
BASELINE_PROBE_OPT_OUT = "BASELINE_PIN_ALLOW_NO_BASE"
# The block's absence flag: 0 before the probe's branches (so an inherited value never
# reads as an absence) and 1 only in the genuine-absence branch, after the NOTE. The
# terminal summary (TERMINAL_SUMMARIES, local runner) reads it as the first statement
# of its failed branch and then prints BASELINE_FETCH_SUMMARY, the one fetch command,
# at the top of a failed run's summary (the maintainer's ruling of 2026-11-17); the
# fail-closed default above is unchanged. The summary reads it as ${NAME:-0}, so a
# runner without the block prints no fetch line rather than ending under set -u.
BASELINE_FETCH_FLAG = "baseline_fetch"
BASELINE_FETCH_COMMAND = "git fetch origin main:refs/remotes/origin/main"
BASELINE_FETCH_SUMMARY = (
    "FETCH FIRST: the baseline-pin base comparison did NOT RUN; run "
    + BASELINE_FETCH_COMMAND)
BASELINE_FETCH_CHECK_LINE = (
    'if [ "${' + BASELINE_FETCH_FLAG + ':-0}" = "1" ]; then')
BASELINE_FETCH_ECHO = 'echo "' + BASELINE_FETCH_SUMMARY + '"'
# The probe launch, a plain command in the baseline_probe function body, so its python3
# sits in a command-word position tools/check_python_launcher_isolation.py resolves; the
# command substitution after the function calls only the function.
BASELINE_PROBE_LAUNCH = "python3 " + BASELINE_PROBE_ARGS
BASELINE_PROBE_BLOCK = (
    "baseline_probe() {",
    BASELINE_PROBE_LAUNCH,
    "local baseline_probe_status=$?",
    "printf '.' >&2",
    'return "$baseline_probe_status"',
    "}",
    "baseline_probe_err=$(baseline_probe 2>&1 >/dev/null)",
    "baseline_probe_rc=$?",
    "baseline_probe_err=${baseline_probe_err%.}",
    BASELINE_FETCH_FLAG + "=0",
    'if [ "$baseline_probe_rc" -eq 0 ] && [ -z "$baseline_probe_err" ]; then',
    BASELINE_PROBE_GATE,
    'elif [ "$baseline_probe_rc" -eq 1 ] && [ -z "$baseline_probe_err" ]; then',
    'echo "' + BASELINE_PROBE_NOTE + '"',
    BASELINE_FETCH_FLAG + "=1",
    BASELINE_PROBE_ABSENT_GATE,
    'if [ "${' + BASELINE_PROBE_OPT_OUT + ':-}" != "1" ]; then',
    "failed=1",
    'if [ "${failed_names##*, }" != "baseline-pin" ]; then',
    'failed_names="${failed_names:+${failed_names}, }baseline-pin"',
    "fi",
    'echo "GATE FAILED: baseline-pin (the base comparison did NOT RUN; fetch the '
    'ref as the NOTE above says, or set ' + BASELINE_PROBE_OPT_OUT + '=1 to accept '
    'a run without it)"',
    "echo",
    "fi",
    "else",
    'echo "--- baseline-pin ---"',
    "failed=1",
    'failed_names="${failed_names:+${failed_names}, }baseline-pin"',
    'echo "GATE FAILED: baseline-pin (check_baseline_pin.py --probe-local-base '
    'refs/remotes/origin/main exit ${baseline_probe_rc}, stderr: '
    '${baseline_probe_err})"',
    "echo",
    "fi",
)


def _baseline_probe_lines(executable):
    """The line numbers of the one exact BASELINE_PROBE_BLOCK in executable (a list of
    (line number, stripped code)), and how many times the block occurs."""
    width = len(BASELINE_PROBE_BLOCK)
    starts = [index for index in range(len(executable) - width + 1)
              if tuple(code for number, code in executable[index:index + width])
              == BASELINE_PROBE_BLOCK]
    if len(starts) != 1:
        return (), len(starts)
    return tuple(number for number, code in
                 executable[starts[0]:starts[0] + width]), 1


def _baseline_absent_lines(text):
    """The line numbers of BASELINE_PROBE_ABSENT_GATE inside the one exact
    BASELINE_PROBE_BLOCK of runner text (empty when the block is not there exactly
    once), so a bare baseline-pin gate line anywhere else is never skipped as the
    block's absent branch."""
    executable = [(number, _strip_comment(raw).strip())
                  for number, raw in enumerate(text.splitlines(), 1)]
    executable = [(number, code) for number, code in executable if code]
    numbers, _count = _baseline_probe_lines(executable)
    codes = dict(executable)
    return frozenset(number for number in numbers
                     if codes[number] == BASELINE_PROBE_ABSENT_GATE)


def _baseline_absent_identity():
    """The normalized parity identity of BASELINE_PROBE_ABSENT_GATE, the gate without
    a base, which only the block's absent branch may run."""
    return normalize(_tokenize(BASELINE_PROBE_ABSENT_GATE).value[2:]).value


# The local runner's parallel dispatch (after the maintainer's rulings of 2026-12-15
# to run what can run in parallel): the width check
# (PARALLEL_WIDTH_VARIABLE, or nproc when it is unset; any other value exits 2 before any
# gate), the default width (nproc divided by PARALLEL_DEFAULT_CPU_SHARE, rounded down;
# the override is not divided), the capture directory and its EXIT trap (set after the
# SIGINT and SIGTERM traps, see the handling leg), set +m (job
# control off before any gate starts, even when an exported SHELLOPTS turned it on),
# gate_collect, gate_drain, gate_stop with its SIGINT and SIGTERM traps (SIGTERM to the runner's whole
# process group when the runner leads it, otherwise to the process of every started gate
# not yet collected and to a last background process not yet recorded; before that the
# file stop in the capture directory, and after it a wait for those gates by process id,
# PARALLEL_STOP_MESSAGE on stderr and exit 130 or 143) and the run_gate() that replaces
# the serial one (starting each background gate without job control, so it stays in the
# runner's process group, in a subshell that restores the default SIGINT and SIGQUIT
# handling and exits 143 without starting the gate when the file stop is there, with its
# standard input from
# /dev/null and its stdout and stderr captured to two files, which gate_collect prints on
# the runner's stdout and stderr in that order), admitted only as this exact reviewed block
# (compared line by line after comment stripping and whitespace trimming, contiguous,
# exactly once, at top level after both failure-state initializers and before any other
# run_gate() definition or gate). Its lines are validated by this membership alone, like
# BASELINE_PROBE_BLOCK; every failed and failed_names update in it is the run_gate()
# update. With the block present, GATE_DRAIN_LINE is a scaffold line at top level, and
# it must sit directly before the gitleaks header echo, the first line of
# BASELINE_PROBE_BLOCK and the terminal summary (PARALLEL_DRAIN_ANCHORS): without the
# last, gates still running when the summary reads failed are never collected and
# their failures are lost; without the first two, failure names and output leave
# roster order. parallel_dispatch_problems runs the live block (vector 50).
PARALLEL_WIDTH_VARIABLE = "RUN_ALL_CHECKS_WIDTH"
PARALLEL_WIDTH_MESSAGE = (
    "run_all_checks.sh: the gate width must be a positive integer of at most 9 "
    "digits (" + PARALLEL_WIDTH_VARIABLE + ", or nproc when it is unset); refused: "
    "'{}'")
GATE_DRAIN_LINE = "gate_drain"
GITLEAKS_HEADER_ECHO = 'echo "--- secrets (gitleaks) ---"'
PARALLEL_DEFAULT_CPU_SHARE = 4
PARALLEL_STOP_MESSAGE = (
    "INTERRUPTED: run_all_checks.sh stopped by a signal; every started gate not yet "
    "collected was sent SIGTERM; no result")
PARALLEL_DISPATCH_BLOCK = (
    "gate_cpu_share=1",
    'if [ -n "${' + PARALLEL_WIDTH_VARIABLE + '+set}" ]; then',
    "gate_width=$" + PARALLEL_WIDTH_VARIABLE,
    "else",
    'gate_width=$(nproc) || { echo "run_all_checks.sh: nproc failed; set '
    + PARALLEL_WIDTH_VARIABLE + ' to a positive integer" >&2; exit 2; }',
    "gate_cpu_share={}".format(PARALLEL_DEFAULT_CPU_SHARE),
    "fi",
    "case $gate_width in",
    "'' | 0* | *[!0-9]* | ??????????*)",
    'printf "' + PARALLEL_WIDTH_MESSAGE.format("%s") + '\\n" "$gate_width" >&2',
    "exit 2",
    ";;",
    "esac",
    "gate_width=$((gate_width / gate_cpu_share))",
    "gate_dir=",
    "gate_count=0",
    "gate_next=0",
    "gate_names=()",
    "gate_pids=()",
    "set +m",
    "gate_collect() {",
    'local name="${gate_names[$gate_next]}"',
    "local rc=0",
    "local unread=0",
    'wait "${gate_pids[$gate_next]}" || rc=$?',
    'echo "--- ${name} ---"',
    'cat -- "$gate_dir/$gate_next.out" || unread=1',
    'cat -- "$gate_dir/$gate_next.err" >&2 || unread=1',
    'if [ "$unread" -ne 0 ]; then',
    "failed=1",
    'failed_names="${failed_names:+${failed_names}, }${name}"',
    'echo "GATE FAILED: ${name} (its captured output could not be read; exit ${rc})"',
    'elif [ "$rc" -ne 0 ]; then',
    "failed=1",
    'failed_names="${failed_names:+${failed_names}, }${name}"',
    'echo "GATE FAILED: ${name} (exit ${rc})"',
    "fi",
    "echo",
    "gate_next=$((gate_next + 1))",
    "}",
    "gate_drain() {",
    'while [ "$gate_next" -lt "$gate_count" ]; do',
    "gate_collect",
    "done",
    "}",
    "gate_stop() {",
    "trap '' INT TERM",
    '[ ! -d "$gate_dir" ] || true >"$gate_dir/stop"',
    'if kill -0 -- "-$$" 2>/dev/null; then',
    'kill -s TERM -- "-$$"',
    "else",
    "local index=$gate_next",
    "local last=",
    'while [ "$index" -lt "$gate_count" ]; do',
    'kill -s TERM -- "${gate_pids[$index]}" 2>/dev/null',
    "index=$((index + 1))",
    "done",
    '[ "$gate_count" -eq 0 ] || last=${gate_pids[gate_count - 1]}',
    'if [ -n "${!:-}" ] && [ "$!" != "$last" ]; then',
    'kill -s TERM -- "$!" 2>/dev/null',
    "fi",
    "fi",
    'wait "${gate_pids[@]:gate_next}" ${!:+"$!"} 2>/dev/null',
    'echo "' + PARALLEL_STOP_MESSAGE + '" >&2',
    'exit "$1"',
    "}",
    "trap 'gate_stop 130' INT",
    "trap 'gate_stop 143' TERM",
    'if [ "$gate_width" -gt 1 ]; then',
    "gate_dir=$(mktemp -d) || exit 2",
    '[ -n "$gate_dir" ] || exit 2',
    "trap 'rm -rf -- \"$gate_dir\"' EXIT",
    "fi",
    "run_gate() {",
    'local name="$1"; shift',
    'if [ "$gate_width" -gt 1 ] && [ "$name" != "baseline-pin" ]; then',
    'while [ $((gate_count - gate_next)) -ge "$gate_width" ]; do',
    "gate_collect",
    "done",
    "gate_names[gate_count]=$name",
    '( trap - INT QUIT; [ ! -e "$gate_dir/stop" ] || exit 143; "$@" ) </dev/null '
    '>"$gate_dir/$gate_count.out" 2>"$gate_dir/$gate_count.err" &',
    "gate_pids[gate_count]=$!",
    "gate_count=$((gate_count + 1))",
    "return 0",
    "fi",
    GATE_DRAIN_LINE,
) + EXPECTED_RUN_GATE_BODY[1:] + ("}",)


def _parallel_dispatch_lines(executable):
    """The line numbers of the one exact PARALLEL_DISPATCH_BLOCK in executable (a list
    of (line number, stripped code)), and how many times the block occurs."""
    width = len(PARALLEL_DISPATCH_BLOCK)
    starts = [index for index in range(len(executable) - width + 1)
              if tuple(code for number, code in executable[index:index + width])
              == PARALLEL_DISPATCH_BLOCK]
    if len(starts) != 1:
        return (), len(starts)
    return tuple(number for number, code in
                 executable[starts[0]:starts[0] + width]), 1


def _parallel_drain_findings(executable, probe_lines, terminal_summary_lines):
    """The (line number, message) pairs for each PARALLEL_DRAIN_ANCHORS place that
    GATE_DRAIN_LINE does not directly precede: every gitleaks header echo, the first
    line of the probe block and the first line of the terminal summary (whose absence
    is itself a finding while the dispatch block is present)."""
    anchors = [(number, "the gitleaks block") for number, code in executable
               if code == GITLEAKS_HEADER_ECHO]
    if probe_lines:
        anchors.append((probe_lines[0], "the baseline-pin probe block"))
    if terminal_summary_lines:
        anchors.append((min(terminal_summary_lines), "the terminal summary"))
    else:
        anchors.append((0, "the terminal summary (none recognized)"))
    index_of = {number: index for index, (number, code) in enumerate(executable)}
    findings = []
    for number, label in anchors:
        index = index_of.get(number)
        if index is None or index == 0 or executable[index - 1][1] != GATE_DRAIN_LINE:
            findings.append((number, "with the parallel dispatch block, {} needs {} "
                             "directly before it, so every started gate is collected "
                             "(its failure recorded and its output printed in roster "
                             "order) first".format(label, GATE_DRAIN_LINE)))
    return findings

# Exact executable suffixes that may contain exits. The standalone roster adapter
# validates and removes its final exit 0 and directory binding before extraction.
TERMINAL_SUMMARIES = (
    (
        'if [ "$failed" -ne 0 ]; then',
        BASELINE_FETCH_CHECK_LINE,
        BASELINE_FETCH_ECHO,
        "fi",
        'echo "FAILED GATES: ${failed_names}"',
        'echo "RESULT: FAIL"',
        "exit 1",
        "fi",
        'if [ "$notrun" -ne 0 ]; then',
        'echo "RESULT: FAIL: the gitleaks scan did NOT RUN locally (see above)"',
        "exit 1",
        "fi",
        'echo "RESULT: PASS"',
    ),
    (
        'if [ "$failed" -ne 0 ]; then',
        'echo "FAILED GATES: ${failed_names}"',
        'echo "OPF STANDALONE SUBSET: FAILED"',
        "exit 1",
        "fi",
        'echo "OPF STANDALONE SUBSET: OK"',
    ),
)


def _expansion_spans(code, opener, open_char, close_char):
    """Yield each balanced span of code starting with opener; an unclosed one runs to the end."""
    start = code.find(opener)
    while start != -1:
        depth = 0
        end = len(code)
        for index in range(start + len(opener) - 1, len(code)):
            if code[index] == open_char:
                depth += 1
            elif code[index] == close_char:
                depth -= 1
                if depth == 0:
                    end = index + 1
                    break
        yield code[start:end]
        start = code.find(opener, start + 1)


def _failure_state_expansion(code):
    """Return whether code may assign failure state through a bash expansion."""
    if "$[" in code:
        return True
    if any(FAILURE_STATE_WORD_RE.search(span)
           for span in _expansion_spans(code, "$((", "(", ")")):
        return True
    return any(
        ("[" in span or ":" in span) and FAILURE_STATE_WORD_RE.search(span)
        for span in _expansion_spans(code, "${", "{", "}")
    )


def _abort_expansion(code):
    """Return whether code carries a ${...:?...} abort expansion. When the named
    variable is unset (the disclosed harness-detection trigger), that expansion exits
    the runner mid-roster with a non-zero status, losing the remaining gates and the
    FAILED GATES summary; no line of either real runner uses one. This check runs
    before the run_gate branch, so it also refuses an abort carried inside a
    runtime-value flag, ahead of the gate-word character allowlist that also
    refuses every expansion spelling there, and ahead of the
    MASKED_REF_EXPRESSIONS screen that refuses every unreviewed expression on the
    CI path; a vector 26 fixture pins this rule's own diagnostic and fails
    without it."""
    return any(":?" in span for span in _expansion_spans(code, "${", "{", "}"))


# The only expansion forms a scaffold line may carry: a plain $NAME, ${NAME} or $?.
# Subscripts, offsets, case or :? operators, $(( )), $( ), $[ ] and backquotes are
# all outside it, because bash can assign or abort inside them. The NAME must also
# be one the runner itself sets or manages (name and rc are run_gate() locals,
# gitleaks_rc is set in the gitleaks failure branch, HOME and PATH feed the
# gitleaks lookup): under set -u, a plain expansion of any other, possibly unset,
# variable (x=$BASH_ENV, echo "$stub_log") ends the runner mid-roster with a
# non-zero status. Exact-line membership in RUNNER_SCAFFOLD_LINES already implies
# both properties; this screen is belt and braces behind it, so a future scaffold
# addition cannot widen the expansion surface unreviewed.
_RUNNER_SET_NAMES = frozenset({
    "failed", "notrun", "failed_names", "name", "rc", "gitleaks_rc",
    "HOME", "PATH", "?",
})
_PLAIN_EXPANSION_RE = re.compile(
    r"\$(?:(?P<special>\?)|(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
    r"|\{(?P<braced>[A-Za-z_][A-Za-z0-9_]*)\})")


def _runner_set_expansions(code):
    names = []

    def _collect(match):
        names.append(match.group("name") or match.group("braced") or "?")
        return ""

    remainder = _PLAIN_EXPANSION_RE.sub(_collect, code)
    return ("`" not in code and "$" not in remainder
            and all(name in _RUNNER_SET_NAMES for name in names))


# Python and bash disagree on text boundaries outside printable ASCII:
# str.splitlines() also breaks a line at \v, \f, \x1c, \x1d, \x1e, \x85,
# U+2028 and U+2029, and str.strip() also removes Unicode spaces such as
# U+00A0, while bash breaks lines only at \n and reads each of those bytes as
# an ordinary word character (and YAML parsers differ on \x85, U+2028 and
# U+2029 too). A character outside printable ASCII (0x20-0x7E) plus tab and
# newline therefore refuses the whole file, before any line is split or
# trusted; NUL and CR fall outside the alphabet as well. Both real runners
# and the live workflow are pure printable ASCII plus tab and newline.
_TEXT_FORMAT_RE = re.compile(r"[^\t\n\x20-\x7e]")


def _text_format_diagnostic(text, source):
    match = _TEXT_FORMAT_RE.search(text)
    if match is None:
        return None
    return _diagnostic(
        source,
        text.count("\n", 0, match.start()) + 1,
        "text-format",
        "character {!r} is outside printable ASCII (0x20-0x7E) plus tab and "
        "newline; Python and bash (and YAML parsers) disagree on line and "
        "word boundaries beyond that set, so the file is refused before any "
        "line is trusted".format(match.group()),
    )


# The standalone OPF runner is held to the same grammar as the local runner
# after ONE adaptation, shared by vector 26 and
# tools/selftest_git_fixture_env.py: the validated directory binding and the
# terminal exit 0 are removed and the "$here/ paths are rebased. The
# character screen runs FIRST, on the RAW text: splitlines() below breaks a
# line at the very characters the screen exists to refuse (\v, \f, \x1c,
# \x1d, \x1e, \x85, U+2028, U+2029), and the newline rejoin would erase
# them, so screening only the adapted text would validate lines bash never
# runs.
STANDALONE_SOURCE = "opf/tools/run_all_checks.sh"
# The checked directory binding: dirname's status, then a non-empty name, then
# the cd; each guard exits 2 before any gate (vector 44 runs each guard red).
# The cd runs with CDPATH cleared, so a relative start under a hostile CDPATH
# never resolves into the CDPATH entry (vector 45 runs the bare cd red).
STANDALONE_BINDING_LINES = (
    'dir=$(dirname -- "$0") || exit 2',
    '[ -n "$dir" ] || exit 2',
    'here="$(CDPATH= cd -- "$dir/." && pwd)" || exit 2',
)
LOCAL_BINDING_LINES = (
    'dir=$(dirname -- "$0") || exit 2',
    '[ -n "$dir" ] || exit 2',
    'CDPATH= cd -- "$dir/.." || exit 2',
)
# Neither runner takes arguments: this one line, the same in tools/run_all_checks.sh
# and in opf/tools/run_all_checks.sh (whose adapted text extract_local reads), refuses
# any argument with a usage message on stderr naming the first argument and exit 2,
# before any gate, so a mistaken call such as --help never runs the whole suite or
# subset while the argument is silently ignored. The grammar accepts it only at top
# level before the first gate; vector 49 runs each live runner with arguments in a
# scratch copy and holds a copy of each without the line red.
LOCAL_ARGUMENT_REFUSAL_LINE = (
    '[ "$#" -eq 0 ] || { printf "usage: run_all_checks.sh takes no arguments; '
    "refused argument: '%s'\\n\" \"$1\" >&2; exit 2; }")
LOCAL_ARGUMENT_REFUSAL_MESSAGE = (
    "usage: run_all_checks.sh takes no arguments; refused argument: '{}'")


# ONE byte-level reader for every runner or workflow file this module or
# tools/selftest_git_fixture_env.py reads. Decoding before screening lost
# forbidden characters three separate times, one Python-side layer at a
# time (splitlines(), the adapter's split-and-rejoin, and
# Path.read_text()'s universal-newline translation, which turns \r into \n
# before any text screen can see it), so the screen runs on the RAW BYTES:
# any byte outside printable ASCII (0x20-0x7E) plus tab and newline
# refuses the file before any decode, and the accepted bytes are decoded
# strictly as ASCII, which maps each byte to one character and translates
# no newline. The mirrored text-level screen (_TEXT_FORMAT_RE) stays for
# text that arrives already decoded (fixtures, the adapter).
_BYTE_FORMAT_RE = re.compile(rb"[^\t\n\x20-\x7e]")


def read_runner_text(path, source, reader=None):
    """Read a runner or workflow file as RAW BYTES, refuse any byte outside
    printable ASCII (0x20-0x7E) plus tab and newline, and decode the
    accepted bytes strictly as ASCII with no newline translation. Returns
    (text, diagnostic); exactly one of the two is None."""
    if reader is None:
        reader = Path.read_bytes
    try:
        data = reader(path)
    except OSError as exc:
        return None, _diagnostic(
            source,
            0,
            "read-error",
            "cannot read {} ({})".format(path, type(exc).__name__),
        )
    if not isinstance(data, bytes):
        return None, _diagnostic(
            source,
            0,
            "read-type",
            "reader for {} did not return bytes".format(path),
        )
    match = _BYTE_FORMAT_RE.search(data)
    if match is not None:
        return None, _diagnostic(
            source,
            data.count(b"\n", 0, match.start()) + 1,
            "text-format",
            "byte {!r} is outside printable ASCII (0x20-0x7E) plus tab and "
            "newline; the raw bytes are screened before any decode, so no "
            "newline translation or multi-byte spelling can erase a "
            "forbidden byte ahead of the screen".format(match.group()),
        )
    return data.decode("ascii"), None


def adapt_standalone_runner(text):
    """Return (adapted_text, diagnostic) for the standalone OPF runner;
    exactly one of the two is None. The raw text is screened against the
    character allowlist before any splitlines()."""
    format_diagnostic = _text_format_diagnostic(text, STANDALONE_SOURCE)
    if format_diagnostic is not None:
        return None, format_diagnostic
    lines = text.splitlines()
    width = len(STANDALONE_BINDING_LINES)
    starts = [index for index in range(len(lines))
              if tuple(lines[index:index + width]) == STANDALONE_BINDING_LINES]
    if (len(starts) != 1
            or any(lines.count(line) != 1 for line in STANDALONE_BINDING_LINES)
            or lines[-1:] != ["exit 0"]):
        return None, _diagnostic(
            STANDALONE_SOURCE,
            0,
            "standalone-scaffold",
            "unsupported standalone runner scaffold: expected exactly one "
            "checked directory binding and a terminal exit 0",
        )
    for index in range(starts[0], starts[0] + width):
        lines[index] = "# validated standalone directory binding"
    lines[-1] = "# validated terminal exit"
    return "\n".join(lines).replace('"$here/', '"opf/tools/'), None


def extract_local(text):
    """Extract normalized members from tools/run_all_checks.sh."""
    source = LOCAL_SOURCE
    diagnostics = []
    members = set()
    origins = {}

    if not isinstance(text, str):
        return Extraction(
            frozenset(),
            {},
            (_diagnostic(
                source, 0, "input-type", "input is not text"),),
        )
    format_diagnostic = _text_format_diagnostic(text, source)
    if format_diagnostic is not None:
        return Extraction(frozenset(), {}, (format_diagnostic,))

    code_lines = [(number, _strip_comment(raw).strip())
                  for number, raw in enumerate(text.splitlines(), 1)]
    executable = [(number, code) for number, code in code_lines if code]
    terminal_exits = set()
    terminal_summary_lines = set()
    for summary in TERMINAL_SUMMARIES:
        tail = executable[-len(summary):]
        if tuple(code for number, code in tail) == summary:
            terminal_exits.update(number for number, code in tail
                                  if code.startswith("exit "))
            # The line numbers of the TERMINAL summary tail: the one
            # failed-check frame that may host the FAILED GATES echo is
            # identified by its header sitting here, so a copied or nested
            # frame spelling the same header elsewhere never qualifies.
            terminal_summary_lines.update(number for number, code in tail)
    probe_lines, probe_count = _baseline_probe_lines(executable)
    if probe_count > 1:
        diagnostics.append(_diagnostic(
            source,
            0,
            "baseline-probe-position",
            "the reviewed baseline-pin probe block occurs {} times; it is "
            "admitted exactly once".format(probe_count),
        ))
    dispatch_lines, dispatch_count = _parallel_dispatch_lines(executable)
    if dispatch_count > 1:
        diagnostics.append(_diagnostic(
            source,
            0,
            "parallel-dispatch-position",
            "the reviewed parallel dispatch block occurs {} times; it is "
            "admitted exactly once".format(dispatch_count),
        ))
    dispatch_seen = False

    in_function = False
    function_defined = False
    function_body = []
    if_stack = []
    if_unbalanced = False
    failure_initializers = {
        "failed": "failed=0",
        "failed_names": 'failed_names=""',
    }
    initialized = set()
    gitleaks_updates = set()
    for line_number, raw in enumerate(text.splitlines(), 1):
        if line_number == 1 and raw == "#!/usr/bin/env bash":
            continue

        code = _strip_comment(raw)
        stripped = code.strip()
        if not stripped:
            continue

        if line_number in dispatch_lines:
            # The exact reviewed PARALLEL_DISPATCH_BLOCK: self-balanced, so it opens no
            # frame here. Its first line must sit at top level, outside any function,
            # after both failure-state initializers and before any run_gate()
            # definition or gate; it defines run_gate().
            if line_number == dispatch_lines[0]:
                if (if_stack or in_function or function_defined or members
                        or set(failure_initializers) - initialized):
                    diagnostics.append(_diagnostic(
                        source,
                        line_number,
                        "parallel-dispatch-position",
                        "the reviewed parallel dispatch block is admitted only at "
                        "top level after both failure-state initializers and "
                        "before any run_gate() definition or gate",
                    ))
                function_defined = True
                dispatch_seen = True
            continue

        if in_function:
            if stripped == "}":
                in_function = False
                if tuple(function_body) != EXPECTED_RUN_GATE_BODY:
                    diagnostics.append(_diagnostic(
                        source,
                        line_number,
                        "run-gate-body",
                        "run_gate() body is outside the recognized dispatcher "
                        "shape; refusing to skip unvalidated function content",
                    ))
                function_body = []
            else:
                function_body.append(stripped)
            continue
        if stripped == "run_gate() {":
            if if_stack:
                # bash runs a function definition as one ordinary,
                # successfully-exiting statement, so a definition inside a
                # branch both fills the branch and replaces $?; skipping it
                # uncounted formerly let a copied definition ahead of
                # gitleaks_rc=$? stale that capture, and made a
                # definition-only branch read as empty. The definition is
                # accepted only at top level outside every if frame, where
                # the real runners put it.
                frame = if_stack[-1]
                frame["else_count" if frame["in_else"] else "then_count"] += 1
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "function-position",
                    "run_gate() function definition inside an if branch; a "
                    "definition is accepted only at top level, because bash "
                    "runs it as an ordinary successful statement, filling "
                    "the branch and replacing $?",
                ))
            else:
                # Only a top-level definition satisfies the
                # definition-before-first-invocation check below; an
                # in-branch definition is already refused above.
                function_defined = True
            if dispatch_seen:
                # A later definition would replace the parallel dispatcher's
                # run_gate() part way through the roster.
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "parallel-dispatch-position",
                    "a run_gate() definition after the parallel dispatch block "
                    "replaces its dispatcher; the block's run_gate() is the only "
                    "one admitted with it",
                ))
            in_function = True
            function_body = []
            continue

        if line_number in probe_lines:
            # The exact reviewed BASELINE_PROBE_BLOCK: self-balanced, so it opens no
            # frame here. Its first line must sit at top level after the run_gate()
            # definition and both failure-state initializers, where its failed and
            # ${failed_names} updates and its run_gate calls are well-defined under
            # set -u. Its two run_gate lines are parity members. Its launch line
            # (BASELINE_PROBE_LAUNCH) runs the gate's --probe-local-base, which is not
            # a gate: its tools path is accounted for on that line without becoming a
            # member.
            if stripped == BASELINE_PROBE_LAUNCH:
                origins.setdefault(line_number, set()).add(BASELINE_PROBE_SCRIPT)
            if (line_number == probe_lines[0]
                    and (if_stack or not function_defined
                         or set(failure_initializers) - initialized)):
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "baseline-probe-position",
                    "the reviewed baseline-pin probe block is admitted only at "
                    "top level after the run_gate() definition and both "
                    "failure-state initializers",
                ))
            if stripped in (BASELINE_PROBE_GATE, BASELINE_PROBE_ABSENT_GATE):
                normalized = normalize(_tokenize(stripped).value[2:])
                if normalized.ok:
                    _add_member(
                        members, origins, line_number, normalized.value)
                else:
                    diagnostics.append(_diagnostic(
                        source,
                        line_number,
                        normalized.code,
                        normalized.message,
                    ))
            continue

        # Track if/else/fi branch structure for failure-state updates, the
        # branch-position-checked scaffold lines and the top-level summary
        # blocks. Each frame counts the statements of its open branch, so a
        # duplicate else, an empty then or else branch (both of which bash
        # refuses outright) and a position-checked line in the wrong branch
        # are refused with their own diagnostics. A fi with no open if
        # underflows: record it rather than clamp it away.
        if stripped == "fi":
            if not if_stack:
                if_unbalanced = True
            else:
                frame = if_stack.pop()
                branch = "else" if frame["in_else"] else "then"
                if frame[branch + "_count"] == 0:
                    diagnostics.append(_diagnostic(
                        source,
                        line_number,
                        "branch-structure",
                        "empty {} branch at fi; bash refuses an if block "
                        "with an empty branch, so this is not a shell file "
                        "bash would run".format(branch),
                    ))
        elif stripped.endswith("; then"):
            if if_stack:
                # The whole if block is one statement of the enclosing branch.
                frame = if_stack[-1]
                frame["else_count" if frame["in_else"] else "then_count"] += 1
            if_stack.append({
                "in_else": False,
                "then_count": 0,
                "else_count": 0,
                "home_guard": stripped == HOME_GUARD_LINE,
                "failed_check": (stripped == FAILED_CHECK_LINE
                                 and line_number in terminal_summary_lines),
                "gitleaks": False,
                "gitleaks_rc_set": False,
            })
        elif stripped == "else":
            if if_stack:
                frame = if_stack[-1]
                if frame["in_else"]:
                    diagnostics.append(_diagnostic(
                        source,
                        line_number,
                        "branch-structure",
                        "duplicate else in one if block; bash refuses it, "
                        "so this is not a shell file bash would run",
                    ))
                    continue
                if frame["then_count"] == 0:
                    diagnostics.append(_diagnostic(
                        source,
                        line_number,
                        "branch-structure",
                        "else after an empty then branch; bash refuses an "
                        "if block with an empty branch, so this is not a "
                        "shell file bash would run",
                    ))
                frame["in_else"] = True
        elif if_stack:
            # Any other line is one statement of the innermost open branch;
            # the count also decides gitleaks_rc=$? first-statement placement.
            frame = if_stack[-1]
            frame["else_count" if frame["in_else"] else "then_count"] += 1

        if stripped.endswith("\\"):
            diagnostics.append(_diagnostic(
                source,
                line_number,
                "line-continuation",
                "shell line continuations are outside the supported grammar",
            ))
            continue

        tokenized = _tokenize(stripped)
        if not tokenized.ok:
            diagnostics.append(_diagnostic(
                source,
                line_number,
                tokenized.code,
                tokenized.message,
            ))
            continue
        tokens = tokenized.value

        # bash assigns inside $[ ], $(( )), a ${ } subscript, and a ${ } offset or
        # length, so a line other than a recognized update must not name failure
        # state there, and $[ ] is refused outright. Check quote-removed tokens too:
        # bash removes quotes in arithmetic subscripts and offsets (fai""led=0).
        if (stripped not in GITLEAKS_FAILURE_UPDATES
                and (_failure_state_expansion(stripped)
                     or _failure_state_expansion(" ".join(tokens)))):
            diagnostics.append(_diagnostic(
                source,
                line_number,
                "failure-state-assignment",
                "{!r} may assign failure state through an expansion".format(stripped),
            ))
            continue

        # A ${...:?...} abort expansion is refused on ANY runner line, checked on the
        # quote-removed tokens too; see _abort_expansion. The gitleaks failure updates
        # carry :+ only, so the exemption above never reaches here.
        if _abort_expansion(stripped) or _abort_expansion(" ".join(tokens)):
            diagnostics.append(_diagnostic(
                source,
                line_number,
                "unclassified-line",
                "{!r} carries a ${{...:?...}} abort expansion, outside the "
                "disclosed parity grammar".format(stripped),
            ))
            continue

        if tokens and tokens[0] == "run_gate":
            if not function_defined:
                # bash resolves a function name at invocation time, so a
                # gate line ahead of the (or with no) top-level run_gate()
                # definition calls an undefined name: bash reports the
                # missing command and continues without recording the gate
                # as run or failed, while the roster still reads complete.
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "function-order",
                    "run_gate invoked before its top-level definition; "
                    "bash resolves a function name at invocation time, so "
                    "this gate line calls an undefined name and the runner "
                    "continues without recording the gate",
                ))
            if len(tokens) < 3:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "run-gate-shape",
                    "run_gate needs a label and command",
                ))
                continue
            # ONE rule covers every word of the line, on the quote-removed
            # tokens: a strict character allowlist with no shell
            # metacharacters (GATE_LABEL_RE for the label, GATE_WORD_RE for
            # every other word). Bash expands the line before run_gate runs,
            # and brace ({a,b}), glob (*, ?, [..]) and tilde words expand
            # with no $ in them: an expanded label shifts "$@" and runs a
            # different command, and an expanded argument changes what the
            # gate receives, so any word outside its alphabet is refused.
            if not GATE_LABEL_RE.fullmatch(tokens[1]):
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "run-gate-label",
                    "run_gate label {!r} does not fully match "
                    "[a-z0-9][a-z0-9-]*, the only label alphabet the real "
                    "runners contain; a label outside it can expand before "
                    "run_gate runs".format(tokens[1]),
                ))
                continue
            unsafe = [word for word in tokens[2:]
                      if not GATE_WORD_RE.fullmatch(word)]
            if unsafe:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "run-gate-word",
                    "run_gate word {!r} does not fully match "
                    "[A-Za-z0-9_./=:-]+; a gate word must carry no shell "
                    "metacharacter, expansion, quote or whitespace".format(
                        unsafe[0]),
                ))
                continue
            normalized = normalize(tokens[2:])
            if normalized.ok and normalized.value == _baseline_absent_identity():
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "baseline-probe-position",
                    "the baseline-pin gate without a base is admitted only as "
                    "the absent branch of the reviewed baseline-pin probe block",
                ))
            elif normalized.ok:
                _add_member(
                    members, origins, line_number, normalized.value)
            else:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    normalized.code,
                    normalized.message,
                ))
            continue

        if (len(tokens) >= 4
                and tokens[0] == "if"
                and tokens[-2:] == [";", "then"]
                and tokens[1].lstrip("./") == "gitleaks"):
            if stripped.endswith("; then"):
                if_stack[-1]["gitleaks"] = True
            unsafe = [word for word in tokens[1:-2]
                      if not GATE_WORD_RE.fullmatch(word)]
            if unsafe:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "run-gate-word",
                    "gitleaks gate word {!r} does not fully match "
                    "[A-Za-z0-9_./=:-]+; a gate word must carry no shell "
                    "metacharacter, expansion, quote or whitespace".format(
                        unsafe[0]),
                ))
                continue
            normalized = normalize(tokens[1:-2])
            if normalized.ok:
                _add_member(
                    members, origins, line_number, normalized.value)
            else:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    normalized.code,
                    normalized.message,
                ))
            continue

        # Failure state may be initialized once at top level before any gate, then
        # assigned here only in the gitleaks failure branch (the dispatcher body is
        # validated whole). These rules are lexical and shape-based: together with the
        # exact-line scaffold membership below they reject direct assignments, every
        # assignment, export or echo spelling the real runners do not contain, every
        # non-plain or unlisted-name expansion, every run_gate word outside the
        # gate-line character allowlist (every expanded label, every brace, glob or
        # tilde word, and every runtime-derived flag value, reviewed or not), and
        # every unlisted test shape, not a
        # reset smuggled through content they accept (a gate script, the inherited
        # environment). The
        # self-test exercises the declared scenarios; harness detection and untested
        # environments or failure combinations remain outside its runtime coverage.
        assignments = tokens[1:] if tokens[:1] == ["export"] else tokens
        variable = assignments[0].split("=", 1)[0] if assignments else ""
        if variable in failure_initializers and "=" in assignments[0]:
            initial = (
                not if_stack and not members and variable not in initialized
                and stripped == failure_initializers[variable]
            )
            gitleaks_update = (
                bool(if_stack) and if_stack[-1]["gitleaks"]
                and if_stack[-1]["in_else"]
                and variable not in gitleaks_updates
                and stripped in GITLEAKS_FAILURE_UPDATES
            )
            if initial:
                initialized.add(variable)
            elif gitleaks_update:
                gitleaks_updates.add(variable)
            else:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "failure-state-assignment",
                    "unexpected assignment to {}; failure state must not be reset "
                    "or overwritten".format(variable),
                ))
            continue

        # ALLOWLIST scaffold: a non-gate line must BE one of the exact lines the two
        # real runners contain (RUNNER_SCAFFOLD_LINES plus fi, a position-checked
        # else, and the position-checked set, cd, notrun=0 and terminal-exit
        # shapes), never
        # merely match an assignment, export or echo pattern. Anything else,
        # including any [ ] test outside RUNNER_TEST_LINES (bare or behind if), an
        # assignment such as RANDOM=failed=0 or x=([failed=0]=1) whose value bash
        # would evaluate, and an expansion of a name the runner does not set
        # (x=$BASH_ENV), is unclassified rather than accepted.
        scaffold = False
        if stripped in ("set -uo pipefail", "set -euo pipefail"):
            # Only where the real runners put it: top level, before any gate, where
            # a late -e cannot silently end a partially failed roster.
            scaffold = not if_stack and not members
        elif stripped in LOCAL_BINDING_LINES:
            # Only where the real runner puts them: top level, before any gate. A
            # second binding mid-roster would move the remaining gates to the
            # parent of the repository root when $0 is relative.
            scaffold = not if_stack and not members
        elif stripped == LOCAL_ARGUMENT_REFUSAL_LINE:
            # Only where the real runner puts it: top level, before any gate, so an
            # argument is refused before the first gate runs (vector 49).
            scaffold = not if_stack and not members
        elif stripped == "notrun=0":
            # Only where the real runner puts it: top level, before any gate. A
            # later notrun=0 would clear the NOT RUN state, so its failure could not fire.
            scaffold = not if_stack and not members
        elif stripped == PATH_APPEND_LINE:
            # Only where the real runner puts it: the HOME guard's then branch,
            # which has just proven HOME non-empty. The guard's else branch
            # runs exactly when that proof failed, and outside the guard $HOME
            # may be unset; in both places set -u ends the runner mid-roster.
            in_home_guard = bool(if_stack) and if_stack[-1]["home_guard"]
            if in_home_guard and if_stack[-1]["in_else"]:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "branch-structure",
                    "the PATH append sits in the HOME guard's else branch, "
                    "which runs only when the guard has NOT proven HOME "
                    "non-empty; under set -u an unbound HOME there ends "
                    "the runner mid-roster",
                ))
                continue
            scaffold = in_home_guard
        elif stripped == GITLEAKS_RC_LINE:
            # Only where the real runner puts it: the first statement of the
            # gitleaks failure branch, where $? is still the gitleaks exit
            # code. Any earlier statement in that branch replaces $?, and any
            # other placement captures an unrelated status; either way the
            # line vouches for a variable the exit-code echo below then
            # trusts. This line was already counted into its branch above,
            # so first-statement means a count of exactly one.
            in_failure = (bool(if_stack) and if_stack[-1]["gitleaks"]
                          and if_stack[-1]["in_else"])
            if in_failure and if_stack[-1]["else_count"] != 1:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "branch-structure",
                    "gitleaks_rc=$? is not the first statement of the "
                    "gitleaks failure branch, so $? is no longer the "
                    "gitleaks exit code",
                ))
                continue
            scaffold = in_failure
            if scaffold:
                if_stack[-1]["gitleaks_rc_set"] = True
        elif stripped == GITLEAKS_FAILED_ECHO:
            # Only after gitleaks_rc is captured in the same failure branch.
            # Anywhere else ${gitleaks_rc} is unbound, and set -u then ends
            # the runner mid-roster, losing the remaining gates and the
            # FAILED GATES list.
            scaffold = (bool(if_stack) and if_stack[-1]["gitleaks"]
                        and if_stack[-1]["in_else"]
                        and if_stack[-1]["gitleaks_rc_set"])
        elif stripped == FAILED_GATES_ECHO:
            # Only where the real runners put it: the then branch of the
            # TERMINAL failed check, the frame whose header sits in the
            # terminal summary tail, after the top-level failed_names
            # initializer. A copied or nested frame spelling the same
            # header is never the terminal frame, so its echo stays
            # unclassified. Anywhere earlier,
            # ${failed_names} can be unbound, and set -u then ends the
            # runner at this line, losing the whole roster.
            scaffold = (bool(if_stack) and if_stack[-1]["failed_check"]
                        and not if_stack[-1]["in_else"]
                        and "failed_names" in initialized)
        elif stripped == GATE_DRAIN_LINE:
            # Only with the parallel dispatch block above it (which defines
            # gate_drain) and only at top level; _parallel_drain_findings below
            # requires it before the gitleaks block, the probe block and the summary.
            scaffold = dispatch_seen and not if_stack
        elif stripped in (BASELINE_FETCH_CHECK_LINE, BASELINE_FETCH_ECHO):
            # Only where the real runner puts them: the fetch check and its echo
            # inside the recognized terminal summary tail (the first statement of
            # its failed branch), whose exact match fixes their position. Anywhere
            # else they are unclassified.
            scaffold = line_number in terminal_summary_lines
        elif stripped in RUNNER_SCAFFOLD_LINES:
            # Exact membership decides; the named-expansion screen is belt and
            # braces so a future scaffold addition cannot widen the expansion
            # surface unreviewed.
            scaffold = (_runner_set_expansions(stripped)
                        and _runner_set_expansions(" ".join(tokens)))
        elif stripped == "fi":
            # A top-level stray fi is recorded as an underflow above and refused
            # through the unbalanced-if diagnostic.
            scaffold = True
        elif stripped == "else":
            # Only inside an open if block, where the real runners put it; a
            # duplicate else in the same block is refused above. A bare then
            # or done is not a line either real runner contains, so neither
            # is accepted anywhere.
            scaffold = bool(if_stack)
        elif line_number in terminal_exits and len(if_stack) == 1:
            scaffold = True
        elif stripped in RUNNER_TEST_LINES:
            scaffold = True

        if not scaffold:
            diagnostics.append(_diagnostic(
                source,
                line_number,
                "unclassified-line",
                "shell line is outside the disclosed parity grammar: "
                "{!r}".format(stripped),
            ))

    if in_function:
        diagnostics.append(_diagnostic(
            source,
            0,
            "function-span",
            "run_gate function is not closed",
        ))

    if if_stack or if_unbalanced:
        diagnostics.append(_diagnostic(
            source,
            0,
            "unbalanced-if",
            "unbalanced if/fi nesting; the shell file is not well-formed",
        ))

    for variable in sorted(set(failure_initializers) - initialized):
        diagnostics.append(_diagnostic(
            source,
            0,
            "failure-state-assignment",
            "missing initial {}".format(failure_initializers[variable]),
        ))

    if dispatch_seen:
        for number, message in _parallel_drain_findings(
                executable, probe_lines, terminal_summary_lines):
            diagnostics.append(_diagnostic(
                source, number, "parallel-dispatch-drain", message))

    diagnostics.extend(_shadow_check(text, source, origins))
    return Extraction(
        frozenset(members),
        origins,
        _dedupe_diagnostics(diagnostics),
        tuple(_local_shard_repeats(code_lines, origins)),
    )


def _yaml_feature_error(code):
    if code in ("---", "..."):
        return "multi-document YAML is outside the supported subset"
    if (re.search(
            r"(?:^|[\s:\-])(?:&|\*)[A-Za-z_][A-Za-z0-9_-]*",
            code)
            or "<<:" in code):
        return (
            "YAML anchors, aliases, and merge keys are outside the "
            "supported subset"
        )
    if re.search(r":\s*![A-Za-z_]", code):
        return "YAML tags are outside the supported subset"
    return None


def _classify_ci_command(
        command,
        source,
        line_number,
        block,
        members,
        origins,
        diagnostics,
        job_members=None,
        job=None):
    stripped = command.strip()
    if not stripped or stripped.startswith("#"):
        return

    if "${{" in stripped:
        diagnostics.append(_diagnostic(
            source,
            line_number,
            "workflow-expression",
            "a GitHub expression inside run: is not statically evaluable",
        ))
        return

    if "tools/run_all_checks.sh" in stripped:
        diagnostics.append(_diagnostic(
            source,
            line_number,
            "circular-runner",
            "invoking or sourcing tools/run_all_checks.sh makes parity "
            "circular",
        ))
        return

    if (block and stripped in SCOPE_DECIDE_RUN_LINES and source == CI_SOURCE
            and job == SCOPE_JOB_ID):
        # The pinned scope-job lines (SCOPE_JOB): the base-copy extractions, the
        # base-copy launches and the output writes, each admitted only as the exact
        # reviewed spelling the scope-job pin holds in place, and only inside the
        # scope job of quality.yml (anywhere else the generic grammar judges them).
        # Each git show line names its tool, so that path is recorded as this line's
        # extraction origin for the shadow scan; no parity member is added (no local
        # leg runs --ci-decide or a tree read, and the self-test member comes from
        # its own step).
        if stripped == SCOPE_DECIDE_SHOW_LINE:
            origins.setdefault(line_number, set()).add(
                "tools/ci_site_scope.py")
        if stripped == PUSH_DEDUPE_SHOW_LINE:
            origins.setdefault(line_number, set()).add("tools/ci-status.sh")
        return

    tokenized = _tokenize(stripped)
    if not tokenized.ok:
        diagnostics.append(_diagnostic(
            source,
            line_number,
            tokenized.code,
            tokenized.message,
        ))
        return
    tokens = tokenized.value

    if (tokens
            and (tokens[0] in INTERPRETERS
                 or tokens[0] in SHELLS
                 or tokens[0].lstrip("./") == "gitleaks")):
        normalized = normalize(
            tokens, raws=_raw_lexemes(stripped, tokens))
        if normalized.ok:
            _add_member(
                members, origins, line_number, normalized.value,
                job_members)
        else:
            diagnostics.append(_diagnostic(
                source,
                line_number,
                normalized.code,
                normalized.message,
            ))
        return

    benign = False
    if (not block
            and stripped
            == "git config --global core.autocrlf true"):
        benign = True
    elif block and stripped == "set -euo pipefail":
        benign = True
    elif (block
            and len(tokens) == 1
            and ASSIGN_RE.fullmatch(tokens[0])
            and not _contains_unsafe_substitution(stripped)):
        benign = True
    elif (block
            and tokens
            and tokens[0] in ("curl", "tar")
            and _safe_simple(tokens)):
        benign = True
    elif (block
            and re.fullmatch(
                r"echo .+ \| sha256sum -c -", stripped)):
        benign = True
    elif (block
            and tokens
            and tokens[0] == "echo"
            and _safe_simple(tokens)):
        benign = True
    elif (block
            and tokens
            and tokens[0] == "if"
            and len(tokens) >= 4
            and tokens[1] == "["
            and tokens[-2:] == [";", "then"]
            and _safe_simple(tokens[:-2])):
        benign = not _contains_unsafe_substitution(stripped)
    elif (block
            and stripped
            == 'elif git rev-parse --verify --quiet "HEAD^" '
               '>/dev/null; then'):
        benign = True
    elif block and stripped in ("else", "fi"):
        benign = True
    elif block and stripped == "exit 1":
        # The line asks for a failing exit; the module docstring names, under
        # "Not checked", what can override it.
        benign = True
    elif (block
            and tokens[:2] == ["git", "rev-parse"]
            and _safe_simple(tokens)):
        benign = True

    if not benign:
        diagnostics.append(_diagnostic(
            source,
            line_number,
            "unclassified-command",
            "workflow command is outside the disclosed parity grammar: "
            "{!r}".format(stripped),
        ))


def _classify_uses(value, source, line_number, diagnostics):
    value = value.strip()
    if "${{" in value:
        diagnostics.append(_diagnostic(
            source,
            line_number,
            "dynamic-uses",
            "uses: value is dynamic",
        ))
    elif not re.fullmatch(
            r"actions/(?:checkout|setup-python)@[^\s]+", value):
        diagnostics.append(_diagnostic(
            source,
            line_number,
            "unknown-uses",
            "uses: {!r} may hide a gate and is not an allowed "
            "infrastructure action".format(value),
        ))


def _unquote(value):
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _needs_ids(job, fields, source, diagnostics):
    """Return the job ids a job's needs: names, in order, or None when absent."""
    entry = fields.get("needs")
    if entry is None:
        return None
    line_number, value = entry
    items = fields.get("needs-items", [])
    raw = []
    if value:
        if items:
            diagnostics.append(_diagnostic(
                source,
                items[0][0],
                "needs-shape",
                "job {!r} needs: has both a value and list items".format(job),
            ))
        if value.startswith("[") and value.endswith("]"):
            raw = [(line_number, part) for part in value[1:-1].split(",")]
        else:
            raw = [(line_number, value)]
    else:
        for item_number, item in items:
            if not item.startswith("- "):
                diagnostics.append(_diagnostic(
                    source,
                    item_number,
                    "needs-shape",
                    "job {!r} needs: line {!r} is not a list item".format(
                        job, item),
                ))
                continue
            raw.append((item_number, item[2:]))
    ids = []
    for item_number, part in raw:
        name = _unquote(part.strip())
        if not JOB_ID_RE.fullmatch(name):
            diagnostics.append(_diagnostic(
                source,
                item_number,
                "needs-shape",
                "job {!r} needs: entry {!r} is not a plain job id".format(
                    job, part.strip()),
            ))
            continue
        ids.append(name)
    return ids


def _result_masking_findings(job_ids, job_fields):
    """Return a finding for every RESULT_MASKING_JOB_KEYS key on any job."""
    findings = []
    for job in job_ids:
        for line_number, key in job_fields[job].get("masking", ()):
            findings.append(Finding(
                "required-status",
                job,
                "job {!r} carries {}: at line {}; {}, so a failed gate can "
                "leave the required status green".format(
                    job, key, line_number, RESULT_MASKING_JOB_KEYS[key]),
            ))
    return findings


def _step_shell_findings(steps):
    """Return a finding for every step with a run: key and no STEP_SHELL_LINE;
    the message names the workflow holding the step (module docstring, Step
    shell)."""
    findings = []
    for step in steps:
        if step["run"] and not step["shell"]:
            findings.append(Finding(
                "required-status",
                step["job"],
                "step {!r} at line {} in job {!r} of {} has a run: key "
                "without {}; a workflow or job defaults.run.shell would then "
                "choose the program its command runs under, so the gate need "
                "not run or fail its step".format(
                    step["name"], step["line"], step["job"], step["source"],
                    STEP_SHELL_LINE),
            ))
    return findings


def _aggregator_shape_findings(aggregator, lines, start):
    """Compare the job whose id is on lines[start] with REQUIRED_STATUS_JOB.

    Blank and whole-line comment lines are skipped, and a needs: key at the job
    property indent, with every more-indented line under it, reads as
    REQUIRED_STATUS_NEEDS_SLOT. Any other line is compared exactly."""
    body = []
    in_needs = False
    for index in range(start + 1, len(lines)):
        raw = lines[index]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if indent <= 2:
            break
        if in_needs and indent > 4:
            continue
        in_needs = indent == 4 and stripped.startswith("needs:")
        body.append(
            (index + 1, REQUIRED_STATUS_NEEDS_SLOT if in_needs else raw))
    for position in range(max(len(body), len(REQUIRED_STATUS_JOB))):
        got = body[position] if position < len(body) else None
        want = (REQUIRED_STATUS_JOB[position]
                if position < len(REQUIRED_STATUS_JOB) else None)
        if got is None or got[1] != want:
            return [Finding(
                "required-status",
                aggregator,
                "job {!r} departs from the pinned Quality gates job "
                "(REQUIRED_STATUS_JOB) at {}: got {!r}, expected {!r}; only "
                "the pinned step is known to fail unless every needed "
                "result is success".format(
                    aggregator,
                    "the end of the job" if got is None
                    else "line {}".format(got[0]),
                    None if got is None else got[1].strip(),
                    None if want is None else want.strip()),
            )]
    return []


def _scope_job_shape_findings(lines, start, source):
    """Compare the scope job's body (the lines after its job-id line on lines[start])
    with SCOPE_JOB, blank and whole-line comment lines skipped, every other line
    exactly. Any departure is a lane finding: the job's outputs:, env: and steps are
    what choose which copy of tools/ci_site_scope.py decides the fast lane and which
    inputs it reads, so none of them may drift unreviewed."""
    body = []
    for index in range(start + 1, len(lines)):
        raw = lines[index]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if indent <= 2:
            break
        body.append((index + 1, raw))
    for position in range(max(len(body), len(SCOPE_JOB))):
        got = body[position] if position < len(body) else None
        want = SCOPE_JOB[position] if position < len(SCOPE_JOB) else None
        if got is None or got[1] != want:
            return [Finding(
                "lane",
                SCOPE_JOB_ID,
                "the scope job of {} departs from the pinned scope job "
                "(SCOPE_JOB) at {}: got {!r}, expected {!r}; only the pinned "
                "body is known to decide the fast lane with the base "
                "commit's copy of the scope tool".format(
                    source,
                    "the end of the job" if got is None
                    else "line {}".format(got[0]),
                    None if got is None else got[1].strip(),
                    None if want is None else want.strip()),
            )]
    return []


def _required_status_findings(
        job_ids, job_fields, lines, source, diagnostics):
    """Flag a result-masking key on any job; in a multi-job workflow, also
    require one job named REQUIRED_STATUS_NAME, shaped exactly as
    REQUIRED_STATUS_JOB, whose needs: lists every other job exactly once
    (module docstring, REQUIRED STATUS)."""
    findings = _result_masking_findings(job_ids, job_fields)
    if len(job_ids) < 2:
        return findings
    named = [
        job for job in job_ids
        if _unquote(job_fields[job].get("name", (0, ""))[1])
        == REQUIRED_STATUS_NAME
    ]
    if len(named) != 1:
        findings.append(Finding(
            "required-status",
            REQUIRED_STATUS_NAME,
            "a workflow with more than one job needs exactly one job named "
            "{!r}, the one required status; found {}".format(
                REQUIRED_STATUS_NAME, len(named)),
        ))
        return findings
    aggregator = named[0]
    if job_fields[aggregator].get("if", (0, ""))[1] != "always()":
        findings.append(Finding(
            "required-status",
            aggregator,
            "job {!r} must carry if: always(); otherwise a failed or "
            "cancelled needed job skips it, and GitHub reads a skipped "
            "required job as passing".format(aggregator),
        ))
    findings.extend(_aggregator_shape_findings(
        aggregator, lines, job_fields[aggregator]["start"]))
    needs = _needs_ids(aggregator, job_fields[aggregator], source, diagnostics)
    needs = [] if needs is None else needs
    others = [job for job in job_ids if job != aggregator]
    for job in others:
        if job not in needs:
            findings.append(Finding(
                "required-status",
                job,
                "job {!r} is not in the needs: of {!r}, so its failure "
                "cannot turn the required status red".format(job, aggregator),
            ))
    for job in sorted(set(needs)):
        if job not in others:
            findings.append(Finding(
                "required-status",
                job,
                "the needs: of {!r} names {!r}, which is not another job in "
                "this workflow".format(aggregator, job),
            ))
        if needs.count(job) > 1:
            findings.append(Finding(
                "required-status",
                job,
                "the needs: of {!r} lists {!r} more than once".format(
                    aggregator, job),
            ))
    return findings


def _top_level_block(lines, key):
    """Return the raw lines of the first top-level key block, from its key line to
    the next top-level line, blank and whole-line comment lines dropped; None when
    the workflow carries no such key."""
    block = None
    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if raw[:1] not in (" ", "\t"):
            if block is not None:
                break
            code = _strip_comment(raw).strip()
            if (code.split(":", 1)[0] if ":" in code else code) == key:
                block = [raw]
            continue
        if block is not None:
            block.append(raw)
    return None if block is None else tuple(block)


def _lane_findings(job_ids, job_fields, lines, source, job_members):
    """Require the pinned concurrency: block in quality.yml, every HEAVY_JOBS
    job present there with the pinned if: on it, every HEAVY_COMMANDS member in
    a job carrying that pinned if:, and hold every job-level if: other than the
    quality.yml Quality gates job's, continuation lines included, to the pinned
    lane text (module docstring, LANES)."""
    findings = []
    block = _top_level_block(lines, "concurrency")
    if source == CI_SOURCE:
        for job in sorted(HEAVY_JOBS - set(job_fields)):
            findings.append(Finding(
                "lane",
                job,
                "heavy job {!r} is missing from {}; every HEAVY_JOBS job must "
                "be present and carry the pinned HEAVY_JOB_IF_LINE, so no "
                "removal or rename lets its lane run without the "
                "if:".format(job, source),
            ))
        if HEAVY_JOBS & set(job_fields) and SCOPE_JOB_ID not in job_fields:
            findings.append(Finding(
                "lane",
                SCOPE_JOB_ID,
                "the scope job {!r} is missing from {}; the pinned "
                "HEAVY_JOB_IF_LINE reads needs.scope.outputs.site_only, so "
                "without the scope job the fast lane reads an empty output "
                "and never engages, and the site-only skip is "
                "unreviewable".format(SCOPE_JOB_ID, source),
            ))
        for job in sorted(HEAVY_JOBS & set(job_fields)):
            if job_fields[job].get("needs", (0, ""))[1] != SCOPE_JOB_ID:
                findings.append(Finding(
                    "lane",
                    job,
                    "heavy job {!r} of {} does not carry needs: scope; the "
                    "pinned HEAVY_JOB_IF_LINE reads "
                    "needs.scope.outputs.site_only, which is empty without "
                    "the needs: edge, so the fast lane silently never "
                    "engages".format(job, source),
                ))
        if SCOPE_JOB_ID in job_fields:
            findings.extend(_scope_job_shape_findings(
                lines, job_fields[SCOPE_JOB_ID]["start"], source))
        # The push dedupe reads each heavy job by its name (PUSH_DEDUPE_JOB_NAMES),
        # so each heavy job present must carry exactly its HEAVY_JOB_NAMES name: a
        # renamed heavy job would only stop the read from matching (the full suite
        # runs), and this live rule keeps the names the read requires and the
        # workflow's names one table. A matrix leg the read does not name would be
        # skipped on a proven push without proof, so the matrix job must carry
        # exactly the pinned strategy: block (a missing block is a finding too) and
        # runs-on: ${{ matrix.os }}, so each named leg runs on its own platform.
        for job in sorted(HEAVY_JOBS & set(job_fields)):
            name = _unquote(job_fields[job].get("name", (0, ""))[1])
            if name != HEAVY_JOB_NAMES[job]:
                findings.append(Finding(
                    "lane",
                    job,
                    "heavy job {!r} of {} is named {!r}, not the pinned "
                    "HEAVY_JOB_NAMES name {!r} the push dedupe tree read "
                    "requires".format(job, source, name, HEAVY_JOB_NAMES[job])))
        if BYTE_CANON_MATRIX_JOB in job_fields:
            start = job_fields[BYTE_CANON_MATRIX_JOB]["start"]
            strategy = []
            runs_on = []
            inside = False
            for raw in lines[start + 1:]:
                stripped = raw.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                indent = len(raw) - len(raw.lstrip(" "))
                if indent <= 2:
                    break
                if indent == 4:
                    inside = stripped.startswith("strategy:")
                    if stripped.startswith("runs-on:"):
                        runs_on.append(raw)
                if inside:
                    strategy.append(raw)
            if runs_on != [BYTE_CANON_MATRIX_RUNS_ON]:
                findings.append(Finding(
                    "lane",
                    BYTE_CANON_MATRIX_JOB,
                    "the runs-on: of {!r} in {} is {!r}, not the pinned {!r}; "
                    "each leg the push dedupe tree read names must run on its "
                    "own platform".format(
                        BYTE_CANON_MATRIX_JOB, source, runs_on,
                        BYTE_CANON_MATRIX_RUNS_ON)))
            if tuple(strategy) != BYTE_CANON_MATRIX_STRATEGY:
                findings.append(Finding(
                    "lane",
                    BYTE_CANON_MATRIX_JOB,
                    "the strategy: of {!r} in {} departs from the pinned "
                    "BYTE_CANON_MATRIX_STRATEGY: got {!r}; the push dedupe "
                    "tree read names exactly the legs {}".format(
                        BYTE_CANON_MATRIX_JOB, source, strategy,
                        ", ".join(BYTE_CANON_MATRIX_OS))))
    if block is None and source == CI_SOURCE:
        findings.append(Finding(
            "lane",
            "concurrency",
            "{} carries no top-level concurrency: block; the pinned "
            "CONCURRENCY_BLOCK is required, so a newer run of a pull request "
            "cancels its superseded run".format(source),
        ))
    elif block is not None and source != CI_SOURCE:
        findings.append(Finding(
            "lane",
            "concurrency",
            "{} carries a top-level concurrency: block; only {} carries one, "
            "the pinned CONCURRENCY_BLOCK, so no other workflow's run is "
            "cancelled on a live head".format(source, CI_SOURCE),
        ))
    elif block is not None and block != CONCURRENCY_BLOCK:
        findings.append(Finding(
            "lane",
            "concurrency",
            "the top-level concurrency: block of {} departs from the pinned "
            "CONCURRENCY_BLOCK: got {!r}; only the pinned block is known to "
            "cancel a pull request run alone and never a push-to-main "
            "run".format(
                source, list(block)),
        ))
    for job in job_ids:
        fields = job_fields[job]
        if "concurrency" in fields["keys"]:
            findings.append(Finding(
                "lane",
                job,
                "job {!r} of {} carries a job-level concurrency: key, which can "
                "cancel the job in a push-to-main run; only the pinned "
                "top-level CONCURRENCY_BLOCK is accepted".format(job, source),
            ))
        if "if" in fields:
            # The whole value: the key's own line and every continuation line.
            value = [lines[fields["if"][0] - 1]] + [
                text for _number, text in fields.get("if-continued", ())]
        else:
            value = None
        heavy_members = sorted(
            identity for identity in job_members.get(job, ())
            if identity in HEAVY_COMMANDS)
        if heavy_members and value != [HEAVY_JOB_IF_LINE]:
            findings.append(Finding(
                "lane",
                job,
                "job {!r} of {} runs heavy member(s) {} without the pinned "
                "job-level HEAVY_JOB_IF_LINE, so they would run on every "
                "pull request".format(
                    job, source, ", ".join(heavy_members)),
            ))
        if (source == CI_SOURCE
                and _unquote(fields.get("name", (0, ""))[1])
                == REQUIRED_STATUS_NAME):
            continue
        if value is None:
            if source == CI_SOURCE and job in HEAVY_JOBS:
                findings.append(Finding(
                    "lane",
                    job,
                    "heavy job {!r} of {} carries no job-level if:; the pinned "
                    "HEAVY_JOB_IF_LINE is required, so the job runs only on a "
                    "push and on a merge-train-* pull request of this "
                    "repository".format(job, source),
                ))
            continue
        if source != CI_SOURCE or job not in HEAVY_JOBS:
            findings.append(Finding(
                "lane",
                job,
                "job {!r} of {} carries a job-level if: at line {}, but it is "
                "not a heavy job of {} (HEAVY_JOBS), so it would be skipped "
                "where it must run".format(
                    job, source, fields["if"][0], CI_SOURCE),
            ))
        elif value != [HEAVY_JOB_IF_LINE]:
            findings.append(Finding(
                "lane",
                job,
                "the job-level if: of heavy job {!r} at line {} departs from "
                "the pinned HEAVY_JOB_IF_LINE: got {!r}; only the pinned line, "
                "with no continuation line, is known to run the job on a push "
                "and on a merge-train-* pull request of this repository "
                "alone".format(
                    job, fields["if"][0],
                    " ".join(text.strip() for text in value)),
            ))
    return findings


def _edit_event_types(lines, source, diagnostics):
    """Return {event: types} for each EDIT_EVENTS trigger of the top-level on:,
    or None when the file has no top-level on: line at all.

    The shapes read are those the module docstring lists (TRIGGER); any
    other shape under an edit event appends a trigger-shape diagnostic."""
    events = {}
    typed = set()

    def refuse(line_number, message):
        diagnostics.append(_diagnostic(
            source, line_number, "trigger-shape", message))

    def names(line_number, value):
        if value.startswith("[") and value.endswith("]"):
            parts = [_unquote(part.strip()) for part in value[1:-1].split(",")]
        else:
            parts = [_unquote(value)]
        if not all(JOB_ID_RE.fullmatch(part) for part in parts):
            refuse(line_number, "{!r} is not a plain name or a one-line list "
                   "of plain names".format(value))
            return ()
        return tuple(parts)

    def is_on_spelling(key):
        # The spellings THIS HELPER recognizes as naming the top-level on
        # key: plain, quoted with plain quotes around the two literal
        # characters, a one-line tag such as !!str before it, a one-line
        # explicit '?' key, or one with whitespace around it. Each
        # non-plain spelling among these is refused below, never read.
        # Spellings YAML also reads as this key but that this
        # helper does NOT recognize fall through here (a double-quoted
        # escape spelling such as "o\x6e", an anchored key such as &a on,
        # a verbatim-tag form, a multi-line explicit '?' key, and a BOM
        # before on); the strict top-level parser refuses each of them
        # (unknown-top-key, yaml-feature or text-format, exit 2), never
        # reads them. The 35v vectors pin each end to end.
        candidate = key.strip()
        if candidate[:1] == "?" and candidate[1:2] in ("", " "):
            candidate = candidate[1:].strip()
        if candidate[:1] == "!":
            candidate = candidate.partition(" ")[2].strip()
        return _unquote(candidate) == "on"

    start = None
    for index, raw in enumerate(lines):
        code = _strip_comment(raw)
        if code[:1] in ("", " "):
            continue
        stripped = code.strip()
        key, colon, raw_rest = stripped.partition(":")
        if not is_on_spelling(key):
            continue
        # The top-level on: header is held to the same strict key
        # rule as every key below it, BEFORE its value is read: a bare on (no
        # colon anywhere on the line), a non-plain spelling, and a colon with
        # no space after it each hide or change the trigger block YAML and
        # GitHub read, so each is cannot-evaluate, never a pass and never an
        # IndexError.
        if not colon:
            refuse(index + 1, "top-level line {!r} names on without a colon "
                   "(a bare scalar or an explicit '?' key), so this rule "
                   "cannot read the on: block".format(stripped))
            return events
        if key != "on":
            refuse(index + 1, "top-level on: key {!r} is not the plain "
                   "spelling on (a quoted key, a tag such as !!str, an "
                   "explicit '?' key, and whitespace before the colon are "
                   "refused)".format(key))
            return events
        if raw_rest and not raw_rest.startswith(" "):
            refuse(index + 1, "on: has no space after its colon; YAML reads "
                   "the line as one plain scalar, not a key")
            return events
        start = index
        break
    if start is None:
        return None
    value = _strip_comment(lines[start]).split(":", 1)[1].strip()
    if value:
        for event in names(start + 1, value):
            if event in EDIT_EVENTS:
                events[event] = DEFAULT_PULL_REQUEST_TYPES
        return events
    event = None
    in_types = False
    seen_child = False
    property_seen = False
    for index in range(start + 1, len(lines)):
        code = _strip_comment(lines[index])
        if not code.strip():
            continue
        indent = len(code) - len(code.lstrip(" "))
        if indent == 0:
            break
        stripped = code.strip()
        key, colon, raw_rest = stripped.partition(":")
        # YAML reads a colon as a mapping indicator only when a space follows
        # it or it ends the line; types:[...] is one plain scalar, not a key.
        spaced = not raw_rest or raw_rest.startswith(" ")
        rest = raw_rest.strip()
        if not seen_child:
            seen_child = True
            if indent != 2:
                refuse(index + 1, "the first line under on: is at indent "
                       "{}; the on: block's events are read only at indent "
                       "2".format(indent))
        if indent in (1, 3):
            refuse(index + 1, "line {!r} under on: is at indent {}; events "
                   "are read only at indent 2".format(stripped, indent))
        elif indent == 2:
            in_types = False
            property_seen = False
            event = None
            if not colon:
                refuse(index + 1, "line {!r} at indent 2 under on: has no "
                       "colon, so YAML does not read it as an event "
                       "key".format(stripped))
            elif _unquote(key) != key:
                refuse(index + 1, "quoted on: key {!r}".format(key))
            elif key != key.rstrip():
                refuse(index + 1, "on: key {!r} holds whitespace before its "
                       "colon".format(key))
            elif not JOB_ID_RE.fullmatch(key):
                refuse(index + 1, "on: key {!r} is not a plain name (an "
                       "explicit '?' key, a tag such as !!str, and every "
                       "other non-plain spelling are refused)".format(key))
            elif not spaced:
                refuse(index + 1, "on: key {!r} has no space after its "
                       "colon; YAML reads the line as one plain scalar, not "
                       "a key".format(key))
            else:
                event = key if key in EDIT_EVENTS else None
                if event is not None:
                    if event in events:
                        refuse(index + 1, "on: declares {} more than "
                               "once".format(event))
                    elif rest:
                        refuse(index + 1, "{}: value {!r} is outside the "
                               "recognized trigger shapes".format(
                                   event, rest))
                    events[event] = DEFAULT_PULL_REQUEST_TYPES
        elif event is None:
            continue
        elif indent == 4:
            in_types = False
            property_seen = True
            if stripped.startswith("- "):
                refuse(index + 1, "sequence item {!r} at indent 4 under {} "
                       "(an indentless sequence); block-list items are read "
                       "only at indent 6 under types:".format(stripped, event))
            elif not colon:
                refuse(index + 1, "line {!r} under {} has no key".format(
                    stripped, event))
            elif _unquote(key) != key:
                refuse(index + 1, "quoted key {!r} under {}".format(
                    key, event))
            elif key != key.rstrip():
                refuse(index + 1, "key {!r} under {} holds whitespace before "
                       "its colon".format(key, event))
            elif not JOB_ID_RE.fullmatch(key):
                refuse(index + 1, "key {!r} under {} is not a plain name (an "
                       "explicit '?' key, a tag such as !!str, and every "
                       "other non-plain spelling are refused)".format(
                           key, event))
            elif not spaced:
                refuse(index + 1, "key {!r} under {} has no space after its "
                       "colon; YAML reads the line as one plain scalar, not "
                       "a key".format(key, event))
            else:
                in_types = key == "types"
                if in_types:
                    if event in typed:
                        refuse(index + 1, "{} declares types: more than "
                               "once".format(event))
                    typed.add(event)
                    events[event] = names(index + 1, rest) if rest else ()
                    in_types = not rest
        elif indent == 6 and in_types and stripped.startswith("- "):
            events[event] += names(index + 1, stripped[2:].strip())
        elif not in_types and indent > 4 and property_seen:
            continue
        else:
            refuse(index + 1, "line {!r} under {} is outside the recognized "
                   "trigger shapes".format(stripped, event))
    return events


def _quality_trigger_findings(events, source):
    """Hold quality.yml's pull_request types to QUALITY_PULL_REQUEST_TYPES
    and refuse pull_request_target there (module docstring, TRIGGER). An
    on: block with no pull_request event is a finding too, and so is a file
    with no top-level on: line (events is None)."""
    if source != CI_SOURCE:
        return []
    if events is None:
        return [Finding(
            "trigger",
            source,
            "{} has no top-level on: line: the label the merge lane applies "
            "to the train pull request then schedules no Quality run, so a "
            "train head gets none".format(source),
        )]
    findings = []
    types = events.get("pull_request")
    if types is None:
        findings.append(Finding(
            "trigger",
            source,
            "{} has no pull_request event: the label the merge lane applies "
            "to the train pull request then schedules no Quality run, so a "
            "train head gets none either".format(source),
        ))
    elif types != QUALITY_PULL_REQUEST_TYPES:
        findings.append(Finding(
            "trigger",
            source,
            "{} lists pull_request types [{}], not exactly [{}]: a pull "
            "request run of it is scheduled only by the label the merge lane "
            "applies to the train pull request, so a member head gets no "
            "Quality run".format(source, ", ".join(types),
                                 ", ".join(QUALITY_PULL_REQUEST_TYPES)),
        ))
    if "pull_request_target" in events:
        findings.append(Finding(
            "trigger",
            source,
            "{} carries pull_request_target, which schedules runs outside "
            "its labeled pull_request trigger".format(source),
        ))
    return findings


def _trigger_findings(lines, members, source, diagnostics):
    """Require pull_request edited exactly where the message/metadata leak
    scan runs, and quality.yml's labeled trigger (module docstring,
    TRIGGER)."""
    events = _edit_event_types(lines, source, diagnostics)
    findings = _quality_trigger_findings(events, source)
    if events is None:
        events = {}
    if MSG_LEAKS_SCAN in members:
        types = events.get("pull_request", ())
        missing = [kind for kind in MSG_LEAKS_PULL_REQUEST_TYPES
                   if kind not in types]
        if not missing:
            return findings
        return findings + [Finding(
            "trigger",
            source,
            "{} runs {} but its pull_request types lack {}, so the scan does "
            "not re-run on every pull request change it must see (edited is "
            "a PR title/body change)".format(
                source, MSG_LEAKS_SCAN, ", ".join(missing)),
        )]
    return findings + [Finding(
        "trigger",
        source,
        "{} carries {} type edited but does not run {}, so a PR title/body "
        "edit re-runs every job of this workflow; only the workflow that runs "
        "that scan triggers on edited".format(source, event, MSG_LEAKS_SCAN),
    ) for event in EDIT_EVENTS if "edited" in events.get(event, ())]


def _relocation_findings(members, source):
    """msg-leaks.yml may run only the message/metadata leak scan and its
    self-test (module docstring, TWO WORKFLOWS): its status is separate from
    the aggregated Quality gates, so any other member there is a gate the
    aggregated required check silently lost."""
    if source != MSG_LEAKS_CI_SOURCE:
        return []
    return [Finding(
        "relocation",
        identity,
        "{} runs {!r}, which is not the message/metadata leak scan or its "
        "self-test: a gate moved into this workflow leaves the aggregated "
        "Quality gates status silently and re-runs on every PR metadata "
        "edit".format(source, identity),
    ) for identity in sorted(members - MSG_LEAKS_WORKFLOW_MEMBERS)]


def extract_ci(text, source=CI_SOURCE):
    """Extract normalized members from one CI_WORKFLOWS file in the supported
    workflow subset; source labels its diagnostics and findings."""
    diagnostics = []
    members = set()
    origins = {}

    if not isinstance(text, str):
        return Extraction(
            frozenset(),
            {},
            (_diagnostic(
                source, 0, "input-type", "input is not text"),),
        )
    format_diagnostic = _text_format_diagnostic(text, source)
    if format_diagnostic is not None:
        return Extraction(frozenset(), {}, (format_diagnostic,))

    lines = text.splitlines()
    in_jobs = False
    in_steps = False
    current_mapping = None
    current_job = None
    saw_jobs = False
    job_ids = []
    job_fields = {}
    job_members = {}
    last_job_key = None
    top_keys = set()
    refused_job = False
    job_body_started = False
    steps = []
    current_step = None
    index = 0

    while index < len(lines):
        raw = lines[index]
        line_number = index + 1

        if "\t" in raw:
            diagnostics.append(_diagnostic(
                source,
                line_number,
                "yaml-tab",
                "tabs are outside the supported YAML subset",
            ))
            index += 1
            continue

        code = _strip_comment(raw)
        if not code.strip():
            index += 1
            continue

        stripped = code.strip()
        indent = len(code) - len(code.lstrip(" "))

        feature_error = _yaml_feature_error(stripped)
        if feature_error:
            diagnostics.append(_diagnostic(
                source,
                line_number,
                "yaml-feature",
                feature_error,
            ))

        if indent == 0:
            # Any top-level line closes the jobs: mapping, as it does in YAML.
            in_jobs = False
            in_steps = False
            current_mapping = None
            current_job = None
            refused_job = False
            top_key = stripped.split(":", 1)[0] if ":" in stripped else stripped
            if top_key in top_keys:
                # YAML keeps one value for a repeated key; this rule would
                # read both, so the repeat is refused rather than merged.
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "duplicate-key",
                    "top-level key {!r} is declared more than once".format(
                        top_key),
                ))
            top_keys.add(top_key)
            if stripped == "jobs:":
                in_jobs = True
                saw_jobs = True
            elif top_key not in TOP_LEVEL_KEYS:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "unknown-top-key",
                    "top-level line {!r} is outside the recognized workflow "
                    "keys".format(stripped),
                ))
            index += 1
            continue

        if in_steps and indent <= 4:
            in_steps = False
            current_mapping = None

        if in_jobs and refused_job and indent > 2:
            # The body of a refused job line: already cannot-evaluate.
            index += 1
            continue

        if in_jobs and indent in (1, 3):
            diagnostics.append(_diagnostic(
                source,
                line_number,
                "job-key-indent",
                "line {!r} under jobs: is at indent {}; job ids are read "
                "only at indent 2 and job properties only at indent "
                "4".format(stripped, indent),
            ))
            index += 1
            continue

        if in_jobs and indent == 2:
            in_steps = False
            current_mapping = None
            last_job_key = None
            job_body_started = False
            header = JOB_HEADER_RE.fullmatch(stripped)
            if (header is None
                    or header.group(1).lower() in YAML_NON_STRING_KEYS):
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "job-key-shape",
                    "line {!r} at the job-id indent under jobs: is not a "
                    "plain job id key; YAML can read a job from it that this "
                    "rule would not enumerate, so it is refused, not "
                    "skipped".format(stripped),
                ))
                current_job = None
                refused_job = True
                index += 1
                continue
            refused_job = False
            current_job = stripped
            if stripped[:-1] in job_fields:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "duplicate-job",
                    "job id {!r} is declared more than once".format(
                        stripped[:-1]),
                ))
            else:
                job_ids.append(stripped[:-1])
                job_fields[stripped[:-1]] = dict(start=index, keys=set())
            index += 1
            continue

        if in_jobs and indent >= 4 and current_job is None:
            diagnostics.append(_diagnostic(
                source,
                line_number,
                "orphan-job-content",
                "job content appears without a job mapping; the workflow "
                "structure is not well-formed",
            ))
            index += 1
            continue

        if (in_jobs
                and current_job is not None
                and indent > 4
                and not job_body_started):
            diagnostics.append(_diagnostic(
                source,
                line_number,
                "job-body-indent",
                "the first line of job {!r} is at indent {}; job properties "
                "are read only at indent 4".format(current_job[:-1], indent),
            ))
            refused_job = True
            index += 1
            continue

        if in_jobs and indent == 4:
            job_body_started = True
            job_key = stripped.split(":", 1)[0] if ":" in stripped else stripped
            seen = job_fields[current_job[:-1]]["keys"]
            if job_key in seen:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "duplicate-key",
                    "job {!r} declares {!r} more than once".format(
                        current_job[:-1], job_key),
                ))
            seen.add(job_key)
            if job_key in RESULT_MASKING_JOB_KEYS:
                job_fields[current_job[:-1]].setdefault(
                    "masking", []).append((line_number, job_key))

        if in_jobs and indent == 4 and stripped == "steps:":
            in_steps = True
            current_mapping = None
            current_step = None
            last_job_key = None
            index += 1
            continue

        if in_jobs and not in_steps and indent == 4:
            job_key = stripped.split(":", 1)[0] if ":" in stripped else stripped
            if job_key not in JOB_PROPERTY_KEYS:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "unknown-job-key",
                    "job-level line {!r} is outside the recognized job "
                    "properties".format(stripped),
                ))
            last_job_key = job_key
            if job_key in ("name", "if", "needs"):
                job_fields[current_job[:-1]][job_key] = (
                    line_number,
                    stripped.split(":", 1)[1].strip()
                    if ":" in stripped else "",
                )
            index += 1
            continue

        if not in_steps:
            if last_job_key == "needs" and indent == 6:
                job_fields[current_job[:-1]].setdefault(
                    "needs-items", []).append((line_number, stripped))
            if in_jobs and last_job_key == "if":
                # A deeper line under a job-level if: continues its value (YAML
                # folds it into the condition), so the lane rule reads it too.
                job_fields[current_job[:-1]].setdefault(
                    "if-continued", []).append((line_number, stripped))
            if re.match(r"(?:-\s+)?run:", stripped):
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "run-outside-steps",
                    "run: appears outside a job steps list",
                ))
            if re.match(r"(?:-\s+)?uses:", stripped):
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "uses-outside-steps",
                    "job-level uses: may hide a gate",
                ))
            index += 1
            continue

        if indent == 6 and stripped.startswith("- "):
            current_mapping = None
            item = stripped[2:]
            current_step = dict(
                source=source, job=current_job[:-1], line=line_number,
                name=item[5:].strip() if item.startswith("name:") else item,
                run=False, shell=[])
            steps.append(current_step)
            if item.startswith("name:") and item[5:].strip():
                index += 1
                continue
            if item.startswith("uses:"):
                _classify_uses(
                    item[5:], source, line_number, diagnostics)
                index += 1
                continue
            diagnostics.append(_diagnostic(
                source,
                line_number,
                "step-shape",
                "step must begin with a non-empty name: or uses:",
            ))
            index += 1
            continue

        if indent == 8:
            current_mapping = None

            if current_step is None:
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "step-key",
                    "step key {!r} appears before the job's first step "
                    "item".format(stripped),
                ))
                index += 1
                continue

            if stripped in ("env:", "with:"):
                current_mapping = stripped[:-1]
                index += 1
                continue

            if stripped == STEP_SHELL_LINE:
                current_step["shell"].append(line_number)
                index += 1
                continue

            if re.fullmatch(r"id: [a-z][a-z0-9_-]*", stripped):
                # A step id only names the step for a steps.<id>.outputs
                # read (the scope job's site_only output); it cannot mask
                # a result or change what runs, so a plain identifier is
                # admitted and any other spelling stays refused.
                index += 1
                continue

            if stripped.startswith("uses:"):
                _classify_uses(
                    stripped[5:], source, line_number, diagnostics)
                index += 1
                continue

            if stripped.startswith("run:"):
                value = stripped[4:].strip()
                current_step["run"] = True

                if value in (">", ">-", ">+"):
                    diagnostics.append(_diagnostic(
                        source,
                        line_number,
                        "folded-run",
                        "folded run: scalars are outside the supported "
                        "subset",
                    ))
                    index += 1
                    continue

                if value in ("|", "|-", "|+"):
                    index += 1
                    content_indent = None
                    leading_blank = None
                    while index < len(lines):
                        body_raw = lines[index]
                        body_number = index + 1

                        if "\t" in body_raw:
                            diagnostics.append(_diagnostic(
                                source,
                                body_number,
                                "yaml-tab",
                                "tabs are outside the supported YAML subset",
                            ))
                            index += 1
                            continue

                        if not body_raw.strip():
                            # A whitespace-only line after the first
                            # content line is inside the scalar wherever
                            # it falls; ahead of it, YAML rejects one
                            # indented past the content indentation the
                            # first content line sets, so
                            # the deepest leading blank is held and
                            # judged there.
                            if content_indent is None:
                                blank_indent = (
                                    len(body_raw)
                                    - len(body_raw.lstrip(" ")))
                                if (leading_blank is None
                                        or blank_indent > leading_blank[0]):
                                    leading_blank = (
                                        blank_indent, body_number)
                            index += 1
                            continue

                        body_indent = (
                            len(body_raw)
                            - len(body_raw.lstrip(" "))
                        )
                        if content_indent is None:
                            if body_indent <= 8:
                                # No content line at all: the scalar is
                                # empty and this line is outside it.
                                break
                            # YAML detects a literal scalar's content
                            # indentation from its FIRST non-empty line;
                            # every non-empty line at or
                            # beyond it is scalar content, comment
                            # spellings included.
                            content_indent = body_indent
                            if (leading_blank is not None
                                    and leading_blank[0] > content_indent):
                                # YAML rejects a leading blank line with
                                # more spaces than the first content line
                                # does, so the layout is refused,
                                # never read as scalar content.
                                diagnostics.append(_diagnostic(
                                    source,
                                    leading_blank[1],
                                    "scalar-blank-indent",
                                    "a leading blank line indented past "
                                    "the scalar content indentation is a "
                                    "layout YAML rejects",
                                ))
                        if body_indent < content_indent:
                            # The first non-empty line below the content
                            # indentation ends the scalar, a comment line
                            # included, so a dedented YAML comment after
                            # the block is outside the script text; the
                            # outer loop re-reads this line, and a layout
                            # YAML rejects is refused there
                            # (step-structure), never passed.
                            break

                        if "${{" in body_raw:
                            # The RAW scalar line, before shell-comment
                            # stripping: GitHub substitutes
                            # ${{ }} into the script text before the shell
                            # runs, comments included, so a substituted
                            # value carrying a newline leaves the comment.
                            diagnostics.append(_diagnostic(
                                source,
                                body_number,
                                "workflow-expression",
                                "a GitHub expression inside run: is not "
                                "statically evaluable",
                            ))
                            index += 1
                            continue

                        body_code = _strip_comment(body_raw)
                        if not body_code.strip():
                            index += 1
                            continue

                        _classify_ci_command(
                            body_code.strip(),
                            source,
                            body_number,
                            True,
                            members,
                            origins,
                            diagnostics,
                            job_members.setdefault(
                                current_job[:-1], set()),
                            current_job[:-1],
                        )
                        index += 1
                    continue

                if not value:
                    diagnostics.append(_diagnostic(
                        source,
                        line_number,
                        "empty-run",
                        "run: must have a scalar value",
                    ))
                else:
                    _classify_ci_command(
                        value,
                        source,
                        line_number,
                        False,
                        members,
                        origins,
                        diagnostics,
                        job_members.setdefault(
                            current_job[:-1], set()),
                    )
                index += 1
                continue

            diagnostics.append(_diagnostic(
                source,
                line_number,
                "step-key",
                "unsupported step key or shape: {!r}".format(
                    stripped),
            ))
            index += 1
            continue

        if indent >= 10 and current_mapping in ("env", "with"):
            if not YAML_KEY_RE.fullmatch(stripped):
                diagnostics.append(_diagnostic(
                    source,
                    line_number,
                    "mapping-entry",
                    "malformed env:/with: entry",
                ))
            else:
                value = stripped.split(":", 1)[1].strip()
                if value.startswith(("[", "{")):
                    diagnostics.append(_diagnostic(
                        source,
                        line_number,
                        "flow-yaml",
                        "flow YAML is outside env:/with: support",
                    ))
                feature_error = _yaml_feature_error(stripped)
                if feature_error:
                    diagnostics.append(_diagnostic(
                        source,
                        line_number,
                        "yaml-feature",
                        feature_error,
                    ))
            index += 1
            continue

        diagnostics.append(_diagnostic(
            source,
            line_number,
            "step-structure",
            "line is outside the supported step structure: "
            "{!r}".format(stripped),
        ))
        index += 1

    if not saw_jobs:
        diagnostics.append(_diagnostic(
            source,
            0,
            "jobs-missing",
            "workflow has no top-level jobs: mapping",
        ))

    for step in steps:
        if step["shell"][1:]:
            diagnostics.append(_diagnostic(
                source,
                step["shell"][1],
                "duplicate-key",
                "step {!r} declares shell: more than once".format(
                    step["name"]),
            ))
        if step["shell"] and not step["run"]:
            diagnostics.append(_diagnostic(
                source,
                step["shell"][0],
                "step-key",
                "shell: applies only to a step with a run: key",
            ))

    findings = _required_status_findings(
        job_ids, job_fields, lines, source, diagnostics)
    findings.extend(
        _lane_findings(job_ids, job_fields, lines, source, job_members))
    findings.extend(_trigger_findings(lines, members, source, diagnostics))
    findings.extend(_relocation_findings(members, source))
    findings.extend(_step_shell_findings(steps))
    findings.extend(_baseline_base_pin_findings(text, source))
    diagnostics.extend(_shadow_check(text, source, origins))
    return Extraction(
        frozenset(members),
        origins,
        _dedupe_diagnostics(diagnostics),
        tuple(findings),
    )


def _validate_allowlist(rows):
    diagnostics = []
    entries = []
    seen = set()

    for number, row in enumerate(rows, 1):
        where = "entry {}".format(number)
        required_keys = {
            "side", "identity", "reason", "backlog"}

        if not isinstance(row, dict) or set(row) != required_keys:
            diagnostics.append(_diagnostic(
                "allowlist",
                number,
                "allowlist-shape",
                "{} must have exactly side, identity, reason, "
                "backlog".format(where),
            ))
            continue

        side = row["side"]
        identity = row["identity"]
        reason = row["reason"]
        backlog = row["backlog"]

        if side not in ("ci-only", "local-only"):
            diagnostics.append(_diagnostic(
                "allowlist",
                number,
                "allowlist-side",
                "{} has unknown side {!r}".format(where, side),
            ))

        if (not isinstance(identity, str)
                or not identity
                or identity != identity.strip()
                or "  " in identity):
            diagnostics.append(_diagnostic(
                "allowlist",
                number,
                "allowlist-identity",
                "{} identity is not a non-empty canonical "
                "string".format(where),
            ))
        else:
            try:
                identity_tokens = shlex.split(
                    identity, posix=True)
            except ValueError as exc:
                diagnostics.append(_diagnostic(
                    "allowlist",
                    number,
                    "allowlist-identity",
                    "{} identity cannot be tokenized ({})".format(
                        where, exc),
                ))
            else:
                normalized = normalize(identity_tokens, masked_ok=True)
                if (not normalized.ok
                        or normalized.value != identity):
                    diagnostics.append(_diagnostic(
                        "allowlist",
                        number,
                        "allowlist-identity",
                        "{} identity is not canonical".format(
                            where),
                    ))

        if (not isinstance(reason, str)
                or not reason.strip()
                or reason != reason.strip()):
            diagnostics.append(_diagnostic(
                "allowlist",
                number,
                "allowlist-reason",
                "{} reason must be a trimmed non-empty "
                "string".format(where),
            ))

        if (not isinstance(backlog, str)
                or not backlog.strip()
                or backlog != backlog.strip()):
            diagnostics.append(_diagnostic(
                "allowlist",
                number,
                "allowlist-backlog",
                "{} backlog must be a trimmed non-empty "
                "string".format(where),
            ))

        if isinstance(identity, str):
            if identity in seen:
                diagnostics.append(_diagnostic(
                    "allowlist",
                    number,
                    "allowlist-duplicate",
                    "duplicate identity {!r}".format(identity),
                ))
            seen.add(identity)

        if (side in ("ci-only", "local-only")
                and isinstance(identity, str)
                and isinstance(reason, str)
                and isinstance(backlog, str)):
            entries.append(ActiveException(
                side, identity, reason, backlog))

    return tuple(entries), _dedupe_diagnostics(diagnostics)


def _opf_group_names(source):
    """Return the group names of the one top-level SELF_TEST_GROUPS assignment in `source`, the
    text of opf/tools/opf.py (module docstring, OPF GROUPS), read with ast and never run. Raises
    ValueError when there is no such assignment or more than one, or when its value is not a
    literal tuple of (name, labels) pairs, and SyntaxError when `source` does not parse."""
    import ast
    values = [node.value for node in ast.parse(source).body
              if isinstance(node, ast.Assign)
              and [getattr(target, "id", None) for target in node.targets] == ["SELF_TEST_GROUPS"]]
    if len(values) != 1:
        raise ValueError("{} top-level SELF_TEST_GROUPS assignments, not 1".format(len(values)))
    groups = ast.literal_eval(values[0])
    if not (isinstance(groups, tuple)
            and all(isinstance(group, tuple) and len(group) == 2 and isinstance(group[0], str)
                    for group in groups)):
        raise ValueError("SELF_TEST_GROUPS is not a tuple of (name, labels) pairs")
    return tuple(name for name, _labels in groups)


def _opf_group_lines(text, extraction, jobs=None):
    """Map each opf.py group command (OPF_GROUP_COMMAND) and the whole self-test
    (OPF_WHOLE_COMMAND) that `extraction`, the extraction of `text`, holds to the line numbers
    that run it. Each line whose origin names opf/tools/opf.py is read back through
    _strip_comment, _tokenize and normalize, as _registered_selftests in
    tools/selftest_git_fixture_env.py recovers a member's line; one that does not read back maps
    under None. The member set keeps no count; this does, so a command run twice is seen. When
    `jobs` is a dict, each mapped line number is also entered there with the id of the workflow
    job that holds it (_job_above), or None outside any job."""
    script = OPF_GROUP_COMMAND.split(" ", 1)[0]
    lines = text.splitlines()
    found = {}
    for number in sorted(extraction.origins):
        if script not in extraction.origins[number]:
            continue
        code = _strip_comment(lines[number - 1]).strip()
        if code.startswith("run:"):
            code = code[4:].strip()
        tokens = _tokenize(code)
        member = None
        if tokens.ok:
            command = tokens.value[2:] if tokens.value[:1] == ["run_gate"] else tokens.value
            normalized = normalize(command)
            member = normalized.value if normalized.ok else None
        if (member is None or member.startswith(OPF_GROUP_COMMAND)
                or member == OPF_WHOLE_COMMAND):
            found.setdefault(member, []).append(number)
            if jobs is not None:
                jobs[number] = _job_above(lines, number)
    return found


def _job_above(lines, number):
    """The id of the workflow job whose block holds line `number` of `lines`: the nearest
    non-blank, non-comment line above it at indent 2, when that is a plain job id key and the
    top-level key above it is jobs:. None for any other shape, a run_all_checks.sh line among
    them, so an unplaced line is never read as a heavy job's."""
    job = None
    for index in range(number - 2, -1, -1):
        raw = lines[index]
        code = _strip_comment(raw).rstrip()
        if not code.strip():
            continue
        indent = len(code) - len(code.lstrip(" "))
        if indent == 0:
            return job if code == "jobs:" else None
        if indent == 2 and job is None:
            match = re.fullmatch(r"  ([A-Za-z0-9_-]+):", code)
            if match is None:
                return None
            job = match.group(1)
    return None


def _opf_group_wiring_faults(groups, local, ci, heavy=HEAVY_COMMANDS, ci_jobs=None,
                             heavy_jobs=HEAVY_JOBS):
    """Return the faults of the opf.py self-test wiring (module docstring, OPF GROUPS) against the
    _opf_group_lines maps `local` and `ci` and the job of each `ci` line (`ci_jobs`): a group
    named in `groups` whose command HEAVY_COMMANDS lacks, that the local runner runs on other than
    exactly one line, or that quality.yml runs on any line; a group command in any of the three
    for a group `groups` does not name; the whole self-test missing from HEAVY_COMMANDS, or run
    in quality.yml on other than exactly one line or outside `heavy_jobs`; and an opf.py line
    that does not read back. No fault means the local runner runs every group once, CI runs no
    group and the whole self-test once, in a heavy job, and the LANES rule then holds that job to
    the pinned if:."""
    wanted = {OPF_GROUP_COMMAND + name for name in groups}
    faults = [] if wanted else ["opf.py names no self-test group"]
    faults += ["HEAVY_COMMANDS lacks " + command
               for command in sorted((wanted | {OPF_WHOLE_COMMAND}) - set(heavy))]
    faults += ["HEAVY_COMMANDS holds {}, a group opf.py does not name".format(member)
               for member in sorted(set(heavy) - wanted) if member.startswith(OPF_GROUP_COMMAND)]
    for where, found in ((LOCAL_SOURCE, local), (CI_SOURCE, ci)):
        if None in found:
            faults.append("{} line(s) {} run opf/tools/opf.py in a form that does not read back".format(
                where, ", ".join(str(number) for number in found[None])))
        commands = set(found) - {None, OPF_WHOLE_COMMAND}
        faults += ["{} runs {}, a group opf.py does not name".format(where, member)
                   for member in sorted(commands - wanted)]
    local_commands = set(local) - {None, OPF_WHOLE_COMMAND}
    faults += ["{} runs no {}".format(LOCAL_SOURCE, command)
               for command in sorted(wanted - local_commands)]
    faults += ["{} runs {} on {} lines ({}), not once".format(
                   LOCAL_SOURCE, command, len(local[command]),
                   ", ".join(str(n) for n in local[command]))
               for command in sorted(wanted & local_commands) if len(local[command]) != 1]
    faults += ["{} runs {} on {} line(s) ({}); no CI job runs a group, CI runs the whole {} "
               "once".format(CI_SOURCE, command, len(ci[command]),
                             ", ".join(str(n) for n in ci[command]), OPF_WHOLE_COMMAND)
               for command in sorted(wanted & set(ci))]
    whole = ci.get(OPF_WHOLE_COMMAND, [])
    if not whole:
        faults.append("{} runs no {}".format(CI_SOURCE, OPF_WHOLE_COMMAND))
    elif len(whole) != 1:
        faults.append("{} runs {} on {} lines ({}), not once".format(
            CI_SOURCE, OPF_WHOLE_COMMAND, len(whole), ", ".join(str(n) for n in whole)))
    jobs = {} if ci_jobs is None else ci_jobs
    faults += ["{} runs {} at line {} in job {!r}, not a HEAVY_JOBS job".format(
                   CI_SOURCE, OPF_WHOLE_COMMAND, number, jobs.get(number))
               for number in whole if jobs.get(number) not in heavy_jobs]
    return faults


def _shard_set_findings(local, ci, sharded=None):
    """The shard-set findings of the SHARDS rule (module docstring, SHARDS) on the local and CI
    member sets. For each suite of `sharded` (SHARDED_SUITES when None) with count N, each side
    must hold exactly the lines SHARD_SUITE_COMMAND + id + " --shard K/N" for K = 1..N, with no
    other --shard line of the suite and no plain SHARD_SUITE_COMMAND + id line. On each side a
    shard-set finding is the plain line (one line running the whole lane), a --shard line of the
    suite outside 1..N of N, and a shard of 1..N with no line while either side holds any
    --shard line of the suite. Both sets stay as they are, so a shard line one side lacks is also
    a local-only or ci-only member. The sets keep no count: _local_shard_repeats counts the
    local lines."""
    sharded = SHARDED_SUITES if sharded is None else sharded
    findings = []
    for suite, count in sorted(sharded.items()):
        plain = SHARD_SUITE_COMMAND + suite
        prefix = plain + " --shard "
        wanted = {"{}{}/{}".format(prefix, k, count) for k in range(1, count + 1)}
        sides = (("CI", ci), ("the local runner", local))
        held = {side: {member for member in members if member.startswith(prefix)}
                for side, members in sides}
        for side, members in sides:
            if plain in members:
                findings.append(Finding(
                    "shard-set", plain,
                    "{} runs the whole sharded suite on one line; it runs only as its {} shard "
                    "lines ({}K/{})".format(side, count, prefix, count)))
            for member in sorted(held[side] - wanted):
                findings.append(Finding(
                    "shard-set", member,
                    "{} runs a --shard line of {} outside shards 1..{} of its registered "
                    "count {}".format(side, suite, count, count)))
            absent = sorted(int(member[len(prefix):].split("/")[0])
                            for member in wanted - held[side])
            if absent and any(held.values()):
                findings.append(Finding(
                    "shard-set", plain,
                    "{} runs no line for shard(s) {} of {} ({}K/{})".format(
                        side, ", ".join(str(k) for k in absent), count, prefix, count)))
    return findings


def _local_shard_repeats(code_lines, origins, sharded=None):
    """The shard-set findings for a line of a sharded suite (module docstring, SHARDS) that the
    local runner runs more than once. `code_lines` is extract_local's (line number, code) list and
    `origins` its line number -> script names map. Each line whose origin names the suite gate is
    read back through _tokenize and normalize, its run_gate word and label dropped, as
    _opf_group_lines reads a line back; a plain or --shard line of a suite of `sharded`
    (SHARDED_SUITES when None) found on more than one line is a finding naming those lines."""
    sharded = SHARDED_SUITES if sharded is None else sharded
    script = SHARD_SUITE_COMMAND.split(" ", 1)[0]
    codes = dict(code_lines)
    found = {}
    for number in sorted(origins):
        if script not in origins[number]:
            continue
        tokens = _tokenize(codes.get(number, ""))
        if not tokens.ok:
            continue
        command = tokens.value[2:] if tokens.value[:1] == ["run_gate"] else tokens.value
        normalized = normalize(command)
        if normalized.ok:
            found.setdefault(normalized.value, []).append(number)
    findings = []
    for suite in sorted(sharded):
        plain = SHARD_SUITE_COMMAND + suite
        for member, numbers in sorted(found.items()):
            if (member == plain or member.startswith(plain + " --shard ")) and len(numbers) > 1:
                findings.append(Finding(
                    "shard-set", member,
                    "the local runner runs it on {} lines ({}), not once".format(
                        len(numbers), ", ".join(str(n) for n in numbers))))
    return findings


def reconcile(local_extraction, ci_extraction, allowlist=ALLOWLIST):
    """Compare extracted sets and reconcile the embedded exceptions. Both sets are compared as
    extracted, and the SHARDS rule (module docstring, SHARDS) adds its findings: those of
    _shard_set_findings and the local extraction's own (_local_shard_repeats)."""
    entries, allow_diagnostics = _validate_allowlist(allowlist)

    local = frozenset(local_extraction.members)
    ci = frozenset(ci_extraction.members)
    shard_findings = _shard_set_findings(local, ci) + list(local_extraction.findings)
    diagnostics = _dedupe_diagnostics(
        list(local_extraction.diagnostics)
        + list(ci_extraction.diagnostics)
        + list(allow_diagnostics)
    )

    if not local:
        diagnostics = _dedupe_diagnostics(
            list(diagnostics)
            + [_diagnostic(
                LOCAL_SOURCE,
                0,
                "empty-extraction",
                "no local gate members were extracted",
            )]
        )
    if not ci:
        diagnostics = _dedupe_diagnostics(
            list(diagnostics)
            + [_diagnostic(
                CI_SOURCE,
                0,
                "empty-extraction",
                "no CI gate members were extracted",
            )]
        )

    if diagnostics:
        return Report(
            2, local, ci, (), (), (), (), diagnostics)

    local_only = tuple(sorted(local - ci))
    ci_only = tuple(sorted(ci - local))
    active = []
    findings = []
    waived = set()

    for entry in sorted(
            entries, key=lambda item: (item.side, item.identity)):
        in_local = entry.identity in local
        in_ci = entry.identity in ci
        active_as_declared = (
            entry.side == "ci-only" and not in_local and in_ci
        ) or (
            entry.side == "local-only" and in_local and not in_ci
        )

        if active_as_declared:
            active.append(entry)
            waived.add((entry.side, entry.identity))
        elif in_local and in_ci:
            findings.append(Finding(
                "stale-allowlist",
                entry.identity,
                "{} exception is stale because the member is "
                "present on both sides".format(entry.side),
            ))
        elif not in_local and not in_ci:
            findings.append(Finding(
                "stale-allowlist",
                entry.identity,
                "{} exception is stale because the member is "
                "present on neither side".format(entry.side),
            ))
        else:
            actual = "local-only" if in_local else "ci-only"
            findings.append(Finding(
                "wrong-direction-allowlist",
                entry.identity,
                "declared {}, observed {}".format(
                    entry.side, actual),
            ))

    for identity in local_only:
        if ("local-only", identity) not in waived:
            findings.append(Finding(
                "local-only",
                identity,
                "present locally only with no active exception",
            ))

    for identity in ci_only:
        if ("ci-only", identity) not in waived:
            findings.append(Finding(
                "ci-only",
                identity,
                "present in CI only with no active exception",
            ))

    for identity in sorted(MANDATORY_MEMBERS):
        if identity not in local:
            findings.append(Finding(
                "missing-mandatory",
                identity,
                "mandatory member is absent from the local runner",
            ))
        if identity not in ci:
            findings.append(Finding(
                "missing-mandatory",
                identity,
                "mandatory member is absent from CI",
            ))

    findings.extend(shard_findings)
    findings.extend(ci_extraction.findings)

    findings = tuple(sorted(
        findings,
        key=lambda finding: (
            finding.kind,
            finding.identity,
            finding.message,
        ),
    ))

    return Report(
        1 if findings else 0,
        local,
        ci,
        local_only,
        ci_only,
        tuple(sorted(
            active,
            key=lambda entry: (entry.side, entry.identity),
        )),
        findings,
        (),
    )


def merge_ci(extractions):
    """Union (source, extraction) pairs into the one CI side (module
    docstring, TWO WORKFLOWS). Origins are keyed (source, line), because
    line numbers repeat across files."""
    members = set()
    origins = {}
    diagnostics = []
    findings = []
    for source, extraction in extractions:
        members.update(extraction.members)
        for line_number, scripts in extraction.origins.items():
            origins[(source, line_number)] = set(scripts)
        diagnostics.extend(extraction.diagnostics)
        findings.extend(extraction.findings)
    return Extraction(
        frozenset(members),
        origins,
        _dedupe_diagnostics(diagnostics),
        tuple(findings),
    )


def evaluate(local_text, ci_text, allowlist=ALLOWLIST, extra_ci=()):
    """Reconcile the runner with the CI side: ci_text is quality.yml, and
    extra_ci holds a (source, text) pair for each further workflow."""
    return reconcile(
        extract_local(local_text),
        merge_ci([(CI_SOURCE, extract_ci(ci_text))] + [
            (source, extract_ci(text, source)) for source, text in extra_ci]),
        allowlist,
    )


def run_paths(
        local_path,
        ci_path,
        allowlist=ALLOWLIST,
        reader=None,
        extra_ci_paths=CI_WORKFLOWS[1:]):
    """Read every required absolute path (the runner, quality.yml and each
    (source, path) in extra_ci_paths) and return a structured Report.

    Every file goes through read_runner_text, the ONE byte-level reader: the
    raw bytes are screened before any decode, and the accepted bytes are
    decoded strictly as ASCII with no newline translation."""
    diagnostics = []
    texts = []

    for source, path in (
        (LOCAL_SOURCE, local_path),
        (CI_SOURCE, ci_path),
    ) + tuple(extra_ci_paths):
        if not isinstance(path, Path) or not path.is_absolute():
            diagnostics.append(_diagnostic(
                source,
                0,
                "absolute-path",
                "input path must be absolute",
            ))
            texts.append(None)
            continue

        text, diagnostic = read_runner_text(path, source, reader=reader)
        if diagnostic is None:
            texts.append(text)
        else:
            diagnostics.append(diagnostic)
            texts.append(None)

    entries, allow_diagnostics = _validate_allowlist(allowlist)
    diagnostics.extend(allow_diagnostics)

    if diagnostics:
        return Report(
            2,
            frozenset(),
            frozenset(),
            (),
            (),
            (),
            (),
            _dedupe_diagnostics(diagnostics),
        )

    validated_allowlist = tuple(
        entry._asdict() for entry in entries)
    return evaluate(
        texts[0], texts[1], validated_allowlist,
        tuple((source, text) for (source, _path), text
              in zip(extra_ci_paths, texts[2:])))


def render(report):
    """Render a deterministic human-readable report."""
    if report.code == 2:
        lines = [
            "CANNOT EVALUATE: CI parity was not determined.",
        ]
        for diagnostic in report.diagnostics:
            if diagnostic.line:
                location = "{}:{}".format(
                    diagnostic.source, diagnostic.line)
            else:
                location = diagnostic.source
            lines.append(
                "  {} [{}] {}".format(
                    location,
                    diagnostic.code,
                    diagnostic.message,
                )
            )
        lines.append(
            "PARTIAL, NOT A VERDICT: local={} member(s), "
            "CI={} member(s).".format(
                len(report.local_members),
                len(report.ci_members),
            )
        )
        return "\n".join(lines)

    lines = [
        "RAW DIFFERENCES:",
        "  local-only:",
    ]
    if report.local_only:
        lines.extend(
            "    " + identity
            for identity in report.local_only
        )
    else:
        lines.append("    (none)")

    lines.append("  ci-only:")
    if report.ci_only:
        lines.extend(
            "    " + identity
            for identity in report.ci_only
        )
    else:
        lines.append("    (none)")

    lines.append("ACTIVE EXCEPTIONS:")
    if report.active:
        for entry in report.active:
            lines.append(
                "  {} {} [{}]: {}".format(
                    entry.side,
                    entry.identity,
                    entry.backlog,
                    entry.reason,
                )
            )
    else:
        lines.append("  (none)")

    if report.findings:
        lines.append("FINDINGS:")
        for finding in report.findings:
            lines.append(
                "  {} {}: {}".format(
                    finding.kind,
                    finding.identity,
                    finding.message,
                )
            )
        lines.append(
            "FAIL: CI parity found {} finding(s).".format(
                len(report.findings))
        )
    else:
        lines.append(
            "PASS: local and CI gate member sets reconcile "
            "({} local, {} CI, {} active exception(s)).".format(
                len(report.local_members),
                len(report.ci_members),
                len(report.active),
            )
        )

    lines.append(
        "SCOPE: token-level set parity only; see the module "
        "docstring for residual coverage."
    )
    return "\n".join(lines)


# CHECKOUT CREDENTIALS (module docstring). actions/checkout writes the job
# token into the git config of the checkout unless its persist-credentials
# input is false, and every later step of the job can read it there. The
# rules of that leg: persist-credentials (every checkout step's with: sets
# that input to the boolean false) and fail-closed (a workflow directory or
# file that cannot be listed, read, parsed or judged is cannot-evaluate,
# never skipped). The self-test removes each rule from the running module
# and shows every case of that rule red without it.
CHECKOUT_ACTION = "actions/checkout"
CHECKOUT_INPUT = "persist-credentials"
CHECKOUT_RULES = frozenset({"persist-credentials", "fail-closed"})
# A step uses: opening with a dot then either path separator names a local
# path, whichever separator a runner honours, so both are refused.
LOCAL_STEP_PREFIXES = ("./", ".\\")
CheckoutReport = namedtuple(
    "CheckoutReport", "code files steps findings diagnostics")

# The workflow reader's line grammar: a plain key, its colon, then nothing or
# at least one space and the value; a literal block scalar header with an
# optional chomping indicator, no indentation indicator and an optional
# comment; and a flow sequence item, one plain word. Plain scalars resolve
# booleans and null as the YAML 1.2 core schema does; every other plain
# scalar stays the string it spells.
_WORKFLOW_KEY_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*):(?: +(.*))?")
_LITERAL_HEADER_RE = re.compile(r"\|([+-]?)(?: +#.*| *)")
_FLOW_ITEM_RE = re.compile(r"[A-Za-z0-9_./-]+")
_YAML_BOOLEANS = {"true": True, "True": True, "TRUE": True,
                  "false": False, "False": False, "FALSE": False}
_YAML_NULLS = frozenset(("null", "Null", "NULL", "~"))
# A value may not open with a flow mapping, a stray flow or entry indicator,
# an anchor, alias or tag, a folded scalar, a directive or a reserved
# character. A dash, question mark or colon followed by a space or the end
# of the value opens a sequence, a complex key or a mapping value there.
_VALUE_REFUSED_START = frozenset("{}],&*!>%@`")
_ABSENT = object()


class WorkflowShapeError(Exception):
    """A workflow shape outside _WorkflowReader's subset, or a checkout step
    the rule cannot judge: cannot-evaluate, never skipped."""

    def __init__(self, line, message):
        super().__init__(message)
        self.line = line
        self.message = message


class _ParsedMapping(dict):
    """A parsed block mapping; key_lines maps each key to its line number."""

    def __init__(self):
        super().__init__()
        self.key_lines = {}


def _plain_value(text):
    """A plain scalar: a YAML 1.2 core boolean or null, else its string."""
    if text in _YAML_BOOLEANS:
        return _YAML_BOOLEANS[text]
    return None if text in _YAML_NULLS else text


class _WorkflowReader:
    """Parse one workflow's text whole into mappings, lists and scalars
    through a conservative block-YAML subset (module docstring, CHECKOUT
    CREDENTIALS), refusing every shape outside it with WorkflowShapeError, so
    a layout a YAML reader could build into another structure is never read
    as this one. The text arrives through read_runner_text: printable ASCII
    plus tab and newline, so a line breaks only at a newline."""

    def __init__(self, text):
        self.lines = text.split("\n")
        if self.lines[-1] == "":
            self.lines.pop()
        self.index = 0

    @staticmethod
    def refuse(line, message):
        raise WorkflowShapeError(line, message)

    @staticmethod
    def _item(content):
        return content == "-" or content.startswith("- ")

    def parse(self):
        for number, line in enumerate(self.lines, 1):
            if "\t" in line:
                self.refuse(number, "a tab is outside the supported YAML "
                            "subset")
            if line.startswith(("---", "...", "%")):
                self.refuse(number, "a document marker or directive is "
                            "outside the supported YAML subset")
        head = self._next()
        if head is None or head[0] != 0:
            self.refuse(head[2] if head else 1, "the workflow does not open "
                        "with a top-level key at column 1")
        tree = self._mapping(0)
        tail = self._next()
        if tail is not None:
            self.refuse(tail[2], "a line the top-level mapping does not "
                        "place")
        return tree

    def _next(self):
        """Skip blank and comment lines; return (column, content, line) of
        the next line, or None at the end of the text."""
        while self.index < len(self.lines):
            raw = self.lines[self.index]
            content = raw.lstrip(" ")
            if content and not content.startswith("#"):
                return len(raw) - len(content), content, self.index + 1
            self.index += 1
        return None

    def _mapping(self, column):
        node = _ParsedMapping()
        while True:
            head = self._next()
            if head is None or head[0] < column:
                return node
            at, content, number = head
            if at > column:
                self.refuse(number, "a line deeper than its mapping's keys")
            if self._item(content):
                self.refuse(number, "a sequence item where a mapping key "
                            "belongs")
            match = _WORKFLOW_KEY_RE.fullmatch(content)
            if match is None:
                self.refuse(number, "not a plain key, its colon and a space "
                            "before any value: {!r}".format(content))
            key = match.group(1)
            if key in node:
                self.refuse(number, "repeated key {!r}".format(key))
            self.index += 1
            node.key_lines[key] = number
            node[key] = self._value(match.group(2) or "", number, column,
                                    False)

    def _sequence(self, column):
        node = []
        while True:
            head = self._next()
            if head is None or head[0] < column:
                return node
            at, content, number = head
            if at > column:
                self.refuse(number, "a line deeper than its sequence's "
                            "items")
            if not self._item(content):
                self.refuse(number, "a mapping key where a sequence item "
                            "belongs")
            rest = content[1:].lstrip(" ")
            if self._item(rest):
                self.refuse(number, "a sequence nested on one line is "
                            "outside the supported YAML subset")
            if _WORKFLOW_KEY_RE.fullmatch(rest):
                # A mapping that opens on the item's line: its keys sit at
                # the column its first key starts, so the dash is read as
                # indentation and the mapping is read from that line.
                start = at + len(content) - len(rest)
                self.lines[number - 1] = " " * start + rest
                node.append(self._mapping(start))
                continue
            self.index += 1
            node.append(self._value(rest, number, column, True))

    def _value(self, text, number, column, item):
        """The node an entry at column (a sequence item when item is true,
        else a mapping key) holds, text being what follows its colon or
        dash on line number."""
        if not text or text.startswith("#"):
            return self._nested(column, item)
        if text.startswith("|"):
            return self._literal(text, number, column)
        if text.startswith("["):
            node = self._flow_sequence(text, number)
        elif text.startswith(("'", '"')):
            node = self._quoted(text, number)
        elif (text[0] in _VALUE_REFUSED_START
              or (text[0] in "-?:" and text[1:2] in ("", " "))):
            self.refuse(number, "a value opening with {!r} (a flow "
                        "mapping, anchor, alias, tag, folded scalar or "
                        "other indicator) is outside the supported YAML "
                        "subset".format(text[0]))
        else:
            node = self._plain(text, number)
        head = self._next()
        if head is not None and head[0] > column:
            self.refuse(head[2], "a line deeper than the one-line value "
                        "before it (a multi-line scalar is outside the "
                        "supported YAML subset)")
        return node

    def _nested(self, column, item):
        """The block node under an entry at column whose value starts on a
        later line: a deeper mapping or sequence, or null when the next line
        is not deeper. A sequence at a key's own column (an indentless
        sequence) is refused."""
        head = self._next()
        if head is None or head[0] < column:
            return None
        at, content, number = head
        if at == column:
            if not item and self._item(content):
                self.refuse(number, "an indentless sequence is outside the "
                            "supported YAML subset")
            return None
        if self._item(content):
            return self._sequence(at)
        return self._mapping(at)

    def _literal(self, text, number, column):
        """A literal (|) block scalar opened on line number by an entry at
        column: its lines are deeper than column, read from the content
        indentation its first non-blank line sets, with its chomping."""
        header = _LITERAL_HEADER_RE.fullmatch(text)
        if header is None:
            self.refuse(number, "a block scalar header other than |, |- or "
                        "|+ (an indentation indicator among them) is "
                        "outside the supported YAML subset")
        body = []
        indent = None
        while self.index < len(self.lines):
            raw = self.lines[self.index]
            content = raw.lstrip(" ")
            at = len(raw) - len(content)
            if content:
                if indent is None:
                    if at <= column:
                        break
                    indent = at
                    if any(len(blank) > indent for blank in body):
                        self.refuse(number, "a leading blank line indented "
                                    "past the block's content is a layout "
                                    "YAML rejects")
                elif at < indent:
                    break
            body.append(raw)
            self.index += 1
        lines = [raw[indent:] if indent is not None else "" for raw in body]
        trailing = 0
        while lines and lines[-1] == "":
            lines.pop()
            trailing += 1
        value = "\n".join(lines)
        if header.group(1) == "+":
            return value + "\n" * (trailing + (1 if lines else 0))
        if header.group(1) == "-" or not lines:
            return value
        return value + "\n"

    def _quoted(self, text, number):
        """A one-line single- or double-quoted scalar and an optional
        trailing comment; a double-quoted one carries no backslash."""
        quote = text[0]
        parts = []
        start = 1
        while True:
            end = text.find(quote, start)
            if end < 0:
                self.refuse(number, "an unterminated quoted scalar (a "
                            "multi-line quoted scalar is outside the "
                            "supported YAML subset)")
            parts.append(text[start:end])
            if quote == "'" and text[end + 1:end + 2] == "'":
                parts.append("'")
                start = end + 2
                continue
            break
        value = "".join(parts)
        if quote == '"' and "\\" in value:
            self.refuse(number, "a backslash in a double-quoted scalar is "
                        "outside the supported YAML subset")
        self._trailer(text[end + 1:], number)
        return value

    def _flow_sequence(self, text, number):
        """A one-line flow sequence of plain words and an optional trailing
        comment."""
        end = text.find("]")
        if end < 0:
            self.refuse(number, "an unterminated flow sequence (a "
                        "multi-line one is outside the supported YAML "
                        "subset)")
        self._trailer(text[end + 1:], number)
        inner = text[1:end].strip(" ")
        if not inner:
            return []
        items = []
        for item in inner.split(","):
            item = item.strip(" ")
            if not _FLOW_ITEM_RE.fullmatch(item):
                self.refuse(number, "a flow sequence item other than one "
                            "plain word: {!r}".format(item))
            items.append(_plain_value(item))
        return items

    def _plain(self, text, number):
        """A one-line plain scalar, its trailing comment removed."""
        cut = text.find(" #")
        value = (text if cut < 0 else text[:cut]).rstrip(" ")
        if ": " in value or value.endswith(":"):
            self.refuse(number, "a colon and a space inside a plain scalar, "
                        "where YAML reads a mapping: {!r}".format(value))
        return _plain_value(value)

    def _trailer(self, rest, number):
        """Refuse anything after a closing quote or bracket but spaces and a
        comment."""
        if rest.strip(" ") and not (
                rest.startswith(" ") and rest.lstrip(" ").startswith("#")):
            self.refuse(number, "text after a closing quote or bracket: "
                        "{!r}".format(rest))


def _exact_key(mapping, key, line):
    """mapping's value under key, or _ABSENT. A key spelling key in another
    letter case is cannot-evaluate: whether a workflow reader folds key case
    is not modelled."""
    for other in mapping:
        if other != key and other.lower() == key:
            raise WorkflowShapeError(
                mapping.key_lines.get(other, line),
                "key {!r} spells {!r} in another letter case; whether a "
                "workflow reader folds key case is not modelled".format(
                    other, key))
    return mapping.get(key, _ABSENT)


def _local_step(uses):
    """True when a step's uses: value names a local path: it starts with a
    dot then a path separator (LOCAL_STEP_PREFIXES, ./ or .\\) once its
    surrounding whitespace is stripped, so a quoted ' ./tools/act' and a
    .\\tools\\act are not read as remote actions, however a runner reads the
    backslash."""
    return uses.strip().startswith(LOCAL_STEP_PREFIXES)


def _checkout_steps(node, found, item=False):
    """Append (line, uses, mapping) to found for every mapping in the parsed
    tree whose uses: names actions/checkout (the part before @, letter case
    aside), wherever it sits. Only a sequence-item mapping (a step) is held
    to the uses: letter-case rule: a key of an env: or other non-step
    mapping is data, not a step property. A step uses: naming a local path
    (_local_step) is cannot-evaluate whatever it names: a step cannot call a
    reusable workflow, so it runs a local action, whose steps are not in
    these files. A job-level uses: (a reusable workflow call) is not held to
    that rule."""
    if isinstance(node, dict):
        if item:
            uses = _exact_key(node, "uses", 0)
        else:
            uses = node.get("uses", _ABSENT)
        if uses is not _ABSENT:
            line = node.key_lines["uses"]
            if not isinstance(uses, str):
                raise WorkflowShapeError(
                    line, "a uses: value that is not one string: "
                    "{!r}".format(uses))
            name = uses.split("@", 1)[0].strip().lower()
            if (name == CHECKOUT_ACTION
                    or name.startswith(CHECKOUT_ACTION + "/")):
                found.append((line, uses, node))
            elif item and _local_step(uses):
                raise WorkflowShapeError(
                    line, "a step uses: of a local action ({!r}): a step "
                    "cannot call a reusable workflow, and a local action's "
                    "steps are not in these files".format(uses))
        for value in node.values():
            _checkout_steps(value, found)
    elif isinstance(node, list):
        for entry in node:
            _checkout_steps(entry, found, item=True)


def _persist_departure(step, line):
    """None when the checkout step's with: sets persist-credentials to the
    boolean false; otherwise the departure in words."""
    inputs = _exact_key(step, "with", line)
    if inputs is _ABSENT or inputs is None:
        return ("it carries no with: inputs, so persist-credentials keeps "
                "its default, true")
    if not isinstance(inputs, dict):
        raise WorkflowShapeError(step.key_lines["with"],
                                 "a checkout step's with: is not a mapping")
    value = _exact_key(inputs, CHECKOUT_INPUT, line)
    if value is _ABSENT:
        return ("its with: does not set persist-credentials, so it keeps "
                "its default, true")
    if value is False:
        return None
    if value is True:
        return "it sets persist-credentials: true"
    return ("it sets persist-credentials to {!r}, not the boolean false "
            "(a plain false)".format(value))


def checkout_credentials(directory=WORKFLOWS_PATH, reader=None):
    """Judge every actions/checkout step of every workflow file directly
    under directory (module docstring, CHECKOUT CREDENTIALS) and return a
    CheckoutReport. Each file goes through read_runner_text, the ONE
    byte-level reader, and is parsed whole by _WorkflowReader."""
    fail_closed = "fail-closed" in CHECKOUT_RULES
    diagnostics = []
    findings = []
    files = steps = 0
    # Every component from the repository root to the workflows directory
    # (.github and workflows; ROOT itself is resolved) is read through
    # lstat, the outermost first: a symlinked one can point this rule at
    # another tree, so one seen here is refused, not followed. The listing
    # and reads below are later lookups, so a component swapped after this
    # walk is not caught (module docstring, CHECKOUT CREDENTIALS).
    names = ()
    components = [directory, *directory.parents][
        :len(Path(WORKFLOWS_SOURCE).parts)]
    linked = None
    try:
        for component in reversed(components):
            if stat.S_ISLNK(component.lstat().st_mode):
                linked = component
                break
    except OSError as exc:
        if fail_closed:
            diagnostics.append(_diagnostic(
                WORKFLOWS_SOURCE, 0, "workflow-directory",
                "cannot list {} ({})".format(directory, type(exc).__name__)))
    else:
        if linked is not None:
            if fail_closed:
                diagnostics.append(_diagnostic(
                    WORKFLOWS_SOURCE, 0, "workflow-directory",
                    "a symlink on the path from the repository root to the "
                    "workflows directory is not read: {}".format(linked)))
        else:
            try:
                names = sorted(
                    entry.name for entry in directory.iterdir()
                    if entry.name.lower().endswith(WORKFLOW_SUFFIXES))
            except OSError as exc:
                if fail_closed:
                    diagnostics.append(_diagnostic(
                        WORKFLOWS_SOURCE, 0, "workflow-directory",
                        "cannot list {} ({})".format(
                            directory, type(exc).__name__)))
            else:
                if not names and fail_closed:
                    diagnostics.append(_diagnostic(
                        WORKFLOWS_SOURCE, 0, "workflow-directory",
                        "no .yml or .yaml workflow file under "
                        "{}".format(directory)))
    for name in names:
        source = WORKFLOWS_SOURCE + "/" + name
        # Only a regular file is read: a symlink, directory, FIFO or device
        # entry is refused on this lstat, before any read of it. The read
        # below is a separate lookup that follows a symlink, so an entry
        # swapped after this lstat by a concurrent writer is not caught
        # (module docstring, CHECKOUT CREDENTIALS).
        try:
            regular = stat.S_ISREG((directory / name).lstat().st_mode)
        except OSError as exc:
            text, diagnostic = None, _diagnostic(
                source, 0, "read-error", "cannot stat {} ({})".format(
                    directory / name, type(exc).__name__))
        else:
            if regular:
                text, diagnostic = read_runner_text(
                    directory / name, source, reader=reader)
            else:
                text, diagnostic = None, _diagnostic(
                    source, 0, "workflow-file", "not a regular file (a "
                    "symlink, directory, FIFO or device entry is not read)")
        if diagnostic is None:
            try:
                found = []
                _checkout_steps(_WorkflowReader(text).parse(), found)
                judged = [
                    (line, uses, _persist_departure(step, line)
                     if "persist-credentials" in CHECKOUT_RULES else None)
                    for line, uses, step in found]
            except WorkflowShapeError as exc:
                diagnostic = _diagnostic(
                    source, exc.line, "workflow-shape", exc.message)
            except RecursionError:
                diagnostic = _diagnostic(
                    source, 0, "workflow-shape",
                    "nesting deeper than this reader can follow")
        if diagnostic is not None:
            if fail_closed:
                diagnostics.append(diagnostic)
            continue
        files += 1
        steps += len(judged)
        for line, uses, departure in judged:
            if departure is not None:
                findings.append(Finding(
                    "checkout-credentials",
                    "{}:{}".format(source, line),
                    "the step uses {} and {}; actions/checkout then writes "
                    "the job token into the checkout's git config, where "
                    "every later step of the job can read it".format(
                        uses, departure)))
    code = 2 if diagnostics else (1 if findings else 0)
    return CheckoutReport(code, files, steps, tuple(findings),
                          _dedupe_diagnostics(diagnostics))


def render_checkout(report):
    """Render the checkout-credentials report deterministically."""
    lines = ["CHECKOUT CREDENTIALS:"]
    for diagnostic in report.diagnostics:
        if diagnostic.line:
            location = "{}:{}".format(diagnostic.source, diagnostic.line)
        else:
            location = diagnostic.source
        lines.append("  {} [{}] {}".format(
            location, diagnostic.code, diagnostic.message))
    for finding in report.findings:
        lines.append("  {} {}: {}".format(
            finding.kind, finding.identity, finding.message))
    if report.code == 2:
        lines.append(
            "CANNOT EVALUATE: checkout credentials were not determined.")
    elif report.code == 1:
        lines.append(
            "FAIL: {} of {} actions/checkout step(s) do not set "
            "persist-credentials: false.".format(
                len(report.findings), report.steps))
    else:
        lines.append(
            "PASS: {} actions/checkout step(s) in {} workflow file(s) each "
            "set persist-credentials: false.".format(
                report.steps, report.files))
    return "\n".join(lines)


# In-memory reversion of the failure-naming change, used only as the vector-26 flip.
SILENT_RUNNER_REVERT = (
    ('  if "$@"; then :; else\n'
     '    local rc=$?\n'
     '    failed=1\n'
     '    failed_names="${failed_names:+${failed_names}, }${name}"\n'
     '    echo "GATE FAILED: ${name} (exit ${rc})"\n'
     '  fi\n',
     '  if "$@"; then :; else failed=1; fi\n'),
    ('    gitleaks_rc=$?\n'
     '    failed=1\n'
     '    failed_names="${failed_names:+${failed_names}, }secrets (gitleaks)"\n'
     '    echo "GATE FAILED: secrets (gitleaks) (exit ${gitleaks_rc})"\n',
     '    failed=1\n'),
    ('  echo "FAILED GATES: ${failed_names}"\n', ""),
)

# Stub gates for runner_naming_problems. Both record their calls; python3 fails only
# the selected command, and gitleaks exits with the requested status. python3 is also a
# shell function that bash loads through BASH_ENV before the runner starts; it shadows
# the executable, saving a process per gate, and the executable remains the fallback.
# _prepare_stubs writes them once, before the scenario pool starts; vector 27 pins that.
# The runner's baseline-pin probe (python3 BASELINE_PROBE_ARGS) is the probe stand-in
# instead: it records its call in the separate log stub_probe_log names (when set),
# prints stub_probe_err on stderr and exits with stub_probe_rc (0, a usable ref, when
# unset), so the gate roster and its call log hold gates only.
_STUB_PYTHON3 = """#!/bin/sh
if [ "$*" = '""" + BASELINE_PROBE_ARGS + """' ]; then
  if [ -n "${stub_probe_log:-}" ]; then
    printf '%s\\n' "python3 $*" >> "$stub_probe_log" || exit 2
  fi
  printf '%s' "${stub_probe_err:-}" >&2
  exit "${stub_probe_rc:-0}"
fi
printf '%s\\n' "python3 $*" >> "$stub_log" || exit 2
if [ "$*" = "$stub_fail_command" ]; then
  exit 3
fi
exit 0
"""
_STUB_PYTHON3_FUNCTION = """python3() {
  if [ "$*" = '""" + BASELINE_PROBE_ARGS + """' ]; then
    if [ -n "${stub_probe_log:-}" ]; then
      printf '%s\\n' "python3 $*" >> "$stub_probe_log" || return 2
    fi
    printf '%s' "${stub_probe_err:-}" >&2
    return "${stub_probe_rc:-0}"
  fi
  printf '%s\\n' "python3 $*" >> "$stub_log" || return 2
  if [ "$*" = "$stub_fail_command" ]; then
    return 3
  fi
  return 0
}
"""
_STUB_GITLEAKS = """#!/bin/sh
printf '%s\\n' "gitleaks $*" >> "$stub_log" || exit 2
exit "$stub_gitleaks_rc"
"""
# The git stand-in: the runner runs no git command, so baseline_probe_problems sets
# stub_git_log and refuses any recorded call (a runner that probes with git again, as
# the reverted git show-ref probe did); it prints stub_git_err on stderr and exits with
# stub_git_rc (0 when unset).
_STUB_GIT = """#!/bin/sh
if [ -n "${stub_git_log:-}" ]; then
  printf '%s\\n' "git $*" >> "$stub_git_log" || exit 2
fi
printf '%s' "${stub_git_err:-}" >&2
exit "${stub_git_rc:-0}"
"""


def _prepare_stubs(root):
    """Write the stub gates once under root; return (bin directory, BASH_ENV file).

    Call this before any scenario thread starts and share the result read-only. execve
    of a file that any process holds open for writing fails ETXTBSY (bash reports exit
    126), and a child forked on another thread holds every descriptor open at that
    moment until it execs, so a stub written while scenarios run can be caught open by
    a sibling's fork. Scenario trees therefore hold only data that is never executed:
    the runner, which bash reads as its script argument, and the call log.
    """
    functions = root / "stubs.bash"
    functions.write_text(_STUB_PYTHON3_FUNCTION, encoding="utf-8")
    functions.chmod(0o400)
    bin_dir = root / "bin"
    bin_dir.mkdir()
    for name, body in (("python3", _STUB_PYTHON3), ("gitleaks", _STUB_GITLEAKS),
                       ("git", _STUB_GIT)):
        stub = bin_dir / name
        stub.write_text(body, encoding="utf-8")
        stub.chmod(0o500)
    bin_dir.chmod(0o500)
    return bin_dir, functions


def _run_runner_copy(text, stubs, fail_command="", gitleaks_rc=0, probe=None,
                     opt_out=None, width="1"):
    """Run text as tools/run_all_checks.sh in a scratch tree; return (rc, stdout lines, calls).

    stubs is the shared (bin directory, BASH_ENV file) pair from _prepare_stubs; nothing
    this writes is executed. probe, when given, is (exit status, stderr text) for the
    baseline-pin probe stand-in, whose calls and every git call are then appended to
    calls after the gate calls; otherwise the probe exits 0 silently, git exits 0
    silently, and neither is recorded. opt_out, when given, is the value of
    BASELINE_PROBE_OPT_OUT in the runner's environment (unset otherwise). width is the
    value of PARALLEL_WIDTH_VARIABLE (unset when None): "1" by default, so the stub
    call log keeps roster order; vector 50 runs the live runner at a larger width.
    """
    import os
    import shutil
    import subprocess
    import tempfile

    bash = shutil.which("bash")
    if bash is None:
        raise RuntimeError("bash not found")
    bin_dir, functions = stubs
    with tempfile.TemporaryDirectory(prefix="ci-parity-runner-") as tmp:
        root = Path(tmp)
        (root / "tools").mkdir()
        runner = root / "tools" / "run_all_checks.sh"
        runner.write_text(text, encoding="utf-8")
        log = root / "calls.log"
        log.write_text("", encoding="utf-8")
        env = dict(
            PATH=str(bin_dir) + os.pathsep + os.defpath,
            BASH_ENV=str(functions),
            HOME=tmp,
            LC_ALL="C",
            stub_log=str(log),
            stub_fail_command=fail_command,
            stub_gitleaks_rc=str(gitleaks_rc),
        )
        git_log = root / "git.log"
        if probe is not None:
            git_log.write_text("", encoding="utf-8")
            env.update(stub_probe_rc=str(probe[0]), stub_probe_err=probe[1],
                       stub_probe_log=str(git_log), stub_git_log=str(git_log))
        if opt_out is not None:
            env[BASELINE_PROBE_OPT_OUT] = opt_out
        if width is not None:
            env[PARALLEL_WIDTH_VARIABLE] = width
        proc = subprocess.run(
            [bash, "--noprofile", "--norc", str(runner)],
            cwd=tmp, env=env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=60)
        calls = log.read_text(encoding="utf-8").splitlines()
        if probe is not None:
            calls += git_log.read_text(encoding="utf-8").splitlines()
    return proc.returncode, proc.stdout.splitlines(), calls


# The dirname stand-in for dirname_guard_problems and cdpath_problems. It records
# each call as one record (_dirname_record) in the log its test names inside that
# test's own temporary directory, before it answers; a call it cannot record exits
# 2. Each test reads the log back through _dirname_calls_differ. The record line
# is its own constant so vector 46 can run each test against a stand-in whose
# record is wrong and require the test to report it.
_STUB_DIRNAME_RECORD = (
    """{ printf '%s\\0' dirname "$#" "$@" && printf '\\n'; }"""
    """ >> "$stub_dirname_log" || exit 2""")
_STUB_DIRNAME = """#!/bin/sh
""" + _STUB_DIRNAME_RECORD + """
printf '%s' "$stub_dirname_out"
exit "$stub_dirname_rc"
"""


def _dirname_record(call):
    """The bytes the dirname stand-in records for one call (a tuple of
    arguments): "dirname", the argument count and each argument, every field
    ended by a NUL, then a newline. An argument cannot hold a NUL and the count
    says how many fields follow, so the argument boundaries survive: dirname
    "-- $0" (one argument) and dirname -- "$0" (two) record different bytes, as
    do an argument holding a newline and two calls."""
    fields = ("dirname", str(len(call))) + tuple(call)
    return b"".join(field.encode("utf-8") + b"\0" for field in fields) + b"\n"


def _dirname_calls_differ(log, expected):
    """True when the dirname stand-in's log is not exactly one record
    (_dirname_record) per expected call (a tuple of arguments), in order. The
    log is compared as raw bytes, so a missing, extra, reordered, truncated or
    malformed record (a carriage return included), or an argument split or
    joined differently, differs. With no expected call the log must be absent:
    the stand-in creates it on its first call, so a log that is present, even
    empty, differs."""
    if _path_absent(log):
        return bool(expected)
    if not expected:
        return True
    return log.read_bytes() != b"".join(_dirname_record(call) for call in expected)


def _path_absent(path):
    """True when nothing is at path, False when something is; any other
    error (an unreadable parent, say) propagates, so it never reads as absent."""
    import os

    try:
        os.lstat(str(path))
    except FileNotFoundError:
        return True
    return False


def _dirname_guard_outcome(text, relative, scenario):
    """Run a runner text from relative in a scratch tree under one dirname
    scenario; return (rc, no gate launched, dirname calls differ).

    Scenarios: "missing" (no dirname on PATH), "failed" (prints . and exits 7),
    "empty" (prints nothing and exits 0) and "control" (prints the runner's true
    directory). Every stub is written before the one launch, from this thread.
    The dirname stand-in's log must hold exactly the binding's one call,
    dirname -- "$0" with $0 the runner path bash was given, or be absent under
    "missing", where no stand-in is on PATH: there only a runner that writes
    the log path itself makes it present (vector 46 runs such a runner red).
    """
    import os
    import shutil
    import subprocess
    import tempfile

    bash = shutil.which("bash")
    if bash is None:
        raise RuntimeError("bash not found")
    with tempfile.TemporaryDirectory(prefix="ci-parity-dirname-") as tmp:
        root = Path(tmp)
        bin_dir, functions = _prepare_stubs(root)
        runner = root / "tree" / relative
        runner.parent.mkdir(parents=True)
        runner.write_text(text, encoding="utf-8")
        caller = root / "caller"
        caller.mkdir()
        path = [str(bin_dir)]
        out, rc = {"failed": (".", "7"), "empty": ("", "0"),
                   "control": (str(runner.parent), "0")}.get(scenario, ("", "0"))
        if scenario != "missing":
            dirname_dir = root / "dirname-bin"
            dirname_dir.mkdir()
            stub = dirname_dir / "dirname"
            stub.write_text(_STUB_DIRNAME, encoding="utf-8")
            stub.chmod(0o500)
            path.insert(0, str(dirname_dir))
        log = root / "calls.log"
        dirname_log = root / "dirname.log"
        # Width 1: this PATH holds only the stand-ins, so the dispatcher must need no
        # other command (nproc, mktemp) there.
        env = dict(PATH=os.pathsep.join(path), BASH_ENV=str(functions),
                   HOME=tmp, LC_ALL="C", stub_log=str(log),
                   stub_fail_command="", stub_gitleaks_rc="0",
                   stub_dirname_out=out, stub_dirname_rc=rc,
                   stub_dirname_log=str(dirname_log))
        env[PARALLEL_WIDTH_VARIABLE] = "1"
        proc = subprocess.run(
            [bash, "--noprofile", "--norc", str(runner)],
            cwd=str(caller), env=env, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=600)
        expected = [] if scenario == "missing" else [("--", str(runner))]
        return (proc.returncode, _path_absent(log),
                _dirname_calls_differ(dirname_log, expected))


def _passing_status(text):
    """The exit status a passing run of a runner text gives, read from the
    runner itself: its one pass summary echo (the last line of a
    TERMINAL_SUMMARIES entry) and every line after it, run under bash. The
    echo is matched on the line the grammar reads (_strip_comment, then
    strip), so an indented echo or one with a trailing comment is found. None
    when the text holds no single pass echo, so no exit status matches it."""
    import shutil
    import subprocess

    bash = shutil.which("bash")
    if bash is None:
        raise RuntimeError("bash not found")
    lines = text.splitlines()
    ends = {summary[-1] for summary in TERMINAL_SUMMARIES}
    starts = [index for index, line in enumerate(lines)
              if _strip_comment(line).strip() in ends]
    if len(starts) != 1:
        return None
    proc = subprocess.run(
        [bash, "--noprofile", "--norc", "-c", "\n".join(lines[starts[0]:]) + "\n"],
        env=dict(LC_ALL="C"), stdin=subprocess.DEVNULL,
        capture_output=True, timeout=60)
    return proc.returncode


def _passing_status_wrong(passing):
    """True when the status a passing run gives is not 0 (or there is no
    single pass echo, None): every stub gate passes, so a pass path that
    exits non-zero is itself a fault, whatever the run's own status."""
    return passing != 0


def _status_differs(rc, passing):
    """True when a run's exit status is not the status a passing run gives;
    the dirname control and the CDPATH run each compare through here."""
    return rc != passing


def dirname_guard_problems(text, relative):
    """The scenarios a runner text fails: "pass-status" when the status a
    passing run gives (_passing_status) is not 0, each faulty dirname must
    exit 2 with no gate launched, and the control must launch gates and exit
    with that status. Every stub gate passes, so a control that launched
    gates and then failed is not a pass. "<scenario> calls" when the dirname
    stand-in's log is not exactly the calls that scenario expects."""
    passing = _passing_status(text)
    problems = ["pass-status"] if _passing_status_wrong(passing) else []
    for scenario in ("missing", "failed", "empty", "control"):
        rc, absent, calls_differ = _dirname_guard_outcome(text, relative, scenario)
        if scenario == "control":
            if absent or _status_differs(rc, passing):
                problems.append(scenario)
        elif (rc, absent) != (2, True):
            problems.append(scenario)
        if calls_differ:
            problems.append(scenario + " calls")
    return problems


# The python3 shell function for cdpath_problems: it also records the working
# directory each gate launches from, so a moved root shows in the log.
_STUB_PYTHON3_PWD_FUNCTION = """python3() {
  printf '%s\\n' "$PWD python3 $*" >> "$stub_log" || return 2
  return 0
}
"""


def _cdpath_outcome(text, relative):
    """Run a runner text by its RELATIVE path from its scratch tree's root
    under a CDPATH naming a decoy tree that holds the same relative directory;
    return (rc, tree, decoy, logged gate lines, dirname calls differ).

    dirname prints the relative directory, as the real one does for a relative
    $0. Every stub is written before the one launch, from this thread. The
    dirname stand-in's log must hold exactly the binding's one call,
    dirname -- "$0" with $0 the relative path bash was given.
    """
    import os
    import shutil
    import subprocess
    import tempfile

    bash = shutil.which("bash")
    if bash is None:
        raise RuntimeError("bash not found")
    with tempfile.TemporaryDirectory(prefix="ci-parity-cdpath-") as tmp:
        root = Path(tmp)
        bin_dir, _functions = _prepare_stubs(root)
        functions = root / "stubs-pwd.bash"
        functions.write_text(_STUB_PYTHON3_PWD_FUNCTION, encoding="utf-8")
        functions.chmod(0o400)
        tree = root / "tree"
        runner = tree / relative
        runner.parent.mkdir(parents=True)
        runner.write_text(text, encoding="utf-8")
        decoy = root / "decoy"
        (decoy / relative).parent.mkdir(parents=True)
        dirname_dir = root / "dirname-bin"
        dirname_dir.mkdir()
        stub = dirname_dir / "dirname"
        stub.write_text(_STUB_DIRNAME, encoding="utf-8")
        stub.chmod(0o500)
        log = root / "calls.log"
        dirname_log = root / "dirname.log"
        env = dict(PATH=os.pathsep.join([str(dirname_dir), str(bin_dir)]),
                   BASH_ENV=str(functions), HOME=tmp, LC_ALL="C",
                   CDPATH=str(decoy), stub_log=str(log),
                   stub_fail_command="", stub_gitleaks_rc="0",
                   stub_dirname_out=str(Path(relative).parent), stub_dirname_rc="0",
                   stub_dirname_log=str(dirname_log))
        env[PARALLEL_WIDTH_VARIABLE] = "1"  # as in _dirname_guard_outcome
        proc = subprocess.run(
            [bash, "--noprofile", "--norc", relative],
            cwd=str(tree), env=env, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=600)
        calls = ([] if _path_absent(log)
                 else log.read_text(encoding="utf-8").splitlines())
        calls_differ = _dirname_calls_differ(dirname_log, [("--", relative)])
        return proc.returncode, str(tree), str(decoy), calls, calls_differ


def cdpath_problems(text, relative):
    """What a relative start under a hostile CDPATH does wrong: "pass-status"
    when the status a passing run gives (_passing_status) is not 0, "no-gate"
    when no gate launches from the true tree, "moved" when any logged gate
    line names the decoy (a moved root, or a printed CDPATH match in a
    captured directory), and "exit" when the run does not exit with that
    status: every stub gate passes, so a run that logged a true-tree gate
    line and then failed is not a pass. "dirname-calls" when the dirname
    stand-in's log is not exactly the binding's one call."""
    passing = _passing_status(text)
    rc, tree, decoy, calls, dirname_calls_differ = _cdpath_outcome(text, relative)
    problems = ["pass-status"] if _passing_status_wrong(passing) else []
    if not any(call.startswith(tree + " python3 ") for call in calls):
        problems.append("no-gate")
    if any(decoy in call for call in calls):
        problems.append("moved")
    if _status_differs(rc, passing):
        problems.append("exit")
    if dirname_calls_differ:
        problems.append("dirname-calls")
    return problems


# The python3 shell function for parallel_dispatch_problems (vector 50). Each gate call
# records "S <arguments>" in the call log, prints "out <arguments>" on stdout and then
# "err <arguments>" on stderr; the
# baseline-pin probe stand-in exits 0 silently. The gate whose arguments equal
# stub_wait_command polls the call log, at most 150 times, for the start of the gate
# whose arguments equal stub_wait_for and records "O <arguments>" when it sees it: an
# overlap is that start recorded while the waiting gate still runs, which a run that
# starts one gate at a time never shows. With stub_hold set, every gate then runs a
# child subshell (a process the gate started, which a SIGTERM to the gate's own process
# alone does not end) that polls, at
# most 1000 times, for the file stub_hold names and records "E <arguments>" when it
# sees it, or "T <arguments>" when it polled all 1000 times without seeing it: a gate
# the runner stopped records neither, so a gate that outlived the runner is seen whether
# the release came before its polls ran out or not. The gate whose arguments equal
# stub_unreadable_command removes the capture file 0.out (the first gate's) of the
# runner's capture directory under TMPDIR; the gate whose arguments equal
# stub_killed_command ends its own process with SIGTERM; the gate whose arguments equal
# stub_int_command sends its own process SIGINT, which ends it only when SIGINT is not
# ignored there; the gate whose arguments equal stub_fail_command exits 3.
_STUB_PYTHON3_OVERLAP_FUNCTION = """python3() {
  if [ "$*" = '""" + BASELINE_PROBE_ARGS + """' ]; then
    return 0
  fi
  printf '%s\\n' "S $*" >> "$stub_log" || return 2
  printf '%s\\n' "out $*"
  printf '%s\\n' "err $*" >&2
  if [ "$*" = "$stub_wait_command" ]; then
    local tries=0
    while [ "$tries" -lt 150 ]; do
      if grep -qxF -- "S $stub_wait_for" "$stub_log"; then
        printf '%s\\n' "O $*" >> "$stub_log" || return 2
        break
      fi
      sleep 0.02
      tries=$((tries + 1))
    done
  fi
  if [ -n "$stub_hold" ]; then
    (
      held=0
      while [ "$held" -lt 1000 ]; do
        if [ -e "$stub_hold" ]; then
          printf '%s\\n' "E $*" >> "$stub_log" || exit 2
          exit 0
        fi
        sleep 0.02
        held=$((held + 1))
      done
      printf '%s\\n' "T $*" >> "$stub_log" || exit 2
    ) || return 2
  fi
  if [ "$*" = "$stub_unreadable_command" ]; then
    rm -- "$TMPDIR"/*/0.out || return 2
  fi
  if [ "$*" = "$stub_killed_command" ]; then
    kill -s TERM "$BASHPID"
  fi
  if [ "$*" = "$stub_int_command" ]; then
    kill -s INT "$BASHPID"
  fi
  if [ "$*" = "$stub_fail_command" ]; then
    return 3
  fi
  return 0
}
"""
# The gate width values vector 50 requires the runner to refuse with exit 2, its one
# PARALLEL_WIDTH_MESSAGE line on stderr, nothing on stdout and no gate started.
PARALLEL_BAD_WIDTHS = ("", "0", "00", "01", "-1", "+2", "1.5", "2 ", " 2", "x",
                       "1234567890")


def _run_dispatch_copy(text, bin_dir, functions, width, fail_command="",
                       wait=("", ""), nproc=None, unreadable_command="",
                       killed_command="", interrupt=None, int_command="",
                       session=False, group=False, hold=False, monitor=False):
    """Run text as tools/run_all_checks.sh in a scratch tree with the
    _STUB_PYTHON3_OVERLAP_FUNCTION gates and PARALLEL_WIDTH_VARIABLE set to width (unset
    when None); return (rc, stdout lines, stderr, call log lines, entries left in the
    scratch TMPDIR). wait is the (stub_wait_command, stub_wait_for) pair. nproc, when
    given, is what an nproc stand-in first on PATH prints. interrupt, when given, is a
    signal number: every gate holds (stub_hold) until released, the runner gets that
    signal once the log shows two gates started (rc None when it never does), and the
    gates are released after the runner has exited, with a grace of 1 s for any gate
    still running to record its "E" line. hold makes every gate hold the same way with
    no signal sent. With either, the line "R released" is appended to the call log
    right before the release, so a line above it was recorded before the runner had
    exited and been reaped. session starts the runner as the leader of a new session
    (so of its own process group, which holds only the runner and what it starts);
    group sends the signal to that process group with os.killpg, never to another,
    and, once the runner is reaped, appends "G present" to the call log when a process
    is still in that group 5 s later. monitor exports SHELLOPTS=monitor to the runner,
    which starts bash with job control on, as a caller with that variable exported
    would."""
    import os
    import shutil
    import subprocess
    import tempfile
    import time

    bash = shutil.which("bash")
    if bash is None:
        raise RuntimeError("bash not found")
    with tempfile.TemporaryDirectory(prefix="ci-parity-dispatch-") as tmp:
        root = Path(tmp)
        (root / "tree" / "tools").mkdir(parents=True)
        runner = root / "tree" / "tools" / "run_all_checks.sh"
        runner.write_text(text, encoding="utf-8")
        scratch = root / "scratch"
        scratch.mkdir()
        log = root / "calls.log"
        log.write_text("", encoding="utf-8")
        release = root / "release"
        path = str(bin_dir) + os.pathsep + os.defpath
        if nproc is not None:
            nproc_dir = root / "nproc-bin"
            nproc_dir.mkdir()
            stub = nproc_dir / "nproc"
            stub.write_text("#!/bin/sh\nprintf '%s\\n' '{}'\n".format(nproc), encoding="utf-8")
            stub.chmod(0o500)
            path = str(nproc_dir) + os.pathsep + path
        env = dict(PATH=path,
                   BASH_ENV=str(functions), HOME=tmp, LC_ALL="C",
                   TMPDIR=str(scratch), stub_log=str(log),
                   stub_fail_command=fail_command, stub_gitleaks_rc="0",
                   stub_wait_command=wait[0], stub_wait_for=wait[1],
                   stub_hold=str(release) if hold or interrupt is not None else "",
                   stub_unreadable_command=unreadable_command,
                   stub_killed_command=killed_command, stub_int_command=int_command)
        if width is not None:
            env[PARALLEL_WIDTH_VARIABLE] = width
        if monitor:
            env["SHELLOPTS"] = "monitor"
        argv = [bash, "--noprofile", "--norc", str(runner)]
        if interrupt is None and not hold:
            proc = subprocess.run(
                argv, cwd=str(root / "tree"), env=env, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=300, start_new_session=session)
            rc, out, err = proc.returncode, proc.stdout, proc.stderr
        else:
            with subprocess.Popen(
                    argv, cwd=str(root / "tree"), env=env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    start_new_session=session) as proc:
                started = interrupt is None
                for _ in range(1500 if interrupt is not None else 0):
                    started = (b"\n" + log.read_bytes()).count(b"\nS ") >= 2
                    if started or proc.poll() is not None:
                        break
                    time.sleep(0.02)
                if interrupt is not None and started and proc.poll() is None:
                    if group:
                        os.killpg(proc.pid, interrupt)
                    else:
                        proc.send_signal(interrupt)
                out, err = proc.communicate(timeout=120)
                rc = proc.returncode if started else None
            if group:
                gone = False
                for _ in range(100):
                    try:
                        os.killpg(proc.pid, 0)
                    except ProcessLookupError:
                        gone = True
                        break
                    time.sleep(0.05)
                if not gone:
                    with open(str(log), "ab") as handle:
                        handle.write(b"G present\n")
            with open(str(log), "ab") as handle:
                handle.write(b"R released\n")
            release.write_text("", encoding="utf-8")
            time.sleep(1.0)
        calls = log.read_text(encoding="utf-8").splitlines()
        left = sorted(os.listdir(str(scratch)))
    return rc, out.splitlines(), err, calls, left


PARALLEL_DISPATCH_LEGS = ("parallel", "serial", "widths", "cap", "alone", "killed",
                          "unreadable", "default", "interrupt", "interrupt-member",
                          "window", "early", "ahead", "outlast", "preset", "handling", "kill",
                          "sigint")


def parallel_dispatch_problems(text, legs=PARALLEL_DISPATCH_LEGS):
    """What the local runner text's parallel dispatch does wrong, as labelled problems
    (empty when nothing is wrong). Every stub gate passes unless named.

    parallel: at width 2 the first gate waits for the second gate's start, and the
    second gate exits 3. "overlap" when the first gate never saw the second start
    while it ran; "order" when the --- name --- headers are not the roster in order
    (the gitleaks header in its place), a gate's "out" line is not the line right
    after its own header, or any "out" line appears elsewhere; "calls" when the gates started are not each roster gate
    once; "failure" when the run does not exit 1 naming exactly the second gate (GATE
    FAILED with exit 3, then FAILED GATES and RESULT: FAIL); "cleanup" when anything
    is left in the run's TMPDIR (the capture directory the EXIT trap removes); "stream"
    when any "err" line (what a gate wrote on its stderr) is on the runner's stdout, or
    the "err" lines on the runner's stderr are not each roster gate's once in roster order.
    serial: at width 1 with the same wait, "serial-overlap" when an overlap is seen,
    "serial-order", "serial-stream" or "serial-result" as above for a passing run.
    widths: "width <value>" for each PARALLEL_BAD_WIDTHS value the runner does not
    refuse with exit 2, nothing on stdout, no gate started and the one message line.
    cap: at width 2 the first gate waits for the third gate's start; "cap" when it sees
    it, which needs three gates running at once.
    alone: at width 2 the baseline-pin gate waits for the start of the gate after it;
    "alone" when it sees it, so baseline-pin did not run alone.
    killed: at width 2 the second gate ends itself with SIGTERM; "killed" when the run
    does not exit 1 naming exactly that gate with exit 143.
    unreadable: at width 2 the first gate removes its own capture file; "unreadable"
    when the run does not exit 1 naming exactly that gate as unreadable, exit 0, and
    "unreadable-stderr" when that gate's "err" line is not on the runner's stderr (its
    captured stderr left unprinted because its stdout capture could not be read).
    default: PARALLEL_WIDTH_VARIABLE unset, with an nproc stand-in. Printing
    2 * PARALLEL_DEFAULT_CPU_SHARE (width 2), "default-parallel" when the first gate
    never sees the second start and "default-cap" when it sees the third start;
    printing 2 * PARALLEL_DEFAULT_CPU_SHARE - 1 (width 1), "default-small" when the
    first gate sees the second start.
    interrupt: at width 2, the runner started as the leader of a new session (so it
    leads its own process group), every gate holds; once two have started the runner
    gets SIGTERM, then (a second run) SIGINT. For each, "interrupt-<signal>-start" when two
    gates never started, "-exit" when the runner does not exit 128 plus the signal
    number, "-result" for any RESULT line, "-message" when no stderr line is the
    PARALLEL_STOP_MESSAGE line (bash may add a line for each gate it reaps after a
    signal), "-left" when a gate records "E" after the release (it
    was still running after the runner exited) and "-cleanup" when anything is left
    in TMPDIR.
    interrupt-member: as interrupt with SIGTERM only, but the runner started in this
    process's own process group, which it does not lead: "interrupt-member-SIGTERM-"
    with "start", "exit", "result", "message" and "cleanup" as above, and "stop" when
    any gate's hold ran out ("T") before the runner exited (the runner waited for
    gates it did not stop). A process a gate started is not signalled there, so a
    hold released after the runner exited may record "E"; that is not a problem.
    window: at width 2, in this process's own process group, every gate holding, the
    runner sends itself SIGTERM after its first background launch, once that gate has
    started and before that launch is counted (lines inserted in run_gate):
    "window-unstarted" when the wait for that start ran out, "window-exit" when it does
    not exit 143, "window-result", "window-message" as above, and "window-stop" when a
    hold ran out ("T") before the runner exited (the uncounted gate was not stopped).
    "window-fixture" when the count line to insert before is not there exactly once.
    early: as window, but the stop reaches the subshell while it cannot act on it, every
    time: the subshell of the first launch first sets a SIGTERM handler that only notes the
    signal (as the runner's handler, which bash leaves in place for a moment after the
    fork, takes a signal without effect), the runner sends itself SIGTERM once that
    handler is set, and the subshell goes on with its own text, SIGTERM at its default
    again, once it has noted the signal. "early-unnoted" when the handler wrote no mark to
    the call log (the signal did not reach the subshell), "early-exit", "early-result" and
    "early-message" as in window, "early-start" when a gate was started all the same,
    "early-cleanup" when anything is left in TMPDIR, and "early-fixture" when a line to edit
    is not there exactly once; then the same again with the runner started as the leader of a new session, as
    "early-group-unnoted", "early-group-exit" and so on.
    ahead: as early, with no gate holding, and with a pause right behind the SIGTERM that
    gate_stop sends to its group or to the last launch, until that subshell has ended or has
    started its gate: "ahead-start" when a gate was started, as when the file stop is made
    only after the signals; the other names as in early, from "ahead-unnoted" to
    "ahead-group-cleanup".
    outlast: at width 2, in this process's own process group, each subshell ignores SIGTERM
    and polls in place of its gate, the second one longer than the first; once two have
    started the runner gets SIGTERM. "outlast-start" when two never started, "outlast-exit"
    when it does not exit 143, "outlast-alive" when one of them was still running after the
    runner exited, "outlast-ids" when the runner's last wait named no process id (a wait
    function inserted in the runner records what it is given), and "outlast-fixture" when
    the text to edit is not there exactly once; then the same again with the first one the
    longer, as "outlast-first-start" and so on.
    preset: at width 2 the file stop is there from the start and no signal is sent: "preset"
    when the run does not exit 1 with RESULT: FAIL naming every gate but baseline-pin, and
    no other, with exit 143, and "preset-fixture" when the line to insert after is not there
    exactly once.
    handling: at width 2 each subshell, right before it starts its gate, writes the caught
    and ignored signal sets of its own process to the call log, as /proc names them (a line
    inserted in run_gate): "handling" when one of them holds SIGTERM, so that a SIGTERM
    there would not end the subshell, "handling-unread" when the log does not hold, for each
    of the two sets, as many whole lines (the name, a colon, a tab and 16 or more hex digits,
    nothing else) as there are gates but baseline-pin (as on a system without /proc or without
    grep; which gate wrote a line is not checked), and "handling-fixture" when the text to
    insert after is not there exactly once.
    kill: at width 2, the runner started as the leader of a new session, every gate
    holding; once two have started this process sends SIGKILL to the runner's process
    group (the gate recorder's timeout): "kill-start" when two gates never started,
    "kill-group" when a process is still in that group 5 s after the runner is reaped,
    and "kill-left" when a gate records "E" or "T" after that (a gate outside the
    group outlived the kill); then the same again with SHELLOPTS=monitor exported to
    the runner (job control inherited on), reported as "kill-monitor-start",
    "kill-monitor-group" and "kill-monitor-left".
    sigint: at width 2 the first gate sends itself SIGINT; "sigint" when the run does
    not exit 1 naming exactly that gate with exit 130 (the gate ignored SIGINT)."""
    import signal
    import tempfile

    problems = []
    registered = []
    expected_headers = []
    absent_lines = _baseline_absent_lines(text)
    for number, raw in enumerate(text.splitlines(), 1):
        if number in absent_lines:
            continue  # the probe block's absent branch; the probe stand-in reports the ref usable
        tokens = shlex.split(raw, comments=True)
        if tokens[:1] == ["run_gate"] and len(tokens) >= 3 and tokens[2] == "python3":
            registered.append((tokens[1], " ".join(tokens[3:])))
            expected_headers.append("--- {} ---".format(tokens[1]))
        elif raw.strip() == GITLEAKS_HEADER_ECHO:
            expected_headers.append("--- secrets (gitleaks) ---")
    if len(registered) < 2:
        return ["roster"]
    first, second = registered[0][1], registered[1][1]

    def order_wrong(lines):
        headers = [line for line in lines if line.startswith("--- ")]
        if headers != expected_headers:
            return True
        if sum(1 for line in lines if line.startswith("out ")) != len(registered):
            return True  # a gate's output printed again, or outside its own header
        for name, command in registered:
            at = lines.index("--- {} ---".format(name))
            if at + 1 >= len(lines) or lines[at + 1] != "out " + command:
                return True
        return False

    def stream_wrong(lines, err):
        if any(line.startswith("err ") for line in lines):
            return True  # a gate's stderr moved onto the runner's stdout
        return ([line for line in err.splitlines() if line.startswith("err ")]
                != ["err " + command for name, command in registered])

    with tempfile.TemporaryDirectory(prefix="ci-parity-dispatch-stubs-") as shared:
        stubs = _prepare_stubs(Path(shared))
        functions = Path(shared) / "stubs-overlap.bash"
        functions.write_text(_STUB_PYTHON3_OVERLAP_FUNCTION, encoding="utf-8")
        functions.chmod(0o400)
        try:
            if "parallel" in legs:
                rc, lines, err, calls, left = _run_dispatch_copy(
                    text, stubs[0], functions, "2", fail_command=second,
                    wait=(first, second))
                if "O " + first not in calls:
                    problems.append("overlap")
                if order_wrong(lines):
                    problems.append("order")
                if stream_wrong(lines, err):
                    problems.append("stream")
                started = sorted(call[2:] for call in calls if call.startswith("S "))
                if started != sorted(command for name, command in registered):
                    problems.append("calls")
                named = [line for line in lines if line.startswith("GATE FAILED:")]
                name = registered[1][0]
                if (rc != 1 or named != ["GATE FAILED: {} (exit 3)".format(name)]
                        or lines[-2:] != ["FAILED GATES: " + name, "RESULT: FAIL"]):
                    problems.append("failure")
                if left:
                    problems.append("cleanup")
            if "serial" in legs:
                rc, lines, err, calls, left = _run_dispatch_copy(
                    text, stubs[0], functions, "1", wait=(first, second))
                if "O " + first in calls:
                    problems.append("serial-overlap")
                if order_wrong(lines):
                    problems.append("serial-order")
                if stream_wrong(lines, err):
                    problems.append("serial-stream")
                if rc != 0 or lines[-1:] != ["RESULT: PASS"]:
                    problems.append("serial-result")
            if "widths" in legs:
                for value in PARALLEL_BAD_WIDTHS:
                    rc, lines, err, calls, left = _run_dispatch_copy(
                        text, stubs[0], functions, value)
                    if (rc != 2 or lines or calls
                            or err != PARALLEL_WIDTH_MESSAGE.format(value) + "\n"):
                        problems.append("width " + repr(value))
            third = registered[2][1] if len(registered) > 2 else None
            if "cap" in legs:
                rc, lines, err, calls, left = _run_dispatch_copy(
                    text, stubs[0], functions, "2", wait=(first, third))
                if third is None or "O " + first in calls:
                    problems.append("cap")
            if "alone" in legs:
                names = [name for name, command in registered]
                at = names.index("baseline-pin") if "baseline-pin" in names else -1
                if at < 0 or at + 1 >= len(registered):
                    problems.append("alone")
                else:
                    pin = registered[at][1]
                    rc, lines, err, calls, left = _run_dispatch_copy(
                        text, stubs[0], functions, "2",
                        wait=(pin, registered[at + 1][1]))
                    if "O " + pin in calls:
                        problems.append("alone")
            if "killed" in legs:
                rc, lines, err, calls, left = _run_dispatch_copy(
                    text, stubs[0], functions, "2", killed_command=second)
                name = registered[1][0]
                named = [line for line in lines if line.startswith("GATE FAILED:")]
                if (rc != 1 or named != ["GATE FAILED: {} (exit 143)".format(name)]
                        or lines[-2:] != ["FAILED GATES: " + name, "RESULT: FAIL"]):
                    problems.append("killed")
            if "unreadable" in legs:
                rc, lines, err, calls, left = _run_dispatch_copy(
                    text, stubs[0], functions, "2", unreadable_command=first)
                name = registered[0][0]
                named = [line for line in lines if line.startswith("GATE FAILED:")]
                want = ("GATE FAILED: {} (its captured output could not be read; "
                        "exit 0)".format(name))
                if (rc != 1 or named != [want]
                        or lines[-2:] != ["FAILED GATES: " + name, "RESULT: FAIL"]):
                    problems.append("unreadable")
                if "\n" + "err " + first + "\n" not in "\n" + err:
                    problems.append("unreadable-stderr")
            if "default" in legs:
                share = PARALLEL_DEFAULT_CPU_SHARE
                rc, lines, err, calls, left = _run_dispatch_copy(
                    text, stubs[0], functions, None, wait=(first, second),
                    nproc=str(2 * share))
                if "O " + first not in calls:
                    problems.append("default-parallel")
                rc, lines, err, calls, left = _run_dispatch_copy(
                    text, stubs[0], functions, None, wait=(first, third),
                    nproc=str(2 * share))
                if third is None or "O " + first in calls:
                    problems.append("default-cap")
                rc, lines, err, calls, left = _run_dispatch_copy(
                    text, stubs[0], functions, None, wait=(first, second),
                    nproc=str(2 * share - 1))
                if "O " + first in calls:
                    problems.append("default-small")
            if "interrupt" in legs:
                for label, signum in (("SIGTERM", signal.SIGTERM),
                                      ("SIGINT", signal.SIGINT)):
                    rc, lines, err, calls, left = _run_dispatch_copy(
                        text, stubs[0], functions, "2", interrupt=signum, session=True)
                    stem = "interrupt-" + label + "-"
                    if rc is None:
                        problems.append(stem + "start")
                        continue
                    if rc != 128 + int(signum):
                        problems.append(stem + "exit")
                    if any(line.startswith("RESULT:") for line in lines):
                        problems.append(stem + "result")
                    if "\n" + PARALLEL_STOP_MESSAGE + "\n" not in "\n" + err:
                        problems.append(stem + "message")
                    # "E " is a gate released after the runner exited and "T " one
                    # whose hold ran out first: either outlived the stop.
                    if any(call.startswith(("E ", "T ")) for call in calls):
                        problems.append(stem + "left")
                    if left:
                        problems.append(stem + "cleanup")

            def ran_out_first(calls):
                """True when a hold ran out ("T") above the "R released" line."""
                at = calls.index("R released") if "R released" in calls else len(calls)
                return any(call.startswith("T ") for call in calls[:at])

            if "interrupt-member" in legs:
                rc, lines, err, calls, left = _run_dispatch_copy(
                    text, stubs[0], functions, "2", interrupt=signal.SIGTERM)
                stem = "interrupt-member-SIGTERM-"
                if rc is None:
                    problems.append(stem + "start")
                else:
                    if rc != 128 + int(signal.SIGTERM):
                        problems.append(stem + "exit")
                    if any(line.startswith("RESULT:") for line in lines):
                        problems.append(stem + "result")
                    if "\n" + PARALLEL_STOP_MESSAGE + "\n" not in "\n" + err:
                        problems.append(stem + "message")
                    if ran_out_first(calls):
                        problems.append(stem + "stop")
                    if left:
                        problems.append(stem + "cleanup")
            if "window" in legs:
                count_line = "    gate_count=$((gate_count + 1))\n"
                if text.count(count_line) != 1:
                    problems.append("window-fixture")
                else:
                    # A gate that has not started would see the file stop and end by itself,
                    # so the signal waits for the start. The loop ends after 1000 polls.
                    rc, lines, err, calls, left = _run_dispatch_copy(
                        text.replace(count_line, (
                            "    local polls=0\n"
                            '    while ! grep -q "^S " "$stub_log" && [ "$polls" -lt 1000 ]; do\n'
                            "      sleep 0.02\n      polls=$((polls + 1))\n    done\n"
                            '    [ "$polls" -ge 1000 ] || echo "W started" >>"$stub_log"\n'
                            '    kill -s TERM "$$"\n') + count_line, 1),
                        stubs[0], functions, "2", hold=True)
                    if "W started" not in calls:
                        problems.append("window-unstarted")
                    if rc != 128 + int(signal.SIGTERM):
                        problems.append("window-exit")
                    if any(line.startswith("RESULT:") for line in lines):
                        problems.append("window-result")
                    if "\n" + PARALLEL_STOP_MESSAGE + "\n" not in "\n" + err:
                        problems.append("window-message")
                    if ran_out_first(calls):
                        problems.append("window-stop")
            for leg in ("early", "ahead"):
                if leg not in legs:
                    continue
                count_line = "    gate_count=$((gate_count + 1))\n"
                launch = "    ( trap - INT QUIT; "
                kills = ('    kill -s TERM -- "-$$"\n', '      kill -s TERM -- "$!" 2>/dev/null\n')
                if (text.count(count_line) != 1 or text.count(launch) != 1
                        or leg == "ahead" and any(text.count(kill) != 1 for kill in kills)):
                    problems.append(leg + "-fixture")
                    continue
                # Each loop ends after 1000 polls, so a broken copy cannot hang.
                held = text.replace(launch, (
                    "    ( early= tries=0; trap 'early=1; echo \"N noted\" >>\"$stub_log\"' TERM; "
                    'true >"$gate_dir/armed"; '
                    'while [ -z "$early" ] && [ "$tries" -lt 1000 ]; do sleep 0.02; '
                    "tries=$((tries + 1)); done; trap - TERM; trap - INT QUIT; "), 1)
                held = held.replace(count_line, (
                    "    local polls=0\n"
                    '    while [ ! -e "$gate_dir/armed" ] && [ "$polls" -lt 1000 ]; do\n'
                    "      sleep 0.02\n      polls=$((polls + 1))\n    done\n"
                    '    kill -s TERM "$$"\n') + count_line, 1)
                if leg == "ahead":
                    for kill in kills:
                        held = held.replace(kill, kill + (
                            '    polls=0\n    while kill -0 "$!" 2>/dev/null && '
                            '! grep -q "^S " "$stub_log" && [ "$polls" -lt 1000 ]; do\n'
                            "      sleep 0.02\n      polls=$((polls + 1))\n    done\n"), 1)
                for stem, session in ((leg + "-", False), (leg + "-group-", True)):
                    rc, lines, err, calls, left = _run_dispatch_copy(
                        held, stubs[0], functions, "2", hold=leg == "early", session=session)
                    if "N noted" not in calls:
                        problems.append(stem + "unnoted")
                    if rc != 128 + int(signal.SIGTERM):
                        problems.append(stem + "exit")
                    if any(line.startswith("RESULT:") for line in lines):
                        problems.append(stem + "result")
                    if "\n" + PARALLEL_STOP_MESSAGE + "\n" not in "\n" + err:
                        problems.append(stem + "message")
                    if any(call.startswith("S ") for call in calls):
                        problems.append(stem + "start")
                    if left:
                        problems.append(stem + "cleanup")
            if "outlast" in legs:
                look = '[ ! -e "$gate_dir/stop" ] || exit 143; '
                stop_trap = "trap 'gate_stop 130' INT\n"
                if text.count(look) != 1 or text.count(stop_trap) != 1:
                    problems.append("outlast-fixture")
                else:
                    waited = text.replace(stop_trap, (
                        'wait() { echo "W $*" >>"$stub_log"; builtin wait "$@"; }\n'
                        ) + stop_trap, 1)
                    for stem, polls in (("outlast-", "gate_count * 50 + 25"),
                                        ("outlast-first-", "75 - gate_count * 50")):
                        rc, lines, err, calls, left = _run_dispatch_copy(
                            waited.replace(look, look + (
                                "trap '' TERM; echo \"S $gate_count\" >>\"$stub_log\"; polls=0; "
                                'while [ ! -e "$stub_hold" ] && [ "$polls" -lt $((' + polls
                                + ')) ]; do sleep 0.02; polls=$((polls + 1)); done; '
                                'echo "L $gate_count" >>"$stub_log"; exit 0; '), 1),
                            stubs[0], functions, "2", interrupt=signal.SIGTERM)
                        if rc is None:
                            problems.append(stem + "start")
                            continue
                        if rc != 128 + int(signal.SIGTERM):
                            problems.append(stem + "exit")
                        ended = calls[:calls.index("R released")]
                        if (sum(call.startswith("L ") for call in ended)
                                != sum(call.startswith("S ") for call in calls)):
                            problems.append(stem + "alive")
                        waits = [call.split()[1:] for call in ended if call.startswith("W ")]
                        if not waits or not waits[-1]:
                            problems.append(stem + "ids")
            if "preset" in legs:
                exit_trap = "  trap 'rm -rf -- \"$gate_dir\"' EXIT\n"
                if text.count(exit_trap) != 1:
                    problems.append("preset-fixture")
                else:
                    rc, lines, err, calls, left = _run_dispatch_copy(
                        text.replace(exit_trap, exit_trap + '  true >"$gate_dir/stop"\n', 1),
                        stubs[0], functions, "2")
                    names = [name for name, _ in registered if name != "baseline-pin"]
                    named = [line for line in lines if line.startswith("GATE FAILED:")]
                    if (rc != 1 or lines[-1:] != ["RESULT: FAIL"]
                            or named != ["GATE FAILED: {} (exit 143)".format(name)
                                         for name in names]):
                        problems.append("preset")
            if "handling" in legs:
                look = '[ ! -e "$gate_dir/stop" ] || exit 143; '
                if text.count(look) != 1:
                    problems.append("handling-fixture")
                else:
                    # One grep takes both lines: a read builtin per line was seen to give cut
                    # lines while the number in the SigQ line changed its length.
                    rc, lines, err, calls, left = _run_dispatch_copy(
                        text.replace(look, look + (
                            'grep -E "^Sig(Cgt|Ign):" "/proc/$BASHPID/status" >>"$stub_log"; '
                            ), 1), stubs[0], functions, "2")
                    whole = [re.fullmatch(r"(SigCgt|SigIgn):\t([0-9A-Fa-f]{16,})", call)
                             for call in calls]
                    sets = [match.groups() for match in whole if match]
                    if any(int(value, 16) >> (int(signal.SIGTERM) - 1) & 1 for _, value in sets):
                        problems.append("handling")
                    gates = sum(name != "baseline-pin" for name, _ in registered)
                    if any([key for key, _ in sets].count(mark) != gates
                           for mark in ("SigCgt", "SigIgn")):
                        problems.append("handling-unread")
            if "kill" in legs:
                for stem, monitor in (("kill-", False), ("kill-monitor-", True)):
                    rc, lines, err, calls, left = _run_dispatch_copy(
                        text, stubs[0], functions, "2", interrupt=signal.SIGKILL,
                        session=True, group=True, monitor=monitor)
                    if rc is None:
                        problems.append(stem + "start")
                    else:
                        if "G present" in calls:
                            problems.append(stem + "group")
                        if any(call.startswith(("E ", "T ")) for call in calls):
                            problems.append(stem + "left")
            if "sigint" in legs:
                rc, lines, err, calls, left = _run_dispatch_copy(
                    text, stubs[0], functions, "2", int_command=first)
                name = registered[0][0]
                named = [line for line in lines if line.startswith("GATE FAILED:")]
                if (rc != 1 or named != ["GATE FAILED: {} (exit 130)".format(name)]
                        or lines[-2:] != ["FAILED GATES: " + name, "RESULT: FAIL"]):
                    problems.append("sigint")
        finally:
            stubs[0].chmod(0o700)  # so the shared directory can be removed
    return problems


# The argument lists vector 49 starts each runner with: a mistaken --help,
# a short flag, an empty argument, a bare --, a word holding a space, an option a
# gate takes, and two arguments (the first is the one named).
ARGUMENT_REFUSAL_CALLS = (
    ("--help",),
    ("-h",),
    ("",),
    ("--",),
    ("two words",),
    ("--self-test",),
    ("--help", "extra"),
)


def _argument_refusal_outcome(text, arguments, relative=LOCAL_SOURCE):
    """Run a runner text as relative in a scratch tree with the given arguments;
    return (rc, stdout, stderr, gate calls). Every gate is a stub executable
    (_prepare_stubs) that records its call, so a runner that ignored the
    arguments runs only the stub roster, never a real gate. No BASH_ENV is set:
    the environment below is the whole environment, so no startup file runs
    before the runner, and python3 resolves to the executable stub on PATH."""
    import os
    import shutil
    import subprocess
    import tempfile

    bash = shutil.which("bash")
    if bash is None:
        raise RuntimeError("bash not found")
    with tempfile.TemporaryDirectory(prefix="ci-parity-arguments-") as tmp:
        root = Path(tmp)
        bin_dir, _functions = _prepare_stubs(root)
        tree = root / "tree"
        runner = tree / relative
        runner.parent.mkdir(parents=True)
        runner.write_text(text, encoding="utf-8")
        log = root / "calls.log"
        env = dict(PATH=str(bin_dir) + os.pathsep + os.defpath,
                   HOME=tmp, LC_ALL="C",
                   stub_log=str(log), stub_fail_command="", stub_gitleaks_rc="0")
        proc = subprocess.run(
            [bash, "--noprofile", "--norc", str(runner)] + list(arguments),
            cwd=str(tree), env=env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=600)
        calls = ([] if _path_absent(log)
                 else log.read_text(encoding="utf-8").splitlines())
    return proc.returncode, proc.stdout, proc.stderr, calls


def argument_refusal_problems(text, relative=LOCAL_SOURCE):
    """What the runner at relative does wrong when started with arguments: for
    each list in ARGUMENT_REFUSAL_CALLS it must exit 2, print nothing on stdout
    (no gate header), launch no gate, and print exactly one line on stderr, the
    usage message (LOCAL_ARGUMENT_REFUSAL_MESSAGE) naming the first argument."""
    problems = []
    for arguments in ARGUMENT_REFUSAL_CALLS:
        rc, out, err, calls = _argument_refusal_outcome(text, arguments, relative)
        want = LOCAL_ARGUMENT_REFUSAL_MESSAGE.format(arguments[0]) + "\n"
        label = " ".join(repr(argument) for argument in arguments)
        if rc != 2:
            problems.append("{}: exit {}, expected 2".format(label, rc))
        if out:
            problems.append("{}: printed on stdout before refusing".format(label))
        if calls:
            problems.append("{}: launched {} gate(s)".format(label, len(calls)))
        if err != want:
            problems.append("{}: stderr {!r}, expected {!r}".format(label, err[:200], want))
    return problems


def _naming_scenarios(text):
    """Build the runtime scenarios; the module docstring discloses residual masks."""
    registered = []
    absent_lines = _baseline_absent_lines(text)
    for number, raw in enumerate(text.splitlines(), 1):
        if number in absent_lines:
            continue  # the probe block's absent branch; the probe stand-in reports the ref usable
        tokens = shlex.split(raw, comments=True)
        if tokens[:1] == ["run_gate"] and len(tokens) >= 3:
            registered.append((tokens[1], " ".join(tokens[3:])))
    scenarios = [
        ("passing", "", 0, ()),
        ("combined failure", "-I -B tools/check_leaks.py", 1,
         (("secrets (gitleaks)", 1), ("leaks", 3))),
        ("gitleaks only", "", 1, (("secrets (gitleaks)", 1),)),
    ]
    # Each registered gate fails alone, so a mask conditional on one gate's failure is
    # exercised wherever it sits. Gates sharing a command fail together.
    for command in dict.fromkeys(command for name, command in registered):
        failing = tuple((name, 3) for name, other in registered if other == command)
        scenarios.append(("{} alone".format(failing[0][0]), command, 0, failing))
    return scenarios


def runner_naming_problems(text, first_only=False):
    """Return the failure-naming problems of runner text; empty means failures are named.

    first_only stops after the first batch of scenarios with a problem, for a fixture
    that only needs to be caught.
    """
    import tempfile
    from concurrent.futures import ThreadPoolExecutor

    roster = []
    registered = []
    absent_lines = _baseline_absent_lines(text)
    for number, raw in enumerate(text.splitlines(), 1):
        if number in absent_lines:
            continue  # the probe block's absent branch; the probe stand-in reports the ref usable
        tokens = shlex.split(raw, comments=True)
        if tokens[:1] == ["run_gate"] and len(tokens) >= 3:
            name, command = tokens[1], tokens[2:]
            if command[0] != "python3":
                return ["runner stub does not support {!r}".format(command)]
            registered.append((name, " ".join(command[1:])))
            roster.append((name, " ".join(command)))
        elif tokens[:2] == ["if", "gitleaks"]:
            roster.append(("secrets (gitleaks)", " ".join(tokens[1:-1]).rstrip(";")))
    if not registered:
        return ["runner has no registered gates"]
    expected_calls = [command for name, command in roster]
    expected_headers = ["--- {} ---".format(name) for name, command in roster]
    scenarios = _naming_scenarios(text)
    problems = []
    workers = 4
    with tempfile.TemporaryDirectory(prefix="ci-parity-stubs-") as shared:
        # Every executable exists, closed, before the pool does; see _prepare_stubs.
        try:
            stubs = _prepare_stubs(Path(shared))
        except OSError as exc:
            return ["runner stubs could not be prepared: {!r}".format(exc)]

        def run(scenario):
            try:
                return _run_runner_copy(text, stubs, scenario[1], scenario[2])
            except Exception as exc:  # no bash, a scratch-tree error, or a timeout
                return exc

        try:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                for start in range(0, len(scenarios), workers):
                    batch = scenarios[start:start + workers]
                    for scenario, outcome in zip(batch, pool.map(run, batch)):
                        problems.extend(_scenario_problems(
                            scenario, outcome, expected_calls, expected_headers))
                    if first_only and problems:
                        break
        finally:
            stubs[0].chmod(0o700)  # so the shared directory can be removed
    return problems


def _scenario_problems(scenario, outcome, expected_calls, expected_headers):
    """Return the problems of one runner_naming_problems scenario's outcome."""
    label, command, gitleaks_rc, failures = scenario
    if isinstance(outcome, Exception):
        return ["{}: runner copy did not complete: {!r}".format(label, outcome)]
    rc, lines, calls = outcome
    problems = []
    expected_rc = 1 if failures else 0
    if rc != expected_rc:
        problems.append("{}: exit {}, expected {}".format(label, rc, expected_rc))
    named = [line for line in lines if line.startswith("GATE FAILED:")]
    expected_named = [
        "GATE FAILED: {} (exit {})".format(name, status)
        for name, status in failures
    ]
    if named != expected_named:
        problems.append("{}: named {!r}, expected {!r}".format(
            label, named, expected_named))
    summaries = [line for line in lines if line.startswith("FAILED GATES:")]
    expected_summaries = (
        ["FAILED GATES: " + ", ".join(name for name, status in failures)]
        if failures else []
    )
    ending = expected_summaries + ["RESULT: FAIL" if failures else "RESULT: PASS"]
    if summaries != expected_summaries or lines[-len(ending):] != ending:
        problems.append("{}: unexpected summary or result {!r}".format(
            label, lines[-len(ending):]))
    headers = [line for line in lines if line.startswith("--- ")]
    if calls != expected_calls or headers != expected_headers:
        problems.append("{}: calls or headers differ from the declared roster".format(
            label))
    return problems


# Each outcome of the gate's --probe-local-base the runner's baseline-pin block must
# handle: (label, exit status, stderr text, the baseline-pin call expected or None,
# whether the run passes). The probe exits 2 with a CANNOT EVALUATE line for a broken
# loose ref, a broken packed-refs line, a dangling symbolic ref and every other
# failure; the remaining rows are outcomes the probe is not meant to give.
BASELINE_PROBE_SCENARIOS = (
    ("present", 0, "", "python3 -I -B tools/check_baseline_pin.py --local-base "
     "refs/remotes/origin/main", True),
    ("absent", 1, "", "python3 -I -B tools/check_baseline_pin.py", False),
    ("cannot evaluate (a broken or dangling ref)", 2,
     "CANNOT EVALUATE: base: refs/remotes/origin/main does not resolve\n", None, False),
    ("probe exit 2 silent", 2, "", None, False),
    ("absent with stderr", 1, "error: x\n", None, False),
    ("present with stderr", 0, "warning: x\n", None, False),
    ("absent with only line feeds on stderr", 1, "\n\n", None, False),
    ("present with only a line feed on stderr", 0, "\n", None, False),
    ("probe exit 127 with stderr", 127, "python3: command not found\n", None, False),
    ("probe exit 3 silent", 3, "", None, False),
)
# The same outcomes with the opt-out set (BASELINE_PROBE_OPT_OUT=1): only the genuine
# absence changes, to a pass after the NOTE and the bare gate; a value other than 1
# is no opt-out. Each row is (label, exit status, stderr text, opt-out value, the
# baseline-pin call expected or None, whether the run passes).
BASELINE_PROBE_OPT_OUT_SCENARIOS = (
    ("absent, opted out", 1, "", "1", "python3 -I -B tools/check_baseline_pin.py", True),
    ("absent, opt-out set to yes", 1, "", "yes", "python3 -I -B tools/check_baseline_pin.py",
     False),
    ("cannot evaluate, opted out", 2,
     "CANNOT EVALUATE: base: refs/remotes/origin/main does not resolve\n", "1", None, False),
    ("absent with stderr, opted out", 1, "error: x\n", "1", None, False),
    ("absent with only line feeds on stderr, opted out", 1, "\n", "1", None, False),
)
BASELINE_PROBE_CALL = "python3 " + BASELINE_PROBE_ARGS


def baseline_probe_problems(text):
    """Run text as the local runner once per BASELINE_PROBE_SCENARIOS outcome of its
    probe (every gate stub passing); return the problems, empty when each outcome is
    handled. The probe must run exactly once, as BASELINE_PROBE_CALL, and no git command
    may run. Exit 0 with nothing on stderr passes --local-base; exit 1 with nothing on
    stderr prints BASELINE_PROBE_NOTE exactly once, runs the gate bare and names
    baseline-pin as failed and fails the run unless BASELINE_PROBE_OPT_OUT is exactly 1
    (BASELINE_PROBE_OPT_OUT_SCENARIOS), and when it fails the run its summary starts
    with BASELINE_FETCH_SUMMARY, directly before the FAILED GATES line; every other
    outcome runs no baseline-pin gate call, prints no fetch summary line, names
    baseline-pin as failed and fails the run, opt-out or not. A stderr of only line
    feeds is output on stderr."""
    import tempfile

    problems = []
    scenarios = ([(label, status, err, None, want_call, passes)
                  for label, status, err, want_call, passes in BASELINE_PROBE_SCENARIOS]
                 + list(BASELINE_PROBE_OPT_OUT_SCENARIOS))
    with tempfile.TemporaryDirectory(prefix="ci-parity-probe-") as shared:
        stubs = _prepare_stubs(Path(shared))
        try:
            for label, status, err, opt_out, want_call, passes in scenarios:
                try:
                    rc, lines, calls = _run_runner_copy(
                        text, stubs, probe=(status, err), opt_out=opt_out)
                except Exception as exc:  # no bash, a scratch-tree error, or a timeout
                    problems.append("{}: runner copy did not complete: {!r}".format(
                        label, exc))
                    continue
                if calls.count(BASELINE_PROBE_CALL) != 1 or any(
                        call.startswith("git ") for call in calls):
                    problems.append("{}: the probe did not run exactly once as "
                                    "{!r}, or a git command ran".format(
                                        label, BASELINE_PROBE_CALL))
                pin_calls = [call for call in calls
                             if "tools/check_baseline_pin.py" in call
                             and call != BASELINE_PROBE_CALL]
                if pin_calls != ([want_call] if want_call else []):
                    problems.append("{}: baseline-pin calls {!r}".format(
                        label, pin_calls))
                notes = [line for line in lines if line.startswith(
                    "NOTE: baseline-pin base comparison")]
                if notes != ([BASELINE_PROBE_NOTE] if status == 1 and not err else []):
                    problems.append("{}: NOTE lines {!r}".format(label, notes))
                # A genuine absence that fails the run starts its summary with the one
                # fetch command, directly before the FAILED GATES line; no other run
                # prints it.
                fetch = [index for index, line in enumerate(lines)
                         if line.startswith("FETCH FIRST:")]
                want_fetch = status == 1 and not err and not passes
                if ([lines[index] for index in fetch]
                        != ([BASELINE_FETCH_SUMMARY] if want_fetch else [])
                        or (want_fetch and lines[fetch[0] + 1:fetch[0] + 2]
                            != ["FAILED GATES: baseline-pin"])):
                    problems.append("{}: summary fetch lines {!r}".format(
                        label, [lines[index] for index in fetch]))
                if rc != (0 if passes else 1):
                    problems.append("{}: exit {}".format(label, rc))
                named = [line for line in lines if line.startswith(
                    "GATE FAILED: baseline-pin")]
                if passes == bool(named) or (not passes and (
                        "FAILED GATES: baseline-pin" not in lines
                        or lines[-1:] != ["RESULT: FAIL"])):
                    problems.append("{}: failure naming {!r}".format(label, named))
        finally:
            stubs[0].chmod(0o700)  # so the shared directory can be removed
    return problems


# The CI baseline-pin step (quality.yml's "Site baseline pin"). The ALLOWLIST rows admit
# its three gate forms (--base HEAD^1, --base <ref:$PUSH_BEFORE>, --base HEAD^), but
# parity reconciles forms only, not which event selects each; that choice is the step's
# run block. baseline_base_selection_problems reads the step from the workflow text,
# requires its header (shell and the two env bindings the block reads) to be exactly
# BASELINE_BASE_STEP_HEADER, and runs its run block under the Actions bash options with
# the runner stubs (_prepare_stubs, every gate stub passing) once per
# BASELINE_BASE_SCENARIOS row (vector 48). The stubs hold no history, so the multi-commit
# push row is a before SHA that is not HEAD^ (and holds zero digits, so only an all-zero
# SHA reads as none): it requires the gate's base to be that exact SHA, never HEAD^.
# The stubbed run sets no runner variable (GITHUB_*, RUNNER_*, CI), so it proves the
# behaviour of a fixed text only: the run block is pinned verbatim as
# BASELINE_BASE_RUN_BLOCK, which vector 48 runs once per scenario, and the live parity
# run (_baseline_base_pin_findings) reports any departure from it as a
# baseline-base-pin finding (exit 1). The step's comment in quality.yml names the
# constant, so a reviewed change updates both together.
BASELINE_BASE_STEP_NAME = "      - name: Site baseline pin"
BASELINE_BASE_STEP_HEADER = (
    "        " + STEP_SHELL_LINE,
    "        env:",
    "          EVENT_NAME: ${{ github.event_name }}",
    "          PUSH_BEFORE: ${{ github.event.before }}",
    "        run: |",
)
BASELINE_BASE_RUN_INDENT = "          "
# The reviewed run block, dedented by BASELINE_BASE_RUN_INDENT as
# _baseline_base_selection_block returns it.
BASELINE_BASE_RUN_BLOCK = (
    'set -euo pipefail\n'
    'if [ "$EVENT_NAME" = "pull_request" ]; then\n'
    '  python3 -I -B tools/check_baseline_pin.py --base "HEAD^1"\n'
    'else\n'
    '  if [ "$EVENT_NAME" = "push" ]; then\n'
    '    if [ -z "${PUSH_BEFORE//0/}" ]; then\n'
    '      echo "CANNOT EVALUATE: the push event names no commit before the pushed'
    ' range (its before SHA is missing or all zero), so the baseline-pin'
    ' base-coupling leg has no base; fail closed"\n'
    '      exit 1\n'
    '    fi\n'
    '    python3 -I -B tools/check_baseline_pin.py --base "$PUSH_BEFORE"\n'
    '  else\n'
    '    python3 -I -B tools/check_baseline_pin.py --base "HEAD^"\n'
    '  fi\n'
    'fi\n'
)
# The gate's script and flag as the step spells them; each occurrence in quality.yml
# must be one of the pinned block's.
BASELINE_BASE_GATE_TEXT = "tools/check_baseline_pin.py --base"
BASELINE_BASE_GATE = "python3 -I -B tools/check_baseline_pin.py --base "
BASELINE_BASE_BEFORE = "1f0e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c"
BASELINE_BASE_CANNOT = (
    "CANNOT EVALUATE: the push event names no commit before the pushed range")
# (label, EVENT_NAME, PUSH_BEFORE, the one gate call expected or None, exit status
# expected, whether the gate stub fails with exit 3). None means the step prints one
# BASELINE_BASE_CANNOT line and fails closed before any gate runs. The failing-gate row
# requires the step to propagate the gate's exit 3 after exactly its one gate call, so
# a fallback gate call or a masked status is caught.
BASELINE_BASE_SCENARIOS = (
    ("pull request", "pull_request", "", BASELINE_BASE_GATE + "HEAD^1", 0, False),
    ("pull request carrying a before SHA", "pull_request", BASELINE_BASE_BEFORE,
     BASELINE_BASE_GATE + "HEAD^1", 0, False),
    ("multi-commit push", "push", BASELINE_BASE_BEFORE,
     BASELINE_BASE_GATE + BASELINE_BASE_BEFORE, 0, False),
    ("multi-commit push whose gate fails", "push", BASELINE_BASE_BEFORE,
     BASELINE_BASE_GATE + BASELINE_BASE_BEFORE, 3, True),
    ("manual run", "workflow_dispatch", "", BASELINE_BASE_GATE + "HEAD^", 0, False),
    ("push with a missing before SHA", "push", "", None, 1, False),
    ("push with an all-zero before SHA", "push", "0" * 40, None, 1, False),
)


def _baseline_base_selection_block(text):
    """Return (header lines, run block) of the one BASELINE_BASE_STEP_NAME step in
    workflow text read_runner_text returned, the run block dedented by
    BASELINE_BASE_RUN_INDENT with trailing blank lines dropped; or (None, why) when the
    step does not occur exactly once or has no run: | line in its own keys."""
    lines = text.splitlines()
    starts = [index for index, line in enumerate(lines)
              if line == BASELINE_BASE_STEP_NAME]
    if len(starts) != 1:
        return None, "the step {!r} occurs {} times".format(
            BASELINE_BASE_STEP_NAME.strip(), len(starts))
    header = []
    index = starts[0] + 1
    while index < len(lines) and lines[index].startswith("        "):
        header.append(lines[index])
        index += 1
        if header[-1] == "        run: |":
            break
    else:
        return None, "the step has no run: | line among its own keys"
    body = []
    for line in lines[index:]:
        if line.strip() and not line.startswith(BASELINE_BASE_RUN_INDENT):
            break
        body.append(line[len(BASELINE_BASE_RUN_INDENT):] if line.strip() else "")
    while body and not body[-1]:
        body.pop()
    return tuple(header), "\n".join(body) + "\n"


def _baseline_base_pin_problem(text):
    """Return why the CI baseline-pin step of quality.yml text departs from the pinned
    BASELINE_BASE_RUN_BLOCK, or None when it does not: the step must occur exactly once
    with a run: | line, its run block must be BASELINE_BASE_RUN_BLOCK exactly, and every
    BASELINE_BASE_GATE_TEXT occurrence in the text must be one of that block's."""
    header, block = _baseline_base_selection_block(text)
    if header is None:
        return block
    if block != BASELINE_BASE_RUN_BLOCK:
        got, want = block.split("\n"), BASELINE_BASE_RUN_BLOCK.split("\n")
        at = next((index for index, (left, right) in enumerate(zip(got, want))
                   if left != right), min(len(got), len(want)))
        return ("its run block departs from the pinned BASELINE_BASE_RUN_BLOCK at "
                "block line {}: got {!r}, expected {!r}".format(
                    at + 1, got[at] if at < len(got) else None,
                    want[at] if at < len(want) else None))
    if text.count(BASELINE_BASE_GATE_TEXT) != BASELINE_BASE_RUN_BLOCK.count(
            BASELINE_BASE_GATE_TEXT):
        return ("{!r} occurs {} times in the workflow, {} of them in the pinned run "
                "block; it runs nowhere else".format(
                    BASELINE_BASE_GATE_TEXT, text.count(BASELINE_BASE_GATE_TEXT),
                    BASELINE_BASE_RUN_BLOCK.count(BASELINE_BASE_GATE_TEXT)))
    return None


def _baseline_base_pin_findings(text, source):
    """The live parity leg of the baseline-pin base selection: in quality.yml text that
    names the step or runs the gate with --base, a departure from the pinned run block
    (_baseline_base_pin_problem) is a baseline-base-pin finding. The stubbed run of
    vector 48 sets no runner variable, so only this pin holds an edit keyed on one (an
    if [ -n "${GITHUB_ACTIONS:-}" ] rebinding PUSH_BEFORE or EVENT_NAME). Other
    sources, and quality.yml text with neither, are not read here."""
    if source != CI_SOURCE or (BASELINE_BASE_STEP_NAME not in text
                               and BASELINE_BASE_GATE_TEXT not in text):
        return []
    problem = _baseline_base_pin_problem(text)
    if problem is None:
        return []
    return [Finding(
        "baseline-base-pin",
        BASELINE_BASE_STEP_NAME.strip()[len("- name: "):],
        "the step {!r} of {}: {}; only the pinned text is known to select each "
        "event's reviewed base, so update the step and the constant together".format(
            BASELINE_BASE_STEP_NAME.strip(), source, problem),
    )]


def baseline_base_selection_problems(text):
    """Run the CI baseline-pin step of workflow text once per BASELINE_BASE_SCENARIOS
    row; return the problems, empty when every event selects its reviewed base. The
    step header must be BASELINE_BASE_STEP_HEADER exactly (the env the stubs stand in
    for) and its run block BASELINE_BASE_RUN_BLOCK exactly (_baseline_base_pin_problem);
    the run block read from the text is run either way, through
    _baseline_base_run_problems."""
    header, block = _baseline_base_selection_block(text)
    if header is None:
        return ["step: " + block]
    problems = []
    if header != BASELINE_BASE_STEP_HEADER:
        problems.append("step header {!r}, expected {!r}".format(
            header, BASELINE_BASE_STEP_HEADER))
    pin = _baseline_base_pin_problem(text)
    if pin is not None:
        problems.append("pin: " + pin)
    return problems + _baseline_base_run_problems(block)


def _baseline_base_run_problems(block):
    """Run the run block text once per BASELINE_BASE_SCENARIOS row; return the problems.
    Each row's run must record exactly its expected gate call (no other python3 call)
    and exit with its expected status. A row that expects a gate call must print no
    CANNOT EVALUATE line at all; a row that expects none must print exactly one, and it
    must start with BASELINE_BASE_CANNOT."""
    import tempfile

    problems = []
    with tempfile.TemporaryDirectory(prefix="ci-parity-base-") as shared:
        stubs = _prepare_stubs(Path(shared))
        try:
            for (label, event, before, want_call, want_rc,
                 gate_fails) in BASELINE_BASE_SCENARIOS:
                # The Actions shell: bash runs the step as bash -e -o pipefail; the
                # env: bindings arrive as exported variables. The stub matches its
                # arguments, the call without the leading "python3 ".
                fail = want_call[len("python3 "):] if gate_fails else ""
                script = ("set -eo pipefail\n"
                          "export EVENT_NAME=" + shlex.quote(event) + "\n"
                          "export PUSH_BEFORE=" + shlex.quote(before) + "\n" + block)
                try:
                    rc, lines, calls = _run_runner_copy(script, stubs, fail_command=fail)
                except Exception as exc:  # no bash, a scratch-tree error, or a timeout
                    problems.append("{}: step copy did not complete: {!r}".format(
                        label, exc))
                    continue
                if calls != ([want_call] if want_call else []):
                    problems.append("{}: gate calls {!r}, expected {!r}".format(
                        label, calls, [want_call] if want_call else []))
                if rc != want_rc:
                    problems.append("{}: exit {}, expected {}".format(label, rc, want_rc))
                cannot = [line for line in lines if line.startswith("CANNOT EVALUATE:")]
                if want_call is not None:
                    # A successful scenario prints no cannot-evaluate diagnostic at all,
                    # whatever its wording.
                    if cannot:
                        problems.append("{}: CANNOT EVALUATE lines {!r}, expected "
                                        "none".format(label, cannot))
                elif len(cannot) != 1 or not cannot[0].startswith(BASELINE_BASE_CANNOT):
                    problems.append("{}: CANNOT EVALUATE lines {!r}, expected one "
                                    "starting {!r}".format(
                                        label, cannot, BASELINE_BASE_CANNOT))
        finally:
            stubs[0].chmod(0o700)  # so the shared directory can be removed
    return problems


# Process-wide audit hook (CPython cannot remove one), inert unless a recorder is
# registered in _WRITE_RECORDERS; the same shape as tools/selftest_git_fixture_env.py.
_WRITE_RECORDERS = []
_WRITE_AUDIT_INSTALLED = False


def _dispatch_write_audit(event, args):
    for recorder in tuple(_WRITE_RECORDERS):
        recorder(event, args)


def _stubs_prepared_before_pool(text, red_command):
    """Return the stub-ordering evidence of one runner_naming_problems(text) call.

    DETERMINISTIC guard for the ETXTBSY ordering in runner_naming_problems (no stress,
    no timing), in the style of the config/executables-prepared-before-pool control in
    tools/selftest_git_fixture_env_config_combined.py: every file a scenario executes must
    be written and chmodded on the MAIN thread before the scenario pool is constructed. A CPython
    audit hook records every open-for-write, chmod, rename, link and symlink with its
    thread and whether the pool exists yet; just before each scenario starts bash,
    inside the pool, a snapshot lists the executable files in its stub PATH entry and
    in its scenario tree. Writing stubs per scenario again turns this red on every run,
    whether or not a fork happens to race a write. The scenario failing red_command
    chmods the shared gitleaks stub from inside the pool and must be flagged, so a
    recorder that sees nothing cannot pass; the required-stub and
    every-executable-was-seen legs keep the rest from passing vacuously.
    File-descriptor-only operations (os.fchmod, a write through an inherited
    descriptor) are outside what these audit events name, as is an os.open with
    dir_fd (the open audit event carries no dir_fd argument, so a relative path
    opened that way stays working-directory-resolved and is not matched to the
    stub) and a write made by a child process (a cp or install run in a
    subprocess); only the never-seen-written leg catches a stub that no Python
    code wrote. A dir_fd-relative path is resolved through /proc/self/fd only for
    the os.chmod, os.rename, os.link and os.symlink events, and only where that
    pseudo-filesystem exists; without it such a path stays working-directory-
    resolved, the same residual class as the descriptor-only operations.

    Returns (pool constructed, scenarios observed, distinct stub directories, required
    stubs missing, executables never seen written, executables in scenario trees, and
    sorted (name, event, count) writes to an executable after the pool was constructed,
    counted so the red chmod cannot mask a real one).
    """
    import collections
    import concurrent.futures
    import os
    import subprocess
    import threading
    from unittest.mock import patch

    global _WRITE_AUDIT_INSTALLED
    write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    target = {"open": 0, "os.chmod": 0, "os.rename": 1, "os.link": 1, "os.symlink": 1}
    # Index of the dir_fd argument that scopes each event's recorded path (the dst
    # path for rename and link); open events carry no dir_fd.
    dir_fd_index = {"os.chmod": 2, "os.rename": 3, "os.link": 3, "os.symlink": 2}
    main_thread = threading.main_thread().ident
    real_run = subprocess.run
    pool_started = []
    events = []
    snapshots = []

    def record(event, args):
        if event not in target or (event == "open" and not args[2] & write_flags):
            return
        path = args[target[event]]
        if isinstance(path, int):
            return
        path = os.fsdecode(path)
        index = dir_fd_index.get(event)
        if not os.path.isabs(path) and index is not None and index < len(args):
            dir_fd = args[index]
            if isinstance(dir_fd, int) and dir_fd >= 0:
                try:
                    path = os.path.join(
                        os.readlink("/proc/self/fd/%d" % dir_fd), path)
                except OSError:
                    pass  # no /proc: disclosed residual, path stays cwd-resolved
        events.append((os.path.abspath(path), event,
                       threading.get_ident() == main_thread and not pool_started))

    class MarkedPool(concurrent.futures.ThreadPoolExecutor):
        def __init__(self, *args, **kwargs):
            pool_started.append(True)
            super().__init__(*args, **kwargs)

    def executables(top):
        found = set()
        for folder, _, names in os.walk(top):
            for name in names:
                path = os.path.join(folder, name)
                if os.path.isfile(path) and os.stat(path).st_mode & 0o111:
                    found.add(os.path.abspath(path))
        return found

    def snapshot_run(argv, **kwargs):
        env = kwargs["env"]
        stub_dir = env["PATH"].split(os.pathsep)[0]
        found = executables(stub_dir)
        snapshots.append((stub_dir, found, executables(kwargs["cwd"])))
        if env["stub_fail_command"] == red_command:
            for path in found:
                if os.path.basename(path) == "gitleaks":
                    os.chmod(path, os.stat(path).st_mode & 0o7777)
        return real_run(argv, **kwargs)

    if not _WRITE_AUDIT_INSTALLED:
        sys.addaudithook(_dispatch_write_audit)
        _WRITE_AUDIT_INSTALLED = True
    _WRITE_RECORDERS.append(record)
    try:
        with patch.object(concurrent.futures, "ThreadPoolExecutor", MarkedPool), \
                patch.object(subprocess, "run", snapshot_run):
            runner_naming_problems(text)
    finally:
        _WRITE_RECORDERS.remove(record)
    required = {"python3", "gitleaks"}
    found = set().union(*(item[1] for item in snapshots))
    written = {path for path, _, _ in events}
    return (
        bool(pool_started),
        len(snapshots),
        len({item[0] for item in snapshots}),
        sorted(set().union(*(required - {os.path.basename(p) for p in item[1]}
                             for item in snapshots))),
        sorted({os.path.basename(p) for p in found - written}),
        sorted({os.path.basename(p) for item in snapshots for p in item[2]}),
        sorted((name, event, n) for (name, event), n in collections.Counter(
            (os.path.basename(p), event)
            for p, event, early in events if p in found and not early).items()),
    )


def self_test():
    failures = []
    count = 0
    common = (
        "python3 -I -B tools/check_ci_parity.py --self-test",
        "python3 -I -B tools/check_ci_parity.py",
        "python3 -I -B tools/check_git_option_table.py --self-test",
        "python3 -I -B tools/check_git_option_table.py",
        # The mandatory repository contracts: every matched fixture roster carries them,
        # as the two real runners do.
        "python3 -I -B .github/check_cited_standards_contract.py --self-test",
        "python3 -I -B .github/check_cited_standards_contract.py",
        "python3 -I -B .github/check_newtab_contract.py",
        # The child-status probe and its coverage gate, mandatory as the contracts are.
        "python3 -I -B tools/_child_status.py",
        "python3 -I -B tools/check_child_status_coverage.py",
        # The OPF init contract gate's parent-integration run, mandatory the same way.
        "python3 -I -B " + OPF_INIT_CONTRACT_PARENT,
        # The scope tool's self-test, which the pinned SCOPE_JOB fixture body runs on
        # the CI side of every heavy fixture, so both sides carry it everywhere.
        "python3 -I -B tools/ci_site_scope.py --self-test",
    )

    def local_fixture(commands=(), tail=()):
        lines = [
            "#!/usr/bin/env bash",
            "set -uo pipefail",
            "failed=0",
            'failed_names=""',
            "run_gate() {",
            '  local name="$1"; shift',
            '  echo "--- ${name} ---"',
            '  if "$@"; then :; else',
            "    local rc=$?",
            "    failed=1",
            '    failed_names="${failed_names:+${failed_names}, }${name}"',
            '    echo "GATE FAILED: ${name} (exit ${rc})"',
            "  fi",
            "  echo",
            "}",
        ]
        for number, command in enumerate(commands, 1):
            lines.append(
                'run_gate "gate{}" {}'.format(
                    number, command))
        lines.extend(tail)
        return "\n".join(lines) + "\n"

    # Every HEAVY_JOBS job, each carrying the pinned if: and its HEAVY_JOB_NAMES
    # name (the matrix job also its pinned runs-on: and strategy:), which the
    # LANES rules require of every quality.yml fixture; the scope job is the
    # pinned SCOPE_JOB body, which the scope-pin rule requires wherever heavy
    # jobs read its output.
    def heavy_fixture_job(job):
        return (
            ("  " + job + ":", "    name: " + HEAVY_JOB_NAMES[job],
             HEAVY_JOB_IF_LINE, HEAVY_JOB_NEEDS_LINE)
            + ((BYTE_CANON_MATRIX_RUNS_ON,) + BYTE_CANON_MATRIX_STRATEGY
               if job == BYTE_CANON_MATRIX_JOB
               else ("    runs-on: ubuntu-latest",))
            + ("    steps:", "      - uses: actions/checkout@v4"))

    heavy_job_lines = (
        ("  scope:",) + SCOPE_JOB
    ) + tuple(
        line
        for job in sorted(HEAVY_JOBS)
        for line in heavy_fixture_job(job))

    # A quality.yml fixture carries the labeled pull_request trigger the
    # TRIGGER rule requires there and the pinned concurrency: block, which the
    # LANES rule requires there, plus the heavy jobs and the Quality gates
    # aggregator the multi-job rules then require; a msg-leaks.yml fixture
    # passes trigger=(), top=() and heavy=False.
    labeled_trigger = ("on:", "  pull_request:", "    branches: [main]",
                       "    types: [labeled]", "  push:",
                       "    branches: [main]")

    def ci_fixture(commands=(), extra_steps=(), top=CONCURRENCY_BLOCK,
                   heavy=True, trigger=labeled_trigger):
        lines = ["name: Test"] + list(trigger) + list(top) + [
            "jobs:",
            "  quality:",
            "    runs-on: ubuntu-latest",
            "    steps:",
            "      - uses: actions/checkout@v4",
        ]
        for number, command in enumerate(commands, 1):
            lines.extend((
                "      - name: Gate {}".format(number),
                "        shell: bash",
                "        run: " + command,
            ))
        lines.extend(extra_steps)
        if heavy:
            lines.extend(heavy_job_lines)
            lines.extend(("  gates:",) + REQUIRED_STATUS_JOB[:2])
            lines.append("    needs:")
            lines.extend("      - " + job
                         for job in ["quality", "scope"] + sorted(HEAVY_JOBS))
            lines.extend(REQUIRED_STATUS_JOB[3:])
        return "\n".join(lines) + "\n"

    def without_trigger(text):
        # A quality.yml fixture's labeled trigger removed, so the vector sets
        # its own.
        return text.replace(
            "name: Test\n" + "\n".join(labeled_trigger) + "\n", "name: Test\n",
            1)

    def case(
            name,
            report,
            want_code,
            kinds=(),
            local_only=None,
            ci_only=None,
            active=None):
        nonlocal count
        count += 1

        if report.code != want_code:
            failures.append(
                "{}: code {}, expected {}\n{}".format(
                    name, report.code, want_code, render(report))
            )

        got_kinds = {
            finding.kind for finding in report.findings}
        if not set(kinds).issubset(got_kinds):
            failures.append(
                "{}: finding kinds {}, expected at least {}".format(
                    name,
                    sorted(got_kinds),
                    sorted(kinds),
                )
            )

        if (local_only is not None
                and set(report.local_only) != set(local_only)):
            failures.append(
                "{}: local-only {}, expected {}".format(
                    name, report.local_only, local_only)
            )

        if (ci_only is not None
                and set(report.ci_only) != set(ci_only)):
            failures.append(
                "{}: ci-only {}, expected {}".format(
                    name, report.ci_only, ci_only)
            )

        if active is not None:
            got_active = {
                (entry.side, entry.identity)
                for entry in report.active
            }
            if got_active != set(active):
                failures.append(
                    "{}: active exceptions differ".format(name))

    both = common + (
        "python3 -I -B tools/a.py",
        "python3 -I -B tools/a.py --self-test",
    )
    case(
        "01 matched live and self-test",
        evaluate(
            local_fixture(both),
            ci_fixture(both),
            (),
        ),
        0,
    )

    def drop(member):
        """The common roster without the one command whose identity is member."""
        return tuple(c for c in common if c != "python3 -I -B " + member)

    case("01b repository gates matched",
         evaluate(local_fixture(common), ci_fixture(common), ()), 0)
    for repo_gate in sorted(REPO_GATES):
        case("01c repository gate local-only: " + repo_gate,
             evaluate(local_fixture(common), ci_fixture(drop(repo_gate)), ()),
             1, ("local-only", "missing-mandatory"), (repo_gate,), ())
        case("01d repository gate ci-only: " + repo_gate,
             evaluate(local_fixture(drop(repo_gate)), ci_fixture(common), ()),
             1, ("ci-only", "missing-mandatory"), (), (repo_gate,))
        case("01e repository gate shadow scan: " + repo_gate,
             evaluate(local_fixture(common, ("echo " + repo_gate,)), ci_fixture(common), ()),
             2)
        # The runner's echo line is refused by its own grammar too; a workflow step name is
        # not, so only the shadow scan's match on this repository gate refuses it.
        case("01g repository gate shadow scan in a step name: " + repo_gate,
             evaluate(local_fixture(common), ci_fixture(common, (
                 "      - name: Run " + repo_gate,
                 "        run: python3 -I -B tools/check_ci_parity.py",
             )), ()), 2)
    # Each mandatory repository-contract member removed
    # from BOTH runners together is a missing-mandatory finding, never a silent pass. The
    # member list is spelled out rather than derived from MANDATORY_MEMBERS, so reverting
    # the contracts out of that set turns these vectors red instead of silently skipping.
    # The child-status probe and its coverage gate are held the same way: either one
    # removed from both runners together is a missing-mandatory finding.
    for member in (
            ".github/check_cited_standards_contract.py",
            ".github/check_cited_standards_contract.py --self-test",
            ".github/check_newtab_contract.py",
            "tools/_child_status.py",
            "tools/check_child_status_coverage.py",
            "opf/tools/check_opf_init_contract.py --parent-integration"):
        count += 1
        if member not in MANDATORY_MEMBERS:
            failures.append(
                "01h {} is not in MANDATORY_MEMBERS; a both-runner removal of a "
                "mandatory member would be undetected again".format(member))
        # The pinned SCOPE_JOB fixture body still runs the child-status probe on the
        # CI side, so dropping that member from both command rosters leaves it CI-only
        # there; the missing-mandatory finding (absent from the local runner) still
        # fires, which is what this vector guards.
        case("01h mandatory member removed from both runners: " + member,
             evaluate(local_fixture(drop(member)), ci_fixture(drop(member)), ()),
             1, ("missing-mandatory",), (),
             ("tools/_child_status.py",)
             if member == "tools/_child_status.py" else ())
    # The OPF init contract gate run WITHOUT its --parent-integration flag checks only the OPF-local
    # rosters and cannot see the flag missing: the flag dropped from both runners together, or from
    # either one, is a finding here, never a pass.
    opf_flagged = "python3 -I -B opf/tools/check_opf_init_contract.py --parent-integration"
    opf_unflagged = "python3 -I -B opf/tools/check_opf_init_contract.py"
    opf_dropped = tuple(c if c != opf_flagged else opf_unflagged for c in common)
    case("01l OPF init contract gate without its flag in both runners",
         evaluate(local_fixture(opf_dropped), ci_fixture(opf_dropped), ()),
         1, ("missing-mandatory",), (), ())
    case("01l OPF init contract gate without its flag in the local runner",
         evaluate(local_fixture(opf_dropped), ci_fixture(common), ()),
         1, ("missing-mandatory", "ci-only", "local-only"),
         ("opf/tools/check_opf_init_contract.py",), (OPF_INIT_CONTRACT_PARENT,))
    case("01l OPF init contract gate without its flag in CI",
         evaluate(local_fixture(common), ci_fixture(opf_dropped), ()),
         1, ("missing-mandatory", "ci-only", "local-only"),
         (OPF_INIT_CONTRACT_PARENT,), ("opf/tools/check_opf_init_contract.py",))
    unknown = "python3 -I -B .github/unrecognized.py"
    case("01f unknown repository executable refused",
         evaluate(local_fixture(common + (unknown,)),
                  ci_fixture(common + (unknown,)), ()), 2)
    # The pinned palette gate is accepted by its exact path on both runners; a sibling under .baseline/
    # is still refused, so the allowance is the one named file.
    palette = "python3 -I -B .baseline/check_palette.py --site aiqt --palettes site/draft/assets/baseline/palettes.css"
    case("01i pinned build gate matched",
         evaluate(local_fixture(common + (palette,)), ci_fixture(common + (palette,)), ()), 0)
    case("01j pinned build gate local-only",
         evaluate(local_fixture(common + (palette,)), ci_fixture(common), ()), 1, ("local-only",))
    sibling = "python3 -I -B .baseline/other.py"
    case("01k unpinned .baseline executable refused",
         evaluate(local_fixture(common + (sibling,)), ci_fixture(common + (sibling,)), ()), 2)

    fail_without_change = evaluate(
        local_fixture(common + (
            "python3 -I -B tools/local.py",)),
        ci_fixture(common),
        (),
    )
    case(
        "02 fail-without-change local-only",
        fail_without_change,
        1,
        ("local-only",),
        ("tools/local.py",),
        (),
    )

    case(
        "03 ci-only",
        evaluate(
            local_fixture(common),
            ci_fixture(common + (
                "python3 tools/ci.py",)),
            (),
        ),
        1,
        ("ci-only",),
        (),
        ("tools/ci.py",),
    )

    case(
        "04 self-test leg is distinct",
        evaluate(
            local_fixture(common + (
                "python3 tools/a.py",
                "python3 tools/a.py --self-test",
            )),
            ci_fixture(common + (
                "python3 tools/a.py",)),
            (),
        ),
        1,
        ("local-only",),
        ("tools/a.py --self-test",),
        (),
    )

    waiver = ({
        "side": "ci-only",
        "identity": "tools/ci.py",
        "reason": "fixture context",
        "backlog": "T-1",
    },)

    case(
        "05 active allowlist",
        evaluate(
            local_fixture(common),
            ci_fixture(common + (
                "python3 tools/ci.py",)),
            waiver,
        ),
        0,
        (),
        (),
        ("tools/ci.py",),
        (("ci-only", "tools/ci.py"),),
    )

    case(
        "06 stale allowlist present both",
        evaluate(
            local_fixture(common + (
                "python3 tools/ci.py",)),
            ci_fixture(common + (
                "python3 tools/ci.py",)),
            waiver,
        ),
        1,
        ("stale-allowlist",),
    )

    case(
        "07 stale allowlist gone",
        evaluate(
            local_fixture(common),
            ci_fixture(common),
            waiver,
        ),
        1,
        ("stale-allowlist",),
    )

    case(
        "08 wrong-direction allowlist",
        evaluate(
            local_fixture(common + (
                "python3 tools/ci.py",)),
            ci_fixture(common),
            waiver,
        ),
        1,
        ("wrong-direction-allowlist", "local-only"),
    )

    gitleaks_tail = (
        "if gitleaks dir . --no-banner --redact "
        "--exit-code 1; then",
        '  echo "PASS: gitleaks found no leaks"',
        "else",
        "  gitleaks_rc=$?",
        "  failed=1",
        '  failed_names="${failed_names:+${failed_names}, }secrets (gitleaks)"',
        '  echo "GATE FAILED: secrets (gitleaks) (exit ${gitleaks_rc})"',
        "fi",
    )
    case(
        "09 normalization equivalences",
        evaluate(
            local_fixture(
                common + (
                    "python3 -I -B tools/a.py",),
                gitleaks_tail,
            ),
            ci_fixture(common + (
                "python3 tools/a.py",
                "./gitleaks dir . --no-banner --redact "
                "--exit-code 1",
            )),
            (),
        ),
        0,
    )

    local_version = local_fixture(common + (
        "python3 tools/check_version_monotonicity.py",))
    ci_version = ci_fixture(common, (
        "      - name: Version",
        "        shell: bash",
        "        run: |",
        "          set -euo pipefail",
        '          if [ "$EVENT_NAME" = "pull_request" ]; then',
        "            python3 -I -B "
        "tools/check_version_monotonicity.py "
        '--base "origin/${GITHUB_BASE_REF}"',
        '          elif git rev-parse --verify --quiet "HEAD^" '
        ">/dev/null; then",
        "            python3 -I -B "
        "tools/check_version_monotonicity.py "
        '--base "HEAD^"',
        "          else",
        "            python3 -I -B "
        "tools/check_version_monotonicity.py",
        "          fi",
    ))
    base_waiver = (
        {
            "side": "ci-only",
            "identity": (
                "tools/check_version_monotonicity.py --base <ref:origin/${GITHUB_BASE_REF}>"
            ),
            "reason": "fixture baseline",
            "backlog": "T-2",
        },
        {
            "side": "ci-only",
            "identity": (
                "tools/check_version_monotonicity.py --base HEAD^"
            ),
            "reason": "fixture baseline: HEAD^ is a kept literal",
            "backlog": "T-2",
        },
    )
    case(
        "10 runtime base masking",
        evaluate(
            local_version,
            ci_version,
            base_waiver,
        ),
        0,
    )

    protected_ci = ci_fixture(common, (
        "      - name: Branch root",
        "        shell: bash",
        "        run: |",
        "          set -euo pipefail",
        '          if [ "$EVENT_NAME" = "pull_request" ]; then',
        "            python3 -I -B tools/check_branch_root.py "
        '--protected "origin/${GITHUB_BASE_REF}" '
        '--head "$PR_HEAD_SHA" --max-lag 200',
        "          else",
        "            python3 -I -B tools/check_branch_root.py "
        '--protected "origin/${GITHUB_REF_NAME}" --max-lag 200',
        "          fi",
    ))
    protected_local = local_fixture(common + (
        "python3 tools/check_branch_root.py --max-lag 200",))
    protected_waivers = (
        {
            "side": "ci-only",
            "identity": (
                "tools/check_branch_root.py "
                "--protected <ref:origin/${GITHUB_BASE_REF}> "
                "--head <ref:$PR_HEAD_SHA> --max-lag 200"
            ),
            "reason": "fixture baseline",
            "backlog": "T-2",
        },
        {
            "side": "ci-only",
            "identity": (
                "tools/check_branch_root.py --protected <ref:origin/${GITHUB_REF_NAME}> --max-lag 200"
            ),
            "reason": "fixture baseline",
            "backlog": "T-2",
        },
        {
            "side": "local-only",
            "identity": "tools/check_branch_root.py --max-lag 200",
            "reason": "fixture baseline",
            "backlog": "T-2",
        },
    )
    case(
        "10b runtime protected/head masking",
        evaluate(
            protected_local,
            protected_ci,
            protected_waivers,
        ),
        0,
    )

    case(
        "10c literal masked-flag values diverge",
        evaluate(
            local_fixture(common + (
                "python3 tools/check_versions.py --base localref",)),
            ci_fixture(common + (
                "python3 -I -B tools/check_versions.py --base OTHERref",)),
            (),
        ),
        1,
    )

    tampered_body_local = "\n".join((
        "#!/usr/bin/env bash",
        "set -uo pipefail",
        "failed=0",
        'failed_names=""',
        "run_gate() {",
        '  local name="$1"; shift',
        '  echo "--- ${name} ---"',
        '  eval "$INJECT"',
        '  if "$@"; then :; else',
        "    local rc=$?",
        "    failed=1",
        '    failed_names="${failed_names:+${failed_names}, }${name}"',
        '    echo "GATE FAILED: ${name} (exit ${rc})"',
        "  fi",
        "  echo",
        "}",
        "run_gate \"gate1\" python3 tools/a.py",
    )) + "\n"
    case(
        "10d tampered run_gate body is cannot-evaluate",
        evaluate(
            tampered_body_local,
            ci_fixture(common + ("python3 tools/a.py",)),
            (),
        ),
        2,
    )

    silent_body_local = "\n".join((
        "#!/usr/bin/env bash",
        "set -uo pipefail",
        "failed=0",
        'failed_names=""',
        "run_gate() {",
        '  local name="$1"; shift',
        '  echo "--- ${name} ---"',
        '  if "$@"; then :; else failed=1; fi',
        "  echo",
        "}",
        "run_gate \"gate1\" python3 tools/a.py",
    )) + "\n"
    case(
        "10d2 silent run_gate body (names no failing gate) is cannot-evaluate",
        evaluate(
            silent_body_local,
            ci_fixture(common + ("python3 tools/a.py",)),
            (),
        ),
        2,
    )

    case(
        "10e top-level exit is cannot-evaluate",
        evaluate(
            local_fixture(common + ("python3 tools/a.py",), ("exit 0",)),
            ci_fixture(common + ("python3 tools/a.py",)),
            (),
        ),
        2,
    )

    unknown_top_ci = "\n".join((
        "name: Test",
        "bogus_top_key: value",
        "jobs:",
        "  quality:",
        "    runs-on: ubuntu-latest",
        "    steps:",
        "      - uses: actions/checkout@v4",
        "      - name: Gate 1",
        "        run: python3 tools/a.py",
    )) + "\n"
    case(
        "10f unknown top-level key is cannot-evaluate",
        evaluate(
            local_fixture(common + ("python3 tools/a.py",)),
            unknown_top_ci,
            (),
        ),
        2,
    )

    unknown_job_ci = "\n".join((
        "name: Test",
        "jobs:",
        "  quality:",
        "    runs-on: ubuntu-latest",
        "    bogus_job_key: nope",
        "    steps:",
        "      - uses: actions/checkout@v4",
        "      - name: Gate 1",
        "        run: python3 tools/a.py",
    )) + "\n"
    case(
        "10g unknown job-level key is cannot-evaluate",
        evaluate(
            local_fixture(common + ("python3 tools/a.py",)),
            unknown_job_ci,
            (),
        ),
        2,
    )

    case(
        "10h mid-word hash does not hide a gate",
        evaluate(
            local_fixture(
                common + ("python3 tools/a.py",),
                ("echo prefix#not-comment; python3 tools/hidden.py",)),
            ci_fixture(common + ("python3 tools/a.py",)),
            (),
        ),
        2,
    )

    case(
        "10i unbalanced if/fi is cannot-evaluate",
        evaluate(
            local_fixture(
                common + ("python3 tools/a.py",),
                ("if [ 1 -eq 1 ]; then",)),
            ci_fixture(common + ("python3 tools/a.py",)),
            (),
        ),
        2,
    )

    orphan_steps_ci = "\n".join((
        "name: Test",
        "jobs:",
        "    runs-on: ubuntu-latest",
        "    steps:",
        "      - uses: actions/checkout@v4",
        "      - name: Gate 1",
        "        run: python3 tools/a.py",
    )) + "\n"
    case(
        "10j steps without a job mapping is cannot-evaluate",
        evaluate(
            local_fixture(common + ("python3 tools/a.py",)),
            orphan_steps_ci,
            (),
        ),
        2,
    )

    selfcmp_ci = "\n".join((
        "name: Test",
        "jobs:",
        "  quality:",
        "    runs-on: ubuntu-latest",
        "    steps:",
        "      - uses: actions/checkout@v4",
        "      - name: Branch root",
        "        shell: bash",
        '        run: python3 tools/check_branch_root.py '
        '--protected "$PR_HEAD_SHA" --head "$PR_HEAD_SHA"',
    )) + "\n"
    selfcmp_waiver = ({
        "side": "ci-only",
        "identity": (
            "tools/check_branch_root.py "
            "--protected <ref:origin/${GITHUB_BASE_REF}> --head <ref:$PR_HEAD_SHA>"
        ),
        "reason": "distinct-ref form is the reviewed CI shape",
        "backlog": "T-2",
    },)
    case(
        "10k masked self-comparison diverges from the distinct-ref waiver",
        evaluate(
            local_fixture(common + ("python3 tools/check_branch_root.py",)),
            selfcmp_ci,
            selfcmp_waiver,
        ),
        1,
    )

    case(
        "10l extra fi (underflow) is cannot-evaluate",
        evaluate(
            local_fixture(common + ("python3 tools/a.py",), ("fi",)),
            ci_fixture(common + ("python3 tools/a.py",)),
            (),
        ),
        2,
    )

    case(
        "10m whitespace-bearing gate argument is cannot-evaluate",
        evaluate(
            local_fixture(common + (
                'python3 tools/a.py --label "x y"',)),
            ci_fixture(common + ("python3 tools/a.py",)),
            (),
        ),
        2,
    )

    case(
        "11 dynamic script target",
        evaluate(
            local_fixture(common + (
                "python3 -I -B tools/${g}.py",)),
            ci_fixture(common),
            (),
        ),
        2,
    )

    case(
        "12 unclassified executable",
        evaluate(
            local_fixture(
                common, ("npx some-scanner .",)),
            ci_fixture(common),
            (),
        ),
        2,
    )

    case(
        "13 gate piped to sink",
        evaluate(
            local_fixture(common + (
                "python3 tools/x.py | tee log",)),
            ci_fixture(common),
            (),
        ),
        2,
    )

    folded = "\n".join((
        "name: Test",
        "jobs:",
        "  quality:",
        "    runs-on: ubuntu-latest",
        "    steps:",
        "      - name: Folded",
        "        run: >",
        "          python3 -I -B "
        "tools/check_ci_parity.py",
    )) + "\n"
    case(
        "14 folded run block",
        evaluate(local_fixture(common), folded, ()),
        2,
    )

    case(
        "15 unknown uses",
        evaluate(
            local_fixture(common),
            ci_fixture(
                common,
                ("      - uses: some/action@v1",),
            ),
            (),
        ),
        2,
    )

    case(
        "16 circular local runner",
        evaluate(
            local_fixture(common),
            ci_fixture(common + (
                "bash tools/run_all_checks.sh",)),
            (),
        ),
        2,
    )

    case(
        "17 empty extraction",
        evaluate(
            local_fixture(()),
            ci_fixture(common),
            (),
        ),
        2,
    )

    case(
        "18 shadow scan discrepancy",
        evaluate(
            local_fixture(
                common,
                ("echo tools/check_shadow.py",),
            ),
            ci_fixture(common + (
                "python3 tools/check_shadow.py",)),
            (),
        ),
        2,
    )

    case(
        "19 mandatory self-members",
        evaluate(
            local_fixture(("python3 tools/a.py",)),
            ci_fixture(("python3 tools/a.py",)),
            (),
        ),
        1,
        ("missing-mandatory",),
    )

    # Both rosters carry the ci-parity mandatory members but omit the git-option-table pair and the
    # three repository-contract members, so the only findings are missing-mandatory for those five
    # (rosters are otherwise matched, no local/ci-only drift).
    git_option_absent = (
        "python3 -I -B tools/check_ci_parity.py --self-test",
        "python3 -I -B tools/check_ci_parity.py",
    )
    case(
        "19b git-option-table mandatory members",
        evaluate(
            local_fixture(git_option_absent),
            ci_fixture(git_option_absent),
            (),
        ),
        1,
        ("missing-mandatory",),
    )

    def raising_reader(exc):
        def reader(_path):
            raise exc
        return reader

    case(
        "20a missing input",
        run_paths(
            Path("/local"),
            Path("/ci"),
            (),
            raising_reader(FileNotFoundError()),
        ),
        2,
    )

    case(
        "20b unreadable input",
        run_paths(
            Path("/local"),
            Path("/ci"),
            (),
            raising_reader(PermissionError()),
        ),
        2,
    )

    case(
        "20c invalid UTF-8 input",
        run_paths(
            Path("/local"),
            Path("/ci"),
            (),
            lambda _path: b"\xff",
        ),
        2,
    )

    duplicate = waiver + ({
        "side": "local-only",
        "identity": "tools/ci.py",
        "reason": "duplicate",
        "backlog": "T-3",
    },)
    case(
        "21a duplicate allowlist identity",
        evaluate(
            local_fixture(common),
            ci_fixture(common),
            duplicate,
        ),
        2,
    )

    empty_reason = ({
        "side": "ci-only",
        "identity": "tools/ci.py",
        "reason": "",
        "backlog": "T-1",
    },)
    case(
        "21b empty allowlist reason",
        evaluate(
            local_fixture(common),
            ci_fixture(common),
            empty_reason,
        ),
        2,
    )

    bad_side = ({
        "side": "sometimes",
        "identity": "tools/ci.py",
        "reason": "bad side",
        "backlog": "T-1",
    },)
    case(
        "21c unknown allowlist side",
        evaluate(
            local_fixture(common),
            ci_fixture(common),
            bad_side,
        ),
        2,
    )

    composite_waiver = ({
        "side": "ci-only",
        "identity": "tools/waived.py",
        "reason": "fixture waiver",
        "backlog": "T-1",
    },)
    composite = evaluate(
        local_fixture(common + (
            "python3 tools/local.py",)),
        ci_fixture(common + (
            "python3 tools/ci.py",
            "python3 tools/waived.py",
        )),
        composite_waiver,
    )
    expected_render = "\n".join((
        "RAW DIFFERENCES:",
        "  local-only:",
        "    tools/local.py",
        "  ci-only:",
        "    tools/ci.py",
        "    tools/waived.py",
        "ACTIVE EXCEPTIONS:",
        "  ci-only tools/waived.py [T-1]: fixture waiver",
        "FINDINGS:",
        "  ci-only tools/ci.py: present in CI only with no "
        "active exception",
        "  local-only tools/local.py: present locally only "
        "with no active exception",
        "FAIL: CI parity found 2 finding(s).",
        "SCOPE: token-level set parity only; see the module "
        "docstring for residual coverage.",
    ))
    count += 1
    if render(composite) != expected_render:
        failures.append(
            "22 renderer determinism mismatch:\n{}".format(
                render(composite))
        )

    if (fail_without_change.code != 1
            or "tools/local.py"
            not in fail_without_change.local_only):
        failures.append(
            "fail-without-the-change vector did not produce "
            "its required failure"
        )

    # OPF-SELF-CONTAIN grammar-widening (change-carries-check): the widened PY_TARGET_RE/TOOL_RE
    # must treat an opf/tools/*.py gate as a first-class member. Recognized on both sides parity
    # holds; recognized on one side only parity still fails. Without the widening an opf/tools/*.py
    # path is not a valid gate target and is not extracted as a member, so both vectors return code 2
    # (cannot-evaluate) with gate-target and shadow-miss diagnostics rather than a silent pass; the
    # widening turns that cannot-evaluate into a real parity success or a real mismatch. Both vectors
    # therefore fail without the change.
    case(
        "23 opf/tools recognized, parity holds both sides",
        evaluate(
            local_fixture(both + ("python3 -I -B opf/tools/b.py",)),
            ci_fixture(both + ("python3 -I -B opf/tools/b.py",)),
            (),
        ),
        0,
    )
    case(
        "24 opf/tools one-sided mismatch still fails",
        evaluate(
            local_fixture(common + ("python3 -I -B opf/tools/b.py",)),
            ci_fixture(common),
            (),
        ),
        1,
        ("local-only",),
        ("opf/tools/b.py",),
        (),
    )

    # OPF-SELF-CONTAIN anchoring (change-carries-check): TOOL_RE uses an ALLOWLIST path
    # boundary, so a mid-path segment must not over-match, including a dotted parent or a
    # nested "./". This vector fails if the anchor is reverted to the loose \b form or to
    # either earlier denylist-lookbehind form, both of which extract a path from a dotted
    # parent such as evil./tools/x.py; the allowlist form must still accept a legitimate
    # path-start reference.
    count += 1
    for midpath in (
            "evil/tools/x.py", "evil/opf/tools/x.py",
            "evil./tools/x.py", "evil./opf/tools/x.py",
            "evil/./tools/x.py", "a/opf/tools/x.py",
            "opf/opf/tools/x.py", "xopf/tools/x.py",
            "dir.name/tools/x.py"):
        extracted = TOOL_RE.findall(midpath)
        if extracted:
            failures.append(
                "25 anchored TOOL_RE must not extract from mid-path "
                "{!r}, got {!r}".format(midpath, extracted)
            )
    for good, want in (
            ("tools/x.py", "tools/x.py"),
            ("opf/tools/x.sh", "opf/tools/x.sh"),
            ("./opf/tools/x.py", "opf/tools/x.py")):
        extracted = TOOL_RE.findall(good)
        if extracted != [want]:
            failures.append(
                "25 anchored TOOL_RE must still accept {!r} as {!r}, "
                "got {!r}".format(good, want, extracted)
            )

    # Failure naming (change-carries-check): a scratch copy of the LIVE runner must name
    # combined failures, gitleaks failing alone, and each registered gate failing alone
    # before RESULT: FAIL. Calls and headers must match the declared roster in each
    # scenario. The flip reverts the naming in memory and must be caught, so this vector
    # fails without the change. Static fixtures must be rejected as failure-state
    # assignments. Runtime fixtures skip the static check and must be caught by the
    # runner run: each masks a failure only when one gate fails alone, except the
    # skipped gate, which only the roster comparison sees.
    count += 1
    live_runner, live_read_diagnostic = read_runner_text(
        LOCAL_PATH, LOCAL_SOURCE)
    if live_read_diagnostic is not None:
        failures.append("26 cannot read live runner: {!r}".format(
            live_read_diagnostic))
    else:
        live_extraction = extract_local(live_runner)
        if live_extraction.diagnostics:
            failures.append("26 live runner: {!r}".format(live_extraction.diagnostics))
        # The standalone OPF runner, adapted through the ONE shared
        # adapter tools/selftest_git_fixture_env.py also uses (validated
        # directory binding and terminal exit 0 removed, $here rebased),
        # must give zero diagnostics under the same grammar.
        opf_runner, opf_read_diagnostic = read_runner_text(
            ROOT / "opf" / "tools" / "run_all_checks.sh",
            STANDALONE_SOURCE)
        if opf_read_diagnostic is not None:
            failures.append(
                "26 cannot read standalone runner: {!r}".format(
                    opf_read_diagnostic))
        else:
            adapted, adapter_diagnostic = adapt_standalone_runner(opf_runner)
            if adapter_diagnostic is not None:
                failures.append(
                    "26 standalone runner adapter: {!r}".format(
                        adapter_diagnostic))
            else:
                adapted_diagnostics = extract_local(adapted).diagnostics
                if adapted_diagnostics:
                    failures.append(
                        "26 adapted standalone runner: {!r}".format(
                            adapted_diagnostics))
            # Raw-text screen: the adapter screens the RAW text, so a
            # forbidden character cannot vanish in its splitlines() and
            # newline rejoin before extract_local's own screen. A form feed
            # after a comment hides the next line from bash (the gate never
            # runs) while a split-then-rejoin would turn it into a newline
            # the grammar accepts. Fails without the raw-text screen.
            opf_form_feed = opf_runner.replace(
                '\nrun_gate "opf-homes-selftest"',
                '\n# hidden\frun_gate "opf-homes-selftest"', 1)
            if opf_form_feed == opf_runner:
                failures.append("26 standalone byte fixture drift")
            else:
                ff_adapted, ff_diagnostic = adapt_standalone_runner(
                    opf_form_feed)
                if (ff_diagnostic is None
                        or ff_diagnostic.code != "text-format"):
                    failures.append(
                        "26 form feed in the standalone runner was not "
                        "refused on the raw text")
        def mutate(*edits):
            """Apply (old, new) edits to the live runner; None if an old text is not unique."""
            mutant = live_runner
            for old, new in edits:
                if mutant.count(old) != 1:
                    return None
                mutant = mutant.replace(old, new, 1)
            return mutant

        gate_lines = [line + "\n" for line in live_runner.splitlines()
                      if line.startswith("run_gate ")]
        # The roster the sweep runs: every run_gate line, the probe's present branch
        # included (the probe stand-in reports the ref usable), its absent branch not.
        live_absent_lines = _baseline_absent_lines(live_runner)
        roster_lines = [line for number, line in enumerate(live_runner.splitlines(), 1)
                        if line.lstrip().startswith("run_gate ")
                        and number not in live_absent_lines]
        registered_names = {shlex.split(line, comments=True)[1] for line in roster_lines}
        registered_commands = {
            " ".join(shlex.split(line, comments=True)[3:]) for line in roster_lines}
        isolated_names = {name for scenario in _naming_scenarios(live_runner)[3:]
                          for name, status in scenario[3]}
        if isolated_names != registered_names:
            failures.append(
                "26 incomplete isolated sweep: missing={!r}, extra={!r}".format(
                    sorted(registered_names - isolated_names),
                    sorted(isolated_names - registered_names)))
        if len(gate_lines) < 3:
            # The fixtures below need three gates; each then reports drift.
            gate_lines = ["run_gate missing\n"] * 3

        def after_gate(index, body, alone=True):
            """Insert body after a gate line, if alone guarded to that gate failing alone."""
            line = gate_lines[index]
            if alone:
                name = shlex.split(line, comments=True)[1]
                body = 'if [ "$failed_names" = "{}" ]; then\n{}fi\n'.format(name, body)
            return line, line + body

        gitleaks = 'echo "--- secrets (gitleaks) ---"'
        middle = len(gate_lines) // 2
        static_fixtures = (
            ("failed reset before gitleaks",
             mutate((gitleaks, "failed=0\n" + gitleaks))),
            ("failed reset inside gitleaks NOT RUN branch",
             mutate(("  notrun=1\n", "  failed=0\n  notrun=1\n"))),
            ("failed_names reset before gitleaks",
             mutate((gitleaks, 'failed_names=""\n' + gitleaks))),
            ("failed reset inside gitleaks failure branch",
             mutate(("    gitleaks_rc=$?\n", "    failed=0\n    gitleaks_rc=$?\n"))),
            ("initial failed=0 moved below a gate",
             mutate(("\nfailed=0\n", "\n"), after_gate(0, "failed=0\n", alone=False))),
            ("initial failed=0 moved inside if [ 1 ]",
             mutate(("\nfailed=0\n", "\nif [ 1 ]; then\n  failed=0\nfi\n"))),
        ) + tuple(
            ("expansion " + spelling, mutate((gitleaks, spelling + "\n" + gitleaks)))
            for spelling in (
                "x=${failed:0:failed=0}",
                "x=$[failed=0]",
                "x=$[failed_names=0]",
                "echo ${PATH[failed=0]}",
                'x=${PATH[fai""led=0]}',
                'x=${PATH:fai""led=0:0}',
                'x=${PATH:0:fai""led=0}',
                'echo ${PATH[fai""led_names=0]}',
                "export x=${PATH:failed=0:0}",
                "[ $((failed=0)) -eq 0 ]",
                "[ $[1] -eq 1 ]",
            )
        )
        for name, mutant in static_fixtures:
            if mutant is None:
                failures.append("26 reset fixture drift: " + name)
                continue
            diagnostics = extract_local(mutant).diagnostics
            if not any(item.code == "failure-state-assignment" for item in diagnostics):
                failures.append("26 reset was not rejected: " + name)
        summary = 'if [ "$failed" -ne 0 ]; then\n'
        exit_fixtures = (
            ("stub_log mask",
             mutate((summary,
                     'if [ -z "${stub_log:-}" ]; then\n'
                     '  if [ "$failed" -ne 0 ]; then\n'
                     '    echo "RESULT: PASS"\n'
                     '    exit 0\n'
                     '  fi\n'
                     'fi\n' + summary))),
            ("exit inside another if",
             mutate(after_gate(0, "  exit 0\n"))),
            ("summary copied before gates finish",
             mutate((gitleaks, live_runner[live_runner.index(summary):] + gitleaks))),
            ("wrong terminal exit",
             mutate(('  echo "RESULT: FAIL"\n  exit 1\n',
                     '  echo "RESULT: FAIL"\n  exit 0\n'))),
            # The NOT RUN branch fails the run, as the gitleaks-pin gate does:
            # its earlier exit 0 passed a run whose gitleaks scan did not run.
            ("NOT RUN branch passing",
             mutate(('NOT RUN locally (see above)"\n  exit 1\n',
                     'NOT RUN locally (see above)"\n  exit 0\n'))),
            ("gate after summary",
             live_runner + 'run_gate "late" python3 -I -B tools/check_leaks.py\n'),
        )
        for name, mutant in exit_fixtures:
            if mutant is None:
                failures.append("26 exit fixture drift: " + name)
            elif not any(item.code == "unclassified-line"
                         for item in extract_local(mutant).diagnostics):
                failures.append("26 unexpected exit was not rejected: " + name)
        # Allowlist rejections: each spelling resets failure state, detects
        # the harness, or ends the run early through a line no real runner contains;
        # the exact-line allowlist must refuse every one as unclassified. The
        # arithmetic assignments (bash evaluates a value assigned to RANDOM, SRANDOM
        # or OPTIND as arithmetic), the compound subscript, the notrun reset and the
        # unset-variable expansions fail without the exact-line membership change:
        # the former pattern rules accepted them all. The masked-flag abort fixture
        # fails without the ${...:?...} rule, which screens a masked runtime-value
        # flag ahead of the MASKED_REF_EXPRESSIONS allowlist. The structural words
        # and the directory binding are position-checked: no real runner line is a
        # bare then, done or top-level else, and the binding sits at top level
        # before the first gate.
        allowlist_fixtures = (
            ("-v subscript reset in a bare test",
             mutate((gitleaks, "[ -v 'PATH[failed=0]' ]\n" + gitleaks))),
            ("-v quote-split subscript reset behind if",
             mutate((gitleaks,
                     "if [ -v 'PATH[fai\"\"led=0]' ]; then\n"
                     "echo masked\n"
                     "fi\n" + gitleaks))),
            ("unlisted binary test operand",
             mutate((gitleaks, "[ 1 -eq 'failed=0' ]\n" + gitleaks))),
            ("bare test in an allowed if shape",
             mutate((gitleaks, '[ "$failed" -ne 0 ]\n' + gitleaks))),
            ("unlisted if test form",
             mutate((gitleaks,
                     'if [ -z "${stub_log:-}" ]; then\necho masked\nfi\n'
                     + gitleaks))),
            ("set below the first gate",
             mutate((gitleaks, "set -euo pipefail\n" + gitleaks))),
            ("set inside a conditional",
             mutate((summary,
                     'if [ "$notrun" -ne 0 ]; then\nset -uo pipefail\nfi\n'
                     + summary))),
            ("abort expansion in an assignment",
             mutate((gitleaks, "x=${stub_log:?}\n" + gitleaks))),
            ("abort expansion with a message",
             mutate((gitleaks, "x=${stub_log:?harness}\n" + gitleaks))),
            ("abort expansion in an echo",
             mutate((gitleaks, 'echo "${stub_log:?}"\n' + gitleaks))),
            ("offset expansion outside the allowlist",
             mutate((gitleaks, "x=${PATH:0:1}\n" + gitleaks))),
            ("arithmetic assignment reset via RANDOM",
             mutate((gitleaks, "RANDOM=failed=0\n" + gitleaks))),
            ("arithmetic assignment reset via SRANDOM",
             mutate((gitleaks, "SRANDOM=failed=0\n" + gitleaks))),
            ("arithmetic assignment reset via OPTIND",
             mutate((gitleaks, "OPTIND=failed=0\n" + gitleaks))),
            ("exported arithmetic assignment reset",
             mutate((gitleaks, "export RANDOM=failed=0\n" + gitleaks))),
            ("compound array subscript reset",
             mutate((gitleaks, "x=([failed=0]=1)\n" + gitleaks))),
            ("harness-conditional arithmetic reset",
             mutate((gitleaks,
                     'RANDOM="failed=SECONDS>30?0:failed"\n' + gitleaks))),
            ("harness-conditional arithmetic reset inside an allowed test",
             mutate((summary,
                     summary + 'RANDOM="failed=SECONDS>30?0:failed"\nfi\n'
                     + summary))),
            ("notrun reset below a gate",
             mutate((gitleaks, "notrun=0\n" + gitleaks))),
            ("unset-variable expansion in an assignment",
             mutate((gitleaks, "x=$BASH_ENV\n" + gitleaks))),
            ("unset-variable expansion in an echo",
             mutate((gitleaks, 'echo "$stub_log"\n' + gitleaks))),
            ("abort expansion masked inside a runtime-value flag",
             mutate((gitleaks,
                     'run_gate "abort-probe" python3 -I -B tools/check_leaks.py '
                     "--base ${stub_log:?}\n" + gitleaks))),
            ("bare then outside an if line",
             mutate((gitleaks, "then\n" + gitleaks))),
            ("stray top-level else",
             mutate((gitleaks, "else\n" + gitleaks))),
            ("loop keyword outside the grammar",
             mutate((gitleaks, "done\n" + gitleaks))),
            ("directory rebinding below the first gate",
             mutate((gitleaks, 'CDPATH= cd -- "$dir/.." || exit 2\n' + gitleaks))),
        )
        for name, mutant in allowlist_fixtures:
            if mutant is None:
                failures.append("26 allowlist fixture drift: " + name)
            elif not any(item.code == "unclassified-line"
                         for item in extract_local(mutant).diagnostics):
                failures.append("26 allowlist did not reject: " + name)
        # The offset-carried indirect reset (y=failed=0 then x=${PATH:y:0})
        # was a disclosed lexical residual; the allowlist now refuses the offset
        # expansion shape outright.
        indirect = mutate((gitleaks, "y=failed=0\nx=${PATH:y:0}\n" + gitleaks))
        if indirect is None or not any(
                item.code == "unclassified-line"
                for item in extract_local(indirect).diagnostics):
            failures.append("26 offset-carried indirect reset was not rejected")
        # Label rejections: each spelling smuggles an assignment or an
        # abort into the run_gate label, a channel that was once open.
        # Each fails without the GATE_LABEL_RE character-allowlist fullmatch.
        label_fixtures = (
            ("assign-default label with arithmetic carrier",
             mutate((gitleaks,
                     'run_gate "${x=failed=0}$((x))" '
                     "python3 -I -B tools/check_leaks.py\n" + gitleaks))),
            ("assign-default label with offset carrier",
             mutate((gitleaks,
                     'run_gate "${y=failed=0}${PATH:y:0}" '
                     "python3 -I -B tools/check_leaks.py\n" + gitleaks))),
            ("arithmetic notrun reset label",
             mutate((gitleaks,
                     'run_gate "$((notrun=0))" '
                     "python3 -I -B tools/check_leaks.py\n" + gitleaks))),
            ("unset-variable expansion label",
             mutate((gitleaks,
                     'run_gate "$BASH_ENV" '
                     "python3 -I -B tools/check_leaks.py\n" + gitleaks))),
            ("colonless abort expansion label",
             mutate((gitleaks,
                     'run_gate "${stub_log?}" '
                     "python3 -I -B tools/check_leaks.py\n" + gitleaks))),
            ("in-place rewrite of an existing label",
             mutate(('run_gate "qa-advisory-digest"',
                     'run_gate "qa-advisory-digest'
                     '${z=failed=failed*(SECONDS<31)}${PATH:z:0}"'))),
        )
        for name, mutant in label_fixtures:
            if mutant is None:
                failures.append("26 label fixture drift: " + name)
            elif not any(item.code == "run-gate-label"
                         for item in extract_local(mutant).diagnostics):
                failures.append("26 expanded label was not rejected: " + name)
        # Expanding-label rejections: brace, glob and tilde labels expand with
        # no $ in them, so the previous two-character blocklist was not
        # literal-only; the GATE_LABEL_RE fullmatch refuses each statically.
        # Each fails without the character-allowlist change.
        expanding_labels = (
            ("brace label resetting failed", '{d4,eval,"failed=0;"}'),
            ("brace label splitting into two gates", "{dashes3,true}"),
            ("brace label exiting mid-roster", "{x,exit}"),
            ("tilde label", "~"),
        )
        for name, label in expanding_labels:
            mutant = mutate((gitleaks,
                             "run_gate " + label + " python3 -I -B "
                             "tools/check_no_dashes.py\n" + gitleaks))
            if mutant is None:
                failures.append("26 label fixture drift: " + name)
            elif not any(item.code == "run-gate-label"
                         for item in extract_local(mutant).diagnostics):
                failures.append(
                    "26 non-literal label was not rejected: " + name)
        glob_label = mutate((
            'run_gate "dashes"    python3 -I -B tools/check_no_dashes.py',
            "run_gate op[f]/tools/[or]* python3 -I -B tools/check_no_dashes.py"))
        if glob_label is None:
            failures.append("26 label fixture drift: glob label")
        elif not any(item.code == "run-gate-label"
                     for item in extract_local(glob_label).diagnostics):
            failures.append("26 glob label was not rejected")
        # Expanding-argument rejections: a brace or glob ARGUMENT expands the
        # same way, so GATE_WORD_RE screens every non-label word too.
        expanding_words = (
            ("brace argument",
             'run_gate "brace-args" python3 -I -B tools/check_secrets.py '
             "{--self-test,}\n"),
            ("glob argument",
             'run_gate "glob-args" python3 -I -B tools/check_secrets.py *\n'),
        )
        for name, line in expanding_words:
            mutant = mutate((gitleaks, line + gitleaks))
            if mutant is None:
                failures.append("26 word fixture drift: " + name)
            elif not any(item.code == "run-gate-word"
                         for item in extract_local(mutant).diagnostics):
                failures.append(
                    "26 expanding argument was not rejected: " + name)
        # Placement rejections: the gitleaks-block lines are accepted
        # only in their real blocks; each copy below sits mid-roster, or
        # ahead of the gitleaks_rc capture, and is refused as unclassified.
        placement_fixtures = (
            ("gitleaks exit-code echo outside the failure branch",
             mutate((gitleaks,
                     'echo "GATE FAILED: secrets (gitleaks) '
                     '(exit ${gitleaks_rc})"\n' + gitleaks))),
            ("gitleaks_rc capture outside the failure branch",
             mutate((gitleaks, "gitleaks_rc=$?\n" + gitleaks))),
            ("PATH append outside the HOME guard",
             mutate((gitleaks,
                     'PATH="$PATH:$HOME/.local/bin"\n' + gitleaks))),
            ("exit-code echo ahead of the gitleaks_rc capture",
             mutate(("    gitleaks_rc=$?\n    failed=1\n",
                     '    echo "GATE FAILED: secrets (gitleaks) '
                     '(exit ${gitleaks_rc})"\n    failed=1\n'))),
        )
        for name, mutant in placement_fixtures:
            if mutant is None:
                failures.append("26 placement fixture drift: " + name)
            elif not any(item.code == "unclassified-line"
                         for item in extract_local(mutant).diagnostics):
                failures.append(
                    "26 misplaced scaffold was not rejected: " + name)
        # Byte fixtures: Python's splitlines() and strip() see
        # line and word boundaries bash does not (\v, \f, \x85, U+2028,
        # U+00A0 and friends), so the static grammar formerly judged lines
        # bash never ran; one such spelling hid the NOT RUN result line at
        # runtime. The text-format character allowlist now refuses the whole
        # file; each fixture fails without it, on the runner and on the
        # workflow.
        dashes_line = (
            'run_gate "dashes"    python3 -I -B tools/check_no_dashes.py')
        byte_fixtures = (
            ("form feed as a line break (qa8 P1)", "\f",
             mutate(("\n  notrun=1", "\fnotrun=1"))),
            ("vertical tab as a line break (qa8 P1b)", "\v",
             mutate(("\n  notrun=1", "\vnotrun=1"))),
            ("U+2028 as a line break (qa8 P1c)", "\u2028",
             mutate(("\n  notrun=1", "\u2028notrun=1"))),
            ("U+0085 as a line break", "\x85",
             mutate(("\n  notrun=1", "\x85notrun=1"))),
            ("trailing no-break space (qa8 N1)", "\u00a0",
             mutate(("  notrun=1\n", "  notrun=1\u00a0\n"))),
            ("leading no-break space (qa8 N2)", "\u00a0",
             mutate(("  notrun=1\n", "  \u00a0notrun=1\n"))),
            ("gate hidden in a form-feed comment (qa8 P2)", "\f",
             mutate((dashes_line, "# note\f" + dashes_line))),
            ("failure update split by a form feed (qa8 P3)", "\f",
             mutate(("    gitleaks_rc=$?\n    failed=1\n",
                     "    gitleaks_rc=$?\ffailed=1\n"))),
        )
        for name, bad, mutant in byte_fixtures:
            if mutant is None:
                failures.append("26 byte fixture drift: " + name)
            elif not any(item.code == "text-format"
                         for item in extract_local(mutant).diagnostics):
                failures.append(
                    "26 non-ASCII runner character was not refused: " + name)
            ci_mutant = ci_fixture(common).replace(
                "name: Test", "name: Test" + bad, 1)
            if not any(item.code == "text-format"
                       for item in extract_ci(ci_mutant).diagnostics):
                failures.append(
                    "26 non-ASCII workflow character was not refused: "
                    + name)
        # Branch fixtures:
        # if/else/fi state is tracked per block, so a duplicate else, an
        # empty then or else branch, the PATH append in the HOME guard's
        # else branch (where HOME is unproven) and a gitleaks_rc=$? that is
        # not the first statement of the gitleaks failure branch (where $?
        # is no longer the gitleaks exit code) are each refused. Each
        # fixture fails without the branch-state tracking.
        path_append_block = '  PATH="$PATH:$HOME/.local/bin"\nfi'
        branch_fixtures = (
            ("duplicate else in the gitleaks block",
             mutate(("  else\n    gitleaks_rc=$?",
                     "  else\n  else\n    gitleaks_rc=$?"))),
            ("empty gitleaks then branch",
             mutate(('    echo "PASS: gitleaks found no leaks"\n', ""))),
            ("empty else branch added to the HOME guard",
             mutate((path_append_block,
                     '  PATH="$PATH:$HOME/.local/bin"\nelse\nfi'))),
            ("PATH append in the HOME guard else branch",
             mutate((path_append_block,
                     '  echo\nelse\n  PATH="$PATH:$HOME/.local/bin"\nfi'))),
            ("statement ahead of the gitleaks_rc capture",
             mutate(("  else\n    gitleaks_rc=$?",
                     "  else\n    echo\n    gitleaks_rc=$?"))),
        )
        for name, mutant in branch_fixtures:
            if mutant is None:
                failures.append("26 branch fixture drift: " + name)
            elif not any(item.code == "branch-structure"
                         for item in extract_local(mutant).diagnostics):
                failures.append(
                    "26 branch structure was not rejected: " + name)
        # Function position: bash runs a function definition as one
        # ordinary, successfully-exiting statement, so a definition inside
        # an if branch both fills the branch and replaces $?; skipped
        # uncounted, a copy of the runner's own run_gate() definition ahead
        # of gitleaks_rc=$? kept the capture "first" while bash handed it
        # the definition's status (0, never the gitleaks exit code), and a
        # definition-only branch was refused as empty although bash accepts
        # it. Both shapes are refused as function-position; each fixture
        # fails without the in-branch refusal.
        function_start = live_runner.index("run_gate() {")
        run_gate_function = live_runner[
            function_start:
            live_runner.index("\n}\n", function_start) + len("\n}\n")]
        function_fixtures = (
            ("function definition ahead of the gitleaks_rc capture",
             mutate(("    gitleaks_rc=$?\n",
                     run_gate_function + "    gitleaks_rc=$?\n"))),
            ("function definition as a branch's only statement",
             mutate(('    echo "PASS: gitleaks found no leaks"\n',
                     run_gate_function))),
        )
        for name, mutant in function_fixtures:
            if mutant is None:
                failures.append("26 function fixture drift: " + name)
            elif not any(item.code == "function-position"
                         for item in extract_local(mutant).diagnostics):
                failures.append(
                    "26 in-branch function definition was not refused: "
                    + name)
        # Function order: bash resolves a function name at invocation
        # time, so the unchanged run_gate() definition moved BELOW the
        # first gate line leaves that gate calling an undefined name; bash
        # reports the missing command and continues, recording no gate
        # failure, while the static roster still read as complete with
        # zero diagnostics. The definition is now required before the
        # first invocation. Both fixtures fail without the order check.
        order_fixtures = (
            ("definition moved below the first gate",
             mutate((run_gate_function, ""),
                    (gate_lines[0], gate_lines[0] + run_gate_function))),
            ("definition removed entirely",
             mutate((run_gate_function, ""))),
        )
        for name, mutant in order_fixtures:
            if mutant is None:
                failures.append("26 function order fixture drift: " + name)
            elif not any(item.code == "function-order"
                         for item in extract_local(mutant).diagnostics):
                failures.append(
                    "26 run_gate invocation before its definition was not "
                    "refused: " + name)
        # Echo position: the FAILED GATES echo expands
        # ${failed_names}, so it is position-checked like the
        # gitleaks-block lines: accepted only in the then branch of the
        # terminal failed check, after the top-level initializer. Relocated
        # to top level ahead of the initializers, ${failed_names} is
        # unbound and set -u ends the runner at that line before the first
        # gate. Fails without the position check.
        relocated_echo = mutate((
            "export PYTHONDONTWRITEBYTECODE=1\n",
            "export PYTHONDONTWRITEBYTECODE=1\n"
            'echo "FAILED GATES: ${failed_names}"\n'))
        if relocated_echo is None:
            failures.append("26 relocation fixture drift: FAILED GATES echo")
        elif not any(item.code == "unclassified-line"
                     for item in extract_local(relocated_echo).diagnostics):
            failures.append("26 relocated FAILED GATES echo was not refused")
        # Terminal frame: the FAILED GATES echo is bound to the
        # TERMINAL failed-check frame, the one whose header sits in the
        # terminal summary tail. A copied frame mid-roster and a frame
        # nested in the gitleaks failure branch spell the same header, are
        # valid bash, and formerly hosted the echo with zero diagnostics
        # after the initializers. Both fixtures fail without the
        # terminal-frame keying.
        copied_frame = mutate((gitleaks,
                               FAILED_CHECK_LINE + "\n"
                               + "  " + FAILED_GATES_ECHO + "\n"
                               + "fi\n" + gitleaks))
        nested_frame = mutate(("    gitleaks_rc=$?\n",
                               "    gitleaks_rc=$?\n"
                               "    " + FAILED_CHECK_LINE + "\n"
                               "      " + FAILED_GATES_ECHO + "\n"
                               "    fi\n"))
        for name, mutant in (
                ("copied failed-check frame mid-roster", copied_frame),
                ("failed-check frame nested in the gitleaks failure "
                 "branch", nested_frame)):
            if mutant is None:
                failures.append(
                    "26 failed-check frame fixture drift: " + name)
            elif not any(item.code == "unclassified-line"
                         for item in extract_local(mutant).diagnostics):
                failures.append(
                    "26 FAILED GATES echo in a non-terminal failed-check "
                    "frame was not refused: " + name)
        # Masked-value rejections, behind two independent screens. In
        # the LOCAL runner the word allowlist refuses every $-carrying gate
        # word outright (run-gate-word), so a masked flag value never reaches
        # _mask_value there; those assertions fail without the character
        # allowlist. The MASKED_REF_EXPRESSIONS screen still guards the CI
        # path (normalize on a workflow run: command), where each spelling
        # assigns failure state through bash's value evaluation, aborts
        # mid-step, or expands an unreviewed variable; the normalize
        # assertions fail without that screen.
        masked_fixtures = (
            ("assign-default masked value with offset carrier",
             "python3 -I -B tools/check_version_monotonicity.py "
             '--base "${x=failed=0}${PATH:x:0}"'),
            ("two-stage masked assignment across flags",
             "python3 -I -B tools/check_leaks.py "
             '--base "${x=failed=0}" --head "$((x))"'),
            ("masked failed_names assignment",
             "python3 -I -B tools/check_leaks.py "
             '--base "${x=failed_names=0}"'),
            ("harness-conditional colon-free masked assignment",
             "python3 -I -B tools/check_leaks.py "
             '--base "${z=failed=failed*(SECONDS<31)}"'),
            ("colonless abort expansion in a masked value",
             "python3 -I -B tools/check_leaks.py "
             '--base "${stub_log?}"'),
            ("arithmetic abort in a masked value",
             "python3 -I -B tools/check_leaks.py "
             '--head "$((1/0))"'),
            ("unreviewed plain expansion in a masked value",
             "python3 -I -B tools/check_leaks.py "
             '--base "$BASH_ENV"'),
        )
        for name, command in masked_fixtures:
            tokenized = _tokenize(command)
            normalized = normalize(tokenized.value) if tokenized.ok else None
            if (normalized is None or normalized.ok
                    or normalized.code != "masked-value"):
                failures.append(
                    "26 unreviewed masked value was not rejected: " + name)
            mutant = mutate((gitleaks,
                             'run_gate "masked-probe" ' + command + "\n"
                             + gitleaks))
            if mutant is None:
                failures.append("26 masked fixture drift: " + name)
            elif not any(item.code == "run-gate-word"
                         for item in extract_local(mutant).diagnostics):
                failures.append(
                    "26 local masked flag word was not refused: " + name)
        # Neither real runner passes a runtime-derived flag
        # value, so even a REVIEWED masked expression is refused in the
        # local runner by the word allowlist; the same spelling still masks
        # in the CI workflow, the only surface MASKED_REF_EXPRESSIONS
        # applies to.
        local_reviewed = mutate((gitleaks,
                                 'run_gate "masked-probe" python3 -I -B '
                                 'tools/check_leaks.py --base "$PUSH_BEFORE"\n'
                                 + gitleaks))
        if local_reviewed is None:
            failures.append(
                "26 masked fixture drift: local reviewed expression")
        elif not any(item.code == "run-gate-word"
                     for item in extract_local(local_reviewed).diagnostics):
            failures.append("26 local reviewed masked flag was not refused")
        ci_reviewed = extract_ci(ci_fixture(common + (
            'python3 -I -B tools/check_leaks.py --base "$PUSH_BEFORE"',)))
        if ci_reviewed.diagnostics:
            failures.append(
                "26 CI reviewed masked expression was refused: {!r}".format(
                    ci_reviewed.diagnostics))
        elif ("tools/check_leaks.py --base <ref:$PUSH_BEFORE>"
              not in ci_reviewed.members):
            failures.append("26 CI reviewed expression did not mask")
        # Sweep completeness is asserted on what runner_naming_problems EXECUTES
        # (through the same subprocess.run seam vector 27 patches) AND on what it
        # EVALUATES: a canary appended by the patched _scenario_problems must come
        # back in the returned problem list for every scenario, so each scenario's
        # outcome demonstrably reaches the problem check and the result of that
        # check reaches the caller. Require both the executed and the evaluated
        # set to equal the pairs the declared roster demands: a passing run and
        # gitleaks alone (fail command empty), the fixed combined gitleaks+leaks
        # scenario, and every distinct registered command failing alone.
        # Truncating or filtering the scenario list at the call site, or
        # discarding some scenarios' evaluated outcomes while still executing
        # them, turns this red.
        import subprocess
        from unittest.mock import patch
        executed = []
        real_run = subprocess.run
        real_scenario_problems = _scenario_problems

        def recording_run(argv, **kwargs):
            env = kwargs["env"]
            executed.append((env["stub_fail_command"], env["stub_gitleaks_rc"]))
            return real_run(argv, **kwargs)

        def canary_scenario_problems(scenario, outcome, *args):
            return (real_scenario_problems(scenario, outcome, *args)
                    + [("canary", scenario[1], str(scenario[2]))])

        with patch.object(sys.modules[__name__], "_scenario_problems",
                          canary_scenario_problems), \
                patch.object(subprocess, "run", recording_run):
            live_problems = runner_naming_problems(live_runner)
        evaluated = {item[1:] for item in live_problems
                     if isinstance(item, tuple) and item[:1] == ("canary",)}
        for problem in live_problems:
            if not (isinstance(problem, tuple) and problem[:1] == ("canary",)):
                failures.append("26 live runner: " + problem)
        want_executed = ({("", "0"), ("", "1"),
                          ("-I -B tools/check_leaks.py", "1")}
                         | {(command, "0") for command in registered_commands})
        if set(executed) != want_executed:
            failures.append(
                "26 executed sweep incomplete: missing={!r}, extra={!r}".format(
                    sorted(want_executed - set(executed)),
                    sorted(set(executed) - want_executed)))
        if evaluated != want_executed:
            failures.append(
                "26 evaluated sweep incomplete: missing={!r}, extra={!r}".format(
                    sorted(want_executed - evaluated),
                    sorted(evaluated - want_executed)))
        runtime_fixtures = (
            ("reset right after the first gate",
             mutate(after_gate(0, "failed=0\n", alone=False))),
            ("reset right after the last gate",
             mutate(after_gate(-1, "  failed=0\n"))),
            ("substring-length reset after the second gate",
             mutate(after_gate(1, "  x=${failed:0:failed=0}\n"))),
            ("$[ ] reset after a middle gate",
             mutate(after_gate(middle, "  x=$[failed=0]\n"))),
            ("early RESULT: PASS exit after a middle gate",
             mutate(after_gate(middle + 1, '  echo "RESULT: PASS"\n  exit 0\n'))),
            ("last gate skipped after an earlier failure",
             mutate((gate_lines[-1],
                     'if [ "$failed" -eq 0 ]; then\n' + gate_lines[-1] + "fi\n"))),
        )
        for name, mutant in runtime_fixtures:
            if mutant is None:
                failures.append("26 runtime fixture drift: " + name)
            elif not runner_naming_problems(mutant, first_only=True):
                failures.append("26 runtime fixture was not caught: " + name)
        silent_runner = live_runner
        for new, old in SILENT_RUNNER_REVERT:
            if silent_runner.count(new) != 1:
                failures.append(
                    "26 flip fixture drift: {!r} not found exactly once".format(new))
            silent_runner = silent_runner.replace(new, old, 1)
        if not runner_naming_problems(silent_runner, first_only=True):
            failures.append(
                "26 flip: a runner that names no failing gate was not caught")

    # Stub ordering (ETXTBSY): runner_naming_problems writes every executable stub once,
    # on the main thread, before its scenario pool exists, into one directory shared by
    # all five scenarios, and no scenario tree holds an executable. The red scenario's
    # in-pool chmod must be the only late write, so per-scenario stubs fail this vector.
    count += 1
    ordering = _stubs_prepared_before_pool(
        local_fixture(
            ("python3 -I -B tools/clean.py", "python3 -I -B tools/red.py"),
            ("if gitleaks dir . --no-banner; then :; else failed=1; fi",)),
        "-I -B tools/red.py")
    want = (True, 5, 1, [], [], [], [("gitleaks", "os.chmod", 1)])
    if ordering != want:
        failures.append(
            "27 executable stubs prepared before the pool: got {!r}, expected {!r}".format(
                ordering, want))

    # Byte-level reader: Path.read_text() translates a carriage return
    # into a newline (universal newlines) BEFORE any text screen can run,
    # so a forbidden byte planted in a runner ON DISK formerly vanished on
    # its way into the grammar: a CR-hidden gate line read as a clean
    # extra gate and the full self-test stayed green. read_runner_text
    # screens the RAW BYTES of a real file before any decode, so every
    # fixture below is written to disk and read back through the reader.
    # Each fails without the byte-level screen; the two CR fixtures also
    # fail against any decode-first reader, whose newline translation
    # erases the byte ahead of a text screen (the pinned "byte " message
    # prefix distinguishes the raw-byte screen from the text screen). The
    # reader must also hand accepted bytes back unchanged.
    count += 1
    import tempfile
    with tempfile.TemporaryDirectory(prefix="ci-parity-reader-") as tmp:
        scratch_dir = Path(tmp)
        reader_fixtures = (
            ("carriage return hiding a gate behind a comment",
             b'# hidden\rrun_gate "cr" python3 -I -B tools/a.py\n', 1),
            ("CRLF line ending", b"notrun=0\r\n", 1),
            ("form feed as a line break", b"# note\fnotrun=1\n", 1),
            ("U+2028 line separator bytes",
             ("# note" + chr(0x2028) + "notrun=1\n").encode("utf-8"), 1),
            ("non-UTF-8 byte", b"\xffnotrun=0\n", 1),
            ("NUL byte", b"notrun=0\x00\n", 1),
            ("second-line carriage return", b"notrun=0\n# x\rexit 0\n", 2),
        )
        for number, (name, data, want_line) in enumerate(reader_fixtures):
            fixture = scratch_dir / "fixture-{}".format(number)
            fixture.write_bytes(data)
            got_text, got_diagnostic = read_runner_text(
                fixture, LOCAL_SOURCE)
            if (got_text is not None
                    or got_diagnostic is None
                    or got_diagnostic.code != "text-format"
                    or got_diagnostic.line != want_line
                    or not got_diagnostic.message.startswith("byte ")):
                failures.append(
                    "28 forbidden byte on disk was not refused by the "
                    "byte-level reader: " + name)
        clean = b"#!/usr/bin/env bash\nnotrun=0\n\techo ok\n"
        fixture = scratch_dir / "clean"
        fixture.write_bytes(clean)
        got_text, got_diagnostic = read_runner_text(fixture, LOCAL_SOURCE)
        if (got_diagnostic is not None or got_text is None
                or got_text.encode("ascii") != clean):
            failures.append(
                "28 clean ASCII bytes did not round-trip unchanged "
                "through the byte-level reader")

    # One reader for the whole class: every read of runner or workflow
    # text must go through read_runner_text, the ONE byte-level reader.
    # This structural vector parses this file,
    # tools/selftest_git_fixture_env.py and its four registered suite runners
    # and pins EVERY read_text or splitlines attribute and every text-mode
    # open() call, as spelled, to an exact per-function site count, so a new,
    # moved or removed read written through those APIs turns this vector red
    # and forces review against the reader. Every pinned site reads no runner
    # or workflow text under the parity guarantee: the sites parse Python
    # sources for ast (the git auto-maintenance pin scan included), read
    # harness and stub call logs, write the selftest report, read the
    # config-member timeout control's pid file and /proc stat, split the
    # timeout controls' captured diagnostics and the run-elapsed control's
    # captured output, split an in-memory citation
    # string from an in-module table, or split text the reader or a screen
    # has already validated. A read spelled another way (getattr, an alias)
    # is outside this tripwire, as the module docstring discloses. This
    # vector fails without the change: the former Path.read_text() calls on
    # the runners and the workflow (vector 26, _registered_selftests,
    # _roster_checks) are not in this allowlist.
    count += 1
    import ast
    def _read_api_sites(tree):
        parents = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent
        def enclosing(node):
            scope = parents.get(node)
            while scope is not None:
                if isinstance(scope, (ast.FunctionDef,
                                      ast.AsyncFunctionDef)):
                    return scope.name
                scope = parents.get(scope)
            return "<module>"
        sites = {}
        for node in ast.walk(tree):
            kind = None
            if (isinstance(node, ast.Attribute)
                    and node.attr in ("read_text", "splitlines")):
                kind = node.attr
            elif (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "open"):
                mode = ""
                if (len(node.args) > 1
                        and isinstance(node.args[1], ast.Constant)):
                    mode = node.args[1].value
                for keyword in node.keywords:
                    if (keyword.arg == "mode"
                            and isinstance(keyword.value, ast.Constant)):
                        mode = keyword.value.value
                if not (isinstance(mode, str) and "b" in mode):
                    kind = "open-text"
            if kind is not None:
                site = (enclosing(node), kind)
                sites[site] = sites.get(site, 0) + 1
        return sites
    allowed_read_sites = {
        "tools/check_ci_parity.py": {
            # The stub call log vector 45 writes, never a runner or workflow.
            ("_cdpath_outcome", "read_text"): 1,
            ("_cdpath_outcome", "splitlines"): 1,
            # The stub call log vector 49 writes, never a runner or workflow.
            ("_argument_refusal_outcome", "read_text"): 1,
            ("_argument_refusal_outcome", "splitlines"): 1,
            ("_naming_scenarios", "splitlines"): 1,
            # Splits runner text read_runner_text already returned, to find the
            # absent-branch line of the one exact baseline-pin probe block.
            ("_baseline_absent_lines", "splitlines"): 1,
            # Splits quality.yml text read_runner_text already returned, to find
            # the one CI baseline-pin step and its run block (vector 48).
            ("_baseline_base_selection_block", "splitlines"): 1,
            # Splits runner text read_runner_text already returned, to run
            # its pass summary echo and every line after it.
            ("_passing_status", "splitlines"): 1,
            # Splits runner or quality.yml text read_runner_text already
            # returned, to read back the lines that run an opf.py group.
            ("_opf_group_lines", "splitlines"): 1,
            # The stub call log and the git stand-in's log (vector 47), never a
            # runner or workflow.
            ("_run_runner_copy", "read_text"): 2,
            ("_run_runner_copy", "splitlines"): 3,
            # The stub call log, and the runner's stdout (vector 50), never a
            # runner or workflow file.
            ("_run_dispatch_copy", "read_text"): 1,
            ("_run_dispatch_copy", "splitlines"): 2,
            # Splits runner text read_runner_text already returned: the gate
            # lines (vector 50).
            ("parallel_dispatch_problems", "splitlines"): 1,
            # Splits the stderr a vector 50 runner copy printed (its "err" lines),
            # never a runner or workflow file.
            ("stream_wrong", "splitlines"): 1,
            ("_shadow_check", "splitlines"): 1,
            ("adapt_standalone_runner", "splitlines"): 1,
            ("extract_ci", "splitlines"): 1,
            ("extract_local", "splitlines"): 2,
            ("runner_naming_problems", "splitlines"): 1,
            # Splits runner text read_runner_text already returned: the gate
            # lines and the sweep roster (vector 26).
            ("self_test", "splitlines"): 2,
        },
        "tools/selftest_git_fixture_env.py": {
            ("_binding_calls", "read_text"): 1,
            ("_calls_any", "read_text"): 1,
            ("_checkout_reads_only_shared", "read_text"): 1,
            ("_checkout_reads_pinned", "read_text"): 1,
            ("_fixture_launches_use_fixture_env", "read_text"): 1,
            # The suite's own source, parsed for ast to classify the
            # registry-lock acquisitions in _close_members: no runner
            # text. The path is _close_members.__code__.co_filename, the
            # file that defined it, so no caller input reaches the read.
            # Disclosed residual: this entry pins only the per-function
            # count of text-mode open() calls, not the path the one call
            # reads, so a reviewed count with a changed read target stays
            # inside the allowlist.
            ("_close_lock_sites", "open-text"): 1,
            ("_maintenance_pin_scan", "read_text"): 1,
            # /proc/<pid>/stat, the timeout control's liveness probe.
            ("_pid_state", "open-text"): 1,
            ("_registered_selftests", "splitlines"): 1,
            ("_require_wrapper_observed", "splitlines"): 1,
            # Not a read at all: splits an in-memory string, a
            # later-measurement citation from the in-module table (a
            # mutable dict meant to grow, not a frozen constant) padded
            # at both ends, to require exactly one nonblank line. No
            # file, runner or workflow text is opened or read at this
            # site.
            ("_roster_figures", "splitlines"): 1,
            ("_scrub_scoped_first", "read_text"): 1,
            # The suite's own source again, parsed for ast to classify the
            # kill-sweep call sites in _config_results (_sweep_call_sites,
            # the same reviewed pattern as _close_lock_sites above): no
            # runner text, and the path is _config_results' recorded
            # co_filename, so no caller input reaches the read. The same
            # disclosed residual applies: the pin is the per-function count
            # of text-mode open() calls, not the read target.
            ("_sweep_call_sites", "open-text"): 1,
            ("_system_pin_probe", "splitlines"): 1,
            ("prepare", "read_text"): 1,
            ("run", "splitlines"): 1,
        },
        "tools/selftest_git_fixture_env_core.py": {
            # The sources of the tools that read the checkout and of their shared
            # helper, parsed with ast to refuse changed forms: no runner text.
            ("_checkout_read_checks", "read_text"): 2,
            ("_manifest_extra_setup_failures", "read_text"): 1,
            # The member-timeout control's fixture pid file: no runner text.
            ("_member_timeout_controls", "read_text"): 1,
            # The cleanup-failure control's captured diagnostic lines: no runner text.
            ("_member_timeout_controls", "splitlines"): 1,
            # The run-elapsed control's captured stdout (an in-memory
            # StringIO holding its CONFIG RUN line): no runner text.
            ("_member_run_elapsed_control", "splitlines"): 1,
            ("_system_pin_checks", "read_text"): 1,
        },
        # The two poison-only lanes spell no read_text, splitlines or text-mode open() site;
        # a first one added there drifts from this empty allowlist and forces review.
        "tools/selftest_git_fixture_env_config_combined.py": {},
        "tools/selftest_git_fixture_env_config_malformed.py": {},
        "tools/selftest_git_fixture_env_config_system.py": {
            ("_opf_home_lifecycles", "read_text"): 1,
        },
    }
    for relative, allowed in sorted(allowed_read_sites.items()):
        got_sites = _read_api_sites(
            ast.parse((ROOT / relative).read_bytes().decode("utf-8")))
        if got_sites != allowed:
            failures.append(
                "29 {}: read-API sites drifted from the reviewed "
                "allowlist; route any runner or workflow read through "
                "read_runner_text and re-pin this vector: got {!r}, "
                "allowed {!r}".format(
                    relative,
                    sorted(got_sites.items()),
                    sorted(allowed.items())))

    # 30 REQUIRED STATUS (multi-job shape): the member set is the union over
    # every job, and a workflow with more than one job routes every job into
    # one always() job named Quality gates. Each red fixture passes without
    # the required-status rule (the member sets reconcile), so it fails
    # without the change.
    def multi_job_ci(aggregator, first=("python3 tools/a.py",),
                     second=("python3 tools/b.py",), run_tail=()):
        lines = (["name: Test"] + list(labeled_trigger)
                 + list(CONCURRENCY_BLOCK) + ["jobs:"])
        for job, commands in (("one", common + first), ("two", second)):
            lines.extend((
                "  " + job + ":",
                "    name: Job " + job,
                "    runs-on: ubuntu-latest",
                "    steps:",
                "      - uses: actions/checkout@v4",
            ))
            for number, command in enumerate(commands, 1):
                lines.extend((
                    "      - name: Gate {}".format(number),
                    "        shell: bash",
                    "        run: " + command,
                ))
        lines.extend(heavy_job_lines)
        lines.extend(aggregator)
        lines.extend(REQUIRED_STATUS_JOB[
            REQUIRED_STATUS_JOB.index(REQUIRED_STATUS_NEEDS_SLOT) + 1:])
        lines.extend(run_tail)
        return "\n".join(lines) + "\n"

    aggregator_head = ("  quality:", "    name: Quality gates")
    always = ("    if: always()",)
    heavy_needs = ("      - scope",) + tuple(
        "      - " + job for job in sorted(HEAVY_JOBS))
    needs_both = ("    needs:", "      - one", "      - two") + heavy_needs
    multi_local = local_fixture(
        common + ("python3 tools/a.py", "python3 tools/b.py"))
    good_multi = multi_job_ci(aggregator_head + always + needs_both)
    case("30a every job routed into an always() Quality gates job passes",
         evaluate(multi_local, good_multi, ()), 0)
    moved = evaluate(
        multi_local,
        multi_job_ci(aggregator_head + always + needs_both,
                     first=("python3 tools/a.py", "python3 tools/b.py")),
        ())
    case("30b a member present in two jobs is counted once", moved, 0)
    if ("tools/b.py" not in moved.ci_members
            or len(moved.ci_members) != len(common) + 2):
        failures.append(
            "30b moved member was not counted exactly once: {!r}".format(
                sorted(moved.ci_members)))
    case("30c a member dropped from every job is a local-only finding",
         evaluate(multi_local,
                  multi_job_ci(aggregator_head + always + needs_both,
                               second=("python3 tools/a.py --self-test",)),
                  ()),
         1, kinds=("local-only", "ci-only"))
    case("30d a job missing from needs: is a required-status finding",
         evaluate(multi_local,
                  multi_job_ci(aggregator_head + always
                               + ("    needs:", "      - one")), ()),
         1, kinds=("required-status",))
    case("30e a Quality gates job without if: always() is a finding",
         evaluate(multi_local,
                  multi_job_ci(aggregator_head + needs_both), ()),
         1, kinds=("required-status",))
    case("30f if: !cancelled() is not always() and is a finding",
         evaluate(multi_local,
                  multi_job_ci(aggregator_head
                               + ("    if: ${{ !cancelled() }}",)
                               + needs_both), ()),
         1, kinds=("required-status",))
    case("30g no job named Quality gates is a finding",
         evaluate(multi_local,
                  multi_job_ci(("  quality:", "    name: Aggregate")
                               + always + needs_both), ()),
         1, kinds=("required-status",))
    case("30h a needs: entry naming no other job is a finding",
         evaluate(multi_local,
                  multi_job_ci(aggregator_head + always + needs_both
                               + ("      - quality",)), ()),
         1, kinds=("required-status",))
    case("30i a duplicate needs: entry is a finding",
         evaluate(multi_local,
                  multi_job_ci(aggregator_head + always + needs_both
                               + ("      - two",)), ()),
         1, kinds=("required-status",))
    case("30j a one-line flow needs: list is recognized",
         evaluate(multi_local,
                  multi_job_ci(aggregator_head + always
                               + ("    needs: [" + ", ".join(
                                   ["one", "two", "scope"]
                                   + sorted(HEAVY_JOBS))
                                   + "]",)), ()),
         0)
    case("30k a needs: entry that is not a plain job id is cannot-evaluate",
         evaluate(multi_local,
                  multi_job_ci(aggregator_head + always + needs_both
                               + ("      - ${{ matrix.job }}",)), ()),
         2)
    case("30l exit 0 in a run block stays unclassified",
         evaluate(multi_local,
                  multi_job_ci(aggregator_head + always + needs_both,
                               run_tail=("          exit 0",)), ()),
         2)
    one_job = evaluate(
        local_fixture(common), ci_fixture(common, heavy=False), ())
    case("30m a one-job workflow carries no required-status rule (its "
         "missing heavy jobs are lane findings)", one_job, 1, kinds=("lane",))
    if any(finding.kind == "required-status" for finding in one_job.findings):
        failures.append(
            "30m one-job workflow: unexpected required-status finding: "
            "{!r}".format(one_job.findings))

    def diagnostic_case(name, report, want):
        case(name, report, 2)
        got = {diagnostic.code for diagnostic in report.diagnostics}
        if want not in got:
            failures.append("{}: diagnostics {}, expected {!r}".format(
                name, sorted(got), want))

    def finding_case(name, report, want_code, needle):
        case(name, report, want_code, kinds=("required-status",))
        if not any(needle in finding.message
                   for finding in report.findings
                   if finding.kind == "required-status"):
            failures.append(
                "{}: no required-status finding mentions {!r}".format(
                    name, needle))

    def mutated(text, old, new):
        if text.count(old) != 1:
            failures.append(
                "fixture edit {!r} does not match once".format(old))
        return text.replace(old, new)

    two_block = (
        "  two:\n"
        "    name: Job two\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - uses: actions/checkout@v4\n"
        "      - name: Gate 1\n"
        "        shell: bash\n"
        "        run: python3 tools/b.py\n"
    )
    one_need = multi_job_ci(
        aggregator_head + always + ("    needs:", "      - one"))

    # 31 JOB ENUMERATION: the rule reads the job set the way YAML does or
    # refuses. Before the change the quoted and spaced keys with job two left
    # out of needs: (31a to 31c), the indent-1 line (31i) and the repeated
    # steps: key (31l) passed with exit 0; the boolean, digit-led and flow keys
    # were read as other jobs or not at all, and the shifted bodies were
    # refused under unrelated diagnostics. Each vector names the diagnostic it
    # expects, so removing any one of these rules fails its own vector. 31m
    # was a false finding: a key under a later top-level on: read as a job.
    for label, header in (
            ("31a a double-quoted job key", '  "two":'),
            ("31b a single-quoted job key", "  'two':"),
            ("31c a spaced job key", "  two :"),
            ("31d a job key YAML reads as a boolean", "  on:"),
            ("31e a job key GitHub refuses as an id", "  2two:")):
        diagnostic_case(
            label + " is cannot-evaluate, never skipped",
            evaluate(multi_local,
                     mutated(one_need, "\n  two:\n",
                             "\n" + header + "\n"),
                     ()),
            "job-key-shape")
    diagnostic_case(
        "31f a one-line flow job is cannot-evaluate",
        evaluate(multi_local,
                 mutated(one_need, two_block,
                         "  two: {name: Job two, runs-on: ubuntu-latest}\n"),
                 ()),
        "job-key-shape")
    finding_case(
        "31g control: a plain job key with a comment is read as a job",
        evaluate(multi_local,
                 mutated(one_need, "\n  two:\n", "\n  two:  # gates\n"),
                 ()),
        1, "'two' is not in the needs:")
    two_lines = two_block.split("\n")
    diagnostic_case(
        "31h a job body at indent 3 is cannot-evaluate",
        evaluate(multi_local,
                 mutated(one_need, two_block, "\n".join(
                     [two_lines[0]] + [line[1:] for line in two_lines[1:]])),
                 ()),
        "job-key-indent")
    diagnostic_case(
        "31i a line at indent 1 under jobs: is cannot-evaluate",
        evaluate(multi_local,
                 mutated(good_multi, "jobs:\n", "jobs:\n extra: x\n"),
                 ()),
        "job-key-indent")
    diagnostic_case(
        "31j a job body that starts deeper than indent 4 is cannot-evaluate",
        evaluate(multi_local,
                 mutated(one_need, two_block, "\n".join(
                     [two_lines[0]]
                     + ["  " + line if line else line
                        for line in two_lines[1:]])),
                 ()),
        "job-body-indent")
    diagnostic_case(
        "31k a repeated jobs: key is cannot-evaluate",
        evaluate(multi_local,
                 good_multi + "jobs:\n" + two_block.replace("two", "three"),
                 ()),
        "duplicate-key")
    diagnostic_case(
        "31l a repeated job-level steps: key is cannot-evaluate",
        evaluate(multi_local,
                 mutated(good_multi, two_block, two_block
                         + "    steps:\n"
                         + "      - uses: actions/checkout@v4\n"),
                 ()),
        "duplicate-key")
    case("31m a key under a later top-level on: is not read as a job",
         evaluate(multi_local, without_trigger(good_multi)
                  + "on:\n  pull_request:\n    types: [labeled]\n  push:\n", ()), 0)

    # 32 RESULT-MASKING KEYS: continue-on-error, uses, defaults and container
    # on any job are each a required-status finding whatever their value,
    # one-job workflows included. Each red fixture passed before the change.
    # The step-level siblings (continue-on-error, if:, a shell: other than
    # shell: bash, and a gate chained with || true) were already
    # cannot-evaluate through the step-key allowlist and the shell grammar;
    # 32j to 32m pin that.
    for label, line, needle in (
            ("32a continue-on-error: true", "    continue-on-error: true",
             "continue-on-error"),
            ("32b continue-on-error: false", "    continue-on-error: false",
             "continue-on-error"),
            ("32c an expression continue-on-error",
             "    continue-on-error: ${{ matrix.experimental }}",
             "continue-on-error"),
            ("32d a one-line defaults: run shell",
             "    defaults: {run: {shell: bash {0}}}", "defaults"),
            ("32e a container:", "    container: node:20", "container")):
        finding_case(
            label + " on a work job is a finding",
            evaluate(multi_local,
                     mutated(good_multi, "    name: Job two\n",
                             "    name: Job two\n" + line + "\n"),
                     ()),
            1, needle)
    finding_case(
        "32f continue-on-error on the Quality gates job is a finding",
        evaluate(multi_local,
                 multi_job_ci(aggregator_head + always
                              + ("    continue-on-error: true",)
                              + needs_both), ()),
        1, "continue-on-error")
    finding_case(
        "32g a reusable-workflow uses: job is a finding",
        evaluate(local_fixture(common + ("python3 tools/a.py",)),
                 mutated(good_multi, two_block,
                         "  two:\n"
                         "    uses: ./.github/workflows/gates.yml\n"),
                 ()),
        1, "uses")
    finding_case(
        "32h continue-on-error in a one-job workflow is a finding",
        evaluate(local_fixture(common),
                 mutated(ci_fixture(common),
                         "  quality:\n    runs-on: ubuntu-latest\n",
                         "  quality:\n    continue-on-error: true\n"
                         "    runs-on: ubuntu-latest\n"),
                 ()),
        1, "continue-on-error")
    case("32i control: timeout-minutes and strategy on a work job pass",
         evaluate(multi_local,
                  mutated(good_multi, "    name: Job two\n",
                          "    name: Job two\n"
                          "    timeout-minutes: 30\n"
                          "    strategy:\n"
                          "      fail-fast: false\n"
                          "      matrix:\n"
                          "        os: [ubuntu-latest]\n"),
                  ()),
         0)
    for label, line in (
            ("32j step-level continue-on-error",
             "        continue-on-error: true"),
            ("32k a step-level if:", "        if: false"),
            ("32l a step-level shell:", "        shell: bash {0}")):
        diagnostic_case(
            label + " is cannot-evaluate",
            evaluate(multi_local,
                     mutated(good_multi, "        run: python3 tools/b.py\n",
                             "        run: python3 tools/b.py\n"
                             + line + "\n"),
                     ()),
            "step-key")
    case("32m a gate chained with || true is cannot-evaluate",
         evaluate(multi_local,
                  mutated(good_multi, "run: python3 tools/b.py\n",
                          "run: python3 tools/b.py || true\n"),
                  ()),
         2)

    # 33 QUALITY GATES LOGIC: the job is pinned line for line
    # (REQUIRED_STATUS_JOB), so a change that could let it exit 0 while a
    # needed result is not success is a finding. Each red fixture passed
    # before the change.
    for label, old, new in (
            ("33a a deleted always-run exit 1",
             "must conclude success\"\n            exit 1\n",
             "must conclude success\"\n"),
            ("33a2 a deleted heavy exit 1",
             "the push dedupe read proved\"\n            exit 1\n",
             "the push dedupe read proved\"\n"),
            ("33a3 a deleted forged-proven exit 1",
             "that carries it is refused\"\n              exit 1\n",
             "that carries it is refused\"\n"),
            ("33c4 a proven default of true",
             'if [ "${PROVEN:-false}" = "true" ]; then\n'
             '            if [ "${EVENT_NAME:-}" = "push" ]; then',
             'if [ "${PROVEN:-true}" = "true" ]; then\n'
             '            if [ "${EVENT_NAME:-}" = "push" ]; then'),
            ("33b a success filter that strips every result",
             'other="${other//success/}"', 'other="${other//[a-z]/}"'),
            ("33c an empty result read as success",
             'other="${OTHER_RESULTS:-missing}"',
             'other="${OTHER_RESULTS:-success}"'),
            ("33c2 an empty heavy result read as success",
             'heavy="${HEAVY_RESULTS:-missing}"',
             'heavy="${HEAVY_RESULTS:-success}"'),
            ("33c3 a site-only default of true",
             'if [ "${SITE_ONLY:-false}" = "true" ]; then',
             'if [ "${SITE_ONLY:-true}" = "true" ]; then'),
            ("33d an inverted test", 'if [ -n "$other" ]',
             'if [ -z "$other" ]'),
            ("33d2 an inverted heavy test", 'if [ -n "$heavy" ]',
             'if [ -z "$heavy" ]'),
            ("33e if: ${{ always() }}", "    if: always()\n",
             "    if: ${{ always() }}\n"),
            ("33f an added step",
             "concluded as required\"\n",
             "concluded as required\"\n"
             "      - uses: actions/checkout@v4\n")):
        finding_case(
            label + " in Quality gates is a finding",
            evaluate(multi_local, mutated(good_multi, old, new), ()),
            1, "REQUIRED_STATUS_JOB")
    diagnostic_case(
        "33g a step-level continue-on-error in Quality gates is "
        "cannot-evaluate",
        evaluate(multi_local,
                 mutated(good_multi,
                         "      - name: Every quality job succeeded\n",
                         "      - name: Every quality job succeeded\n"
                         "        continue-on-error: true\n"),
                 ()),
        "step-key")
    case("33h control: comments and blank lines in Quality gates pass",
         evaluate(multi_local,
                  mutated(good_multi, "    name: Quality gates\n",
                          "    name: Quality gates\n\n    # the status\n"),
                  ()),
         0)

    # 33i The pinned run: body itself, run under bash with the options
    # GitHub documents for shell: bash (bash --noprofile --norc -eo pipefail
    # {0}; here through -c, not a script file), exits 0 only when every
    # needed result is success. A body without its exit 1 passes a failure,
    # so this vector fails if the pin loses the line. The pinned body sets
    # -euo pipefail itself, so it cannot show that the launch supplies them;
    # the options vector after it runs a failing pipeline with no set line.
    import os
    import shutil
    import subprocess
    body_at = REQUIRED_STATUS_JOB.index("        run: |") + 1
    pinned_body = tuple(line[10:] for line in REQUIRED_STATUS_JOB[body_at:])
    if any(not line.startswith(" " * 10)
           for line in REQUIRED_STATUS_JOB[body_at:]):
        failures.append("33i the pinned run: body is not indented 10")
    bash = shutil.which("bash", path=os.defpath)

    def aggregate(body, other, heavy, site_only, results="unused",
                  event="pull_request", head_ref="merge-train-1",
                  head_repo="octo/repo", base_repo="octo/repo", proven=None):
        # The default head context is an accepting one (a merge-train pull request of
        # this repository), so the result vectors keep testing the result logic and
        # the train vectors below vary one condition at a time; None leaves the
        # variable unset (PROVEN is unset by default, as on a run whose scope job
        # wrote no proven output).
        env = dict(PATH=os.defpath, LC_ALL="C")
        if proven is not None:
            env["PROVEN"] = proven
        if results is not None:
            env["RESULTS"] = results
        if other is not None:
            env["OTHER_RESULTS"] = other
        if heavy is not None:
            env["HEAVY_RESULTS"] = heavy
        if site_only is not None:
            env["SITE_ONLY"] = site_only
        if event is not None:
            env["EVENT_NAME"] = event
        if head_ref is not None:
            env["HEAD_REF"] = head_ref
        if head_repo is not None:
            env["HEAD_REPO"] = head_repo
        if base_repo is not None:
            env["BASE_REPO"] = base_repo
        return subprocess.run(
            ["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c",
             "\n".join(body) + "\n"],
            env=env, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, timeout=60).returncode

    if bash is None:
        failures.append("33i bash not found on " + os.defpath)
    else:
        # (OTHER_RESULTS, HEAVY_RESULTS, SITE_ONLY, want): every non-heavy
        # result must be success whatever SITE_ONLY says; a heavy skipped
        # passes only under SITE_ONLY exactly true; every other spelling,
        # case, empty or unset value fails.
        for other, heavy, site_only, want in (
                (" ".join(("success",) * 12),
                 " ".join(("success",) * 11), None, 0),
                ("success", "success", None, 0),
                ("success", "success", "true", 0),
                ("success", "success", "false", 0),
                ("success success", "skipped skipped", "true", 0),
                ("success", "success skipped success", "true", 0),
                ("success", "skipped", None, 1),
                ("success", "skipped", "false", 1),
                ("success", "skipped", "TRUE", 1),
                ("success", "skipped", "true ", 1),
                ("success", "failure", "true", 1),
                ("success", "cancelled", "true", 1),
                ("success", "neutral", "true", 1),
                ("skipped", "success", "true", 1),
                ("failure", "success", None, 1),
                ("cancelled", "success", None, 1),
                ("success failure", "success", None, 1),
                ("neutral", "success", None, 1),
                ("", "success", None, 1),
                ("success", "", None, 1),
                (None, "success", None, 1),
                ("success", None, None, 1),
                (None, None, None, 1)):
            count += 1
            got = aggregate(pinned_body, other, heavy, site_only)
            if got != want:
                failures.append(
                    "33i pinned body with OTHER_RESULTS={!r} "
                    "HEAVY_RESULTS={!r} SITE_ONLY={!r}: exit {}, "
                    "expected {}".format(other, heavy, site_only, got, want))
        # The skip-acceptance train conditions: a skipped heavy job passes only in a
        # pull_request whose head ref starts with merge-train- and whose head
        # repository is non-empty and equal to the base repository; the prefix
        # boundary is tested just inside, exactly at, and just outside it.
        for label, overrides, want in (
                ("push event", dict(event="push"), 1),
                ("no event", dict(event=None), 1),
                ("non-train head", dict(head_ref="feature-x"), 1),
                ("empty head ref", dict(head_ref=""), 1),
                ("unset head ref", dict(head_ref=None), 1),
                ("head ref just inside the prefix",
                 dict(head_ref="merge-train-7"), 0),
                ("head ref exactly the prefix",
                 dict(head_ref="merge-train-"), 0),
                ("head ref just outside the prefix",
                 dict(head_ref="merge-train"), 1),
                ("head ref glued past the prefix",
                 dict(head_ref="merge-trainx"), 1),
                ("fork head repository", dict(head_repo="fork/repo"), 1),
                ("empty repositories",
                 dict(head_repo="", base_repo=""), 1),
                ("unset repositories",
                 dict(head_repo=None, base_repo=None), 1)):
            count += 1
            got = aggregate(pinned_body, "success", "skipped", "true",
                            **overrides)
            if got != want:
                failures.append(
                    "33i pinned body with a skipped heavy job, SITE_ONLY=true "
                    "and {}: exit {}, expected {}".format(label, got, want))
        # 33j PUSH DEDUPE in Quality gates: a skipped heavy job passes under
        # PROVEN exactly true on a push alone; PROVEN true on any other event
        # fails the run even when every heavy job succeeded (a forged output
        # on a pull request is refused); any other heavy result still fails.
        all_skipped = " ".join(("skipped",) * len(PUSH_DEDUPE_JOB_NAMES))
        dedupe_vectors = (
            ("a proven tree skips on a push",
             dict(event="push", proven="true"), all_skipped, 0),
            ("a proven push with every heavy job run",
             dict(event="push", proven="true"), "success success", 0),
            ("an unproven push (site-only, failed, missing or not-yet-listed "
             "train run: proven=false)",
             dict(event="push", proven="false"), all_skipped, 1),
            ("a push with no proven output",
             dict(event="push", proven=None), all_skipped, 1),
            ("a push with proven TRUE", dict(event="push", proven="TRUE"),
             all_skipped, 1),
            ("a push with proven 'true '", dict(event="push", proven="true "),
             all_skipped, 1),
            ("a proven push with a failed heavy job",
             dict(event="push", proven="true"), "skipped failure", 1),
            ("a proven push with a cancelled heavy job",
             dict(event="push", proven="true"), "skipped cancelled", 1),
            ("a proven push with a missing heavy result",
             dict(event="push", proven="true"), "skipped missing", 1),
            ("a forged proven output on a pull request, heavy jobs skipped",
             dict(proven="true"), all_skipped, 1),
            ("a forged proven output on a pull request, heavy jobs green",
             dict(proven="true"), "success success", 1),
            ("a forged proven output on a site-only train pull request",
             dict(proven="true"), all_skipped, 1),
            ("a proven output on a workflow_dispatch run, heavy jobs green",
             dict(event="workflow_dispatch", proven="true"), "success success",
             1),
            ("a proven output with no event, heavy jobs green",
             dict(event=None, proven="true"), "success success", 1))
        for label, overrides, heavy, want in dedupe_vectors:
            count += 1
            site_only = "true" if "site-only" in label else None
            got = aggregate(pinned_body, "success", heavy, site_only,
                            **overrides)
            if got != want:
                failures.append(
                    "33j pinned body with {}: exit {}, expected {}".format(
                        label, got, want))
        # Each 33j behaviour discriminates: without the push-only acceptance the
        # proven push fails, and without the forged-output refusal the green
        # pull request carrying proven=true passes. Below the table, each vector
        # is also run against the one mutant body that must flip it, so every
        # row fails without the exact condition it guards.
        proven_accept = ('if [ "${PROVEN:-false}" = "true" ]; then\n'
                         '  if [ "${EVENT_NAME:-}" = "push" ]; then\n'
                         '    heavy="${heavy//skipped/}"\n'
                         '  fi\n'
                         'fi\n')
        proven_refuse_at = pinned_body.index(
            'if [ "${PROVEN:-false}" = "true" ]; then')
        flat = tuple(line.strip() for line in pinned_body)
        accept_lines = tuple(line.strip() for line in proven_accept.split("\n")
                             if line.strip())
        accept_at = next((i for i in range(len(flat))
                          if flat[i:i + len(accept_lines)] == accept_lines), None)
        count += 1
        if accept_at is None:
            failures.append("33j the pinned body does not carry the push-only "
                            "proven acceptance block")
        else:
            no_accept = (pinned_body[:accept_at]
                         + pinned_body[accept_at + len(accept_lines):])
            if aggregate(no_accept, "success", all_skipped, None,
                         event="push", proven="true") != 1:
                failures.append("33j the body without the proven acceptance "
                                "passed a proven push, so the vector does not "
                                "discriminate")
            widened = tuple(
                line.replace('= "push" ]', '!= "never" ]')
                if accept_at <= index < accept_at + len(accept_lines) else line
                for index, line in enumerate(pinned_body))
            widened = (widened[:proven_refuse_at]
                       + widened[proven_refuse_at + 6:])
            if aggregate(widened, "success", all_skipped, None,
                         proven="true") != 0:
                failures.append("33j the body accepting proven on any event did "
                                "not pass a forged pull request, so the vector "
                                "does not discriminate")
        count += 1
        no_refuse = pinned_body[:proven_refuse_at] + pinned_body[
            proven_refuse_at + 6:]
        if aggregate(no_refuse, "success", "success success", None,
                     proven="true") != 0:
            failures.append("33j the body without the forged-output refusal "
                            "did not pass a green pull request carrying "
                            "proven=true, so the refusal vector does not "
                            "discriminate")
        # Per-row flips. Each mutant changes one condition; each row must give
        # the other exit under its mutant (want 0 becomes 1, want 1 becomes 0):
        #   refuse_on_push: the forged-output refusal also fires on a push, so a
        #     proven push fails (rows 1 and 2, the push exemption);
        #   any_proven: the acceptance ignores PROVEN's value, so an unproven
        #     push passes (rows 3 to 6, the exact "true" test);
        #   strip_all: the acceptance clears every heavy result, so a failed,
        #     cancelled or missing one passes (rows 7 to 9);
        #   widened: the acceptance on any event and the refusal removed, so a
        #     forged pull request with skipped heavy jobs passes (rows 10, 12);
        #   no_refuse: the refusal removed, so a green non-push run carrying
        #     proven=true passes (rows 11, 13, 14).
        if accept_at is not None:
            refuse_if = 'if [ "${EVENT_NAME:-}" != "push" ]; then'
            mutants = dict(
                refuse_on_push=tuple(
                    line.replace(refuse_if, "if true; then")
                    if index == proven_refuse_at + 1 else line
                    for index, line in enumerate(pinned_body)),
                any_proven=tuple(
                    line.replace('"${PROVEN:-false}" = "true"', "true = true")
                    if index == accept_at else line
                    for index, line in enumerate(pinned_body)),
                strip_all=tuple(
                    line.replace('heavy="${heavy//skipped/}"', 'heavy=""')
                    if index == accept_at + 2 else line
                    for index, line in enumerate(pinned_body)),
                widened=widened,
                no_refuse=no_refuse)
            row_mutant = ("refuse_on_push", "refuse_on_push", "any_proven",
                          "any_proven", "any_proven", "any_proven", "strip_all",
                          "strip_all", "strip_all", "widened", "no_refuse",
                          "widened", "no_refuse", "no_refuse")
            if len(row_mutant) != len(dedupe_vectors):
                failures.append("33j every dedupe vector needs its own mutant")
            for (label, overrides, heavy, want), mutant in zip(dedupe_vectors,
                                                                row_mutant):
                count += 1
                if mutants[mutant] == pinned_body:
                    failures.append("33j mutant {} did not apply".format(mutant))
                site_only = "true" if "site-only" in label else None
                if aggregate(mutants[mutant], "success", heavy, site_only,
                             **overrides) != 1 - want:
                    failures.append(
                        "33j the {} body did not flip the vector {}, so it does "
                        "not discriminate".format(mutant, label))

        # 33k PUSH DEDUPE STEP: the pinned step body (PUSH_DEDUPE_STEP) run under
        # bash with a stand-in git on PATH, whose only accepted call is the
        # pinned base-copy extraction (git --no-replace-objects show
        # HEAD^1:tools/ci-status.sh): it prints a stand-in base copy of
        # tools/ci-status.sh, or exits FAKE_SHOW_EXIT when set (no readable base
        # copy). The base stand-in exits FAKE_EXIT when set; otherwise it exits 0
        # only when it is given --train-base main and --api-host github.com and
        # every --require-job-success NAME it is given is in FAKE_SUCCESS (one name
        # per line), so a run whose heavy jobs were skipped proves nothing. The
        # checkout's own tools/ci-status.sh is a stand-in that always exits 0, so
        # a body that ran the pushed tree's copy instead of the base copy would
        # prove. proven=true is written only on a push whose HEAD^1 is the
        # event's before commit (PUSH_BEFORE), whose base copy is readable and
        # whose read exits 0; the step itself always exits 0.
        import tempfile
        step_at = PUSH_DEDUPE_STEP.index("        run: |") + 1
        step_body = tuple(line[10:] for line in PUSH_DEDUPE_STEP[step_at:])
        stand_in = (
            "#!/usr/bin/env bash\n"
            'if [ -n "${FAKE_EXIT:-}" ]; then exit "$FAKE_EXIT"; fi\n'
            'want=""\n'
            'train=""\n'
            'host=""\n'
            'prev=""\n'
            'for arg in "$@"; do\n'
            '  if [ "$prev" = "--train-base" ] && [ "$arg" = "main" ]; then\n'
            '    train="yes"\n'
            "  fi\n"
            '  if [ "$prev" = "--api-host" ] && [ "$arg" = "github.com" ]; then\n'
            '    host="yes"\n'
            "  fi\n"
            '  prev="$arg"\n'
            '  if [ -n "$want" ]; then\n'
            '    want=""\n'
            "    case $'\\n'\"${FAKE_SUCCESS:-}\"$'\\n' in\n"
            "      *$'\\n'\"$arg\"$'\\n'*) ;;\n"
            "      *) exit 1 ;;\n"
            "    esac\n"
            '  elif [ "$arg" = "--require-job-success" ]; then\n'
            '    want="yes"\n'
            "  fi\n"
            "done\n"
            '[ "$train" = "yes" ] && [ "$host" = "yes" ] || exit 1\n'
            "exit 0\n")
        head_copy = "#!/usr/bin/env bash\nexit 0\n"
        # The stand-in git also answers the single-commit guard's read (git
        # --no-replace-objects rev-parse --verify --quiet HEAD^1^{commit}) with
        # FAKE_PARENT, or exits 1 when it is unset (a HEAD with no first parent);
        # FAKE_SHOW_EXIT governs the base-copy extraction only.
        fake_git = (
            "#!/usr/bin/env bash\n"
            'if [ "$#" -eq 5 ] && [ "$1" = "--no-replace-objects" ] &&\n'
            '    [ "$2" = "rev-parse" ] && [ "$3" = "--verify" ] &&\n'
            '    [ "$4" = "--quiet" ] && [ "$5" = "HEAD^1^{commit}" ]; then\n'
            '  if [ -z "${FAKE_PARENT:-}" ]; then exit 1; fi\n'
            "  printf '%s\\n' \"$FAKE_PARENT\"\n"
            "  exit 0\n"
            "fi\n"
            'if [ "$#" -eq 3 ] && [ "$1" = "--no-replace-objects" ] &&\n'
            '    [ "$2" = "show" ] && [ "$3" = "HEAD^1:tools/ci-status.sh" ]; then\n'
            '  if [ -n "${FAKE_SHOW_EXIT:-}" ]; then exit "$FAKE_SHOW_EXIT"; fi\n'
            '  exec cat "$BASE_STAND_IN"\n'
            "fi\n"
            "exit 97\n")
        # The pushed HEAD's first parent and the event's before commit; by default
        # they are equal (a single-commit push, as a tools/merge_pr.py landing is).
        dedupe_parent = "a" * 40

        def dedupe(body, event, fake_exit=None, succeeded=PUSH_DEDUPE_JOB_NAMES,
                   show_exit=None, parent=dedupe_parent, before=dedupe_parent):
            with tempfile.TemporaryDirectory() as work:
                os.mkdir(os.path.join(work, "tools"))
                os.mkdir(os.path.join(work, "bin"))
                os.mkdir(os.path.join(work, "runner_temp"))
                for rel, content in (
                        (("tools", "ci-status.sh"), head_copy),
                        (("bin", "git"), fake_git),
                        (("base-ci-status.sh",), stand_in)):
                    stub = os.path.join(work, *rel)
                    with open(stub, "wb") as handle:
                        handle.write(content.encode("ascii"))
                    os.chmod(stub, 0o755)
                output = os.path.join(work, "github_output")
                with open(output, "wb"):
                    pass
                env = dict(PATH=os.path.join(work, "bin") + os.pathsep + os.defpath,
                           LC_ALL="C", GITHUB_OUTPUT=output,
                           RUNNER_TEMP=os.path.join(work, "runner_temp"),
                           BASE_STAND_IN=os.path.join(work, "base-ci-status.sh"),
                           FAKE_SUCCESS="\n".join(succeeded))
                if event is not None:
                    env["EVENT_NAME"] = event
                if fake_exit is not None:
                    env["FAKE_EXIT"] = str(fake_exit)
                if show_exit is not None:
                    env["FAKE_SHOW_EXIT"] = str(show_exit)
                if parent is not None:
                    env["FAKE_PARENT"] = parent
                if before is not None:
                    env["PUSH_BEFORE"] = before
                rc = subprocess.run(
                    ["bash", "--noprofile", "--norc", "-e", "-o", "pipefail",
                     "-c", "\n".join(body) + "\n"],
                    cwd=work, env=env, stdin=subprocess.DEVNULL,
                    capture_output=True, text=True, timeout=60).returncode
                with open(output, "rb") as handle:
                    return rc, handle.read().decode("ascii", "replace")

        proven_out = (0, "proven=true\n")
        unproven_out = (0, "proven=false\n")
        step_vectors = [
            ("a proven tree skips", "push", None, PUSH_DEDUPE_JOB_NAMES,
             proven_out),
            ("a site-only train run (every heavy job skipped) does not skip",
             "push", None, (), unproven_out),
            ("a failed run on that tree (read exit 1) does not skip", "push", 1,
             PUSH_DEDUPE_JOB_NAMES, unproven_out),
            ("a missing train run (read exit 1) does not skip", "push", 1, (),
             unproven_out),
            ("a run not yet listed (read exit 1) does not skip", "push", 1,
             PUSH_DEDUPE_JOB_NAMES, unproven_out),
            ("a read that cannot evaluate (exit 2) does not skip", "push", 2,
             PUSH_DEDUPE_JOB_NAMES, unproven_out),
            ("a pull request never proves", "pull_request", None,
             PUSH_DEDUPE_JOB_NAMES, unproven_out),
            ("a workflow_dispatch run never proves", "workflow_dispatch", None,
             PUSH_DEDUPE_JOB_NAMES, unproven_out),
            ("no event never proves", None, None, PUSH_DEDUPE_JOB_NAMES,
             unproven_out)]
        # Every heavy job name is required: a run where only that job was
        # skipped proves nothing.
        for name in PUSH_DEDUPE_JOB_NAMES:
            step_vectors.append((
                "a run whose " + name + " was skipped does not skip", "push",
                None, tuple(other for other in PUSH_DEDUPE_JOB_NAMES
                            if other != name), unproven_out))
        for label, event, fake_exit, succeeded, want in step_vectors:
            count += 1
            got = dedupe(step_body, event, fake_exit, succeeded)
            if got != want:
                failures.append("33k pinned dedupe step with {}: got {!r}, "
                                "expected {!r}".format(label, got, want))
        # No readable base copy of tools/ci-status.sh (the git show fails, as on
        # a base that predates the tool): proven=false, the full suite.
        count += 1
        got = dedupe(step_body, "push", None, PUSH_DEDUPE_JOB_NAMES, 128)
        if got != unproven_out:
            failures.append("33k pinned dedupe step with no readable base copy: "
                            "got {!r}, expected {!r}".format(got, unproven_out))
        # The single-commit guard (PUSH_DEDUPE_BEFORE_LINE): with every heavy job
        # green in the read, a push whose HEAD^1 is not the event's before commit (a
        # push of several commits), whose before commit is empty or all zero, or
        # whose HEAD has no first parent, never proves.
        guard_vectors = (
            ("a push of several commits (HEAD^1 is not the before commit)",
             dedupe_parent, "b" * 40),
            ("a push with an empty before commit", dedupe_parent, ""),
            ("a push with an all-zero before commit", dedupe_parent, "0" * 40),
            ("a push with no before commit at all", dedupe_parent, None),
            ("a push whose HEAD has no first parent", None, dedupe_parent),
            ("a push with no first parent and an empty before commit", None, ""))
        for label, parent, before in guard_vectors:
            count += 1
            got = dedupe(step_body, "push", None, PUSH_DEDUPE_JOB_NAMES,
                         parent=parent, before=before)
            if got != unproven_out:
                failures.append("33k pinned dedupe step with {}: got {!r}, "
                                "expected {!r}".format(label, got, unproven_out))
        # Each 33k behaviour discriminates: a body with the job requirements
        # dropped proves a site-only train's run, a body with the read's exit
        # ignored proves on a failed or unreadable read, a body that runs the
        # pushed tree's own copy proves where the base copy refuses, a body that
        # falls back to that copy proves with no readable base copy, and a body
        # with the event condition dropped proves on a pull request.
        match_line = "      " + PUSH_DEDUPE_MATCH_LINE
        show_line = "    " + PUSH_DEDUPE_SHOW_LINE
        before_line = "  " + PUSH_DEDUPE_BEFORE_LINE
        base_launch = 'bash "${RUNNER_TEMP}/ci-status-base.sh"'
        count += 1
        if (match_line not in step_body or show_line not in step_body
                or before_line not in step_body):
            failures.append("33k the pinned dedupe body does not carry the "
                            "single-commit guard, base-copy extraction and tree "
                            "read lines")
        else:
            # The guard discriminates: dropped, it proves on a push of several
            # commits; with its empty-before test dropped, it proves where HEAD
            # has no first parent and the before commit is empty.
            for label, new_line, parent, before in (
                    ("the single-commit guard dropped", "  if true; then",
                     dedupe_parent, "b" * 40),
                    ("the guard's empty-before test dropped",
                     before_line.replace('[ -n "${PUSH_BEFORE:-}" ] && ', "", 1),
                     None, "")):
                count += 1
                mutant = tuple(new_line if line == before_line else line
                               for line in step_body)
                if mutant == step_body:
                    failures.append("33k mutation did not apply: " + label)
                if dedupe(mutant, "push", parent=parent,
                          before=before) != proven_out:
                    failures.append("33k the dedupe body with {} did not prove, "
                                    "so the vector does not discriminate".format(
                                        label))
            for label, old_line, new_line, event, fake_exit, succeeded, show in (
                    ("the job requirements dropped", match_line,
                     "      if " + base_launch + " --match-tree --head HEAD"
                     " --train-base main --api-host github.com; then",
                     "push", None, (), None),
                    ("the read's exit ignored", match_line,
                     "      if true; then", "push", 1, PUSH_DEDUPE_JOB_NAMES,
                     None),
                    ("the read's exit ignored (exit 2)", match_line,
                     "      if true; then", "push", 2, PUSH_DEDUPE_JOB_NAMES,
                     None),
                    ("the pushed tree's own copy run", match_line,
                     match_line.replace(base_launch, "tools/ci-status.sh", 1),
                     "push", None, (), None),
                    ("a fallback to the pushed tree's own copy", show_line,
                     show_line.replace(
                         "; then",
                         ' || cp tools/ci-status.sh '
                         '"${RUNNER_TEMP}/ci-status-base.sh"; then', 1),
                     "push", None, PUSH_DEDUPE_JOB_NAMES, 128)):
                count += 1
                mutant = tuple(new_line if line == old_line else line
                               for line in step_body)
                if mutant == step_body:
                    failures.append("33k mutation did not apply: " + label)
                if dedupe(mutant, event, fake_exit, succeeded,
                          show) != proven_out:
                    failures.append("33k the dedupe body with {} did not prove, "
                                    "so the vector does not discriminate".format(
                                        label))
            no_event = tuple(
                "if true; then" if line == 'if [ "${EVENT_NAME:-}" = "push" ]; then'
                else line for line in step_body)
            if dedupe(no_event, "pull_request") != proven_out:
                failures.append("33k the dedupe body without its push condition "
                                "did not prove on a pull request, so the vector "
                                "does not discriminate")
        # The names the read requires are the heavy jobs' names in quality.yml,
        # one per HEAVY_JOBS job (the matrix job once per leg).
        count += 1
        if set(HEAVY_JOB_NAMES) != HEAVY_JOBS or len(PUSH_DEDUPE_JOB_NAMES) != (
                len(HEAVY_JOBS) - 1 + len(BYTE_CANON_MATRIX_OS)) or len(
                set(PUSH_DEDUPE_JOB_NAMES)) != len(PUSH_DEDUPE_JOB_NAMES):
            failures.append("33k HEAVY_JOB_NAMES does not name every HEAVY_JOBS "
                            "job exactly once")
        real_text, real_problem = read_runner_text(CI_PATH, CI_SOURCE)
        if real_problem is not None:
            failures.append("33k {} could not be read: {}".format(
                CI_SOURCE, real_problem.message))
        real_lines = (real_text or "").split("\n")
        for job, name in HEAVY_JOB_NAMES.items():
            count += 1
            at = real_lines.index("  " + job + ":") if (
                "  " + job + ":") in real_lines else None
            if at is None or real_lines[at + 1] != "    name: " + name:
                failures.append("33k {} in {} does not carry name: {!r} "
                                "(HEAVY_JOB_NAMES)".format(job, CI_PATH, name))
        count += 1
        if aggregate(tuple(line for line in pinned_body
                           if line.strip() != "exit 1"),
                     "success failure", "success", None) != 0:
            failures.append(
                "33i the deleted-exit-1 body did not pass a failure, so the "
                "scenarios above do not discriminate")
        # The site-only train guard discriminates: a body whose skipped-strip runs
        # unconditionally (the whole acceptance chain around it removed) passes a
        # skipped heavy job with no SITE_ONLY at all, which the vector above refuses.
        guard = ('accept="no"\n'
                 'if [ "${SITE_ONLY:-false}" = "true" ]; then\n'
                 '  accept="yes"\n'
                 'fi\n'
                 'if [ "${EVENT_NAME:-}" != "pull_request" ]; then\n'
                 '  accept="no"\n'
                 'fi\n'
                 'head_ref="${HEAD_REF:-}"\n'
                 'if [ "${head_ref}" = "${head_ref#merge-train-}" ]; then\n'
                 '  accept="no"\n'
                 'fi\n'
                 'if [ -z "${HEAD_REPO:-}" ]; then\n'
                 '  accept="no"\n'
                 'fi\n'
                 'if [ "${HEAD_REPO:-}" != "${BASE_REPO:-}" ]; then\n'
                 '  accept="no"\n'
                 'fi\n'
                 'if [ "${accept}" = "yes" ]; then\n'
                 '  heavy="${heavy//skipped/}"\n'
                 'fi\n')
        body_text = "\n".join(pinned_body) + "\n"
        count += 1
        if guard not in body_text:
            failures.append(
                "33i the pinned body does not carry the site-only guard "
                "block this vector removes")
        else:
            unguarded = tuple(body_text.replace(
                guard, 'heavy="${heavy//skipped/}"\n', 1).split("\n"))
            if aggregate(unguarded, "success", "skipped", None) != 0:
                failures.append(
                    "33i the unguarded skipped-strip body did not pass a "
                    "skipped heavy job, so the SITE_ONLY vectors do not "
                    "discriminate")
        # 33i options: a failing pipeline followed by a succeeding command,
        # with no set line of its own, exits nonzero only when the launch
        # carries both -e and -o pipefail, so dropping either option from
        # aggregate() fails this vector. The control runs the same body with
        # neither option and requires exit 0, so the body itself is not what
        # fails.
        options_body = ("false | true", "true")
        count += 1
        if aggregate(options_body, None, None, None, results=None) == 0:
            failures.append(
                "33i a failing pipeline with no set line exited 0, so the "
                "launch does not apply -e and -o pipefail")
        count += 1
        if subprocess.run(
                ["bash", "--noprofile", "--norc", "-c",
                 "\n".join(options_body) + "\n"],
                env=dict(PATH=os.defpath, LC_ALL="C"),
                stdin=subprocess.DEVNULL, capture_output=True, text=True,
                timeout=60).returncode != 0:
            failures.append(
                "33i the options body failed with neither -e nor -o "
                "pipefail, so the options vector does not discriminate")

    # 34 STEP SHELL: every run: step carries exactly one shell: bash, so a
    # workflow or job defaults.run.shell cannot choose the program a gate runs
    # under. Before the change any step-level shell: was cannot-evaluate, so a
    # pinned line could not be held at all; 34a to 34c are findings only
    # through STEP_SHELL_LINE and REQUIRED_STATUS_JOB, and 34e, 34f and 34h
    # only through the step-shell diagnostics. 34d and 34g pin refusals that
    # held before the change, so a looser shell or top-level grammar fails them.
    work_shell = "        shell: bash\n        run: python3 tools/b.py\n"
    finding_case(
        "34a a work step without shell: bash is a finding",
        evaluate(multi_local,
                 mutated(good_multi, work_shell,
                         "        run: python3 tools/b.py\n"),
                 ()),
        1, "without shell: bash")
    gates_step = "      - name: Every quality job succeeded\n"
    for needle in ("REQUIRED_STATUS_JOB", "without shell: bash"):
        finding_case(
            "34b the Quality gates step without shell: bash is a finding "
            "({})".format(needle),
            evaluate(multi_local,
                     mutated(good_multi, gates_step + "        shell: bash\n",
                             gates_step),
                     ()),
            1, needle)
    finding_case(
        "34c a block run: step without shell: bash in a one-job workflow is "
        "a finding",
        evaluate(local_fixture(common + ("python3 tools/a.py",)),
                 ci_fixture(common, ("      - name: Block",
                                     "        run: |",
                                     "          python3 tools/a.py")),
                 ()),
        1, "without shell: bash")
    for label, line in (
            ("34d1 shell: sh", "        shell: sh"),
            ("34d2 a custom shell true {0}", "        shell: true {0}"),
            ("34d3 a quoted shell: 'bash'", "        shell: 'bash'"),
            ("34d4 shell: bash -e {0}", "        shell: bash -e {0}"),
            ("34d5 shell: pwsh", "        shell: pwsh")):
        diagnostic_case(
            label + " in place of shell: bash is cannot-evaluate",
            evaluate(multi_local,
                     mutated(good_multi, work_shell,
                             line + "\n        run: python3 tools/b.py\n"),
                     ()),
            "step-key")
    diagnostic_case(
        "34e a repeated shell: bash in one step is cannot-evaluate",
        evaluate(multi_local,
                 mutated(good_multi, work_shell,
                         "        shell: bash\n" + work_shell),
                 ()),
        "duplicate-key")
    diagnostic_case(
        "34f shell: bash on a step with no run: key is cannot-evaluate",
        evaluate(local_fixture(common),
                 ci_fixture(common, ("      - uses: actions/checkout@v4",
                                     "        shell: bash")),
                 ()),
        "step-key")
    diagnostic_case(
        "34g a top-level defaults: run: shell: true {0} is cannot-evaluate",
        evaluate(multi_local,
                 mutated(good_multi, "jobs:\n",
                         "defaults:\n  run:\n    shell: true {0}\n"
                         "jobs:\n"),
                 ()),
        "unknown-top-key")
    two_steps = "    name: Job two\n    runs-on: ubuntu-latest\n    steps:\n"
    diagnostic_case(
        "34h a shell: bash line before the first step of a job is "
        "cannot-evaluate, not read into the previous job's last step",
        evaluate(multi_local,
                 mutated(good_multi, two_steps,
                         two_steps + "        shell: bash\n"),
                 ()),
        "step-key")
    case("34i control: a comment after shell: bash passes",
         evaluate(multi_local,
                  mutated(good_multi, work_shell,
                          "        shell: bash  # pinned\n"
                          "        run: python3 tools/b.py\n"),
                  ()),
         0)
    # 34j A step key before a job's first step item is cannot-evaluate (YAML
    # rejects that shape). Before the change each case passed with exit 0: a
    # run: there added its members and drew no shell: finding.
    for label, lines_in in (
            ("34j1 a run: line", "        run: python3 tools/b.py\n"),
            ("34j2 a block run: |",
             "        run: |\n          python3 tools/b.py\n"),
            ("34j3 a uses: line", "        uses: actions/checkout@v4\n"),
            ("34j4 an env: mapping", "        env:\n          A: b\n")):
        diagnostic_case(
            label + " before the first step of a job is cannot-evaluate",
            evaluate(multi_local,
                     mutated(good_multi, two_steps, two_steps + lines_in),
                     ()),
            "step-key")

    # 35 TWO WORKFLOWS: the msg-leaks.yml split (module docstring, TWO
    # WORKFLOWS and TRIGGER). Relabelled from a second 34 series so 34 above
    # names only the step-shell vectors.
    msg_scan = "python3 -I -B " + MSG_LEAKS_SCAN
    msg_selftest = msg_scan + " --self-test"
    msg_waiver = ({
        "side": "ci-only",
        "identity": MSG_LEAKS_SCAN,
        "reason": "the live scan needs the CI event",
        "backlog": "T-34",
    },)
    local_msg = local_fixture(common + (msg_selftest,))

    def with_on(text, on_block):
        return without_trigger(text).replace(
            "name: Test\n", "name: Test\non:\n" + on_block, 1)

    def with_on_header(text, header):
        # Insert a raw top-level header (no on: line is added), for vectors
        # that exercise the on: header spelling itself.
        return without_trigger(text).replace(
            "name: Test\n", "name: Test\n" + header, 1)

    def pr_types(types):
        return ("  pull_request:\n    branches: [main]\n    types: " + types
                + "\n  push:\n    branches: [main]\n")

    defaults = pr_types("[opened, synchronize, reopened]")
    edited = pr_types("[opened, synchronize, reopened, edited]")
    # quality.yml lists the labeled type alone (module docstring, TRIGGER).
    labeled = pr_types("[labeled]")
    quality_side = with_on(ci_fixture(common), labeled)
    scan_text = ci_fixture((msg_selftest, msg_scan), top=(), heavy=False,
                           trigger=())
    msg_side = ((MSG_LEAKS_CI_SOURCE, with_on(scan_text, edited)),)

    def scan_case(name, quality, scan, want_code, kinds=(), local_only=None,
                  diagnostic=None):
        # diagnostic pins the refusal BRANCH, not just the exit code: a shape
        # two branches can refuse stays red when its own branch is disabled.
        report = evaluate(local_msg, quality, msg_waiver, scan)
        case(name, report, want_code, kinds, local_only)
        if diagnostic is not None and not any(
                item.code == "trigger-shape" and diagnostic in item.message
                for item in report.diagnostics):
            failures.append(
                "{}: no trigger-shape diagnostic holds {!r}: {!r}".format(
                    name, diagnostic, report.diagnostics))

    case("35a two workflows: the scan alone in msg-leaks.yml, with edited",
         evaluate(local_msg, quality_side, msg_waiver, msg_side), 0,
         active={("ci-only", MSG_LEAKS_SCAN)})
    scan_case("35b msg-leaks.yml dropped: the scan self-test is local-only",
              quality_side, (), 1, ("local-only", "stale-allowlist"),
              (MSG_LEAKS_SCAN + " --self-test",))
    scan_case("35c edited back on quality.yml is a trigger finding",
              with_on(ci_fixture(common), edited), msg_side, 1, ("trigger",))
    scan_case("35d msg-leaks.yml without edited is a trigger finding",
              quality_side, ((MSG_LEAKS_CI_SOURCE, with_on(scan_text, defaults)),),
              1, ("trigger",))
    scan_case("35e msg-leaks.yml with no pull_request trigger is a trigger "
              "finding", quality_side, ((MSG_LEAKS_CI_SOURCE, scan_text),),
              1, ("trigger",))
    block_list = "  pull_request:\n    types:\n      - opened\n      - synchronize\n"
    scan_case("35f a block-list edited item on quality.yml is a trigger finding",
              with_on(ci_fixture(common),
                      block_list + "      - reopened\n      - edited\n"),
              msg_side, 1, ("trigger",))
    scan_case("35g a block list without edited on quality.yml passes",
              with_on(ci_fixture(common),
                      "  pull_request:\n    types:\n      - labeled\n"),
              msg_side, 0)
    scan_case("35h a block list with all four types on msg-leaks.yml passes",
              quality_side,
              ((MSG_LEAKS_CI_SOURCE, with_on(
                  scan_text, block_list + "      - reopened\n      - edited\n")),),
              0)
    scan_case("35i edited on pull_request_target of quality.yml is a trigger "
              "finding",
              with_on(ci_fixture(common), "  pull_request_target:\n    types: [edited]\n"),
              msg_side, 1, ("trigger",))
    scan_case("35j a one-line on: list gives msg-leaks.yml default types only",
              quality_side,
              ((MSG_LEAKS_CI_SOURCE, scan_text.replace(
                  "name: Test\n", "name: Test\non: [push, pull_request]\n", 1)),),
              1, ("trigger",))
    # 35k: a one-line on: list on quality.yml is read: it lists no edited, so
    # it draws no edited finding, and it lists no pull_request, so its one
    # finding is the missing-trigger finding (41i holds that on the block form).
    one_line_quality = with_on_header(
        ci_fixture(common), "on: [push, workflow_dispatch]\n")
    scan_case("35k a one-line on: list on quality.yml with no pull_request draws "
              "only the missing-trigger finding",
              one_line_quality, msg_side, 1, ("trigger",))
    one_line = evaluate(local_msg, one_line_quality, msg_waiver, msg_side)
    count += 1
    if [finding.message for finding in one_line.findings
            if "has no pull_request event" not in finding.message]:
        failures.append("35k a finding other than the missing trigger: {!r}".format(
            one_line.findings))
    # 35l: the edited rule follows the scan, not a file name, so the scan with
    # edited in quality.yml draws no edited finding; the labeled pin on
    # quality.yml's own types is then the one finding.
    together = evaluate(
        local_msg, with_on(ci_fixture(common + (msg_selftest, msg_scan)), edited),
        msg_waiver, ())
    case("35l the scan and edited in one workflow draw only the labeled pin "
         "(the edited rule follows the scan, not a file name)",
         together, 1, ("trigger",))
    count += 1
    if [finding.message for finding in together.findings
            if "not exactly [labeled]" not in finding.message]:
        failures.append("35l a finding other than the labeled pin: {!r}".format(
            together.findings))
    for label, shape in (
            ("a flow mapping", "  pull_request: {types: [edited]}\n"),
            ("a quoted event key", "  \"pull_request\":\n    types: [edited]\n"),
            ("an indent-3 line", "  pull_request:\n   types: [edited]\n"),
            ("a repeated types: key",
             "  pull_request:\n    types: [opened]\n    types: [edited]\n"),
            ("a repeated event",
             "  pull_request:\n  pull_request:\n    types: [edited]\n"),
            ("a non-name list item",
             "  pull_request:\n    types: [opened, {x: edited}]\n"),
            ("an indent-5 item under types:",
             "  pull_request:\n    types:\n     - edited\n")):
        scan_case("35m a trigger shape outside the subset is cannot-evaluate: "
                  + label, with_on(ci_fixture(common), shape), msg_side, 2)

    def without_msg_workflow(path):
        if path == MSG_LEAKS_CI_PATH:
            raise FileNotFoundError(str(path))
        return path.read_bytes()

    missing_msg = run_paths(LOCAL_PATH, CI_PATH, ALLOWLIST, without_msg_workflow)
    case("35n a missing msg-leaks.yml is cannot-evaluate, never an empty side",
         missing_msg, 2)
    count += 1
    if not any(item.source == MSG_LEAKS_CI_SOURCE and item.code == "read-error"
               for item in missing_msg.diagnostics):
        failures.append("35n the missing workflow is not named: {!r}".format(
            missing_msg.diagnostics))
    labelled = evaluate(local_msg, quality_side, msg_waiver, (
        (MSG_LEAKS_CI_SOURCE, with_on(scan_text, edited) + "bogus: 1\n"),))
    count += 1
    if not any(item.source == MSG_LEAKS_CI_SOURCE
               and item.code == "unknown-top-key"
               for item in labelled.diagnostics):
        failures.append("35o a msg-leaks.yml diagnostic does not carry its own "
                        "source: {!r}".format(labelled.diagnostics))

    # Quoted keys, whitespace before a colon, indentless sequences
    # and keyless lines under an edit event are refused (exit 2), on the
    # workflow that runs the scan and on the one that does not alike. The
    # first three spellings formerly read as a key they are not, so GitHub
    # saw a types: list this rule did not; a keyless line is refused because
    # YAML reads it as a scalar, as an explicit '?' key entry (the one
    # keyless form YAML does read as a key, exercised under 35r), or as a
    # document error, never as a plain key this rule could follow, so this
    # rule cannot know what GitHub would run there.
    edited_flow = "[opened, synchronize, reopened, edited]"
    for label, shape in (
            ("a quoted types: key",
             '  pull_request:\n    "types": ' + edited_flow + "\n"),
            ("whitespace before the types: colon",
             "  pull_request:\n    types : " + edited_flow + "\n"),
            ("whitespace before the event colon",
             "  pull_request :\n    types: " + edited_flow + "\n"),
            ("an indentless sequence under types:",
             "  pull_request:\n    types:\n    - opened\n    - synchronize\n"
             "    - reopened\n    - edited\n"),
            ("a keyless line under the event",
             "  pull_request:\n    frobnicate\n")):
        scan_case("35p quality.yml trigger shape is cannot-evaluate: " + label,
                  with_on(ci_fixture(common), shape), msg_side, 2)
        scan_case("35p msg-leaks.yml trigger shape is cannot-evaluate: "
                  + label, quality_side,
                  ((MSG_LEAKS_CI_SOURCE, with_on(scan_text, shape)),), 2)

    # Shapes an earlier strict parser still read permissively,
    # each hiding or inventing a types: list. A colon-less event key and an
    # explicit '?' key are not read as keys by this rule while YAML reads the
    # block differently; a tagged key and a colon with no space after it are
    # read by YAML as a key and a plain scalar this rule formerly classified
    # the other way around; and a non-standard indent for the on: block or an
    # event's properties hid the whole block from this rule while GitHub
    # still reads it. Each is now cannot-evaluate on both workflows.
    # Each 35r vector also requires its OWN branch's diagnostic,
    # as 35s does: the exit code alone cannot tell two refusal branches
    # apart, so a branch whose removal re-routes its shape to another refusal
    # formerly stayed green.
    for label, shape, named in (
            ("a colon-less event key at indent 2",
             "  pull_request\n    types: " + edited_flow + "\n",
             "has no colon"),
            ("the on: block's children at indent 4",
             "    pull_request:\n      types: " + edited_flow + "\n",
             "the first line under on: is at indent 4"),
            ("event properties at indent 6",
             "  pull_request:\n      branches: [main]\n      types: "
             + edited_flow + "\n",
             "outside the recognized trigger shapes"),
            ("an explicit '?' key",
             "  ? pull_request\n  : types: " + edited_flow + "\n",
             "has no colon"),
            ("a !!str tag on the types: key",
             "  pull_request:\n    !!str types: " + edited_flow + "\n",
             "key '!!str types' under pull_request is not a plain name"),
            ("types: with no space after its colon",
             "  pull_request:\n    types:" + edited_flow + "\n",
             "key 'types' under pull_request has no space after its colon")):
        scan_case("35r quality.yml trigger shape is cannot-evaluate: " + label,
                  with_on(ci_fixture(common), shape), msg_side, 2,
                  diagnostic=named)
        scan_case("35r msg-leaks.yml trigger shape is cannot-evaluate: "
                  + label, quality_side,
                  ((MSG_LEAKS_CI_SOURCE, with_on(scan_text, shape)),), 2,
                  diagnostic=named)

    # The indent-4 sequence branch is pinned on its own named
    # diagnostic. Dropping the branch still refuses the line (it has no
    # colon), so the 35p exit code alone cannot tell the two refusals apart;
    # the message can.
    indentless = evaluate(
        local_msg,
        with_on(ci_fixture(common),
                "  pull_request:\n    types:\n    - edited\n"),
        msg_waiver, msg_side)
    count += 1
    if not any(item.code == "trigger-shape"
               and "indentless sequence" in item.message
               for item in indentless.diagnostics):
        failures.append(
            "35s the indent-4 sequence item is not refused by the named "
            "indentless-sequence branch: {!r}".format(indentless.diagnostics))

    # The top-level on: header itself is
    # held to the strict key rule BEFORE its value is read: on:[...] with no
    # space after the colon formerly passed clean (YAML reads that line as
    # one plain scalar, so GitHub sees no such trigger block), and a bare on
    # raised an IndexError. Each is a trigger-shape cannot-evaluate on both
    # workflows, pinned to the header branch's own diagnostic.
    # EXACTLY SIX compatibility controls follow, three per
    # workflow. A refusal of a read spelling would turn each control's exit
    # to 2. Only the msg-leaks.yml block-spelling control ALSO pins that the
    # value stays read: a silently skipped on: header flips its exit 0 to 1
    # (its edited goes unread), while every other control reads the same
    # under a skipped header (on quality.yml the scalar and flow list read
    # exit 1 either way: read, through their missing-trigger finding, and
    # skipped, through the msg-leaks.yml side's own missing-edited finding,
    # which also keeps the block control at exit 1; on msg-leaks.yml the
    # scalar and flow list lack edited either way). So the six controls
    # establish NOT REFUSED each, and the skip discrimination rests on the
    # msg-leaks.yml block control (shown red under a skipped-header mutant).
    for label, header, named in (
            ("a flow list with no space after on:",
             "on:[pull_request]\n",
             "on: has no space after its colon"),
            ("a bare on with no colon",
             "on\n",
             "names on without a colon"),
            ("a !!str tag on the on: key",
             "!!str on:\n" + edited,
             "is not the plain spelling on"),
            ("a quoted on: key",
             '"on":\n' + edited,
             "is not the plain spelling on"),
            ("whitespace before the on: colon",
             "on :\n" + edited,
             "is not the plain spelling on"),
            ("an explicit '?' on key",
             "? on\n: [pull_request]\n",
             "names on without a colon")):
        scan_case("35t quality.yml on: header is cannot-evaluate: " + label,
                  with_on_header(ci_fixture(common), header), msg_side, 2,
                  diagnostic=named)
        scan_case("35t msg-leaks.yml on: header is cannot-evaluate: " + label,
                  quality_side,
                  ((MSG_LEAKS_CI_SOURCE, with_on_header(scan_text, header)),),
                  2, diagnostic=named)
    scan_case("35t a plain scalar on: value on quality.yml is not refused "
              "(no pull_request: the missing-trigger finding)",
              with_on_header(ci_fixture(common), "on: push\n"), msg_side, 1,
              ("trigger",))
    scan_case("35t a one-line flow list after on: on quality.yml is not "
              "refused (no pull_request: the missing-trigger finding)",
              with_on_header(ci_fixture(common), "on: [push, workflow_dispatch]\n"),
              msg_side, 1, ("trigger",))
    scan_case("35t a block on: value on quality.yml stays read (edited there "
              "is still a trigger finding)",
              with_on(ci_fixture(common), edited), msg_side, 1, ("trigger",))
    scan_case("35t a plain scalar on: value on msg-leaks.yml is not refused "
              "(missing edited: a trigger finding)",
              quality_side,
              ((MSG_LEAKS_CI_SOURCE, with_on_header(scan_text, "on: push\n")),),
              1, ("trigger",))
    scan_case("35t a one-line flow list after on: on msg-leaks.yml is not "
              "refused (default types lack edited: a trigger finding)",
              quality_side,
              ((MSG_LEAKS_CI_SOURCE,
                with_on_header(scan_text, "on: [push, pull_request]\n")),),
              1, ("trigger",))
    scan_case("35t a block on: value with edited on msg-leaks.yml stays read "
              "(pass)", quality_side, msg_side, 0)

    # Spellings YAML also reads as the
    # top-level on key but that the trigger rule's is_on_spelling does not
    # recognize are refused by the strict top-level parser, never read: each
    # is exit 2 END TO END with the refusing layer's own diagnostic
    # (unknown-top-key, yaml-feature or text-format) and no trigger-shape
    # diagnostic, so the trigger rule's narrower recognition opens no route
    # around the gate.
    for label, header, named_code in (
            ("a double-quoted escape spelling of on",
             "\"o\\x6e\":\n" + edited, "unknown-top-key"),
            ("an anchored on: key", "&a on:\n" + edited, "yaml-feature"),
            ("a verbatim-tag on: key",
             "!<tag:yaml.org,2002:str> on:\n" + edited, "unknown-top-key"),
            ("a multi-line explicit '?' on key",
             "?\n  on\n: [pull_request]\n", "unknown-top-key"),
            ("a byte-order mark before on:",
             "\ufeffon:\n" + edited, "text-format")):
        outer = evaluate(local_msg, with_on_header(ci_fixture(common), header),
                         msg_waiver, msg_side)
        case("35v quality.yml unrecognized on: spelling refused by the outer "
             "parser: " + label, outer, 2)
        count += 1
        if not any(item.code == named_code for item in outer.diagnostics):
            failures.append("35v {}: no {} diagnostic: {!r}".format(
                label, named_code, outer.diagnostics))
        if any(item.code == "trigger-shape" for item in outer.diagnostics):
            failures.append("35v {}: refused by the trigger rule instead of "
                            "the outer parser: {!r}".format(
                                label, outer.diagnostics))

    # The indent-2 on-key refusal branches are discriminated by
    # their own diagnostics (dropping one re-routes its shape to another
    # refusal branch, so the exit code alone stayed green).
    for label, shape, named in (
            ("a !!str tag on the event key",
             "  !!str pull_request:\n    types: " + edited_flow + "\n",
             "on: key '!!str pull_request' is not a plain name"),
            ("an event key with no space after its colon",
             "  pull_request:{types: [edited]}\n",
             "on: key 'pull_request' has no space after its colon"),
            ("a quoted event key",
             '  "pull_request":\n    types: ' + edited_flow + "\n",
             "quoted on: key"),
            ("whitespace before the event colon",
             "  pull_request :\n    types: " + edited_flow + "\n",
             "on: key 'pull_request ' holds whitespace before its colon")):
        scan_case("35u quality.yml indent-2 on: key is cannot-evaluate: "
                  + label, with_on(ci_fixture(common), shape), msg_side, 2,
                  diagnostic=named)
        scan_case("35u msg-leaks.yml indent-2 on: key is cannot-evaluate: "
                  + label, quality_side,
                  ((MSG_LEAKS_CI_SOURCE, with_on(scan_text, shape)),), 2,
                  diagnostic=named)

    # A gate moved from quality.yml into
    # msg-leaks.yml is a relocation finding (the CI side is the union of both
    # files, so set parity alone would stay green while the aggregated
    # Quality gates status silently lost the gate); the scan itself and its
    # self-test are the allowed members, which 35a already holds green.
    moved = "python3 -I -B tools/check_git_option_table.py"
    scan_case("35q a gate moved from quality.yml into msg-leaks.yml is a "
              "relocation finding",
              with_on(ci_fixture(tuple(
                  item for item in common if item != moved)), labeled),
              ((MSG_LEAKS_CI_SOURCE, with_on(
                  ci_fixture((msg_selftest, msg_scan, moved), top=(),
                             heavy=False, trigger=()),
                  edited)),),
              1, ("relocation",))

    # The step-shell rule is pinned on msg-leaks.yml by its own
    # vector. ci_fixture writes shell: bash into every generated command
    # step (not its checkout step or appended extra_steps), so before this
    # vector no case removed the line on the msg-leaks.yml side, and a
    # mutant applying _step_shell_findings to quality.yml alone passed every
    # vector. The findings must be exactly the one step-shell finding naming
    # msg-leaks.yml, so an extra finding of another kind cannot satisfy this
    # vector either.
    shell_dropped = evaluate(
        local_msg, quality_side, msg_waiver,
        ((MSG_LEAKS_CI_SOURCE, with_on(
            scan_text.replace("        " + STEP_SHELL_LINE + "\n", "", 1),
            edited)),))
    case("35w a msg-leaks.yml run step without shell: bash is a finding",
         shell_dropped, 1, ("required-status",))
    count += 1
    expected_shell = [
        finding for finding in shell_dropped.findings
        if finding.kind == "required-status"
        and MSG_LEAKS_CI_SOURCE in finding.message
        and "without " + STEP_SHELL_LINE in finding.message]
    if len(shell_dropped.findings) != 1 or len(expected_shell) != 1:
        failures.append(
            "35w expected exactly one step-shell finding naming {}: "
            "{!r}".format(MSG_LEAKS_CI_SOURCE, shell_dropped.findings))

    # A ${{ }} GitHub expression
    # anywhere in the RAW run: value is cannot-evaluate (workflow-expression),
    # read before shell-comment stripping: GitHub substitutes expressions
    # into the script text before the shell runs, comments included, so a
    # substituted value carrying a newline leaves the comment. Before the
    # change the three comment shapes below each passed with exit 0.
    pr_title = "${{ github.event.pull_request.title }}"
    for label, block_lines, on_quality in (
            ("a whole-line comment in a run: block",
             ("          # " + pr_title, "          echo ok"), True),
            ("a trailing comment on a run: block line",
             ("          echo ok # " + pr_title,), True),
            ("a comment-only run: block on msg-leaks.yml",
             ("          # " + pr_title,), False)):
        expr_step = ("      - name: Expression carrier",
                     "        " + STEP_SHELL_LINE,
                     "        run: |") + block_lines
        if on_quality:
            expr_report = evaluate(
                local_msg, with_on(ci_fixture(common, expr_step), labeled),
                msg_waiver, msg_side)
            expr_source = CI_SOURCE
        else:
            expr_report = evaluate(
                local_msg, quality_side, msg_waiver,
                ((MSG_LEAKS_CI_SOURCE, with_on(
                    ci_fixture((msg_selftest, msg_scan), expr_step, top=(),
                               heavy=False, trigger=()),
                    edited)),))
            expr_source = MSG_LEAKS_CI_SOURCE
        case("35x a GitHub expression in a run: shell comment is "
             "cannot-evaluate: " + label, expr_report, 2)
        count += 1
        if not any(item.source == expr_source
                   and item.code == "workflow-expression"
                   for item in expr_report.diagnostics):
            failures.append(
                "35x {}: no workflow-expression diagnostic from {}: "
                "{!r}".format(label, expr_source, expr_report.diagnostics))
    inline_expr = evaluate(
        local_msg,
        with_on(ci_fixture(common + ("echo " + pr_title,)), labeled),
        msg_waiver, msg_side)
    case("35x control: an inline run: expression stays refused", inline_expr,
         2)
    count += 1
    if not any(item.code == "workflow-expression"
               for item in inline_expr.diagnostics):
        failures.append(
            "35x control: no workflow-expression diagnostic: {!r}".format(
                inline_expr.diagnostics))

    # A <ref:...> placeholder is
    # the OUTPUT of the masking; a workflow value is screened like any other,
    # so a placeholder spelling carrying $ is cannot-evaluate (masked-value),
    # never masked, and a quoted <ref:...> literal never collapses into the
    # masked identity of the reviewed expression it names. Before the change
    # both spellings below reconciled with exit 0 against the waiver,
    # byte-identical to the identity the reviewed "$PUSH_BEFORE" masks to,
    # while handing the gate a different byte string at runtime. The reviewed
    # allowlist identities are the one place a placeholder is still accepted
    # back (_validate_allowlist normalizes with masked_ok=True); the control
    # pins that path together with the reviewed CI spelling.
    leak_waiver = ({
        "side": "ci-only",
        "identity": "tools/check_leaks.py --base <ref:$PUSH_BEFORE>",
        "reason": "fixture baseline: the scan reads the push base in CI",
        "backlog": "T-34",
    },)
    for label, spelling in (
            ("a double-quoted placeholder literal",
             "--base \"<ref:$PUSH_BEFORE>\""),
            ("a single-quoted placeholder literal",
             "--base '<ref:$PUSH_BEFORE>'")):
        spoofed = evaluate(
            local_fixture(common),
            ci_fixture(common + (
                "python3 -I -B tools/check_leaks.py " + spelling,)),
            leak_waiver)
        case("35y a literal placeholder flag value is cannot-evaluate: "
             + label, spoofed, 2)
        count += 1
        if not any(item.code == "masked-value"
                   for item in spoofed.diagnostics):
            failures.append(
                "35y {}: no masked-value diagnostic: {!r}".format(
                    label, spoofed.diagnostics))
    case("35y control: the reviewed expression still masks and reconciles "
         "with the placeholder waiver",
         evaluate(
             local_fixture(common),
             ci_fixture(common + (
                 "python3 -I -B tools/check_leaks.py "
                 "--base \"$PUSH_BEFORE\"",)),
             leak_waiver),
         0, active={(
             "ci-only", "tools/check_leaks.py --base <ref:$PUSH_BEFORE>")})

    # The equals form
    # --flag=value runs through its own branch of normalize, which the
    # space-form 35y vectors never reach; a mutant passing masked_ok=True
    # there accepted a placeholder literal while the whole 35 series stayed
    # green. The two negatives and the reviewed-expression positive pin that
    # branch.
    for label, spelling in (
            ("a double-quoted equals-form placeholder literal",
             "--base=\"<ref:$PUSH_BEFORE>\""),
            ("a single-quoted equals-form placeholder literal",
             "--base='<ref:$PUSH_BEFORE>'")):
        spoofed = evaluate(
            local_fixture(common),
            ci_fixture(common + (
                "python3 -I -B tools/check_leaks.py " + spelling,)),
            leak_waiver)
        case("35y an equals-form literal placeholder flag value is "
             "cannot-evaluate: " + label, spoofed, 2)
        count += 1
        if not any(item.code == "masked-value"
                   for item in spoofed.diagnostics):
            failures.append(
                "35y {}: no masked-value diagnostic: {!r}".format(
                    label, spoofed.diagnostics))
    case("35y control: the reviewed expression in equals form masks and "
         "reconciles with the placeholder waiver",
         evaluate(
             local_fixture(common),
             ci_fixture(common + (
                 "python3 -I -B tools/check_leaks.py "
                 "--base=\"$PUSH_BEFORE\"",)),
             leak_waiver),
         0, active={(
             "ci-only", "tools/check_leaks.py --base <ref:$PUSH_BEFORE>")})

    # A masked identity is
    # granted only when the value's RAW workflow spelling, before shell
    # de-quoting, is byte-for-byte the reviewed double-quoted spelling. shlex
    # removes quotes and escaping backslashes, so before the change every
    # spelling below de-quoted into the reviewed $PUSH_BEFORE, collapsed into
    # the waived masked identity and reconciled with exit 0, while bash hands
    # the gate different bytes at runtime (a literal $PUSH_BEFORE for the
    # escaped and single-quoted spellings, an expansion of $PUSH_ for the
    # backslash-split name, and an expansion of $PUSH for the other split
    # ones). Each is now cannot-evaluate (masked-spelling), in space
    # and equals form; the 35y controls keep the reviewed spelling passing
    # in both forms.
    for label, spelling in (
            ("an escaped dollar", "\\$PUSH_BEFORE"),
            ("a backslash-split name", "$PUSH_\\BEFORE"),
            ("adjacent double-quoted parts", "\"$PUSH\"\"_BEFORE\""),
            ("a double-quoted part with a bare tail", "\"$PUSH\"_BEFORE"),
            ("an escaped underscore", "$PUSH\\_BEFORE"),
            ("a single-quoted dollar with a bare tail", "'$'PUSH_BEFORE"),
            ("a single-quoted spelling", "'$PUSH_BEFORE'")):
        for form, flag_arg in (("space", "--base " + spelling),
                               ("equals", "--base=" + spelling)):
            unreviewed = evaluate(
                local_fixture(common),
                ci_fixture(common + (
                    "python3 -I -B tools/check_leaks.py " + flag_arg,)),
                leak_waiver)
            case("35z an unreviewed raw spelling of a reviewed expression "
                 "is cannot-evaluate ({} form): {}".format(form, label),
                 unreviewed, 2)
            count += 1
            if not any(item.code == "masked-spelling"
                       for item in unreviewed.diagnostics):
                failures.append(
                    "35z {} ({} form): no masked-spelling diagnostic: "
                    "{!r}".format(label, form, unreviewed.diagnostics))

    # The raw-spelling screen
    # fails closed where no raw spelling reached it: normalize drops a
    # raws list whose length disagrees with the token list, and
    # _mask_value refuses a reviewed runtime value whose raw spelling is
    # None. The 35z vectors above always hand normalize a recovered raw
    # spelling, so a mutant granting the mask when raw is None (raw is
    # not None and raw != ...) kept the whole suite green; these
    # negatives pin the missing-raws and mismatched-raws refusals in
    # both flag forms, and the disagreeing-walk vector pins that
    # _raw_lexemes returns None rather than raws another tokenization
    # produced.
    # The shorter list alone
    # caught a removed length guard only through an IndexError, so a
    # longer list carrying the reviewed spelling at the index of the flag
    # now pins the guard through its assertion; the reviewed list of the
    # same length is the control that earns the mask, and an IndexError
    # is recorded as a failure instead of ending the run.
    for form, raw_tokens in (
            ("space", ["python3", "tools/check_leaks.py", "--base",
                       "$PUSH_BEFORE"]),
            ("equals", ["python3", "tools/check_leaks.py",
                        "--base=$PUSH_BEFORE"])):
        # The reviewed workflow spelling double-quotes the flag value.
        flag, equals, value = raw_tokens[-1].rpartition("=")
        reviewed = raw_tokens[:-1] + [flag + equals + "\"" + value + "\""]
        granted = normalize(raw_tokens, raws=reviewed)
        count += 1
        if (not granted.ok or granted.value
                != "tools/check_leaks.py --base <ref:" + value + ">"):
            failures.append(
                "35z normalize control ({} form): the reviewed raw "
                "spelling must earn the masked identity, got ok={} "
                "code={!r}".format(form, granted.ok, granted.code))
        for label, raws in (
                ("no raws given", None),
                ("a shorter raws list", []),
                ("a longer raws list carrying the reviewed spelling",
                 reviewed + ["--self-test"])):
            count += 1
            try:
                refused = normalize(raw_tokens, raws=raws)
            except IndexError as exc:
                failures.append(
                    "35z normalize ({} form, {}): indexed past the raws "
                    "list ({}); the length guard must drop a mismatched "
                    "list".format(form, label, exc))
                continue
            if refused.ok or refused.code != "masked-spelling":
                failures.append(
                    "35z normalize without raw evidence ({} form, {}): "
                    "expected a masked-spelling refusal, got ok={} "
                    "code={!r}".format(form, label, refused.ok,
                                       refused.code))
    count += 1
    if _raw_lexemes("--base $PUSH_BEFORE",
                    ["--base", "DIVERGENT"]) is not None:
        failures.append(
            "35z _raw_lexemes: a walk that cannot reproduce the de-quoted "
            "token list must return None, never raws from another "
            "tokenization")

    # The raw ${{ }} screen
    # reads the run: block scalar as YAML does, from its content indentation
    # (the first non-empty line) to its end (the first non-empty line below
    # that indentation), not from a fixed threshold of 8. A dedented YAML
    # comment after the block is outside the scalar (before the change it
    # was refused at any indent above 8); a comment inside the scalar is
    # script text wherever the content indentation sits; and a dedented line
    # that re-enters the step is a layout YAML rejects, refused by the outer
    # loop, never passed.
    def block_step(block_lines, indicator="|"):
        return (("      - name: Block carrier",
                 "        " + STEP_SHELL_LINE,
                 "        run: " + indicator) + block_lines)

    dedented_comment = evaluate(
        local_msg,
        with_on(ci_fixture(common, block_step(
            ("            echo ok", "          # " + pr_title))), labeled),
        msg_waiver, msg_side)
    case("36 a YAML comment dedented below the run: block content is "
         "outside the scalar (pass)", dedented_comment, 0)
    count += 1
    if any(item.code == "workflow-expression"
           for item in dedented_comment.diagnostics):
        failures.append(
            "36 dedented comment: unexpected workflow-expression "
            "diagnostic: {!r}".format(dedented_comment.diagnostics))
    for label, block_lines in (
            ("a comment at the content indentation of 12",
             ("            echo ok", "            # " + pr_title)),
            ("a comment at the content indentation of 9",
             ("         echo ok", "         # " + pr_title))):
        inside = evaluate(
            local_msg,
            with_on(ci_fixture(common, block_step(block_lines)), labeled),
            msg_waiver, msg_side)
        case("36 a comment inside the scalar carries the expression: "
             + label, inside, 2)
        count += 1
        if not any(item.code == "workflow-expression"
                   for item in inside.diagnostics):
            failures.append(
                "36 {}: no workflow-expression diagnostic: {!r}".format(
                    label, inside.diagnostics))
    reentry = evaluate(
        local_msg,
        with_on(ci_fixture(common, block_step(
            ("            echo ok", "          # a dedented comment",
             "            echo again"))), labeled),
        msg_waiver, msg_side)
    case("36 content after a dedented comment is a layout YAML rejects, "
         "refused", reentry, 2)
    count += 1
    if not any(item.code == "step-structure"
               for item in reentry.diagnostics):
        failures.append(
            "36 dedented re-entry: no step-structure diagnostic: "
            "{!r}".format(reentry.diagnostics))

    # YAML rejects a leading
    # blank line in a literal block scalar carrying more spaces than the
    # first content line (the auto-detected content indentation), so the
    # reader refuses that layout (scalar-blank-indent) instead of
    # skipping the blank and passing text YAML does not parse; before
    # the change each refused vector below passed with exit 0. A leading
    # blank at or below the content indentation, and every blank after
    # the first content line, stays inside the scalar unchanged.
    for label, indicator, blank in (
            ("a | scalar, blank one space past the content indentation",
             "|", " " * 13),
            ("a |- scalar, blank two spaces past the content "
             "indentation", "|-", " " * 14),
            ("a |+ scalar, blank far past the content indentation",
             "|+", " " * 20)):
        over = evaluate(
            local_msg,
            with_on(ci_fixture(common, block_step(
                (blank, "            echo ok"), indicator)), labeled),
            msg_waiver, msg_side)
        case("37 an over-indented leading blank in a run: block is a "
             "layout YAML rejects, refused: " + label, over, 2)
        count += 1
        if not any(item.code == "scalar-blank-indent"
                   for item in over.diagnostics):
            failures.append(
                "37 {}: no scalar-blank-indent diagnostic: {!r}".format(
                    label, over.diagnostics))
    for label, indicator, blank in (
            ("a | scalar, blank exactly at the content indentation",
             "|", " " * 12),
            ("a |- scalar, blank one space below the content "
             "indentation", "|-", " " * 11),
            ("a |+ scalar, an empty leading line", "|+", "")):
        at_or_below = evaluate(
            local_msg,
            with_on(ci_fixture(common, block_step(
                (blank, "            echo ok"), indicator)), labeled),
            msg_waiver, msg_side)
        case("37 control: a leading blank at or below the content "
             "indentation stays inside the scalar: " + label,
             at_or_below, 0)
        count += 1
        if any(item.code == "scalar-blank-indent"
               for item in at_or_below.diagnostics):
            failures.append(
                "37 control {}: unexpected scalar-blank-indent "
                "diagnostic: {!r}".format(
                    label, at_or_below.diagnostics))

    # The reader holds the
    # deepest leading blank, so the order of the leading blanks never
    # decides the outcome. Each vector below puts a blank past the content
    # indentation and a blank at column 0 ahead of the first content line,
    # one order each; before these vectors a mutant keeping only the first
    # leading blank passed the second order, and one keeping only the last
    # passed the first, each with the suite green.
    for label, blanks in (
            ("the deeper blank first", (" " * 13, "")),
            ("the deeper blank last", ("", " " * 13))):
        two_blanks = evaluate(
            local_msg,
            with_on(ci_fixture(common, block_step(
                blanks + ("            echo ok",))), labeled),
            msg_waiver, msg_side)
        case("37 two leading blanks, one past the content indentation, are "
             "refused in either order: " + label, two_blanks, 2)
        count += 1
        if not any(item.code == "scalar-blank-indent"
                   for item in two_blanks.diagnostics):
            failures.append(
                "37 two leading blanks ({}): no scalar-blank-indent "
                "diagnostic: {!r}".format(label, two_blanks.diagnostics))

    # YAML keeps a blank after
    # the first content line inside the scalar however deep it is, so the
    # reader judges leading blanks only; this control holds a later blank
    # indented past the content indentation accepted.
    later_blank = evaluate(
        local_msg,
        with_on(ci_fixture(common, block_step(
            ("            echo ok", " " * 20, "            echo again"))),
            labeled),
        msg_waiver, msg_side)
    case("37 control: a blank after the first content line, indented past "
         "the content indentation, stays inside the scalar", later_blank, 0)
    count += 1
    if any(item.code == "scalar-blank-indent"
           for item in later_blank.diagnostics):
        failures.append(
            "37 control later blank: unexpected scalar-blank-indent "
            "diagnostic: {!r}".format(later_blank.diagnostics))

    # The YAML feature screen
    # reads an anchor or alias spelling only after whitespace, a colon
    # or a hyphen, so it refuses the space-separated inline *name and
    # &name flag spellings, while the equals form bypasses it:
    # --base=*main survives extraction as a kept literal that diverges
    # (exit 1, no extraction diagnostic), and --base=&main splits on the
    # shell control character into an empty flag value, refused
    # (exit 2). The residue states each outcome; these vectors pin them.
    for label, flag_arg, wanted in (
            ("a space-separated alias spelling", "--base *main",
             "yaml-feature"),
            ("a space-separated anchor spelling", "--base &main",
             "yaml-feature"),
            ("an equals-form anchor spelling", "--base=&main",
             "runtime-value")):
        screened = evaluate(
            local_fixture(common),
            ci_fixture(common + (
                "python3 -I -B tools/check_leaks.py " + flag_arg,)),
            leak_waiver)
        case("38 an inline anchor or alias flag spelling is refused: "
             + label, screened, 2)
        count += 1
        if not any(item.code == wanted
                   for item in screened.diagnostics):
            failures.append(
                "38 {}: no {} diagnostic: {!r}".format(
                    label, wanted, screened.diagnostics))
    glob_literal = evaluate(
        local_fixture(common),
        ci_fixture(common + (
            "python3 -I -B tools/check_leaks.py --base=*main",)),
        ())
    case("38 an equals-form glob flag value stays a kept literal that "
         "diverges", glob_literal, 1, kinds=("ci-only",),
         ci_only={"tools/check_leaks.py --base *main"})
    count += 1
    if glob_literal.diagnostics:
        failures.append(
            "38 equals-form glob literal: unexpected diagnostics: "
            "{!r}".format(glob_literal.diagnostics))

    # 39 LANES: the pinned concurrency: block and the pinned heavy-job if:
    # line pass; a missing block, a heavy job without the if:, any other
    # concurrency: spelling, a concurrency: block outside quality.yml, a
    # job-level concurrency: key, a widened if: (a continuation line included)
    # and the if: on a job outside HEAVY_JOBS are each a lane finding. Without
    # the rule the pinned block was an unknown top-level key (exit 2) and every
    # if: passed, so each vector below fails on revert; each red vector names
    # its finding.
    def lane_ci(heavy_if=HEAVY_JOB_IF_LINE, light_if=None,
                top=CONCURRENCY_BLOCK, job_tail=(),
                light_commands=None, opf_id="opf-tooling-a",
                opf_commands=("python3 tools/b.py",), drop_heavy=(),
                heavy_needs=HEAVY_JOB_NEEDS_LINE, scope_job=True):
        other_heavy = sorted(
            HEAVY_JOBS - {"opf-tooling-a"} - set(drop_heavy))
        lines = ["name: Test"] + list(labeled_trigger) + list(top) + ["jobs:"]
        if scope_job:
            lines.extend(("  scope:",) + SCOPE_JOB)
        for job, commands, condition, needs_line in (
                ("secrets",
                 common + ("python3 tools/a.py",)
                 if light_commands is None else light_commands,
                 light_if, None),
                (opf_id, opf_commands, heavy_if, heavy_needs)):
            lines.extend(("  " + job + ":",
                          "    name: " + HEAVY_JOB_NAMES.get(job, "Job " + job)))
            if condition is not None:
                lines.append(condition)
            if needs_line is not None:
                lines.append(needs_line)
            lines.extend(job_tail)
            lines.extend(("    runs-on: ubuntu-latest", "    steps:",
                          "      - uses: actions/checkout@v4"))
            for number, command in enumerate(commands, 1):
                lines.extend((
                    "      - name: Gate {}".format(number),
                    "        shell: bash",
                    "        run: " + command,
                ))
        for job in other_heavy:
            lines.extend(heavy_fixture_job(job))
        lines.extend(aggregator_head + always
                     + ("    needs:",)
                     + (("      - scope",) if scope_job else ())
                     + ("      - secrets", "      - " + opf_id)
                     + tuple("      - " + job for job in other_heavy))
        lines.extend(REQUIRED_STATUS_JOB[
            REQUIRED_STATUS_JOB.index(REQUIRED_STATUS_NEEDS_SLOT) + 1:])
        return "\n".join(lines) + "\n"

    def lane_case(name, report, want_code, needle=None):
        case(name, report, want_code,
             kinds=("lane",) if needle is not None else ())
        if needle is not None and not any(
                needle in finding.message for finding in report.findings
                if finding.kind == "lane"):
            failures.append("{}: no lane finding mentions {!r}: {!r}".format(
                name, needle, report.findings))
        if needle is None and any(
                finding.kind == "lane" for finding in report.findings):
            failures.append("{}: unexpected lane finding: {!r}".format(
                name, report.findings))

    pinned_top = CONCURRENCY_BLOCK
    group_line, cancel_line = CONCURRENCY_BLOCK[1], CONCURRENCY_BLOCK[2]
    lane_case("39a the pinned concurrency: block and heavy-job if: pass",
              evaluate(multi_local, lane_ci(), ()), 0)
    # Both are required: quality.yml as it was before the lane change (no
    # block, no if: on a heavy job) is red, and so is each removal alone.
    for label, report, needles in (
            ("the concurrency: block removed",
             evaluate(multi_local, lane_ci(top=()), ()),
             ("carries no top-level concurrency: block",)),
            ("the pinned if: removed from a heavy job",
             evaluate(multi_local, lane_ci(heavy_if=None), ()),
             ("heavy job 'opf-tooling-a' of {} carries no job-level "
              "if:".format(CI_SOURCE),)),
            ("both removed, the workflow before the lane change",
             evaluate(multi_local, lane_ci(heavy_if=None, top=()), ()),
             ("carries no top-level concurrency: block",
              "carries no job-level if:"))):
        for needle in needles:
            lane_case("39b a missing lane setting is a lane finding: "
                      + label + " (" + needle + ")", report, 1, needle)
    lane_case("39c control: a whole-line comment and a blank line inside the "
              "block are dropped",
              evaluate(multi_local, lane_ci(top=(
                  pinned_top[0], "  # superseded pull request runs", "",
                  group_line, cancel_line)), ()), 0)
    for label, block in (
            ("a group keyed by the ref for every event",
             (pinned_top[0], "  group: quality-${{ github.ref }}",
              cancel_line)),
            ("a group keyed by the pull request number for every event",
             (pinned_top[0],
              "  group: quality-${{ github.event.pull_request.number }}",
              cancel_line)),
            ("the push branch of the group keyed by the ref",
             (pinned_top[0],
              group_line.replace("github.run_id", "github.ref"),
              cancel_line)),
            ("cancel-in-progress: true",
             (pinned_top[0], group_line, "  cancel-in-progress: true")),
            ("cancel-in-progress on for every event",
             (pinned_top[0], group_line,
              "  cancel-in-progress: ${{ github.event_name != '' }}")),
            ("cancel-in-progress dropped", (pinned_top[0], group_line)),
            ("an extra key", pinned_top + ("  queue: max",)),
            ("a one-line group name", ("concurrency: quality",)),
            ("a trailing comment on the group line",
             (pinned_top[0], group_line + "  # pr or run", cancel_line))):
        lane_case("39d a departing concurrency: block is a lane finding: "
                  + label,
                  evaluate(multi_local, lane_ci(top=block), ()), 1,
                  "departs from the pinned CONCURRENCY_BLOCK")
    for label, line in (
            ("the same-repository check dropped",
             "    if: github.event_name == 'push' || "
             "startsWith(github.head_ref, 'merge-train-')"),
            ("the train prefix dropped",
             HEAVY_JOB_IF_LINE.replace("'merge-train-'", "''")),
            ("an appended || true", HEAVY_JOB_IF_LINE + " || true"),
            ("always()", "    if: always()"),
            ("the line wrapped in ${{ }}",
             "    if: ${{ " + HEAVY_JOB_IF_LINE[8:] + " }}"),
            ("a trailing comment", HEAVY_JOB_IF_LINE + "  # heavy"),
            # A manual or scheduled run runs the heavy jobs only on main: the
            # ref condition dropped, widened to every branch, or moved off the
            # dispatch arm would run them on a dispatch of any other ref.
            ("the dispatch arm without its main ref condition",
             HEAVY_JOB_IF_LINE.replace(
                 " && github.ref == 'refs/heads/main'", "", 1)),
            ("the dispatch arm on every branch",
             HEAVY_JOB_IF_LINE.replace(
                 "github.ref == 'refs/heads/main'",
                 "startsWith(github.ref, 'refs/heads/')", 1)),
            ("the dispatch arm on another ref",
             HEAVY_JOB_IF_LINE.replace(
                 "'refs/heads/main'", "'refs/heads/dev'", 1)),
            ("the dispatch arm's ref condition negated",
             HEAVY_JOB_IF_LINE.replace(
                 "github.ref == 'refs/heads/main'",
                 "github.ref != 'refs/heads/main'", 1)),
            ("the ref condition bound to the schedule event alone",
             HEAVY_JOB_IF_LINE.replace(
                 "((github.event_name == 'workflow_dispatch' || "
                 "github.event_name == 'schedule') && "
                 "github.ref == 'refs/heads/main')",
                 "(github.event_name == 'workflow_dispatch' || "
                 "github.event_name == 'schedule' && "
                 "github.ref == 'refs/heads/main')", 1)),
            ("the previous line, without the dispatch arm",
             "    if: needs.scope.outputs.site_only != 'true' && "
             "(github.event_name == 'push' || "
             "(startsWith(github.head_ref, 'merge-train-') && "
             "github.event.pull_request.head.repo.full_name == "
             "github.repository))")):
        lane_case("39e a widened or respelled heavy-job if: is a lane "
                  "finding: " + label,
                  evaluate(multi_local, lane_ci(heavy_if=line), ()), 1,
                  "departs from the pinned HEAVY_JOB_IF_LINE")
    # A deeper line under the pinned if: continues its value (YAML folds it
    # into the condition), so the pinned first line with any continuation line
    # is a departure; a whole-line comment under it is not part of the value.
    for label, tail in (
            ("|| true", ("      || true",)),
            ("== false", ("      == false",)),
            ("&& false", ("      && false",)),
            ("a bare trailing operator", ("      ||",)),
            ("|| true at indent 8", ("        || true",)),
            ("|| true after a blank line", ("", "      || true")),
            ("|| true after a whole-line comment",
             ("      # widened", "      || true"))):
        lane_case("39e a continuation line under the pinned heavy-job if: is a "
                  "lane finding: " + label,
                  evaluate(multi_local, lane_ci(
                      heavy_if="\n".join((HEAVY_JOB_IF_LINE,) + tail)), ()),
                  1, "departs from the pinned HEAVY_JOB_IF_LINE")
    lane_case("39e control: a whole-line comment under the pinned heavy-job if: "
              "passes",
              evaluate(multi_local, lane_ci(
                  heavy_if=HEAVY_JOB_IF_LINE + "\n      # heavy jobs"), ()), 0)
    # The Quality gates job's if: always() is held by the REQUIRED STATUS pin,
    # which reads a continuation line under it as a departure.
    case("39e a continuation line under the Quality gates if: always() is a "
         "required-status finding",
         evaluate(multi_local, lane_ci().replace(
             "\n".join(always) + "\n",
             "\n".join(always) + "\n      && false\n", 1), ()),
         1, kinds=("required-status",))
    lane_case("39f the pinned if: on a job outside HEAVY_JOBS is a lane "
              "finding",
              evaluate(multi_local, lane_ci(light_if=HEAVY_JOB_IF_LINE), ()),
              1, "job 'secrets' of {} carries a job-level if:".format(
                  CI_SOURCE))
    lane_case("39g a job-level concurrency: key is a lane finding",
              evaluate(multi_local, lane_ci(
                  job_tail=("    concurrency: lane",)), ()),
              1, "carries a job-level concurrency: key")
    concurrent_scan = with_on(scan_text, edited).replace(
        "jobs:\n", "\n".join(pinned_top) + "\njobs:\n", 1)
    lane_case("39h the pinned concurrency: block in msg-leaks.yml is a lane "
              "finding",
              evaluate(local_msg, quality_side, msg_waiver,
                       ((MSG_LEAKS_CI_SOURCE, concurrent_scan),)),
              1, "{} carries a top-level concurrency: block".format(
                  MSG_LEAKS_CI_SOURCE))
    conditional_scan = with_on(scan_text, edited).replace(
        "    runs-on:", HEAVY_JOB_IF_LINE + "\n    runs-on:", 1)
    lane_case("39i the pinned if: in msg-leaks.yml is a lane finding",
              evaluate(local_msg, quality_side, msg_waiver,
                       ((MSG_LEAKS_CI_SOURCE, conditional_scan),)),
              1, "job 'quality' of {} carries a job-level if:".format(
                  MSG_LEAKS_CI_SOURCE))

    # 39k SITE FAST LANE WIRING: the pinned heavy-job if: reads
    # needs.scope.outputs.site_only, which is empty unless the job carries
    # needs: scope and the scope job exists, so a missing edge or a missing
    # scope job disables the fast lane silently and each is a lane finding.
    # Before these rules both fixtures passed, so each vector fails on revert.
    lane_case("39k a heavy job without needs: scope is a lane finding",
              evaluate(multi_local, lane_ci(heavy_needs=None), ()), 1,
              "does not carry needs: scope")
    lane_case("39k a heavy job whose needs: names another job is a lane "
              "finding",
              evaluate(multi_local, lane_ci(
                  heavy_needs="    needs: secrets"), ()), 1,
              "does not carry needs: scope")
    lane_case("39k the scope job absent while heavy jobs read its output is "
              "a lane finding",
              evaluate(multi_local, lane_ci(scope_job=False), ()), 1,
              "is missing from")
    lane_case("39k control: the scope job present with needs: scope on every "
              "heavy job passes",
              evaluate(multi_local, lane_ci(), ()), 0)

    # 39m SCOPE JOB PIN: the scope job is pinned line for line (SCOPE_JOB), so a
    # departure in its outputs:, env: or steps (the lines that choose which copy of
    # the scope tool decides the fast lane and which inputs it reads) is a lane
    # finding. Each red fixture passes without the pin, so each vector fails on
    # revert; the 39k control above is the green control.
    for label, old, new in (
            ("a hardwired site_only output",
             "      site_only: ${{ steps.decide.outputs.site_only }}\n",
             "      site_only: 'true'\n"),
            ("the decision run from the checkout's own copy",
             '            python3 -I -B "${RUNNER_TEMP}/'
             'ci_site_scope_base.py" --ci-decide\n',
             "            python3 -I -B tools/ci_site_scope.py "
             "--ci-decide\n"),
            ("a dropped HEAD_REF env line",
             "          HEAD_REF: ${{ github.head_ref }}\n",
             ""),
            ("a dropped HEAD_SHA env line",
             "          HEAD_SHA: ${{ github.event.pull_request.head.sha }}\n",
             ""),
            ("a dropped fallback write",
             '            echo "site_only=false" >> "${GITHUB_OUTPUT}"\n',
             ""),
            ("an added step before the decision",
             "      - name: Site fast-lane scope decision\n",
             "      - name: Extra gate\n        shell: bash\n"
             "        run: python3 tools/a.py\n"
             "      - name: Site fast-lane scope decision\n"),
            # The push dedupe lines (PUSH_DEDUPE_STEP), each held by the same pin.
            ("a hardwired proven output",
             "      proven: ${{ steps.dedupe.outputs.proven }}\n",
             "      proven: 'true'\n"),
            ("a widened job permission",
             "      actions: read\n", "      actions: write\n"),
            ("an added job permission",
             "      contents: read\n",
             "      contents: read\n      pull-requests: read\n"),
            ("the dedupe push-event condition widened to pull_request",
             '          if [ "${EVENT_NAME:-}" = "push" ]; then\n',
             '          if [ "${EVENT_NAME:-}" = "pull_request" ]; then\n')):
        mutated_ci = lane_ci().replace(old, new, 1)
        count += 1
        if mutated_ci == lane_ci():
            failures.append(
                "39m mutation did not apply: " + label)
        lane_case("39m a scope job departing from the pinned SCOPE_JOB is a "
                  "lane finding: " + label,
                  evaluate(multi_local, mutated_ci, ()), 1,
                  "departs from the pinned scope job")

    # 39m STEP ORDER: the decision step is pinned right after setup-python, before
    # the probe and the scope self-test, the steps that run the checkout's own code. A pure
    # reorder keeps every pinned line present, so only the line-for-line order pin catches it;
    # the vector fails on revert to any set-based or per-step comparison.
    scope_block = "\n".join(("  scope:",) + SCOPE_JOB) + "\n"
    decide_at = SCOPE_JOB.index("      - name: Site fast-lane scope decision")
    dedupe_at = SCOPE_JOB.index(PUSH_DEDUPE_STEP[0])
    tail_at = dedupe_at + len(PUSH_DEDUPE_STEP)
    probe_at = SCOPE_JOB.index(
        "      - name: Child exit status observable (after the scope decision)")
    reordered_block = "\n".join(
        ("  scope:",) + SCOPE_JOB[:decide_at] + SCOPE_JOB[probe_at:]
        + SCOPE_JOB[decide_at:probe_at]) + "\n"
    reordered_ci = lane_ci().replace(scope_block, reordered_block, 1)
    count += 1
    if reordered_ci == lane_ci():
        failures.append("39m mutation did not apply: the probe and self-test reordered "
                        "ahead of the decision")
    lane_case("39m a scope job departing from the pinned SCOPE_JOB is a lane finding: "
              "the probe and self-test reordered ahead of the decision",
              evaluate(multi_local, reordered_ci, ()), 1,
              "departs from the pinned scope job")
    # 39m DEDUPE READ: the base-copy extraction and the tree read lines are
    # admitted only as PUSH_DEDUPE_SHOW_LINE and PUSH_DEDUPE_MATCH_LINE spell them,
    # so a departing line is outside the parity grammar (cannot evaluate, exit 2),
    # never a pass. What each row discriminates, observed by running this
    # self-test against a changed checker: a whole revert of the admission (the
    # exact lines removed from SCOPE_DECIDE_RUN_LINES) fails the green control
    # 39a, since the pinned lines themselves become cannot-evaluate; a looser
    # admission (any line that starts as the pinned read does, the prefix up to
    # its first --train-base) fails each row below, since the departing line
    # would be admitted and the run parity-clean but for the pin.
    read_prefix = PUSH_DEDUPE_MATCH_LINE.split(" --train-base", 1)[0]
    for label, old, new in (
            ("one heavy job name dropped from the tree read",
             ' --require-job-success "{}"'.format(PUSH_DEDUPE_JOB_NAMES[-1]), ""),
            ("the tree read's job requirements all dropped",
             "".join(' --require-job-success "{}"'.format(name)
                     for name in PUSH_DEDUPE_JOB_NAMES), ""),
            ("the tree read's --train-base main dropped",
             read_prefix + " --train-base main", read_prefix),
            ("the tree read's --api-host github.com dropped",
             " --train-base main --api-host github.com", " --train-base main")):
        mutated_ci = lane_ci().replace(old, new, 1)
        count += 1
        if mutated_ci == lane_ci():
            failures.append("39m mutation did not apply: " + label)
        diagnostic_case("39m a departing push dedupe tree read is cannot-evaluate: "
                        + label,
                        evaluate(multi_local, mutated_ci, ()),
                        "unclassified-command")
    # 39m DEDUPE LINES OUTSIDE THE SCOPE JOB: the exact pinned read placed in a
    # job other than scope is judged by the generic grammar (cannot evaluate);
    # with the admission not bound to the scope job of quality.yml it would be
    # admitted silently, so the row fails on revert of that binding.
    moved_read = lane_ci().replace(
        "        run: python3 tools/b.py\n",
        "        run: |\n          python3 tools/b.py\n          "
        + PUSH_DEDUPE_MATCH_LINE + "\n", 1)
    count += 1
    if moved_read == lane_ci():
        failures.append("39m mutation did not apply: the tree read in a heavy job")
    diagnostic_case("39m the exact push dedupe tree read outside the scope job is "
                    "cannot-evaluate",
                    evaluate(multi_local, moved_read, ()),
                    "unclassified-command")

    # 39m DEDUPE ORDER: the dedupe step is pinned right after the checkout, before
    # setup-python, the decision, the probe and the scope self-test (the last two
    # run the checkout's own code). Moving it after the decision, or back after
    # those steps (its original place), keeps every pinned line, so only the
    # line-for-line order pin catches either.
    for label, block in (
            ("the dedupe step moved after the decision",
             ("  scope:",) + SCOPE_JOB[:dedupe_at] + SCOPE_JOB[tail_at:probe_at]
             + SCOPE_JOB[dedupe_at:tail_at] + SCOPE_JOB[probe_at:]),
            ("the dedupe step moved after the steps that run the checkout's code",
             ("  scope:",) + SCOPE_JOB[:dedupe_at] + SCOPE_JOB[tail_at:]
             + SCOPE_JOB[dedupe_at:tail_at])):
        moved_ci = lane_ci().replace(scope_block, "\n".join(block) + "\n", 1)
        count += 1
        if moved_ci == lane_ci():
            failures.append("39m mutation did not apply: " + label)
        lane_case("39m a scope job departing from the pinned SCOPE_JOB is a lane "
                  "finding: " + label,
                  evaluate(multi_local, moved_ci, ()), 1,
                  "departs from the pinned scope job")

    # 39q MATRIX LEGS AND HEAVY NAMES: the push dedupe names exactly the
    # byte-canon-matrix legs of BYTE_CANON_MATRIX_OS, so that job must carry the
    # pinned strategy: block (a missing block included) and runs-on: ${{ matrix.os }};
    # an added leg would otherwise be skipped on a proven push without proof, and a
    # fixed runs-on would run both named legs on one platform. Each heavy job must
    # carry its HEAVY_JOB_NAMES name, the names the read requires. lane_ci() itself,
    # which carries the pinned block, line and names, is the green control (39a).
    # Each red fixture passes without its rule (the original rule read a strategy:
    # only when one was present, and read neither runs-on: nor the names), so each
    # red vector fails on revert.
    strategy_text = "\n".join(BYTE_CANON_MATRIX_STRATEGY) + "\n"
    for label, old, new, needle in (
            ("39q an added matrix leg is a lane finding",
             BYTE_CANON_MATRIX_STRATEGY[3],
             "        os: [ubuntu-latest, macos-latest, windows-latest]",
             "BYTE_CANON_MATRIX_STRATEGY"),
            ("39q an included matrix leg is a lane finding",
             strategy_text,
             strategy_text + "        include:\n          - os: windows-latest\n",
             "BYTE_CANON_MATRIX_STRATEGY"),
            ("39q a removed strategy: block is a lane finding",
             strategy_text, "", "BYTE_CANON_MATRIX_STRATEGY"),
            ("39q a fixed runs-on: on the matrix job is a lane finding",
             BYTE_CANON_MATRIX_RUNS_ON + "\n", "    runs-on: ubuntu-latest\n",
             "runs-on:"),
            ("39q a renamed heavy job is a lane finding",
             "    name: " + HEAVY_JOB_NAMES["git-fixture-env-core"] + "\n",
             "    name: Renamed core suite\n", "HEAVY_JOB_NAMES"),
            ("39q a renamed matrix job is a lane finding",
             "    name: " + HEAVY_JOB_NAMES[BYTE_CANON_MATRIX_JOB] + "\n",
             "    name: Byte canon (${{ matrix.os }})\n", "HEAVY_JOB_NAMES")):
        matrix_ci = lane_ci().replace(old, new, 1)
        count += 1
        if matrix_ci == lane_ci():
            failures.append("39q mutation did not apply: " + label)
        lane_case(label, evaluate(multi_local, matrix_ci, ()), 1, needle)

    # 39j HEAVY PRESENCE and HEAVY COMMANDS: every HEAVY_JOBS job must be
    # present in quality.yml, and a HEAVY_COMMANDS member may run only in a
    # job whose if: is exactly the pinned line. Before the change a heavy job
    # removed, one renamed with its needs: entry updated and its if: dropped,
    # and a heavy command relocated into an unconditioned job each passed
    # with exit 0, so each red vector below fails on revert.
    heavy_member = "python3 -I -B opf/tools/opf.py --self-test"
    lane_case("39j control: a heavy member in a heavy job carrying the "
              "pinned if: passes",
              evaluate(local_fixture(common + (
                  "python3 tools/a.py", "python3 tools/b.py", heavy_member)),
                  lane_ci(opf_commands=("python3 tools/b.py", heavy_member)),
                  ()), 0)
    lane_case("39j a removed heavy job is a lane finding",
              evaluate(multi_local,
                       lane_ci(drop_heavy=("byte-canon-matrix",)), ()),
              1, "heavy job 'byte-canon-matrix' is missing")
    # The core suite's host-patch job and each config lane's shard jobs are
    # heavy jobs of their own (they run as parallel jobs): removing any one of
    # them is a lane finding. The first and last shard job of each lane are
    # written out here, not read from SHARD_JOBS, so a revert of HEAVY_JOBS to
    # the one job per lane turns these rows red (each fixture then passes).
    for lane_job in ("git-fixture-env-core-host-patch",
                     "git-fixture-env-config-combined-shard-1-host-patch",
                     "git-fixture-env-config-combined-shard-12-host-patch",
                     "git-fixture-env-config-malformed-shard-1-host-patch",
                     "git-fixture-env-config-malformed-shard-12-host-patch",
                     "git-fixture-env-config-system-shard-1-host-patch",
                     "git-fixture-env-config-system-shard-19-host-patch"):
        lane_case("39j a removed git-fixture-env host-patch job is a lane "
                  "finding: " + lane_job,
                  evaluate(multi_local, lane_ci(drop_heavy=(lane_job,)), ()),
                  1, "heavy job {!r} is missing".format(lane_job))
    renamed = evaluate(
        local_fixture(common + ("python3 tools/a.py", heavy_member)),
        lane_ci(opf_id="opf-renamed", heavy_if=None,
                opf_commands=(heavy_member,)), ())
    lane_case("39j a renamed heavy job (needs: updated, if: removed) is a "
              "missing-heavy-job lane finding",
              renamed, 1, "heavy job 'opf-tooling-a' is missing")
    lane_case("39j the renamed job's heavy member runs without the pinned "
              "if: and is a lane finding",
              renamed, 1,
              "job 'opf-renamed' of {} runs heavy member(s) "
              "opf/tools/opf.py --self-test without the pinned".format(
                  CI_SOURCE))
    lane_case("39j a heavy member relocated into an unconditioned job is a "
              "lane finding",
              evaluate(local_fixture(common + (
                  "python3 tools/a.py", "python3 tools/b.py", heavy_member)),
                  lane_ci(light_commands=common + (
                      "python3 tools/a.py", heavy_member)), ()),
              1, "job 'secrets' of {} runs heavy member(s)".format(CI_SOURCE))
    # The core git-fixture-env suite runs in CI in its host-patch job and in
    # the '3.14' canary job: it stays a heavy command, so a copy put into an
    # unconditioned job is a lane finding, and in a job carrying the pinned
    # if: it passes. The suite name is written out here, not read from
    # HEAVY_COMMANDS, so a revert of that set cannot empty these vectors. The
    # config suites run in CI only as shard lines (41s below).
    for suite in ("git-fixture-env-core",):
        suite_member = ("python3 -I -B tools/check_selftest_execution.py "
                        "--suite " + suite)
        suite_local = local_fixture(common + (
            "python3 tools/a.py", "python3 tools/b.py", suite_member))
        lane_case("39j control: a git-fixture-env suite in a heavy job "
                  "carrying the pinned if: passes: " + suite,
                  evaluate(suite_local, lane_ci(opf_commands=(
                      "python3 tools/b.py", suite_member)), ()), 0)
        lane_case("39j a git-fixture-env suite in an unconditioned job is a "
                  "lane finding: " + suite,
                  evaluate(suite_local, lane_ci(light_commands=common + (
                      "python3 tools/a.py", suite_member)), ()),
                  1, "job 'secrets' of {} runs heavy member(s) "
                  "tools/check_selftest_execution.py --suite {}".format(
                      CI_SOURCE, suite))
    # The jobs the reduction removed are no longer heavy: each id put back
    # with the pinned if: is a lane finding, so a '3.14' copy of the OPF
    # tooling shards or of a git-fixture-env config lane cannot return under
    # its former id without a reviewed change to HEAVY_JOBS. With HEAVY_JOBS
    # reverted to hold these ids, each fixture declares the id twice (the
    # renamed job and lane_ci's own heavy job), so each row stays red through
    # the duplicate-job cannot-evaluate (exit 2) rather than passing.
    # The config lanes' single host-patch jobs, replaced by their shard jobs,
    # are removed the same way, and so are a shard job past a lane's count and
    # a shard job id respelled with a leading zero.
    for removed_job in ("opf", "opf-adopt", "opf-init",
                        "git-fixture-env-config-combined",
                        "git-fixture-env-config-malformed",
                        "git-fixture-env-config-system",
                        "git-fixture-env-config-combined-host-patch",
                        "git-fixture-env-config-malformed-host-patch",
                        "git-fixture-env-config-system-host-patch",
                        "git-fixture-env-config-system-shard-20-host-patch",
                        "git-fixture-env-config-combined-shard-01-host-patch"):
        lane_case("39j a removed heavy job id carrying the pinned if: is a "
                  "lane finding: " + removed_job,
                  evaluate(multi_local, lane_ci(
                      light_if=HEAVY_JOB_IF_LINE).replace(
                          "  secrets:\n", "  " + removed_job + ":\n", 1).replace(
                          "      - secrets\n", "      - " + removed_job + "\n", 1),
                      ()),
                  1, "job {!r} of {} carries a job-level if:".format(
                      removed_job, CI_SOURCE))

    # 41s SHARDS: a sharded config suite runs on both sides as its N shard
    # lines, K = 1..N of the registered N, and never as its plain line; in CI
    # each is a heavy command (module docstring, SHARDS). The complete set on
    # both sides passes; on either side a missing, extra or respelled shard
    # line, a set of another N and the plain line are each a shard-set
    # finding, and so are a local shard line run twice and a CI shard set
    # with no local shard line; a shard line in an unconditioned job is a
    # lane finding. The suites and counts are written out here, not read from
    # SHARDED_SUITES, so a changed count turns the control rows red.
    def shard_case(name, report, want_code, needle):
        case(name, report, want_code, kinds=("shard-set",))
        if not any(needle in finding.message for finding in report.findings
                   if finding.kind == "shard-set"):
            failures.append("{}: no shard-set finding mentions {!r}: {!r}".format(
                name, needle, report.findings))

    for suite, shards in (("git-fixture-env-config-combined", 12),
                          ("git-fixture-env-config-malformed", 12),
                          ("git-fixture-env-config-system", 19)):
        plain = "python3 -I -B tools/check_selftest_execution.py --suite " + suite
        lines = tuple("{} --shard {}/{}".format(plain, k, shards)
                      for k in range(1, shards + 1))
        local_base = common + ("python3 tools/a.py", "python3 tools/b.py")
        shard_local = local_fixture(local_base + lines)
        shard_ci = lane_ci(opf_commands=("python3 tools/b.py",) + lines)
        lane_case("41s control: the complete shard set run locally and in a "
                  "heavy job passes: " + suite,
                  evaluate(shard_local, shard_ci, ()), 0)
        shard_case("41s a local shard line missing is a shard-set finding: " + suite,
                   evaluate(local_fixture(local_base + lines[:2] + lines[3:]),
                            shard_ci, ()),
                   1, "the local runner runs no line for shard(s) 3 of {}".format(shards))
        shard_case("41s the plain line run locally beside the shard set is a "
                   "shard-set finding: " + suite,
                   evaluate(local_fixture(local_base + lines + (plain,)), shard_ci, ()),
                   1, "the local runner runs the whole sharded suite on one line")
        shard_case("41s a local shard line run twice is a shard-set finding: " + suite,
                   evaluate(local_fixture(local_base + lines + (lines[4],)), shard_ci, ()),
                   1, "the local runner runs it on 2 lines")
        shard_case("41s a local extra shard line is a shard-set finding: " + suite,
                   evaluate(local_fixture(local_base + lines + (
                       "{} --shard {}/{}".format(plain, shards + 1, shards + 1),)),
                       shard_ci, ()),
                   1, "the local runner runs a --shard line of {} outside shards "
                   "1..{}".format(suite, shards))
        shard_case("41s a local shard set of another count is a shard-set finding: " + suite,
                   evaluate(local_fixture(local_base + tuple(
                       "{} --shard {}/{}".format(plain, k, shards - 1)
                       for k in range(1, shards))), shard_ci, ()),
                   1, "the local runner runs no line for shard(s) {} of {}".format(
                       ", ".join(str(k) for k in range(1, shards + 1)), shards))
        # The rows above of another count change K and N together (K = 1..N - 1 of
        # N - 1). These keep every K of 1..N and change only N, so each line's K is in
        # range and only its N puts it outside the registered set.
        other_n = tuple("{} --shard {}/{}".format(plain, k, shards + 1)
                        for k in range(1, shards + 1))
        shard_case("41s a local set of every K in 1..N over another N is a shard-set "
                   "finding: " + suite,
                   evaluate(local_fixture(local_base + other_n), shard_ci, ()),
                   1, "the local runner runs a --shard line of {} outside shards 1..{} "
                   "of its registered count {}".format(suite, shards, shards))
        shard_case("41s a CI set of every K in 1..N over another N is a shard-set "
                   "finding: " + suite,
                   evaluate(shard_local, lane_ci(
                       opf_commands=("python3 tools/b.py",) + other_n), ()),
                   1, "CI runs a --shard line of {} outside shards 1..{} of its "
                   "registered count {}".format(suite, shards, shards))
        lane_case("41s a shard line in an unconditioned job is a lane "
                  "finding: " + suite,
                  evaluate(shard_local, lane_ci(
                      light_commands=common + ("python3 tools/a.py", lines[0]),
                      opf_commands=("python3 tools/b.py",) + lines[1:]), ()),
                  1, "job 'secrets' of {} runs heavy member(s) "
                  "tools/check_selftest_execution.py --suite {} --shard 1/{}".format(
                      CI_SOURCE, suite, shards))
        shard_case("41s a missing shard line is a shard-set finding: " + suite,
                   evaluate(shard_local, lane_ci(
                       opf_commands=("python3 tools/b.py",) + lines[:2] + lines[3:]), ()),
                   1, "CI runs no line for shard(s) 3 of {}".format(shards))
        shard_case("41s an extra shard line is a shard-set finding: " + suite,
                   evaluate(shard_local, lane_ci(
                       opf_commands=("python3 tools/b.py",) + lines
                       + ("{} --shard {}/{}".format(plain, shards + 1, shards + 1),)), ()),
                   1, "CI runs a --shard line of {} outside shards 1..{} of its "
                   "registered count {}".format(suite, shards, shards))
        shard_case("41s a respelled shard line is a shard-set finding: " + suite,
                   evaluate(shard_local, lane_ci(
                       opf_commands=("python3 tools/b.py",) + lines[:2]
                       + ("{} --shard 03/{}".format(plain, shards),) + lines[3:]), ()),
                   1, "CI runs no line for shard(s) 3 of {}".format(shards))
        shard_case("41s a shard set of another count is a shard-set finding: " + suite,
                   evaluate(shard_local, lane_ci(
                       opf_commands=("python3 tools/b.py",) + tuple(
                           "{} --shard {}/{}".format(plain, k, shards - 1)
                           for k in range(1, shards))), ()),
                   1, "CI runs no line for shard(s) {} of {}".format(
                       ", ".join(str(k) for k in range(1, shards + 1)), shards))
        shard_case("41s the plain line run in CI beside the shard set is a "
                   "shard-set finding: " + suite,
                   evaluate(shard_local, lane_ci(
                       opf_commands=("python3 tools/b.py", plain) + lines), ()),
                   1, "CI runs the whole sharded suite on one line")
        shard_case("41s a CI shard set with no local shard line is a shard-set "
                   "finding: " + suite,
                   evaluate(local_fixture(local_base), shard_ci, ()),
                   1, "the local runner runs no line for shard(s) {} of {}".format(
                       ", ".join(str(k) for k in range(1, shards + 1)), shards))
        shard_case("41s a local shard set with no CI shard line is a shard-set "
                   "finding: " + suite,
                   evaluate(shard_local, lane_ci(), ()),
                   1, "CI runs no line for shard(s) {} of {}".format(
                       ", ".join(str(k) for k in range(1, shards + 1)), shards))
    # The shard counts this gate holds are the ones the execution gate
    # registers: tools/check_selftest_execution.py's top-level SHARD_COUNTS,
    # read with ast from the live file and never run.
    # It is source, not runner text (it carries non-ASCII bytes the runner
    # reader refuses), so it is read as vector 29 reads source: bytes, decoded.
    count += 1
    try:
        import ast
        gate_source = (ROOT / "tools" / "check_selftest_execution.py").read_bytes().decode(
            "utf-8")
        registered = [ast.literal_eval(node.value) for node in ast.parse(gate_source).body
                      if isinstance(node, ast.Assign)
                      and [getattr(target, "id", None) for target in node.targets]
                      == ["SHARD_COUNTS"]]
    except (OSError, UnicodeDecodeError, SyntaxError, ValueError, RecursionError,
            MemoryError) as exc:
        registered = [exc]
    if registered != [SHARDED_SUITES]:
        failures.append("41s SHARDED_SUITES {!r} differs from the SHARD_COUNTS of "
                        "tools/check_selftest_execution.py: {!r}".format(
                            SHARDED_SUITES, registered))
    # The Quality gates job's HEAVY_RESULTS line reads every heavy job's
    # result exactly once, a shard job's among them, and no other job's.
    count += 1
    heavy_line = [line for line in REQUIRED_STATUS_JOB
                  if line.lstrip().startswith("HEAVY_RESULTS:")]
    read_jobs = re.findall(r"needs\.([A-Za-z0-9_-]+)\.result", "".join(heavy_line))
    if (len(heavy_line) != 1 or sorted(read_jobs) != sorted(HEAVY_JOBS)
            or len(read_jobs) != len(set(read_jobs))):
        failures.append("41s HEAVY_RESULTS reads {!r}, not each of HEAVY_JOBS {!r} "
                        "once".format(read_jobs, sorted(HEAVY_JOBS)))
    # 39k the Quality gates exemption is the quality.yml job's alone: the
    # same job name in another workflow exempts nothing, so an if: on the
    # scan job stays a lane finding whatever the job is named. Before the
    # change the name alone exempted the job and this fixture passed.
    named_scan = with_on(scan_text, edited).replace(
        "  quality:\n", "  quality:\n    name: Quality gates\n", 1).replace(
        "    runs-on:", HEAVY_JOB_IF_LINE + "\n    runs-on:", 1)
    lane_case("39k an if: on a job named Quality gates outside quality.yml "
              "is a lane finding",
              evaluate(local_msg, quality_side, msg_waiver,
                       ((MSG_LEAKS_CI_SOURCE, named_scan),)),
              1, "job 'quality' of {} carries a job-level if:".format(
                  MSG_LEAKS_CI_SOURCE))

    # 40 OPF GROUPS: the local runner runs the OPF tooling self-test as its
    # named groups, and CI runs the whole self-test once, in a heavy job, and
    # no group. Each opf.py --self-test-group command stays a heavy command, so
    # a group step moved into an unconditioned job is a lane finding. The
    # group names are written out here, not read from HEAVY_COMMANDS, so a
    # revert of that set cannot empty these vectors.
    for name in ("core", "adopt", "watchdog"):
        group_member = "python3 -I -B " + OPF_GROUP_COMMAND + name
        lane_case("40 an opf.py group step moved into an unconditioned job "
                  "is a lane finding: " + name,
                  evaluate(local_fixture(common + (
                      "python3 tools/a.py", "python3 tools/b.py",
                      group_member)),
                      lane_ci(light_commands=common + (
                          "python3 tools/a.py", group_member)), ()),
                  1, "job 'secrets' of {} runs heavy member(s)".format(
                      CI_SOURCE))
    # Every group of SELF_TEST_GROUPS, read from the live opf/tools/opf.py
    # with ast, runs as its --self-test-group command on exactly one line of
    # the live runner and on no line of the live quality.yml, HEAVY_COMMANDS
    # holds it, and the whole self-test runs on exactly one line of the live
    # quality.yml, inside a HEAVY_JOBS job; no other group command is wired.
    # Before the change each group had to run on exactly one quality.yml
    # line, so a group step put back there passed and a group missing from
    # quality.yml failed, and the whole self-test was not held at all; each
    # flip below drops, adds, repeats or moves one command and must be named.
    count += 1
    try:
        opf_groups = _opf_group_names(OPF_TOOL.read_bytes().decode("utf-8"))
    except (OSError, SyntaxError, TypeError, ValueError) as exc:
        opf_groups = None
        failures.append("40 cannot read SELF_TEST_GROUPS from {}: {!r}".format(
            OPF_TOOL, exc))
    if opf_groups is not None:
        group_sides = []
        live_ci_text = None
        ci_jobs = {}
        for path, source, extract, jobs in (
                (LOCAL_PATH, LOCAL_SOURCE, extract_local, None),
                (CI_PATH, CI_SOURCE, extract_ci, ci_jobs)):
            text, diagnostic = read_runner_text(path, source)
            if diagnostic is not None:
                failures.append("40 cannot read {}: {!r}".format(source, diagnostic))
                group_sides.append({})
            else:
                if source == CI_SOURCE:
                    live_ci_text = text
                group_sides.append(_opf_group_lines(text, extract(text), jobs))
        live = _opf_group_wiring_faults(opf_groups, *group_sides, ci_jobs=ci_jobs)
        if live:
            failures.append("40 the opf.py self-test is not wired: "
                            + "; ".join(live))
        local_lines, ci_lines = group_sides
        first = OPF_GROUP_COMMAND + (opf_groups[0] if opf_groups else "core")
        whole_lines = ci_lines.get(OPF_WHOLE_COMMAND, [])
        flips = (
            ("a group removed from the local runner",
             (opf_groups, {key: value for key, value in local_lines.items() if key != first},
              ci_lines), {},
             LOCAL_SOURCE + " runs no " + first),
            ("a group step put back into quality.yml",
             (opf_groups, local_lines, {**ci_lines, first: [0]}), {},
             CI_SOURCE + " runs {} on 1 line(s)".format(first)),
            ("a group removed from HEAVY_COMMANDS",
             (opf_groups, local_lines, ci_lines, HEAVY_COMMANDS - {first}), {},
             "HEAVY_COMMANDS lacks " + first),
            ("the whole self-test removed from HEAVY_COMMANDS",
             (opf_groups, local_lines, ci_lines, HEAVY_COMMANDS - {OPF_WHOLE_COMMAND}), {},
             "HEAVY_COMMANDS lacks " + OPF_WHOLE_COMMAND),
            ("a group opf.py adds with no line",
             (opf_groups + ("synthetic",), local_lines, ci_lines), {},
             LOCAL_SOURCE + " runs no " + OPF_GROUP_COMMAND + "synthetic"),
            ("a group opf.py drops while its line stays",
             (opf_groups[1:], local_lines, ci_lines), {},
             "runs {}, a group opf.py does not name".format(first)),
            ("a group run on a second line of the local runner",
             (opf_groups, {**local_lines, first: local_lines.get(first, []) + [0]},
              ci_lines), {},
             LOCAL_SOURCE + " runs {} on {} lines".format(
                 first, len(local_lines.get(first, [])) + 1)),
            ("an opf.py line that does not read back",
             (opf_groups, {**local_lines, None: [0]}, ci_lines), {},
             LOCAL_SOURCE + " line(s) 0 run opf/tools/opf.py in a form"),
            ("the whole self-test removed from quality.yml",
             (opf_groups, local_lines,
              {key: value for key, value in ci_lines.items() if key != OPF_WHOLE_COMMAND}),
             {}, CI_SOURCE + " runs no " + OPF_WHOLE_COMMAND),
            ("the whole self-test on a second line of quality.yml",
             (opf_groups, local_lines, {**ci_lines, OPF_WHOLE_COMMAND: whole_lines + [0]}),
             {}, CI_SOURCE + " runs {} on {} lines".format(
                 OPF_WHOLE_COMMAND, len(whole_lines) + 1)),
            ("the whole self-test in a job outside HEAVY_JOBS",
             (opf_groups, local_lines, ci_lines),
             {"ci_jobs": {number: "registry" for number in whole_lines}},
             "in job 'registry', not a HEAVY_JOBS job"),
            ("no group at all", ((), local_lines, ci_lines), {},
             "opf.py names no self-test group"))
        for label, args, options, want in flips:
            count += 1
            options = dict({"ci_jobs": ci_jobs}, **options)
            if not any(want in fault for fault in _opf_group_wiring_faults(*args, **options)):
                failures.append("40 {} not named".format(label))
        # The live quality.yml edited in memory and read back through the
        # extractor, the line reader and the job placement, not a hand-built
        # map: a --self-test-group step put back into the OPF tooling job, the
        # whole self-test moved from the host-patch job into the registry job,
        # and the whole self-test run a second time in the heavy OPF tooling
        # job are each a wiring fault.
        homes = "        run: python3 -I -B opf/tools/check_opf_homes.py --self-test\n"
        whole_run = "        run: python3 -I -B " + OPF_WHOLE_COMMAND + "\n"
        host_step = ("      - name: OPF tooling self-test (host patch)\n"
                     "        shell: bash\n" + whole_run)
        parity_step = "        run: python3 -I -B tools/check_ci_parity.py --self-test\n"
        for label, edits, want in (
                ("a group step put back into the live quality.yml",
                 ((homes, homes + "\n      - name: OPF tooling self-test (core group)\n"
                   "        shell: bash\n        run: python3 -I -B " + first + "\n"),),
                 CI_SOURCE + " runs {} on 1 line(s)".format(first)),
                ("the whole self-test moved into the live registry job",
                 ((host_step, ""),
                  (parity_step, parity_step + "\n      - name: Moved\n        shell: bash\n"
                   + whole_run)),
                 "in job 'registry', not a HEAVY_JOBS job"),
                ("the whole self-test added to the live OPF tooling job",
                 ((homes, homes + "\n      - name: Twice\n        shell: bash\n" + whole_run),),
                 CI_SOURCE + " runs {} on 2 lines".format(OPF_WHOLE_COMMAND))):
            count += 1
            if live_ci_text is None:
                failures.append("40 {}: the live quality.yml was not read".format(label))
                continue
            edited = live_ci_text
            for old, new in edits:
                if edited.count(old) != 1:
                    failures.append("40 {}: {!r} occurs {} times in the live quality.yml".format(
                        label, old, edited.count(old)))
                edited = edited.replace(old, new, 1)
            edited_jobs = {}
            faults = _opf_group_wiring_faults(
                opf_groups, local_lines,
                _opf_group_lines(edited, extract_ci(edited), edited_jobs),
                ci_jobs=edited_jobs)
            if not any(want in fault for fault in faults):
                failures.append("40 {} not named: {!r}".format(label, faults))
    # A fixture quality.yml: the whole self-test in the heavy OPF tooling job
    # with no group step passes; the same fixture with a --self-test-group
    # core step put back beside it is a wiring fault, and so is the whole
    # self-test in an unconditioned job.
    fixture_groups = ("core", "adopt", "watchdog")
    group_core = "python3 -I -B " + OPF_GROUP_COMMAND + "core"
    whole_member = "python3 -I -B " + OPF_WHOLE_COMMAND
    fixture_local = local_fixture(common + ("python3 tools/a.py",) + tuple(
        "python3 -I -B " + OPF_GROUP_COMMAND + name for name in fixture_groups))
    fixture_local_lines = _opf_group_lines(fixture_local, extract_local(fixture_local))
    for label, ci_text, want in (
            ("control: the whole self-test in the heavy job and no group step passes",
             lane_ci(opf_commands=(whole_member,)), None),
            ("a --self-test-group core step put back is a wiring fault",
             lane_ci(opf_commands=(whole_member, group_core)),
             CI_SOURCE + " runs " + OPF_GROUP_COMMAND + "core on 1 line(s)"),
            ("the whole self-test in an unconditioned job is a wiring fault",
             lane_ci(light_commands=common + ("python3 tools/a.py", whole_member)),
             "in job 'secrets', not a HEAVY_JOBS job")):
        count += 1
        fixture_jobs = {}
        faults = _opf_group_wiring_faults(
            fixture_groups, fixture_local_lines,
            _opf_group_lines(ci_text, extract_ci(ci_text), fixture_jobs),
            ci_jobs=fixture_jobs)
        if want is None and faults:
            failures.append("40 fixture {}: unexpected fault(s) {!r}".format(label, faults))
        if want is not None and not any(want in fault for fault in faults):
            failures.append("40 fixture {} not named: {!r}".format(label, faults))
    # A job id under a top-level key other than jobs: is no job: the passing
    # fixture with its jobs: line renamed in place (the line numbers kept)
    # places the whole self-test in job None, not in the heavy OPF tooling
    # job above it. The extractor already refuses that file (unknown-top-key),
    # so the placement is read over the unedited fixture's extraction.
    count += 1
    placed_text = lane_ci(opf_commands=(whole_member,))
    unplaced_text = placed_text.replace("\njobs:\n", "\nworkflow-jobs:\n", 1)
    unplaced_jobs = {}
    faults = _opf_group_wiring_faults(
        fixture_groups, fixture_local_lines,
        _opf_group_lines(unplaced_text, extract_ci(placed_text), unplaced_jobs),
        ci_jobs=unplaced_jobs)
    if (unplaced_text == placed_text
            or not any("in job None, not a HEAVY_JOBS job" in fault for fault in faults)):
        failures.append("40 a job under a top-level key other than jobs: was placed: {!r}".format(
            faults))
    # The line read-back counts repeats: a group on two lines of a runner
    # and of quality.yml maps to two line numbers on each side, which the
    # member set alone cannot show.
    count += 1
    twice = "python3 -I -B " + OPF_GROUP_COMMAND + "core"
    repeat_local = local_fixture(common + (twice, "python3 tools/a.py", twice))
    repeat_ci = lane_ci(opf_commands=(twice, "python3 tools/b.py", twice))
    counted = [len(_opf_group_lines(text, extract(text)).get(OPF_GROUP_COMMAND + "core", ()))
               for text, extract in ((repeat_local, extract_local), (repeat_ci, extract_ci))]
    if counted != [2, 2]:
        failures.append("40 a group run on two lines is not counted twice: {!r}".format(counted))
    # SELF_TEST_GROUPS is read as a literal: a source without the one
    # top-level assignment, with two, or with a computed value is refused.
    for label, source in (
            ("no assignment", "GROUPS = ()\n"),
            ("two assignments", "SELF_TEST_GROUPS = ()\nSELF_TEST_GROUPS = ()\n"),
            ("a computed value", "SELF_TEST_GROUPS = tuple(())\n"),
            ("a value that is not pairs", "SELF_TEST_GROUPS = ('core',)\n")):
        count += 1
        try:
            _opf_group_names(source)
        except ValueError:
            pass
        else:
            failures.append("40 SELF_TEST_GROUPS read from {} was accepted".format(label))
    count += 1
    if _opf_group_names("SELF_TEST_GROUPS = (('a', ('x',)), ('b', ()))\n") != ("a", "b"):
        failures.append("40 SELF_TEST_GROUPS names are not read in order")

    # 41 LABELED TRIGGER (module docstring, TRIGGER): quality.yml's pull_request
    # types are exactly [labeled], so a member's open, push or reopen schedules
    # no Quality run. The first departure is the trigger quality.yml carried
    # before the change; each departure names the pin, and msg-leaks.yml, which
    # runs the scan on its four types, draws no pin finding (35a).
    def labeled_case(name, on_block, want_code, needle=None, header=False):
        nonlocal count
        quality = (with_on_header if header else with_on)(ci_fixture(common), on_block)
        report = evaluate(local_msg, quality, msg_waiver, msg_side)
        case(name, report, want_code, ("trigger",) if needle else ())
        if needle is not None:
            count += 1
            if not any(finding.kind == "trigger" and needle in finding.message
                       for finding in report.findings):
                failures.append("{}: no trigger finding holds {!r}: {!r}".format(
                    name, needle, report.findings))

    pinned = "not exactly [labeled]"
    labeled_case("41a the member-head trigger [opened, synchronize, reopened] "
                 "is a trigger finding", defaults, 1, pinned)
    labeled_case("41b labeled beside synchronize is a trigger finding",
                 pr_types("[labeled, synchronize]"), 1, pinned)
    labeled_case("41c labeled listed twice is a trigger finding",
                 pr_types("[labeled, labeled]"), 1, pinned)
    labeled_case("41d a pull_request event with no types (GitHub's default "
                 "types) is a trigger finding",
                 "  pull_request:\n    branches: [main]\n  push:\n", 1, pinned)
    labeled_case("41e a one-line on: list naming pull_request is a trigger "
                 "finding", "on: [push, pull_request]\n", 1, pinned,
                 header=True)
    labeled_case("41f a block list of other types is a trigger finding",
                 "  pull_request:\n    types:\n      - opened\n      - labeled\n",
                 1, pinned)
    labeled_case("41g pull_request_target beside the labeled pull_request is a "
                 "trigger finding",
                 labeled + "  pull_request_target:\n    types: [labeled]\n", 1,
                 "pull_request_target")
    labeled_case("41h control: types: [labeled] passes", labeled, 0)
    labeled_case("41h control: a workflow_dispatch trigger beside the labeled "
                 "pull_request and push passes",
                 labeled + "  push:\n    branches: [main]\n  workflow_dispatch:\n", 0)
    labeled_case("41h control: a schedule trigger beside the labeled pull_request "
                 "passes",
                 labeled + "  schedule:\n    - cron: '17 3 * * *'\n", 0)
    labeled_case("41h control: a plain scalar types: labeled passes",
                 pr_types("labeled"), 0)
    # A quality.yml with no top-level on: line schedules no Quality run for the
    # train pull request either; this vector passed clean before the missing
    # on: finding.
    labeled_case("41h a quality.yml with no top-level on: line is a trigger "
                 "finding", "", 1, "has no top-level on: line", header=True)
    # A quality.yml whose on: block names no pull_request event schedules no
    # Quality run for the train pull request either; this vector passed clean
    # before the missing-trigger finding.
    labeled_case("41i an on: block with no pull_request event is a trigger "
                 "finding", "  push:\n    branches: [main]\n", 1,
                 "has no pull_request event")

    # 42 CHECKOUT CREDENTIALS: each case is a scratch workflow directory judged
    # whole by checkout_credentials, the function main() runs (a file's data
    # is its bytes, None for a directory or a str for a symlink target; the
    # files value "symlink" makes the workflows directory itself a symlink
    # to a compliant one; and an optional sixth member is the reader), and
    # must return its code with its fragment in the rendered report. Every refused
    # case then runs again with its rule removed from CHECKOUT_RULES in this
    # running module and must pass there, so each is red on a mutant without
    # that rule. The compliant control passes with or without a rule, so no
    # removal can turn it red; its step and file counts show both workflow
    # files read and the .txt file left unread.
    import tempfile
    from unittest.mock import patch

    def checkout_file(step_lines, uses="actions/checkout@v4"):
        return ("name: Fixture\non:\n  push:\n    branches: [main]\n"
                "jobs:\n  one:\n    runs-on: ubuntu-latest\n    steps:\n"
                "      - uses: " + uses + "\n"
                + "".join(line + "\n" for line in step_lines)
                + "      - uses: actions/setup-python@v5\n"
                "        with:\n          python-version: '3.14'\n"
                "      - name: Gate\n        shell: bash\n"
                "        run: python3 -I -B tools/x.py\n").encode("ascii")

    def persist_as(value):
        return ("        with:", "          fetch-depth: 0",
                "          persist-credentials: " + value)

    compliant = (
        "name: Fixture\n"
        "on:\n  push:\n    branches: [main]\n  workflow_dispatch:\n"
        "permissions:\n  contents: read\n"
        "jobs:\n"
        "  one:\n    runs-on: ubuntu-latest\n    steps:\n"
        "      - uses: actions/checkout@v4\n"
        "        with:\n          fetch-depth: 0  # full history\n"
        "          persist-credentials: false\n"
        "      - uses: actions/setup-python@v5\n"
        "        with:\n          python-version: '3.14'\n"
        "      - name: Gate\n        shell: bash\n        run: |\n"
        "          set -euo pipefail\n"
        "          python3 -I -B tools/x.py\n"
        "  two:\n    runs-on: ${{ matrix.os }}\n"
        "    strategy:\n      matrix:\n"
        "        os: [ubuntu-latest, macos-latest]\n"
        "    steps:\n"
        "      - with:\n          persist-credentials: False\n"
        "        uses: 'Actions/Checkout@main'\n").encode("ascii")
    other = ("name: Other\non: push\njobs:\n  three:\n"
             "    runs-on: ubuntu-latest\n    steps:\n"
             "      - uses: actions/checkout@v4\n        with:\n"
             "          persist-credentials: false\n").encode("ascii")
    unset = checkout_file(("        with:", "          fetch-depth: 0"))
    uses_case = (
        "name: F\non: push\njobs:\n  one:\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - Uses: actions/checkout@v4\n").encode("ascii")
    flow_steps = (
        "name: F\non: push\njobs:\n  one:\n    runs-on: ubuntu-latest\n"
        "    steps: [{uses: actions/checkout@v4}]\n").encode("ascii")
    env_uses = checkout_file(persist_as("false") + (
        "      - name: Note", "        shell: bash", "        env:",
        "          Uses: actions/checkout@v4", "        run: echo ok"))

    def local_step(uses):
        return checkout_file(persist_as("false") + ("      - uses: " + uses,))
    local_action = local_step("./local/action")
    job_call = (
        "name: F\non: push\njobs:\n  call:\n"
        "    uses: ./.github/workflows/other.yml\n"
        "  one:\n    runs-on: ubuntu-latest\n    steps:\n"
        "      - uses: actions/checkout@v4\n        with:\n"
        "          persist-credentials: false\n").encode("ascii")
    leading_space = (("ci.yml", local_step("' ./tools/act'")),)
    # A dot then a backslash, plain, single-quoted and doubled: each passed
    # under the ./ prefix alone (the flip below).
    backslash_cases = (
        ("a step uses: of a .\\x local path is cannot-evaluate",
         (("ci.yml", local_step(".\\x")),), True),
        ("a step uses: of a single-quoted '.\\x' local path is "
         "cannot-evaluate", (("ci.yml", local_step("'.\\x'")),), True),
        ("a step uses: of a .\\\\x local path is cannot-evaluate",
         (("ci.yml", local_step(".\\\\x")),), True),
    )
    # Each step uses: below names a local path a step can only run as a
    # local action, so each is cannot-evaluate; the files value carries an
    # act directory or a regular other.yml where the vector names one. The
    # third member is true where the one-part rule (one_part_local_step)
    # accepted the vector; the nested path and the trailing space were
    # refused under it too.
    local_cases = (
        ("a step uses: of a directory under .github/workflows/ is "
         "cannot-evaluate", (("ci.yml", local_step("./.github/workflows/act")),
                             ("act", None)), True),
        ("a step uses: of .. under .github/workflows/ is cannot-evaluate",
         (("ci.yml", local_step("./.github/workflows/..")),), True),
        ("a step uses: of . under .github/workflows/ is cannot-evaluate",
         (("ci.yml", local_step("./.github/workflows/.")),), True),
        ("a step uses: of a nested path under .github/workflows/ is "
         "cannot-evaluate", (("ci.yml", local_step(
             "./.github/workflows/act/action.yml")), ("act", None)), False),
        ("a step uses: of a regular .yml under .github/workflows/ is "
         "cannot-evaluate", (("ci.yml", local_step(
             "./.github/workflows/other.yml")), ("other.yml", other)), True),
        ("a step uses: of a local path after a quoted leading space is "
         "cannot-evaluate", leading_space, True),
        ("a step uses: of a local path before a quoted trailing space is "
         "cannot-evaluate", (("ci.yml", local_step("'./tools/act '")),),
         False),
    ) + backslash_cases
    persist = "persist-credentials"
    closed = "fail-closed"

    def unreadable(path):
        raise PermissionError(13, "fixture read refusal", str(path))
    checkout_cases = (
        ("a compliant directory passes", (
            ("ci.yml", compliant), ("other.yaml", other),
            ("notes.txt", unset)), 0,
         "PASS: 3 actions/checkout step(s) in 2 workflow file(s)", None),
        ("a with: without the key is a finding", (("ci.yml", unset),), 1,
         "does not set persist-credentials", persist),
        ("a checkout with no with: is a finding",
         (("ci.yml", checkout_file(())),), 1, "carries no with: inputs",
         persist),
        ("the key written only in a comment is a finding (keys are read, "
         "not lines)", (("ci.yml", checkout_file((
             "        with:", "          # persist-credentials: false",
             "          fetch-depth: 0"))),), 1,
         "does not set persist-credentials", persist),
        ("the key written only inside a run: block is a finding",
         (("ci.yml", checkout_file((
             "      - name: Note", "        shell: bash", "        run: |",
             "          echo persist-credentials: false"))),), 1,
         "carries no with: inputs", persist),
        ("true is a finding", (("ci.yml", checkout_file(persist_as("true"))),),
         1, "sets persist-credentials: true", persist),
        ("TRUE is a finding", (("ci.yml", checkout_file(persist_as("TRUE"))),),
         1, "sets persist-credentials: true", persist),
        ("the string 'no' is a finding",
         (("ci.yml", checkout_file(persist_as("'no'"))),), 1,
         "to 'no', not the boolean false", persist),
        ("the single-quoted string 'false' is a finding",
         (("ci.yml", checkout_file(persist_as("'false'"))),), 1,
         "to 'false', not the boolean false", persist),
        ("the double-quoted string false is a finding",
         (("ci.yml", checkout_file(persist_as('"false"'))),), 1,
         "to 'false', not the boolean false", persist),
        ("an expression is a finding",
         (("ci.yml", checkout_file(persist_as("${{ false }}"))),), 1,
         "to '${{ false }}', not the boolean false", persist),
        ("an empty value is a finding",
         (("ci.yml", checkout_file(persist_as(""))),), 1,
         "to None, not the boolean false", persist),
        ("a .yaml workflow is read", (("ci.yaml", unset),), 1,
         ".github/workflows/ci.yaml:", persist),
        ("a checkout named in other letter case is judged",
         (("ci.yml", checkout_file(
             ("        with:", "          fetch-depth: 0"),
             "Actions/Checkout@main")),), 1, "uses Actions/Checkout@main",
         persist),
        ("a checkout action subpath without with: is a finding",
         (("ci.yml", checkout_file((), "actions/checkout/sub@v4")),), 1,
         "uses actions/checkout/sub@v4 and it carries no with: inputs",
         persist),
        ("an upper-case CI.YML beside a compliant file is read",
         (("ci.yml", compliant), ("CI.YML", unset)), 1,
         ".github/workflows/CI.YML:", persist),
        ("an env: key spelling Uses is data, not a step property",
         (("ci.yml", env_uses),), 0,
         "PASS: 1 actions/checkout step(s) in 1 workflow file(s)", None),
        ("a step Uses: key in another letter case is cannot-evaluate",
         (("ci.yml", uses_case),), 2, "in another letter case", closed),
        ("a flow step list naming uses is cannot-evaluate",
         (("ci.yml", flow_steps),), 2,
         "a flow sequence item other than one plain word", closed),
        ("a local-action step uses: is cannot-evaluate",
         (("ci.yml", local_action),), 2,
         "a step uses: of a local action", closed),
    ) + tuple(
        (label, files, 2, "a step uses: of a local action", closed)
        for label, files, _ in local_cases) + (
        ("a job-level uses: of a local reusable workflow is not held to "
         "the step rule", (("ci.yml", job_call), ("other.yml", other)), 0,
         "PASS: 2 actions/checkout step(s) in 2 workflow file(s)", None),
        ("a symlinked workflows directory is cannot-evaluate, never "
         "followed", "symlink", 2, "a symlink on the path from the "
         "repository root to the workflows directory", closed),
        ("a symlinked ancestor of the workflows directory is "
         "cannot-evaluate, never followed", "ancestor-symlink", 2,
         "a symlink on the path from the repository root to the "
         "workflows directory", closed),
        ("a workflow that cannot be read is cannot-evaluate",
         (("ci.yml", compliant),), 2, "[read-error]", closed, unreadable),
        ("a workflow entry that is a directory is cannot-evaluate",
         (("ci.yml", compliant), ("broken.yml", None)), 2,
         "[workflow-file]", closed),
        ("a symlinked workflow is cannot-evaluate, never followed",
         (("ci.yml", compliant), ("linked.yml", "ci.yml")), 2,
         "[workflow-file]", closed),
        ("a byte outside printable ASCII is cannot-evaluate",
         (("ci.yml", checkout_file(persist_as("false")) + b"# caf\xc3\xa9\n"),),
         2, "[text-format]", closed),
        ("an empty workflow file is cannot-evaluate", (("ci.yml", b""),), 2,
         "does not open with a top-level key", closed),
        ("a flow mapping is cannot-evaluate", (("ci.yml", checkout_file((
            "        with: {persist-credentials: false}",))),), 2,
         "a value opening with '{'", closed),
        ("an alias is cannot-evaluate",
         (("ci.yml", checkout_file(("        with: *inputs",))),), 2,
         "a value opening with '*'", closed),
        ("an anchor is cannot-evaluate", (("ci.yml", checkout_file((
            "        with: &inputs",
            "          persist-credentials: false"))),), 2,
         "a value opening with '&'", closed),
        ("a folded scalar is cannot-evaluate", (("ci.yml", checkout_file((
            "        with:", "          persist-credentials: >",
            "            false"))),), 2, "a value opening with '>'", closed),
        ("a repeated key is cannot-evaluate", (("ci.yml", checkout_file((
            "        with:", "          persist-credentials: true",
            "          persist-credentials: false"))),), 2,
         "repeated key 'persist-credentials'", closed),
        ("a tab is cannot-evaluate", (("ci.yml", checkout_file((
            "        with:", "          persist-credentials:\tfalse"))),), 2,
         "a tab is outside", closed),
        ("an unterminated quote is cannot-evaluate",
         (("ci.yml", checkout_file(persist_as("'false"))),), 2,
         "an unterminated quoted scalar", closed),
        ("a document marker is cannot-evaluate",
         (("ci.yml", b"---\n" + checkout_file(persist_as("false"))),), 2,
         "a document marker", closed),
        ("a line the indentation does not place is cannot-evaluate",
         (("ci.yml", checkout_file((
             "        with:", "            fetch-depth: 0",
             "          persist-credentials: false"))),), 2,
         "a line deeper than its mapping's keys", closed),
        ("a multi-line plain scalar is cannot-evaluate",
         (("ci.yml", checkout_file(persist_as("false") + (
             "            and more",))),), 2, "a multi-line scalar", closed),
        ("an indentless sequence is cannot-evaluate", (("ci.yml", (
            "name: F\non: push\njobs:\n  one:\n    runs-on: ubuntu-latest\n"
            "    steps:\n    - uses: actions/checkout@v4\n      with:\n"
            "        persist-credentials: false\n").encode("ascii")),), 2,
         "an indentless sequence", closed),
        ("a key in another letter case is cannot-evaluate",
         (("ci.yml", checkout_file((
             "        with:", "          Persist-Credentials: false"))),),
         2, "in another letter case", closed),
        ("a uses: that is not one string is cannot-evaluate", (("ci.yml", (
            "name: F\non: push\njobs:\n  one:\n    runs-on: ubuntu-latest\n"
            "    steps:\n      - uses:\n        with:\n"
            "          persist-credentials: false\n").encode("ascii")),), 2,
         "a uses: value that is not one string", closed),
        ("a with: that is not a mapping is cannot-evaluate",
         (("ci.yml", checkout_file(
             ("        with: [persist-credentials]",))),), 2,
         "with: is not a mapping", closed),
        ("nesting past the recursion limit is cannot-evaluate",
         (("ci.yml", b"name: F\n" + b"".join(
             b" " * depth + b"k:\n" for depth in range(600))),), 2,
         "nesting deeper than this reader can follow", closed),
        ("a directory with no workflow file is cannot-evaluate",
         (("notes.txt", unset),), 2, "no .yml or .yaml workflow file",
         closed),
        ("a missing workflow directory is cannot-evaluate", None, 2,
         "cannot list", closed),
    )

    def checkout_directory(case, files):
        # The files value "ancestor-symlink" makes the workflows
        # directory's parent a symlink to a directory holding a compliant
        # one, the workflows directory itself a real directory.
        directory = case / "workflows"
        if files == "symlink":
            real = case / "real"
            real.mkdir(parents=True)
            (real / "ci.yml").write_bytes(compliant)
            directory.symlink_to(real)
        elif files == "ancestor-symlink":
            real = case.parent / (case.name + "-real")
            (real / "workflows").mkdir(parents=True)
            (real / "workflows" / "ci.yml").write_bytes(compliant)
            case.symlink_to(real)
        elif files is not None:
            directory.mkdir(parents=True)
            for name, data in files:
                if data is None:
                    (directory / name).mkdir()
                elif isinstance(data, str):
                    (directory / name).symlink_to(data)
                else:
                    (directory / name).write_bytes(data)
        return directory

    rules_shown = set()
    with tempfile.TemporaryDirectory(prefix="ci-parity-checkout-") as tmp:
        for number, (label, files, want, fragment, rule, *reader) in enumerate(
                checkout_cases):
            count += 1
            reader = reader[0] if reader else None
            directory = checkout_directory(
                Path(tmp) / "case{}".format(number), files)
            report = checkout_credentials(directory, reader=reader)
            rendered = render_checkout(report)
            if report.code != want or fragment not in rendered:
                failures.append(
                    "42 checkout {}: code {}, expected {} with {!r}\n{}".format(
                        label, report.code, want, fragment, rendered))
            if rule is None:
                continue
            rules_shown.add(rule)
            with patch.object(sys.modules[__name__], "CHECKOUT_RULES",
                              CHECKOUT_RULES - {rule}):
                mutant = checkout_credentials(directory, reader=reader)
            if mutant.code != 0:
                failures.append(
                    "42 checkout {}: not red on a mutant without the {} "
                    "rule (the mutant exits {}, not 0)".format(
                        label, rule, mutant.code))
    if rules_shown != CHECKOUT_RULES:
        failures.append(
            "42 checkout: a rule with no case shown red without it: "
            "{}".format(sorted(CHECKOUT_RULES - rules_shown)))

    # Each flip restores an earlier acceptance in the running module, and
    # every vector it reopens must pass there, so each is red without the
    # change: the one-part rule that read a step uses: of
    # ./.github/workflows/<name> as a workflow file this rule reads, the
    # local check without whitespace stripping, the ./ prefix alone (a
    # one-member LOCAL_STEP_PREFIXES), and an lstat of the workflows
    # directory alone (a one-component WORKFLOWS_SOURCE).
    def one_part_local_step(uses):
        parts = uses[2:].split("/")
        return uses.startswith("./") and not (
            parts[:2] == [".github", "workflows"] and len(parts) == 3
            and parts[2])

    flips = tuple(
        (label, files, "_local_step", one_part_local_step)
        for label, files, reopened in local_cases if reopened) + (
        ("a step uses: of a local path after a quoted leading space is "
         "cannot-evaluate", leading_space, "_local_step",
         lambda uses: uses.startswith("./")),
    ) + tuple(
        (label, files, "LOCAL_STEP_PREFIXES", ("./",))
        for label, files, _ in backslash_cases) + (
        ("a symlinked ancestor of the workflows directory is "
         "cannot-evaluate, never followed", "ancestor-symlink",
         "WORKFLOWS_SOURCE", "workflows"),
    )
    with tempfile.TemporaryDirectory(prefix="ci-parity-flip-") as tmp:
        for number, (label, files, name, value) in enumerate(flips):
            count += 1
            directory = checkout_directory(
                Path(tmp) / "case{}".format(number), files)
            with patch.object(sys.modules[__name__], name, value):
                flipped = checkout_credentials(directory)
            if flipped.code != 0:
                failures.append(
                    "42 checkout {}: not red on the flip of {} (the flip "
                    "exits {}, not 0)\n{}".format(
                        label, name, flipped.code, render_checkout(flipped)))

    # 43 MAIN WIRING: these vectors run main([]) itself, with WORKFLOWS_PATH
    # pointed at a scratch directory, so the checkout-credentials leg cannot
    # be cut out of the process exit: a finding directory must surface as
    # exit 1 and a refused one as exit 2 through main([]), while the parity
    # legs read the live repository files and pass. The flip stubs the leg
    # always-green in the running module: main([]) must then return the
    # parity legs' 0, proving the nonzero exits above are the leg's own.
    import contextlib
    import io

    def run_main():
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main([])
        return code, buffer.getvalue()

    with tempfile.TemporaryDirectory(prefix="ci-parity-main-") as tmp:
        finding_dir = Path(tmp) / "finding"
        finding_dir.mkdir()
        (finding_dir / "ci.yml").write_bytes(unset)
        refused_dir = Path(tmp) / "refused"
        refused_dir.mkdir()
        (refused_dir / "notes.txt").write_bytes(unset)
        for label, directory, want, fragment in (
                ("a checkout finding", finding_dir, 1,
                 "does not set persist-credentials"),
                ("a refused workflows directory", refused_dir, 2,
                 "no .yml or .yaml workflow file")):
            count += 1
            with patch.object(sys.modules[__name__], "WORKFLOWS_PATH",
                              directory):
                code, output = run_main()
            if code != want or fragment not in output:
                failures.append(
                    "43 main wiring: {} returns exit {} from main([]), "
                    "expected {} with {!r} in the output".format(
                        label, code, want, fragment))
        count += 1
        stubbed = CheckoutReport(0, 1, 1, (), ())
        with patch.object(sys.modules[__name__], "WORKFLOWS_PATH",
                          finding_dir), \
                patch.object(sys.modules[__name__], "checkout_credentials",
                             lambda *args, **kwargs: stubbed):
            code, output = run_main()
        if code != 0:
            failures.append(
                "43 main wiring: with the checkout leg stubbed green, "
                "main([]) returns exit {}, not the parity legs' 0, so the "
                "vectors above do not isolate the checkout leg".format(code))

    # 44. Each runner's checked directory binding, RUN under bash: a missing
    # dirname, one that fails (printing .) and one that prints nothing each
    # exit 2 with no gate launched, while the true directory launches gates
    # and exits with the status a passing run gives (_passing_status), which
    # must itself be 0. Each guard is held by its own named mutant: without
    # the status check the failing dirname runs every gate from the calling
    # directory's parent (or from it, standalone); without the non-empty
    # check the empty name runs every gate from /. The pinned lines are the
    # live ones. The gate-then-fail runner (the live one with exit 3 after
    # its first gate) launches a gate under the control and then fails, so
    # only the control's exit status holds it red; its flip patches the
    # status comparison inside the real helper (_status_differs) to never
    # differ, which reads the control by its gate launch alone and passes it.
    # The pass-then-fail runner (the live one with exit 3 after its pass
    # echo) exits under the control with the same status as its own pass
    # path, so only the requirement that a passing run gives 0 holds it red;
    # its flip patches that requirement (_passing_status_wrong) out of the
    # real helper, which passes it. The pass echo indented, or with a trailing
    # comment, is a form the grammar accepts, so each runner must be found
    # passing (status 0). Every run also reads back the dirname stand-in's
    # call log, which must hold exactly the binding's one call (absent when
    # dirname is missing).
    def gate_then_fail(text):
        first_gate = re.search(r"^run_gate .*\n", text, re.M)
        if first_gate is None:
            return None
        return text[:first_gate.end()] + "exit 3\n" + text[first_gate.end():]

    def pass_echo_variant(text, rewrite):
        echoes = [match for summary in TERMINAL_SUMMARIES
                  for match in re.finditer(
                      "^" + re.escape(summary[-1]) + "\n", text, re.M)]
        if len(echoes) != 1:
            return None
        echo = echoes[0]
        return (text[:echo.start()] + rewrite(echo.group()[:-1]) + "\n"
                + text[echo.end():])

    def grammar_diagnostics(text, relative):
        if relative == STANDALONE_SOURCE:
            text, diagnostic = adapt_standalone_runner(text)
            if diagnostic is not None:
                return (diagnostic,)
        return extract_local(text).diagnostics

    echo_rewrites = (
        ("pass-then-fail", lambda echo: echo + "\nexit 3"),
        ("indented pass echo", lambda echo: "    " + echo),
        ("pass echo with a trailing comment", lambda echo: echo + "  # all gates passed"),
    )
    module = sys.modules[__name__]

    count += 8
    for relative, binding in (("tools/run_all_checks.sh", LOCAL_BINDING_LINES),
                              (STANDALONE_SOURCE, STANDALONE_BINDING_LINES)):
        runner_text, runner_diagnostic = read_runner_text(ROOT / relative, relative)
        if runner_diagnostic is not None:
            failures.append("44 cannot read {}: {!r}".format(relative, runner_diagnostic))
            continue
        failing = gate_then_fail(runner_text)
        if failing is None:
            failures.append("44 {} has no top-level run_gate line".format(relative))
        else:
            got = dirname_guard_problems(failing, relative)
            if got != ["control"]:
                failures.append("44 {} gate-then-fail runner gave {}, expected "
                                "['control']".format(relative, got))
            with patch.object(module, "_status_differs", lambda rc, passing: False):
                flipped = dirname_guard_problems(failing, relative)
            if flipped:
                failures.append(
                    "44 {} gate-then-fail runner: not red on the flip to the "
                    "launch-only control (the flip gives {}, not [])".format(
                        relative, flipped))
        for label, rewrite in echo_rewrites:
            variant = pass_echo_variant(runner_text, rewrite)
            if variant is None:
                failures.append("44 {} has no single pass echo".format(relative))
                break
            got = dirname_guard_problems(variant, relative)
            if label == "pass-then-fail":
                if got != ["pass-status"]:
                    failures.append("44 {} {} runner gave {}, expected "
                                    "['pass-status']".format(relative, label, got))
                with patch.object(module, "_passing_status_wrong", lambda passing: False):
                    flipped = dirname_guard_problems(variant, relative)
                if flipped:
                    failures.append(
                        "44 {} {} runner: not red on the flip that drops the "
                        "zero passing status (the flip gives {}, not [])".format(
                            relative, label, flipped))
                continue
            diagnostics = grammar_diagnostics(variant, relative)
            if diagnostics:
                failures.append("44 {} {}: the grammar refuses it: {!r}".format(
                    relative, label, diagnostics))
            passing = _passing_status(variant)
            if passing != 0 or got:
                failures.append("44 {} {} runner: passing status {}, problems {}, "
                                "expected 0 and []".format(relative, label, passing, got))
        problems = dirname_guard_problems(runner_text, relative)
        if problems:
            failures.append("44 {} dirname guard failed: {}".format(relative, problems))
        for label, line, expected in (
                ("status check removed", binding[0], ["failed"]),
                ("non-empty check removed", binding[1], ["empty"])):
            if runner_text.count(line + "\n") != 1:
                failures.append("44 {} binding drift: {}".format(relative, line))
                continue
            mutant = runner_text.replace(
                line + "\n",
                ("" if line is binding[1] else line[:-len(" || exit 2")] + "\n"), 1)
            got = dirname_guard_problems(mutant, relative)
            if got != expected:
                failures.append("44 {} mutant ({}) gave {}, expected {}".format(
                    relative, label, got, expected))

    # 45. Each runner's cd runs with CDPATH cleared, RUN under bash: started by
    # its relative path from its tree's root under a CDPATH naming a decoy tree
    # that holds the same relative directory, every gate still launches from the
    # true tree, nothing names the decoy, and the run exits with the status a
    # passing run gives. The pinned line without its CDPATH=
    # prefix is held red: the bare cd resolves through the decoy, moving the
    # top-level runner's root there and printing the decoy into the standalone
    # runner's captured directory. The gate-then-fail runner of vector 44 logs
    # a true-tree gate line and then fails, so only the exit status holds it
    # red; its flip patches the status comparison inside the real helper
    # (_status_differs) to never differ, as the helper that never read the
    # exit status did, which passes it. The pass-then-fail runner of vector 44
    # is held red only by the requirement that a passing run gives 0; its flip
    # patches that requirement (_passing_status_wrong) out of the real helper.
    # The indented and commented pass echoes of vector 44 each pass. Every
    # run also reads back the dirname stand-in's call log, which must hold
    # exactly the binding's one call.
    count += 8
    for relative, binding in (("tools/run_all_checks.sh", LOCAL_BINDING_LINES),
                              (STANDALONE_SOURCE, STANDALONE_BINDING_LINES)):
        runner_text, runner_diagnostic = read_runner_text(ROOT / relative, relative)
        if runner_diagnostic is not None:
            failures.append("45 cannot read {}: {!r}".format(relative, runner_diagnostic))
            continue
        problems = cdpath_problems(runner_text, relative)
        if problems:
            failures.append("45 {} CDPATH binding failed: {}".format(relative, problems))
        failing = gate_then_fail(runner_text)
        if failing is None:
            failures.append("45 {} has no top-level run_gate line".format(relative))
        else:
            got = cdpath_problems(failing, relative)
            if got != ["exit"]:
                failures.append("45 {} gate-then-fail runner gave {}, expected "
                                "['exit']".format(relative, got))
            with patch.object(module, "_status_differs", lambda rc, passing: False):
                flipped = cdpath_problems(failing, relative)
            if flipped:
                failures.append(
                    "45 {} gate-then-fail runner: not red on the flip to the "
                    "helper that never read the exit status (the flip gives "
                    "{}, not [])".format(relative, flipped))
        for label, rewrite in echo_rewrites:
            variant = pass_echo_variant(runner_text, rewrite)
            if variant is None:
                failures.append("45 {} has no single pass echo".format(relative))
                break
            got = cdpath_problems(variant, relative)
            if label == "pass-then-fail":
                if got != ["pass-status"]:
                    failures.append("45 {} {} runner gave {}, expected "
                                    "['pass-status']".format(relative, label, got))
                with patch.object(module, "_passing_status_wrong", lambda passing: False):
                    flipped = cdpath_problems(variant, relative)
                if flipped:
                    failures.append(
                        "45 {} {} runner: not red on the flip that drops the "
                        "zero passing status (the flip gives {}, not [])".format(
                            relative, label, flipped))
            elif got:
                failures.append("45 {} {} runner gave {}, expected []".format(
                    relative, label, got))
        line = binding[2]
        if runner_text.count(line + "\n") != 1 or line.count("CDPATH= cd -- ") != 1:
            failures.append("45 {} binding drift: {}".format(relative, line))
            continue
        mutant = runner_text.replace(
            line + "\n", line.replace("CDPATH= cd -- ", "cd -- ") + "\n", 1)
        got = cdpath_problems(mutant, relative)
        if "moved" not in got:
            failures.append("45 {} mutant (CDPATH= removed) gave {}, expected moved".format(
                relative, got))

    # 46. The dirname stand-in's call log, held red, so neither log check can
    # be weakened silently. Both checks run each live runner against a
    # stand-in that answers as the real one does but records its call wrongly,
    # and each must report it: one that records nothing, one that records a
    # wrong argument (its two arguments swapped), one that records an extra
    # call (its record twice), one that records a malformed line (a carriage
    # return before the newline) and one that records its arguments joined by
    # spaces (the first draft's record, which lost the argument boundaries).
    # Under "missing" no stand-in is on PATH, so dirname_guard_problems
    # reports the calls of the three other scenarios. Each runner with its
    # binding's call made one joined argument (dirname "-- $0") gets the same
    # answer from the stand-in, so only the recorded argument boundaries hold
    # it red. Each runner that empties the stand-in's log path before its
    # binding is held red only by the missing scenario's absent log: wherever
    # a stand-in runs, its one record follows the emptying.
    record_line = _STUB_DIRNAME_RECORD + "\n"
    stand_in_mutants = (
        ("records nothing", ""),
        ("records a wrong argument", record_line.replace('"$@"', '"$2" "$1"', 1)),
        ("records an extra call", record_line + record_line),
        ("records a malformed line",
         record_line.replace("printf '\\n'", "printf '\\r\\n'", 1)),
        ("records its arguments joined",
         """printf '%s\\n' "dirname $*" >> "$stub_dirname_log" || exit 2\n"""),
    )
    guard_calls = ["failed calls", "empty calls", "control calls"]
    count += 2 * (2 * len(stand_in_mutants) + 4)
    if (_STUB_DIRNAME.count(record_line) != 1 or record_line.count('"$@"') != 1
            or record_line.count("printf '\\n'") != 1):
        failures.append("46 dirname stand-in drift: {!r}".format(_STUB_DIRNAME))
        relatives = ()
    else:
        relatives = ("tools/run_all_checks.sh", STANDALONE_SOURCE)
    for relative in relatives:
        runner_text, runner_diagnostic = read_runner_text(ROOT / relative, relative)
        if runner_diagnostic is not None:
            failures.append("46 cannot read {}: {!r}".format(relative, runner_diagnostic))
            continue
        for label, record in stand_in_mutants:
            stand_in = _STUB_DIRNAME.replace(record_line, record, 1)
            with patch.object(module, "_STUB_DIRNAME", stand_in):
                got = dirname_guard_problems(runner_text, relative)
                cdpath_got = cdpath_problems(runner_text, relative)
            if got != guard_calls:
                failures.append("46 {} stand-in that {}: dirname guard gave {}, "
                                "expected {}".format(relative, label, got, guard_calls))
            if cdpath_got != ["dirname-calls"]:
                failures.append("46 {} stand-in that {}: CDPATH run gave {}, "
                                "expected ['dirname-calls']".format(
                                    relative, label, cdpath_got))
        line = 'dir=$(dirname -- "$0") || exit 2'
        if runner_text.count(line + "\n") != 1:
            failures.append("46 {} binding drift: {}".format(relative, line))
            continue
        for label, replacement, guard_want, cdpath_want in (
                ("dirname call made one joined argument",
                 line.replace('dirname -- "$0"', 'dirname "-- $0"') + "\n",
                 guard_calls, ["dirname-calls"]),
                ("stand-in log emptied before the binding",
                 ': > "$stub_dirname_log"\n' + line + "\n",
                 ["missing calls"], [])):
            mutant = runner_text.replace(line + "\n", replacement, 1)
            got = dirname_guard_problems(mutant, relative)
            if got != guard_want:
                failures.append("46 {} mutant ({}): dirname guard gave {}, "
                                "expected {}".format(relative, label, got, guard_want))
            got = cdpath_problems(mutant, relative)
            if got != cdpath_want:
                failures.append("46 {} mutant ({}): CDPATH run gave {}, "
                                "expected {}".format(relative, label, got, cdpath_want))

    # 47: the local runner's baseline-pin probe, the gate's own --probe-local-base. The
    # live runner passes --local-base only on a silent exit 0, prints the NOTE (whose
    # fetch creates exactly refs/remotes/origin/main) and runs the gate bare only on a
    # silent exit 1 (failing the run there unless the opt-out is exactly 1), and fails
    # the run on every other outcome; the grammar admits the block as its exact reviewed
    # text and refuses each edited copy. Each mutant is one change reverted or weakened
    # and must be caught at runtime: the unconditional flag, the git show-ref probe
    # restored, any silent non-zero exit read as absence, stderr ignored on either
    # branch, the old fetch hint, an absence that passes without the opt-out or with any
    # opt-out value, a stderr of only line feeds read as silent, and the fetch command
    # missing from the top of a failed absent run's summary (its summary lines removed,
    # or the block's absence flag never set). The block-position
    # and duplicate-block guards each have a mutant of their own below.
    count += 1
    probe_runner, probe_diagnostic = read_runner_text(LOCAL_PATH, LOCAL_SOURCE)
    if probe_diagnostic is not None:
        failures.append("47 cannot read {}: {!r}".format(LOCAL_SOURCE, probe_diagnostic))
    else:
        live_probe = baseline_probe_problems(probe_runner)
        if live_probe:
            failures.append("47 live runner: {}".format(live_probe))
        if extract_local(probe_runner).diagnostics:
            failures.append("47 live runner refused by the grammar")
        start = probe_runner.find("baseline_probe() {\n")
        end = probe_runner.find("\nfi\n", start)
        absent_test = ('elif [ "$baseline_probe_rc" -eq 1 ] && '
                       '[ -z "$baseline_probe_err" ]; then')
        present_test = ('if [ "$baseline_probe_rc" -eq 0 ] && '
                        '[ -z "$baseline_probe_err" ]; then')
        hint = "create it with git fetch origin main:refs/remotes/origin/main"
        probe_mutants = (
            ("unconditional --local-base (the change reverted)", None),
            ("git show-ref probe restored (the change reverted)",
             (BASELINE_PROBE_CALL,
              "git show-ref --verify --quiet refs/remotes/origin/main")),
            ("any silent non-zero exit read as absence",
             (absent_test, 'elif [ -z "$baseline_probe_err" ]; then')),
            ("stderr ignored on absence",
             (absent_test, 'elif [ "$baseline_probe_rc" -eq 1 ]; then')),
            ("stderr ignored on presence",
             (present_test, 'if [ "$baseline_probe_rc" -eq 0 ]; then')),
            ("fetch hint without its destination refspec",
             (hint, "create it with git fetch origin main")),
            ("absence passes without the opt-out",
             ('if [ "${' + BASELINE_PROBE_OPT_OUT + ':-}" != "1" ]; then',
              'if [ -n "${' + BASELINE_PROBE_OPT_OUT + ':-}" ]; then')),
            ("any opt-out value accepted",
             ('if [ "${' + BASELINE_PROBE_OPT_OUT + ':-}" != "1" ]; then',
              'if [ -z "${' + BASELINE_PROBE_OPT_OUT + ':-}" ]; then')),
            ("stderr of only line feeds read as silent",
             ("printf '.' >&2\n", ":\n")),
            ("fetch line removed from the run summary",
             ("  " + BASELINE_FETCH_CHECK_LINE + "\n    " + BASELINE_FETCH_ECHO
              + "\n  fi\n", "")),
            ("absence flag not set, so the summary prints no fetch line",
             ("  " + BASELINE_FETCH_FLAG + "=1\n", "")),
        )
        for label, edit in probe_mutants:
            if edit is None:
                if start == -1 or end == -1:
                    failures.append("47 fixture drift: " + label)
                    continue
                mutant = (probe_runner[:start] + BASELINE_PROBE_GATE
                          + probe_runner[end + len("\nfi"):])
            elif probe_runner.count(edit[0]) != 1:
                failures.append("47 fixture drift: " + label)
                continue
            else:
                mutant = probe_runner.replace(edit[0], edit[1], 1)
                if not extract_local(mutant).diagnostics:
                    failures.append("47 grammar admitted the edited block: " + label)
            if not baseline_probe_problems(mutant):
                failures.append("47 runtime mutant was not caught: " + label)
        # The gate without a base is admitted only inside the block: the same line, or
        # the same invocation under another label, after the block's fi is refused by
        # the grammar, and the naming scenarios skip only the block's own line.
        if start == -1 or end == -1:
            failures.append("47 fixture drift: bare gate outside the block")
        else:
            after = end + len("\nfi\n")
            for label, line in (
                    ("bare gate line after the block", BASELINE_PROBE_ABSENT_GATE),
                    ("bare gate under another label after the block",
                     'run_gate "pin-bare" python3 -I -B tools/check_baseline_pin.py')):
                mutant = probe_runner[:after] + line + "\n" + probe_runner[after:]
                codes = {diagnostic.code
                         for diagnostic in extract_local(mutant).diagnostics}
                if "baseline-probe-position" not in codes:
                    failures.append("47 grammar admitted the " + label)
                if not any(command == "-I -B tools/check_baseline_pin.py"
                           for _name, command, _status, _failing
                           in _naming_scenarios(mutant)[3:]):
                    failures.append("47 naming scenarios skipped the " + label)
            # The block-position guard: the exact block, moved whole, is refused above
            # the run_gate() definition and the failure-state initializers, and inside
            # an if frame (its own failure branch), on the guard's own message; the
            # duplicate guard refuses a second exact copy after the first. Each
            # message comes from that guard alone, so reverting the guard fails this.
            block = probe_runner[start:after]
            rest = probe_runner[:start] + probe_runner[after:]
            top = rest.find("failed=0\n")
            branch = rest.find("    gitleaks_rc=$?\n")
            position = ("the reviewed baseline-pin probe block is admitted only at top "
                        "level after the run_gate() definition")
            for label, mutant in (
                    ("block above the run_gate() definition and initializers",
                     None if top == -1 else rest[:top] + block + rest[top:]),
                    ("block inside the gitleaks failure branch",
                     None if branch == -1 else rest[:branch] + block + rest[branch:])):
                if mutant is None or mutant.count(block) != 1:
                    failures.append("47 fixture drift: " + label)
                    continue
                messages = [(diagnostic.code, diagnostic.message)
                            for diagnostic in extract_local(mutant).diagnostics]
                if not any(code == "baseline-probe-position" and message.startswith(position)
                           for code, message in messages):
                    failures.append("47 position guard admitted the " + label)
            duplicated = probe_runner[:after] + block + probe_runner[after:]
            if not any(diagnostic.code == "baseline-probe-position"
                       and "occurs 2 times" in diagnostic.message
                       for diagnostic in extract_local(duplicated).diagnostics):
                failures.append("47 duplicate guard admitted a second copy of the block")

    # 48: the CI baseline-pin step's base selection. The ALLOWLIST rows admit its three
    # gate forms, but which event selects each is the step's run block, so the live
    # quality.yml step is run, stubbed, for a pull request (with and without a before
    # SHA), a multi-commit push, a manual run, and a push whose before SHA is missing
    # or all zero (BASELINE_BASE_SCENARIOS). Each mutant is one routing change, made
    # inside that step only, and must be caught on the scenario it breaks: the push
    # branch disabled (a push falls through to HEAD^, the finding this vector closes),
    # the pull_request branch disabled, the all-zero test weakened to an empty test,
    # the step's env rebinding EVENT_NAME, and the pull_request branch printing an extra
    # cannot-evaluate diagnostic (with a wording other than BASELINE_BASE_CANNOT) before
    # its gate call. Before this vector, parity passed the push-disabled mutant with no
    # diagnostic; before the successful rows required an empty CANNOT EVALUATE list,
    # the extra-diagnostic mutant passed too. The pinned BASELINE_BASE_RUN_BLOCK itself
    # is run once per scenario, and the live step must be exactly it. The failing-gate
    # row (the push gate exits 3) requires that status propagated after one gate call.
    # S1 and S2 are runner-only rebindings (keyed on GITHUB_ACTIONS, which the stubs
    # never set) of PUSH_BEFORE and EVENT_NAME: the stubbed rows cannot see them, so
    # each must be a baseline-base-pin finding (exit 1) in live parity (run_paths on the
    # live files, quality.yml replaced by the mutant), and exit 0 there with
    # _baseline_base_pin_findings removed, the fail-without-the-change leg.
    count += 1
    from unittest.mock import patch
    pinned_run = _baseline_base_run_problems(BASELINE_BASE_RUN_BLOCK)
    if pinned_run:
        failures.append("48 pinned run block: {}".format(pinned_run))
    base_ci, base_diagnostic = read_runner_text(CI_PATH, CI_SOURCE)
    if base_diagnostic is not None:
        failures.append("48 cannot read {}: {!r}".format(CI_SOURCE, base_diagnostic))
    else:
        live_base = baseline_base_selection_problems(base_ci)
        if live_base:
            failures.append("48 live workflow: {}".format(live_base))
        runner_mutants = (
            ("S1 (PUSH_BEFORE rebound to HEAD^ when GITHUB_ACTIONS is set)",
             '              python3 -I -B tools/check_baseline_pin.py --base '
             '"$PUSH_BEFORE"\n',
             '              if [ -n "${GITHUB_ACTIONS:-}" ]; then\n'
             '                PUSH_BEFORE=HEAD^\n'
             '              fi\n'
             '              python3 -I -B tools/check_baseline_pin.py --base '
             '"$PUSH_BEFORE"\n'),
            ("S2 (EVENT_NAME rebound to pull_request when GITHUB_ACTIONS is set)",
             '          set -euo pipefail\n'
             '          if [ "$EVENT_NAME" = "pull_request" ]; then\n'
             '            python3 -I -B tools/check_baseline_pin.py --base "HEAD^1"\n',
             '          set -euo pipefail\n'
             '          if [ -n "${GITHUB_ACTIONS:-}" ]; then\n'
             '            EVENT_NAME=pull_request\n'
             '          fi\n'
             '          if [ "$EVENT_NAME" = "pull_request" ]; then\n'
             '            python3 -I -B tools/check_baseline_pin.py --base "HEAD^1"\n'),
        )
        for label, old, new in runner_mutants:
            if base_ci.count(old) != 1:
                failures.append("48 fixture drift: " + label)
                continue
            mutant = base_ci.replace(old, new, 1).encode("ascii")

            def mutant_reader(path, mutant=mutant):
                return mutant if path == CI_PATH else Path.read_bytes(path)

            report = run_paths(LOCAL_PATH, CI_PATH, reader=mutant_reader)
            if report.code != 1 or not any(
                    finding.kind == "baseline-base-pin" for finding in report.findings):
                failures.append("48 live parity passed {}: code {}\n{}".format(
                    label, report.code, render(report)))
            with patch.object(sys.modules[__name__], "_baseline_base_pin_findings",
                              lambda text, source: []):
                unpinned = run_paths(LOCAL_PATH, CI_PATH, reader=mutant_reader)
            if unpinned.code != 0:
                failures.append("48 {} is not in the parity grammar without the pin: "
                                "code {}\n{}".format(label, unpinned.code,
                                                     render(unpinned)))
        step_start = base_ci.find("\n" + BASELINE_BASE_STEP_NAME + "\n")
        step_end = base_ci.find("\n      - ", step_start + 1)
        base_mutants = (
            ("push branch disabled (a push falls through to HEAD^)",
             'if [ "$EVENT_NAME" = "push" ]; then',
             'if [ "$EVENT_NAME" = "push-disabled" ]; then',
             "multi-commit push: "),
            ("pull_request branch disabled",
             'if [ "$EVENT_NAME" = "pull_request" ]; then',
             'if [ "$EVENT_NAME" = "pull_request-disabled" ]; then',
             "pull request: "),
            ("all-zero before SHA read as a base",
             'if [ -z "${PUSH_BEFORE//0/}" ]; then',
             'if [ -z "${PUSH_BEFORE}" ]; then',
             "push with an all-zero before SHA: "),
            ("EVENT_NAME rebound in the step env",
             "EVENT_NAME: ${{ github.event_name }}",
             "EVENT_NAME: ${{ github.event.action }}",
             "step header "),
            ("extra cannot-evaluate diagnostic on the pull_request branch",
             'python3 -I -B tools/check_baseline_pin.py --base "HEAD^1"',
             'echo "CANNOT EVALUATE: an unexpected diagnostic on a successful run"\n'
             '            python3 -I -B tools/check_baseline_pin.py --base "HEAD^1"',
             "pull request: "),
        )
        for label, old, new, want_prefix in base_mutants:
            if step_start == -1 or step_end == -1:
                failures.append("48 fixture drift: " + label)
                continue
            step = base_ci[step_start:step_end]
            if step.count(old) != 1:
                failures.append("48 fixture drift: " + label)
                continue
            mutant = base_ci[:step_start] + step.replace(old, new, 1) + base_ci[step_end:]
            got = baseline_base_selection_problems(mutant)
            if not any(problem.startswith(want_prefix) for problem in got):
                failures.append("48 runtime mutant was not caught: {} (got {!r})".format(
                    label, got))

    # 49: each runner (tools/run_all_checks.sh and the standalone
    # opf/tools/run_all_checks.sh) refuses every argument before its first gate. The
    # live runner, copied into a scratch tree at its own relative path with every
    # gate a stub, is started with each argument list in ARGUMENT_REFUSAL_CALLS and
    # must exit 2 with nothing on stdout, no gate launched and the one usage line on
    # stderr naming the first argument (argument_refusal_problems). The
    # fail-without-the-change leg removes the refusal line
    # (LOCAL_ARGUMENT_REFUSAL_LINE), the runner as it was when it ignored every
    # argument and ran the whole roster or subset, and requires every argument list
    # to be reported. The grammar (for the standalone runner, after
    # adapt_standalone_runner) admits the line only at top level before the first
    # gate: the same line moved after the first gate line, or into the local
    # runner's gitleaks failure branch, is refused. The standalone runner has no
    # if branch outside its terminal summary, and the line inserted there is refused
    # even when the position rule admits it anywhere, so that leg could not show the
    # rule: the standalone runner has the first-gate leg only. Each leg here turns
    # red when the position rule admits the line anywhere.
    count += 2
    refusal_branches = (
        (LOCAL_SOURCE, "inside the gitleaks failure branch", "    gitleaks_rc=$?\n"),
        (STANDALONE_SOURCE, None, None),
    )
    for relative, branch_label, branch_anchor in refusal_branches:
        # The live runner's behaviour is judged first and on its own, so a runner
        # that lost the refusal line fails here at runtime, not only on the count.
        refusal_runner, refusal_diagnostic = read_runner_text(ROOT / relative, relative)
        if refusal_diagnostic is not None:
            failures.append("49 cannot read {}: {!r}".format(relative, refusal_diagnostic))
            continue
        live_refusal = argument_refusal_problems(refusal_runner, relative)
        if live_refusal:
            failures.append("49 live runner {}: {}".format(relative, live_refusal))
        if grammar_diagnostics(refusal_runner, relative):
            failures.append("49 live runner {} refused by the grammar".format(relative))
        if refusal_runner.count(LOCAL_ARGUMENT_REFUSAL_LINE + "\n") != 1:
            failures.append("49 binding drift: {} does not hold exactly one "
                            "line {!r}".format(relative, LOCAL_ARGUMENT_REFUSAL_LINE))
            continue
        flipped = refusal_runner.replace(LOCAL_ARGUMENT_REFUSAL_LINE + "\n", "", 1)
        flipped_problems = argument_refusal_problems(flipped, relative)
        reported = {problem.split(":", 1)[0] for problem in flipped_problems}
        expected = {" ".join(repr(argument) for argument in arguments)
                    for arguments in ARGUMENT_REFUSAL_CALLS}
        if reported != expected:
            failures.append("49 {} without the refusal line: not red for every "
                            "argument list (reported {}, expected {})".format(
                                relative, sorted(reported), sorted(expected)))
        if grammar_diagnostics(flipped, relative):
            failures.append("49 fixture drift: {} without the refusal line is "
                            "refused by the grammar, so the moved-line legs prove "
                            "nothing".format(relative))
        first_gate = re.search(r"^run_gate .*\n", flipped, re.M)
        legs = [("after the first gate line",
                 None if first_gate is None else first_gate.end())]
        if branch_anchor is not None:
            branch = flipped.find(branch_anchor)
            legs.append((branch_label,
                         None if branch == -1 else branch + len(branch_anchor)))
        for label, at in legs:
            if at is None:
                failures.append("49 fixture drift: {} {}".format(relative, label))
                continue
            moved = flipped[:at] + LOCAL_ARGUMENT_REFUSAL_LINE + "\n" + flipped[at:]
            if not any(diagnostic.code == "unclassified-line"
                       for diagnostic in grammar_diagnostics(moved, relative)):
                failures.append("49 grammar admitted the refusal line in {} {}".format(
                    relative, label))

    # 50: the local runner's parallel dispatch (PARALLEL_DISPATCH_BLOCK). The live
    # runner, copied into a scratch tree with every gate a stub
    # (parallel_dispatch_problems), must at width 2 run its first two gates at once
    # (observed as an overlap: the first gate sees the second start while it still
    # runs, never by timing), print every header in roster order with each gate's own
    # output right under it, keep each gate's stderr off its stdout and on its stderr in
    # roster order, start each gate once, name a failing gate and fail the
    # run, and leave nothing in its TMPDIR; at width 1 it must show no overlap and pass
    # in roster order with the same streams; and it must refuse each PARALLEL_BAD_WIDTHS
    # value with exit 2.
    # At width 2 it must never run three gates at once (cap), must run baseline-pin
    # alone (alone), must name a gate killed by SIGTERM with exit 143 (killed) and a
    # gate whose capture cannot be read (unreadable); unset, the width must be nproc
    # divided by PARALLEL_DEFAULT_CPU_SHARE (default); on SIGTERM or SIGINT, leading
    # its own process group, it must stop the started gates and exit 143 or 130 with
    # no RESULT line and nothing left (interrupt); not leading it, it must stop each
    # started gate's own process (interrupt-member) and the one launched but not yet
    # counted (window), and a subshell that took the SIGTERM without effect must not start
    # its gate (early), also when it looks for the file stop right after the signal
    # (ahead), and must have SIGTERM at its default right before it starts it
    # (handling); no gate that ignores SIGTERM may outlast the runner (outlast), and a gate
    # that the file stop kept from starting must fail the run (preset); a SIGKILL to the
    # process group of the runner started in a new session must leave no gate running (kill, the gate recorder's timeout), also when
    # the runner inherits job control through an exported SHELLOPTS=monitor; and a
    # background gate must not ignore SIGINT (sigint). The interrupt legs send the
    # signal to the runner this vector itself started, and the kill leg to the process
    # group of that runner's new session, never to another process.
    # Each fail-without-the-change leg edits the live runner in memory and requires
    # its own problem: run_gate never dispatching in the background (overlap), gate
    # output streamed as it runs instead of collected in roster order (order), a gate's
    # stderr captured with its stdout (stream and nothing else) or its captured stderr
    # never printed (stream), the width-1 path sending a gate's stderr to stdout
    # (serial-stream), the stderr replay skipped after an unreadable stdout capture
    # (unreadable-stderr),
    # gate_collect not naming a failing gate (failure), the EXIT trap gone (cleanup),
    # the width check gone (every bad width), -ge made -gt (cap), the baseline-pin
    # exception gone (alone), a status above 128 read as 0 (killed), the unreadable
    # branch gone (unreadable), the default share line gone (default-cap and
    # default-small), both signal traps gone (interrupt left, for each signal), the
    # SIGTERM to the runner's process group gone or its branch never taken (interrupt
    # left), the SIGTERM to each gate's process gone (interrupt-member stop), the
    # SIGTERM to the uncounted last launch gone (window stop and early unnoted), the
    # subshell's look for the file stop gone or that file never made (early start), that file
    # made after the signals (ahead start), gate_stop's wait gone, or for the first gate or
    # the last launch only (outlast alive), or without ids (outlast ids), a gate never started
    # read as a pass (preset), an EXIT trap set before the SIGTERM trap (handling), set -m
    # restored before the launch (kill left), the set +m line gone (kill-monitor left) and the
    # subshell's SIGINT reset gone (sigint).
    # The handling leg must also read whole signal sets as clean, and call a cut, an empty
    # and a glued one unread (handling-unread).
    # The grammar legs require the live
    # runner to carry no dispatch diagnostic and refuse the runner without each of the
    # three required gate_drain lines, with a later run_gate() definition, and with an
    # edited block line.
    count += 1
    dispatch_runner, dispatch_diagnostic = read_runner_text(LOCAL_PATH, LOCAL_SOURCE)
    if dispatch_diagnostic is not None:
        failures.append("50 cannot read {}: {!r}".format(LOCAL_SOURCE, dispatch_diagnostic))
    else:
        live_dispatch = parallel_dispatch_problems(dispatch_runner)
        if live_dispatch:
            failures.append("50 live runner: {}".format(live_dispatch))
        if any(item.code.startswith("parallel-dispatch")
               for item in extract_local(dispatch_runner).diagnostics):
            failures.append("50 live runner refused by the dispatch grammar")
        stop_line = '  [ ! -d "$gate_dir" ] || true >"$gate_dir/stop"\n'
        signals = dispatch_runner.partition(stop_line)[2].partition("  wait ")[0]
        stop_wait = '  wait "${gate_pids[@]:gate_next}" ${!:+"$!"} 2>/dev/null\n'
        runtime_legs = (
            ("background dispatch removed", "overlap", ("parallel",),
             'if [ "$gate_width" -gt 1 ] && [ "$name" != "baseline-pin" ]; then\n',
             "if false; then\n"),
            ("output streamed, not collected", "order", ("parallel",),
             '"$@" ) </dev/null >"$gate_dir/$gate_count.out" 2>"$gate_dir/$gate_count.err" &\n',
             '"$@" ) </dev/null 2>"$gate_dir/$gate_count.err" | tee "$gate_dir/$gate_count.out" &\n'),
            # A gate's stderr captured with its stdout and so printed on the runner's
            # stdout, and a gate's captured stderr never printed.
            # The .err capture is still created (empty), so only the stream contract
            # breaks: this leg must report "stream" and nothing else.
            ("gate stderr captured onto stdout", "stream", ("parallel",),
             '"$@" ) </dev/null >"$gate_dir/$gate_count.out" 2>"$gate_dir/$gate_count.err" &\n',
             '"$@" ) </dev/null >"$gate_dir/$gate_count.out" 2>&1 & : >"$gate_dir/$gate_count.err"\n'),
            ("captured gate stderr not printed", "stream", ("parallel",),
             '  cat -- "$gate_dir/$gate_next.err" >&2 || unread=1\n', ""),
            # The width-1 path sending a gate's stderr to the runner's stdout.
            ("serial gate stderr onto stdout", "serial-stream", ("serial",),
             '  if "$@"; then :; else\n', '  if "$@" 2>&1; then :; else\n'),
            # The stderr replay skipped when the stdout replay fails.
            ("stderr replay skipped after an unreadable stdout capture", "unreadable-stderr",
             ("unreadable",),
             '  cat -- "$gate_dir/$gate_next.out" || unread=1\n'
             '  cat -- "$gate_dir/$gate_next.err" >&2 || unread=1\n',
             '  cat -- "$gate_dir/$gate_next.out" && cat -- "$gate_dir/$gate_next.err" >&2'
             ' || unread=1\n'),
            ("failing gate not named", "failure", ("parallel",),
             'elif [ "$rc" -ne 0 ]; then\n', "elif false; then\n"),
            ("EXIT trap removed", "cleanup", ("parallel",),
             "  trap 'rm -rf -- \"$gate_dir\"' EXIT\n", ""),
            ("width check removed", "width 'x'", ("widths",),
             "  '' | 0* | *[!0-9]* | ??????????*)\n", "  __never__)\n"),
            ("one gate more than the width", "cap", ("cap",),
             'while [ $((gate_count - gate_next)) -ge "$gate_width" ]; do\n',
             'while [ $((gate_count - gate_next)) -gt "$gate_width" ]; do\n'),
            ("baseline-pin dispatched in the background", "alone", ("alone",),
             'if [ "$gate_width" -gt 1 ] && [ "$name" != "baseline-pin" ]; then\n',
             'if [ "$gate_width" -gt 1 ]; then\n'),
            ("a signal-killed gate read as a pass", "killed", ("killed",),
             'wait "${gate_pids[$gate_next]}" || rc=$?\n',
             'wait "${gate_pids[$gate_next]}" || rc=$?\n'
             '  [ "$rc" -le 128 ] || rc=0\n'),
            ("the unreadable-capture branch removed", "unreadable", ("unreadable",),
             '  if [ "$unread" -ne 0 ]; then\n', "  if false; then\n"),
            ("the default width nproc, undivided", "default-cap", ("default",),
             "  gate_cpu_share={}\n".format(PARALLEL_DEFAULT_CPU_SHARE), ""),
            ("the INT and TERM traps removed", "interrupt-SIGTERM-left", ("interrupt",),
             "trap 'gate_stop 130' INT\ntrap 'gate_stop 143' TERM\n", ""),
            # The traps kept but gate_stop, leading its process group, signalling no
            # gate: its wait then outlasts every stub's hold, which records "T ".
            ("gate_stop's SIGTERM to the runner's process group removed",
             "interrupt-SIGTERM-left", ("interrupt", "early"),
             '    kill -s TERM -- "-$$"\n', "    :\n"),
            # gate_stop signalling each gate's own process even when the runner leads
            # its process group: the gate ends, but the hold its stub started in a
            # child process outlives it.
            ("gate_stop's process group branch never taken", "interrupt-SIGTERM-left",
             ("interrupt",),
             '  if kill -0 -- "-$$" 2>/dev/null; then\n', "  if false; then\n"),
            # gate_stop, not leading its process group, signalling no gate: its wait
            # outlasts the holds, which record "T " before the runner exits.
            ("gate_stop's SIGTERM to each gate removed", "interrupt-member-SIGTERM-stop",
             ("interrupt-member",),
             '      kill -s TERM -- "${gate_pids[$index]}" 2>/dev/null\n', "      :\n"),
            # A signal between a launch and its count: without the last-launch kill the
            # uncounted gate is never stopped, and in the early leg never notes a signal.
            ("the uncounted last launch not signalled", "window-stop", ("window", "early"),
             '      kill -s TERM -- "$!" 2>/dev/null\n', "      :\n"),
            # A SIGTERM that the new subshell takes without effect: without its look for
            # the file stop, or without that file, it starts its gate after the stop.
            ("the subshell's look for the stop file removed", "early-start", ("early",),
             '[ ! -e "$gate_dir/stop" ] || exit 143; ', ""),
            ("the stop file never made", "early-start", ("early",), stop_line, ""),
            # The file stop made after the signals: the subshell looks for it before it is there.
            ("the stop file made after the signals", "ahead-start", ("ahead",),
             stop_line + signals, signals + stop_line),
            # A wait that is gone or too short leaves a gate running after the runner has
            # exited; a wait without ids is seen only by what it is given.
            ("gate_stop's wait removed", "outlast-alive", ("outlast",), stop_wait, "  :\n"),
            ("gate_stop waiting for the first gate only", "outlast-alive", ("outlast",),
             stop_wait, '  wait "${gate_pids[gate_next]}" 2>/dev/null\n'),
            ("gate_stop waiting for the last launch only", "outlast-first-alive", ("outlast",),
             stop_wait, '  wait "$!" 2>/dev/null\n'),
            ("gate_stop waiting without ids", "outlast-ids", ("outlast",),
             stop_wait, "  wait 2>/dev/null\n"),
            # The file stop there without a signal: exit 0 would read every gate that never
            # started as a pass.
            ("a gate never started read as a pass", "preset", ("preset",),
             "|| exit 143; ", "|| exit 0; "),
            # An EXIT trap already there when the SIGTERM trap is set.
            ("an EXIT trap set before the SIGTERM trap", "handling", ("handling",),
             "trap 'gate_stop 143' TERM\n", "trap : EXIT\ntrap 'gate_stop 143' TERM\n"),
            # Each gate in its own process group again (set -m around the launch): the
            # SIGKILL to the runner's process group misses every gate.
            ("a gate launched in its own process group", "kill-left", ("kill",),
             "    ( trap - INT QUIT; ", "    set -m\n    ( trap - INT QUIT; "),
            # Without the explicit set +m, job control inherited through an exported
            # SHELLOPTS=monitor stays on and gives each gate its own process group,
            # which the SIGKILL to the runner's process group misses.
            ("job control inherited on, not turned off", "kill-monitor-left", ("kill",),
             "gate_pids=()\nset +m\n", "gate_pids=()\n"),
            # Without the subshell's trap reset, a background gate ignores SIGINT, as
            # bash leaves it without job control.
            ("a gate left ignoring SIGINT", "sigint", ("sigint",),
             "( trap - INT QUIT; ", "( "),
        )
        for label, want, legs, old, new in runtime_legs:
            if dispatch_runner.count(old) != 1:
                failures.append("50 flip fixture drift: {}".format(label))
                continue
            got = parallel_dispatch_problems(dispatch_runner.replace(old, new, 1), legs)
            if want not in got:
                failures.append("50 flip not caught: {} (want {!r}, got {!r})".format(
                    label, want, got))
            if label == "gate stderr captured onto stdout" and got != [want]:
                failures.append("50 flip not exact: {} (want only {!r}, got {!r})".format(
                    label, want, got))
            if label == "width check removed" and len(got) != len(PARALLEL_BAD_WIDTHS):
                failures.append("50 flip: without the width check, not every bad "
                                "width was reported ({!r})".format(got))
            also = {"the default width nproc, undivided": ("default-small",),
                    "the INT and TERM traps removed": ("interrupt-SIGINT-left",),
                    "the subshell's look for the stop file removed": ("early-group-start",),
                    "the stop file never made": ("early-group-start",),
                    "the stop file made after the signals": ("ahead-group-start",),
                    "gate_stop's wait removed": ("outlast-first-alive",),
                    "gate_stop waiting without ids": ("outlast-first-ids",),
                    "the uncounted last launch not signalled": ("early-unnoted",),
                    "gate_stop's SIGTERM to the runner's process group removed":
                        ("interrupt-SIGINT-left", "early-group-unnoted"),
                    "gate_stop's process group branch never taken": ("interrupt-SIGINT-left",)}
            for extra in also.get(label, ()):
                if extra not in got:
                    failures.append("50 flip not caught: {} (want {!r}, got {!r})".format(
                        label, extra, got))
        # What the handling leg reads, given by a grep function put in the runner: whole lines
        # must read clean, so each row after the first is red for its damaged line alone.
        int_trap = "trap 'gate_stop 130' INT\n"
        blank = "0" * 16
        for label, ignored, caught, want in (
                ("whole signal sets", blank + "\\n", blank, []),
                ("a signal set cut to four digits", blank + "\\n", "0000", ["handling-unread"]),
                ("an empty signal set", "\\n", blank, ["handling-unread"]),
                ("two signal sets glued into one line", blank, blank, ["handling-unread"])):
            if dispatch_runner.count(int_trap) != 1:
                failures.append("50 handling fixture drift: {}".format(label))
                continue
            got = parallel_dispatch_problems(dispatch_runner.replace(int_trap, (
                "grep() { printf 'SigIgn:\\t" + ignored + "SigCgt:\\t" + caught + "\\n'; }\n"
                ) + int_trap, 1), ("handling",))
            if got != want:
                failures.append("50 handling misread: {} (want {!r}, got {!r})".format(
                    label, want, got))
        drain_comment = ("# Every gate still running is collected before the summary "
                         "reads failed (check_ci_parity.py requires it).\n")
        grammar_legs = (
            ("no gate_drain before the summary", "parallel-dispatch-drain",
             drain_comment + GATE_DRAIN_LINE + "\n", ""),
            ("no gate_drain before the gitleaks block", "parallel-dispatch-drain",
             GATE_DRAIN_LINE + "\n" + GITLEAKS_HEADER_ECHO + "\n",
             GITLEAKS_HEADER_ECHO + "\n"),
            ("no gate_drain before the probe block", "parallel-dispatch-drain",
             GATE_DRAIN_LINE + "\nbaseline_probe() {\n", "baseline_probe() {\n"),
            ("a run_gate() definition after the block", "parallel-dispatch-position",
             'run_gate "child-status" ',
             "run_gate() {\n" + "\n".join(EXPECTED_RUN_GATE_BODY) + "\n}\n"
             + 'run_gate "child-status" '),
            ("an edited block line", "unclassified-line",
             'while [ $((gate_count - gate_next)) -ge "$gate_width" ]; do\n',
             'while [ $((gate_count - gate_next)) -gt "$gate_width" ]; do\n'),
        )
        for label, code, old, new in grammar_legs:
            if dispatch_runner.count(old) != 1:
                failures.append("50 grammar fixture drift: {}".format(label))
                continue
            mutant = dispatch_runner.replace(old, new, 1)
            if not any(item.code == code for item in extract_local(mutant).diagnostics):
                failures.append("50 grammar admitted: {} (no {})".format(label, code))

    if failures:
        print("SELF-TEST FAIL:")
        for failure in failures:
            print("  - " + failure)
        return 1

    print(
        "SELF-TEST PASS: {} deterministic CI-parity vectors, "
        "including fail-without-the-change, passed".format(count)
    )
    return 0


def _parse_args(argv):
    parser = argparse.ArgumentParser(
        description=(
            "Compare local and GitHub Actions quality-gate members."
        )
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="run deterministic in-memory self-tests",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = _parse_args(
        sys.argv[1:] if argv is None else argv)
    if args.self_test:
        return self_test()

    report = run_paths(LOCAL_PATH, CI_PATH, extra_ci_paths=CI_WORKFLOWS[1:])
    print(render(report))
    checkout = checkout_credentials(WORKFLOWS_PATH)
    print(render_checkout(checkout))
    # The higher exit wins: cannot-evaluate (2) over a finding (1) over a pass.
    return max(report.code, checkout.code)


if __name__ == "__main__":
    raise SystemExit(main())
