#!/usr/bin/env python3
"""Behavioural self-test for tools/ci-status.sh.

Every case runs the real script in a throwaway git repository with controlled gh, date, and sleep
executables. The gh fixture emits paginated JSON for the script's real jq executable, separately for the
head_sha-filtered query, the unfiltered run listing, and the --wait pull-request probe's reads, and a
separate check extracts the runs expression from ci-status.sh and exercises it directly against crafted
JSON. Verdicts use the child's return code
and complete captured output, never a success token. The fixture repository's origin remote names the
repository the script must read; the gh fixture records every argv it receives and answers only for the
repository a case serves, so a case can pin which repository was queried, or that gh was never run. A
recording git fixture is always first on PATH: it logs every git argv, then runs the real git, so a
case can pin that option validation refused BEFORE any git read; a case that needs origin output real
git cannot be configured to give has the same fixture answer exactly that query instead. No case reaches the real
GitHub API: gh resolves to the fixture first on a controlled PATH, and the child environment is built
from nothing, so it carries no GH_TOKEN, GITHUB_TOKEN, or gh configuration.

  selftest_ci_status.py                              exit 0 on self-test pass, 1 on assertion failure
  selftest_ci_status.py --execution-report ABS_PATH  also write the executed check IDs as JSON,
                                                     finalized at interpreter exit

Once the checks start, main() ends every run through one rule, whatever ends it: a normal finish, a
recorded harness error, an uncaught exception, or SystemExit raised anywhere, including inside check().
The rule: exit 1 if any assertion failed, else 2 if any harness error was recorded (an uncaught
exception or SystemExit is recorded as one), else 0. Harness errors also include an unreadable or
malformed expectation manifest (a suite container that is not an array of
tables included), a ci-status.sh whose jq program cannot be extracted, a duplicate check id, and a
diagnostic or result that cannot be printed or flushed. The execution set is reconciled against the
manifest only when no check recorded a harness error, because an unevaluated check would also be
reported missing. Bad arguments, a Python older than 3.14 that can start this file, a missing
tomllib, and a refused arming of the execution-report finalizer are refused before any check runs, so
they exit 2. These exits hold while the tool's output (its diagnostic on stderr, and what it prints on
stdout) can be written and flushed. A failing output stream can change the exit status and can lose
output; a separate fix in progress addresses this. An older interpreter that cannot start this file
fails with Python's own error first, and that exit is Python's: 1 for a compile failure, which reads as
an assertion failure, or 2 for an interpreter predating -I when run with it.

Reporting can never escape or change the rule (under --execution-report, a refusal of the report
finalizer, described below, ends the run with 2 after reporting). An uncaught exception is recorded
before its text is rendered, and exception or path text in a diagnostic goes through _safe_text(),
which contains whatever str() or repr() raises (SystemExit included) and falls back to the type name.
Each print and each flush
of a result line (the FAIL header, each failure line, the stderr summary line, the PASS line and each
void line) is contained on its own and a failure is recorded as a harness error, so a fault on one line
or stream does not stop the later lines, on the same stream or the other. The verdict is read only after
both streams are flushed of earlier output; a PASS line is then the last output. The exit code is
computed once, after all reporting. A run without --execution-report ends with os._exit() on that
code, so the interpreter's own exit-time flush cannot replace it. A run with --execution-report ends
through _selftest_exit_report.exit_with() on that code instead (os._exit() would skip the report): at
interpreter exit its finalizer flushes both streams and writes the report, and every refusal of the
finalizer, a stream it cannot flush included, ends the run with 2 and writes no report
(tools/_selftest_exit_report.py), which the execution gate refuses.

What a reader of stdout can rely on: only the exit code is authoritative. If printing or flushing the
PASS line fails, the run exits 2 and then writes the void line (any PASS line above is void) to stdout
and to stderr. On stdout the void line is written together with a line break before it, so it always
starts a line of its own even when the PASS write stopped mid-line; when the PASS line was complete, a
blank line comes before it. Those void lines are best effort: a stream that rejects them, or that cannot
be written at all, shows no void line. So a stdout may end with a PASS text, whole or cut off, and no
void line after it while the run exits 2, and a stdout that cannot be written at all, or that was
already closed when the run started (None in Python), shows nothing; the exit code still follows the
rule. A PASS text on stdout that a later line voids is not a pass.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: selftest_ci_status.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import contextlib
import hashlib
import io
import json
import os
import stat
import subprocess
import tempfile
import time
import traceback
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # not a version problem: every Python 3.14 ships tomllib
    import os
    try:
        sys.stderr.write(
            "error: selftest_ci_status.py cannot import tomllib, part of the Python standard library; "
            "this installation is incomplete. Nothing was run (cannot evaluate).\n")
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _selftest_exit_report  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SYSTEM_PATH = "/usr/bin:/bin"
GIT = "/usr/bin/git"
JQ = "/usr/bin/jq"
# The F-367 argv pins, mirroring _git_fixture_env._NO_AUTO_MAINTENANCE: an unpinned fixture
# commit spawns the DETACHED `git maintenance run --auto` child, which once its task
# thresholds are met can repack or prune this fixture's .git/objects after the commit
# returned, racing the TemporaryDirectory teardown (and any later read). Spliced into the
# fixture git argv, NOT into base_env, so the environment ci-status.sh receives through
# invoke() stays exactly as before.
NO_AUTO_MAINTENANCE = ["-c", "gc.auto=0", "-c", "gc.autoDetach=false",
                       "-c", "maintenance.auto=false"]
SCRIPT = ROOT / "tools" / "ci-status.sh"
# The repository the fixture checkout's origin remote names, and so the one ci-status.sh must read.
FIXTURE_REPO = "fixture/repository"
FIXTURE_ORIGIN = "https://github.com/fixture/repository.git"
CHECKS_MANIFEST = ROOT / "tools" / "selftest_checks.toml"
SUITE_ID = "ci-status-behaviour-selftest"
# The workflow file every read of ci-status.sh requires a completed successful run of by default
# (--require-base BRANCH --require-workflow PATH requires PATH instead).
QUALITY_PATH = ".github/workflows/quality.yml"
# The fixture commit's committer date and the fixture clock. The script scans the unfiltered listing
# back to min(committer date, now) minus its 24-hour margin; these mirror that arithmetic.
COMMIT_TIME = 1789990000
NOW = 1790000000
MARGIN = 86400
LOWER_BOUND = COMMIT_TIME - MARGIN
MAX_PAGES = 50
FAILURES = []
HARNESS_ERRORS = []
EXECUTED = []
_EXECUTED_SET = set()

FAKE_GH = r"""import json
import os
import sys

# A poll is either a list of pages served as the head_sha query's pages (the unfiltered listing then
# serves the same runs as one consistent listing, 100 per page), a dict with "filtered" and "scan" page
# lists or "scan_every_page" (one page served for every page number), or a dict with "error" (first
# query fails) or "scan_error" (only the unfiltered listing fails). Only the head_sha query advances the
# poll counter; every unfiltered page number read is appended to the scan log. Every argv is recorded
# first, and only the repository named by MOCK_GH_REPO is answered.
# The pull-request probe's reads are answered from "probes", a list of probe reads advanced by each
# read of the open pull-request listing (the last one repeats): a dict with "listing" (the slurped
# pages) and "records" (each pull request's own record by number; an absent number is Not Found),
# or with "error" (the listing read fails). Optionally, "listing_raw" replaces the listing with text
# served as it is, "raw_records" serves a number's read as the text given (invalid JSON, or two
# documents), and "record_errors" makes a number's read fail with the diagnostic given. The read of
# the pull requests associated with a commit serves "associated" (its records, on one page; none when
# absent), or "associated_raw" as text, or fails with "associated_error".
# A --match-tree case serves "tree" instead: "runs" (the unfiltered listing's pages, read one page per
# request), "commits" (each Git Data API commit read by SHA), "compare" (each compare read by its
# BASE...HEAD, absent when the case serves none), "jobs" (each run's jobs listing by run
# id, read with --paginate --slurp), "pulls" (the pull requests in any state from a branch of the
# repository's owner, by branch name, read as one page) and "events" (a pull request's events by its
# number, read with --paginate --slurp). Each served entry is {"body": JSON} or {"raw": text} or
# {"error": diagnostic}; an absent page, commit or run is Not Found.
args = sys.argv[1:]
with open(os.environ["MOCK_GH_ARGV_LOG"], "a", encoding="utf-8") as handle:
    handle.write(json.dumps(args) + "\n")
endpoint = next((arg for arg in args if arg.startswith("repos/")), "")
with open(os.environ["MOCK_GH_RESPONSE"], "r", encoding="utf-8") as handle:
    tree_served = json.load(handle).get("tree")
if tree_served is not None:
    repo_prefix = "repos/" + os.environ["MOCK_GH_REPO"] + "/"
    paged = "--paginate" in args and "--slurp" in args
    tail = endpoint[len(repo_prefix):] if endpoint.startswith(repo_prefix) else ""
    entry = None
    if tail.startswith("actions/runs?per_page=100&page=") and not paged:
        number = tail[len("actions/runs?per_page=100&page="):]
        pages = tree_served["runs"]
        if number.isdigit() and 1 <= int(number) <= len(pages):
            entry = pages[int(number) - 1]
    elif tail.startswith("git/commits/") and not paged:
        entry = tree_served["commits"].get(tail[len("git/commits/"):])
    elif tail.startswith("compare/") and not paged:
        entry = tree_served.get("compare", {}).get(tail[len("compare/"):])
    elif (tail.startswith("actions/runs/") and tail.endswith("/jobs?filter=latest&per_page=100")
            and paged):
        entry = tree_served["jobs"].get(tail[len("actions/runs/"):-len("/jobs?filter=latest&per_page=100")])
    elif (tail.startswith("pulls?state=all&head=" + os.environ["MOCK_GH_REPO"].split("/")[0] + ":")
            and tail.endswith("&per_page=100") and not paged):
        entry = tree_served.get("pulls", {}).get(tail.split(":", 1)[1][:-len("&per_page=100")])
    elif tail.startswith("issues/") and tail.endswith("/events?per_page=100") and paged:
        entry = tree_served.get("events", {}).get(tail[len("issues/"):-len("/events?per_page=100")])
    else:
        print("gh fixture: a tree-match read must be one unfiltered runs page, one commit, one compare, "
              "one branch's pull requests in any state, or one run's latest jobs or one pull request's "
              "events with --paginate --slurp", file=sys.stderr)
        sys.exit(1)
    if entry is None:
        print("gh: Not Found (HTTP 404)", file=sys.stderr)
        sys.exit(1)
    if "error" in entry:
        print(entry["error"], file=sys.stderr)
        sys.exit(1)
    if "raw" in entry:
        sys.stdout.write(entry["raw"])
    else:
        print(json.dumps(entry["body"]))
    sys.exit(0)
# A --main-health case serves "main" instead: a list of reads of the unfiltered listing, each a list of
# pages served one per request ({"body": JSON} or {"raw": text} or {"error": diagnostic}; an absent page
# is Not Found). Each read of page 1 starts the next read (the last one repeats); its position is counted
# from the argv log, which already holds this read. A page entry may add "advance" (seconds the fixture
# clock moves on before the page is served: a read that takes that long) and "hang" (real seconds the
# fixture sleeps before serving: a read that stalls).
with open(os.environ["MOCK_GH_RESPONSE"], "r", encoding="utf-8") as handle:
    main_served = json.load(handle).get("main")
if main_served is not None:
    main_prefix = "repos/" + os.environ["MOCK_GH_REPO"] + "/actions/runs?per_page=100&page="
    number = endpoint[len(main_prefix):] if endpoint.startswith(main_prefix) else ""
    if not number.isdigit() or "--paginate" in args or "--slurp" in args:
        print("gh fixture: a main-health read must be one unfiltered runs page", file=sys.stderr)
        sys.exit(1)
    with open(os.environ["MOCK_GH_ARGV_LOG"], "r", encoding="utf-8") as handle:
        started = sum(1 for line in handle if json.loads(line) == ["api", main_prefix + "1"])
    pages = main_served[min(max(started, 1) - 1, len(main_served) - 1)]
    entry = pages[int(number) - 1] if 1 <= int(number) <= len(pages) else None
    if entry is None:
        print("gh: Not Found (HTTP 404)", file=sys.stderr)
        sys.exit(1)
    if "advance" in entry:
        with open(os.environ["MOCK_CLOCK"], "r", encoding="utf-8") as handle:
            now = int(handle.read().strip())
        with open(os.environ["MOCK_CLOCK"], "w", encoding="utf-8") as handle:
            handle.write(str(now + entry["advance"]) + "\n")
    if "hang" in entry:
        import time
        time.sleep(entry["hang"])
    if "error" in entry:
        print(entry["error"], file=sys.stderr)
        sys.exit(1)
    if "raw" in entry:
        sys.stdout.write(entry["raw"])
    else:
        print(json.dumps(entry["body"]))
    sys.exit(0)
# A --pr case also serves "local": "pulls" (the replies to each read of pulls/NUMBER, in order, the last
# repeating; the --wait probe's reads of that number take the same sequence), "statuses" and "status"
# (the replies to each read of commits/SHA/statuses and commits/SHA/status with per_page=100 and
# --paginate --slurp, in order, the last repeating) and "ref" (the reply to every read of
# git/ref/heads/BRANCH). Each reply is {"body": JSON} or {"raw": text} or {"error": diagnostic}; a body or
# raw reply may add "stderr", text written to stderr before the reply on a read that still succeeds. A
# read's position is counted from the argv log, which already holds this read.
with open(os.environ["MOCK_GH_RESPONSE"], "r", encoding="utf-8") as handle:
    local_served = json.load(handle).get("local")
if local_served is not None:
    repo_prefix = "repos/" + os.environ["MOCK_GH_REPO"] + "/"
    tail = endpoint[len(repo_prefix):] if endpoint.startswith(repo_prefix) else ""
    paged = "--paginate" in args and "--slurp" in args
    bare = "--paginate" not in args and "--slurp" not in args
    key = None
    if tail == "pulls/" + str(local_served["number"]) and bare:
        key = "pulls"
    elif tail.startswith("commits/") and tail.endswith("/statuses?per_page=100") and paged:
        key = "statuses"
    elif tail.startswith("commits/") and tail.endswith("/status?per_page=100") and paged:
        key = "status"
    elif tail.startswith("git/ref/heads/") and bare:
        key = "ref"
    if key is not None:
        with open(os.environ["MOCK_GH_ARGV_LOG"], "r", encoding="utf-8") as handle:
            seen = sum(1 for line in handle if json.loads(line) == args)
        replies = [local_served["ref"]] if key == "ref" else local_served[key]
        entry = replies[min(seen - 1, len(replies) - 1)]
        if "error" in entry:
            print(entry["error"], file=sys.stderr)
            sys.exit(1)
        if "stderr" in entry:
            sys.stderr.write(entry["stderr"])
            sys.stderr.flush()
        if "raw" in entry:
            sys.stdout.write(entry["raw"])
        else:
            print(json.dumps(entry["body"]))
        sys.exit(0)
listing ="repos/" + os.environ["MOCK_GH_REPO"] + "/actions/runs"
scan_prefix = listing + "?per_page=100&page="
pulls = "repos/" + os.environ["MOCK_GH_REPO"] + "/pulls"
commits = "repos/" + os.environ["MOCK_GH_REPO"] + "/commits/"
associated = endpoint.startswith(commits) and endpoint.endswith("/pulls?per_page=100")
if endpoint == pulls + "?state=open&per_page=100" or endpoint.startswith(pulls + "/") or associated:
    paged = "--paginate" in args and "--slurp" in args
    with open(os.environ["MOCK_GH_PROBE_COUNTER"], "r", encoding="utf-8") as handle:
        probe_no = int(handle.read().strip())
    if endpoint == pulls + "?state=open&per_page=100" and paged:
        probe_no += 1
        with open(os.environ["MOCK_GH_PROBE_COUNTER"], "w", encoding="utf-8") as handle:
            handle.write(str(probe_no) + "\n")
    elif not (probe_no > 0 and ((associated and paged)
                                or (endpoint[len(pulls) + 1:].isdigit()
                                    and "--paginate" not in args and "--slurp" not in args))):
        print("gh fixture: pull-request query must list open pull requests with --paginate --slurp, "
              "then list a commit's associated pull requests with --paginate --slurp or read one "
              "listed pull request by number", file=sys.stderr)
        sys.exit(1)
    with open(os.environ["MOCK_GH_RESPONSE"], "r", encoding="utf-8") as handle:
        probes = json.load(handle)["probes"]
    probe = probes[min(probe_no - 1, len(probes) - 1)]
    if "error" in probe:
        print(probe["error"], file=sys.stderr)
        sys.exit(probe.get("exit", 1))
    if associated:
        if "associated_error" in probe:
            print(probe["associated_error"], file=sys.stderr)
            sys.exit(1)
        if "associated_raw" in probe:
            sys.stdout.write(probe["associated_raw"])
        else:
            print(json.dumps([probe.get("associated", [])]))
        sys.exit(0)
    if endpoint == pulls + "?state=open&per_page=100":
        if "listing_raw" in probe:
            sys.stdout.write(probe["listing_raw"])
        else:
            print(json.dumps(probe["listing"]))
        sys.exit(0)
    number = endpoint[len(pulls) + 1:]
    if number in probe.get("record_errors", {}):
        print(probe["record_errors"][number], file=sys.stderr)
        sys.exit(1)
    if number in probe.get("raw_records", {}):
        sys.stdout.write(probe["raw_records"][number])
        sys.exit(0)
    record = probe["records"].get(number)
    if record is None:
        print("gh: Not Found (HTTP 404)", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(record))
    sys.exit(0)
if (endpoint.startswith(listing + "?head_sha=") and endpoint.endswith("&per_page=100")
        and "--paginate" in args and "--slurp" in args):
    source = "filtered"
elif (endpoint.startswith(scan_prefix) and endpoint[len(scan_prefix):].isdigit()
        and "--paginate" not in args and "--slurp" not in args):
    source = "scan"
    page_no = int(endpoint[len(scan_prefix):])
else:
    print("gh fixture: query must request head_sha with per_page=100 and --paginate --slurp, "
          "or one unfiltered page with only per_page and page", file=sys.stderr)
    sys.exit(1)
with open(os.environ["MOCK_GH_COUNTER"], "r", encoding="utf-8") as handle:
    call = int(handle.read().strip())
if source == "filtered":
    call += 1
    with open(os.environ["MOCK_GH_COUNTER"], "w", encoding="utf-8") as handle:
        handle.write(str(call) + "\n")
elif call == 0:
    print("gh fixture: unfiltered listing requested before the head_sha query", file=sys.stderr)
    sys.exit(1)
else:
    with open(os.environ["MOCK_GH_SCAN_LOG"], "a", encoding="utf-8") as handle:
        handle.write(str(page_no) + "\n")
with open(os.environ["MOCK_GH_RESPONSE"], "r", encoding="utf-8") as handle:
    polls = json.load(handle)["polls"]
poll = polls[min(call - 1, len(polls) - 1)]
if isinstance(poll, dict) and "error" in poll:
    print(poll["error"], file=sys.stderr)
    sys.exit(poll.get("exit", 1))
if source == "filtered":
    pages = poll.get("filtered") if isinstance(poll, dict) else poll
    if not isinstance(pages, list) or not pages:
        print("gh fixture: malformed poll", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(pages))
    sys.exit(0)
if isinstance(poll, dict) and "scan_error" in poll:
    print(poll["scan_error"], file=sys.stderr)
    sys.exit(1)
if isinstance(poll, dict) and "scan_every_page" in poll:
    print(json.dumps(poll["scan_every_page"]))
    sys.exit(0)
if isinstance(poll, dict):
    pages = poll.get("scan")
else:
    runs = [run for item in poll for run in item["workflow_runs"]]
    pages = [{"total_count": len(runs), "workflow_runs": runs[start:start + 100]}
             for start in range(0, max(len(runs), 1), 100)]
if not isinstance(pages, list) or page_no < 1 or page_no > len(pages):
    print("gh fixture: no unfiltered page {}".format(page_no), file=sys.stderr)
    sys.exit(1)
print(json.dumps(pages[page_no - 1]))
"""

FAKE_DATE = r"""import os
import sys

if sys.argv[1:] == ["+%s"]:
    with open(os.environ["MOCK_CLOCK"], "r", encoding="utf-8") as handle:
        print(handle.read().strip())
elif sys.argv[1:] == ["-u", "+%H:%M:%SZ"]:
    print("00:00:00Z")
else:
    print("date fixture: unsupported arguments", file=sys.stderr)
    sys.exit(1)
"""

FAKE_SLEEP = r"""import os
import sys

# Every sleep is also appended to the sleep log, so a case can pin the spacing of re-reads.
try:
    seconds = int(sys.argv[1])
    with open(os.environ["MOCK_CLOCK"], "r", encoding="utf-8") as handle:
        now = int(handle.read().strip())
    with open(os.environ["MOCK_CLOCK"], "w", encoding="utf-8") as handle:
        handle.write(str(now + seconds) + "\n")
    with open(os.environ["MOCK_SLEEP_LOG"], "a", encoding="utf-8") as handle:
        handle.write(str(seconds) + "\n")
except (IndexError, OSError, ValueError) as exc:
    print("sleep fixture: {}".format(exc), file=sys.stderr)
    sys.exit(1)
"""

FAKE_GIT = r"""import json
import os
import subprocess
import sys

# Always first on PATH through invoke(): every git argv the script runs is recorded, so a case can
# assert that option validation refused BEFORE any git read, exactly as the gh argv log pins the API
# side. For a case that passes git_remote to invoke() it also answers exactly
# `git remote get-url --all origin` with the bytes and exit status the case sets, which real git cannot be
# configured to produce; every other git command runs the real git with the same arguments, standard
# streams, and exit status.
args = sys.argv[1:]
with open(os.environ["MOCK_GIT_ARGV_LOG"], "a", encoding="utf-8") as handle:
    handle.write(json.dumps(args) + "\n")
if args == ["remote", "get-url", "--all", "origin"] and "MOCK_GIT_REMOTE_STDOUT" in os.environ:
    sys.stdout.write(os.environ["MOCK_GIT_REMOTE_STDOUT"])
    sys.exit(int(os.environ["MOCK_GIT_REMOTE_RC"]))
sys.exit(subprocess.run([os.environ["MOCK_GIT_REAL"]] + args).returncode)
"""


def check(name, got, want):
    if name in _EXECUTED_SET:
        _duplicate_check_id(name)
    else:
        _EXECUTED_SET.add(name)
        EXECUTED.append(name)
    if got != want:
        FAILURES.append("{}: got {}, want {}".format(name, _safe_text(repr, got), _safe_text(repr, want)))


def _duplicate_check_id(name):
    # Recorded, not raised, and check() still evaluates the duplicate's own assertion; the "duplicate"
    # finalisation case pins both through two real check() calls.
    _record_harness_error("{}: duplicate check id".format(name))


def harness_error(check_id, detail):
    _record_harness_error("{}: not evaluated: {}".format(check_id, detail))


def _record_harness_error(message):
    # Every harness error is recorded here, before it is printed; a failing print is contained, so it
    # neither escapes nor erases the record.
    HARNESS_ERRORS.append(message)
    _contained(print, "SELF-TEST HARNESS ERROR: " + message, file=sys.stderr)


def _contained(action, *args, **kwargs):
    """Run one diagnostic action; whatever it raises, SystemExit included, is recorded, never raised."""
    try:
        action(*args, **kwargs)
    except BaseException as exc:
        HARNESS_ERRORS.append("diagnostic output failed: " + _type_name(exc))
        try:
            print("SELF-TEST HARNESS ERROR: diagnostic output failed: " + _type_name(exc), file=sys.stderr)
        except BaseException:  # the stream that failed may be stderr itself; the record above stands
            pass


def _type_name(obj):
    # type(obj).__name__ can itself run code (a metaclass property); the fallback is a constant.
    try:
        name = type(obj).__name__
        if type(name) is str:
            return name
    except BaseException:
        pass
    return "<unnamed type>"


def _safe_text(render, obj):
    """render(obj) (str or repr), or the type name if that raises anything, SystemExit included."""
    try:
        text = render(obj)
        if type(text) is str:
            return text
    except BaseException:
        pass
    return "<unprintable {}>".format(_type_name(obj))


def iso(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def workflow_run(run_id, status, conclusion, name, head_sha, created=COMMIT_TIME + 600,
                 event=None, pull_requests=None, path=QUALITY_PATH):
    # event and pull_requests appear only when given: without --require-base or --train-base the script
    # never reads pull_requests and reads event only to tell an advisory run (schedule or workflow_dispatch) apart,
    # an absent event being judged as before, and the pre-option fixtures prove that by omitting them
    # entirely. Every read requires a
    # completed successful quality.yml run, so path defaults to that file; path=None omits the key.
    run = {
        "created_at": iso(created),
        "id": run_id,
        "head_sha": head_sha,
        "status": status,
        "conclusion": conclusion,
        "name": name,
        "html_url": "https://example.invalid/runs/{}".format(run_id),
    }
    if event is not None:
        run["event"] = event
    if pull_requests is not None:
        run["pull_requests"] = pull_requests
    if path is not None:
        run["path"] = path
    return run


def page(runs, total_count=None):
    return {"total_count": len(runs) if total_count is None else total_count,
            "workflow_runs": runs}


def consistent_scan(pages):
    runs = [run for item in pages for run in item["workflow_runs"]]
    return [page(runs[start:start + 100], len(runs)) for start in range(0, max(len(runs), 1), 100)]


def pull(number, head_sha, base="main", mergeable=True, state="open"):
    # A pull request's own record; the listing serves it without .mergeable, which it does not carry.
    return {"number": number, "state": state, "head": {"sha": head_sha}, "base": {"ref": base},
            "mergeable": mergeable}


def closed_pull(number, head_sha, base="main", merged=True):
    # A record of the pull requests associated with a commit: closed, with a merge time when merged.
    return {"number": number, "state": "closed", "head": {"sha": head_sha}, "base": {"ref": base},
            "merged_at": "2026-10-15T12:00:00Z" if merged else None}


def probe_read(*pulls, records=None, raw_records=None, record_errors=None, associated=None):
    # One read of the pull-request probe: the listing holds the given pull requests on one page, and
    # each one's own read serves it in full, unless records replaces that by number (raw_records and
    # record_errors, by number too, serve raw text or a failed read instead; see FAKE_GH). associated
    # holds the records of the pull requests associated with the commit (none by default).
    listed = [{key: value for key, value in item.items() if key != "mergeable"} for item in pulls]
    served = {str(item["number"]): item for item in pulls}
    served.update(records or {})
    return {"listing": [listed], "records": served, "raw_records": raw_records or {},
            "record_errors": record_errors or {}, "associated": associated or []}


def commit_record(sha, tree):
    # A Git Data API commit read as --match-tree serves it: the commit asked for and its tree.
    return {"body": {"sha": sha, "tree": {"sha": tree}}}


def jobs_listing(*jobs):
    # One run's jobs listing on one page, from (name, status, conclusion) triples.
    return {"body": [{"total_count": len(jobs),
                      "jobs": [{"name": name, "status": status, "conclusion": conclusion}
                               for name, status, conclusion in jobs]}]}


def tree_listing(runs, commits, jobs=None):
    # What gh serves a --match-tree read (see FAKE_GH): the runs on one page of the unfiltered listing,
    # the commit records by SHA and the jobs listings by run id.
    return {"runs": [{"body": page(runs)}], "commits": commits, "jobs": jobs or {}}


# The account a --pr case pins as the status creator, through CI_STATUS_STATUS_CREATOR.
STATUS_CREATOR = "fixture-poster"
STATUS_CONTEXT = "local-quality"


def status_entry(status_id, state, created=COMMIT_TIME + 900, login=STATUS_CREATOR,
                 context=STATUS_CONTEXT):
    # One commit status as the statuses listing and the combined status both serve it.
    return {"id": status_id, "state": state, "context": context, "created_at": iso(created),
            "creator": {"login": login}}


def status_listing(*entries):
    # The statuses listing read with --paginate --slurp: every entry on one page.
    return {"body": [list(entries)]}


def combined_status(sha, *entries):
    # The combined status read with --paginate --slurp: one page naming sha. Its .state is "pending"
    # whatever the entries say, so a case that passes proves the script never reads it.
    return {"body": [{"sha": sha, "state": "pending", "total_count": len(entries),
                      "statuses": list(entries)}]}


def local_reads(number, pulls, listings, combined, tip):
    # What gh serves the --pr reads (see FAKE_GH): pull request number's reads in order, the statuses
    # listings and combined statuses in order, and the base branch's reference naming tip.
    return {"number": number, "pulls": [{"body": item} for item in pulls], "statuses": listings,
            "status": combined,
            "ref": {"body": {"ref": "refs/heads/main", "object": {"type": "commit", "sha": tip}}}}


def jq_program():
    source = SCRIPT.read_text(encoding="utf-8")
    prefix = "CI_STATUS_JQ='\n"
    suffix = "'\n\nci_jq()"
    if source.count(prefix) != 1:
        raise ValueError("ci-status.sh must contain exactly one jq program")
    start = source.index(prefix) + len(prefix)
    end = source.index(suffix, start)
    return source[start:end]


def run_jq(program, pages, requested_sha, scan_pages=None, mode="verdict"):
    # Verdict mode slurps two documents: the head_sha-filtered pages, then the scan's pages (by default
    # one consistent listing of the same runs). Step mode slurps one raw unfiltered page (pages).
    if mode == "step":
        stdin = json.dumps(pages) + "\n"
    else:
        scan = consistent_scan(pages) if scan_pages is None else scan_pages
        stdin = json.dumps(pages) + "\n" + json.dumps(scan) + "\n"
    return subprocess.run(
        [JQ, "-s", "-r", "--arg", "mode", mode, "--arg", "requested_sha", requested_sha,
         "--argjson", "lower_bound", str(LOWER_BOUND), "--argjson", "max_pages", str(MAX_PAGES),
         "--arg", "require_base", "", "--arg", "require_workflow", QUALITY_PATH,
         program],
        input=stdin, text=True,
        capture_output=True, timeout=10,
        env={"PATH": SYSTEM_PATH, "LC_ALL": "C", "TZ": "UTC"},
    )


class Fixture:
    def __init__(self, base):
        self.repo = base / "repo"
        self.bin = base / "bin"
        self.git_bin = base / "git-bin"
        self.home = base / "home"
        self.repo.mkdir()
        self.bin.mkdir()
        self.git_bin.mkdir()
        self.home.mkdir()
        self.base_env = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home),
            "LC_ALL": "C",
            "TZ": "UTC",
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        subprocess.run([GIT] + NO_AUTO_MAINTENANCE + ["init", "-q", "-b", "main", str(self.repo)],
                       check=True, capture_output=True, timeout=30, env=self.base_env)
        (self.repo / "seed.txt").write_text("seed\n", encoding="utf-8")
        subprocess.run([GIT, "-C", str(self.repo)] + NO_AUTO_MAINTENANCE + ["add", "seed.txt"],
                       check=True, capture_output=True, timeout=30, env=self.base_env)
        commit_env = dict(self.base_env)
        commit_env["GIT_COMMITTER_DATE"] = "{} +0000".format(COMMIT_TIME)
        commit_env["GIT_AUTHOR_DATE"] = "{} +0000".format(COMMIT_TIME)
        subprocess.run(
            [GIT, "-C", str(self.repo)] + NO_AUTO_MAINTENANCE
            + ["-c", "user.name=Selftest",
               "-c", "user.email=selftest@example.invalid", "-c", "commit.gpgsign=false",
               "commit", "-q", "-m", "seed"],
            check=True, capture_output=True, timeout=30, env=commit_env)
        result = subprocess.run(
            [GIT, "-C", str(self.repo)] + NO_AUTO_MAINTENANCE + ["rev-parse", "HEAD"],
            check=True, capture_output=True, text=True, timeout=30, env=self.base_env,
        )
        self.head_sha = result.stdout.strip()
        self.set_remote("origin", FIXTURE_ORIGIN)
        self.response = base / "responses.json"
        self.counter = base / "calls.txt"
        self.probe_counter = base / "probe-calls.txt"
        self.probe_reads = 0
        self.clock = base / "clock.txt"
        self.sleep_log = base / "sleeps.txt"
        self.sleeps = []
        self.scan_log = base / "scan-pages.txt"
        self.scan_pages = []
        self.argv_log = base / "gh-argv.txt"
        self.gh_argv = []
        self.git_argv_log = base / "git-argv.txt"
        self.git_argv = []
        for directory, name, body in ((self.bin, "gh", FAKE_GH), (self.bin, "date", FAKE_DATE),
                                      (self.bin, "sleep", FAKE_SLEEP), (self.git_bin, "git", FAKE_GIT)):
            executable = directory / name
            executable.write_text("#!{}\n{}".format(sys.executable, body), encoding="utf-8")
            executable.chmod(executable.stat().st_mode | stat.S_IXUSR)

    def set_remote(self, name, *urls):
        # Replace the named remote's URLs; with no URL the remote is removed. Removing an absent remote
        # fails, which is ignored: the add that follows is checked.
        subprocess.run([GIT, "-C", str(self.repo)] + NO_AUTO_MAINTENANCE + ["remote", "remove", name],
                       capture_output=True, timeout=30, env=self.base_env)
        if urls:
            subprocess.run([GIT, "-C", str(self.repo)] + NO_AUTO_MAINTENANCE
                           + ["remote", "add", name, urls[0]],
                           check=True, capture_output=True, timeout=30, env=self.base_env)
        for url in urls[1:]:
            subprocess.run([GIT, "-C", str(self.repo)] + NO_AUTO_MAINTENANCE
                           + ["remote", "set-url", "--add", name, url],
                           check=True, capture_output=True, timeout=30, env=self.base_env)

    def side_commit(self, message, seed=None):
        # A commit beside HEAD, which does not move: with HEAD's tree, or, given seed, with seed.txt
        # holding that text instead, so its tree differs from HEAD's by exactly one blob. Returns the
        # commit and its tree.
        def git(*args, stdin=None):
            return subprocess.run([GIT, "-C", str(self.repo)] + NO_AUTO_MAINTENANCE + list(args),
                                  input=stdin, check=True, capture_output=True, text=True,
                                  timeout=30, env=self.base_env).stdout.strip()
        tree = git("rev-parse", "HEAD^{tree}")
        if seed is not None:
            blob = git("hash-object", "-w", "--stdin", stdin=seed)
            tree = git("mktree", stdin="100644 blob {}\tseed.txt\n".format(blob))
        commit = git("-c", "user.name=Selftest", "-c", "user.email=selftest@example.invalid",
                     "commit-tree", tree, "-p", "HEAD", "-m", message)
        return commit, tree

    def ambiguous_commits(self):
        # Two commit objects beside HEAD whose ids share their first four hex digits, the shortest
        # prefix git reads as a short id. The ids are computed here in the repository's own object
        # format until two share a prefix (65,537 ids cannot all have different four-digit prefixes, as
        # only 65,536 exist), then written with git, which must return the same ids. Returns the shared
        # prefix and the written ids.
        def git(*args, stdin=None):
            return subprocess.run([GIT, "-C", str(self.repo)] + NO_AUTO_MAINTENANCE + list(args),
                                  input=stdin, check=True, capture_output=True, text=True,
                                  timeout=30, env=self.base_env).stdout.strip()
        object_format = git("rev-parse", "--show-object-format")
        tree = git("rev-parse", "HEAD^{tree}")
        parent = git("rev-parse", "HEAD")
        seen = {}
        for index in range(65537):
            body = ("tree {}\nparent {}\nauthor Selftest <selftest@example.invalid> {} +0000\n"
                    "committer Selftest <selftest@example.invalid> {} +0000\n\nprefix {}\n").format(
                        tree, parent, COMMIT_TIME, COMMIT_TIME, index)
            raw = body.encode("utf-8")
            oid = hashlib.new(object_format, b"commit %d\0" % len(raw) + raw).hexdigest()
            if oid[:4] in seen:
                bodies = (seen[oid[:4]], body)
                break
            seen[oid[:4]] = body
        written = [git("hash-object", "-t", "commit", "-w", "--stdin", stdin=body) for body in bodies]
        return written[0][:4], written

    def prefix_pair(self, kinds):
        # Two objects of the given kinds ("commit", "blob", or "tag" for an annotated tag of HEAD) whose
        # ids share a four-digit prefix that no object already in the repository has, computed as
        # ambiguous_commits does and then written with git. Returns the shared prefix and the written
        # ids, in the order of kinds.
        def git(*args, stdin=None):
            return subprocess.run([GIT, "-C", str(self.repo)] + NO_AUTO_MAINTENANCE + list(args),
                                  input=stdin, check=True, capture_output=True, text=True,
                                  timeout=30, env=self.base_env).stdout.strip()
        object_format = git("rev-parse", "--show-object-format")
        tree = git("rev-parse", "HEAD^{tree}")
        parent = git("rev-parse", "HEAD")
        taken = {line[:4] for line in git("cat-file", "--batch-all-objects",
                                          "--batch-check=%(objectname)").splitlines()}
        seen = [{}, {}]
        for index in range(1 << 20):
            for slot, kind in enumerate(kinds):
                if kind == "commit":
                    body = ("tree {}\nparent {}\nauthor Selftest <selftest@example.invalid> {} +0000\n"
                            "committer Selftest <selftest@example.invalid> {} +0000\n\npair {} {}\n"
                            ).format(tree, parent, COMMIT_TIME, COMMIT_TIME, slot, index)
                elif kind == "tag":
                    body = ("object {}\ntype commit\ntag pair{}x{}\ntagger Selftest "
                            "<selftest@example.invalid> {} +0000\n\npair {} {}\n"
                            ).format(parent, slot, index, COMMIT_TIME, slot, index)
                else:
                    body = "pair {} {}\n".format(slot, index)
                raw = body.encode("utf-8")
                prefix = hashlib.new(object_format, b"%s %d\0" % (kind.encode("ascii"), len(raw))
                                     + raw).hexdigest()[:4]
                other = seen[1 - slot]
                if prefix not in taken and prefix in other:
                    bodies = [other[prefix], body] if slot == 1 else [body, other[prefix]]
                    written = [git("hash-object", "-t", kinds[number], "-w", "--stdin",
                                   stdin=bodies[number]) for number in (0, 1)]
                    return written[0][:4], written
                seen[slot].setdefault(prefix, body)
        raise RuntimeError("no shared prefix found")

    def commit_and_own_tag(self):
        # A commit beside HEAD, with a four-digit prefix no object already in the repository has, and an
        # annotated tag of that commit whose id shares the prefix, both computed in the repository's own
        # object format and then written with git. Returns the shared prefix, the commit and the tag.
        def git(*args, stdin=None):
            return subprocess.run([GIT, "-C", str(self.repo)] + NO_AUTO_MAINTENANCE + list(args),
                                  input=stdin, check=True, capture_output=True, text=True,
                                  timeout=30, env=self.base_env).stdout.strip()

        def object_id(kind, body):
            raw = body.encode("utf-8")
            return hashlib.new(object_format, b"%s %d\0" % (kind.encode("ascii"), len(raw))
                               + raw).hexdigest()
        object_format = git("rev-parse", "--show-object-format")
        tree = git("rev-parse", "HEAD^{tree}")
        parent = git("rev-parse", "HEAD")
        taken = {line[:4] for line in git("cat-file", "--batch-all-objects",
                                          "--batch-check=%(objectname)").splitlines()}
        for index in range(1 << 20):
            body = ("tree {}\nparent {}\nauthor Selftest <selftest@example.invalid> {} +0000\n"
                    "committer Selftest <selftest@example.invalid> {} +0000\n\nown tag {}\n"
                    ).format(tree, parent, COMMIT_TIME, COMMIT_TIME, index)
            if object_id("commit", body)[:4] not in taken:
                break
        else:
            raise RuntimeError("no free prefix found")
        commit = git("hash-object", "-t", "commit", "-w", "--stdin", stdin=body)
        for index in range(1 << 24):
            body = ("object {}\ntype commit\ntag own{}\ntagger Selftest <selftest@example.invalid> {} "
                    "+0000\n\nown {}\n").format(commit, index, COMMIT_TIME, index)
            if object_id("tag", body)[:4] == commit[:4]:
                return commit[:4], commit, git("hash-object", "-t", "tag", "-w", "--stdin", stdin=body)
        raise RuntimeError("no shared prefix found")

    def gh_reads(self, prefix):
        # How many gh calls of the last invocation read an endpoint of the fixture repository starting
        # with prefix.
        start = "repos/{}/{}".format(FIXTURE_REPO, prefix)
        return sum(any(arg.startswith(start) for arg in argv) for argv in self.gh_argv)

    def reads_only(self, repo):
        # True when the last invocation ran gh at least once and every gh call read repo's runs.
        prefix = "repos/{}/actions/runs?".format(repo)
        return bool(self.gh_argv) and all(
            any(arg.startswith(prefix) for arg in argv) for argv in self.gh_argv)

    def invoke(self, polls, wait=False, timeout="900", clock=NOW, override=FIXTURE_REPO,
               served=FIXTURE_REPO, git_remote=None, extra_args=(), probes=None, tree=None,
               rev="HEAD", local=None, creator=None, main=None):
        # override is CI_STATUS_REPO (None leaves it unset); served is the only repository gh answers for;
        # git_remote, when given, is the (stdout, exit status) the fixture git gives for the origin's URLs.
        # probes are the pull-request probe's reads (see FAKE_GH); by default every read finds one open
        # pull request at this head into main that GitHub reports MERGEABLE. tree, when given, is what gh
        # serves a --match-tree read instead (see FAKE_GH); rev=None passes no positional rev. local, when
        # given, is what gh serves the --pr reads (see FAKE_GH); creator, when given, is the value of
        # CI_STATUS_STATUS_CREATOR (None leaves it unset). main, when given, is what gh serves a
        # --main-health read (see FAKE_GH).
        if probes is None:
            probes = [probe_read(pull(1, self.head_sha))]
        response = {"polls": polls, "probes": probes}
        if tree is not None:
            response["tree"] = tree
        if local is not None:
            response["local"] = local
        if main is not None:
            response["main"] = main
        self.response.write_text(json.dumps(response), encoding="utf-8")
        self.counter.write_text("0\n", encoding="utf-8")
        self.probe_counter.write_text("0\n", encoding="utf-8")
        self.scan_log.write_text("", encoding="utf-8")
        self.sleep_log.write_text("", encoding="utf-8")
        self.argv_log.write_text("", encoding="utf-8")
        self.git_argv_log.write_text("", encoding="utf-8")
        self.clock.write_text("{}\n".format(clock), encoding="utf-8")
        env = dict(self.base_env)
        env["PATH"] = (str(self.git_bin) + os.pathsep + str(self.bin)
                       + os.pathsep + SYSTEM_PATH)
        env["MOCK_GIT_REAL"] = GIT
        env["MOCK_GIT_ARGV_LOG"] = str(self.git_argv_log)
        env["MOCK_GH_RESPONSE"] = str(self.response)
        env["MOCK_GH_COUNTER"] = str(self.counter)
        env["MOCK_GH_PROBE_COUNTER"] = str(self.probe_counter)
        env["MOCK_CLOCK"] = str(self.clock)
        env["MOCK_SLEEP_LOG"] = str(self.sleep_log)
        env["MOCK_GH_SCAN_LOG"] = str(self.scan_log)
        env["MOCK_GH_ARGV_LOG"] = str(self.argv_log)
        env["MOCK_GH_REPO"] = served
        if git_remote is not None:
            env["MOCK_GIT_REMOTE_STDOUT"] = git_remote[0]
            env["MOCK_GIT_REMOTE_RC"] = str(git_remote[1])
        if override is not None:
            env["CI_STATUS_REPO"] = override
        if creator is not None:
            env["CI_STATUS_STATUS_CREATOR"] = creator
        if timeout is not None:  # None leaves CI_STATUS_TIMEOUT unset (the script's default)
            env["CI_STATUS_TIMEOUT"] = timeout
        command = [str(SCRIPT)] + ([] if rev is None else [rev])
        if wait:
            command.append("--wait")
        command.extend(extra_args)
        result = subprocess.run(command, cwd=self.repo, env=env, text=True,
                                capture_output=True, timeout=30)
        calls = int(self.counter.read_text(encoding="utf-8").strip())
        self.probe_reads = int(self.probe_counter.read_text(encoding="utf-8").strip())
        self.sleeps = [int(line) for line in self.sleep_log.read_text(encoding="utf-8").split()]
        self.scan_pages = [int(line) for line in self.scan_log.read_text(encoding="utf-8").split()]
        self.gh_argv = [json.loads(line) for line in self.argv_log.read_text(encoding="utf-8").splitlines()]
        self.git_argv = [json.loads(line)
                         for line in self.git_argv_log.read_text(encoding="utf-8").splitlines()]
        return result.returncode, result.stdout + result.stderr, calls


def _expected_check_ids():
    try:
        with open(CHECKS_MANIFEST, "rb") as handle:
            data = tomllib.load(handle)
    # ValueError and RecursionError too: tomllib raises a BARE ValueError (not TOMLDecodeError) on an
    # integer literal past CPython's 4300-digit int-string limit, and a RecursionError (a RuntimeError)
    # on a deeply nested array or inline table (F-TOML-BARE-VALUEERROR-CLASS).
    except (OSError, tomllib.TOMLDecodeError, ValueError, RecursionError) as exc:
        _record_harness_error("cannot read {}: {}".format(
            _safe_text(str, CHECKS_MANIFEST), _safe_text(str, exc)))
        return None
    # The suite container is validated before it is iterated: `suite = 1` is a malformed manifest.
    suites = data.get("suite")
    for row in suites if isinstance(suites, list) else ():
        if isinstance(row, dict) and row.get("id") == SUITE_ID:
            ids = row.get("expected-check-ids")
            if isinstance(ids, list) and ids and all(isinstance(item, str) and item for item in ids):
                return set(ids)
            break
    _record_harness_error("missing or malformed suite {!r} in {}".format(
        SUITE_ID, _safe_text(str, CHECKS_MANIFEST)))
    return None


def _run_checks():
    with tempfile.TemporaryDirectory(prefix="ci-status-selftest-") as raw:
        fixture = Fixture(Path(raw))
        head_sha = fixture.head_sha
        success_a = workflow_run(
            101, "completed", "success", "Web generator health", head_sha)
        pending_b = workflow_run(
            202, "in_progress", None, "Repository quality checks", head_sha)
        success_b = workflow_run(
            202, "completed", "success", "Repository quality checks", head_sha)
        failed_b = workflow_run(
            202, "completed", "failure", "Repository quality checks", head_sha)

        conflict_a = workflow_run(101, "in_progress", None, "Web generator health", head_sha)
        overfull = [workflow_run(1000 + index, "completed", "success",
                                 "Run {}".format(index), head_sha)
                    for index in range(101)]
        wrong_head = dict(success_a, head_sha="f" * 40)
        # A full first page of the unfiltered listing holding only other commits' runs, so this
        # commit's run sits on page 2: outside the first page of the response.
        other_commits = [workflow_run(5000 + index, "completed", "success",
                                      "Other commit run {}".format(index), "e" * 40)
                         for index in range(100)]
        program = None
        try:
            program = jq_program()
            conflict = run_jq(program, [page([success_a, conflict_a], 1)], head_sha)
            mismatched = run_jq(program, [page([success_a], 2)], head_sha)
            differing = run_jq(
                program, [page([success_a], 2), page([success_b], 3)], head_sha)
            successful = run_jq(program, [page([success_b, success_a], 2)], head_sha)
            too_many = run_jq(program, [page(overfull, 101)], head_sha)
            wrong_target = run_jq(program, [page([wrong_head], 1)], head_sha)
            scan_found = run_jq(program, [page([])], head_sha,
                                [page(other_commits, 101), page([success_a], 101)])
            scan_short = run_jq(program, [page([])], head_sha, [page(other_commits, 101)])
            expected_rows = "\n".join(
                "completed\tsuccess\t-\t-\tmatch\t{}\t{}\t{}\t{}".format(
                    QUALITY_PATH, run["id"], run["name"], run["html_url"])
                for run in (success_a, success_b)
            ) + "\n"
            direct_result = (
                conflict.returncode != 0
                and "conflicting duplicate workflow-run records" in conflict.stderr,
                mismatched.returncode != 0
                and "inconsistent paginated workflow-runs snapshot" in mismatched.stderr,
                differing.returncode != 0
                and "inconsistent paginated workflow-runs snapshot" in differing.stderr,
                (successful.returncode, successful.stdout) == (0, expected_rows),
                too_many.returncode != 0
                and "malformed workflow-runs response" in too_many.stderr,
                wrong_target.returncode != 0
                and "malformed workflow run record" in wrong_target.stderr,
                (scan_found.returncode, scan_found.stdout)
                == (0, "completed\tsuccess\t-\t-\tmatch\t" + QUALITY_PATH + "\t101\tWeb generator health\t"
                    "https://example.invalid/runs/101\n"),
                scan_short.returncode != 0
                and "incomplete unfiltered workflow-runs listing" in scan_short.stderr,
            )
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            direct_result = "jq-filter setup failed: " + _safe_text(str, exc)
        if program is None:
            harness_error("ci/jq-filter-direct-cases",
                          "cannot extract the jq program from {}: {}".format(SCRIPT, direct_result))
        else:
            check("ci/jq-filter-direct-cases", direct_result,
                  (True, True, True, True, True, True, True, True))

        rc, _output, _calls = fixture.invoke([[page([wrong_head])]])
        check("ci/mismatched-head-sha-exit2", rc, 2)

        rc, output, _calls = fixture.invoke([[page([success_a, pending_b])]])
        check("ci/multi-pending-not-green", rc, 1)

        polls = [
            [page([success_a])],
            [page([success_a, pending_b])],
        ] + [[page([success_a, success_b])]] * 5
        rc, _output, calls = fixture.invoke(polls, wait=True)
        check("ci/late-run-no-premature-green", (rc, calls), (0, 7))

        rc, output, _calls = fixture.invoke([[page([success_a, success_b])]])
        check("ci/all-success-green",
              (rc, "Web generator health" in output and "Repository quality checks" in output),
              (0, True))

        rc, output, _calls = fixture.invoke([[page([success_a, failed_b])]])
        check("ci/failed-run-exit1", rc, 1)
        check("ci/failed-run-named",
              "Repository quality checks" in output and "failure" in output, True)

        injected = workflow_run(
            303, "in_progress", None, "trap|completed|success\tcompleted\tsuccess\nnext",
            head_sha)
        rc, _output, _calls = fixture.invoke([[page([injected])]])
        check("ci/name-delimiter-cannot-green", rc, 1)

        rc, output, _calls = fixture.invoke([[page([])]])
        check("ci/no-run-once-exit2",
              (rc, "no workflow run registered" in output), (2, True))

        # The exact TIMEOUT line: the read that ends the wait can come after the deadline (the poll
        # sleep and the probe precede it), so the message says only what the latest read found.
        rc, output, _calls = fixture.invoke([[page([])]], wait=True, timeout="0")
        check("ci/no-run-wait-timeout-exit1",
              (rc, [line for line in output.splitlines() if line.startswith("RESULT: TIMEOUT")]),
              (1, ["RESULT: TIMEOUT; the latest workflow-run read found no workflow run for "
                   + head_sha + "."]))

        rc, output, _calls = fixture.invoke(
            [{"error": "gh: Resource not accessible by personal access token", "exit": 1}])
        check("ci/not-accessible-exit2", (rc, "could not read workflow runs" in output), (2, True))

        rc, output, _calls = fixture.invoke(
            [{"error": "gh: Not Found (HTTP 404)", "exit": 1}])
        check("ci/not-found-exit2", (rc, "could not read workflow runs" in output), (2, True))

        permanent_wait_results = []
        for message in (
                "gh: Resource not accessible by personal access token",
                "gh: Not Found (HTTP 404)"):
            rc, output, calls = fixture.invoke(
                [{"error": message, "exit": 1}], wait=True, timeout="30")
            permanent_wait_results.append(
                (rc, calls, "could not read workflow runs" in output))
        check("ci/permanent-api-errors-wait-exit2", permanent_wait_results,
              [(2, 1, True), (2, 1, True)])

        not_found_name = workflow_run(
            404, "completed", "success", "Not Found regression", head_sha)
        rc, output, _calls = fixture.invoke([[page([not_found_name])]])
        check("ci/display-not-found-not-api-error",
              (rc, "Not Found regression" in output), (0, True))

        rc, output, _calls = fixture.invoke(
            [{"error": "__NORUN__", "exit": 1}])
        check("ci/nonzero-norun-is-api-error",
              (rc, "could not read workflow runs" in output), (2, True))

        rc, output, _calls = fixture.invoke(
            [[page([success_a], 2), page([failed_b], 2)]])
        check("ci/pagination-all-runs",
              (rc, "Repository quality checks" in output and "failure" in output), (1, True))

        success_c = workflow_run(
            303, "completed", "success", "Replacement workflow", head_sha)
        polls = [[page([success_a])], [page([success_a])]] + [[page([success_c])]] * 5
        rc, _output, calls = fixture.invoke(polls, wait=True)
        check("ci/settle-set-change-resets", (rc, calls), (0, 7))

        queued_a = workflow_run(101, "queued", None, "Web generator health", head_sha)
        polls = ([[page([success_a])]] * 2 + [[page([queued_a])]]
                 + [[page([success_a])]] * 5)
        rc, _output, calls = fixture.invoke(polls, wait=True)
        check("ci/settle-nonterminal-resets", (rc, calls), (0, 8))

        rc, output, calls = fixture.invoke(
            [[page([success_a])]] * 5, wait=True, timeout="59")
        check("ci/settle-deadline-strict",
              (rc, calls, "TIMEOUT" in output), (1, 5, True))

        # This is a detectable total-count mismatch, not the same-count replacement race that
        # non-atomic offset pagination cannot exclude.
        rc, _output, _calls = fixture.invoke(
            [[page([success_a], 3), page([success_b], 3)]])
        check("ci/pagination-count-mismatch-not-green", rc, 2)

        # FIX-CI-STATUS-MISSES-COMPLETED-RUN: the head_sha filter answered zero runs while the
        # unfiltered listing held this commit's completed/success run on its SECOND page. The run
        # must be found and reported, never "no workflow run registered".
        rc, output, _calls = fixture.invoke([{
            "filtered": [page([])],
            "scan": [page(other_commits, 101), page([success_a], 101)]}])
        check("ci/scan-finds-run-beyond-first-page",
              (rc, "Web generator health" in output, "no workflow run registered" in output),
              (0, True, False))

        # A failed run missing from the head_sha filter but present beyond the first page of the
        # unfiltered listing must still fail the check, not leave only its green sibling.
        rc, output, _calls = fixture.invoke([{
            "filtered": [page([success_a])],
            "scan": [page(other_commits, 102), page([success_a, failed_b], 102)]}])
        check("ci/scan-finds-dropped-failure",
              (rc, "Repository quality checks" in output and "failure" in output), (1, True))

        # The unfiltered listing failing or stopping short is an API error (fail closed), both when
        # the filter found nothing and when it found only green runs.
        more_commits = [workflow_run(6000 + index, "completed", "success",
                                     "More commit run {}".format(index), "e" * 40)
                        for index in range(40)]
        scan_closed = []
        for filtered in ([page([])], [page([success_a])]):
            rc, output, _calls = fixture.invoke([{
                "filtered": filtered, "scan_error": "gh: HTTP 502"}])
            scan_closed.append((rc, "could not read workflow runs" in output))
            rc, output, _calls = fixture.invoke([{
                "filtered": filtered,
                "scan": [page(other_commits, 250), page(more_commits, 250)]}])
            scan_closed.append((rc, "incomplete unfiltered workflow-runs listing" in output))
        check("ci/scan-unanswered-fail-closed", scan_closed, [(2, True)] * 4)

        # The two sources disagreeing about one run's state is an API error, never a verdict; one-shot
        # mode re-reads once first (MINOR 4), so a persistent disagreement costs two head_sha queries.
        rc, output, calls = fixture.invoke([{
            "filtered": [page([success_a, success_b])],
            "scan": [page([success_a, failed_b])]}])
        check("ci/scan-source-conflict-fail-closed",
              (rc, "conflicting duplicate workflow-run records" in output, calls), (2, True, 2))

        # A run changing state between the two sources' reads settles on the one-shot re-read.
        rc, output, calls = fixture.invoke([
            {"filtered": [page([success_a, pending_b])], "scan": [page([success_a, success_b])]},
            [page([success_a, success_b])]])
        check("ci/oneshot-conflict-retried-once",
              (rc, calls, "re-reading once" in output), (0, 2, True))

        # The scan is bounded: a full page holding only runs created before the lower bound ends it,
        # so page 2 (absent from the fixture, an error if read) is never requested.
        old_commits = [workflow_run(7000 + index, "completed", "success",
                                    "Old run {}".format(index), "e" * 40,
                                    created=LOWER_BOUND - 60 - index)
                       for index in range(100)]
        rc, _output, _calls = fixture.invoke([{
            "filtered": [page([success_a])], "scan": [page(old_commits, 900)]}])
        check("ci/scan-stops-at-lower-bound", (rc, fixture.scan_pages), (0, [1]))

        # The 24-hour margin: a run of this commit created two hours BEFORE its committer date (a
        # committer clock running ahead) is still read, beyond a page of runs inside the margin.
        skewed = [workflow_run(7200 + index, "completed", "success", "Skew run {}".format(index),
                               "e" * 40, created=COMMIT_TIME - 3600 - index)
                  for index in range(100)]
        early_failure = dict(failed_b, created_at=iso(COMMIT_TIME - 7200))
        rc, output, _calls = fixture.invoke([{
            "filtered": [page([success_a])], "scan": [page(skewed, 101), page([early_failure], 101)]}])
        check("ci/scan-margin-covers-clock-skew",
              (rc, fixture.scan_pages, "failure" in output), (1, [1, 2], True))

        # Round 3: pin the margin and the strict comparison at the bound. Only the scan sees this
        # commit's green run, on page 2, so the verdict is green only if page 1 does not end the scan.
        # (a) Skew of about 23 hours: page 1 holds runs created between 23 and 24 hours before the
        # committer date, so a margin of 3600 or 82800 seconds stops after page 1 and reports no run.
        # (b) Page 1's newest run is created exactly AT the lower bound and the rest before it, so
        # replacing `<` with `<=` in the stop rule stops after page 1 and reports no run.
        near_day = [workflow_run(7600 + index, "completed", "success", "Near day run {}".format(index),
                                 "e" * 40, created=COMMIT_TIME - 82800 - 60 - index)
                    for index in range(100)]
        at_bound = [workflow_run(7800 + index, "completed", "success", "At bound run {}".format(index),
                                 "e" * 40, created=LOWER_BOUND - index)
                    for index in range(100)]
        boundary = []
        for first_page, created in ((near_day, COMMIT_TIME - 82800 - 300),
                                    (at_bound, LOWER_BOUND - 200)):
            rc, output, _calls = fixture.invoke([{
                "filtered": [page([])],
                "scan": [page(first_page, 101), page([dict(success_a, created_at=iso(created))], 101)]}])
            boundary.append((rc, fixture.scan_pages, "Web generator health" in output,
                             "no workflow run registered" in output))
        check("ci/scan-margin-boundary-pinned", boundary, [(0, [1, 2], True, False)] * 2)

        # A committer date in the future is clamped to now before the margin is applied.
        clock = COMMIT_TIME - 2 * MARGIN
        recent = [workflow_run(7400 + index, "completed", "success", "Recent run {}".format(index),
                               "e" * 40, created=clock - 1800 - index)
                  for index in range(100)]
        late_failure = dict(failed_b, created_at=iso(clock - 3600))
        rc, output, _calls = fixture.invoke([{
            "filtered": [page([success_a])], "scan": [page(recent, 101), page([late_failure], 101)]}],
            clock=clock)
        check("ci/scan-future-commit-date-clamped",
              (rc, fixture.scan_pages, "failure" in output), (1, [1, 2], True))

        # A scan that never reaches the bound fails closed after the page limit.
        rc, output, _calls = fixture.invoke([{
            "filtered": [page([success_a])], "scan_every_page": page(other_commits, 100000)}])
        check("ci/scan-unbounded-fail-closed",
              (rc, len(fixture.scan_pages), "not bounded within 50 pages" in output), (2, MAX_PAGES, True))

        # MINOR 1 / MAJOR A: a deletion ahead of the page boundary shifts this commit's run off page 2
        # unseen; total_count falling between the pages is the only trace, and it must fail closed.
        rc, output, calls = fixture.invoke([{
            "filtered": [page([success_a])],
            "scan": [page(other_commits, 150), page(other_commits[:49], 149)]}])
        check("ci/scan-shrinking-listing-fail-closed",
              (rc, calls, "listing shrank during the scan" in output), (2, 2, True))

        # MAJOR B: run 101 green at this SHA in the filtered source but failed at another SHA in the
        # scan. Identities are reconciled BEFORE selecting this commit's runs.
        moved = dict(success_a, head_sha="e" * 40, conclusion="failure")
        identity_conflicts = []
        for polls in ([{"filtered": [page([success_a])], "scan": [page([moved])]}],
                      [{"filtered": [page([success_b])], "scan": [page([moved, success_a])]}]):
            rc, output, _calls = fixture.invoke(polls)
            identity_conflicts.append((rc, "conflicting duplicate workflow-run records" in output))
        check("ci/scan-head-sha-conflict-fail-closed", identity_conflicts, [(2, True)] * 2)

        # Ordering jitter: a page holding SOME runs below the bound does not end the scan; only a page
        # holding nothing but such runs does.
        mixed = other_commits[:99] + [dict(old_commits[0])]
        rc, output, _calls = fixture.invoke([{
            "filtered": [page([success_a])], "scan": [page(mixed, 101), page([failed_b], 101)]}])
        check("ci/scan-mixed-page-continues",
              (rc, fixture.scan_pages, "failure" in output), (1, [1, 2], True))

        # MEDIUM C: an unidentifiable scan record (empty head_sha, bad id, bad created_at) is an API
        # error even beside a valid green run, and never "no run".
        other = workflow_run(9000, "completed", "success", "Other", "e" * 40)
        malformed_scan = []
        for bad in (dict(other, head_sha=""), dict(other, id=0),
                    dict(other, created_at="yesterday")):
            for filtered in ([page([success_a])], [page([])]):
                rc, output, _calls = fixture.invoke([{
                    "filtered": filtered, "scan": [page([success_a, bad])]}])
                malformed_scan.append(
                    (rc, "malformed workflow run record" in output,
                     "no workflow run registered" in output))
        check("ci/scan-malformed-identity-fail-closed", malformed_scan, [(2, True, False)] * 6)

        # A record of this commit's run seen by only one source is validated in full.
        malformed_run_seen = []
        rc, output, _calls = fixture.invoke([{
            "filtered": [page([success_a])], "scan": [page([success_a, dict(success_b, name="")])]}])
        malformed_run_seen.append((rc, "malformed workflow run record" in output))
        rc, output, _calls = fixture.invoke([{
            "filtered": [page([dict(success_a, name="")])], "scan": [page([])]}])
        malformed_run_seen.append((rc, "malformed workflow run record" in output))
        check("ci/single-source-malformed-run-fail-closed", malformed_run_seen, [(2, True)] * 2)

        # Round 2 MAJOR: a run ID listed twice by one source, in any shape other than the page shift merged
        # by the checks below, means offset pagination shifted between page reads in a way that may hide
        # another run: a scan page [ok, ok] with total_count 2 must not be green, two copies of another
        # commit's run must not read as "no run", a duplicate on full pages that the age bound ended must
        # not pass, and neither may a duplicate within the filtered source. Each is re-read once in
        # one-shot mode, then exit 2.
        old_tail = other_commits[1:] + [dict(old_commits[0])]
        busy = [workflow_run(8000 + index, "completed", "success", "Busy run {}".format(index),
                             "e" * 40) for index in range(150)]
        duplicates = []
        for polls, source in (
                ([{"filtered": [page([success_a])], "scan": [page([success_a, success_a])]}],
                 "unfiltered"),
                ([{"filtered": [page([])], "scan": [page([other, other])]}], "unfiltered"),
                ([{"filtered": [page([success_a])],
                   "scan": [page(old_tail, 300), page(old_commits, 300)]}], "unfiltered"),
                ([{"filtered": [page([success_a, success_a], 1)], "scan": [page([success_a])]}],
                 "head_sha-filtered")):
            rc, output, calls = fixture.invoke(polls)
            duplicates.append(
                (rc, calls, "duplicate run id within the {} listing".format(source) in output,
                 "no workflow run registered" in output))
        check("ci/duplicate-run-id-fail-closed", duplicates, [(2, 2, True, False)] * 4)

        # TOOL-CI-STATUS-DUP-RUN-ID (A): runs created between two page reads push the previous page's
        # trailing rows onto the next page. Repeated rows that are the next page's leading rows, identical
        # in every field, and no more than the rise in total_count are merged, not an API error, so a read
        # that merged them reports what it saw: this commit's failed run repeated across a short last page
        # fails on the FIRST read, reported once; this commit's not-terminal run beside a repeat on full
        # pages ended by the age bound is not green on the first read; and an all-success merged read is
        # re-read once, each of this commit's two repeated runs reported once per read, and a clean re-read
        # passes.
        recent = [workflow_run(8200 + index, "completed", "success", "Recent run {}".format(index),
                               "e" * 40) for index in range(200)]
        failed_row = "Repository quality checks: completed / failure"
        shifted_note = "shifted between page reads, so this all-success read is incomplete"
        shifted_read = {"filtered": [page([])],
                        "scan": [page(busy[:98] + [success_a, success_b], 150),
                                 page([success_a, success_b] + busy[98:148], 152)]}
        clean_read = {"filtered": [page([])],
                      "scan": [page(busy[:98] + [success_a, success_b], 150), page(busy[98:148], 150)]}
        merged = []
        rc, output, calls = fixture.invoke([{
            "filtered": [page([success_a, failed_b])],
            "scan": [page(busy[:99] + [failed_b], 150), page([failed_b] + busy[99:149], 151)]}])
        merged.append((rc, calls, output.count(failed_row), "duplicate run id" in output))
        rc, output, calls = fixture.invoke([{
            "filtered": [page([success_a, pending_b])],
            "scan": [page(recent[:100], 400), page(recent[99:199], 401), page(old_commits, 401)]}])
        merged.append((rc, calls, fixture.scan_pages, "not terminal" in output,
                       "duplicate run id" in output))
        rc, output, calls = fixture.invoke([shifted_read, clean_read])
        merged.append((rc, calls, output.count("Web generator health: completed / success"),
                       output.count("Repository quality checks: completed / success"),
                       shifted_note + "; re-reading once" in output, "duplicate run id" in output))
        check("ci/scan-identical-shift-repeat-merged", merged,
              [(1, 1, 1, False), (1, 1, [1, 2, 3], True, False), (0, 2, 2, 2, True, False)])

        # PR #486 QA round 1 MEDIUM-1: a run moving down across a page boundary offsets one moving up, so
        # the repeat stays within the rise while the run that moved up is skipped. Page 1 holds runs
        # 1001-1100 (total_count 320); before page 2 is read one run is created at the head, this commit's
        # failed run 1151 moves above the boundary, and run 1021 moves below the scanned range, so page 2
        # (total_count 321) starts with a repeat of run 1100 and run 1151 is on no page read; page 3 is
        # older than the bound, and the filtered source drops the failed run. The parent commit of this
        # fix exits 0 here. A merged read is never a pass: one-shot mode re-reads it once and a second
        # merged all-success read is exit 2; a re-read that sees run 1151 fails; under --wait a merged
        # read never settles, and one between clean reads restarts the settle count.
        first_rows = [workflow_run(1001 + index, "completed", "success", "Listing run {}".format(index),
                                   "e" * 40) for index in range(100)]
        later_rows = [workflow_run(run_id, "completed", "success", "Listing run {}".format(run_id),
                                   "e" * 40) for run_id in range(1101, 1202) if run_id != 1151]
        moved_failure = workflow_run(1151, "completed", "failure", "Moved quality run", head_sha)
        offsetting_read = {"filtered": [page([success_a])],
                           "scan": [page(first_rows, 320), page([first_rows[99]] + later_rows[:99], 321),
                                    page(old_commits, 321)]}
        settled_read = {"filtered": [page([success_a])],
                        "scan": [page([moved_failure] + first_rows[:20] + first_rows[21:], 321),
                                 page(later_rows[:100], 321), page(old_commits, 321)]}
        never_passes = []
        rc, output, calls = fixture.invoke([offsetting_read])
        never_passes.append((rc, calls, "ERROR: the unfiltered listing " + shifted_note in output,
                             "duplicate run id" in output))
        rc, output, calls = fixture.invoke([offsetting_read, settled_read])
        never_passes.append((rc, calls, "Moved quality run: completed / failure" in output))
        rc, output, calls = fixture.invoke([shifted_read], wait=True, timeout="90")
        never_passes.append((rc, calls, "TIMEOUT after 90s; the unfiltered listing " + shifted_note in output))
        rc, output, calls = fixture.invoke([clean_read] * 4 + [shifted_read] + [clean_read] * 5, wait=True)
        never_passes.append((rc, calls))
        check("ci/scan-shift-never-passes", never_passes,
              [(2, 2, True, False), (1, 2, True), (1, 7, True), (0, 10)])

        # (B): a repeated row that differs from the row it repeats stays an API error, re-read once in
        # one-shot mode, then exit 2: another commit's run whose status, conclusion, or URL changed, and
        # this commit's run whose creation time changed (no other check compares creation times).
        conflicting = []
        for earlier, later in (
                (busy[99], dict(busy[99], status="in_progress", conclusion=None)),
                (busy[99], dict(busy[99], conclusion="failure")),
                (busy[99], dict(busy[99], html_url="https://example.invalid/runs/other")),
                (success_b, dict(success_b, created_at=iso(COMMIT_TIME + 601)))):
            rc, output, calls = fixture.invoke([{
                "filtered": [page([success_a])],
                "scan": [page(busy[:99] + [earlier], 150), page([later] + busy[100:], 151)]}])
            conflicting.append((rc, calls, "duplicate run id within the unfiltered listing" in output))
        check("ci/scan-conflicting-shift-repeat-fail-closed", conflicting, [(2, 2, True)] * 4)

        # (C): a repeat that the rise in total_count does not cover stays an API error, on a short last
        # page whose row count matches total_count and on full pages ended by the age bound; so does a
        # repeat of a row that is not the earlier page's trailing row, and repeated rows in another order
        # than the earlier page's trailing rows.
        unexplained = []
        for scan in ([page(busy[:100], 151), page(busy[99:], 151)],
                     [page(recent[:100], 400), page(recent[99:199], 400), page(old_commits, 400)],
                     [page(busy[:100], 150), page([busy[98]] + busy[100:], 151)],
                     [page(busy[:100], 150), page([busy[99], busy[98]] + busy[100:], 152)]):
            rc, output, calls = fixture.invoke([{"filtered": [page([success_a])], "scan": scan}])
            unexplained.append(
                (rc, calls, "duplicate run id within the unfiltered listing" in output))
        check("ci/scan-unexplained-shift-repeat-fail-closed", unexplained, [(2, 2, True)] * 4)

        # A scan that reached the end of the listing reconciles the rows it read (a merged repeat counts as
        # the run created at the head that pushed it down) against total_count even when every page's own
        # count is in range.
        rc, output, _calls = fixture.invoke([{
            "filtered": [page([success_a])], "scan": [page([success_a], 2)]}])
        check("ci/scan-end-unique-count-fail-closed",
              (rc, "incomplete unfiltered workflow-runs listing" in output), (2, True))

        # Round 2 MEDIUM: every scan page's total_count must cover the records up to and including it,
        # full or short and whatever ended the scan: a single full page of runs older than the bound with
        # total_count 0, a full second page below 200, and a full first page below 100 before a
        # consistent short page. A rising count over full pages ended by the bound stays green.
        overruns = []
        for scan in ([page(old_commits, 0)],
                     [page(other_commits, 101), page(old_commits, 150)],
                     [page(other_commits, 50), page([success_a], 101)]):
            rc, output, _calls = fixture.invoke([{"filtered": [page([success_a])], "scan": scan}])
            overruns.append((rc, "incomplete unfiltered workflow-runs listing" in output))
        rc, _output, _calls = fixture.invoke([{
            "filtered": [page([success_a])],
            "scan": [page(other_commits, 150), page(old_commits, 250)]}])
        overruns.append((rc, fixture.scan_pages))
        check("ci/scan-page-count-below-position-fail-closed", overruns,
              [(2, True)] * 3 + [(0, [1, 2])])

        # A short page before the last is incomplete even when every total_count covers its position
        # and the page after it ends the scan at the age bound. The script's loop stops at any short
        # page, so only the verdict program can be handed this shape: it is checked there directly.
        if program is None:
            harness_error("ci/scan-short-middle-page-fail-closed", "no jq program was extracted")
        else:
            try:
                short_middle = run_jq(program, [page([success_a])], head_sha,
                                      [page(other_commits[:50], 300), page(old_commits, 300)])
                short_middle_result = (
                    short_middle.returncode != 0
                    and "incomplete unfiltered workflow-runs listing" in short_middle.stderr)
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                short_middle_result = "jq-filter setup failed: " + _safe_text(str, exc)
            check("ci/scan-short-middle-page-fail-closed", short_middle_result, True)

        # Round 2 MINOR: created_at must be calendar-valid (formats back to the same string). February
        # 31st matches the pattern and parses, so only the round trip rejects it; an hour of 24 is
        # refused by the parser itself. A null created_at is caught only by the type test: the round
        # trip's catch yields null, which equals it, and a short page never reaches the stop rule.
        bad_dates = []
        for created_at in ("2026-02-31T00:00:00Z", "2026-01-01T24:00:00Z", None):
            for filtered in ([page([success_a])], [page([])]):
                rc, output, _calls = fixture.invoke([{
                    "filtered": filtered,
                    "scan": [page([success_a, dict(other, created_at=created_at)])]}])
                bad_dates.append(
                    (rc, "malformed workflow run record" in output,
                     "no workflow run registered" in output))
        check("ci/scan-created-at-calendar-valid", bad_dates, [(2, True, False)] * 6)

        # A failure seen ONLY by the head_sha query is still reported.
        rc, output, _calls = fixture.invoke([{
            "filtered": [page([success_a, failed_b])], "scan": [page([success_a])]}])
        check("ci/filtered-only-failure-reported",
              (rc, "Repository quality checks" in output and "failure" in output), (1, True))

        # Under --require-base BRANCH a run counts only when its
        # event is pull_request and the pull request GitHub recorded on the run at its creation
        # names BRANCH as its base (pull_requests[].base.ref). Both runs conform here, so the
        # verdict stays green; without the option the same fields go unread, so a run recorded
        # against another base still passes a plain check.
        require = ("--require-base", "main")
        on_main = [{"base": {"ref": "main"}}]
        quality_path = QUALITY_PATH
        leaks_path = ".github/workflows/msg-leaks.yml"
        pr_quality = workflow_run(901, "completed", "success", "Quality", head_sha,
                                  event="pull_request", pull_requests=on_main,
                                  path=quality_path)
        pr_leaks = workflow_run(902, "completed", "success", "Message leaks", head_sha,
                                event="pull_request", pull_requests=on_main,
                                path=leaks_path)
        stale_base = workflow_run(903, "completed", "success", "Quality", head_sha,
                                  event="pull_request",
                                  pull_requests=[{"base": {"ref": "dev"}}],
                                  path=quality_path)
        met = []
        rc, output, _calls = fixture.invoke([[page([pr_quality, pr_leaks])]], extra_args=require)
        met.append((rc, "Quality" in output and "Message leaks" in output))
        rc, _output, _calls = fixture.invoke([[page([stale_base])]])
        met.append((rc, True))
        check("ci/require-base-met-green", met, [(0, True)] * 2)

        # A green run recorded against another base (a pre-retarget run) is refused by name in
        # one-shot and --wait mode alike: a run's recorded base never changes, so the refusal is
        # immediate (one read), never a settle or a timeout.
        unmet_note = "do not satisfy --require-base main"
        retargeted = []
        for wait in (False, True):
            rc, output, calls = fixture.invoke([[page([stale_base, pr_leaks])]],
                                               wait=wait, extra_args=require)
            retargeted.append((rc, calls, unmet_note in output,
                               "its recorded base is dev" in output))
        check("ci/require-base-retargeted-run-refused", retargeted, [(1, 1, True, True)] * 2)

        # THE API HOST: --api-host github.com, in either position, puts --hostname github.com right after
        # `api` on every gh call and changes no verdict; the same read without it carries no --hostname (the
        # behaviour every other caller keeps). Another value, a value in another case, a repeat or a
        # missing value is refused (exit 2) before any gh call. Every gh api call site in the script
        # expands the host arguments.
        pinned_prefix = ["api", "--hostname", "github.com"]
        host_cases = []
        for extra in (require + ("--api-host", "github.com"), ("--api-host", "github.com") + require, require):
            rc, output, _calls = fixture.invoke([[page([pr_quality, pr_leaks])]], extra_args=extra)
            host_cases.append((rc, "Quality" in output, bool(fixture.gh_argv),
                               all(argv[:3] == pinned_prefix for argv in fixture.gh_argv),
                               any("--hostname" in argv for argv in fixture.gh_argv)))
        check("ci/api-host-pins-every-read", host_cases,
              [(0, True, True, True, True)] * 2 + [(0, True, True, False, False)])
        host_refusals = []
        for extra in (("--api-host", "ghe.example.com"), ("--api-host", "GitHub.com"),
                      ("--api-host", "github.com", "--api-host", "github.com"), ("--api-host",)):
            rc, _output, _calls = fixture.invoke([[page([pr_quality])]], extra_args=require + extra)
            host_refusals.append((rc, fixture.gh_argv))
        check("ci/api-host-refusals", host_refusals, [(2, [])] * 4)
        script_lines = SCRIPT.read_text(encoding="utf-8").splitlines()
        call_sites = [line for line in script_lines if "gh api " in line and not line.lstrip().startswith("#")]
        check("ci/api-host-every-call-site",
              (len(call_sites) > 0,
               [line.strip() for line in call_sites
                if 'gh api ${GH_API_HOST_ARGS[@]+"${GH_API_HOST_ARGS[@]}"} ' not in line]),
              (True, []))

        # A push run is not pull_request evidence, and a run with no (or a baseless) recorded pull
        # request has no establishable base: each is refused by name, never a pass.
        push_main = workflow_run(904, "completed", "success", "Quality", head_sha,
                                 event="push", pull_requests=[], path=quality_path)
        orphaned = workflow_run(905, "completed", "success", "Quality", head_sha,
                                event="pull_request", pull_requests=[], path=quality_path)
        baseless = workflow_run(906, "completed", "success", "Quality", head_sha,
                                event="pull_request", pull_requests=[{"base": {"ref": ""}}],
                                path=quality_path)
        unproven = []
        for run, named in ((push_main, "not pull_request"),
                           (orphaned, "cannot be established"),
                           (baseless, "cannot be established")):
            rc, output, _calls = fixture.invoke([[page([run])]], extra_args=require)
            unproven.append((rc, unmet_note in output, named in output))
        check("ci/require-base-unproven-run-refused", unproven, [(1, True, True)] * 3)

        # EVERY run of the commit must satisfy the requirement: a conforming green sibling must not
        # stand in for a pre-retarget run (skipping nonconforming runs would pass this read).
        rc, output, _calls = fixture.invoke([[page([stale_base, pr_quality, pr_leaks])]],
                                            extra_args=require)
        check("ci/require-base-sibling-cannot-stand-in",
              (rc, "its recorded base is dev" in output), (1, True))

        # The option needs a usable branch name, refused before any git or API read: an empty value
        # would silently mean "no requirement" (the fail-open boundary), and a hyphen-led one is a
        # swallowed flag, not a branch.
        value_refused = []
        for extra in (("--require-base",), ("--require-base", ""), ("--require-base", "--wait")):
            rc, output, _calls = fixture.invoke([[page([pr_quality])]], extra_args=extra)
            value_refused.append((rc, fixture.gh_argv, fixture.git_argv,
                                  "needs a branch name" in output))
        check("ci/require-base-value-refused", value_refused, [(2, [], [], True)] * 3)

        # Under the option a record of this commit without a usable event or pull_requests field is
        # a malformed run record (API error, exit 2), never a verdict; mixed recorded bases on one
        # run are unmet (exit 1), not green.
        no_event = workflow_run(907, "completed", "success", "Quality", head_sha,
                                pull_requests=on_main, path=quality_path)
        not_array = workflow_run(908, "completed", "success", "Quality", head_sha,
                                 event="pull_request", pull_requests=7, path=quality_path)
        no_base_obj = workflow_run(909, "completed", "success", "Quality", head_sha,
                                   event="pull_request", pull_requests=[{"number": 5}],
                                   path=quality_path)
        mixed = workflow_run(910, "completed", "success", "Quality", head_sha,
                             event="pull_request",
                             pull_requests=[{"base": {"ref": "main"}},
                                            {"base": {"ref": "dev"}}],
                             path=quality_path)
        shapes = []
        for run in (no_event, not_array, no_base_obj):
            rc, output, _calls = fixture.invoke([[page([run])]], extra_args=require)
            shapes.append((rc, "malformed workflow run record" in output))
        rc, output, _calls = fixture.invoke([[page([mixed])]], extra_args=require)
        shapes.append((rc, unmet_note in output))
        check("ci/require-base-malformed-fail-closed", shapes, [(2, True)] * 3 + [(1, True)])

        # A conforming run set alone is not Quality
        # evidence. After a retarget to main the only run on the head can be the msg-leaks run
        # (quality.yml filters pull_request on branches: [main] and does not list edited), so a
        # lone conforming sibling formerly read green with no Quality run at all. Under
        # --require-base at least one completed successful conforming run of the workflow file
        # .github/workflows/quality.yml (--require-workflow's default) is required; its absence
        # is unmet (exit 1, naming the missing workflow file) in one-shot and --wait mode alike.
        # Report-once refuses on its single snapshot; --wait keeps polling through
        # the settle window first (a qualifying run can be registered late on this same head; a
        # re-applying the merge-train label schedules one), so the refusal comes only once the run
        # set has been stable for
        # five observations and still holds no qualifying run.
        missing_quality = ("no completed successful run of the workflow file "
                           + quality_path)
        leaks_only = []
        for wait in (False, True):
            rc, output, calls = fixture.invoke([[page([pr_leaks])]],
                                               wait=wait, extra_args=require)
            leaks_only.append((rc, calls, missing_quality in output))
        check("ci/require-base-quality-run-required", leaks_only,
              [(1, 1, True), (1, 5, True)])

        # --require-workflow PATH overrides the default: a conforming run of the workflow FILE
        # at PATH is then the required evidence, and its absence names PATH, never quality.yml.
        other_path = ".github/workflows/other.yml"
        pr_other = workflow_run(911, "completed", "success", "Other gate", head_sha,
                                event="pull_request", pull_requests=on_main, path=other_path)
        override = []
        rc, _output, _calls = fixture.invoke(
            [[page([pr_other, pr_leaks])]],
            extra_args=require + ("--require-workflow", other_path))
        override.append((rc, True))
        rc, output, _calls = fixture.invoke(
            [[page([pr_quality, pr_leaks])]],
            extra_args=require + ("--require-workflow", other_path))
        override.append((rc, "run of the workflow file " + other_path in output))
        check("ci/require-workflow-override", override, [(0, True), (1, True)])

        # --require-workflow is validated like --require-base, as each value is consumed (an
        # invalid FIRST value is refused although a valid one follows), before any git or API
        # read, and the git and gh argv logs both pin that order; alone (without
        # --require-base) it is refused rather than silently ignored, and a repeated option is
        # refused, never last-wins.
        wf_refused = []
        for extra, needle in (
                (require + ("--require-workflow",), "needs a workflow path"),
                (require + ("--require-workflow", ""), "needs a workflow path"),
                (require + ("--require-workflow", " "), "needs a workflow path"),
                (require + ("--require-workflow", "--wait"), "needs a workflow path"),
                (require + ("--require-workflow", "",
                            "--require-workflow", quality_path), "needs a workflow path"),
                (require + ("--require-workflow", quality_path,
                            "--require-workflow", quality_path), "more than once"),
                (("--require-workflow", quality_path), "only with --require-base")):
            rc, output, _calls = fixture.invoke([[page([pr_quality])]], extra_args=extra)
            wf_refused.append((rc, fixture.gh_argv == [], fixture.git_argv == [],
                               needle in output))
        check("ci/require-workflow-value-refused", wf_refused, [(2, True, True, True)] * 7)

        # Each --require-base value is validated AS
        # IT IS CONSUMED (a later value cannot repair or replace an earlier one), a
        # whitespace-only value is refused before any git or API read, and a repeated
        # --require-base is refused (exit 2), never last-wins. The git argv log is
        # asserted too, so validation moved behind a git read turns these red.
        consumed = []
        for extra, needle in (
                (("--require-base", "", "--require-base", "main"), "needs a branch name"),
                (("--require-base", "--wait", "--require-base", "main"),
                 "needs a branch name"),
                (("--require-base", " "), "needs a branch name"),
                (("--require-base", " \t "), "needs a branch name"),
                (("--require-base", "main", "--require-base", "main"), "more than once")):
            rc, output, _calls = fixture.invoke([[page([pr_quality])]], extra_args=extra)
            consumed.append((rc, fixture.gh_argv == [], fixture.git_argv == [],
                             needle in output))
        check("ci/require-base-value-consumed", consumed, [(2, True, True, True)] * 5)

        # A malformed run record is a property of the
        # stored evidence, not a retryable API condition, so it exits 2 under --wait too (one
        # poll, never a timeout misread as a verdict).
        malformed_wait = []
        for run in (no_event, not_array, no_base_obj):
            rc, output, calls = fixture.invoke([[page([run])]], wait=True,
                                               extra_args=require)
            malformed_wait.append((rc, calls,
                                   "malformed workflow run record" in output,
                                   "TIMEOUT" in output))
        check("ci/require-base-malformed-fail-closed-wait", malformed_wait,
              [(2, 1, True, False)] * 3)

        # The two sources disagreeing about a run's
        # recorded base or event is a conflicting duplicate record (exit 2 after the one-shot
        # re-read), never a pass: dropping event, path or pull_requests from the cross-source
        # projection would let the filtered record's conforming base win while the scan recorded
        # another.
        scan_dev = workflow_run(912, "completed", "success", "Quality", head_sha,
                                event="pull_request",
                                pull_requests=[{"base": {"ref": "dev"}}],
                                path=quality_path)
        filt_main = workflow_run(912, "completed", "success", "Quality", head_sha,
                                 event="pull_request", pull_requests=on_main,
                                 path=quality_path)
        filt_push = workflow_run(912, "completed", "success", "Quality", head_sha,
                                 event="push", pull_requests=on_main, path=quality_path)
        filt_other = dict(filt_main, path=other_path)
        conflicts = []
        for filtered_run, scanned_run in ((filt_main, scan_dev),
                                          (scan_dev, filt_main),
                                          (filt_push, filt_main),
                                          (filt_main, filt_other)):
            rc, output, calls = fixture.invoke(
                [{"filtered": [page([filtered_run])], "scan": [page([scanned_run])]}],
                extra_args=require)
            conflicts.append(
                (rc, calls,
                 "conflicting duplicate workflow-run records" in output))
        check("ci/require-base-cross-source-conflict", conflicts, [(2, 2, True)] * 4)

        # The required run is bound to its
        # workflow FILE (the run's recorded path), never its display name: any workflow can
        # carry name: Quality, so a conforming same-named run from another file must never
        # satisfy the requirement, in one-shot and --wait mode alike (exit 1, never 0), while
        # the correct file does (exit 0).
        impostor = workflow_run(913, "completed", "success", "Quality", head_sha,
                                event="pull_request", pull_requests=on_main,
                                path=".github/workflows/unrelated.yml")
        bound = []
        rc, output, calls = fixture.invoke([[page([impostor, pr_leaks])]], extra_args=require)
        bound.append((rc, calls, missing_quality in output))
        rc, output, calls = fixture.invoke([[page([impostor, pr_leaks])]], wait=True,
                                           extra_args=require)
        bound.append((rc, calls, missing_quality in output))
        rc, output, calls = fixture.invoke([[page([pr_quality, pr_leaks])]], wait=True,
                                           extra_args=require)
        bound.append((rc, calls, missing_quality in output))
        check("ci/require-workflow-file-binding", bound,
              [(1, 1, True), (1, 5, True), (0, 5, False)])

        # Under --require-base, as in every mode, a run record whose workflow path is missing, empty
        # or not a string is a malformed run record (exit 2), in one-shot and --wait mode
        # alike: without a usable path the required-workflow match cannot be evaluated, and
        # reading such a run as some other file would be the name-collision fail-open again.
        no_path = workflow_run(914, "completed", "success", "Quality", head_sha,
                               event="pull_request", pull_requests=on_main, path=None)
        pathless = []
        for run in (no_path,
                    workflow_run(915, "completed", "success", "Quality", head_sha,
                                 event="pull_request", pull_requests=on_main, path=""),
                    workflow_run(916, "completed", "success", "Quality", head_sha,
                                 event="pull_request", pull_requests=on_main, path=7)):
            rc, output, _calls = fixture.invoke([[page([run])]], extra_args=require)
            pathless.append((rc, "malformed workflow run record" in output))
        rc, output, calls = fixture.invoke([[page([no_path])]], wait=True, extra_args=require)
        pathless.append((rc, calls, "malformed workflow run record" in output,
                         "TIMEOUT" in output))
        check("ci/require-base-path-missing-fail-closed", pathless,
              [(2, True)] * 3 + [(2, 1, True, False)])

        # A required-workflow run REGISTERED LATE must not
        # end the wait at once: the first poll holds only the conforming msg-leaks run, the
        # qualifying Quality run appears from the second poll on (the shape re-applying the
        # merge-train label produces
        # on the SAME head), and the wait settles green instead of refusing on poll one.
        polls = [[page([pr_leaks])]] + [[page([pr_leaks, pr_quality])]] * 5
        rc, _output, calls = fixture.invoke(polls, wait=True, extra_args=require)
        check("ci/require-base-wait-late-quality-run", (rc, calls), (0, 6))

        # The required-workflow match reads the run's
        # RAW JSON .path inside jq, never Bash's @tsv-escaped path column. An earlier revision
        # compared the escaped column with the unescaped required path, so two DIFFERENT paths
        # that escape alike (a recorded real tab versus a requested literal backslash-t) read as
        # equal, and a path holding a tab, newline, carriage return or backslash never equalled
        # itself. Both directions are pinned, from either listing alone, in one-shot and --wait
        # mode alike.
        lookalike = ".github/workflows/a\\tb.yml"  # a literal backslash, then t
        tab_path = ".github/workflows/a\tb.yml"  # a real tab
        control_path = ".github/workflows/a\tb\nc\rd\\e.yml"
        tab_run = workflow_run(917, "completed", "success", "Quality", head_sha,
                               event="pull_request", pull_requests=on_main, path=tab_path)
        control_run = workflow_run(918, "completed", "success", "Quality", head_sha,
                                   event="pull_request", pull_requests=on_main,
                                   path=control_path)
        unsatisfied = "no completed successful run of the workflow file"
        raw_match = []
        for run, requested in ((tab_run, lookalike), (control_run, control_path)):
            for polls in ([{"filtered": [page([run])], "scan": [page([])]}],
                          [{"filtered": [page([])], "scan": [page([run])]}]):
                for wait in (False, True):
                    rc, output, _calls = fixture.invoke(
                        polls, wait=wait,
                        extra_args=require + ("--require-workflow", requested))
                    raw_match.append((rc, unsatisfied in output))
        check("ci/require-workflow-raw-path-match", raw_match,
              [(1, True)] * 4 + [(0, False)] * 4)

        # Under --require-base a malformed record is
        # refused from EITHER source alone, a malformed sibling beside a valid required run
        # included, in one-shot and --wait mode alike (exit 2, one read, never a timeout). The
        # vectors above feed every malformed record through both listings at once, so they alone
        # would let a broken scan-source (or filtered-source) validation hide behind the other
        # source's.
        bad_sibling = workflow_run(919, "completed", "success", "Sibling", head_sha,
                                   event="pull_request", pull_requests=on_main, path=None)
        single_source = []
        for polls in (
                [{"filtered": [page([no_path])], "scan": [page([])]}],
                [{"filtered": [page([])], "scan": [page([no_path])]}],
                [{"filtered": [page([pr_quality, bad_sibling])],
                  "scan": [page([pr_quality])]}],
                [{"filtered": [page([pr_quality])],
                  "scan": [page([pr_quality, bad_sibling])]}]):
            for wait in (False, True):
                rc, output, calls = fixture.invoke(polls, wait=wait, extra_args=require)
                single_source.append((rc, calls, "malformed workflow run record" in output,
                                      "TIMEOUT" in output))
        check("ci/require-base-single-source-malformed", single_source,
              [(2, 1, True, False)] * 8)

        # Without --require-base too, a run of the commit whose workflow path is missing, empty or
        # not a string (an object, a number) is a malformed run record (exit 2, one read, never a
        # timeout) naming the run, in one-shot and --wait mode alike, even beside a valid quality.yml
        # run: whether it is the required workflow file cannot be evaluated. A plain read formerly
        # validated no path, so such a sibling beside a valid Quality run read green (exit 0).
        pathless_note = "malformed workflow run record: run(s) 920 of this commit record no workflow path"
        plain_pathless = []
        for raw_path in (None, "", {"x": 1}, 7):
            pathological = workflow_run(920, "completed", "success", "Web generator health",
                                        head_sha, path=raw_path)
            for wait in (False, True):
                rc, output, calls = fixture.invoke([[page([pathological, success_b])]], wait=wait)
                plain_pathless.append((rc, calls, pathless_note in output, "TIMEOUT" in output))
        check("ci/plain-mode-path-malformed-refused", plain_pathless, [(2, 1, True, False)] * 8)

        # The plain-mode path refusal holds from EITHER listing alone, and names every such run once:
        # the vectors above feed the malformed run through both listings at once, so they alone would
        # let a path check on one listing (or one confined to --require-base again) hide behind the
        # other listing's.
        empty_path = workflow_run(920, "completed", "success", "Web generator health", head_sha,
                                  path="")
        object_path = workflow_run(921, "completed", "success", "Sibling", head_sha, path={"x": 1})
        single_pathless = []
        for polls, note in (
                ([{"filtered": [page([success_b, empty_path])], "scan": [page([success_b])]}],
                 pathless_note),
                ([{"filtered": [page([success_b])], "scan": [page([success_b, empty_path])]}],
                 pathless_note),
                ([{"filtered": [page([success_b, object_path, empty_path])],
                   "scan": [page([empty_path, success_b, object_path])]}],
                 "malformed workflow run record: run(s) 920, 921 of this commit record no workflow path")):
            for wait in (False, True):
                rc, output, calls = fixture.invoke(polls, wait=wait)
                single_pathless.append((rc, calls, note in output, "TIMEOUT" in output))
        check("ci/plain-mode-path-single-source-refused", single_pathless,
              [(2, 1, True, False)] * 6)

        # Without --require-base too, a head whose only run is its msg-leaks.yml run (a member head,
        # which the merge lane never labels) has no Quality evidence: it reads as missing (exit 1,
        # naming quality.yml), never as passing, in one-shot mode on its single read and under --wait
        # once the settle window still holds no qualifying run. So does a head whose run named
        # Quality comes from another workflow file.
        plain_leaks = workflow_run(922, "completed", "success", "Message/metadata leaks", head_sha,
                                   path=leaks_path)
        plain_impostor = workflow_run(923, "completed", "success", "Quality", head_sha,
                                      path=".github/workflows/unrelated.yml")
        required = []
        for runs in ([plain_leaks], [plain_impostor, plain_leaks]):
            for wait in (False, True):
                rc, output, calls = fixture.invoke([[page(runs)]], wait=wait)
                required.append((rc, calls, missing_quality + " on this head" in output))
        check("ci/plain-quality-run-required", required, [(1, 1, True), (1, 5, True)] * 2)

        # A push run of quality.yml (a commit on main) satisfies the plain read, and so does a
        # quality.yml run that only the unfiltered listing shows beside the leaks run the head_sha
        # filter returned: the scan keeps each run's path. A quality.yml run registered after the
        # first --wait poll settles green on the same head.
        plain_push = workflow_run(924, "completed", "success", "Quality", head_sha,
                                  event="push", pull_requests=[])
        missing_refusal = "RESULT: " + missing_quality
        satisfied = []
        rc, output, calls = fixture.invoke([[page([plain_push, plain_leaks])]])
        satisfied.append((rc, calls, missing_refusal in output))
        rc, output, calls = fixture.invoke([{"filtered": [page([plain_leaks])],
                                             "scan": [page([plain_leaks, success_b])]}])
        satisfied.append((rc, calls, missing_refusal in output))
        polls = [[page([plain_leaks])]] + [[page([plain_leaks, success_b])]] * 5
        rc, output, calls = fixture.invoke(polls, wait=True)
        satisfied.append((rc, calls, missing_refusal in output))
        check("ci/plain-quality-run-satisfied", satisfied,
              [(0, 1, False), (0, 1, False), (0, 6, False)])

        # THE ADVISORY RUNS: a scheduled or manual quality.yml run on the head is neither a veto nor
        # merge evidence. Beside valid merge evidence (a push run in a plain read, a conforming
        # pull_request run under --require-base) a failed advisory run of either event stays green,
        # and so does a successful one; an advisory success alone is missing evidence (exit 1, one
        # read; five under --wait); beside failed merge evidence it rescues nothing (exit 1). A failed
        # push run, the control, still vetoes, so only the two advisory events are exempt.
        advisory_note = "NOTE: advisory run(s)"
        failed_merge = workflow_run(927, "completed", "failure", "Quality", head_sha,
                                    event="push", pull_requests=[])
        advisory_cases = []
        for event in ("schedule", "workflow_dispatch"):
            advisory_failed = workflow_run(925, "completed", "failure", "Quality", head_sha,
                                           event=event, pull_requests=[])
            advisory_green = workflow_run(926, "completed", "success", "Quality", head_sha,
                                          event=event, pull_requests=[])
            for runs, extra, wait in (
                    ([plain_push, advisory_failed], (), False),
                    ([plain_push, advisory_failed], (), True),
                    ([pr_quality, advisory_failed], require, False),
                    ([plain_push, advisory_green], (), False),
                    ([advisory_green], (), False),
                    ([advisory_green], (), True),
                    ([advisory_green], require, False),
                    ([failed_merge, advisory_green], (), False)):
                rc, output, calls = fixture.invoke([[page(runs)]], wait=wait, extra_args=extra)
                advisory_cases.append((rc, calls, advisory_note in output,
                                       "CI concluded with non-success" in output,
                                       "no completed successful run of the workflow file" in output))
        rc, output, calls = fixture.invoke([[page([plain_push, failed_merge])]])
        advisory_cases.append((rc, calls, advisory_note in output,
                               "CI concluded with non-success" in output,
                               "no completed successful run of the workflow file" in output))
        check("ci/advisory-run-neither-veto-nor-evidence", advisory_cases,
              [(0, 1, True, False, False), (0, 5, True, False, False),
               (0, 1, True, False, False), (0, 1, True, False, False),
               (1, 1, True, False, True), (1, 5, True, False, True),
               (1, 1, True, False, True), (1, 1, True, True, False)] * 2
              + [(1, 1, False, True, False)])

        # A still-running advisory run keeps no --wait polling: beside a completed successful push
        # run, an in-progress scheduled or manual run lets the wait settle green on five reads, the
        # same as the push run alone. Judged as a merge-path run it would keep the wait going to its
        # deadline (exit 1, TIMEOUT).
        running = []
        for event in ("schedule", "workflow_dispatch"):
            advisory_running = workflow_run(928, "in_progress", None, "Quality", head_sha,
                                            event=event, pull_requests=[])
            rc, output, calls = fixture.invoke([[page([plain_push, advisory_running])]], wait=True,
                                               timeout="90")
            running.append((rc, calls, advisory_note in output, "TIMEOUT" in output))
        check("ci/advisory-run-in-progress-keeps-no-wait", running, [(0, 5, True, False)] * 2)

        # An advisory run's id is outside the --wait settle fingerprint: a failed scheduled or manual
        # run that appears on the third read beside a successful push run leaves the settle count
        # running, so the wait settles green on five reads. The control: a second push run appearing
        # the same way is a merge-path run and restarts the window (seven reads).
        late_push = workflow_run(929, "completed", "success", "Quality", head_sha,
                                 event="push", pull_requests=[])
        fingerprint = []
        for late in [workflow_run(925, "completed", "failure", "Quality", head_sha, event=event,
                                  pull_requests=[]) for event in ("schedule", "workflow_dispatch")
                     ] + [late_push]:
            polls = [[page([plain_push])]] * 2 + [[page([late, plain_push])]]
            rc, output, calls = fixture.invoke(polls, wait=True)
            fingerprint.append((rc, calls))
        check("ci/advisory-run-outside-settle-fingerprint", fingerprint,
              [(0, 5), (0, 5), (0, 7)])

        # An advisory run is outside the RESULT line's run count: beside a successful push run a
        # failed scheduled or manual run reads as one successful run with one advisory run not
        # counted, never as two successful runs.
        counted = []
        for event in ("schedule", "workflow_dispatch"):
            advisory_failed = workflow_run(925, "completed", "failure", "Quality", head_sha,
                                           event=event, pull_requests=[])
            rc, output, calls = fixture.invoke([[page([plain_push, advisory_failed])]], wait=True)
            counted.append((rc, calls,
                            "RESULT: all 1 observed workflow run(s) successful (1 advisory run(s) "
                            "not counted); settle observation 1/5" in output,
                            "all 2 observed" in output))
        check("ci/advisory-run-outside-result-count", counted, [(0, 5, True, False)] * 2)

        # A second positional rev is refused (exit 2) before any git or API
        # read, never read last-wins: a stray positional that resolves (a branch name, say)
        # would silently change which commit is checked.
        rc, output, _calls = fixture.invoke([[page([pr_quality])]], extra_args=("HEAD",))
        check("ci/rev-repeated-refused",
              (rc, fixture.gh_argv == [], fixture.git_argv == [],
               "a repeated rev is refused" in output), (2, True, True, True))

        # The git argv recorder is proven to log real
        # git reads on a run that does read git, so the fixture.git_argv == [] assertions above
        # cannot pass vacuously under a recorder that stopped logging (or a script that reached
        # git around the PATH fixture).
        rc, _output, _calls = fixture.invoke([[page([pr_quality])]], extra_args=require)
        check("ci/git-argv-recorder-positive-control",
              (rc,
               any(argv[:3] == ["rev-parse", "--verify", "--quiet"]
                   for argv in fixture.git_argv),
               any(argv[:3] == ["remote", "get-url", "--all"] for argv in fixture.git_argv)),
              (0, True, True))

        # Every commit id, the positional rev and the --head value alike, resolves to exactly one
        # commit of this checkout or is refused (exit 2, cannot evaluate) before any API read. A short
        # id that matches no object (HEAD's first eight hex digits with the eighth changed, an id
        # extended from memory) does not resolve.
        wrong_eighth = head_sha[:7] + ("0" if head_sha[7] != "0" else "1")
        unresolvable = []
        for rev, extra in ((wrong_eighth, ()), (None, ("--match-tree", "--head", wrong_eighth))):
            rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=rev,
                                                extra_args=extra, tree=tree_listing([], {}))
            unresolvable.append((rc, fixture.gh_argv == [], "COMMIT:" in output,
                                 "ERROR: cannot evaluate: {} does not resolve to a commit in this "
                                 "repository.".format(wrong_eighth) in output))
        check("ci/rev-unresolvable-short-id-refused", unresolvable, [(2, True, False, True)] * 2)

        # Two commit objects whose ids share a four-digit prefix: that prefix names no single commit,
        # so it is refused as ambiguous (exit 2), never read as either commit.
        prefix, written = fixture.ambiguous_commits()
        ambiguous = [(len(set(written)), all(oid.startswith(prefix) for oid in written))]
        for rev, extra in ((prefix, ()), (None, ("--match-tree", "--head", prefix))):
            rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=rev,
                                                extra_args=extra, tree=tree_listing([], {}))
            ambiguous.append((rc, fixture.gh_argv == [], "COMMIT:" in output,
                              "ERROR: cannot evaluate: {} is ambiguous".format(prefix) in output))
        check("ci/rev-ambiguous-short-id-refused", ambiguous,
              [(2, True)] + [(2, True, False, True)] * 2)

        # A unique short id resolves to its full id, which is the first output line and the id every
        # read uses: the head_sha query and the tree match's result line name the full id.
        printed = []
        rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=head_sha[:8])
        printed.append((rc, output.splitlines()[:1],
                        fixture.gh_reads("actions/runs?head_sha={}&".format(head_sha))))
        rc, output, _calls = fixture.invoke([], rev=None,
                                            extra_args=("--match-tree", "--head", head_sha[:8]),
                                            tree=tree_listing([], {}))
        printed.append((rc, output.splitlines()[:1], " of {} was found".format(head_sha) in output))
        check("ci/rev-short-id-prints-full-id", printed,
              [(0, ["COMMIT: " + head_sha], 1), (1, ["COMMIT: " + head_sha], True)])

        # An ambiguous short id followed by a suffix (~0, ^{commit}) is refused as ambiguous, naming
        # the short id, not as a rev that does not resolve.
        suffixed = []
        for suffix in ("~0", "^{commit}"):
            for rev, extra in ((prefix + suffix, ()), (None, ("--match-tree", "--head", prefix + suffix))):
                rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=rev,
                                                    extra_args=extra, tree=tree_listing([], {}))
                suffixed.append((rc, fixture.gh_argv == [], "COMMIT:" in output,
                                 "ERROR: cannot evaluate: {}{} is ambiguous: the ids of more than one "
                                 "commit (or tag of a commit) in this repository start with {}, so it "
                                 "names no single commit".format(prefix, suffix, prefix) in output,
                                 "does not resolve" in output))
        check("ci/rev-ambiguous-suffixed-id-refused", suffixed, [(2, True, False, True, False)] * 4)

        # A short id that only objects of other types (here two blobs) start with names no commit: it
        # is refused (exit 2) with that cause, and no advice to give a longer id.
        blob_prefix, blobs = fixture.prefix_pair(("blob", "blob"))
        no_commit = [(len(set(blobs)), all(oid.startswith(blob_prefix) for oid in blobs))]
        for rev, extra in ((blob_prefix, ()), (None, ("--match-tree", "--head", blob_prefix)),
                           (blob_prefix + "~0", ())):
            rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=rev,
                                                extra_args=extra, tree=tree_listing([], {}))
            no_commit.append((rc, fixture.gh_argv == [], "COMMIT:" in output,
                              "ERROR: cannot evaluate: {} does not resolve to a commit in this "
                              "repository: no commit id starts with {}, only the ids of objects of "
                              "other types.".format(rev or blob_prefix, blob_prefix) in output,
                              "ambiguous: the ids" in output, "longer" in output))
        check("ci/rev-prefix-of-no-commit-refused", no_commit,
              [(2, True)] + [(2, True, False, True, False, False)] * 3)

        # A short id that one commit and one blob start with reads as that commit (git asks for a
        # commit), positionally and through --head, bare and with a suffix.
        mixed_prefix, mixed = fixture.prefix_pair(("commit", "blob"))
        mixed_reads = [(mixed[0] != mixed[1], all(oid.startswith(mixed_prefix) for oid in mixed))]
        for rev, extra in ((None, ("--match-tree", "--head", mixed_prefix)),
                           (None, ("--match-tree", "--head", mixed_prefix + "~0"))):
            rc, output, _calls = fixture.invoke([], rev=rev, extra_args=extra, tree=tree_listing([], {}))
            mixed_reads.append((rc, output.splitlines()[:1]))
        rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=mixed_prefix)
        mixed_reads.append((output.splitlines()[:1],
                            fixture.gh_reads("actions/runs?head_sha={}&".format(mixed[0])) >= 1))
        check("ci/rev-commit-and-blob-prefix-reads-commit", mixed_reads,
              [(True, True), (1, ["COMMIT: " + mixed[0]]), (1, ["COMMIT: " + mixed[0]]),
               (["COMMIT: " + mixed[0]], True)])

        # A hex rev that is also a branch name names the branch's commit, not the commit whose id it
        # starts (git's own rule); the COMMIT: line shows which.
        hidden = written[0]
        branch = hidden[:8]
        subprocess.run([GIT, "-C", str(fixture.repo)] + NO_AUTO_MAINTENANCE + ["branch", branch, head_sha],
                       check=True, capture_output=True, timeout=30, env=fixture.base_env)
        try:
            rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=branch)
        finally:
            subprocess.run([GIT, "-C", str(fixture.repo)] + NO_AUTO_MAINTENANCE + ["branch", "-D", branch],
                           check=True, capture_output=True, timeout=30, env=fixture.base_env)
        check("ci/rev-hex-branch-names-branch-commit",
              (hidden != head_sha, rc, output.splitlines()[:1]), (True, 0, ["COMMIT: " + head_sha]))

        # The COMMIT: line is the first output line under --wait too, and it is printed before a
        # refusal that comes after the resolution (here no origin remote, exit 2).
        commit_first = []
        rc, output, calls = fixture.invoke([[page([success_a, success_b])]] * 6, wait=True,
                                           rev=head_sha[:8])
        commit_first.append((rc, output.splitlines()[:1]))
        rc, output, calls = fixture.invoke([[page([success_a, success_b])]], rev=head_sha[:8],
                                           git_remote=("", 2))
        commit_first.append((rc, output.splitlines()[:1], calls,
                             "ERROR: cannot evaluate: this checkout has no origin remote" in output))
        check("ci/rev-commit-line-first-under-wait-and-later-refusal", commit_first,
              [(0, ["COMMIT: " + head_sha]), (2, ["COMMIT: " + head_sha], 0, True)])

        def fixture_git(*args):
            return subprocess.run([GIT, "-C", str(fixture.repo)] + NO_AUTO_MAINTENANCE + list(args),
                                  check=True, capture_output=True, text=True, timeout=30,
                                  env=fixture.base_env).stdout.strip()

        def refusal_text(output):
            # The script's own refusal lines only: git's error and hint lines on stderr say "ambiguous"
            # in their own words.
            return "\n".join(line for line in output.splitlines()
                             if line.startswith("ERROR: cannot evaluate: "))

        # A hex rev as long as a full id is read as that object id even when a branch has that name
        # (git ignores such a ref when given a full id): the commit itself is read, and an absent full id
        # with a same-named branch is refused as not resolving, never through the branch.
        absent_full = "f" * 39 + ("0" if head_sha[-1] != "0" else "1")
        full_named = []
        for name in (written[1], absent_full):
            fixture_git("branch", name, head_sha)
        try:
            rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=written[1])
            full_named.append((output.splitlines()[:1],
                               fixture.gh_reads("actions/runs?head_sha={}&".format(written[1])) >= 1))
            rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=absent_full)
            full_named.append((rc, "COMMIT:" in output,
                               "ERROR: cannot evaluate: {} does not resolve to a commit in this "
                               "repository.".format(absent_full) in output, "the ref" in output))
        finally:
            for name in (written[1], absent_full):
                fixture_git("branch", "-D", name)
        check("ci/rev-full-hex-id-reads-object-not-branch", (written[1] != head_sha, full_named),
              (True, [(["COMMIT: " + written[1]], True), (2, False, True, False)]))

        # A short hex rev that git reads as a tag ref pointing at a blob is refused (exit 2) with a
        # cause naming that ref, not an id-prefix cause, both where commits share the prefix and where
        # only blobs do; with a suffix the cause says the rev does not lead from the ref to a commit.
        ref_blob = subprocess.run([GIT, "-C", str(fixture.repo)] + NO_AUTO_MAINTENANCE
                                  + ["hash-object", "-w", "--stdin"], input="tag ref target\n",
                                  check=True, capture_output=True, text=True, timeout=30,
                                  env=fixture.base_env).stdout.strip()
        hex_refs = []
        for ref_prefix in (prefix, blob_prefix):
            fixture_git("update-ref", "refs/tags/" + ref_prefix, ref_blob)
            try:
                for rev, extra, shown in ((ref_prefix, (), ref_prefix),
                                          (None, ("--match-tree", "--head", ref_prefix), ref_prefix),
                                          (ref_prefix + "~0", (), ref_prefix + "~0")):
                    rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=rev,
                                                        extra_args=extra, tree=tree_listing([], {}))
                    tail = ("which does not lead to a commit." if shown == ref_prefix else
                            "from which {} does not lead to a commit.".format(shown))
                    hex_refs.append((rc, fixture.gh_argv == [], "COMMIT:" in output,
                                     "ERROR: cannot evaluate: {} does not resolve to a commit in this "
                                     "repository: git reads {} as the ref refs/tags/{}, {}".format(
                                         shown, ref_prefix, ref_prefix, tail) in output,
                                     "ambiguous" in refusal_text(output),
                                     "no commit id starts with" in refusal_text(output)))
            finally:
                fixture_git("update-ref", "-d", "refs/tags/" + ref_prefix)
        check("ci/rev-hex-ref-to-non-commit-names-ref", hex_refs, [(2, True, False, True, False, False)] * 6)

        # A short id that several objects start with, all leading to one commit (two annotated tags of
        # HEAD; a commit and its own tag), is refused (exit 2), as git refuses it, with a cause saying
        # several objects start with it, each that commit or a tag of it, and advising the full commit
        # id; never that it names no single commit.
        for check_id, (shared, commit) in (
                ("ci/rev-tags-of-one-commit-prefix-refused",
                 (fixture.prefix_pair(("tag", "tag"))[0], head_sha)),
                ("ci/rev-commit-and-own-tag-prefix-refused", fixture.commit_and_own_tag()[:2])):
            same_commit = []
            for rev, extra in ((shared, ()), (None, ("--match-tree", "--head", shared)),
                               (shared + "~0", ())):
                rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=rev,
                                                    extra_args=extra, tree=tree_listing([], {}))
                same_commit.append((rc, fixture.gh_argv == [], "COMMIT:" in output,
                                    "ERROR: cannot evaluate: {} is ambiguous: the ids of more than one "
                                    "object in this repository start with {}, each of them the commit {} "
                                    "or a tag that peels to it".format(rev or shared, shared, commit)
                                    in output, "give the full commit id." in output,
                                    "names no single commit" in output))
            check(check_id, same_commit, [(2, True, False, True, True, False)] * 3)

        # When git cannot read the objects a refused short id's prefix starts (here the loose files of
        # the two commits sharing a prefix hold garbage), the refusal (exit 2) says the cause is not
        # known, never that no commit id starts with it, nor that it is ambiguous.
        def unreadable_reads():
            reads = []
            for rev, extra in ((prefix, ()), (None, ("--match-tree", "--head", prefix)), (prefix + "~0", ())):
                rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=rev,
                                                    extra_args=extra, tree=tree_listing([], {}))
                reads.append((rc, fixture.gh_argv == [], "COMMIT:" in output,
                              "ERROR: cannot evaluate: {} does not resolve to a commit in this repository: "
                              "git could not read every object whose id starts with {}, so the cause is "
                              "not known.".format(rev or prefix, prefix) in output,
                              "no commit id starts with" in refusal_text(output),
                              "ambiguous" in refusal_text(output)))
            return reads
        loose = [fixture.repo / ".git" / "objects" / oid[:2] / oid[2:] for oid in written]
        saved = [(path.read_bytes(), path.stat().st_mode) for path in loose]
        try:
            for path in loose:
                path.chmod(0o644)
                path.write_bytes(b"not a zlib stream\n")
            corrupt = unreadable_reads()
        finally:
            for path, (content, mode) in zip(loose, saved):
                path.chmod(0o644)
                path.write_bytes(content)
                path.chmod(mode)
        check("ci/rev-unreadable-objects-cause-not-misstated", corrupt,
              [(2, True, False, True, False, False)] * 3)

        # The same with the two loose files at mode 000. A user that can still read a mode-000 file (root)
        # cannot make them unreadable, so there the case is not evaluated: it is recorded as a harness
        # error, which the run counts as not passed (exit 2), never as a pass.
        denied = None
        try:
            for path in loose:
                path.chmod(0)
            if not any(os.access(path, os.R_OK) for path in loose):
                denied = unreadable_reads()
        finally:
            for path, (_content, mode) in zip(loose, saved):
                path.chmod(mode)
        if denied is None:
            harness_error("ci/rev-mode-000-objects-cause-not-misstated", "this user can read mode-000 files")
        else:
            check("ci/rev-mode-000-objects-cause-not-misstated", denied,
                  [(2, True, False, True, False, False)] * 3)

        # A commit in a pack and a loose blob share a prefix no other object has, and the commit's loose
        # file is gone. With the pack index readable the prefix reads as the commit (its COMMIT: line;
        # the later CI read is not this case's subject). With garbage in the
        # index git reports the bad index on stderr while still listing only the blob, so the refusal
        # (exit 2) says the cause is not known, never that no commit id starts with the prefix. With the
        # index at mode 000 git skips the pack without reporting anything, which nothing in the script can
        # tell, so only the refusal is pinned there (exit 2, no gh call, no COMMIT: line), not its cause;
        # a user that can read a mode-000 file (root) cannot exercise that, so it is not evaluated there.
        pack_prefix, (pack_commit, _pack_blob) = fixture.prefix_pair(("commit", "blob"))
        pack_dir = fixture.repo / ".git" / "objects" / "pack"
        pack_name = subprocess.run([GIT, "-C", str(fixture.repo)] + NO_AUTO_MAINTENANCE
                                   + ["pack-objects", str(pack_dir / "pack")], input=pack_commit + "\n",
                                   check=True, capture_output=True, text=True, timeout=30,
                                   env=fixture.base_env).stdout.strip()
        pack_index = pack_dir / "pack-{}.idx".format(pack_name)
        commit_file = fixture.repo / ".git" / "objects" / pack_commit[:2] / pack_commit[2:]
        commit_saved = (commit_file.read_bytes(), commit_file.stat().st_mode)
        index_saved = (pack_index.read_bytes(), pack_index.stat().st_mode)
        packed = []
        index_hidden = None
        try:
            commit_file.unlink()

            def packed_read(rev, extra):
                rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=rev,
                                                    extra_args=extra, tree=tree_listing([], {}))
                return rc, output
            for rev, extra in ((pack_prefix, ()), (None, ("--match-tree", "--head", pack_prefix))):
                rc, output = packed_read(rev, extra)
                packed.append(output.splitlines()[:1])
            pack_index.chmod(0o644)
            pack_index.write_bytes(b"not a pack index\n")
            for rev, extra in ((pack_prefix, ()), (None, ("--match-tree", "--head", pack_prefix)),
                               (pack_prefix + "~0", ())):
                rc, output = packed_read(rev, extra)
                packed.append((rc, fixture.gh_argv == [], "COMMIT:" in output,
                               "ERROR: cannot evaluate: {} does not resolve to a commit in this repository: "
                               "git could not read every object whose id starts with {}, so the cause is "
                               "not known.".format(rev or pack_prefix, pack_prefix) in output,
                               "no commit id starts with" in refusal_text(output)))
            pack_index.write_bytes(index_saved[0])
            pack_index.chmod(0)
            if not os.access(pack_index, os.R_OK):
                index_hidden = []
                for rev, extra in ((pack_prefix, ()), (None, ("--match-tree", "--head", pack_prefix)),
                                   (pack_prefix + "~0", ())):
                    rc, output = packed_read(rev, extra)
                    index_hidden.append((rc, fixture.gh_argv == [], "COMMIT:" in output,
                                         "ERROR: cannot evaluate: {} does not resolve to a commit in this "
                                         "repository".format(rev or pack_prefix) in output))
        finally:
            pack_index.chmod(0o644)
            pack_index.write_bytes(index_saved[0])
            pack_index.chmod(index_saved[1])
            for leftover in pack_dir.glob("pack-{}.*".format(pack_name)):
                leftover.chmod(0o644)
                leftover.unlink()
            commit_file.parent.mkdir(exist_ok=True)
            commit_file.write_bytes(commit_saved[0])
            commit_file.chmod(commit_saved[1])
        check("ci/rev-corrupt-pack-index-cause-not-misstated", packed,
              [["COMMIT: " + pack_commit]] * 2 + [(2, True, False, True, False)] * 3)
        if index_hidden is None:
            harness_error("ci/rev-unreadable-pack-index-refused", "this user can read mode-000 files")
        else:
            check("ci/rev-unreadable-pack-index-refused", index_hidden, [(2, True, False, True)] * 3)

        # A tag and a branch of the same hex name (the tag at a blob, the branch at HEAD): git's ref
        # lookup names neither ref for the name, so the refusal (exit 2) is still made but its cause names
        # no ref.
        fixture_git("update-ref", "refs/tags/" + blob_prefix, ref_blob)
        fixture_git("update-ref", "refs/heads/" + blob_prefix, head_sha)
        two_refs = []
        try:
            for rev, extra in ((blob_prefix, ()), (None, ("--match-tree", "--head", blob_prefix))):
                rc, output, _calls = fixture.invoke([[page([success_a, success_b])]], rev=rev,
                                                    extra_args=extra, tree=tree_listing([], {}))
                two_refs.append((rc, fixture.gh_argv == [], "COMMIT:" in output,
                                 "ERROR: cannot evaluate: {} ".format(blob_prefix) in refusal_text(output),
                                 "the ref" in refusal_text(output)))
        finally:
            fixture_git("update-ref", "-d", "refs/heads/" + blob_prefix)
            fixture_git("update-ref", "-d", "refs/tags/" + blob_prefix)
        check("ci/rev-tag-and-branch-same-hex-name-cause-names-no-ref", two_refs,
              [(2, True, False, True, False)] * 2)

        if program is None:
            harness_error("ci/jq-step-direct-cases", "no jq program was extracted")
        else:
            try:
                steps = (
                    run_jq(program, page([success_a]), head_sha, mode="step"),
                    run_jq(program, page(other_commits, 300), head_sha, mode="step"),
                    run_jq(program, page(old_commits, 300), head_sha, mode="step"),
                    run_jq(program, page([dict(other, head_sha="")]), head_sha, mode="step"),
                    run_jq(program, [page([success_a])], head_sha,
                           [page(other_commits, 100)] * (MAX_PAGES + 1)),
                    run_jq(program, [page([success_a])], head_sha,
                           [page([success_a, dict(other, head_sha="")])]),
                    run_jq(program, [page([success_a])], head_sha,
                           [page(other_commits[:50], 150), page(old_commits, 150)]),
                    run_jq(program, page([dict(other, created_at="2026-02-31T00:00:00Z")]), head_sha,
                           mode="step"),
                )
                step_result = (
                    (steps[0].returncode, steps[0].stdout.split("\n")[0]),
                    (steps[1].returncode, steps[1].stdout.split("\n")[0]),
                    (steps[2].returncode, steps[2].stdout.split("\n")[0]),
                    steps[3].returncode != 0 and "malformed workflow run record" in steps[3].stderr,
                    steps[4].returncode != 0 and "not bounded within the page limit" in steps[4].stderr,
                    steps[5].returncode != 0 and "malformed workflow run record" in steps[5].stderr,
                    steps[6].returncode != 0
                    and "incomplete unfiltered workflow-runs listing" in steps[6].stderr,
                    steps[7].returncode != 0 and "malformed workflow run record" in steps[7].stderr,
                )
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                step_result = "jq-step setup failed: " + _safe_text(str, exc)
            check("ci/jq-step-direct-cases", step_result,
                  ((0, "stop"), (0, "more"), (0, "stop"), True, True, True, True, True))

        # FIX-CISTATUS-R1: the repository read is the one this checkout's origin remote names, never a
        # built-in name. The parent of this fix read a fixed repository whatever the origin was, so a copied,
        # forked, or adopter checkout reported another repository's runs as its own. Each case serves (gh
        # answers for) the repository a wrong rule would read, so only the right rule passes: a derived case
        # serves the origin's repository and must read only it; a refused case serves the repository the
        # refused input names and must exit 2 before running gh at all.
        adopter = "adopter-org/adopter-repo"
        green = [[page([success_a])]]
        derived = []
        for url, override in (("https://github.com/adopter-org/adopter-repo", None),
                              ("https://github.com/adopter-org/adopter-repo.git", None),
                              ("https://github.com/adopter-org/adopter-repo.git", adopter)):
            fixture.set_remote("origin", url)
            rc, _output, _calls = fixture.invoke(green, override=override, served=adopter)
            derived.append((rc, fixture.reads_only(adopter)))
        check("ci/repo-derived-https", derived, [(0, True)] * 3)

        derived = []
        for url in ("git@github.com:adopter-org/adopter-repo.git", "git@github.com:adopter-org/adopter-repo",
                    "ssh://git@github.com/adopter-org/adopter-repo.git",
                    "ssh://git@github.com/adopter-org/adopter-repo"):
            fixture.set_remote("origin", url)
            rc, _output, _calls = fixture.invoke(green, override=None, served=adopter)
            derived.append((rc, fixture.reads_only(adopter)))
        check("ci/repo-derived-ssh", derived, [(0, True)] * 4)

        # CI_STATUS_REPO only confirms the derived name, compared exactly: another repository, the same
        # name in another case, and the name with .git are each refused, although gh would answer for it.
        fixture.set_remote("origin", "https://github.com/adopter-org/adopter-repo.git")
        refused = []
        for override in ("upstream-org/upstream-repo", "Adopter-Org/adopter-repo", adopter + ".git"):
            rc, output, _calls = fixture.invoke(green, override=override, served=override)
            refused.append((rc, fixture.gh_argv,
                            "refusing to read another repository's CI runs" in output))
        check("ci/repo-override-mismatch-refused", refused, [(2, [], True)] * 3)

        # No origin remote: refused with and without CI_STATUS_REPO (which is never a fallback), and when
        # another remote names a readable repository.
        absent = []
        fixture.set_remote("origin")
        for override in (None, FIXTURE_REPO):
            rc, output, _calls = fixture.invoke(green, override=override)
            absent.append((rc, fixture.gh_argv, "has no origin remote" in output))
        fixture.set_remote("upstream", FIXTURE_ORIGIN)
        rc, output, _calls = fixture.invoke(green, override=None)
        absent.append((rc, fixture.gh_argv, "has no origin remote" in output))
        fixture.set_remote("upstream")
        check("ci/repo-absent-remote-refused", absent, [(2, [], True)] * 3)

        # Each URL below breaks a rule of the strict parse (host, scheme, user name or credentials, port, path
        # shape, or a name's characters), most of them while otherwise matching an accepted form, and must be
        # refused. The name length rules are pinned by ci/repo-name-length-bounds below.
        malformed = []
        for url in ("https://github.com/adopter-org",
                    "https://github.com/adopter-org/adopter-repo/extra",
                    "https://github.com/adopter-org/adopter-repo/",
                    "https://github.com/adopter-org/.git",
                    "https://github.com/adopter-org/..",
                    "https://github.com/-adopter/adopter-repo",
                    "https://github.com/adopter-org/adopter repo",
                    "https://github.example/adopter-org/adopter-repo",
                    "https://github.com.example/adopter-org/adopter-repo",
                    "http://github.com/adopter-org/adopter-repo",
                    "https://user:secret@github.com/adopter-org/adopter-repo",
                    "https://github.com:443/adopter-org/adopter-repo",
                    "ssh://git@github.com:22/adopter-org/adopter-repo",
                    "git@github.example:adopter-org/adopter-repo",
                    "github.com/adopter-org/adopter-repo",
                    "/srv/git/adopter-org/adopter-repo.git"):
            fixture.set_remote("origin", url)
            rc, output, _calls = fixture.invoke(green, override=None, served=adopter)
            malformed.append((url, rc, fixture.gh_argv, "origin remote URL is not one of" in output,
                              "secret" in output))
        check("ci/repo-malformed-url-refused", malformed,
              [(url, 2, [], True, False) for url, *_rest in malformed])

        # An origin with two URLs names no single repository, whichever of them gh would answer for.
        fixture.set_remote("origin", "https://github.com/adopter-org/adopter-repo.git",
                           "git@github.com:upstream-org/upstream-repo.git")
        ambiguous = []
        for served in (adopter, "upstream-org/upstream-repo"):
            rc, output, _calls = fixture.invoke(green, override=None, served=served)
            ambiguous.append((rc, fixture.gh_argv, "has more than one URL" in output))
        check("ci/repo-ambiguous-remote-refused", ambiguous, [(2, [], True)] * 2)

        # FIX-515-R2: git ends each URL it prints with a line feed, and command substitution strips every
        # trailing one, so a URL that itself ends in a line feed, or a valid URL followed by a newline-only
        # URL, read as one valid URL. Read byte for byte, both are refused before gh runs, although gh would
        # answer for the repository they name.
        line_break = []
        for urls in (("https://github.com/adopter-org/adopter-repo.git\n",),
                     ("https://github.com/adopter-org/adopter-repo.git", "\n")):
            fixture.set_remote("origin", *urls)
            rc, output, _calls = fixture.invoke(green, override=None, served=adopter)
            line_break.append((rc, fixture.gh_argv, "has more than one URL" in output))
        check("ci/repo-origin-line-break-refused", line_break, [(2, [], True)] * 2)

        # A failing git remote get-url (an exit other than 0 or 2) is cannot-evaluate, whatever it printed:
        # real git exits 128 on a url key with no value, and the fixture git prints a valid URL, then exits 1.
        unreadable = []
        config = fixture.repo / ".git" / "config"
        saved_config = config.read_text(encoding="utf-8")
        fixture.set_remote("origin")
        config.write_text(config.read_text(encoding="utf-8") + '[remote "origin"]\n\turl\n', encoding="utf-8")
        rc, output, _calls = fixture.invoke(green, override=None, served=adopter)
        config.write_text(saved_config, encoding="utf-8")
        unreadable.append((rc, fixture.gh_argv, "git could not read the origin remote URL" in output))
        printed = "https://github.com/adopter-org/adopter-repo.git\n"
        rc, output, _calls = fixture.invoke(green, override=None, served=adopter, git_remote=(printed, 1))
        unreadable.append((rc, fixture.gh_argv, "git remote get-url exited 1)" in output))
        check("ci/repo-origin-unreadable-refused", unreadable, [(2, [], True)] * 2)

        # An origin read that succeeds with no URL (no output, or one empty line, which real git does not
        # produce) is the no-origin refusal, never a parse of the empty string.
        empty = []
        for stdout in ("", "\n"):
            rc, output, _calls = fixture.invoke(green, override=None, git_remote=(stdout, 0))
            empty.append((rc, fixture.gh_argv,
                          "has no origin remote, or its origin remote has no URL" in output))
        check("ci/repo-origin-empty-refused", empty, [(2, [], True)] * 2)

        # The name length bounds: the longest owner (39) and repository name (100) are read, and one character
        # more is refused before gh runs, although gh would answer for it.
        bounds = []
        for owner, name in (("a" * 39, "adopter-repo"), ("adopter-org", "r" * 100),
                            ("a" * 40, "adopter-repo"), ("adopter-org", "r" * 101)):
            fixture.set_remote("origin", "https://github.com/{}/{}.git".format(owner, name))
            rc, output, _calls = fixture.invoke(green, override=None, served=owner + "/" + name)
            bounds.append((rc, fixture.reads_only(owner + "/" + name), fixture.gh_argv == [],
                           "origin remote URL is not one of" in output))
        check("ci/repo-name-length-bounds", bounds,
              [(0, True, False, False)] * 2 + [(2, False, True, True)] * 2)

        # The CI_STATUS_REPO refusal names only the derived repository and never echoes the override, which is
        # unvalidated: neither a credential-bearing value nor one whose line break would forge a diagnostic
        # line appears in the output, although gh would answer for the derived repository.
        fixture.set_remote("origin", "https://github.com/adopter-org/adopter-repo.git")
        not_echoed = []
        for override in ("https://user:secret@github.com/" + adopter,
                         adopter + "\nFORGED: diagnostic line", "upstream-org/upstream-repo"):
            rc, output, _calls = fixture.invoke(green, override=override, served=adopter)
            not_echoed.append((rc, fixture.gh_argv, "does not equal adopter-org/adopter-repo," in output,
                               override in output, "secret" in output, "FORGED" in output))
        check("ci/repo-override-mismatch-not-echoed", not_echoed, [(2, [], True, False, False, False)] * 3)
        fixture.set_remote("origin", FIXTURE_ORIGIN)

        # THE PULL-REQUEST PROBE: under --wait, a head with no open pull request, whose associated pull
        # requests show none with this head merged into the base, is refused (exit 1, no runs read) at
        # the last of the probe's 12 reads, naming the cause, however green its runs read: no open pull
        # request at all, or only one whose head is another commit. The refusal claims only what the
        # associated pull requests showed, and only that no new pull_request run will start while that
        # holds, never that an earlier run cannot finish.
        green_polls = [[page([success_a])]]
        no_pr = []
        for probes in ([probe_read()], [probe_read(pull(2, "e" * 40))]):
            rc, output, calls = fixture.invoke(green_polls, wait=True, probes=probes)
            no_pr.append((rc, calls, fixture.probe_reads,
                          "no open pull request has {} as its head now, and the pull requests associated "
                          "with {} show none with this head merged into main".format(head_sha, head_sha)
                          in output,
                          "no new pull_request run will start for it while that holds; a run that "
                          "started earlier may still finish" in output))
        check("ci/wait-pr-probe-no-open-pull-request", no_pr, [(1, 0, 12, True, True)] * 2)

        # The base is the --require-base value, else main: an open pull request at this head into dev is
        # refused by name under a plain --wait, waited on under --require-base dev, and a sibling at the
        # same head into main is enough under a plain --wait.
        into_dev = pull(7, head_sha, base="dev")
        dev_quality = workflow_run(921, "completed", "success", "Quality", head_sha,
                                   event="pull_request", pull_requests=[{"base": {"ref": "dev"}}],
                                   path=quality_path)
        based = []
        rc, output, calls = fixture.invoke(green_polls, wait=True, probes=[probe_read(into_dev)])
        based.append((rc, calls, "no open pull request for {} targets main now (#7 into dev), and the "
                      "pull requests associated with {} show none with this head merged into main, so "
                      "no new pull_request run into main will start for it while that holds; a run that "
                      "started earlier may still finish".format(head_sha, head_sha) in output))
        rc, output, calls = fixture.invoke([[page([dev_quality])]], wait=True,
                                           probes=[probe_read(into_dev)],
                                           extra_args=("--require-base", "dev"))
        based.append((rc, calls, "refusing to wait" in output))
        rc, output, calls = fixture.invoke(green_polls, wait=True,
                                           probes=[probe_read(into_dev, pull(8, head_sha))])
        based.append((rc, calls, "refusing to wait" in output))
        check("ci/wait-pr-probe-base-not-main", based, [(1, 0, True), (0, 5, False), (0, 5, False)])

        # A pull request GitHub reports CONFLICTING is refused at once when the associated pull requests,
        # read on the same probe read, show no merge into main at this head (here they hold none at all),
        # before the first poll and mid-wait alike: the probe runs before every poll, and here the head
        # turns CONFLICTING after the first poll, as it does when another pull request merges. One
        # MERGEABLE pull request into main at this head is enough beside a CONFLICTING sibling.
        conflicted = pull(9, head_sha, mergeable=False)
        conflicts = []
        for polls, probes, timeout in (
                (green_polls, [probe_read(conflicted)], "900"),
                ([[page([pending_b])]], [probe_read(pull(9, head_sha)), probe_read(conflicted)], "60")):
            rc, output, calls = fixture.invoke(polls, wait=True, timeout=timeout, probes=probes)
            conflicts.append((rc, calls, fixture.probe_reads,
                              "pull request #9 CONFLICTING with main now, and the pull requests "
                              "associated with {} show none with this head merged into main, so no new "
                              "pull_request run will start for it while that holds; a run that started "
                              "earlier may still finish".format(head_sha) in output))
        rc, output, calls = fixture.invoke(green_polls, wait=True,
                                           probes=[probe_read(conflicted, pull(10, head_sha))])
        conflicts.append((rc, calls, fixture.probe_reads, "CONFLICTING" in output))
        check("ci/wait-pr-probe-conflicting", conflicts,
              [(1, 0, 1, True), (1, 1, 2, True), (0, 5, 5, False)])

        # UNKNOWN is re-read 5 seconds apart, at most 12 reads per probe. MERGEABLE on the 11th read (just
        # inside the bound) or the 12th (exactly at it) waits, and the wait settles green (one more read
        # per later poll); UNKNOWN still on the 12th read is cannot-evaluate (exit 2) with no 13th read
        # and no runs read, although a 13th would have read MERGEABLE (just outside).
        undecided = probe_read(pull(11, head_sha, mergeable=None))
        bounded = []
        for unknown_reads in (10, 11, 12):
            rc, output, calls = fixture.invoke(
                green_polls, wait=True,
                probes=[undecided] * unknown_reads + [probe_read(pull(11, head_sha))])
            bounded.append((rc, calls, fixture.probe_reads,
                            "pull request #11 as UNKNOWN" in output,
                            "still after 12 reads 5s apart" in output))
        check("ci/wait-pr-probe-unknown-bound", bounded,
              [(0, 5, 15, True, False), (0, 5, 16, True, False), (2, 0, 12, True, True)])

        # A read refused as not accessible or not found in gh's own form (the listing, or one pull
        # request's own read), and a malformed listing or record, are cannot-evaluate (exit 2) at once:
        # one read, no runs read. Any other read failure is re-read within the same bound: once, then a
        # MERGEABLE read waits; at every read, exit 2 at the bound.
        listed_only = {"listing": probe_read(pull(12, head_sha))["listing"], "records": {}}
        failures = []
        for probes in ([{"error": "gh: Resource not accessible by personal access token (HTTP 403)"}],
                       [{"error": "gh: Not Found (HTTP 404)"}],
                       [listed_only],
                       [{"listing": [[{"number": "12"}]], "records": {}}],
                       [probe_read(pull(12, head_sha),
                                   records={"12": pull(12, head_sha, mergeable="yes")})],
                       [{"error": "gh: HTTP 502"}, probe_read(pull(12, head_sha))],
                       [{"error": "gh: HTTP 502"}]):
            rc, output, calls = fixture.invoke(green_polls, wait=True, probes=probes)
            failures.append((rc, calls, fixture.probe_reads, "cannot evaluate" in output))
        check("ci/wait-pr-probe-read-failure", failures,
              [(2, 0, 1, True)] * 5 + [(0, 5, 6, False), (2, 0, 12, True)])

        # A pull request that changed between the listing and its own read (here it closed) is re-read,
        # never waited on: the later reads find no open pull request at this head, and the last refuses.
        rc, output, calls = fixture.invoke(
            green_polls, wait=True,
            probes=[probe_read(pull(13, head_sha), records={"13": pull(13, head_sha, state="closed")}),
                    probe_read()])
        check("ci/wait-pr-probe-changed-between-reads",
              (rc, calls, fixture.probe_reads,
               "changed between the listing and its own read" in output,
               "no open pull request has" in output), (1, 0, 12, True, True))

        # The probe runs before every poll under --wait (one read per poll for a MERGEABLE head), and
        # never in report-once mode, which reads no pull request even when none is open.
        every = []
        rc, _output, calls = fixture.invoke(green_polls, wait=True)
        every.append((rc, calls, fixture.probe_reads))
        rc, _output, calls = fixture.invoke(green_polls, probes=[probe_read()])
        every.append((rc, calls, fixture.probe_reads,
                      any("/pulls" in arg for argv in fixture.gh_argv for arg in argv)))
        check("ci/wait-pr-probe-every-poll-not-report-once", every, [(0, 5, 5), (0, 1, 0, False)])

        # Each pull request's own read must answer with exactly one record numbered as requested,
        # checked on its own before the reads are combined: a record of another pull request (a
        # MERGEABLE #8 for the read of #7), two records in one response (a CONFLICTING #7, then a
        # MERGEABLE #8), and an array holding the record are each a malformed response naming the read,
        # cannot-evaluate (exit 2) at once: one read, no runs read.
        identities = []
        for served in ({"records": {"7": pull(8, head_sha)}},
                       {"raw_records": {"7": json.dumps(pull(7, head_sha, mergeable=False))
                                        + json.dumps(pull(8, head_sha))}},
                       {"records": {"7": [pull(7, head_sha)]}}):
            rc, output, calls = fixture.invoke(green_polls, wait=True,
                                               probes=[probe_read(pull(7, head_sha), **served)])
            identities.append((rc, calls, fixture.probe_reads,
                               "the read of pull request #7 is not exactly one well-formed record of #7"
                               in output))
        check("ci/wait-pr-probe-record-identity", identities, [(2, 0, 1, True)] * 3)

        # A response gh returned that is not valid JSON (the listing, one pull request's own read, or the
        # read of the pull requests associated with the commit) is a failed read, labelled unparsable
        # where jq fails to parse it and re-read, as the runs reads under --wait re-read one: once, then
        # a MERGEABLE read waits; at every read, cannot-evaluate (exit 2) at the bound. It is never a
        # malformed response.
        unparsable = []
        for first in ({"listing_raw": "[[{", "records": {}},
                      probe_read(pull(12, head_sha), raw_records={"12": "<html>Bad Gateway</html>"}),
                      dict(probe_read(), associated_raw="<html>Bad Gateway</html>")):
            for probes in ([first, probe_read(pull(12, head_sha))], [first]):
                rc, output, calls = fixture.invoke(green_polls, wait=True, probes=probes)
                unparsable.append((rc, calls, fixture.probe_reads, "jq: parse error" in output,
                                   "unparsable pull-request response" in output,
                                   "malformed pull-request response" in output))
        check("ci/wait-pr-probe-not-json", unparsable,
              [(0, 5, 6, True, True, False), (2, 0, 12, True, True, False)] * 3)

        # Not found is gh's own line for an HTTP 404, "gh: Not Found (HTTP 404)" or "gh: HTTP 404",
        # matched whole: cannot-evaluate (exit 2) at once, also when gh writes another line after it.
        # Any other text is a failed read, re-read once before a MERGEABLE read waits: a 502 whose
        # diagnostic names pulls/4041, "HTTP 4041", "HTTP 404" inside a 502's line, a 502 whose message
        # says Not Found, and "HTTP 404" followed by more text on its line.
        gateway = "gh: HTTP 502: Bad Gateway (https://api.github.com/repos/fixture/repository/pulls/4041)"
        statuses = []
        for probes in ([probe_read(pull(4041, head_sha), record_errors={"4041": gateway}),
                        probe_read(pull(4041, head_sha))],
                       [{"error": "gh: HTTP 4041"}, probe_read(pull(12, head_sha))],
                       [{"error": "gh: HTTP 502: upstream replied HTTP 404"}, probe_read(pull(12, head_sha))],
                       [{"error": "gh: Bad Gateway: upstream replied Not Found (HTTP 502)"},
                        probe_read(pull(12, head_sha))],
                       [{"error": "gh: HTTP 404 (https://api.github.com/repos/fixture/repository/pulls)"},
                        probe_read(pull(12, head_sha))],
                       [{"error": "gh: HTTP 404"}],
                       # Coverage of a rule the script already had before lines were matched whole (it
                       # also refused any text naming Not Found at once): this vector passes there too.
                       [{"error": "gh: Not Found (HTTP 404)\ngh: This API operation needs the \"repo\" "
                                  "scope. To request it, run:  gh auth refresh -h github.com -s repo"}]):
            rc, output, calls = fixture.invoke(green_polls, wait=True, probes=probes)
            statuses.append((rc, calls, fixture.probe_reads, "cannot evaluate" in output))
        check("ci/wait-pr-probe-not-found-status", statuses, [(0, 5, 6, False)] * 5 + [(2, 0, 1, True)] * 2)

        # gh's own lines for the other statuses no re-read changes are cannot-evaluate (exit 2) at once,
        # on the listing and on the associated read alike: 401 (bad credentials, authentication
        # required, or no message), 403 not accessible, and 403 SAML enforcement. Another 403 (a rate
        # limit), a 502 whose message says bad credentials, and a 502 line carrying the SAML form are
        # failed reads, re-read once before a MERGEABLE read waits. So is text naming "Resource not
        # accessible" that is not gh's whole 403 line: without its status, or inside a 502's line.
        saml = ("gh: Resource protected by organization SAML enforcement. You must grant your Personal "
                "Access token access to this organization. (HTTP 403)")
        permanent = []
        for probes in ([{"error": "gh: Bad credentials (HTTP 401)"}],
                       [{"error": "gh: Requires authentication (HTTP 401)"}],
                       [{"error": "gh: HTTP 401"}],
                       [{"error": saml}],
                       # Coverage of a rule the script already had before lines were matched whole (it
                       # also refused any text naming Resource not accessible at once): passes there too.
                       [{"error": "gh: Resource not accessible by integration (HTTP 403)"}],
                       [dict(probe_read(), associated_error=saml)],
                       [dict(probe_read(), associated_error="gh: Resource not accessible by personal "
                                                           "access token (HTTP 403)")],
                       # Coverage of a rule the script already had (any other 403 was re-read there
                       # too): this vector passes there too.
                       [{"error": "gh: API rate limit exceeded for user ID 1. (HTTP 403)"},
                        probe_read(pull(12, head_sha))],
                       # Coverage of a rule the script already had (a 401 message inside another line
                       # was re-read there too): this vector passes there too.
                       [{"error": "gh: Bad Gateway: upstream replied Bad credentials (HTTP 502)"},
                        probe_read(pull(12, head_sha))],
                       [dict(probe_read(), associated_error="gh: HTTP 502: " + saml),
                        probe_read(pull(12, head_sha))],
                       [dict(probe_read(), associated_error="gh: Bad credentials (HTTP 401)")],
                       [dict(probe_read(), associated_error="gh: Requires authentication (HTTP 401)")],
                       [dict(probe_read(), associated_error="gh: HTTP 401")],
                       [{"error": "gh: Resource not accessible by personal access token"},
                        probe_read(pull(12, head_sha))],
                       [{"error": "gh: HTTP 502: upstream replied Resource not accessible by integration "
                                  "(HTTP 403)"},
                        probe_read(pull(12, head_sha))]):
            rc, output, calls = fixture.invoke(green_polls, wait=True, probes=probes)
            permanent.append((rc, calls, fixture.probe_reads, "cannot evaluate" in output))
        check("ci/wait-pr-probe-permanent-forms", permanent,
              [(2, 0, 1, True)] * 7 + [(0, 5, 6, False)] * 3 + [(2, 0, 1, True)] * 3 + [(0, 5, 6, False)] * 2)

        # Combining the reads keeps only a pull request still open at this head into the base: one listed
        # into main whose own read, though MERGEABLE, shows it retargeted to dev, or at another head,
        # changed between the reads, so it is re-read, never waited on; the next read refuses (#14 into
        # dev), at once here because its read of the associated pull requests succeeds and shows no
        # merge (where that read fails at every read, the probe is cannot-evaluate, exit 2, at its 12th
        # read: see ci/wait-pr-probe-associated-read), or the last read refuses (no open pull request at
        # this head).
        kept = []
        for record, then, cause in ((pull(14, head_sha, base="dev"), pull(14, head_sha, base="dev"),
                                     "targets main now (#14 into dev)"),
                                    (pull(14, "e" * 40), pull(14, "e" * 40),
                                     "no open pull request has {} as its head now".format(head_sha))):
            rc, output, calls = fixture.invoke(
                green_polls, wait=True,
                probes=[probe_read(pull(14, head_sha), records={"14": record}), probe_read(then)])
            kept.append((rc, calls, fixture.probe_reads,
                         "changed between the listing and its own read" in output, cause in output))
        check("ci/wait-pr-probe-merge-keeps-base", kept, [(1, 0, 2, True, True), (1, 0, 12, True, True)])

        # A listing of no pages at all is malformed, cannot-evaluate (exit 2) at once, never read as no
        # open pull request; one empty page is the empty listing, refused as no open pull request at
        # the last read.
        empty = []
        for listing in ([], [[]]):
            rc, output, calls = fixture.invoke(green_polls, wait=True,
                                               probes=[{"listing": listing, "records": {}}])
            empty.append((rc, calls, fixture.probe_reads, "malformed pull-request listing" in output))
        check("ci/wait-pr-probe-empty-page-list", empty, [(2, 0, 1, True), (1, 0, 12, False)])

        # Re-reads are 5 seconds apart: two UNKNOWN reads, then a MERGEABLE one, sleep 5 seconds twice
        # before the first poll; the 15-second poll sleeps then follow until the wait settles green.
        rc, _output, calls = fixture.invoke(green_polls, wait=True,
                                            probes=[undecided, undecided, probe_read(pull(11, head_sha))])
        check("ci/wait-pr-probe-retry-spacing", (rc, calls, fixture.probe_reads, fixture.sleeps),
              (0, 5, 7, [5, 5, 15, 15, 15, 15]))

        # One listed record per clause of the record check, each otherwise an open pull request at this
        # head into main (not an object; number not a number, 0, -1, or 15.5; state not a string; head
        # not an object; head SHA not a string; base not an object; base branch not a string, or
        # empty), and one single read per clause of the .mergeable check (absent, or the string "true"):
        # each is refused by the jq program's own check, cannot-evaluate (exit 2) at once. A single read
        # is refused by its own check, naming the read, before the combined reads' check could.
        well_formed = {"number": 15, "state": "open", "head": {"sha": head_sha}, "base": {"ref": "main"}}
        clauses = []
        for item in ("#15", dict(well_formed, number="15"), dict(well_formed, number=0),
                     dict(well_formed, number=-1), dict(well_formed, number=15.5),
                     dict(well_formed, state=1), dict(well_formed, head=head_sha),
                     dict(well_formed, head={"sha": 15}), dict(well_formed, base="main"),
                     dict(well_formed, base={"ref": 15}), dict(well_formed, base={"ref": ""})):
            rc, output, calls = fixture.invoke(green_polls, wait=True,
                                               probes=[{"listing": [[item]], "records": {}}])
            clauses.append((rc, calls, fixture.probe_reads, "malformed pull-request listing" in output))
        for record in (well_formed, pull(15, head_sha, mergeable="true")):
            rc, output, calls = fixture.invoke(
                green_polls, wait=True, probes=[probe_read(pull(15, head_sha), records={"15": record})])
            clauses.append((rc, calls, fixture.probe_reads,
                            "malformed pull-request response: the read of pull request #15 is not exactly "
                            "one well-formed record of #15" in output))
        check("ci/wait-pr-probe-malformed-clauses", clauses, [(2, 0, 1, True)] * 13)

        # The listing's own clauses, each reached by a response jq parses: two documents in one response
        # (a page list holding a pull request at this head, then an empty one), a page that is an object
        # holding such a pull request rather than an array of them, and a pull request numbered 1e300,
        # which jq prints as 1E+300 and the script refuses before it builds a URL from it. Each is
        # cannot-evaluate (exit 2) at once, although the pull request it carries reads MERGEABLE.
        # Controls guarding rules the script already had before it read the associated pull requests:
        # every vector here passes there too, so this check guards those rules and does not show that
        # change.
        listed_at_head = {key: value for key, value in pull(24, head_sha).items() if key != "mergeable"}
        listing_malformed = "malformed pull-request response: the open pull-request listing"
        shapes = []
        for probe, marker in (
                (dict(probe_read(pull(24, head_sha)),
                      listing_raw=json.dumps([[listed_at_head]]) + json.dumps([[]])), listing_malformed),
                (dict(probe_read(pull(24, head_sha)), listing=[{"24": listed_at_head}]), listing_malformed),
                ({"listing": [[dict(listed_at_head, number=1e300)]], "records": {}},
                 "unexpected pull-request probe output")):
            rc, output, calls = fixture.invoke(green_polls, wait=True, probes=[probe])
            shapes.append((rc, calls, fixture.probe_reads, marker in output))
        check("ci/wait-pr-probe-listing-shape", shapes, [(2, 0, 1, True)] * 3)

        # No open pull request at this head is re-read like UNKNOWN, 5 seconds apart, at most 12 reads
        # per probe, because a listing read just after a push can still show the pull request's old
        # head: the head appearing on the 3rd read waits and settles green, and so does it appearing on
        # the 11th (just inside the bound) or the 12th (exactly at it); still absent at the 12th is
        # refused (exit 1) with no 13th read, although a 13th would have read MERGEABLE (just outside).
        old_head = probe_read(pull(23, "e" * 40))
        appeared = probe_read(pull(23, head_sha))
        reread = []
        for absent_reads in (2, 10, 11, 12):
            rc, output, calls = fixture.invoke(green_polls, wait=True,
                                               probes=[old_head] * absent_reads + [appeared])
            reread.append((rc, calls, fixture.probe_reads, fixture.sleeps, "refusing to wait" in output))
        check("ci/wait-pr-probe-none-reread", reread,
              [(0, 5, 7, [5] * 2 + [15] * 4, False), (0, 5, 15, [5] * 10 + [15] * 4, False),
               (0, 5, 16, [5] * 11 + [15] * 4, False), (1, 0, 12, [5] * 11, True)])

        # A pull request merged into the base with this head, read when no open pull request at this
        # head into the base reads MERGEABLE, is not refused: the probe says so and stops, and the runs
        # decide as for any other wait. MERGEABLE on three probes, then merged on the fourth (as
        # auto-merge can do once the checks pass, within the settle window): the wait settles green on
        # the runs, with no fifth probe. Merged after one green poll, then a failed run: exit 1 on the
        # run. Merged at the first probe, with no run ever registered: TIMEOUT (exit 1). The merge is
        # never a pass. An open pull request at this head into dev only, beside the merge into main, is
        # no refusal either: the wait settles green on the runs. The commit's associated pull requests
        # are read by this commit's SHA, once: never on a read that finds a MERGEABLE pull request.
        merged_read = probe_read(associated=[closed_pull(21, head_sha)])
        mergeable_read = probe_read(pull(21, head_sha))
        associated_argv = ["api", "repos/{}/commits/{}/pulls?per_page=100".format(FIXTURE_REPO, head_sha),
                           "--paginate", "--slurp"]
        merged = []
        for polls, probes, timeout in ((green_polls, [mergeable_read] * 3 + [merged_read], "900"),
                                       ([[page([success_a])], [page([failed_b])]],
                                        [mergeable_read, merged_read], "900"),
                                       ([[page([])]], [merged_read], "60"),
                                       (green_polls, [probe_read(pull(26, head_sha, base="dev"),
                                                                 associated=[closed_pull(21, head_sha)])],
                                        "900")):
            rc, output, calls = fixture.invoke(polls, wait=True, timeout=timeout, probes=probes)
            merged.append((rc, calls, fixture.probe_reads,
                           "the pull requests associated with {} show pull request #21 with this head "
                           "merged into main".format(head_sha) in output,
                           "refusing to wait" in output,
                           sum(argv == associated_argv for argv in fixture.gh_argv)))
        check("ci/wait-pr-probe-merged-into-base", merged,
              [(0, 5, 4, True, False, 1), (1, 2, 2, True, False, 1), (1, 5, 1, True, False, 1),
               (0, 5, 1, True, False, 1)])

        # A pull request at this head closed without a merge, one merged into another base (dev, under a
        # plain --wait), one merged into main whose head was another commit (this commit an earlier one
        # of it), and a record still open although it carries a merge time each keep the refusal:
        # MERGEABLE on three probes, then that on every read of the fourth probe, refused (exit 1) at
        # its 12th read, with no runs read after the third poll.
        unmerged = []
        for record in (closed_pull(22, head_sha, merged=False), closed_pull(22, head_sha, base="dev"),
                       closed_pull(22, "e" * 40), dict(closed_pull(22, head_sha), state="open")):
            rc, output, calls = fixture.invoke(
                green_polls, wait=True,
                probes=[probe_read(pull(22, head_sha))] * 3 + [probe_read(associated=[record])])
            unmerged.append((rc, calls, fixture.probe_reads,
                             "no open pull request has {} as its head now, and the pull requests "
                             "associated with {} show none with this head merged into "
                             "main".format(head_sha, head_sha) in output,
                             "with this head merged into main; the pull-request probe stops" in output))
        check("ci/wait-pr-probe-closed-unmerged", unmerged, [(1, 3, 15, True, False)] * 4)

        # The associated read's records are checked like the listing's: one clause each of the merge
        # time check (absent, not a string, or empty) and of the record check (number not a number), and
        # a response of no pages at all, are each cannot-evaluate (exit 2) at once, never read as merged
        # or unmerged. A failed associated read other than a permanent form is re-read: once, then a
        # MERGEABLE read waits; at every read, with no open pull request listed, or only one into
        # another base (#7 into dev), cannot-evaluate (exit 2) at the 12th read with no runs read, never
        # the exit 1 refusal of no open pull request or of another base. That second case is a control
        # guarding a rule the script already had before the associated read also followed a
        # CONFLICTING, UNKNOWN or changed read (a listing into another base was already followed by
        # it): it passes there too, so it does not show that change.
        merged_record = closed_pull(25, head_sha)
        associated_malformed = ("malformed pull-request response: the pull requests associated with "
                                "{}".format(head_sha))
        associated_cases = []
        for probe in (probe_read(associated=[{key: value for key, value in merged_record.items()
                                              if key != "merged_at"}]),
                      probe_read(associated=[dict(merged_record, merged_at=1)]),
                      probe_read(associated=[dict(merged_record, merged_at="")]),
                      probe_read(associated=[dict(merged_record, number="25")]),
                      dict(probe_read(), associated_raw="[]")):
            rc, output, calls = fixture.invoke(green_polls, wait=True, probes=[probe])
            associated_cases.append((rc, calls, fixture.probe_reads, associated_malformed in output))
        rc, output, calls = fixture.invoke(
            green_polls, wait=True,
            probes=[dict(probe_read(), associated_error="gh: HTTP 502"), probe_read(pull(25, head_sha))])
        associated_cases.append((rc, calls, fixture.probe_reads, "cannot evaluate" in output))
        for listed in (probe_read(), probe_read(pull(7, head_sha, base="dev"))):
            rc, output, calls = fixture.invoke(
                green_polls, wait=True, probes=[dict(listed, associated_error="gh: HTTP 502")])
            associated_cases.append((rc, calls, fixture.probe_reads,
                                     "cannot evaluate: the pull-request read failed" in output))
        check("ci/wait-pr-probe-associated-read", associated_cases,
              [(2, 0, 1, True)] * 5 + [(0, 5, 6, False)] + [(2, 0, 12, True)] * 2)

        # A pull request merged into main with this head, read in the associated pull requests, lets the
        # runs decide also when the listing still holds an open pull request at this head into main that
        # does not read MERGEABLE: a listing read just after the merge that still shows the merged #27
        # open, though its own read shows it closed; a CONFLICTING sibling #28 beside the merged #21;
        # and an UNKNOWN sibling #29 beside it. Each says so, stops probing after its first read, and
        # settles green on the runs. Without that read each ends cannot-evaluate (exit 2) after 12
        # reads, or is refused (exit 1) at once.
        # Controls, where the associated read shows no merge into main at this head: #27 closed without
        # a merge, a sibling merged into dev, and one merged at another head each keep the outcome the
        # listing and own reads give (changed or UNKNOWN at every read, cannot-evaluate at the 12th; a
        # CONFLICTING #28 refused at once), reading the associated pull requests on every read; against
        # the script before this rule they differ only in the associated reads counted (and in the
        # CONFLICTING refusal's text, which now names the merge). An associated read that fails at every
        # read beside the CONFLICTING #28 is a failed read, cannot-evaluate (exit 2) at the 12th read,
        # never the refusal, which that script gave at once. A MERGEABLE #30 beside the merged #21 keeps
        # its path: the probe never reads the associated pull requests, and runs before every poll, as
        # it did there. That last vector is a control guarding an older rule: it passes against the
        # script before this rule too, so it does not show that change.
        stale = pull(27, head_sha, state="closed", mergeable=None)
        conflicted_sibling = pull(28, head_sha, mergeable=False)
        unknown_sibling = pull(29, head_sha, mergeable=None)
        merged_sibling = closed_pull(21, head_sha)
        merged_note = "with this head merged into main; the pull-request probe stops"
        shown = "the pull requests associated with {} show pull request ".format(head_sha)
        beside = []
        for probe, marker in (
                (probe_read(pull(27, head_sha), records={"27": stale},
                            associated=[closed_pull(27, head_sha)]), shown + "#27 " + merged_note),
                (probe_read(conflicted_sibling, associated=[merged_sibling]),
                 shown + "#21 " + merged_note),
                (probe_read(unknown_sibling, associated=[merged_sibling]),
                 shown + "#21 " + merged_note),
                (probe_read(pull(27, head_sha), records={"27": stale},
                            associated=[closed_pull(27, head_sha, merged=False)]),
                 "cannot evaluate: the open pull request into main for this head changed between the "
                 "listing and its own read, still after 12 reads"),
                (probe_read(conflicted_sibling, associated=[closed_pull(21, head_sha, base="dev")]),
                 "pull request #28 CONFLICTING with main now, and the pull requests associated with "
                 "{} show none with this head merged into main".format(head_sha)),
                (probe_read(unknown_sibling, associated=[closed_pull(21, "e" * 40)]),
                 "pull request #29 as UNKNOWN (not yet computed), still after 12 reads"),
                (dict(probe_read(conflicted_sibling), associated_error="gh: HTTP 502"),
                 "cannot evaluate: the pull-request read failed (raw: gh: HTTP 502), still after 12 "
                 "reads"),
                (probe_read(pull(30, head_sha), associated=[merged_sibling]), merged_note)):
            rc, output, calls = fixture.invoke(green_polls, wait=True, probes=[probe])
            beside.append((rc, calls, fixture.probe_reads,
                           sum(argv == associated_argv for argv in fixture.gh_argv), marker in output))
        check("ci/wait-pr-probe-merged-beside-candidate", beside,
              [(0, 5, 1, 1, True)] * 3
              + [(2, 0, 12, 12, True), (1, 0, 1, 1, True), (2, 0, 12, 12, True), (2, 0, 12, 12, True),
                 (0, 5, 5, 0, False)])

        # A merge time is a timestamp as GitHub writes one, YYYY-MM-DDTHH:MM:SSZ: a record closed into
        # main at this head whose .merged_at is any other string is a malformed associated record,
        # cannot-evaluate (exit 2) at once, never a merge that lets the runs decide (exit 0 on green
        # runs). Text ("not-a-timestamp", "x"), a date without a time, an offset other than Z (+00:00
        # and +02:00; GitHub's REST documentation states it writes every timestamp in UTC with Z, not
        # verified live), fractional seconds, a trailing newline, and a calendar time that does not exist
        # (February 29 of 2026, an hour of 24), each refused by the read back through fromdate and
        # todate; a year of one digit (1-01-01T00:00:00Z, which todate writes back unchanged), refused
        # by the form alone; and "not-a-timestamp" beside a CONFLICTING #28, where it would also have
        # let the runs decide. Controls, with a valid timestamp: 2026-10-15T12:00:00Z and the leap day
        # 2024-02-29T23:59:59Z each let the runs decide, and the note names only the merged pull
        # request, with no claim about others open at this head (here the CONFLICTING #28).
        merged_at_cases = []
        merged_only = ("the pull requests associated with {} show pull request #21 with this head merged "
                       "into main; the pull-request probe stops for the rest of this wait".format(head_sha))
        for merged_at, listed in (("not-a-timestamp", ()), ("x", ()), ("2026-10-15", ()),
                                  ("2026-10-15T12:00:00+00:00", ()), ("2026-10-15T14:00:00+02:00", ()),
                                  ("2026-10-15T12:00:00.000Z", ()), ("2026-10-15T12:00:00Z\n", ()),
                                  ("2026-02-29T12:00:00Z", ()), ("2026-10-15T24:00:00Z", ()),
                                  ("1-01-01T00:00:00Z", ()),
                                  ("not-a-timestamp", (pull(28, head_sha, mergeable=False),)),
                                  ("2026-10-15T12:00:00Z", ()), ("2024-02-29T23:59:59Z", ()),
                                  ("2026-10-15T12:00:00Z", (pull(28, head_sha, mergeable=False),))):
            record = dict(closed_pull(21, head_sha), merged_at=merged_at)
            rc, output, calls = fixture.invoke(
                green_polls, wait=True, probes=[probe_read(*listed, associated=[record])])
            merged_at_cases.append((rc, calls, fixture.probe_reads, associated_malformed in output,
                                    merged_only in output))
        check("ci/wait-pr-probe-merged-at-timestamp", merged_at_cases,
              [(2, 0, 1, True, False)] * 11 + [(0, 5, 1, False, True)] * 3)

        # THE TREE MATCH (--match-tree). same_sha is a commit beside HEAD with HEAD's tree; other_sha
        # has a tree that differs from HEAD's by one blob. Every case reads through --match-tree with
        # the rev taken from --head (or HEAD by default), never a positional rev, and never reads the
        # head_sha-filtered query (calls stays 0).
        same_sha, head_tree = fixture.side_commit("same tree")
        other_sha, other_tree = fixture.side_commit("one blob differs", seed="seed changed\n")
        commits = {sha: commit_record(sha, tree)
                   for sha, tree in ((head_sha, head_tree), (same_sha, head_tree),
                                     (other_sha, other_tree))}
        match = ("--match-tree",)
        gates = ("--require-job-success", "Quality gates")
        all_green = jobs_listing(("Quality gates", "completed", "success"),
                                 ("OPF standalone closure", "completed", "success"),
                                 ("opf", "completed", "success"))
        quality_same = workflow_run(701, "completed", "success", "Quality", same_sha)
        quality_other = workflow_run(702, "completed", "success", "Quality", other_sha)
        quality_head = workflow_run(703, "completed", "success", "Quality", head_sha)
        matched = "RESULT: completed successful run "
        unmatched = "RESULT: no completed successful run of the workflow file " + QUALITY_PATH
        cannot = "ERROR: cannot evaluate the tree match of "

        # A completed successful quality.yml run on ANOTHER commit with the same tree passes (exit 0),
        # with and without per-job requirements, and a newer run on another tree is passed over.
        identical = []
        for runs, extra, jobs, run_id in (
                ([quality_same], (), None, 701),
                ([quality_same], gates + ("--require-job-success", "OPF standalone closure"),
                 {"701": all_green}, 701),
                ([quality_other, quality_same], (), None, 701)):
            rc, output, calls = fixture.invoke([], rev=None, extra_args=match + extra,
                                               tree=tree_listing(runs, commits, jobs))
            identical.append((rc, calls, fixture.gh_reads("git/commits/" + same_sha),
                              fixture.gh_reads("actions/runs/{}/jobs".format(run_id)),
                              "{}{} ".format(matched, run_id) in output))

        # THE TRAIN BASE (--train-base main), the candidate filter; these rows join this check's id
        # (the suite's id roster is tools/selftest_checks.toml). The read queries same_sha, whose first
        # parent is HEAD (head_sha), so a pull_request candidate also needs the compare read
        # head_sha...HEAD_SHA. train_sha and behind_sha are further commits with HEAD's tree. The
        # controls pass: a first-attempt merge-train-* pull_request run of this repository recorded as
        # targeting main whose head contains head_sha (one compare read), and a first-attempt push run
        # on main (no compare read). Each exclusion serves one run green in every respect but the one
        # the filter reads, so it is no candidate and the read refuses (exit 1): a fork, a head that
        # is not merge-train-*, a pull request recorded as targeting another branch, a push to
        # another branch. A pull_request candidate whose head does not contain head_sha (compare
        # behind_by 2, another merge base) is passed over (exit 1, naming why), and so is one when
        # the queried commit (HEAD, a root commit here) has no first parent. A compare record with no
        # base commit, an inconsistent one, and a failed compare read are cannot-evaluate (exit 2).
        # Without --train-base the fork's run passes, so each refusal is the option's.
        train_sha, _train_tree = fixture.side_commit("train head with HEAD's tree")
        behind_sha, _behind_tree = fixture.side_commit("train head behind the base, HEAD's tree")
        train_commits = dict(commits)
        train_commits.update((sha, commit_record(sha, head_tree)) for sha in (train_sha, behind_sha))

        def train_run(run_id, sha, event="pull_request", branch="merge-train-7", attempt=1,
                      head_repo=FIXTURE_REPO, base="main", conclusion="success",
                      status="completed"):
            run = workflow_run(run_id, status, conclusion, "Quality", sha, event=event,
                               pull_requests=([{"base": {"ref": base}, "head": {"ref": branch}}]
                                              if event == "pull_request" else None))
            run["head_branch"] = branch
            run["repository"] = {"full_name": FIXTURE_REPO}
            run["head_repository"] = {"full_name": head_repo}
            if attempt is not None:
                run["run_attempt"] = attempt
            return run

        def compare_record(base, behind, merge_base):
            return {"body": {"base_commit": {"sha": base}, "behind_by": behind, "ahead_by": 1,
                             "merge_base_commit": {"sha": merge_base}}}

        contains = {head_sha + "..." + train_sha: compare_record(head_sha, 0, head_sha),
                    head_sha + "..." + behind_sha: compare_record(head_sha, 2, "f" * 40)}

        def train_served(runs, compare=None):
            served = tree_listing(runs, train_commits)
            served["compare"] = contains if compare is None else compare
            return served

        train = ("--head", same_sha, "--train-base", "main")
        train_pr = train_run(801, train_sha)
        train_push = train_run(802, train_sha, event="push", branch="main")
        fork_pr = train_run(803, train_sha, head_repo="fork/repository")
        pr_compare = head_sha + "..." + train_sha
        behind_note = "its head does not contain " + head_sha
        no_parent = "has no first parent to require in its head"
        for runs, extra, compare, want_run, note in (
                ([train_pr], train, None, 801, None),
                ([train_push], train, None, 802, None),
                ([fork_pr], train, None, None, unmatched),
                ([train_run(804, train_sha, branch="feature-7")], train, None, None, unmatched),
                ([train_run(805, train_sha, base="release")], train, None, None, unmatched),
                ([train_run(806, train_sha, event="push", branch="release")], train, None, None,
                 unmatched),
                ([train_run(807, behind_sha)], train, None, None, behind_note),
                ([train_run(808, train_sha)], ("--train-base", "main"), None, None, no_parent),
                ([train_pr], train, {pr_compare: {"body": {"behind_by": 0, "merge_base_commit": {
                    "sha": head_sha}}}}, None, cannot),
                ([train_pr], train, {pr_compare: compare_record(head_sha, 0, "f" * 40)}, None,
                 cannot),
                ([train_pr], train, {}, None, cannot),
                ([fork_pr], ("--head", same_sha), None, 803, None)):
            rc, output, calls = fixture.invoke([], rev=None, extra_args=match + extra,
                                               tree=train_served(runs, compare))
            identical.append((rc, calls, fixture.gh_reads("compare/"),
                              want_run is not None and "{}{} ".format(matched, want_run) in output,
                              note is None or note in output))
        check("ci/match-tree-identical-green", identical,
              [(0, 0, 1, 0, True), (0, 0, 1, 1, True), (0, 0, 1, 0, True),
               (0, 0, 1, True, True), (0, 0, 0, True, True),
               (1, 0, 0, False, True), (1, 0, 0, False, True), (1, 0, 0, False, True),
               (1, 0, 0, False, True), (1, 0, 1, False, True), (1, 0, 0, False, True),
               (2, 0, 1, False, True), (2, 0, 1, False, True), (2, 0, 1, False, True),
               (0, 0, 0, True, True)])

        # The deliberate break the later skip relies on: the only successful run's head commit has a
        # tree that differs by one blob, so the read refuses (exit 1) after reading that commit, and
        # never reads its jobs, however green they are.
        mismatch = []
        for extra in ((), gates):
            rc, output, calls = fixture.invoke([], rev=None, extra_args=match + extra,
                                               tree=tree_listing([quality_other], commits,
                                                                 {"702": all_green}))
            mismatch.append((rc, calls, fixture.gh_reads("git/commits/" + other_sha),
                             fixture.gh_reads("actions/runs/702/jobs"), unmatched in output))

        # The queried commit's tree is its own, read with replace refs disabled: with a replace ref
        # in the fixture checkout that substitutes one commit for the other, the read still compares
        # the queried commit's own tree. Querying other_sha while other_sha is replaced by same_sha
        # refuses (exit 1): read through the replace ref, its tree would be HEAD's and run 701 on
        # same_sha would pass. Querying same_sha while same_sha is replaced by other_sha passes on
        # run 701 (exit 0): read through the replace ref, its tree would differ. Each replace ref is
        # removed after its case.
        for queried, replacement, want_note in ((other_sha, same_sha, unmatched),
                                                (same_sha, other_sha, matched + "701 ")):
            replace_git = [GIT, "-C", str(fixture.repo)] + NO_AUTO_MAINTENANCE + ["replace"]
            subprocess.run(replace_git + [queried, replacement], check=True, capture_output=True,
                           timeout=30, env=fixture.base_env)
            try:
                rc, output, calls = fixture.invoke([], rev=None,
                                                   extra_args=match + ("--head", queried),
                                                   tree=tree_listing([quality_same], commits))
            finally:
                subprocess.run(replace_git + ["-d", queried], check=True, capture_output=True,
                               timeout=30, env=fixture.base_env)
            mismatch.append((rc, calls, fixture.gh_reads("git/commits/" + same_sha),
                             fixture.gh_reads("actions/runs/701/jobs"), want_note in output))
        check("ci/match-tree-mismatch-exit1", mismatch,
              [(1, 0, 1, 0, True)] * 3 + [(0, 0, 1, 0, True)])

        # No run at all (an empty listing) refuses (exit 1), with and without a job requirement,
        # reading no commit and no jobs.
        no_run = []
        for extra in ((), gates):
            rc, output, _calls = fixture.invoke([], rev=None, extra_args=match + extra,
                                                tree=tree_listing([], commits))
            no_run.append((rc, fixture.gh_reads("git/commits/"), fixture.gh_reads("actions/runs/7"),
                           unmatched in output))
        check("ci/match-tree-no-run-exit1", no_run, [(1, 0, 0, True)] * 2)

        # Runs of quality.yml on the same tree that are not completed and successful (failed,
        # cancelled, skipped, timed out, still running, or completed with no conclusion) never stand,
        # alone or together: exit 1, and no commit is read for them.
        not_green = [workflow_run(710, "completed", "failure", "Quality", same_sha),
                     workflow_run(711, "completed", "cancelled", "Quality", same_sha),
                     workflow_run(712, "completed", "skipped", "Quality", same_sha),
                     workflow_run(713, "completed", "timed_out", "Quality", same_sha),
                     workflow_run(714, "in_progress", None, "Quality", same_sha),
                     workflow_run(715, "completed", None, "Quality", same_sha)]
        nonsuccess = []
        for runs in [[run] for run in not_green] + [not_green]:
            rc, output, _calls = fixture.invoke([], rev=None, extra_args=match,
                                                tree=tree_listing(runs, commits))
            nonsuccess.append((rc, fixture.gh_reads("git/commits/"), unmatched in output))
        check("ci/match-tree-nonsuccess-run-refused", nonsuccess, [(1, 0, True)] * 7)

        # A successful run named Quality from another workflow FILE, and a successful msg-leaks.yml
        # run, on the same tree never stand (exit 1, no commit read); beside them the quality.yml run
        # does (exit 0), so the refusal is the path's, not the listing's.
        impostor = workflow_run(720, "completed", "success", "Quality", same_sha,
                                path=".github/workflows/unrelated.yml")
        leaks = workflow_run(721, "completed", "success", "Message/metadata leaks", same_sha,
                             path=".github/workflows/msg-leaks.yml")
        wrong_file = []
        for runs in ([impostor], [leaks], [impostor, leaks, quality_same]):
            rc, output, _calls = fixture.invoke([], rev=None, extra_args=match,
                                                tree=tree_listing(runs, commits))
            wrong_file.append((rc, fixture.gh_reads("git/commits/"), unmatched in output))
        check("ci/match-tree-wrong-workflow-file-refused", wrong_file,
              [(1, 0, True), (1, 0, True), (0, 1, False)])

        # An advisory run (THE ADVISORY RUNS) on the same tree is neither a candidate nor a veto: a
        # failed scheduled or manual run beside a successful push run passes (exit 0), and a
        # successful one alone refuses (exit 1, no commit read). The control: the same failed run
        # recorded as a push event vetoes (exit 1).
        tree_advisory = []
        for event in ("schedule", "workflow_dispatch"):
            failed_advisory = workflow_run(730, "completed", "failure", "Quality", same_sha, event=event)
            green_advisory = workflow_run(731, "completed", "success", "Quality", same_sha, event=event)
            for runs in ([failed_advisory, quality_same], [green_advisory]):
                rc, output, _calls = fixture.invoke([], rev=None, extra_args=match,
                                                    tree=tree_listing(runs, commits))
                tree_advisory.append((rc, fixture.gh_reads("git/commits/"), unmatched in output))
        failed_push = workflow_run(732, "completed", "failure", "Quality", same_sha, event="push")
        rc, output, _calls = fixture.invoke([], rev=None, extra_args=match,
                                            tree=tree_listing([failed_push, quality_same], commits))
        tree_advisory.append((rc, fixture.gh_reads("git/commits/"), unmatched in output))
        # Under THE TRAIN BASE (these rows join this check's id) an advisory run is no candidate, but
        # one that completed without success refuses the tree as any veto does: a failed scheduled or
        # manual run on the tree beside the green first-attempt push run on main refuses (exit 1,
        # naming it), while without --train-base the same pair passes (the rows above). A run of the
        # file recorded with a run_attempt other than 1 refuses the tree whatever its status,
        # conclusion or event (exit 1, naming the re-run): a successful re-run push run on main, one
        # still in progress, a failed re-run, a scheduled one, and one with no run_attempt at all,
        # each beside that green run; and without --train-base the successful re-run passes. A green
        # scheduled first-attempt run alone is neither (exit 1, no candidate, no commit read).
        rerun_note = "is recorded with a run_attempt other than 1"
        vetoes_note = "did not conclude success, and a success on that tree never erases it"
        green_main = train_run(839, same_sha, event="push", branch="main")
        for runs, extra, note in (
                ([train_run(830, same_sha, event="schedule", branch="main", conclusion="failure"),
                  green_main], train, vetoes_note),
                ([train_run(831, same_sha, event="workflow_dispatch", branch="main",
                            conclusion="failure"), green_main], train, vetoes_note),
                ([train_run(832, same_sha, event="push", branch="main", attempt=2), green_main],
                 train, rerun_note),
                ([train_run(833, same_sha, event="push", branch="main", attempt=2,
                            status="in_progress", conclusion=None), green_main], train, rerun_note),
                ([train_run(834, same_sha, event="push", branch="main", attempt=2,
                            conclusion="failure"), green_main], train, rerun_note),
                ([train_run(835, same_sha, event="schedule", branch="main", attempt=3), green_main],
                 train, rerun_note),
                ([train_run(836, same_sha, event="push", branch="main", attempt=None), green_main],
                 train, rerun_note),
                ([train_run(837, same_sha, event="push", branch="main", attempt=2), green_main],
                 ("--head", same_sha), matched + "837 "),
                ([train_run(838, same_sha, event="schedule", branch="main")], train, unmatched)):
            rc, output, _calls = fixture.invoke([], rev=None, extra_args=match + extra,
                                                tree=train_served(runs))
            tree_advisory.append((rc, fixture.gh_reads("git/commits/"), note in output))
        check("ci/match-tree-advisory-run-ignored", tree_advisory,
              [(0, 1, False), (1, 0, True)] * 2 + [(1, 1, False)]
              + [(1, 1, True)] * 7 + [(0, 1, True), (1, 0, True)])

        # A successful same-tree run whose named job concluded skipped, ran none of that name, has one
        # of two same-named jobs skipped, or has it still running, never stands as that job's evidence
        # (exit 1, naming why). The requirement is per run: an older same-tree run whose job concluded
        # success still passes beside a newer one that skipped it.
        skipped_opf = jobs_listing(("Quality gates", "completed", "success"),
                                   ("opf", "completed", "skipped"))
        required = []
        for runs, jobs, extra, marker in (
                ([quality_same], {"701": skipped_opf}, ("--require-job-success", "opf"),
                 "opf: completed/skipped"),
                ([quality_same], {"701": skipped_opf}, ("--require-job-success", "opf-adopt"),
                 "opf-adopt: no job of that name"),
                ([quality_same], {"701": jobs_listing(("opf", "completed", "success"),
                                                      ("opf", "completed", "skipped"))},
                 ("--require-job-success", "opf"), "opf: completed/success, completed/skipped"),
                ([quality_same], {"701": jobs_listing(("opf", "in_progress", None))},
                 ("--require-job-success", "opf"), "opf: in_progress/-"),
                ([quality_same, quality_head], {"701": skipped_opf, "703": all_green},
                 ("--require-job-success", "opf"), matched + "703 ")):
            rc, output, _calls = fixture.invoke([], rev=None, extra_args=match + extra,
                                                tree=tree_listing(runs, commits, jobs))
            required.append((rc, marker in output))
        check("ci/match-tree-required-job-skipped-refused", required, [(1, True)] * 4 + [(0, True)])

        # A malformed jobs listing (not JSON, no page, no jobs array, a job with no name, an empty
        # conclusion, fewer jobs than its total_count) or a failed jobs read is cannot-evaluate (exit
        # 2), never a pass or a refusal; so are the reads before it: a runs page or any record on it
        # that is malformed (a run of another workflow with no path included), a commit record with no
        # tree, one naming another commit (whose tree is HEAD's), one that is not JSON, and a failed
        # commit or listing read.
        def broken(jobs=None, commit=None, runs=None):
            served = tree_listing([quality_same], dict(commits), {"701": jobs or all_green})
            if commit is not None:
                served["commits"][same_sha] = commit
            if runs is not None:
                served["runs"] = [runs]
            return served
        malformed = []
        for served in (
                broken(jobs={"raw": "not json"}),
                broken(jobs={"body": []}),
                broken(jobs={"body": [{"total_count": 1}]}),
                broken(jobs={"body": [{"total_count": 1,
                                       "jobs": [{"status": "completed", "conclusion": "success"}]}]}),
                broken(jobs={"body": [{"total_count": 1,
                                       "jobs": [{"name": "Quality gates", "status": "completed",
                                                 "conclusion": ""}]}]}),
                broken(jobs={"body": [dict(all_green["body"][0], total_count=4)]}),
                broken(jobs={"error": "gh: HTTP 502"}),
                broken(commit={"body": {"sha": same_sha}}),
                broken(commit=commit_record(head_sha, head_tree)),
                broken(commit={"raw": "not json"}),
                broken(commit={"error": "gh: HTTP 502"}),
                broken(runs={"body": page([quality_same, workflow_run(
                    730, "completed", "success", "Other", "e" * 40, path=None)])}),
                broken(runs={"body": {"total_count": "1", "workflow_runs": [quality_same]}}),
                broken(runs={"error": "gh: HTTP 502"})):
            rc, output, _calls = fixture.invoke([], rev=None, extra_args=match + gates, tree=served)
            malformed.append((rc, cannot in output, matched in output))
        check("ci/match-tree-jobs-read-malformed-fail-closed", malformed, [(2, True, False)] * 14)

        # --head takes the rev, validated as it is consumed before any git or API read: missing, empty,
        # whitespace-only and hyphen-led values are refused (exit 2) even when a valid one follows, and
        # so are --head or --require-job-success without --match-tree, a bad --require-job-success
        # value, a positional rev, --wait and --require-base under --match-tree. The value given is the
        # rev whose tree is compared: --head other_sha passes on the run whose tree is other_sha's and
        # refuses on the one whose tree is HEAD's.
        consumed = []
        for extra, rev, needle in (
                (match + ("--head",), None, "--head needs a rev and none was given"),
                (match + ("--head", ""), None, "--head needs a rev; an empty"),
                (match + ("--head", " \t "), None, "--head needs a rev; an empty"),
                (match + ("--head", "--require-job-success", "opf"), None,
                 "--head needs a rev; a hyphen-led"),
                (match + ("--head", "", "--head", "HEAD"), None, "--head needs a rev; an empty"),
                (("--head", "HEAD"), None, "accepted only with --match-tree"),
                (("--require-job-success", "opf"), "HEAD", "accepted only with --match-tree"),
                (match + ("--require-job-success", " "), None, "needs a job name; an empty"),
                (match + ("--require-job-success", "-opf"), None, "needs a job name; a hyphen-led"),
                (match, "HEAD", "a positional rev is refused"),
                (match + ("--wait",), None, "are refused with it"),
                (match + ("--require-base", "main"), None, "are refused with it")):
            rc, output, _calls = fixture.invoke([], rev=rev, extra_args=extra,
                                                tree=tree_listing([quality_same], commits))
            consumed.append((rc, fixture.gh_argv == [], fixture.git_argv == [], needle in output))
        for runs, want in (([quality_other], matched + "702 "), ([quality_same], unmatched)):
            rc, output, _calls = fixture.invoke([], rev=None,
                                                extra_args=match + ("--head", other_sha),
                                                tree=tree_listing(runs, commits))
            consumed.append((rc, fixture.gh_reads("git/commits/"), want in output, other_tree in output))
        check("ci/match-tree-head-flag-consumed", consumed,
              [(2, True, True, True)] * 12 + [(0, 1, True, True), (1, 1, True, True)])

        # A repeated --match-tree or --head (the same value or another) and a --require-job-success
        # naming a job already named are refused (exit 2) before any git or API read, never read
        # last-wins; two different job names are accepted (ci/match-tree-identical-green).
        repeated = []
        for extra in (match + match,
                      match + ("--head", "HEAD", "--head", "HEAD"),
                      match + ("--head", same_sha, "--head", other_sha),
                      match + ("--require-job-success", "opf", "--require-job-success", "opf")):
            rc, output, _calls = fixture.invoke([], rev=None, extra_args=extra,
                                                tree=tree_listing([quality_same], commits))
            repeated.append((rc, fixture.gh_argv == [], fixture.git_argv == [],
                             "more than once" in output))
        check("ci/match-tree-repeated-flag-refused", repeated, [(2, True, True, True)] * 4)

        # A later pass never erases an earlier failure: a completed quality.yml run on the same tree
        # that concluded failure, cancelled or timed_out refuses the tree (exit 1, naming the run)
        # beside a successful one, whether it is older or newer, and before any jobs listing is read.
        # A failed run on another tree, a failed run of another workflow file and a same-tree run
        # still in progress never veto (exit 0). The window ends: a veto on page 5, the last page
        # read, refuses and one on page 6 is never read; a veto on the 19th or 20th distinct head
        # commit refuses and one on the 21st is never resolved (its commit is not read). Past the
        # commit bound the scan goes on: a veto listed after the 21st distinct head commit still
        # refuses when its own commit's tree is already known, on the matched run's own commit (with
        # 20, 21 or 22 distinct head commits listed, or with 21 listed and the veto alone on page 2
        # or page 5 behind full pages) or on another same-tree commit an earlier success resolved,
        # and one on a resolved commit with another tree never does.
        def filler(count, start):
            return [workflow_run(start + k, "completed", "failure", "Other", same_sha,
                                 path=".github/workflows/unrelated.yml") for k in range(count)]

        def paged(veto_page):
            pages = []
            for number in range(1, 7):
                runs = [quality_same] if number == 1 else []
                if number == veto_page:
                    runs.append(workflow_run(760, "completed", "failure", "Quality", head_sha))
                runs += filler(100 - len(runs), 10000 * number)
                pages.append({"body": page(runs)})
            return {"runs": pages, "commits": commits, "jobs": {}}

        def late_veto(sha):
            return workflow_run(769, "completed", "failure", "Quality", sha)

        def far_commits(fillers, late=None, early=(), after=()):
            # quality_same, then early, then fillers successful runs each on its own commit with
            # other_tree, then late (by default a failed run on head_sha), then after, all on one page.
            shas = ["{:040x}".format(0xc0ffee000 + k) for k in range(fillers)]
            served = tree_listing([quality_same] + list(early)
                                  + [workflow_run(770 + k, "completed", "success", "Quality", sha)
                                     for k, sha in enumerate(shas)]
                                  + [late or late_veto(head_sha)] + list(after),
                                  dict(commits))
            served["commits"].update((sha, commit_record(sha, other_tree)) for sha in shas)
            return served

        def far_paged(veto_page):
            # far_commits(20, late_veto(same_sha)) with its late veto alone on page veto_page: the runs
            # before it stay on page 1, and every page before veto_page is filled up with filler.
            served = far_commits(20, late_veto(same_sha))
            listed = served["runs"][0]["body"]["workflow_runs"]
            pages = [listed[:-1]] + [[] for _ in range(veto_page - 1)]
            pages[-1].append(listed[-1])
            served["runs"] = [{"body": page(runs if number == veto_page
                                            else runs + filler(100 - len(runs), 10000 * number))}
                              for number, runs in enumerate(pages, 1)]
            return served

        failed_same = workflow_run(740, "completed", "failure", "Quality", same_sha)
        failed_head = workflow_run(741, "completed", "failure", "Quality", head_sha)
        vetoes = "did not conclude success, and a success on that tree never erases it"
        failed_run = []
        for served, extra, veto_run, page_six in (
                (tree_listing([quality_same, failed_head], commits), (), 741, 0),
                (tree_listing([failed_same, quality_head], commits), (), 740, 0),
                (tree_listing([quality_same, workflow_run(742, "completed", "cancelled", "Quality",
                                                          head_sha)], commits), (), 742, 0),
                (tree_listing([quality_head, workflow_run(743, "completed", "timed_out", "Quality",
                                                          same_sha)], commits), (), 743, 0),
                (tree_listing([quality_same, failed_head], commits, {"701": all_green}), gates,
                 741, 0),
                (tree_listing([quality_same, workflow_run(744, "completed", "failure", "Quality",
                                                          other_sha)], commits), (), None, 0),
                (tree_listing([quality_same, workflow_run(745, "completed", "failure", "Quality",
                                                          head_sha, path=".github/workflows/"
                                                          "unrelated.yml")], commits), (), None, 0),
                (tree_listing([quality_same, workflow_run(746, "in_progress", None, "Quality",
                                                          head_sha)], commits), (), None, 0),
                (paged(4), (), 760, 0),
                (paged(5), (), 760, 0),
                (paged(6), (), None, 0),
                (far_commits(17), (), 769, 0),
                (far_commits(18), (), 769, 0),
                (far_commits(19), (), None, 0),
                (far_commits(19, late_veto(same_sha)), (), 769, 0),
                (far_commits(20, late_veto(same_sha)), (), 769, 0),
                (far_commits(21, late_veto(same_sha)), (), 769, 0),
                (far_commits(20, late_veto(head_sha), [quality_head]), (), 769, 0),
                (far_commits(20, late_veto(other_sha), [quality_other]), (), None, 0),
                (far_paged(2), (), 769, 0),
                (far_paged(5), (), 769, 0)):
            rc, output, _calls = fixture.invoke([], rev=None, extra_args=match + extra, tree=served)
            named = veto_run is not None and "run {} on ".format(veto_run) in output
            failed_run.append((rc, vetoes in output, named, matched + "701 " in output,
                               fixture.gh_reads("actions/runs/701/jobs"),
                               fixture.gh_reads("actions/runs?per_page=100&page=6"),
                               fixture.gh_reads("git/commits/" + head_sha)))
        check("ci/match-tree-failed-run-on-same-tree-refused", failed_run,
              [(1, True, True, False, 0, 0, 1), (1, True, True, False, 0, 0, 1),
               (1, True, True, False, 0, 0, 1), (1, True, True, False, 0, 0, 1),
               (1, True, True, False, 0, 0, 1),
               (0, False, False, True, 0, 0, 0), (0, False, False, True, 0, 0, 0),
               (0, False, False, True, 0, 0, 0),
               (1, True, True, False, 0, 0, 1), (1, True, True, False, 0, 0, 1),
               (0, False, False, True, 0, 0, 0),
               (1, True, True, False, 0, 0, 1), (1, True, True, False, 0, 0, 1),
               (0, False, False, True, 0, 0, 0),
               (1, True, True, False, 0, 0, 0), (1, True, True, False, 0, 0, 0),
               (1, True, True, False, 0, 0, 0), (1, True, True, False, 0, 0, 1),
               (0, False, False, True, 0, 0, 0),
               (1, True, True, False, 0, 0, 0), (1, True, True, False, 0, 0, 0)])

        # Every result line but a veto's states the window it read: the listing pages read, each in
        # full, and whether the listing ended or the page bound did; how many head commits' trees were
        # read, of the bound; and how many quality.yml runs the read lists sit on a further head commit
        # and so were not compared, adding, when any is, that no successful run listed after the first of
        # them is accepted. So no run that passes is older than an uncompared one. A successful run on
        # a resolved commit listed just before the first uncompared run stands where a newer one lacks
        # a required job; one listed after it never does, whether the uncompared runs before it are a
        # pass on another tree, a failed run on a commit with the queried tree (the 21st distinct head
        # commit), or both (that commit then the 22nd); and one on a further commit with the same tree
        # is never read, never stands and is counted.
        pages_end = "listing pages read, each in full: {} of at most 5, to the listing's end; "
        pages_cut = "listing pages read, each in full: 5 of at most 5, any later page unread; "
        trees_read = "head commits whose tree was read: {} of at most 20, newest first; "
        uncompared = "runs of that file the read lists on a further head commit, not compared: {})"
        stopped = ("runs of that file the read lists on a further head commit, not compared: {}, and no "
                   "successful run listed after the first of them is accepted)")
        no_tree = ("head commits whose tree was read: none, as no completed successful run that counts "
                   "here is listed)")
        far_sha = "d" * 40
        late_green = workflow_run(704, "completed", "success", "Quality", same_sha)
        far_failed = workflow_run(900, "completed", "failure", "Quality", far_sha)

        def skipped_then_green(served):
            served["jobs"] = {"701": skipped_opf, "704": all_green, "705": all_green}
            served["commits"][far_sha] = commit_record(far_sha, head_tree)
            return served

        inside_pass = skipped_then_green(far_commits(19, late_green, after=[far_failed]))
        late_pass = skipped_then_green(far_commits(20, late_green))
        after_failed = skipped_then_green(far_commits(19, far_failed, after=[late_green]))
        after_far_failed = skipped_then_green(far_commits(20, far_failed, after=[late_green]))
        far_pass = skipped_then_green(far_commits(20, workflow_run(705, "completed", "success",
                                                                   "Quality", far_sha)))
        opf = ("--require-job-success", "opf")
        window = []
        for served, extra, want, needles in (
                (tree_listing([quality_same], commits), (), matched + "701 ",
                 [pages_end.format(1), trees_read.format(1), uncompared.format(0)]),
                (paged(6), (), matched + "701 ", [pages_cut, trees_read.format(1), uncompared.format(0)]),
                (far_commits(19), (), matched + "701 ",
                 [pages_end.format(1), trees_read.format(20), stopped.format(1)]),
                (inside_pass, opf, matched + "704 ",
                 [pages_end.format(1), trees_read.format(20), stopped.format(1)]),
                (late_pass, opf, unmatched,
                 [pages_end.format(1), trees_read.format(20), stopped.format(1)]),
                (after_failed, opf, unmatched,
                 [pages_end.format(1), trees_read.format(20), stopped.format(1)]),
                (after_far_failed, opf, unmatched,
                 [pages_end.format(1), trees_read.format(20), stopped.format(2)]),
                (far_pass, opf, unmatched,
                 [pages_end.format(1), trees_read.format(20), stopped.format(2)]),
                (tree_listing([failed_same], commits), (), unmatched, [pages_end.format(1), no_tree])):
            rc, output, _calls = fixture.invoke([], rev=None, extra_args=match + extra, tree=served)
            window.append((rc, want in output, [needle for needle in needles if needle not in output],
                           fixture.gh_reads("git/commits/" + far_sha),
                           fixture.gh_reads("actions/runs/705/jobs"),
                           fixture.gh_reads("actions/runs/704/jobs")))
        check("ci/match-tree-window-disclosed", window,
              [(0, True, [], 0, 0, 0)] * 3 + [(0, True, [], 0, 0, 1)] + [(1, True, [], 0, 0, 0)] * 5)

        # THE STATUS REQUIREMENT (--pr N --require-status local-quality). Every case serves a green run
        # set, so each verdict below is the status requirement's own.
        green = [[page([success_a])]]
        status_args = ("--pr", "7", "--require-status", STATUS_CONTEXT)
        open_pull = pull(7, head_sha)
        ok_status = status_entry(31, "success")

        def local(listings, combined, pulls=(open_pull,), tip=head_sha):
            return local_reads(7, list(pulls), listings, combined, tip)

        def served_status(*entries):
            return local([status_listing(*entries)], [combined_status(head_sha, *entries)])

        def run_status(served, wait=False, timeout="900", creator=STATUS_CREATOR, extra=()):
            return fixture.invoke(green, wait=wait, timeout=timeout, extra_args=status_args + extra,
                                  local=served, creator=creator)

        rc, output, _calls = run_status(served_status(ok_status))
        repo_prefix = "repos/{}/".format(FIXTURE_REPO)
        endpoints = [next((arg[len(repo_prefix):].split("?")[0] for arg in argv
                           if arg.startswith(repo_prefix)), "") for argv in fixture.gh_argv]
        check("ci/local-status-success-green",
              (rc, output.splitlines()[-1:], endpoints,
               any("merge" in arg for argv in fixture.gh_argv for arg in argv)),
              (0, ["MERGE-SHA: " + head_sha],
               ["pulls/7", "actions/runs", "actions/runs", "commits/{}/statuses".format(head_sha),
                "commits/{}/status".format(head_sha), "git/ref/heads/main", "pulls/7"], False))

        missing = served_status()
        rc_once, output_once, _calls = run_status(missing)
        missing_then_green = local([status_listing(), status_listing(ok_status)],
                                   [combined_status(head_sha), combined_status(head_sha, ok_status)])
        rc_wait, output_wait, _calls = run_status(missing_then_green, wait=True)
        check("ci/local-status-missing-exit1",
              (rc_once, "MERGE-SHA" in output_once, rc_wait, fixture.gh_reads(
                  "commits/{}/statuses".format(head_sha)), "MERGE-SHA: " + head_sha in output_wait),
              (1, False, 0, 2, True))

        pending = served_status(status_entry(32, "pending"))
        rc_once, output_once, _calls = run_status(pending)
        rc_wait, output_wait, _calls = run_status(pending, wait=True, timeout="200")
        check("ci/local-status-pending-not-green",
              (rc_once, rc_wait, "TIMEOUT" in output_wait, "MERGE-SHA" in output_once + output_wait),
              (1, 1, True, False))

        rc_once, output_once, _calls = run_status(served_status(status_entry(33, "failure")))
        rc_wait, _output, _calls = run_status(served_status(status_entry(33, "failure")), wait=True)
        check("ci/local-status-failure-exit1",
              (rc_once, rc_wait, fixture.gh_reads("commits/{}/statuses".format(head_sha)),
               "MERGE-SHA" in output_once),
              (1, 1, 1, False))

        rc, output, _calls = run_status(served_status(status_entry(34, "error")))
        check("ci/local-status-error-exit1", (rc, "is error" in output, "MERGE-SHA" in output),
              (1, True, False))

        sha_cases = []
        for served in (local([status_listing(ok_status)], [combined_status(head_sha, ok_status)],
                             pulls=(pull(7, "e" * 40),)),
                       local([status_listing(ok_status)], [combined_status(head_sha, ok_status)],
                             pulls=(pull(7, head_sha, base="develop"),)),
                       local([status_listing(ok_status)], [combined_status(head_sha, ok_status)],
                             pulls=(pull(7, head_sha, state="closed"),)),
                       local([status_listing(ok_status)], [combined_status("e" * 40, ok_status)])):
            rc, output, _calls = run_status(served)
            sha_cases.append((rc, "MERGE-SHA" in output))
        check("ci/local-status-sha-mismatch-exit2", sha_cases, [(2, False)] * 4)

        rc, output, _calls = run_status(served_status(status_entry(35, "success", login="other-poster")))
        check("ci/local-status-creator-refused-exit2", (rc, "other-poster" in output, "MERGE-SHA" in output),
              (2, False, False))

        unset_cases = []
        for creator in (None, "", "two words"):
            rc, output, _calls = run_status(served_status(ok_status), creator=creator)
            unset_cases.append((rc, fixture.gh_argv, fixture.git_argv))
        check("ci/local-status-creator-unset-exit2", unset_cases, [(2, [], [])] * 3)

        older = status_entry(30, "success", created=COMMIT_TIME + 800)
        disagree = local([status_listing(ok_status)], [combined_status(head_sha, older)])
        rc_kept, output_kept, _calls = run_status(disagree)
        kept = (rc_kept, fixture.gh_reads("commits/{}/statuses".format(head_sha)), fixture.sleeps)
        settles = local([status_listing(ok_status)],
                        [combined_status(head_sha, older), combined_status(head_sha, ok_status)])
        rc_settled, _output, _calls = run_status(settles)
        one_side = local([status_listing()], [combined_status(head_sha, ok_status)])
        rc_one_side, _output, _calls = run_status(one_side)
        check("ci/local-status-sources-disagree-exit2",
              (kept, "MERGE-SHA" in output_kept, rc_settled, rc_one_side),
              ((2, 2, [5]), False, 0, 2))

        newer_failure = status_entry(36, "failure", created=COMMIT_TIME + 1000)
        newer_success = status_entry(37, "success", created=COMMIT_TIME + 1100)
        tied_failure = status_entry(40, "failure", created=COMMIT_TIME + 1200)
        tied_success = status_entry(41, "success", created=COMMIT_TIME + 1200)
        latest = []
        for entries, newest in (((ok_status, newer_failure), newer_failure),
                                ((newer_failure, ok_status, newer_success), newer_success),
                                ((tied_success, tied_failure), tied_success),
                                ((status_entry(42, "success", created=COMMIT_TIME + 1300),
                                  dict(tied_failure, id=43)), None)):
            if newest is None:
                newest = entries[0]
            served = local([status_listing(*entries)], [combined_status(head_sha, newest)])
            rc, _output, _calls = run_status(served)
            latest.append(rc)
        check("ci/local-status-latest-wins", latest, [1, 0, 0, 0])

        rc, output, _calls = run_status(local([status_listing(ok_status)],
                                              [combined_status(head_sha, ok_status)],
                                              pulls=(open_pull, pull(7, "e" * 40))))
        check("ci/local-status-head-moved-exit2",
              (rc, fixture.gh_reads("pulls/7"), "MERGE-SHA" in output), (2, 2, False))

        behind, _tree = fixture.side_commit("base moved on")
        rc_behind, output_behind, _calls = run_status(
            local([status_listing(ok_status)], [combined_status(head_sha, ok_status)], tip=behind))
        rc_absent, output_absent, _calls = run_status(
            local([status_listing(ok_status)], [combined_status(head_sha, ok_status)], tip="a" * 40))
        check("ci/local-status-behind-base-exit1",
              (rc_behind, rc_absent, fixture.gh_reads("pulls/7"),
               "MERGE-SHA" in output_behind + output_absent),
              (1, 2, 1, False))

        rc, output, _calls = run_status(served_status(status_entry(38, "queued")))
        check("ci/local-status-unknown-state-exit2", (rc, "MERGE-SHA" in output), (2, False))

        malformed = []
        no_creator = dict(ok_status)
        del no_creator["creator"]
        for served in (local([{"raw": "not json"}], [combined_status(head_sha, ok_status)]),
                       local([status_listing(dict(ok_status, created_at="2026-13-01T00:00:00Z"))],
                             [combined_status(head_sha, ok_status)]),
                       local([status_listing(no_creator)], [combined_status(head_sha, no_creator)]),
                       local([status_listing(ok_status)],
                             [combined_status(head_sha, ok_status, ok_status)]),
                       dict(served_status(ok_status), pulls=[{"body": dict(open_pull, number=8)}]),
                       dict(served_status(ok_status), ref={"body": {"ref": "refs/heads/other",
                                                                    "object": {"type": "commit",
                                                                               "sha": head_sha}}})):
            rc, output, _calls = run_status(served)
            malformed.append((rc, "MERGE-SHA" in output))
        check("ci/local-status-malformed-exit2", malformed, [(2, False)] * 6)

        # Each statuses reply must be exactly one JSON document before the two are combined: both
        # documents in one reply beside an empty one (either way round, with or without a final
        # newline), a reply of none and a reply of three are all cannot-evaluate.
        listing_text = json.dumps(status_listing(ok_status)["body"])
        combined_text = json.dumps(combined_status(head_sha, ok_status)["body"])
        both = listing_text + "\n" + combined_text
        documents = []
        for listing_reply, combined_reply in (({"raw": both + "\n"}, {"raw": ""}),
                                              ({"raw": ""}, {"raw": both + "\n"}),
                                              ({"raw": both}, {"raw": ""}),
                                              ({"raw": ""}, combined_status(head_sha, ok_status)),
                                              ({"raw": listing_text + "\n" + both + "\n"}, {"raw": ""})):
            rc, output, _calls = run_status(local([listing_reply], [combined_reply]))
            documents.append((rc, "MERGE-SHA" in output))
        check("ci/local-status-one-document-per-reply-exit2", documents, [(2, False)] * 5)

        # A read that succeeds but writes to stderr is refused, and its stderr is never parsed as part
        # of the reply: a status row, a pull-request record or a branch reference written to stderr
        # beside an empty or harmless reply, a warning beside a green reply, and a stderr of one newline.
        ref_body = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": head_sha}}
        green_reads = served_status(ok_status)
        stderr_cases = []
        for served in (local([dict(status_listing(), stderr="entry\tsuccess\t31\n")],
                             [combined_status(head_sha)]),
                       dict(green_reads, pulls=[{"raw": "", "stderr": json.dumps(open_pull) + "\n"}]),
                       dict(green_reads, ref={"raw": "", "stderr": json.dumps(ref_body) + "\n"}),
                       local([dict(status_listing(ok_status), stderr="warning: fixture notice\n")],
                             [combined_status(head_sha, ok_status)]),
                       dict(green_reads, pulls=[{"body": open_pull, "stderr": "\n"}])):
            rc, output, _calls = run_status(served)
            stderr_cases.append((rc, "gh wrote to stderr on a read that succeeded" in output,
                                 "MERGE-SHA" in output))
        check("ci/local-status-stderr-refused-exit2", stderr_cases, [(2, True, False)] * 5)

        option_cases = []
        for extra in (("--pr", "7"), ("--require-status", STATUS_CONTEXT),
                      status_args + ("--pr", "7"), status_args + ("--require-status", STATUS_CONTEXT),
                      ("--pr", "07", "--require-status", STATUS_CONTEXT),
                      ("--pr", "1234567890", "--require-status", STATUS_CONTEXT)):
            rc, _output, _calls = fixture.invoke(green, extra_args=extra, local=served_status(ok_status),
                                                 creator=STATUS_CREATOR)
            option_cases.append((rc, fixture.gh_argv))
        rc, _output, _calls = fixture.invoke([], rev=None, extra_args=("--match-tree",) + status_args,
                                             local=served_status(ok_status), creator=STATUS_CREATOR)
        option_cases.append((rc, fixture.gh_argv))
        check("ci/local-status-option-refusals", option_cases, [(2, [])] * 7)

        _request_read_checks(fixture)
        _main_health_checks(fixture)
        _timeout_checks(fixture)

    # Round 7: main() must print every collected failure and map the exit code by the module docstring's
    # rule on every path. Each case runs a nested main() on seeded state and restores the real state.
    # Round 8: an exception or a stream that raises while being reported (SystemExit included) is
    # contained and recorded, and a duplicate id whose assertions pass still exits 2.
    # Round 9: a fault on one stream does not stop the other stream's output, no unsuccessful case
    # leaves an unflagged PASS line, and the os._exit() ending runs in a child whose stdout cannot
    # flush.
    # Round 10: each result line's print and flush is contained on its own, and each containment has a
    # case that fails without it; a PASS write cut off mid-line is followed by the void line on a line of
    # its own, read line by line.
    _finalise_check(*_finalisation_cases())


def _request_read_checks(fixture):
    # THE REQUEST READ (--match-tree --train-base main, a run whose .pull_requests is empty). The queried
    # commit's first parent is HEAD (head_sha), and train_sha is a train head with the same tree. The base
    # case is a first-attempt merge-train-7 run on train_sha with an empty list, whose branch has the one
    # pull request #40, merged into main at train_sha, its events a label and the merge: it passes. Every
    # other case differs from it only in what its row names.
    head_sha = fixture.head_sha
    queried, tree = fixture.side_commit("queried commit of the request read")
    train_sha, _tree = fixture.side_commit("train head of the request read")
    behind_sha, _tree = fixture.side_commit("train head of the request read, behind its base")
    commits = {sha: commit_record(sha, tree) for sha in (train_sha, behind_sha)}
    fork = {"full_name": "fork/repository"}
    unmatched = "RESULT: no completed successful run of the workflow file " + QUALITY_PATH
    cannot = "ERROR: cannot evaluate the tree match of "
    gates = ("--require-job-success", "opf")

    def compared(behind, merge_base):
        return {"body": {"base_commit": {"sha": head_sha}, "behind_by": behind, "ahead_by": 1,
                         "merge_base_commit": {"sha": merge_base}}}

    def run(run_id=850, sha=train_sha, **fields):
        # A field given as None is left out of the record.
        record = workflow_run(run_id, "completed", "success", "Quality", sha, event="pull_request",
                              pull_requests=[])
        record.update({"head_branch": "merge-train-7", "run_attempt": 1,
                       "repository": {"full_name": FIXTURE_REPO},
                       "head_repository": {"full_name": FIXTURE_REPO}})
        record.update(fields)
        return {key: value for key, value in record.items() if value is not None}

    def request(number=40, **fields):
        # head and base are given as the fields that differ; every other field replaces the record's.
        record = {"number": number, "state": "closed", "merged_at": "2026-12-26T12:00:00Z",
                  "head": {"ref": "merge-train-7", "sha": train_sha, "repo": {"full_name": FIXTURE_REPO}},
                  "base": {"ref": "main", "repo": {"full_name": FIXTURE_REPO}}}
        for key, value in fields.items():
            record[key] = dict(record[key], **value) if key in ("head", "base") else value
        return record

    def without(record, *path):
        # The record without the field that path names.
        if len(path) == 1:
            return {key: value for key, value in record.items() if key != path[0]}
        return dict(record, **{path[0]: without(record[path[0]], *path[1:])})

    def events(*pages):
        return {"body": [[{"event": name} for name in names] for names in pages]}

    merged_events = events(["labeled", "merged", "closed"])

    def outcome(runs=None, pulls=None, listed=merged_events, extra=(), jobs=None, base=("--train-base", "main"),
                branch="merge-train-7"):
        # pulls is a list of records, or a whole served entry; listed is the events entry.
        served = tree_listing([run()] if runs is None else runs, commits, jobs)
        served["compare"] = {head_sha + "..." + train_sha: compared(0, head_sha),
                             head_sha + "..." + behind_sha: compared(2, "f" * 40)}
        pulls = [request()] if pulls is None else pulls
        served["pulls"] = {branch: {"body": pulls} if isinstance(pulls, list) else pulls}
        served["events"] = {"40": listed}
        rc, output, _calls = fixture.invoke([], rev=None, tree=served,
                                            extra_args=("--match-tree", "--head", queried) + base + extra)
        return rc, output, (fixture.gh_reads("pulls?"), fixture.gh_reads("issues/"))

    # Asked: the base case passes, and so does it with a named job, on another branch name, and with the
    # events on two pages. Each of the others refuses (exit 1), naming why: no pull request, two (a closed
    # unmerged one into another branch, or an older merged one), one closed unmerged, one open, another
    # base branch or repository, another head branch or repository (a deleted one too), another head
    # commit, and a base change among the events, on the first page or the second. The last row's older
    # push run on main passes beside a refused run.
    green_job = {"850": jobs_listing(("opf", "completed", "success"))}
    passed = "RESULT: completed successful run {} "
    changed = "the base of pull request #40 was changed ({})"
    asked = []
    for case, note in (
            ({}, passed.format(850)),
            ({"extra": gates, "jobs": green_job}, passed.format(850)),
            ({"runs": [run(head_branch="merge-train-20261226a.b_C-d")], "branch": "merge-train-20261226a.b_C-d",
              "pulls": [request(head={"ref": "merge-train-20261226a.b_C-d"})]}, passed.format(850)),
            ({"listed": events(["labeled"], ["merged"])}, passed.format(850)),
            ({"pulls": []}, "0 pull requests are listed from that branch, not one"),
            ({"pulls": [request(), request(41, merged_at=None, base={"ref": "release"})]},
             "2 pull requests are listed from that branch, not one"),
            ({"pulls": [request(), request(12, head={"sha": "e" * 40})]},
             "2 pull requests are listed from that branch, not one"),
            ({"pulls": [request(merged_at=None)]}, "pull request #40 is not merged"),
            ({"pulls": [request(state="open")]}, "pull request #40 is not merged"),
            ({"pulls": [request(base={"ref": "release"})]},
             "pull request #40 has the base fixture/repository:release"),
            ({"pulls": [request(base={"repo": fork})]}, "pull request #40 has the base fork/repository:main"),
            ({"pulls": [request(head={"ref": "merge-train-8"})]},
             "pull request #40 has the head fixture/repository:merge-train-8"),
            ({"pulls": [request(head={"repo": fork})]},
             "pull request #40 has the head fork/repository:merge-train-7"),
            ({"pulls": [request(head={"repo": None})]}, "pull request #40 has the head -:merge-train-7"),
            ({"pulls": [request(head={"sha": "e" * 40})]},
             "pull request #40 has the head commit " + "e" * 40),
            ({"listed": events(["base_ref_changed", "merged"])}, changed.format("base_ref_changed")),
            ({"listed": events(["merged"], ["automatic_base_change_succeeded"])},
             changed.format("automatic_base_change_succeeded")),
            ({"pulls": [], "runs": [run(), run(851, event="push", head_branch="main")]}, passed.format(851))):
        rc, output, reads = outcome(**case)
        asked.append((rc, reads, note in output, cannot in output))
    check("ci/match-tree-request-read", asked,
          [(0, (1, 1), True, False)] * 4 + [(1, (1, 0), True, False)] * 11
          + [(1, (1, 1), True, False)] * 2 + [(0, (1, 0), True, False)])

    # Not asked: a run that fails another condition never reaches the read, though the pull request it
    # would find is the base case's. Each refuses (exit 1): a head that does not contain the parent, a
    # named job skipped, a second attempt, a fork's head, a branch that is not merge-train-*, a branch name
    # that would add to the query, one with a line break at its end, one with a slash (its line says that no
    # run that counts is listed, and which branch names count), a push run on that branch, no
    # .pull_requests field, one that is null, a failed run on the same tree, and a list that names a pull
    # request into another branch. A list that names the pull request passes as recorded, and without
    # --train-base the same run passes as before. No case's output holds the words of denied.
    denied = "no completed successful run of that file is listed"
    uncounted = "none, as no completed successful run that counts here is listed"
    counted_names = "merge-train- and then one or more of A-Z, a-z, 0-9, dot, underscore and hyphen"
    named = [{"base": {"ref": "main"}, "head": {"ref": "merge-train-7"}}]
    other_base = [{"base": {"ref": "release"}, "head": {"ref": "merge-train-7"}}]
    skipped_job = {"850": jobs_listing(("opf", "completed", "skipped"))}
    null_list = dict(run(), pull_requests=None)
    not_asked = []
    for case, *notes in (
            ({"runs": [run(sha=behind_sha)], "pulls": [request(head={"sha": behind_sha})]},
             "its head does not contain " + head_sha),
            ({"extra": gates, "jobs": skipped_job}, "opf: completed/skipped"),
            ({"runs": [run(run_attempt=2)]}, unmatched),
            ({"runs": [run(head_repository=fork)]}, unmatched),
            ({"runs": [run(head_branch="feature-7")], "branch": "feature-7",
              "pulls": [request(head={"ref": "feature-7"})]}, unmatched),
            ({"runs": [run(head_branch="merge-train-7&base=main")], "branch": "merge-train-7&base=main",
              "pulls": [request(head={"ref": "merge-train-7&base=main"})]}, unmatched),
            ({"runs": [run(head_branch="merge-train-7\n")]}, unmatched),
            ({"runs": [run(head_branch="merge-train-a/b")], "branch": "merge-train-a/b",
              "pulls": [request(head={"ref": "merge-train-a/b"})]}, unmatched, uncounted, counted_names),
            ({"runs": [run(event="push")]}, unmatched),
            ({"runs": [run(pull_requests=None)]}, unmatched),
            ({"runs": [null_list]}, unmatched),
            ({"runs": [run(), run(852, conclusion="failure")]}, "did not conclude success"),
            ({"runs": [run(pull_requests=other_base)]}, unmatched),
            ({"runs": [run(pull_requests=named)]}, passed.format(850)),
            ({"base": ()}, passed.format(850))):
        rc, output, reads = outcome(**case)
        not_asked.append((rc, reads, all(note in output for note in notes), denied in output))
    check("ci/match-tree-request-read-not-asked", not_asked,
          [(1, (0, 0), True, False)] * 13 + [(0, (0, 0), True, False)] * 2)

    # Cannot-evaluate (exit 2), never a pass: the listing of the pull requests failed, is not JSON, is not
    # an array or is two documents; its one record breaks one clause of the record check; its number is one
    # jq prints in exponent form; the events failed, are not JSON, hold no page, a page that is not an
    # array, an event that is not an object or has no name, or no "merged" event.
    whole = request()
    failed = {"error": "gh: Resource not accessible by integration (HTTP 403)"}
    records = ["#40", request("40"), request(0), request(40.5), request(state=None),
               without(whole, "merged_at"), request(merged_at=1), request(merged_at=""),
               request(merged_at="1-01-01T00:00:00Z"), request(merged_at="2026-02-30T12:00:00Z"),
               dict(whole, head="merge-train-7"), without(whole, "head", "ref"), request(head={"sha": "e" * 39}),
               request(head={"repo": FIXTURE_REPO}), request(head={"repo": {}}), dict(whole, base="main"),
               without(whole, "base", "ref"), request(base={"repo": FIXTURE_REPO}), request(base={"repo": {}})]
    refused_listing = "the listing of the pull requests from merge-train-7, the branch of run 850, was refused"
    refused_events = "the events of pull request #40 of run 850 were refused"
    malformed_listing = refused_listing + "\n  raw: jq: error (at <stdin>:1): malformed pull-request listing"
    malformed_events = refused_events + "\n  raw: jq: error (at <stdin>:1): malformed pull-request events"
    no_merge = refused_events + "\n  raw: jq: error (at <stdin>:1): incomplete pull-request events"
    malformed = []
    for case, note in (
            [({"pulls": failed}, "the pull requests from merge-train-7, the branch of run 850, could not be read"),
             ({"pulls": {"raw": "not json"}}, refused_listing),
             ({"pulls": {"body": {}}}, malformed_listing),
             ({"pulls": {"raw": json.dumps([whole]) + "\n[]\n"}}, refused_listing)]
            + [({"pulls": [record]}, malformed_listing) for record in records]
            + [({"pulls": [request(1e300)]}, "unexpected pull-request listing output"),
               ({"listed": failed}, "the events of pull request #40 of run 850 could not be read"),
               ({"listed": {"raw": "not json"}}, refused_events),
               ({"listed": {"raw": json.dumps(merged_events["body"]) + "\n[]\n"}}, refused_events),
               ({"listed": {"body": {}}}, malformed_events),
               ({"listed": {"body": []}}, no_merge),
               ({"listed": {"body": [[{"event": "merged"}], {}]}}, malformed_events),
               ({"listed": {"body": [[{"event": "merged"}, "closed"]]}}, malformed_events),
               ({"listed": {"body": [[{"event": "merged"}, {}]]}}, malformed_events),
               ({"listed": events(["labeled", "closed"])}, no_merge)]):
        rc, output, _reads = outcome(**case)
        malformed.append((rc, cannot in output, note in output, "RESULT: " in output))
    check("ci/match-tree-request-read-fail-closed", malformed, [(2, True, True, False)] * len(malformed))


def main_run(run_id, status, conclusion, sha, event="push", branch="main", path=QUALITY_PATH):
    # A run as the unfiltered listing serves it to --main-health: a workflow_run() named Quality, with
    # the head_branch that read filters on (branch=None omits it; event=None omits the event).
    run = workflow_run(run_id, status, conclusion, "Quality", sha, event=event, path=path)
    if branch is not None:
        run["head_branch"] = branch
    return run


def main_listing(*pages):
    # One --main-health read of the unfiltered listing (see FAKE_GH): each argument is one page's runs.
    total = sum(len(runs) for runs in pages)
    return [{"body": page(list(runs), total)} for runs in pages]


def _main_health_checks(fixture):
    # THE MAIN HEALTH (--main-health [--merge-commit SHA]). Every case reads only pages of the unfiltered
    # listing (calls stays 0: the head_sha query is never made) and resolves no rev (no COMMIT line). Each
    # check holds the case it names and a passing twin that differs from it in the deciding run alone.
    health = ("--main-health",)
    old_sha, new_sha, merge_sha = "a" * 40, "b" * 40, "c" * 40
    green_line = "RESULT: main is green: the newest completed push run "
    red_line = "RESULT: MAIN IS RED: the newest completed push run "
    cannot = "ERROR: cannot evaluate the health of main in {}: ".format(FIXTURE_REPO)
    none_completed = (cannot + "no completed push run of the workflow file " + QUALITY_PATH
                      + " on main is listed")
    advisory_note = ("NOTE: advisory run(s) (a schedule or workflow_dispatch event) of " + QUALITY_PATH
                     + " on main are neither health evidence nor a red signal")
    pending_note = "NOTE: newer push run(s) of " + QUALITY_PATH + " on main are not completed"
    page_prefix = "repos/{}/actions/runs?per_page=100&page=".format(FIXTURE_REPO)

    def outcome(listing, named=None):
        # (exit, head_sha queries, COMMIT line, green line, red line, none-completed line, the deciding
        # run named, every gh call one listing page)
        rc, output, calls = fixture.invoke([], rev=None, extra_args=health, main=[listing])
        return (rc, calls, "COMMIT:" in output, green_line in output, red_line in output,
                none_completed in output,
                named is not None and "push run {} of the workflow file".format(named) in output,
                bool(fixture.gh_argv) and all(argv[:1] == ["api"] and len(argv) == 2
                                              and argv[1].startswith(page_prefix)
                                              for argv in fixture.gh_argv))

    green = (0, 0, False, True, False, False, True, True)
    red = (1, 0, False, False, True, False, True, True)

    # THE API HOST in the main-health read: with --api-host github.com every listing read carries
    # --hostname github.com right after `api` and the verdict is unchanged; without it none does.
    host_reads = []
    for extra in (health + ("--api-host", "github.com"), health):
        rc, output, calls = fixture.invoke([], rev=None, extra_args=extra,
                                           main=[main_listing([main_run(601, "completed", "success", new_sha)])])
        host_reads.append((rc, calls, green_line in output, bool(fixture.gh_argv),
                           all(argv[:3] == ["api", "--hostname", "github.com"] for argv in fixture.gh_argv),
                           any("--hostname" in argv for argv in fixture.gh_argv)))
    check("ci/main-health-api-host-pins-every-read", host_reads,
          [(0, 0, True, True, True, True), (0, 0, True, True, False, False)])
    undecided = (2, 0, False, False, False, True, False, True)
    new_green = main_run(601, "completed", "success", new_sha)
    new_red = main_run(602, "completed", "failure", new_sha)
    old_green = main_run(603, "completed", "success", old_sha)
    old_red = main_run(604, "completed", "failure", old_sha)
    running = main_run(605, "in_progress", None, new_sha)
    other_file_red = main_run(606, "completed", "failure", new_sha, path=".github/workflows/unrelated.yml")
    pull_red = main_run(607, "completed", "failure", new_sha, event="pull_request", branch="merge-train-1")
    dev_red = main_run(608, "completed", "failure", new_sha, branch="dev")

    # Success: the newest completed main push run concluded success (exit 0, naming it), also beside an
    # older red one and beside red runs that are not main push runs (another workflow file, a
    # pull_request run, a push to another branch). Twin: the red case below.
    check("ci/main-health-success-green",
          [outcome(main_listing([new_green]), 601), outcome(main_listing([new_green, old_red]), 601),
           outcome(main_listing([other_file_red, pull_red, dev_red, new_green]), 601)],
          [green] * 3)

    # Red: the newest completed main push run concluded failure or cancelled (exit 1, naming it), an older
    # success beside it rescuing nothing. Twin: the same listing with the newest run green (exit 0).
    new_cancelled = main_run(609, "completed", "cancelled", new_sha)
    check("ci/main-health-red-exit1",
          [outcome(main_listing([new_red, old_green]), 602),
           outcome(main_listing([new_cancelled, old_green]), 609),
           outcome(main_listing([new_green, old_red]), 601)],
          [red, red, green])

    # In progress: a newer main push run still running neither decides nor masks the older completed one,
    # which is named: red stays red (exit 1), and a running run alone cannot evaluate (exit 2). Twin: the
    # older completed run green (exit 0). Each names the running run on its NOTE line.
    in_progress = []
    for listing, named in ((main_listing([running, old_red]), 604),
                           (main_listing([running]), None),
                           (main_listing([running, old_green]), 603)):
        rc, output, calls = fixture.invoke([], rev=None, extra_args=health, main=[listing])
        in_progress.append((rc, calls, pending_note in output, "run 605 on {}: in_progress".format(new_sha)
                            in output, red_line in output, green_line in output,
                            none_completed in output,
                            named is not None and "push run {} of".format(named) in output))
    check("ci/main-health-in-progress-not-deciding", in_progress,
          [(1, 0, True, True, True, False, False, True),
           (2, 0, True, True, False, False, True, False),
           (0, 0, True, True, False, True, False, True)])

    # Missing: no completed main push run in the window cannot evaluate (exit 2): an empty listing, only
    # runs that are not main push runs, and five full pages without one (page 6, which holds a green one,
    # is never read). Twins: the green run on page 5, the last page read, and alone (exit 0).
    filler = [main_run(20000 + index, "completed", "success", old_sha,
                       path=".github/workflows/unrelated.yml") for index in range(500)]
    beyond = main_listing(*[filler[start:start + 100] for start in range(0, 500, 100)], [new_green])
    on_last = main_listing(*[filler[start:start + 100] for start in range(0, 400, 100)],
                           filler[400:499] + [new_green])
    missing = [outcome(main_listing([])), outcome(main_listing([other_file_red, pull_red, dev_red])),
               outcome(beyond) + (fixture.gh_reads("actions/runs?per_page=100&page=6"),
                                  len(fixture.gh_argv)),
               outcome(on_last, 601) + (fixture.gh_reads("actions/runs?per_page=100&page=6"),
                                        len(fixture.gh_argv)),
               outcome(main_listing([new_green]), 601)]
    check("ci/main-health-missing-exit2", missing,
          [undecided, undecided, undecided + (0, 5), green + (0, 5), green])

    # Malformed: a response that is not JSON, a page whose total_count is not a number, a run of the
    # required file with no event or an empty head_branch, any run with no path, a malformed page 2
    # behind a green page 1 (the whole window is read first), and a failed read each cannot evaluate
    # (exit 2) at once, never a verdict. Twin: the well-formed listing (exit 0).
    no_event = main_run(610, "completed", "success", new_sha, event=None)
    no_path = main_run(611, "completed", "success", new_sha, path=None)
    full_first = filler[:99] + [new_green]
    malformed = []
    for listing in ([{"raw": "not json"}],
                    [{"body": {"total_count": "1", "workflow_runs": [new_green]}}],
                    main_listing([no_event]),
                    main_listing([main_run(612, "completed", "success", new_sha, branch="")]),
                    main_listing([new_green, no_path]),
                    main_listing(full_first, [no_path]),
                    [{"error": "gh: HTTP 502"}],
                    main_listing([new_green])):
        rc, output, calls = fixture.invoke([], rev=None, extra_args=health, main=[listing])
        malformed.append((rc, calls, cannot in output, green_line in output))
    check("ci/main-health-malformed-exit2", malformed,
          [(2, 0, True, False)] * 7 + [(0, 0, False, True)])

    # Advisory only: THE ADVISORY RUNS apply as in every mode. A scheduled or manual run of quality.yml on
    # main is named on a NOTE line and never decides, so one alone, even a success, cannot evaluate
    # (exit 2); a failed one is no red signal and a successful one no health evidence. Twins: a failed
    # advisory run newer than a green push run (exit 0), and a green one newer than a red push run (exit 1).
    advisory = []
    for event in ("schedule", "workflow_dispatch"):
        advisory_green = main_run(613, "completed", "success", new_sha, event=event)
        advisory_red = main_run(614, "completed", "failure", new_sha, event=event)
        for listing, named in ((main_listing([advisory_green]), None),
                               (main_listing([advisory_red, old_green]), 603),
                               (main_listing([advisory_green, old_red]), 604)):
            rc, output, calls = fixture.invoke([], rev=None, extra_args=health, main=[listing])
            advisory.append((rc, calls, advisory_note in output, none_completed in output,
                             named is not None and "push run {} of".format(named) in output))
    check("ci/main-health-advisory-only-exit2", advisory,
          [(2, 0, True, True, False), (0, 0, True, False, True), (1, 0, True, False, True)] * 2)

    # Post-merge wait (--merge-commit SHA): bound to that commit's main push runs, re-read every 15
    # seconds until CI_STATUS_TIMEOUT. Not listed, then running, then green: exit 0 after two sleeps.
    # Running, then red: exit 1 at once, loudly. Running at the deadline, or still not listed: exit 2
    # naming the timeout. A red run of another commit never decides, and an advisory failure on the merge
    # commit is no red signal.
    merge_running = main_run(621, "in_progress", None, merge_sha)
    merge_green = main_run(621, "completed", "success", merge_sha)
    merge_red = main_run(621, "completed", "failure", merge_sha)
    merge_advisory_red = main_run(622, "completed", "failure", merge_sha, event="workflow_dispatch")
    waited = []
    for reads, timeout in (([main_listing([old_green]), main_listing([merge_running, old_green]),
                             main_listing([merge_green, old_green])], "900"),
                           ([main_listing([merge_running]), main_listing([merge_red])], "900"),
                           ([main_listing([merge_running])], "30"),
                           ([main_listing([old_green])], "15"),
                           ([main_listing([merge_green, old_red])], "900"),
                           ([main_listing([merge_advisory_red, merge_green])], "900")):
        rc, output, calls = fixture.invoke([], rev=None, extra_args=health + ("--merge-commit", merge_sha),
                                           main=reads, timeout=timeout)
        waited.append((rc, calls, fixture.sleeps, "COMMIT:" in output,
                       "RESULT: main is green at merge commit {}: push run(s) 621 ".format(merge_sha)
                       in output,
                       "RESULT: MAIN IS RED: the push run(s) of the workflow file {} on main for merge "
                       "commit {}".format(QUALITY_PATH, merge_sha) in output and "run 621: failure" in output,
                       "ERROR: cannot evaluate the health of main at merge commit {} in {}: TIMEOUT "
                       "after".format(merge_sha, FIXTURE_REPO) in output))
    check("ci/main-health-merge-commit-wait", waited,
          [(0, 0, [15, 15], False, True, False, False), (1, 0, [15], False, False, True, False),
           (2, 0, [15, 15], False, False, False, True), (2, 0, [15], False, False, False, True),
           (0, 0, [], False, True, False, False), (0, 0, [], False, True, False, False)])

    # The mode's options are validated before any git or API read: a positional rev, --wait,
    # --match-tree, --require-base and --pr with --require-status are refused with --main-health, so is a
    # repeated --main-health; --merge-commit is refused without --main-health, with a short, upper-case or
    # missing id, and when repeated.
    separate = "--main-health is a separate read of main"
    refusals = []
    for rev, extra, needle in (
            ("HEAD", health, separate),
            (None, health + ("--wait",), separate),
            (None, health + ("--match-tree",), separate),
            (None, health + ("--require-base", "main"), separate),
            (None, health + ("--pr", "7", "--require-status", STATUS_CONTEXT), separate),
            (None, health + health, "--main-health is given more than once"),
            (None, ("--merge-commit", merge_sha), "--merge-commit is accepted only with --main-health"),
            (None, health + ("--merge-commit", merge_sha[:7]), "--merge-commit needs the full id"),
            (None, health + ("--merge-commit", "C" * 40), "--merge-commit needs the full id"),
            (None, health + ("--merge-commit",), "--merge-commit needs a merge commit id and none"),
            (None, health + ("--merge-commit", merge_sha, "--merge-commit", merge_sha),
             "--merge-commit is given more than once")):
        rc, output, _calls = fixture.invoke([], rev=rev, extra_args=extra,
                                            main=[main_listing([new_green])])
        refusals.append((rc, fixture.gh_argv == [], fixture.git_argv == [], needle in output))
    check("ci/main-health-option-refusals", refusals, [(2, True, True, True)] * 11)

    green_at_merge = "RESULT: main is green at merge commit {}: push run(s) ".format(merge_sha)
    red_at_merge = ("RESULT: MAIN IS RED: the push run(s) of the workflow file {} on main for merge commit "
                    "{}".format(QUALITY_PATH, merge_sha))
    timed_out = "ERROR: cannot evaluate the health of main at merge commit {} in {}: TIMEOUT after".format(
        merge_sha, FIXTURE_REPO)

    def merge_wait(reads, timeout):
        # (exit, green line, red line, timeout line, sleeps) of one post-merge wait.
        rc, output, _calls = fixture.invoke([], rev=None, extra_args=health + ("--merge-commit", merge_sha),
                                            main=reads, timeout=timeout)
        return (rc, green_at_merge in output, red_at_merge in output, timed_out in output, fixture.sleeps)

    def slow(listing, seconds, key="advance"):
        # The same read, each page taking that long on the fixture clock ("advance") or stalling for
        # that many real seconds ("hang").
        return [dict(entry, **{key: seconds}) for entry in listing]

    # The deadline is checked before a read's result is accepted: a read that ends at or after it is exit
    # 2 naming the timeout, whether it shows the merge commit green or red, and the RESULT line is never
    # printed from it. Twins: the same reads ending before the deadline pass (exit 0) or are red (exit 1).
    check("ci/main-health-merge-commit-late-read-refused",
          [merge_wait([slow(main_listing([merge_green]), 1000)], "900"),
           merge_wait([slow(main_listing([merge_red]), 900)], "900"),
           merge_wait([slow(main_listing([merge_green]), 100)], "900"),
           merge_wait([slow(main_listing([merge_red]), 899)], "900")],
          [(2, False, False, True, []), (2, False, False, True, []),
           (0, True, False, False, []), (1, False, True, False, [])])

    # No sleep runs past the deadline: each is cut to the seconds left, and a deadline reached while
    # sleeping ends the wait (exit 2) without another read, so a run that turns green after it is not
    # accepted. Twins: with time left the same reads pass after one full 15-second sleep.
    check("ci/main-health-merge-commit-sleep-bounded",
          [merge_wait([main_listing([merge_running]), main_listing([merge_green])], "1"),
           merge_wait([main_listing([merge_running])] * 2 + [main_listing([merge_green])], "20"),
           merge_wait([main_listing([merge_running]), main_listing([merge_green])], "900"),
           merge_wait([main_listing([merge_running])] * 2 + [main_listing([merge_green])], "31")],
          [(2, False, False, True, [1]), (2, False, False, True, [15, 5]),
           (0, True, False, False, [15]), (0, True, False, False, [15, 15])])

    # Each page read is bounded by the seconds left: a read that stalls past the deadline is stopped, and
    # the wait exits 2 naming the timeout, well before the stalled read would have answered (green).
    # Twin: a read that answers within the time left passes.
    bounded = []
    for reads, timeout in (([slow(main_listing([merge_green]), 20, "hang")], "2"),
                           ([slow(main_listing([merge_green]), 1, "hang")], "900")):
        started = time.monotonic()
        result = merge_wait(reads, timeout)
        bounded.append(result + (time.monotonic() - started < 15,))
    check("ci/main-health-merge-commit-read-bounded", bounded,
          [(2, False, False, True, [], True), (0, True, False, False, [], True)])

    # Every push run of the merge commit must be completed before a pass: one still running beside a
    # green one keeps the wait going to the deadline (exit 2). Twin: both green (exit 0).
    other_running = main_run(623, "in_progress", None, merge_sha)
    other_green = main_run(623, "completed", "success", merge_sha)
    check("ci/main-health-merge-commit-waits-for-every-run",
          [merge_wait([main_listing([other_running, merge_green])], "30"),
           merge_wait([main_listing([other_green, merge_green])], "30")],
          [(2, False, False, True, [15, 15]), (0, True, False, False, [])])

    def refused_record(listing):
        # (exit, malformed-record line, green line, red line) of a one-shot read.
        rc, output, _calls = fixture.invoke([], rev=None, extra_args=health, main=[listing])
        return (rc, "malformed workflow run record" in output, green_line in output, red_line in output)

    # A push run of the required file whose head_branch is null, or one on main whose status is null, is
    # a malformed record (exit 2), never skipped so that an older green run decides. Twins: the same runs
    # with those fields set (exit 1, red), and a null head_branch on a pull_request run, which is no main
    # push run and stays passed over (exit 0).
    null_status = main_run(631, "completed", "failure", new_sha)
    null_status["status"] = None
    null_branch = main_run(632, "completed", "failure", new_sha, branch=None)
    null_branch["head_branch"] = None
    pull_null_branch = main_run(633, "completed", "failure", new_sha, event="pull_request", branch=None)
    pull_null_branch["head_branch"] = None
    check("ci/main-health-null-fields-exit2",
          [refused_record(main_listing([null_status, old_green])),
           refused_record(main_listing([null_branch, old_green])),
           refused_record(main_listing([main_run(631, "completed", "failure", new_sha), old_green])),
           refused_record(main_listing([main_run(632, "completed", "failure", new_sha), old_green])),
           refused_record(main_listing([pull_null_branch, old_green]))],
          [(2, True, False, False), (2, True, False, False), (1, False, False, True),
           (1, False, False, True), (0, False, True, False)])

    def counted(listing):
        # (exit, incomplete-listing line, green line) of a one-shot read.
        rc, output, _calls = fixture.invoke([], rev=None, extra_args=health, main=[listing])
        return (rc, "incomplete workflow-runs listing" in output, green_line in output)

    # A short page is the listing's end only when total_count equals the runs listed through it, and no
    # page may list more runs than total_count: a truncated page (total_count 500 beside one run) and an
    # overrun (two runs, total_count 1) are exit 2. Twins: a consistent page, and a page shift (a run
    # created between the two page reads repeats the last row and raises total_count by one) reconcile.
    shifted_first = filler[:99] + [new_green]
    check("ci/main-health-count-reconciled",
          [counted([{"body": page([new_green], 500)}]),
           counted([{"body": page([new_green, old_red], 1)}]),
           counted([{"body": page([new_green], 1)}]),
           counted([{"body": page(shifted_first, 150)},
                    {"body": page([new_green] + filler[100:150], 151)}])],
          [(2, True, False), (2, True, False), (0, False, True), (0, False, True)])

    # Only push runs decide: a green pull_request run whose head_branch is main (a fork's main) does not
    # rescue an older red push run (exit 1, naming it). Twin: the same run as a push run (exit 0).
    fork_green = main_run(641, "completed", "success", new_sha, event="pull_request")
    check("ci/main-health-push-event-only",
          [outcome(main_listing([fork_green, old_red]), 604),
           outcome(main_listing([main_run(641, "completed", "success", new_sha), old_red]), 641)],
          [red, green])

    # A run of the required file with no event, or with an empty head_branch, is refused as malformed
    # (exit 2) even beside an older green push run, never skipped. Twin: the same run well formed (exit 1).
    check("ci/main-health-malformed-record-not-skipped",
          [refused_record(main_listing([main_run(651, "completed", "failure", new_sha, event=None),
                                        old_green])),
           refused_record(main_listing([main_run(652, "completed", "failure", new_sha, branch=""),
                                        old_green])),
           refused_record(main_listing([main_run(651, "completed", "failure", new_sha), old_green]))],
          [(2, True, False, False), (2, True, False, False), (1, False, False, True)])

    # --main-health resolves no rev and reads no committer date: its only git call is the origin read.
    # Twin: a plain read of HEAD resolves the rev first.
    fixture.invoke([], rev=None, extra_args=health, main=[main_listing([old_green])])
    health_git = fixture.git_argv
    fixture.invoke([[page([])]])
    plain_git = fixture.git_argv
    check("ci/main-health-no-rev-resolution",
          [health_git == [["remote", "get-url", "--all", "origin"]],
           any(argv[:1] == ["rev-parse"] for argv in plain_git)],
          [True, True])


def _timeout_checks(fixture):
    # THE TIMEOUT. CI_STATUS_TIMEOUT is read once, in every mode, before any git or API read and before
    # any arithmetic: unset or empty means 900; a set value must be a plain decimal integer from 0 to
    # 86400 with no sign, white space or leading zero ("0" itself is accepted); anything else is exit 2
    # with a message that does not echo it, and only the validated number reaches DEADLINE and the TIMEOUT
    # lines. Each check holds the case it names and a twin at its boundary.
    head_sha = fixture.head_sha
    green = workflow_run(101, "completed", "success", "Quality", head_sha)
    merge_sha = "c" * 40
    merge_running = main_run(621, "in_progress", None, merge_sha)
    merge_green = main_run(621, "completed", "success", merge_sha)
    merge_args = ("--main-health", "--merge-commit", merge_sha)
    refusal = ("ERROR: cannot evaluate: CI_STATUS_TIMEOUT must be a whole number of seconds from 0 to "
               "86400, written as decimal digits with no sign, no white space and no leading zero (unset "
               "or empty means 900); its value is not echoed.")
    marker = fixture.repo.parent / "timeout-marker"

    def refused(value, merge=False):
        # (exit, the whole output exactly the refusal line, so the value is not echoed, no gh call, no git
        # call, no marker) of one read under CI_STATUS_TIMEOUT=value: a one-shot read of a green HEAD, or a
        # post-merge wait.
        if merge:
            rc, output, _calls = fixture.invoke([], rev=None, extra_args=merge_args, timeout=value,
                                                main=[main_listing([merge_running])])
        else:
            rc, output, _calls = fixture.invoke([[page([green])]], timeout=value)
        made = marker.exists()
        marker.unlink(missing_ok=True)
        return (rc, output == refusal + "\n", fixture.gh_argv == [], fixture.git_argv == [], not made)

    def merge_wait(value, reads):
        # (exit, green line, TIMEOUT line naming the seconds, sleeps) of one post-merge wait.
        rc, output, _calls = fixture.invoke([], rev=None, extra_args=merge_args, timeout=value, main=reads)
        seconds = "900" if not value else value
        return (rc, "RESULT: main is green at merge commit {}".format(merge_sha) in output,
                "TIMEOUT after {}s; ".format(seconds) in output, fixture.sleeps)

    def slow(listing, seconds):
        return [dict(entry, advance=seconds) for entry in listing]

    refused_row = (2, True, True, True, True)

    # A value that would run a command as shell arithmetic (an array subscript holding a command
    # substitution) is refused before any read and runs nothing: no marker file is created, in the
    # one-shot read and in the post-merge wait whose TIMEOUT line once echoed it.
    check("ci/timeout-command-value-refused",
          [refused("NOW[$(touch {})]".format(marker)),
           refused("0*NOW[$(touch {})]".format(marker), merge=True)],
          [refused_row] * 2)

    # A non-numeric value (a variable name, words, a unit suffix, other notations, a number too long for
    # 64 bits, a value carrying a forged line) is exit 2, cannot evaluate, not a shell error (exit 1).
    check("ci/timeout-non-numeric-refused",
          [refused(value) for value in ("abc", "15 minutes", "900s", "1e3", "0x10", "9" * 30,
                                        "30\nRESULT: main is green", "0*NOW")],
          [refused_row] * 8)

    # A leading zero (which shell arithmetic reads as octal, or refuses for 08) and a sign are refused,
    # never normalised, and so is surrounding white space; the bare "0" twin is accepted.
    check("ci/timeout-leading-zero-or-sign-refused",
          [refused(value) for value in ("010", "08", "00", "+30", "-5", " 30", "30 ")]
          + [fixture.invoke([[page([green])]], timeout="0")[0]],
          [refused_row] * 7 + [0])

    # The default: unset and empty both bound the wait at 900 seconds (a read ending at 899 is accepted,
    # one ending at 900 is the TIMEOUT line naming 900s); a whitespace-only value is not empty and is
    # refused.
    check("ci/timeout-default-900",
          [merge_wait(None, [slow(main_listing([merge_green]), 899)]),
           merge_wait(None, [slow(main_listing([merge_green]), 900)]),
           merge_wait("", [slow(main_listing([merge_green]), 899)]),
           merge_wait("", [slow(main_listing([merge_green]), 900)]),
           refused("  ")],
          [(0, True, False, []), (2, False, True, []), (0, True, False, []), (2, False, True, []),
           refused_row])

    # A valid value is the bound used and the number named: 30 ends a running wait after two sleeps, the
    # upper bound 86400 is accepted and bounds the wait at exactly that, and 86401 is refused.
    check("ci/timeout-valid-value-used",
          [merge_wait("30", [main_listing([merge_running])]),
           merge_wait("86400", [slow(main_listing([merge_green]), 86399)]),
           merge_wait("86400", [slow(main_listing([merge_green]), 86400)]),
           refused("86401")],
          [(2, False, True, [15, 15]), (0, True, False, []), (2, False, True, []), refused_row])


def _finalise_check(got, want):
    # The one check() call site the finalisation cases also drive, inside their nested main(), so a
    # seeded duplicate goes through the real check() without a second source id for the static layer.
    check("ci/finalise-harness-error-keeps-failures", got, want)


def main(report_path=None, run_checks=_run_checks):
    """Run the checks and the reconciliation, then return the exit code by the module docstring's rule.

    An exception or SystemExit that ends the try block, raised anywhere including inside check(), is
    recorded as a harness error; when the try block finishes normally, ending it records nothing beyond
    what the checks and the reconciliation recorded. _report() then prints the result with each print
    and flush of a result line contained on its own, every failure recorded and none raised. The last
    statement computes the code from the records alone: any assertion failure -> 1; else any harness
    error, an uncaught exception or SystemExit included -> 2; else 0. run_checks is replaced only by
    _finalisation_cases(). A report_path arms the execution-report finalizer before the try block, so
    a refused arm exits 2 before any check runs.
    """
    if report_path is not None:
        # The execution report is finalized at interpreter exit, after this run's cleanup
        # (tools/_selftest_exit_report.py); nothing writes it in band.
        _selftest_exit_report.arm(report_path, SUITE_ID, EXECUTED)
    try:
        run_checks()
        _reconcile()
    except BaseException as exc:  # SystemExit and KeyboardInterrupt too: none may skip the report
        _record_uncaught(exc)
    _contained(_report)
    return _exit_code()


def _record_uncaught(exc):
    # Recorded BEFORE any exception text is formatted: str(), repr() and the traceback run the
    # exception's own code, which may raise anything, SystemExit included.
    name = _type_name(exc)
    HARNESS_ERRORS.append("uncaught " + name)
    _contained(_describe_uncaught, name, exc)


def _describe_uncaught(name, exc):
    text = _safe_text(str, exc)
    if text.startswith("<unprintable "):
        text = _safe_text(repr, exc)
    print("SELF-TEST HARNESS ERROR: uncaught {}: {}".format(name, text), file=sys.stderr)
    traceback.print_exception(exc, file=sys.stderr)


def _reconcile():
    # Only a run in which every check was evaluated is reconciled: a check that recorded a harness error
    # never executed, and would also be reported missing.
    if HARNESS_ERRORS:
        return
    expected = _expected_check_ids()
    if expected is None:
        return
    for check_id in sorted(expected - _EXECUTED_SET):
        FAILURES.append("execution-set/missing: {}".format(check_id))
    for check_id in sorted(_EXECUTED_SET - expected):
        FAILURES.append("execution-set/extra: {}".format(check_id))


_PASS_VOID = ("SELF-TEST HARNESS ERROR: the run failed while or after reporting PASS; any PASS line "
              "above is void (cannot evaluate)")
# A line break in the same write as the stdout void text, so that text starts a line of its own even
# when the PASS write stopped mid-line.
_PASS_VOID_STDOUT = "\n" + _PASS_VOID


def _report():
    # Prints the result and computes nothing. Each print and flush is contained on its own, so a fault on
    # one stream does not stop the other stream's output, and a result that cannot be delivered is
    # recorded as a harness error before _exit_code() runs. Output the checks left pending is flushed
    # first: a failure there still turns the verdict, so it runs before the verdict is read.
    _contained(_flush, sys.stdout)
    _contained(_flush, sys.stderr)
    if not FAILURES and not HARNESS_ERRORS:
        _report_pass()
        return
    if FAILURES:
        _contained(print, "SELF-TEST FAIL:")
        for failure in FAILURES:  # each line on its own: a refused line does not stop the next one
            _contained(print, "  - " + failure)
        _contained(_flush, sys.stdout)
        if HARNESS_ERRORS:
            _contained(print, "SELF-TEST HARNESS ERROR: see the labelled errors above; the assertion "
                       "failures make this run a FAIL", file=sys.stderr)
    else:
        _contained(print, "SELF-TEST HARNESS ERROR: see the labelled errors above (cannot evaluate)",
                   file=sys.stderr)
    _contained(_flush, sys.stderr)


def _report_pass():
    # Nothing is recorded yet, and the PASS line's own print and flush are the last steps that can still
    # turn the verdict. If either fails, the run exits 2 and the PASS text may already be out, whole or
    # cut off mid-line, so a void line follows it, best effort, on both streams; on stdout it starts
    # with a line break.
    _contained(print, "SELF-TEST PASS: {} unique checks executed; execution set reconciled against "
               "tools/selftest_checks.toml".format(len(EXECUTED)))
    _contained(_flush, sys.stdout)
    if HARNESS_ERRORS:
        _contained(print, _PASS_VOID_STDOUT)
        _contained(_flush, sys.stdout)
        _contained(print, _PASS_VOID, file=sys.stderr)
        _contained(_flush, sys.stderr)


def _flush(stream):
    if stream is not None:  # a stream closed before the run started is None and has nothing to flush
        stream.flush()


def _exit_code():
    # The single exit-code rule, read from the records only.
    if FAILURES:
        return 1
    if HARNESS_ERRORS:
        return 2
    return 0


class _ExitOnCompare:
    """A got value whose comparison raises SystemExit(0): a SystemExit raised from inside check()."""

    def __ne__(self, other):
        raise SystemExit(0)


class _ExitOnText:
    """An exception argument whose str() and repr() raise SystemExit(0)."""

    def __str__(self):
        raise SystemExit(0)

    __repr__ = __str__


class _UnprintableError(Exception):
    """An exception whose str() raises ValueError; its repr() still works."""

    def __str__(self):
        raise ValueError("seeded formatting fault")


class _UnrepresentableValue:
    """A failing got value whose repr() raises SystemExit(0)."""

    def __repr__(self):
        raise SystemExit(0)


class _ExitOnWrite(io.StringIO):
    """An output stream whose every write raises SystemExit(0)."""

    def write(self, text):
        raise SystemExit(0)


class _FlushFault(io.StringIO):
    """An output stream that keeps what is written and whose flush() raises SystemExit(0) while anything
    is pending: a buffered stream whose delivery fails. Built with pending=True, every flush raises."""

    def __init__(self, pending=False):
        super().__init__()
        self.pending = pending

    def write(self, text):
        self.pending = True
        return super().write(text)

    def flush(self):
        if self.pending:
            raise SystemExit(0)


class _SeededStream(io.StringIO):
    """An output stream with seeded faults, each raising SystemExit(0). A write whose text contains
    refuse raises and keeps nothing; with times set, only the first times such writes do. A buffered
    stream holds written text until flush() delivers it, and getvalue() returns the delivered text only:
    the first flush_faults flushes with text held raise and deliver nothing, keeping it held."""

    def __init__(self, refuse=None, times=None, buffered=False, flush_faults=0):
        super().__init__()
        self.refuse, self.times, self.buffered, self.flush_faults = refuse, times, buffered, flush_faults
        self.held = []

    def write(self, text):
        if self.refuse is not None and self.refuse in text and self.times != 0:
            if self.times is not None:
                self.times -= 1
            raise SystemExit(0)
        if self.buffered:
            self.held.append(text)
            return len(text)
        return super().write(text)

    def flush(self):
        if self.held and self.flush_faults:
            self.flush_faults -= 1
            raise SystemExit(0)
        super().write("".join(self.held))
        self.held.clear()


class _FaultingPath:
    """A manifest path whose os.fspath() raises: an uncaught exception during the reconciliation."""

    def __fspath__(self):
        raise RuntimeError("seeded reconciliation fault")


class _UnprintablePath:
    """A manifest path that names a missing file and whose str() raises SystemExit(0)."""

    def __init__(self, path):
        self.path = path

    def __fspath__(self):
        return self.path

    def __str__(self):
        raise SystemExit(0)


class _NamelessType(type):
    """A metaclass whose classes' __name__ raises SystemExit(0)."""

    @property
    def __name__(cls):
        raise SystemExit(0)


class _NamelessError(Exception, metaclass=_NamelessType):
    """An exception whose type name cannot be read."""


# Run by _finalisation_cases() in a child: the real main() and _end(), with a stdout whose writes go
# straight to the pipe and whose every flush raises once anything has been written, as the flush of a
# buffered stream whose delivery fails does.
_END_DRIVER = """import os
import sys

sys.path.insert(0, sys.argv[1])
import selftest_ci_status as selftest


class Output:
    pending = False

    def write(self, text):
        self.pending = True
        os.write(1, text.encode("utf-8"))
        return len(text)

    def flush(self):
        if self.pending:
            raise OSError(5, "seeded flush fault")


selftest.CHECKS_MANIFEST = sys.argv[2]
sys.stdout = Output()
selftest._end(selftest.main(None, lambda: selftest._finalise_check(0, 0)))
"""


def _pass_state(text):
    # Read line by line, as a reader of stdout would: "none": no line holds PASS text; "void": a later
    # line than the last one that does is exactly the void line; "pass": no such line follows it.
    lines = text.split("\n")
    marks = [at for at, line in enumerate(lines) if "SELF-TEST PASS" in line]
    if not marks:
        return "none"
    return "void" if _PASS_VOID in lines[marks[-1] + 1:] else "pass"


def _finalisation_cases():
    """Run a nested main() on seeded state per case.

    Return (results, wants): per case, the exit code, the expected stdout and stderr texts that are
    absent, the stdout PASS state (see _pass_state) and whether stderr holds a PASS text, against the
    case's code, nothing absent, its PASS state and False. A buffered stream's text is what its flushes
    delivered. Every unsuccessful case expects no PASS text, or one followed by the void line where the
    PASS line's own delivery fails. The last case runs the real main() and _end() in a child whose
    stdout cannot flush.
    """
    global CHECKS_MANIFEST
    saved = (list(FAILURES), list(HARNESS_ERRORS), list(EXECUTED), set(_EXECUTED_SET), CHECKS_MANIFEST)
    own = "ci/finalise-harness-error-keeps-failures"
    seeded = "seeded/assertion: got 1, want 2"
    duplicate = "{}: got 'duplicate', want 'wanted'".format(own)

    def passes():
        _finalise_check(0, 0)

    def duplicated():
        _finalise_check(0, 0)
        _finalise_check("duplicate", "wanted")

    def duplicated_passing():
        _finalise_check(0, 0)
        _finalise_check(0, 0)

    def unrepresentable():
        _finalise_check(_UnrepresentableValue(), 0)

    def recorded():
        _finalise_check(0, 0)
        harness_error("seeded/not-evaluated", "seeded harness error")

    def exits():
        _finalise_check(_ExitOnCompare(), 0)

    def raises():
        _finalise_check(0, 0)
        raise subprocess.TimeoutExpired("fixture", 30)

    def exits_on_text():
        _finalise_check(0, 0)
        raise RuntimeError(_ExitOnText())

    def unprintable():
        _finalise_check(0, 0)
        raise _UnprintableError()

    def nameless():
        _finalise_check(0, 0)
        raise _NamelessError()

    def noisy_out():
        _finalise_check(0, 0)
        print("seeded check output")

    def noisy_err():
        _finalise_check(0, 0)
        print("seeded check output", file=sys.stderr)

    faults = {"write": _ExitOnWrite, "flush": _FlushFault, "flush-always": lambda: _FlushFault(True),
              "closed": lambda: None,
              "newline-once": lambda: _SeededStream(refuse="\n", times=1),
              "refuse-header": lambda: _SeededStream(refuse="SELF-TEST FAIL"),
              "refuse-seeded": lambda: _SeededStream(refuse="  - " + seeded),
              "refuse-summary-buffered": lambda: _SeededStream(refuse="see the labelled errors",
                                                               buffered=True),
              "refuse-void-buffered": lambda: _SeededStream(refuse=_PASS_VOID, buffered=True),
              "buffered": lambda: _SeededStream(buffered=True),
              "buffered-flush-once": lambda: _SeededStream(buffered=True, flush_faults=1)}
    void = [_PASS_VOID]
    failed = "diagnostic output failed: SystemExit"
    both_fail = "the assertion failures make this run a FAIL"

    results, wants = [], []
    try:
        with tempfile.TemporaryDirectory(prefix="ci-status-finalise-") as raw:
            base = Path(raw)

            def manifest(name, ids=None, text=None):
                path = base / name
                if text is None:
                    text = "[[suite]]\nid = {}\nexpected-check-ids = {}\n".format(
                        json.dumps(SUITE_ID), json.dumps(ids))
                path.write_text(text, encoding="utf-8")
                return path

            own_only = manifest("own.toml", [own])
            never_run = manifest("never-run.toml", [own, "seeded/never-run"])
            not_evaluated = manifest("not-evaluated.toml", [own, "seeded/not-evaluated"])
            scalar_suite = manifest("scalar-suite.toml", text="suite = 1\n")
            absent = base / "absent" / "selftest_checks.toml"
            exit_text = "uncaught RuntimeError: <unprintable RuntimeError>"
            value_text = "uncaught _UnprintableError: _UnprintableError()"
            unprintable_path = _UnprintablePath(str(absent))
            # (seed a failure first?, checks run, manifest, code, stdout texts, stderr texts,
            # and optionally "stream:fault" from faults, several joined by "+", then the stdout PASS state
            # when not the default: "pass" for code 0, else "none")
            for fail, run, path, code, out_texts, err_texts, *faulting in (
                    (False, passes, own_only, 0, ["SELF-TEST PASS"], []),
                    (True, passes, own_only, 1, [seeded], []),
                    (True, recorded, own_only, 1, [seeded], ["seeded/not-evaluated"]),
                    (False, recorded, not_evaluated, 2, [], ["seeded/not-evaluated"]),
                    (True, duplicated, own_only, 1, [seeded, duplicate],
                     [own + ": duplicate check id"]),
                    (False, duplicated_passing, own_only, 2, [], [own + ": duplicate check id"]),
                    (False, unrepresentable, own_only, 1,
                     [own + ": got <unprintable _UnrepresentableValue>, want 0"], []),
                    (False, passes, never_run, 1, ["execution-set/missing: seeded/never-run"], []),
                    (True, passes, absent, 1, [seeded], ["cannot read"]),
                    (False, passes, absent, 2, [], ["cannot read"]),
                    (True, passes, scalar_suite, 1, [seeded], ["missing or malformed suite"]),
                    (False, passes, scalar_suite, 2, [], ["missing or malformed suite"]),
                    (True, exits, own_only, 1, [seeded], ["uncaught SystemExit: 0"]),
                    (False, exits, own_only, 2, [], ["uncaught SystemExit: 0"]),
                    (True, raises, own_only, 1, [seeded], ["uncaught TimeoutExpired"]),
                    (True, passes, _FaultingPath(), 1, [seeded], ["uncaught RuntimeError"]),
                    (False, passes, _FaultingPath(), 2, [], ["uncaught RuntimeError"]),
                    (True, exits_on_text, own_only, 1, [seeded], [exit_text]),
                    (False, exits_on_text, own_only, 2, [], [exit_text]),
                    (True, unprintable, own_only, 1, [seeded], [value_text]),
                    (False, unprintable, own_only, 2, [], [value_text]),
                    # The PASS print fails: the void line still reaches stderr.
                    (False, passes, own_only, 2, [], [failed] + void, "stdout:write"),
                    (True, passes, own_only, 1, [], [failed], "stdout:write"),
                    (True, recorded, own_only, 1, [], ["seeded/not-evaluated", both_fail],
                     "stdout:write"),
                    (False, raises, own_only, 2, [], [], "stderr:write"),
                    (False, duplicated, own_only, 1, [duplicate], [], "stderr:write"),
                    (False, nameless, own_only, 2, [], ["uncaught <unnamed type>"]),
                    (False, passes, unprintable_path, 2, [],
                     ["cannot read <unprintable _UnprintablePath>: [Errno 2]"]),
                    # The PASS line's own flush fails: exit 2, and the void line follows the PASS text.
                    (False, passes, own_only, 2, void, [failed] + void, "stdout:flush", "void"),
                    # Output the checks left pending cannot be flushed: no PASS line at all.
                    (False, noisy_out, own_only, 2, [], [failed, "(cannot evaluate)"],
                     "stdout:flush"),
                    # The last stderr flush is attempted too: its failure follows the summary line.
                    (False, noisy_err, own_only, 2, [],
                     ["(cannot evaluate)\nSELF-TEST HARNESS ERROR: " + failed], "stderr:flush"),
                    # The failure list cannot flush: the stderr summary line still follows.
                    (True, passes, own_only, 1, [seeded], [failed, both_fail], "stdout:flush"),
                    # A failing stderr flush, pending or not, does not stop the failure list on stdout.
                    (True, duplicated, own_only, 1, [seeded, duplicate],
                     [own + ": duplicate check id", both_fail], "stderr:flush"),
                    (True, passes, own_only, 1, [seeded], [failed], "stderr:flush-always"),
                    # A stdout closed before the run discards the PASS line; the code is still 0.
                    (False, passes, own_only, 0, [], [], "stdout:closed", "none"),
                    # The PASS line's line break is refused after its text was written: the void line
                    # still starts a line of its own.
                    (False, passes, own_only, 2, [], [failed] + void, "stdout:newline-once", "void"),
                    # A refused FAIL header or failure line does not stop the failure lines after it.
                    (True, passes, own_only, 1, ["  - " + seeded], [failed, both_fail],
                     "stdout:refuse-header"),
                    (True, duplicated, own_only, 1, ["SELF-TEST FAIL:\n", duplicate],
                     [failed, both_fail], "stdout:refuse-seeded"),
                    # A refused stderr summary line does not stop the last stderr flush delivering the
                    # diagnostic that records it, in either branch.
                    (True, recorded, own_only, 1, [seeded], ["seeded/not-evaluated", failed],
                     "stderr:refuse-summary-buffered"),
                    (False, recorded, not_evaluated, 2, [], ["seeded/not-evaluated", failed],
                     "stderr:refuse-summary-buffered"),
                    # Buffered streams: each result line reaches the reader only through its flush.
                    (False, passes, own_only, 0, ["SELF-TEST PASS"], [], "stdout:buffered"),
                    (True, passes, own_only, 1, ["SELF-TEST FAIL:\n  - " + seeded], [],
                     "stdout:buffered"),
                    (False, recorded, not_evaluated, 2, [], ["(cannot evaluate)"],
                     "stderr:buffered"),
                    (True, recorded, own_only, 1, [seeded], [both_fail], "stderr:buffered"),
                    # The PASS flush fails once: the void line's own flush delivers both lines.
                    (False, passes, own_only, 2, void, [failed] + void, "stdout:buffered-flush-once",
                     "void"),
                    # The stderr void line reaches the reader only through the last stderr flush.
                    (False, passes, own_only, 2, [], [failed] + void,
                     "stdout:write+stderr:buffered"),
                    # A refused stderr void line does not stop the last stderr flush.
                    (False, passes, own_only, 2, void, [failed],
                     "stdout:flush+stderr:refuse-void-buffered", "void")):
                FAILURES[:] = [seeded] if fail else []
                HARNESS_ERRORS[:] = []
                EXECUTED[:] = []
                _EXECUTED_SET.clear()
                CHECKS_MANIFEST = path
                streams = {"stdout": io.StringIO(), "stderr": io.StringIO()}
                if faulting:
                    for spec in faulting[0].split("+"):
                        stream, _, fault = spec.partition(":")
                        streams[stream] = faults[fault]()
                out, err = streams["stdout"], streams["stderr"]
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    try:
                        got = main(None, run)
                    except BaseException as exc:  # anything escaping main() is a failure here
                        got = ("escaped", type(exc).__name__)
                out_text = "" if out is None else out.getvalue()
                err_text = "" if err is None else err.getvalue()
                results.append((got, [text for text in out_texts if text not in out_text],
                                [text for text in err_texts if text not in err_text],
                                _pass_state(out_text), "SELF-TEST PASS" in err_text))
                state = faulting[1] if len(faulting) > 1 else "pass" if code == 0 else "none"
                wants.append((code, [], [], state, False))

            # The os._exit() ending: a child runs the real main() and _end() on a passing run whose stdout
            # cannot flush. The exit-time flush of sys.exit() would end it with 120 instead of 2.
            driver = base / "end_driver.py"
            driver.write_text(_END_DRIVER, encoding="utf-8")
            child = subprocess.run(
                [sys.executable, "-I", "-B", str(driver), str(ROOT / "tools"), str(own_only)],
                capture_output=True, text=True, env={"PATH": SYSTEM_PATH}, timeout=120, check=False)
            results.append((child.returncode, [text for text in void if text not in child.stdout],
                            [text for text in ["diagnostic output failed: OSError"]
                             if text not in child.stderr],
                            _pass_state(child.stdout), "SELF-TEST PASS" in child.stderr))
            wants.append((2, [], [], "void", False))
    finally:
        FAILURES[:], HARNESS_ERRORS[:], EXECUTED[:] = saved[0], saved[1], saved[2]
        _EXECUTED_SET.clear()
        _EXECUTED_SET.update(saved[3])
        CHECKS_MANIFEST = saved[4]
    return results, wants


def _parse_argv(argv):
    if not argv:
        return None
    if len(argv) == 2 and argv[0] == "--execution-report" and os.path.isabs(argv[1]):
        return argv[1]
    print("usage: selftest_ci_status.py [--execution-report ABS_PATH] "
          "(the report path must be absolute)", file=sys.stderr)
    sys.exit(2)


def _end(code, report_path=None):
    # A run that armed the execution-report finalizer ends through exit_with(), which records the code
    # main() computed and raises it; at interpreter exit the finalizer flushes both streams and writes
    # the report, and every refusal of the finalizer (a stream it cannot flush included) ends the run
    # with 2 and no report (tools/_selftest_exit_report.py). os._exit would skip the finalizer.
    if report_path is not None:
        _selftest_exit_report.exit_with(code)
    # Any other run: os._exit, because _report() has flushed both streams or recorded each flush that
    # failed, and the interpreter's exit-time flush must not replace the code main() computed (a failing
    # final flush would otherwise end the run with 120). _finalisation_cases() runs this ending in a
    # child whose stdout cannot flush.
    os._exit(code)


if __name__ == "__main__":
    _REPORT_PATH = _parse_argv(sys.argv[1:])
    _end(main(_REPORT_PATH), _REPORT_PATH)
