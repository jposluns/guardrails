#!/usr/bin/env python3
"""Owed-work reader: list every working branch with its current head and the head named by the last
verify dispatch for it whose task the dispatch ledger shows as read back, and report the branches that
owe a review by that rule, from git, the hook-written dispatch ledger and one append-only log the
orchestrator writes. The reporting modes write nothing. This version judges the branch review rule
only: it is not a full inventory of owed work (pull request state, such as a branch with no pull
request, is not read).

  orch_reconcile.py [--root PATH]          a table; exit 0 no branch owes a review by the branch rule,
                                           1 a branch owes one, 2 cannot evaluate
  orch_reconcile.py [--root PATH] --json   the same as one deterministic JSON object, same exits
  orch_reconcile.py --self-test            the reader's own vectors, and a set of reverts each of which
                                           must turn exactly its named check red
  any other argument list is refused with exit 2

--root defaults to the repository this file is installed in, and must be the top of a git work tree; a
given --root is resolved through symbolic links first.
Configuration is the "reconcile" key of the orchestration registry (.aiqt/orchestration.local.json or
.aiqt/orchestration.json, read through the hook library's own loader); with no registry, or no such key,
the reader is NOT CONFIGURED and exits 2. The key holds exactly:
  log               the owed-work log the orchestrator appends to (an absolute path, or one relative to
                    the root); it must exist: a 0-byte file is the explicit first run
  integration_refs  a non-empty list of full ref names (refs/...) excluded from the branch list by exact
                    name, never by prefix; each must resolve to a commit
Any other member is refused (exit 2). The dispatch ledger is <state_dir>/dispatch-ledger.jsonl, the state
directory the hook library resolves from the same registry; it must exist.

THE LOG is UTF-8, one fact per line, each line ended by LF (no CR anywhere, no blank line), fields
separated by single spaces, a UTC timestamp as the second field in exactly the form
YYYY-MM-DDTHH:MM:SSZ or YYYY-MM-DDTHH:MM:SS.ffffffZ (1 to 6 fraction digits; no other offset):
  DISPATCH <ts> <task_id> fix|verify <ref> <input_commit>
  APPLIED <ts> <task_id> <sha256> <commit>
  SET-ASIDE <ts> <task_id> <sha256> <reason ...>
  SUPERSEDED <ts> <task_id> <sha256> <by_task_id>
  PR-STEP <ts> <number> <head_commit> continue|wait|close <text ...>
Every line form is parsed and checked; this version judges only the branch rule from DISPATCH lines.
A task id is 1 to 128 ASCII characters, a letter or digit first, then letters, digits, '.', '_', ':' or
'-'. A ref is a full ref name under refs/ that git check-ref-format accepts (no '..', '@{', '//',
control character, space, '~', '^', ':', '?', '*', '[' or backslash; no component starting with '.' or
ending in '.lock'; not ending in '/' or '.'; non-ASCII letters are allowed).
A sha256 is 64 lowercase hex digits. A commit is a full 40 or 64 hex digit id; every DISPATCH and
APPLIED commit must resolve to a commit in the repository (a PR-STEP head is a forge head and is checked
for shape only).

THE BRANCH RULE: every ref under refs/heads/ that is not an integration ref is a working branch. Its
reviewed head is the input_commit of the last DISPATCH verify line naming that ref whose task finished; a
task is finished when its last launch or complete row in the dispatch ledger is a complete row. The
branch owes a review when it has no reviewed head or its current head differs from it. A complete row
records only that TaskOutput was called with the task id (the hook writes it without reading the call's
result), so "reviewed" means the verify task was read back, not that its review finished or passed; the
reader cannot show more from its inputs, and this is a disclosed residual below.

CANNOT EVALUATE (exit 2), named on stderr as "CANNOT EVALUATE: <input>: line <n>: <reason>" where there
is a line: no registry, a bad registry, no reconcile key or a bad member; a configured path or state
directory that cannot name a file (a NUL or a character the filesystem cannot encode); an absent,
unreadable, non-regular (a FIFO or device is opened without blocking and refused) or malformed log or
dispatch ledger (a ledger line that is not strict JSON: NaN, Infinity, a duplicate member or nesting too
deep to parse; a launch or complete row without a string task_id or a parseable ts, a launch without a
boolean wake, or a task id outside the rule above; rows for other events are ignored, as the hook library
ignores them); a commit id that does not resolve; a missing integration ref; a root that is not the top
of a git work tree; any git failure. A missing input is never read as nothing owed.

READ-ONLY: the reporting modes read files and run only `git rev-parse` and `git for-each-ref` (any other
subcommand raises before git starts), with every GIT_ variable removed, GIT_OPTIONAL_LOCKS=0, commit
grafts and replacement objects disabled and the automatic-maintenance keys pinned off; the hook library
is imported only after bytecode writing is turned off.

RESIDUALS: the log is not tamper-resistant (the orchestrator owns it); hostile symbolic links in
configured paths are not defended against; no input has a size limit; only the session holding the
lease writes the dispatch ledger, so dispatches from other sessions are not seen; a task whose output
is never read through TaskOutput never finishes; a task read through TaskOutput finishes whatever the
read returned (a still-running or failed verify counts as reviewed); clock skew between the hook's
timestamps and the log's is not corrected; a pruned commit named in the log is cannot-evaluate until the
log is corrected; the hook creates the dispatch ledger only on its first append, so a fresh setup is
cannot-evaluate until the operator creates a 0-byte ledger.

The entry line runs an inline copy of the canonical child-status guard (opf/tools/_child_status.py) before
main(), since the reader reads git's exit statuses.
  An interpreter older than Python 3.14 that can start this file is refused at exit 2 before anything
  runs. One that cannot start it fails with Python's own error first, and that exit is Python's.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: orch_reconcile.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import json
import os
import re
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOKS_DIR = ROOT / ".aiqt" / "core" / "hooks" / "scripts"
GIT_TIMEOUT = 60
GIT_SUBCOMMANDS = ("rev-parse", "for-each-ref")
CONFIG_KEYS = ("log", "integration_refs")
LEDGER_NAME = "dispatch-ledger.jsonl"
TASK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
COMMIT_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
LOG_TS_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?Z")
REF_FORBIDDEN = frozenset(" ~^:?*[\\\x7f") | frozenset(chr(c) for c in range(32))
NUMBER_RE = re.compile(r"[1-9][0-9]{0,18}")
# verb: (the fixed field count, or the least count when the last field is free text)
LOG_FORMS = {"DISPATCH": (6, False), "APPLIED": (5, False), "SET-ASIDE": (5, True),
             "SUPERSEDED": (5, False), "PR-STEP": (6, True)}
DISPATCH_KINDS = ("fix", "verify")
PR_STEPS = ("continue", "wait", "close")


class CannotEvaluate(Exception):
    """An input the reader cannot judge; the run exits 2 naming it, never an empty report."""


def valid_ref(ref):
    """True when ref is a full ref name under refs/ that git check-ref-format accepts (its rules 1 to
    10, without --allow-onelevel, --refspec-pattern or --normalize)."""
    if not isinstance(ref, str) or not ref.startswith("refs/") or ref.endswith(("/", ".")):
        return False
    if ".." in ref or "@{" in ref or ref == "@" or any(ch in REF_FORBIDDEN for ch in ref):
        return False
    return all(part and not part.startswith(".") and not part.endswith(".lock") for part in ref.split("/"))


def _strict_pairs(pairs):
    """A JSON object's members, refusing a duplicate name (json.loads keeps the last one by default)."""
    names = [name for name, _value in pairs]
    if len(set(names)) != len(names):
        raise ValueError("duplicate member name")
    return dict(pairs)


def _refuse_constant(name):
    raise ValueError("non-JSON constant {}".format(name))


def strict_json(text):
    """json.loads that refuses NaN, Infinity, -Infinity and duplicate member names, and reports nesting
    too deep for the parser as ValueError instead of RecursionError."""
    try:
        return json.loads(text, parse_constant=_refuse_constant, object_pairs_hook=_strict_pairs)
    except RecursionError:
        raise ValueError("nesting too deep") from None


def _no_bytecode():
    """Reporting writes nothing, and -I does not imply -B: the hook library is imported only after this."""
    sys.dont_write_bytecode = True


def _hooks():
    """The hook library, for its registry loader, its path and state-directory resolvers and its
    timestamp parser."""
    _no_bytecode()
    if str(HOOKS_DIR) not in sys.path:
        sys.path.insert(0, str(HOOKS_DIR))
    try:
        import aiqt_hooks
    except Exception as exc:  # an import failure of any kind is a cannot-evaluate, never a crash
        raise CannotEvaluate("the hook library {} cannot be imported: {}: {}".format(
            HOOKS_DIR / "aiqt_hooks.py", type(exc).__name__, exc)) from None
    return aiqt_hooks


def _git_env():
    """Every GIT_ variable dropped, optional locks off and commit grafts disabled; replace refs are
    disabled by --no-replace-objects in _git."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_GRAFT_FILE"] = os.devnull
    return env


def _git(repo, *args):
    """(returncode, stdout bytes) of one read-only git subcommand; a subcommand outside GIT_SUBCOMMANDS
    raises before git starts, and a git that cannot start is cannot-evaluate. The automatic-maintenance
    keys are pinned off in option position although every call is a read."""
    if not args or args[0] not in GIT_SUBCOMMANDS:
        raise CannotEvaluate("git subcommand {!r} is not one this reader runs".format(args[:1]))
    try:
        proc = subprocess.run(["git", "--literal-pathspecs", "--no-replace-objects", "-c", "gc.auto=0",
                               "-c", "gc.autoDetach=false", "-c", "maintenance.auto=false",
                               "-c", "log.showSignature=false", "-C", str(repo)]
                              + list(args), capture_output=True, env=_git_env(), timeout=GIT_TIMEOUT, check=False)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("git could not run: {}".format(exc)) from None
    return proc.returncode, proc.stdout


def require_toplevel(root):
    code, out = _git(root, "rev-parse", "--show-toplevel")
    top = out.decode("utf-8", "surrogateescape").rstrip("\n")
    if code != 0 or not top or os.path.realpath(top) != os.path.realpath(root):
        raise CannotEvaluate("{}: not the top of a git work tree".format(root))


def resolve_commit(root, oid, where):
    code, out = _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", oid + "^{commit}")
    if code != 0:
        raise CannotEvaluate("{}: {!r} does not resolve to a commit".format(where, oid))
    return out.decode("ascii", "replace").strip()


def branch_heads(root, integration_refs):
    """[(ref, head)] for every ref under refs/heads/ not named exactly in integration_refs, sorted."""
    code, out = _git(root, "for-each-ref", "--format=%(refname)%00%(objectname)", "refs/heads/")
    if code != 0:
        raise CannotEvaluate("{}: git for-each-ref failed".format(root))
    heads = []
    for line in out.decode("utf-8", "surrogateescape").splitlines():
        ref, sep, oid = line.partition("\0")
        if not sep or not COMMIT_RE.fullmatch(oid):
            raise CannotEvaluate("{}: git for-each-ref gave an unreadable line {!r}".format(root, line))
        if ref in integration_refs:
            continue
        heads.append((ref, oid))
    return sorted(heads)


def _read_bytes(path, what):
    """The bytes of a regular file, or None when it is absent. The open never blocks (O_NONBLOCK, so a
    FIFO with no writer is refused by the regular-file check, not waited on), and a path that cannot
    name a file (a NUL, or a character the filesystem encoding cannot encode) is cannot-evaluate."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise CannotEvaluate("{} {!r}: unusable ({}: {})".format(what, path, type(exc).__name__, exc)) from None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise CannotEvaluate("{} {}: not a regular file".format(what, path))
        os.set_blocking(fd, True)
        with os.fdopen(fd, "rb", closefd=False) as handle:
            return handle.read()
    except OSError as exc:
        raise CannotEvaluate("{} {}: unreadable ({})".format(what, path, type(exc).__name__)) from None
    finally:
        os.close(fd)


def _lines(data, path, what):
    """The decoded lines of an LF-ended UTF-8 file; a 0-byte file has none."""
    if not data:
        return []
    where = "{} {}".format(what, path)
    if b"\r" in data:
        line = data[:data.index(b"\r")].count(b"\n") + 1
        raise CannotEvaluate("{}: line {}: a carriage return".format(where, line))
    try:
        text = data.decode("utf-8", "strict")
    except UnicodeDecodeError as exc:
        line = data[:exc.start].count(b"\n") + 1
        raise CannotEvaluate("{}: line {}: not UTF-8".format(where, line)) from None
    if not text.endswith("\n"):
        raise CannotEvaluate("{}: line {}: no LF at the end".format(where, text.count("\n") + 1))
    return text[:-1].split("\n")


def _config(root, hooks):
    status, reg = hooks._orch_registry(root)
    if status == "absent":
        raise CannotEvaluate("registry: NOT CONFIGURED: no .aiqt/orchestration.local.json or "
                             ".aiqt/orchestration.json under {}".format(root))
    if status != "ok":
        raise CannotEvaluate("registry: {}".format(reg))
    cfg = reg.get("reconcile")
    if cfg is None:
        raise CannotEvaluate("registry: NOT CONFIGURED: no reconcile key")
    if not isinstance(cfg, dict):
        raise CannotEvaluate("registry: reconcile is not an object")
    unknown = sorted(set(cfg) - set(CONFIG_KEYS))
    missing = [k for k in CONFIG_KEYS if k not in cfg]
    if unknown or missing:
        raise CannotEvaluate("registry: reconcile: unknown member(s) {} missing member(s) {}".format(
            unknown, missing))
    log = hooks._orch_path(root, cfg["log"])
    if log is None:
        raise CannotEvaluate("registry: reconcile.log is not a non-empty string")
    refs = cfg["integration_refs"]
    if not isinstance(refs, list) or not refs or not all(
            valid_ref(r) for r in refs) or len(set(refs)) != len(refs):
        raise CannotEvaluate("registry: reconcile.integration_refs is not a non-empty list of distinct "
                             "full ref names")
    problem = hooks._orch_state_dir_problem(root, reg)
    if problem is not None:
        raise CannotEvaluate("registry: state directory: {}".format(problem))
    ledger = os.path.join(hooks._state_dir_from_registry(root, reg), LEDGER_NAME)
    return {"log": log, "integration_refs": tuple(refs), "ledger": ledger}


def _field_errors(verb, fields, parse_utc):
    """The first reason the fields of one log line are malformed, or None."""
    if not LOG_TS_RE.fullmatch(fields[1]) or parse_utc(fields[1]) is None:
        return "timestamp {!r} is not a UTC YYYY-MM-DDTHH:MM:SS[.ffffff]Z time".format(fields[1])
    if verb == "PR-STEP":
        if not NUMBER_RE.fullmatch(fields[2]):
            return "pull request number {!r} is not a positive integer".format(fields[2])
        if not COMMIT_RE.fullmatch(fields[3]):
            return "head {!r} is not a full commit id".format(fields[3])
        if fields[4] not in PR_STEPS:
            return "step {!r} is not one of {}".format(fields[4], "/".join(PR_STEPS))
        return None
    if not TASK_ID_RE.fullmatch(fields[2]):
        return "task id {!r} is outside the task id rule".format(fields[2])
    if verb == "DISPATCH":
        if fields[3] not in DISPATCH_KINDS:
            return "kind {!r} is not fix or verify".format(fields[3])
        if not valid_ref(fields[4]):
            return "ref {!r} is not a full ref name".format(fields[4])
        if not COMMIT_RE.fullmatch(fields[5]):
            return "input commit {!r} is not a full commit id".format(fields[5])
        return None
    if not SHA256_RE.fullmatch(fields[3]):
        return "output digest {!r} is not a sha256".format(fields[3])
    if verb == "APPLIED" and not COMMIT_RE.fullmatch(fields[4]):
        return "commit {!r} is not a full commit id".format(fields[4])
    if verb == "SUPERSEDED" and not TASK_ID_RE.fullmatch(fields[4]):
        return "superseding task id {!r} is outside the task id rule".format(fields[4])
    return None


def read_log(path, parse_utc):
    """[(line number, fields)] of the owed-work log; an absent file is cannot-evaluate, a 0-byte file is
    the explicit first run."""
    data = _read_bytes(path, "log")
    if data is None:
        raise CannotEvaluate("log {}: absent".format(path))
    entries = []
    for number, line in enumerate(_lines(data, path, "log"), 1):
        fields = line.split(" ")
        verb = fields[0]
        where = "log {}: line {}".format(path, number)
        if verb not in LOG_FORMS:
            raise CannotEvaluate("{}: unknown verb {!r}".format(where, verb))
        count, free = LOG_FORMS[verb]
        if len(fields) < count or (not free and len(fields) != count) or "" in fields:
            raise CannotEvaluate("{}: {} takes {}{} single-space separated fields, got {!r}".format(
                where, verb, "at least " if free else "", count, line))
        reason = _field_errors(verb, fields, parse_utc)
        if reason is not None:
            raise CannotEvaluate("{}: {}".format(where, reason))
        entries.append((number, fields))
    return entries


def read_dispatch_ledger(path, parse_utc):
    """{task_id: last event} over the launch and complete rows, in file order; the file must exist."""
    data = _read_bytes(path, "dispatch ledger")
    if data is None:
        raise CannotEvaluate("dispatch ledger {}: absent".format(path))
    last = {}
    for number, line in enumerate(_lines(data, path, "dispatch ledger"), 1):
        where = "dispatch ledger {}: line {}".format(path, number)
        try:
            row = strict_json(line)
        except ValueError as exc:
            raise CannotEvaluate("{}: not JSON ({})".format(where, exc)) from None
        if not isinstance(row, dict):
            raise CannotEvaluate("{}: not a JSON object".format(where))
        event = row.get("event")
        if event not in ("launch", "complete"):
            continue
        task = row.get("task_id")
        if not isinstance(task, str) or parse_utc(row.get("ts")) is None \
                or (event == "launch" and not isinstance(row.get("wake"), bool)):
            raise CannotEvaluate("{}: a {} row without a string task_id, a parseable ts{}".format(
                where, event, " or a boolean wake" if event == "launch" else ""))
        if not TASK_ID_RE.fullmatch(task):
            raise CannotEvaluate("{}: task id {!r} is outside the task id rule".format(where, task))
        last[task] = event
    return last


def evaluate(root):
    """(code, report): code 0 nothing owed, 1 owed work; raises CannotEvaluate."""
    hooks = _hooks()
    require_toplevel(root)
    cfg = _config(root, hooks)
    for ref in cfg["integration_refs"]:
        resolve_commit(root, ref, "registry: reconcile.integration_refs")
    entries = read_log(cfg["log"], hooks._orch_parse_utc)
    last = read_dispatch_ledger(cfg["ledger"], hooks._orch_parse_utc)
    reviewed = {}
    for number, fields in entries:
        where = "log {}: line {}".format(cfg["log"], number)
        if fields[0] == "DISPATCH":
            commit = resolve_commit(root, fields[5], where)
            if fields[3] == "verify" and last.get(fields[2]) == "complete":
                reviewed[fields[4]] = commit
        elif fields[0] == "APPLIED":
            resolve_commit(root, fields[4], where)
    branches = []
    for ref, head in branch_heads(root, cfg["integration_refs"]):
        seen = reviewed.get(ref)
        branches.append({"ref": ref, "head": head, "reviewed": seen, "owes_review": seen != head})
    owed = sum(1 for b in branches if b["owes_review"])
    return (1 if owed else 0), {"version": 1, "branches": branches, "owed": owed}


def render_table(report):
    lines = ["branch {} head {} reviewed {} {}".format(b["ref"], b["head"], b["reviewed"] or "-",
                                                        "OWES REVIEW" if b["owes_review"] else "ok")
             for b in report["branches"]]
    lines.append("owed {}".format(report["owed"]))
    return "\n".join(lines) + "\n"


def render_json(report):
    return json.dumps(report, sort_keys=True, ensure_ascii=True) + "\n"


def main(argv=None):
    _no_bytecode()
    if argv is None:
        return main(sys.argv[1:])
    argv = list(argv)
    if argv == ["--self-test"]:
        return _self_test()
    root = str(ROOT)
    if len(argv) >= 2 and argv[0] == "--root":
        try:
            root = os.path.realpath(argv[1])
        except (OSError, ValueError) as exc:
            sys.stderr.write("CANNOT EVALUATE: --root {!r}: {}\n".format(argv[1], type(exc).__name__))
            return 2
        argv = argv[2:]
    if argv in ([], ["--json"]):
        try:
            code, report = evaluate(root)
        except CannotEvaluate as exc:
            sys.stderr.write("CANNOT EVALUATE: {}\n".format(exc))
            return 2
        sys.stdout.write(render_json(report) if argv else render_table(report))
        return code
    sys.stderr.write("usage: orch_reconcile.py [--root PATH] [--json] | --self-test\n")
    return 2


# --- self-test ----------------------------------------------------------------------------------------

def _fixture_env():
    from _git_fixture_env import git_fixture_env
    return git_fixture_env(GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
                           GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid",
                           GIT_AUTHOR_DATE="2026-01-01T00:00:00Z", GIT_COMMITTER_DATE="2026-01-01T00:00:00Z",
                           GIT_TERMINAL_PROMPT="0")


class _Fixture:
    """A throwaway repository with main at one commit, a registry, an empty log and an empty dispatch
    ledger, every file under one temporary directory."""

    def __init__(self, tmp, name):
        import tempfile
        self.dir = Path(tempfile.mkdtemp(prefix=name + "-", dir=tmp))
        self.root = self.dir / "repo"
        self.root.mkdir()
        self.state = self.dir / "state"
        self.state.mkdir()
        self.log = self.dir / "owed.log"
        self.ledger = self.state / LEDGER_NAME
        self.env = _fixture_env()
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.tree = self.git("mktree", stdin=b"")
        self.c0 = self.commit("c0")
        self.ref("main", self.c0)
        self.cfg = {"log": str(self.log), "integration_refs": ["refs/heads/main"]}
        self.reg = {"version": 1, "state_dir": str(self.state)}
        self.write(log=b"", ledger=b"")

    def git(self, *args, stdin=None):
        proc = subprocess.run(["git", "-C", str(self.root)] + list(args), input=stdin, capture_output=True,
                              env=self.env, timeout=GIT_TIMEOUT, check=False)
        if proc.returncode != 0:
            raise RuntimeError("fixture git {} failed: {}".format(args, proc.stderr.decode("utf-8", "replace")))
        return proc.stdout.decode("ascii").strip()

    def commit(self, message, *parents):
        args = ["commit-tree", self.tree, "-m", message]
        for parent in parents:
            args += ["-p", parent]
        return self.git(*args)

    def ref(self, branch, oid):
        self.git("update-ref", "refs/heads/" + branch, oid)

    def write(self, log=None, ledger=None, registry=True):
        (self.root / ".aiqt").mkdir(exist_ok=True)
        if registry:
            reg = dict(self.reg)
            if self.cfg is not None:
                reg["reconcile"] = self.cfg
            (self.root / ".aiqt" / "orchestration.json").write_text(json.dumps(reg), encoding="utf-8")
        if log is not None:
            self.log.write_bytes(log)
        if ledger is not None:
            self.ledger.write_bytes(ledger)
        return self

    def run(self, module, *mode):
        import contextlib
        import io
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = module.main(["--root", str(self.root)] + list(mode))
            except Exception as exc:  # an escaping exception is a failed check, never a crashed self-test
                code = "raised {}".format(type(exc).__name__)
        return code, out.getvalue(), err.getvalue()


def _rows(*rows):
    return "".join(json.dumps(r) + "\n" for r in rows).encode("utf-8")


def _launch(task, ts="2026-01-01T00:00:00+00:00"):
    return {"event": "launch", "task_id": task, "tool": "Agent", "wake": True, "ts": ts}


def _complete(task, ts="2026-01-01T00:01:00+00:00"):
    return {"event": "complete", "task_id": task, "tool": "TaskOutput", "wake": True, "ts": ts}


def _row_empty(m, tmp):
    """A 0-byte log and a 0-byte dispatch ledger with no working branch: nothing owed."""
    fx = _Fixture(tmp, "empty")
    code, out, err = fx.run(m)
    return [("first-run/empty-inputs-nothing-owed", (code, out, err) == (0, "owed 0\n", ""), (code, out, err))]


def _row_branches(m, tmp):
    """main as the integration ref; b1, b2 and main-fix are listed with their full heads."""
    fx = _Fixture(tmp, "branches")
    c1 = fx.commit("c1", fx.c0)
    for name in ("b1", "b2", "main-fix"):
        fx.ref(name, c1)
    code, out, err = fx.run(m)
    want = "".join("branch refs/heads/{} head {} reviewed - OWES REVIEW\n".format(n, c1)
                   for n in ("b1", "b2", "main-fix")) + "owed 3\n"
    out_json = fx.run(m, "--json")
    parsed = json.loads(out_json[1]) if out_json[0] == 1 else {}
    want_json = {"version": 1, "owed": 3, "branches": [
        {"ref": "refs/heads/" + n, "head": c1, "reviewed": None, "owes_review": True}
        for n in ("b1", "b2", "main-fix")]}
    return [("branches/listed-with-full-heads", (code, out, err) == (1, want, ""), (code, out, err)),
            ("branches/integration-ref-excluded", "refs/heads/main " not in out, out),
            ("branches/integration-ref-exact", "refs/heads/main-fix " in out, out),
            ("branches/json-same-report", parsed == want_json and out_json[2] == "", out_json)]


def _review_fixture(tmp, name):
    fx = _Fixture(tmp, name)
    fx.h1 = fx.commit("h1", fx.c0)
    fx.h2 = fx.commit("h2", fx.h1)
    fx.ref("b1", fx.h1)
    fx.dispatch = "DISPATCH 2026-01-01T00:00:00Z t-va verify refs/heads/b1 {}\n".format(fx.h1).encode("ascii")
    return fx


def _row_review(m, tmp):
    """A finished verify on H1 covers b1 at H1; a new head H2, an unfinished verify or none owe a review."""
    fx = _review_fixture(tmp, "review")
    out = []
    fx.write(log=fx.dispatch, ledger=_rows(_launch("t-va"), _complete("t-va")))
    got = fx.run(m)
    out.append(("review/finished-verify-covers-head", got == (
        0, "branch refs/heads/b1 head {0} reviewed {0} ok\nowed 0\n".format(fx.h1), ""), got))
    fx.ref("b1", fx.h2)
    got = fx.run(m)
    out.append(("review/new-head-owes-review", got == (
        1, "branch refs/heads/b1 head {} reviewed {} OWES REVIEW\nowed 1\n".format(fx.h2, fx.h1), ""), got))
    fx.ref("b1", fx.h1)
    fx.write(ledger=_rows(_launch("t-va"), _complete("t-va"), _launch("t-va", "2026-01-01T00:02:00+00:00")))
    got = fx.run(m)
    out.append(("review/unfinished-verify-owes-review", got == (
        1, "branch refs/heads/b1 head {} reviewed - OWES REVIEW\nowed 1\n".format(fx.h1), ""), got))
    fx.write(log=b"", ledger=_rows(_launch("t-va"), _complete("t-va")))
    got = fx.run(m)
    out.append(("review/no-verify-owes-review", got == (
        1, "branch refs/heads/b1 head {} reviewed - OWES REVIEW\nowed 1\n".format(fx.h1), ""), got))
    return out


def _bad_inputs(fx):
    """[(check id, setup, the input the message must name)] for the cannot-evaluate row."""
    h1, d = fx.h1, fx.dispatch
    good_ledger = _rows(_launch("t-va"), _complete("t-va"))

    def log(data):
        return lambda: fx.write(log=data, ledger=good_ledger)

    def ledger(data):
        return lambda: fx.write(log=d, ledger=data)

    def cfg(value):
        def setup():
            fx.cfg = value
            fx.write(log=d, ledger=good_ledger)
        return setup

    def no_registry():
        fx.write(log=d, ledger=good_ledger, registry=False)
        (fx.root / ".aiqt" / "orchestration.json").unlink()

    def absent(path):
        def setup():
            fx.write(log=d, ledger=good_ledger)
            path.unlink()
        return setup

    def state_dir(value):
        def setup():
            fx.reg = dict(fx.reg, state_dir=value)
            fx.write(log=d)
        return setup

    base = {"log": str(fx.log), "integration_refs": ["refs/heads/main"]}
    sha = "a" * 64
    done = '"tool": "TaskOutput", "wake": true, "ts": "2026-01-01T00:01:00+00:00"'
    return [
        ("ledger-nan", ledger(_rows(_launch("t-va")) + (
            '{"event": "complete", "task_id": "t-va", ' + done + ', "n": NaN}\n').encode()), ": line 2: not JSON"),
        ("ledger-infinity", ledger(_rows(_launch("t-va")) + (
            '{"event": "complete", "task_id": "t-va", ' + done + ', "n": -Infinity}\n').encode()),
         ": line 2: not JSON"),
        ("ledger-duplicate-member", ledger(_rows(_launch("t-va")) + (
            '{"event": "launch", "event": "complete", "task_id": "t-va", ' + done + '}\n').encode()),
         ": line 2: not JSON (duplicate member name)"),
        ("ledger-deep-nesting", ledger(b"[" * 200000 + b"\n"), ": line 1: not JSON"),
        ("log-path-nul", cfg(dict(base, log=str(fx.log) + "\0x")), "unusable (ValueError"),
        ("state-dir-nul", state_dir(str(fx.state) + "\0x"), "registry: state directory"),
        ("log-ts-date-only", log(d + "APPLIED 2026-01-01 t-va {} {}\n".format(sha, h1).encode()),
         ": line 2: timestamp '2026-01-01'"),
        ("log-ts-offset", log(d + "APPLIED 2026-01-01T00:00:00+04:00 t-va {} {}\n".format(sha, h1).encode()),
         ": line 2: timestamp '2026-01-01T00:00:00+04:00'"),
        ("log-ref-dot-dot", log(d.replace(b" refs/heads/b1 ", b" refs/heads/a..b ")),
         ": line 1: ref 'refs/heads/a..b'"),
        ("log-bad-pr-action", log("PR-STEP 2026-01-01T00:00:00Z 7 {} merge x\n".format(h1).encode()),
         ": line 1: step 'merge'"),
        ("no-registry", no_registry, "NOT CONFIGURED"),
        ("no-reconcile-key", cfg(None), "NOT CONFIGURED: no reconcile key"),
        ("unknown-member", cfg(dict(base, delivery_tools=["Agent"])), "unknown member(s) ['delivery_tools']"),
        ("missing-integration-ref", cfg(dict(base, integration_refs=["refs/heads/trunk"])),
         "registry: reconcile.integration_refs: 'refs/heads/trunk' does not resolve"),
        ("log-absent", absent(fx.log), "log {}: absent".format(fx.log)),
        ("log-unknown-verb", log(b"MERGED 2026-01-01T00:00:00Z t-va\n"), ": line 1: unknown verb 'MERGED'"),
        ("log-bad-ts", log(d + "APPLIED yesterday t-va {} {}\n".format(sha, h1).encode()),
         ": line 2: timestamp 'yesterday'"),
        ("log-bad-sha", log("SET-ASIDE 2026-01-01T00:00:00Z t-va {} no longer needed\n".format(
            "A" * 64).encode()), ": line 1: output digest"),
        ("log-bad-kind", log(d.replace(b" verify ", b" review ")), ": line 1: kind 'review'"),
        ("log-field-count", log(d[:-1] + b" extra\n"), ": line 1: DISPATCH takes 6"),
        ("log-double-space", log(d.replace(b" t-va ", b"  t-va ")), ": line 1: DISPATCH takes 6"),
        ("log-cr", log(d[:-1] + b"\r\n"), ": line 1: a carriage return"),
        ("log-not-utf8", log(d + b"SET-ASIDE 2026-01-01T00:00:00Z t-va " + sha.encode() + b" \xff\n"),
         ": line 2: not UTF-8"),
        ("log-no-final-lf", log(d[:-1]), ": line 1: no LF at the end"),
        ("log-bad-pr-number", log("PR-STEP 2026-01-01T00:00:00Z 07 {} continue x\n".format(h1).encode()),
         ": line 1: pull request number '07'"),
        ("ledger-absent", absent(fx.ledger), "dispatch ledger {}: absent".format(fx.ledger)),
        ("ledger-bad-json", ledger(b"{not json\n"), ": line 1: not JSON"),
        ("ledger-launch-without-ts", ledger(_rows({"event": "launch", "task_id": "t-va", "wake": True})),
         ": line 1: a launch row without"),
        ("ledger-task-id-outside-rule", ledger(_rows(_launch("-bad"))), ": line 1: task id '-bad'"),
        ("log-task-id-outside-rule", log(d.replace(b" t-va ", b" t/va ")), ": line 1: task id 't/va'"),
        ("input-commit-not-a-commit", log(d.replace(h1.encode(), b"b" * 40)),
         ": line 1: '{}' does not resolve to a commit".format("b" * 40)),
        ("applied-commit-not-a-commit", log("APPLIED 2026-01-01T00:00:00Z t-va {} {}\n".format(
            sha, "c" * 40).encode()), ": line 1: '{}' does not resolve".format("c" * 40)),
    ]


def _row_cannot_evaluate(m, tmp):
    """Each input in turn absent or malformed: exit 2 naming the input and line, never exit 0."""
    out = []
    for check_id, _setup, _want in _bad_inputs(_review_fixture(tmp, "probe")):
        fx = _review_fixture(tmp, check_id)
        setup, want = dict((c, (s, w)) for c, s, w in _bad_inputs(fx))[check_id]
        setup()
        got = fx.run(m)
        out.append(("cannot-evaluate/" + check_id, got[0] == 2 and got[1] == ""
                    and got[2].startswith("CANNOT EVALUATE: ") and want in got[2], got))
    fx = _review_fixture(tmp, "not-a-repo")
    fx.write(log=fx.dispatch, ledger=_rows(_launch("t-va"), _complete("t-va")))
    sub = fx.root / "sub"
    sub.mkdir()
    import contextlib
    import io
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = m.main(["--root", str(sub)])
    out.append(("cannot-evaluate/not-a-work-tree-top", code == 2 and "not the top of a git work tree"
                in err.getvalue(), (code, err.getvalue())))
    codes = []
    for argv in (["--bogus"], ["--json", "--json"], ["--self-test", "--json"], ["--root"]):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            codes.append(m.main(argv))
    out.append(("cannot-evaluate/unknown-argument", codes == [2, 2, 2, 2], codes))
    return out


REF_VECTORS = ("refs/heads/main", "refs/heads/main-fix", "refs/heads/café", "refs/heads/a.b", "refs/heads/x+y",
               "refs/tags/v1.0", "refs/heads/@", "refs/heads/@x", "refs/heads/a..b", "refs/heads/.hidden",
               "refs/heads/a/.b", "refs/heads/x.lock", "refs/heads/a.lock/b", "refs/heads/a/", "refs/heads/a.",
               "refs/heads/a//b", "refs/heads/a@{b", "refs/heads/a b", "refs/heads/a~1", "refs/heads/a^",
               "refs/heads/a:b", "refs/heads/a?", "refs/heads/a*", "refs/heads/a[b", "refs/heads/a\\b",
               "refs/heads/a\x7fb", "refs/heads/a\tb", "refs/")


def _row_ref_rule(m, tmp):
    """The reader's ref rule agrees with git check-ref-format on every vector, accepted and refused."""
    fx = _Fixture(tmp, "refrule")
    disagree = []
    for ref in REF_VECTORS:
        git_ok = subprocess.run(["git", "-C", str(fx.root), "check-ref-format", ref], capture_output=True,
                                env=fx.env, timeout=GIT_TIMEOUT, check=False).returncode == 0
        if m.valid_ref(ref) != git_ok:
            disagree.append((ref, git_ok))
    return [("ref-rule/matches-git-check-ref-format", not disagree, disagree)]


def _row_fifo(source, tmp):
    """A FIFO with no writer at the log or the ledger path is exit 2 within the time limit, not a hang;
    a scratch copy of the tool runs in a child so a blocking open is bounded by the child's timeout."""
    top = _bytecode_tree(tmp, source)
    out = []
    for check_id, which in (("cannot-evaluate-fifo/log-fifo", "log"), ("cannot-evaluate-fifo/ledger-fifo", "ledger")):
        fx = _review_fixture(tmp, which + "-fifo")
        fx.write(log=fx.dispatch, ledger=_rows(_launch("t-va"), _complete("t-va")))
        path = fx.log if which == "log" else fx.ledger
        path.unlink()
        os.mkfifo(path)
        try:
            proc = subprocess.run([sys.executable, "-I", "-B", str(top / "tools" / "orch_reconcile.py"), "--root",
                                   str(fx.root)], capture_output=True, timeout=15, check=False)
            got = (proc.returncode, proc.stderr.decode("utf-8", "replace")[-300:])
        except subprocess.TimeoutExpired:
            got = ("timed out", "")
        out.append((check_id, got[0] == 2 and "not a regular file" in got[1], got))
    return out


def _snapshot(*dirs):
    state = {}
    for top in dirs:
        for base, subdirs, files in os.walk(top):
            for name in subdirs + files:
                path = os.path.join(base, name)
                st = os.lstat(path)
                digest = None
                if stat.S_ISREG(st.st_mode):
                    import hashlib
                    with open(path, "rb") as handle:
                        digest = hashlib.sha256(handle.read()).hexdigest()
                state[path] = (digest, st.st_mtime_ns, st.st_mode)
    return state


def _row_read_only(m, tmp):
    """Every reporting mode changes no file under the repository, the state directory, the log's
    directory or the hook library's directory, and runs only allowlisted git subcommands; any other
    subcommand raises before git starts. HOME and XDG_STATE_HOME are not watched; the hook library's
    import-time writes are covered by the bytecode row, which imports it fresh in a child."""
    fx = _review_fixture(tmp, "readonly")
    fx.write(log=fx.dispatch, ledger=_rows(_launch("t-va"), _complete("t-va")))
    fx.ref("b1", fx.h2)
    trace = []
    real = m._git

    def traced(repo, *args):
        trace.append(args[0] if args else None)
        return real(repo, *args)

    before = _snapshot(fx.dir, HOOKS_DIR)
    m._git = traced
    try:
        codes = [fx.run(m)[0], fx.run(m, "--json")[0]]
    finally:
        m._git = real
    after = _snapshot(fx.dir, HOOKS_DIR)
    out = [("read-only/no-file-changed", codes == [1, 1] and before == after,
            (codes, sorted(set(before) ^ set(after)))),
           ("read-only/git-subcommands-allowlisted", bool(trace) and set(trace) <= set(GIT_SUBCOMMANDS), trace)]
    probe = _review_fixture(tmp, "allowlist")
    try:
        m._git(str(probe.root), "update-ref", "refs/heads/planted", probe.h1)
        refused = False
    except m.CannotEvaluate:
        refused = True
    planted = subprocess.run(["git", "-C", str(probe.root), "rev-parse", "--verify", "--quiet",
                              "refs/heads/planted"], capture_output=True, env=probe.env, timeout=GIT_TIMEOUT,
                             check=False).returncode
    out.append(("read-only/other-subcommand-refused", refused and planted != 0, (refused, planted)))
    return out


def _bytecode_tree(tmp, source):
    """A scratch copy of this tool (source text) and the hook library in the repository layout."""
    import tempfile
    top = Path(tempfile.mkdtemp(prefix="bytecode-", dir=tmp))
    (top / "tools").mkdir()
    (top / "tools" / "orch_reconcile.py").write_text(source, encoding="utf-8")
    hooks = top / ".aiqt" / "core" / "hooks" / "scripts"
    hooks.mkdir(parents=True)
    hooks.joinpath("aiqt_hooks.py").write_bytes((HOOKS_DIR / "aiqt_hooks.py").read_bytes())
    return top


def _row_no_bytecode(source, tmp):
    """A copy of the tool and the hook library run under python3 -I without -B leaves no bytecode."""
    fx = _review_fixture(tmp, "bytecode")
    fx.write(log=fx.dispatch, ledger=_rows(_launch("t-va"), _complete("t-va")))
    top = _bytecode_tree(tmp, source)
    proc = subprocess.run([sys.executable, "-I", str(top / "tools" / "orch_reconcile.py"), "--root",
                           str(fx.root), "--json"], capture_output=True, timeout=300, check=False)
    caches = sorted(str(p) for p in top.rglob("__pycache__"))
    return [("read-only/no-bytecode-without-dash-b", proc.returncode == 0 and not caches,
             (proc.returncode, proc.stderr[-300:], caches))]


# Each flip: (name, the exact source text, its revert, the row it runs, the exact check ids it must turn
# red). The self-test loads a scratch copy of this file with that one text replaced and requires the set
# of failing checks of that row to be exactly the named ones: a revert that fails some other check, or
# fails more or fewer, is itself a failure.
CE = "cannot-evaluate/"
STRICT_LINE = ("        return json.loads(text, parse_constant=_refuse_constant, "
               "object_pairs_hook=_strict_pairs)\n")
FLIPS = (
    ("empty-log-read-as-malformed", "    if not data:\n        return []\n",
     "    if not data:\n        raise CannotEvaluate('{} {}: empty'.format(what, path))\n", "_row_empty",
     ("first-run/empty-inputs-nothing-owed",)),
    ("integration-exclusion-removed", "        if ref in integration_refs:\n            continue\n",
     "", "_row_branches",
     ("branches/listed-with-full-heads", "branches/integration-ref-excluded", "branches/json-same-report")),
    ("integration-prefix-compare", "        if ref in integration_refs:\n",
     "        if any(ref.startswith(r) for r in integration_refs):\n", "_row_branches",
     ("branches/listed-with-full-heads", "branches/integration-ref-exact", "branches/json-same-report")),
    ("finished-test-removed", "            if fields[3] == \"verify\" and last.get(fields[2]) == \"complete\":\n",
     "            if fields[3] == \"verify\":\n", "_row_review", ("review/unfinished-verify-owes-review",)),
    ("ledger-existence-unchecked",
     "    if data is None:\n        raise CannotEvaluate(\"dispatch ledger {}: absent\".format(path))\n",
     "    if data is None:\n        data = b\"\"\n", "_row_cannot_evaluate", (CE + "ledger-absent",)),
    ("resolve-commit-skipped", "            commit = resolve_commit(root, fields[5], where)\n",
     "            commit = fields[5]\n", "_row_cannot_evaluate", (CE + "input-commit-not-a-commit",)),
    ("json-constants-accepted", STRICT_LINE, STRICT_LINE.replace("parse_constant=_refuse_constant, ", ""),
     "_row_cannot_evaluate", (CE + "ledger-nan", CE + "ledger-infinity")),
    ("json-duplicates-accepted", STRICT_LINE, STRICT_LINE.replace("=_strict_pairs", "=dict"),
     "_row_cannot_evaluate", (CE + "ledger-duplicate-member",)),
    ("json-recursion-escapes", "    except RecursionError:\n        raise ValueError(\"nesting too deep\") from None\n",
     "    except ArithmeticError:\n        raise\n", "_row_cannot_evaluate", (CE + "ledger-deep-nesting",)),
    ("path-value-error-escapes", "    except (OSError, ValueError) as exc:\n        raise CannotEvaluate(\"{} {!r}: unusable",
     "    except OSError as exc:\n        raise CannotEvaluate(\"{} {!r}: unusable", "_row_cannot_evaluate",
     (CE + "log-path-nul",)),
    ("state-dir-problem-unchecked", "    if problem is not None:\n", "    if False:\n", "_row_cannot_evaluate",
     (CE + "state-dir-nul",)),
    ("utc-form-unchecked", "    if not LOG_TS_RE.fullmatch(fields[1]) or parse_utc(fields[1]) is None:\n",
     "    if parse_utc(fields[1]) is None:\n", "_row_cannot_evaluate",
     (CE + "log-ts-date-only", CE + "log-ts-offset")),
    ("ref-dot-dot-accepted", "    if \"..\" in ref or \"@{\" in ref", "    if \"@{\" in ref", "_row_cannot_evaluate",
     (CE + "log-ref-dot-dot",)),
    ("ref-rule-ascii-only", "    if not isinstance(ref, str) or not ref.startswith(\"refs/\")",
     "    if not isinstance(ref, str) or not ref.isascii() or not ref.startswith(\"refs/\")", "_row_ref_rule",
     ("ref-rule/matches-git-check-ref-format",)),
    ("open-blocks", "        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, \"O_NOCTTY\", 0))\n",
     "        fd = os.open(path, os.O_RDONLY | getattr(os, \"O_NOCTTY\", 0))\n", "_row_fifo",
     ("cannot-evaluate-fifo/log-fifo", "cannot-evaluate-fifo/ledger-fifo")),
    ("pr-step-unchecked", "        if fields[4] not in PR_STEPS:\n", "        if False:\n", "_row_cannot_evaluate",
     (CE + "log-bad-pr-action",)),
    ("json-branch-fields-dropped", "    return json.dumps(report, sort_keys=True, ensure_ascii=True) + \"\\n\"\n",
     "    return json.dumps(dict(report, branches=[{\"ref\": b[\"ref\"]} for b in report[\"branches\"]]), "
     "sort_keys=True, ensure_ascii=True) + \"\\n\"\n", "_row_branches", ("branches/json-same-report",)),
    ("git-allowlist-removed", "    if not args or args[0] not in GIT_SUBCOMMANDS:\n",
     "    if False:\n", "_row_read_only", ("read-only/other-subcommand-refused",)),
    ("bytecode-left-on", "    sys.dont_write_bytecode = True\n", "    pass\n", "_row_no_bytecode",
     ("read-only/no-bytecode-without-dash-b",)),
)
# The number of checks a passing self-test runs: a vector list that silently shrinks fails the run.
EXPECTED_CHECKS = 69


def _variant(tmp, source, old, new, index):
    import importlib.util
    if source.count(old) != 1:
        raise RuntimeError("flip anchor not found exactly once: {!r}".format(old))
    text = source.replace(old, new)
    path = Path(tmp) / "variant-{}".format(index) / "orch_reconcile.py"
    path.parent.mkdir()
    path.write_text(text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("orch_reconcile_variant_{}".format(index), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.HOOKS_DIR = HOOKS_DIR
    return text, module


def _self_test():
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _git_fixture_env import fixture_git_lifecycle
    this = sys.modules[__name__]
    source = Path(__file__).read_text(encoding="utf-8")
    rows = {"_row_empty": _row_empty, "_row_branches": _row_branches, "_row_review": _row_review,
            "_row_cannot_evaluate": _row_cannot_evaluate, "_row_ref_rule": _row_ref_rule,
            "_row_read_only": _row_read_only}
    by_source = {"_row_no_bytecode": _row_no_bytecode, "_row_fifo": _row_fifo}
    results = []
    with fixture_git_lifecycle(), tempfile.TemporaryDirectory(prefix="aiqt-orch-reconcile-") as tmp:
        for row in rows.values():
            results.extend(row(this, tmp))
        for row in by_source.values():
            results.extend(row(source, tmp))
        for index, (name, old, new, row, want) in enumerate(FLIPS):
            text, module = _variant(tmp, source, old, new, index)
            got = by_source[row](text, tmp) if row in by_source else rows[row](module, tmp)
            red = sorted(check_id for check_id, ok, _detail in got if not ok)
            results.append(("flip/" + name, red == sorted(want), {"red": red, "named": sorted(want)}))
    ids = [check_id for check_id, _ok, _detail in results]
    failed = [(check_id, detail) for check_id, ok, detail in results if not ok]
    if len(set(ids)) != len(ids) or failed or len(results) != EXPECTED_CHECKS:
        print("SELF-TEST FAIL: orch_reconcile {} of {} check(s) failed".format(len(failed), len(results)))
        for check_id, detail in failed:
            print("  - {}: {!r}".format(check_id, detail)[:800])
        if len(set(ids)) != len(ids):
            print("  - duplicate check ids")
        if len(results) != EXPECTED_CHECKS:
            print("  - {} checks ran, {} expected".format(len(results), EXPECTED_CHECKS))
        return 1
    print("SELF-TEST PASS: orch_reconcile {} checks (first run, branch listing, review coverage, each "
          "cannot-evaluate input, the ref rule against git, read-only reporting and no bytecode hold, and "
          "each of {} reverts turns exactly its named checks red in a scratch copy)".format(
              len(results), len(FLIPS)))
    return 0


# The child-status guard: an inline copy of the canonical guard in opf/tools/_child_status.py, which
# tools/check_child_status_coverage.py pins this copy to by AST. The reader starts git and reads its exit
# statuses (subprocess), so under an ignored SIGCHLD a failing git read would read as a pass; the guard
# runs at the entry line, before main() dispatches.
# The status the probe child exits with; any value other than 0 and the refusal exit would do.
_CHILD_STATUS_PROBE_CODE = 77


def _child_status_refusal():
    """None when this process can read a child's exit status, otherwise the reason it cannot."""
    import os
    import signal
    if not hasattr(signal, "SIGCHLD"):
        return None
    disposition = signal.getsignal(signal.SIGCHLD)
    if disposition is not signal.SIG_DFL:
        return ("SIGCHLD is ignored (SIG_IGN) in this process" if disposition is signal.SIG_IGN
                else "SIGCHLD is not at its default disposition in this process")
    if not hasattr(os, "fork"):
        return None
    try:
        pid = os.fork()
    except OSError as exc:
        return "the child-status probe could not fork ({})".format(type(exc).__name__)
    if pid == 0:
        os._exit(_CHILD_STATUS_PROBE_CODE)
    try:
        waited, status = os.waitpid(pid, 0)
    except ChildProcessError:
        return "the probe child was reaped before its exit status could be read (ECHILD)"
    except OSError as exc:
        return "the probe child's exit status could not be read ({})".format(type(exc).__name__)
    if waited != pid or os.waitstatus_to_exitcode(status) != _CHILD_STATUS_PROBE_CODE:
        return "a probe child that exited {} was read back as wait status {}".format(
            _CHILD_STATUS_PROBE_CODE, status)
    return None


def _child_status_refusal_exit(name):
    """0 when a child's exit status is observable; otherwise write the named refusal and exit 2 at once
    (os._exit, so no exit-time stream flush can replace the status)."""
    import os
    reason = _child_status_refusal()
    if reason is None:
        return 0
    try:
        sys.stderr.write("error: {} refuses to run: {}, so a failed child would read as a success. Nothing "
                         "was run (cannot evaluate). Start it from a parent that leaves SIGCHLD at "
                         "SIG_DFL.\n".format(name, reason))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)


if __name__ == "__main__":
    sys.exit(_child_status_refusal_exit("orch_reconcile.py") or main())
