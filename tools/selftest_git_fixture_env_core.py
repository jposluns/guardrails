#!/usr/bin/env python3
"""git-fixture-env-core: every check of the git-fixture-env suite family outside the three
config-injection lanes, run over the shared engine tools/selftest_git_fixture_env.py (see its
module docstring for the architecture and the disclosed residuals).

In the original suite order this runner carries: layer 1, the shared scrub itself (unit checks,
the F-367 auto-maintenance probes, the repo-wide maintenance-pin tripwire scan and its planted
red/contract legs, the in-place child probe, the OPF inherited-env probe and the
lifecycle system-pin checks); layer 2, the per-member routing, function-scoped routing (with the
restore probe's wrapper check over the lifecycle's wrapper and mutants of it, and its argument
check over synthetic entry points) and
real-repository trust checks; the registry roster checks (including the prefixed-recursion
exclusion over all four git-fixture-env suite ids) and the config lanes' shard checks
(_shard_checks, which run no config member); the OPF lifecycle graph checks; the
member-timeout, member-close and verdict controls for the bounded config-member machinery; the
gen-manifest fixture-setup guards; and layer 3, the end-to-end caller-repository leak probe.

  selftest_git_fixture_env_core.py                              exit 0 on pass, 1 on failure
  selftest_git_fixture_env_core.py --execution-report ABS_PATH  also write the executed check IDs

Exit 2 is cannot-evaluate (a harness/setup error or a bounded child that reached its time bound),
never a pass; the engine fails closed exactly as the shared module documents."""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: selftest_git_fixture_env_core.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import selftest_git_fixture_env as _gfe  # noqa: E402
import _selftest_exit_report  # noqa: E402
import _git_fixture_env  # noqa: E402
import _optlevel  # noqa: E402  the engine import put opf/tools on sys.path
from selftest_git_fixture_env import (  # noqa: E402
    CANNOT_EVALUATE, CHECKS_MANIFEST, CONFIG_EXCLUSIONS, CONFIG_MEMBER_BOUNDS,
    CONFIG_MEMBER_BOUND_DEFAULT, CONFIG_MEMBER_DRAIN_SECONDS, CONFIG_MEMBER_REAP_SECONDS,
    CORPUS_SELFTEST, LANE_RETURN_EXPECTED, MAIN_VERDICT_EXPECTED, POISON_VARS, ROOT, SENTINEL,
    SIZING_ACCOUNT_ROSTER, SIZING_ACCOUNT_TIMED, SIZING_LATER_MEASURED, SIZING_MALFORMED_MEASURED,
    SIZING_MEASURED, _CLOSE_PROBE_CHILD,
    _CLOSE_SWEEP_CHILD, _DELIBERATE_EMPTY_SEND, _GROUP_MEMBER_FIXTURE, _LIFECYCLE_GRAPH_FIXTURE,
    _MEMBERS, _STATE_EVIDENCE, _SWEEP_MODES, _SWEEP_REACHED, _SWEEP_WANT, _allowlist_producers,
    _archive_head_call, _auto_maintenance_children,
    _binding_calls, _build_decoy,
    _call_name, _calls_any, _checkout_read_problem, _checkout_reads_only_shared,
    _checkout_reads_pinned, _close_lock_sites, _command_identity,
    _closing_refusal_control, _config_member_bound, _fixture_launches_use_fixture_env,
    _handshake_expired, _index_tree_problem, _is_timeout,
    _kill_recorded, _lane_return_fail_closed, _lifecycle_finding, _lifecycle_scoped_first,
    _main_verdict_scenarios,
    _maintenance_pin_scan,
    _member_group_empty, _member_timeout_timely, _opf_lifecycle_delegates, _oracle_down_sites,
    _partial_timeout_cause, _pid_state, _pidfd_group_signal_supported, _poison_environ,
    _recorded_states, _registered_offenders, _registered_selftests, _release_member_group,
    _roster_figures, _run_bounded, _run_config_member, _run_corpus, _run_corpus_imported,
    _scan_contract_failures,
    _scenario_timeout_record, _scrub_scoped_first, _shared_read_problem, _slow_control_record,
    _snapshot_git_dir,
    _stood_down_wants, _stop_member_group, _sweep_call_sites, _sweep_observed, _system_pin_probe,
    _timeout_cause, _trace2_maintenance_children, _verdict)

SUITE_ID = "git-fixture-env-core"
# check() is the engine choke point: every id this runner records flows into the one
# EXECUTED/FAILURES record the engine verdict, execution report and exit code read.
check = _gfe.check


def _roster_checks():
    from unittest.mock import patch
    import check_ci_parity
    import check_selftest_execution

    local = "tools/run_all_checks.sh"
    opf = "opf/tools/run_all_checks.sh"
    ci = ".github/workflows/quality.yml"
    real_reader = check_ci_parity.read_runner_text
    local_text, local_diagnostic = real_reader(ROOT / local, local)
    ci_text, ci_diagnostic = real_reader(ROOT / ci, ci)
    # The live registries must come through the byte-level reader clean;
    # everything below mutates these texts.
    check("roster/live-registry-reads", (local_diagnostic, ci_diagnostic),
          (None, None))
    if local_diagnostic is not None or ci_diagnostic is not None:
        return
    binding = ('dir=$(dirname -- "$0") || exit 2\n'
               '[ -n "$dir" ] || exit 2\n'
               'here="$(CDPATH= cd -- "$dir/." && pwd)" || exit 2')
    # The valid failure-state initializers, so an empty-roster fixture reaches
    # its own guard rather than the missing-initializer diagnostic.
    state = 'failed=0\nfailed_names=""\n'
    # The serial dispatcher definition the parser admits (EXPECTED_RUN_GATE_BODY,
    # the opf runner's form), so a fixture that declares a gate reaches its own
    # guard rather than the definition-order diagnostic. The local runner's
    # run_gate() alone is not usable here: it is the tail of its parallel
    # dispatch block, which the parser admits only whole, with gate_drain before
    # the gitleaks block, the probe block and the summary.
    definition = ("run_gate() {\n"
                  + "".join("  " + line + "\n"
                            for line in check_ci_parity.EXPECTED_RUN_GATE_BODY)
                  + "}\n")

    def add_local(command):
        # Keep the final gate_drain and the exact terminal summary last so each
        # fixture's gate is collected by that drain and reaches its own guard.
        summary = 'gate_drain\nif [ "$failed" -ne 0 ]; then\n'
        if local_text.count(summary) != 1:  # explicit, not an assert: python -O strips asserts
            raise AssertionError("the runner's final gate_drain and terminal summary are not unique")
        return local_text.replace(summary, command + "\n" + summary, 1)

    def refusal():
        try:
            _registered_selftests()
        except ValueError as exc:
            return str(exc)
        return ""

    scratch = Path(tempfile.mkdtemp(prefix="roster-fixture-"))

    def disk_reader(name, relative, data):
        """Write the fixture to a REAL file and redirect only the path, so
        the raw fixture bytes flow through the actual byte-level reader;
        injecting already-decoded text here formerly hid Path.read_text()'s
        universal-newline translation from every roster fixture."""
        fixture = scratch / name.replace("/", "-")
        fixture.write_bytes(data if isinstance(data, bytes)
                            else data.encode("utf-8"))
        target = ROOT / relative

        def read(path, source, reader=None):
            return real_reader(fixture if path == target else path,
                               source, reader=reader)
        return read

    # Require THIS guard's diagnostic: an unrelated downstream refusal is not
    # evidence that the intended guard ran. Bad commands augment a valid roster.
    for check_id, relative, text, diagnostic in (
            ("roster/empty-local-refused", local, state, local + ": empty registry"),
            ("roster/unparseable-local-refused", local,
             add_local('\nrun_gate "cont" python3 -I -B tools/check_secrets.py \\\n  --self-test\n'),
             local + ": registry diagnostics:"),
            ("roster/empty-opf-refused", opf, binding + "\n" + state + "exit 0\n",
             opf + ": empty registry"),
            ("roster/standalone-scaffold-refused", opf, binding + "\n" + binding + "\nexit 0\n",
             "unsupported standalone runner scaffold"),
            # The byte-level reader refuses the form feed on the raw
            # bytes at read time; the shared adapter's raw-text screen
            # stays behind it for text that arrives already decoded
            # (vector 26 pins that screen directly).
            ("roster/standalone-text-format-refused", opf,
             binding + "\n" + state
             + 'run_gate "probe-selftest" python3 -I -B tools/check_secrets.py --self-test\n'
             + "# hidden\fexit 0\n",
             opf + ": registry diagnostics:"),
            ("roster/unparseable-ci-refused", ci,
             ci_text + '\n      - run: python3 -I -B tools/check_secrets.py --self-test | cat\n',
             ci + ": registry diagnostics:"),
            # A reviewed masked expression survives extraction only in the CI
            # workflow; the selection guard must still refuse the masked
            # member as a dynamic self-test argument.
            ("roster/dynamic-arguments-refused", ci,
             ci_text + '\n      - name: Dynamic probe'
                       '\n        run: python3 -I -B tools/check_secrets.py'
                       ' --self-test --base "$PUSH_BEFORE"\n',
             "dynamic self-test arguments:"),
            # In the LOCAL runner the same spelling is refused at extraction:
            # the gate-word character allowlist admits no expansion, so a
            # masked flag value never reaches selection there.
            ("roster/local-masked-flag-refused", local,
             add_local('\nrun_gate "dynamic" python3 -I -B tools/check_secrets.py --self-test --base "$PUSH_BEFORE"\n'),
             local + ": registry diagnostics:"),
            ("roster/launcher-refused", local,
             add_local('\nrun_gate "launcher" python3 -B -I tools/check_secrets.py --self-test\n'),
             "unsupported self-test launcher:"),
            ("roster/empty-selftests-refused", local,
             state + definition
             + 'run_gate "live" python3 -I -B tools/check_secrets.py\n',
             local + ": empty self-test roster"),
            ("roster/prefixed-invalid-suite-refused", local,
             add_local('\nrun_gate "bad-suite" python3 -I -B ./tools/check_selftest_execution.py --suite git-fixture-env-core --extra\n'),
             "unparseable suite invocation:"),
            # Byte-level reader: Path.read_text() translated a planted
            # carriage return into a newline BEFORE any screen ran, so a
            # \r-hidden gate line in a REAL runner file on disk read as a
            # clean extra gate and the roster stayed green. Every fixture
            # in this table is now written to disk and read through the
            # actual byte-level reader; the two \r fixtures fail against
            # any decode-first reader, whose universal-newline translation
            # erases the byte ahead of a text screen.
            ("roster/local-carriage-return-refused", local,
             add_local('# hidden\rrun_gate "cr-probe" python3 -I -B tools/check_secrets.py --self-test'),
             local + ": registry diagnostics:"),
            ("roster/opf-carriage-return-refused", opf,
             binding + "\n" + state + definition
             + 'run_gate "probe-selftest" python3 -I -B tools/check_secrets.py --self-test\n'
             + '# hidden\rrun_gate "cr-shadow" python3 -I -B tools/check_secrets.py --self-test\n'
             + "exit 0\n",
             opf + ": registry diagnostics:"),
            # U+2028 (spelled via chr to keep this source ASCII) survives a
            # UTF-8 decode, so only the byte-level screen refuses it at
            # read time with the raw-byte diagnostic.
            ("roster/ci-line-separator-refused", ci,
             ci_text + "# probe" + chr(0x2028) + "trailer\n",
             ci + ": registry diagnostics:"),
    ):
        with patch.object(check_ci_parity, "read_runner_text",
                          disk_reader(check_id, relative, text)):
            got = refusal()
        check(check_id, got.startswith(diagnostic), True)

    # A parser/member provenance mismatch must not silently drop a selected member.
    extract = check_ci_parity.extract_local
    def missing_origin(text):
        result = extract(text)
        return result._replace(origins={})
    with patch.object(check_ci_parity, "extract_local", missing_origin):
        got = refusal()
    check("roster/missing-origin-refused",
          got.startswith("cannot recover exact self-test arguments:"), True)

    stale = ("tools/check_secrets.py", "--self-test", "--stale-exclusion")
    with patch.dict(CONFIG_EXCLUSIONS["all"], {stale: "Synthetic stale exclusion."}):
        got = refusal()
    check("roster/stale-exclusion-refused",
          got.startswith("stale or unreasoned all exclusion:"), True)

    extra = '\nrun_gate "argument-probe" python3 -I -B tools/check_secrets.py --self-test --red-on-revert\n'
    read = disk_reader("roster-registered-arguments", local, add_local(extra))
    with patch.object(check_ci_parity, "read_runner_text", read):
        roster = _registered_selftests()
    check("roster/registered-arguments", ("tools/check_secrets.py", "--self-test",
                                         "--red-on-revert") in roster, True)

    suites = check_selftest_execution._manifest_suites(CHECKS_MANIFEST)
    extra = '\nrun_gate "new-suite" python3 -I -B ./tools/check_selftest_execution.py --suite roster-probe\n'
    read = disk_reader("roster-prefixed-suite-expanded", local, add_local(extra))
    with patch.object(check_ci_parity, "read_runner_text", read), patch.object(
            check_selftest_execution, "_manifest_suites", return_value=suites + [
                {"id": "roster-probe", "runner": "tools/check_secrets.py",
                 "expected-check-ids": ["probe"]}]):
        roster = _registered_selftests()
    check("roster/prefixed-suite-expanded",
          ("./tools/check_selftest_execution.py", "--suite", "roster-probe") in roster
          and ("tools/check_secrets.py",) in roster, True)

    lane_ids = ("git-fixture-env-core", "git-fixture-env-config-combined",
                "git-fixture-env-config-malformed", "git-fixture-env-config-system")
    lane_runners = ("tools/selftest_git_fixture_env.py",
                    "tools/selftest_git_fixture_env_core.py",
                    "tools/selftest_git_fixture_env_config_combined.py",
                    "tools/selftest_git_fixture_env_config_malformed.py",
                    "tools/selftest_git_fixture_env_config_system.py")
    extra = "".join(
        '\nrun_gate "recursive-suite-{}" python3 -I -B ./tools/check_selftest_execution.py --suite {}\n'
        .format(index, suite_id) for index, suite_id in enumerate(lane_ids))
    read = disk_reader("roster-prefixed-recursion", local, add_local(extra))
    with patch.object(check_ci_parity, "read_runner_text", read):
        roster = _registered_selftests()
    check("roster/prefixed-recursion-excluded",
          not any(("tools/check_selftest_execution.py", "--suite", suite_id) in roster
                  or ("./tools/check_selftest_execution.py", "--suite", suite_id) in roster
                  for suite_id in lane_ids)
          and not any((runner,) in roster for runner in lane_runners), True)

    # A shard line of a sharded config suite (--suite <id> --shard K/N, N that suite's registered
    # count, the form the CI shard jobs and tools/run_all_checks.sh run) is part of that suite's
    # launch, so it gets the plain line's recursion exclusion: neither the shard line nor a lane
    # runner joins the roster. A shard
    # line with any other N is no launch the execution gate accepts, so the roster refuses it.
    shard_counts = sorted(check_selftest_execution.SHARD_COUNTS.items())
    extra = "".join(
        '\nrun_gate "recursive-shard-{}-{}" python3 -I -B ./tools/check_selftest_execution.py'
        ' --suite {} --shard {}/{}\n'.format(index, k, suite_id, k, count)
        for index, (suite_id, count) in enumerate(shard_counts) for k in (1, count))
    read = disk_reader("roster-shard-recursion", local, add_local(extra))
    with patch.object(check_ci_parity, "read_runner_text", read):
        roster = _registered_selftests()
    check("roster/shard-launch-recursion-excluded",
          len(shard_counts) == 3
          and not any(argv[1:2] == ("--suite",) and argv[2:3] == (suite_id,)
                      for argv in roster for suite_id, _ in shard_counts)
          and not any((runner,) in roster for runner in lane_runners), True)
    suite_id, count = shard_counts[0]
    extra = ('\nrun_gate "other-count-shard" python3 -I -B ./tools/check_selftest_execution.py'
             ' --suite {} --shard 1/{}\n'.format(suite_id, count + 1))
    with patch.object(check_ci_parity, "read_runner_text",
                      disk_reader("roster/shard-launch-other-count-refused", local, add_local(extra))):
        got = refusal()
    check("roster/shard-launch-other-count-refused",
          got.startswith("unparseable suite invocation:") and "--shard" in got, True)

    # The one form rule (CONFIG_BARE_SUITE_RUNNERS in the engine): every bare suite runner the
    # roster keeps is a selftest_ module, a registered bare launch, a declared bare runner, or
    # excluded. Each vector takes one route away from the LIVE tables and must draw THIS guard's
    # refusal naming that runner (red when the rule is dropped or bypassed): tools/ci_build_bash.py
    # loses its CONFIG_BARE_SUITE_RUNNERS entry, and tools/merge_pr.py loses its bare exclusion,
    # the shape that reached the config lanes as a bare usage-error launch (exit 2) in merge train
    # 20261121c. The live roster itself builds (roster/live-roster-accounted), so every live suite
    # runner is accounted.
    bare_runners = _gfe.CONFIG_BARE_SUITE_RUNNERS
    with patch.dict(bare_runners):
        del bare_runners["tools/ci_build_bash.py"]
        got_declared = refusal()
    with patch.dict(CONFIG_EXCLUSIONS["all"]):
        del CONFIG_EXCLUSIONS["all"][("tools/merge_pr.py",)]
        got_excluded = refusal()
    check("roster/unaccounted-bare-runner-refused",
          (got_declared.startswith("unaccounted bare suite runner: 'tools/ci_build_bash.py'"),
           got_excluded.startswith("unaccounted bare suite runner: 'tools/merge_pr.py'")),
          (True, True))
    # A stale entry and an unreasoned one, each a well-formed (reason, check id) pair whose id a
    # suite row of that runner lists (so the not-a-pair fallback and the check id rule pass it, and
    # only the stale or unreasoned clause can refuse it), are each refused:
    # - tools/merge_pr.py: a suite runner no suite keeps bare (CONFIG_EXCLUSIONS["all"] excludes
    #   its bare launch), refused by the stale-runner clause alone;
    # - tools/selftest_ci_status.py: a selftest_ module no suite row of which carries args, which
    #   the selftest_ route already accounts;
    # - tools/check_secrets.py: a registered bare gate and no suite runner;
    # - tools/ci_build_bash.py with a blank reason, and with a reason that is not a string.
    got = []
    for runner, entry in (
            ("tools/merge_pr.py", ("Synthetic stale entry.", "cli/unrecognized-arguments-exit-2")),
            ("tools/selftest_ci_status.py",
             ("Synthetic stale entry.", "ci/jq-filter-direct-cases")),
            ("tools/check_secrets.py", ("Synthetic stale entry.", "main/bare-runs-self-test")),
            ("tools/ci_build_bash.py", ("  ", "main/bare-runs-self-test")),
            ("tools/ci_build_bash.py", (None, "main/bare-runs-self-test"))):
        with patch.dict(bare_runners, {runner: entry}):
            got.append((runner, refusal().startswith(
                "stale or unreasoned bare suite runner entry: {!r}".format(runner))))
    check("roster/stale-bare-runner-entry-refused", got,
          [("tools/merge_pr.py", True), ("tools/selftest_ci_status.py", True),
           ("tools/check_secrets.py", True), ("tools/ci_build_bash.py", True),
           ("tools/ci_build_bash.py", True)])

    # Each declared bare runner's cited check id resolves against tools/selftest_checks.toml: an id
    # no suite row of that runner lists (a misspelt id, a real id of another suite's runner, and an
    # id that is not a string) is refused with that reason, as is an entry that is not a
    # (reason, check id) pair (the old free-text shape) with the stale or unreasoned reason.
    got = []
    for entry in (("Synthetic reason.", "main/no-such-check"),
                  ("Synthetic reason.", "cli/bare-ok-exit-0"),
                  ("Synthetic reason.", None),
                  "Synthetic free-text reason (its self-test pins that as main/bare-runs-self-test)."):
        with patch.dict(bare_runners, {"tools/ci_build_bash.py": entry}):
            got.append(refusal())
    check("roster/bare-runner-check-id-resolved",
          [text.split(":")[0] for text in got],
          ["unresolved bare suite runner check id", "unresolved bare suite runner check id",
           "unresolved bare suite runner check id", "stale or unreasoned bare suite runner entry"])

    # The selftest_ route is taken from the registry, not from the name alone: a selftest_ module
    # whose suite row carries args (so no registered launch is its bare entry point) is refused.
    probe = {"id": "roster-selftest-args-probe", "runner": "tools/selftest_ci_status.py",
             "args": ["--probe"], "expected-check-ids": ["probe"]}
    extra = ('\nrun_gate "selftest-args-probe" python3 -I -B ./tools/check_selftest_execution.py'
             ' --suite roster-selftest-args-probe\n')
    with patch.object(check_ci_parity, "read_runner_text",
                      disk_reader("roster-selftest-args-probe", local, add_local(extra))), \
            patch.object(check_selftest_execution, "_manifest_suites",
                         return_value=suites + [probe]):
        got = refusal()
    check("roster/selftest-route-row-args-refused",
          got.startswith("unaccounted bare suite runner: 'tools/selftest_ci_status.py'"), True)
    # The declared route stays open to that module: the same args-bearing selftest_ runner, named
    # in CONFIG_BARE_SUITE_RUNNERS with a reason and an id its own suite row lists, builds the
    # roster with its bare launch and the probe suite step kept. Only this declared case is
    # accepted; the same declaration of a selftest_ module whose rows carry no args stays stale
    # (roster/stale-bare-runner-entry-refused).
    with patch.object(check_ci_parity, "read_runner_text",
                      disk_reader("roster-selftest-args-declared", local, add_local(extra))), \
            patch.object(check_selftest_execution, "_manifest_suites",
                         return_value=suites + [probe]), \
            patch.dict(bare_runners, {"tools/selftest_ci_status.py": (
                "Synthetic reason: its bare launch runs its whole self-test.", "probe")}):
        try:
            roster = _registered_selftests()
        except ValueError as exc:
            got = str(exc)
        else:
            got = (("tools/selftest_ci_status.py",) in roster,
                   ("./tools/check_selftest_execution.py", "--suite", "roster-selftest-args-probe")
                   in roster)
    check("roster/selftest-route-declared-args-accepted", got, (True, True))

    # Every route that keeps an excluded bare runner's self-test in the lanes is required: removing
    # any one CONFIG_DIRECT_SELFTESTS entry, or the CONFIG_SUITE_STEP_ONLY opt-out, must refuse the
    # roster rather than build one with that runner silently gone from every lane.
    uncovered = []
    for table in (_gfe.CONFIG_DIRECT_SELFTESTS, _gfe.CONFIG_SUITE_STEP_ONLY):
        for key in sorted(table):
            with patch.dict(table):
                del table[key]
                got = refusal()
            uncovered.append((key, got.startswith("uncovered excluded bare runner:")))
    check("roster/uncovered-excluded-runner-refused",
          (len(uncovered) >= 2, uncovered), (True, [(key, True) for key, _ in uncovered]))

    # A direct launch covers only the lanes that run it: excluding a covering direct launch (a
    # CONFIG_DIRECT_SELFTESTS entry, and a registered --self-test launch) from the malformed lane
    # refuses the roster as uncovered, and naming that runner in CONFIG_SUITE_STEP_ONLY as well is
    # refused as stale (the other lanes still run that launch), so no roster is built whose
    # malformed lane silently never enters that runner's self-test.
    lane_cover = []
    for launch in (("tools/merge_pr.py", "--self-test"), ("tools/ci_site_scope.py", "--self-test")):
        with patch.dict(CONFIG_EXCLUSIONS["malformed"], {launch: "Synthetic lane exclusion."}):
            uncovered_got = refusal()
            with patch.dict(_gfe.CONFIG_SUITE_STEP_ONLY, {launch[0]: "Synthetic opt-out."}):
                opted_got = refusal()
        lane_cover.append((launch[0],
                           uncovered_got.startswith(
                               "uncovered excluded bare runner: {!r}".format(launch[0])),
                           opted_got.startswith(
                               "stale or unreasoned suite-step-only entry: {!r}".format(launch[0]))))
    check("roster/lane-excluded-direct-launch-uncovered", lane_cover,
          [("tools/merge_pr.py", True, True), ("tools/ci_site_scope.py", True, True)])

    # An opt-out entry is stale when its runner already has a direct launch or is no excluded bare
    # runner of a rostered suite, and unreasoned when its reason is blank or not a string; each
    # refuses the roster with that reason (a non-string reason must not crash the build).
    stale_opt_outs = []
    for runner, reason in (("tools/check_hook_coverage.py", "Synthetic covered opt-out."),
                           ("tools/check_secrets.py", "Synthetic unexcluded opt-out."),
                           (sorted(_gfe.CONFIG_SUITE_STEP_ONLY)[0], " "),
                           (sorted(_gfe.CONFIG_SUITE_STEP_ONLY)[0], None)):
        with patch.dict(_gfe.CONFIG_SUITE_STEP_ONLY, {runner: reason}):
            try:
                got = refusal()
            except Exception as exc:  # a crash is this check's failure, not the suite's
                got = "{}: {}".format(type(exc).__name__, exc)
        stale_opt_outs.append(got.startswith("stale or unreasoned suite-step-only entry:"))
    check("roster/stale-suite-step-only-refused", stale_opt_outs, [True, True, True, True])
    check("roster/live-roster-accounted", refusal(), "")
    shutil.rmtree(scratch, ignore_errors=True)


_SHARD_RUNNERS = (
    ("combined", "tools/selftest_git_fixture_env_config_combined.py", "_combined_lane"),
    ("malformed", "tools/selftest_git_fixture_env_config_malformed.py", "_malformed_lane"),
    ("system", "tools/selftest_git_fixture_env_config_system.py", "_system_lane"),
)


def _shard_wiring_problems(lane, source, lane_name, engine_source):
    """The problems with one config runner's shard wiring, read from its source (nothing runs):
    its entry is _gfe._config_lane_main over its own lane; its lane function selects its members
    once through _gfe._shard_select over _gfe._config_lane_roster for its lane and hands exactly
    those to its one _config_results call; every per-member check loop first leaves a member to
    its shard (_gfe._shard_leaves over that loop's own check ids); the system lane folds only
    its shard into the lifecycle finding; and the engine's _suite_main reconciles through
    _execution_set_findings with SHARD_LEFT."""
    problems = []
    tree = ast.parse(source)
    entries = [ast.unparse(node) for node in ast.walk(tree) if isinstance(node, ast.Call)
               and ast.unparse(node.func) == "_gfe._config_lane_main"]
    if entries != ["_gfe._config_lane_main(sys.argv[1:], {!r}, {})".format(lane, lane_name)]:
        problems.append("entry: {!r}".format(entries))
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    body = functions.get(lane_name)
    if body is None:
        return problems + ["no lane function {}".format(lane_name)]
    selects = [ast.unparse(node) for node in ast.walk(body) if isinstance(node, ast.Assign)
               and "_shard_select" in ast.unparse(node.value)]
    if selects != ["members = _gfe._shard_select(_gfe._config_lane_roster({!r}, roster))".format(
            lane)]:
        problems.append("selection: {!r}".format(selects))
    runs = [ast.unparse(node.args[0]) if node.args else None for node in ast.walk(body)
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "_config_results"]
    if runs != ["members"]:
        problems.append("member runs: {!r}".format(runs))
    loops = 0
    for node in ast.walk(body):
        if not (isinstance(node, ast.For) and isinstance(node.target, ast.Tuple)
                and "member" in [ast.unparse(elt) for elt in node.target.elts]):
            continue
        loops += 1
        ids = [ast.unparse(elt) for elt in node.target.elts if ast.unparse(elt) != "member"]
        want = "if _gfe._shard_leaves(member, ({}{})):\n    continue".format(
            ", ".join(ids), "," if len(ids) == 1 else "")
        if ast.unparse(node.body[0]) != want:
            problems.append("loop over {}: first statement {!r}".format(
                ids, ast.unparse(node.body[0])))
    if loops != {"combined": 1, "malformed": 2, "system": 0}[lane]:
        problems.append("{} per-member loops".format(loops))
    if lane == "system":
        folds = [ast.unparse(node.args[0])
                 for node in ast.walk(functions.get("_opf_home_lifecycles", ast.Pass()))
                 if isinstance(node, ast.Call) and ast.unparse(node.func) == "_lifecycle_finding"]
        if folds != ["_gfe._shard_scope(roster)"]:
            problems.append("lifecycle fold: {!r}".format(folds))
    engine = {node.name: node for node in ast.parse(engine_source).body
              if isinstance(node, ast.FunctionDef)}
    reconciles = [ast.unparse(node) for node in ast.walk(engine.get("_suite_main", ast.Pass()))
                  if isinstance(node, ast.Call)
                  and ast.unparse(node.func) == "_execution_set_findings"]
    if reconciles != ["_execution_set_findings(expected, _EXECUTED_SET, SHARD_LEFT)"]:
        problems.append("engine reconciliation: {!r}".format(reconciles))
    return problems


def _shard_checks(base, runners=None):
    """The config lanes' shard option (tools/selftest_git_fixture_env.py, SHARD), with no config
    member run. roster/shard-argv-parse: _parse_shard and _config_argv over each end of each
    bound just inside, at and just outside it, and the malformed spellings.
    roster/shard-assignment-fixed: _shard_members deals fixed entries to fixed shards (N = 1 is
    the whole roster; N past the roster leaves its last shards empty; an empty roster leaves
    every shard empty). roster/shard-partition-fixtures: _shard_partition_problems finds no
    problem for the empty roster, N larger than the roster and N = 1, and finds one for an
    overlapping, a dropping and a foreign rule, so the checker discriminates.
    roster/shard-partition-real: shards 1..N of each lane's real roster, N = 1 to 7 and
    SHARD_MAX, partition it, and each lane roster is exactly the one the lane ran before the
    option. roster/shard-lane-scope: _shard_select, _shard_leaves,
    _shard_scope and _execution_set_findings over fixture rows, unsharded and sharded.
    roster/shard-lane-main: _config_lane_main, over a recording stand-in for the engine main()
    and a recording stand-in lane (no git, no config member), sets SHARD for a valid --shard K/N,
    runs only the members of shard K of a fixture roster, forwards the execution report and the
    lane, returns main()'s result, and selects the whole roster without --shard.
    roster/shard-lane-wiring: each runner's source calls them as _shard_wiring_problems requires.
    roster/shard-list-cli: each runner (runners, default _SHARD_RUNNERS), launched as a child,
    lists through --list-shard exactly the in-process shards for N = 1 and 2, and refuses an
    out-of-range --list-shard and --shard value with exit 2 and nothing on stdout; these
    children read the registries and launch nothing (no git, no member), with TMPDIR inside the
    suite's scratch, and a child that reaches its bound is cannot-evaluate. In process,
    _list_shard returns 2, prints nothing on out and names the exception type on err when
    building the roster raises an exception outside OSError and ValueError (KeyError)."""
    import contextlib
    import io
    from unittest.mock import patch

    this = _gfe
    runners = _SHARD_RUNNERS if runners is None else runners
    texts = ("1/1", "1/2", "2/2", "0/2", "3/2", "2/1", "1/0", "0/0", "63/64", "64/64", "1/64",
             "1/65", "65/65", "100/100", "01/2", "1/02", "+1/2", "-1/2", " 1/2", "1/2 ", "1/2\n",
             "1/2/3", "1", "", "1/", "/2", "a/b", "1.0/2", "١/٢", None)
    argvs = ([], ["--execution-report", "/abs/report"], ["--shard", "2/3"],
             ["--shard", "2/3", "--execution-report", "/abs/report"],
             ["--execution-report", "/abs/report", "--shard", "2/3"], ["--list-shard", "7/7"],
             ["--list-shard", "8/7"], ["--shard", "0/3"], ["--shard"], ["--list-shard"],
             ["--shard", "1/2", "--shard", "2/2"],
             ["--list-shard", "1/2", "--execution-report", "/abs/report"],
             ["--shard", "1/2", "--list-shard", "1/2"], ["--execution-report", "relative"],
             ["--unknown", "x"], ["--execution-report", "/abs/report", "--execution-report",
                                  "/abs/other"])
    check("roster/shard-argv-parse",
          ([this._parse_shard(text) for text in texts], [this._config_argv(argv) for argv in argvs]),
          ([(1, 1), (1, 2), (2, 2), None, None, None, None, None, (63, 64), (64, 64), (1, 64),
            None, None, None, None, None, None, None, None, None, None, None, None, None, None,
            None, None, None, None, None],
           [(None, None, False), ("/abs/report", None, False), (None, (2, 3), False),
            ("/abs/report", (2, 3), False), ("/abs/report", (2, 3), False), (None, (7, 7), True),
            None, None, None, None, None, None, None, None, None, None]))

    rows = tuple((name,) for name in ("a", "b", "c", "d", "e"))
    a, b, c, d, e = rows
    check("roster/shard-assignment-fixed",
          [this._shard_members(rows, k, n) for k, n in (
              (1, 1), (1, 2), (2, 2), (1, 3), (2, 3), (3, 3), (4, 7), (5, 7), (6, 7), (7, 7))]
          + [this._shard_members((), k, 3) for k in (1, 2, 3)],
          [rows, (a, c, e), (b, d), (a, d), (b, e), (c,), (d,), (e,), (), (), (), (), ()])

    def overlap(roster, k, n):
        return tuple(roster)

    def drop(roster, k, n):
        return tuple(roster[:-1]) if k == 1 else ()

    def foreign(roster, k, n):
        return tuple(roster) + (("z",),) if k == 1 else ()

    check("roster/shard-partition-fixtures",
          [this._shard_partition_problems(roster, n) for roster, n in (
              ((), 1), ((), 3), (rows[:1], 1), (rows, 1), (rows, 2), (rows[:3], 5), (rows, 7),
              (rows[:1], 64))]
          + [this._shard_partition_problems(rows, n, rule) for rule, n in (
              (overlap, 2), (drop, 1), (foreign, 1))],
          [[], [], [], [], [], [], [], [],
           ["in shards [1, 2]: ('a',)", "in shards [1, 2]: ('b',)", "in shards [1, 2]: ('c',)",
            "in shards [1, 2]: ('d',)", "in shards [1, 2]: ('e',)"],
           ["in no shard: ('e',)"], ["not in the roster: ('z',) (shards [1])"]])

    try:
        registered = _registered_selftests()
        lanes = {lane: this._config_lane_roster(lane, registered) for lane, _, _ in runners}
        real = [lanes["combined"] == registered, lanes["system"] == registered,
                lanes["malformed"] == tuple(
                    argv for argv in registered
                    if _command_identity(argv) not in CONFIG_EXCLUSIONS["malformed"]),
                len(lanes["malformed"]) + len(CONFIG_EXCLUSIONS["malformed"]) == len(registered)]
        for lane, members in sorted(lanes.items()):
            if not members:
                real.append(lane + ": empty lane roster")
            for n in (1, 2, 3, 4, 5, 6, 7, this.SHARD_MAX):
                real.extend("{} {}: {}".format(lane, n, problem)
                            for problem in this._shard_partition_problems(members, n))
    except (OSError, ValueError) as exc:
        lanes, real = {}, ["cannot build the roster: {}".format(exc)]
    check("roster/shard-partition-real", real, [True, True, True, True])

    sink = io.StringIO()
    variants = (("tools/a.py", "--self-test"), ("tools/b.py",), ("tools/b.py", "--self-test"),
                ("tools/c.py", "--self-test"))
    scope = []
    with patch.object(this, "SHARD", None), patch.object(this, "SHARD_RUN", {}), \
            patch.object(this, "SHARD_LEFT", set()), contextlib.redirect_stdout(io.StringIO()):
        scope.append(("unsharded", this._shard_select(variants) is variants,
                      this._shard_leaves("tools/a.py", ("a/rc",)), this._shard_scope(variants),
                      sorted(this.SHARD_LEFT)))
    with patch.object(this, "SHARD", (2, 2)), patch.object(this, "SHARD_RUN", {}), \
            patch.object(this, "SHARD_LEFT", set()), contextlib.redirect_stdout(io.StringIO()):
        try:
            this._shard_leaves("tools/a.py", ("a/rc",))
            early = "no refusal"
        except ValueError as exc:
            early = str(exc)
        scope.append(("sharded", early, this._shard_select(variants),
                      this._shard_leaves("tools/a.py", ("a/rc", "a/hooks")),
                      this._shard_leaves("tools/b.py", ("b/rc",)),
                      this._shard_leaves("tools/absent.py", ("absent/rc",)),
                      this._shard_scope(list(variants)), sorted(this.SHARD_LEFT)))
    with patch.object(this, "SHARD", (3, 3)), patch.object(this, "SHARD_RUN", {}), \
            patch.object(this, "SHARD_LEFT", set()), contextlib.redirect_stdout(io.StringIO()):
        scope.append(("empty", this._shard_select(variants[:2], sink), sink.getvalue(),
                      dict(this.SHARD_RUN)))
    scope.append(("reconcile", [this._execution_set_findings(expected, executed, left)
                                for expected, executed, left in (
                                    ({"a", "b", "c"}, {"a", "b"}, set()),
                                    ({"a", "b", "c"}, {"a", "b"}, {"c"}),
                                    ({"a", "b"}, {"a", "b", "d"}, {"e"}),
                                    ({"a", "b"}, {"a", "b"}, {"b"}))]))
    check("roster/shard-lane-scope", scope, [
        ("unsharded", True, False, variants, []),
        ("sharded", "a sharded lane asked about a member before selecting its shard",
         (variants[1], variants[3]), True, False, False, [variants[1], variants[3]],
         ["a/hooks", "a/rc"]),
        ("empty", None, "SELF-TEST HARNESS ERROR: shard 3/3 holds no member of the 2-member lane"
                        " roster; nothing was run (cannot evaluate)\n", {}),
        ("reconcile", [["execution-set/missing: c"], [],
                       ["execution-set/extra: d", "execution-set/left-unexpected: e"],
                       ["execution-set/left-and-run: b"]])])

    # _config_lane_main itself, over a recording stand-in for the engine main() it hands off to
    # and a recording stand-in lane, so no git, temp tree or config member is ever involved.
    fixture = tuple(("tools/{}.py".format(name), "--self-test") for name in "abcde")
    lane_main = []
    for argv in (["--shard", "2/3", "--execution-report", "/abs/report"],
                 ["--execution-report", "/abs/report", "--shard", "3/3"], [],
                 ["--execution-report", "/abs/report"]):
        calls, ran = [], []

        def recording_lane(lane_base, ran=ran):
            members = this._shard_select(this._config_lane_roster("combined", fixture))
            ran.extend(members or ())
            return None if members else 2

        def stand_in_main(report_path, lanes, calls=calls):
            calls.append((report_path, this.SHARD, lanes is recording_lane, lanes(base)))
            return 7  # a distinctive result, so a hardcoded success cannot pass

        with patch.object(this, "main", stand_in_main), patch.object(this, "SHARD", None), \
                patch.object(this, "SHARD_RUN", {}), patch.object(this, "SHARD_LEFT", set()), \
                contextlib.redirect_stdout(io.StringIO()):
            lane_main.append((this._config_lane_main(argv, "combined", recording_lane), calls,
                              ran))
    check("roster/shard-lane-main", lane_main, [
        (7, [("/abs/report", (2, 3), True, None)], [fixture[1], fixture[4]]),
        (7, [("/abs/report", (3, 3), True, None)], [fixture[2]]),
        (7, [(None, None, True, None)], list(fixture)),
        (7, [("/abs/report", None, True, None)], list(fixture))])

    try:
        # Python sources parsed for ast, never runner or workflow text; read as bytes so no new
        # text-read site joins check_ci_parity's reviewed read-API allowlist.
        engine_source = Path(this.__file__).read_bytes().decode("utf-8")
        wiring = {lane: _shard_wiring_problems(
            lane, (ROOT / relative).read_bytes().decode("utf-8"), lane_name, engine_source)
            for lane, relative, lane_name in runners}
    except (OSError, SyntaxError, ValueError) as exc:
        wiring = "cannot read the runners: {}".format(exc)
    check("roster/shard-lane-wiring", wiring, {lane: [] for lane, _, _ in runners})

    folder = base / "shard-cli"
    folder.mkdir()
    env = dict(os.environ, TMPDIR=str(folder))
    cli, timeouts = [], []
    for lane, relative, _ in runners:
        launches = {}
        for args in (("--list-shard", "1/1"), ("--list-shard", "1/2"), ("--list-shard", "2/2"),
                     ("--list-shard", "0/2"), ("--shard", "3/2")):
            rc, out, err = _run_bounded(
                [sys.executable, "-I", "-B", str(ROOT / relative), *args], str(folder), env, 120,
                "shard listing {} {}".format(relative, " ".join(args)), "CONTROL ")
            if _is_timeout(rc):
                timeouts.append(rc)
            launches[args[1] if args[0] == "--list-shard" else "run " + args[1]] = (
                rc, [line for line in out.split("\n") if line])
        members = lanes.get(lane, ())
        cli.append((lane, {key: value[0] for key, value in launches.items()},
                    [launches[key][1] == [" ".join(argv) for argv in shard] for key, shard in (
                        ("1/1", members), ("1/2", this._shard_members(members, 1, 2)),
                        ("2/2", this._shard_members(members, 2, 2)))],
                    bool(members), launches["0/2"][1], launches["run 3/2"][1]))
    out, err = io.StringIO(), io.StringIO()

    def roster_fault():
        raise KeyError("injected roster fault")

    with patch.object(this, "_registered_selftests", roster_fault):
        cli.append(("roster-error", {"rc": this._list_shard("combined", (1, 2), out, err)},
                    out.getvalue(), err.getvalue()))
    want = [(lane, {"1/1": 0, "1/2": 0, "2/2": 0, "0/2": 2, "run 3/2": 2}, [True, True, True],
             True, [], []) for lane, _, _ in runners] + [
        ("roster-error", {"rc": 2}, "", "SELF-TEST HARNESS ERROR: cannot build the config roster:"
                                        " KeyError: 'injected roster fault'\n")]
    check("roster/shard-list-cli", cli, want,
          tuple(timeouts) if timeouts and all(
              got == expected or any(_is_timeout(value) for value in got[1].values())
              for got, expected in zip(cli, want)) else None)
    shutil.rmtree(folder, ignore_errors=True)


def _system_pin_checks(base):
    import types
    # Level 0 parse and compile: the mutant must not follow -O/-OO.
    tree = _optlevel.parse(Path(_git_fixture_env.__file__).read_text(encoding="utf-8"))
    assignments = [node for node in ast.walk(tree) if isinstance(node, ast.Assign)
                   and any(ast.unparse(t) == "os.environ['PATH']" for t in node.targets)]
    if len(assignments) != 1:
        raise ValueError("cannot uniquely mutate lifecycle PATH installation")
    assignments[0].value = _optlevel.parse('saved.get("PATH", os.defpath)', mode="eval").body
    mutant = types.ModuleType("fixture_path_mutant")
    exec(compile(ast.fix_missing_locations(tree), "<path-removal-mutant>", "exec", optimize=0),
         mutant.__dict__)
    pins, restored = _system_pin_probe(base, _git_fixture_env.fixture_git_lifecycle)
    check("env/lifecycle-system-pins", pins, (0, ["1", os.devnull]))
    check("env/lifecycle-restores-caller", restored, True)
    pins, restored = _system_pin_probe(base, mutant.fixture_git_lifecycle)
    check("env/lifecycle-path-removal-red", (pins, restored), ((0, ["", ""]), True))


def _main_verdict_control(sleeper, fixture, run=None):
    """The production config/member-timeout-main-verdict check: _main_verdict_scenarios through
    run (default _run_bounded), checked with its own partial cause. _mixed_timeout_controls runs
    this same function over an injected runner, so the cause this check passes is pinned."""
    observed, cause = _main_verdict_scenarios(sleeper, fixture, run)
    check("config/member-timeout-main-verdict", observed, MAIN_VERDICT_EXPECTED, cause)
    return observed


def _mixed_timeout_controls(sleeper):
    """config/member-timeout-main-verdict-mixed: _main_verdict_control (the production check
    call, against a private finding record) over an injected runner in which one scenario's
    child reaches its bound while the other returns, in BOTH scenario orders: a definite
    mismatch beside the timeout (the attributed child times out and the definite child exits 2,
    or the definite child times out and the attributed child exits 1) keeps the finding definite
    and _verdict exits 1; a correct result beside the timeout is attributed and exits 2.
    config/timeout-offenders-split: a lane with one member that only timed out and one definite
    offender lists ONLY the definite one, in _registered_offenders and in _lifecycle_finding, in
    both results orders; with only the timed-out member the finding is attributed; an
    unrecorded timeout message is definite; a lifecycle probe problem beside a member that only
    timed out keeps the lifecycle finding definite."""
    import contextlib
    import io
    from unittest.mock import patch

    this = _gfe

    line = "CONFIG-INJECTION TIMEOUT: {} reached its 5 s bound (cannot evaluate)\n".format(sleeper)
    right = {"attributed": (2, line + "SELF-TEST CANNOT EVALUATE\n  - probe/attributed-rc\n", ""),
             "definite": (1, line + "SELF-TEST FAIL:\n  - probe/definite\n  - "
                          "probe/attributed-rc\n", "")}
    codes = []
    for plan in ({"attributed": "timeout", "definite": (2, "", "")},
                 {"attributed": (1, "", ""), "definite": "timeout"},
                 {"attributed": "timeout", "definite": "right"},
                 {"attributed": "right", "definite": "timeout"}):
        def fake(argv, cwd, env, bound, label, banner, plan=plan):
            outcome = plan[argv[-1]]
            if outcome == "timeout":
                return "TIMEOUT: {} reached its {} s bound (cannot evaluate)".format(
                    label, bound), "", ""
            return right[argv[-1]] if outcome == "right" else outcome

        failures, caused, executed = [], {}, []
        with patch.object(this, "FAILURES", failures), \
                patch.object(this, "TIMEOUT_CAUSED", caused), \
                patch.object(this, "EXECUTED", executed), \
                patch.object(this, "_EXECUTED_SET", set()):
            observed = _main_verdict_control(sleeper, sleeper.parent, fake)
        timeouts = [entry for entry in observed if _is_timeout(entry)]
        with contextlib.redirect_stdout(io.StringIO()):
            code = _verdict(failures, timeouts, caused)
        codes.append((executed, len(failures), [len(cause) for cause in caused.values()], code))
    ran = ["config/member-timeout-main-verdict"]
    check("config/member-timeout-main-verdict-mixed", codes,
          [(ran, 1, [], 1), (ran, 1, [], 1), (ran, 1, [1], 2), (ran, 1, [1], 2)])

    timeout = "TIMEOUT: opf/tools/x.py --self-test reached its 1 s bound (cannot evaluate)"
    stalled = (("opf/tools/x.py", "--self-test"), (timeout, b"", b"", b""))
    failed = (("opf/tools/y.py", "--self-test"), (1, b"", b"", b""))
    got = []
    for pairs in ((stalled, failed), (failed, stalled), (stalled,)):
        results = dict(pairs)
        got.append((_registered_offenders(results, [timeout]),
                    _lifecycle_finding(list(results), results, set(), [], [timeout])))
    got.append(_registered_offenders(dict((stalled,)), []))
    got.append(_lifecycle_finding([stalled[0]], dict((stalled,)), set(), ["m.e: (1, [])"],
                                  [timeout]))
    check("config/timeout-offenders-split", got,
          [(([("opf/tools/y.py", "--self-test")], ()), ((["opf/tools/y.py"], []), ())),
           (([("opf/tools/y.py", "--self-test")], ()), ((["opf/tools/y.py"], []), ())),
           (([("opf/tools/x.py", "--self-test")], (timeout,)),
            ((["opf/tools/x.py"], []), (timeout,))),
           ([("opf/tools/x.py", "--self-test")], ()),
           (([], ["m.e: (1, [])"]), ())])


def _timeout_cleanup_order_controls(sleeper):
    """config/member-timeout-record-before-cleanup: when _run_bounded's cleanup starts, the
    timeout is already in the record (a cleanup moved ahead of the record fails this).
    config/member-timeout-cleanup-on-raise: when the announcement stream raises, or the record
    itself raises, the exception still propagates AND the child has been killed and reaped
    (returncode -SIGKILL) first (a cleanup skipped by the raise leaves returncode None and fails
    this). config/member-timeout-diagnostic-guarded: with a cleanup problem injected and a
    stream that refuses the cleanup diagnostic, a successful record still returns the timeout
    tuple, and a failed record still propagates the record's own exception, the child reaped in
    both. config/member-timeout-interrupt-cleanup: a KeyboardInterrupt injected into the wait
    still propagates, after the child has been killed and reaped. Every child spawned here is
    killed afterwards whatever the code under test did."""
    import contextlib
    import io
    from unittest.mock import patch

    this = _gfe
    real_stop = _stop_member_group
    real_popen = subprocess.Popen
    spawned, interrupt = [], []

    def spawn(*args, **kwargs):
        child = real_popen(*args, **kwargs)
        spawned.append(child)
        if interrupt:
            interrupt_first_wait(child)
        return child

    class RaisingStream:
        def write(self, text):
            raise RuntimeError("injected announcement failure")

        def flush(self):
            pass

    class RaisingRecord:
        def append(self, entry):
            raise RuntimeError("injected record failure")

    class RefusingCleanupReport(io.StringIO):
        def write(self, text):
            if "cleanup after" in text:
                raise OSError("injected cleanup-report failure")
            return super().write(text)

    class InjectedInterrupt(KeyboardInterrupt):
        pass

    def interrupt_first_wait(child):
        real_communicate, calls = child.communicate, []

        def communicate(*c_args, **c_kwargs):
            calls.append(c_kwargs.get("timeout"))
            if len(calls) == 1:
                raise InjectedInterrupt("injected interrupt in the wait")
            return real_communicate(*c_args, **c_kwargs)

        child.communicate = communicate

    def stop_with_problem(proc):
        return real_stop(proc) + ["injected cleanup problem"]

    argv = [sys.executable, "-I", "-B", str(sleeper)]
    snapshots = []
    recorded = []

    def stop_after_record(proc):
        snapshots.append(list(recorded))
        return real_stop(proc)

    order, outcomes, guarded, interrupted = "not run", [], [], "not run"
    try:
        with patch.object(subprocess, "Popen", spawn), \
                patch.object(this, "_stop_member_group", stop_after_record), \
                contextlib.redirect_stderr(io.StringIO()):
            rc, _, _ = _run_bounded(argv, str(sleeper.parent), dict(os.environ), 2,
                                    "record-order control", "CONTROL ", recorded, io.StringIO())
        order = (_is_timeout(rc), recorded == [rc], snapshots == [[rc]])
        for record, stream in (([], RaisingStream()), (RaisingRecord(), io.StringIO())):
            first = len(spawned)
            try:
                with patch.object(subprocess, "Popen", spawn), \
                        contextlib.redirect_stderr(io.StringIO()):
                    _run_bounded(argv, str(sleeper.parent), dict(os.environ), 2,
                                 "cleanup-on-raise control", "CONTROL ", record, stream)
                raised = None
            except RuntimeError as exc:
                raised = str(exc)
            outcomes.append((raised, [child.returncode for child in spawned[first:]],
                             [_is_timeout(entry) for entry in record]
                             if isinstance(record, list) else None))
        for record in ([], RaisingRecord()):
            first, stream, rc, raised = len(spawned), RefusingCleanupReport(), None, None
            try:
                with patch.object(subprocess, "Popen", spawn), \
                        patch.object(this, "_stop_member_group", stop_with_problem), \
                        contextlib.redirect_stderr(io.StringIO()):
                    rc, _, _ = _run_bounded(argv, str(sleeper.parent), dict(os.environ), 2,
                                            "diagnostic-guard control", "CONTROL ", record,
                                            stream)
            except Exception as exc:
                raised = "{}: {}".format(type(exc).__name__, exc)
            guarded.append((raised, _is_timeout(rc),
                            [entry == rc for entry in record] if isinstance(record, list)
                            else None,
                            stream.getvalue() == ("CONTROL {}\n".format(rc)
                                                  if _is_timeout(rc) else ""),
                            [child.returncode for child in spawned[first:]]))
        first, raised = len(spawned), None
        interrupt.append(True)
        try:
            with patch.object(subprocess, "Popen", spawn), \
                    contextlib.redirect_stderr(io.StringIO()):
                _run_bounded(argv, str(sleeper.parent), dict(os.environ), 60,
                             "interrupt control", "CONTROL ", [], io.StringIO())
        except (InjectedInterrupt, Exception) as exc:
            raised = "{}: {}".format(type(exc).__name__, exc)
        finally:
            interrupt.clear()
        interrupted = (raised, [child.returncode for child in spawned[first:]])
    finally:
        for child in spawned:
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except OSError:
                    child.kill()
                try:
                    child.wait(timeout=CONFIG_MEMBER_REAP_SECONDS)
                except subprocess.TimeoutExpired:
                    pass
    check("config/member-timeout-record-before-cleanup", order, (True, True, True))
    check("config/member-timeout-cleanup-on-raise", outcomes,
          [("injected announcement failure", [-signal.SIGKILL], [True]),
           ("injected record failure", [-signal.SIGKILL], None)])
    check("config/member-timeout-diagnostic-guarded", guarded,
          [(None, True, [True], True, [-signal.SIGKILL]),
           ("RuntimeError: injected record failure", False, None, True, [-signal.SIGKILL])])
    check("config/member-timeout-interrupt-cleanup", interrupted,
          ("InjectedInterrupt: injected interrupt in the wait", [-signal.SIGKILL]))


def _member_close_controls(fixture):
    """config/member-off-main-thread: _run_bounded called from the main thread starts the child
    (Popen) and waits in communicate() on another thread, returns its exit code, and leaves the
    registry empty. config/member-closing-refuses-start: once closing is set no child starts and
    the refusal comes back as the launch-error message (_closing_refusal_control).
    config/member-grandchild-after-normal-exit:
    a member whose leader exits 0 leaving a grandchild in its group (stdio on /dev/null, so the
    wait returns), run on BOTH signalling paths whatever the kernel: the pidfd process-group path
    (where the kernel has it) has the grandchild killed by the cleanup and the group released; the
    numeric fallback, forced by giving pidfd_send_signal a flag every kernel refuses with EINVAL
    (and the expectation on a kernel without the pidfd flag), leaves the grandchild alive and the
    group RETAINED (one group registered, the cleanup diagnostic naming it), and releases it once
    the recorded survivor is killed here. The _CLOSE_PROBE_CHILD scenarios, each in its own
    interpreter, with the handlers restored after main() (a real SIGINT raises again), the
    registry lock free and every recorded process dead unless noted, within 30 s of each signal
    or injected failure, less the time the harness's own lock-holder releases measurably spent
    inside that window (the members' bound is 90 s): config/member-close-on-interrupt,
    "pooled", "communicate",
    "leader-first" and "setsid" end in KeyboardInterrupt with no group registered (the setsid
    holder alive, out of reach of the group kill); config/member-close-handlers, "close" ends in
    KeyboardInterrupt, which _raise_held raises once after the second close, with the handler
    installed at the entry of BOTH closes and both SIGINTs deferred until then, "sigterm"
    ends in SystemExit(143), "install" in KeyboardInterrupt with SIGINT restored, and "split-T-I",
    "split-T-II", "split-TI-I" and "split-IT-I" (a SIGTERM held inside _closing_refusal_control
    and raised by _reopen_members, SIGINTs held at the entry of main()'s closes) each in
    SystemExit(143), with the signals each drain held reported, and "late-monitor" a monitor
    released only into the post-main teardown (its in_communicate observation gated, the member's
    own 10 s bound ending main() first, so main() returns 2 with the CANNOT EVALUATE line): its
    SIGINT lands inside the post-main worker joins, is absorbed by the teardown's deferring
    handler and is reported as the deliberate "late SIGINT" handshake, so the report survives a
    signal delivered during the join (in every other scenario a non-deliberate absorbed late
    signal is timing alone, never a definite finding: the run is a harness timeout,
    cannot-evaluate, with every field outside the _STATE_EVIDENCE allowlist stood down and
    the allowlist still compared, _scenario_timeout_record);
    config/member-close-lock, "lock": no KeyboardInterrupt and the lock free after the direct
    close, no close left blocked in the real-signal loop, with the lock held by another thread a
    member start and the close each give up within the lock bound (the start a recorded timeout,
    the close a problem), main() ends in KeyboardInterrupt (the SIGINT at the close's acquire is
    deferred, and _raise_held raises it once after the second close); the same scenario pins
    the child's timeout producers on deliberate quick exercises, each consumed in the child so no
    timeout is recorded: the monitor's never-sent record for both of its early returns
    ("monitor_pin": the missing and unsent entries, and that nothing was sent), the lock
    holder's own expiry record ("expiry_pin": its count and the final lock state, both read
    only AFTER release() joined the holder, so a holder paused between recording and
    releasing never pins a held lock; a producer that never records within 30 s is itself a
    recorded harness handshake, fail closed, standing the pin's fields down), and the
    reached-bound recorder over_bound on an over-budget and an under-budget value against a
    private sink ("bound_pin"), so removing any of these producers fails its pin;
    config/member-failed-no-late-launch, "failed" and "failed-signal": member b's late start is
    refused, and the ValueError propagates ("failed") or the SIGINT deferred at the failed-member
    branch's acquire is raised by _raise_held once after the second close ("failed-signal"), and
    with member b never reporting running, member a's expired handshake raises HandshakeTimeout and
    never the injected failure ("failed-handshake"); "failed-stalled" is the deterministic twin
    of a merely slow git: its one member fails WITHOUT arriving (nothing is sent, deliberately,
    _DELIBERATE_EMPTY_SEND), so a_arrived, a_raises and the send list hold the slow-git state in
    every run while every compared field stays structural, and an edit that ties an
    allowlisted field to member a's arrival or raise or to the send list, on code that run
    executes and not also dependent on any other state that differs from a slow "failed"
    run, is a definite mismatch there in a healthy run (THE RESIDUAL, stated in
    _allowlist_producers: ANY producer that neither net catches passes both nets (the value
    pin catches only by a compared field differing from its want, a missing report
    included, in a run within the scenarios' bounds, and the producer oracle only by a
    refusal or by a change to a pinned signature, such as a traced read adding a name to
    it), whatever the condition under which it changes an allowlisted field: what a slow
    positive control alters (member b's presence, the outcome text, or member a's arrival
    or raise or the send list on member b's path and run_member, which this run never
    executes), the scenario's name, a stall's length, the Python version, wall clock or
    environment, or anything else, and whatever carries it, a form the oracle neither
    traces nor refuses or a traced test whose names are all pinned already (pinned_version,
    a pure-local gate); only a run in which that condition holds can catch it, a slow
    positive control being one such run for a condition it alters);
    TIMING ALONE IS NEVER A DEFINITE FINDING
    in these scenarios: member b times the kill sweep in bounded stages (member a's raise, the
    failed-member branch entering the sweep, the harness lock holders' release, the real
    sweep's return), and every reached bound, whoever was slow, is recorded by the parent as a
    cannot-evaluate timeout (_scenario_timeout_record), failing the run closed, never passing
    it and never reading as a definite finding; the definite evidence is non-timing state the
    finished run left, read after main() ended: the outcome, the registry and recorded process
    state, the refusal records, the late-launch records, the "member_a" flags (member a's
    positive control ran and raised; the positive control's 60 s bound shapes them, and a
    wrong member_a is never definite: it leaves the send list empty, so the completion
    budget is recorded beside it and it stands down, and a pool that never ran member a is
    cannot-evaluate, fail closed, never a pass) and the "evidence"
    flags (the failed-member branch itself called the kill sweep, witnessed by the sweep
    wrapper from its caller, never by a deadline, and that caller check discriminates: a
    sweep the harness calls after main() is not counted), so a branch that never sweeps
    stays definite while a merely slow run is cannot-evaluate; the same check pins the
    sweep's ordering statically
    ("sweep-site", _sweep_call_sites): exactly one kill-sweep call inside the failed-member
    except handler, with no worker wait in the handler before it, before the finally block
    that waits for the workers, a source-order fact with no deadline involved, so the sweep
    moved after the worker wait, or a waiting shutdown placed before it in the handler
    (only a literal wait=False is exempt: a bare shutdown(), a positional
    shutdown(True, ...) and shutdown(wait=True, cancel_futures=False), whose literal False
    names another keyword, count as waits, pinned by the bare, positional and cancel
    probes), is
    definite, and the oracle's own discrimination is pinned ("sweep-oracle"); EVERY recorded
    timeout in any scenario (an expired harness handshake, _handshake_expired, whose own
    mapping is pinned there too; a reached code-owned bound in the "missing" extras; an owed
    signal never sent, "unsent"; the completion budget, main() ending within 30 s of every
    send less the measured harness stalls; the expiry pin) is graded by ONE shared rule,
    never a per-site choice: a handshake kind naming a thread its bounded join left alive
    replaces the whole observation, and otherwise every field outside the _STATE_EVIDENCE
    allowlist (the restored handlers, the free lock, the evidence flags) stands down
    (_stood_down), so a restoration defect, a held lock or a false evidence flag beside any
    timeout stays definite while timing alone never is (the "record-map" entry pins the
    reached-bound, unsent, budget, combined-failure, per-kind, outlive, expiry-pin,
    stray-bound, late-signal and slow-positive-control mappings, all classifier pins on
    hand-written observations, the _STATE_EVIDENCE tuple's exact membership verbatim and
    the stand-down of every extras key the child writes; "producer-map" pins the producers
    themselves, read from the child's source: the names every write of an allowlisted key
    reads, closed over their origins, so a child tying evidence, lock_free or restored to
    timing again through a form that oracle traces, by a read that adds a name to a
    pinned signature, fails definitively even in a healthy run, and "producer-oracle" that
    oracle's discrimination on mutated copies of the source, the residual's examples
    included at their empty diff; "slow-control" pins the stalled run's slow-control
    record, read from the child's source (_slow_control_record);
    "down-map" pins the oracle-down stand-down);
    config/member-close-unresolved-verdict, "unresolved":
    main() returns 2 with
    the CANNOT EVALUATE line and no PASS line, the group still registered, then released once the
    injection is removed; "release-timeout" and "start-timeout": a registry lock refused once and
    then free, so the closes end cleanly, still makes main() return 2 with the CANNOT EVALUATE
    line, no PASS line, no group registered and the refusal recorded; "sweep-refused",
    "close-refused", "close-wait-refused", "close-left-refused" and "failed-refused" the same for
    a refusal at the first close's kill sweep, at each of its own three acquires (the refused line
    offset matching _close_lock_sites) and at the failed-member branch, so a refusal is pinned to
    persist at all five sites; the same check requires _close_lock_sites to see exactly one
    with-form acquisition per refused-site scenario ("close-sites"), so a fourth acquisition of
    the registry lock in _close_members, a direct acquire call or a form the oracle refuses fails
    it definitively, and an oracle that cannot read _close_members at all is cannot-evaluate,
    with only the site= fields it informs stood down and every other field of the refused-site
    scenarios still compared (_oracle_down_sites, whose mapping the synthetic "down-map" entry
    pins on a probe got whatever the real oracle's health); the
    same check pins the oracle's own discrimination ("close-oracle"): a probe def named
    _close_members yields its three with-form sites, the same body renamed at the same
    recorded line raises LookupError, never a fail-open site list, and a probe spelling the lock
    through globals(), a module attribute or getattr yields "unrecognized" for each such
    reference, never a silently shorter site list.
    config/member-closing-refuses-start also requires the "closing-control" scenario:
    a real SIGINT inside the control is held there and raised right after it (KeyboardInterrupt,
    nothing after the control runs). config/member-close-signal-sweep: the _CLOSE_SWEEP_CHILD
    child exited 0 and its sweep reports no failing run in any mode (line, instruction, pair;
    SIGINT first and SIGTERM first; the plain body and the failed-member branch body), clean
    baselines and every window function reached, and the report parser accepts a clean synthetic
    report after exit 0 and refuses the same report after exit 1; the number of runs per mode is
    printed on a MEMBER CLOSE SWEEP line.
    Every process recorded here is killed afterwards whatever the code under test did
    (_kill_recorded)."""
    import contextlib
    import io
    import types
    from unittest.mock import patch

    this = _gfe
    member = fixture / "group_member.py"
    member.write_text(_GROUP_MEMBER_FIXTURE, encoding="utf-8")
    real_popen = subprocess.Popen
    threads, waits = [], []

    def spawn(*args, **kwargs):
        threads.append(threading.current_thread() is threading.main_thread())
        child = real_popen(*args, **kwargs)
        real_communicate = child.communicate

        def communicate(*c_args, **c_kwargs):
            waits.append(threading.current_thread() is threading.main_thread())
            return real_communicate(*c_args, **c_kwargs)

        child.communicate = communicate
        return child

    with patch.object(subprocess, "Popen", spawn):
        rc, _, _ = _run_bounded([sys.executable, "-I", "-B", "-c", "pass"], str(fixture),
                                dict(os.environ), 60, "off-main control", "CONTROL ", [],
                                io.StringIO())
    check("config/member-off-main-thread", (rc, threads, waits[:1], len(_MEMBERS["groups"])),
          (0, [False], [False], 0), (rc,) if _is_timeout(rc) else None)

    del threads[:]
    refused_start = (_closing_refusal_control(fixture, spawn), list(threads))

    def normal_exit(path, fallback):
        """One normal-exit member on one signalling path: (rc, recorded states, groups it left
        registered, whether the cleanup diagnostic says the group stays registered, whether each
        retained group was confirmed empty and released after the recorded survivor was killed,
        groups still registered after that)."""
        folder = fixture / "normal-exit-{}".format(path)
        folder.mkdir()
        forced = (patch.object(this, "PIDFD_SIGNAL_PROCESS_GROUP", 1 << 30) if fallback
                  else contextlib.nullcontext())
        before, diagnostic, released = set(_MEMBERS["groups"]), io.StringIO(), []
        with forced:
            try:
                rc, _, _ = _run_bounded([sys.executable, "-I", "-B", str(member), str(folder),
                                         "n", "exit"], str(folder), dict(os.environ), 120,
                                        "normal-exit control ({})".format(path), "CONTROL ", [],
                                        diagnostic)
                states = _recorded_states(folder)
                retained = [group for group in _MEMBERS["groups"] if group not in before]
            finally:
                _kill_recorded(folder)
            for group in retained:
                # On a helper thread, so the main thread never takes the registry lock while closing
                # is clear (a signal handler raising inside that acquire would leave it held).
                helper = threading.Thread(target=lambda group=group: released.append(
                    _member_group_empty(group) is None and _release_member_group(group) is None))
                helper.start()
                helper.join()
        return (rc, states, len(retained), "stays registered" in diagnostic.getvalue(), released,
                len([group for group in _MEMBERS["groups"] if group not in before]))

    retention = (0, {"n.grandchild": "alive", "n.leader": "dead"}, 1, True, [True], 0)
    got = [normal_exit("pidfd", False), normal_exit("fallback", True)]
    want = [(0, {"n.grandchild": "dead", "n.leader": "dead"}, 0, False, [], 0)
            if _pidfd_group_signal_supported() else retention, retention]
    timed_out = tuple(entry[0] for entry in got if _is_timeout(entry[0]))
    check("config/member-grandchild-after-normal-exit", got, want,
          timed_out if timed_out and all(_is_timeout(entry[0]) or entry == expected
                                         for entry, expected in zip(got, want)) else None)

    got = {}
    for scenario in ("pooled", "communicate", "leader-first", "setsid", "close", "sigterm",
                     "install", "split-T-I", "split-T-II", "split-TI-I", "split-IT-I", "lock",
                     "failed", "failed-signal", "failed-handshake", "failed-stalled",
                     "unresolved",
                     "release-timeout", "start-timeout", "sweep-refused", "close-refused",
                     "close-wait-refused", "close-left-refused", "failed-refused",
                     "closing-control", "late-monitor"):
        folder = fixture / "close-{}".format(scenario)
        folder.mkdir()
        try:
            rc, out, err = _run_bounded(
                [sys.executable, "-I", "-B", "-c", _CLOSE_PROBE_CHILD, str(ROOT / "tools"),
                 scenario, str(folder), str(member)], str(folder), dict(os.environ), 300,
                "member-close child ({})".format(scenario), "CONTROL ")
        finally:
            _kill_recorded(folder)
        if _is_timeout(rc):
            got[scenario] = rc
            continue
        report = out.rpartition("PROBE-REPORT ")[2].partition("\n")[0]
        try:
            outcome, registered, states, timely, extra = json.loads(report)
            got[scenario] = (scenario, outcome, registered, sorted(set(states.values())),
                             len(states), timely, extra)
            got[scenario] = _scenario_timeout_record(scenario, got[scenario], extra)
        except (TypeError, ValueError, AttributeError) as exc:
            got[scenario] = (scenario, "no report ({}): rc={} err={!r}".format(
                exc, rc, err[-400:]))
            continue
    got["handshake-map"] = ("handshake-map", [
        _is_timeout(_handshake_expired("failed", dict(handshake=["member b running"]))),
        _handshake_expired("failed-handshake", dict(handshake=["member b running"])) is None,
        _is_timeout(_handshake_expired("failed-handshake", dict(handshake=["member b arrived"]))),
        _handshake_expired("failed", dict()) is None])
    recorded = []
    observation = ("record-probe",)
    kept_state = dict(restored=[True, True, True], lock_free=True)
    bound_message = ("TIMEOUT: member-close child (failed-refused): code-owned bound reached: "
                     "kill sweep (cannot evaluate)")
    bound_extra = dict(missing=["kill sweep"])
    bound_recorded = []
    bound_down = _scenario_timeout_record("failed-refused", observation, bound_extra,
                                          bound_recorded)
    late_message = ("TIMEOUT: member-close child (communicate): handshake not met: "
                    "late SIGINT (cannot evaluate)")
    late_extra = dict(handshake=["late SIGINT"], lines=[False, True])
    late_want = ("communicate", "KeyboardInterrupt", 0, ["dead"], 2, True,
                 dict(restored=[True, True, True], lock_free=True, lines=[False, False]))
    late_recorded = []
    stood_down = _scenario_timeout_record(
        "communicate", ("communicate", "returned 2", 0, ["dead"], 2, True, late_extra),
        late_extra, late_recorded)
    budget_message = ("TIMEOUT: member-close child (failed): completion budget reached "
                      "(cannot evaluate)")
    budget_recorded = []
    budget_down = _scenario_timeout_record(
        "failed", ("failed", "returned 2", 0, ["dead"], 2, False, {}), {}, budget_recorded)
    unsent_message = ("TIMEOUT: member-close child (pooled): owed signal never sent: SIGINT "
                      "(cannot evaluate)")
    registered_message = ("TIMEOUT: member-close child (pooled): code-owned bound reached: "
                          "members registered (cannot evaluate)")
    unsent_extra = dict(missing=["members registered"], unsent=["SIGINT"],
                        restored=[True, True, True], lock_free=True, lines=[False, True])
    unsent_recorded = []
    unsent_down = _scenario_timeout_record(
        "pooled", ("pooled", "returned 2", 0, ["dead"], 4, False, unsent_extra),
        unsent_extra, unsent_recorded)
    in_comm_message = ("TIMEOUT: member-close child (communicate): owed signal never sent: "
                       "SIGINT (cannot evaluate)")
    in_comm_bound = ("TIMEOUT: member-close child (communicate): code-owned bound reached: "
                     "member in communicate (cannot evaluate)")
    in_comm_extra = dict(missing=["member in communicate"], unsent=["SIGINT"],
                         restored=[True, True, True], lock_free=True, lines=[False, True])
    in_comm_recorded = []
    in_comm_down = _scenario_timeout_record(
        "communicate", ("communicate", "returned 2", 0, ["dead"], 2, False, in_comm_extra),
        in_comm_extra, in_comm_recorded)
    partial_message = ("TIMEOUT: member-close child (failed-refused): handshake not met: "
                       "lock hold expired (cannot evaluate)")
    restoration_extra = dict(handshake=["lock hold expired"], restored=[False, True, False],
                             lock_free=True, lines=[False, True], refused=1,
                             caught="injected failed member a", member_a=[True, True],
                             evidence=[True, True])
    restoration_recorded = []
    restoration_down = _scenario_timeout_record(
        "failed-refused",
        ("failed-refused", "returned 2", 0, [], 0, True, restoration_extra),
        restoration_extra, restoration_recorded)
    flag_extra = dict(handshake=["lock hold expired"], restored=[True, True, True],
                      lock_free=True, lines=[False, True], refused=1, member_a=[True, True],
                      evidence=[False, True])
    flag_recorded = []
    flag_down = _scenario_timeout_record(
        "failed-refused", ("failed-refused", "returned 2", 0, [], 0, True, flag_extra),
        flag_extra, flag_recorded)
    # The stray-member registration bound of "close" and "lock" (rounds 14 to 16): the
    # member's very existence at the report is timing, so the recorded states, their count
    # and the in-run pins stand down with every other field off the allowlist, while an
    # allowlisted defect beside the reached bound stays definite.
    stray_message = ("TIMEOUT: member-close child (close): code-owned bound reached: "
                     "members registered (cannot evaluate)")
    stray_extra = dict(missing=["members registered"], restored=[True, True, True],
                       lock_free=True, lines=[False, True], protected=[True])
    stray_recorded = []
    stray_down = _scenario_timeout_record(
        "close", ("close", "KeyboardInterrupt", 0, [], 0, True, stray_extra),
        stray_extra, stray_recorded)
    stray_want = ("close", "KeyboardInterrupt", 0, ["dead"], 2, True,
                  dict(restored=[True, True, True], lock_free=True, lines=[False, False],
                       protected=[True, True]))
    stray_defect_extra = dict(missing=["members registered"], restored=[False, True, False],
                              lock_free=True, lines=[False, True])
    stray_defect = _scenario_timeout_record(
        "close", ("close", "KeyboardInterrupt", 0, [], 0, True, stray_defect_extra),
        stray_defect_extra, [])
    lock_message = ("TIMEOUT: member-close child (lock): code-owned bound reached: "
                    "members registered (cannot evaluate)")
    lock_extra = dict(missing=["members registered"], restored=[True, True, True],
                      lock_free=True, expiry_pin=[0, False],
                      monitor_pin=[[["never"], ["SIGINT"], 0]])
    lock_recorded = []
    lock_down = _scenario_timeout_record(
        "lock", ("lock", "KeyboardInterrupt", 0, [], 0, True, lock_extra),
        lock_extra, lock_recorded)
    # The expiry-pin deadline exhausted (a holder merely slow, round 16): the "expiry pin"
    # handshake is a recorded timeout, so the pin's own fields stand down on both sides and
    # a scheduling delay is never definite.
    pin_message = ("TIMEOUT: member-close child (lock): handshake not met: expiry pin "
                   "(cannot evaluate)")
    pin_extra = dict(handshake=["expiry pin"], expiry_pin=[0, False],
                     restored=[True, True, True], lock_free=True)
    pin_recorded = []
    pin_down = _scenario_timeout_record(
        "lock", ("lock", "KeyboardInterrupt", 0, ["dead"], 2, True, pin_extra),
        pin_extra, pin_recorded)
    pin_want = ("lock", "KeyboardInterrupt", 0, ["dead"], 2, True,
                dict(restored=[True, True, True], lock_free=True, expiry_pin=[1, True]))
    # Every handshake kind the child can record, graded by the one rule: a kind naming a
    # thread its bounded join left alive replaces the whole observation (a live thread can
    # poison the allowlist too), and every other kind stands down to exactly the allowlist,
    # so a restoration defect beside any such expiry stays definite. A kind moved between
    # these tuples fails its vector below.
    joined_kinds = ("lock held", "lock hold expired", "lock released", "member a raised",
                    "member b arrived", "member b running", "member records", "expiry pin",
                    "late SIGINT")
    alive_kinds = ("lock holder finished", "signal sender finished", "monitor finished",
                   "stray member finished")

    def kind_down(kind, restored):
        # Every extras key the child can write rides along, so the per-kind vectors pin
        # BEHAVIOURALLY that everything off the _STATE_EVIDENCE tuple (member_a, late,
        # direct and the rest) is dropped: admitting any of them to the allowlist fails
        # the exact-keys vector over these probes.
        kind_extra = dict(handshake=[kind], restored=restored, lock_free=True,
                          lines=[False, True], refused=1, evidence=[True, True],
                          member_a=[True, True], late=[["b", "closing"]], caught="injected",
                          direct=[None, True, []], loop=[[], True],
                          held=[True, True, [True]], run=["0", 0], released=[[], 0],
                          protected=[True], monitor_pin=[], expiry_pin=[1, True],
                          bound_pin=[], control=["closing", [], True], closes=[[]], site=2,
                          rc=0, after=True)
        return _scenario_timeout_record(
            "failed-refused", ("failed-refused", "returned 2", 0, [], 0, True, kind_extra),
            kind_extra, [])
    # The slow positive control (round 17): member a's git call reaching its 60 s
    # subprocess bound leaves member_a [False, False] while member b's 120 s wait records
    # the "member a observed" bound and the empty send list reaches the completion budget;
    # the TimeoutExpired raised INTO the failed-member handler, which swept, so the
    # allowlisted evidence matches its want, member_a stands down on both sides and the
    # verdict is cannot-evaluate, never a definite mismatch (the classifier vector below,
    # a pin of the mapping on this hand-written observation, not of the child's
    # producer, which "producer-map" pins), while a false evidence flag beside the same
    # record stays definite (the flag_down vector above).
    slow_bound = ("TIMEOUT: member-close child (failed): code-owned bound reached: "
                  "member a observed (cannot evaluate)")
    slow_budget = ("TIMEOUT: member-close child (failed): completion budget reached "
                   "(cannot evaluate)")
    slow_extra = dict(missing=["member a observed"], restored=[True, True, True],
                      lock_free=True, lines=[False, True], late=[],
                      member_a=[False, False], evidence=[True, True])
    slow_recorded = []
    slow_down = _scenario_timeout_record(
        "failed", ("failed", "TimeoutExpired: positive control", 0, [], 0, False,
                   slow_extra), slow_extra, slow_recorded)
    slow_want = ("failed", "ValueError: injected failed member a", 0, [], 0, True,
                 dict(restored=[True, True, True], lock_free=True, lines=[False, False],
                      late=[["b", "the suite is closing: no new member starts"]],
                      member_a=[True, True], evidence=[True, True]))
    stalled_extra = dict(restored=[True, True, True], lock_free=True, lines=[False, False],
                         late=[], member_a=[False, False], evidence=[True, True])
    stalled_obs = ("failed-stalled", "ValueError: injected failed member a", 0, [], 0,
                   False, stalled_extra)
    stalled_recorded = []
    stalled_kept = _scenario_timeout_record("failed-stalled", stalled_obs,
                                            dict(stalled_extra), stalled_recorded)
    stalled_bound = ("TIMEOUT: member-close child (failed-stalled): code-owned bound "
                     "reached: positive control a observed (cannot evaluate)")
    stalled_slow_extra = dict(missing=["positive control a observed"],
                              restored=[True, True, True], lock_free=True,
                              lines=[False, False], late=[], member_a=[False, False],
                              evidence=[True, True])
    stalled_slow_recorded = []
    stalled_slow_down = _scenario_timeout_record(
        "failed-stalled",
        ("failed-stalled", "TimeoutExpired: positive control", 0, [], 0, False,
         stalled_slow_extra), stalled_slow_extra, stalled_slow_recorded)
    got["record-map"] = ("record-map", [
        # A reached code-owned bound ("missing") is a recorded timeout like any other: the
        # probe observation (not a report tuple, so nothing to stand down) becomes the
        # message, the entry is popped and recorded.
        bound_down == bound_message and bound_extra == {}
        and bound_recorded == [bound_message],
        # A reached code-owned bound beside an expired harness handshake: both timeouts are
        # recorded, in that order.
        _is_timeout(_scenario_timeout_record("failed-refused", observation,
                                             dict(missing=["kill sweep"],
                                                  handshake=["lock held"]), recorded)),
        recorded == [bound_message,
                     "TIMEOUT: member-close child (failed-refused): handshake not met: "
                     "lock held (cannot evaluate)"],
        _is_timeout(_scenario_timeout_record("failed-refused", observation,
                                             dict(handshake=["lock held"]), recorded)),
        # A scenario's own deliberate handshake is no timeout: the observation passes
        # through untouched.
        _scenario_timeout_record("failed-handshake", observation,
                                 dict(handshake=["member b running"]), recorded) is observation,
        # A non-deliberate signal absorbed after main() is timing alone, whoever was slow:
        # recorded, and the observation stands down to the allowlist (nothing of it here).
        stood_down == ("communicate",) + (late_message,) * 5 + (
            dict(stood_down=late_message),)
        and late_recorded == [late_message],
        # A False timeliness field (the completion budget reached) is timing alone:
        # recorded, and stood down by the same one rule.
        budget_down == ("failed",) + (budget_message,) * 5 + (
            dict(stood_down=budget_message),)
        and budget_recorded == [budget_message],
        # The wants-side mirror: a stood-down entry reshapes its want with the same
        # allowlist, and every other observation leaves its want unchanged.
        _stood_down_wants([stood_down, budget_down, observation],
                          [late_want, late_want, late_want])
        == [("communicate",) + (late_message,) * 5 + (
                dict(kept_state, stood_down=late_message),),
            ("communicate",) + (budget_message,) * 5 + (
                dict(kept_state, stood_down=budget_message),),
            late_want],
        # One more expired handshake in the same run is recorded too (the probe is not a
        # report tuple, so the message comes back).
        _is_timeout(_scenario_timeout_record("communicate", observation,
                                             dict(handshake=["late SIGINT", "lock held"]),
                                             recorded)),
        len(recorded) == 4,
        # An owed signal the monitor never sent: the reached bound and the unsent signal are
        # both recorded (never also the completion budget: the empty send list is not a late
        # finish), and the observation stands down to the allowlist.
        unsent_down == ("pooled",) + (unsent_message,) * 5 + (
            dict(kept_state, stood_down=unsent_message),)
        and unsent_recorded == [registered_message, unsent_message],
        in_comm_down == ("communicate",) + (in_comm_message,) * 5 + (
            dict(kept_state, stood_down=in_comm_message),)
        and in_comm_recorded == [in_comm_bound, in_comm_message],
        # A lock holder that released at its bound: the allowlist stays compared, so a
        # restoration defect or a false evidence flag beside the expiry is still definite.
        restoration_down == ("failed-refused",) + (partial_message,) * 5 + (
            dict(restored=[False, True, False], lock_free=True,
                 evidence=[True, True], stood_down=partial_message),)
        and restoration_recorded == [partial_message],
        flag_down[6].get("evidence") == [False, True]
        and flag_recorded == [partial_message],
        # The wants-side mirrors for the unsent and the holder-expiry stand-down.
        _stood_down_wants(
            [unsent_down, restoration_down],
            [("pooled", "KeyboardInterrupt", 0, ["dead"], 4, True,
              dict(restored=[True, True, True], lock_free=True, lines=[False, False])),
             ("failed-refused", "returned 2", 0, [], 0, True,
              dict(restored=[True, True, True], lock_free=True, lines=[False, True],
                   refused=1, evidence=[True, True]))])
        == [("pooled",) + (unsent_message,) * 5 + (
                dict(kept_state, stood_down=unsent_message),),
            ("failed-refused",) + (partial_message,) * 5 + (
                dict(kept_state, evidence=[True, True],
                     stood_down=partial_message),)],
        # The stray-member registration bound of "close": the states, their count and every
        # extras key off the allowlist stand down, the mirror makes the timing-only
        # difference neutral, and an allowlisted restoration defect beside the same bound
        # stays definite.
        stray_down == ("close",) + (stray_message,) * 5 + (
            dict(kept_state, stood_down=stray_message),)
        and stray_recorded == [stray_message],
        _stood_down_wants([stray_down], [stray_want]) == [stray_down],
        stray_defect[6].get("restored") == [False, True, False]
        and _stood_down_wants([stray_defect], [stray_want])[0][6].get("restored")
        == [True, True, True],
        # The same bound in "lock" stands the in-run pins down too.
        "expiry_pin" not in lock_down[6] and "monitor_pin" not in lock_down[6]
        and lock_down[1] == lock_message and lock_recorded == [lock_message],
        # The expiry-pin deadline exhausted: the pin's fields stand down on both sides, so
        # a merely slow holder is cannot-evaluate, never definite.
        "expiry_pin" not in pin_down[6] and pin_recorded == [pin_message]
        and _stood_down_wants([pin_down], [pin_want]) == [pin_down],
        # Per kind: a restoration defect beside any joined-thread expiry stays definite,
        # the kept keys are exactly the allowlist plus the marker, and a kind naming a
        # thread its join left alive replaces the whole observation even beside that defect.
        all(kind_down(kind, [False, True, False])[6].get("restored") == [False, True, False]
            for kind in joined_kinds),
        all(sorted(kind_down(kind, [True, True, True])[6])
            == ["evidence", "lock_free", "restored", "stood_down"] for kind in joined_kinds),
        all(_is_timeout(kind_down(kind, [False, True, False])) for kind in alive_kinds),
        # The allowlist's exact membership, pinned VERBATIM: adding ANY key (an existing
        # child field such as "late", "direct" or "member_a" included) or removing one
        # fails here, beside the behavioural per-kind vector above.
        _STATE_EVIDENCE == ("evidence", "lock_free", "restored"),
        # The slow positive control: both bounds recorded, member_a dropped, the
        # allowlisted evidence kept at its want.
        slow_down == ("failed",) + (slow_budget,) * 5 + (
            dict(kept_state, evidence=[True, True], stood_down=slow_budget),)
        and slow_recorded == [slow_bound, slow_budget],
        # Classifier pin (the mapping, not the producer): the mirrored want equals the
        # stood-down observation, so a merely slow positive control whose evidence is at its
        # want is cannot-evaluate, never a definite mismatch. That the child's evidence IS
        # at its want under a slow positive control rests on "producer-map" and the
        # "failed-stalled" value pin, short of THE RESIDUAL, what neither net catches
        # (_allowlist_producers).
        _stood_down_wants([slow_down], [slow_want]) == [slow_down],
        # The deliberate empty send list (round 20): "failed-stalled" owes no signal by
        # construction, so its False timeliness field alone records nothing and the whole
        # observation stays compared; the exemption is scenario-keyed, pinned verbatim,
        # and the SAME shape under "failed" is the budget stand-down above (budget_down).
        stalled_kept is stalled_obs and stalled_recorded == [],
        _DELIBERATE_EMPTY_SEND == ("failed-stalled",),
        # Any OTHER record in a stalled run (here the slow positive control's reached
        # bound) still stands it down to the allowlist, the budget never doubling it.
        stalled_slow_down == ("failed-stalled",) + (stalled_bound,) * 5 + (
            dict(kept_state, evidence=[True, True], stood_down=stalled_bound),)
        and stalled_slow_recorded == [stalled_bound],
        _stood_down_wants([stalled_slow_down],
                          [("failed-stalled", "ValueError: injected failed member a", 0,
                            [], 0, False, dict(stalled_extra))]) == [stalled_slow_down]])
    # The allowlist's PRODUCER pin, beside the classifier pins above: the names every write
    # of an allowlisted extras key reads in the child source, closed over their origins
    # (_allowlist_producers), so a child tying a kept field to timing again through a form
    # the oracle traces, by a read that adds a name to a pinned signature, fails here even
    # in a healthy run, where no timeout exercises the classifier (the "failed-stalled"
    # value pin is the second net, and THE RESIDUAL in _allowlist_producers is what
    # neither net catches). Its own discrimination
    # ("producer-oracle"): each probe rewrites one statement of the child source and must
    # change exactly the named entries, so each rule named here has a probe built to fail
    # when that rule regresses (a rule not named here is not pinned by this list):
    # evidence tied to member a's arrival
    # (conj), the round-17 flags re-added (flag), the sweep wrapper's append gated on
    # member a's arrival (guard), the lock read tied to the measured stalls (lock), a
    # restoration flag tied to the send list (restored), an allowlisted key written through
    # an alias (alias) or through ** arguments (star); the gate spelled as a short-circuit
    # (boolop), a while test (while), a conditional expression (condexp), a walrus
    # (walrus), a global rebinding inside a def (rebound), a slice-store index (sliceidx);
    # a carrier erased or escaping: del (removal), clear (clear), pop on restored (popper),
    # an alias taken (escape), the bare name passed to a helper (callarg); the extras dict
    # reached reflectively (reflect), by a dynamic key (dynkey), rebound (rebind),
    # augmented (augstore), an allowlisted key aliased (keyref), a bound method taken
    # (uncalled), the dict used bare (bare); an origin augmented from the send list
    # (augorigin); each _PRODUCER_MUTATORS entry traced (extendm, insertm, addm, updatem,
    # setdefm); getattr aimed at a non-module (getat); a call argument traced when passed
    # by keyword (kwcallarg) or starred (starcallarg), a mutator's and an allowlisted
    # writer's keyword arguments traced (kwmutator, kwwriter); each carrier literal type
    # besides the list (dictlit, setlit, listcomp, setcomp, dictcomp); the two disclosed
    # boundaries pinned AT their empty diff, a module attribute store (moduleattr) and a
    # for-loop gate on member a's arrival (forloop, which the "failed-stalled" value pin
    # catches); and examples of THE RESIDUAL pinned AT their empty diff, which pass the
    # value pin too (examples, not the class: _allowlist_producers states the class, ANY
    # producer that neither net catches, the value pin catching only by a compared field
    # differing from its want (a missing report included) in a run within the scenarios'
    # bounds and this oracle only by a refusal or by a change to a pinned signature, such
    # as a traced read adding a name to it, whatever the condition and whatever carries
    # it): round 20's R1 (raisegate), R2 (trygate) and R4 (sendgate) in run_member, which
    # the stalled run never calls (its late=[]); four gates on facts that differ between
    # the stalled run and a slow "failed" run, round 20's on the scenario's name
    # (scenariogate), round 21's on member b's absence (bgate) and on the outcome text with
    # member a's arrival (outcomegate), and round 22's on the outcome text alone
    # (outcomeonlygate); round 24's on a stall's length (stallgate), a condition no
    # scenario arranges and a slow positive control does not produce; and round 25's traced
    # if whose reads are all pinned already (pinned_version: a test on sys.version_info
    # before the evidence read, adding no name to the signature). An anchor no longer in
    # the source is "anchor missing", never a silently clean probe. ast.parse alone reads
    # each source; no probe source is executed.
    witnessed_line = "    witnessed = len(branch_swept)\n"
    late_line = "        late.append([member_argv[2], rc])\n"
    evidence_line = "    extra['evidence'] = [bool(branch_swept)]\n"
    producer_probes = ((
        ("conj", "extra['evidence'] = [bool(branch_swept)]",
         "extra['evidence'] = [a_arrived.is_set() and bool(branch_swept)]"),
        ("flag", "extra['evidence'] = [bool(branch_swept)]",
         "extra['evidence'] = [a_arrived.is_set(), a_raises.is_set(), bool(branch_swept)]"),
        ("guard", "        if frame is not None:\n",
         "        if frame is not None and a_arrived.is_set():\n"),
        ("lock", "    free = suite._MEMBERS_LOCK.acquire(0)\n",
         "    free = suite._MEMBERS_LOCK.acquire(0) and not stalls\n"),
        ("restored", "    restored.append(False)\n", "    restored.append(bool(sent))\n"),
        ("alias", "extra['evidence'].append(", "extra.get('evidence').append("),
        ("star", witnessed_line,
         witnessed_line + "    extra.update(**dict(evidence=[True]))\n"),
        ("boolop", "            branch_swept.append(True)\n",
         "            a_arrived.is_set() and branch_swept.append(True)\n"),
        ("while", "extra['evidence'] = [bool(branch_swept)]",
         "while not a_arrived.is_set():\n        extra['evidence'] = "
         "[bool(branch_swept)]\n        break"),
        ("condexp", "            branch_swept.append(True)\n",
         "            (branch_swept.append(True) if a_arrived.is_set() else None)\n"),
        ("walrus", witnessed_line, witnessed_line
         + "    (branch_swept := [] if a_arrived.is_set() else list(branch_swept))\n"),
        ("rebound", witnessed_line, witnessed_line
         + "    def _drop():\n        global branch_swept\n        branch_swept = "
         "list(branch_swept) if a_arrived.is_set() else []\n"),
        ("sliceidx", witnessed_line,
         witnessed_line + "    branch_swept[a_arrived.is_set():] = []\n"),
        ("removal", witnessed_line, witnessed_line + "    del branch_swept[:]\n"),
        ("clear", witnessed_line, witnessed_line + "    branch_swept.clear()\n"),
        ("popper", "    restored.append(False)\n",
         "    restored.append(False)\n    restored.pop()\n"),
        ("escape", witnessed_line, witnessed_line + "    sweep_alias = branch_swept\n"),
        ("callarg", witnessed_line, witnessed_line + "    _inspect(branch_swept)\n"),
        ("reflect", witnessed_line,
         witnessed_line + "    globals()['extra']['evidence'] = [True]\n"),
        ("dynkey", witnessed_line,
         witnessed_line + "    extra[str('evidence')] = [True]\n"),
        ("rebind", witnessed_line, witnessed_line + "    extra = {}\n"),
        ("augstore", witnessed_line,
         witnessed_line + "    extra['evidence'] += [a_arrived.is_set()]\n"),
        ("keyref", witnessed_line, witnessed_line + "    _flags = extra['evidence']\n"),
        ("uncalled", witnessed_line, witnessed_line + "    _writer = extra.update\n"),
        ("bare", witnessed_line, witnessed_line + "    _record = extra\n"),
        ("augorigin", witnessed_line, witnessed_line + "    witnessed += len(sent)\n"),
        ("extendm", witnessed_line,
         witnessed_line + "    branch_swept.extend([a_arrived.is_set()])\n"),
        ("insertm", witnessed_line,
         witnessed_line + "    branch_swept.insert(0, a_arrived.is_set())\n"),
        ("addm", witnessed_line,
         witnessed_line + "    branch_swept.add(a_arrived.is_set())\n"),
        ("updatem", witnessed_line,
         witnessed_line + "    branch_swept.update(a_arrived.is_set())\n"),
        ("setdefm", witnessed_line,
         witnessed_line + "    branch_swept.setdefault(a_arrived.is_set())\n"),
        ("getat", witnessed_line,
         witnessed_line + "    getattr(witnessed, 'bit_length')()\n"),
        ("kwcallarg", witnessed_line, witnessed_line + "    _inspect(into=branch_swept)\n"),
        ("starcallarg", witnessed_line, witnessed_line + "    _inspect(*branch_swept)\n"),
        ("kwmutator", witnessed_line,
         witnessed_line + "    branch_swept.update(flag=a_arrived.is_set())\n"),
        ("kwwriter", witnessed_line,
         witnessed_line + "    extra['evidence'].extend(items=[a_arrived.is_set()])\n"))
        + tuple((kind, witnessed_line, witnessed_line + "    _held = " + literal + "\n"
                 "    witnessed += len(_held)\n    _held.clear()\n")
                for kind, literal in (("dictlit", "{}"), ("setlit", "{0}"),
                                      ("listcomp", "[0 for _ in ()]"),
                                      ("setcomp", "{0 for _ in ()}"),
                                      ("dictcomp", "{0: 0 for _ in ()}")))
        + (("moduleattr", witnessed_line,
            witnessed_line + "    sys.a_flag = a_arrived.is_set()\n"),
           ("forloop", witnessed_line, witnessed_line
            + "    for _ in range(0 if a_arrived.is_set() else 1):\n"
            "        branch_swept[:] = []\n"),
           ("raisegate", late_line, late_line
            + "        for _ in () if a_raises.is_set() else (0,):\n"
            "            branch_swept[:] = []\n"),
           ("trygate", late_line, late_line
            + "        try:\n            assert a_raises.is_set()\n"
            "        except AssertionError:\n            branch_swept[:] = []\n"),
           ("sendgate", late_line, late_line
            + "        for _ in () if sent else (0,):\n            branch_swept[:] = []\n"),
           ("scenariogate", evidence_line,
            "    for _ in range(0 if scenario == 'failed-stalled' or a_arrived.is_set()"
            " else 1):\n        branch_swept[:] = []\n" + evidence_line),
           ("bgate", evidence_line,
            "    for _ in () if a_arrived.is_set() or not b_arrived.is_set() else (0,):\n"
            "        branch_swept[:] = []\n" + evidence_line),
           ("outcomegate", evidence_line,
            "    for _ in range(1 if outcome.startswith('TimeoutExpired')"
            " and not a_arrived.is_set() else 0):\n        branch_swept[:] = []\n"
            + evidence_line),
           ("outcomeonlygate", evidence_line,
            "    for _ in range(1 if outcome.startswith('TimeoutExpired') else 0):\n"
            "        branch_swept[:] = []\n" + evidence_line),
           ("stallgate", evidence_line,
            "    for _ in range(1 if stalls and max(stalls) > 0.5 else 0):\n"
            "        branch_swept[:] = []\n" + evidence_line),
           ("pinned_version", evidence_line,
            "    if sys.version_info >= (3, 99):\n        branch_swept[:] = []\n"
            + evidence_line)))
    try:
        producers = _allowlist_producers()
        got["producer-map"] = ("producer-map", producers)
        producer_oracle = []
        for _, anchor, mutant in producer_probes:
            if _CLOSE_PROBE_CHILD.count(anchor) != 1:
                producer_oracle.append("anchor missing")
                continue
            probe = _allowlist_producers(_CLOSE_PROBE_CHILD.replace(anchor, mutant))
            producer_oracle.append(sorted(key for key in probe if probe[key] != producers[key]))
        got["producer-oracle"] = ("producer-oracle", producer_oracle)
    except LookupError as exc:
        producer_down = "TIMEOUT: allowlist producer oracle: {} (cannot evaluate)".format(exc)
        CANNOT_EVALUATE.append(producer_down)
        got["producer-map"] = got["producer-oracle"] = producer_down
    # The slow-control record (_slow_control_record): no healthy run reaches it, so it is
    # read from the source, and each probe must name the fact it breaks; every condition
    # of the reader whose removal weakens it has a probe built to fail when that condition
    # is removed, except the binding forms named after the probes. The probes: the gate
    # replaced by if False (round 20's NOREC), the record replaced by pass, the
    # enclosing failed-scenario block disabled, outcome rebound ahead of the gate, the
    # exception outcome respelled; round 21's earlier
    # handlers that catch TimeoutExpired ahead of the Exception handler (earlyhandler,
    # ahead of KeyboardInterrupt; timeouthandler, ahead of Exception), the same through a
    # try nested in the body (innertry), a second statement rebinding outcome in the
    # Exception handler (handlerextra), that handler's type changed (handlertype), a
    # finally rebinding outcome (finallystore), a second module-level try calling main()
    # (secondrun), outcome bound outside that try by an import alias (importbind), a del
    # (delbind) or a match capture (matchbind), a second record deeper in the tree
    # (duprecord), the gate moved into a def that is never called (nested) or into the
    # failed block's else (elsebranch), that block spelled as a while (whileouter),
    # scenario rebound ahead of the gate (scenariorebind) or bound by another statement
    # (scenariosplit); and the record removed through the key: popped after the gate
    # (popmissing), deleted (delmissing), popped inside the sweep wrapper the failed block
    # calls after the gate (sweeppop), cleared through setdefault (setdefclear), replaced
    # by update (updatemissing), popped as an append receiver (popappend), cleared
    # through the append method taken uncalled (boundappend) and through that method
    # passed to a call it is not the callee of (lambdaappend: pins that the append is
    # called); and outcome bound by a plain import (plainimport) and a dotted one
    # (dottedimport: pins that a dotted import binds its first name). The other binding
    # forms the reader reads (a def or async def, class or except-as name, a match star
    # or mapping rest, a parameter) have no probe of their own. Five conditions have no
    # probe because removing one does not weaken the reader: in appended, isinstance(call,
    # ast.Call) (the dump comparison beside it implies it) and isinstance(receiver,
    # ast.Attribute) (without it the reader accepts nothing more: a receiver that is no
    # attribute crashes it); in the run selector, isinstance(node, ast.Try) (without it
    # the reader is only stricter) and isinstance(call.func, ast.Attribute) (without it
    # the reader accepts nothing more: a call of a bare name it reaches crashes it); and
    # isinstance(test, ast.If) in the lock scope (without it the reader crashes on the
    # committed child, and keeping only a test check admits just a while on the same
    # test, whose body also runs only in the lock scenario).
    # Last, seven instances of routes the reader does NOT read (instances, not the
    # class, which the NOT READ text of _slow_control_record states by construction),
    # held AT [] so a reader change that starts catching one alters that probe's entry,
    # fails the "slow-control" pin and must update that text (these probes only parse
    # mutated sources; a route outside the seven is not detected here): an
    # exception name the handlers use rebound ahead of the try (exceptbind), contextlib
    # rebound by a class whose redirect_stdout turns a TimeoutExpired into RuntimeError
    # on exit (ctxclass), outcome stored through the child's own module attribute
    # (mainattr) and through sys's, then bound by a wildcard import (wildcard), an
    # assert after the record that ends the child before its report (exitafter), the
    # exception class's __name__ stored ahead of the try (clsname), and outcome written
    # through a function's __globals__ ahead of the gate (funcglobals). No probe source
    # is executed.
    stalled_gate = ("    if scenario == 'failed-stalled' and "
                    "outcome.startswith('TimeoutExpired'):\n")
    stalled_record = ("        extra.setdefault('missing', [])"
                      ".append('positive control a observed')\n")
    failed_block = "registered = len(suite._MEMBERS['groups'])\nif scenario.startswith('failed')"
    raised_outcome = "    outcome = '{}: {}'.format(type(exc).__name__, exc)\n"
    raised_handler = "except Exception as exc:\n" + raised_outcome
    interrupt_handler = "except KeyboardInterrupt:\n    outcome = 'KeyboardInterrupt'\n"
    returned_line = "        outcome = 'returned {}'.format(suite.main(None, lanes))\n"
    scenario_line = "scenario, folder, fixture = sys.argv[2], sys.argv[3], sys.argv[4]\n"
    released_line = "    extra['released'] = [problems, len(suite._MEMBERS['groups'])]\n"
    # The gate with its record as one span ("" when either is not found, which then
    # counts as an anchor missing).
    gate_start = _CLOSE_PROBE_CHILD.find(stalled_gate)
    gate_end = _CLOSE_PROBE_CHILD.find(stalled_record, max(gate_start, 0))
    gate_span = (_CLOSE_PROBE_CHILD[gate_start:gate_end + len(stalled_record)]
                 if gate_start >= 0 and gate_end >= 0 else "")
    hidden = "outcome = outcome.replace('TimeoutExpired', 'slow')\n"
    control_probes = (
        ("norec", stalled_gate, "    if False:\n"),
        ("passrecord", stalled_record, "        pass\n"),
        ("failedoff", failed_block, failed_block + " and False"),
        ("rebound", stalled_gate, "    outcome = 'returned 0'\n" + stalled_gate),
        ("respelled", raised_outcome, "    outcome = 'raised: {}'.format(exc)\n"),
        ("earlyhandler", interrupt_handler,
         "except suite.subprocess.TimeoutExpired as exc:\n    outcome = 'slow: ' + str(exc)\n"
         + interrupt_handler),
        ("timeouthandler", raised_handler,
         "except suite.subprocess.TimeoutExpired:\n    outcome = 'hidden timeout'\n"
         + raised_handler),
        ("innertry", returned_line,
         "        try:\n    " + returned_line
         + "        except suite.subprocess.TimeoutExpired:\n"
         "            outcome = 'returned 2'\n"),
        ("handlerextra", raised_outcome, raised_outcome + "    " + hidden),
        ("handlertype", raised_handler, "except LookupError as exc:\n" + raised_outcome),
        ("finallystore", raised_outcome, raised_outcome + "finally:\n    " + hidden),
        ("secondrun", "ended = time.monotonic()\n",
         "try:\n    suite.main(None, [])\nexcept Exception:\n    pass\n"
         "ended = time.monotonic()\n"),
        ("importbind", stalled_gate, "    import os as outcome\n" + stalled_gate),
        ("delbind", stalled_gate, "    del outcome\n" + stalled_gate),
        ("matchbind", stalled_gate,
         "    match 'returned 0':\n        case outcome:\n            pass\n" + stalled_gate),
        ("duprecord", released_line, released_line + "    if False:\n" + stalled_record),
        ("nested", gate_span,
         "    def _later():\n        if scenario.startswith('failed'):\n        "
         + gate_span[:-1].replace("\n", "\n        ") + "\n"),
        ("elsebranch", stalled_gate, "    pass\nelse:\n" + stalled_gate),
        ("whileouter", failed_block, failed_block.replace("\nif ", "\nwhile ")),
        ("scenariorebind", stalled_gate, "    scenario = 'failed'\n" + stalled_gate),
        ("scenariosplit", scenario_line,
         "scenario = sys.argv[2]\nfolder, fixture = sys.argv[3], sys.argv[4]\n"),
        ("popmissing", stalled_record, stalled_record + "    extra.pop('missing', None)\n"),
        ("delmissing", stalled_record, stalled_record + "    del extra['missing']\n"),
        ("sweeppop", "        released.set()\n",
         "        released.set()\n        extra.pop('missing', None)\n"),
        ("setdefclear", stalled_record,
         stalled_record + "    extra.setdefault('missing', []).clear()\n"),
        ("updatemissing", stalled_record, stalled_record + "    extra.update(missing=[])\n"),
        ("popappend", stalled_record,
         stalled_record + "    extra.pop('missing', []).append(0)\n"),
        ("boundappend", stalled_record,
         stalled_record + "    extra.setdefault('missing', []).append.__self__.clear()\n"),
        ("lambdaappend", stalled_record, stalled_record
         + "    (lambda f: f.__self__.clear())(extra.setdefault('missing', []).append)\n"),
        ("plainimport", stalled_gate, "    import outcome\n" + stalled_gate),
        ("dottedimport", stalled_gate, "    import outcome.path\n" + stalled_gate),
        ("exceptbind", "captured = io.StringIO()\n",
         "if scenario == 'failed-stalled':\n"
         "    KeyboardInterrupt = suite.subprocess.TimeoutExpired\n"
         "captured = io.StringIO()\n"),
        ("ctxclass", "captured = io.StringIO()\n",
         "real_redirect = contextlib.redirect_stdout\n"
         "class contextlib:\n"
         "    class redirect_stdout:\n"
         "        def __init__(self, target):\n"
         "            self.inner = real_redirect(target)\n"
         "        def __enter__(self):\n"
         "            return self.inner.__enter__()\n"
         "        def __exit__(self, kind, exc, tb):\n"
         "            self.inner.__exit__(kind, exc, tb)\n"
         "            if kind is not None and issubclass(\n"
         "                    kind, suite.subprocess.TimeoutExpired):\n"
         "                raise RuntimeError('slow')\n"
         "captured = io.StringIO()\n"),
        ("mainattr", stalled_gate,
         "    import __main__\n    __main__." + hidden + stalled_gate),
        ("wildcard", stalled_gate,
         "    sys." + hidden + "    from sys import *\n" + stalled_gate),
        ("exitafter", stalled_record,
         stalled_record + "    assert not outcome.startswith('TimeoutExpired')\n"),
        ("clsname", "captured = io.StringIO()\n",
         "if scenario == 'failed-stalled':\n"
         "    suite.subprocess.TimeoutExpired.__name__ = 'Slow'\n"
         "captured = io.StringIO()\n"),
        ("funcglobals", stalled_gate,
         "    def namespace_handle():\n        pass\n"
         "    namespace_handle.__globals__['outcome'] = "
         "outcome.replace('TimeoutExpired', 'slow')\n" + stalled_gate))
    try:
        got["slow-control"] = ("slow-control", [_slow_control_record()] + [
            _slow_control_record(_CLOSE_PROBE_CHILD.replace(anchor, mutant))
            if _CLOSE_PROBE_CHILD.count(anchor) == 1 else "anchor missing"
            for _, anchor, mutant in control_probes])
    except LookupError as exc:
        control_down = "TIMEOUT: slow-control reader: {} (cannot evaluate)".format(exc)
        CANNOT_EVALUATE.append(control_down)
        got["slow-control"] = control_down
    # One with-form acquisition per refused-site scenario: a fourth acquisition, a direct acquire
    # call or a form the oracle refuses fails the "close-sites" pin definitively; an oracle that
    # cannot read _close_members at all is recorded as cannot-evaluate, never fail-open, and
    # stands down ONLY the site= comparisons it informs: each refused-site scenario's own
    # observation keeps every definite field (_oracle_down_sites).
    refused_site_scenarios = ("close-refused", "close-wait-refused", "close-left-refused")
    try:
        close_sites = _close_lock_sites()
        with_sites = [offset for offset, form in close_sites if form == "with"]
        got["close-sites"] = ("close-sites", [form for _, form in close_sites])
        site_wants = [with_sites[1:2] and with_sites[1], with_sites[2:3] and with_sites[2]]
    except LookupError as exc:
        oracle_down = "TIMEOUT: member-close lock-site oracle: {} (cannot evaluate)".format(exc)
        CANNOT_EVALUATE.append(oracle_down)
        site_wants = _oracle_down_sites(got, oracle_down)
    # The oracle's own mutants: a probe def NAMED _close_members read from a fixture file yields
    # its three with-form sites; the same body under another name at the SAME line must raise
    # LookupError (cannot-evaluate), so the oracle never accepts a renamed def at _close_members'
    # recorded line; and a probe spelling the lock indirectly (a globals() subscript on the
    # string constant, a module-attribute access, getattr on the string) must yield
    # "unrecognized" for every indirect reference, never a silently shorter site list. compile()
    # alone builds the probe functions; no fixture code is executed.
    plain = 3 * "    with _MEMBERS_LOCK:\n        pass\n"
    indirect = ("    with _MEMBERS_LOCK:\n        pass\n"
                "    with globals()['_MEMBERS_LOCK']:\n        pass\n"
                "    with sys.modules[__name__]._MEMBERS_LOCK:\n        pass\n"
                "    getattr(sys, '_MEMBERS_LOCK')._lock.acquire()\n")
    oracle = []
    for label, name, body in (("named", "_close_members", plain),
                              ("renamed", "unrelated", plain),
                              ("indirect", "_close_members", indirect)):
        source = "def {}():\n".format(name) + body
        path = fixture / "close-oracle-{}.py".format(label)
        path.write_text(source, encoding="utf-8")
        probe_code = next(const for const in compile(source, str(path), "exec").co_consts
                          if isinstance(const, types.CodeType))
        try:
            oracle.append(_close_lock_sites(types.FunctionType(probe_code, {})))
        except LookupError:
            oracle.append("LookupError")
    got["close-oracle"] = ("close-oracle", oracle)

    # The oracle-down stand-down's own control (_oracle_down_sites on a synthetic got): ONLY the
    # site= entries and the "close-sites" entry become the oracle's timeout message; a wrong
    # definite field in the same observation (refused=0 here) is untouched, so its mismatch
    # stays definite, and a scenario that never recorded a site entry keeps that absence.
    down_message = "TIMEOUT: member-close lock-site oracle: probe (cannot evaluate)"
    down_got = dict([
        ("close-wait-refused", ("close-wait-refused", "returned 2", 0, [], 0, True,
                                dict(refused=0, site=2))),
        ("close-left-refused", ("close-left-refused", "returned 2", 0, [], 0, True,
                                dict(refused=1)))])
    down_wants = _oracle_down_sites(down_got, down_message)
    got["down-map"] = ("down-map", [
        down_wants == [down_message, down_message],
        down_got["close-sites"] == down_message,
        down_got["close-wait-refused"][6] == dict(refused=0, site=down_message),
        down_got["close-left-refused"][6] == dict(refused=1)])

    # The kill-sweep ordering pin, a source-order fact with no deadline involved: exactly one
    # call of _signal_member_groups in _config_results, inside the failed-member except
    # handler of the try statement whose finally block waits for the workers, with no worker
    # wait in the handler before it, so the sweep precedes every wait structurally; the sweep
    # moved after the wait, a waiting shutdown placed before it in the handler, or the sweep
    # removed, fails this definitively. An oracle that cannot read _config_results is
    # cannot-evaluate, never fail-open. Its own mutants: a probe def NAMED _config_results
    # with the call so placed yields its one "except-before-wait" site, the call moved after
    # the wait into the finally block is "unrecognized", a waiting shutdown placed in the
    # handler BEFORE the call is "unrecognized" too, whether it spells wait=True, a bare
    # shutdown(), a positional shutdown(True, ...) or wait=True beside cancel_futures=False
    # (only a literal wait=False is exempt, so a detector counting only a literal
    # wait=True fails the bare and positional probes, and one exempting a literal False
    # on any keyword fails the cancel probe), a handler whose finally never waits is
    # "unrecognized" (so a neutralised finally-wait detector is loud), and the same body
    # under another name at the SAME recorded line raises LookupError. compile() alone
    # builds the probe functions; no fixture code is executed.
    ordered = ("    try:\n        pass\n    except BaseException:\n"
               "        _signal_member_groups()\n        raise\n"
               "    finally:\n        pool.shutdown(wait=True)\n")
    moved = ("    try:\n        pass\n    finally:\n"
             "        pool.shutdown(wait=True)\n        _signal_member_groups()\n")
    waitfirst = ("    try:\n        pass\n    except BaseException:\n"
                 "        pool.shutdown(wait=True)\n        _signal_member_groups()\n"
                 "        raise\n"
                 "    finally:\n        pool.shutdown(wait=True)\n")
    nowait = ("    try:\n        pass\n    except BaseException:\n"
              "        _signal_member_groups()\n        raise\n"
              "    finally:\n        pool.shutdown(wait=False)\n")
    bare = ("    try:\n        pass\n    except BaseException:\n"
            "        pool.shutdown()\n        _signal_member_groups()\n        raise\n"
            "    finally:\n        pool.shutdown(wait=True)\n")
    positional = ("    try:\n        pass\n    except BaseException:\n"
                  "        pool.shutdown(True, cancel_futures=True)\n"
                  "        _signal_member_groups()\n        raise\n"
                  "    finally:\n        pool.shutdown(wait=True)\n")
    cancel = ("    try:\n        pass\n    except BaseException:\n"
              "        pool.shutdown(wait=True, cancel_futures=False)\n"
              "        _signal_member_groups()\n        raise\n"
              "    finally:\n        pool.shutdown(wait=True)\n")
    sweep_oracle = []
    for label, name, body in (("ordered", "_config_results", ordered),
                              ("moved", "_config_results", moved),
                              ("renamed", "unrelated", ordered),
                              ("waitfirst", "_config_results", waitfirst),
                              ("nowait", "_config_results", nowait),
                              ("bare", "_config_results", bare),
                              ("positional", "_config_results", positional),
                              ("cancel", "_config_results", cancel)):
        source = "def {}():\n".format(name) + body
        path = fixture / "sweep-oracle-{}.py".format(label)
        path.write_text(source, encoding="utf-8")
        probe_code = next(const for const in compile(source, str(path), "exec").co_consts
                          if isinstance(const, types.CodeType))
        try:
            sweep_oracle.append(_sweep_call_sites(types.FunctionType(probe_code, {})))
        except LookupError:
            sweep_oracle.append("LookupError")
    got["sweep-oracle"] = ("sweep-oracle", sweep_oracle)
    try:
        got["sweep-site"] = ("sweep-site", [form for _, form in _sweep_call_sites()])
    except LookupError as exc:
        sweep_down = "TIMEOUT: config kill-sweep site oracle: {} (cannot evaluate)".format(exc)
        CANNOT_EVALUATE.append(sweep_down)
        got["sweep-site"] = sweep_down

    def expect(scenario, outcome, registered, states, records, lines=(False, False),
               timely=True, **more):
        return (scenario, outcome, registered, states, records, timely,
                dict(restored=[True, True, True], lock_free=True, lines=list(lines), **more))

    closing = "the suite is closing: no new member starts"
    for check_id, wants in (
            ("config/member-close-on-interrupt", [
                expect("pooled", "KeyboardInterrupt", 0, ["dead"], 4),
                expect("communicate", "KeyboardInterrupt", 0, ["dead"], 2),
                expect("leader-first", "KeyboardInterrupt", 0, ["dead"], 2),
                expect("setsid", "KeyboardInterrupt", 0, ["alive", "dead"], 2)]),
            ("config/member-close-handlers", [
                expect("close", "KeyboardInterrupt", 0, ["dead"], 2, protected=[True, True]),
                expect("sigterm", "SystemExit 143", 0, ["dead"], 2),
                expect("install", "KeyboardInterrupt", 0, [], 0),
                expect("split-T-I", "SystemExit 143", 0, [], 0,
                       control=[closing, [signal.SIGTERM], True],
                       closes=[[signal.SIGINT], [signal.SIGINT]]),
                expect("split-T-II", "SystemExit 143", 0, [], 0,
                       control=[closing, [signal.SIGTERM], True],
                       closes=[[signal.SIGINT], [signal.SIGINT, signal.SIGINT]]),
                expect("split-TI-I", "SystemExit 143", 0, [], 0,
                       control=[closing, [signal.SIGTERM, signal.SIGINT], True],
                       closes=[[signal.SIGINT], [signal.SIGINT]]),
                expect("split-IT-I", "SystemExit 143", 0, [], 0,
                       control=[closing, [signal.SIGINT, signal.SIGTERM], True],
                       closes=[[signal.SIGINT], [signal.SIGINT]]),
                expect("late-monitor", "returned 2", 0, ["dead"], 2, (False, True),
                       handshake=["late SIGINT"])]),
            ("config/member-close-lock", [
                expect("lock", "KeyboardInterrupt", 0, ["dead"], 2,
                       monitor_pin=[[["members registered"], ["SIGINT"], 0],
                                    [["member in communicate"], ["SIGINT"], 0]],
                       expiry_pin=[1, True], bound_pin=[True, ["pin"], False, ["pin"]],
                       direct=[None, True, []], loop=[[], True],
                       held=[True, True, [True]])]),
            ("config/member-failed-no-late-launch", [
                expect("failed", "ValueError: injected failed member a", 0, [], 0,
                       late=[["b", closing]], member_a=[True, True],
                       evidence=[True, True]),
                expect("failed-signal", "KeyboardInterrupt", 0, [], 0,
                       late=[["b", closing]], member_a=[True, True],
                       evidence=[True, True]),
                expect("failed-handshake", "HandshakeTimeout: member b running not within 1 s",
                       0, [], 0, late=[["b", closing]], handshake=["member b running"],
                       member_a=[True, True], evidence=[True, True]),
                # The deterministic stalled twin (round 20): one member, failing WITHOUT
                # arriving, so a_arrived, a_raises and the send list hold, in every run,
                # the state a slow git leaves them in, while every compared field is
                # structural. An edit that ties evidence, lock_free or restored to member
                # a's arrival or raise or to the send list on code this run executes, not
                # also dependent on any other state that differs from a slow "failed" run,
                # yields a wrong VALUE here, a definite mismatch in a healthy run; a stall's
                # presence is pinned the same way by "failed-refused" (stalls nonempty)
                # beside "failed" (stalls empty). late=[] shows run_member never runs
                # here, which is why the residual probes raisegate, trygate and sendgate
                # pass this pin: a change that gives this run a member b must revisit
                # THE RESIDUAL (_allowlist_producers). The empty send list is deliberate
                # (_DELIBERATE_EMPTY_SEND), so a healthy stalled run stands nothing down.
                expect("failed-stalled", "ValueError: injected failed member a", 0, [], 0,
                       timely=False, late=[], member_a=[False, False],
                       evidence=[True, True]),
                ("handshake-map", [True, True, True, True]),
                ("record-map", [True] * 30),
                # The stalled run's slow-control record, read from the child's source: intact
                # in the committed child, and each probe, in control_probes order (norec
                # through dottedimport), names the fact it breaks; the last seven
                # (exceptbind, ctxclass, mainattr, wildcard, exitafter, clsname,
                # funcglobals) are instances of disclosed routes the reader does not read,
                # held at [] so a reader change that starts catching one alters that
                # probe's entry, fails this pin and must update the NOT READ text of
                # _slow_control_record; a route outside the seven is not detected here
                # (these probes only parse mutated sources).
                ("slow-control", [[], ["gate"], ["gate", "record"], ["gate"], ["outcome"],
                                  ["outcome"], ["outcome"], ["outcome"], ["outcome"],
                                  ["outcome"], ["outcome"], ["outcome"], ["outcome"],
                                  ["outcome"], ["outcome"], ["outcome"], ["record"],
                                  ["gate"], ["gate"], ["gate"], ["gate"], ["gate"],
                                  ["kept"], ["kept"], ["kept"], ["kept"], ["kept"],
                                  ["kept"], ["kept"], ["kept"], ["outcome"], ["outcome"],
                                  [], [], [], [], [], [], []]),
                # Each allowlisted field's producer reads only its traced bound-free source:
                # evidence the sweep wrapper's branch_swept appends (guarded only by its pure
                # frame walk, frame), their count before the direct call (witnessed), the
                # builtins and the failed-scenario test on argv (scenario, sys); lock_free the
                # lock_free helper's zero-timeout acquire on the registry lock (suite);
                # restored the getsignal reads and the appended constants (signal).
                ("producer-map", dict(
                    evidence=["bool", "branch_swept", "frame", "len", "scenario", "sys",
                              "witnessed"],
                    lock_free=["lock_free", "suite"], restored=["restored", "signal"],
                    unrecognized=[])),
                # One expectation per probe, in producer_probes order. The eleven final
                # empty diffs pass this net by design: moduleattr and forloop are disclosed
                # boundaries (forloop is caught by the "failed-stalled" value pin);
                # raisegate, trygate, sendgate, scenariogate, bgate, outcomegate,
                # outcomeonlygate, stallgate and pinned_version are examples of THE
                # RESIDUAL (_allowlist_producers), which passes the value pin too, so an
                # oracle change that alters one of their recorded differences fails this
                # pin and must update that text; a scenario change is not detected here
                # (these probes only parse mutated sources) and needs THE RESIDUAL
                # reassessed by hand.
                ("producer-oracle", [["evidence"], ["evidence"], ["evidence"],
                                     ["lock_free", "unrecognized"],
                                     ["restored", "unrecognized"],
                                     ["evidence", "unrecognized"], ["unrecognized"],
                                     ["evidence"], ["evidence"], ["evidence"],
                                     ["evidence"], ["evidence"], ["evidence"],
                                     ["unrecognized"], ["unrecognized"],
                                     ["unrecognized"], ["unrecognized"], ["evidence"],
                                     ["unrecognized"], ["unrecognized"],
                                     ["unrecognized"], ["unrecognized"],
                                     ["unrecognized"], ["unrecognized"],
                                     ["unrecognized"], ["evidence", "unrecognized"],
                                     ["evidence"], ["evidence"], ["evidence"],
                                     ["evidence"], ["evidence"],
                                     ["evidence", "unrecognized"],
                                     ["evidence"], ["evidence"], ["evidence"], ["evidence"],
                                     ["evidence", "unrecognized"],
                                     ["evidence", "unrecognized"],
                                     ["evidence", "unrecognized"],
                                     ["evidence", "unrecognized"],
                                     ["evidence", "unrecognized"],
                                     [], [], [], [], [], [], [], [], [], [], []]),
                ("sweep-site", ["except-before-wait"]),
                ("sweep-oracle", [[(4, "except-before-wait")], [(5, "unrecognized")],
                                  "LookupError", [(5, "unrecognized")],
                                  [(4, "unrecognized")], [(5, "unrecognized")],
                                  [(5, "unrecognized")], [(5, "unrecognized")]])]),
            ("config/member-close-unresolved-verdict", [
                expect("unresolved", "returned 2", 1, [], 0, (False, True),
                       released=[[], 0]),
                expect("release-timeout", "returned 2", 0, [], 0, (False, True),
                       run=["0", 0], refused=1),
                expect("start-timeout", "returned 2", 0, [], 0, (False, True),
                       run=["TIMEOUT: ", 1], refused=1),
                expect("sweep-refused", "returned 2", 0, [], 0, (False, True), refused=1),
                expect("close-refused", "returned 2", 0, [], 0, (False, True), refused=1),
                expect("close-wait-refused", "returned 2", 0, [], 0, (False, True), refused=1,
                       site=site_wants[0]),
                expect("close-left-refused", "returned 2", 0, [], 0, (False, True), refused=1,
                       site=site_wants[1]),
                expect("failed-refused", "returned 2", 0, [], 0, (False, True),
                       late=[["b", closing]], caught="injected failed member a", refused=1,
                       member_a=[True, True], evidence=[True, True]),
                ("close-sites", ["with"] * len(refused_site_scenarios)),
                ("close-oracle",
                 [[(1, "with"), (3, "with"), (5, "with")], "LookupError",
                  [(1, "with"), (3, "unrecognized"), (5, "unrecognized"),
                   (7, "unrecognized")]]),
                ("down-map", [True, True, True, True])])):
        observed = [got[want[0]] for want in wants]
        wants = _stood_down_wants(observed, wants)
        check(check_id, observed, wants, _partial_timeout_cause(observed, wants) or None)
    observed = [refused_start, got["closing-control"]]
    wants = _stood_down_wants(observed, [
        (closing, []), expect("closing-control", "KeyboardInterrupt", 0, [], 0,
                              control=[closing, [signal.SIGINT], True])])
    check("config/member-closing-refuses-start", observed, wants,
          _partial_timeout_cause(observed, wants) or None)

    rc, out, err = _run_bounded([sys.executable, "-I", "-B", "-c", _CLOSE_SWEEP_CHILD,
                                 str(ROOT / "tools")], str(fixture), dict(os.environ), 300,
                                "member-close signal sweep child", "CONTROL ")
    got, sweep = _sweep_observed(rc, out, err)
    if sweep is not None:
        print("MEMBER CLOSE SWEEP: {} ({} s)".format(", ".join(
            "{} {} runs".format(mode, sweep[mode][0]) for mode in _SWEEP_MODES),
            sweep["seconds"]), flush=True)
    # The parser's own controls, on a synthetic report every mode of which is clean: accepted
    # after exit 0, refused after the same report followed by exit 1.
    synthetic = dict({mode: [1, []] for mode in _SWEEP_MODES}, names=list(_SWEEP_REACHED),
                     seconds=0, baseline=_SWEEP_WANT[0][0])
    synthetic["branch baseline"] = _SWEEP_WANT[0][1]
    synthetic = "SWEEP-REPORT " + json.dumps(synthetic) + "\n"
    controls = [_sweep_observed(0, synthetic, "")[0] == _SWEEP_WANT,
                _sweep_observed(1, synthetic, "injected child failure")[0] == _SWEEP_WANT]
    check("config/member-close-signal-sweep", (got, controls), (_SWEEP_WANT, [True, False]),
          (rc,) if _is_timeout(rc) else None)


def _member_timeout_controls(base):
    """Controls for the bounded member runs.
    config/member-timeout-cannot-evaluate: a fixture member spawns a sleeping grandchild that
    inherits (holds) its stdout, then sleeps past a short bound; the timeout comes back as the
    cannot-evaluate marker and is recorded, its diagnostic on the control's own stream and nothing
    on the suite's stderr. config/member-timeout-kills-group: the grandchild is "dead" afterwards
    (_pid_state; unreadable /proc evidence is cannot-evaluate and fails the check closed).
    config/pid-state-fail-closed: _pid_state over a scratch process table.
    config/member-timeout-cleanup-failure: with the group kill refused (PermissionError injected
    into both the pidfd and the numeric group signal),
    the timeout stays recorded and cannot-evaluate, the refusal is reported as a second stdout
    line, nothing reaches stderr, and the leader is killed alone.
    config/member-failure-diagnostic-stdout: a member exiting non-zero prints its output on
    stdout, never stderr. config/timeout-verdict-exit and config/timeout-attribution: _verdict's
    ordering and the attribution helpers. config/member-timeout-main-verdict: main() in a child,
    with production defaults, exits 2 for a timeout with only attributed findings and 1 when a
    definite finding is also present, the diagnostic on stdout and stderr empty; one scenario's
    timeout never hides the other's definite mismatch (_mixed_timeout_controls). The timeout
    record and cleanup order, the guarded cleanup diagnostic and the cleanup on an interrupted
    wait are pinned by _timeout_cleanup_order_controls; the member thread, the registry, the
    group kill after a normal return and the suite's close under a real SIGINT by
    _member_close_controls. config/member-run-elapsed pins the member's own elapsed wall time on
    its CONFIG RUN line, and config/member-run-elapsed-timeout that a positive-control timeout in
    that control is attributed to the timeout (_member_run_elapsed_control).
    config/member-bound-table and config/member-bound-opf-selftest pin the per-member bound table
    against the registered roster, and config/member-bound-reaches-run pins that the looked-up
    bound is the one handed to _run_bounded (_member_bound_checks).
    config/member-bound-closure-worst-case holds each closure --ci-job entry at or above its
    member's worst case plus the launch margin, recomputed through the closure module, with
    config/member-bound-closure-vectors (_closure_bound_checks). A fixture that never got going
    inside its bound is attributed to that timeout, never a red."""
    import contextlib
    import io
    import time
    from unittest.mock import patch

    fixture = base / "timeout-fixture"
    fixture.mkdir()
    pidfile = fixture / "grandchild.pid"
    member = fixture / "member.py"
    member.write_text(
        "import subprocess, sys, time\n"
        "subprocess.Popen([sys.executable, '-I', '-B', '-c', "
        "'import os, sys, time; open(sys.argv[1] + \".tmp\", \"w\").write(str(os.getpid())); "
        "os.replace(sys.argv[1] + \".tmp\", sys.argv[1]); time.sleep(600)', sys.argv[1]])\n"
        "time.sleep(600)\n", encoding="utf-8")
    recorded = []
    diagnostic = io.StringIO()
    started = time.monotonic()
    with contextlib.redirect_stderr(io.StringIO()) as leaked:
        rc = _run_config_member((str(member), str(pidfile)), dict(os.environ), bound=20,
                                cannot_evaluate=recorded, report=diagnostic)
    elapsed = time.monotonic() - started
    budget = 20 + CONFIG_MEMBER_DRAIN_SECONDS + CONFIG_MEMBER_REAP_SECONDS + 30
    # Timing alone is never a definite finding: a control past this budget is recorded as a
    # cannot-evaluate timeout (fail closed, never a pass) and the field is stood down on both
    # sides, so every other field stays compared; the producer itself is pinned below on a
    # synthetic over-budget value, so removing the recording fails this check definitively.
    timely = _member_timeout_timely(elapsed, budget)
    over_recorded, under_recorded = [], []
    over = _member_timeout_timely(budget + 1.0, budget, over_recorded)
    producer_pin = [_is_timeout(over), over_recorded == [over],
                    _member_timeout_timely(0.0, budget, under_recorded) is True,
                    under_recorded == []]
    check("config/member-timeout-cannot-evaluate",
          (isinstance(rc, str) and rc.startswith("TIMEOUT: "), recorded == [rc],
           diagnostic.getvalue() == "CONFIG-INJECTION {}\n".format(rc), leaked.getvalue(),
           timely, producer_pin),
          (True, True, True, "", timely, [True, True, True, True]))
    cause = None
    try:
        grandchild = int(pidfile.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        # The fixture itself never got going inside its bound: host load, no verdict either way.
        message = ("TIMEOUT: member-timeout control: the grandchild never started within the "
                   "20 s bound ({})".format(exc))
        CANNOT_EVALUATE.append(message)
        got, cause = "not observed: " + message, (message,)
    else:
        deadline = time.monotonic() + 10
        got = _pid_state(grandchild)
        while got == "alive" and time.monotonic() < deadline:
            time.sleep(0.2)
            got = _pid_state(grandchild)
        if got == "alive":
            os.kill(grandchild, signal.SIGKILL)
    check("config/member-timeout-kills-group", got, "dead", cause)

    table = fixture / "proc"
    for pid, content in (("101", "101 (sleep) S 1 2 3\n"), ("102", "102 (a) b) Z 1\n"),
                         ("103", "103 no-state\n"), ("104", "104 (x) Q 1\n")):
        (table / pid).mkdir(parents=True)
        (table / pid / "stat").write_text(content, encoding="utf-8")
    (table / "105" / "stat").mkdir(parents=True)
    states = [_pid_state(pid, str(table)) for pid in (101, 102, 103, 104, 105, 106)]
    (table / "self").mkdir()
    states.append(_pid_state(106, str(table)))
    check("config/pid-state-fail-closed",
          [state.split(":")[0] for state in states],
          ["alive", "dead", "cannot-evaluate", "cannot-evaluate", "cannot-evaluate",
           "cannot-evaluate", "dead"])

    sleeper = fixture / "sleeper.py"
    sleeper.write_text("import time\ntime.sleep(600)\n", encoding="utf-8")
    refused, leaders = [], []
    real_killpg, real_pidfd_signal, real_popen = os.killpg, signal.pidfd_send_signal, \
        subprocess.Popen

    def refusing(real):
        def refuse(target, sig, *rest):
            if sig != signal.SIGKILL:
                return real(target, sig, *rest)
            refused.append(sig)
            raise PermissionError(1, "injected group-kill refusal")
        return refuse

    def spawn(*args, **kwargs):
        child = real_popen(*args, **kwargs)
        leaders.append(child.pid)
        return child

    recorded = []
    diagnostic = io.StringIO()
    with patch.object(os, "killpg", refusing(real_killpg)), \
            patch.object(signal, "pidfd_send_signal", refusing(real_pidfd_signal)), \
            patch.object(subprocess, "Popen", spawn), \
            contextlib.redirect_stderr(io.StringIO()) as leaked:
        rc = _run_config_member((str(sleeper),), dict(os.environ), bound=3,
                                cannot_evaluate=recorded, report=diagnostic)
    lines = diagnostic.getvalue().splitlines()
    check("config/member-timeout-cleanup-failure",
          (isinstance(rc, str) and rc.startswith("TIMEOUT: "), recorded == [rc],
           lines[:1] == ["CONFIG-INJECTION " + str(rc)],
           len(lines) == 2 and "PermissionError" in lines[1] and "cannot-evaluate" in lines[1],
           leaked.getvalue(), refused[:1], [_pid_state(pid) for pid in leaders]),
          (True, True, True, True, "", [signal.SIGKILL], ["dead"]))

    failing = fixture / "failing.py"
    failing.write_text("import sys\nprint('member-out')\nprint('member-err', file=sys.stderr)\n"
                       "sys.exit(3)\n", encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()) as out, \
            contextlib.redirect_stderr(io.StringIO()) as leaked:
        rc = _run_config_member((str(failing),), dict(os.environ), bound=120)
    check("config/member-failure-diagnostic-stdout",
          (rc, "member-out" in out.getvalue(), "member-err" in out.getvalue(), leaked.getvalue()),
          (3, True, True, ""), (rc,) if _is_timeout(rc) else None)

    codes = []
    timeout = "TIMEOUT: m reached its 1 s bound (cannot evaluate)"
    attributed = "config/m/rc: got {!r}, want 0".format(timeout)
    for failures, timeouts, caused in (
            ([], [], {}), (["a finding"], [], {}), ([], [timeout], {}),
            (["a finding"], [timeout], {}),
            ([attributed], [timeout], {attributed: (timeout,)}),
            ([attributed, "a finding"], [timeout], {attributed: (timeout,)}),
            ([attributed], [], {attributed: (timeout,)})):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = _verdict(failures, timeouts, caused)
        codes.append((code, ("CANNOT EVALUATE" in out.getvalue(),
                             "SELF-TEST FAIL" in out.getvalue(),
                             "no verdict on that member" in out.getvalue())))
    check("config/timeout-verdict-exit", codes,
          [(0, (False, False, False)), (1, (False, True, False)), (2, (True, False, True)),
           (1, (False, True, True)), (2, (True, False, True)), (1, (False, True, True)),
           (1, (False, True, False))])

    clean = (0, b"", b"", b"")
    check("config/timeout-attribution",
          ([_timeout_cause(got) for got in (timeout, [0, timeout], [1, timeout], [False, timeout],
                                            "[Errno 2] launch", [0], 0)],
           [_registered_offenders(results, [timeout]) for results in (
               {("a",): clean}, {("a",): (timeout, b"", b"", b"")},
               {("a",): (timeout, b"hook\n", b"", b"")},
               {("a",): (timeout, b"", b"", b""), ("b",): (1, b"", b"", b"")},
               {("a",): ("[Errno 2] launch", b"", b"", b"")}, {("a",): None})]),
          ([(timeout,), (timeout,), (), (), (), (), ()],
           [([], ()), ([("a",)], (timeout,)), ([("a",)], ()), ([("b",)], ()),
            ([("a",)], ()), ([("a",)], ())]))

    _main_verdict_control(sleeper, fixture)
    _mixed_timeout_controls(sleeper)
    _timeout_cleanup_order_controls(sleeper)
    _member_close_controls(fixture)
    _member_run_elapsed_control(base)

    _member_bound_checks(set(_registered_selftests()))
    _closure_bound_checks()


def _member_run_elapsed_control(base):
    """config/member-run-elapsed: each CONFIG RUN line carries its member's own elapsed wall time.
    _config_results runs one synthetic member over a minimal observer fixture (a poison folder
    holding the hook and fsmonitor markers, HOME and XDG_CONFIG_HOME at a scratch folder, so the
    positive control's git config read is observed), with the engine's _run_config_member patched
    to a stub that sleeps 0.5 s and returns 0 (nothing else is launched but that git read). Its
    one line must read "CONFIG RUN <argv>: rc=0, exposure=[], elapsed=<s> s", <s> with one
    decimal place, at least the stub's sleep less the rounding and at most the wall time of the
    whole _config_results call around it plus the rounding. Red when the elapsed field is dropped
    from the line, and when the timed span no longer holds the member's run (a span timed around
    nothing reads under the sleep). A positive-control timeout in that run is recorded as
    cannot-evaluate and the row is attributed to it, never a red.
    config/member-run-elapsed-timeout: the same probe with the positive control's git read made
    to raise subprocess.TimeoutExpired (subprocess.run patched for the call; any other launch
    through it raises AssertionError, which the probe does not catch, so it is red) lets the
    timeout escape no further, returns a TIMEOUT message, appends it to the list it was given (a
    local list here, so the suite's own record stays clean) and leaves _MEMBERS reopened. Red
    when the probe catches only ValueError (the timeout escapes and _MEMBERS stays closed)."""
    import re

    pause = 0.5
    text, window, raised = _run_elapsed_probe(base / "run-elapsed", pause, CANNOT_EVALUATE)
    lines = [line for line in text.splitlines() if line.startswith("CONFIG RUN ")]
    shape = re.compile(r"CONFIG RUN tools/run-elapsed-probe\.py --self-test: rc=0, exposure=\[\],"
                       r" elapsed=([0-9]+\.[0-9]) s\Z")
    matched = [shape.match(line) for line in lines]
    within = [match is not None and pause - 0.05 <= float(match.group(1)) <= window + 0.05
              for match in matched]
    check("config/member-run-elapsed", raised or (lines, within),
          (lines, [True]) if len(lines) == 1 else ("one CONFIG RUN line", [True]),
          (raised,) if _is_timeout(raised) else None)

    def timing_out(args, *rest, **kwargs):
        if list(args)[:3] == ["git", "config", "--get"]:
            raise subprocess.TimeoutExpired(args, kwargs.get("timeout"))
        raise AssertionError("unexpected launch in the run-elapsed control: {!r}".format(args))

    recorded = []
    try:
        _, _, injected = _run_elapsed_probe(base / "run-elapsed-timeout", pause, recorded,
                                            timing_out)
        escaped = None
    except Exception as exc:
        injected, escaped = None, type(exc).__name__
    closing = _MEMBERS["closing"]
    if escaped is not None:
        _gfe._reopen_members()
    check("config/member-run-elapsed-timeout",
          (escaped, _is_timeout(injected), recorded == [injected], closing),
          (None, True, True, False))


def _run_elapsed_probe(folder, pause, cannot_evaluate, launch=None):
    """One _config_results run for _member_run_elapsed_control: one synthetic member over a
    minimal observer fixture in folder, the engine's _run_config_member patched to a stub that
    sleeps pause seconds and returns 0. Returns (captured stdout, wall time of the call, raised):
    raised is None; a finding text when the observer missed its positive control (ValueError);
    or a TIMEOUT message, also appended to cannot_evaluate, when the positive control's git read
    reached its bound (subprocess.TimeoutExpired). After either raise the members registry is
    reopened. launch, when given, stands in for subprocess.run during the call."""
    import contextlib
    import io
    import time
    from unittest.mock import patch

    poison = folder / "poison"
    poison.mkdir(parents=True)
    marker, monitor_marker = poison / "marker", poison / "monitor"
    marker.write_bytes(b"")
    monitor_marker.write_bytes(b"")
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(folder),
           "XDG_CONFIG_HOME": str(folder)}

    def sleeping_member(argv, member_env):
        time.sleep(pause)
        return 0

    out = io.StringIO()
    started = time.monotonic()
    try:
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(_gfe, "_run_config_member", sleeping_member))
            if launch is not None:
                stack.enter_context(patch.object(subprocess, "run", launch))
            stack.enter_context(contextlib.redirect_stdout(out))
            _gfe._config_results((("tools/run-elapsed-probe.py", "--self-test"),),
                                 env, marker, monitor_marker)
        raised = None
    except ValueError as exc:
        raised = "config run raised: {}".format(exc)
        _gfe._reopen_members()
    except subprocess.TimeoutExpired as exc:
        # The positive control's git read never finished inside its bound: host load, no
        # verdict either way, so it is attributed to that timeout, never a red.
        raised = ("TIMEOUT: member-run-elapsed control: the positive control's git read reached "
                  "its bound ({})".format(exc))
        cannot_evaluate.append(raised)
        _gfe._reopen_members()
    return out.getvalue(), time.monotonic() - started, raised


def _member_bound_checks(roster):
    """config/member-bound-table: no CONFIG_MEMBER_BOUNDS key outside the registered roster, the
    bound applied to each key is exactly the override pinned here, the default is 1200 s, and
    every other roster member gets the default. config/member-bound-opf-selftest:
    opf/tools/opf.py --self-test is registered and the bound applied to it is its own 3600 s
    entry, not the default (red when that entry is removed or changed).
    config/member-bound-reaches-run: _run_config_member hands the bound it looks up to
    _run_bounded (a stub patched into the engine module records it; nothing is launched), for
    every override that differs from the default and for one non-member argv that keeps the
    default (red when the lookup is bypassed). The tools/gen_rules.py --self-test override equals
    the default, so a bypassed lookup would hand the same bound and could not be told apart; it is
    left out here, and config/member-bound-table pins its value.
    config/member-roster-figures: the frozen sizing account (SIZING_ACCOUNT_ROSTER,
    SIZING_ACCOUNT_TIMED, SIZING_MEASURED and SIZING_MALFORMED_MEASURED in the engine) still
    applies to the live roster (_roster_figures reports no problem), keeps its sizes, and keeps
    its exact content (a digest of those four frozen constants is pinned, so swapping one frozen
    entry for another of the same size is refused). The figures _roster_figures derives are
    printed, with one line per member outside the account, and not pinned, so registering a
    member needs no edit here or in the engine's sizing comment.
    config/member-roster-oracle: the live figures equal this check's own derivation from the
    roster and the frozen constants, computed here rather than taken from _roster_figures but
    not independent of it: every expression except members mirrors the derivation's (red when
    a derived figure drifts, since the relative vectors below shift actual and expected
    together and cannot see a constant offset; blind to a formula error shared with the
    derivation, which the synthetic vector covers for its own inputs).
    config/member-roster-synthetic: a five-member synthetic account and roster produce figures
    pinned here as hand-counted literals (red when a derived figure drifts on those inputs,
    including by an error the oracle recomputation shares; an error that shows only on other
    inputs, such as a later measurement of an account member, is left to the relative vectors
    below).
    Each config/member-roster-* vector runs _roster_figures over a changed roster or table
    (nothing is launched). -added: a member registered after the account raises every derived
    figure by one, the two malformed-lane figures only when it is in that lane, and stays green
    (red when such a member is refused, not counted, or counted in a lane it is excluded from).
    -account-removed: an account member no longer registered is refused (red when that rule is
    dropped). -later-removed: a member outside the account no longer registered lowers every
    derived figure by one and stays green (red when the whole live roster is pinned); when the
    live roster has no removable member outside the account, a synthetic one is added and then
    removed, so an account-only roster stays green too.
    -measured-lane-changed: a measured member moved into or out of the malformed lane is refused
    (red when either direction is dropped), and one SIZING_MALFORMED_ENTERED_LATER names is
    refused when it is outside that lane again. -entered-later-unregistered,
    -entered-later-unmeasured and -entered-later-measured-too: a SIZING_MALFORMED_ENTERED_LATER
    name that is not registered, that is outside SIZING_MEASURED, or that stands in
    SIZING_MALFORMED_MEASURED too is refused in its own words (each red when its rule is
    dropped). -bound-unmeasured: a bound on a member with no
    measurement behind it is refused (red when the bound rule is dropped).
    -bound-later-measured: the same bound with a SIZING_LATER_MEASURED citation stays green and
    counts as a recorded time (red when the bound rule ignores that table).
    -account-later-measured: a citation for an account member (tools/check_secrets.py
    --self-test, which the check pins as in the malformed lane and outside
    SIZING_MALFORMED_MEASURED) stays green and changes no figure (red when such a citation
    lowers the count of members with no recorded time or of malformed-lane members not
    measured in that lane).
    -later-measurement-refused: a citation for an unregistered member, a blank one, and one
    holding a line boundary are each refused. The boundaries tested are LF, CR, a CR LF pair,
    VT, FF, FS, GS, RS, NEL and U+2029, each inside the line, and U+2028 at the end of the line,
    which the padding must turn into a split (red when the stale rule or the blank rule is
    dropped, when any one of those ten characters is no longer refused, when the padding after
    the citation is dropped, or when CR LF pairs are stripped before the split).
    -measured-outside-account: a measured member outside the account and a malformed-lane
    measurement outside SIZING_MEASURED are each refused (red when either rule is dropped)."""
    import hashlib
    from unittest.mock import patch

    record = ("opf/tools/check_opf_record.py", "--self-test", "--red-on-revert")
    opf_selftest = ("opf/tools/opf.py", "--self-test")
    adopt_observe = ("opf/tools/_opf_adopt_observe.py", "--self-test")
    release_delta = ("tools/check_release_delta.py", "--self-test")
    opf_init = ("opf/tools/check_opf_init.py", "--self-test")
    closure_a = ("tools/check_opf_standalone_closure.py", "--self-test", "--ci-job",
                 "opf-closure-a")
    closure_b = ("tools/check_opf_standalone_closure.py", "--self-test", "--ci-job",
                 "opf-closure-b")
    closure_c = ("tools/check_opf_standalone_closure.py", "--self-test", "--ci-job",
                 "opf-closure-c")
    closure_d = ("tools/check_opf_standalone_closure.py", "--self-test", "--ci-job",
                 "opf-closure-d")
    closure_e = ("tools/check_opf_standalone_closure.py", "--self-test", "--ci-job",
                 "opf-closure-e")
    closure_f = ("tools/check_opf_standalone_closure.py", "--self-test", "--ci-job",
                 "opf-closure-f")
    coverage_suite = ("tools/check_selftest_execution.py", "--suite",
                      "child-status-coverage-selftest")
    release_cut = ("tools/check_release_cut.py", "--self-test", "--red-on-revert")
    aiqt_hooks = ("tools/selftest_aiqt_hooks.py",)
    adopt_apply = ("opf/tools/_opf_adopt_apply.py", "--self-test")
    gen_rules = ("tools/gen_rules.py", "--self-test")

    figures, problems = _roster_figures(roster)
    print("CONFIG ROSTER FIGURES: {} members, {} in the malformed lane, {} outside the sizing"
          " account, {} with no recorded time, {} malformed-lane members not measured in that"
          " lane".format(figures["members"], figures["malformed"], len(figures["later"]),
                         figures["no_recorded_time"], figures["malformed_unmeasured"]),
          flush=True)
    for argv in figures["later"]:
        citation = SIZING_LATER_MEASURED.get(argv)
        print("CONFIG ROSTER OUTSIDE SIZING ACCOUNT: " + " ".join(argv)
              + ("" if citation is None else " (measured later: {})".format(citation)),
              flush=True)
    frozen = repr((sorted(SIZING_ACCOUNT_ROSTER), SIZING_ACCOUNT_TIMED, sorted(SIZING_MEASURED),
                   sorted(SIZING_MALFORMED_MEASURED)))
    check("config/member-roster-figures",
          (problems, len(SIZING_ACCOUNT_ROSTER), SIZING_ACCOUNT_TIMED, len(SIZING_MEASURED),
           len(SIZING_MALFORMED_MEASURED), hashlib.sha256(frozen.encode("utf-8")).hexdigest()),
          ([], 98, 88, 10, 9,
           "aab3007c03d0392a2c99a57d440bd774b1b3f20b5842a296cb15898dfc1cb741"))
    # The oracle recomputes every live figure from the roster and the frozen constants, so an
    # expectation no longer inherits a drifted figure through the baseline above. It is not an
    # independent derivation: every expression but members mirrors _roster_figures's, so an
    # error shared with the derivation passes here and is left to the hand-counted synthetic
    # vector and the relative vectors below, each of which sees only its own inputs. members is
    # derived by a different route (account size plus members outside it; the account is fully
    # registered whenever problems is empty, which the figures check pins).
    lane = {argv for argv in roster
            if _command_identity(argv) not in CONFIG_EXCLUSIONS["malformed"]}
    outside = sorted(set(roster) - SIZING_ACCOUNT_ROSTER)
    check("config/member-roster-oracle", figures,
          {"members": len(SIZING_ACCOUNT_ROSTER) + len(outside), "malformed": len(lane),
           "later": outside,
           "no_recorded_time": len(SIZING_ACCOUNT_ROSTER) - SIZING_ACCOUNT_TIMED
           + len([argv for argv in outside if argv not in SIZING_LATER_MEASURED]),
           "malformed_unmeasured": len(lane - SIZING_MALFORMED_MEASURED)})
    # A synthetic account whose figures are pinned as hand-counted literals: a, b and c are the
    # account (a and b timed and measured, a measured in the malformed lane, b excluded from it,
    # c unmeasured), d and e registered later (e measured later and carrying a bound).
    a, b, c, d, e = (("tools/check_secrets.py", "--self-test", "--synthetic-" + name)
                     for name in ("alpha", "beta", "gamma", "delta", "epsilon"))
    with patch.object(_gfe, "SIZING_ACCOUNT_ROSTER", frozenset({a, b, c})), \
            patch.object(_gfe, "SIZING_ACCOUNT_TIMED", 2), \
            patch.object(_gfe, "SIZING_MEASURED", frozenset({a, b})), \
            patch.object(_gfe, "SIZING_MALFORMED_MEASURED", frozenset({a})), \
            patch.object(_gfe, "SIZING_MALFORMED_ENTERED_LATER", frozenset()), \
            patch.dict(SIZING_LATER_MEASURED, {e: "Synthetic later measurement."}, clear=True), \
            patch.dict(CONFIG_MEMBER_BOUNDS, {e: 1800}, clear=True), \
            patch.dict(CONFIG_EXCLUSIONS["malformed"],
                       {b: "Synthetic malformed-lane exclusion."}, clear=True):
        synthetic = _roster_figures({a, b, c, d, e})
    check("config/member-roster-synthetic", synthetic,
          ({"members": 5, "malformed": 4, "later": [d, e], "no_recorded_time": 2,
            "malformed_unmeasured": 3}, []))

    def shifted(step, member, recorded=False, lane=True, base=None):
        # The figures (base, the live ones by default) with member registered (step 1) or
        # unregistered (step -1), for a member outside the account, in the malformed lane unless
        # lane is false, and with no recorded time unless recorded is set.
        base = figures if base is None else base
        later = sorted([argv for argv in base["later"] if argv != member]
                       + ([member] if step > 0 else []))
        in_lane = step if lane else 0
        return ({"members": base["members"] + step,
                 "malformed": base["malformed"] + in_lane, "later": later,
                 "no_recorded_time": base["no_recorded_time"] + (0 if recorded else step),
                 "malformed_unmeasured": base["malformed_unmeasured"] + in_lane}, [])

    probe = ("tools/check_secrets.py", "--self-test", "--roster-probe")
    added = _roster_figures(roster | {probe})
    with patch.dict(CONFIG_EXCLUSIONS["malformed"],
                    {probe: "Synthetic malformed-lane exclusion."}):
        added_excluded = _roster_figures(roster | {probe})
    check("config/member-roster-added", [added, added_excluded],
          [shifted(1, probe), shifted(1, probe, lane=False)])
    secrets = ("tools/check_secrets.py", "--self-test")
    check("config/member-roster-account-removed", _roster_figures(roster - {secrets})[1],
          ["sizing account member not registered: {!r}".format(secrets)])
    # Remove a live member outside the account, in the malformed lane and with no later
    # measurement; a roster with no such member (every member in the account, measured later or
    # excluded) falls back to adding a synthetic one and removing that, so the check stays green
    # there instead of going red with nothing to remove.
    removed = next((argv for argv in figures["later"]
                    if _command_identity(argv) not in CONFIG_EXCLUSIONS["malformed"]
                    and argv not in SIZING_LATER_MEASURED),
                   ("tools/check_secrets.py", "--self-test", "--roster-removal-probe"))
    check("config/member-roster-later-removed", _roster_figures((roster | {removed}) - {removed}),
          shifted(-1, removed, base=_roster_figures(roster | {removed})[0]))

    with patch.dict(CONFIG_EXCLUSIONS["malformed"],
                    {opf_selftest: "Synthetic malformed-lane exclusion."}):
        moved_out = _roster_figures(roster)[1]
    with patch.object(_gfe, "SIZING_MALFORMED_ENTERED_LATER", frozenset()):
        moved_in = _roster_figures(roster)[1]
    with patch.dict(CONFIG_EXCLUSIONS["malformed"],
                    {release_delta: "Synthetic malformed-lane exclusion."}):
        moved_back = _roster_figures(roster)[1]
    check("config/member-roster-measured-lane-changed", [moved_out, moved_in, moved_back],
          [["malformed-lane membership changed on a measured member: {!r}".format(argv)]
           for argv in (opf_selftest, release_delta, release_delta)])
    # Each entry below breaks one rule on SIZING_MALFORMED_ENTERED_LATER alone: release-delta is
    # taken off the roster (its account and later-measurement entries then go stale as well),
    # check_secrets.py is registered but stands outside SIZING_MEASURED, the table of measured
    # members, check_opf_record.py was measured in the malformed lane.
    with patch.object(_gfe, "SIZING_MALFORMED_ENTERED_LATER", frozenset({release_delta})):
        entered_unregistered = _roster_figures(roster - {release_delta})[1]
    check("config/member-roster-entered-later-unregistered", entered_unregistered,
          [words + ": {!r}".format(release_delta) for words in (
              "sizing account member not registered", "later malformed-lane entry not registered",
              "stale or unreasoned later measurement")])
    with patch.object(_gfe, "SIZING_MALFORMED_ENTERED_LATER", frozenset({release_delta, secrets})):
        entered_unmeasured = _roster_figures(roster)[1]
    check("config/member-roster-entered-later-unmeasured", entered_unmeasured,
          ["later malformed-lane entry outside SIZING_MEASURED: {!r}".format(secrets)])
    with patch.object(_gfe, "SIZING_MALFORMED_ENTERED_LATER", frozenset({release_delta, record})):
        entered_measured = _roster_figures(roster)[1]
    check("config/member-roster-entered-later-measured-too", entered_measured,
          ["later malformed-lane entry already measured in that lane: {!r}".format(record)])

    later_probe = ("tools/check_secrets.py", "--self-test", "--later-measurement-probe")
    with patch.dict(CONFIG_MEMBER_BOUNDS, {later_probe: 3600}):
        unmeasured = _roster_figures(roster | {later_probe})[1]
    check("config/member-roster-bound-unmeasured", unmeasured,
          ["bound with no measurement behind it: {!r}".format(later_probe)])
    with patch.dict(CONFIG_MEMBER_BOUNDS, {later_probe: 3600}), patch.dict(
            SIZING_LATER_MEASURED, {later_probe: "Synthetic later measurement."}):
        later_measured = _roster_figures(roster | {later_probe})
    check("config/member-roster-bound-later-measured", later_measured,
          shifted(1, later_probe, recorded=True))
    # A later measurement of an account member changes no figure: the account does not name its
    # members with no recorded time, so a citation cannot take one off that count, and the count
    # of malformed-lane members not measured there reflects only the account's malformed-lane run.
    # The member must sit in that lane outside SIZING_MALFORMED_MEASURED for the second count to
    # be able to move, so both facts are pinned with the figures.
    with patch.dict(SIZING_LATER_MEASURED, {secrets: "Synthetic later measurement."}):
        account_later = _roster_figures(roster)
    check("config/member-roster-account-later-measured",
          (account_later, _command_identity(secrets) not in CONFIG_EXCLUSIONS["malformed"],
           secrets in SIZING_MALFORMED_MEASURED),
          ((figures, []), True, False))
    refused = []
    for changed, citation in ((roster, "Synthetic later measurement."),
                              (roster | {later_probe}, " "),
                              (roster | {later_probe}, "Synthetic\nlater measurement."),
                              (roster | {later_probe}, "Synthetic\rlater measurement."),
                              (roster | {later_probe}, "Synthetic\r\nlater measurement."),
                              (roster | {later_probe}, "Synthetic\x0blater measurement."),
                              (roster | {later_probe}, "Synthetic\x0clater measurement."),
                              (roster | {later_probe}, "Synthetic\x1clater measurement."),
                              (roster | {later_probe}, "Synthetic\x1dlater measurement."),
                              (roster | {later_probe}, "Synthetic\x1elater measurement."),
                              (roster | {later_probe}, "Synthetic\x85later measurement."),
                              (roster | {later_probe}, "Synthetic\u2029later measurement."),
                              (roster | {later_probe}, "Synthetic later measurement.\u2028")):
        with patch.dict(SIZING_LATER_MEASURED, {later_probe: citation}):
            refused.append(_roster_figures(changed)[1])
    check("config/member-roster-later-measurement-refused", refused,
          [["stale or unreasoned later measurement: {!r}".format(later_probe)]] * 13)

    # _roster_figures reads the engine's SIZING_* names, so the frozen sets are patched there.
    with patch.object(_gfe, "SIZING_MEASURED", SIZING_MEASURED | {later_probe}), patch.object(
            _gfe, "SIZING_MALFORMED_MEASURED", SIZING_MALFORMED_MEASURED | {later_probe}):
        outside = _roster_figures(roster)[1]
    with patch.object(_gfe, "SIZING_MALFORMED_MEASURED", SIZING_MALFORMED_MEASURED | {secrets}):
        unmatched = _roster_figures(roster)[1]
    check("config/member-roster-measured-outside-account", [outside, unmatched],
          [["measured member outside the sizing account: {!r}".format(later_probe)],
           ["malformed-lane measurement outside SIZING_MEASURED: {!r}".format(secrets)]])

    overrides = {record: 5100, opf_selftest: 3600, adopt_observe: 1800, release_delta: 5700,
                 opf_init: 1800, closure_a: 13500, closure_b: 10800, closure_c: 8100,
                 closure_d: 9900, closure_e: 9600, closure_f: 3600, coverage_suite: 5400,
                 release_cut: 3600, aiqt_hooks: 5700, adopt_apply: 3900, gen_rules: 1200}
    check("config/member-bound-table",
          (sorted(key for key in CONFIG_MEMBER_BOUNDS if key not in roster),
           {key: _config_member_bound(key) for key in CONFIG_MEMBER_BOUNDS},
           CONFIG_MEMBER_BOUND_DEFAULT,
           sorted({_config_member_bound(argv) for argv in roster if argv not in overrides})),
          ([], overrides, 1200, [1200]))
    check("config/member-bound-opf-selftest",
          (opf_selftest in roster, CONFIG_MEMBER_BOUNDS.get(opf_selftest),
           _config_member_bound(opf_selftest)),
          (True, 3600, 3600))
    handed = []

    def recording(argv, cwd, env, bound, label, banner, cannot_evaluate=None, report=None):
        handed.append((label, bound))
        return 0, "", ""

    # _run_config_member resolves _run_bounded in the engine module's namespace, so the stub
    # is patched there, not into this runner.
    with patch.object(_gfe, "_run_bounded", recording):
        for member in (record, opf_selftest, adopt_observe, release_delta, opf_init, closure_a,
                       closure_b, closure_c, closure_d, closure_e, closure_f, coverage_suite,
                       release_cut, aiqt_hooks, adopt_apply, ("opf/tools/opf.py",)):
            _run_config_member(member, {})
    check("config/member-bound-reaches-run", handed,
          [(" ".join(record), 5100), (" ".join(opf_selftest), 3600),
           (" ".join(adopt_observe), 1800), (" ".join(release_delta), 5700),
           (" ".join(opf_init), 1800), (" ".join(closure_a), 13500), (" ".join(closure_b), 10800),
           (" ".join(closure_c), 8100), (" ".join(closure_d), 9900), (" ".join(closure_e), 9600),
           (" ".join(closure_f), 3600), (" ".join(coverage_suite), 5400),
           (" ".join(release_cut), 3600), (" ".join(aiqt_hooks), 5700),
           (" ".join(adopt_apply), 3900), ("opf/tools/opf.py", 1200)])


# The argv prefix of the closure gate's --ci-job members, and the closure module's names their
# worst case is computed from (the WORST CASE paragraph of the engine's comment on their entries).
_CLOSURE_MEMBER_PREFIX = ("tools/check_opf_standalone_closure.py", "--self-test", "--ci-job")
_CLOSURE_WORST_CASE_NAMES = ("_leg_bounds", "_CI_JOB_LEGS", "_FLIP_LEG", "_DRAIN_MARGIN_S",
                             "_VECTOR_ALLOWANCE_S", "_LAUNCH_MARGIN_S")


def _closure_worst_cases(closure, tools_dir, leg_bounds=None):
    """({job: (worst case s, launch margin s)}, problems, leg bounds) for every --ci-job member
    of the closure gate, computed through the closure module's own _leg_bounds and constants: one
    sweep of the job's legs at their leg bounds, the flip at the _FLIP_LEG bound in the job that
    holds that leg, one _DRAIN_MARGIN_S cleanup deadline per leg that can be killed, and
    _VECTOR_ALLOWANCE_S. A name the module lacks or holds with the wrong type, a _leg_bounds call
    that raises, and a job leg with no positive int bound are each a problem, and any problem
    yields no figures (fail-closed, never a skip). leg_bounds, when given, stands in for the
    _leg_bounds result (the vectors raise one leg's bound through it)."""
    values = {}
    for name in _CLOSURE_WORST_CASE_NAMES:
        if not hasattr(closure, name):
            return {}, ["closure module has no {}".format(name)], None
        values[name] = getattr(closure, name)
    for name in ("_DRAIN_MARGIN_S", "_VECTOR_ALLOWANCE_S", "_LAUNCH_MARGIN_S"):
        if type(values[name]) is not int or values[name] <= 0:
            return {}, ["closure {} is not a positive int: {!r}".format(name, values[name])], None
    flip_leg, jobs = values["_FLIP_LEG"], values["_CI_JOB_LEGS"]
    if type(flip_leg) is not str or not flip_leg:
        return {}, ["closure _FLIP_LEG is not a nonempty str: {!r}".format(flip_leg)], None
    if (type(jobs) is not dict or not jobs
            or not all(type(job) is str and isinstance(legs, (set, frozenset)) and legs
                       and all(type(leg) is str for leg in legs) for job, legs in jobs.items())):
        return {}, ["closure _CI_JOB_LEGS is not a nonempty dict of str to nonempty sets of"
                    " str: {!r}".format(jobs)], None
    if not callable(values["_leg_bounds"]):
        return {}, ["closure _leg_bounds is not callable"], None
    if leg_bounds is None:
        try:
            leg_bounds = values["_leg_bounds"](tools_dir)
        except Exception as error:  # the closure's own _BoundError included
            return {}, ["closure _leg_bounds({}) raised {}: {}".format(
                tools_dir, type(error).__name__, error)], None
    if type(leg_bounds) is not dict:
        return {}, ["closure _leg_bounds returned {!r}, not a dict".format(leg_bounds)], None
    figures, problems = {}, []
    for job in sorted(jobs):
        bounds = {}
        for leg in sorted(jobs[job]):
            row = leg_bounds.get(leg)
            bound = row[0] if type(row) is tuple and row else None
            if type(bound) is not int or bound <= 0:
                problems.append("closure leg {} of {} has no positive int bound: {!r}".format(
                    leg, job, row))
            bounds[leg] = bound
        if problems:
            continue
        flip = bounds[flip_leg] if flip_leg in bounds else 0
        kills = len(bounds) + (1 if flip_leg in bounds else 0)
        figures[job] = (sum(bounds.values()) + flip + kills * values["_DRAIN_MARGIN_S"]
                        + values["_VECTOR_ALLOWANCE_S"], values["_LAUNCH_MARGIN_S"])
    return ({}, problems, None) if problems else (figures, [], leg_bounds)


def _closure_bound_shortfalls(figures, table):
    """Each closure --ci-job member (figures, from _closure_worst_cases) whose entry in table (a
    CONFIG_MEMBER_BOUNDS mapping) is missing, not an int, or below its worst case plus the launch
    margin, and each closure --ci-job entry in table naming a job the module does not hold; []
    when every entry reaches its member's worst case plus the margin."""
    findings = []
    for job in sorted(figures):
        worst, margin = figures[job]
        entry = table.get(_CLOSURE_MEMBER_PREFIX + (job,))
        if type(entry) is not int:
            findings.append("{}: no int CONFIG_MEMBER_BOUNDS entry ({!r}), its worst case {} s plus"
                            " the {} s launch margin is {} s".format(
                                job, entry, worst, margin, worst + margin))
        elif entry < worst + margin:
            findings.append("{}: entry {} s is below its worst case {} s plus the {} s launch"
                            " margin, {} s".format(job, entry, worst, margin, worst + margin))
    for argv in sorted(table):
        if (tuple(argv[:len(_CLOSURE_MEMBER_PREFIX)]) == _CLOSURE_MEMBER_PREFIX
                and (len(argv) != len(_CLOSURE_MEMBER_PREFIX) + 1 or argv[-1] not in figures)):
            findings.append("entry for a closure member the module holds no job for: {!r}".format(
                argv))
    return findings


def _closure_member_figures(tools_dir, leg_bounds=None):
    """_closure_worst_cases over the live tools/check_opf_standalone_closure.py, imported; an
    import that fails is a problem, never a skip. Returns (module or None, figures, problems,
    leg bounds)."""
    try:
        import check_opf_standalone_closure as closure
    except (Exception, SystemExit) as error:
        return None, {}, ["tools/check_opf_standalone_closure.py cannot be imported: {}: {}".format(
            type(error).__name__, error)], None
    figures, problems, bounds = _closure_worst_cases(closure, tools_dir, leg_bounds)
    return closure, figures, problems, bounds


def _closure_bound_checks():
    """config/member-bound-closure-worst-case: every --ci-job member of the closure gate has a
    CONFIG_MEMBER_BOUNDS entry at or above its worst case plus the launch margin, each recomputed
    on every run through the live closure module's _leg_bounds over opf/tools and its
    _CI_JOB_LEGS, _FLIP_LEG, _DRAIN_MARGIN_S, _VECTOR_ALLOWANCE_S and _LAUNCH_MARGIN_S (the model
    the engine's comment on those entries gives), and no closure --ci-job entry names a job the
    module does not hold. The literal pins in _member_bound_checks cannot see a rise in a closure
    leg bound or floor that leaves an entry below that figure; this check can. It fails closed: a
    module that cannot be imported, a name missing or of the wrong type, or a _leg_bounds that
    raises is a finding. The figures are printed, not pinned to literals.
    config/member-bound-closure-vectors: from the live table with each closure entry raised to at
    least its live worst case plus margin, for each member, an entry one second below that figure
    is a finding naming that member, and one at it or one second above is not; one of the
    member's legs raised (through a stand-in _leg_bounds result) by one second more than the
    entry's slack is a finding naming that member, and by exactly the slack is not; each member's
    figure equals the closure module's own _job_worst_case_s for that job less one sweep, one
    _DRAIN_MARGIN_S per leg and _CI_SETUP_ALLOWANCE_S; a job leg missing from the leg bounds
    yields the named per-leg problem and no figures; a stand-in module missing each name in turn,
    one with a constant of the wrong type, one whose _leg_bounds raises, and a blocked import each
    yield a problem and no figures. It is red when the comparison, the whole recomputation, any
    one term of it (the sweep, the flip, a cleanup deadline or _VECTOR_ALLOWANCE_S), the per-leg
    problem or the fail-closed handling is dropped. The entry and leg cases derive from the same
    formula as the figures, so on their own they stay green when the flip, a cleanup deadline or
    _VECTOR_ALLOWANCE_S is dropped from it; the _job_worst_case_s case turns red for each."""
    tools_dir = ROOT / "opf" / "tools"
    closure, figures, problems, bounds = _closure_member_figures(tools_dir)
    for job in sorted(figures):
        worst, margin = figures[job]
        print("CLOSURE MEMBER WORST CASE: {} {} s, plus the {} s launch margin {} s,"
              " entry {}".format(job, worst, margin, worst + margin,
                                 CONFIG_MEMBER_BOUNDS.get(_CLOSURE_MEMBER_PREFIX + (job,))),
              flush=True)
    check("config/member-bound-closure-worst-case",
          problems or _closure_bound_shortfalls(figures, CONFIG_MEMBER_BOUNDS), [])
    # With no live figures the vectors have nothing to start from: the problems stand as their
    # finding too, never a skip.
    got, want = (problems, []) if problems else _closure_bound_vectors(
        closure, figures, bounds, tools_dir)
    check("config/member-bound-closure-vectors", got, want)


def _closure_bound_vectors(closure, figures, bounds, tools_dir):
    """(got, want) for config/member-bound-closure-vectors (see _closure_bound_checks), from the
    live closure module, its figures and its leg bounds."""
    import types
    from unittest.mock import patch

    def named(findings):
        return sorted({finding.split(":", 1)[0] for finding in findings})

    # The vectors start from a table whose closure entries each reach their live worst case plus
    # margin, so a live shortfall is named by the check above alone, not again by every vector.
    base = dict(CONFIG_MEMBER_BOUNDS)
    for job, (worst, margin) in figures.items():
        entry = base.get(_CLOSURE_MEMBER_PREFIX + (job,))
        base[_CLOSURE_MEMBER_PREFIX + (job,)] = max(
            entry if type(entry) is int else 0, worst + margin)
    got, want = [], []
    for job in sorted(figures):
        argv = _CLOSURE_MEMBER_PREFIX + (job,)
        worst, margin = figures[job]
        for delta, red in ((-1, True), (0, False), (1, False)):
            table = {**base, argv: worst + margin + delta}
            got.append(("entry", job, delta, named(_closure_bound_shortfalls(figures, table))))
            want.append(("entry", job, delta, [job] if red else []))
        legs = sorted(closure._CI_JOB_LEGS[job])
        leg = next((name for name in legs if name != closure._FLIP_LEG), legs[0])
        unit = 2 if leg == closure._FLIP_LEG else 1  # the flip leg counts in the sweep and the flip
        slack = base[argv] - worst - margin
        for rise, red in ((slack // unit + 1, True), (slack // unit, False)):
            raised = dict(bounds)
            raised[leg] = (bounds[leg][0] + rise,) + tuple(bounds[leg][1:])
            more, more_problems, _bounds = _closure_worst_cases(closure, tools_dir, raised)
            got.append(("leg", job, red, more_problems,
                        named(_closure_bound_shortfalls(more, base))))
            want.append(("leg", job, red, [], [job] if red else []))
    # The cases above come from the same formula as the figures, so dropping the flip, a cleanup
    # deadline or _VECTOR_ALLOWANCE_S from _closure_worst_cases leaves them green. Each member's
    # figure is also held to one the closure module computes itself: its _job_worst_case_s for
    # that job (two sweeps, the negative leg at the _FLIP_LEG bound where the job holds that leg,
    # one cleanup deadline per leg that can be killed, the vectors and _CI_SETUP_ALLOWANCE_S) less
    # one sweep, one _DRAIN_MARGIN_S per leg and the setup. Dropping the sweep, the flip, a
    # cleanup deadline or _VECTOR_ALLOWANCE_S from the figure makes the two differ for the
    # members it touches.
    job_worst = getattr(closure, "_job_worst_case_s", None)
    setup = getattr(closure, "_CI_SETUP_ALLOWANCE_S", None)
    for job in sorted(figures):
        sweep = {leg: bounds[leg][0] for leg in closure._CI_JOB_LEGS[job]}
        negative = sweep.get(closure._FLIP_LEG, 0)
        try:
            independent = (job_worst(sweep, negative, closure._CI_JOB_LEGS[job])
                           - sum(sweep.values()) - len(sweep) * closure._DRAIN_MARGIN_S - setup)
        except Exception as error:  # a name the module lacks is a mismatch, never a skip
            independent = "{}: {}".format(type(error).__name__, error)
        got.append(("job worst case", job, figures[job][0]))
        want.append(("job worst case", job, independent))
    # A job leg missing from the leg bounds is the named per-leg problem and yields no figures.
    gone = min(closure._CI_JOB_LEGS[min(figures)])
    try:
        lacking = _closure_worst_cases(
            closure, tools_dir, {leg: row for leg, row in bounds.items() if leg != gone})
    except Exception as error:
        lacking = ("raised", type(error).__name__)
    got.append(("leg missing", gone, lacking))
    want.append(("leg missing", gone, (
        {}, ["closure leg {} of {} has no positive int bound: None".format(gone, job)
             for job in sorted(closure._CI_JOB_LEGS) if gone in closure._CI_JOB_LEGS[job]], None)))

    def stand_in(**changed):
        names = {name: getattr(closure, name) for name in _CLOSURE_WORST_CASE_NAMES}
        names.update(changed)
        return types.SimpleNamespace(**{name: value for name, value in names.items()
                                        if value is not None})

    def raising(_tools_dir):
        raise ValueError("stand-in leg bound fault")

    for name in _CLOSURE_WORST_CASE_NAMES:
        missing = _closure_worst_cases(stand_in(**{name: None}), tools_dir, bounds)
        got.append(("missing", name, missing[0], name in "".join(missing[1])))
        want.append(("missing", name, {}, True))
    for label, module in (("wrong type", stand_in(_VECTOR_ALLOWANCE_S="350")),
                          ("leg bounds raise", stand_in(_leg_bounds=raising))):
        faulted = _closure_worst_cases(module, tools_dir)
        got.append((label, faulted[0], len(faulted[1])))
        want.append((label, {}, 1))
    with patch.dict(sys.modules, {"check_opf_standalone_closure": None}):
        blocked = _closure_member_figures(tools_dir, bounds)
    got.append(("import blocked", blocked[0], blocked[1], len(blocked[2])))
    want.append(("import blocked", None, {}, 1))
    return got, want


_MEMBER_TIMEOUT_EXPECTED = [
    ("bound-kill", "str", None, "timed-out", True, ""),
    ("exit-1", "int", 1, "definite", True, ""),
    ("signal", "int", -signal.SIGKILL, "definite", True, ""),
    ("exit-2", "int", 2, "definite", True, ""),
    ("oserror", "str", None, "definite", True, ""),
    ("clean", "int", 0, "clean", True, ""),
    ("bound-kill-unrecorded", [("tools/vector_member.py", "--self-test")], ()),
    ("findings-printed-first", 1, True, True, ["vector_hooked", "vector_killed", "vector_other"],
     [True, True], ""),
]


def _member_timeout_vectors(base):
    """config/member-timeout-vectors, under the engine's exit and stream rules. Through the real
    launch path (_run_config_member, each case against a private record and report): only a run
    still going at its bound becomes a timeout message, recorded, and _registered_offenders
    attributes a lane holding only it to that timeout; a member's own exit 1, signal status and
    exit 2 (the member's own exit, never the suite's cannot-evaluate) and a launch error stay
    member evidence, a definite offender, recorded nowhere; a clean exit is clean; nothing
    reaches stderr. findings-printed-first: _verdict over a collected definite finding and a lane
    holding a member that only timed out, one that timed out after leaving evidence (definite:
    its evidence was observed), one that failed, one that ran a hook under exit 0 and a clean one
    exits 1, its stdout leading with the definite findings, which name exactly the three definite
    members, and only then listing both timeout messages under "also cannot evaluate"; stderr
    stays empty. bound-kill-unrecorded pins the recording boundary's OTHER side: the same timeout
    message left out of the record is a definite offender with no attribution (never folded into
    cannot-evaluate), so dropping the recording turns a bound kill red here instead of silently
    reclassifying it. These are regression pins over the engine's long-standing bound-kill path,
    the same recording rule the lifecycle probes feed (their own vectors run in the system-config
    lane). A case other than bound-kill that never finished inside its bound is recorded
    (host load, no verdict either way) and attributed (_partial_timeout_cause)."""
    import contextlib
    import io
    from unittest.mock import patch

    fixture = base / "member-timeout-vectors"
    fixture.mkdir()
    member = fixture / "member.py"
    member.write_text(
        "import os, signal, sys, time\n"
        "if sys.argv[1] == 'sleep':\n"
        "    time.sleep(600)\n"
        "if sys.argv[1] == 'signal':\n"
        "    os.kill(os.getpid(), signal.SIGKILL)\n"
        "sys.exit(int(sys.argv[1]))\n", encoding="utf-8")

    def refuse(*args, **kwargs):
        raise OSError(5, "injected launch refusal")

    observed = []
    for label, mode, bound in (("bound-kill", "sleep", 3), ("exit-1", "1", 120),
                               ("signal", "signal", 120), ("exit-2", "2", 120),
                               ("oserror", "0", 120), ("clean", "0", 120)):
        argv, recorded = (str(member), mode), []
        with contextlib.ExitStack() as stack:
            leaked = stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
            if label == "oserror":
                stack.enter_context(patch.object(subprocess, "Popen", refuse))
            rc = _run_config_member(argv, dict(os.environ), bound=bound,
                                    cannot_evaluate=recorded, report=io.StringIO())
        if label != "bound-kill" and _is_timeout(rc):
            CANNOT_EVALUATE.append(rc)
            observed.append(rc)
            continue
        offenders, cause = _registered_offenders({argv: (rc, b"", b"", b"")}, recorded)
        observed.append((label, type(rc).__name__, rc if type(rc) is int else None,
                         "timed-out" if cause else "definite" if offenders else "clean",
                         recorded == ([rc] if label == "bound-kill" else []), leaked.getvalue()))

    timeout = "TIMEOUT: tools/vector_member.py --self-test reached its 1 s bound (cannot evaluate)"
    killed = "TIMEOUT: tools/vector_killed.py --self-test reached its 1 s bound (cannot evaluate)"
    # The recording boundary's other side: the SAME timeout message, left
    # unrecorded, is a definite offender with no attribution.
    offenders, cause = _registered_offenders(
        {("tools/vector_member.py", "--self-test"): (timeout, b"", b"", b"")}, [])
    observed.append(("bound-kill-unrecorded", offenders, cause))
    lane = dict([
        (("tools/vector_member.py", "--self-test"), (timeout, b"", b"", b"")),
        (("tools/vector_killed.py", "--self-test"),
         (killed, b"killed-hook\n", b"killed-fsmonitor\n", b"killed-home\n")),
        (("tools/vector_other.py", "--self-test"), (1, b"", b"", b"home\n")),
        (("tools/vector_hooked.py", "--self-test"), (0, b"hook-ran\n", b"fsmonitor-ran\n", b"")),
        (("tools/vector_clean.py", "--self-test"), (0, b"", b"", b""))])
    # The lane's finding as check() records it (the id, got, want), attributed only when
    # _registered_offenders returns a cause; this vector's ids never enter the suite's record.
    offenders, cause = _registered_offenders(lane, [timeout, killed])
    finding = "vector/registered-lane: got {!r}, want []".format(offenders)
    failures = ["vector/collected-finding: got 1, want 0", finding]
    with contextlib.redirect_stdout(io.StringIO()) as out, \
            contextlib.redirect_stderr(io.StringIO()) as leaked:
        code = _verdict(failures, [timeout, killed], {finding: cause} if cause else {})
    head, also, tail = out.getvalue().partition("  also cannot evaluate")
    printed = "".join(line for line in head.split("\n") if "vector/registered-lane" in line)
    observed.append(("findings-printed-first", code, head.startswith("SELF-TEST FAIL:\n"),
                     "vector/collected-finding" in head,
                     [name for name in ("vector_clean", "vector_hooked", "vector_killed",
                                        "vector_member", "vector_other") if name in printed],
                     [bool(also) and entry in tail for entry in (timeout, killed)],
                     leaked.getvalue()))
    check("config/member-timeout-vectors", observed, _MEMBER_TIMEOUT_EXPECTED,
          _partial_timeout_cause(observed, _MEMBER_TIMEOUT_EXPECTED))


def _manifest_setup_failures(base):
    """A failed add or commit must raise even when the earlier init succeeded."""
    import gen_manifest

    original = gen_manifest._git
    try:
        for check_id, operation in (
                ("setup/gen-manifest-add-checked", "add"),
                ("setup/gen-manifest-commit-checked", "commit"),
        ):
            def fake_git(root, *args):
                return subprocess.CompletedProcess(args, int(args[0] == operation))
            gen_manifest._git = fake_git
            try:
                gen_manifest._build_fixture(base / ("failed-" + operation))
            except subprocess.CalledProcessError:
                refused = True
            else:
                refused = False
            check(check_id, refused, True)
    finally:
        gen_manifest._git = original


def _manifest_extra_setup_failures():
    """Execute each standalone setup expression with a failing git result.
    These are the eight stale/binok/marker calls outside _build_fixture; parsing
    the actual expressions catches removal of their check_returncode calls.
    This bounded probe does not simulate the rest of the generator's self-test.
    """
    tree = _optlevel.parse((ROOT / "tools" / "gen_manifest.py").read_text(encoding="utf-8"))
    owners = [n for n in tree.body if isinstance(n, ast.FunctionDef)
              and n.name == "_self_test_main_isolated"]
    for check_id, fixture, operation in (
            ("setup/gen-manifest-stale-add", "stale", "add"),
            ("setup/gen-manifest-stale-commit", "stale", "commit"),
            ("setup/gen-manifest-binok-init", "binok", "init"),
            ("setup/gen-manifest-binok-add", "binok", "add"),
            ("setup/gen-manifest-binok-commit", "binok", "commit"),
            ("setup/gen-manifest-marker-init", "marker", "init"),
            ("setup/gen-manifest-marker-add", "marker", "add"),
            ("setup/gen-manifest-marker-commit", "marker", "commit"),
    ):
        expressions = [n for owner in owners for n in ast.walk(owner)
                       if isinstance(n, ast.Expr) and any(
                           isinstance(call, ast.Call) and _call_name(call) == "_git"
                           and len(call.args) >= 2 and isinstance(call.args[0], ast.Name)
                           and call.args[0].id == fixture
                           and isinstance(call.args[1], ast.Constant)
                           and call.args[1].value == operation for call in ast.walk(n))]
        refused = False
        if len(expressions) == 1:
            def failed_git(*args):
                return subprocess.CompletedProcess(args, 1)
            try:
                exec(compile(ast.Module(body=expressions, type_ignores=[]),
                             "<fixture-setup-probe>", "exec", optimize=0),
                     {"_git": failed_git, fixture: Path("/unused-fixture")})
            except subprocess.CalledProcessError:
                refused = True
        check(check_id, refused, True)


def _opf_lifecycle_graph_checks():
    """Mutation D uses a synthetic route mirroring the retired two-level wrapper shape (the fixture
    above); rename cases guard discovery."""
    import copy
    names = denial = None
    expected_names = "derivable lifecycle graph"
    expected_denial = "named wrapper bypass"
    try:
        tree = _optlevel.parse(_LIFECYCLE_GRAPH_FIXTURE)
        module = "lifecycle_fixture"
        entry = "self_test"
        delegates = _opf_lifecycle_delegates({module: tree})
        delegate = delegates[module, entry][1]
        route_name = delegates[module, "_self_test_main"][1]
        renamed = copy.deepcopy(tree)
        for node in ast.walk(renamed):
            if isinstance(node, ast.FunctionDef) and node.name == delegate:
                node.name = "body_without_a_suffix"
            elif isinstance(node, ast.Name) and node.id == delegate:
                node.id = "body_without_a_suffix"
        renamed.body.append(_optlevel.parse("def unrelated_isolated(): pass").body[0])
        expected_names = dict(delegates)
        expected_names[module, entry] = (module, "body_without_a_suffix")
        names = _opf_lifecycle_delegates({module: renamed})

        mutant = copy.deepcopy(tree)
        route = next(node for node in mutant.body
                     if isinstance(node, ast.FunctionDef) and node.name == route_name)
        calls = [node for node in ast.walk(route) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == entry]
        if len(calls) != 1:
            raise ValueError("cannot uniquely mutate the fixture wrapper route")
        calls[0].func.id = delegate
        expected_denial = "lifecycle bypass: {}.{} -> {}.{}".format(
            module, route.name, module, delegate)
        try:
            _opf_lifecycle_delegates({module: mutant})
        except ValueError as exc:
            denial = str(exc)
    except (OSError, SyntaxError, ValueError, KeyError, StopIteration) as exc:
        names = denial = str(exc)
    check("env/opf-lifecycle-names-independent", names, expected_names)
    check("env/opf-lifecycle-bypass-denied", denial, expected_denial)


def _lifecycle_scope_checks():
    """The lifecycle form of the scope check over synthetic entry points, one check per row of
    (check id, the source of a def that delegates to iso(), the expected result, the member file
    name the closed table is read for); the rows are written out in the loop so the execution
    gate's static layer reads every id. The function is entry() in fixture.py except where a case
    needs another entry point's listed statements to reach the branch it tests. The first two are
    accepted: the conforming shape the others are built from, and the isolated main's call on the
    entry point's own parameters and a constant. They are positive controls: they fail if the
    check refuses a conforming entry point, not if one of its refusals is removed, which only the
    refusal rows show. Each other shape is refused, and the refusal
    names what was refused. They cover an early return or raise, try statements with an except
    handler, a finally body or an else body, an os.environb write, an aliased from-import,
    environment access through getattr, a scrub, a path-setup variant, another entry point's
    listed statement and an aliased lifecycle before the with; a missing lifecycle import; a bare
    lifecycle call; an unreachable isolated main; a second context; a statement after the with;
    an except handler or an unlisted finally statement on the try holding the with; a statement
    after the with inside the try holding it; a lifecycle call that is an attribute or takes an
    argument or a keyword; a with binding that is not a plain name; a call, a launch, a keyword
    or another name passed to the isolated main; a decorator; a non-constant default, positional
    or keyword-only; an annotation; and a type parameter."""
    head = "def entry():\n    from _git_fixture_env import fixture_git_lifecycle\n"
    tail = "    with fixture_git_lifecycle():\n        return iso()\n"
    held = "    try:\n        with fixture_git_lifecycle():\n            return iso()\n"
    where = "the fixture_git_lifecycle() with"
    imported = "    from _git_fixture_env import fixture_git_lifecycle\n"
    plain = "fixture.py"

    def before(kind, statement):
        return "entry(): {} ({!r}) precedes {} and is not on the lifecycle allowlist".format(
            kind, statement, where)

    def argument(shown):
        return ("entry(): {} passes {!r} to iso(); each argument may only be a parameter of "
                "entry() or a constant".format(where, shown))
    for check_id, source, want, member in (
        # Positive controls: these two guard against over-refusal, not against a removed refusal.
        ("scope/lifecycle-conforming-accepted", head + tail, True, plain),
        ("scope/lifecycle-parameter-arguments-accepted",
         "def entry(flag, *rest, mode=None, **options):\n" + imported
         + "    with fixture_git_lifecycle():\n        return iso(flag, 0, rest, mode=mode)\n",
         True, plain),
        ("scope/lifecycle-refuses-early-return", head + "    return 0\n" + tail,
         before("a return statement", "return 0"), plain),
        ("scope/lifecycle-refuses-raise", head + "    raise SystemExit(0)\n" + tail,
         before("a raise statement", "raise SystemExit(0)"), plain),
        ("scope/lifecycle-refuses-try-except",
         head + "    try:\n        pass\n    except OSError:\n        scrub_git_environment()\n"
         + tail, before("a try statement with an except handler", "try:"), plain),
        ("scope/lifecycle-refuses-try-finally",
         head + "    try:\n        pass\n    finally:\n        os.environ['HOME'] = '/x'\n" + tail,
         before("a try statement with a finally body", "try:"), plain),
        ("scope/lifecycle-refuses-try-else",
         head + "    try:\n        pass\n    except OSError:\n        pass\n    else:\n"
         "        subprocess.run(['true'])\n" + tail,
         before("a try statement with an except handler and an else body", "try:"), plain),
        ("scope/lifecycle-refuses-environb", head + "    os.environb[b'HOME'] = b'/x'\n" + tail,
         before("an assignment", "os.environb[b'HOME'] = b'/x'"), plain),
        ("scope/lifecycle-refuses-from-import-alias",
         head + "    from os import environ as E\n    E['HOME'] = '/x'\n" + tail,
         before("an import", "from os import environ as E"), plain),
        ("scope/lifecycle-refuses-getattr",
         head + "    getattr(os, 'env' + 'iron')['HOME'] = '/x'\n" + tail,
         before("an assignment", "getattr(os, 'env' + 'iron')['HOME'] = '/x'"), plain),
        ("scope/lifecycle-refuses-scrub-first", head + "    scrub_git_environment()\n" + tail,
         before("an expression statement", "scrub_git_environment()"), plain),
        ("scope/lifecycle-refuses-path-setup-variant",
         head + "    sys.path.insert(0, os.environ['HOME'])\n" + tail,
         before("an expression statement", "sys.path.insert(0, os.environ['HOME'])"), plain),
        ("scope/lifecycle-refuses-other-entry-statement", head + "    saved_git = _GIT\n" + tail,
         before("an assignment", "saved_git = _GIT"), plain),
        ("scope/lifecycle-refuses-lifecycle-alias",
         "def entry():\n    from contextlib import nullcontext as fixture_git_lifecycle\n" + tail,
         before("an import", "from contextlib import nullcontext as fixture_git_lifecycle"),
         plain),
        ("scope/lifecycle-refuses-missing-import", "def entry():\n" + tail,
         "entry(): no 'from _git_fixture_env import fixture_git_lifecycle' precedes {}, so the "
         "name it enters is not shown to be the lifecycle".format(where), plain),
        ("scope/lifecycle-refuses-bare-call",
         head + "    fixture_git_lifecycle()\n    return iso()\n",
         "entry(): no top-level with fixture_git_lifecycle()", plain),
        ("scope/lifecycle-refuses-unreachable-main",
         head + "    with fixture_git_lifecycle():\n        return 0\n        return iso()\n",
         "entry(): a return statement ('return 0') precedes the iso() call in {} and is not on "
         "the lifecycle allowlist".format(where), plain),
        ("scope/lifecycle-refuses-isolated-named-twice",
         head + "    with fixture_git_lifecycle():\n        return iso(lambda: iso())\n",
         "entry(): iso is named 2 times; only the return in {} may name it".format(where), plain),
        ("scope/lifecycle-refuses-second-context",
         head + "    with fixture_git_lifecycle(), open(os.devnull):\n        return iso()\n",
         "entry(): {} enters 2 contexts; it may enter only the lifecycle".format(where), plain),
        ("scope/lifecycle-refuses-statement-after", head + tail + "    scrub_git_environment()\n",
         "entry(): an expression statement ('scrub_git_environment()') follows {}".format(where),
         plain),
        ("scope/lifecycle-refuses-holder-except",
         head + held + "    except Exception:\n        return 0\n",
         "entry(): the try holding {} has an except handler".format(where), plain),
        ("scope/lifecycle-refuses-holder-finally",
         head + held + "    finally:\n        scrub_git_environment()\n",
         "entry(): an expression statement ('scrub_git_environment()') in the finally body of "
         "the try holding {} is not on the lifecycle allowlist".format(where), plain),
        # _qa_adapter._self_test's listed finally statement, so the case reaches the check for a
        # statement after the with inside the try that holds it.
        ("scope/lifecycle-refuses-statement-after-in-try",
         "def _self_test():\n" + imported + held + "        scrub_git_environment()\n"
         "    finally:\n        _GIT = saved_git\n",
         "_self_test(): an expression statement ('scrub_git_environment()') follows {} in its "
         "try body".format(where), "_qa_adapter.py"),
        ("scope/lifecycle-refuses-lifecycle-attribute",
         head + "    with _git_fixture_env.fixture_git_lifecycle():\n        return iso()\n",
         "entry(): {} enters '_git_fixture_env.fixture_git_lifecycle()', not a plain "
         "fixture_git_lifecycle() call".format(where), plain),
        ("scope/lifecycle-refuses-lifecycle-argument",
         head + "    with fixture_git_lifecycle(scrub_git_environment()):\n        return iso()\n",
         "entry(): {} enters 'fixture_git_lifecycle(scrub_git_environment())', not a plain "
         "fixture_git_lifecycle() call".format(where), plain),
        ("scope/lifecycle-refuses-lifecycle-keyword",
         head + "    with fixture_git_lifecycle(env=os.environ.copy()):\n        return iso()\n",
         "entry(): {} enters 'fixture_git_lifecycle(env=os.environ.copy())', not a plain "
         "fixture_git_lifecycle() call".format(where), plain),
        ("scope/lifecycle-refuses-binding-target",
         head + "    with fixture_git_lifecycle() as os.environ['GIT_DIR']:\n"
         "        return iso()\n",
         "entry(): {} binds \"os.environ['GIT_DIR']\", not a plain name".format(where), plain),
        ("scope/lifecycle-refuses-call-argument",
         head + "    with fixture_git_lifecycle():\n"
         "        return iso(os.environ.update(GIT_DIR='/x'))\n",
         argument("os.environ.update(GIT_DIR='/x')"), plain),
        ("scope/lifecycle-refuses-launch-argument",
         head + "    with fixture_git_lifecycle():\n"
         "        return iso(subprocess.run(['git', 'gc']))\n",
         argument("subprocess.run(['git', 'gc'])"), plain),
        ("scope/lifecycle-refuses-keyword-argument",
         head + "    with fixture_git_lifecycle():\n"
         "        return iso(flag=scrub_git_environment())\n",
         argument("flag=scrub_git_environment()"), plain),
        ("scope/lifecycle-refuses-free-name-argument",
         head + "    with fixture_git_lifecycle():\n        return iso(os)\n", argument("os"),
         plain),
        ("scope/lifecycle-refuses-decorator", "@env_mutating_wrapper\n" + head + tail,
         "entry(): a decorator ('env_mutating_wrapper') wraps the entry point, which may have "
         "none", plain),
        ("scope/lifecycle-refuses-default-argument",
         "def entry(x=os.environ.setdefault('GIT_DIR', '/x')):\n" + imported + tail,
         "entry(): a default argument (\"os.environ.setdefault('GIT_DIR', '/x')\") is not a "
         "constant", plain),
        ("scope/lifecycle-refuses-keyword-only-default",
         "def entry(*, x=scrub_git_environment()):\n" + imported + tail,
         "entry(): a default argument ('scrub_git_environment()') is not a constant", plain),
        ("scope/lifecycle-refuses-annotation",
         "def entry(x: os.environ.clear() = None):\n" + imported + tail,
         "entry(): an annotation ('os.environ.clear()') is on the entry point's signature, "
         "which may carry none", plain),
        ("scope/lifecycle-refuses-type-parameter",
         "def entry[T: os.environ.clear()]():\n" + imported + tail,
         "entry(): a type parameter ('T: os.environ.clear()') is on the entry point's "
         "signature, which may carry none", plain),
    ):
        owner = ast.parse(source).body[0]
        check(check_id, _lifecycle_scoped_first(owner, owner.name, "iso", member), want)


def _restore_probe_wrapper_checks():
    """The restore probe's wrapper check (tools/_entry_restore_selftest.py) passes the lifecycle's
    own wrapper and refuses each mutant of it for its own reason alone: a wrapper that prints a
    stand-in record, or plants one that does not carry this run's nonce, without running the
    caller's git, exports GIT_DIR, exits before its exec line, runs the caller's git twice or
    overrides a pin. The git-dir mutant that also overrides a pin must be refused for both defects
    and, judged under git-dir's reason and again under pin-override's, must count as refused for
    neither alone. Those two judgements go through the same verdict line as the six mutants, and
    their rows expect the verdict's refusal, compared up to the ": " that starts the problems it
    lists: a verdict line that lets any matching problem count fails both, and one that drops the
    exactly-one-problem rule fails the pin-override one.
    env/restore-probe-lifecycle-wrapper-accepted is a positive control: it fails if the wrapper
    check refuses the lifecycle's own wrapper, not if a refusal is removed, which only the mutant
    rows show. The rows are written out so the execution gate's static layer reads every id;
    env/restore-probe-mutants-covered requires them to name exactly the wrappers and judgements
    the probe reports on, so one added there needs its row here."""
    from _entry_restore_selftest import wrapper_mutant_failures
    found = wrapper_mutant_failures()
    covered = []
    not_alone = ("the wrapper check refused the git-dir-and-pin-override mutant wrapper for other "
                 "than its own reason alone")
    for check_id, name, want in (
        # Positive control: guards against over-refusal, not against a removed refusal.
        ("env/restore-probe-lifecycle-wrapper-accepted", "lifecycle", []),
        ("env/restore-probe-refuses-stdout-record", "stdout-record", []),
        ("env/restore-probe-refuses-stale-nonce", "stale-nonce", []),
        ("env/restore-probe-refuses-git-dir", "git-dir", []),
        ("env/restore-probe-refuses-exit-before-exec", "exit-before-exec", []),
        ("env/restore-probe-refuses-runs-twice", "runs-twice", []),
        ("env/restore-probe-refuses-pin-override", "pin-override", []),
        ("env/restore-probe-mutant-second-defect-refused", "git-dir-and-pin-override", []),
        ("env/restore-probe-second-defect-not-counted-as-git-dir",
         "git-dir-and-pin-override judged as git-dir", [not_alone]),
        ("env/restore-probe-second-defect-not-counted-as-pin-override",
         "git-dir-and-pin-override judged as pin-override", [not_alone]),
    ):
        covered.append(name)
        got = found.get(name, ["no wrapper check result for " + name])
        if want:
            # A refusal is expected: compare it without the problems it lists after ": ".
            got = [report.partition(": ")[0] for report in got]
        check(check_id, got, want)
    check("env/restore-probe-mutants-covered", sorted(covered), sorted(found))


def _restore_probe_argument_checks(base):
    """The restore probe's argument check (tools/_entry_restore_selftest.py) over three synthetic
    tools written under base. In each, entry(flag) enters the lifecycle and returns iso(...): one
    passes flag on, one passes the constant False in its place, as a self_test that drops its
    red_on_revert would, and one passes the constant [{'flag': 1}]. The first, run with flag True,
    with flag False and with flag [{'flag': True}], must be accepted; it is a positive control,
    failing if the probe refuses a conforming entry point, not if the argument check is removed.
    The second, run with flag True, must be refused for the argument it passed and nothing else,
    after the return and after the raise. The third, run with flag [{'flag': True}], must be
    refused the same way: its argument differs only in a type nested in a list and an object (1
    for True), which a comparison of top-level types alone would let through."""
    from _entry_restore_selftest import entry_restore_failures
    source = ("def entry(flag):\n"
              "    from _git_fixture_env import fixture_git_lifecycle\n"
              "    with fixture_git_lifecycle():\n"
              "        return iso({})\n\n\n"
              "def iso(flag):\n"
              "    return 0\n")
    synthetic = base / "restore-probe-arguments"
    synthetic.mkdir()
    forwards = synthetic / "forwards_parameter.py"
    forwards.write_text(source.format("flag"), encoding="utf-8")
    constant = synthetic / "passes_constant.py"
    constant.write_text(source.format("False"), encoding="utf-8")
    nested = synthetic / "passes_nested_int.py"
    nested.write_text(source.format("[{'flag': 1}]"), encoding="utf-8")
    # Positive control: guards against over-refusal, not against a removed argument check.
    check("env/restore-probe-forwarded-argument-accepted",
          entry_restore_failures(forwards, "entry", "iso", args=(True,))
          + entry_restore_failures(forwards, "entry", "iso", args=(False,))
          + entry_restore_failures(forwards, "entry", "iso", args=([{"flag": True}],)), [])
    shown = ("the entry point called its isolated main with arguments [False] and keywords {}, "
             "expected exactly the probe's arguments [True] and no keywords")
    check("env/restore-probe-refuses-constant-argument",
          entry_restore_failures(constant, "entry", "iso", args=(True,)),
          ["passes_constant.py entry(): " + shown,
           "passes_constant.py entry(): around a raising stand-in, " + shown])
    shown = ("the entry point called its isolated main with arguments [[{'flag': 1}]] and "
             "keywords {}, expected exactly the probe's arguments [[{'flag': True}]] and no "
             "keywords")
    check("env/restore-probe-refuses-nested-type-change",
          entry_restore_failures(nested, "entry", "iso", args=([{"flag": True}],)),
          ["passes_nested_int.py entry(): " + shown,
           "passes_nested_int.py entry(): around a raising stand-in, " + shown])


def _trace2_tail_results(base, probe=_trace2_maintenance_children):
    """The maintenance probe's trace2 read over seeded files, with a scripted clock (read after
    every trace read) and a sleep that can complete the final event, so each leg is deterministic.
    The red leg's detached child keeps appending after the commit returned, so a read can see an
    unterminated final event. With a deadline of 1.0: an event completed during the wait is
    parsed when the read that sees it finishes one tick before the deadline, and is a loud
    failure when that read finishes exactly at or one tick past it; a tail still unterminated
    fails loudly at the read whose clock is at or past the deadline, after one more wait when the
    clock after the first read is one tick inside it and with no wait when that clock is exactly
    at or one tick past it. Events are split at LF only, so a raw U+2028, U+2029 or U+0085
    inside a string value stays in its event; a malformed complete event, an event nested too
    deep to parse, a non-object event, an object whose event is missing or not a string, a
    child_start argv that is missing or not a list of strings, an empty file, a missing file and
    a path that cannot be read as a file (a directory, which fails the read even for root) are
    each loud. Returns {check id: (got, want)} in check order and never calls check() itself, so a
    caller can inspect the results without recording them."""
    results = {}
    started = json.dumps({"event": "child_start",
                          "argv": ["git", "maintenance", "run", "--auto"]}).encode("ascii") + b"\n"
    late = json.dumps({"event": "child_start", "argv": ["git", "gc", "--auto"]}).encode("ascii")
    head = started + late[:20]
    parsed = [["git", "maintenance", "run", "--auto"], ["git", "gc", "--auto"]]
    completed_late = "trace2 tail completed only after the 1.0 s bound"

    def probe_trace(name, content, completion, ticks):
        trace = base / name
        if content is not None:
            trace.write_bytes(content)
        ticks, sleeps = list(ticks), []

        def sleep(seconds):
            sleeps.append(seconds)
            if completion is not None:
                trace.write_bytes(completion)
        # A probe that raises instead of returning (a malformed shape it does not handle, or a
        # read loop that outlives the scripted clock) is recorded as the calling check's
        # mismatch, so the remaining legs, checks and lanes still run.
        try:
            got = probe(trace, 1.0, lambda: ticks.pop(0), sleep)
        except Exception as exc:
            got = "raised %s" % (type(exc).__name__,)
        return got, len(sleeps)

    awaited_legs = []
    for name, tick in (("inside", 0.999), ("at", 1.0), ("past", 1.001)):
        awaited_legs.append((name,) + probe_trace(
            "trace2-awaited-" + name + ".jsonl", head, started + late + b"\n",
            (0.0, 0.5, tick, 200.0)))
    results["env/trace2-tail-awaited"] = (
        awaited_legs,
        [("inside", parsed, 1), ("at", completed_late, 1), ("past", completed_late, 1)])
    bound_legs = []
    for name, tick in (("inside", 100.999), ("at", 101.0), ("past", 101.001)):
        got, sleeps = probe_trace("trace2-bound-" + name + ".jsonl", head, None,
                                  (100.0, tick, 200.0, 200.0))
        bound_legs.append((name, isinstance(got, str)
                           and got.startswith("unterminated trace2 event"), sleeps))
    results["env/trace2-tail-bound"] = (
        bound_legs, [("inside", True, 1), ("at", True, 0), ("past", True, 0)])
    got, sleeps = probe_trace("trace2-malformed.jsonl", b'{"event":"child_start",\n' + started,
                              None, (0.0, 0.5))
    results["env/trace2-complete-malformed-loud"] = (
        (isinstance(got, str) and got.startswith("unparseable trace2 event"), sleeps), (True, 0))
    shape_legs = []
    for name, line in (("array", b'["child_start"]\n'),
                       ("argv-string", b'{"event":"child_start","argv":"git maintenance run"}\n'),
                       ("argv-missing", b'{"event":"child_start"}\n'),
                       ("event-missing", b'{"argv":["git","maintenance","run","--auto"]}\n'),
                       ("event-not-string",
                        b'{"event":7,"argv":["git","maintenance","run","--auto"]}\n'),
                       ("deep-nesting", b"[" * 100000 + b"]" * 100000 + b"\n")):
        got, sleeps = probe_trace("trace2-shape-" + name + ".jsonl", started + line, None,
                                  (0.0, 0.5))
        shape_legs.append((name, isinstance(got, str)
                           and got.startswith("unparseable trace2 event"), sleeps))
    results["env/trace2-malformed-shape-loud"] = (
        shape_legs,
        [("array", True, 0), ("argv-string", True, 0), ("argv-missing", True, 0),
         ("event-missing", True, 0), ("event-not-string", True, 0), ("deep-nesting", True, 0)])
    results["env/trace2-empty-loud"] = (
        probe_trace("trace2-empty.jsonl", b"", None, (0.0, 0.5)),
        ("empty trace2 event file: no event recorded", 0))
    (base / "trace2-unreadable-directory.jsonl").mkdir()
    unreadable_legs = []
    for name in ("missing", "directory"):
        got, sleeps = probe_trace("trace2-unreadable-" + name + ".jsonl", None, None, (0.0, 0.5))
        unreadable_legs.append((name, isinstance(got, str)
                                and got.startswith("maintenance probe failed"), sleeps))
    results["env/trace2-unreadable-loud"] = (
        unreadable_legs, [("missing", True, 0), ("directory", True, 0)])
    separated = ["git", "gc", "a\u2028b\u2029c\x85d"]
    results["env/trace2-split-newline-only"] = (
        probe_trace("trace2-separators.jsonl", started + json.dumps(
            {"event": "child_start", "argv": separated}, ensure_ascii=False).encode("utf-8")
            + b"\n", None, (0.0, 0.5)),
        ([["git", "maintenance", "run", "--auto"], separated], 0))
    return results


def _trace2_tail_checks(base):
    """Records each trace2 result through check(). An exception escaping the results helper
    leaves these ids unrecorded, which the execution gate refuses as missing."""
    results = _trace2_tail_results(base)
    for check_id, outcome in (
            ("env/trace2-tail-awaited", results["env/trace2-tail-awaited"]),
            ("env/trace2-tail-bound", results["env/trace2-tail-bound"]),
            ("env/trace2-complete-malformed-loud", results["env/trace2-complete-malformed-loud"]),
            ("env/trace2-malformed-shape-loud", results["env/trace2-malformed-shape-loud"]),
            ("env/trace2-empty-loud", results["env/trace2-empty-loud"]),
            ("env/trace2-unreadable-loud", results["env/trace2-unreadable-loud"]),
            ("env/trace2-split-newline-only", results["env/trace2-split-newline-only"]),
    ):
        check(check_id, *outcome)


def _trace2_probe_raise_checks(base):
    """The trace2 results under a probe that raises on exactly one leg (the argv-string leg of the
    malformed-shape check, which has legs before and after it and checks after it): that leg alone
    must be a mismatch, every other leg of that check and every other check must match, all in
    order, so one raising probe fails only its own check. An exception escaping
    _trace2_tail_results is this check's mismatch, never a pass."""
    def one_leg_raising_probe(trace, *args):
        if trace.name == "trace2-shape-argv-string.jsonl":
            raise RuntimeError("scripted probe failure")
        return _trace2_maintenance_children(trace, *args)
    try:
        results = _trace2_tail_results(base, one_leg_raising_probe)
        got = ([(name, pair[0] == pair[1]) for name, pair in results.items()],
               results["env/trace2-malformed-shape-loud"][0])
    except Exception as exc:
        got = "raised %s" % (type(exc).__name__,)
    check("env/trace2-probe-raise-recorded", got,
          ([(name, name != "env/trace2-malformed-shape-loud") for name in (
              "env/trace2-tail-awaited", "env/trace2-tail-bound",
              "env/trace2-complete-malformed-loud", "env/trace2-malformed-shape-loud",
              "env/trace2-empty-loud", "env/trace2-unreadable-loud",
              "env/trace2-split-newline-only")],
           [("array", True, 0), ("argv-string", False, 0), ("argv-missing", True, 0),
            ("event-missing", True, 0), ("event-not-string", True, 0),
            ("deep-nesting", True, 0)]))


def _fx_git(repo, *args, data=None):
    """One git call in the fixture repository repo, under the fixture environment."""
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=Fixture Author",
                           "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
                           "-c", "init.defaultBranch=main", "-c", "core.attributesFile=/dev/null", *args],
                          input=data, capture_output=True, timeout=120,
                          env=_git_fixture_env.git_fixture_env())


def _fx_repo(base, name, files):
    """A fresh fixture repository base/name whose first commit holds files {path: bytes}."""
    repo = base / name
    repo.mkdir(parents=True)
    for rel, data in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(data)
    for args in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "first")):
        done = _fx_git(repo, *args)
        if done.returncode != 0:
            raise RuntimeError("fixture git {} failed: {!r}".format(args[0], done.stderr[-300:]))
    return repo


def _tar_map(data):
    """{name bytes: (kind, exec bit, link target, body)} of every member of the tar bytes data;
    empty for no data (a refused read), so the row goes red by its id, not by a traceback."""
    import io
    import tarfile
    out = {}
    if not data:
        return out
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:", encoding="utf-8",
                      errors="surrogateescape") as tar:
        for info in tar.getmembers():
            body = tar.extractfile(info).read() if info.isreg() else b""
            kind = "file" if info.isreg() else ("link" if info.issym() else (
                "dir" if info.isdir() else "other"))
            out[os.fsencode(info.name.rstrip("/"))] = (
                kind, bool(info.mode & 0o100) if info.isreg() else None, info.linkname, body)
    return out


def _head_archive_map(repo):
    """_tar_map of the former fixture source, `git archive HEAD` of repo (the control)."""
    done = _fx_git(repo, "archive", "HEAD")
    return _tar_map(done.stdout) if done.returncode == 0 else {}


def _git_dir_state(repo):
    """The index bytes, every object file's name and bytes, and the status listing of repo."""
    objects = {}
    for folder, _dirs, files in os.walk(repo / ".git" / "objects"):
        for filename in files:
            path = Path(folder) / filename
            objects[path.relative_to(repo).as_posix()] = path.read_bytes()
    status = _fx_git(repo, "--no-optional-locks", "status", "--porcelain", "-z")
    return ((repo / ".git" / "index").read_bytes(), objects, status.returncode, status.stdout,
            (repo / ".git" / "index.lock").exists())


def _git_folder_files(repo):
    """{path under repo: bytes} of every file under repo/.git (a link: its target)."""
    out = {}
    for folder, _dirs, files in os.walk(repo / ".git"):
        for filename in files:
            path = Path(folder) / filename
            out[path.relative_to(repo).as_posix()] = (
                os.readlink(path) if path.is_symlink() else path.read_bytes())
    return out


def _index_tree_checks(base):
    """The index-tree fixture source (_git_fixture_env.index_tree_tar), each row on a fresh
    fixture repository. T1 and T2 hold the control too: `git archive HEAD`, the source these
    self-tests read before the index read, lacks the staged change, so the old source fails
    each row."""
    read = _git_fixture_env.index_tree_tar
    env = _git_fixture_env.git_fixture_env
    root = base / "index-tree"
    # T1: a staged new module is in the tar; HEAD's archive lacks it.
    repo = _fx_repo(root, "t1", {"a.txt": b"a\n"})
    (repo / "tools").mkdir()
    (repo / "tools" / "_new.py").write_bytes(b"X = 1\n")
    _fx_git(repo, "add", "--", "tools/_new.py")
    tar, reason = read(repo, env())
    check("index-tree/t1-staged-addition",
          (b"tools/_new.py" in _tar_map(tar or b""), b"tools/_new.py" in _head_archive_map(repo), reason),
          (True, False, None))
    # T2: a staged bad version over a committed good one gives the bad bytes.
    repo = _fx_repo(root, "t2", {"good.txt": b"good\n"})
    (repo / "good.txt").write_bytes(b"bad\n")
    _fx_git(repo, "add", "--", "good.txt")
    tar, reason = read(repo, env())
    check("index-tree/t2-staged-over-committed",
          (_tar_map(tar or b"").get(b"good.txt", (None,) * 4)[3],
           _head_archive_map(repo).get(b"good.txt", (None,) * 4)[3], reason),
          (b"bad\n", b"good\n", None))
    # T3: mode 100755 and a symbolic link are kept.
    repo = _fx_repo(root, "t3", {"a.txt": b"a\n"})
    (repo / "run.sh").write_bytes(b"#!/bin/sh\n")
    (repo / "run.sh").chmod(0o755)
    os.symlink("a.txt", repo / "link")
    _fx_git(repo, "add", "--", "run.sh", "link")
    tar, reason = read(repo, env())
    got = _tar_map(tar or b"")
    check("index-tree/t3-exec-and-symlink",
          (got.get(b"run.sh", (None,) * 4)[:2], got.get(b"link", (None,) * 4)[:3], reason),
          (("file", True), ("link", None, "a.txt"), None))
    # T4: an unmerged index (stages 1 to 3 of one path) is refused, naming the path.
    repo = _fx_repo(root, "t4", {"a.txt": b"a\n"})
    oids = [_fx_git(repo, "hash-object", "-w", "--stdin", data=text).stdout.strip().decode("ascii")
            for text in (b"base\n", b"ours\n", b"theirs\n")]
    info = "".join("100644 {} {}\tc.txt\n".format(oid, stage) for stage, oid in zip((1, 2, 3), oids))
    _fx_git(repo, "update-index", "--index-info", data=info.encode("ascii"))
    tar, reason = read(repo, env())
    check("index-tree/t4-unmerged-refused",
          (tar, "'c.txt'" in (reason or ""), "unmerged" in (reason or "")), (None, True, True))
    # T5: a directory that is not a repository is refused.
    plain = root / "t5" / "plain"
    plain.mkdir(parents=True)
    tar, reason = read(plain, env(GIT_CEILING_DIRECTORIES=str(plain.parent)))
    check("index-tree/t5-not-a-repository", (tar, bool(reason)), (None, True))
    # T6: on a clean commit the tar holds the names, kinds, exec bits, links and bytes of
    # `git archive HEAD` (attributes file pinned to /dev/null, as at the real sites).
    repo = _fx_repo(root, "t6", {"a.txt": b"a\n", "d/e.txt": b"e\n", "run.sh": b"#!/bin/sh\n"})
    (repo / "run.sh").chmod(0o755)
    os.symlink("a.txt", repo / "link")
    _fx_git(repo, "add", "-A")
    _fx_git(repo, "commit", "-q", "-m", "second")
    tar, reason = read(repo, env())
    check("index-tree/t6-clean-commit-equals-archive",
          (_tar_map(tar or b"") == _head_archive_map(repo), bool(_head_archive_map(repo)), reason),
          (True, True, None))
    # T7: an unstaged edit and an untracked file are not in the tar.
    repo = _fx_repo(root, "t7", {"a.txt": b"committed\n"})
    (repo / "a.txt").write_bytes(b"unstaged\n")
    (repo / "untracked.txt").write_bytes(b"u\n")
    tar, reason = read(repo, env())
    got = _tar_map(tar or b"")
    check("index-tree/t7-unstaged-and-untracked-absent",
          (got.get(b"a.txt", (None,) * 4)[3], b"untracked.txt" in got, reason),
          (b"committed\n", False, None))
    # T8: the read leaves the index file, the object store and git status as they were.
    repo = _fx_repo(root, "t8", {"a.txt": b"a\n"})
    (repo / "b.txt").write_bytes(b"b\n")
    _fx_git(repo, "add", "--", "b.txt")
    (repo / "a.txt").write_bytes(b"edited\n")
    before = _git_dir_state(repo)
    tar, reason = read(repo, env())
    check("index-tree/t8-repository-unchanged",
          (tar is not None, _git_dir_state(repo) == before, before[4]), (True, True, False))
    # T9: names holding a blank, a newline and a byte outside ASCII (not UTF-8) are kept.
    names = (b"with blank.txt", b"new\nline.txt", b"caf\xe9.txt")
    repo = _fx_repo(root, "t9", {"a.txt": b"a\n"})
    for name in names:
        (repo / os.fsdecode(name)).write_bytes(name + b"\n")
    _fx_git(repo, "add", "-A")
    tar, reason = read(repo, env())
    got = _tar_map(tar or b"")
    check("index-tree/t9-unusual-names",
          ([got.get(name, (None,) * 4)[3] for name in names], reason),
          ([name + b"\n" for name in names], None))
    # T10: a missing object is refused, naming the path.
    repo = _fx_repo(root, "t10", {"a.txt": b"a\n"})
    (repo / "gone.txt").write_bytes(b"gone soon\n")
    _fx_git(repo, "add", "--", "gone.txt")
    oid = _fx_git(repo, "rev-parse", ":gone.txt").stdout.strip().decode("ascii")
    (repo / ".git" / "objects" / oid[:2] / oid[2:]).unlink()
    tar, reason = read(repo, env())
    check("index-tree/t10-missing-object-refused",
          (tar, "is missing from" in (reason or ""), "'gone.txt'" in (reason or "")), (None, True, True))
    # An entry added with intent only (git add -N) is refused, naming the path.
    repo = _fx_repo(root, "ita", {"a.txt": b"a\n"})
    (repo / "later.txt").write_bytes(b"later\n")
    _fx_git(repo, "add", "-N", "--", "later.txt")
    tar, reason = read(repo, env())
    check("index-tree/intent-to-add-refused",
          (tar, "intent only" in (reason or ""), "'later.txt'" in (reason or "")), (None, True, True))
    # The same entry is refused when git diff-files cannot see it: its file deleted, or the
    # entry marked assume-unchanged or skip-worktree. A commit would hold no such path.
    for row_id, hide in (("index-tree/intent-deleted-refused", None),
                         ("index-tree/intent-assume-unchanged-refused", "--assume-unchanged"),
                         ("index-tree/intent-skip-worktree-refused", "--skip-worktree")):
        repo = _fx_repo(root, row_id[len("index-tree/"):], {"a.txt": b"a\n"})
        (repo / "later.txt").write_bytes(b"later\n")
        _fx_git(repo, "add", "-N", "--", "later.txt")
        if hide is None:
            (repo / "later.txt").unlink()
        else:
            _fx_git(repo, "update-index", hide, "--", "later.txt")
        tar, reason = read(repo, env())
        check(row_id,
              (tar, "intent only" in (reason or ""), "'later.txt'" in (reason or "")), (None, True, True))
    # An empty file that is really staged is kept, as an empty regular file.
    repo = _fx_repo(root, "empty-file", {"a.txt": b"a\n"})
    (repo / "empty.txt").write_bytes(b"")
    _fx_git(repo, "add", "--", "empty.txt")
    tar, reason = read(repo, env())
    check("index-tree/empty-file-staged-kept",
          (reason, _tar_map(tar or b"").get(b"empty.txt")), (None, ("file", False, "", b"")))
    # An entry naming an object of another kind (a tree) is refused, naming the path.
    repo = _fx_repo(root, "wrong-kind", {"a.txt": b"a\n"})
    tree_id = _fx_git(repo, "write-tree").stdout.strip().decode("ascii")
    _fx_git(repo, "update-index", "--add", "--cacheinfo", "100644,{},wrong.txt".format(tree_id))
    tar, reason = read(repo, env())
    check("index-tree/wrong-kind-refused",
          (tar, "not its blob" in (reason or ""), "'wrong.txt'" in (reason or "")), (None, True, True))
    # An object whose stored bytes do not hash to its id is refused, naming the path.
    import hashlib
    import zlib
    repo = _fx_repo(root, "hash-mismatch", {"a.txt": b"a\n"})
    claimed = hashlib.sha1(b"blob 5\0fake\n").hexdigest()
    (repo / ".git" / "objects" / claimed[:2]).mkdir(exist_ok=True)
    (repo / ".git" / "objects" / claimed[:2] / claimed[2:]).write_bytes(zlib.compress(b"blob 5\0real\n"))
    _fx_git(repo, "update-index", "--add", "--cacheinfo", "100644,{},bad.txt".format(claimed))
    tar, reason = read(repo, env())
    check("index-tree/hash-mismatch-refused",
          (tar, "does not hash to its id" in (reason or ""), "'bad.txt'" in (reason or "")),
          (None, True, True))
    # A clean filter set in the repository's own configuration does not run: the read takes
    # no working file. The control, git diff-files on the same racily clean file, runs it.
    repo = _fx_repo(root, "clean-filter", {"a.txt": b"a\n"})
    _fx_git(repo, "config", "filter.mark.clean", "touch .git/filter-ran; cat")
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "attributes").write_bytes(b"* filter=mark\n")
    (repo / "f.txt").write_bytes(b"f\n")
    _fx_git(repo, "add", "--", "f.txt")
    ran = repo / ".git" / "filter-ran"
    if ran.exists():
        ran.unlink()
    # Racily clean: the index file is no newer than f.txt, so a read of the working file must
    # hash it again (through the filter); its stat data is left as git recorded it.
    stamp = (repo / "f.txt").stat()
    os.utime(repo / ".git" / "index", ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    tar, reason = read(repo, env())
    after_read = ran.exists()
    _fx_git(repo, "diff-files", "--name-only")
    check("index-tree/clean-filter-not-run",
          (tar is not None, reason, after_read, ran.exists()), (True, None, False, True))
    # An empty index is refused.
    empty = root / "empty"
    empty.mkdir(parents=True)
    _fx_git(empty, "init", "-q")
    tar, reason = read(empty, env())
    check("index-tree/empty-index-refused", (tar, "holds no entry" in (reason or "")), (None, True))
    # A sparse index (a folder outside the cone kept as one entry of mode 040000) is refused,
    # naming the folder, and no file under .git changes: on a clean checkout and with a staged
    # change. The first item is False, and the row red, where git cannot make a sparse index.
    for row_id, staged in (("index-tree/sparse-index-clean-refused", False),
                           ("index-tree/sparse-index-staged-refused", True)):
        repo = _fx_repo(root, row_id[len("index-tree/"):],
                        {"a.txt": b"a\n", "sub/b.txt": b"b\n", "other/c.txt": b"c\n",
                         "other/deep/d.txt": b"d\n"})
        made = _fx_git(repo, "sparse-checkout", "set", "--cone", "--sparse-index", "sub")
        if staged:
            (repo / "sub" / "b.txt").write_bytes(b"b2\n")
            _fx_git(repo, "add", "--", "sub/b.txt")
        listing = _fx_git(repo, "ls-files", "--sparse", "--stage", "-z").stdout
        before = _git_folder_files(repo)
        tar, reason = read(repo, env())
        check(row_id,
              (made.returncode == 0 and b"040000 " in listing, tar is None,
               "is a sparse index" in (reason or ""), "'other/'" in (reason or ""),
               _git_folder_files(repo) == before),
              (True, True, True, True, True))
    # A git error text longer than the kept part keeps its opening words (dubious ownership)
    # and marks the cut, under a path of several hundred characters.
    repo = _fx_repo(root / ("p" * 120) / ("q" * 120) / ("r" * 120), "long-path", {"a.txt": b"a\n"})
    tar, reason = read(repo, env(GIT_TEST_ASSUME_DIFFERENT_OWNER="1"))
    check("index-tree/long-path-error-head-kept",
          (tar is None, "dubious ownership" in (reason or ""), "characters left out" in (reason or "")),
          (True, True, True))
    # A path the diff-index answer names that the index listing lacks (an index changed
    # between the two reads, say) is refused, naming it. The answer gains one path here where
    # the helper hands each finished git call to its own exit check, before it reads the answer.
    from unittest import mock
    exit_check = _git_fixture_env._index_tree_failure

    def ghost_answer(folder, name, done):
        if name == "diff-index" and done.returncode == 0:
            done.stdout += b"ghost.txt\0"
        return exit_check(folder, name, done)

    repo = _fx_repo(root, "listed-not-indexed", {"a.txt": b"a\n"})
    with mock.patch.object(_git_fixture_env, "_index_tree_failure", ghost_answer):
        tar, reason = read(repo, env())
    check("index-tree/listed-path-not-indexed-refused",
          (tar is None, "which the index listing lacks" in (reason or ""), "'ghost.txt'" in (reason or "")),
          (True, True, True))
    # A checkout that is a subfolder of a larger repository is read as that folder alone, its
    # files named from it: on a clean commit as `git archive HEAD` run there, then with a
    # staged addition.
    repo = _fx_repo(root, "subfolder",
                    {"top.txt": b"top\n", "pack/a.txt": b"a\n", "pack/d/e.txt": b"e\n"})
    clean, clean_reason = read(repo / "pack", env())
    same = _tar_map(clean) == _head_archive_map(repo / "pack")
    (repo / "pack" / "new.txt").write_bytes(b"new\n")
    _fx_git(repo, "add", "--", "pack/new.txt")
    tar, reason = read(repo / "pack", env())
    check("index-tree/subfolder-checkout-read",
          (clean_reason, same, reason, sorted(_tar_map(tar))),
          (None, True, None, [b"a.txt", b"d", b"d/e.txt", b"new.txt"]))
    # A gitlink (mode 160000, a submodule's commit) is kept as an empty folder, as
    # `git archive HEAD` makes it, though the commit it names is not in the repository.
    repo = _fx_repo(root, "gitlink", {"a.txt": b"a\n"})
    _fx_git(repo, "update-index", "--add", "--cacheinfo", "160000,{},module".format("1" * 40))
    _fx_git(repo, "commit", "-q", "-m", "second")
    tar, reason = read(repo, env())
    got = _tar_map(tar)
    check("index-tree/gitlink-empty-folder",
          (reason, got.get(b"module"), got == _head_archive_map(repo)),
          (None, ("dir", None, "", b""), True))
    # The folder of that submodule, which is not checked out, holds the gitlink entry alone: it
    # is refused in those words, not as an entry added with intent only.
    (repo / "module").mkdir(exist_ok=True)
    tar, reason = read(repo / "module", env())
    check("index-tree/submodule-folder-refused",
          (tar, "a submodule that is not checked out" in (reason or "")), (None, True))
    # A replace ref is not followed: the tar holds the bytes the index names. The control, a
    # plain git cat-file of the same object, gives the bytes of its replacement.
    repo = _fx_repo(root, "replace-ref", {"a.txt": b"a\n"})
    oid = _fx_git(repo, "rev-parse", ":a.txt").stdout.strip().decode("ascii")
    other = _fx_git(repo, "hash-object", "-w", "--stdin", data=b"replaced\n").stdout.strip().decode("ascii")
    _fx_git(repo, "replace", oid, other)
    tar, reason = read(repo, env())
    check("index-tree/replace-ref-not-followed",
          (reason, _tar_map(tar).get(b"a.txt", (None,) * 4)[3], _fx_git(repo, "cat-file", "blob", oid).stdout),
          (None, b"a\n", b"replaced\n"))


def _index_tree_answer_checks():
    """index_tree_tar over faked git answers, for guards that no repository of _index_tree_checks
    reaches and for the exit check of each read on a whole answer. subprocess.run is replaced for
    the call, so no git starts. The unchanged answers are
    those of an index holding a.txt alone, and each row first shows that they give a tar, so a
    refusal comes from the one answer or exit status a leg changes. An exception that leaves the
    helper is recorded as that leg's result, never raised."""
    import hashlib
    from unittest import mock

    oid = hashlib.sha1(b"blob 2\0a\n").hexdigest().encode("ascii")
    good = {"ls-files": b"100644 " + oid + b" 0\ta.txt\0",
            "hash-object": hashlib.sha1(b"tree 0\0").hexdigest().encode("ascii") + b"\n",
            "diff-index": b"a.txt\0",
            "cat-file": oid + b" blob 2\na\n\n"}

    def answered(changed, words, failing=None):
        # (a tar was built, words when the reason holds them, else the whole reason); the read
        # named failing ends with exit 128, every other one with exit 0.
        answers = dict(good, **changed)

        def run(argv, **_options):
            called = next(name for name in good if name in argv)
            answer = answers[called]
            if isinstance(answer, Exception):
                raise answer
            return subprocess.CompletedProcess(argv, 128 if called == failing else 0, answer, b"")

        with mock.patch.object(subprocess, "run", run):
            try:
                tar, reason = _git_fixture_env.index_tree_tar("checkout", {})
            except Exception as exc:
                tar, reason = None, "raised {}".format(type(exc).__name__)
        return tar is not None, words if words in (reason or "") else reason

    # A git call that cannot be run or outlasts its bound, at each of the four reads.
    got, want = [answered({}, "no refusal")], [(True, None)]
    for name in good:
        for error, words in (
                (OSError("no such program"), " could not be run (operating system error)"),
                (subprocess.TimeoutExpired("git", 1), " did not complete within")):
            shown = "git " + ("cat-file --batch" if name == "cat-file" else name) + " in checkout" + words
            got.append(answered({name: error}, shown))
            want.append((False, shown))
    check("index-tree/answer-call-raises-refused", got, want)
    # A git call that ends with a failing exit though its answer is whole, at each of the four
    # reads: refused in the words of that read's exit check.
    got, want = [answered({}, "no refusal")], [(True, None)]
    for name in good:
        shown = "git {} in checkout failed (exit 128)".format(
            "cat-file --batch" if name == "cat-file" else name)
        got.append(answered({}, shown, failing=name))
        want.append((False, shown))
    check("index-tree/answer-failed-exit-refused", got, want)
    for row_id, name, words, answers in (
            # No tab, a tab with no path after it, a field too few and a field too many.
            ("index-tree/answer-unreadable-entry-refused", "ls-files", "unreadable index entry",
             (b"100644 " + oid + b" 0\0", b"100644 " + oid + b" 0\t\0",
              b"100644 " + oid + b"\ta.txt\0", b"100644 " + oid + b" 0 0\ta.txt\0")),
            ("index-tree/answer-unknown-mode-refused", "ls-files", "which no tar member can carry",
             (b"100600 " + oid + b" 0\ta.txt\0",)),
            # No id, an id cut short, and 40 characters that are no hexadecimal id.
            ("index-tree/answer-empty-tree-id-refused", "hash-object", "not the id of the empty tree",
             (b"", good["hash-object"][:12] + b"\n", b"z" * 40 + b"\n")),
            # No answer at all, and an answer that ends inside its header line.
            ("index-tree/answer-header-short-refused", "cat-file", "answered short",
             (b"", oid + b" blob 2")),
            # A body cut short, no newline after the body, and another byte in its place.
            ("index-tree/answer-body-short-refused", "cat-file", "answered short",
             (oid + b" blob 2\na", oid + b" blob 2\na\n", oid + b" blob 2\na\nx")),
            ("index-tree/answer-trailing-bytes-refused", "cat-file", "bytes past the last object",
             (good["cat-file"] + b"more\n",)),
    ):
        check(row_id, [answered({}, words)] + [answered({name: answer}, words) for answer in answers],
              [(True, None)] + [(False, words)] * len(answers))


def _checkout_read_mutants(source, call):
    """The refused forms of the read call in source (a tool's text, or the shared read's), keyed
    by the row that refuses each: the user's environment, no trust entry, a second trust entry, a
    `git archive HEAD` launch and, for a checkout_index_tar call alone, an extra override and the
    keyword form. A call the source does not hold gives None."""
    where = call[call.index("(") + 1:-1].split(",")[0]
    forms = {
        "old-env": "index_tree_tar({}, env=caller_env_without_git())",
        "no-trust": "index_tree_tar({}, env=git_fixture_env())",
        "second-entry": "index_tree_tar({}, env=_command_scope_entry(git_fixture_env(), "
                        "'safe.directory', '*'), trust=value)",
        "archive-head": "subprocess.run(['git', '-C', str({}), 'archive', 'HEAD'])",
    }
    if "checkout_index_tar(" in call:
        forms["extra-override"] = call[:-1] + ", HOME='/nonexistent')"
        forms["keyword-form"] = call.replace("(", "(root=", 1)
    return {name: source.replace(call, form.format(where), 1) if call in source else None
            for name, form in forms.items()}


def _checkout_read_checks(base):
    """The read of the real checkout (_git_fixture_env.checkout_index_tar) and its three callers.
    trust/checkout-read-*-refused: the pins refuse the forms of _checkout_read_mutants, put in
    place of one read in each caller's real source and, but for the extra override and the keyword
    form, in the shared read, each by its own words. trust/index-tree-*-refused:
    _index_tree_problem refuses each fault of release-delta's _index_tree, and of its use, in a
    small source that is otherwise accepted. trust/foreign-owner-checkout-read: on a checkout git
    treats as another uid's (its test switch, added to the environment index_tree_tar is given),
    the read with no trust entry is refused for dubious ownership, and the shared read,
    release-delta's _index_tree and the rules copy each read it under one entry naming it;
    release-build calls the shared read twice inside its
    self-test, so its calls are pinned, not run here.
    config/checkout-read-observed-clean: the config lanes' own observer (_config_results, system
    form) records nothing while the shared read, release-delta's _index_tree and the rules copy run
    under a poisoned HOME and XDG_CONFIG_HOME, and
    records home, xdg and system for each of the four git calls when they are given the user's
    environment. It looks for the user's or the system's configuration, not for a read of HEAD."""
    from unittest import mock
    import check_release_delta
    import gen_rules

    helper = "tools/_git_fixture_env.py"
    shared_call = "index_tree_tar(root, env=git_fixture_env(**overrides), trust=value)"
    refused = {}
    for rel, reads in sorted(_gfe._CHECKOUT_READS.items()):
        for name, text in _checkout_read_mutants(
                (ROOT / rel).read_text(encoding="utf-8"), reads[0]).items():
            refused.setdefault(name, []).append(
                None if text is None else _checkout_read_problem(ast.parse(text), reads))
    for name, text in _checkout_read_mutants(
            (ROOT / helper).read_text(encoding="utf-8"), shared_call).items():
        refused.setdefault(name, []).append(
            None if text is None else _shared_read_problem(ast.parse(text)))
    shared = "the shared read is not the pinned form"
    for check_id, name, words in (
            ("trust/checkout-read-old-env-refused", "old-env",
             "the user's own git configuration is used"),
            ("trust/checkout-read-no-trust-refused", "no-trust",
             "an index read without the trust entry"),
            ("trust/checkout-read-second-entry-refused", "second-entry",
             "an index read that names its own environment or trust"),
            ("trust/checkout-read-archive-head-refused", "archive-head",
             "a git archive read is left"),
    ):
        check(check_id, refused[name], [words] * 3 + [shared])
    # Both are refused as another set of checkout_index_tar calls, the reason naming the form.
    for check_id, name, form in (
            ("trust/checkout-read-extra-override-refused", "extra-override", ", HOME='/nonexistent')"),
            ("trust/checkout-read-keyword-form-refused", "keyword-form", "checkout_index_tar(root=")):
        check(check_id,
              [(str(problem).split(" [")[0], form in str(problem)) for problem in refused[name]],
              [("the checkout reads are", True)] * 3)
    reader = "def _index_tree(real):\n    return checkout_index_tar(real)\n"
    used = "tar = _index_tree(repo_root())\n"
    # A second definition, another parameter, no shared read, and the parameter rebound.
    check("trust/index-tree-own-parameter-refused",
          [_index_tree_problem(ast.parse(source)) for source in (
              reader + used, reader * 2 + used, reader.replace("real", "other") + used,
              reader.replace("checkout_index_tar(real)", "None") + used,
              reader.replace("    return", "    real = None\n    return") + used)],
          [None] + ["_index_tree(real) does not make the shared read of its own parameter"] * 4)
    # No use at all, a use on another folder, and a name for it that is no call.
    check("trust/index-tree-other-use-refused",
          [_index_tree_problem(ast.parse(source)) for source in (
              reader + used, reader, reader + used + "_index_tree(other)\n",
              reader + used + "alias = _index_tree\n")],
          [None] + ["_index_tree is used other than as _index_tree(repo_root())"] * 3)

    repo = _fx_repo(base / "checkout-read", "checkout", {"a.txt": b"a\n"})
    real_read = _git_fixture_env.index_tree_tar
    entries = []

    def foreign(root, env, trust=None):
        entries.append(trust)
        return real_read(root, dict(env, GIT_TEST_ASSUME_DIFFERENT_OWNER="1"), trust=trust)

    control, control_reason = foreign(repo, _git_fixture_env.git_fixture_env())
    with mock.patch.object(_git_fixture_env, "index_tree_tar", foreign):
        got = [_git_fixture_env.checkout_index_tar(repo), check_release_delta._index_tree(repo)]
        copied = gen_rules._gen_argv_index_copy(repo, base / "checkout-read" / "copy")
    check("trust/foreign-owner-checkout-read",
          (control, "dubious ownership" in (control_reason or ""),
           [(reason, sorted(_tar_map(tar))) for tar, reason in got], copied, entries),
          (None, True, [(None, [b"a.txt"])] * 2, None, [None] + [str(repo.resolve())] * 3))

    poison = base / "checkout-read-poison"
    home, xdg = poison / "home", poison / "xdg"
    (xdg / "git").mkdir(parents=True)
    home.mkdir()
    for path in (home / ".gitconfig", xdg / "git" / "config"):
        path.write_text("[user]\n\tname = poison\n", encoding="utf-8")
    marker, monitor_marker = poison / "hook-invocations", poison / "fsmonitor-invocations"
    for path in (marker, monitor_marker):
        path.write_bytes(b"")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(xdg))
    code = "\n".join((
        "import os, sys, tempfile",
        "from pathlib import Path",
        "sys.path.insert(0, sys.argv[1])",
        "import _git_fixture_env as helper",
        "import check_release_delta, gen_rules",
        "root, user_env = Path(sys.argv[2]), dict(os.environ)",
        "with helper.fixture_git_lifecycle(), tempfile.TemporaryDirectory() as folder:",
        "    if sys.argv[3] == 'user-env':",
        "        got = [helper.index_tree_tar(root, user_env)]",
        "    else:",
        "        got = [helper.checkout_index_tar(root), check_release_delta._index_tree(root),",
        "               (True, gen_rules._gen_argv_index_copy(root, Path(folder) / 'copy'))]",
        "sys.exit(0 if all(tar and reason is None for tar, reason in got) else 3)",
    ))

    def read_member(argv, member_env):
        return subprocess.run([sys.executable, "-I", "-B", "-c", code, str(ROOT / "tools"),
                               str(repo), argv[1]],
                              env=member_env, capture_output=True, timeout=120).returncode

    probe = "tools/checkout-read-probe"
    with mock.patch.object(_gfe, "_run_config_member", read_member):
        results = _gfe._config_results(((probe, "callers"), (probe, "user-env")), env, marker,
                                       monitor_marker, system=True)
    check("config/checkout-read-observed-clean",
          [results[probe, "callers"], results[probe, "user-env"]],
          [(0, b"", b"", b""), (0, b"", b"", b"home\nxdg\nsystem\n" * 4)])


def _core_lanes(base):
    """Everything outside the three config-injection lanes, in the original suite order; see
    the module docstring. Returns None on completion, 2 for a harness error (cannot evaluate,
    never a pass); an exception propagates to the engine, whose gate run refuses it."""
    # ---------- layer 1: the scrub itself ----------
    ambient_home = os.environ.get("HOME")
    restore = _poison_environ()
    try:
        env = _git_fixture_env.git_fixture_env(GIT_AUTHOR_NAME="Fixture Author")
    finally:
        restore()
    check("env/repo-selectors-dropped",
          sorted(k for k, v in POISON_VARS.items() if env.get(k) == v), [])
    check("env/allowlist-drops-novel-var", "GIT_FIXTURE_NOVEL_VARIABLE" in env, False)
    check("env/config-pins",
          (env.get("GIT_CONFIG_NOSYSTEM"), env.get("GIT_CONFIG_GLOBAL"),
           env.get("GIT_CONFIG_SYSTEM")),
          ("1", os.devnull, os.devnull))
    check("env/scratch-home",
          (env.get("HOME") == env.get("XDG_CONFIG_HOME"),
           bool(env.get("HOME")) and os.path.isdir(env.get("HOME", "")),
           env.get("HOME") != ambient_home),
          (True, True, True))
    check("env/override-kept", env.get("GIT_AUTHOR_NAME"), "Fixture Author")
    check("env/non-git-preserved", env.get(SENTINEL), "kept")

    # F-367: a fixture commit must not spawn automatic maintenance (an unpinned commit
    # LAUNCHES the DETACHED `git maintenance run --auto` / `git gc --auto` child; once the
    # automatic-work thresholds are met, that child can repack or prune the fixture's
    # .git/objects after the commit returned, racing a later copytree/rmtree/read of that
    # repository). The green leg proves the pinned env spawns none; the red leg strips
    # exactly the maintenance pins and must OBSERVE the child launching, so the probe is
    # proven discriminating, never vacuous.
    check("env/no-auto-maintenance",
          _auto_maintenance_children(base / "maintenance-green",
                                     _git_fixture_env.git_fixture_env()), [])
    unpinned = _git_fixture_env.git_fixture_env()
    for name in _git_fixture_env._MAINTENANCE_PIN_VARS:
        del unpinned[name]
    red = _auto_maintenance_children(base / "maintenance-red", unpinned)
    check("env/no-auto-maintenance-red",
          red if isinstance(red, str) else bool(red), True)
    (base / "trace2-tail").mkdir()
    _trace2_tail_checks(base / "trace2-tail")
    (base / "trace2-raise").mkdir()
    _trace2_probe_raise_checks(base / "trace2-raise")

    # Layer 4, the tripwire leg: the repo-wide scan must report NO unpinned
    # maintenance-capable launch (green), and a planted unpinned fixture commit must be
    # reported while its pinned twin is not (the red leg proves the scan discriminating,
    # never vacuous).
    check("env/maintenance-pin-scan", _maintenance_pin_scan(ROOT), [])
    planted_root = base / "pin-scan-planted"
    (planted_root / "tools").mkdir(parents=True)
    (planted_root / "opf" / "tools").mkdir(parents=True)
    (planted_root / "tools" / "planted_unpinned.py").write_text(
        "import subprocess\n\n\n"
        "def _seed(repo):\n"
        "    subprocess.run(['git', '-C', str(repo), 'commit', '-q', '-m', 'x'],\n"
        "                   check=True, capture_output=True, timeout=30)\n",
        encoding="utf-8")
    (planted_root / "tools" / "planted_pinned.py").write_text(
        "import subprocess\n\n\n"
        "def _seed(repo):\n"
        "    subprocess.run(['git', '-C', str(repo), '-c', 'gc.auto=0',\n"
        "                    '-c', 'gc.autoDetach=false',\n"
        "                    '-c', 'maintenance.auto=false',\n"
        "                    'commit', '-q', '-m', 'x'],\n"
        "                   check=True, capture_output=True, timeout=30)\n",
        encoding="utf-8")
    planted = _maintenance_pin_scan(planted_root, allow_missing_files=True)
    got = "planted scan: %r" % (planted,)
    if len(planted) == 1 and "tools/planted_unpinned.py" in planted[0] \
            and "planted_pinned" not in planted[0]:
        got = True
    check("env/maintenance-pin-scan-red", got, True)

    # Layer 4, the contract leg: the planted red/green table over every launch form and
    # false-flag form round-2 review demonstrated (see _SCAN_CONTRACT_CASES).
    check("env/maintenance-pin-scan-contract",
          _scan_contract_failures(base / "pin-scan-contract"), [])

    # The in-place form, in a CHILD interpreter under a fully poisoned environment: after
    # scrub_git_environment() the only GIT_-prefixed variables left are the three pins, and
    # HOME has left the poisoned value for the scratch home.
    child_code = "\n".join((
        "import json, os, sys",
        "sys.path.insert(0, sys.argv[1])",
        "import _git_fixture_env",
        "_git_fixture_env.scrub_git_environment()",
        "left = sorted([k, v] for k, v in os.environ.items() if k.startswith('GIT_'))",
        "print(json.dumps([left, os.environ.get('HOME')]))",
    ))
    child_env = dict(os.environ)
    child_env.update(POISON_VARS)
    child_env["HOME"] = "/decoy/home"
    try:
        child = subprocess.run(
            [sys.executable, "-I", "-c", child_code, str(ROOT / "tools")],
            env=child_env, capture_output=True, text=True, timeout=60)
        payload = json.loads(child.stdout)
        got = (child.returncode, payload[0], payload[1] != "/decoy/home")
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        got = "scrub child failed: {}".format(exc)
    check("env/scrub-in-place-child", got,
          (0, [["GIT_CONFIG_COUNT", "3"], ["GIT_CONFIG_GLOBAL", os.devnull],
               ["GIT_CONFIG_KEY_0", "gc.auto"], ["GIT_CONFIG_KEY_1", "gc.autoDetach"],
               ["GIT_CONFIG_KEY_2", "maintenance.auto"], ["GIT_CONFIG_NOSYSTEM", "1"],
               ["GIT_CONFIG_SYSTEM", os.devnull], ["GIT_CONFIG_VALUE_0", "0"],
               ["GIT_CONFIG_VALUE_1", "false"], ["GIT_CONFIG_VALUE_2", "false"]], True))

    # Stop the OPF suite at its first in-process invocation, after its fixture
    # isolation. Observe the actual inherited environment and its finally restoration.
    opf_code = "\n".join((
        "import json, os, sys",
        "sys.path.insert(0, sys.argv[1])",
        "import check_opf_init",
        "saved = dict(os.environ)",
        "seen = []",
        "class StopProbe(Exception): pass",
        "def invoke(args):",
        "    seen.append(dict(os.environ))",
        "    raise StopProbe()",
        "check_opf_init._suite(invoke)",
        "expected = {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_SYSTEM': os.devnull,",
        "            'GIT_CONFIG_NOSYSTEM': '1', 'GIT_TERMINAL_PROMPT': '0',",
        "            'GIT_OPTIONAL_LOCKS': '0'}",
        "print(json.dumps([len(seen) == 1 and",
        "    {k: v for k, v in seen[0].items() if k.startswith('GIT_')} == expected,",
        "    bool(seen) and seen[0].get('PATH') == saved.get('PATH'),",
        "    dict(os.environ) == saved]))",
    ))
    opf_env = dict(os.environ)
    opf_env.update(POISON_VARS)
    try:
        child = subprocess.run(
            [sys.executable, "-I", "-B", "-c", opf_code, str(ROOT / "opf" / "tools")],
            env=opf_env, capture_output=True, text=True, timeout=60)
        got = (child.returncode, json.loads(child.stdout))
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        got = "OPF isolation child failed: {}".format(exc)
    check("env/opf-init-inherited-allowlist", got, (0, [True, True, True]))

    _system_pin_checks(base)

    # ---------- layer 2: per-member routing ----------
    for check_id, member_rel, scrub_names in (
            ("route/selftest-aiqt-corpus", "tools/selftest_aiqt_corpus.py",
             ("git_fixture_env", "scrub_git_environment")),
            ("route/selftest-orch-hooks", "tools/selftest_orch_hooks.py",
             ("scrub_git_environment",)),
            ("route/qa-adapter", "tools/_qa_adapter.py", ("git_fixture_env",)),
            ("route/check-record-drift", "tools/check_record_drift.py",
             ("scrub_git_environment",)),
            ("route/check-mistakes-register", "tools/check_mistakes_register.py",
             ("scrub_git_environment",)),
            ("route/check-version-monotonicity", "tools/check_version_monotonicity.py",
             ("scrub_git_environment",)),
            ("route/check-release-build", "tools/check_release_build.py",
             ("scrub_git_environment",)),
            ("route/check-release-delta", "tools/check_release_delta.py",
             ("scrub_git_environment",)),
            ("route/selftest-aiqt-hooks", "tools/selftest_aiqt_hooks.py",
             ("scrub_git_environment",)),
    ):
        check(check_id, _calls_any(ROOT / member_rel, scrub_names), True)

    for check_id, member, owner, binding, factory, launches in (
            ("route/check-record-sections", "tools/check_record_sections.py",
             "_selftest_git", "env", "git_fixture_env", True),
            ("route/check-portability", "tools/check_portability.py",
             "_self_test_main_isolated", "git_env", "git_fixture_env", True),
            ("route/gen-manifest", "tools/gen_manifest.py",
             "_git", "env", "git_fixture_env", "computed"),
            ("route/check-release-delta-env", "tools/check_release_delta.py",
             "_selftest_env", "env", "git_fixture_env", False),
            ("route/check-release-delta-init", "tools/check_release_delta.py",
             "_git_init_commit", "env", "git_fixture_env", True),
            ("route/check-release-delta-spy", "tools/check_release_delta.py",
             "_spy_index", "senv", "git_fixture_env", True),
            ("route/check-release-build-attestation", "tools/check_release_build.py",
             "_self_test_main_isolated", "ge", "git_fixture_env", "attestation"),
            ("route/check-branch-root", "tools/check_branch_root.py",
             "_fixture_git", "env", "git_fixture_env", "computed"),
            ("route/check-gensrc-failclose", "tools/check_gensrc_failclose.py",
             "_git_fixture", "env", "git_fixture_env", True),
            ("route/qa-adapter-fixture-env", "tools/_qa_adapter.py",
             "_self_test_isolated", "genv", "git_fixture_env", True),
            ("route/check-opf-init", "opf/tools/check_opf_init.py",
             "_suite_isolated", "fixture_env", "_scrubbed_env", False),
    ):
        check(check_id, _binding_calls(ROOT / member, owner, binding, factory, launches), True)
    # Each entry matches the lifecycle allowlist: only permitted statements (the lifecycle import,
    # module-path setup and the statements listed for that entry) before a top-level with that
    # enters fixture_git_lifecycle() alone and returns the named isolated main's call, and nothing
    # after it. The lifecycle saves the caller's environment and then scrubs, so a scrub before it
    # would make it restore the scrubbed values. The synthetic shapes after these rows show the
    # allowlist refusing what it must.
    for check_id, member, owner, isolated in (
            ("scope/check-manifest", "tools/check_manifest.py", "self_test_main",
             "_self_test_main_isolated"),
            ("scope/check-record-sections", "tools/check_record_sections.py", "self_test",
             "_self_test_isolated"),
            ("scope/qa-adapter", "tools/_qa_adapter.py", "_self_test", "_self_test_isolated"),
            ("scope/gen-manifest", "tools/gen_manifest.py", "self_test_main",
             "_self_test_main_isolated"),
            # Its public self_test_main reports a failed setup as a named NOT RUN and enters the
            # lifecycle through this function; its restore probe still runs self_test_main.
            ("scope/check-portability", "tools/check_portability.py", "_self_test_main_lifecycle",
             "_self_test_main_isolated"),
            ("scope/selftest-orch-hooks", "tools/selftest_orch_hooks.py", "main",
             "_main_isolated"),
            ("scope/selftest-aiqt-hooks", "tools/selftest_aiqt_hooks.py", "main",
             "_main_with_recorder"),
            ("scope/check-release-build", "tools/check_release_build.py", "self_test_main",
             "_self_test_main_isolated"),
            ("scope/check-release-delta", "tools/check_release_delta.py", "self_test_main",
             "_self_test_main_isolated"),
            # Its statements are all common ones and it passes its own red_on_revert parameter
            # on, so it needs no closed-table entry.
            ("scope/check-release-cut", "tools/check_release_cut.py", "self_test",
             "_self_test_isolated"),
    ):
        check(check_id, _scrub_scoped_first(ROOT / member, owner, "fixture_git_lifecycle",
                                            isolated), True)
    _lifecycle_scope_checks()
    _restore_probe_wrapper_checks()
    _restore_probe_argument_checks(base)
    # The three trust ids with "archive" in their names (this one and the two release members'
    # below) keep the names given when these reads were git archive launches in the user's
    # environment; each now pins the checkout_index_tar form.
    check("trust/caller-env-archive-only", _checkout_reads_only_shared(), True)
    # The archive filter of that scan sees "archive" and "HEAD" given positionally, as a
    # keyword value, or loose; a git call without them passes.
    check("trust/archive-head-call-keyword",
          [_archive_head_call(ast.parse(source, mode="eval").body) for source in (
              'subprocess.run(["git", "archive", "HEAD"])',
              'subprocess.run(args=["git", "archive", "HEAD"])',
              'run("git", "archive", tree="HEAD")',
              'subprocess.run(args=["git", "ls-files"])')],
          [True, True, True, False])
    _index_tree_checks(base)
    _index_tree_answer_checks()
    _checkout_read_checks(base)

    check("route/selftest-aiqt-hooks-fixture-env",
          _fixture_launches_use_fixture_env(ROOT / "tools" / "selftest_aiqt_hooks.py"), True)
    check("route/selftest-aiqt-corpus-fixture-env",
          _scrub_scoped_first(CORPUS_SELFTEST, "GitTests._init_repo", "git_fixture_env"),
          True)

    # Function-SCOPED routing: _calls_any proves the call SITE exists somewhere in the file,
    # so the corpus row (either name accepted) stayed green with only one of its two
    # protections removed. Each named self-test entry must itself lead with the in-place
    # scrub, a top-level call with no process-launching call before it.
    for check_id, member_rel, func_name in (
            ("scope/selftest-aiqt-corpus-setup", "tools/selftest_aiqt_corpus.py", "GitTests.setUp"),
            ("scope/check-record-drift", "tools/check_record_drift.py", "self_test"),
            ("scope/check-mistakes-register", "tools/check_mistakes_register.py",
             "self_test"),
            ("scope/check-version-monotonicity", "tools/check_version_monotonicity.py",
             "self_test_main"),
    ):
        check(check_id, _scrub_scoped_first(ROOT / member_rel, func_name,
                                            "scrub_git_environment"), True)

    # The REAL-repository reads: each of these two members reads the checkout under test only by
    # its pinned checkout_index_tar calls, so no user configuration is read and a checkout owned by
    # another uid is still read; a literal `git ... archive ...` launch left in either fails the row.
    for check_id, member_rel in (
            ("trust/check-release-build-archive-env", "tools/check_release_build.py"),
            ("trust/check-release-delta-archive-env", "tools/check_release_delta.py"),
    ):
        check(check_id, _checkout_reads_pinned(member_rel), True)

    _roster_checks()
    _shard_checks(base)
    _opf_lifecycle_graph_checks()
    _member_timeout_controls(base)
    _member_timeout_vectors(base)

    # A lane RETURN VALUE can only fail the suite, never pass it: each vector runs the
    # production main() in a child over an injected lane that returns 0 (nothing executed;
    # every expected id failed; a missing expectation manifest; a pending cannot-evaluate
    # record), exits 0 on the reverted lane-return guard, and must exit 2 here.
    lane_fixture = base / "lane-return"
    lane_fixture.mkdir()
    observed = _lane_return_fail_closed(lane_fixture)
    check("config/lane-return-fail-closed", observed, LANE_RETURN_EXPECTED,
          _partial_timeout_cause(observed, LANE_RETURN_EXPECTED))

    _manifest_setup_failures(base)
    _manifest_extra_setup_failures()

    # ---------- layer 3: the end-to-end leak probe ----------
    decoy = _build_decoy(base)
    if decoy is None:
        return 2
    neutral_cwd = base / "neutral"
    neutral_cwd.mkdir()
    index_path = decoy / ".git" / "index"
    index_before = index_path.read_bytes()
    snap_before = _snapshot_git_dir(decoy)

    rc = _run_corpus("GIT_INDEX_FILE", str(index_path), neutral_cwd)
    check("leak/index-poison-fixture-green", rc, 0)
    check("leak/index-poison-caller-unchanged",
          (index_path.read_bytes() == index_before,
           _snapshot_git_dir(decoy) == snap_before),
          (True, True))

    rc = _run_corpus("GIT_DIR", str(decoy / ".git"), neutral_cwd)
    check("leak/gitdir-poison-fixture-green", rc, 0)
    check("leak/gitdir-poison-caller-unchanged", _snapshot_git_dir(decoy) == snap_before, True)

    # The IMPORTED corpus surface: run_self_test() bypasses __main__ and its entry-point
    # scrub, so this lane stays green only if the fixture lifecycle (GitTests.setUp) scrubs
    # itself.
    rc = _run_corpus_imported("GIT_DIR", str(decoy / ".git"), neutral_cwd)
    check("leak/imported-gitdir-poison-fixture-green", rc, 0)
    check("leak/imported-gitdir-poison-caller-unchanged",
          _snapshot_git_dir(decoy) == snap_before, True)


if __name__ == "__main__":
    _gfe.SUITE_ID = SUITE_ID
    _selftest_exit_report.exit_with(_gfe.main(_gfe._parse_argv(sys.argv[1:]), _core_lanes))
