#!/usr/bin/env python3
"""Hermetic git environment for self-test FIXTURES: drop the caller's repository-selecting git
variables so a fixture's git commands can never act on the CALLER's repository.

git exports repository-selecting variables to the processes it launches (a pre-commit or other hook
runs with GIT_INDEX_FILE, and often GIT_DIR, in its environment), and CI runners and wrappers export
their own. A self-test fixture that inherits os.environ and runs git init/add/commit inside its
throwaway temp repo therefore stages and commits into the CALLER's index and refs instead: the
GIT_INDEX_FILE / GIT_DIR / GIT_WORK_TREE family overrides git's cwd-based repository discovery, and
GIT_CONFIG_* and HOME / XDG_CONFIG_HOME inject the caller's configuration (a core.hooksPath there
even executes the caller's hook programs). That breaks test-hermeticity in both directions: the host
is changed, and the verdict depends on ambient state.

The scrub takes the ALLOWLIST stance the pack's other scrubs take (the recovery-snapshot layer in
aiqt_hooks, _opf_observe._scrubbed_env on the OPF side, the selftest-execution gate's launch
environment): EVERY GIT_-prefixed variable is dropped, not an enumerated family, so a variable
outside the author's own examples cannot slip through; the per-user configuration surfaces are
pointed at a scratch HOME and XDG_CONFIG_HOME (a fresh, empty, process-lifetime directory removed at
interpreter exit); and the global and system config files are pinned to os.devnull with
GIT_CONFIG_NOSYSTEM=1. A fixture re-applies only what it sets itself (identity variables and the
like) through keyword overrides.

Two entry points, one scrub, so no call site hand-rolls a variant that reintroduces the inheritance,
plus the one read of the REAL repository the self-tests share:

  git_fixture_env(**overrides) -> dict   a scrubbed COPY of os.environ for a subprocess env= argument
  scrub_git_environment()                the same scrub applied to os.environ IN PLACE, for a
                                         self-test entry point whose fixture git calls (and code
                                         under test) inherit the process environment
  checkout_index_tar(root) -> (bytes, None) or (None, reason)
                                         the staged tree of the real checkout root, read in the
                                         fixture environment with one command-scope trust entry
                                         naming root: no git configuration of the user or the
                                         system is read

DISCLOSED RESIDUAL: the scrub neutralizes the ENVIRONMENT only. The system-wide config is neutralized
only while a descendant keeps the GIT_CONFIG_NOSYSTEM pin (the pin is itself GIT_-prefixed, so a
descendant that scrubs GIT_* drops it, which is why HOME and XDG_CONFIG_HOME are ALSO re-pointed);
the system-wide attributes file is not neutralized (root-owned, the git binary's own trust tier);
and git itself still resolves through the ambient PATH, a trusted-toolchain concern. The in-place
scrub also drops the caller's git TRUST configuration (a safe.directory entry in the caller's global
config) for FIXTURE calls BY DESIGN: a fixture repo in a fresh temp directory needs no trust entry,
but a self-test's read of the real repository does. checkout_index_tar names that trust itself: one
command-scope entry safe.directory=<resolved checkout path> beside git_fixture_env(), so the read works
on a checkout owned by another uid whether or not the user's own configuration trusts it. A resolved
path git would read as a pattern is refused (safe_directory_value).

  index_tree_tar(real, env, trust=None) -> (bytes, None) or (None, reason)
                                         the STAGED tree of the real checkout (its git index) as
                                         an in-memory tar, the fixture source of the real-checkout
                                         self-test cases, so a change is judged before it is
                                         committed; on a clean commit the index equals HEAD. The
                                         tar holds the blobs of the index as they are, each in
                                         the mode of its index entry: replace refs are not
                                         followed, and in the folder git reads no setting and no
                                         attribute that changes an export applies, whether it
                                         comes from outside the tree (for example core.autocrlf,
                                         a smudge filter, export-ignore in .git/info/attributes
                                         and tar.umask) or is committed in it (for example
                                         export-ignore in a .gitattributes). With none set from
                                         outside, no file of this pack's own checkout differs
                                         from what `git archive HEAD` gives on a clean commit. A
                                         sparse index with a folder entry under real is refused
"""
import atexit
from contextlib import contextmanager
from pathlib import Path
import shlex
import os
import shutil
import tempfile

_SCRATCH_HOME = None

# The pins that switch off git's automatic gc and maintenance in fixtures, applied through git's documented environment-config mechanism
# (GIT_CONFIG_COUNT / GIT_CONFIG_KEY_<n> / GIT_CONFIG_VALUE_<n>, command-scope precedence, so a
# repository-local setting cannot re-enable it): a fixture `git commit` otherwise spawns
# `git maintenance run --auto`, which DETACHES (gc.autoDetach, and --detach on current git) and
# keeps repacking and pruning the fixture's .git/objects after the commit subprocess returned,
# racing a later copytree/rmtree/read of that repository (loose objects and their fan-out
# directories vanish mid-traversal, ENOENT). gc.auto=0 disables auto-gc, maintenance.auto=false
# keeps commit from spawning the child at all, and gc.autoDetach=false is defence in depth: a
# gc --auto that still runs stays foreground, inside the caller's wait.
_NO_AUTO_MAINTENANCE = (("gc.auto", "0"), ("gc.autoDetach", "false"), ("maintenance.auto", "false"))
_MAINTENANCE_PIN_VARS = ("GIT_CONFIG_COUNT",) + tuple(
    "GIT_CONFIG_%s_%d" % (kind, index) for index in range(len(_NO_AUTO_MAINTENANCE))
    for kind in ("KEY", "VALUE"))


def _pin_no_auto_maintenance(env):
    """Apply the _NO_AUTO_MAINTENANCE pins to env in place (see the constant's rationale)."""
    env["GIT_CONFIG_COUNT"] = str(len(_NO_AUTO_MAINTENANCE))
    for index, (key, value) in enumerate(_NO_AUTO_MAINTENANCE):
        env["GIT_CONFIG_KEY_%d" % index] = key
        env["GIT_CONFIG_VALUE_%d" % index] = value


def _scratch_home():
    """A process-lifetime empty directory serving as HOME and XDG_CONFIG_HOME for fixture git calls,
    created lazily and removed at interpreter exit (a test leaves the host as it found it)."""
    global _SCRATCH_HOME
    if _SCRATCH_HOME is None or not os.path.isdir(_SCRATCH_HOME):
        _SCRATCH_HOME = tempfile.mkdtemp(prefix="aiqt-git-fixture-home-")
        atexit.register(shutil.rmtree, _SCRATCH_HOME, ignore_errors=True)
    return _SCRATCH_HOME


def git_fixture_env(**overrides):
    """A copy of os.environ with every GIT_-prefixed variable dropped, HOME and XDG_CONFIG_HOME
    pointed at the scratch home, the global and system git config pinned to os.devnull with
    GIT_CONFIG_NOSYSTEM=1, and overrides applied last (a fixture keeps only what it sets)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    home = _scratch_home()
    env["HOME"] = home
    env["XDG_CONFIG_HOME"] = home
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_SYSTEM"] = os.devnull
    _pin_no_auto_maintenance(env)
    env.update(overrides)
    return env


def scrub_git_environment():
    """Apply the git_fixture_env scrub to os.environ IN PLACE and return the applied mapping: for a
    self-test whose fixture subprocesses (and code under test) inherit the process environment. Call
    it at the self-test entry point, before the first fixture git call."""
    env = git_fixture_env()
    for key in [k for k in os.environ if k.startswith("GIT_")]:
        del os.environ[key]
    for key in ("HOME", "XDG_CONFIG_HOME", "GIT_CONFIG_NOSYSTEM",
                "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM") + _MAINTENANCE_PIN_VARS:
        os.environ[key] = env[key]
    return env


@contextmanager
def fixture_git_lifecycle():
    """Isolate a whole self-test, including production helpers that strip GIT_*.
    The PATH wrapper reasserts the system-config pins after such a scrub; HOME and
    XDG remain fixture-owned. Yield its absolute path for helpers with a cached git
    executable. Restore the caller environment even on an exception.
    Self-test only. The shared read of the real checkout works inside it: checkout_index_tar
    names its own trust.
    Residual: an absolute git executable not rebound to the yielded path bypasses
    the wrapper; repository-local config and the trusted toolchain remain in scope.
    """
    saved = dict(os.environ)
    real_git = shutil.which("git")
    if real_git is None:
        raise RuntimeError("self-test requires git")
    real_git = os.path.abspath(real_git)
    try:
        with tempfile.TemporaryDirectory(prefix="aiqt-fixture-git-bin-") as directory:
            wrapper = Path(directory) / "git"
            # The -c pins mirror _NO_AUTO_MAINTENANCE argv-side: a descendant that scrubbed the
            # GIT_* environment (dropping the GIT_CONFIG_COUNT pins) still cannot spawn a
            # detached auto-gc/auto-maintenance run through this wrapper.
            pins = " ".join("-c " + shlex.quote("%s=%s" % pair) for pair in _NO_AUTO_MAINTENANCE)
            wrapper.write_text(
                "#!/bin/sh\n"
                "export GIT_CONFIG_NOSYSTEM=1\n"
                "export GIT_CONFIG_SYSTEM={}\n"
                "exec {} {} \"$@\"\n".format(shlex.quote(os.devnull), shlex.quote(real_git), pins),
                encoding="utf-8")
            wrapper.chmod(0o700)
            scrub_git_environment()
            os.environ["PATH"] = directory + os.pathsep + saved.get("PATH", os.defpath)
            yield str(wrapper)
    finally:
        os.environ.clear()
        os.environ.update(saved)


# The time bound of each git call index_tree_tar makes, in seconds.
INDEX_TREE_TIMEOUT = 300
_INDEX_TREE_MODES = {"100644": 0o664, "100755": 0o775, "120000": 0o777, "160000": 0o775}


def _command_scope_entry(env, key, value):
    """A copy of env with one more command-scope config entry (git's GIT_CONFIG_COUNT,
    GIT_CONFIG_KEY_<n>, GIT_CONFIG_VALUE_<n>), after any entries env already holds."""
    env = dict(env)
    count = env.get("GIT_CONFIG_COUNT", "0")
    index = int(count) if count.isdigit() else 0
    env["GIT_CONFIG_KEY_%d" % index] = key
    env["GIT_CONFIG_VALUE_%d" % index] = value
    env["GIT_CONFIG_COUNT"] = str(index + 1)
    return env


def _error_text(stderr, keep=300):
    """git's error text, whole when it is short; else its first and last keep characters with
    a mark between them, so the opening words (dubious ownership, say) survive a long path."""
    text = stderr.decode("utf-8", "replace")
    if len(text) <= 2 * keep:
        return text
    return "{} [{} characters left out] {}".format(text[:keep], len(text) - 2 * keep, text[-keep:])


def _index_tree_failure(real, name, done):
    """None when the git call done ended with exit 0, else the reason line naming the call."""
    if done.returncode == 0:
        return None
    return "git {} in {} failed (exit {}): {!r}".format(
        name, real, done.returncode, _error_text(done.stderr))


def _index_tree_exception(real, name, exc):
    """The reason line for a git call of index_tree_tar that raised exc: a timeout is named as
    one; an error of the operating system (git not found, say) gets its own words."""
    import subprocess
    if isinstance(exc, subprocess.TimeoutExpired):
        return "git {} in {} did not complete within {} s".format(name, real, INDEX_TREE_TIMEOUT)
    if isinstance(exc, OSError):
        return "git {} in {} could not be run (operating system error): {}".format(name, real, exc)
    return "git {} in {} failed: {}".format(name, real, exc)


def index_tree_tar(real, env, trust=None):
    """(tar bytes, None) holding the STAGED tree of the checkout real (its git index, stage 0),
    or (None, reason) when it cannot be built. When real is a subfolder of a larger repository,
    the tar holds the staged files of that folder alone, named from it, as `git archive` run
    there does. Four git reads run, in this order: the index
    listing (`git ls-files --sparse --stage -z`, which shows a sparse index as it is stored,
    without expanding it, unless real itself lies in a folder the index keeps as one entry);
    the id of the empty tree (`git hash-object -t tree --stdin` on empty input, no -w, so the id
    fits the repository's hash and nothing is stored); the staged entries against that empty tree
    (`git diff-index --cached --relative --ita-invisible-in-index --no-renames
    --ignore-submodules=none --name-only -z`), which lists every staged path under real, named
    from real as the index listing names it, and leaves out an entry added with intent only; and
    one batch read of the objects (`git cat-file --batch`), every body re-hashed against its
    object id. None of the four takes a working file, so a clean filter the repository sets does
    not run. Mode 100755 and symbolic links (120000) are kept; a gitlink (160000) is an empty
    directory, as `git archive` makes it, since its commit is not in this repository and a refusal would
    refuse every checkout with a submodule that the archive read accepted. No file is written
    into the repository, except objects git fetches in a partial clone (an object that is not
    there yet is fetched from the remote and stored, as the archive read did too): no index
    lock is taken (--no-optional-locks; none of the four writes the index) and no write-tree
    runs. Replace refs are not followed (--no-replace-objects).
    A sparse index with a folder entry under real (mode 040000, a folder outside the sparse
    cone) is refused before any other read, naming the folder: expanding it may write tree
    objects into the repository, and the later reads would see the folder, not its files. When
    real is a subfolder inside the cone, the listing shows no such entry and real is read.
    Refused, with a reason naming the path: real being the folder of a submodule that is not
    checked out (the index there holds that one entry, not files); an entry at a stage other
    than 0 (an unmerged index); an entry added with intent only (`git add -N`), whether its
    file is present, deleted, or the entry is marked assume-unchanged or skip-worktree: any index
    path that the diff-index listing leaves out, since such an entry holds no staged content and
    a commit would not hold it; a path the diff-index listing names that the index listing lacks;
    an object that is missing, of another type, or that does not hash to its id; an unknown mode;
    a git call that fails, cannot be run, outlasts INDEX_TREE_TIMEOUT or answers short (a git
    that does not know an option of these reads fails the call, so it is refused); an empty
    index.
    env is the environment of the four calls, never chosen here; checkout_index_tar passes
    git_fixture_env() and the trust entry for a read of the real checkout. trust, when given,
    is added as the one command-scope entry safe.directory=<trust>. Every call is a
    subprocess.run with input= (an empty one for the first three), whose communicate() writes
    the request and reads the answer together, so a large batch answer can never block on a
    full pipe."""
    import hashlib
    import io
    import subprocess
    import tarfile
    if trust is not None:
        env = _command_scope_entry(env, "safe.directory", trust)
    try:
        listing = subprocess.run(
            ["git", "--no-optional-locks", "--no-replace-objects", "-C", str(real),
             "-c", "core.attributesFile=/dev/null", "-c", "core.fsmonitor=false",
             "ls-files", "--sparse", "--stage", "-z"],
            input=b"", capture_output=True, timeout=INDEX_TREE_TIMEOUT, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, _index_tree_exception(real, "ls-files", exc)
    problem = _index_tree_failure(real, "ls-files", listing)
    if problem:
        return None, problem
    records = [record for record in listing.stdout.split(b"\0") if record]
    for record in records:
        meta, _tab, path = record.partition(b"\t")
        if meta.split(b" ")[0] == b"040000":
            return None, ("the index of {} is a sparse index: it holds the folder {!r} as one "
                          "entry (mode 040000), not its files, so the staged tree cannot be "
                          "read without expanding it, which may write into the repository; "
                          "turn the sparse index off there (git sparse-checkout init "
                          "--no-sparse-index, or git sparse-checkout disable) and run "
                          "again".format(real, os.fsdecode(path)))
    entries = []
    for record in records:
        meta, tab, path = record.partition(b"\t")
        fields = meta.split(b" ")
        if not tab or not path or len(fields) != 3:
            return None, "git ls-files in {}: unreadable index entry {!r}".format(real, record[:300])
        mode, oid, stage = (field.decode("ascii", "replace") for field in fields)
        name = os.fsdecode(path)
        if name == "./":
            return None, ("{} is the folder of a submodule that is not checked out: the index there "
                          "holds the entry './' alone, not files".format(real))
        if stage != "0":
            return None, ("the index of {} holds {!r} at stage {} (an unmerged index); "
                          "resolve the merge first".format(real, name, stage))
        if mode not in _INDEX_TREE_MODES:
            return None, "the index of {} holds {!r} with mode {}, which no tar member can carry".format(
                real, name, mode)
        entries.append((mode, oid, name))
    if not entries:
        return None, "the index of {} holds no entry".format(real)
    try:
        empty_tree = subprocess.run(
            ["git", "--no-optional-locks", "--no-replace-objects", "-C", str(real),
             "-c", "core.attributesFile=/dev/null", "-c", "core.fsmonitor=false",
             "hash-object", "-t", "tree", "--stdin"],
            input=b"", capture_output=True, timeout=INDEX_TREE_TIMEOUT, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, _index_tree_exception(real, "hash-object", exc)
    problem = _index_tree_failure(real, "hash-object", empty_tree)
    if problem:
        return None, problem
    empty_id = empty_tree.stdout.decode("ascii", "replace").strip()
    if len(empty_id) not in (40, 64) or empty_id.strip("0123456789abcdef"):
        return None, "git hash-object in {} answered {!r}, not the id of the empty tree".format(
            real, empty_tree.stdout[:200])
    try:
        staged = subprocess.run(
            ["git", "--no-optional-locks", "--no-replace-objects", "-C", str(real),
             "-c", "core.attributesFile=/dev/null", "-c", "core.fsmonitor=false",
             "diff-index", "--cached", "--relative", "--ita-invisible-in-index", "--no-renames",
             "--ignore-submodules=none", "--name-only", "-z", empty_id],
            input=b"", capture_output=True, timeout=INDEX_TREE_TIMEOUT, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, _index_tree_exception(real, "diff-index", exc)
    problem = _index_tree_failure(real, "diff-index", staged)
    if problem:
        return None, problem
    listed = set(os.fsdecode(path) for path in staged.stdout.split(b"\0") if path)
    indexed = set(name for _mode, _oid, name in entries)
    intent = sorted(indexed - listed)
    if intent:
        return None, ("the index of {} holds {!r} added with intent only (git add -N), "
                      "which has no staged content".format(real, intent[0]))
    extra = sorted(listed - indexed)
    if extra:
        return None, "git diff-index in {} listed {!r}, which the index listing lacks".format(
            real, extra[0])
    first_path = {}
    for mode, oid, name in entries:
        if mode != "160000":
            first_path.setdefault(oid, name)
    wanted = sorted(first_path)
    try:
        batch = subprocess.run(
            ["git", "--no-optional-locks", "--no-replace-objects", "-C", str(real),
             "-c", "core.attributesFile=/dev/null", "-c", "core.fsmonitor=false",
             "cat-file", "--batch"],
            input="".join(oid + "\n" for oid in wanted).encode("ascii"),
            capture_output=True, timeout=INDEX_TREE_TIMEOUT, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, _index_tree_exception(real, "cat-file --batch", exc)
    problem = _index_tree_failure(real, "cat-file --batch", batch)
    if problem:
        return None, problem
    body = batch.stdout
    blobs = {}
    at = 0
    for oid in wanted:
        name = first_path[oid]
        end = body.find(b"\n", at)
        if end < 0:
            return None, "git cat-file --batch in {} answered short at {!r} ({})".format(real, name, oid)
        header = body[at:end].split(b" ")
        if header == [oid.encode("ascii"), b"missing"]:
            return None, "the object {} of {!r} is missing from {}".format(oid, name, real)
        if (len(header) != 3 or header[0] != oid.encode("ascii") or header[1] != b"blob"
                or not header[2].isdigit()):
            return None, "git cat-file --batch in {} answered {!r} for {!r} ({}), not its blob".format(
                real, body[at:end][:200], name, oid)
        size = int(header[2])
        start = end + 1
        if start + size + 1 > len(body) or body[start + size:start + size + 1] != b"\n":
            return None, "git cat-file --batch in {} answered short at {!r} ({})".format(real, name, oid)
        data = body[start:start + size]
        algorithm = {40: "sha1", 64: "sha256"}.get(len(oid))
        if algorithm is None or hashlib.new(
                algorithm, b"blob %d\0" % size + data).hexdigest() != oid:
            return None, "the object {} of {!r} in {} does not hash to its id".format(oid, name, real)
        blobs[oid] = data
        at = start + size + 1
    if at != len(body):
        return None, "git cat-file --batch in {} answered {} bytes past the last object".format(
            real, len(body) - at)
    out = io.BytesIO()
    made = set()

    def member(name, kind, mode):
        info = tarfile.TarInfo(name)
        info.type = kind
        info.mode = mode
        info.mtime = 0
        info.uid = info.gid = 0
        info.uname = info.gname = "root"
        return info

    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT,
                      encoding="utf-8", errors="surrogateescape") as tar:
        for mode, oid, name in entries:
            parts = name.split("/")
            for depth in range(1, len(parts)):
                folder = "/".join(parts[:depth])
                if folder not in made:
                    made.add(folder)
                    tar.addfile(member(folder, tarfile.DIRTYPE, 0o775))
            if mode == "160000":
                made.add(name)
                tar.addfile(member(name, tarfile.DIRTYPE, _INDEX_TREE_MODES[mode]))
            elif mode == "120000":
                info = member(name, tarfile.SYMTYPE, _INDEX_TREE_MODES[mode])
                info.linkname = os.fsdecode(blobs[oid])
                tar.addfile(info)
            else:
                info = member(name, tarfile.REGTYPE, _INDEX_TREE_MODES[mode])
                info.size = len(blobs[oid])
                tar.addfile(info, io.BytesIO(blobs[oid]))
    return out.getvalue(), None


def safe_directory_value(root):
    """(value, None): the safe.directory value naming root alone, root's resolved path; or (None, reason)
    when git would not read that path as itself. git reads a safe.directory value as more than a path: `*`
    trusts every repository, a value ending in `/*` trusts every path under its prefix, `.` and any other value
    that is not absolute name no fixed path, and a value starting `~` or `%(prefix)/` is expanded first. So a
    resolved path that does not start with `/` (no leading character git rewrites) or that holds `*` anywhere
    is refused, failing closed."""
    resolved = str(Path(root).resolve())
    if not resolved.startswith("/") or "*" in resolved:
        return None, ("the checkout path {!r} cannot be named alone in a safe.directory entry: git reads a value "
                      "holding `*` (such as one ending in `/*`) as a pattern and a value not starting with `/` as "
                      "no plain absolute path; run the check from a checkout whose resolved path is absolute and "
                      "holds no `*`".format(resolved))
    return resolved, None


def checkout_index_tar(root, **overrides):
    """index_tree_tar of the real checkout root, the one form the self-tests that copy it use: the fixture
    environment, so no configuration of the user or the system is read, plus exactly one command-scope
    safe.directory entry naming root, so a checkout owned by another uid is still read. A root that
    safe_directory_value refuses gives (None, reason) before any git call; the caller turns every reason into its
    own failure or cannot-evaluate line, never into a skip. overrides go to git_fixture_env (a self-test row's
    owner switch)."""
    value, problem = safe_directory_value(root)
    if problem:
        return None, problem
    return index_tree_tar(root, env=git_fixture_env(**overrides), trust=value)
