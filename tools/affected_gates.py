#!/usr/bin/env python3
"""Affected-gates selector: which members of the local gate roster a committed change must run.

The roster is the member set of tools/run_all_checks.sh, read through the parity gate's own validated
loader (tools/check_ci_parity.py: read_runner_text, then extract_local); any loader diagnostic is
cannot-evaluate. The declarations are tools/affected_gates.toml, read through a closed grammar
(load_declarations): version must be 2; the top-level keys are version, full-roster, never-skip and
lane; a lane holds paths and skip entries; a skip entry holds exactly member, reason and ruling, all
non-empty, and names a roster member that never-skip does not hold. A lane path is literal: an exact
tracked file of the judged revision, or a tracked directory prefix ending in /, with no pattern
character, no absolute form and no empty, . or .. component, and it may not be, or cover, roster gate
code (a member's script, or any path under a directory that holds one). Anything else exits 2.

The change is committed history only. With --base REV --head REV the selector refuses a shallow
repository, requires exactly one merge base of the two commits, and reads
git diff --raw -z --no-renames --no-ext-diff --no-textconv --abbrev=40 --ignore-submodules=none
<merge-base> <head>, so both sides of a rename appear and every record carries its modes. With
--raw-file F it reads such records from F; a plain path list carries no modes and is refused. The
working tree is never compared.

Selection (select): every member is selected by default. The full roster is selected for an empty
change, and for any changed path that is in no lane, is roster gate code, is a full-roster path, is a
gitlink or a symlink on either side, or is a .pyc file or under a __pycache__ directory. A changed path
that is not strict UTF-8 is cannot-evaluate. Otherwise a member is skipped only when every lane the
change touches skips it, and never-skip members are always selected. The selector runs no gate: its
only launches are git reads.

Output: the selected identities, sorted, one per line, then one summary line, either
SELECTED <n> of <m>: lanes <names> or SELECTED ALL <m>: <trigger>: <path>. Exit 2 (cannot evaluate)
prints the full roster on stdout and the reason on stderr, so a caller that ignores the exit status
still runs everything; when the roster itself cannot be read, stdout is empty. A launch with no mode
is a usage error: it prints the usage on stderr and exits 2 before reading anything.

Usage:
  affected_gates.py --base REV --head REV    select for merge-base(REV, REV)..REV
  affected_gates.py --raw-file F             select for the raw diff records F holds
  affected_gates.py --self-test              the self-test
  affected_gates.py --execution-report ABS   the self-test, also writing the executed check ids
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: affected_gates.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import contextlib
import io
import os
import re
import subprocess
import tempfile
from collections import namedtuple
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # not a version problem: every Python 3.14 ships tomllib
    import os
    try:
        sys.stderr.write(
            "error: affected_gates.py cannot import tomllib, part of the Python standard library; "
            "this installation is incomplete. Nothing was run (cannot evaluate).\n")
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = Path(__file__).resolve().parent
DECLARATIONS_REL = "tools/affected_gates.toml"
RUNNER_REL = "tools/run_all_checks.sh"
EXIT_OK, EXIT_CANNOT_EVALUATE = 0, 2
GIT_TIMEOUT = 60
READ_LIMIT = 64 * 1024 * 1024
REQUIRED_VERSION = 2
TOP_KEYS = frozenset({"version", "full-roster", "never-skip", "lane"})
LANE_KEYS = frozenset({"paths", "skip"})
SKIP_KEYS = ("member", "reason", "ruling")
LANE_NAME_RE = re.compile(r"[a-z][a-z0-9-]{0,63}")
PATTERN_CHARACTERS = "*?[]{}\\"
GITLINK_MODE = "160000"
SYMLINK_MODE = "120000"
RAW_HEADER_RE = re.compile(r":([0-7]{6}) ([0-7]{6}) ([0-9a-f]+) ([0-9a-f]+) ([ACDMTUX])[0-9]*")
HEX_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
# The git verbs the production code may run; each reads committed objects only (structure/ checks).
GIT_VERBS = frozenset({"rev-parse", "merge-base", "diff", "ls-tree"})

Change = namedtuple("Change", "path gitlink link")
Lane = namedtuple("Lane", "paths skips")
Declarations = namedtuple("Declarations", "full_roster never_skip lanes")


class CannotEvaluate(Exception):
    """An input the selector cannot judge: exit 2 and the full roster, never a partial selection."""


# ---------- the roster ----------

def roster_members(root):
    """The member identities of root's tools/run_all_checks.sh, read through the parity gate's
    validated loader, or CannotEvaluate on any loader diagnostic or an empty roster."""
    sys.path.insert(0, str(TOOLS_DIR))
    import check_ci_parity
    text, diagnostic = check_ci_parity.read_runner_text(Path(root) / RUNNER_REL,
                                                        check_ci_parity.LOCAL_SOURCE)
    if diagnostic is not None:
        raise CannotEvaluate("the roster {} cannot be read: {}".format(RUNNER_REL, diagnostic))
    extraction = check_ci_parity.extract_local(text)
    if extraction.diagnostics:
        raise CannotEvaluate("the roster {} draws a loader diagnostic: {}".format(
            RUNNER_REL, extraction.diagnostics[0]))
    if not extraction.members:
        raise CannotEvaluate("the roster {} holds no member".format(RUNNER_REL))
    return frozenset(extraction.members)


def member_scripts(members):
    """The script paths of the roster: the first token of each identity that is a path."""
    scripts = set()
    for member in members:
        first = member.split(" ", 1)[0]
        if "/" in first or first.endswith((".py", ".sh")):
            scripts.add(first)
    return frozenset(scripts)


def is_gate_code(path, scripts):
    """True for a roster member's script, or any path under a directory that holds one."""
    if path in scripts:
        return True
    return any(path.startswith(script.rsplit("/", 1)[0] + "/") for script in scripts if "/" in script)


def _covers(paths, path):
    return any(path == item or (item.endswith("/") and path.startswith(item)) for item in paths)


# ---------- the declarations (closed grammar) ----------

def _string_list(value, what):
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise CannotEvaluate("{} must be a list of non-empty strings".format(what))
    return value


def _check_path_shape(path, what):
    for character in path:
        if character in PATTERN_CHARACTERS:
            raise CannotEvaluate("{} path {!r} holds the pattern character {!r}; paths are literal".format(
                what, path, character))
    if path.startswith("/"):
        raise CannotEvaluate("{} path {!r} is absolute".format(what, path))
    body = path[:-1] if path.endswith("/") else path
    if any(part in ("", ".", "..") for part in body.split("/")):
        raise CannotEvaluate("{} path {!r} has an empty, . or .. component".format(what, path))


def _check_lane_path(path, tracked, scripts):
    """Admit an exact tracked file or a tracked directory prefix ending in /, never gate code."""
    _check_path_shape(path, "lane")
    if is_gate_code(path, scripts) or (path.endswith("/") and any(s.startswith(path) for s in scripts)):
        raise CannotEvaluate("lane path {!r} is or covers roster gate code".format(path))
    names = tracked()
    if path.endswith("/"):
        if not any(name.startswith(path) for name in names):
            raise CannotEvaluate("lane path {!r} names no tracked directory".format(path))
    elif path not in names:
        if any(name.startswith(path + "/") for name in names):
            raise CannotEvaluate("lane path {!r} is a directory without a trailing /".format(path))
        raise CannotEvaluate("lane path {!r} is not a tracked file".format(path))


def load_declarations(text, members, tracked):
    """Declarations from the TOML text, or CannotEvaluate. tracked is called (at most once per lane
    path) for the tracked names of the judged revision."""
    try:
        data = tomllib.loads(text)
    except (ValueError, RecursionError, MemoryError) as exc:  # TOMLDecodeError is a ValueError
        raise CannotEvaluate("{} is not valid TOML: {}".format(DECLARATIONS_REL, type(exc).__name__))
    unknown = sorted(set(data) - TOP_KEYS)
    if unknown:
        raise CannotEvaluate("unknown top-level key {!r}".format(unknown[0]))
    version = data.get("version")
    if type(version) is not int or version != REQUIRED_VERSION:
        raise CannotEvaluate("version must be {}, found {!r}".format(REQUIRED_VERSION, version))
    full_roster = _string_list(data.get("full-roster", []), "full-roster")
    for path in full_roster:
        _check_path_shape(path, "full-roster")
    never_skip = _string_list(data.get("never-skip", []), "never-skip")
    for member in never_skip:
        if member not in members:
            raise CannotEvaluate("never-skip names {!r}, which is not a roster member".format(member))
    table = data.get("lane", {})
    if not isinstance(table, dict):
        raise CannotEvaluate("lane must be a table of lane tables")
    scripts = member_scripts(members)
    lanes = {}
    for name in sorted(table):
        lane = table[name]
        if not LANE_NAME_RE.fullmatch(name) or not isinstance(lane, dict):
            raise CannotEvaluate("lane {!r} is not a lane table with a plain lowercase name".format(name))
        extra = sorted(set(lane) - LANE_KEYS)
        if extra:
            raise CannotEvaluate("lane {!r}: unknown key {!r}".format(name, extra[0]))
        paths = _string_list(lane.get("paths"), "lane {!r} paths".format(name))
        if not paths:
            raise CannotEvaluate("lane {!r} declares no path".format(name))
        for path in paths:
            _check_lane_path(path, tracked, scripts)
        entries = lane.get("skip", [])
        if not isinstance(entries, list):
            raise CannotEvaluate("lane {!r}: skip must be an array of tables".format(name))
        skipped = set()
        for entry in entries:
            if not isinstance(entry, dict):
                raise CannotEvaluate("lane {!r}: a skip entry is not a table".format(name))
            stray = sorted(set(entry) - set(SKIP_KEYS))
            if stray:
                raise CannotEvaluate("lane {!r}: a skip entry holds unknown key {!r}".format(name, stray[0]))
            missing = [key for key in SKIP_KEYS if not isinstance(entry.get(key), str) or not entry[key].strip()]
            if missing:
                raise CannotEvaluate("lane {!r}: a skip entry lacks a non-empty {}".format(name, missing[0]))
            member = entry["member"]
            if member not in members:
                raise CannotEvaluate("lane {!r}: skip names {!r}, which is not a roster member".format(
                    name, member))
            if member in never_skip:
                raise CannotEvaluate("lane {!r}: skip names {!r}, which never-skip holds".format(name, member))
            if member in skipped:
                raise CannotEvaluate("lane {!r}: skip names {!r} twice".format(name, member))
            skipped.add(member)
        lanes[name] = Lane(tuple(paths), frozenset(skipped))
    return Declarations(frozenset(full_roster), frozenset(never_skip), lanes)


# ---------- the committed change ----------

def git_env(base_env=None):
    env = {k: v for k, v in (os.environ if base_env is None else base_env).items()
           if not k.startswith("GIT_")}
    env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"})
    return env


def _git(root, args, env):
    try:
        done = subprocess.run(["git", "--no-optional-locks", "--no-replace-objects", "-c",
                               "core.quotePath=false", "-c", "diff.external=", "-C", str(root)] + list(args),
                              capture_output=True, timeout=GIT_TIMEOUT, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CannotEvaluate("cannot run git ({})".format(type(exc).__name__))
    if done.returncode != 0:
        raise CannotEvaluate("git {} failed (exit {}): {}".format(
            args[0], done.returncode, done.stderr.decode("utf-8", "replace").strip()[:400]))
    return done.stdout, done.stderr


def _resolve(root, rev, env):
    if not isinstance(rev, str) or not rev or rev.startswith("-"):
        raise CannotEvaluate("revision {!r} is not accepted".format(rev))
    out, err = _git(root, ["rev-parse", "--verify", "--end-of-options", rev + "^{commit}"], env)
    if err.strip():
        raise CannotEvaluate("revision {!r} is ambiguous or warned: {}".format(
            rev, err.decode("utf-8", "replace").strip()[:400]))
    value = out.decode("ascii", "replace").strip()
    if not HEX_RE.fullmatch(value):
        raise CannotEvaluate("revision {!r} did not resolve to one commit".format(rev))
    return value


def _decode_path(raw):
    try:
        return raw.decode("utf-8", "strict")
    except UnicodeDecodeError:
        raise CannotEvaluate("changed path {!r} is not strict UTF-8".format(raw))


def parse_raw_diff(blob, source):
    """Changes from `git diff --raw -z --no-renames` output, or CannotEvaluate."""
    fields = blob.split(b"\0")
    if fields and fields[-1] == b"":
        fields.pop()
    if len(fields) % 2:
        raise CannotEvaluate("{}: malformed raw diff".format(source))
    changes = []
    for header, raw_path in zip(fields[0::2], fields[1::2]):
        match = RAW_HEADER_RE.fullmatch(header.decode("ascii", "replace"))
        if match is None or not raw_path:
            raise CannotEvaluate("{}: unrecognized raw diff record {!r} (records must carry modes)".format(
                source, header[:80]))
        if match.group(5) in "UX":
            raise CannotEvaluate("{}: unmerged or unknown entry {!r}".format(source, raw_path))
        gitlink = GITLINK_MODE in (match.group(1), match.group(2))
        link = SYMLINK_MODE in (match.group(1), match.group(2))
        changes.append(Change(_decode_path(raw_path), gitlink, link))
    return changes


def collect_changes(root, base, head, env):
    """(changes, head commit id) for merge-base(base, head)..head, or CannotEvaluate."""
    out, _err = _git(root, ["rev-parse", "--is-shallow-repository"], env)
    if out.strip() != b"false":
        raise CannotEvaluate("shallow or unreadable history: the merge base cannot be trusted")
    base_id = _resolve(root, base, env)
    head_id = _resolve(root, head, env)
    out, _err = _git(root, ["merge-base", "--all", base_id, head_id], env)
    bases = out.decode("ascii", "replace").split()
    if len(bases) != 1 or not HEX_RE.fullmatch(bases[0]):
        raise CannotEvaluate("expected one merge base of {} and {}, found {}".format(base_id, head_id, len(bases)))
    merge_base = bases[0]
    blob, _err = _git(root, ["diff", "--raw", "-z", "--no-renames", "--no-ext-diff", "--no-textconv",
                             "--abbrev=40", "--ignore-submodules=none", merge_base, head_id, "--"], env)
    return parse_raw_diff(blob, "committed"), head_id


def tracked_names(root, commit, env):
    """The tracked file paths of commit's tree (strict UTF-8), or CannotEvaluate."""
    out, _err = _git(root, ["ls-tree", "-r", "-z", "--name-only", "--full-tree", commit], env)
    return frozenset(_decode_path(raw) for raw in out.split(b"\0") if raw)


def _read_bounded(path):
    try:
        with open(path, "rb") as handle:
            data = handle.read(READ_LIMIT + 1)
    except OSError as exc:
        raise CannotEvaluate("cannot read {} ({})".format(path, type(exc).__name__))
    if len(data) > READ_LIMIT:
        raise CannotEvaluate("{} exceeds {} bytes".format(path, READ_LIMIT))
    return data


def read_declarations(root):
    data = _read_bounded(Path(root) / DECLARATIONS_REL)
    try:
        return data.decode("utf-8", "strict")
    except UnicodeDecodeError:
        raise CannotEvaluate("{} is not strict UTF-8".format(DECLARATIONS_REL))


# ---------- the selection ----------

def _is_bytecode(path):
    return path.endswith(".pyc") or "__pycache__" in path.split("/")


def _full_trigger(change, decl, scripts):
    """The reason this one change selects the full roster, or None."""
    if change.gitlink:
        return "gitlink change"
    if change.link:
        return "symlink change"
    if _is_bytecode(change.path):
        return "bytecode path"
    if is_gate_code(change.path, scripts):
        return "gate code path"
    if _covers(decl.full_roster, change.path):
        return "full-roster path"
    return None


def select(changes, decl, members):
    """(selected members, trigger, detail): trigger names why the full roster is selected (detail is
    then the path, or None), or is None with detail the sorted touched lane names."""
    members = frozenset(members)
    if not changes:
        return members, "empty change", None
    scripts = member_scripts(members)
    touched = set()
    for change in changes:
        trigger = _full_trigger(change, decl, scripts)
        if trigger is not None:
            return members, trigger, change.path
        covering = [name for name, lane in decl.lanes.items() if _covers(lane.paths, change.path)]
        if not covering:
            return members, "path in no lane", change.path
        touched.update(covering)
    skipped = None
    for name in sorted(touched):
        skips = decl.lanes[name].skips
        skipped = set(skips) if skipped is None else skipped & skips
    skipped = set(skipped or ()) - decl.never_skip
    return members - skipped, None, sorted(touched)


def summary(members, selected, trigger, detail):
    if trigger is not None:
        return "SELECTED ALL {}: {}{}".format(len(members), trigger, "" if detail is None else ": " + detail)
    return "SELECTED {} of {}: lanes {}".format(len(selected), len(members), ", ".join(detail))


# ---------- the CLI ----------

USAGE = ("usage: affected_gates.py [--base REV --head REV | --raw-file F | --self-test | "
         "--execution-report ABS_PATH]")


def _mode(argv):
    if len(argv) == 4 and argv[0] == "--base" and argv[2] == "--head" and argv[1] and argv[3]:
        return ("revisions", argv[1], argv[3])
    if len(argv) == 2 and argv[0] == "--raw-file" and argv[1]:
        return ("raw-file", argv[1])
    return None


def run(root, argv, load_members, load_text):
    """The selection CLI over root; its exit status."""
    mode = _mode(argv)
    if mode is None:
        print(USAGE, file=sys.stderr)
        return EXIT_CANNOT_EVALUATE
    try:
        members = load_members(root)
    except CannotEvaluate as exc:
        print("cannot evaluate: {}".format(exc), file=sys.stderr)
        return EXIT_CANNOT_EVALUATE
    env = git_env()
    try:
        if mode[0] == "revisions":
            changes, head = collect_changes(root, mode[1], mode[2], env)
        else:
            changes, head = parse_raw_diff(_read_bounded(mode[1]), "raw-file"), None
        cache = []

        def tracked():
            if not cache:
                cache.append(tracked_names(root, head or _resolve(root, "HEAD", env), env))
            return cache[0]
        decl = load_declarations(load_text(root), members, tracked)
        selected, trigger, detail = select(changes, decl, members)
    except CannotEvaluate as exc:
        for member in sorted(members):
            print(member)
        print("cannot evaluate: {}".format(exc), file=sys.stderr)
        return EXIT_CANNOT_EVALUATE
    for member in sorted(selected):
        print(member)
    print(summary(members, selected, trigger, detail))
    return EXIT_OK


# SELF-TEST: production code ends here. Every fixture below is synthetic. Each case asserts through
# the check() choke point, and the executed id set is reconciled against tools/selftest_checks.toml
# (suite affected-gates-selftest), both in-run and by tools/check_selftest_execution.py. Every file
# the self-test writes is under one TemporaryDirectory, removed when the run ends.

SUITE_ID = "affected-gates-selftest"
CHECKS_MANIFEST = Path(__file__).resolve().parent / "selftest_checks.toml"
FAILURES = []
EXECUTED = []
_EXECUTED_SET = set()
PRODUCTION_END = "# SELF-TEST: production code ends here."
PROBE = "opf/tools/_child_status.py"
X = "tools/check_z.py"
FIXTURE_MEMBERS = frozenset({"tools/check_x.py", "tools/check_x.py --self-test", PROBE,
                             "lib/gates/check_y.py --strict", X})
FIXTURE_TRACKED = frozenset({"site/a.html", "site/index.html", "site/b/c.html", "README.md", "docs/a.md",
                             "lib/gates/check_y.py", "tools/x.py", "opf/tools/_child_status.py"})
V2 = 'version = 2\nfull-roster = []\nnever-skip = ["opf/tools/_child_status.py"]\n'


def check(name, got, want):
    if name in _EXECUTED_SET:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name), file=sys.stderr)
        sys.exit(2)
    _EXECUTED_SET.add(name)
    EXECUTED.append(name)
    if got != want:
        FAILURES.append("{}: got {!r}, want {!r}".format(name, got, want))


def _expected_check_ids():
    try:
        with open(CHECKS_MANIFEST, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        print("SELF-TEST HARNESS ERROR: cannot read {}: {}".format(CHECKS_MANIFEST, exc), file=sys.stderr)
        return None
    for row in data.get("suite", []):
        if isinstance(row, dict) and row.get("id") == SUITE_ID:
            ids = row.get("expected-check-ids")
            if isinstance(ids, list) and ids and all(isinstance(item, str) and item for item in ids):
                return set(ids)
            break
    print("SELF-TEST HARNESS ERROR: missing or malformed suite {!r} in {}".format(SUITE_ID, CHECKS_MANIFEST),
          file=sys.stderr)
    return None


def _lane(name, paths, skips=(), extra=""):
    text = "\n[lane.{}]\npaths = [{}]\n{}".format(name, ", ".join("'{}'".format(p) for p in paths), extra)
    for entry in skips:
        text += "\n[[lane.{}.skip]]\n".format(name)
        text += "".join("{} = '{}'\n".format(key, value) for key, value in entry)
    return text


def _skip(member, reason="fixture reason", ruling="R-1"):
    return (("member", member), ("reason", reason), ("ruling", ruling))


def _outcome(text, members=FIXTURE_MEMBERS, tracked=FIXTURE_TRACKED):
    """("ok", Declarations), ("cannot evaluate", reason) or ("crash", exception type name)."""
    try:
        return ("ok", load_declarations(text, members, lambda: tracked))
    except CannotEvaluate as exc:
        return ("cannot evaluate", str(exc))
    except Exception as exc:  # a crash is red, never a pass
        return ("crash", type(exc).__name__)


def _refused(text, fragment):
    kind, detail = _outcome(text)
    return kind == "cannot evaluate" and fragment in detail


def _picked(changes, decl, members=FIXTURE_MEMBERS):
    try:
        selected, trigger, detail = select(changes, decl, members)
    except Exception as exc:  # a crash is red, never a pass
        return ("crash", type(exc).__name__)
    return (sorted(selected), summary(frozenset(members), selected, trigger, detail))


def _raw(old_mode, new_mode, status, path):
    return ":{} {} {} {} {}".format(old_mode, new_mode, "1" * 40, "2" * 40, status).encode("ascii") + b"\0" + path + b"\0"


def _run_capture(root, argv, text, members=FIXTURE_MEMBERS):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = run(root, argv, lambda _root: frozenset(members), lambda _root: text)
        except Exception as exc:  # a crash is red, never a pass
            code = "crash " + type(exc).__name__
    return code, out.getvalue().splitlines(), err.getvalue()


def _fixture_env():
    sys.path.insert(0, str(TOOLS_DIR))
    from _git_fixture_env import git_fixture_env
    return git_fixture_env(GIT_AUTHOR_NAME="fixture", GIT_COMMITTER_NAME="fixture",
                           GIT_AUTHOR_EMAIL="fixture@example.invalid",
                           GIT_COMMITTER_EMAIL="fixture@example.invalid")


def _fixture_git(path, *args, env):
    return subprocess.run(["git", "-C", str(path), "-c", "gc.auto=0", "-c", "gc.autoDetach=false",
                           "-c", "maintenance.auto=false", *args], check=True, capture_output=True,
                          timeout=GIT_TIMEOUT, env=env).stdout


def _fixture_commit(repo, message, env):
    _fixture_git(repo, "add", "-A", env=env)
    _fixture_git(repo, "commit", "-q", "-m", message, env=env)
    return _fixture_git(repo, "rev-parse", "HEAD", env=env).decode("ascii").strip()


def _fixture_repo(base, env):
    repo = base / "repo"
    for rel in ("site/a.html", "site/index.html", "README.md", "docs/a.md", "tools/check_x.py"):
        os.makedirs((repo / rel).parent, exist_ok=True)
        (repo / rel).write_text("a\n")
    _fixture_git(repo, "init", "-q", "-b", "main", env=env)
    return repo, _fixture_commit(repo, "base", env)


def _production_nodes():
    """The AST nodes of this module's production section, read from its own source."""
    source = Path(__file__).read_text(encoding="utf-8")
    end = next(number for number, line in enumerate(source.splitlines(), 1) if line.startswith(PRODUCTION_END))
    return [node for top in ast.parse(source).body if top.lineno < end for node in ast.walk(top)]


def _first_element(node):
    while isinstance(node, ast.BinOp):
        node = node.left
    if isinstance(node, ast.List) and node.elts and isinstance(node.elts[0], ast.Constant):
        return node.elts[0].value
    return None


def _launch_offenders(nodes):
    offenders = []
    for node in nodes:
        if isinstance(node, ast.Attribute) and node.attr == "addaudithook":
            offenders.append("audit hook at line {}".format(node.lineno))
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and (
                ".pth" in node.value or "venv" in node.value):
            offenders.append("interpreter-setup text at line {}".format(node.lineno))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            owner = node.func.value.id if isinstance(node.func.value, ast.Name) else None
            if owner == "subprocess" and (node.func.attr != "run" or not node.args
                                          or _first_element(node.args[0]) != "git"):
                offenders.append("non-git launch at line {}".format(node.lineno))
            if owner == "os" and re.fullmatch(r"system|popen|exec[a-z]*|spawn[a-z]*|posix_spawnp?|fork[a-z]*",
                                              node.func.attr):
                offenders.append("os launch at line {}".format(node.lineno))
    return offenders


def _git_verb_offenders(nodes):
    offenders = []
    for node in nodes:
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_git"):
            continue
        argv = node.args[1] if len(node.args) > 1 else None
        if not isinstance(argv, ast.List) or not argv.elts or not isinstance(argv.elts[0], ast.Constant):
            offenders.append("unliteral git argv at line {}".format(node.lineno))
            continue
        verb = argv.elts[0].value
        named = sum(1 for item in argv.elts if not isinstance(item, ast.Constant))
        if verb not in GIT_VERBS:
            offenders.append("git {} at line {}".format(verb, node.lineno))
        elif verb == "diff" and named != 2:
            offenders.append("git diff naming {} revisions at line {}".format(named, node.lineno))
        elif verb == "ls-tree" and named != 1:
            offenders.append("git ls-tree naming {} revisions at line {}".format(named, node.lineno))
    return offenders


def self_test(report_path=None):
    if report_path is not None:
        # Finalized at interpreter exit by tools/_selftest_exit_report.py; nothing writes it in band.
        sys.path.insert(0, str(TOOLS_DIR))
        import _selftest_exit_report
        _selftest_exit_report.arm(report_path, SUITE_ID, EXECUTED)
    expected = _expected_check_ids()
    if expected is None:
        return 2
    members = sorted(FIXTURE_MEMBERS)
    site_skips_x = Declarations(frozenset(), frozenset({PROBE}), {"site": Lane(("site/",), frozenset({X}))})
    with open(Path(__file__).resolve().parent / "affected_gates.toml", encoding="utf-8") as handle:
        shipped = handle.read()
    # ---------- the closed grammar ----------
    with tempfile.TemporaryDirectory() as scratch:
        raw_file = Path(scratch) / "raw"
        raw_file.write_bytes(_raw("100644", "100644", "M", b"site/a.html"))
        code, out, err = _run_capture(Path(scratch), ["--raw-file", str(raw_file)], "version = 1\n")
    check("grammar/version-must-be-2", (code, out, "cannot evaluate: version must be 2" in err),
          (2, members, True))
    check("grammar/unknown-key-refused", _refused(V2 + _lane("site", ["site/"], extra="extra = 1\n"), "'extra'"),
          True)
    check("grammar/no-wildcards",
          [_refused(V2 + _lane("site", [path]), repr(char)) for path, char in
           (("site/*.html", "*"), ("site/[a]", "["), ("site/{a}", "{"), ("site\\a", "\\"), ("site/?", "?"))],
          [True] * 5)
    check("grammar/prefix-ends-slash",
          [_refused(V2 + _lane("site", ["site"]), "without a trailing /"),
           _outcome(V2 + _lane("site", ["site/"]))[0], _outcome(V2 + _lane("site", ["site/a.html"]))[0],
           _refused(V2 + _lane("site", ["site/none.html"]), "not a tracked file")],
          [True, "ok", "ok", True])
    check("grammar/bad-components",
          [_refused(V2 + _lane("site", [path]), why) for path, why in
           (("../x", "component"), ("/site/", "absolute"), ("site//a", "component"))],
          [True] * 3)
    check("grammar/gate-code-refused",
          [_refused(V2 + _lane("site", [path]), "gate code") for path in ("tools/", "tools/x.py", "opf/tools/", "lib/")],
          [True] * 4)
    check("lane/skip-needs-reason-and-ruling",
          [_refused(V2 + _lane("site", ["site/"], [entry]), "lacks a non-empty " + key) for key, entry in
           (("reason", (("member", X), ("ruling", "R-1"))), ("ruling", (("member", X), ("reason", "r"))),
            ("reason", _skip(X, reason=" ")), ("ruling", _skip(X, ruling="")))],
          [True] * 4)
    check("lane/skip-names-roster-member",
          _refused(V2 + _lane("site", ["site/"], [_skip("tools/not_a_member.py")]), "not a roster member"), True)
    check("lane/never-skip-conflict",
          _refused(V2 + _lane("site", ["site/"], [_skip(PROBE)]), "never-skip holds"), True)
    # ---------- the selection ----------
    check("select/empty-change-full", _picked([], site_skips_x), (members, "SELECTED ALL 5: empty change"))
    no_lanes = _outcome(shipped)
    check("select/no-lanes-full",
          (no_lanes[0], no_lanes[1].lanes if no_lanes[0] == "ok" else None,
           _picked([Change("site/a.html", False, False)], no_lanes[1]) if no_lanes[0] == "ok" else None),
          ("ok", {}, (members, "SELECTED ALL 5: path in no lane: site/a.html")))
    check("select/uncovered-full",
          _picked([Change("site/a.html", False, False), Change("README.md", False, False)], site_skips_x),
          (members, "SELECTED ALL 5: path in no lane: README.md"))
    gate_lane = Declarations(frozenset(), frozenset({PROBE}), {"tools": Lane(("tools/",), frozenset({X}))})
    check("select/gate-code-full", _picked([Change("tools/x.py", False, False)], gate_lane),
          (members, "SELECTED ALL 5: gate code path: tools/x.py"))
    full_roster = _outcome(V2.replace("full-roster = []", "full-roster = ['site/index.html']")
                           + _lane("site", ["site/"], [_skip(X)]))
    check("select/full-roster-path",
          _picked([Change("site/index.html", False, False)], full_roster[1]) if full_roster[0] == "ok" else full_roster,
          (members, "SELECTED ALL 5: full-roster path: site/index.html"))
    check("select/gitlink-full",
          _picked(parse_raw_diff(_raw("100644", "160000", "T", b"site/vendor"), "fixture"), site_skips_x),
          (members, "SELECTED ALL 5: gitlink change: site/vendor"))
    check("select/symlink-full",
          [_picked(parse_raw_diff(_raw(old, new, status, b"site/link"), "fixture"), site_skips_x)[1]
           for old, new, status in (("000000", "120000", "A"), ("120000", "000000", "D"), ("100644", "120000", "T"))],
          ["SELECTED ALL 5: symlink change: site/link"] * 3)
    check("select/bytecode-full",
          [_picked([Change(path, False, False)], site_skips_x)[1] for path in ("site/x.pyc", "site/__pycache__/a")],
          ["SELECTED ALL 5: bytecode path: site/x.pyc", "SELECTED ALL 5: bytecode path: site/__pycache__/a"])
    with tempfile.TemporaryDirectory() as scratch:
        raw_file = Path(scratch) / "raw"
        raw_file.write_bytes(_raw("100644", "100644", "M", b"site/\xff"))
        code, out, err = _run_capture(Path(scratch), ["--raw-file", str(raw_file)], shipped)
    check("select/non-utf8-cannot-evaluate", (code, out, "not strict UTF-8" in err), (2, members, True))
    two_lanes = Declarations(frozenset(), frozenset({PROBE}),
                             {"a": Lane(("site/",), frozenset({X})), "b": Lane(("docs/",), frozenset())})
    check("select/skip-requires-every-touched-lane",
          _picked([Change("site/a.html", False, False), Change("docs/a.md", False, False)], two_lanes),
          (members, "SELECTED 5 of 5: lanes a, b"))
    probe_lane = Declarations(frozenset(), frozenset({PROBE}), {"site": Lane(("site/",), frozenset({PROBE, X}))})
    check("select/never-skip-honoured", PROBE in _picked([Change("site/a.html", False, False)], probe_lane)[0], True)
    grown = FIXTURE_MEMBERS | {"tools/check_new.py"}
    check("select/new-member-selected-by-default",
          _picked([Change("site/a.html", False, False)], site_skips_x, grown),
          (sorted(grown - {X}), "SELECTED 5 of 6: lanes site"))
    check("select/site-only-skips", _picked([Change("site/a.html", False, False)], site_skips_x),
          (sorted(FIXTURE_MEMBERS - {X}), "SELECTED 4 of 5: lanes site"))
    # ---------- the CLI over synthetic repositories ----------
    env = _fixture_env()
    site_text = V2 + _lane("site", ["site/"], [_skip(X)])
    with tempfile.TemporaryDirectory() as scratch:
        repo, base = _fixture_repo(Path(scratch), env)
        _fixture_git(repo, "config", "diff.renames", "true", env=env)
        _fixture_git(repo, "mv", "README.md", "site/r.html", env=env)
        _fixture_commit(repo, "rename", env)
        code, out, _err = _run_capture(repo, ["--base", base, "--head", "HEAD"], site_text)
        check("cli/rename-both-sides", (code, out), (0, members + ["SELECTED ALL 5: path in no lane: README.md"]))
        raw_file = Path(scratch) / "records"
        raw_file.write_bytes(_fixture_git(repo, "diff", "--raw", "-z", "--no-renames", "--abbrev=40", base,
                                          "HEAD", env=env))
        plain_file = Path(scratch) / "plain"
        plain_file.write_bytes(b"site/a.html\0site/index.html\0")
        check("cli/raw-file-only",
              [_run_capture(repo, ["--raw-file", str(raw_file)], site_text)[:2] == (code, out),
               _run_capture(repo, ["--raw-file", str(plain_file)], site_text)[:2]],
              [True, (2, members)])
        _fixture_git(repo, "checkout", "-q", "-b", "a", base, env=env)
        (repo / "site" / "a.html").write_text("a1\n")
        a1 = _fixture_commit(repo, "a1", env)
        _fixture_git(repo, "checkout", "-q", "-b", "b", base, env=env)
        (repo / "docs" / "a.md").write_text("b1\n")
        b1 = _fixture_commit(repo, "b1", env)
        _fixture_git(repo, "checkout", "-q", "a", env=env)
        _fixture_git(repo, "merge", "-q", "--no-ff", "-m", "ma", b1, env=env)
        _fixture_git(repo, "checkout", "-q", "b", env=env)
        _fixture_git(repo, "merge", "-q", "--no-ff", "-m", "mb", a1, env=env)
        code, out, err = _run_capture(repo, ["--base", "a", "--head", "b"], site_text)
        check("cli/merge-base-unique", (code, out, "expected one merge base" in err), (2, members, True))
        shallow = Path(scratch) / "shallow"
        subprocess.run(["git", "-c", "protocol.file.allow=always", "clone", "-q", "--depth", "1",
                        "file://" + str(repo), str(shallow)], check=True, capture_output=True,
                       timeout=GIT_TIMEOUT, env=env)
        code, out, err = _run_capture(shallow, ["--base", "HEAD", "--head", "HEAD"], V2)
        check("cli/shallow-refused", (code, out, "shallow" in err), (2, members, True))
        bare = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve())], capture_output=True,
                              text=True, timeout=GIT_TIMEOUT, cwd=scratch, env=env)
        check("cli/bare-launch-usage", (bare.returncode, bare.stdout, bare.stderr.startswith("usage:")),
              (2, "", True))
    # ---------- the production section's own source ----------
    nodes = _production_nodes()
    check("structure/selector-runs-no-gate", _launch_offenders(nodes), [])
    check("structure/committed-inputs-only", _git_verb_offenders(nodes), [])

    for check_id in sorted(expected - _EXECUTED_SET):
        FAILURES.append("execution-set/missing: {}".format(check_id))
    for check_id in sorted(_EXECUTED_SET - expected):
        FAILURES.append("execution-set/extra: {}".format(check_id))
    if FAILURES:
        print("FAIL: affected_gates self-test")
        for failure in FAILURES:
            print("  - " + failure)
        return 1
    print("PASS: affected_gates self-test: {} unique checks executed (the closed declaration grammar, the "
          "full-roster triggers, the every-touched-lane skip rule, never-skip, the committed-diff reading "
          "over synthetic repositories, and the production section's launches); execution set reconciled "
          "against tools/selftest_checks.toml".format(len(EXECUTED)))
    return 0


def main(argv=None):
    if argv is None:
        # The process entry: the command line, ended through the execution-report finalizer when the
        # self-test armed it.
        code = main(sys.argv[1:])
        finalizer = sys.modules.get("_selftest_exit_report")
        (sys.exit if finalizer is None else finalizer.exit_with)(code)
    argv = list(argv)
    if argv == ["--self-test"]:
        return self_test()
    if len(argv) == 2 and argv[0] == "--execution-report" and os.path.isabs(argv[1]):
        return self_test(argv[1])
    return run(ROOT, argv, roster_members, read_declarations)


# The child-status guard: an inline copy of the canonical guard in opf/tools/_child_status.py, which
# tools/check_child_status_coverage.py pins this copy to by AST. This tool starts git and reads its exit
# status (subprocess), so under an ignored SIGCHLD a failed read would look like a success; the guard runs
# at the entry line, before main() dispatches.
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
    sys.exit(_child_status_refusal_exit("affected_gates.py") or main())
