#!/usr/bin/env bash
# Run every quality gate. Gates start in roster order, at most the gate width at once (see the
# parallel dispatch below), and their output and failures print in roster order.
# Never pipe this to a truncating sink: a masked exit code defeats the gate.
set -uo pipefail
# This runner takes no arguments. Any argument (a mistaken --help included) is refused here, with a
# usage message on stderr naming the first argument given (one line unless that argument holds a
# newline), with exit 2 and before any gate runs, rather than silently ignored while the whole suite
# runs. check_ci_parity.py admits this line only at top level before the first gate
# (LOCAL_ARGUMENT_REFUSAL_LINE), and its self-test vector 49 runs this runner with arguments and holds
# a copy without this line red.
[ "$#" -eq 0 ] || { printf "usage: run_all_checks.sh takes no arguments; refused argument: '%s'\n" "$1" >&2; exit 2; }
# The repository root, resolved in checked steps: a dirname that fails or prints nothing exits 2 here,
# before any gate, rather than leaving the runner in the calling directory's parent or at /. CDPATH is
# cleared for the cd, as in opf/enforcement/ci/opf-ci.sh: a relative start (tools/run_all_checks.sh)
# would otherwise resolve through a CDPATH entry holding a tools directory and run that tree's gates.
dir=$(dirname -- "$0") || exit 2
[ -n "$dir" ] || exit 2
CDPATH= cd -- "$dir/.." || exit 2

# Every gate below launches isolated: `python3 -I -B tools/<gate>.py`. `-I` (isolated mode) drops the
# script's own directory from sys.path so a tool-written sibling (a stray tools/os.py) cannot shadow a
# stdlib import and neuter a gate; the check_python_launcher_isolation gate enforces this across the
# roster. `-I` implies `-E`, which makes the export below ineffective for the gate itself, so `-B`
# carries the bytecode suppression per step. The export remains only for any non-isolated grandchild a
# gate may spawn (which does not inherit `-I`).
# The portability gate now enumerates the git-tracked shippable surface, so a stray ignored
# __pycache__/*.pyc artefact no longer trips it. PYTHONDONTWRITEBYTECODE=1 remains tree hygiene: a gate
# runner reports the tree without littering it. Do NOT blanket `git clean` ignored paths, which
# would also delete unrelated local files (a stray .venv, .idea, or node_modules); this runner never
# auto-sweeps.
export PYTHONDONTWRITEBYTECODE=1

failed=0
notrun=0
# Gate output does not carry the runner's gate label, so each failure is named under the gate's own
# header and the names are listed again before RESULT: FAIL; a failing suite never needs a hand re-run
# to find it.
failed_names=""

# Parallel dispatch. The gate width is RUN_ALL_CHECKS_WIDTH, a positive integer of at most 9 digits,
# or, when that variable is unset, the number nproc prints divided by 4, rounded down (a quotient of
# 0 or 1, from an nproc below 8, runs the gates one at a time as width 1 does). nproc prints the
# processing units available to this process, which is not always the CPU count: an nproc can honour
# OMP_NUM_THREADS or OMP_THREAD_LIMIT, or a CPU affinity mask, so set RUN_ALL_CHECKS_WIDTH where that
# matters. The 4 is gate_cpu_share: a config shard gate runs up to 4 suite members at once (the
# ThreadPoolExecutor of max_workers=4 in tools/selftest_git_fixture_env.py), and that file records
# members reaching their fixed bounds under load, so the default aims to keep running members near
# the number nproc prints. It does not bound them by it: a member can start more processes, and at
# width 1 a config shard gate still runs up to 4 members, more than an nproc below 4 prints. That
# share is an estimate from those sources: no run here measured load or time at any width. The
# override is not divided. Any other value (empty, zero, a sign, a leading zero, a non-digit, a
# tenth digit; for an unset variable, an nproc printing such a value) or a failing nproc exits 2
# here with a message on stderr, before any gate runs. At width 1 every gate runs in the
# foreground, one after another, its output going straight to this runner's stdout and stderr, as
# before, and no directory is made. At a larger width run_gate starts each gate in the background,
# in a subshell that first restores the default SIGINT and SIGQUIT handling (bash makes a background
# command of a shell without job control ignore both, and a gate would pass that on to every process
# it starts). Job control is off: set +m, the line just before the gate_collect definition below
# and so before any gate starts, turns it off even when it arrives on (an exported SHELLOPTS naming monitor turns
# it on in a non-interactive bash, and with it on every gate would get a process group of its own).
# So each gate, at any width, stays in this runner's process group: a
# signal sent to that group, such as the SIGKILL the gate recorder sends to the process group of the
# runner it starts in a new session, or a terminal interrupt when this runner is in the terminal's
# foreground process group, reaches every gate and every process a gate started in that group. At
# most the width are started and not yet collected, and each one's stdout and stderr go to two files
# of its own in a mktemp -d directory that this runner's EXIT trap removes (a signal bash does not
# trap, such as SIGKILL, can end the runner before it runs, leaving the directory). A stop that lands
# while the directory is being made can leave it behind, and a SIGINT there can be lost, so that the
# run goes on to its end. A signal to the whole group while the EXIT trap removes the directory can
# leave it behind too. On SIGINT or SIGTERM gate_stop ignores both
# from then on. At a width above 1 it then makes the file stop in that
# directory, before it sends any signal: a subshell that has just started still has this runner's
# signal handlers, and a SIGTERM that reaches it then is lost. So each subshell, which has the default
# SIGTERM handling by its first command, looks for that file before it starts its gate, and exits 143
# without starting it when the file is there; a SIGTERM that comes later ends the subshell or its gate.
# The EXIT trap is set after the SIGTERM trap for this: set before it, in bash 5.3.9, it left every
# subshell with a SIGTERM handler of bash's own, and a SIGTERM just before the gate started was lost.
# If the file cannot be made, a SIGTERM can still be lost there, and the wait below then lasts until
# that gate ends. When this runner leads its own process group (a
# process group whose id is this runner's process id exists, as when the recorder starts it in a new
# session or an interactive shell runs it as a job), gate_stop sends SIGTERM to that whole group,
# which holds every started gate and every process a gate started in it, and also any other process
# in that group, such as another command of a pipeline this runner leads. Otherwise it sends SIGTERM
# to the process of each started gate not yet collected, and to the last process this runner started
# in the background when that is not the last one recorded (a signal between a launch and its
# record); a process such a gate started is then not signalled and can outlive the runner, and a
# gate that has ended and been reaped by bash but not yet collected leaves its id free for reuse, so
# in that window the SIGTERM could reach an unrelated process that took the id. gate_stop then waits
# for each started gate not yet collected and for that last process, by process id (a wait without
# ids was seen to repeat an error without end, in bash 5.3.9, after a SIGINT or SIGTERM that came as
# a gate ended), and exits 130 or 143; it prints no RESULT line. A stop that comes after
# the RESULT line was printed ends with 130 or 143 behind that line. A process a gate moves to
# another process group or session is not signalled unless that gate stops it on SIGTERM. A gate
# running in the foreground (every gate at width 1, and baseline-pin) gets a terminal interrupt
# itself; and bash runs a trap for a signal that arrives while it waits for a foreground command only
# once that command has ended, so a SIGTERM sent to this runner alone then waits for that gate to
# finish. Such a gate can also miss a signal to the whole group just after its launch; the runner then
# waits for it.
# gate_collect waits for the oldest uncollected gate and prints its captured stdout on this runner's
# stdout under its --- name --- header, then its captured stderr on this runner's stderr (even when
# the stdout capture could not be read; either capture unreadable names the gate failed), then the
# blank line, updating failed and failed_names as the serial run does, so output and failure names
# keep roster order. A gate's stderr thus stays on stderr as at width 1, but at a larger width the
# order of its stdout and stderr lines relative to each other is not kept. Collection is in roster
# order: a slot a later gate frees is not refilled until every earlier gate is collected, so one
# long gate can leave other slots idle. The
# width bounds gates, not the processes a gate starts, and a background gate reads its standard
# input from /dev/null (redirected on its launch line). baseline-pin always runs alone in the
# foreground after every started gate is collected, because the probe block below reads failed_names
# right after it; gate_drain also runs before the gitleaks block, the probe block and the summary.
# check_ci_parity.py admits this block only as its exact reviewed text (PARALLEL_DISPATCH_BLOCK) and
# requires gate_drain directly before each of those three places.
gate_cpu_share=1
if [ -n "${RUN_ALL_CHECKS_WIDTH+set}" ]; then
  gate_width=$RUN_ALL_CHECKS_WIDTH
else
  gate_width=$(nproc) || { echo "run_all_checks.sh: nproc failed; set RUN_ALL_CHECKS_WIDTH to a positive integer" >&2; exit 2; }
  gate_cpu_share=4
fi
case $gate_width in
  '' | 0* | *[!0-9]* | ??????????*)
    printf "run_all_checks.sh: the gate width must be a positive integer of at most 9 digits (RUN_ALL_CHECKS_WIDTH, or nproc when it is unset); refused: '%s'\n" "$gate_width" >&2
    exit 2
    ;;
esac
gate_width=$((gate_width / gate_cpu_share))
gate_dir=
gate_count=0
gate_next=0
gate_names=()
gate_pids=()
set +m

gate_collect() {
  local name="${gate_names[$gate_next]}"
  local rc=0
  local unread=0
  wait "${gate_pids[$gate_next]}" || rc=$?
  echo "--- ${name} ---"
  cat -- "$gate_dir/$gate_next.out" || unread=1
  cat -- "$gate_dir/$gate_next.err" >&2 || unread=1
  if [ "$unread" -ne 0 ]; then
    failed=1
    failed_names="${failed_names:+${failed_names}, }${name}"
    echo "GATE FAILED: ${name} (its captured output could not be read; exit ${rc})"
  elif [ "$rc" -ne 0 ]; then
    failed=1
    failed_names="${failed_names:+${failed_names}, }${name}"
    echo "GATE FAILED: ${name} (exit ${rc})"
  fi
  echo
  gate_next=$((gate_next + 1))
}

gate_drain() {
  while [ "$gate_next" -lt "$gate_count" ]; do
    gate_collect
  done
}

gate_stop() {
  trap '' INT TERM
  [ ! -d "$gate_dir" ] || true >"$gate_dir/stop"
  if kill -0 -- "-$$" 2>/dev/null; then
    kill -s TERM -- "-$$"
  else
    local index=$gate_next
    local last=
    while [ "$index" -lt "$gate_count" ]; do
      kill -s TERM -- "${gate_pids[$index]}" 2>/dev/null
      index=$((index + 1))
    done
    [ "$gate_count" -eq 0 ] || last=${gate_pids[gate_count - 1]}
    if [ -n "${!:-}" ] && [ "$!" != "$last" ]; then
      kill -s TERM -- "$!" 2>/dev/null
    fi
  fi
  wait "${gate_pids[@]:gate_next}" ${!:+"$!"} 2>/dev/null
  echo "INTERRUPTED: run_all_checks.sh stopped by a signal; every started gate not yet collected was sent SIGTERM; no result" >&2
  exit "$1"
}
trap 'gate_stop 130' INT
trap 'gate_stop 143' TERM
if [ "$gate_width" -gt 1 ]; then
  gate_dir=$(mktemp -d) || exit 2
  [ -n "$gate_dir" ] || exit 2
  trap 'rm -rf -- "$gate_dir"' EXIT
fi

run_gate() {
  local name="$1"; shift
  if [ "$gate_width" -gt 1 ] && [ "$name" != "baseline-pin" ]; then
    while [ $((gate_count - gate_next)) -ge "$gate_width" ]; do
      gate_collect
    done
    gate_names[gate_count]=$name
    ( trap - INT QUIT; [ ! -e "$gate_dir/stop" ] || exit 143; "$@" ) </dev/null >"$gate_dir/$gate_count.out" 2>"$gate_dir/$gate_count.err" &
    gate_pids[gate_count]=$!
    gate_count=$((gate_count + 1))
    return 0
  fi
  gate_drain
  echo "--- ${name} ---"
  if "$@"; then :; else
    local rc=$?
    failed=1
    failed_names="${failed_names:+${failed_names}, }${name}"
    echo "GATE FAILED: ${name} (exit ${rc})"
  fi
  echo
}

# Child exit status first: with SIGCHLD ignored by whatever started this runner, every Python gate below
# would read its own failed children as passes. bash reads the probe's refusal correctly but cannot reset
# the inherited ignore for its children, so the probe is a gate member, not a reset: its exit 2 sets
# failed, and the run ends RESULT: FAIL whatever later gates print. check_child_status_coverage.py holds
# this line first.
run_gate "child-status" python3 -I -B tools/_child_status.py
run_gate "child-status-selftest" python3 -I -B tools/check_selftest_execution.py --suite child-status-selftest
run_gate "child-status-coverage-selftest" python3 -I -B tools/check_selftest_execution.py --suite child-status-coverage-selftest
run_gate "child-status-coverage" python3 -I -B tools/check_child_status_coverage.py
run_gate "secrets"   python3 -I -B tools/check_secrets.py
run_gate "secrets-selftest" python3 -I -B tools/check_secrets.py --self-test

# gitleaks is a second, independent secret gate, and it is required whenever this full runner runs.
# A member head gets no Quality run: its evidence is its named suites plus every generated-file
# --check and the manifest check, and the train pull request's Quality run on the identical tree is
# the standing full evidence. If gitleaks is not installed locally its scan cannot run, and the
# gitleaks-pin gate below fails the run rather than letting it pass without the scan.
# A no-root user install (the recommended non-root path) lands in ~/.local/bin, which a
# non-login shell may not carry on PATH; fall back to it ONLY when the normal lookup fails,
# and append rather than prepend, so an on-PATH gitleaks keeps precedence and a user-local
# binary can never shadow it (nor shift resolution of the later gates).
gate_drain
echo "--- secrets (gitleaks) ---"
if ! command -v gitleaks >/dev/null 2>&1 && [ -n "${HOME:-}" ] && [ -x "$HOME/.local/bin/gitleaks" ]; then
  PATH="$PATH:$HOME/.local/bin"
fi
if command -v gitleaks >/dev/null 2>&1; then
  if gitleaks dir . --no-banner --redact --exit-code 1; then
    echo "PASS: gitleaks found no leaks"
  else
    gitleaks_rc=$?
    failed=1
    failed_names="${failed_names:+${failed_names}, }secrets (gitleaks)"
    echo "GATE FAILED: secrets (gitleaks) (exit ${gitleaks_rc})"
  fi
else
  echo "MISSING: gitleaks is not on PATH locally, so its scan cannot run here, and the"
  echo "  gitleaks-pin gate below fails this run. Install the pinned version to fix it:"
  echo "  see the pinned version and checksum in .github/workflows/quality.yml"
  notrun=1
fi
echo
# The pinned gitleaks is required locally: the gate fails the run when no gitleaks is on PATH (after the
# ~/.local/bin fallback above) or the one on PATH reports another version than the Secrets (gitleaks)
# step of quality.yml pins. CI runs only its self-test (a ci-parity exception): the CI step downloads
# and verifies the pinned binary itself.
run_gate "gitleaks-pin-selftest" python3 -I -B tools/check_gitleaks_pin.py --self-test
run_gate "gitleaks-pin" python3 -I -B tools/check_gitleaks_pin.py
run_gate "leaks"     python3 -I -B tools/check_leaks.py
run_gate "leaks-selftest" python3 -I -B tools/check_leaks.py --self-test
run_gate "msg-leaks-selftest" python3 -I -B tools/check_msg_leaks.py --self-test  # real scan needs CI event context
run_gate "portability-selftest" python3 -I -B tools/check_portability.py --self-test
run_gate "portability" python3 -I -B tools/check_portability.py
run_gate "derived-command-parameters-selftest" python3 -I -B tools/check_derived_command_parameters.py --self-test
run_gate "derived-command-parameters" python3 -I -B tools/check_derived_command_parameters.py
run_gate "relied-exit-pipes-selftest" python3 -I -B tools/check_relied_exit_pipes.py --self-test
run_gate "relied-exit-pipes" python3 -I -B tools/check_relied_exit_pipes.py
run_gate "dashes"    python3 -I -B tools/check_no_dashes.py
run_gate "dashes-selftest" python3 -I -B tools/check_no_dashes.py --self-test
run_gate "dashes-default-parity" python3 -I -B tools/check_no_dashes.py --default-parity
run_gate "links-selftest" python3 -I -B tools/check_links.py --self-test
run_gate "links"     python3 -I -B tools/check_links.py
run_gate "site-selftest" python3 -I -B tools/check_selftest_execution.py --suite site-selftest
run_gate "site"      python3 -I -B tools/check_site.py
run_gate "site-scope-selftest" python3 -I -B tools/ci_site_scope.py --self-test
run_gate "overclaim-selftest" python3 -I -B tools/check_overclaim.py --self-test
run_gate "overclaim" python3 -I -B tools/check_overclaim.py
run_gate "license-qual-selftest" python3 -I -B tools/check_license_qualification.py --self-test
run_gate "license-qual" python3 -I -B tools/check_license_qualification.py
run_gate "footer-selftest" python3 -I -B tools/check_footer.py --self-test
run_gate "footer" python3 -I -B tools/check_footer.py
# Repository-only assertion lives outside the shipped tooling.
run_gate "newtab-repo-contract" python3 -I -B .github/check_newtab_contract.py
run_gate "newtab-selftest" python3 -I -B tools/check_newtab.py --self-test
run_gate "newtab" python3 -I -B tools/check_newtab.py
run_gate "site-versions-selftest" python3 -I -B tools/check_site_versions.py --self-test
run_gate "site-versions" python3 -I -B tools/check_site_versions.py
run_gate "draft-site-selftest" python3 -I -B tools/gen_draft_site.py --self-test
run_gate "draft-site-drift" python3 -I -B tools/gen_draft_site.py --check
run_gate "baseline-pin-selftest" python3 -I -B tools/check_selftest_execution.py --suite baseline-pin-selftest
# --local-base refs/remotes/origin/main runs the base-coupling leg against the fork point of HEAD and the
# commit that exact ref points at (the git merge-base form of check_version_monotonicity.py's default base,
# which reads the short name origin/main instead). The full ref name is required: a tag or local branch named
# origin/main would win over the short name. This runner never fetches (it does not touch the network). The
# decision is the gate's own: check_baseline_pin.py --probe-local-base runs the same --local-base reads under
# the same scrubbed git environment (no inherited GIT_DIR or other GIT_ variable selects the repository) and
# exits 0 when the ref is usable, 1 with nothing on stderr only when the clone genuinely lacks it and its ref
# store is shown readable and well formed, and 2 for anything else (a broken loose ref, a broken packed-refs
# line, a dangling symbolic ref, a packed-refs that is a directory or otherwise not a regular readable file, a
# reftable ref store, an unreadable object, any other git failure); --local-base takes the same decision. The flag is passed only on exit 0 with nothing on stderr. Exit 1 with nothing on
# stderr prints one NOTE line that the base comparison did not run and how to create the ref, then runs the
# gate without the flag (the gate's own no-base NOTE follows) and FAILS the run under the baseline-pin name,
# since the leg did not run. The one opt-out is BASELINE_PIN_ALLOW_NO_BASE=1 in this runner's environment
# (for example BASELINE_PIN_ALLOW_NO_BASE=1 tools/run_all_checks.sh): with it, and only on that genuine
# absence, the run is not failed for the missing comparison, so it can end RESULT: PASS without the leg. Any
# other outcome (output on stderr, or an exit other than 0 or 1) is never read as absence: it fails the run
# under the baseline-pin name, opt-out or not. The block sets baseline_fetch to 1 only on that genuine absence (0
# otherwise, whatever the environment held), and a run that then fails prints the fetch command first in its summary.
# The probe runs as a plain command inside the baseline_probe function, so its python3 sits in a command-word
# position check_python_launcher_isolation.py resolves; the command substitution calls only the function, keeps
# the probe's stderr, discards its stdout and leaves the probe's exit status in $?. The function writes one "."
# on stderr after the probe and the runner removes it, so a probe stderr of only line feeds (which a command
# substitution would otherwise strip to nothing) still reads as output on stderr.
# check_ci_parity.py admits this block only as its exact reviewed text (BASELINE_PROBE_BLOCK).
gate_drain
baseline_probe() {
  python3 -I -B tools/check_baseline_pin.py --probe-local-base refs/remotes/origin/main
  local baseline_probe_status=$?
  printf '.' >&2
  return "$baseline_probe_status"
}
baseline_probe_err=$(baseline_probe 2>&1 >/dev/null)
baseline_probe_rc=$?
baseline_probe_err=${baseline_probe_err%.}
baseline_fetch=0
if [ "$baseline_probe_rc" -eq 0 ] && [ -z "$baseline_probe_err" ]; then
  run_gate "baseline-pin" python3 -I -B tools/check_baseline_pin.py --local-base refs/remotes/origin/main
elif [ "$baseline_probe_rc" -eq 1 ] && [ -z "$baseline_probe_err" ]; then
  echo "NOTE: baseline-pin base comparison did NOT RUN: this clone has no refs/remotes/origin/main; create it with git fetch origin main:refs/remotes/origin/main"
  baseline_fetch=1
  run_gate "baseline-pin" python3 -I -B tools/check_baseline_pin.py
  if [ "${BASELINE_PIN_ALLOW_NO_BASE:-}" != "1" ]; then
    failed=1
    # When the bare gate above failed, run_gate has already named baseline-pin last; name it only once.
    if [ "${failed_names##*, }" != "baseline-pin" ]; then
      failed_names="${failed_names:+${failed_names}, }baseline-pin"
    fi
    echo "GATE FAILED: baseline-pin (the base comparison did NOT RUN; fetch the ref as the NOTE above says, or set BASELINE_PIN_ALLOW_NO_BASE=1 to accept a run without it)"
    echo
  fi
else
  echo "--- baseline-pin ---"
  failed=1
  failed_names="${failed_names:+${failed_names}, }baseline-pin"
  echo "GATE FAILED: baseline-pin (check_baseline_pin.py --probe-local-base refs/remotes/origin/main exit ${baseline_probe_rc}, stderr: ${baseline_probe_err})"
  echo
fi
run_gate "palette-aiqt" python3 -I -B .baseline/check_palette.py --site aiqt --palettes site/draft/assets/baseline/palettes.css
run_gate "og-cards-selftest" python3 -I -B tools/render_og_cards.py --self-test
run_gate "og-cards-drift" python3 -I -B tools/render_og_cards.py --check
run_gate "security-txt-selftest" python3 -I -B tools/check_selftest_execution.py --suite security-txt-selftest
run_gate "security-txt" python3 -I -B tools/check_security_txt.py
run_gate "sitemap-selftest" python3 -I -B tools/check_selftest_execution.py --suite sitemap-selftest
run_gate "sitemap" python3 -I -B tools/check_sitemap.py
run_gate "headers-selftest" python3 -I -B tools/check_selftest_execution.py --suite headers-selftest
run_gate "headers" python3 -I -B tools/check_headers.py
run_gate "opf-render-selftest" python3 -I -B tools/selftest_opf_render.py
run_gate "opf-homes-selftest" python3 -I -B opf/tools/check_opf_homes.py --self-test
run_gate "opf-homes-contract" python3 -I -B opf/tools/check_opf_homes.py
# The OPF tooling self-test runs here as its named groups, a local-runner split; CI runs no group, only the
# whole self-test once. opf.py runs a group only while the groups hold every registered self-test exactly
# once. The whole run stays in the host-patch CI job (a ci-parity exception) and in opf/tools/run_all_checks.sh.
run_gate "opf-tooling-selftest-core" python3 -I -B opf/tools/opf.py --self-test-group core
run_gate "opf-tooling-selftest-adopt" python3 -I -B opf/tools/opf.py --self-test-group adopt
run_gate "opf-tooling-selftest-watchdog" python3 -I -B opf/tools/opf.py --self-test-group watchdog
run_gate "opf-journal-direct-selftest" python3 -I -B opf/tools/_journal.py --self-test
run_gate "opf-observe-direct-selftest" python3 -I -B opf/tools/_opf_observe.py --self-test
run_gate "opf-drift-selftest" python3 -I -B opf/tools/check_opf_drift.py --self-test
run_gate "opf-drift" python3 -I -B opf/tools/check_opf_drift.py
run_gate "opf-doctor-selftest" python3 -I -B opf/tools/check_opf_doctor.py --self-test
run_gate "opf-doctor" python3 -I -B opf/tools/check_opf_doctor.py
run_gate "opf-init-selftest" python3 -I -B opf/tools/check_opf_init.py --self-test
run_gate "opf-init" python3 -I -B opf/tools/check_opf_init.py
run_gate "opf-init-contract-selftest" python3 -I -B opf/tools/_opf_init_contract.py --self-test
run_gate "opf-init-contract-check-selftest" python3 -I -B opf/tools/check_opf_init_contract.py --self-test
run_gate "opf-init-contract-check" python3 -I -B opf/tools/check_opf_init_contract.py --parent-integration
run_gate "opf-record-selftest" python3 -I -B opf/tools/check_opf_record.py --self-test --red-on-revert
run_gate "opf-adopt-selftest" python3 -I -B opf/tools/_opf_adopt.py --self-test
run_gate "opf-adopt-apply-selftest" python3 -I -B opf/tools/_opf_adopt_apply.py --self-test
run_gate "opf-adopt-state-selftest" python3 -I -B opf/tools/_opf_adopt_state.py --self-test
run_gate "opf-adopt-hook-selftest" python3 -I -B opf/tools/_opf_adopt_hook.py --self-test
run_gate "opf-adopt-complete-selftest" python3 -I -B opf/tools/_opf_adopt_complete.py --self-test
run_gate "opf-import-batch-selftest" python3 -I -B opf/tools/_opf_import_batch.py --self-test
run_gate "opf-import-complete-selftest" python3 -I -B opf/tools/_opf_import_complete.py --self-test
run_gate "opf-release-history-selftest" python3 -I -B opf/tools/_opf_release_history.py --self-test
run_gate "opf-pack-manifest-selftest" python3 -I -B opf/tools/_opf_pack_manifest.py --self-test
run_gate "opf-adopt-observe-selftest" python3 -I -B opf/tools/_opf_adopt_observe.py --self-test
run_gate "opf-adopt-discover-selftest" python3 -I -B opf/tools/_opf_adopt_discover.py --self-test
run_gate "opf-prompt-pack-selftest" python3 -I -B opf/tools/check_opf_prompt_pack.py --self-test
run_gate "opf-prompt-pack" python3 -I -B opf/tools/check_opf_prompt_pack.py
run_gate "opf-enforce-platforms-selftest" python3 -I -B tools/check_opf_enforce_platforms.py --self-test
run_gate "opf-enforce-platforms" python3 -I -B tools/check_opf_enforce_platforms.py
run_gate "opf-enforce-residuals-selftest" python3 -I -B tools/check_opf_enforce_residuals.py --self-test
run_gate "opf-enforce-residuals" python3 -I -B tools/check_opf_enforce_residuals.py
run_gate "opf-oplock-selftest" python3 -I -B opf/tools/_opf_oplock.py --self-test
run_gate "opf-init-substrate-selftest" python3 -I -B opf/tools/_opf_init_substrate.py --self-test
run_gate "opf-init-builders-selftest" python3 -I -B opf/tools/_opf_init.py --self-test
run_gate "opf-init-operation-selftest" python3 -I -B opf/tools/_opf_init_operation.py --self-test
run_gate "opf-init-p0-selftest" python3 -I -B opf/tools/check_opf_init_p0.py --self-test --red-on-revert
run_gate "opf-init-observe-selftest" python3 -I -B opf/tools/check_opf_init_observe.py --self-test --red-on-revert
run_gate "opf-standalone-closure-selftest-a" python3 -I -B tools/check_opf_standalone_closure.py --self-test --ci-job opf-closure-a
run_gate "opf-standalone-closure-selftest-b" python3 -I -B tools/check_opf_standalone_closure.py --self-test --ci-job opf-closure-b
run_gate "opf-standalone-closure-selftest-c" python3 -I -B tools/check_opf_standalone_closure.py --self-test --ci-job opf-closure-c
run_gate "opf-standalone-closure-selftest-d" python3 -I -B tools/check_opf_standalone_closure.py --self-test --ci-job opf-closure-d
run_gate "opf-standalone-closure-selftest-e" python3 -I -B tools/check_opf_standalone_closure.py --self-test --ci-job opf-closure-e
run_gate "opf-standalone-closure-selftest-f" python3 -I -B tools/check_opf_standalone_closure.py --self-test --ci-job opf-closure-f
run_gate "opf-standalone-closure-a" python3 -I -B tools/check_opf_standalone_closure.py --ci-job opf-closure-a
run_gate "opf-standalone-closure-b" python3 -I -B tools/check_opf_standalone_closure.py --ci-job opf-closure-b
run_gate "opf-standalone-closure-c" python3 -I -B tools/check_opf_standalone_closure.py --ci-job opf-closure-c
run_gate "opf-standalone-closure-d" python3 -I -B tools/check_opf_standalone_closure.py --ci-job opf-closure-d
run_gate "opf-standalone-closure-e" python3 -I -B tools/check_opf_standalone_closure.py --ci-job opf-closure-e
run_gate "opf-standalone-closure-f" python3 -I -B tools/check_opf_standalone_closure.py --ci-job opf-closure-f
run_gate "aiqt-corpus-selftest" python3 -I -B tools/selftest_aiqt_corpus.py
run_gate "roadmap-drift"   python3 -I -B tools/gen_roadmap.py --check
run_gate "changelog-drift" python3 -I -B tools/gen_changelog.py --check
run_gate "versions-selftest" python3 -I -B tools/check_versions.py --self-test
run_gate "versions"        python3 -I -B tools/check_versions.py
run_gate "release-cut-selftest" python3 -I -B tools/check_release_cut.py --self-test --red-on-revert
run_gate "release-cut"          python3 -I -B tools/check_release_cut.py
run_gate "selftest-removal-selftest" python3 -I -B tools/check_selftest_execution.py --suite selftest-removal-selftest
run_gate "selftest-removal"     python3 -I -B tools/check_selftest_removal.py
run_gate "version-monotonicity-selftest" python3 -I -B tools/check_version_monotonicity.py --self-test
run_gate "version-monotonicity" python3 -I -B tools/check_version_monotonicity.py
run_gate "branch-root-selftest" python3 -I -B tools/check_branch_root.py --self-test
run_gate "branch-root"          python3 -I -B tools/check_branch_root.py --max-lag 200
run_gate "release-delta-selftest" python3 -I -B tools/check_release_delta.py --self-test
run_gate "release-delta"          python3 -I -B tools/check_release_delta.py
run_gate "release-build-selftest" python3 -I -B tools/check_release_build.py --self-test
run_gate "release-build"          python3 -I -B tools/check_release_build.py
run_gate "clauses-selftest" python3 -I -B tools/check_clauses.py --self-test
run_gate "clauses"          python3 -I -B tools/check_clauses.py --genesis
# VER-CORE Section 12 step 6: migration engine, crosswalk tooling, archive (VC-6). The crash-injection
# self-test is the mandatory 9.3 gate; the live check_crosswalk leg reports NOT APPLICABLE in this repo
# (the pack is not an adopter install), self-tested first over synthetic trees.
run_gate "crosswalk-gen-selftest" python3 -I -B tools/gen_crosswalk.py --self-test
run_gate "crosswalk-schema-drift" python3 -I -B tools/gen_crosswalk.py --check
run_gate "crosswalk-selftest"     python3 -I -B tools/check_crosswalk.py --self-test
run_gate "crosswalk"              python3 -I -B tools/check_crosswalk.py
run_gate "journal-direct-selftest" python3 -I -B tools/_journal.py --self-test
run_gate "migrate-crashinject"    python3 -I -B tools/migrate.py --self-test
# VER-CORE Section 12 step 7 (VC-7): pin lifecycle (pin.py) and the core doctor (doctor.py). The
# self-tests exercise the plan-4.5 scenarios over synthetic installs; the live `doctor --root .` leg
# reports NOT APPLICABLE in this repo (the pack is not an adopter install). doctor is READ-ONLY.
run_gate "pin-selftest"           python3 -I -B tools/pin.py --self-test
run_gate "doctor-selftest"        python3 -I -B tools/doctor.py --self-test
run_gate "doctor"                 python3 -I -B tools/doctor.py --root .
run_gate "rules-selftest"  python3 -I -B tools/gen_rules.py --self-test
run_gate "artifact-checksums-selftest" python3 -I -B tools/check_artifact_checksums.py --self-test
run_gate "artifact-checksums"          python3 -I -B tools/check_artifact_checksums.py
run_gate "rules-drift"     python3 -I -B tools/gen_rules.py --check
run_gate "agents-selftest" python3 -I -B tools/gen_agents.py --self-test
run_gate "agents-drift"    python3 -I -B tools/gen_agents.py --check
run_gate "first-pin-demo-selftest" python3 -I -B tools/gen_first_pin_demo.py --self-test
run_gate "first-pin-demo-drift"    python3 -I -B tools/gen_first_pin_demo.py --check
run_gate "must-deliver-selftest" python3 -I -B tools/check_must_deliver.py --self-test
run_gate "must-deliver"          python3 -I -B tools/check_must_deliver.py
run_gate "mappings-page-selftest" python3 -I -B tools/gen_mappings.py --self-test
run_gate "mappings-page-drift" python3 -I -B tools/gen_mappings.py --check
run_gate "reference-roster-selftest" python3 -I -B tools/gen_reference_facts.py --self-test
run_gate "reference-roster-drift" python3 -I -B tools/gen_reference_facts.py --check
run_gate "reference-facts-selftest" python3 -I -B tools/check_reference_facts.py --self-test
run_gate "reference-facts" python3 -I -B tools/check_reference_facts.py
run_gate "disclosure-selftest" python3 -I -B tools/gen_disclosure.py --self-test
run_gate "disclosure-drift"    python3 -I -B tools/gen_disclosure.py --check
run_gate "sized-instructions-selftest" python3 -I -B tools/check_sized_instructions.py --self-test
run_gate "sized-instructions" python3 -I -B tools/check_sized_instructions.py
run_gate "instruction-budget-selftest" python3 -I -B tools/check_instruction_budget.py --self-test
run_gate "instruction-budget" python3 -I -B tools/check_instruction_budget.py
run_gate "instruction-budget-change-shape" python3 -I -B tools/check_instruction_budget.py --change-shape
run_gate "brief-capability-selftest" python3 -I -B tools/check_brief_capability.py --self-test  # no brief in the repository to lint
run_gate "notice-drift"    python3 -I -B tools/gen_notice.py --check
run_gate "claude-selftest" python3 -I -B tools/gen_claude.py --self-test
run_gate "claude-drift"    python3 -I -B tools/gen_claude.py --check
run_gate "adapters-drift"  python3 -I -B tools/gen_adapters.py --check
run_gate "cursor-selftest"  python3 -I -B tools/gen_cursor.py --self-test
run_gate "cursor-drift"  python3 -I -B tools/gen_cursor.py --check
run_gate "worker-pack-selftest" python3 -I -B tools/gen_worker_pack.py --self-test
run_gate "worker-pack-drift" python3 -I -B tools/gen_worker_pack.py --check
run_gate "adopted-min-selftest" python3 -I -B tools/build_adopted_min.py --self-test
run_gate "adopted-min-drift" python3 -I -B tools/build_adopted_min.py --check
run_gate "hooks-selftest" python3 -I -B tools/gen_hooks.py --self-test
run_gate "secret-patterns-selftest" python3 -I -B tools/gen_secret_patterns.py --self-test
run_gate "secret-patterns-drift" python3 -I -B tools/gen_secret_patterns.py --check
run_gate "hooks-drift"    python3 -I -B tools/gen_hooks.py --check
# CI builds bash 5.3 at patch level 9 before the hooks behaviour self-test (tools/ci_build_bash.py --build, a
# CI-only step: it installs into RUNNER_TEMP and writes GITHUB_PATH, which only a CI runner provides; the script
# builds only on that explicit --build, and run with no argument it runs its offline self-test). This runner
# builds nothing: the self-test uses the host's bash, and it fails, never skips, when that bash is older than
# 5.3. Only the build script's offline self-test runs here.
run_gate "ci-build-bash-selftest" python3 -I -B tools/ci_build_bash.py --self-test
run_gate "hooks-behaviour-selftest" python3 -I -B tools/selftest_aiqt_hooks.py
run_gate "char-policy-selftest" python3 -I -B tools/gen_char_policy.py --self-test
run_gate "char-policy-drift" python3 -I -B tools/gen_char_policy.py --check
run_gate "hooks-preview-selftest" python3 -I -B tools/check_hooks_preview.py --self-test
run_gate "hooks-preview" python3 -I -B tools/check_hooks_preview.py
run_gate "hook-coverage-behaviour-selftest" python3 -I -B tools/check_selftest_execution.py --suite hook-coverage-selftest
run_gate "hook-coverage-selftest" python3 -I -B tools/check_hook_coverage.py --self-test  # no launch directory in the repository to judge
run_gate "selftest-execution-selftest" python3 -I -B tools/check_selftest_execution.py --self-test
run_gate "orch-behaviour-selftest" python3 -I -B tools/check_selftest_execution.py --suite orch-behaviour-selftest
run_gate "dispatch-marker-selftest" python3 -I -B tools/check_selftest_execution.py --suite dispatch-marker-selftest
run_gate "round-gate-selftest" python3 -I -B tools/check_selftest_execution.py --suite round-gate-selftest
run_gate "ci-status-behaviour-selftest" python3 -I -B tools/check_selftest_execution.py --suite ci-status-behaviour-selftest
run_gate "merge-pr-selftest" python3 -I -B tools/check_selftest_execution.py --suite merge-pr-selftest
run_gate "ci-site-scope-selftest" python3 -I -B tools/check_selftest_execution.py --suite ci-site-scope-selftest
run_gate "gate-record-selftest" python3 -I -B tools/check_selftest_execution.py --suite gate-record-selftest
run_gate "git-fixture-env-core" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-core
run_gate "git-fixture-env-config-combined-shard-1" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 1/12
run_gate "git-fixture-env-config-combined-shard-2" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 2/12
run_gate "git-fixture-env-config-combined-shard-3" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 3/12
run_gate "git-fixture-env-config-combined-shard-4" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 4/12
run_gate "git-fixture-env-config-combined-shard-5" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 5/12
run_gate "git-fixture-env-config-combined-shard-6" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 6/12
run_gate "git-fixture-env-config-combined-shard-7" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 7/12
run_gate "git-fixture-env-config-combined-shard-8" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 8/12
run_gate "git-fixture-env-config-combined-shard-9" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 9/12
run_gate "git-fixture-env-config-combined-shard-10" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 10/12
run_gate "git-fixture-env-config-combined-shard-11" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 11/12
run_gate "git-fixture-env-config-combined-shard-12" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-combined --shard 12/12
run_gate "git-fixture-env-config-malformed-shard-1" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 1/12
run_gate "git-fixture-env-config-malformed-shard-2" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 2/12
run_gate "git-fixture-env-config-malformed-shard-3" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 3/12
run_gate "git-fixture-env-config-malformed-shard-4" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 4/12
run_gate "git-fixture-env-config-malformed-shard-5" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 5/12
run_gate "git-fixture-env-config-malformed-shard-6" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 6/12
run_gate "git-fixture-env-config-malformed-shard-7" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 7/12
run_gate "git-fixture-env-config-malformed-shard-8" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 8/12
run_gate "git-fixture-env-config-malformed-shard-9" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 9/12
run_gate "git-fixture-env-config-malformed-shard-10" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 10/12
run_gate "git-fixture-env-config-malformed-shard-11" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 11/12
run_gate "git-fixture-env-config-malformed-shard-12" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-malformed --shard 12/12
run_gate "git-fixture-env-config-system-shard-1" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 1/19
run_gate "git-fixture-env-config-system-shard-2" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 2/19
run_gate "git-fixture-env-config-system-shard-3" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 3/19
run_gate "git-fixture-env-config-system-shard-4" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 4/19
run_gate "git-fixture-env-config-system-shard-5" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 5/19
run_gate "git-fixture-env-config-system-shard-6" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 6/19
run_gate "git-fixture-env-config-system-shard-7" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 7/19
run_gate "git-fixture-env-config-system-shard-8" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 8/19
run_gate "git-fixture-env-config-system-shard-9" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 9/19
run_gate "git-fixture-env-config-system-shard-10" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 10/19
run_gate "git-fixture-env-config-system-shard-11" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 11/19
run_gate "git-fixture-env-config-system-shard-12" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 12/19
run_gate "git-fixture-env-config-system-shard-13" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 13/19
run_gate "git-fixture-env-config-system-shard-14" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 14/19
run_gate "git-fixture-env-config-system-shard-15" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 15/19
run_gate "git-fixture-env-config-system-shard-16" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 16/19
run_gate "git-fixture-env-config-system-shard-17" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 17/19
run_gate "git-fixture-env-config-system-shard-18" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 18/19
run_gate "git-fixture-env-config-system-shard-19" python3 -I -B tools/check_selftest_execution.py --suite git-fixture-env-config-system --shard 19/19
run_gate "instruction-budget-behaviour-selftest" python3 -I -B tools/check_selftest_execution.py --suite instruction-budget-selftest
run_gate "brief-capability-behaviour-selftest" python3 -I -B tools/check_selftest_execution.py --suite brief-capability-selftest
run_gate "ci-build-bash-behaviour-selftest" python3 -I -B tools/check_selftest_execution.py --suite ci-build-bash-selftest
run_gate "hook-latency-selftest" python3 -I -B tools/check_selftest_execution.py --suite hook-latency-selftest
run_gate "entry-guard-selftest" python3 -I -B tools/check_selftest_execution.py --suite entry-guard-selftest
run_gate "entry-guard" python3 -I -B tools/check_entry_guard.py
run_gate "verifier-delivery-selftest" python3 -I -B tools/check_selftest_execution.py --suite verifier-delivery-selftest
run_gate "brief-carryover-selftest" python3 -I -B tools/check_selftest_execution.py --suite brief-carryover-selftest
run_gate "opf-declaration-selftest" python3 -I -B tools/check_selftest_execution.py --suite opf-declaration-selftest
run_gate "opf-declaration" python3 -I -B tools/check_opf_declaration.py
run_gate "record-drift-selftest" python3 -I -B tools/check_record_drift.py --self-test
run_gate "record-drift"          python3 -I -B tools/check_record_drift.py
run_gate "record-readers-selftest" python3 -I -B tools/check_selftest_execution.py --suite record-readers-selftest
run_gate "record-readers" python3 -I -B tools/check_record_readers.py
run_gate "record-sections-selftest" python3 -I -B tools/check_record_sections.py --self-test
run_gate "mistakes-register-selftest" python3 -I -B tools/check_mistakes_register.py --self-test
run_gate "mistakes-register"          python3 -I -B tools/check_mistakes_register.py
run_gate "mistakes-register-append-selftest" python3 -I -B tools/orch_register.py --self-test
run_gate "aei-enumerator-selftest" python3 -I -B tools/aei_backlog_md.py --self-test
run_gate "finding-dispositions-selftest" python3 -I -B tools/check_finding_dispositions.py --self-test
run_gate "skill-selftest"  python3 -I -B tools/gen_skill.py --self-test
run_gate "skill-drift"     python3 -I -B tools/gen_skill.py --check
# Packaging change 3: the plugin release builder (frozen release files; writes nothing between cuts).
run_gate "plugin-release-selftest" python3 -I -B tools/build_plugin_release.py --self-test
run_gate "plugin-release"          python3 -I -B tools/build_plugin_release.py --check
# Split plan component A: the shared plugin-release definitions (the contract test below imports them, and the
# release-delta gate (component B), the checksum gate (C), and the builder and gen_hooks (D) as they move).
run_gate "plugin-release-model-selftest" python3 -I -B tools/check_selftest_execution.py --suite plugin-release-model-selftest
# Split plan S, rule 1: component A's threshold, names, grammars and plugin set pinned to the builder, the checksum
# gate and gen_skill as they stand, and its bridge plugin name rules to gen_hooks'.
run_gate "plugin-release-contract-selftest" python3 -I -B tools/check_selftest_execution.py --suite plugin-release-contract-selftest
run_gate "gensrc-registry-selftest" python3 -I -B tools/gen_gensrc.py --self-test
run_gate "gensrc-registry-drift" python3 -I -B tools/gen_gensrc.py --check
run_gate "gensrc-failclose-selftest" python3 -I -B tools/check_gensrc_failclose.py --self-test
run_gate "gensrc-failclose" python3 -I -B tools/check_gensrc_failclose.py
run_gate "enforceability-selftest" python3 -I -B tools/gen_enforceability.py --self-test
run_gate "enforceability-drift" python3 -I -B tools/gen_enforceability.py --check
run_gate "enforcement-register-selftest" python3 -I -B tools/gen_enforcement_register.py --self-test
run_gate "enforcement-register-drift" python3 -I -B tools/gen_enforcement_register.py --check
run_gate "launcher-isolation-selftest" python3 -I -B tools/check_python_launcher_isolation.py --self-test
run_gate "launcher-isolation" python3 -I -B tools/check_python_launcher_isolation.py
run_gate "python-floor-selftest" python3 -I -B tools/check_selftest_execution.py --suite python-floor-selftest
run_gate "python-floor" python3 -I -B tools/check_python_floor.py
# The host-patch pin: the CI host-patch jobs run their suites on the release .aiqt/python-host.toml
# names, and the live leg FAILS this run when this interpreter is another patch release (a run there does
# not predict those required CI legs); when the host interpreter changes, update that file and every
# host-job pin in .github/workflows/quality.yml together.
run_gate "python-host-pin-selftest" python3 -I -B tools/check_python_host_pin.py --self-test
run_gate "python-host-pin" python3 -I -B tools/check_python_host_pin.py
# The jobs-leg-only member mirrors the registry job's CI step, which judges the host-patch jobs from
# outside them (roster symmetry; ci-parity reconciles it).
run_gate "python-host-pin-jobs" python3 -I -B tools/check_python_host_pin.py --jobs-only
run_gate "renderers-selftest"    python3 -I -B tools/gen_renderers.py --self-test
run_gate "renderers-drift"       python3 -I -B tools/gen_renderers.py --check
run_gate "manifest-gen-selftest" python3 -I -B tools/gen_manifest.py --self-test
run_gate "manifest-gen-drift"    python3 -I -B tools/gen_manifest.py --check
run_gate "manifest-selftest"     python3 -I -B tools/check_manifest.py --self-test
run_gate "manifest"              python3 -I -B tools/check_manifest.py
run_gate "byte-canon-selftest"   python3 -I -B tools/check_byte_canon.py --self-test
run_gate "byte-canon-selftest-execution" python3 -I -B tools/check_selftest_execution.py --suite byte-canon-selftest
run_gate "byte-canon"            python3 -I -B tools/check_byte_canon.py
run_gate "clauses-manifest-sources" python3 -I -B tools/check_clauses.py --genesis --with-manifest
run_gate "placement-selftest" python3 -I -B tools/check_selftest_execution.py --suite rule-placement-selftest
run_gate "placement"      python3 -I -B tools/check_rule_placement.py
run_gate "applies-selftest" python3 -I -B tools/check_applies.py --self-test
run_gate "applies"         python3 -I -B tools/check_applies.py
run_gate "mappings-selftest" python3 -I -B tools/check_selftest_execution.py --suite mappings-selftest
run_gate "mappings"       python3 -I -B tools/check_mappings.py
# Repository-only assertion lives outside the shipped tooling: it pins the corpus below and the whole permitted
# gate invocation in this runner, the only one it reads (--config .aiqt/cited-standards.toml and nothing else,
# so an appended --root is a finding), and validates pack.toml with its owning validator
# (opf/tools/check_opf_prompt_pack.py).
run_gate "cited-standards-repo-contract-selftest" python3 -I -B .github/check_cited_standards_contract.py --self-test
run_gate "cited-standards-repo-contract" python3 -I -B .github/check_cited_standards_contract.py
run_gate "cited-standards-selftest" python3 -I -B tools/check_cited_standards.py --self-test
# This repository only: the reviewed corpus adds the OPF prompt-pack members to the rule corpus. The config and
# the two .github contract scripts are not shipped, so in a tree without them this gate, the newtab-repo-contract
# gate and the cited-standards-repo-contract gate lines all exit 2 (cannot evaluate) and this runner then ends
# RESULT: FAIL.
run_gate "cited-standards"          python3 -I -B tools/check_cited_standards.py --config .aiqt/cited-standards.toml
run_gate "conformance-selftest" python3 -I -B tools/conformance.py --self-test
run_gate "conformance"    python3 -I -B tools/conformance.py --root .
run_gate "commonmark-headings-selftest" python3 -I -B tools/selftest_commonmark_headings.py
run_gate "commonmark-conformance" python3 -I -B tools/selftest_commonmark_conformance.py
run_gate "currency-selftest" python3 -I -B tools/check_standards_currency.py --self-test
run_gate "cwe-importer-selftest" python3 -I -B tools/import_cwe.py --self-test

run_gate "ci-parity-selftest" python3 -I -B tools/check_ci_parity.py --self-test
run_gate "ci-parity"          python3 -I -B tools/check_ci_parity.py

# Git option-table drift: the self-test exercises the parser/comparator over fixtures (no git invoked);
# the live leg compares installed git branch/tag help spellings against the hook's static option literal
# and an independently maintained role catalog, failing on membership or write-role drift.
run_gate "git-option-table-selftest" python3 -I -B tools/check_git_option_table.py --self-test
run_gate "git-option-table" python3 -I -B tools/check_git_option_table.py

# Dangerous-API AST lint (plan item 6): unsafe deserialization, disabled TLS verification, and
# shell or code execution sinks in the repo's own Python, with a reviewed in-gate allowlist; an
# unreadable or unparseable file is cannot-evaluate.
run_gate "dangerous-api-selftest" python3 -I -B tools/check_dangerous_api.py --self-test
run_gate "dangerous-api" python3 -I -B tools/check_dangerous_api.py

# QA-suite foundation: the discovery-seam / result-contract adapter, the trivial reference audit that
# proves the harness end to end, and the internal-name leak gate. Their self-tests are gating (a broken
# harness is a real failure); the internal-name scan is gating too.
run_gate "qa-adapter-selftest"      python3 -I -B tools/_qa_adapter.py --self-test
run_gate "audit-reference-selftest" python3 -I -B tools/audit_reference.py --self-test
run_gate "internal-names-selftest"  python3 -I -B tools/check_selftest_execution.py --suite internal-names-selftest
run_gate "internal-names"           python3 -I -B tools/check_internal_names.py
# Review and work labels on the lines this branch adds, judged against its merge base with origin/main
# when origin/HEAD exists (an origin/HEAD naming another branch, such as a feature branch in a clone of a
# worktree, is set aside for origin/main; without origin/main it is cannot-evaluate: pass --protected).
# HEAD at or behind origin/main judges its uncommitted edits only and passes with a NOTE when clean.
run_gate "review-labels-selftest"   python3 -I -B tools/check_selftest_execution.py --suite review-labels-selftest
run_gate "review-labels"            python3 -I -B tools/check_review_labels.py

# ADVISORY QA digest, run under run_gate. It runs the reference audit and prints a compact digest that
# distinguishes a required-unavailable surface from an optional-disabled one. audit_reference.py --digest
# always exits 0 on a finding, so an advisory FINDING never gates; only a tool CRASH (unexpected non-zero
# exit) fails the build, which is the correct behaviour for a broken advisory tool.
run_gate "qa-advisory-digest"       python3 -I -B tools/audit_reference.py --digest

# Every gate still running is collected before the summary reads failed (check_ci_parity.py requires it).
gate_drain
if [ "$failed" -ne 0 ]; then
  # A failed run whose clone lacks the base (baseline_fetch=1, set only on the probe block's genuine absence) starts
  # its summary with the one fetch command that creates the ref (the maintainer's ruling of 2026-11-17).
  if [ "${baseline_fetch:-0}" = "1" ]; then
    echo "FETCH FIRST: the baseline-pin base comparison did NOT RUN; run git fetch origin main:refs/remotes/origin/main"
  fi
  echo "FAILED GATES: ${failed_names}"
  echo "RESULT: FAIL"
  exit 1
fi
# The gitleaks scan did not run (bash found no gitleaks) while every gate passed, which needs the
# gitleaks-pin gate's own PATH lookup to have found one: the run still fails, as that gate requires,
# never passes with the scan not run.
if [ "$notrun" -ne 0 ]; then
  echo "RESULT: FAIL: the gitleaks scan did NOT RUN locally (see above)"
  exit 1
fi
echo "RESULT: PASS"
