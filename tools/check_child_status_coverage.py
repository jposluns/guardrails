#!/usr/bin/env python3
"""Child-status coverage gate (child-status-coverage): every entry point either refuses to run when a child's exit
status cannot be read, is reached only through a launcher that does, reads no child status, or is listed as a
disclosed direct-launch residual.

With SIGCHLD ignored, the kernel reaps every child at exit and Python's subprocess module reports a failed child
as exit 0; the ignore survives exec, so a gate started by an ignoring parent reads every failure as a pass. The
canonical guard is tools/_child_status.py (a disposition read, then a fork-and-wait probe; a refusal by name
with exit 2). While opf/tools/run_all_checks.sh still launches its own copy, opf/tools/_child_status.py
(LEGACY_PROBE_REL) is a self-guarded entry that must be byte-identical to the canonical file. This gate holds
where it runs:

  1. live: the canonical guard runs in this process first, in every mode; a refusal exits 2 by name.
  2. copies: the inline copies in each CLI_COPIES entry (opf/tools/opf.py, tools/check_selftest_execution.py,
     opf/tools/_opf_adopt_complete.py, opf/tools/_opf_adopt_state.py, opf/tools/_opf_import_complete.py,
     tools/check_gitleaks_pin.py, tools/check_must_deliver.py, tools/_load_bound.py,
     tools/check_verifier_delivery.py, tools/check_brief_carryover.py, tools/render_og_cards.py, tools/check_links.py,
     tools/check_review_labels.py, opf/tools/check_opf_selftest_execution.py, tools/check_baseline_pin.py,
     tools/orch_dispatch_marker.py, tools/selftest_orch_dispatch_marker.py and tools/merge_pr.py), in
     opf/tools/_opf_declaration.py and tools/check_opf_declaration.py (the constant and both functions) and in
     the hooks dispatcher and its generated plugin copy (the constant and the probe) are each bound exactly once
     at module scope, by one top-level definition (an undecorated one for a function), and AST-identical
     (ast.dump, docstrings included) to the canonical text, so a call by that name reaches the copy. The
     binding count (_bindings) is the one binding counter of legs 2 and 3; it is a static walk of
     every node that runs in the module's own scope: nested if, try, with, for, while and match blocks, tuple,
     list and starred targets, walrus, for, with-as, except-as and match names, import and from-import aliases
     (a star import counts), del, and a global declaration of the name in any function. Every attribute or
     subscript store or delete at module scope or in a class body (_entry.__code__ = ..., globals()["_entry"] =
     ...) is counted for every name and is never clean: through an alias it can reach the module namespace or
     the function. A rebinding made by a call (setattr, globals().update), by a store inside a function body
     other than through a global declaration, or from another module is not seen.
  3. entries: each CLI copy's __main__ body is exactly its cli_entry line: for opf/tools/opf.py,
     _main_exit(lambda: _child_status_refusal_exit("opf.py") or main()) (the guard runs first, and _main_exit
     ends the process by raising SystemExit itself, never through sys.exit), and for every other,
     sys.exit(_child_status_refusal_exit("<basename>") or main()), except that of each SELF_TEST_COPIES entry
     (the four opf/tools self_test modules above), which is exactly opf.py's canonical --self-test statement
     (SELF_TEST_ENTRY, held to opf.py's own _ENTRY_STATEMENT) then that second form, with self_test bound once
     at module scope (the same count), by one undecorated top-level def whose first statement after the
     docstring is the guard call _child_status_refusal_exit("<basename>"); opf.py's _main_exit, which receives
     the guard inside that lambda, must call its argument first (one undecorated top-level def _main_exit(main)
     whose first statement after its docstring is a try whose body is exactly status = main()) and be what the
     entry line calls: that def is the module's one binding of _main_exit at module scope (the same count), and
     its own scope holds no yield or yield from (a generator's call runs none of its body); the canonical file's
     entry ends in its own line of that second form, each
     SELF_TEST_FIRST_COPIES file (opf/tools/_opf_declaration.py) has the __main__ body exactly opf.py's canonical
     --self-test statement and then that second form (a direct --self-test launch of it is unguarded; the
     self-test runs
     that launch under a process-creation audit hook that records the _posixsubprocess.fork_exec event too, so
     the multiprocessing launches are recorded, and records an import of _interpreters as a launch, as the hook
     cannot see a subinterpreter's own launches; the hook writes each launch as it happens to a private record
     stream, a pipe the self-test passes to the driver, which holds it at a descriptor of its own before the
     self-test runs and checks that descriptor's identity at each launch, so a launch while fd 1 or fd 2 is
     closed or points at /dev/null is recorded too, and a launch whose record cannot be written ends the run with
     a failing status before that launch runs; the report prints on stdout at exit, after the exit handlers and
     thread joins, and the self-test fails on a launch in either, so a launch from a finalizer as the modules are
     torn down, after the report, fails it too; the audit records accidental launches by the audited self-test
     until the interpreter clears its audit hooks late in teardown (a finalizer that runs after that, as one
     reached only from an interpreter-state registry does: the codec search and error registries, at-fork hooks,
     sys.monitoring callbacks, gc callbacks, warnings filters, is not seen); a launch made below Python (a native
     extension, ctypes, a Tcl exec through tkinter) is not recorded; and code that deliberately evades an
     in-process hook (by any means, among them clearing the hooks below Python, reading the record back from
     the record descriptor (for example through /proc/self/fd), rewriting the driver's own state so the record
     goes elsewhere, which closing or redirecting the record descriptor alone does not do, as that ends the
     run, forging or unregistering the report, a subinterpreter not made through _interpreters) is outside
     what it can see), each ENTRY_COPIES file
     (tools/check_opf_declaration.py, whose entry raises its own exit rather than calling sys.exit) has the
     __main__ body exactly the single call _entry(), and _entry bound exactly once at module scope (the same
     count), by one undecorated top-level def with no parameters whose first statement is exactly
     _child_status_refusal_exit("<basename>"), and each dispatcher's main() holds HOOK_BLOCK as the statements
     right after its is_fail_open assignment. main() is not pinned: the entry line calls the guard before it
     calls main(), so whatever main names runs after the guard.
  4. launchers: the first run_gate line of tools/run_all_checks.sh and of opf/tools/run_all_checks.sh is the
     probe, and no line above it names Python (read in line order through check_ci_parity.read_runner_text).
     A line names Python when, unless it is a whole-line comment, it holds an interpreter word (python with
     any path before it and any version after it) or a .py word; a # later in the line hides nothing, as it
     can sit inside a word or a quoted string. Every workflow under .github/workflows/ must sit inside a
     closed grammar the gate reads line by line (read_workflow): key lines and '- ' items, each block at one
     indentation deeper than its parent, jobs at two spaces under a top-level jobs: key, steps as '- ' items
     that are each a mapping, and each value a one-line scalar (plain, quoted, or a flow sequence of plain
     words) or a literal block scalar (|) whose lines are text, a # line in it included. A line the grammar
     does not classify (a continued scalar, a repeated key, an anchor, alias or tag, a folded or flow-mapping
     value, a trailing comment, a tab in the indentation) is a finding, never a pass. Inside it, every value
     that names Python sits in a step with a run: key, after its job's one setup-python step and the probe
     step right after that; the probe step is exactly PROBE_STEP (its name, shell: bash and run, and no
     other key, so no if: and no continue-on-error). In the host-patch jobs (HOST_PATCH_JOBS: the OPF job,
     the git-fixture-env core job and each shard job of the three git-fixture-env config lanes) of the one
     workflow HOST_PATCH_WORKFLOW only, the Python host pin step, exactly HOST_PIN_STEP, may stand
     between setup-python and the probe (tools/check_python_host_pin.py holds that step as the one right
     after setup-python there), and the probe step right after it is then exactly HOST_PROBE_STEP (the same
     shape, its name saying it runs after that gate); in the scope job SCOPE_JOB_ID of that same workflow
     only, the fast-lane decision step, matched as SCOPE_DECIDE_STEP (tools/check_ci_parity.py pins that
     job's whole body line for line), may stand there instead, because the decision must run before any
     step that runs the checkout's own code, and the probe step right after it is then exactly
     SCOPE_PROBE_STEP (the same shape, its name saying it runs after the decision); no other step, and no
     other spelling of any of these steps,
     is passed over. The job carries
     no continue-on-error, and the
     interpreter words are python3 or python only. A value before the probe, in a step with no run: key or
     outside every job's steps (a job-level defaults: shell, an env value) and an absolute or versioned
     interpreter (/usr/bin/python3, python3.14) are each a finding. Every
     hook command registered in the plugin's hooks.json is exactly "command": "python3" with
     "args": ["-I", HOOK_TARGET, <mode>] (the shape tools/gen_hooks.py writes), its mode a HANDLERS key with a
     HANDLER_EVENT entry; and every .py word on a non-comment line of a shell launcher (tools/*.sh,
     opf/**/*.sh, and the declared EXTRA_SHELL_LAUNCHERS opf/enforcement/precommit/pre-commit and
     opf/enforcement/ci/github-actions.yml, the two runners aside) resolves to the exact repository path of a
     self-guarded entry. A word is resolved as the launcher resolves it: an override's default
     (${OPF_TOOL:-default}) is the word read; a $here/ prefix is the launcher's own directory, accepted only
     where the launcher assigns here once in a HERE_BINDINGS form; any other word holding $, { or } does not
     resolve; an absolute word, or one that climbs above the root, is outside the repository; any other word
     is read from the repository root (R12). A word that does not resolve, or resolves to
     a path that is not self-guarded (a same-named file elsewhere included), is a finding. A directory the
     launcher walk cannot list is cannot-evaluate, and a declared launcher that is absent is a finding.
  5. completeness: every entry point, enumerated from (a) every tracked .py with a module-level __main__ guard
     (tools/check_python_floor.py's tracked-file listing, git ls-files, outside its EXCLUDED_TREES), (b) both
     runners' rosters, (c) every workflow's python3 launch targets, (d) every registry runner
     (tools/selftest_checks.toml, through the execution gate's schema validator) and (e) the hook registrations, is classified SELF (it carries the pinned guard),
     NOT-APPLICABLE (a static scan of it and its local import closure finds no spawn or wait API), LAUNCHER (it
     reads a child's status and every declared launch is through a guarded launcher) or RESIDUAL (it reads one
     and has no declared launcher). A LAUNCHER or RESIDUAL entry's direct launch is unguarded, so each must be
     listed in DIRECT_LAUNCH_RESIDUAL, which every run prints by name. A new such entry that is not listed, a
     listed entry that is now SELF, NOT-APPLICABLE or gone (the list only shrinks), an unregistered hook mode and
     a declared launch target that does not exist are findings.
  6. switch: DIRECT_LAUNCH_CHECK is False until the Python-floor prelude carries a refusal of its own; set True,
     a LAUNCHER or RESIDUAL entry is a finding whether listed or not, so the residual list must then be empty.

The scan counts an import of subprocess, multiprocessing, pty or _posixsubprocess (asyncio.subprocess and
concurrent.futures.process too) and a literal sys.modules subscript naming one of them; any attribute or
from-import of os or posix named fork, forkpty, wait, wait3, wait4, waitid, waitpid, system, popen,
posix_spawn, posix_spawnp, spawn* or exec*, the module spelled as a name bound to it (an alias included), an
attribute named os or posix (os.path.os) or a literal sys.modules subscript (sys.modules['os']); a star import
from os or posix; and any name, attribute or asyncio or concurrent.futures from-import spelled
create_subprocess_exec, create_subprocess_shell, subprocess_exec, subprocess_shell (the asyncio loop methods)
or ProcessPoolExecutor. Local imports are followed from the importing file's own directory, then tools/ and
opf/tools/ (imports inside functions included; a package is read at its __init__.py only). A call that loads a
module or code at run time (exec or eval as a name; __import__, import_module, spec_from_file_location,
exec_module, load_module, run_path, run_module or the resolvers pkgutil.resolve_name and pydoc.locate as an
attribute, a bare name or a from-import alias) in a file the scan would otherwise call NOT-APPLICABLE is
cannot-evaluate, unless the file's row in DYNAMIC_LOADS_REVIEWED names every load call in it by its exact text
(ast.unparse). That text pins a literal target, so a changed literal target unreviews the file; a target held
in a variable or computed is pinned only by the expression the call spells (R13).

  check_child_status_coverage.py                       check the repository
  check_child_status_coverage.py --self-test           the coverage vectors (suite child-status-coverage-selftest)
  check_child_status_coverage.py --self-test --probe   the canonical probe's vectors (suite child-status-selftest)
  ... [--execution-report ABS_PATH]                    also write the execution report
                                                       (tools/_selftest_exit_report.py)
Exit: 0 every leg holds; 1 findings, each named; 2 cannot evaluate (an input missing, not a regular file,
unreadable, not UTF-8, outside the parity reader's grammar or unparsable; a directory that cannot be listed or
walked; an unresolved dynamic load), the live refusal, or usage. There is no warning tier. A self-test launch
row is no verdict either way only when every part of it that fails is a launch that reached the canonical
probe's CHILD_TIMEOUT bound (host load); any other failing part, a finished launch included, keeps the row a
failure. That bound is the probe's measured worst launch times its stated margin (verdict/launch-bound-measured).
With no row failed, the self-test prints SELF-TEST CANNOT EVALUATE naming each no-verdict row and exits 2, never
0; any failed row still makes it exit 1.

Disclosed residuals, not closed by this gate: R1 an ignore or SA_NOCLDWAIT set below Python after interpreter
start (a native extension, ctypes, an embedding host) is not seen by the disposition read, and the fork probe runs
only where a guard is called: at entry and, in opf.py's opf-adopt-state leg, mid-process (that leg calls
opf/tools/_opf_adopt_state.py's self_test() in process); after that, the in-situ checks in opf/tools/_opf_emit.py
stay the only later defence and they read the disposition only; R2 a child that ignores SIGCHLD itself loses
its own children's statuses (opf.py's own
self-test does this in process for fixtures that test the refusal), which no parent guard sees and this gate
does not police; R3 non-Python tools (gh, gitleaks, jq, curl, tar, sha256sum) were not tested under an
inherited ignore, and their statuses are read by bash or by guarded gates; R4 a refusal is an exit status, so a
Python parent that ignores SIGCHLD reads it as 0 (the self-test witnesses this), and the hook platform's own
reader was not observed, the stderr line being the second channel; R5 whether SA_NOCLDWAIT loses statuses on
other kernels (macOS) is not established, and the fork probe covers it only at the choke points; R6 on a
platform without SIGCHLD or fork the guard refuses nothing; R7 a direct launch of a LAUNCHER or RESIDUAL entry
is unguarded until the floor prelude refuses (DIRECT_LAUNCH_RESIDUAL); R8 tools/run_all_checks.sh continues
after the probe fails, so later gates may print PASS lines in a run that ends RESULT: FAIL; R9 a fork in a
multi-threaded process warns, so every guard runs at entry or at the top of the dispatcher's main, except the
mid-process call in R1, which runs after opf.py's earlier self-test legs; R10 the
static scan over-approximates through whole-closure imports, and it does not see a spawn reached (a) inside a
module it does not read, the standard library or a third-party package (platform.architecture and
ctypes.util.find_library each start a child through subprocess), (b) through getattr, sys.modules.get, a
variable or any other computed name (a sys.modules subscript with a computed key included), (c) in a package
submodule no import names (a package is read at its __init__.py only), (d) in a C extension or through ctypes,
or (e) through a star import from a module other than os, posix or a spawn module; R11 process-group and
child-subreaper interplay (PR_SET_CHILD_SUBREAPER) is not checked; R12 a shell launcher's Python launch is
recognised by a .py word on a non-comment line only, an override such as OPF_TOOL set by the operator replaces
the default the gate resolves, here and dir are read from their plain here= and dir= assignments only, and a
relative word is resolved from the repository root, so a launcher started from another directory reads it from
there; the walk for launchers under opf/ does not descend into a symlinked directory (os.walk follows none), so
a launcher reached only through one is not read; R13 a reviewed load whose target is held in a variable or
computed stays reviewed when the assignment, argument or computation changes, since its row pins the call text
only, and the scan then follows the row's targets, not the new one (the self-test shows this limit); R14 a
workflow value or runner line that starts Python through a variable ($PY, ${{ env.PY }}), a console script
(pip, pytest) or any other name the interpreter pattern does not match is not seen as naming Python; R15 the
workflow grammar is this gate's own reading of a YAML subset, held to the self-test's cases and the current
workflows and not compared with the parser GitHub runs, so a file inside it that GitHub reads another way is
not seen; R16 the binding count of legs 2 and 3 (_bindings) reads the module's own binding statements, so a
rebinding through a computed name made by a call (setattr on the module, globals().update) or inside a function
body (a globals() or sys.modules[__name__] store there), including one of opf.py's _main_exit or an attribute
store such as _main_exit.__code__ made there, is not seen. Whether a real
launcher starts these tools with SIGCHLD ignored, and whether the steps of one CI job share one disposition, are
not established: each job's probe step reads the disposition of its own step only, so it cannot show what the
job's other steps inherit.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_child_status_coverage.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import contextlib
import importlib.util
import io
import json
import os
import posixpath
import re
import shutil
import tempfile
import tomllib
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _selftest_exit_report  # noqa: E402  (the execution report, finalized at interpreter exit)
import check_ci_parity  # noqa: E402  (the validated roster reader and loader)
import check_entry_guard  # noqa: E402  (the non-blocking regular-file reader and the registry runners)
import check_python_floor  # noqa: E402  (the shipped-entrypoint listing)
import check_selftest_execution  # noqa: E402  (the registry schema)

ROOT = Path(__file__).resolve().parents[1]
CANONICAL_REL = "tools/_child_status.py"
# The OPF copy of the canonical guard, which opf/tools/run_all_checks.sh still launches as "$here/_child_status.py"
# (RUNNER_PROBES[1]): until opf/ is removed it is a self-guarded entry (SELF_ENTRIES) and evaluate() requires it to
# be byte-identical to CANONICAL_REL (legacy_identity_finding).
LEGACY_PROBE_REL = "opf/tools/_child_status.py"
COVERAGE_REL = "tools/" + Path(__file__).name
CANONICAL_NAMES = ("_CHILD_STATUS_PROBE_CODE", "_child_status_refusal", "_child_status_refusal_exit")
HOOK_NAMES = CANONICAL_NAMES[:2]
CLI_COPIES = (("opf/tools/opf.py", "opf.py"), ("tools/check_selftest_execution.py", "check_selftest_execution.py"),
              ("opf/tools/_opf_adopt_complete.py", "_opf_adopt_complete.py"),
              ("opf/tools/_opf_adopt_state.py", "_opf_adopt_state.py"),
              ("opf/tools/_opf_import_complete.py", "_opf_import_complete.py"),
              ("tools/check_gitleaks_pin.py", "check_gitleaks_pin.py"),
              ("tools/check_must_deliver.py", "check_must_deliver.py"), ("tools/_load_bound.py", "_load_bound.py"),
              ("tools/check_verifier_delivery.py", "check_verifier_delivery.py"),
              ("tools/check_brief_carryover.py", "check_brief_carryover.py"),
              ("tools/render_og_cards.py", "render_og_cards.py"), ("tools/check_links.py", "check_links.py"),
              ("tools/check_review_labels.py", "check_review_labels.py"),
              ("opf/tools/check_opf_selftest_execution.py", "check_opf_selftest_execution.py"),
              ("tools/check_baseline_pin.py", "check_baseline_pin.py"),
              ("tools/orch_dispatch_marker.py", "orch_dispatch_marker.py"),
              ("tools/selftest_orch_dispatch_marker.py", "selftest_orch_dispatch_marker.py"),
              ("tools/merge_pr.py", "merge_pr.py"))
# The CLI copy whose __main__ body is the one call _entry() (it raises its own exit rather than calling sys.exit):
# its guard is the first statement of its one top-level _entry(), exactly ENTRY_GUARD.
ENTRY_COPIES = (("tools/check_opf_declaration.py", "check_opf_declaration.py"),)
ENTRY_GUARD = '_child_status_refusal_exit("{}")'
# The CLI copy whose __main__ body must open with opf.py's canonical --self-test statement (opf.py's aggregator
# requires it first in every opf/tools module that binds self_test; that self_test also runs in process under
# opf.py --self-test, behind opf.py's own guard): its body is exactly that statement and then the CLI entry line.
SELF_TEST_FIRST_COPIES = (("opf/tools/_opf_declaration.py", "_opf_declaration.py"),)
SELF_TEST_FIRST = 'if sys.argv[1:] == ["--self-test"]:\n    sys.exit(self_test())\n'
HOOK_COPIES = (".aiqt/core/hooks/scripts/aiqt_hooks.py", "plugin/aiqt-hooks/hooks/scripts/aiqt_hooks.py")
HOOKS_JSON_REL = "plugin/aiqt-hooks/hooks/hooks.json"
HOOK_TARGET = "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/aiqt_hooks.py"
# The one accepted hook registration, as tools/gen_hooks.py writes it: "command" is exactly HOOK_COMMAND and
# "args" is exactly HOOK_ARGS followed by one mode.
HOOK_COMMAND = "python3"
HOOK_ARGS = ["-I", HOOK_TARGET]
# The entries that carry the pinned guard: the canonical file and its OPF copy, this gate (leg 1 runs first in
# main), the CLI copies, the _entry() copy, the --self-test-first copy and the two dispatcher copies.
SELF_ENTRIES = frozenset((CANONICAL_REL, LEGACY_PROBE_REL, COVERAGE_REL)
                         + tuple(rel for rel, _name in CLI_COPIES + ENTRY_COPIES + SELF_TEST_FIRST_COPIES)
                         + HOOK_COPIES)
CLI_ENTRY = 'sys.exit(_child_status_refusal_exit("{}") or main())'
# The entries that are not CLI_ENTRY, by basename. opf.py runs the guard first inside _main_exit, which ends the
# process by raising SystemExit itself (code opf loads can replace sys.exit); a refusal still ends the process at
# once with its own line and exit 2.
CLI_ENTRY_BY_NAME = {"opf.py": '_main_exit(lambda: _child_status_refusal_exit("opf.py") or main())'}
# Such an entry hands the guard to _main_exit inside a lambda, so the guard runs only if _main_exit calls its
# argument: the module's one top-level MAIN_EXIT is an undecorated function with exactly MAIN_EXIT_DEF's
# parameters, and its first statement after the docstring is a try whose body is exactly MAIN_EXIT_CALL. The
# entry line calls it by name, so that def is the module's one binding of MAIN_EXIT, and it holds no yield, so
# a call runs its body.
MAIN_EXIT = "_main_exit"
MAIN_EXIT_DEF = "def _main_exit(main):\n    pass\n"
MAIN_EXIT_CALL = "status = main()"
# The CLI copies that are opf/tools self_test modules: opf.py's aggregator requires their __main__ block to start
# with its canonical --self-test statement (SELF_TEST_ENTRY, opf.py's _ENTRY_STATEMENT), so their __main__ body is
# exactly that statement then the CLI entry line, and the guard call SELF_TEST_GUARD is the first statement of
# self_test() after its docstring, so the --self-test path refuses too.
SELF_TEST_COPIES = ("opf/tools/_opf_adopt_complete.py", "opf/tools/_opf_adopt_state.py",
                    "opf/tools/_opf_import_complete.py", "opf/tools/check_opf_selftest_execution.py")
SELF_TEST_ENTRY = 'if sys.argv[1:] == ["--self-test"]:\n    sys.exit(self_test())\n'
SELF_TEST_GUARD = '_child_status_refusal_exit("{}")'
# The file whose _ENTRY_STATEMENT SELF_TEST_ENTRY copies: it must bind that name once, at the top level, to a string
# that parses to the statement SELF_TEST_ENTRY parses to (entry_statement_finding), so the two cannot drift apart.
ENTRY_STATEMENT_REL = "opf/tools/opf.py"
HOOK_ANCHOR = "is_fail_open = HANDLER_EVENT[handler_name] in FAIL_OPEN_EVENTS or is_note_only"
HOOK_BLOCK = """unobservable = _child_status_refusal()
if unobservable is not None:
    if not is_fail_open:
        _stderr_note("aiqt_hooks: {}: {}, so a failed child would read as a success; failing closed"
                     .format(handler_name, unobservable))
        return 2
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    restored = _child_status_refusal()
    if restored is not None:
        try:
            return _dispatcher_fail_open_warn(handler_name, "child exit status unobservable: " + restored)
        except BaseException:
            return 0
    _stderr_note("aiqt_hooks: {}: {}; SIGCHLD restored to SIG_DFL for this hook process and the probe "
                 "then read its child's status".format(handler_name, unobservable))
"""
LOCAL_RUNNER = check_ci_parity.LOCAL_SOURCE
OPF_RUNNER = check_ci_parity.STANDALONE_SOURCE
RUNNER_PROBES = ((LOCAL_RUNNER, 'run_gate "child-status" python3 -I -B ' + CANONICAL_REL),
                 (OPF_RUNNER, 'run_gate "child-status" python3 -I -B "$here/_child_status.py"'))
WORKFLOWS_REL = ".github/workflows"
# The probe step, exactly: these keys in this order with these values, and no other key.
PROBE_STEP = (("name", "Child exit status observable (before any gate)"), ("shell", "bash"),
              ("run", "python3 -I -B " + CANONICAL_REL))
# The host-patch jobs, the one workflow they live in and the Python host pin step, exactly:
# tools/check_python_host_pin.py holds that step as the one right after each of these jobs' setup-python
# step, so in these jobs of HOST_PATCH_WORKFLOW only, exactly that step may stand between setup-python and
# the probe, and the probe step right after it is HOST_PROBE_STEP, the probe with the name that placement
# makes true. The exception is keyed on the workflow path and the job id together, so a job with any of these
# ids in any other workflow gets the plain reading; the exactness of both steps is the bound. The jobs are the
# OPF job, the git-fixture-env core job, then each shard job of the three git-fixture-env config lanes:
# HOST_PATCH_SHARDS maps each lane's suite id to its shard count N, and shard K of N runs as job
# <suite id>-shard-K-host-patch.
HOST_PATCH_WORKFLOW = WORKFLOWS_REL + "/quality.yml"
HOST_PATCH_SHARDS = {"git-fixture-env-config-combined": 12, "git-fixture-env-config-malformed": 12,
                     "git-fixture-env-config-system": 19}
HOST_PATCH_JOBS = ("opf-host-patch", "git-fixture-env-core-host-patch",
                   *("{}-shard-{}-host-patch".format(lane, shard) for lane, count in HOST_PATCH_SHARDS.items()
                     for shard in range(1, count + 1)))
HOST_PIN_STEP = (("name", "Python host pin"), ("shell", "bash"),
                 ("run", "python3 -I -B tools/check_python_host_pin.py"))
HOST_PROBE_STEP = (("name", "Child exit status observable (after the host pin gate)"), ("shell", "bash"),
                   ("run", "python3 -I -B " + CANONICAL_REL))
# The scope job of that same workflow runs its fast-lane decision step between setup-python and the
# probe: the decision must run before any step that runs the checkout's own code (the probe runs
# tools/_child_status.py from the checkout), and tools/check_ci_parity.py pins that job's whole
# body (SCOPE_JOB) line for line, so the exact body is that pin's bound. Here the step is matched by
# its key/value pairs (its env: block and run: block scalar read as nested values), in the scope job
# of HOST_PATCH_WORKFLOW only, and the probe step right after it is then SCOPE_PROBE_STEP, the probe
# with the name that placement makes true.
SCOPE_JOB_ID = "scope"
SCOPE_DECIDE_STEP = (("name", "Site fast-lane scope decision"), ("id", "decide"), ("shell", "bash"),
                     ("env", None), ("run", "|"))
SCOPE_PROBE_STEP = (("name", "Child exit status observable (after the scope decision)"), ("shell", "bash"),
                    ("run", "python3 -I -B " + CANONICAL_REL))
SETUP_PYTHON_USES = "actions/setup-python@"
JOBS_INDENT = 2
# The closed workflow grammar (read_workflow): a key line, and the one-line scalars a value may be (quoted and
# closed on its line, a flow sequence of plain words, or a plain scalar that starts with no indicator and holds
# no ': ' and no ' #').
KEY_LINE_RE = re.compile(r"([A-Za-z0-9_-]+):(?: (.*))?")
SINGLE_QUOTED_RE = re.compile(r"'(?:[^']|'')*'")
DOUBLE_QUOTED_RE = re.compile(r'"(?:[^"\\]|\\.)*"')
FLOW_WORDS_RE = re.compile(r"\[[A-Za-z0-9_.-]+(?:, [A-Za-z0-9_.-]+)*\]")
PLAIN_INDICATORS = "-?:,[]{}#&*!|>'\"%@`"
PLAIN_BREAK_RE = re.compile(r":(?:\s|$)|\s#")
# An interpreter word: python with any path before it and any version or ABI letter after it (/usr/bin/python3,
# python3.14, python3.14t), not part of a longer word (setup-python, python-version, check_python_floor.py).
# Only PLAIN_INTERPRETERS are accepted in a workflow: the interpreter setup-python puts on PATH.
PYTHON_WORD_RE = re.compile(r"(?<![\w.])(?<![A-Za-z0-9]-)(?:[^\s;|&()<>=]*/)?python[0-9.]*[a-z]?(?![\w.-])")
PLAIN_INTERPRETERS = ("python3", "python")
PY_LAUNCH_RE = re.compile(r"(?<![\w./-])python3?\s+(?:-[A-Za-z]+\s+)*([A-Za-z0-9_./-]+\.py)(?![\w.])")
PY_WORD_RE = re.compile(r"[A-Za-z0-9_./${}:-]*\.py(?![\w.])")
EXTRA_SHELL_LAUNCHERS = ("opf/enforcement/precommit/pre-commit", "opf/enforcement/ci/github-actions.yml")
# A shell word's override default (${NAME:-default}), the prefixes that name the launcher's own directory, and
# the only assignments that bind here to it (the second through dir, itself bound once as DIR_BINDING).
SHELL_DEFAULT_RE = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*:?-")
HERE_PREFIXES = ("$here/", "${here}/")
HERE_BINDINGS = ('here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)', 'here=$(CDPATH= cd -- "$dir" && pwd)')
DIR_BINDING = 'dir=$(dirname -- "$0")'
HERE_ASSIGN_RE = re.compile(r"(?<![\w$])here=")
DIR_ASSIGN_RE = re.compile(r"(?<![\w$])dir=")
SPAWN_MODULES = ("subprocess", "multiprocessing", "pty", "_posixsubprocess")
SPAWN_SUBMODULES = ("asyncio.subprocess", "concurrent.futures.process")
OS_MODULES = ("os", "posix")
OS_SPAWN_RE = re.compile(r"fork|forkpty|wait[34]?|waitid|waitpid|system|popen|posix_spawnp?|spawn[lv]p?e?|"
                         r"exec[lv]p?e?")
# Spawn names counted wherever they appear: the asyncio functions and loop methods, and the process pool.
SPAWN_NAMES = frozenset(("create_subprocess_exec", "create_subprocess_shell", "subprocess_exec", "subprocess_shell",
                         "ProcessPoolExecutor"))
SPAWN_NAME_PACKAGES = ("asyncio", "concurrent")
DYNAMIC_NAMES = frozenset(("__import__", "exec", "eval"))
# Load calls counted as an attribute, a bare name or a from-import alias: the importlib and runpy loaders and the
# resolvers that turn a dotted string into a module attribute (pkgutil.resolve_name, pydoc.locate).
DYNAMIC_ATTRS = frozenset(("__import__", "import_module", "spec_from_file_location", "exec_module", "load_module",
                           "run_path", "run_module", "resolve_name", "locate"))
LOCAL_DIRS = ("tools", "opf/tools")
CHILD_TIMEOUT = 120

# Stage 1 keeps the direct-launch check off; it turns on, with DIRECT_LAUNCH_RESIDUAL emptied in the same
# change, once the Python-floor prelude refuses an ignored SIGCHLD in every entry point.
DIRECT_LAUNCH_CHECK = False
# Every entry point that reads a child's exit status and carries no guard of its own, sorted: a direct launch of
# it from an ignoring parent is unguarded. Computed by this gate's own classification and reviewed. No existing
# entry leaves it except by gaining a guard, and stage 2 empties it; until then a NEW entry point that the
# classification places here is added in the change that creates it, named in that change's review. Added
# since the list was first computed: tools/build_plugin_release.py (packaging change 3; this gate places it here
# through its imports, gen_skill among them), tools/check_finding_dispositions.py (it reads the exit status of
# git and of the backlog enumerator it launches), tools/selftest_plugin_release_contract.py (split plan S; this
# gate places it here through its imports, gen_skill and the builder among them), tools/build_adopted_min.py
# (it launches nothing itself; this gate places it here through its imports, gen_rules and gen_claude),
# tools/selftest_commonmark_conformance.py (it reads the exit status of the interpreters --interpreters names),
# and tools/selftest_commonmark_headings.py (it reads the exit status of the users of the parser it runs).
DIRECT_LAUNCH_RESIDUAL = (
    ".github/check_cited_standards_contract.py",
    ".preview/char-policy-write.py",
    ".preview/clock-inject.py",
    ".preview/constraint-reread.py",
    ".preview/future-stamp-write.py",
    ".preview/pattern-self-match.py",
    ".preview/record-remove-check.py",
    ".preview/rerun-pass-check.py",
    ".preview/stamp-truth-stop.py",
    ".preview/unbounded-wait.py",
    ".preview/ungated-record.py",
    "opf/tools/_opf_absorb.py",
    "opf/tools/_opf_adopt.py",
    "opf/tools/_opf_adopt_apply.py",
    "opf/tools/_opf_adopt_discover.py",
    "opf/tools/_opf_adopt_hook.py",
    "opf/tools/_opf_adopt_observe.py",
    "opf/tools/_opf_adopt_plan.py",
    "opf/tools/_opf_changelog.py",
    "opf/tools/_opf_check.py",
    "opf/tools/_opf_emit.py",
    "opf/tools/_opf_fuzz.py",
    "opf/tools/_opf_import_batch.py",
    "opf/tools/_opf_init.py",
    "opf/tools/_opf_init_operation.py",
    "opf/tools/_opf_init_substrate.py",
    "opf/tools/_opf_observe.py",
    "opf/tools/_opf_oplock.py",
    "opf/tools/_opf_pack_manifest.py",
    "opf/tools/_opf_record.py",
    "opf/tools/_opf_release.py",
    "opf/tools/_opf_release_history.py",
    "opf/tools/_opf_schema.py",
    "opf/tools/_opf_store.py",
    "opf/tools/_opf_views.py",
    "opf/tools/_opf_worklog.py",
    "opf/tools/_opf_worklog_regressions.py",
    "opf/tools/_opf_write_guard.py",
    "opf/tools/check_opf_doctor.py",
    "opf/tools/check_opf_drift.py",
    "opf/tools/check_opf_homes.py",
    "opf/tools/check_opf_init.py",
    "opf/tools/check_opf_init_contract.py",
    "opf/tools/check_opf_init_observe.py",
    "opf/tools/check_opf_init_p0.py",
    "opf/tools/check_opf_init_qa.py",
    "opf/tools/check_opf_prompt_pack.py",
    "opf/tools/check_opf_record.py",
    "opf/tools/selftest_commonmark_conformance.py",
    "tools/_entry_restore_selftest.py",
    "tools/_qa_adapter.py",
    "tools/aei_backlog_md.py",
    "tools/aiqt_corpus.py",
    "tools/audit_reference.py",
    "tools/build_adopted_min.py",
    "tools/build_plugin_release.py",
    "tools/check_applies.py",
    "tools/check_artifact_checksums.py",
    "tools/check_branch_root.py",
    "tools/check_brief_capability.py",
    "tools/check_byte_canon.py",
    "tools/check_ci_parity.py",
    "tools/check_clauses.py",
    "tools/check_crosswalk.py",
    "tools/check_entry_guard.py",
    "tools/check_finding_dispositions.py",
    "tools/check_footer.py",
    "tools/check_gensrc_failclose.py",
    "tools/check_git_option_table.py",
    "tools/check_hooks_preview.py",
    "tools/check_instruction_budget.py",
    "tools/check_internal_names.py",
    "tools/check_license_qualification.py",
    "tools/check_manifest.py",
    "tools/check_mappings.py",
    "tools/check_mistakes_register.py",
    "tools/check_msg_leaks.py",
    "tools/check_newtab.py",
    "tools/check_no_dashes.py",
    "tools/check_opf_standalone_closure.py",
    "tools/check_overclaim.py",
    "tools/check_portability.py",
    "tools/check_python_floor.py",
    "tools/check_python_host_pin.py",
    "tools/check_python_launcher_isolation.py",
    "tools/check_record_drift.py",
    "tools/check_record_sections.py",
    "tools/check_reference_facts.py",
    "tools/check_release_build.py",
    "tools/check_release_cut.py",
    "tools/check_release_delta.py",
    "tools/check_rule_placement.py",
    "tools/check_selftest_removal.py",
    "tools/check_site.py",
    "tools/check_sized_instructions.py",
    "tools/check_standards_currency.py",
    "tools/check_standards_urls_live.py",
    "tools/check_version_monotonicity.py",
    "tools/ci_build_bash.py",
    "tools/ci_site_scope.py",
    "tools/conformance.py",
    "tools/doctor.py",
    "tools/gen_adapters.py",
    "tools/gen_agents.py",
    "tools/gen_claude.py",
    "tools/gen_cursor.py",
    "tools/gen_draft_site.py",
    "tools/gen_enforceability.py",
    "tools/gen_enforcement_register.py",
    "tools/gen_first_pin_demo.py",
    "tools/gen_hooks.py",
    "tools/gen_manifest.py",
    "tools/gen_mappings.py",
    "tools/gen_reference_facts.py",
    "tools/gen_renderers.py",
    "tools/gen_rules.py",
    "tools/gen_skill.py",
    "tools/gen_worker_pack.py",
    "tools/import_cwe.py",
    "tools/measure_hook_latency.py",
    "tools/migrate.py",
    "tools/orch_register.py",
    "tools/pin.py",
    "tools/selftest_aiqt_corpus.py",
    "tools/selftest_aiqt_hooks.py",
    "tools/selftest_ci_status.py",
    "tools/selftest_commonmark_conformance.py",
    "tools/selftest_commonmark_headings.py",
    "tools/selftest_gate_record.py",
    "tools/selftest_git_fixture_env.py",
    "tools/selftest_git_fixture_env_config_combined.py",
    "tools/selftest_git_fixture_env_config_malformed.py",
    "tools/selftest_git_fixture_env_config_system.py",
    "tools/selftest_git_fixture_env_core.py",
    "tools/selftest_orch_hooks.py",
    "tools/selftest_plugin_release_contract.py",
)

# Run-time code loads reviewed by hand: (file, the exact text (ast.unparse) of every load call the scan sees in
# it, sorted, the repository files those calls load, which the scan then follows as imports, and what is
# loaded). The call text carries a literal load target, so a file whose load calls or literal targets differ
# from its row is unreviewed again (cannot-evaluate when nothing else in it reads a child's status), and a row
# that no longer matches its file is a stale finding. A target held in a variable or computed is pinned only by
# the expression the call spells: a changed assignment, argument or computation leaves the row reviewed, and the
# scan follows the row's targets, not the new one (R13; the self-test shows this limit).
DYNAMIC_LOADS_REVIEWED = (
    ("opf/tools/check_opf_init_contract.py", (),
     ("opf/tools/_opf_init_contract.py",), "runpy.run_path of opf/tools/_opf_init_contract.py inside the child "
     "script it launches, a string the scan does not parse"),
    ("tools/_selftest_exit_report.py", ("loader.exec_module(main)",), (),
     "the registered runner named in its own argv, run as __main__ by _bootstrap_main, which only the execution "
     "gate's launch shim calls; every registered runner is an entry point classified on its own, so the row "
     "follows nothing"),
    ("tools/check_opf_enforce_platforms.py",
     ("importlib.util.spec_from_file_location('_opf_enforce_platforms_hook', str(path))",
      "spec.loader.exec_module(module)"),
     ("opf/enforcement/claude/pretooluse_deny.py",), "the Claude Code deny hook, loaded and never run"),
    ("tools/check_python_host_pin.py",
     ("importlib.util.spec_from_file_location(name, base / (name + '.py'))", "spec.loader.exec_module(module)"),
     ("tools/check_python_floor.py", "tools/check_python_host_pin.py"),
     "its own source, whole or with one check changed, and the python-floor gate's source for the names it "
     "shares, loaded in its self-test"),
    ("tools/_selftest_exit_report.py", ("loader.exec_module(main)",), (),
     "the registered self-test runner, loaded as __main__ by _bootstrap_main only in the child the execution "
     "gate launches, never in a process that imports this module to arm its report"),
    ("tools/gen_crosswalk.py",
     ("importlib.util.spec_from_file_location('_crosswalk_fdopen_flip_' + flip_path.stem, flip_path)",
      "spec.loader.exec_module(reverted)"),
     ("tools/gen_crosswalk.py",), "its own source with one writer flipped, loaded in its self-test"),
)

CannotEvaluate = check_entry_guard.CannotEvaluate


def _read(root, rel):
    """One input's bytes, opened non-blocking without following a final symlink, regular files only."""
    return check_entry_guard._read_regular(Path(root) / rel, rel)


def _text(root, rel):
    """A runner or workflow, through the parity gate's one byte-level reader (printable ASCII, tab, newline)."""
    text, diagnostic = check_ci_parity.read_runner_text(Path(root) / rel, rel, reader=lambda path: _read(root, rel))
    if diagnostic is not None:
        raise CannotEvaluate("{}: {}".format(rel, diagnostic.message))
    return text


def _decoded(data, rel):
    """hooks.json or a shell launcher as strict UTF-8: a byte that does not decode is cannot-evaluate, never
    replaced."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CannotEvaluate("{}: not UTF-8 (byte {})".format(rel, exc.start))


def _listdir(root, rel, listdir=os.listdir):
    """The sorted names in one directory; a directory that cannot be listed is cannot-evaluate."""
    try:
        return sorted(listdir(Path(root) / rel))
    except OSError as exc:
        raise CannotEvaluate("{}: cannot be listed ({})".format(rel, type(exc).__name__))


def _parse(data, rel):
    try:
        return ast.parse(data, filename=rel)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise CannotEvaluate("{}: does not parse ({})".format(rel, type(exc).__name__))


# ------------------------------------------------------------------------------------- legs 2 and 3: copies

def _top_definitions(tree, name):
    found = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name:
            found.append(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(target, ast.Name) and target.id == name for target in targets):
                found.append(node)
    return found


# The form each binding _bindings finds is named by in a finding: a def or class by its kind, and a stored or
# deleted name by the statement or walrus it is a target of.
DEF_FORMS = {"FunctionDef": "def", "AsyncFunctionDef": "async def", "ClassDef": "class"}
TARGET_FORMS = {"Assign": "an assignment", "AugAssign": "an augmented assignment",
                "AnnAssign": "an annotated assignment", "For": "a for target", "AsyncFor": "a for target",
                "With": "a with-as target", "AsyncWith": "a with-as target", "NamedExpr": "a walrus (:=)",
                "Delete": "a del", "TypeAlias": "a type alias"}


def _binding_forms(node, owner, name):
    """The form of each binding of name that one module-scope node makes (owner is the statement or walrus it
    sits in), one per binding."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        article = "a decorated " if node.decorator_list else "an " if isinstance(node, ast.AsyncFunctionDef) else "a "
        return [article + DEF_FORMS[type(node).__name__]] if node.name == name else []
    if isinstance(node, ast.Name):
        stored = node.id == name and isinstance(node.ctx, (ast.Store, ast.Del))
        return [TARGET_FORMS.get(type(owner).__name__, "a target")] if stored else []
    if isinstance(node, ast.Import):
        return ["an import" for alias in node.names if (alias.asname or alias.name.partition(".")[0]) == name]
    if isinstance(node, ast.ImportFrom):
        return ["a star import" if alias.name == "*" else "a from-import" for alias in node.names
                if (alias.asname or alias.name) in (name, "*")]
    if isinstance(node, ast.ExceptHandler):
        return ["an except-as name"] if node.name == name else []
    if isinstance(node, (ast.MatchAs, ast.MatchStar, ast.MatchMapping)):
        return ["a match capture"] if (node.rest if isinstance(node, ast.MatchMapping) else node.name) == name else []
    return []


def _bindings(tree, name):
    """Every binding of name at module scope, as (line, form) in line order. The walk reads every node that runs
    in the module's own scope: nested if, try, with, for, while and match blocks, and the decorators, defaults,
    annotations and bases of a def, lambda or class, but no function or lambda body and no comprehension's own
    plain targets; a class body is read for stores only. It counts a def, async def or class so named, each Name
    stored or deleted (an assignment, augmented or annotated assignment, for, with-as, walrus or del target,
    tuple, list and starred targets included, or a type alias), each import or from-import alias that binds it
    (a star import counts, as it may), an except-as or match name, and each global declaration of name anywhere
    in the file. Every store to or delete of an attribute or a subscript at module scope or in a class body is
    counted for every name: through an alias it can reach the module namespace or the function itself, so the
    walk cannot classify it. A binding made by a call, inside a function body other than through a global
    declaration, or from another module is not seen."""
    found = [(node.lineno, "a global declaration") for node in ast.walk(tree)
             if isinstance(node, ast.Global) and name in node.names]
    stack = [(tree, None, False)]
    while stack:
        node, owner, in_class = stack.pop()
        if isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, (ast.Store, ast.Del)):
            found.append((node.lineno, "a store the walk cannot classify ({})".format(ast.unparse(node))))
        elif not in_class:
            found.extend((node.lineno, form) for form in _binding_forms(node, owner, name))
        owner = node if isinstance(node, (ast.stmt, ast.NamedExpr)) else owner
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            children = node.decorator_list + [node.args] + ([node.returns] if node.returns else [])
        elif isinstance(node, ast.ClassDef):
            children = node.decorator_list + node.bases + node.keywords
            stack.extend((statement, statement, True) for statement in node.body)
        elif isinstance(node, ast.Lambda):
            children = [node.args]
        elif isinstance(node, ast.comprehension):
            children, targets = [node.iter] + node.ifs, [node.target]
            while targets:
                target = targets.pop()
                if isinstance(target, (ast.Tuple, ast.List)):
                    targets.extend(target.elts)
                elif isinstance(target, ast.Starred):
                    targets.append(target.value)
                elif not isinstance(target, ast.Name):
                    children.append(target)
        else:
            children = list(ast.iter_child_nodes(node))
        stack.extend((child, owner, in_class) for child in children)
    return sorted(found)


def _forms(bindings):
    return ", ".join("{} (line {})".format(form, line) for line, form in bindings) or "none"


def template(canonical):
    """{name: ast.dump} of the canonical definitions; a canonical file without exactly one of each cannot be
    evaluated."""
    out = {}
    for name in CANONICAL_NAMES:
        nodes = _top_definitions(canonical, name)
        if len(nodes) != 1:
            raise CannotEvaluate("{}: the canonical {} is defined {} times".format(CANONICAL_REL, name, len(nodes)))
        out[name] = ast.dump(nodes[0])
    return out


def copy_findings(rel, tree, tmpl, names):
    """Each name's inline copy is bound exactly once at module scope (_bindings), by one top-level definition,
    undecorated and AST-identical to the canonical one."""
    out = []
    for name in names:
        bindings = _bindings(tree, name)
        nodes = _top_definitions(tree, name)
        if len(bindings) != 1 or len(nodes) != 1:
            out.append("{}: the inline copy of {} is bound {} times at module scope ({}), not once by one top-level "
                       "definition".format(rel, name, len(bindings), _forms(bindings)))
        elif getattr(nodes[0], "decorator_list", None):
            out.append("{}: the inline copy of {} is decorated, so the name need not hold the function".format(
                rel, name))
        elif ast.dump(nodes[0]) != tmpl[name]:
            out.append("{}: the inline copy of {} differs from {}".format(rel, name, CANONICAL_REL))
    return out


def legacy_identity_finding(canonical, legacy):
    """None when the OPF copy's bytes (LEGACY_PROBE_REL) equal the canonical file's; otherwise a finding naming the
    first byte offset at which they differ (the shorter length when one is a prefix of the other)."""
    if legacy == canonical:
        return None
    offset = next((index for index, (left, right) in enumerate(zip(canonical, legacy)) if left != right),
                  min(len(canonical), len(legacy)))
    return "{}: differs from {} at byte {}; the two copies must stay byte-identical while both exist".format(
        LEGACY_PROBE_REL, CANONICAL_REL, offset)


def legacy_place_finding(root):
    """None when neither probe copy lies below a symbolic link under root; otherwise a finding naming the first
    that does. A link in a folder above one copy can make it the other copy's file, which the byte check would
    pass; a final link is refused already when the copy is read."""
    root = Path(root)
    for rel in (CANONICAL_REL, LEGACY_PROBE_REL):
        if (root / rel).resolve() != root.resolve() / rel:
            return "{}: lies below a symbolic link; the two probe copies must stay files of their own".format(rel)
    return None


def cli_entry(name):
    """The CLI entry line of the entry point named name: its CLI_ENTRY_BY_NAME row, or else CLI_ENTRY."""
    return CLI_ENTRY_BY_NAME.get(name, CLI_ENTRY.format(name))


def cli_entry_finding(rel, tree, name, exact=True):
    """None when the module's __main__ body is exactly the CLI entry line (or, with exact false, ends in it) and,
    for a CLI_ENTRY_BY_NAME entry, its _main_exit calls its argument first (main_exit_finding)."""
    block = tree.body[-1] if tree.body and check_entry_guard._is_guard(tree.body[-1]) else None
    want = ast.dump(ast.parse(cli_entry(name)).body[0])
    if (block is None or not block.body or ast.dump(block.body[-1]) != want
            or (exact and len(block.body) != 1)):
        return "{}: its __main__ entry is not {}{}".format(rel, "exactly " if exact else "ending in ",
                                                          cli_entry(name))
    return main_exit_finding(rel, tree) if name in CLI_ENTRY_BY_NAME else None


def _yields(function):
    """Whether function's own scope holds a yield or yield from, which makes it a generator whose call runs none of
    its body. A nested function's or lambda's body is its own scope and is not read; its decorators and defaults,
    which this scope evaluates, are."""
    stack = list(function.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            return True
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            stack += (getattr(node, "decorator_list", []) + node.args.defaults
                      + [default for default in node.args.kw_defaults if default is not None])
        else:
            stack.extend(ast.iter_child_nodes(node))
    return False


def main_exit_finding(rel, tree):
    """None when the module's MAIN_EXIT calls its argument first and is what the entry line calls: one undecorated
    top-level function with exactly MAIN_EXIT_DEF's parameters, whose first statement after the docstring is a
    try whose body is exactly MAIN_EXIT_CALL, whose own scope holds no yield (_yields), and which is the module's
    one binding of MAIN_EXIT at module scope (_bindings; a rebinding through a computed name is residual R16)."""
    nodes = _top_definitions(tree, MAIN_EXIT)
    function = nodes[0] if len(nodes) == 1 and isinstance(nodes[0], ast.FunctionDef) else None
    body = [] if function is None else function.body[1 if ast.get_docstring(function) is not None else 0:]
    want = [ast.dump(statement) for statement in ast.parse(MAIN_EXIT_CALL).body]
    if (function is None or function.decorator_list
            or ast.dump(function.args) != ast.dump(ast.parse(MAIN_EXIT_DEF).body[0].args)
            or not body or not isinstance(body[0], ast.Try)
            or [ast.dump(statement) for statement in body[0].body] != want):
        return "{}: {} does not call its argument first (one top-level {} whose first statement after its " \
               "docstring is a try whose body is exactly {})".format(rel, MAIN_EXIT, MAIN_EXIT_DEF.split(":", 1)[0],
                                                                     MAIN_EXIT_CALL)
    if _yields(function):
        return "{}: {} holds a yield or yield from in its own scope, so it is a generator and a call runs none of " \
               "its body".format(rel, MAIN_EXIT)
    bindings = _bindings(tree, MAIN_EXIT)
    if len(bindings) != 1:
        return "{}: the module binds {} {} times at module scope ({}), not once by its one top-level def, so the " \
               "entry line may call something else".format(rel, MAIN_EXIT, len(bindings), _forms(bindings))
    return None


def entry_function_finding(rel, tree, name):
    """None when the module's __main__ body is exactly _entry(), _entry is bound exactly once at module scope
    (_bindings), by one undecorated top-level function with no parameters, and that function opens with exactly
    the guard call ENTRY_GUARD."""
    block = tree.body[-1] if tree.body and check_entry_guard._is_guard(tree.body[-1]) else None
    body = block.body if block is not None else []
    entry = ast.dump(ast.parse("_entry()").body[0])
    if len(body) != 1 or ast.dump(body[-1]) != entry:
        return "{}: its __main__ entry is not exactly _entry()".format(rel)
    bindings = _bindings(tree, "_entry")
    definitions = _top_definitions(tree, "_entry")
    if len(bindings) != 1 or len(definitions) != 1 or not isinstance(definitions[0], ast.FunctionDef):
        return "{}: _entry is bound {} times at module scope ({}), not once by one top-level function".format(
            rel, len(bindings), _forms(bindings))
    if definitions[0].decorator_list:
        return "{}: its _entry() is decorated, so the name need not hold the function".format(rel)
    if ast.dump(definitions[0].args) != ast.dump(ast.parse("def _entry():\n    pass\n").body[0].args):
        return "{}: its _entry() takes parameters, so a default could stand in for the guard".format(rel)
    guard = ast.dump(ast.parse(ENTRY_GUARD.format(name)).body[0])
    statements = [ast.dump(statement) for statement in definitions[0].body]
    if statements[:1] != [guard]:
        return "{}: its _entry() does not open with {}".format(rel, ENTRY_GUARD.format(name))
    return None


def self_test_first_finding(rel, tree, name):
    """None when the module's __main__ body is exactly SELF_TEST_FIRST and then the CLI entry line."""
    block = tree.body[-1] if tree.body and check_entry_guard._is_guard(tree.body[-1]) else None
    expected = [ast.dump(statement) for statement in ast.parse(SELF_TEST_FIRST + CLI_ENTRY.format(name)).body]
    if block is None or [ast.dump(statement) for statement in block.body] != expected:
        return "{}: its __main__ entry is not exactly the --self-test statement and then {}".format(
            rel, CLI_ENTRY.format(name))
    return None


def self_test_entry_finding(rel, tree, name):
    """None when the module's __main__ body is exactly SELF_TEST_ENTRY then the CLI entry line, self_test is bound
    once at module scope (_bindings), by one undecorated top-level def, so the self_test() the entry calls is
    that def, and that def starts, after any docstring, with the guard call naming it."""
    block = tree.body[-1] if tree.body and check_entry_guard._is_guard(tree.body[-1]) else None
    want = [ast.dump(statement) for statement in ast.parse(SELF_TEST_ENTRY + CLI_ENTRY.format(name)).body]
    if block is None or [ast.dump(statement) for statement in block.body] != want:
        return "{}: its __main__ entry is not exactly the --self-test statement then {}".format(
            rel, CLI_ENTRY.format(name))
    tests = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "self_test"]
    if len(tests) != 1 or tests[0].decorator_list or len(_bindings(tree, "self_test")) != 1:
        return ("{}: self_test is not bound once, by one undecorated top-level def, so the self_test() its entry "
                "calls may not start with {}".format(rel, SELF_TEST_GUARD.format(name)))
    body = tests[0].body
    if ast.get_docstring(tests[0], clean=False) is not None:
        body = body[1:]
    guard = ast.dump(ast.parse(SELF_TEST_GUARD.format(name)).body[0])
    if not body or ast.dump(body[0]) != guard:
        return "{}: its self_test() does not start with {}".format(rel, SELF_TEST_GUARD.format(name))
    return None


def entry_statement_finding(rel, tree):
    """None when the module binds _ENTRY_STATEMENT once at module scope (_bindings), at the top level, to a string
    that parses to the statement SELF_TEST_ENTRY parses to."""
    nodes = _top_definitions(tree, "_ENTRY_STATEMENT")
    value = (nodes[0].value if len(nodes) == 1 and isinstance(nodes[0], (ast.Assign, ast.AnnAssign))
             and len(_bindings(tree, "_ENTRY_STATEMENT")) == 1 else None)
    try:
        same = (isinstance(value, ast.Constant) and type(value.value) is str
                and ast.dump(ast.parse(value.value)) == ast.dump(ast.parse(SELF_TEST_ENTRY)))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        same = False
    if not same:
        return "{}: its _ENTRY_STATEMENT is not one top-level string that parses to SELF_TEST_ENTRY {!r}".format(
            rel, SELF_TEST_ENTRY)
    return None


def cli_copy_findings(load, tmpl):
    """Legs 2 and 3 for every CLI_COPIES entry, each read through load(rel) as a parsed tree: its copy, its entry
    (self_test_entry_finding for a SELF_TEST_COPIES entry, cli_entry_finding for any other) and, for
    ENTRY_STATEMENT_REL, the pin of SELF_TEST_ENTRY to its _ENTRY_STATEMENT."""
    findings = []
    for rel, name in CLI_COPIES:
        tree = load(rel)
        findings.extend(copy_findings(rel, tree, tmpl, CANONICAL_NAMES))
        finding = (self_test_entry_finding(rel, tree, name) if rel in SELF_TEST_COPIES
                   else cli_entry_finding(rel, tree, name))
        findings.extend([finding] if finding else [])
        finding = entry_statement_finding(rel, tree) if rel == ENTRY_STATEMENT_REL else None
        findings.extend([finding] if finding else [])
    return findings


def hook_block_finding(rel, tree):
    mains = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main"]
    if len(mains) != 1:
        return "{}: {} top-level main() definitions, not one".format(rel, len(mains))
    body = mains[0].body
    anchor = ast.dump(ast.parse(HOOK_ANCHOR).body[0])
    at = [index for index, statement in enumerate(body) if ast.dump(statement) == anchor]
    if len(at) != 1:
        return "{}: main() holds the is_fail_open assignment {} times, not once".format(rel, len(at))
    want = [ast.dump(statement) for statement in ast.parse(HOOK_BLOCK).body]
    got = [ast.dump(statement) for statement in body[at[0] + 1:at[0] + 1 + len(want)]]
    if got != want:
        return "{}: main() does not hold the child-status block right after its is_fail_open assignment".format(rel)
    return None


# ---------------------------------------------------------------------------------------- leg 4: launchers

def _text_names_python(text):
    """True when text holds an interpreter word or a .py word, wherever a # sits in it."""
    return bool(PYTHON_WORD_RE.search(text) or PY_WORD_RE.search(text))


def _names_python(line):
    """True when a runner line names Python (_text_names_python). Only a whole-line comment is skipped; a # later
    in the line can sit inside a word or a quoted string, where it starts no comment, so the whole line is
    read."""
    if line.lstrip().startswith("#"):
        return False
    return _text_names_python(line)


def runner_first_gate_finding(rel, text, probe_line):
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith('run_gate "'):
            if line.split() != probe_line.split():
                return "{}: the first gate line is {!r}, not the child-status probe {!r}".format(
                    rel, line.strip(), probe_line)
            return None
        if _names_python(line):
            return "{}:{}: a Python launch above the child-status probe".format(rel, number)
    return "{}: no run_gate line".format(rel)


class _OutsideGrammar(Exception):
    """A workflow line the closed grammar does not classify; args are (line index, what the line is)."""


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _next_line(lines, at):
    """The index of the first line from at that is neither blank nor a whole-line comment (outside a literal block
    scalar, a # line is a YAML comment)."""
    while at < len(lines) and (not lines[at].strip() or lines[at].lstrip(" ").startswith("#")):
        at += 1
    return at


def _scalar_ok(value):
    """True when value is a one-line scalar the grammar reads: quoted and closed on its line, a flow sequence of
    plain words, or a plain scalar with no indicator first, no ': ', no ' #' and no space at either end."""
    if value[:1] == "'":
        return bool(SINGLE_QUOTED_RE.fullmatch(value))
    if value[:1] == '"':
        return bool(DOUBLE_QUOTED_RE.fullmatch(value))
    if value[:1] == "[":
        return bool(FLOW_WORDS_RE.fullmatch(value))
    return (bool(value) and value == value.strip() and value[0] not in PLAIN_INDICATORS
            and not PLAIN_BREAK_RE.search(value))


def _block(lines, at, indent):
    """(node, next index) for the block whose first line, lines[at], sits at indent: a sequence when that line is a
    '- ' item, else a mapping."""
    if lines[at][indent:].startswith("- "):
        return _sequence(lines, at, indent)
    return _mapping(lines, at, indent)


def _mapping(lines, at, indent, first=None):
    """(("map", indent, entries), next index) for the key lines at indent from lines[at]; first is the (index,
    text) of a key that shares a '- ' item's line. Each entry is (index, key, value, child): a one-line scalar
    value, a literal block scalar (value "|" and its ("text", None, lines) child), a nested block (value None)
    or nothing."""
    entries, keys = [], set()
    while True:
        if first is not None:
            (index, text), first = first, None
        else:
            at = _next_line(lines, at)
            if at == len(lines) or _indent(lines[at]) < indent:
                return ("map", indent, entries), at
            if _indent(lines[at]) > indent:
                raise _OutsideGrammar(at, "a line deeper than the keys around it (a continued scalar or a misplaced "
                                          "key)")
            index, text, at = at, lines[at][indent:], at + 1
        match = KEY_LINE_RE.fullmatch(text)
        if match is None:
            raise _OutsideGrammar(index, "not a key line at the indentation of the keys around it")
        key, value = match.groups()
        if key in keys:
            raise _OutsideGrammar(index, "a repeated key {}".format(key))
        keys.add(key)
        child = None
        if value is None:
            after = _next_line(lines, at)
            if after < len(lines) and _indent(lines[after]) > indent:
                child, at = _block(lines, after, _indent(lines[after]))
        elif value == "|":
            child, at = _literal(lines, at, indent)
        elif not _scalar_ok(value):
            raise _OutsideGrammar(index, "a value that is not a one-line scalar or a literal block scalar (|)")
        entries.append((index, key, value, child))


def _sequence(lines, at, indent):
    """(("seq", indent, items), next index) for the '- ' items at indent from lines[at]: each item is a one-line
    scalar (index, None, value, None) or a mapping whose first key shares its line (index, None, None,
    mapping)."""
    items = []
    while True:
        at = _next_line(lines, at)
        if at == len(lines) or _indent(lines[at]) < indent:
            return ("seq", indent, items), at
        if not lines[at][indent:].startswith("- "):
            raise _OutsideGrammar(at, "not a '- ' item at the indentation of the items around it")
        index, body = at, lines[at][indent + 2:]
        if KEY_LINE_RE.fullmatch(body):
            child, at = _mapping(lines, at + 1, indent + 2, (index, body))
            items.append((index, None, None, child))
        elif _scalar_ok(body):
            items.append((index, None, body, None))
            at += 1
        else:
            raise _OutsideGrammar(index, "an item that is not a one-line scalar or a mapping")


def _literal(lines, at, indent):
    """(("text", None, lines), next index) for a literal block scalar whose key sits at indent: every following
    line that is blank or deeper, each an (index, line) read whole as text (a # line in it is text, not a
    comment), at one indentation set by its first non-blank line."""
    text, depth = [], None
    while at < len(lines):
        line = lines[at]
        if line.strip():
            if _indent(line) <= indent:
                break
            if depth is None:
                depth = _indent(line)
            elif _indent(line) < depth:
                raise _OutsideGrammar(at, "a literal block scalar line less indented than its first line")
        text.append((at, line))
        at += 1
    return ("text", None, text), at


def read_workflow(text):
    """The workflow's top-level ("map", 0, entries), every line read under the closed grammar; raises
    _OutsideGrammar naming the first line the grammar does not classify."""
    return _mapping(text.splitlines(), 0, 0)[0]


def _values(node):
    """(line index, text) of every value under node: each one-line scalar, and each line of a literal block
    scalar."""
    kind, _depth, body = node
    if kind == "text":
        return list(body)
    out = []
    for index, _key, value, child in body:
        if child is not None:
            out.extend(_values(child))
        elif value is not None:
            out.append((index, value))
    return out


def _workflow_jobs(top):
    """[(job id, job entries, steps)] under the top-level jobs: key, each step the entries of one '- ' item;
    raises _OutsideGrammar where jobs: does not hold a mapping at two spaces, a job is not a mapping, or steps:
    does not hold '- ' items that are each a mapping."""
    out = []
    for index, key, _value, child in top[2]:
        if key != "jobs":
            continue
        if child is None or child[0] != "map" or child[1] != JOBS_INDENT:
            raise _OutsideGrammar(child[2][0][0] if child is not None and child[2] else index,
                                  "jobs: does not hold a mapping of jobs at two spaces")
        for job_index, job, _job_value, body in child[2]:
            if body is None or body[0] != "map":
                raise _OutsideGrammar(job_index, "job {} does not hold a mapping".format(job))
            steps = []
            for steps_index, job_key, _steps_value, node in body[2]:
                if job_key != "steps":
                    continue
                if node is None or node[0] != "seq" or any(item[3] is None for item in node[2]):
                    raise _OutsideGrammar(steps_index, "steps: does not hold '- ' items that are each a mapping")
                steps = [item[3][2] for item in node[2]]
            out.append((job, body[2], steps))
    return out


def _step_pairs(step):
    return tuple((key, value) for _index, key, value, _child in step)


def workflow_findings(rel, text):
    """Findings for one workflow. A workflow outside the closed grammar (read_workflow, _workflow_jobs) is one
    finding, naming the first line the grammar does not classify, and nothing else in it is placed. Inside it,
    every value that names Python must sit in a step with a run: key after its job's one setup-python step and
    the probe step right after that, which is exactly PROBE_STEP; in a HOST_PATCH_JOBS job of the workflow
    HOST_PATCH_WORKFLOW only, the step right after setup-python may instead be exactly HOST_PIN_STEP, with
    exactly HOST_PROBE_STEP right after it; in the SCOPE_JOB_ID job of that workflow only, it may instead
    be the fast-lane decision step, matched as SCOPE_DECIDE_STEP, with exactly SCOPE_PROBE_STEP right
    after it; the
    job carries no continue-on-error, and every
    interpreter word is one of PLAIN_INTERPRETERS."""
    try:
        top = read_workflow(text)
        jobs = _workflow_jobs(top)
    except _OutsideGrammar as exc:
        return ["{}:{}: outside the workflow grammar the gate reads: {}".format(rel, exc.args[0] + 1, exc.args[1])]
    named = [(index, value) for index, value in _values(top) if _text_names_python(value)]
    out = ["{}:{}: names the interpreter {}, not the python3 or python setup-python puts on PATH".format(
        rel, index + 1, word) for index, value in named for word in PYTHON_WORD_RE.findall(value)
        if word not in PLAIN_INTERPRETERS]
    placed = set()
    for job, entries, steps in jobs:
        step_named = [[index for index, value in _values(("map", None, step)) if _text_names_python(value)]
                      for step in steps]
        placed.update(index for indexes in step_named for index in indexes)
        if not any(step_named):
            continue
        setups = [position for position, step in enumerate(steps) if any(
            key == "uses" and (value or "").startswith(SETUP_PYTHON_USES) for _index, key, value, _child in step)]
        if len(setups) != 1:
            out.append("{}: job {} launches Python with {} setup-python steps, not one".format(rel, job, len(setups)))
            continue
        probe = setups[0] + 1
        pin, want_probe, before = None, PROBE_STEP, "setup-python"
        if (rel == HOST_PATCH_WORKFLOW and job in HOST_PATCH_JOBS and probe < len(steps)
                and _step_pairs(steps[probe]) == HOST_PIN_STEP):
            pin, probe, want_probe = probe, probe + 1, HOST_PROBE_STEP
            before = "the Python host pin step"
        elif (rel == HOST_PATCH_WORKFLOW and job == SCOPE_JOB_ID and probe < len(steps)
                and _step_pairs(steps[probe]) == SCOPE_DECIDE_STEP):
            pin, probe, want_probe = probe, probe + 1, SCOPE_PROBE_STEP
            before = "the scope decision step"
        if probe == len(steps) or _step_pairs(steps[probe]) != want_probe:
            out.append("{}: job {}: the step right after {} is not the child-status probe step exactly "
                       "(its name, shell: bash and run, and no other key)".format(rel, job, before))
            continue
        if any(key == "continue-on-error" for _index, key, _value, _child in entries):
            out.append("{}: job {} launches Python and carries continue-on-error, which would mask a probe "
                       "failure".format(rel, job))
        for position, indexes in enumerate(step_named):
            if position < probe and position != pin:
                out.extend("{}:{}: job {}: names Python before the child-status probe step".format(
                    rel, index + 1, job) for index in indexes)
            elif position > probe and not any(key == "run" for _index, key, _value, _child in steps[position]):
                out.extend("{}:{}: job {}: names Python in a step with no run: key".format(rel, index + 1, job)
                           for index in indexes)
    out.extend("{}:{}: names Python outside the steps of every job".format(rel, index + 1)
               for index, _value in named if index not in placed)
    return out


def workflow_targets(text):
    """The .py files a workflow launches through an interpreter word, read in every value the grammar reads (a #
    inside a word and a literal block scalar's # line included); a workflow outside the grammar, already a
    finding, is read whole, line by line."""
    try:
        values = [value for _index, value in _values(read_workflow(text))]
    except _OutsideGrammar:
        values = text.splitlines()
    return {match.group(1) for value in values for match in PY_LAUNCH_RE.finditer(value)}


def _single_binding(lines, pattern, forms):
    """The form of the one assignment pattern finds on lines, or None (none, several, or another form; only
    a trailing || clause with no assignment in it may follow the form)."""
    found = [line.strip() for line in lines if pattern.search(line)]
    if len(found) != 1:
        return None
    form = next((form for form in forms if found[0].startswith(form)), None)
    rest = found[0][len(form):] if form is not None else None
    if rest is None or not (rest == "" or (rest.startswith(" || ") and "=" not in rest)):
        return None
    return form


def binds_here(text):
    """True when a launcher's non-comment lines bind here, once, to the launcher's own directory."""
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    form = _single_binding(lines, HERE_ASSIGN_RE, HERE_BINDINGS)
    if form == HERE_BINDINGS[1]:
        return _single_binding(lines, DIR_ASSIGN_RE, (DIR_BINDING,)) is not None
    return form is not None


def resolve_shell_word(launcher, word, here_bound):
    """The repository path a launcher's .py word names, as the launcher resolves it, or None: outside the
    repository or not resolvable."""
    default = SHELL_DEFAULT_RE.match(word)
    if default:
        word = word[default.end():]
    base = ""
    for prefix in HERE_PREFIXES:
        if word.startswith(prefix):
            if not here_bound:
                return None
            word, base = word[len(prefix):], posixpath.dirname(launcher)
            break
    if not word or word.startswith("/") or any(char in word for char in "${}"):
        return None
    path = posixpath.normpath(posixpath.join(base, word))
    if path == ".." or path.startswith("../"):
        return None
    return path


def shell_findings(rel, text, self_rels):
    """Every .py word on a non-comment line of a shell launcher must resolve to the exact repository path of a
    self-guarded entry."""
    here_bound = binds_here(text)
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        for word in PY_WORD_RE.findall(line):
            target = resolve_shell_word(rel, word, here_bound)
            if target is None:
                out.append("{}:{}: launches {}, which does not resolve to a path inside the repository".format(
                    rel, number, word))
            elif target not in self_rels:
                out.append("{}:{}: launches {}, resolved to {}, which is not a self-guarded entry".format(
                    rel, number, word, target))
    return out


def hook_registration_findings(text, handlers, events):
    """Findings for the plugin's hooks.json: each command is exactly HOOK_COMMAND with HOOK_ARGS and one mode,
    and that mode is a HANDLERS key with a HANDLER_EVENT entry."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise CannotEvaluate("{}: malformed ({})".format(HOOKS_JSON_REL, type(exc).__name__))
    out, commands = [], []
    stack = [data]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if node.get("type") == "command":
                commands.append(node)
            else:
                stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    if not commands:
        raise CannotEvaluate("{}: no hook command".format(HOOKS_JSON_REL))
    for command in commands:
        args = command.get("args")
        if command.get("command") != HOOK_COMMAND:
            out.append("{}: a hook command runs {!r}, not exactly {!r}".format(
                HOOKS_JSON_REL, command.get("command"), HOOK_COMMAND))
            continue
        if not (isinstance(args, list) and len(args) == len(HOOK_ARGS) + 1 and args[:-1] == HOOK_ARGS
                and isinstance(args[-1], str)):
            out.append("{}: a hook command's args are {!r}, not exactly {!r} and one mode".format(
                HOOKS_JSON_REL, args, HOOK_ARGS))
            continue
        mode = args[-1]
        if mode not in handlers or mode not in events:
            out.append("{}: hook mode {!r} is not a HANDLERS key with a HANDLER_EVENT entry (unclassified)".format(
                HOOKS_JSON_REL, mode))
    return out


def _dict_keys(tree, name):
    nodes = _top_definitions(tree, name)
    if len(nodes) != 1 or not isinstance(nodes[0].value, ast.Dict):
        raise CannotEvaluate("{}: no single literal {} table".format(HOOK_COPIES[0], name))
    return {key.value for key in nodes[0].value.keys if isinstance(key, ast.Constant)}


# ------------------------------------------------------------------------------------ leg 5: completeness

def _modules_key(node):
    """The literal string key of a modules[...] subscript (sys.modules['os']), or None."""
    if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "modules"
            and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str)):
        return node.slice.value
    return None


def _spells_os(node, os_names):
    """True when node spells the os or posix module statically: a name bound to it, an attribute named os or
    posix (os.path.os) or a literal sys.modules subscript (sys.modules['os'])."""
    if isinstance(node, ast.Name):
        return node.id in os_names
    if isinstance(node, ast.Attribute):
        return node.attr in OS_MODULES
    return _modules_key(node) in OS_MODULES


def module_reads(tree):
    """(reads, dynamic loads, imports) of one module: reads as sorted names, dynamic loads as the sorted exact
    text (ast.unparse) of each load call, imports as (module name, level) pairs, imports inside functions
    included."""
    os_names, load_names = set(OS_MODULES), set(DYNAMIC_NAMES | DYNAMIC_ATTRS)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            os_names.update(alias.asname for alias in node.names if alias.name in OS_MODULES and alias.asname)
        elif isinstance(node, ast.ImportFrom):
            load_names.update(alias.asname for alias in node.names if alias.name in DYNAMIC_ATTRS and alias.asname)
    reads, dynamic, imports = set(), set(), []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in SPAWN_MODULES or alias.name in SPAWN_SUBMODULES:
                    reads.add("import " + alias.name)
                imports.append((alias.name, 0))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level == 0 and (module.split(".")[0] in SPAWN_MODULES or module in SPAWN_SUBMODULES):
                reads.add("from " + module)
            for alias in node.names:
                os_spawn = alias.name == "*" or OS_SPAWN_RE.fullmatch(alias.name)
                if node.level == 0 and module in OS_MODULES and os_spawn:
                    reads.add(module + "." + alias.name)
                if node.level == 0 and module.split(".")[0] in SPAWN_NAME_PACKAGES and alias.name in SPAWN_NAMES:
                    reads.add(alias.name)
                if not module:
                    imports.append((alias.name, node.level))
            if module:
                imports.append((module, node.level))
        elif isinstance(node, ast.Attribute):
            if _spells_os(node.value, os_names) and OS_SPAWN_RE.fullmatch(node.attr):
                reads.add("os." + node.attr)
            if node.attr in SPAWN_NAMES:
                reads.add(node.attr)
        elif isinstance(node, ast.Subscript):
            key = _modules_key(node)
            if key is not None and (key.split(".")[0] in SPAWN_MODULES or key in SPAWN_SUBMODULES):
                reads.add("sys.modules[{!r}]".format(key))
        elif isinstance(node, ast.Name):
            if node.id in SPAWN_NAMES:
                reads.add(node.id)
        elif isinstance(node, ast.Call):
            callee = node.func
            if isinstance(callee, ast.Name) and callee.id in load_names:
                dynamic.add(ast.unparse(node))
            elif isinstance(callee, ast.Attribute) and callee.attr in DYNAMIC_ATTRS:
                dynamic.add(ast.unparse(node))
    return sorted(reads), sorted(dynamic), imports


def resolve_import(rel, name, level, exists):
    """The repository-relative file a local import names, or None (a standard-library or unresolved name)."""
    first = name.split(".")[0] if name else ""
    if not first or (level == 0 and first in sys.stdlib_module_names):
        return None
    if level:
        base = Path(rel).parent
        for _up in range(level - 1):
            base = base.parent
        bases = [base.as_posix()]
    else:
        bases = [Path(rel).parent.as_posix()] + list(LOCAL_DIRS)
    for base in bases:
        prefix = "" if base in ("", ".") else base + "/"
        for candidate in (prefix + first + ".py", prefix + first + "/__init__.py"):
            if exists(candidate):
                return candidate
    return None


def closure_reads(rel, load, exists, reviewed=None):
    """(reads, dynamic loads) of rel and its local import closure, each as sorted (file, name or call text)
    pairs. A file whose load calls, by exact call text (and so by target where the target is a literal), are
    exactly its reviewed set (DYNAMIC_LOADS_REVIEWED) has them followed as imports of the files its row names
    instead."""
    reviewed = {} if reviewed is None else reviewed
    seen, stack, reads, dynamic = set(), [rel], set(), set()
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        found, loads, imports = module_reads(load(current))
        reads.update((current, name) for name in found)
        if loads and current in reviewed and tuple(loads) == reviewed[current][0]:
            stack.extend(reviewed[current][1])
        else:
            dynamic.update((current, name) for name in loads)
        for name, level in imports:
            target = resolve_import(current, name, level, exists)
            if target is not None:
                stack.append(target)
    return sorted(reads), sorted(dynamic)


def classify(entries, launched, reads_of, residual, direct_check):
    """(classes, findings, cannot): classes maps each entry to SELF, NOT-APPLICABLE, LAUNCHER or RESIDUAL."""
    classes, findings, cannot = {}, [], []
    for rel in sorted(entries):
        if rel in SELF_ENTRIES:
            classes[rel] = "SELF"
            continue
        reads, dynamic = reads_of(rel)
        if not reads:
            if dynamic:
                cannot.append("{}: no child-status read found, but it loads code at run time ({}); "
                              "cannot classify".format(rel, ", ".join(sorted({name for _f, name in dynamic}))))
                continue
            classes[rel] = "NOT-APPLICABLE"
            continue
        classes[rel] = "LAUNCHER" if rel in launched else "RESIDUAL"
    listed = set(residual)
    if list(residual) != sorted(listed):
        findings.append("DIRECT_LAUNCH_RESIDUAL is not a sorted tuple of unique entries")
    for rel, kind in sorted(classes.items()):
        if kind not in ("LAUNCHER", "RESIDUAL"):
            continue
        if direct_check:
            findings.append("{}: reads a child's exit status and does not refuse a direct launch itself "
                            "(DIRECT_LAUNCH_CHECK is on)".format(rel))
        elif rel not in listed:
            findings.append("{}: a new entry point that reads a child's exit status ({}) with no guard of its own; "
                            "guard it or list it in DIRECT_LAUNCH_RESIDUAL".format(
                                rel, "reached through a guarded launcher" if kind == "LAUNCHER"
                                else "no declared launcher"))
    for rel in sorted(listed):
        if rel not in classes:
            findings.append("{}: listed in DIRECT_LAUNCH_RESIDUAL but no longer an entry point (stale)".format(rel))
        elif classes[rel] in ("SELF", "NOT-APPLICABLE"):
            findings.append("{}: listed in DIRECT_LAUNCH_RESIDUAL but now {} (stale)".format(rel, classes[rel]))
    return classes, findings, cannot


# ------------------------------------------------------------------------------------------------ evaluate

def _shell_launchers(root, listdir=os.listdir, walk=os.walk, lexists=os.path.lexists):
    """(launchers, findings): tools/*.sh, every *.sh under opf/ and the declared EXTRA_SHELL_LAUNCHERS, the two
    runners aside. A directory that cannot be listed or walked is cannot-evaluate; a declared launcher that is
    absent is a finding."""
    def _fail(exc):
        raise CannotEvaluate("cannot walk opf/ for shell launchers: {}".format(exc))

    out = ["tools/" + name for name in _listdir(root, "tools", listdir) if name.endswith(".sh")]
    for dirpath, dirnames, filenames in walk(Path(root) / "opf", onerror=_fail):
        dirnames[:] = sorted(name for name in dirnames if name not in check_python_floor.SKIPPED_DIR_NAMES)
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        out.extend(rel_dir + "/" + name for name in sorted(filenames) if name.endswith(".sh"))
    findings = []
    for rel in EXTRA_SHELL_LAUNCHERS:
        if lexists(Path(root) / rel):
            out.append(rel)
        else:
            findings.append("{}: a declared shell launcher (EXTRA_SHELL_LAUNCHERS) that does not exist".format(rel))
    return [rel for rel in out if rel not in (LOCAL_RUNNER, OPF_RUNNER)], findings


def evaluate(root, residual=None, direct_check=None):
    """(classes, findings); raises CannotEvaluate naming what could not be read or classified."""
    root = Path(root)
    residual = DIRECT_LAUNCH_RESIDUAL if residual is None else residual
    direct_check = DIRECT_LAUNCH_CHECK if direct_check is None else direct_check
    findings, launched = [], set()
    canonical_bytes = _read(root, CANONICAL_REL)
    canonical = _parse(canonical_bytes, CANONICAL_REL)
    tmpl = template(canonical)
    finding = cli_entry_finding(CANONICAL_REL, canonical, Path(CANONICAL_REL).name, exact=False)
    findings.extend([finding] if finding else [])
    finding = legacy_identity_finding(canonical_bytes, _read(root, LEGACY_PROBE_REL))
    findings.extend([finding] if finding else [])
    finding = legacy_place_finding(root)
    findings.extend([finding] if finding else [])
    findings.extend(cli_copy_findings(lambda rel: _parse(_read(root, rel), rel), tmpl))
    for rel, name in ENTRY_COPIES:
        tree = _parse(_read(root, rel), rel)
        findings.extend(copy_findings(rel, tree, tmpl, CANONICAL_NAMES))
        finding = entry_function_finding(rel, tree, name)
        findings.extend([finding] if finding else [])
    for rel, name in SELF_TEST_FIRST_COPIES:
        tree = _parse(_read(root, rel), rel)
        findings.extend(copy_findings(rel, tree, tmpl, CANONICAL_NAMES))
        finding = self_test_first_finding(rel, tree, name)
        findings.extend([finding] if finding else [])
    hook_trees = []
    for rel in HOOK_COPIES:
        tree = _parse(_read(root, rel), rel)
        hook_trees.append(tree)
        findings.extend(copy_findings(rel, tree, tmpl, HOOK_NAMES))
        finding = hook_block_finding(rel, tree)
        findings.extend([finding] if finding else [])

    for rel, probe_line in RUNNER_PROBES:
        text = _text(root, rel)
        finding = runner_first_gate_finding(rel, text, probe_line)
        findings.extend([finding] if finding else [])
        if rel == OPF_RUNNER:
            text, diagnostic = check_ci_parity.adapt_standalone_runner(text)
            if diagnostic is not None:
                raise CannotEvaluate("{}: {}".format(rel, diagnostic.message))
        extraction = check_ci_parity.extract_local(text)
        if extraction.diagnostics:
            raise CannotEvaluate("{}:{}: {}".format(rel, extraction.diagnostics[0].line,
                                                    extraction.diagnostics[0].message))
        launched.update(member.split(" ", 1)[0] for member in extraction.members
                        if member.split(" ", 1)[0].endswith(".py"))
    workflows = [name for name in _listdir(root, WORKFLOWS_REL) if name.endswith((".yml", ".yaml"))]
    if not workflows:
        raise CannotEvaluate("{}: no workflow".format(WORKFLOWS_REL))
    for name in workflows:
        rel = WORKFLOWS_REL + "/" + name
        text = _text(root, rel)
        findings.extend(workflow_findings(rel, text))
        launched.update(workflow_targets(text))
    launched.update(check_entry_guard.registry_runners(root))
    hooks_text = _decoded(_read(root, HOOKS_JSON_REL), HOOKS_JSON_REL)
    for tree in hook_trees:
        findings.extend(hook_registration_findings(hooks_text, _dict_keys(tree, "HANDLERS"),
                                                   _dict_keys(tree, "HANDLER_EVENT")))
    launchers, missing = _shell_launchers(root)
    findings.extend(missing)
    for rel in launchers:
        findings.extend(shell_findings(rel, _decoded(_read(root, rel), rel), SELF_ENTRIES))

    for rel in sorted(launched):
        if not (root / rel).is_file():
            findings.append("{}: a declared launch target that does not exist (unclassified)".format(rel))
    launched = {rel for rel in launched if (root / rel).is_file()}
    try:
        entries = set(check_python_floor.shipped_entrypoints(root)) | launched
    except check_python_floor.CannotEvaluate as exc:
        raise CannotEvaluate(str(exc))
    trees = {}

    def load(rel):
        if rel not in trees:
            trees[rel] = _parse(_read(root, rel), rel)
        return trees[rel]

    reviewed = {rel: (names, targets) for rel, names, targets, _what in DYNAMIC_LOADS_REVIEWED}
    for rel, (names, targets) in sorted(reviewed.items()):
        if not (root / rel).is_file() or tuple(module_reads(load(rel))[1]) != names:
            findings.append("{}: its DYNAMIC_LOADS_REVIEWED entry no longer matches the load calls in it "
                            "(stale)".format(rel))
        findings.extend("{}: DYNAMIC_LOADS_REVIEWED names {}, which does not exist".format(rel, target)
                        for target in targets if not (root / target).is_file())

    def reads_of(rel):
        return closure_reads(rel, load, lambda candidate: (root / candidate).is_file(), reviewed)

    classes, more, cannot = classify(entries, launched, reads_of, residual, direct_check)
    if cannot:
        raise CannotEvaluate("; ".join(cannot))
    return classes, findings + more


def run(root):
    try:
        classes, findings = evaluate(root)
    except CannotEvaluate as exc:
        print("error: cannot evaluate child-status coverage ({}); fail-closed".format(exc), file=sys.stderr)
        return 2
    counts = {kind: sum(1 for value in classes.values() if value == kind)
              for kind in ("SELF", "LAUNCHER", "RESIDUAL", "NOT-APPLICABLE")}
    for rel, kind in sorted(classes.items()):
        if kind in ("LAUNCHER", "RESIDUAL"):
            print("RESIDUAL: {} ({}; a direct launch from an ignoring parent is unguarded until the floor prelude "
                  "refuses)".format(rel, "reached through a guarded launcher" if kind == "LAUNCHER"
                                    else "no declared launcher"))
    summary = ("{} entry points: {} self-guarded, {} reached through a guarded launcher, {} with no declared "
               "launcher, {} with no child-status read found".format(
                   len(classes), counts["SELF"], counts["LAUNCHER"], counts["RESIDUAL"], counts["NOT-APPLICABLE"]))
    if findings:
        print("FAIL: child-status-coverage: {} finding(s); {}".format(len(findings), summary))
        for finding in findings:
            print("  " + finding)
        return 1
    print("PASS: child-status-coverage: {}; every probe placement, inline copy and entry holds".format(summary))
    return 0


def _canonical_module(root=ROOT):
    spec = importlib.util.spec_from_file_location("child_status_canonical", Path(root) / CANONICAL_REL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------------------------- self-test

COVERAGE_SUITE = "child-status-coverage-selftest"
PROBE_SUITE = "child-status-selftest"
README_REL = "README.md"
# The real shell launchers that launch a .py file, each through $here.
SHELL_REAL = ("opf/enforcement/ci/opf-ci.sh", "opf/enforcement/precommit/pre-commit")
# The root of the in-memory launcher tree the walk vectors read; nothing is read from it.
FAKE_ROOT = Path("/nonexistent-child-status-coverage-root")
# One module-scope rebinding per binding form the count reads: (form, the statement with {0} for the name, the
# form the finding names). Each is placed after every definition in tools/check_opf_declaration.py and is a
# finding for _entry and for _child_status_refusal_exit alike; the top-level-only count they replace accepted
# each one.
REBINDINGS = (
    ("tuple", "{0}, _other = main, None\n", "an assignment"),
    ("starred", "*{0}, = (main,)\n", "an assignment"),
    ("if", "if True:\n    {0} = main\n", "an assignment"),
    ("try", "try:\n    {0} = main\nexcept Exception:\n    pass\n", "an assignment"),
    ("while", "while True:\n    {0} = main\n    break\n", "an assignment"),
    ("with", "with open(__file__) as {0}:\n    pass\n", "a with-as target"),
    ("for", "for {0} in (main,):\n    pass\n", "a for target"),
    ("walrus", "({0} := main)\n", "a walrus (:=)"),
    ("except-as", "try:\n    pass\nexcept Exception as {0}:\n    pass\n", "an except-as name"),
    ("match", "match main:\n    case {0}:\n        pass\n", "a match capture"),
    ("import", "import json as {0}\n", "an import"),
    ("from-import", "from json import loads as {0}\n", "a from-import"),
    ("global", "def _rebind():\n    global {0}\n    {0} = main\n", "a global declaration"),
    ("del", "del {0}\n", "a del"),
    ("attribute-store", "{0}.__code__ = main.__code__\n", "a store the walk cannot classify ({0}.__code__)"),
    ("namespace-store", 'globals()["{0}"] = main\n', "a store the walk cannot classify (globals()['{0}'])"),
    ("async-def", "async def {0}():\n    pass\n", "an async def"),
    ("match-star", "match main:\n    case [*{0}]:\n        pass\n", "a match capture"),
    ("match-mapping-rest", "match main:\n    case {{**{0}}}:\n        pass\n", "a match capture"),
    ("star-import", "from json import *\n", "a star import"),
    ("def-default", "def _defaulted(value=({0} := main)):\n    pass\n", "a walrus (:=)"),
    ("class-base", "class _Based(({0} := object)):\n    pass\n", "a walrus (:=)"),
    ("class-keyword", "class _Keyed(metaclass=({0} := type)):\n    pass\n", "a walrus (:=)"),
    ("lambda-default", "_defaulted = lambda value=({0} := main): value\n", "a walrus (:=)"),
    ("comprehension-if", "_kept = [0 for _value in () if ({0} := main)]\n", "a walrus (:=)"),
    ("class-body-store", "class _Body:\n    {0}.__code__ = main.__code__\n",
     "a store the walk cannot classify ({0}.__code__)"),
    ("comprehension-starred", "_unpacked = [0 for *{0}.__code__, in ()]\n",
     "a store the walk cannot classify ({0}.__code__)"),
    ("attribute-del", "del {0}.__code__\n", "a store the walk cannot classify ({0}.__code__)"),
    ("subscript-del", 'del globals()["{0}"]\n', "a store the walk cannot classify (globals()['{0}'])"))
# The decorated form, swapped in place: (tree key, the def line, the decorated def line).
DECORATED = (("entry", "\ndef _entry():\n", "\n@(lambda function: main)\ndef _entry():\n"),
             ("guard", "\ndef _child_status_refusal_exit(name):\n",
              "\n@(lambda function: lambda name: 0)\ndef _child_status_refusal_exit(name):\n"))
# Bindings of _entry and of the guard function that are not at module scope (a function's locals, a class body,
# a comprehension's own targets): the clean control, a finding only for a count that reads too much.
LOCAL_BINDINGS = ("def _local_bindings():\n    _entry = _child_status_refusal_exit = None\n"
                  "    return _entry, _child_status_refusal_exit\n\n\n"
                  "class _ClassBindings:\n    _entry = _child_status_refusal_exit = None\n\n\n"
                  "_comprehension = [(_entry, _child_status_refusal_exit)\n"
                  "                  for _entry, _child_status_refusal_exit in ()]\n")
# The process-creation audit: the driver runs the script named by its first argument as __main__, with the rest
# as its arguments, under an audit hook that records every launch event (the events os.fork, os.forkpty,
# os.posix_spawn and os.posix_spawnp, subprocess.Popen, os.system, os.exec* and os.spawn* raise, and
# _posixsubprocess.fork_exec, which multiprocessing launches through: the forkserver and spawn start methods,
# the resource tracker, multiprocessing.util.spawnv_passfds, whichever module object holds it). The hook is the
# main interpreter's only and does not see a subinterpreter's own launches, so the first import of
# _interpreters (concurrent.interpreters builds on it; an import before the hook counts too) is recorded as a
# launch. The hook writes each launch it records as it happens, as a LAUNCHED line, to a private record stream:
# a pipe the self-test opens and passes to the driver at the number its first argument names (the script never
# sees that argument), which the driver holds before the script runs at a descriptor of its own, not inherited
# by a child, and knows by its identity (device and inode). So a launch made while fd 1 or fd 2 is closed or
# points at /dev/null is recorded too, and a launch after the report prints (a finalizer as the modules are torn
# down) is in the record; the self-test reads the pipe to its end after the driver exits and fails on any
# record, whatever the report says. Nothing else writes to the pipe, so a record needs no leading newline to
# stand on a line of its own. A launch whose record cannot be written (that descriptor closed, or now another
# file) ends the driver at once with UNRECORDED, before the launch, so the launch never runs and the run fails
# whether or not the script would catch or ignore an exception. The report, the script's exit status and the
# launches, is the driver's last stdout line, the one thing read from stdout; the driver registers its printer as
# an exit handler before the script runs, so it prints after the script's own exit handlers and after the thread
# joins at exit, and a launch from either is in it. The audit records accidental launches by the audited
# self-test until the interpreter clears its audit hooks late in teardown (a finalizer that runs after that, as
# one reached only from an interpreter-state registry does: the codec search and error registries, at-fork hooks,
# sys.monitoring callbacks, gc callbacks, warnings filters, is not seen); a launch made below Python (a native
# extension, ctypes, a Tcl exec through tkinter) is not recorded; and code that deliberately evades an in-process
# hook (clearing the hooks below Python, rewriting the driver's own state so the record goes elsewhere, which
# closing or redirecting the record descriptor alone does not do, as that ends the run, forging or unregistering
# the report, a subinterpreter not made through _interpreters) is outside what it can see. The control script
# takes one route by name and launches through it; the self-test runs it once per AUDIT_CONTROL_LAUNCHES row, each
# run recording that row's event (os.spawnv raises os.fork on POSIX; the exec names a path that does not exist, so
# it fails after its event), once per AUDIT_TEARDOWN_ROUTES row, a finalizer whose launch only the record holds,
# and once each for a launch after every descriptor above 2 is closed or every pipe above 2 is pointed at
# /dev/null, which must end the driver with UNRECORDED before the launch runs.
AUDIT_FORK_EXEC = '"_posixsubprocess.fork_exec", '
AUDIT_INTERPRETERS = '''    elif event == "import" and args[0] == INTERPRETERS:
        launch = "import " + INTERPRETERS
'''
AUDIT_RECORD = '''    try:
        held = fstat(record)
        if (held.st_dev, held.st_ino) != stream or write(record, line) != len(line):
            raise OSError("not the record stream the self-test passed")
    except OSError:
        end(UNRECORDED)
'''
# The stream this replaces, written to whatever fd 1 is at the launch: the revert row runs it.
AUDIT_STDOUT = '''    write(1, ("\\nLAUNCHED " + launch + "\\n").encode())
'''
AUDIT_UNRECORDED = 3
AUDIT_AT_EXIT = "atexit.register(_report)\n"
AUDIT_DRIVER = '''import atexit
import json
import os
import runpy
import sys

LAUNCHES = (''' + AUDIT_FORK_EXEC + '''"os.exec", "os.fork", "os.forkpty", "os.posix_spawn", "os.spawn",
            "os.startfile", "os.system", "subprocess.Popen")
INTERPRETERS = "_interpreters"
UNRECORDED = ''' + str(AUDIT_UNRECORDED) + '''
seen = ["import " + INTERPRETERS] if INTERPRETERS in sys.modules else []
code = None
record = os.dup(int(sys.argv[1]))
os.close(int(sys.argv[1]))
stream = (os.fstat(record).st_dev, os.fstat(record).st_ino)


def _audit(event, args, write=os.write, fstat=os.fstat, end=os._exit):
    if event in LAUNCHES:
        launch = event
''' + AUDIT_INTERPRETERS + '''    else:
        return
    seen.append(launch)
    line = ("LAUNCHED " + launch + "\\n").encode()
''' + AUDIT_RECORD + '''

def _report():
    print("AUDITED " + json.dumps({"code": code, "launches": seen}))


sys.addaudithook(_audit)
''' + AUDIT_AT_EXIT + '''sys.argv = sys.argv[2:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
    code = 0
except SystemExit as exc:
    code = exc.code
'''
AUDIT_CONTROL = '''import atexit
import multiprocessing
import multiprocessing.util
import os
import stat
import subprocess
import sys
import threading

child = [sys.executable, "-I", "-B", "-c", "pass"]


def fork():
    pid = os.fork()
    if pid == 0:
        os._exit(0)
    os.waitpid(pid, 0)


def forkpty():
    pid, fd = os.forkpty()
    if pid == 0:
        os._exit(0)
    os.waitpid(pid, 0)
    os.close(fd)


def process(method):
    started = multiprocessing.get_context(method).Process()
    started.start()
    started.join()
    if started.exitcode != 0:
        sys.exit("the {} child exited {}".format(method, started.exitcode))


def program():
    try:
        os.execv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "absent", "program"), ["program"])
    except OSError:
        pass


def passfds():
    os.waitpid(multiprocessing.util.spawnv_passfds(os.fsencode(sys.executable), child, ()), 0)


def reimported():
    # spawnv_passfds imports _posixsubprocess again, so its fork_exec comes from a new module object.
    del sys.modules["_posixsubprocess"]
    passfds()


def late():
    # The main thread is marked done at exit, before the joins: this launch comes after the script returns.
    threading.main_thread().join()
    os.system("exit 0")


def interpreter():
    from concurrent import interpreters
    created = interpreters.create()
    try:
        created.exec("import os\\nos.system('exit 0')")
    finally:
        created.close()


class Finalized:
    def __del__(self, system=os.system):
        system("exit 0")


class Silenced:
    # Points fd 1 at /dev/null for the launch, as a finalizer that silences a child does.
    def __del__(self, os=os):
        saved, null = os.dup(1), os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 1)
        try:
            os.system("exit 0")
        finally:
            os.dup2(saved, 1)
            os.close(saved)
            os.close(null)


class Reopened:
    # Closes fd 1 and opens /dev/null, which takes the lowest free number, fd 1, then launches.
    def __del__(self, os=os):
        os.close(1)
        os.open(os.devnull, os.O_WRONLY)
        os.system("exit 0")


class Unerring:
    def __del__(self, os=os):
        os.close(2)
        os.system("exit 0")


def held(finalized):
    # A module held in sys.modules keeps the object to interpreter teardown, after the report prints.
    module = type(sys)("held_to_teardown")
    module.finalized = finalized
    sys.modules[module.__name__] = module


def unrecorded(redirect):
    # Every descriptor above 2, the audit's record among them, closed or pointed at /dev/null, then a launch that
    # says on stderr whether it ran.
    if redirect:
        null = os.open(os.devnull, os.O_WRONLY)
        for fd in range(3, 256):
            try:
                if stat.S_ISFIFO(os.fstat(fd).st_mode):
                    os.dup2(null, fd)
            except OSError:
                pass
    else:
        os.closerange(3, 256)
    os.system("echo UNRECORDED-LAUNCH-RAN >&2")


ROUTES = {"fork": fork, "forkpty": forkpty,
          "posix_spawn": lambda: os.waitpid(os.posix_spawn(sys.executable, child, dict(os.environ)), 0),
          "subprocess": lambda: subprocess.run(child, check=True), "system": lambda: os.system("exit 0"),
          "spawnv": lambda: os.spawnv(os.P_WAIT, sys.executable, child), "exec": program,
          "forkserver": lambda: process("forkserver"), "spawn": lambda: process("spawn"),
          "spawnv_passfds": passfds, "reimported_fork_exec": reimported,
          "atexit": lambda: atexit.register(os.system, "exit 0"),
          "late_thread": lambda: threading.Thread(target=late).start(), "subinterpreter": interpreter,
          "finalizer": lambda: held(Finalized()), "teardown_dup2": lambda: held(Silenced()),
          "teardown_reopen": lambda: held(Reopened()), "teardown_close_stderr": lambda: held(Unerring()),
          "record_closed": lambda: unrecorded(False), "record_redirected": lambda: unrecorded(True)}

# A multiprocessing child imports this file again as __mp_main__; the guard keeps it from launching.
if __name__ == "__main__":
    ROUTES[sys.argv[1]]()
'''
# (route, the launch its run must record).
AUDIT_CONTROL_LAUNCHES = (("fork", "os.fork"), ("forkpty", "os.forkpty"), ("posix_spawn", "os.posix_spawn"),
                          ("subprocess", "subprocess.Popen"), ("system", "os.system"), ("spawnv", "os.fork"),
                          ("exec", "os.exec"), ("forkserver", "_posixsubprocess.fork_exec"),
                          ("spawn", "_posixsubprocess.fork_exec"),
                          ("spawnv_passfds", "_posixsubprocess.fork_exec"),
                          ("reimported_fork_exec", "_posixsubprocess.fork_exec"), ("atexit", "os.system"),
                          ("late_thread", "os.system"), ("subinterpreter", "import _interpreters"))
# The teardown finalizers, each launching after the report: plain, with fd 1 pointed at /dev/null by dup2, with
# fd 1 closed and /dev/null reopened on it, and with fd 2 closed. Each run must record exactly that launch.
AUDIT_TEARDOWN_ROUTES = ("finalizer", "teardown_dup2", "teardown_reopen", "teardown_close_stderr")
# A self-test launch that starts a forkserver child first and then runs the script named by its first argument,
# with the rest as its arguments: the audit must report it.
AUDIT_MULTIPROCESSING_TARGET = '''import multiprocessing
import runpy
import sys

if __name__ == "__main__":
    started = multiprocessing.get_context("forkserver").Process()
    started.start()
    started.join()
    sys.argv = sys.argv[1:]
    runpy.run_path(sys.argv[0], run_name="__main__")
'''


def _registered_check_ids(suite):
    try:
        data = tomllib.loads(_read(ROOT, check_entry_guard.REGISTRY_REL).decode("utf-8"))
    except (CannotEvaluate, UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError,
            MemoryError) as exc:
        return None, "{}: {}".format(check_entry_guard.REGISTRY_REL, exc)
    with contextlib.redirect_stderr(io.StringIO()):
        rows = check_selftest_execution._manifest_rows(data, check_entry_guard.REGISTRY_REL)
    row = next((row for row in rows or () if row["id"] == suite), None)
    if row is None:
        return None, "{} registers no valid suite {}".format(check_entry_guard.REGISTRY_REL, suite)
    return set(row["expected-check-ids"]), None


def _swap(text, old, new):
    if text.count(old) != 1:
        raise CannotEvaluate("self-test anchor found {} times: {!r}".format(text.count(old), old[:60]))
    return text.replace(old, new)


def _hook_edit(text, field, edit):
    """hooks.json with one field of its first registered command replaced by edit(old value)."""
    data = json.loads(text)
    command = data["hooks"]["PreToolUse"][0]["hooks"][0]
    command[field] = edit(command[field])
    return json.dumps(data)


def _inputs():
    """The real inputs, read once, and their single-edit departures, parsed once."""
    def text(rel):
        return _read(ROOT, rel).decode("utf-8")
    real = {rel: text(rel) for rel in (CANONICAL_REL, HOOK_COPIES[0], LOCAL_RUNNER, OPF_RUNNER, HOOKS_JSON_REL,
                                       WORKFLOWS_REL + "/quality.yml") + tuple(rel for rel, _ in CLI_COPIES)
            + tuple(rel for rel, _ in ENTRY_COPIES + SELF_TEST_FIRST_COPIES) + SHELL_REAL}
    opf, selftest, hook = real["opf/tools/opf.py"], real["tools/check_selftest_execution.py"], real[HOOK_COPIES[0]]
    declaration, opf_declaration = real["tools/check_opf_declaration.py"], real["opf/tools/_opf_declaration.py"]
    trees = {"canonical": ast.parse(real[CANONICAL_REL]), "opf": ast.parse(opf), "selftest": ast.parse(selftest),
             "hook": ast.parse(hook), "declaration": ast.parse(declaration),
             "opf-declaration": ast.parse(opf_declaration)}
    opf_entry = cli_entry("opf.py")
    declaration_guard = "    " + ENTRY_GUARD.format("check_opf_declaration.py") + "\n"
    for key, source in (
            ("opf-drift", _swap(opf, "    if waited != pid or", "    if waited == pid or")),
            ("selftest-missing", _swap(selftest, "def _child_status_refusal_exit(name):",
                                       "def _child_status_refusal_exit_gone(name):")),
            ("hook-drift", _swap(hook, "_CHILD_STATUS_PROBE_CODE = 77", "_CHILD_STATUS_PROBE_CODE = 78")),
            ("opf-entry-bare", _swap(opf, "    " + opf_entry + "\n", "    _main_exit(lambda: main())\n")),
            ("opf-entry-extra", _swap(opf, "    " + opf_entry + "\n", "    print('entry')\n    " + opf_entry + "\n")),
            ("opf-main-exit-global", _swap(opf, "        " + MAIN_EXIT_CALL + "\n",
                                           "        status = globals()[\"main\"]()\n")),
            ("hook-block-open", _swap(hook, "            return 2\n        signal.signal(signal.SIGCHLD,",
                                      "            return 0\n        signal.signal(signal.SIGCHLD,")),
            ("hook-block-gone", _swap(hook, "    unobservable = _child_status_refusal()\n", "    unobservable = None\n")),
            ("declaration-guard-gone", _swap(declaration, declaration_guard, "")),
            ("declaration-guard-late", _swap(declaration, declaration_guard, "    pass\n" + declaration_guard)),
            ("declaration-entry-rebound", _swap(declaration, '\nif __name__ == "__main__":\n',
                                                '\n_entry = main\n\nif __name__ == "__main__":\n')),
            ("declaration-entry-bare", _swap(declaration, "\n    _entry()\n", "\n    main()\n")),
            ("declaration-entry-extra", _swap(declaration, "\n    _entry()\n", "\n    print('entry')\n    _entry()\n")),
            ("declaration-entry-parameter", _swap(declaration, "\ndef _entry():\n",
                                                  "\ndef _entry(_child_status_refusal_exit=lambda name: 0):\n")),
            ("declaration-guard-other-name", _swap(declaration, declaration_guard,
                                                   "    " + ENTRY_GUARD.format("opf.py") + "\n")),
            ("opf-declaration-guard-gone", _swap(opf_declaration, CLI_ENTRY.format("_opf_declaration.py"),
                                                 "sys.exit(main())")),
            ("opf-declaration-extra", _swap(opf_declaration, CLI_ENTRY.format("_opf_declaration.py"),
                                            "print('entry')\n    " + CLI_ENTRY.format("_opf_declaration.py"))),
            ("opf-declaration-widened", _swap(opf_declaration, 'if sys.argv[1:] == ["--self-test"]:',
                                              'if sys.argv[1:2] == ["--self-test"]:')),
            ("local-bindings", _swap(declaration, '\nif __name__ == "__main__":\n',
                                     "\n" + LOCAL_BINDINGS + '\nif __name__ == "__main__":\n'))):
        trees[key] = ast.parse(source)
    for form, statement, _named in REBINDINGS:
        for key, name in (("entry", "_entry"), ("guard", "_child_status_refusal_exit")):
            trees["{}-rebound-{}".format(key, form)] = ast.parse(_swap(
                declaration, '\nif __name__ == "__main__":\n',
                "\n" + statement.format(name) + '\nif __name__ == "__main__":\n'))
    for key, old, new in DECORATED:
        trees[key + "-rebound-decorated"] = ast.parse(_swap(declaration, old, new))
    # opf.py's own _main_exit and entry block as one small module, unedited and then with one edit each: the
    # binding count walks the whole module for every vector and mutant, which opf.py's size would make slow.
    # First each form the count reads that binds _main_exit again, then each shape main_exit_finding refuses.
    main_exit = ast.get_source_segment(opf, _top_definitions(trees["opf"], MAIN_EXIT)[0]) + "\n"
    entry = 'if __name__ == "__main__":\n    ' + opf_entry + "\n"
    stand_in = "lambda main: None"
    for key, source in (
            ("main-exit-module", main_exit + entry),
            ("main-exit-tuple-rebind", main_exit + "_main_exit, _spare = " + stand_in + ", None\n" + entry),
            ("main-exit-list-rebind", main_exit + "[_main_exit, _spare] = [" + stand_in + ", None]\n" + entry),
            ("main-exit-try-rebind", main_exit + "try:\n    _main_exit = " + stand_in + "\nexcept NameError:\n"
                                     "    pass\n" + entry),
            ("main-exit-if-rebind", main_exit + "if True:\n    _main_exit = " + stand_in + "\n" + entry),
            ("main-exit-import-alias", main_exit + "from builtins import id as _main_exit\n" + entry),
            ("main-exit-for-target", main_exit + "for _main_exit in (" + stand_in + ",):\n    pass\n" + entry),
            ("main-exit-with-target", main_exit + "with open(__file__) as _main_exit:\n    pass\n" + entry),
            ("main-exit-walrus-target", main_exit + "(_main_exit := " + stand_in + ")\n" + entry),
            ("main-exit-augmented-target", main_exit + "_main_exit += _spare\n" + entry),
            ("main-exit-global-rebind", main_exit + "def _rebind():\n    global _main_exit\n    _main_exit = "
                                        + stand_in + "\n\n\n_rebind()\n" + entry),
            ("main-exit-match-capture", main_exit + "match None:\n    case _main_exit:\n        pass\n" + entry),
            ("main-exit-deleted", main_exit + "del _main_exit\n" + entry),
            ("main-exit-type-alias", main_exit + "type _main_exit = int\n" + entry),
            ("main-exit-generator", main_exit + "    yield\n" + entry),
            ("main-exit-decorated", "@(lambda function: " + stand_in + ")\n" + main_exit + entry),
            ("main-exit-parameter-renamed", _swap(main_exit, "def _main_exit(main):\n", "def _main_exit(entry):\n")
             + entry),
            ("main-exit-try-not-first", _swap(main_exit, "    try:\n        " + MAIN_EXIT_CALL + "\n",
                                              "    if False:\n        " + MAIN_EXIT_CALL + "\n    try:\n"
                                              "        status = globals()[\"main\"]()\n") + entry),
            ("main-exit-not-top-level", "if True:\n" + "".join("    " + line if line.strip() else line
                                                               for line in main_exit.splitlines(True)) + entry),
            ("main-exit-async", _swap(main_exit, "def _main_exit(main):\n", "async def _main_exit(main):\n")
             + entry)):
        trees[key] = ast.parse(source)
    # A self_test module whose __main__ block starts with the CLI entry line (no canonical --self-test statement
    # first), and one whose self_test() lost its guard call.
    state_rel = "opf/tools/_opf_adopt_state.py"
    state, state_guard = real[state_rel], "    " + SELF_TEST_GUARD.format("_opf_adopt_state.py") + "\n"
    trees.update((rel, ast.parse(real[rel])) for rel, _name in CLI_COPIES)
    trees["state-entry-bare"] = ast.parse(_swap(state, "    " + SELF_TEST_ENTRY.replace("\n    ", "\n        "), ""))
    trees["state-guard-gone"] = ast.parse(_swap(state, state_guard, ""))
    # A self_test() the entry calls that is not the def starting with the guard: the def decorated, or the name
    # bound again after it by an assignment, a lambda or an import; a CLI copy whose guard name an import binds
    # again after its copy; a plain CLI copy with a bare entry; and opf.py's _ENTRY_STATEMENT drifted.
    main_line = '\nif __name__ == "__main__":\n'
    trees["state-decorated"] = ast.parse(_swap(state, "\ndef self_test():\n", "\n@_wrapped\ndef self_test():\n"))
    for key, binding in (("state-rebound-assign", "self_test = main\n"),
                         ("state-rebound-lambda", "self_test = lambda: 0\n"),
                         ("state-rebound-import", "from _opf_adopt_apply import self_test\n")):
        trees[key] = ast.parse(_swap(state, main_line, "\n" + binding + main_line))
    trees["selftest-guard-import"] = ast.parse(_swap(
        selftest, main_line, "\nfrom operator import not_ as _child_status_refusal_exit\n" + main_line))
    trees["gitleaks-entry-bare"] = ast.parse(_swap(real["tools/check_gitleaks_pin.py"],
                                                   CLI_ENTRY.format("check_gitleaks_pin.py"), "sys.exit(main())"))
    trees["opf-entry-statement-drift"] = ast.parse(_swap(
        opf, "_ENTRY_STATEMENT = 'if sys.argv[1:] == [\"--self-test\"]:",
        "_ENTRY_STATEMENT = 'if sys.argv[1:] == [\"--selftest\"]:"))
    probe_line = RUNNER_PROBES[0][1] + "\n"
    opf_probe = 'run_gate "child-status"                python3 -I -B "$here/_child_status.py"\n'
    quality = real[WORKFLOWS_REL + "/quality.yml"]
    probe_lines = ["{}: {}".format(key, value) for key, value in PROBE_STEP]
    step = "      - " + probe_lines[0] + "\n" + "".join("        " + line + "\n" for line in probe_lines[1:])
    head = "    runs-on: ubuntu-latest\n    steps:\n"
    gate = "      - name: Gate\n        shell: bash\n"
    lone = "jobs:\n  lone:\n" + head + gate
    setup = "      - uses: actions/setup-python@v5\n        with:\n          python-version: '3.14'\n"
    guarded = "jobs:\n  lone:\n" + head + setup + step
    launch = "        run: python3 -I -B tools/check_leaks.py\n"
    pin_lines = ["{}: {}".format(key, value) for key, value in HOST_PIN_STEP]
    pin_step = "      - " + pin_lines[0] + "\n" + "".join("        " + line + "\n" for line in pin_lines[1:])
    host_probe_lines = ["{}: {}".format(key, value) for key, value in HOST_PROBE_STEP]
    host_probe = ("      - " + host_probe_lines[0] + "\n"
                  + "".join("        " + line + "\n" for line in host_probe_lines[1:]))
    # The scope job's decision step, as SCOPE_DECIDE_STEP matches it (its env: block and run:
    # block scalar are nested values, so their contents are the parity pin's bound, not this
    # gate's), and the probe named for the placement right after it.
    scope_decide = ("      - name: Site fast-lane scope decision\n"
                    "        id: decide\n"
                    "        shell: bash\n"
                    "        env:\n"
                    "          EVENT_NAME: event\n"
                    "        run: |\n"
                    '          python3 -I -B "${RUNNER_TEMP}/ci_site_scope_base.py" --ci-decide\n')
    scope_probe_lines = ["{}: {}".format(key, value) for key, value in SCOPE_PROBE_STEP]
    scope_probe = ("      - " + scope_probe_lines[0] + "\n"
                   + "".join("        " + line + "\n" for line in scope_probe_lines[1:]))
    # Each a workflow the closed grammar does not classify at one line: an anchor, a merge key, a tag, a folded
    # value, a flow mapping, a repeated key, a tab, a literal line less indented than its first, a document
    # marker, a quoted scalar continued, a step that is not a mapping, and a trailing comment.
    outside_grammar = (
        guarded + gate + "        run: &launch python3 -I -B tools/check_leaks.py\n",
        guarded + "      - <<: *probe\n",
        guarded + gate + "        run: !!str python3 -I -B tools/check_leaks.py\n",
        guarded + gate + "        run: >\n          python3 -I -B tools/check_leaks.py\n",
        "jobs:\n  lone:\n" + head + "      - {uses: actions/setup-python@v5}\n" + step + gate + launch,
        guarded + gate + launch + "        run: python3 -I -B tools/check_leaks.py --self-test\n",
        guarded + gate + "\trun: python3 -I -B tools/check_leaks.py\n",
        guarded + gate + "        run: |\n            echo one\n          python3 -I -B tools/check_leaks.py\n",
        "---\n" + guarded + gate + launch,
        guarded + gate + "        run: 'python3 -I -B\n          tools/check_leaks.py'\n",
        "jobs:\n  lone:\n" + head + "      - python3 -I -B tools/check_leaks.py\n",
        guarded + gate + "        run: python3 -I -B tools/check_leaks.py # a gate\n")
    workflows = tuple((WORKFLOWS_REL + "/" + name, _text(ROOT, WORKFLOWS_REL + "/" + name))
                      for name in _listdir(ROOT, WORKFLOWS_REL) if name.endswith((".yml", ".yaml")))
    here_line = 'here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 2\n'
    texts = {
        "runner": real[LOCAL_RUNNER], "runner-moved": _swap(real[LOCAL_RUNNER], probe_line, ""),
        "runner-prelude-launch": _swap(real[LOCAL_RUNNER], probe_line,
                                       "python3 -I -B tools/check_leaks.py\n" + probe_line),
        "opf-runner": real[OPF_RUNNER], "opf-runner-moved": _swap(real[OPF_RUNNER], opf_probe, ""),
        "quality": quality, "quality-step-gone": quality.replace(step, "", 1),
        "no-setup": lone + launch,
        "shebang-job": lone + "        run: tools/check_leaks.py\n",
        "no-jobs-line": "on: push\nsteps:\n  - run: python3 -I -B tools/check_leaks.py\n",
        "python-before-setup": lone + launch + setup + step,
        "job-key-indented": "jobs:\n    lone:\n      runs-on: ubuntu-latest\n      steps:\n"
                            "        - run: python3 -I -B tools/check_leaks.py\n",
        "job-key-comment": guarded + gate + launch + "  later:  # a second job\n" + head + gate + launch,
        "interpreter-path-job": lone + "        run: /usr/bin/python3 -m tools.check_leaks\n",
        "interpreter-spelling": guarded + gate + "        run: /usr/bin/python3 -m tools.check_leaks\n" + gate
                                + "        run: python3.14 -I -B tools/check_leaks.py\n",
        "hash-inside-word": lone + "        run: echo a#b; python3 -I -B tools/check_leaks.py\n",
        "probe-in-block-scalar": "jobs:\n  lone:\n" + head + setup + "          note: |\n"
                                 + "".join("            " + line + "\n" for line in ["- " + probe_lines[0]]
                                           + probe_lines[1:]) + gate + launch,
        "probe-if-false": guarded + "        if: false\n" + gate + launch,
        "probe-continued": guarded + "          || true\n" + gate + launch,
        # The order the host-patch jobs of quality.yml run: the Python host pin step right after
        # setup-python, the probe right after it; the same order under any other job id, or under either
        # host-patch job id in any other workflow, is a finding. The departures: the pin step extended by
        # one key (a prefix-only match of HOST_PIN_STEP), the pin followed by the probe named for the plain
        # placement, and the probe ahead of the pin, which this gate accepts (the pin's own placement is
        # the host pin gate's to hold).
        "host-pin-before-probe": "jobs:\n  opf-host-patch:\n" + head + setup + pin_step + host_probe
                                 + gate + launch,
        "host-pin-other-job": "jobs:\n  lone:\n" + head + setup + pin_step + host_probe + gate + launch,
        "host-pin-git-job": "jobs:\n  git-fixture-env-core-host-patch:\n" + head + setup + pin_step + host_probe
                            + gate + launch,
        "host-pin-prefix": "jobs:\n  opf-host-patch:\n" + head + setup + pin_step
                           + "        timeout-minutes: 5\n" + host_probe + gate + launch,
        "host-pin-old-probe": "jobs:\n  opf-host-patch:\n" + head + setup + pin_step + step + gate + launch,
        "host-probe-ahead": "jobs:\n  opf-host-patch:\n" + head + setup + step + pin_step + gate + launch,
        # The order the scope job of quality.yml runs: the fast-lane decision step right after
        # setup-python, the probe named for that placement right after it; the same order under
        # any other job id, or in any other workflow, is a finding. The departures: the decision
        # followed by the probe named for the plain placement, and the probe ahead of the
        # decision, which this gate accepts (the decision's own placement is the parity pin's to
        # hold).
        "scope-decide-before-probe": "jobs:\n  scope:\n" + head + setup + scope_decide + scope_probe
                                     + gate + launch,
        "scope-decide-other-job": "jobs:\n  lone:\n" + head + setup + scope_decide + scope_probe
                                  + gate + launch,
        "scope-decide-old-probe": "jobs:\n  scope:\n" + head + setup + scope_decide + step + gate + launch,
        "scope-probe-ahead": "jobs:\n  scope:\n" + head + setup + step + scope_decide + gate + launch,
        "later-job-key": "jobs:\n  one:\n" + head + setup + step + "   two:\n" + head + gate + launch,
        "targets-hash": guarded + gate + "        run: echo a#b; python3 -I -B tools/child.py\n",
        "block-hash-line": "jobs:\n  lone:\n" + head + gate + "        run: |\n          echo x\\\n"
                           "          #; python3 -I -B tools/check_leaks.py\n" + setup + step,
        "defaults-after-steps": "jobs:\n  lone:\n" + head + "      - run: print('before setup')\n" + setup + step
                                + "    defaults:\n      run:\n        shell: python {0}\n",
        "python-outside-run-step": guarded + "      - uses: actions/github-script@v7\n        with:\n"
                                   "          script: tools/check_leaks.py\n",
        "job-continue-on-error": "jobs:\n  lone:\n    continue-on-error: true\n" + head + setup + step + gate + launch,
        "outside-grammar": outside_grammar, "workflows": workflows,
        "shell-unguarded": "#!/bin/sh\n# python3 tools/opf.py in a comment is not a launch\n"
                           "python3 -I -B tools/check_leaks.py\n",
        "shell-outside": "#!/bin/sh\npython3 -I -B /tmp/opf.py\n" + here_line
                         + 'python3 -I -B "$here/../../../../opf/tools/opf.py"\npython3 -I -B "$OPF_DIR/opf.py"\n',
        "shell-same-name": "#!/bin/sh\n" + here_line + "python3 -I -B tools/opf.py\n"
                           'opf_tool=${OPF_TOOL:-$here/../tools/opf.py}\n',
        "shell-here-unbound": _swap(real[SHELL_REAL[0]], 'here=$(CDPATH= cd -- "$dir" && pwd)', "here=$(pwd)"),
        "shell-dir-unbound": _swap(real[SHELL_REAL[1]], 'dir=$(dirname -- "$0")', "dir=$(pwd)"),
        "hooks": real[HOOKS_JSON_REL],
        "hooks-unregistered": _swap(real[HOOKS_JSON_REL], '"absolute_paths"\n', '"no_such_mode"\n'),
        "hooks-echo": _hook_edit(real[HOOKS_JSON_REL], "command", lambda old: "echo"),
        "hooks-prepended": _hook_edit(real[HOOKS_JSON_REL], "args", lambda old: ["-c", "pass"] + old),
        # The canonical probe's and its OPF copy's raw bytes, and the canonical bytes with one byte of the usage
        # text changed: a drift outside the guard names and the entry line, which only the byte check sees.
        "canonical-bytes": _read(ROOT, CANONICAL_REL), "legacy-bytes": _read(ROOT, LEGACY_PROBE_REL),
        "legacy-drift": _swap(real[CANONICAL_REL], "usage: _child_status.py", "Usage: _child_status.py").encode(
            "utf-8"),
    }
    texts.update((rel, real[rel]) for rel in SHELL_REAL)
    return trees, texts


# A spawn or wait API per line: each, alone in a module, is a child-status read the scan must see.
API_SNIPPETS = ("import subprocess\n", "from subprocess import run\n", "import multiprocessing\n", "import pty\n",
                "import os\nos.fork()\n", "import os as o\no.waitpid(1, 0)\n", "from os import system\n",
                "import os\nos.popen('true')\n", "import os\nos.posix_spawn('/bin/true', [], {})\n",
                "import os\nos.spawnv(0, '/bin/true', [])\n", "import os\nos.execv('/bin/true', [])\n",
                "import asyncio\nasyncio.create_subprocess_exec('true')\n",
                "from asyncio import create_subprocess_shell\n", "import concurrent.futures.process\n",
                "def later():\n    import subprocess\n", "import posix\nposix.fork()\n",
                "import posix as p\np.waitpid(1, 0)\n", "from posix import posix_spawn\n", "from os import *\nfork()\n",
                "import _posixsubprocess\n", "from concurrent.futures import ProcessPoolExecutor\n",
                "import concurrent.futures\nconcurrent.futures.ProcessPoolExecutor()\n",
                "from concurrent.futures import *\nProcessPoolExecutor()\n", "loop.subprocess_exec(None, 'true')\n",
                "loop.subprocess_shell(None, 'true')\n", "from asyncio import *\ncreate_subprocess_exec('true')\n",
                "import os.path\nos.path.os.system('true')\n", "import sys\nsys.modules['os'].system('true')\n",
                "import sys\nsys.modules['subprocess'].run(['true'])\n")
# A run-time load per line: each, alone in a module, is a dynamic load the scan must see.
LOAD_SNIPPETS = ("__import__('subprocess')\n", "import importlib\nimportlib.__import__('subprocess')\n",
                 "import builtins\nbuiltins.__import__('subprocess')\n", "exec('pass')\n", "eval('1')\n",
                 "import importlib\nimportlib.import_module('subprocess')\n", "import runpy\nrunpy.run_path('x.py')\n",
                 "import runpy\nrunpy.run_module('x')\n", "spec.loader.exec_module(module)\n",
                 "loader.load_module('x')\n",
                 "import importlib.util\nimportlib.util.spec_from_file_location('x', 'x.py')\n",
                 "from importlib import import_module\nimport_module('subprocess')\n",
                 "from importlib import import_module as load\nload('subprocess')\n",
                 "import pkgutil\npkgutil.resolve_name('subprocess:run')\n",
                 "import pydoc\npydoc.locate('subprocess.run')\n",
                 "from pydoc import locate\nlocate('subprocess.run')\n")
# A synthetic entry tree for the completeness vectors: (rel, source).
SYNTHETIC = (("tools/new_reader.py", "import helper_mod\n"), ("tools/helper_mod.py", "import subprocess\n"),
             ("tools/plain.py", "import json\n"), ("tools/dynamic.py", "import importlib\nimportlib.import_module(name)\n"),
             ("tools/launched.py", "import os\nos.waitpid(1, 0)\n"),
             ("tools/loader.py", "import runpy\nrunpy.run_path('tools/helper_mod.py')\n"),
             ("tools/loader_moved.py", "import runpy\nrunpy.run_path('tools/plain.py')\n"),
             ("tools/loader_var.py", "import runpy\ntarget = 'tools/helper_mod.py'\nrunpy.run_path(target)\n"),
             ("tools/loader_var_moved.py", "import runpy\ntarget = 'tools/plain.py'\nrunpy.run_path(target)\n"))
# One reviewed row per loader, each naming the load of tools/helper_mod.py: tools/loader_moved.py loads another
# literal target, and tools/loader_var_moved.py assigns another target to the variable its unchanged call reads.
SYNTHETIC_REVIEWED = {rel: (("runpy.run_path('tools/helper_mod.py')",), ("tools/helper_mod.py",))
                      for rel in ("tools/loader.py", "tools/loader_moved.py")}
SYNTHETIC_REVIEWED.update((rel, (("runpy.run_path(target)",), ("tools/helper_mod.py",)))
                          for rel in ("tools/loader_var.py", "tools/loader_var_moved.py"))


def _synthetic_reads(module, reviewed=None):
    trees = {rel: ast.parse(source) for rel, source in SYNTHETIC}

    def reads_of(rel):
        return module.closure_reads(rel, trees.__getitem__, trees.__contains__, reviewed)
    return reads_of


def _fake_fs(unreadable=False, unlistable=False, absent=()):
    """(listdir, walk, lexists) over an in-memory launcher tree under FAKE_ROOT: tools/ holds a.sh and b.py,
    opf/ holds seen.sh, and each declared launcher exists unless absent names it. unreadable makes the walk
    report opf/hidden unreadable, as os.walk does, through onerror only; unlistable makes tools/ unlistable."""
    def listdir(path):
        if unlistable:
            raise PermissionError(13, "Permission denied", str(path))
        return ["b.py", "a.sh"]

    def walk(top, onerror=None):
        yield str(top), [], ["seen.sh"]
        if unreadable and onerror is not None:
            onerror(PermissionError(13, "Permission denied", str(Path(top) / "hidden")))

    def lexists(path):
        return Path(path).relative_to(FAKE_ROOT).as_posix() not in absent
    return listdir, walk, lexists


def _link_above_findings(module):
    """module.legacy_place_finding on a small tree whose opf/tools folder is a link to tools/, so the OPF copy is
    the canonical file, and on the real tree."""
    with tempfile.TemporaryDirectory(prefix="child-status-coverage-selftest-") as base:
        root = Path(base)
        (root / "tools").mkdir()
        (root / CANONICAL_REL).write_bytes(b"x\n")
        (root / "opf").mkdir()
        (root / "opf" / "tools").symlink_to(root / "tools")
        return module.legacy_place_finding(root), module.legacy_place_finding(ROOT)


def _vectors(module, trees, texts, canonical_tree):
    """{vector id: ok} for every static vector, against module (this gate or a mutant of it); a vector whose
    evaluation raises is not ok."""
    m = module
    handlers, events = _dict_keys(trees["hook"], "HANDLERS"), _dict_keys(trees["hook"], "HANDLER_EVENT")
    local_probe, opf_probe = RUNNER_PROBES[0][1], RUNNER_PROBES[1][1]
    reads_of = _synthetic_reads(m)
    entries = {"tools/new_reader.py", "tools/plain.py", "tools/launched.py"}
    launched = {"tools/launched.py"}

    def tmpl():
        return m.template(canonical_tree)

    def copies(key, names):
        return m.copy_findings(key, trees[key], tmpl(), names)

    state_rel, gitleaks_rel = "opf/tools/_opf_adopt_state.py", "tools/check_gitleaks_pin.py"

    def cli_copies(rel, key):
        """The CLI copies' leg 2 and 3 findings, every copy read from its real tree except rel, read from key's."""
        return m.cli_copy_findings(lambda each: trees[key] if each == rel else trees[each], tmpl())

    def raises(thunk):
        """True when thunk is cannot-evaluate; any other exception propagates, so the vector is not ok."""
        try:
            thunk()
        except m.CannotEvaluate:
            return True
        return False

    def shell(rel, key):
        return [finding.split(": ", 1)[1] for finding in m.shell_findings(rel, texts[key], m.SELF_ENTRIES)]

    def hooks(key):
        return m.hook_registration_findings(texts[key], handlers, events)

    def main_exit(form):
        return m.cli_entry_finding("opf", trees["main-exit-" + form], "opf.py") is not None

    def launchers(**fs):
        return m._shell_launchers(FAKE_ROOT, *_fake_fs(**fs))

    every_launcher = ["tools/a.sh", "opf/seen.sh"] + list(m.EXTRA_SHELL_LAUNCHERS)
    reviewed_reads = _synthetic_reads(m, SYNTHETIC_REVIEWED)
    ci_launcher = "opf/enforcement/ci/x.sh"
    outside = "names Python outside the steps of every job"
    grammar = "outside the workflow grammar the gate reads: "
    deeper = grammar + "a line deeper than the keys around it (a continued scalar or a misplaced key)"
    def not_probe_in(rel, job, after="setup-python"):
        return ("{}: job {}: the step right after {} is not the child-status probe step exactly (its "
                "name, shell: bash and run, and no other key)").format(rel, job, after)

    not_probe = not_probe_in("w", "lone")

    def workflow(key):
        return m.workflow_findings("w", texts[key])

    def quality_workflow(key):
        return m.workflow_findings(m.HOST_PATCH_WORKFLOW, texts[key])

    # The host-patch job ids, built here from their own literal lane table (suite id to shard count), never
    # from HOST_PATCH_JOBS or HOST_PATCH_SHARDS, so that an id added to or dropped from HOST_PATCH_JOBS turns a
    # vector red; each id is held by the host-pin order under it, accepted in quality.yml only. Each config
    # lane's vector holds every shard job of that lane, so a shard dropped anywhere in a lane is red.
    host_shards = {"git-fixture-env-config-combined": 12, "git-fixture-env-config-malformed": 12,
                   "git-fixture-env-config-system": 19}
    host_lanes = {lane: tuple("{}-shard-{}-host-patch".format(lane, shard) for shard in range(1, count + 1))
                  for lane, count in host_shards.items()}
    host_jobs = ("opf-host-patch", "git-fixture-env-core-host-patch",
                 *(job for jobs in host_lanes.values() for job in jobs))

    def host_job_held(job):
        text = texts["host-pin-before-probe"].replace("opf-host-patch", job, 1)
        return (not m.workflow_findings(m.HOST_PATCH_WORKFLOW, text)
                and m.workflow_findings("w", text) == [not_probe_in("w", job)])

    vectors = (
        ("copies/real-copies-identical", lambda: not copies("opf", m.CANONICAL_NAMES)
         and not copies("selftest", m.CANONICAL_NAMES) and not copies("hook", m.HOOK_NAMES)
         and m.legacy_identity_finding(texts["canonical-bytes"], texts["legacy-bytes"]) is None),
        ("copies/drift-is-finding", lambda: any("_child_status_refusal differs" in finding
                                                for finding in copies("opf-drift", m.CANONICAL_NAMES))),
        # One changed byte of the OPF probe copy's usage text: the per-name AST checks and its entry line still
        # pass, and only the byte check reports it, at that byte.
        ("copies/legacy-one-byte-drift-is-finding", lambda: not m.copy_findings(
            "legacy-drift", ast.parse(texts["legacy-drift"]), tmpl(), m.CANONICAL_NAMES)
         and m.cli_entry_finding("legacy-drift", ast.parse(texts["legacy-drift"]), "_child_status.py",
                                 exact=False) is None
         and "at byte {};".format(texts["canonical-bytes"].index(b"usage: _child_status.py")) in (
             m.legacy_identity_finding(texts["canonical-bytes"], texts["legacy-drift"]) or "")),
        # The OPF copy reached through a link to tools/ in a folder above it: the bytes are equal, and the place
        # check reports it.
        ("copies/legacy-link-above-is-finding", lambda: _link_above_findings(m) == (
            "{}: lies below a symbolic link; the two probe copies must stay files of their own".format(
                m.LEGACY_PROBE_REL), None)),
        # The OPF copy is classified as a self-guarded entry, so a read of a child's status there is no finding.
        ("entries/legacy-probe-self-guarded", lambda: m.classify(
            (m.LEGACY_PROBE_REL,), set(), lambda rel: (["os.waitpid"], []), (), False)
         == ({m.LEGACY_PROBE_REL: "SELF"}, [], [])),
        ("copies/missing-copy-is-finding", lambda: any("bound 0 times" in finding
                                                       for finding in copies("selftest-missing", m.CANONICAL_NAMES))),
        ("copies/hook-drift-is-finding", lambda: any("_CHILD_STATUS_PROBE_CODE differs" in finding
                                                     for finding in copies("hook-drift", m.HOOK_NAMES))),
        ("copies/rebound-guard-is-finding", lambda: any("_child_status_refusal_exit is bound 2 times" in finding
                                                        for finding in copies("selftest-guard-import",
                                                                              m.CANONICAL_NAMES))),
        ("entries/real-entries-pass", lambda: m.cli_entry_finding("opf", trees["opf"], "opf.py") is None
         and not main_exit("module")
         and m.cli_entry_finding("canonical", canonical_tree, "_child_status.py", exact=False) is None
         and m.hook_block_finding("hook", trees["hook"]) is None
         and all(m.self_test_entry_finding(rel, trees[rel], Path(rel).name) is None for rel in m.SELF_TEST_COPIES)
         and not m.cli_copy_findings(trees.__getitem__, tmpl())),
        ("entries/self-test-entry-shape", lambda: m.self_test_entry_finding(
            "state", trees["state-entry-bare"], "_opf_adopt_state.py") is not None),
        ("entries/self-test-guard-missing", lambda: m.self_test_entry_finding(
            "state", trees["state-guard-gone"], "_opf_adopt_state.py") is not None),
        ("entries/self-test-decorated", lambda: m.self_test_entry_finding(
            "state", trees["state-decorated"], "_opf_adopt_state.py") is not None),
        ("entries/self-test-rebound-assign", lambda: m.self_test_entry_finding(
            "state", trees["state-rebound-assign"], "_opf_adopt_state.py") is not None),
        ("entries/self-test-rebound-lambda", lambda: m.self_test_entry_finding(
            "state", trees["state-rebound-lambda"], "_opf_adopt_state.py") is not None),
        ("entries/self-test-rebound-import", lambda: m.self_test_entry_finding(
            "state", trees["state-rebound-import"], "_opf_adopt_state.py") is not None),
        ("entries/self-test-entry-checked", lambda: cli_copies(state_rel, "state-guard-gone") == [
            state_rel + ": its self_test() does not start with " + m.SELF_TEST_GUARD.format("_opf_adopt_state.py")]),
        ("entries/cli-entry-checked", lambda: cli_copies(gitleaks_rel, "gitleaks-entry-bare") == [
            gitleaks_rel + ": its __main__ entry is not exactly " + m.CLI_ENTRY.format("check_gitleaks_pin.py")]),
        ("entries/self-test-entry-pinned", lambda: [finding.split(": ", 1)[0] for finding in cli_copies(
            m.ENTRY_STATEMENT_REL, "opf-entry-statement-drift")] == [m.ENTRY_STATEMENT_REL]),
        ("entries/cli-line-shape", lambda: m.cli_entry_finding("opf", trees["opf-entry-bare"], "opf.py") is not None),
        ("entries/cli-extra-statement",
         lambda: m.cli_entry_finding("opf", trees["opf-entry-extra"], "opf.py") is not None),
        # _main_exit running main() by its global name, never its argument: the guard in the lambda never runs.
        ("entries/main-exit-skips-argument",
         lambda: m.cli_entry_finding("opf", trees["opf-main-exit-global"], "opf.py") is not None),
        # _main_exit bound again after its def, in each form the binding count reads: the entry line then calls
        # the new binding, and the guard in the lambda runs only if that calls its argument.
        ("entries/main-exit-tuple-rebind", lambda: main_exit("tuple-rebind")),
        ("entries/main-exit-list-rebind", lambda: main_exit("list-rebind")),
        ("entries/main-exit-try-rebind", lambda: main_exit("try-rebind")),
        ("entries/main-exit-if-rebind", lambda: main_exit("if-rebind")),
        ("entries/main-exit-import-alias", lambda: main_exit("import-alias")),
        ("entries/main-exit-for-target", lambda: main_exit("for-target")),
        ("entries/main-exit-with-target", lambda: main_exit("with-target")),
        ("entries/main-exit-walrus-target", lambda: main_exit("walrus-target")),
        ("entries/main-exit-augmented-target", lambda: main_exit("augmented-target")),
        ("entries/main-exit-global-rebind", lambda: main_exit("global-rebind")),
        ("entries/main-exit-match-capture", lambda: main_exit("match-capture")),
        ("entries/main-exit-deleted", lambda: main_exit("deleted")),
        ("entries/main-exit-type-alias", lambda: main_exit("type-alias")),
        # A yield after the final raise: _main_exit is a generator, and the entry's call runs none of its body.
        ("entries/main-exit-generator", lambda: main_exit("generator")),
        # Each shape condition alone: a decorator that replaces the function, a parameter not named main (the
        # body's main() is then the global one), a first statement that is not the try, the def only inside a
        # block (a finding, not a crash), and an async def, whose call runs none of its body.
        ("entries/main-exit-decorated", lambda: main_exit("decorated")),
        ("entries/main-exit-parameter-renamed", lambda: main_exit("parameter-renamed")),
        ("entries/main-exit-try-not-first", lambda: main_exit("try-not-first")),
        ("entries/main-exit-not-top-level", lambda: main_exit("not-top-level")),
        ("entries/main-exit-async", lambda: main_exit("async")),
        ("entries/hook-block-shape", lambda: m.hook_block_finding("hook", trees["hook-block-open"]) is not None),
        ("entries/hook-block-missing", lambda: m.hook_block_finding("hook", trees["hook-block-gone"]) is not None),
        ("entries/entry-function-real-pass", lambda: m.entry_function_finding(
            "decl", trees["declaration"], "check_opf_declaration.py") is None
         and m.self_test_first_finding("opf-decl", trees["opf-declaration"], "_opf_declaration.py") is None
         and not copies("declaration", m.CANONICAL_NAMES) and not copies("opf-declaration", m.CANONICAL_NAMES)),
        ("entries/self-test-first-guard-missing", lambda: m.self_test_first_finding(
            "opf-decl", trees["opf-declaration-guard-gone"], "_opf_declaration.py") is not None),
        ("entries/entry-function-guard-missing", lambda: m.entry_function_finding(
            "decl", trees["declaration-guard-gone"], "check_opf_declaration.py") is not None),
        ("entries/entry-function-guard-not-first", lambda: m.entry_function_finding(
            "decl", trees["declaration-guard-late"], "check_opf_declaration.py") is not None),
        ("entries/entry-function-rebound", lambda: m.entry_function_finding(
            "decl", trees["declaration-entry-rebound"], "check_opf_declaration.py") is not None),
        ("entries/entry-function-call-shape", lambda: m.entry_function_finding(
            "decl", trees["declaration-entry-bare"], "check_opf_declaration.py") is not None),
        ("entries/entry-function-extra-statement", lambda: m.entry_function_finding(
            "decl", trees["declaration-entry-extra"], "check_opf_declaration.py") is not None),
        ("entries/entry-function-parameter-default", lambda: "takes parameters" in (m.entry_function_finding(
            "decl", trees["declaration-entry-parameter"], "check_opf_declaration.py") or "")),
        ("entries/entry-function-guard-other-name", lambda: m.entry_function_finding(
            "decl", trees["declaration-guard-other-name"], "check_opf_declaration.py") is not None),
        ("entries/entry-rebound-decorated", lambda: "its _entry() is decorated" in (m.entry_function_finding(
            "decl", trees["entry-rebound-decorated"], "check_opf_declaration.py") or "")),
        ("copies/guard-rebound-decorated", lambda: any(
            "the inline copy of _child_status_refusal_exit is decorated" in finding
            for finding in copies("guard-rebound-decorated", m.CANONICAL_NAMES))),
        ("entries/entry-local-bindings-clean", lambda: m.entry_function_finding(
            "decl", trees["local-bindings"], "check_opf_declaration.py") is None
         and not copies("local-bindings", m.CANONICAL_NAMES)),
        ("entries/self-test-first-extra-statement", lambda: m.self_test_first_finding(
            "opf-decl", trees["opf-declaration-extra"], "_opf_declaration.py") is not None),
        ("entries/self-test-first-widened-test", lambda: m.self_test_first_finding(
            "opf-decl", trees["opf-declaration-widened"], "_opf_declaration.py") is not None),
        ("launchers/real-launchers-pass",
         lambda: m.runner_first_gate_finding("runner", texts["runner"], local_probe) is None
         and m.runner_first_gate_finding("opf", texts["opf-runner"], opf_probe) is None
         and not m.workflow_findings(m.HOST_PATCH_WORKFLOW, texts["quality"])
         and not hooks("hooks")
         and all(m.binds_here(texts[rel]) and not m.shell_findings(rel, texts[rel], m.SELF_ENTRIES)
                 for rel in SHELL_REAL)),
        ("launchers/runner-first-gate",
         lambda: m.runner_first_gate_finding("runner", texts["runner-moved"], local_probe) is not None),
        ("launchers/opf-runner-first-gate",
         lambda: m.runner_first_gate_finding("opf", texts["opf-runner-moved"], opf_probe) is not None),
        ("launchers/runner-prelude-launch", lambda: "a Python launch above the child-status probe" in (
            m.runner_first_gate_finding("runner", texts["runner-prelude-launch"], local_probe) or "")),
        ("launchers/workflow-first-step", lambda: any("job secrets:" in finding for finding in m.workflow_findings(
            m.HOST_PATCH_WORKFLOW, texts["quality-step-gone"]))),
        ("launchers/workflow-no-setup", lambda: any("0 setup-python" in finding for finding in m.workflow_findings(
            "lone", texts["no-setup"]))),
        ("launchers/workflow-names-py-file", lambda: any("0 setup-python" in finding for finding in
                                                         m.workflow_findings("lone", texts["shebang-job"]))),
        ("launchers/workflow-no-jobs-line", lambda: workflow("no-jobs-line") == ["w:3: " + outside]),
        ("launchers/workflow-python-before-setup", lambda: workflow("python-before-setup")
         == ["w:7: job lone: names Python before the child-status probe step"]),
        ("launchers/workflow-job-key-indented", lambda: workflow("job-key-indented")
         == ["w:2: " + grammar + "jobs: does not hold a mapping of jobs at two spaces"]),
        ("launchers/workflow-job-key-comment", lambda: workflow("job-key-comment")
         == ["w:14: " + grammar + "a value that is not a one-line scalar or a literal block scalar (|)"]),
        ("launchers/workflow-later-job-key", lambda: workflow("later-job-key") == ["w:11: " + deeper]),
        ("launchers/workflow-probe-in-block-scalar", lambda: workflow("probe-in-block-scalar") == [not_probe]),
        ("launchers/workflow-probe-if-false", lambda: workflow("probe-if-false") == [not_probe]),
        ("launchers/workflow-probe-continued", lambda: workflow("probe-continued") == ["w:11: " + deeper]),
        ("launchers/workflow-host-pin-before-probe", lambda: not quality_workflow("host-pin-before-probe")),
        ("launchers/workflow-host-pin-other-job", lambda: quality_workflow("host-pin-other-job")
         == [not_probe_in(m.HOST_PATCH_WORKFLOW, "lone")]),
        ("launchers/workflow-host-pin-opf-job-other-workflow", lambda: workflow("host-pin-before-probe")
         == [not_probe_in("w", "opf-host-patch")]),
        ("launchers/workflow-host-pin-git-job-other-workflow", lambda: workflow("host-pin-git-job")
         == [not_probe_in("w", "git-fixture-env-core-host-patch")]),
        ("launchers/workflow-host-pin-prefix-step", lambda: quality_workflow("host-pin-prefix")
         == [not_probe_in(m.HOST_PATCH_WORKFLOW, "opf-host-patch")]),
        ("launchers/workflow-host-pin-old-probe-name", lambda: quality_workflow("host-pin-old-probe")
         == [not_probe_in(m.HOST_PATCH_WORKFLOW, "opf-host-patch", "the Python host pin step")]),
        ("launchers/workflow-host-probe-ahead-of-pin", lambda: not quality_workflow("host-probe-ahead")),
        ("launchers/workflow-host-pin-jobs-exact", lambda: sorted(m.HOST_PATCH_JOBS) == sorted(host_jobs)),
        ("launchers/workflow-host-pin-job-opf", lambda: host_job_held(host_jobs[0])),
        ("launchers/workflow-host-pin-job-core", lambda: host_job_held(host_jobs[1])),
        ("launchers/workflow-host-pin-job-config-combined",
         lambda: all(host_job_held(job) for job in host_lanes["git-fixture-env-config-combined"])),
        ("launchers/workflow-host-pin-job-config-malformed",
         lambda: all(host_job_held(job) for job in host_lanes["git-fixture-env-config-malformed"])),
        ("launchers/workflow-host-pin-job-config-system",
         lambda: all(host_job_held(job) for job in host_lanes["git-fixture-env-config-system"])),
        ("launchers/workflow-scope-decide-before-probe", lambda: not quality_workflow("scope-decide-before-probe")),
        ("launchers/workflow-scope-decide-other-job", lambda: quality_workflow("scope-decide-other-job")
         == [not_probe_in(m.HOST_PATCH_WORKFLOW, "lone")]),
        ("launchers/workflow-scope-decide-other-workflow", lambda: workflow("scope-decide-before-probe")
         == [not_probe_in("w", "scope")]),
        ("launchers/workflow-scope-decide-old-probe-name", lambda: quality_workflow("scope-decide-old-probe")
         == [not_probe_in(m.HOST_PATCH_WORKFLOW, "scope", "the scope decision step")]),
        ("launchers/workflow-scope-probe-ahead-of-decide", lambda: not quality_workflow("scope-probe-ahead")),
        ("launchers/workflow-block-hash-line", lambda: workflow("block-hash-line")
         == ["w:9: job lone: names Python before the child-status probe step"]),
        ("launchers/workflow-defaults-after-steps", lambda: workflow("defaults-after-steps") == ["w:14: " + outside]),
        ("launchers/workflow-python-outside-run-step", lambda: workflow("python-outside-run-step")
         == ["w:13: job lone: names Python in a step with no run: key"]),
        ("launchers/workflow-job-continue-on-error", lambda: workflow("job-continue-on-error")
         == ["w: job lone launches Python and carries continue-on-error, which would mask a probe failure"]),
        ("launchers/workflow-outside-grammar", lambda: [
            [grammar in finding for finding in m.workflow_findings("w", text)] for text in texts["outside-grammar"]]
         == [[True]] * len(texts["outside-grammar"])),
        ("launchers/workflow-targets-hash-inside-word", lambda: m.workflow_targets(texts["targets-hash"])
         == {CANONICAL_REL, "tools/child.py"}),
        ("launchers/real-workflows-in-grammar", lambda: bool(texts["workflows"]) and all(
            m._workflow_jobs(m.read_workflow(text)) and not m.workflow_findings(rel, text)
            for rel, text in texts["workflows"])),
        ("launchers/workflow-interpreter-path-needs-probe", lambda: any(
            "0 setup-python" in finding for finding in m.workflow_findings("w", texts["interpreter-path-job"]))),
        ("launchers/workflow-interpreter-spelling", lambda: m.workflow_findings("w", texts["interpreter-spelling"])
         == ["w:13: names the interpreter /usr/bin/python3, not the python3 or python setup-python puts on PATH",
             "w:16: names the interpreter python3.14, not the python3 or python setup-python puts on PATH"]),
        ("launchers/workflow-hash-inside-word", lambda: any(
            "0 setup-python" in finding for finding in m.workflow_findings("w", texts["hash-inside-word"]))),
        ("launchers/hook-command-exact", lambda: [finding.split(": ", 1)[1] for finding in hooks("hooks-echo")]
         == ["a hook command runs 'echo', not exactly 'python3'"]),
        ("launchers/hook-args-exact", lambda: [finding.split(": ", 1)[1].split(" are ")[0]
                                               for finding in hooks("hooks-prepended")] == ["a hook command's args"]),
        ("launchers/shell-target-unguarded", lambda: shell("shell", "shell-unguarded")
         == ["launches tools/check_leaks.py, resolved to tools/check_leaks.py, which is not a self-guarded entry"]),
        ("launchers/shell-outside-repository", lambda: shell(ci_launcher, "shell-outside") == [
            "launches /tmp/opf.py, which does not resolve to a path inside the repository",
            "launches $here/../../../../opf/tools/opf.py, which does not resolve to a path inside the repository",
            "launches $OPF_DIR/opf.py, which does not resolve to a path inside the repository"]),
        ("launchers/shell-same-name-unguarded", lambda: shell(ci_launcher, "shell-same-name") == [
            "launches tools/opf.py, resolved to tools/opf.py, which is not a self-guarded entry",
            "launches ${OPF_TOOL:-$here/../tools/opf.py, resolved to opf/enforcement/tools/opf.py, which is not a "
            "self-guarded entry"]),
        ("launchers/shell-here-unbound", lambda: shell(SHELL_REAL[0], "shell-here-unbound") == [
            "launches ${OPF_TOOL:-$here/../../tools/opf.py, which does not resolve to a path inside the "
            "repository"]),
        ("launchers/shell-dir-unbound", lambda: shell(SHELL_REAL[1], "shell-dir-unbound") == [
            "launches ${OPF_TOOL:-$here/../../tools/opf.py, which does not resolve to a path inside the "
            "repository"]),
        ("launchers/unreadable-dir-cannot-evaluate", lambda: launchers() == (every_launcher, [])
         and raises(lambda: launchers(unreadable=True))),
        ("launchers/unlistable-dir-cannot-evaluate", lambda: raises(lambda: launchers(unlistable=True))),
        ("launchers/absent-declared-launcher", lambda: launchers(absent=m.EXTRA_SHELL_LAUNCHERS[:1]) == (
            every_launcher[:2] + list(m.EXTRA_SHELL_LAUNCHERS[1:]),
            [m.EXTRA_SHELL_LAUNCHERS[0] + ": a declared shell launcher (EXTRA_SHELL_LAUNCHERS) that does not exist"])),
        ("launchers/undecodable-cannot-evaluate", lambda: m._decoded(b"ok\n", "x.sh") == "ok\n"
         and raises(lambda: m._decoded(b"python3 -I -B \xff.py\n", "x.sh"))),
        ("completeness/unclassified-hook-mode", lambda: any("no_such_mode" in finding for finding in
                                                            m.hook_registration_findings(
                                                                texts["hooks-unregistered"], handlers, events))),
        ("completeness/unlisted-residual-is-finding", lambda: [
            finding.split(": ", 1)[0] for finding in m.classify(
                entries, launched, reads_of, ("tools/launched.py",), False)[1]] == ["tools/new_reader.py"]),
        ("completeness/stale-residual-is-finding", lambda: m.classify(
            entries, launched, reads_of, ("tools/launched.py", "tools/new_reader.py", "tools/plain.py"), False)[:2]
         == ({"tools/launched.py": "LAUNCHER", "tools/new_reader.py": "RESIDUAL", "tools/plain.py": "NOT-APPLICABLE"},
             ["tools/plain.py: listed in DIRECT_LAUNCH_RESIDUAL but now NOT-APPLICABLE (stale)"])),
        ("completeness/gone-residual-is-finding", lambda: m.classify(
            launched, launched, reads_of, ("tools/gone.py", "tools/launched.py"), False)[1]
         == ["tools/gone.py: listed in DIRECT_LAUNCH_RESIDUAL but no longer an entry point (stale)"]),
        ("completeness/dynamic-load-cannot-evaluate", lambda: [
            "import_module" in reason for reason in m.classify({"tools/dynamic.py"}, set(), reads_of, (), False)[2]]
         == [True]),
        ("completeness/switch-flips", lambda: [
            "DIRECT_LAUNCH_CHECK is on" in finding
            for finding in m.classify(launched, launched, reads_of, ("tools/launched.py",), True)[1]] == [True]),
        ("completeness/scan-sees-every-api",
         lambda: all(m.module_reads(ast.parse(snippet))[0] for snippet in API_SNIPPETS)),
        ("completeness/scan-sees-every-load",
         lambda: all(m.module_reads(ast.parse(snippet))[1] for snippet in LOAD_SNIPPETS)),
        ("completeness/reviewed-load-target-pinned", lambda: reviewed_reads("tools/loader.py")
         == ([("tools/helper_mod.py", "import subprocess")], [])
         and reviewed_reads("tools/loader_moved.py") == ([], [("tools/loader_moved.py",
                                                               "runpy.run_path('tools/plain.py')")])),
        # The limit (R13): the call text pins a variable target's expression, not its value, so the moved
        # assignment stays reviewed and the scan follows the row's target, not the one now assigned.
        ("completeness/reviewed-variable-target-limit", lambda: reviewed_reads("tools/loader_var_moved.py")
         == reviewed_reads("tools/loader_var.py") == ([("tools/helper_mod.py", "import subprocess")], [])),
        ("completeness/scan-follows-local-imports",
         lambda: reads_of("tools/new_reader.py")[0] == [("tools/helper_mod.py", "import subprocess")]),
        ("completeness/scan-clean-module", lambda: reads_of("tools/plain.py") == ([], [])),
    )

    def rebound(form, named):
        """True when the rebinding of form is a finding for _entry and names it (form, line)."""
        finding = m.entry_function_finding("decl", trees["entry-rebound-" + form], "check_opf_declaration.py") or ""
        return "_entry is bound 2 times" in finding and named.format("_entry") + " (line " in finding

    def guard_rebound(form, named):
        """True when the rebinding of form is a copy finding for _child_status_refusal_exit that names it."""
        return any("the inline copy of _child_status_refusal_exit is bound 2 times" in finding
                   and named.format("_child_status_refusal_exit") + " (line " in finding
                   for finding in copies("guard-rebound-" + form, m.CANONICAL_NAMES))

    for form, _statement, named in REBINDINGS:
        vectors += (("entries/entry-rebound-" + form, lambda form=form, named=named: rebound(form, named)),
                    ("copies/guard-rebound-" + form, lambda form=form, named=named: guard_rebound(form, named)))
    out = {}
    for vector, thunk in vectors:
        try:
            out[vector] = bool(thunk())
        except Exception:
            out[vector] = False
    return out

# Each mutant removes one check from the gate half of this file (the part before the self-test section): (mutant
# id, exact source text, replacement, the vector that must then fail).
MUTANTS = (
    ("copy-compare", "elif ast.dump(nodes[0]) != tmpl[name]:", "elif False:", "copies/drift-is-finding"),
    ("legacy-identity", "    if legacy == canonical:\n        return None\n", "    return None\n",
     "copies/legacy-one-byte-drift-is-finding"),
    ("legacy-place", "        if (root / rel).resolve() != root.resolve() / rel:\n", "        if False:\n",
     "copies/legacy-link-above-is-finding"),
    ("legacy-self-entry", "SELF_ENTRIES = frozenset((CANONICAL_REL, LEGACY_PROBE_REL, COVERAGE_REL)",
     "SELF_ENTRIES = frozenset((CANONICAL_REL, COVERAGE_REL)", "entries/legacy-probe-self-guarded"),
    ("copy-count", "        if len(bindings) != 1 or len(nodes) != 1:\n            out.append(",
     "        if False:\n            out.append(", "copies/missing-copy-is-finding"),
    ("copy-binding-count", "        bindings = _bindings(tree, name)\n",
     "        bindings = [(node.lineno, \"a top-level definition\") for node in _top_definitions(tree, name)]\n",
     "copies/guard-rebound-tuple"),
    ("copy-decorated", "elif getattr(nodes[0], \"decorator_list\", None):", "elif False:",
     "copies/guard-rebound-decorated"),
    ("binding-global", "if isinstance(node, ast.Global) and name in node.names]", "if False]",
     "entries/entry-rebound-global"),
    ("binding-store",
     "if isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, (ast.Store, ast.Del)):",
     "if False:", "copies/guard-rebound-namespace-store"),
    ("binding-nested", "            children = list(ast.iter_child_nodes(node))\n",
     "            children = [child for child in ast.iter_child_nodes(node)\n"
     "                        if node is tree or not isinstance(child, ast.stmt)]\n", "entries/entry-rebound-if"),
    ("binding-import", "        return [\"an import\" for alias in node.names",
     "        return [\"an import\" for alias in node.names if False", "copies/guard-rebound-import"),
    ("binding-from-import", "                if (alias.asname or alias.name) in (name, \"*\")]",
     "                if False]", "entries/entry-rebound-from-import"),
    ("binding-handler", "        return [\"an except-as name\"] if node.name == name else []\n",
     "        return []\n", "entries/entry-rebound-except-as"),
    ("binding-match", "        return [\"a match capture\"] if (node.rest",
     "        return [] if (node.rest", "copies/guard-rebound-match"),
    ("binding-match-star", "(ast.MatchAs, ast.MatchStar, ast.MatchMapping)", "(ast.MatchAs, ast.MatchMapping)",
     "copies/guard-rebound-match-star"),
    ("binding-match-mapping-rest", "(ast.MatchAs, ast.MatchStar, ast.MatchMapping)", "(ast.MatchAs, ast.MatchStar)",
     "entries/entry-rebound-match-mapping-rest"),
    ("binding-star-import", "if (alias.asname or alias.name) in (name, \"*\")]",
     "if (alias.asname or alias.name) == name]", "copies/guard-rebound-star-import"),
    ("binding-async-article", " else \"an \" if isinstance(node, ast.AsyncFunctionDef) else \"a \"", " else \"a \"",
     "entries/entry-rebound-async-def"),
    ("binding-def-header", "children = node.decorator_list + [node.args] + (", "children = node.decorator_list + (",
     "entries/entry-rebound-def-default"),
    ("binding-class-bases", "children = node.decorator_list + node.bases + node.keywords",
     "children = node.decorator_list + node.keywords", "copies/guard-rebound-class-base"),
    ("binding-class-keywords", "children = node.decorator_list + node.bases + node.keywords",
     "children = node.decorator_list + node.bases", "entries/entry-rebound-class-keyword"),
    ("binding-lambda-defaults", "            children = [node.args]\n", "            children = []\n",
     "copies/guard-rebound-lambda-default"),
    ("binding-comprehension-ifs", "children, targets = [node.iter] + node.ifs, [node.target]",
     "children, targets = [node.iter], [node.target]", "entries/entry-rebound-comprehension-if"),
    ("binding-class-body-stores", "            stack.extend((statement, statement, True) for statement in node.body)\n",
     "", "copies/guard-rebound-class-body-store"),
    ("binding-comprehension-starred", "                    targets.append(target.value)\n",
     "                    pass\n", "entries/entry-rebound-comprehension-starred"),
    ("binding-delete",
     "if isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, (ast.Store, ast.Del)):",
     "if isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, ast.Store):",
     "copies/guard-rebound-attribute-del"),
    ("binding-function-bodies",
     "children = node.decorator_list + [node.args] + ([node.returns] if node.returns else [])",
     "children = node.decorator_list + [node.args] + ([node.returns] if node.returns else []) + node.body",
     "entries/entry-local-bindings-clean"),
    ("binding-class-bodies", "stack.extend((statement, statement, True) for statement in node.body)",
     "stack.extend((statement, statement, False) for statement in node.body)", "entries/entry-local-bindings-clean"),
    ("binding-comprehension-targets", "                elif not isinstance(target, ast.Name):\n",
     "                else:\n", "entries/entry-local-bindings-clean"),
    ("cli-entry-call", "or ast.dump(block.body[-1]) != want", "or False", "entries/cli-line-shape"),
    ("cli-entry-exact", "or (exact and len(block.body) != 1)", "or False", "entries/cli-extra-statement"),
    ("entry-function-call", "if len(body) != 1 or ast.dump(body[-1]) != entry:", "if len(body) != 1:",
     "entries/entry-function-call-shape"),
    ("entry-function-exact", "if len(body) != 1 or ast.dump(body[-1]) != entry:",
     "if not body or ast.dump(body[-1]) != entry:", "entries/entry-function-extra-statement"),
    ("entry-function-once",
     "if len(bindings) != 1 or len(definitions) != 1 or not isinstance(definitions[0], ast.FunctionDef):",
     "if not isinstance(definitions[0], ast.FunctionDef):", "entries/entry-function-rebound"),
    ("entry-binding-count", "    bindings = _bindings(tree, \"_entry\")\n",
     "    bindings = [(node.lineno, \"a top-level definition\") for node in _top_definitions(tree, \"_entry\")]\n",
     "entries/entry-rebound-tuple"),
    ("entry-decorated", "    if definitions[0].decorator_list:\n", "    if False:\n",
     "entries/entry-rebound-decorated"),
    ("entry-parameters", "if ast.dump(definitions[0].args) != ", "if False and ast.dump(definitions[0].args) != ",
     "entries/entry-function-parameter-default"),
    ("entry-guard-present", "    if statements[:1] != [guard]:\n", "    if False:\n",
     "entries/entry-function-guard-missing"),
    ("entry-guard-first", "if statements[:1] != [guard]:", "if guard not in statements:",
     "entries/entry-function-guard-not-first"),
    ("entry-guard-name", "if statements[:1] != [guard]:",
     "if [statement.split(\", args=\")[0] for statement in statements[:1]] != [guard.split(\", args=\")[0]]:",
     "entries/entry-function-guard-other-name"),
    ("self-test-first-compare", "if block is None or [ast.dump(statement) for statement in block.body] != expected:",
     "if block is None:", "entries/self-test-first-guard-missing"),
    ("self-test-first-last-only",
     "if block is None or [ast.dump(statement) for statement in block.body] != expected:",
     "if block is None or [ast.dump(statement) for statement in block.body][-1:] != expected[-1:]:",
     "entries/self-test-first-widened-test"),
    ("self-test-first-ends-only",
     "if block is None or [ast.dump(statement) for statement in block.body] != expected:",
     "if block is None or [ast.dump(statement) for statement in block.body[:1] + block.body[-1:]] != expected:",
     "entries/self-test-first-extra-statement"),
    ("main-exit-wired", "    return main_exit_finding(rel, tree) if name in CLI_ENTRY_BY_NAME else None\n",
     "    return None\n", "entries/main-exit-skips-argument"),
    ("main-exit-call", "            or [ast.dump(statement) for statement in body[0].body] != want):",
     "            or False):", "entries/main-exit-skips-argument"),
    ("main-exit-single", "nodes[0] if len(nodes) == 1 and isinstance(nodes[0], ast.FunctionDef)",
     "nodes[0] if isinstance(nodes[0], ast.FunctionDef)", "entries/main-exit-not-top-level"),
    ("main-exit-function", "len(nodes) == 1 and isinstance(nodes[0], ast.FunctionDef)", "len(nodes) == 1",
     "entries/main-exit-async"),
    ("main-exit-decorator", "if (function is None or function.decorator_list\n", "if (function is None\n",
     "entries/main-exit-decorated"),
    ("main-exit-args", "            or ast.dump(function.args) != ast.dump(ast.parse(MAIN_EXIT_DEF).body[0].args)\n",
     "", "entries/main-exit-parameter-renamed"),
    ("main-exit-try", "or not body or not isinstance(body[0], ast.Try)", "or not body",
     "entries/main-exit-try-not-first"),
    ("main-exit-no-yield", "    if _yields(function):\n", "    if False:\n", "entries/main-exit-generator"),
    ("main-exit-bound-once", "    if len(bindings) != 1:\n", "    if False:\n", "entries/main-exit-tuple-rebind"),
    ("self-test-entry", "if block is None or [ast.dump(statement) for statement in block.body] != want:",
     "if block is None:", "entries/self-test-entry-shape"),
    ("self-test-guard", "    if not body or ast.dump(body[0]) != guard:\n", "    if not body:\n",
     "entries/self-test-guard-missing"),
    ("self-test-decorated", " or tests[0].decorator_list", "", "entries/self-test-decorated"),
    ("self-test-bound-once", ' or len(_bindings(tree, "self_test")) != 1', "",
     "entries/self-test-rebound-lambda"),
    ("binding-name-store", "        stored = node.id == name and isinstance(node.ctx, (ast.Store, ast.Del))\n",
     "        stored = False\n", "entries/self-test-rebound-assign"),
    ("binding-from-import-self-test", "                if (alias.asname or alias.name) in (name, \"*\")]",
     "                if False]", "entries/self-test-rebound-import"),
    ("copy-bindings", "        if len(bindings) != 1 or len(nodes) != 1:\n", "        if len(nodes) != 1:\n",
     "copies/rebound-guard-is-finding"),
    ("copy-loop-self-test-entry", "finding = (self_test_entry_finding(rel, tree, name) if rel in SELF_TEST_COPIES",
     "finding = (None if rel in SELF_TEST_COPIES", "entries/self-test-entry-checked"),
    ("copy-loop-cli-entry", "                   else cli_entry_finding(rel, tree, name))", "                   else None)",
     "entries/cli-entry-checked"),
    ("entry-statement-call", "finding = entry_statement_finding(rel, tree) if rel == ENTRY_STATEMENT_REL else None",
     "finding = None", "entries/self-test-entry-pinned"),
    ("entry-statement-compare",
     "\n                and ast.dump(ast.parse(value.value)) == ast.dump(ast.parse(SELF_TEST_ENTRY)))", ")",
     "entries/self-test-entry-pinned"),
    ("hook-block-compare", "    if got != want:\n", "    if False:\n", "entries/hook-block-shape"),
    ("runner-first", "if line.split() != probe_line.split():", "if False:", "launchers/runner-first-gate"),
    ("runner-prelude", "        if _names_python(line):\n            return", "        if False:\n            return",
     "launchers/runner-prelude-launch"),
    ("workflow-step", "if probe == len(steps) or _step_pairs(steps[probe]) != want_probe:",
     "if probe == len(steps):", "launchers/workflow-first-step"),
    ("workflow-step-keys", "_step_pairs(steps[probe]) != want_probe",
     "_step_pairs(steps[probe])[:len(want_probe)] != want_probe", "launchers/workflow-probe-if-false"),
    ("workflow-host-pin-accept",
     "if (rel == HOST_PATCH_WORKFLOW and job in HOST_PATCH_JOBS and probe < len(steps)\n"
     "                and _step_pairs(steps[probe]) == HOST_PIN_STEP):",
     "if False:", "launchers/workflow-host-pin-before-probe"),
    ("workflow-host-pin-scope", "rel == HOST_PATCH_WORKFLOW and job in HOST_PATCH_JOBS and probe",
     "rel == HOST_PATCH_WORKFLOW and probe", "launchers/workflow-host-pin-other-job"),
    ("workflow-host-pin-workflow-scope", "rel == HOST_PATCH_WORKFLOW and job in HOST_PATCH_JOBS",
     "job in HOST_PATCH_JOBS", "launchers/workflow-host-pin-opf-job-other-workflow"),
    ("workflow-host-pin-workflow-true", "        if (rel == HOST_PATCH_WORKFLOW and", "        if (True and",
     "launchers/workflow-host-pin-git-job-other-workflow"),
    ("workflow-host-pin-prefix", "_step_pairs(steps[probe]) == HOST_PIN_STEP",
     "_step_pairs(steps[probe])[:len(HOST_PIN_STEP)] == HOST_PIN_STEP",
     "launchers/workflow-host-pin-prefix-step"),
    ("workflow-probe-either-name", "if probe == len(steps) or _step_pairs(steps[probe]) != want_probe:",
     "if probe == len(steps) or _step_pairs(steps[probe]) not in (PROBE_STEP, HOST_PROBE_STEP):",
     "launchers/workflow-host-pin-old-probe-name"),
    ("workflow-host-pin-early", "if position < probe and position != pin:", "if position < probe:",
     "launchers/workflow-host-pin-before-probe"),
    ("host-patch-job-extra", '("opf-host-patch", ', '("opf-host-patch", "git-fixture-env-host-patch", ',
     "launchers/workflow-host-pin-jobs-exact"),
    ("host-patch-job-opf", '("opf-host-patch", ', "(", "launchers/workflow-host-pin-job-opf"),
    ("host-patch-job-core", '"git-fixture-env-core-host-patch",', "", "launchers/workflow-host-pin-job-core"),
    ("host-patch-job-config-combined", '{"git-fixture-env-config-combined": 12, ', "{",
     "launchers/workflow-host-pin-job-config-combined"),
    ("host-patch-job-config-malformed", '"git-fixture-env-config-malformed": 12,', "",
     "launchers/workflow-host-pin-job-config-malformed"),
    ("host-patch-job-config-system", '"git-fixture-env-config-system": 19}', "}",
     "launchers/workflow-host-pin-job-config-system"),
    # One shard job dropped from a lane: the last (the shard count reduced) and one in the middle.
    ("host-patch-job-last-shard", '"git-fixture-env-config-system": 19}', '"git-fixture-env-config-system": 18}',
     "launchers/workflow-host-pin-job-config-system"),
    ("host-patch-job-middle-shard", "for shard in range(1, count + 1)))",
     'for shard in range(1, count + 1) if (lane, shard) != ("git-fixture-env-config-malformed", 6)))',
     "launchers/workflow-host-pin-job-config-malformed"),
    ("workflow-scope-decide-accept",
     "elif (rel == HOST_PATCH_WORKFLOW and job == SCOPE_JOB_ID and probe < len(steps)\n"
     "                and _step_pairs(steps[probe]) == SCOPE_DECIDE_STEP):",
     "elif False:", "launchers/workflow-scope-decide-before-probe"),
    ("workflow-scope-decide-job", "rel == HOST_PATCH_WORKFLOW and job == SCOPE_JOB_ID and probe",
     "rel == HOST_PATCH_WORKFLOW and probe", "launchers/workflow-scope-decide-other-job"),
    ("workflow-scope-decide-workflow", "elif (rel == HOST_PATCH_WORKFLOW and job == SCOPE_JOB_ID",
     "elif (job == SCOPE_JOB_ID", "launchers/workflow-scope-decide-other-workflow"),
    ("workflow-scope-probe-name", "pin, probe, want_probe = probe, probe + 1, SCOPE_PROBE_STEP",
     "pin, probe, want_probe = probe, probe + 1, PROBE_STEP", "launchers/workflow-scope-decide-old-probe-name"),
    ("workflow-setup", "        if len(setups) != 1:\n", "        if False:\n", "launchers/workflow-no-setup"),
    ("workflow-py-word", "return bool(PYTHON_WORD_RE.search(text) or PY_WORD_RE.search(text))",
     "return bool(PYTHON_WORD_RE.search(text))", "launchers/workflow-names-py-file"),
    ("workflow-early", "            if position < probe and position != pin:\n", "            if False:\n",
     "launchers/workflow-python-before-setup"),
    ("workflow-outside", "for index, _value in named if index not in placed)", "for index, _value in named if False)",
     "launchers/workflow-defaults-after-steps"),
    ("workflow-run-step", "elif position > probe and not any(", "elif False and not any(",
     "launchers/workflow-python-outside-run-step"),
    ("workflow-job-masking", "if any(key == \"continue-on-error\" for",
     "if False and any(key == \"continue-on-error\" for", "launchers/workflow-job-continue-on-error"),
    ("workflow-jobs-indent", " or child[1] != JOBS_INDENT:", ":", "launchers/workflow-job-key-indented"),
    ("grammar-deeper", "            if _indent(lines[at]) > indent:\n                raise _OutsideGrammar(",
     "            if _indent(lines[at]) > indent:\n                at += 1\n                continue\n"
     "                raise _OutsideGrammar(", "launchers/workflow-probe-continued"),
    ("grammar-plain", "    return (bool(value) and value == value.strip()",
     "    return True or (bool(value) and value == value.strip()", "launchers/workflow-job-key-comment"),
    ("grammar-repeated-key", "        if key in keys:\n", "        if False:\n", "launchers/workflow-outside-grammar"),
    ("literal-hash", "    if kind == \"text\":\n        return list(body)\n",
     "    if kind == \"text\":\n        return [(index, line) for index, line in body\n"
     "                if not line.lstrip().startswith(\"#\")]\n", "launchers/workflow-block-hash-line"),
    ("workflow-interpreter", "if word not in PLAIN_INTERPRETERS]", "if False]",
     "launchers/workflow-interpreter-spelling"),
    ("workflow-interpreter-word", r"(?<![\w.])(?<![A-Za-z0-9]-)(?:[^\s;|&()<>=]*/)?python[0-9.]*[a-z]?(?![\w.-])",
     r"(?<![\w./-])python3?(?=\s)", "launchers/workflow-interpreter-path-needs-probe"),
    ("comment-split", "return bool(PYTHON_WORD_RE.search(text) or PY_WORD_RE.search(text))",
     "return bool(PYTHON_WORD_RE.search(text.split(\"#\", 1)[0]) or PY_WORD_RE.search(text.split(\"#\", 1)[0]))",
     "launchers/workflow-hash-inside-word"),
    ("targets-comment-split", "for match in PY_LAUNCH_RE.finditer(value)}",
     "for match in PY_LAUNCH_RE.finditer(value.split(\"#\", 1)[0])}", "launchers/workflow-targets-hash-inside-word"),
    ("hook-command", "        if command.get(\"command\") != HOOK_COMMAND:\n", "        if False:\n",
     "launchers/hook-command-exact"),
    ("hook-args", "and len(args) == len(HOOK_ARGS) + 1 and args[:-1] == HOOK_ARGS",
     "and HOOK_TARGET in args and args.index(HOOK_TARGET) == len(args) - 2", "launchers/hook-args-exact"),
    ("shell-target", "            elif target not in self_rels:\n", "            elif False:\n",
     "launchers/shell-same-name-unguarded"),
    ("shell-absolute", "if not word or word.startswith(\"/\") or any(", "if not word or any(",
     "launchers/shell-outside-repository"),
    ("shell-climb", "    if path == \"..\" or path.startswith(\"../\"):\n", "    if False:\n",
     "launchers/shell-outside-repository"),
    ("shell-here", "    return form is not None\n", "    return True\n", "launchers/shell-here-unbound"),
    ("shell-dir", "        return _single_binding(lines, DIR_ASSIGN_RE, (DIR_BINDING,)) is not None\n",
     "        return True\n", "launchers/shell-dir-unbound"),
    ("walk-error", "walk(Path(root) / \"opf\", onerror=_fail)", "walk(Path(root) / \"opf\")",
     "launchers/unreadable-dir-cannot-evaluate"),
    ("listdir-error", "    except OSError as exc:\n        raise CannotEvaluate(\"{}: cannot be listed",
     "    except ArithmeticError as exc:\n        raise CannotEvaluate(\"{}: cannot be listed",
     "launchers/unlistable-dir-cannot-evaluate"),
    ("declared-launcher", "        if lexists(Path(root) / rel):\n", "        if True:\n",
     "launchers/absent-declared-launcher"),
    ("decode-strict", "        return data.decode(\"utf-8\")\n", "        return data.decode(\"utf-8\", \"replace\")\n",
     "launchers/undecodable-cannot-evaluate"),
    ("hook-mode", "if mode not in handlers or mode not in events:", "if False:",
     "completeness/unclassified-hook-mode"),
    ("unlisted", "        elif rel not in listed:\n", "        elif False:\n",
     "completeness/unlisted-residual-is-finding"),
    ("stale", 'elif classes[rel] in ("SELF", "NOT-APPLICABLE"):', "elif False:",
     "completeness/stale-residual-is-finding"),
    ("gone", "        if rel not in classes:\n            findings.append(",
     "        if False:\n            findings.append(", "completeness/gone-residual-is-finding"),
    ("dynamic", "            if dynamic:\n", "            if False:\n", "completeness/dynamic-load-cannot-evaluate"),
    ("switch", "        if direct_check:\n", "        if False:\n", "completeness/switch-flips"),
    ("scan-os", "if _spells_os(node.value, os_names) and OS_SPAWN_RE.fullmatch(node.attr):",
     "if False:", "completeness/scan-sees-every-api"),
    ("scan-os-chain", "        return node.attr in OS_MODULES\n", "        return False\n",
     "completeness/scan-sees-every-api"),
    ("scan-os-modules", "    return _modules_key(node) in OS_MODULES\n", "    return False\n",
     "completeness/scan-sees-every-api"),
    ("scan-modules-spawn", "            if key is not None and (key.split", "            if False and (key.split",
     "completeness/scan-sees-every-api"),
    ("scan-os-star", "os_spawn = alias.name == \"*\" or OS_SPAWN_RE.fullmatch(alias.name)",
     "os_spawn = OS_SPAWN_RE.fullmatch(alias.name)", "completeness/scan-sees-every-api"),
    ("scan-names", "            if node.id in SPAWN_NAMES:\n", "            if False:\n",
     "completeness/scan-sees-every-api"),
    ("scan-load-attr", "            elif isinstance(callee, ast.Attribute) and callee.attr in DYNAMIC_ATTRS:\n",
     "            elif False:\n", "completeness/scan-sees-every-load"),
    ("scan-load-name", "if isinstance(callee, ast.Name) and callee.id in load_names:",
     "if isinstance(callee, ast.Name) and callee.id in DYNAMIC_NAMES:", "completeness/scan-sees-every-load"),
    ("scan-load-alias", "load_names.update(alias.asname for alias in node.names if alias.name in DYNAMIC_ATTRS",
     "load_names.update(alias.asname for alias in node.names if False", "completeness/scan-sees-every-load"),
    ("scan-resolvers", "\"run_path\", \"run_module\", \"resolve_name\", \"locate\"))",
     "\"run_path\", \"run_module\"))", "completeness/scan-sees-every-load"),
    ("reviewed-target", "and tuple(loads) == reviewed[current][0]:", "and len(loads) == len(reviewed[current][0]):",
     "completeness/reviewed-load-target-pinned"),
    ("reviewed-follow", "            stack.extend(reviewed[current][1])\n", "            pass\n",
     "completeness/reviewed-variable-target-limit"),
    ("scan-closure", "                stack.append(target)\n", "                pass\n",
     "completeness/scan-follows-local-imports"),
)
UNMUTATED = {"copies/real-copies-identical", "entries/real-entries-pass", "entries/entry-function-real-pass",
             "launchers/real-launchers-pass",
             "launchers/real-workflows-in-grammar", "launchers/workflow-host-probe-ahead-of-pin",
             "launchers/workflow-scope-probe-ahead-of-decide", "completeness/scan-clean-module"}


def _load_mutant(source, directory, number):
    path = Path(directory) / "child_status_coverage_mutant_{}.py".format(number)
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("child_status_coverage_mutant_{}".format(number), path)
    module = importlib.util.module_from_spec(spec)
    saved = list(sys.path)
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = saved
    return module


def _truncated_runner(text, tail_marker):
    """The runner's scaffold, its first gate line and its terminal summary: the choke point alone, runnable. A
    gate_drain line directly before the summary (the local runner's parallel dispatch, which may have started the
    first gate in the background) is kept with it, so the summary reads failed only after that gate is collected."""
    lines = text.splitlines(True)
    first = next(index for index, line in enumerate(lines) if line.startswith('run_gate "'))
    tail = next(index for index, line in enumerate(lines) if line.startswith(tail_marker))
    if tail > first + 1 and lines[tail - 1] == "gate_drain\n":
        tail -= 1
    return "".join(lines[:first + 1] + lines[tail:])


def _copy(rel, base, text=None):
    path = Path(base) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if text is None:
        path.write_bytes((ROOT / rel).read_bytes())
    else:
        path.write_text(text, encoding="utf-8")
    return path


# What the canonical probe's run_child and through_bash put in a launch result when subprocess.TimeoutExpired
# ended the launch at their CHILD_TIMEOUT bound.
LAUNCH_TIMED_OUT = "launch failed (TimeoutExpired)"


def _timed_out(got):
    """Whether got, one launch result, is exactly what the probe returns for a launch that reached its
    CHILD_TIMEOUT bound: (LAUNCH_TIMED_OUT, "", "") from run_child or (None, LAUNCH_TIMED_OUT, "") from
    through_bash. Any other launch failure (an OSError) is not."""
    return isinstance(got, tuple) and got in ((LAUNCH_TIMED_OUT, "", ""), (None, LAUNCH_TIMED_OUT, ""))


def _verdict(*parts):
    """A launch row's verdict from its parts, each (whether it holds, the one launch result it reads), made at
    the row's own test: True when every part holds; None (no verdict) when every part that fails read a launch
    that reached its time bound, since under host load that launch said nothing about the guard its row tests;
    otherwise False, so a failing finished launch keeps its row a failure whatever else in the row timed out."""
    failing = [got for ok, got in parts if not ok]
    if not failing:
        return True
    return None if all(_timed_out(got) for got in failing) else False


def _any_timeout_verdict(*parts):
    """A rule the gate must not use, the flip for verdict/finished-failure-beside-timeout-fails: a failed row
    is no verdict when any launch in it timed out, which hides a finished launch that failed beside it."""
    if all(ok for ok, _got in parts):
        return True
    return None if any(_timed_out(got) for _ok, got in parts) else False


def _timeout_fails_verdict(*parts):
    """A rule the gate must not use, the flip for verdict/all-timed-out-no-verdict: a launch that reached its
    time bound is a failure, so host load reads as a regression."""
    return all(ok for ok, _got in parts)


def _finished_in_mixed(disposition, argv):
    """The launches verdict/finished-failure-beside-timeout-fails lets finish and fail: the first route of
    control/audit-sees-every-launch, and behaviour/fail-open-restores's run under an inherited ignore."""
    return (argv[-1] == AUDIT_CONTROL_LAUNCHES[0][0] and argv[-4].endswith("/audit/driver.py")
            or disposition == "ignore" and argv[-2:] == [str(ROOT / HOOK_COPIES[0]), "diff_wall_stop"])


def _finished_none(disposition, argv):
    """verdict/all-timed-out-no-verdict lets no launch finish: every one reaches its time bound."""
    return False


def _verdict_row(probe, base, finished, failures, flip):
    """(ok, detail) for a verdict row: _behaviour on stand-in launches, none of them run, where each launch
    finished(disposition, argv) picks returns a finished failure and every other launch the result the probe
    gives at its CHILD_TIMEOUT bound, must give False to each row in failures and None to every other row; with
    flip, a rule the gate must not use, in place of _verdict, it must give some row another verdict."""
    def run_child(args, stdin=""):
        return LAUNCH_TIMED_OUT, "", ""

    def through_bash(disposition, argv, stdin="", cwd=None, pass_fds=()):
        if finished(disposition, argv):
            return 2, "", "a launch that finished and failed\n"
        return None, LAUNCH_TIMED_OUT, ""

    stand_in = types.SimpleNamespace(TRAMPOLINE=probe.TRAMPOLINE, refusal_text=probe.refusal_text,
                                     run_child=run_child, through_bash=through_bash)
    wrong, flip_wrong = [], []
    for rule, found in ((None, wrong), (flip, flip_wrong)):
        rows = _behaviour(stand_in, Path(base) / ("flipped" if rule else "kept"), rule)
        found.extend((check_id, ok) for check_id, ok, _detail in rows
                     if ok is not (False if check_id in failures else None))
        found.extend((check_id, "no row") for check_id in failures if check_id not in [row[0] for row in rows])
    return not wrong and bool(flip_wrong), dict(wrong=wrong, flip_caught=bool(flip_wrong))


def _behaviour(probe, base, verdict=None):
    """[(check id, ok, detail)] for every behaviour, control and guard-removed vector; ok is the row's
    _verdict (verdict, when given, in its place), None when every failing part read a launch that reached its
    time bound."""
    verdict = _verdict if verdict is None else verdict
    out = []
    python = [sys.executable, "-I", "-B"]
    via = probe.through_bash
    refusal = probe.refusal_text
    clis = (("opf/tools/opf.py", ("--help",), "opf.py", "opf: the OPFiles"),
            ("tools/check_selftest_execution.py", (), "check_selftest_execution.py",
             "usage: check_selftest_execution.py"),
            (COVERAGE_REL, ("--usage",), Path(COVERAGE_REL).name, "usage: check_child_status_coverage.py"),
            ("opf/tools/_opf_declaration.py", ("--usage",), "_opf_declaration.py", "usage: _opf_declaration.py"),
            ("tools/check_opf_declaration.py", ("--usage",), "check_opf_declaration.py",
             "usage: check_opf_declaration.py"))
    results = {}
    for rel, args, name, control in clis:
        results[rel] = (via("ignore", python + [str(ROOT / rel)] + list(args), cwd=str(ROOT)),
                        via("default", python + [str(ROOT / rel)] + list(args), cwd=str(ROOT)))

    def refused(got, name):
        return got[0] == 2 and got[1] == "" and got[2].startswith(refusal(name)) and got[2].count("\n") == 1

    def ran(got, code, marker):
        return got[0] == code and marker in got[1] + got[2] and "refuses to run" not in got[2]

    for check_id, rel, name in (("behaviour/opf-cli-refuses", "opf/tools/opf.py", "opf.py"),
                                ("behaviour/launcher-cli-refuses", "tools/check_selftest_execution.py",
                                 "check_selftest_execution.py"),
                                ("behaviour/coverage-gate-refuses", COVERAGE_REL, "check_child_status_coverage.py"),
                                ("behaviour/opf-declaration-cli-refuses", "opf/tools/_opf_declaration.py",
                                 "_opf_declaration.py"),
                                ("behaviour/declaration-gate-refuses", "tools/check_opf_declaration.py",
                                 "check_opf_declaration.py")):
        out.append((check_id, verdict((refused(results[rel][0], name), results[rel][0])), results[rel][0]))
    # The other CLI copies under an inherited ignore, each read by its refusal line, not its exit status alone: each
    # refuses at its entry line, and each opf/tools self_test module on its --self-test path too, there at the first
    # statement of self_test().
    for check_id, rel, args in (
            ("behaviour/adopt-complete-refuses", "opf/tools/_opf_adopt_complete.py", ()),
            ("behaviour/adopt-complete-self-test-refuses", "opf/tools/_opf_adopt_complete.py", ("--self-test",)),
            ("behaviour/adopt-state-refuses", "opf/tools/_opf_adopt_state.py", ()),
            ("behaviour/adopt-state-self-test-refuses", "opf/tools/_opf_adopt_state.py", ("--self-test",)),
            ("behaviour/import-complete-refuses", "opf/tools/_opf_import_complete.py", ()),
            ("behaviour/import-complete-self-test-refuses", "opf/tools/_opf_import_complete.py", ("--self-test",)),
            ("behaviour/gitleaks-pin-refuses", "tools/check_gitleaks_pin.py", ()),
            ("behaviour/must-deliver-refuses", "tools/check_must_deliver.py", ()),
            ("behaviour/verifier-delivery-refuses", "tools/check_verifier_delivery.py", ())):
        got = via("ignore", python + [str(ROOT / rel)] + list(args), cwd=str(ROOT))
        out.append((check_id, verdict((refused(got, Path(rel).name), got)), got))
    for check_id, rel, marker in (("control/opf-cli-default-runs", "opf/tools/opf.py", "opf: the OPFiles"),
                                  ("control/launcher-cli-default-runs", "tools/check_selftest_execution.py",
                                   "usage: check_selftest_execution.py"),
                                  ("control/coverage-gate-default-runs", COVERAGE_REL,
                                   "usage: check_child_status_coverage.py"),
                                  ("control/opf-declaration-cli-default-runs", "opf/tools/_opf_declaration.py",
                                   "usage: _opf_declaration.py"),
                                  ("control/declaration-gate-default-runs", "tools/check_opf_declaration.py",
                                   "usage: check_opf_declaration.py")):
        out.append((check_id, verdict((ran(results[rel][1], 2, marker), results[rel][1])), results[rel][1]))

    pre = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Read",
                      "tool_input": {"file_path": str(ROOT / README_REL)}, "cwd": str(ROOT)})
    stop = json.dumps({"hook_event_name": "Stop", "stop_hook_active": False, "cwd": str(ROOT)})
    note = "aiqt_hooks: absolute_paths: SIGCHLD is ignored (SIG_IGN) in this process, so a failed child would " \
           "read as a success; failing closed\n"
    restore = ("aiqt_hooks: diff_wall_stop: SIGCHLD is ignored (SIG_IGN) in this process; SIGCHLD restored to "
               "SIG_DFL for this hook process and the probe then read its child's status\n")
    for check_id, rel in (("behaviour/pretool-refuses", HOOK_COPIES[0]),
                          ("behaviour/plugin-pretool-refuses", HOOK_COPIES[1])):
        got = via("ignore", python + [str(ROOT / rel), "absolute_paths"], stdin=pre, cwd=str(ROOT))
        out.append((check_id, verdict((got == (2, "", note), got)), got))
    got = via("default", python + [str(ROOT / HOOK_COPIES[0]), "absolute_paths"], stdin=pre, cwd=str(ROOT))
    out.append(("control/pretool-default-runs", verdict((got[0] == 0 and got[2] == "", got)), got))
    default = via("default", python + [str(ROOT / HOOK_COPIES[0]), "diff_wall_stop"], stdin=stop, cwd=str(ROOT))
    ignored = via("ignore", python + [str(ROOT / HOOK_COPIES[0]), "diff_wall_stop"], stdin=stop, cwd=str(ROOT))
    out.append(("control/fail-open-default-runs",
                verdict((default[0] == 0 and default[1] != "" and default[2] == "", default)), default))
    # The ignored run must print what the default run printed: a default run that reached its time bound is
    # this row's own failing part, and the ignored run is then held to its exit status and stderr alone.
    out.append(("behaviour/fail-open-restores", verdict(
        (not _timed_out(default), default),
        (ignored[0] == 0 and ignored[2] == restore and (_timed_out(default) or ignored[1] == default[1]), ignored)),
        (default, ignored)))
    got = probe.run_child(["-c", probe.TRAMPOLINE, "ignore"] + python + [
        "-c", "import subprocess, sys; print(subprocess.run(sys.argv[1:], capture_output=True).returncode)"]
        + python + [str(ROOT / CANONICAL_REL)])
    out.append(("behaviour/python-reader-loses-refusal", verdict((got[:2] == (0, "0\n"), got)), got))

    # Each runner's tree carries the probe that runner launches: the local runner the canonical file, the OPF
    # runner its "$here/_child_status.py", the OPF copy.
    for check_id, rel, probe_rel, marker, tail_marker, rc_line in (
            ("behaviour/runner-first-gate-fails", LOCAL_RUNNER, CANONICAL_REL, "GATE FAILED: child-status (exit 2)",
             'if [ "$failed" -ne 0 ]; then', "RESULT: FAIL"),
            ("behaviour/opf-runner-first-gate-fails", OPF_RUNNER, LEGACY_PROBE_REL,
             "GATE FAILED: child-status (exit 2)", 'if [ "$failed" -ne 0 ]; then', "OPF STANDALONE SUBSET: FAILED")):
        tree = Path(base) / ("runner-" + check_id.rsplit("/", 1)[1])
        _copy(probe_rel, tree)
        runner = _copy(rel, tree, _truncated_runner((ROOT / rel).read_text(encoding="utf-8"), tail_marker))
        ignored = via("ignore", ["bash", str(runner)], cwd=str(tree))
        default = via("default", ["bash", str(runner)], cwd=str(tree))
        out.append((check_id, verdict((ignored[0] == 1 and marker in ignored[1] and rc_line in ignored[1]
                                       and refusal("_child_status.py") in ignored[2], ignored)), ignored))
        out.append((check_id.replace("behaviour/", "control/").replace("-first-gate-fails", "-default-passes"),
                    verdict((default[0] == 0 and "GATE FAILED" not in default[1], default)), default))

    # Each guard removed, computed by running: the vector above would then be red.
    guardless = Path(base) / "guardless"
    selftest = _copy("tools/check_selftest_execution.py", guardless, _swap(
        (ROOT / "tools/check_selftest_execution.py").read_text(encoding="utf-8"),
        CLI_ENTRY.format("check_selftest_execution.py"), "sys.exit(main())"))
    got = via("ignore", python + [str(selftest)], cwd=str(guardless))
    out.append(("revert/launcher-guard-removed-red", verdict((not refused(got, "check_selftest_execution.py")
                                                              and "usage: check_selftest_execution.py" in got[2], got)),
                got))
    opf_tree = Path(base) / "guardless-opf"
    shutil.copytree(ROOT / "opf" / "tools", opf_tree / "opf" / "tools",
                    ignore=shutil.ignore_patterns("__pycache__"))
    opf = _copy("opf/tools/opf.py", opf_tree, _swap((ROOT / "opf/tools/opf.py").read_text(encoding="utf-8"),
                                                    cli_entry("opf.py"), "_main_exit(lambda: main())"))
    got = via("ignore", python + [str(opf), "--help"], cwd=str(opf_tree))
    out.append(("revert/opf-guard-removed-red",
                verdict((not refused(got, "opf.py") and "opf: the OPFiles" in got[2], got)), got))
    declaration_module = _copy("opf/tools/_opf_declaration.py", opf_tree, _swap(
        (ROOT / "opf/tools/_opf_declaration.py").read_text(encoding="utf-8"), CLI_ENTRY.format("_opf_declaration.py"),
        "sys.exit(main())"))
    got = via("ignore", python + [str(declaration_module), "--usage"], cwd=str(opf_tree))
    out.append(("revert/opf-declaration-guard-removed-red", verdict((not refused(got, "_opf_declaration.py")
                                                                     and "usage: _opf_declaration.py" in got[2], got)),
                got))
    hook = _copy(HOOK_COPIES[0], guardless, _swap((ROOT / HOOK_COPIES[0]).read_text(encoding="utf-8"),
                                                  "    unobservable = _child_status_refusal()\n",
                                                  "    unobservable = None\n"))
    got = via("ignore", python + [str(hook), "absolute_paths"], stdin=pre, cwd=str(ROOT))
    out.append(("revert/hook-guard-removed-red", verdict((got[0] == 0 and "failing closed" not in got[2], got)), got))
    canonical = _copy(CANONICAL_REL, guardless, _swap((ROOT / CANONICAL_REL).read_text(encoding="utf-8"),
                                                      CLI_ENTRY.format("_child_status.py"), "sys.exit(main())"))
    got = via("ignore", python + [str(canonical)], cwd=str(guardless))
    out.append(("revert/probe-guard-removed-red", verdict((got[0] == 0 and got[1].startswith("PASS"), got)), got))
    gate_tree = Path(base) / "guardless-gate"
    for rel in ("tools/_load_bound.py", "tools/_selftest_exit_report.py", "tools/check_ci_parity.py",
                "tools/check_entry_guard.py", "tools/check_python_floor.py", "tools/check_selftest_execution.py",
                CANONICAL_REL):
        _copy(rel, gate_tree)
    gate = _copy(COVERAGE_REL, gate_tree, _swap(Path(__file__).read_text(encoding="utf-8"),
                                                "    if _live_refusal():\n        return 2\n", ""))
    got = via("ignore", python + [str(gate), "--usage"], cwd=str(gate_tree))
    out.append(("revert/coverage-guard-removed-red", verdict((not refused(got, NAME)
                                                              and "usage: check_child_status_coverage.py" in got[2],
                                                              got)), got))
    declaration_gate = _copy("tools/check_opf_declaration.py", gate_tree, _swap(
        (ROOT / "tools/check_opf_declaration.py").read_text(encoding="utf-8"),
        "    " + ENTRY_GUARD.format("check_opf_declaration.py") + "\n", ""))
    got = via("ignore", python + [str(declaration_gate), "--usage"], cwd=str(gate_tree))
    out.append(("revert/declaration-gate-guard-removed-red", verdict((not refused(got, "check_opf_declaration.py")
                                                                      and "usage: check_opf_declaration.py" in got[2],
                                                                      got)), got))
    tree = Path(base) / "guardless-runner"
    _copy(CANONICAL_REL, tree)
    text = _truncated_runner((ROOT / LOCAL_RUNNER).read_text(encoding="utf-8"), 'if [ "$failed" -ne 0 ]; then')
    runner = _copy(LOCAL_RUNNER, tree, _swap(text, RUNNER_PROBES[0][1] + "\n", ""))
    got = via("ignore", ["bash", str(runner)], cwd=str(tree))
    out.append(("revert/runner-probe-removed-red", verdict((got[0] == 0 and "RESULT: PASS" in got[1], got)), got))

    # The --self-test statement of opf/tools/_opf_declaration.py runs before its guard, so that launch is unguarded:
    # run it under the process-creation audit, which must record no launch, in its report or its record stream;
    # the same self-test behind a multiprocessing launch, which the audit must report and the audit without the
    # fork_exec event does not; the control once per route, each run recording that route's launch; each teardown
    # finalizer, after the report, which only the record holds and the audit without its record misses, the ones
    # that point fd 1 at /dev/null or close fd 2 included, where a stream on fd 1 misses the dup2 route; a launch
    # with the record descriptor closed or pointed at /dev/null, which must end the driver before the launch runs;
    # the exit and late-thread routes under an audit that prints its report when the script returns, whose report
    # misses them while the record still holds them; and the subinterpreter route under an audit that does not
    # record the _interpreters import, which misses it.
    driver = _copy("audit/driver.py", base, AUDIT_DRIVER)
    no_fork_exec = _copy("audit/no_fork_exec.py", base, _swap(AUDIT_DRIVER, AUDIT_FORK_EXEC, ""))
    at_return = _copy("audit/at_return.py", base, _swap(AUDIT_DRIVER, AUDIT_AT_EXIT, "") + "_report()\n")
    no_interpreters = _copy("audit/no_interpreters.py", base, _swap(AUDIT_DRIVER, AUDIT_INTERPRETERS, ""))
    no_stream = _copy("audit/no_stream.py", base, _swap(AUDIT_DRIVER, AUDIT_RECORD, ""))
    on_stdout = _copy("audit/on_stdout.py", base, _swap(AUDIT_DRIVER, AUDIT_RECORD, AUDIT_STDOUT))
    nothing = {"code": 0, "launches": []}

    def audited(*argv, script=driver):
        """(the run, the report from its last stdout line or None, the launches in its record stream or None when
        that stream is not one LAUNCHED line per record or a writer still holds it after the run)."""
        readable, writable = os.pipe()
        try:
            try:
                got = via("default", python + [str(script), str(writable)] + list(argv), cwd=str(ROOT),
                          pass_fds=(writable,))
            finally:
                os.close(writable)
            os.set_blocking(readable, False)
            chunks = []
            try:
                while chunk := os.read(readable, 65536):
                    chunks.append(chunk)
                text = b"".join(chunks).decode("utf-8")
            except (BlockingIOError, UnicodeDecodeError):
                text = None
        finally:
            os.close(readable)
        lines = text.splitlines(True) if text is not None else ["unread"]
        streamed = ([line[len("LAUNCHED "):-1] for line in lines]
                    if all(line.startswith("LAUNCHED ") and line.endswith("\n") for line in lines) else None)
        last = ([line for line in got[1].splitlines() if line] or [""])[-1]
        try:
            return got, json.loads(last[len("AUDITED "):]) if last.startswith("AUDITED ") else None, streamed
        except ValueError:
            return got, None, streamed

    declaration = str(ROOT / "opf/tools/_opf_declaration.py")
    got, report, streamed = audited(declaration, "--self-test")
    out.append(("behaviour/opf-declaration-self-test-launches-nothing", verdict((
        got[0] == 0 and report == nothing and streamed == [] and "opf declaration self-test: PASS" in got[1], got)),
        got))
    target = str(_copy("audit/forkserver_first.py", base, AUDIT_MULTIPROCESSING_TARGET))
    got, report, streamed = audited(target, declaration, "--self-test")
    out.append(("behaviour/audit-reports-multiprocessing-launch", verdict((
        got[0] == 0 and isinstance(report, dict) and report.get("code") == 0
        and "_posixsubprocess.fork_exec" in report.get("launches", ())
        and "_posixsubprocess.fork_exec" in (streamed or ()) and "opf declaration self-test: PASS" in got[1], got)),
        got))
    # A row of several launches holds one part per launch, each read by its own test, so a launch that finished
    # and failed keeps the row a failure beside one that reached its time bound.
    got, report, streamed = audited(target, declaration, "--self-test", script=no_fork_exec)
    control = str(_copy("audit/launches.py", base, AUDIT_CONTROL))
    again, again_report, again_streamed = audited(control, "reimported_fork_exec", script=no_fork_exec)
    out.append(("revert/audit-fork-exec-unrecorded-red", verdict(
        (got[0] == 0 and report == nothing and streamed == [] and "opf declaration self-test: PASS" in got[1], got),
        (again[0] == 0 and again_report == nothing and again_streamed == [], again)), (got, again)))
    missed, parts = [], []
    for route, event in AUDIT_CONTROL_LAUNCHES:
        got, report, streamed = audited(control, route)
        parts.append((got[0] == 0 and isinstance(report, dict) and report.get("code") == 0
                      and event in report.get("launches", ()) and event in (streamed or ()), got))
        if not parts[-1][0]:
            missed.append((route, event, got))
    out.append(("control/audit-sees-every-launch", verdict(*parts), missed))
    missed, parts = [], []
    for route in AUDIT_TEARDOWN_ROUTES:
        got, report, streamed = audited(control, route)
        parts.append((got[0] == 0 and report == nothing and streamed == ["os.system"], got))
        if not parts[-1][0]:
            missed.append((route, got, report, streamed))
    out.append(("control/audit-streams-teardown-launch", verdict(*parts), missed))
    ran, parts = [], []
    for route in ("record_closed", "record_redirected"):
        got, report, streamed = audited(control, route)
        parts.append((got[0] == AUDIT_UNRECORDED and "UNRECORDED-LAUNCH-RAN" not in got[2] and report is None
                      and streamed == [], got))
        if not parts[-1][0]:
            ran.append((route, got, report, streamed))
    out.append(("control/audit-unwritable-record-ends-run", verdict(*parts), ran))
    got, report, streamed = audited(control, "finalizer", script=no_stream)
    out.append(("revert/audit-stream-removed-red",
                verdict((got[0] == 0 and report == nothing and streamed == [], got)), got))
    # The stream on fd 1 holds the plain teardown launch as a LAUNCHED line, and misses the one made with fd 1
    # pointed at /dev/null: a clean report, no LAUNCHED line and an empty record.
    plain = audited(control, "finalizer", script=on_stdout)
    dup2 = audited(control, "teardown_dup2", script=on_stdout)
    out.append(("revert/audit-stdout-stream-misses-dup2-red", verdict(
        ("LAUNCHED os.system" in plain[0][1].splitlines(), plain[0]),
        (dup2[0][0] == 0 and dup2[1] == nothing and "LAUNCHED" not in dup2[0][1] and dup2[2] == [], dup2[0])),
        (plain, dup2)))
    # The report printed when the script returns misses the exit-handler and late-thread launches, which the
    # record still holds: so the report's place after them is pinned by control/audit-sees-every-launch, which
    # needs each launch in both.
    late = [audited(control, route, script=at_return) for route in ("atexit", "late_thread")]
    out.append(("revert/audit-report-at-return-red", verdict(*(
        (got[0] == 0 and report == nothing and streamed == ["os.system"], got) for got, report, streamed in late)),
        late))
    got, report, streamed = audited(control, "subinterpreter", script=no_interpreters)
    out.append(("revert/audit-subinterpreter-unrecorded-red",
                verdict((got[0] == 0 and report == nothing and streamed == [], got)), got))
    return out


def self_test(lane, report_path=None):
    suite = PROBE_SUITE if lane == "probe" else COVERAGE_SUITE
    results, executed = [], []
    if report_path is not None:
        _selftest_exit_report.arm(report_path, suite, executed)

    def check(check_id, ok, detail="", launch=False):
        # Only a launch row (launch=True) keeps None, which _verdict alone produces, as no verdict; every other
        # row is pass or fail, so a None from any other check stays a failure.
        results.append((check_id, None if launch and ok is None else bool(ok), detail))
        executed.append(check_id)

    probe = _canonical_module()
    if lane == "probe":
        # Each probe row reads one launch, and its detail is that launch's result: that one part is its verdict.
        got = dict((check_id, (_verdict((ok, detail)), detail)) for check_id, ok, detail in
                   probe.self_test_results(str(ROOT / CANONICAL_REL)))
        for check_id, _index in (("repro/ignored-reads-failed-child-as-zero", 0),
                                 ("repro/default-reads-failed-child", 1), ("live/default-passes", 2),
                                 ("live/ignored-refuses-by-name", 3), ("layer/handler-seen-by-disposition", 4),
                                 ("layer/lost-status-seen-by-probe", 5), ("layer/no-fork-nothing-probed", 6),
                                 ("layer/no-sigchld-nothing-probed", 7)):
            check(check_id, got.get(check_id, (False, "not run"))[0], got.get(check_id, (False, "not run"))[1],
                  launch=True)
    else:
        this = sys.modules[__name__]
        trees, texts = _inputs()
        canonical_tree = trees["canonical"]
        vectors = _vectors(this, trees, texts, canonical_tree)
        for check_id, _kind in (("copies/real-copies-identical", 0), ("copies/drift-is-finding", 0),
                                ("copies/legacy-one-byte-drift-is-finding", 0),
                                ("copies/legacy-link-above-is-finding", 0),
                                ("entries/legacy-probe-self-guarded", 0),
                                ("copies/missing-copy-is-finding", 0), ("copies/hook-drift-is-finding", 0),
                                ("copies/rebound-guard-is-finding", 0),
                                ("entries/real-entries-pass", 0), ("entries/self-test-entry-shape", 0),
                                ("entries/self-test-guard-missing", 0), ("entries/self-test-decorated", 0),
                                ("entries/self-test-rebound-assign", 0), ("entries/self-test-rebound-lambda", 0),
                                ("entries/self-test-rebound-import", 0), ("entries/self-test-entry-checked", 0),
                                ("entries/cli-entry-checked", 0), ("entries/self-test-entry-pinned", 0),
                                ("entries/cli-line-shape", 0),
                                ("entries/cli-extra-statement", 0), ("entries/main-exit-skips-argument", 0),
                                ("entries/main-exit-tuple-rebind", 0), ("entries/main-exit-list-rebind", 0),
                                ("entries/main-exit-try-rebind", 0), ("entries/main-exit-if-rebind", 0),
                                ("entries/main-exit-import-alias", 0), ("entries/main-exit-for-target", 0),
                                ("entries/main-exit-with-target", 0), ("entries/main-exit-walrus-target", 0),
                                ("entries/main-exit-augmented-target", 0), ("entries/main-exit-global-rebind", 0),
                                ("entries/main-exit-match-capture", 0), ("entries/main-exit-deleted", 0),
                                ("entries/main-exit-type-alias", 0), ("entries/main-exit-generator", 0),
                                ("entries/main-exit-decorated", 0), ("entries/main-exit-parameter-renamed", 0),
                                ("entries/main-exit-try-not-first", 0), ("entries/main-exit-not-top-level", 0),
                                ("entries/main-exit-async", 0), ("entries/hook-block-shape", 0),
                                ("entries/hook-block-missing", 0), ("entries/entry-function-real-pass", 0),
                                ("entries/entry-function-guard-missing", 0),
                                ("entries/entry-function-guard-not-first", 0),
                                ("entries/entry-function-rebound", 0), ("entries/entry-function-call-shape", 0),
                                ("entries/entry-function-extra-statement", 0),
                                ("entries/entry-function-parameter-default", 0),
                                ("entries/entry-function-guard-other-name", 0),
                                ("entries/entry-rebound-decorated", 0), ("copies/guard-rebound-decorated", 0),
                                ("entries/entry-local-bindings-clean", 0),
                                ("entries/self-test-first-guard-missing", 0),
                                ("entries/self-test-first-extra-statement", 0),
                                ("entries/self-test-first-widened-test", 0), ("launchers/real-launchers-pass", 0),
                                ("launchers/runner-first-gate", 0), ("launchers/opf-runner-first-gate", 0),
                                ("launchers/runner-prelude-launch", 0),
                                ("launchers/workflow-first-step", 0), ("launchers/workflow-no-setup", 0),
                                ("launchers/workflow-names-py-file", 0), ("launchers/workflow-no-jobs-line", 0),
                                ("launchers/workflow-python-before-setup", 0),
                                ("launchers/workflow-job-key-indented", 0),
                                ("launchers/workflow-job-key-comment", 0),
                                ("launchers/workflow-later-job-key", 0),
                                ("launchers/workflow-probe-in-block-scalar", 0),
                                ("launchers/workflow-probe-if-false", 0), ("launchers/workflow-probe-continued", 0),
                                ("launchers/workflow-host-pin-before-probe", 0),
                                ("launchers/workflow-host-pin-other-job", 0),
                                ("launchers/workflow-host-pin-opf-job-other-workflow", 0),
                                ("launchers/workflow-host-pin-git-job-other-workflow", 0),
                                ("launchers/workflow-host-pin-prefix-step", 0),
                                ("launchers/workflow-host-pin-old-probe-name", 0),
                                ("launchers/workflow-host-probe-ahead-of-pin", 0),
                                ("launchers/workflow-host-pin-jobs-exact", 0),
                                ("launchers/workflow-host-pin-job-opf", 0),
                                ("launchers/workflow-host-pin-job-core", 0),
                                ("launchers/workflow-host-pin-job-config-combined", 0),
                                ("launchers/workflow-host-pin-job-config-malformed", 0),
                                ("launchers/workflow-host-pin-job-config-system", 0),
                                ("launchers/workflow-scope-decide-before-probe", 0),
                                ("launchers/workflow-scope-decide-other-job", 0),
                                ("launchers/workflow-scope-decide-other-workflow", 0),
                                ("launchers/workflow-scope-decide-old-probe-name", 0),
                                ("launchers/workflow-scope-probe-ahead-of-decide", 0),
                                ("launchers/workflow-block-hash-line", 0),
                                ("launchers/workflow-defaults-after-steps", 0),
                                ("launchers/workflow-python-outside-run-step", 0),
                                ("launchers/workflow-job-continue-on-error", 0),
                                ("launchers/workflow-outside-grammar", 0),
                                ("launchers/workflow-targets-hash-inside-word", 0),
                                ("launchers/real-workflows-in-grammar", 0),
                                ("launchers/workflow-interpreter-path-needs-probe", 0),
                                ("launchers/workflow-interpreter-spelling", 0),
                                ("launchers/workflow-hash-inside-word", 0), ("launchers/hook-command-exact", 0),
                                ("launchers/hook-args-exact", 0),
                                ("launchers/shell-target-unguarded", 0), ("launchers/shell-outside-repository", 0),
                                ("launchers/shell-same-name-unguarded", 0), ("launchers/shell-here-unbound", 0),
                                ("launchers/shell-dir-unbound", 0),
                                ("launchers/unreadable-dir-cannot-evaluate", 0),
                                ("launchers/unlistable-dir-cannot-evaluate", 0),
                                ("launchers/absent-declared-launcher", 0),
                                ("launchers/undecodable-cannot-evaluate", 0),
                                ("completeness/unclassified-hook-mode", 0),
                                ("completeness/unlisted-residual-is-finding", 0),
                                ("completeness/stale-residual-is-finding", 0),
                                ("completeness/gone-residual-is-finding", 0),
                                ("completeness/dynamic-load-cannot-evaluate", 0), ("completeness/switch-flips", 0),
                                ("completeness/scan-sees-every-api", 0), ("completeness/scan-sees-every-load", 0),
                                ("completeness/reviewed-load-target-pinned", 0),
                                ("completeness/reviewed-variable-target-limit", 0),
                                ("completeness/scan-follows-local-imports", 0),
                                ("completeness/scan-clean-module", 0)):
            check(check_id, vectors.get(check_id), sorted(key for key, ok in vectors.items() if not ok))
        # One vector per REBINDINGS form for _entry and for the guard function, each id written out.
        for check_id, _kind in (("entries/entry-rebound-tuple", 0), ("copies/guard-rebound-tuple", 0),
                                ("entries/entry-rebound-starred", 0), ("copies/guard-rebound-starred", 0),
                                ("entries/entry-rebound-if", 0), ("copies/guard-rebound-if", 0),
                                ("entries/entry-rebound-try", 0), ("copies/guard-rebound-try", 0),
                                ("entries/entry-rebound-while", 0), ("copies/guard-rebound-while", 0),
                                ("entries/entry-rebound-with", 0), ("copies/guard-rebound-with", 0),
                                ("entries/entry-rebound-for", 0), ("copies/guard-rebound-for", 0),
                                ("entries/entry-rebound-walrus", 0), ("copies/guard-rebound-walrus", 0),
                                ("entries/entry-rebound-except-as", 0), ("copies/guard-rebound-except-as", 0),
                                ("entries/entry-rebound-match", 0), ("copies/guard-rebound-match", 0),
                                ("entries/entry-rebound-import", 0), ("copies/guard-rebound-import", 0),
                                ("entries/entry-rebound-from-import", 0), ("copies/guard-rebound-from-import", 0),
                                ("entries/entry-rebound-global", 0), ("copies/guard-rebound-global", 0),
                                ("entries/entry-rebound-del", 0), ("copies/guard-rebound-del", 0),
                                ("entries/entry-rebound-attribute-store", 0),
                                ("copies/guard-rebound-attribute-store", 0),
                                ("entries/entry-rebound-namespace-store", 0),
                                ("copies/guard-rebound-namespace-store", 0),
                                ("entries/entry-rebound-async-def", 0), ("copies/guard-rebound-async-def", 0),
                                ("entries/entry-rebound-match-star", 0), ("copies/guard-rebound-match-star", 0),
                                ("entries/entry-rebound-match-mapping-rest", 0),
                                ("copies/guard-rebound-match-mapping-rest", 0),
                                ("entries/entry-rebound-star-import", 0), ("copies/guard-rebound-star-import", 0),
                                ("entries/entry-rebound-def-default", 0), ("copies/guard-rebound-def-default", 0),
                                ("entries/entry-rebound-class-base", 0), ("copies/guard-rebound-class-base", 0),
                                ("entries/entry-rebound-class-keyword", 0),
                                ("copies/guard-rebound-class-keyword", 0),
                                ("entries/entry-rebound-lambda-default", 0),
                                ("copies/guard-rebound-lambda-default", 0),
                                ("entries/entry-rebound-comprehension-if", 0),
                                ("copies/guard-rebound-comprehension-if", 0),
                                ("entries/entry-rebound-class-body-store", 0),
                                ("copies/guard-rebound-class-body-store", 0),
                                ("entries/entry-rebound-comprehension-starred", 0),
                                ("copies/guard-rebound-comprehension-starred", 0),
                                ("entries/entry-rebound-attribute-del", 0), ("copies/guard-rebound-attribute-del", 0),
                                ("entries/entry-rebound-subscript-del", 0),
                                ("copies/guard-rebound-subscript-del", 0)):
            check(check_id, vectors.get(check_id), sorted(key for key, ok in vectors.items() if not ok))
        with tempfile.TemporaryDirectory(prefix="child-status-coverage-selftest-") as base:
            gate_source, marker, rest = Path(__file__).read_text(encoding="utf-8").partition(
                "\n# ---------------------------------------------------------------------------------------------- "
                "self-test\n")
            exposed, uncaught = set(), []
            for number, (mutant, old, new, vector) in enumerate(MUTANTS, 1):
                if gate_source.count(old) != 1:
                    uncaught.append((mutant, "anchor found {} times".format(gate_source.count(old))))
                    continue
                module = _load_mutant(gate_source.replace(old, new) + marker + rest, base, number)
                failed = {key for key, ok in _vectors(module, trees, texts, canonical_tree).items() if not ok}
                exposed |= failed
                if vector not in failed:
                    uncaught.append((mutant, sorted(failed)))
            check("mutant/every-mutant-caught", MUTANTS and not uncaught, uncaught)
            never = sorted(set(vectors) - exposed - UNMUTATED)
            check("mutant/every-vector-discriminates", not never, never)
            behaviour = dict((check_id, (ok, detail)) for check_id, ok, detail in _behaviour(probe, base))
            # The launch rows' verdicts on stand-in launches: a finished launch that failed beside ones that
            # timed out keeps its row a failure, and a row whose launches all timed out has no verdict.
            ok, detail = _verdict_row(probe, Path(base) / "verdict-mixed", _finished_in_mixed,
                                      ("control/audit-sees-every-launch", "behaviour/fail-open-restores"),
                                      _any_timeout_verdict)
            check("verdict/finished-failure-beside-timeout-fails", ok, detail)
            ok, detail = _verdict_row(probe, Path(base) / "verdict-timed-out", _finished_none, (),
                                      _timeout_fails_verdict)
            check("verdict/all-timed-out-no-verdict", ok, detail)
            # The launch bound is sized from its measured worst launch with a stated margin, never a flat
            # constant that a loaded host's heaviest launch (opf.py --help, 61.67 s there) already reaches.
            # The probe's own --self-test reads its launches the same way: every launch at its bound is no
            # verdict (exit 2), and a finished failure beside one stays a failure (exit 1).
            worst = getattr(probe, "CHILD_TIMEOUT_MEASURED_WORST", None)
            margin = getattr(probe, "CHILD_TIMEOUT_MARGIN", None)
            sized = all(isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
                        for value in (worst, margin, probe.CHILD_TIMEOUT)) and margin >= 5 \
                and probe.CHILD_TIMEOUT >= worst * margin
            routed = {}
            for case, finished in (("all-timed-out", False), ("finished-beside-timeout", True)):
                calls = []

                def scripted_child(args, stdin="", calls=calls, finished=finished):
                    calls.append(args)
                    if finished and len(calls) == 1:
                        return 1, "a launch that finished and failed\n", ""
                    return LAUNCH_TIMED_OUT, "", ""

                def scripted_bash(disposition, argv, stdin="", cwd=None, pass_fds=()):
                    return None, LAUNCH_TIMED_OUT, ""

                real_child, real_bash = probe.run_child, probe.through_bash
                probe.run_child, probe.through_bash = scripted_child, scripted_bash
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        routed[case] = probe.self_test()
                finally:
                    probe.run_child, probe.through_bash = real_child, real_bash
            check("verdict/launch-bound-measured",
                  sized and routed == {"all-timed-out": 2, "finished-beside-timeout": 1},
                  dict(bound=probe.CHILD_TIMEOUT, measured_worst=worst, margin=margin, self_test=routed))
        for check_id, _kind in (("behaviour/opf-cli-refuses", 0), ("behaviour/launcher-cli-refuses", 0),
                                ("behaviour/coverage-gate-refuses", 0), ("behaviour/adopt-complete-refuses", 0),
                                ("behaviour/adopt-complete-self-test-refuses", 0),
                                ("behaviour/adopt-state-refuses", 0), ("behaviour/adopt-state-self-test-refuses", 0),
                                ("behaviour/import-complete-refuses", 0),
                                ("behaviour/import-complete-self-test-refuses", 0),
                                ("behaviour/gitleaks-pin-refuses", 0), ("behaviour/must-deliver-refuses", 0),
                                ("behaviour/verifier-delivery-refuses", 0),
                                ("control/opf-cli-default-runs", 0),
                                ("control/launcher-cli-default-runs", 0), ("control/coverage-gate-default-runs", 0),
                                ("behaviour/opf-declaration-cli-refuses", 0), ("behaviour/declaration-gate-refuses", 0),
                                ("control/opf-declaration-cli-default-runs", 0),
                                ("control/declaration-gate-default-runs", 0),
                                ("revert/opf-declaration-guard-removed-red", 0),
                                ("revert/declaration-gate-guard-removed-red", 0),
                                ("behaviour/pretool-refuses", 0), ("behaviour/plugin-pretool-refuses", 0),
                                ("control/pretool-default-runs", 0), ("control/fail-open-default-runs", 0),
                                ("behaviour/fail-open-restores", 0), ("behaviour/python-reader-loses-refusal", 0),
                                ("behaviour/runner-first-gate-fails", 0), ("control/runner-default-passes", 0),
                                ("behaviour/opf-runner-first-gate-fails", 0), ("control/opf-runner-default-passes", 0),
                                ("revert/launcher-guard-removed-red", 0), ("revert/opf-guard-removed-red", 0),
                                ("revert/hook-guard-removed-red", 0), ("revert/probe-guard-removed-red", 0),
                                ("revert/coverage-guard-removed-red", 0), ("revert/runner-probe-removed-red", 0),
                                ("behaviour/opf-declaration-self-test-launches-nothing", 0),
                                ("behaviour/audit-reports-multiprocessing-launch", 0),
                                ("revert/audit-fork-exec-unrecorded-red", 0),
                                ("control/audit-sees-every-launch", 0),
                                ("control/audit-streams-teardown-launch", 0),
                                ("control/audit-unwritable-record-ends-run", 0),
                                ("revert/audit-stream-removed-red", 0),
                                ("revert/audit-stdout-stream-misses-dup2-red", 0),
                                ("revert/audit-report-at-return-red", 0),
                                ("revert/audit-subinterpreter-unrecorded-red", 0)):
            check(check_id, behaviour.get(check_id, (False, "not run"))[0],
                  behaviour.get(check_id, (False, None))[1], launch=True)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run(ROOT)
        check("live/real-tree-passes", code == 0 and "PASS: child-status-coverage" in out.getvalue(),
              (code, out.getvalue()[-2000:], err.getvalue()))

    expected, problem = _registered_check_ids(suite)
    harness = []
    if problem is not None:
        harness.append(("execution-set/registry", problem))
    elif len(set(executed)) != len(executed) or set(executed) != expected:
        harness.append(("execution-set/reconciled", dict(missing=sorted(expected - set(executed)),
                                                         extra=sorted(set(executed) - expected))))
    failed = [(check_id, detail) for check_id, ok, detail in results if ok is False] + harness
    unevaluated = [(check_id, detail) for check_id, ok, detail in results if ok is None]
    if failed:
        print("SELF-TEST FAIL: {} {} of {} check(s) failed".format(suite, len(failed), len(results)))
        for check_id, detail in failed:
            print("  {}: {!r}".format(check_id, detail))
    if unevaluated:
        print("SELF-TEST CANNOT EVALUATE: {} {} of {} check(s) no verdict, a launch reaching its {} s bound "
              "(host load)".format(suite, len(unevaluated), len(results), probe.CHILD_TIMEOUT))
        for check_id, detail in unevaluated:
            print("  {}: {!r}".format(check_id, detail))
    if failed:
        return 1
    if unevaluated:
        return 2
    print("SELF-TEST PASS: {} {} checks".format(suite, len(results)))
    return 0


NAME = "check_child_status_coverage.py"


def _live_refusal():
    """Leg 1: the canonical guard, run in this process before anything else; it writes the refusal naming this
    gate and exits 2 itself. A canonical file that cannot be loaded is cannot-evaluate (2)."""
    try:
        canonical = _canonical_module()
    except (OSError, ImportError, SyntaxError, ValueError) as exc:
        print("error: cannot evaluate child-status coverage (cannot load {}: {}); fail-closed".format(
            CANONICAL_REL, type(exc).__name__), file=sys.stderr)
        return 2
    return canonical._child_status_refusal_exit(NAME)


def main(argv=None):
    if _live_refusal():
        return 2
    args = sys.argv[1:] if argv is None else argv
    report = None
    if len(args) >= 2 and args[-2] == "--execution-report" and os.path.isabs(args[-1]):
        args, report = args[:-2], args[-1]
    if args == ["--self-test"]:
        return self_test("coverage", report)
    if args == ["--self-test", "--probe"]:
        return self_test("probe", report)
    if not args and report is None:
        return run(ROOT)
    print("usage: check_child_status_coverage.py [--self-test [--probe]] [--execution-report ABS_PATH]",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    _selftest_exit_report.exit_with(main())
