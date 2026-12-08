#!/usr/bin/env python3
"""Train merge regeneration (train-regen), change 1 of the train merge redesign: a LIBRARY, with no audit
or builder command line. It replays one train member merge, applies the conflict policy and regenerates
the five generated outputs, giving the expected tree E of that merge.

  train_regen.py --self-test [--execution-report ABS_PATH]
  any other argument list is refused (exit 2) before any read

Library entry points (exit-code style results: 0 pass, 1 refused, 2 cannot evaluate):
  replay(repo, base, p1, p2)            git merge-tree --write-tree -z --name-only --merge-base=BASE P1 P2
                                        under REPLAY_PINS (copied from the parked PR head's
                                        tools/check_merge_resolution.py), in a temporary bare repository
                                        that borrows repo's objects. Returns the merged tree Tm, the clean
                                        flag, the conflicted set C (the conflicted-path section plus every
                                        path named by a record whose kind starts with CONFLICT) and the
                                        records. Any exit other than 0 or 1, a malformed or truncated
                                        record, or a conflict naming no path raises CannotEvaluate.
  conflict_policy(repo, result)         P1 a path of C outside OUTPUTS: 1. P2 a CONFLICT record on an
                                        output whose kind is not contents, add/add or modify/delete: 1.
                                        P3 an output in Tm that is not a 100644 or 100755 blob, or .aiqt or
                                        .aiqt/release present and not a tree: 1. P4 otherwise eligible: the
                                        content of all five outputs is discarded and regenerated.
  regen(repo, tm)                       REGEN(Tm): read-tree Tm into an empty index of a scratch
                                        repository; force-remove the outputs; check out with conversions
                                        off (info/attributes and core.autocrlf=false); run the tree's own
                                        tools/gen_manifest.py --root; re-add each output as a 100644 blob;
                                        run --check --root; write-tree gives E; diff-tree Tm E must list
                                        only outputs, and after `update-index -q --refresh` diff-files
                                        --quiet must exit 0 and ls-files --others must be empty.
  expected_tree(repo, base, p1, p2)     (0, E), (1, reason) or (2, reason).
  merge_verdict(repo, base, p1, p2, t)  0 when the tree id t equals E, 1 when it differs, else the
                                        expected_tree code.

Every git launch drops the caller's GIT_ variables and pins the global and system configuration to
os.devnull, so ambient configuration cannot change the replay or the regeneration. Generator output is
captured, never forwarded.

Residuals: the git binary on PATH and its ort merge are trusted; the guard proves only the final tree
change of the regeneration, not that the generator never touched another path in between.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: train_regen.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import contextlib
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

# The generator's five outputs (tools/gen_manifest.py GENERATED_OUTPUTS_REL); the self-test checks this
# literal against the checkout's generator source.
OUTPUTS = (".gitattributes", ".aiqt/manifest.toml", ".aiqt/release/root.txt",
           ".aiqt/release/announce-snippet.txt", ".aiqt/frozen.json")
OUTPUT_DIRS = (".aiqt", ".aiqt/release")
GENERATOR_REL = "tools/gen_manifest.py"
# The conflict kinds an output may carry and still be regenerated (P2).
SUPPORTED_CONFLICTS = ("CONFLICT (contents)", "CONFLICT (add/add)", "CONFLICT (modify/delete)")
# Pinned for the replay so ambient configuration cannot change the inventory (copied from the parked PR
# head's tools/check_merge_resolution.py).
REPLAY_PINS = (
    "-c", "core.hooksPath=" + os.devnull,
    "-c", "core.attributesFile=" + os.devnull,
    "-c", "rerere.enabled=false",
    "-c", "merge.renormalize=false",
    "-c", "merge.renames=true",
    "-c", "merge.directoryRenames=conflict",
    "-c", "merge.conflictStyle=merge",
    "-c", "core.autocrlf=false",
)
# Pinned for every REGEN git launch: no text conversion, no hooks, no automatic maintenance.
REGEN_PINS = (
    "-c", "core.autocrlf=false",
    "-c", "core.attributesFile=" + os.devnull,
    "-c", "core.hooksPath=" + os.devnull,
    "-c", "gc.auto=0",
    "-c", "maintenance.auto=false",
)
CHECKOUT_ATTRIBUTES = "* -text !eol -filter -ident !working-tree-encoding\n"
OID_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
GIT_TIMEOUT = 600
GENERATOR_TIMEOUT = 900
# The rules the self-test's flip cases switch off one at a time (each is on in every real run).
RULES = {
    "scrub-env": True,          # drop GIT_ variables, pin global and system config to os.devnull
    "conversion-pins": True,    # REGEN_PINS core.autocrlf=false and the info/attributes write
    "replay-exit": True,        # merge-tree exit other than 0 or 1 is cannot-evaluate
    "record-truncated": True,   # a truncated message record is cannot-evaluate
    "record-parse": True,       # an unparseable record count is cannot-evaluate
    "record-joins-c": True,     # every path of a CONFLICT record joins C
    "p1": True,
    "p3": True,
    "create-missing-output": True,  # an output missing from Tm is created, not refused
    "regenerate": True,         # P4: discard and regenerate the outputs
    "generator-present": True,  # a missing generator is cannot-evaluate
    "generator-exit": True,     # a nonzero generator exit is cannot-evaluate
    "generator-exit-2-is-2": True,  # a generator exit 2 stays cannot-evaluate (never mapped to 1)
    "outputs-100644": True,     # outputs re-added as 100644, never with Tm's mode
    "check-after-write": True,  # step 6, --check after writing
    "diff-tree-only-outputs": True,
    "index-refresh": True,      # update-index -q --refresh before diff-files --quiet
    "diff-files": True,
    "no-untracked": True,
    "step7-porcelain": False,   # flip only: step 7 as "status --porcelain is empty"
    "keep-special-entries": True,  # symlink and gitlink entries reach the generator
}


class CannotEvaluate(Exception):
    """An input this tool cannot judge: unreadable, unsupported or malformed. Exit 2, never a pass."""


class Refused(Exception):
    """A merge the conflict policy refuses (exit 1)."""


def _git_env():
    """The environment for every git and generator launch: GIT_ variables dropped, the global and system
    configuration pinned to os.devnull, the system configuration off and the C locale."""
    env = dict(os.environ)
    if RULES["scrub-env"]:
        env = {key: value for key, value in env.items() if not key.startswith("GIT_")}
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_CONFIG_GLOBAL"] = os.devnull
        env["GIT_CONFIG_SYSTEM"] = os.devnull
    env["LC_ALL"] = "C"
    return env


def git(repo, args, ok=(0,), stdin=None, pins=()):
    """Run git against repo (replacement objects off) and return the completed process."""
    argv = ["git", "--no-replace-objects", "-C", str(repo), "-c", "core.fsmonitor=false"] + list(pins) + list(args)
    try:
        proc = subprocess.run(argv, input=stdin, capture_output=True, env=_git_env(), timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("cannot run git {} ({})".format(args[0], exc)) from None
    if proc.returncode not in ok:
        detail = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise CannotEvaluate("git {} failed (exit {}): {}".format(
            args[0], proc.returncode, detail[-1] if detail else "no diagnostic"))
    return proc


def _out(proc):
    return proc.stdout.decode("utf-8", "surrogateescape").strip()


def _regen_pins():
    return REGEN_PINS if RULES["conversion-pins"] else REGEN_PINS[6:]


def _borrowing_repo(repo, prefix, bare):
    """A fresh temporary repository (its path) that borrows repo's objects through an alternates file, in
    repo's object format, with no hooks and no attributes of its own."""
    objects = _out(git(repo, ["rev-parse", "--path-format=absolute", "--git-path", "objects"]))
    object_format = _out(git(repo, ["rev-parse", "--show-object-format"]))
    if object_format not in ("sha1", "sha256"):
        raise CannotEvaluate("unknown object format {!r}".format(object_format))
    scratch = tempfile.mkdtemp(prefix=prefix)
    try:
        git(scratch, ["init", "-q", "--template=", "--object-format=" + object_format]
            + (["--bare"] if bare else []) + ["."])
        git_dir = scratch if bare else os.path.join(scratch, ".git")
        os.makedirs(os.path.join(git_dir, "objects", "info"), exist_ok=True)
        with open(os.path.join(git_dir, "objects", "info", "alternates"), "w", encoding="utf-8") as handle:
            handle.write(objects + "\n")
    except BaseException:
        shutil.rmtree(scratch, ignore_errors=True)
        raise
    return scratch


def _run_merge_tree(scratch, args, pins):
    """(exit code, stdout) of one merge-tree launch; a module global so the self-test can inject one."""
    proc = git(scratch, args, ok=(0, 1, 2, 3, 4, 5, 128, 129), pins=pins)
    return proc.returncode, proc.stdout


def _part(parts, index):
    return parts[index] if 0 <= index < len(parts) else b""


def parse_merge_tree(code, stdout):
    """{tree, clean, conflicted, records} of one merge-tree -z --name-only run (exit code and stdout)."""
    if code not in (0, 1) and RULES["replay-exit"]:
        raise CannotEvaluate("merge-tree exited {}".format(code))
    parts = stdout.split(b"\0")
    tree = parts[0].decode("ascii", "replace").strip() if parts else ""
    if not OID_RE.fullmatch(tree):
        raise CannotEvaluate("merge-tree printed no result tree")
    result = {"tree": tree, "clean": code == 0, "conflicted": [], "records": []}
    if code == 0:
        return result
    conflicted, index = set(), 1
    while index < len(parts) and parts[index] != b"":
        conflicted.add(parts[index].decode("utf-8", "surrogateescape"))
        index += 1
    index += 1
    while index < len(parts) and parts[index] != b"":
        try:
            count = int(parts[index])
        except ValueError:
            if RULES["record-parse"]:
                raise CannotEvaluate("unparseable merge-tree message record") from None
            count = 0
        if (count < 0 or index + count + 2 >= len(parts)) and RULES["record-truncated"]:
            raise CannotEvaluate("truncated merge-tree message record")
        paths = [p.decode("utf-8", "surrogateescape") for p in parts[index + 1:index + 1 + max(count, 0)]]
        kind = _part(parts, index + 1 + count).decode("utf-8", "replace")
        message = _part(parts, index + 2 + count).decode("utf-8", "replace").strip()
        index += max(count, 0) + 3
        result["records"].append((paths, kind, message))
        if kind.startswith("CONFLICT") and RULES["record-joins-c"]:
            conflicted.update(paths)
    if not conflicted:
        raise CannotEvaluate("merge-tree reported a conflict but named no conflicted path")
    result["conflicted"] = sorted(conflicted)
    return result


def replay(repo, base, p1, p2):
    """The replay of merging p1 and p2 over base (parse_merge_tree's mapping)."""
    for rev in (base, p1, p2):
        if not isinstance(rev, str) or not OID_RE.fullmatch(rev):
            raise CannotEvaluate("{!r} is not a full object id".format(rev))
    scratch = _borrowing_repo(repo, "train-regen-replay-", bare=True)
    try:
        empty = _out(git(scratch, ["hash-object", "-w", "-t", "tree", "--stdin"], stdin=b""))
        if not OID_RE.fullmatch(empty):
            raise CannotEvaluate("could not write the empty tree for the attribute source")
        pins = REPLAY_PINS + ("-c", "attr.tree=" + empty, "--attr-source=" + empty)
        code, stdout = _run_merge_tree(scratch, ["merge-tree", "--write-tree", "-z", "--name-only",
                                                 "--merge-base=" + base, p1, p2], pins)
        result = parse_merge_tree(code, stdout)
        _import_loose_objects(os.path.join(scratch, "objects"),
                              _out(git(repo, ["rev-parse", "--path-format=absolute", "--git-path", "objects"])))
        return result
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def list_tree(repo, treeish):
    """{path: (mode, type, oid)} for every entry of treeish, recursively, trees included (-t)."""
    proc = git(repo, ["ls-tree", "-r", "-t", "-z", "--full-tree", treeish])
    entries = {}
    for record in proc.stdout.split(b"\0"):
        if not record:
            continue
        head, sep, name = record.partition(b"\t")
        fields = head.split(b" ")
        if not sep or len(fields) != 3:
            raise CannotEvaluate("unparseable ls-tree record {!r}".format(record[:80]))
        mode, kind, oid = (field.decode("ascii", "replace") for field in fields)
        entries[name.decode("utf-8", "surrogateescape")] = (mode, kind, oid)
    return entries


def conflict_policy(repo, result):
    """'eligible', or raise Refused naming the rule (P1 to P3)."""
    if RULES["p1"]:
        outside = [path for path in result["conflicted"] if path not in OUTPUTS]
        if outside:
            raise Refused("P1: conflicted path(s) outside the generated outputs: {}; resolve in the member, "
                          "rebased on main".format(", ".join(outside)))
    for paths, kind, _message in result["records"]:
        if kind.startswith("CONFLICT") and kind not in SUPPORTED_CONFLICTS \
                and any(path in OUTPUTS for path in paths):
            raise Refused("P2: structural conflict {} on {}".format(kind, ", ".join(paths)))
    entries = list_tree(repo, result["tree"])
    if RULES["p3"]:
        for path in OUTPUT_DIRS:
            if path in entries and entries[path][1] != "tree":
                raise Refused("P3: {} is a {} in the merged tree, not a tree".format(path, entries[path][1]))
        for path in OUTPUTS:
            if path in entries and (entries[path][1] != "blob" or entries[path][0] not in ("100644", "100755")):
                raise Refused("P3: output {} is {} {} in the merged tree".format(path, *entries[path][:2]))
    if not RULES["create-missing-output"]:
        missing = [path for path in OUTPUTS if path not in entries]
        if missing:
            raise Refused("missing output(s): {}".format(", ".join(missing)))
    return "eligible"


def _run_generator(worktree, args):
    generator = os.path.join(worktree, GENERATOR_REL)
    if RULES["generator-present"] and not os.path.isfile(generator):
        raise CannotEvaluate("{} is absent from the merged tree".format(GENERATOR_REL))
    try:
        proc = subprocess.run([sys.executable, "-I", "-B", generator] + args + ["--root", worktree],
                              capture_output=True, env=_git_env(), timeout=GENERATOR_TIMEOUT, cwd=worktree)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("cannot run the generator ({})".format(exc)) from None
    return proc


def _import_loose_objects(source, destination):
    """Copy the scratch repository's loose objects (the regenerated blobs and E's trees) into repo's object
    store, so E is readable there once the scratch repository is removed; an existing object is kept."""
    for name in sorted(os.listdir(source)):
        if len(name) != 2 or not all(ch in "0123456789abcdef" for ch in name):
            continue
        os.makedirs(os.path.join(destination, name), exist_ok=True)
        for entry in sorted(os.listdir(os.path.join(source, name))):
            target = os.path.join(destination, name, entry)
            if not os.path.exists(target):
                shutil.copyfile(os.path.join(source, name, entry), target)


def regen(repo, tm):
    """E for the merged tree tm (module docstring, REGEN); raises CannotEvaluate on any failed step."""
    scratch = _borrowing_repo(repo, "train-regen-regen-", bare=False)
    pins = _regen_pins()
    try:
        git(scratch, ["read-tree", tm], pins=pins)
        if not RULES["keep-special-entries"]:
            for path, (mode, _kind, _oid) in list_tree(scratch, tm).items():
                if mode in ("120000", "160000"):
                    git(scratch, ["update-index", "--force-remove", "--", path], pins=pins)
        git(scratch, ["update-index", "--force-remove", "--"] + list(OUTPUTS), pins=pins)
        if RULES["conversion-pins"]:
            os.makedirs(os.path.join(scratch, ".git", "info"), exist_ok=True)
            with open(os.path.join(scratch, ".git", "info", "attributes"), "w", encoding="utf-8") as handle:
                handle.write(CHECKOUT_ATTRIBUTES)
        git(scratch, ["checkout-index", "-a", "-f"], pins=pins)
        proc = _run_generator(scratch, [])
        if proc.returncode != 0 and RULES["generator-exit"]:
            if proc.returncode == 2 and not RULES["generator-exit-2-is-2"]:
                raise Refused("generator exited 2")
            raise CannotEvaluate("the generator exited {}".format(proc.returncode))
        for path in OUTPUTS:
            full = os.path.join(scratch, path)
            if os.path.islink(full) or not os.path.isfile(full):
                raise CannotEvaluate("output {} is not a regular file after generation".format(path))
            blob = _out(git(scratch, ["hash-object", "-w", "--no-filters", "--", path], pins=pins))
            mode = "100644"
            if not RULES["outputs-100644"]:
                mode = list_tree(scratch, tm).get(path, ("100644",))[0]
            git(scratch, ["update-index", "--add", "--cacheinfo", "{},{},{}".format(mode, blob, path)], pins=pins)
        if RULES["check-after-write"]:
            proc = _run_generator(scratch, ["--check"])
            if proc.returncode != 0:
                raise CannotEvaluate("the generator's --check exited {} right after writing".format(proc.returncode))
        e = _out(git(scratch, ["write-tree"], pins=pins))
        _import_loose_objects(os.path.join(scratch, ".git", "objects"),
                              _out(git(repo, ["rev-parse", "--path-format=absolute", "--git-path", "objects"])))
        if RULES["diff-tree-only-outputs"]:
            changed = [p for p in git(scratch, ["diff-tree", "-r", "-z", "--no-renames", "--name-only", tm, e],
                                      pins=pins).stdout.decode("utf-8", "surrogateescape").split("\0") if p]
            extra = [p for p in changed if p not in OUTPUTS]
            if extra:
                raise CannotEvaluate("regeneration changed non-output path(s): {}".format(", ".join(extra)))
        if RULES["step7-porcelain"]:
            if _out(git(scratch, ["status", "--porcelain"], pins=pins)):
                raise CannotEvaluate("status --porcelain is not empty after regeneration")
        else:
            if RULES["index-refresh"]:
                git(scratch, ["update-index", "-q", "--refresh"], ok=(0, 1), pins=pins)
            if RULES["diff-files"] and git(scratch, ["diff-files", "--quiet"], ok=(0, 1), pins=pins).returncode:
                raise CannotEvaluate("the worktree differs from the index after regeneration")
            if RULES["no-untracked"] and _out(git(scratch, ["ls-files", "--others", "-z"], pins=pins)):
                raise CannotEvaluate("regeneration left untracked path(s) in the worktree")
        return e
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def expected_tree(repo, base, p1, p2):
    """(0, E), (1, reason) or (2, reason) for the member merge of p1 and p2 over base."""
    try:
        result = replay(repo, base, p1, p2)
        conflict_policy(repo, result)
        if not RULES["regenerate"]:
            return 0, result["tree"]
        return 0, regen(repo, result["tree"])
    except Refused as exc:
        return 1, str(exc)
    except CannotEvaluate as exc:
        return 2, str(exc)


def _trees_equal(repo, e, t):
    """Tree identity: the comparison is by object id, never by normalized content."""
    return e == t


def merge_verdict(repo, base, p1, p2, t):
    """0 when the recorded tree id t equals E, 1 when it differs, otherwise expected_tree's code."""
    code, value = expected_tree(repo, base, p1, p2)
    if code:
        return code
    return 0 if _trees_equal(repo, value, t) else 1


# SELF-TEST: production code ends here. Every fixture is a scratch repository built with plumbing only;
# each case asserts through the instrumented check() choke point, and the executed id set is reconciled
# against tools/selftest_checks.toml (suite train-regen-selftest), in-run and by
# tools/check_selftest_execution.py. Each flip/ case switches one rule of RULES (or one module global) off
# and asserts its row turns red.

SUITE_ID = "train-regen-selftest"
CHECKS_MANIFEST = Path(__file__).resolve().parent / "selftest_checks.toml"
ROOT = Path(__file__).resolve().parent.parent
FAILURES = []
EXECUTED = []
_EXECUTED_SET = set()


def check(name, got, want):
    if name in _EXECUTED_SET:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name))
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
        print("SELF-TEST HARNESS ERROR: cannot read {}: {}".format(CHECKS_MANIFEST, exc))
        return None
    for row in data.get("suite", []):
        if isinstance(row, dict) and row.get("id") == SUITE_ID:
            ids = row.get("expected-check-ids")
            if isinstance(ids, list) and ids and all(isinstance(item, str) and item for item in ids):
                return set(ids)
            break
    print("SELF-TEST HARNESS ERROR: missing or malformed suite {!r} in {}".format(SUITE_ID, CHECKS_MANIFEST))
    return None


@contextlib.contextmanager
def _patched(rules=None, **names):
    """Switch RULES entries and module globals for the block, then restore them."""
    saved_rules = dict(RULES)
    module = globals()
    saved = {name: module[name] for name in names}
    RULES.update(rules or {})
    module.update(names)
    try:
        yield
    finally:
        RULES.clear()
        RULES.update(saved_rules)
        module.update(saved)


def _normalized_equal(repo, e, t):
    """The flip comparison: blob content with CR and final LF dropped (what tree identity must not be)."""
    def view(tree):
        return {path: (git(repo, ["cat-file", "blob", oid]).stdout.replace(b"\r", b"").rstrip(b"\n")
                       if kind == "blob" else oid)
                for path, (_mode, kind, oid) in list_tree(repo, tree).items() if kind != "tree"}
    return view(e) == view(t)


STUB = r'''import hashlib, os, subprocess, sys
VARIANT = {variant!r}
MARKER = {marker!r}
OUT = {outputs!r}
args = sys.argv[1:]
root = args[args.index("--root") + 1]
if MARKER:
    open(MARKER, "w").write("ran")
if VARIANT == "exit3":
    sys.exit(3)
if VARIANT == "checkfail" and "--check" in args:
    sys.exit(1)
lines = []
for top, dirs, files in os.walk(root):
    dirs[:] = sorted(d for d in dirs if d != ".git")
    for name in files:
        path = os.path.relpath(os.path.join(top, name), root).replace(os.sep, "/")
        if path in OUT or path == "extra.txt" or os.path.islink(os.path.join(top, name)) \
                or (VARIANT == "readme" and path == "README"):
            continue
        with open(os.path.join(top, name), "rb") as handle:
            lines.append(hashlib.sha256(handle.read()).hexdigest() + " " + path)
body = "\n".join(sorted(lines)) + "\n"
digest = hashlib.sha256(body.encode()).hexdigest()
want = {{OUT[0]: "# generated\n", OUT[1]: body, OUT[2]: digest + "\n", OUT[3]: "root " + digest + "\n",
        OUT[4]: "{{\"n\": " + str(len(lines)) + "}}\n"}}
if "--check" in args:
    for path, text in want.items():
        try:
            with open(os.path.join(root, path), "rb") as handle:
                if handle.read() != text.encode():
                    sys.exit(1)
        except OSError:
            sys.exit(1)
    sys.exit(0)
for path, text in want.items():
    os.makedirs(os.path.dirname(os.path.join(root, path)) or root, exist_ok=True)
    with open(os.path.join(root, path), "wb") as handle:
        handle.write(text.encode())
if VARIANT == "extra":
    open(os.path.join(root, "extra.txt"), "w").write("x\n")
if VARIANT == "index6":
    open(os.path.join(root, "extra.txt"), "w").write("x\n")
    subprocess.run(["git", "-C", root, "update-index", "--add", "extra.txt"], check=True)
if VARIANT == "readme":
    open(os.path.join(root, "README"), "a").write("edited\n")
'''


class _Fixtures:
    def __init__(self, tmp):
        self.tmp = tmp
        self.count = 0

    def repo(self, borrow=None):
        self.count += 1
        path = os.path.join(self.tmp, "r{}".format(self.count))
        os.makedirs(path)
        git(path, ["init", "-q", "--template=", "."])
        if borrow is not None:
            with open(os.path.join(path, ".git", "objects", "info", "alternates"), "w", encoding="utf-8") as h:
                h.write(borrow + "\n")
        return path

    def blob(self, repo, data):
        return _out(git(repo, ["hash-object", "-w", "--no-filters", "--stdin"], stdin=data))

    def tree(self, repo, files, base_tree=None):
        """A tree: base_tree's entries (or none) with files applied ({path: (mode, bytes|oid)|None})."""
        flat = {}
        if base_tree:
            for path, (mode, kind, oid) in list_tree(repo, base_tree).items():
                if kind != "tree":
                    flat[path] = (mode, oid)
        for path, value in files.items():
            if value is None:
                flat.pop(path, None)
                continue
            mode, data = value
            flat = {p: v for p, v in flat.items() if not p.startswith(path + "/")}
            flat[path] = (mode, data if isinstance(data, str) else self.blob(repo, data))
        return self._mktree(repo, flat)

    def _mktree(self, repo, flat):
        here, sub = {}, {}
        for path, entry in flat.items():
            head, sep, rest = path.partition("/")
            if sep:
                sub.setdefault(head, {})[rest] = entry
            else:
                here[head] = entry
        lines = []
        for name, (mode, oid) in here.items():
            kind = "commit" if mode == "160000" else "blob"
            lines.append("{} {} {}\t{}".format(mode, kind, oid, name))
        for name, entries in sub.items():
            lines.append("040000 tree {}\t{}".format(self._mktree(repo, entries), name))
        return _out(git(repo, ["mktree", "-z"], stdin="\0".join(lines).encode() + (b"\0" if lines else b"")))

    def commit(self, repo, tree, parents=()):
        argv = ["-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit-tree", tree]
        for parent in parents:
            argv += ["-p", parent]
        return _out(git(repo, argv + ["-m", "fixture"]))

    def stub(self, variant="ok", marker=""):
        return STUB.format(variant=variant, marker=marker, outputs=OUTPUTS).encode()

    def stub_repo(self, variant="ok", marker="", extra=None, generator=True):
        """A repository with base commit B (sources a.txt, b.txt, README, the stub and its outputs)."""
        repo = self.repo()
        files = {"a.txt": ("100644", b"a\n"), "b.txt": ("100644", b"b\n"), "README": ("100644", b"readme\n")}
        if generator:
            files[GENERATOR_REL] = ("100644", self.stub(variant, marker))
        files.update(extra or {})
        tree = self.tree(repo, files)
        tree = self.regenerated(repo, tree) if generator and variant == "ok" else tree
        return repo, self.commit(repo, tree)

    def regenerated(self, repo, tree):
        with _patched():
            return regen(repo, tree)

    def side(self, repo, parent, files, regenerate=True):
        tree = self.tree(repo, files, base_tree=parent + "^{tree}")
        if regenerate:
            tree = self.regenerated(repo, tree)
        return self.commit(repo, tree, [parent])

    def with_blob(self, repo, tree, path, data, mode="100644"):
        return self.tree(repo, {path: (mode, data)}, base_tree=tree)


def _code(fn):
    try:
        fn()
        return 0
    except Refused:
        return 1
    except CannotEvaluate:
        return 2


def _reason(fn, phrase):
    """(exit code, whether the diagnostic holds phrase) of fn."""
    try:
        fn()
        return 0, False
    except Refused as exc:
        return 1, phrase in str(exc)
    except CannotEvaluate as exc:
        return 2, phrase in str(exc)


def _self_test_stub(fx):
    # G-1: L and R change different sources and regenerate, so only outputs conflict; T = E.
    repo, base = fx.stub_repo()
    left = fx.side(repo, base, {"a.txt": ("100644", b"a2\n")})
    right = fx.side(repo, base, {"b.txt": ("100644", b"b2\n")})
    replayed = replay(repo, base, left, right)
    check("G-1/only-outputs-conflict", (replayed["clean"], all(p in OUTPUTS for p in replayed["conflicted"])),
          (False, True))
    code, e = expected_tree(repo, base, left, right)
    t = fx.regenerated(repo, fx.tree(repo, {"a.txt": ("100644", b"a2\n"), "b.txt": ("100644", b"b2\n")},
                                     base_tree=base + "^{tree}"))
    check("G-1/verdict-0", (code, merge_verdict(repo, base, left, right, t)), (0, 0))
    with _patched({"regenerate": False}):
        check("flip/G-1/no-regenerate", merge_verdict(repo, base, left, right, t) == 0, False)

    # G-3: T = E except root.txt with CRLF line endings; R-10: a source with CRLF or without its final LF.
    crlf_root = fx.with_blob(repo, t, OUTPUTS[2], git(repo, ["cat-file", "blob", t + ":" + OUTPUTS[2]])
                             .stdout.replace(b"\n", b"\r\n"))
    check("G-3/crlf-root-txt", merge_verdict(repo, base, left, right, crlf_root), 1)
    crlf_source = fx.with_blob(repo, t, "a.txt", b"a2\r\n")
    no_lf_source = fx.with_blob(repo, t, "a.txt", b"a2")
    check("R-10/crlf-source", merge_verdict(repo, base, left, right, crlf_source), 1)
    check("R-10/no-final-lf", merge_verdict(repo, base, left, right, no_lf_source), 1)
    with _patched(_trees_equal=_normalized_equal):
        check("flip/G-3/normalized-compare", merge_verdict(repo, base, left, right, crlf_root) == 1, False)
        check("flip/R-10/normalized-compare",
              [merge_verdict(repo, base, left, right, x) for x in (crlf_source, no_lf_source)] == [1, 1], False)

    # G-4: the generator absent, exiting 3, writing a sixth (untracked) path, or failing --check.
    def g4(variant, generator=True):
        r, b = fx.stub_repo(generator=generator)
        stub = {GENERATOR_REL: ("100644", fx.stub(variant))} if generator else {}
        tree = fx.tree(r, dict(stub, **{"a.txt": ("100644", b"a3\n")}), base_tree=b + "^{tree}")
        return lambda: regen(r, tree)
    # Each row asserts exit 2 from its own check (its diagnostic), so the flip that removes that check
    # turns the row red even where a later check would still end the run with 2.
    def g4_row(variant, generator, rule, phrase):
        run = g4(variant, generator)
        row = _reason(run, phrase)
        with _patched(rule):
            return row, _reason(run, phrase) == (2, True)
    row, flipped = g4_row("ok", False, {"generator-present": False}, "is absent from the merged tree")
    check("G-4/no-generator", row, (2, True))
    check("flip/G-4/no-generator", flipped, False)
    row, flipped = g4_row("exit3", True, {"generator-exit": False}, "the generator exited 3")
    check("G-4/generator-exit-3", row, (2, True))
    check("flip/G-4/generator-exit-3", flipped, False)
    row, flipped = g4_row("extra", True, {"no-untracked": False}, "left untracked")
    check("G-4/untracked-sixth-path", row, (2, True))
    check("flip/G-4/untracked-sixth-path", flipped, False)
    row, flipped = g4_row("checkfail", True, {"check-after-write": False}, "--check exited 1")
    check("G-4/check-fails", row, (2, True))
    check("flip/G-4/check-fails", flipped, False)

    # G-11 (a): one side turns .aiqt/release into a file; the merge is clean.
    l11 = fx.side(repo, base, {".aiqt/release": ("100644", b"not a tree\n")}, regenerate=False)
    r11 = fx.side(repo, base, {"b.txt": ("100644", b"b11\n")}, regenerate=False)
    check("G-11/aiqt-release-file", expected_tree(repo, base, l11, r11)[0], 1)
    with _patched({"p3": False}):
        check("flip/G-11/no-p3", expected_tree(repo, base, l11, r11)[0] == 1, False)
    # G-11 (b): a CONFLICT record names an output and a source (injected merge-tree output).
    tm = left + "^{tree}"
    tm = _out(git(repo, ["rev-parse", tm]))
    fake = (tm + "\0" + OUTPUTS[4] + "\0\0" + "2\0" + OUTPUTS[4] + "\0a.txt\0CONFLICT (contents)\0msg\0\0").encode()
    with _patched(_run_merge_tree=lambda *_: (1, fake)):
        check("G-11/record-names-output-and-source", expected_tree(repo, base, left, right)[0], 1)
        with _patched({"record-joins-c": False}):
            check("flip/G-11/record-paths-not-joined", expected_tree(repo, base, left, right)[0] == 1, False)

    # G-12: one side sets an output to 100755.
    exe_tree = fx.tree(repo, {OUTPUTS[1]: ("100755", git(repo, ["rev-parse", base + ":" + OUTPUTS[1]]).stdout
                                           .decode().strip())}, base_tree=base + "^{tree}")
    l12 = fx.commit(repo, exe_tree, [base])
    r12 = fx.side(repo, base, {"b.txt": ("100644", b"b12\n")}, regenerate=False)

    def g12_mode():
        code, e = expected_tree(repo, base, l12, r12)
        return code, list_tree(repo, e)[OUTPUTS[1]][0] if code == 0 else None
    code, e12 = expected_tree(repo, base, l12, r12)
    check("G-12/e-mode-100644", g12_mode(), (0, "100644"))
    check("G-12/t-equal-e", merge_verdict(repo, base, l12, r12, e12), 0)
    exe_t = fx.tree(repo, {OUTPUTS[1]: ("100755", list_tree(repo, e12)[OUTPUTS[1]][2])}, base_tree=e12)
    check("G-12/t-100755", merge_verdict(repo, base, l12, r12, exe_t), 1)
    with _patched({"outputs-100644": False}):
        check("flip/G-12/keep-tm-mode", g12_mode() == (0, "100644"), False)

    # G-13: one side deletes .aiqt/frozen.json; E holds the generated file.
    l13 = fx.side(repo, base, {OUTPUTS[4]: None}, regenerate=False)
    r13 = fx.side(repo, base, {"b.txt": ("100644", b"b13\n")}, regenerate=False)

    def g13():
        code, e = expected_tree(repo, base, l13, r13)
        return code, (OUTPUTS[4] in list_tree(repo, e)) if code == 0 else None, \
            merge_verdict(repo, base, l13, r13, e) if code == 0 else None
    check("G-13/missing-output-created", g13(), (0, True, 0))
    with _patched({"create-missing-output": False}):
        check("flip/G-13/refuse-missing", g13() == (0, True, 0), False)

    # G-14: the stub adds a sixth path to the index; the stub edits README.
    run = g4("index6")
    check("G-14/tracked-sixth-path", _code(run), 2)
    with _patched({"diff-tree-only-outputs": False}):
        check("flip/G-14/no-diff-tree", _code(run) == 2, False)
    run = g4("readme")
    phrase = "the worktree differs from the index"
    check("G-14/readme-edited", _reason(run, phrase), (2, True))
    with _patched({"diff-files": False}):
        check("flip/G-14/no-diff-files", _reason(run, phrase) == (2, True), False)

    # G-15: an injected merge-tree runner returning a truncated record, a malformed record or exit 5.
    def g15_row(code5, out, rule, phrase):
        with _patched(_run_merge_tree=lambda *_: (code5, out)):
            row = _reason(lambda: replay(repo, base, left, right), phrase)
            with _patched({rule: False}):
                return row, _reason(lambda: replay(repo, base, left, right), phrase) == (2, True)
    row, flipped = g15_row(1, (tm + "\0" + OUTPUTS[4] + "\0\0" + "3\0" + OUTPUTS[4] + "\0").encode(),
                           "record-truncated", "truncated merge-tree message record")
    check("G-15/truncated", row, (2, True))
    check("flip/G-15/truncated", flipped, False)
    row, flipped = g15_row(1, (tm + "\0" + OUTPUTS[4] + "\0\0" + "x\0" + OUTPUTS[4]
                               + "\0CONFLICT (contents)\0m\0\0").encode(),
                           "record-parse", "unparseable merge-tree message record")
    check("G-15/malformed", row, (2, True))
    check("flip/G-15/malformed", flipped, False)
    row, flipped = g15_row(5, (tm + "\0").encode(), "replay-exit", "merge-tree exited 5")
    check("G-15/exit-5", row, (2, True))
    check("flip/G-15/exit-5", flipped, False)

    # G-16: a repository with no HEAD and a valid tree.
    fresh = fx.repo()
    tree16 = fx.tree(fresh, {"a.txt": ("100644", b"a\n"), GENERATOR_REL: ("100644", fx.stub())})
    check("G-16/no-head", _code(lambda: regen(fresh, tree16)), 0)
    with _patched({"step7-porcelain": True}):
        check("flip/G-16/status-porcelain", _code(lambda: regen(fresh, tree16)) == 0, False)
    with _patched({"index-refresh": False}):
        check("flip/G-16/no-refresh", _code(lambda: regen(fresh, tree16)) == 0, False)

    # R-11c: a conflicted binary, then a conflicted symlink, outside the outputs; the generator never runs.
    marker = os.path.join(fx.tmp, "generator-ran")
    r_repo, r_base = fx.stub_repo(marker=marker, extra={"bin.dat": ("100644", b"\0\1\2\n"),
                                                        "link": ("120000", b"a.txt")})
    if os.path.exists(marker):
        os.unlink(marker)
    lb = fx.side(r_repo, r_base, {"bin.dat": ("100644", b"\0left\n")}, regenerate=False)
    rb = fx.side(r_repo, r_base, {"bin.dat": ("100644", b"\0right\n")}, regenerate=False)
    ls = fx.side(r_repo, r_base, {"link": ("120000", b"b.txt")}, regenerate=False)
    rs = fx.side(r_repo, r_base, {"link": ("120000", b"README")}, regenerate=False)

    def r11c(l, r):
        if os.path.exists(marker):
            os.unlink(marker)
        return expected_tree(r_repo, r_base, l, r)[0], os.path.exists(marker)
    check("R-11c/binary-conflict", r11c(lb, rb), (1, False))
    check("R-11c/symlink-conflict", r11c(ls, rs), (1, False))
    with _patched({"p1": False}):
        check("flip/R-11c/no-p1", [r11c(lb, rb), r11c(ls, rs)] == [(1, False), (1, False)], False)


def _self_test_real(fx):
    """F-real: HEAD's tree of this checkout, read through alternates, with the real generator."""
    from _git_fixture_env import caller_env_without_git
    proc = subprocess.run(["git", "-c", "safe.directory=" + str(ROOT), "-C", str(ROOT), "rev-parse",
                           "--path-format=absolute", "--git-path", "objects", "HEAD^{tree}"],
                          capture_output=True, env=caller_env_without_git(), timeout=GIT_TIMEOUT)
    lines = proc.stdout.decode().split()
    if proc.returncode != 0 or len(lines) != 2:
        print("SELF-TEST HARNESS ERROR: cannot read this checkout's objects and HEAD tree")
        sys.exit(2)
    objects, head_tree = lines
    repo = fx.repo(borrow=objects)
    base = fx.commit(repo, head_tree)

    # G-10: E1 equals E2 across two scratch repositories, the second under hostile global configuration.
    left = fx.side(repo, base, {"tools/fixture-left.txt": ("100644", b"left\n")}, regenerate=True)
    right = fx.side(repo, base, {"tools/fixture-right.txt": ("100644", b"right\n")}, regenerate=True)
    other = fx.repo(borrow=objects + "\n" + os.path.join(repo, ".git", "objects"))
    hostile = os.path.join(fx.tmp, "hostile.gitconfig")
    hostile_attrs = os.path.join(fx.tmp, "hostile.attributes")
    with open(hostile_attrs, "w", encoding="utf-8") as handle:
        handle.write("* text eol=crlf\n")
    with open(hostile, "w", encoding="utf-8") as handle:
        handle.write("[core]\n\tautocrlf = true\n\tattributesFile = {}\n".format(hostile_attrs))

    def e_pair():
        e1 = expected_tree(repo, base, left, right)
        saved = os.environ.get("GIT_CONFIG_GLOBAL")
        os.environ["GIT_CONFIG_GLOBAL"] = hostile
        try:
            e2 = expected_tree(other, base, left, right)
        finally:
            if saved is None:
                os.environ.pop("GIT_CONFIG_GLOBAL", None)
            else:
                os.environ["GIT_CONFIG_GLOBAL"] = saved
        return e1, e2
    e1, e2 = e_pair()
    check("G-10/e1-equals-e2", (e1[0], e2[0], e1 == e2), (0, 0, True))
    with _patched({"scrub-env": False, "conversion-pins": False}):
        f1, f2 = e_pair()
        check("flip/G-10/no-scrub-no-pins", f1[0] == 0 and f1 == f2, False)

    # G-6: a conflicted .gitattributes where one side sets `* text eol=crlf`; E is built with conversions
    # off, so T = E (the clean repository's E) gives 0 under the hostile configuration too.
    l6 = fx.side(repo, base, {".gitattributes": ("100644", b"* text eol=crlf\n")}, regenerate=False)
    r6 = fx.side(repo, base, {".gitattributes": ("100644", b"* -text\n")}, regenerate=False)
    code6, e6 = expected_tree(repo, base, l6, r6)

    def g6():
        saved = os.environ.get("GIT_CONFIG_GLOBAL")
        os.environ["GIT_CONFIG_GLOBAL"] = hostile
        try:
            return merge_verdict(other, base, l6, r6, e6)
        finally:
            if saved is None:
                os.environ.pop("GIT_CONFIG_GLOBAL", None)
            else:
                os.environ["GIT_CONFIG_GLOBAL"] = saved
    check("G-6/conflicted-gitattributes-crlf", (code6, g6()), (0, 0))
    with _patched({"scrub-env": False, "conversion-pins": False}):
        check("flip/G-6/conversions-on", g6() == 0, False)

    # R-11a: a declared binary merges and regenerates (0); an undeclared non-UTF-8 file is 2.
    ownership = git(repo, ["cat-file", "blob", head_tree + ":.aiqt/core/ownership.toml"]).stdout
    declared = ownership.replace(b'[checkout]\nbinary = [', b'[checkout]\nbinary = ["tools/fixture.bin", ', 1)
    l11a = fx.side(repo, base, {"tools/fixture.bin": ("100644", b"\xff\xfe\0bin\n"),
                                ".aiqt/core/ownership.toml": ("100644", declared)}, regenerate=False)
    l11u = fx.side(repo, base, {"tools/fixture.bin": ("100644", b"\xff\xfe\0bin\n")}, regenerate=False)
    check("R-11a/declared-binary", expected_tree(repo, base, l11a, right)[0], 0)
    check("R-11a/undeclared-non-utf8", expected_tree(repo, base, l11u, right)[0], 2)
    with _patched({"generator-exit-2-is-2": False}):
        check("flip/R-11a/exit-2-as-1", expected_tree(repo, base, l11u, right)[0] == 2, False)

    # R-11b: a clean merge tracking a symlink, or a gitlink, is 2 in the full pipeline.
    lsym = fx.side(repo, base, {"tools/fixture-link": ("120000", b"gen_manifest.py")}, regenerate=False)
    lgit = fx.side(repo, base, {"tools/fixture-sub": ("160000", base)}, regenerate=False)
    check("R-11b/symlink", expected_tree(repo, base, lsym, right)[0], 2)
    check("R-11b/gitlink", expected_tree(repo, base, lgit, right)[0], 2)
    with _patched({"keep-special-entries": False, "diff-tree-only-outputs": False}):
        check("flip/R-11b/drop-symlink", expected_tree(repo, base, lsym, right)[0] == 2, False)
        check("flip/R-11b/drop-gitlink", expected_tree(repo, base, lgit, right)[0] == 2, False)


def _self_test():
    expected = _expected_check_ids()
    if expected is None:
        return 2
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _git_fixture_env import scrub_git_environment
    scrub_git_environment()
    try:
        tree = ast.parse((ROOT / GENERATOR_REL).read_text(encoding="utf-8"))
        names = ("MANIFEST_REL", "ROOT_REL", "SNIPPET_REL", "ATTRIBUTES_REL", "FROZEN_REL", "OWN_OUTPUTS_REL",
                 "GENERATED_OUTPUTS_REL")
        values = {}
        for node in tree.body:
            if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name) and node.targets[0].id in names):
                continue
            name, value = node.targets[0].id, node.value
            if isinstance(value, ast.Constant):
                values[name] = value.value
            elif isinstance(value, ast.Tuple):
                values[name] = tuple(values.get(e.id) for e in value.elts)
            elif isinstance(value, ast.BinOp) and isinstance(value.left, ast.Name):
                values[name] = values.get(value.left.id, ()) + tuple(values.get(e.id) for e in value.right.elts)
        generated = values.get("GENERATED_OUTPUTS_REL")
    except (OSError, SyntaxError, ValueError, AttributeError, TypeError) as exc:
        generated = repr(exc)
    check("outputs/equal-generator-outputs", generated, OUTPUTS)
    tmp = tempfile.mkdtemp(prefix="train-regen-selftest-")
    try:
        fx = _Fixtures(tmp)
        try:
            _self_test_stub(fx)
            _self_test_real(fx)
        except (CannotEvaluate, Refused) as exc:
            FAILURES.append("fixture error: {}".format(exc))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    executed = set(EXECUTED)
    for failure in FAILURES:
        print("FAIL " + failure)
    if executed != expected:
        print("SELF-TEST HARNESS ERROR: executed ids differ from tools/selftest_checks.toml: missing {}, "
              "unexpected {}".format(sorted(expected - executed), sorted(executed - expected)))
        return 2
    if FAILURES:
        print("train-regen self-test: {} of {} checks failed".format(len(FAILURES), len(EXECUTED)))
        return 1
    print("train-regen self-test: {} checks passed (replay, conflict policy, REGEN, verdict, each row with "
          "its flip); execution set reconciled against tools/selftest_checks.toml".format(len(EXECUTED)))
    return 0


def main(argv=None):
    if argv is None:
        # The process entry: the command line, ended through the execution-report finalizer when the
        # self-test armed it.
        _code = main(sys.argv[1:])
        _finalizer = sys.modules.get("_selftest_exit_report")
        (sys.exit if _finalizer is None else _finalizer.exit_with)(_code)
    argv = list(argv)
    report_path = None
    if len(argv) >= 2 and argv[-2] == "--execution-report" and os.path.isabs(argv[-1]) \
            and argv[:-2] in ([], ["--self-test"]):
        report_path, argv = argv[-1], ["--self-test"]
    if argv == ["--self-test"]:
        if report_path is not None:
            sys.path.append(str(Path(__file__).resolve().parent))
            import _selftest_exit_report
            _selftest_exit_report.arm(report_path, SUITE_ID, EXECUTED)
        return _self_test()
    print("error: train_regen.py is a library; only --self-test [--execution-report ABS_PATH] runs; "
          "fail closed", file=sys.stderr)
    return 2


# The child-status guard: an inline copy of the canonical guard in opf/tools/_child_status.py, which
# tools/check_child_status_coverage.py pins this copy to by AST. This tool starts git and the generator and
# reads their exit statuses (subprocess), so under an ignored SIGCHLD a failing step would read as a pass;
# the guard runs at the entry line, before main() dispatches.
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
    sys.exit(_child_status_refusal_exit("train_regen.py") or main())
