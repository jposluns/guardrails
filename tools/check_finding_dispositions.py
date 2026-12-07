#!/usr/bin/env python3
"""Pre-merge finding-disposition check (rule fndfix): every finding from every verification pass has
exactly one valid recorded disposition before a change is called merge-ready.

  check_finding_dispositions.py --ledger PATH --anchor SHA256 --anchor-log PATH --candidate REV [--repo DIR]
                                [--backlog PATH]
  check_finding_dispositions.py --self-test

Exit: 0 every finding from every pass has exactly one valid disposition; 1 a finding (each named, with
the pass that raised it); 2 cannot evaluate (never a pass). Any other argument list is exit 2.

THE LEDGER is an append-only JSON Lines file the orchestrator keeps for one change, OUTSIDE the tracked
tree: its path is given on the command line, and a path git tracks in --repo, or a path the --candidate
revision's tree holds, is refused (exit 2), so the findings record never becomes tracked content; both are
judged at the ledger's resolved path (every symbolic link followed), compared byte for byte. Every
row is one JSON object on one line, each line ends with LF, and the file is UTF-8. Every row carries
`kind` and `prev_chain`, the lowercase sha256 hex of the ledger bytes before that row (the first row
carries the sha256 of no bytes). --anchor is the sha256 of the whole ledger as the orchestrator recorded
it at its last append, kept apart from the ledger, so a row removed from the end is seen as well as one
removed, edited or moved earlier in the file.

THE ANCHOR LOG (--anchor-log, required) is an append-only file the orchestrator keeps beside the ledger,
outside the tracked tree (refused as the ledger is: a path git tracks in --repo, a path the candidate
revision's tree holds, a symbolic link, a file with more than one hard link, or more than MAX_LEDGER_BYTES).
The orchestrator appends one line at the close of every round but the last, logging the ledger up to the line
before the next pass row, and one line at the ledger's last append, whose digest equals --anchor; that last
line is the last round's close, so there is no separate close line for the last round (a ledger with one
pass row needs only that one line). Format version 1:
every line is one JSON object with exactly the keys version (the integer 1) and digest (the lowercase
sha256 hex of the ledger's first N lines, for some N), with nothing before or after the object, each line
ending with LF, the file UTF-8; for example (a labelled hypothetical digest)
  {"digest": "<64 lowercase hex characters>", "version": 1}
A duplicate key, an unknown or missing key, a value of another type (true is not 1), another version, a
non-finite number, a CR or other whitespace around the object, or a line that is not JSON is
cannot-evaluate, and the message names the line (an empty log has no line, so its message names the anchor
log as a whole, by role, not by path).
The rules: every line is the digest of the ledger's first N lines for some N (the row prev_chain values and
the digest of the whole file); N never decreases from one line to the next (a repeated line is allowed);
the last line equals --anchor; and each round's logged close covers every row of that round. A round is
a pass row and every row after it up to the line before the next pass row, so for every pass row but the
last, N equal to the line before the next pass row is logged (a close logged at the pass row, or at any
row before the round's last row, leaves the round's later rows unlogged, so it is no close). The last
round's close is the last line, which logs the whole file: its last row and every disposition appended
after it. So a round recorded, logged, and then rewritten or dropped under a new anchor is cannot-evaluate.

The schema is closed: an unknown key, a missing common key, an unknown kind or a state outside the closed
set is cannot-evaluate. Row kinds:
  pass         pass (1, 2, ... in ledger order), reviewed_revision (a full commit id), reviewers (a
               non-empty list of objects with exactly name and delivery, delivery being complete or
               incomplete; an incomplete delivery leaves the pass's finding set unknown, exit 2)
  finding      id (unique in the ledger), pass (an earlier pass row), reviewer (a reviewer of that pass),
               reviewed_revision (that pass's revision), severity (blocker, major, minor or note), path,
               line (a positive integer or null), summary, match_key (the sha256 hex of the normalized
               path, an LF and the normalized summary; normalized means whitespace runs folded to one
               space, ends trimmed, lower case)
  disposition  finding_id (an earlier finding row), state, the fields that state needs, and an optional
               supersedes (true) that replaces the finding's earlier disposition:
                 fixed      commit: a full commit id that is an ancestor of the candidate and a strict
                            descendant of the revision the finding was raised against (a commit at or
                            before that revision was already in the reviewed tree, so it fixed nothing)
                 refuted    evidence: an object with exactly revision, path, start, end (one-based,
                            inclusive, LF-ended lines) and sha256 of that excerpt at that revision,
                            which must be the revision the finding was raised against (a later
                            revision is a different diff); a minor finding or a note only
                 accepted   maintainer and rationale, both non-empty
                 deferred   item: an id the backlog enumerator (tools/aei_backlog_md.py) lists as open
                            (not closed, not proposed); a minor finding or a note only
                 duplicate  of: the id of a canonical finding at least as severe, which carries its own
                            disposition; a fixed canonical disposition must come after every finding
                            linked to it, as a fixed disposition of each would

SEVERITY: the rule's blocker sentence governs its disposition list. A blocker or major finding blocks the
change until it is fixed or accepted by the maintainer with a rationale (the recorded reclassification);
it is never refuted or deferred, and it is a duplicate only of a finding at least as severe, so it cannot
close through a lesser finding's disposition (a duplicate chain therefore ends at a fix or an acceptance).
A minor finding or a note may take any state.

FINDINGS (exit 1): a finding with no disposition; two dispositions for one finding without supersedes, or
a supersedes with nothing to replace; a fixed disposition with no commit or an empty one, a refuted one
with no evidence, or an accepted one with no maintainer or rationale or an empty one; a fixed commit that
is not a strict descendant of the finding's reviewed_revision; a refuted blocker or major finding; a
refutation that cites a revision other than the finding's reviewed_revision; a refuted excerpt whose
digest, path or line span does not hold at the cited revision; a deferred blocker or major finding, or a
deferral to an item the enumerator lists as closed or proposed; a duplicate whose of names no finding,
names itself, loops, names a less severe finding, or ends at a canonical finding with no disposition, at a
fixed commit that does not come after a linked finding, or at a refutation citing a revision other than
one a linked finding was raised against (as a refutation of each would); and a candidate that is not the
revision the last pass reviewed (a fix made after the last pass has not been verified by any pass). Each
finding about a finding row names the pass that raised it.
Findings that share a match_key and lack a disposition are named together, asking for a duplicate link;
the tool never merges them itself.

CANNOT EVALUATE (exit 2): a --ledger, --anchor-log, --backlog, --repo or --candidate argument holding a
NUL or a lone surrogate (a path whose bytes are not UTF-8 included), checked once on entry before anything
is read; an
unreadable (a ledger path that is itself a symbolic link included: it is opened without following one),
non-regular, oversized, empty, non-UTF-8 or malformed ledger (a row nested more than
MAX_DEPTH levels deep, or too deep to parse, included); a last line without LF; a key or string value
holding a NUL or a lone surrogate (a \\u escape that names no character); a duplicate JSON key, an unknown
key or kind, or a value of the wrong type (in every disposition row, a superseded one included, where a
deferred item must also be non-empty); an evidence object
without exactly its five keys, each of its type and non-empty; a broken prev_chain or an anchor that does
not match; no pass row, or a pass out of order; a pass with an incomplete delivery; a finding or
disposition that names no earlier row; a revision git cannot resolve; a fixed commit that is not an
ancestor of the candidate revision; a "not an ancestor" answer from a shallow --repo (its history is
cut, so the answer is unknown); a git error while reading cited evidence; an effective deferred
disposition with no item or an empty one, with no --backlog, or with an item the enumerator does not list
(a superseded deferral is checked for its item's shape only: its backlog listing no longer decides
anything, and an append-only ledger could never repair it); an enumerator error whenever --backlog is
given and any deferred row exists; a ledger path or a --repo work tree that cannot be resolved (a relative
--ledger while the working directory has been removed, for one); a ledger path git tracks in --repo (its
index), a ledger path the
candidate revision's tree holds (the index of --repo need not hold what the candidate commits, and merging
the candidate would make the ledger tracked content), a ledger file with more than one hard link (another
link may be a tracked path), or a git error while asking whether either holds the path; every anchor
log refusal above (THE ANCHOR LOG), each read and path check made for the ledger made for the anchor log
too. Every git
call disables commit grafts and reads each path it is given as a literal pathspec (a name such as :(top)x
is that file, never pathspec magic). Cannot-evaluate outranks findings: findings are reported only after
every check of the run has passed, so the first cannot-evaluate condition stops the run with exit 2 and
prints that condition alone, never a finding about any disposition (of every state, a duplicate chain and
a superseded row included); findings stay unreported until the input is repaired.

WHAT IT CANNOT SEE (residuals): a finding the orchestrator never wrote into the ledger (reviewer deliveries
are prose, so transcription is the weak point); whether a fix really fixes the finding, whether cited
evidence really refutes it, whether a duplicate link joins the same problem, and whether a severity is
honest (exact citations do not prove semantic conclusions); whether a maintainer acceptance is genuine
(there is no authentication); a ledger replaced whole, or edited, together with its anchor and its
anchor log (all three come from the same caller, and nothing binds a ledger to one change or to the
passes run for it, so a fresh ledger with a fresh anchor log that leaves out earlier passes and their
findings passes; the anchor and the log protect the ledger only as far as the orchestrator keeps them
out of reach of whoever can write the ledger), a round's rows rewritten before that round's close was
logged, or the last round's rows rewritten before the ledger's last append was logged (the log binds
only the prefixes it logs, and the last line logs the ledger as found then; rounds are counted by ledger
position, so a row written after a later pass row, a finding naming an earlier pass included, is bound
only from that later round's close on); which backlog file
--backlog names (the caller picks it, so an item is checked
against that file only); a follow-up item closed or deleted after merge; a ledger at an untracked path
inside the work tree that a change after the candidate commits (only the --repo index and the candidate
tree are asked); a ledger reached through an untracked symbolic link inside the work tree whose name the
candidate commits (the ledger is judged at its resolved path, so that name is never asked); a ledger
path that differs from a tracked or committed path only in letter case or Unicode normalization (the
comparison is byte-exact, so on a case-insensitive or normalizing file system such a path names the
tracked or committed file and is not refused); and a merge made without running this tool (wiring it
into a declared landing command is the adopter's step).
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_finding_dispositions.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ENUMERATOR = TOOLS / "aei_backlog_md.py"
MAX_LEDGER_BYTES = 16 * 1024 * 1024
# The deepest row the schema needs is three levels (a pass row, its reviewers list, one reviewer object);
# a row nested deeper than this bound is malformed, so no later step (a repr in a message included) ever
# meets untrusted nesting deep enough to overflow the stack.
MAX_DEPTH = 32
GIT_TIMEOUT = 60
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
HEX64 = re.compile(r"[0-9a-f]{64}")
COMMIT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
SEVERITIES = ("blocker", "major", "minor", "note")
SEVERITY_RANK = {"note": 0, "minor": 1, "major": 2, "blocker": 3}
BLOCKING = ("blocker", "major")
DELIVERIES = ("complete", "incomplete")
COMMON_KEYS = ("kind", "prev_chain")
PASS_KEYS = frozenset(COMMON_KEYS + ("pass", "reviewed_revision", "reviewers"))
FINDING_KEYS = frozenset(COMMON_KEYS + ("id", "pass", "reviewer", "reviewed_revision", "severity", "path",
                                        "line", "summary", "match_key"))
STATE_FIELDS = {"fixed": ("commit",), "refuted": ("evidence",), "accepted": ("maintainer", "rationale"),
                "deferred": ("item",), "duplicate": ("of",)}
DISPOSITION_BASE = COMMON_KEYS + ("finding_id", "state")
EVIDENCE_KEYS = frozenset(("revision", "path", "start", "end", "sha256"))
USAGE = ("usage: check_finding_dispositions.py --ledger PATH --anchor SHA256 --anchor-log PATH --candidate REV "
         "[--repo DIR] [--backlog PATH] | --self-test")
ANCHOR_LOG_KEYS = frozenset(("version", "digest"))
ANCHOR_LOG_VERSION = 1


class CannotEvaluate(Exception):
    """A ledger, repository or backlog this check cannot judge (exit 2)."""


def _normalize(text):
    return " ".join(text.split()).lower()


def match_key(path, summary):
    """The sha256 hex of the normalized path, an LF and the normalized summary."""
    return hashlib.sha256((_normalize(path) + "\n" + _normalize(summary)).encode("utf-8")).hexdigest()


def _git_env():
    """The git environment: every GIT_ variable dropped, and commit grafts disabled (GIT_GRAFT_FILE pinned
    to os.devnull, as check_release_delta pins it), so a .git/info/grafts file cannot rewrite the parents
    the ancestry tests read; replace refs are disabled by --no-replace-objects in _git."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_GRAFT_FILE"] = os.devnull
    return env


def _git(repo, *args):
    """(returncode, stdout bytes); a git that cannot start, or an argument it cannot be given (a NUL, or a
    lone surrogate outside U+DC80..U+DCFF, which subprocess refuses with ValueError; a surrogate in that
    range is the surrogateescape form of a non-UTF-8 byte and is passed as that byte), is cannot-evaluate.
    evaluate gives git no such argument (check_arguments refuses one on entry, _check_text in ledger text,
    and a path read from the file system or from git decodes only into that range), so only a direct call
    reaches that catch; the self-test calls it directly (git-arg-nul, git-arg-surrogate, and git-not-found
    for a git that cannot start). Every call reads
    each path it is given as a literal pathspec, so no path is pathspec magic or a glob. Every call is a
    read, and the automatic-maintenance keys are
    pinned off in option position all the same (the F-367 pins the git-fixture-env-core maintenance-pin
    scan looks for)."""
    try:
        proc = subprocess.run(["git", "--literal-pathspecs", "--no-replace-objects", "-c", "gc.auto=0",
                               "-c", "gc.autoDetach=false", "-c", "maintenance.auto=false", "-C", str(repo)]
                              + list(args), capture_output=True, env=_git_env(), timeout=GIT_TIMEOUT, check=False)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("git could not run: {}".format(exc)) from None
    return proc.returncode, proc.stdout


def resolve_commit(repo, rev):
    code, out = _git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options", rev + "^{commit}")
    if code != 0:
        raise CannotEvaluate("revision {!r} does not resolve to a commit in {}".format(rev, repo))
    return out.decode("ascii", "replace").strip()


def is_shallow(repo):
    """True when repo is a shallow clone; a git error is cannot-evaluate."""
    code, out = _git(repo, "rev-parse", "--is-shallow-repository")
    answer = out.decode("ascii", "replace").strip()
    if code != 0 or answer not in ("true", "false"):
        raise CannotEvaluate("git rev-parse --is-shallow-repository exited {} in {}".format(code, repo))
    return answer == "true"


def is_ancestor(repo, older, newer):
    """True when older is an ancestor of newer. A shallow clone's cut history can hide an ancestry link but
    never invent one, so "not an ancestor" from a shallow repo is cannot-evaluate, never an answer."""
    code, _out = _git(repo, "merge-base", "--is-ancestor", older, newer)
    if code == 1 and is_shallow(repo):
        raise CannotEvaluate("--repo {} is a shallow clone: whether {} is an ancestor of {} is unknown (its "
                             "history may be cut between them; fetch the full history)".format(repo, older, newer))
    if code in (0, 1):
        return code == 0
    raise CannotEvaluate("git merge-base --is-ancestor {} {} exited {}".format(older, newer, code))


def _work_tree_path(repo, path, what="ledger"):
    """(top, rel): repo's work-tree top directory and path relative to it (POSIX form), or None for a path
    outside the work tree. A repo that is not a work tree is cannot-evaluate. what names the path in the
    message ("ledger", or "anchor log")."""
    code, out = _git(repo, "rev-parse", "--show-toplevel")
    if code != 0:
        raise CannotEvaluate("--repo {} is not a git work tree".format(repo))
    # Only the one LF git appends is removed: a work-tree directory name may itself end with whitespace.
    top_text = out.decode("utf-8", "surrogateescape")
    if top_text.endswith("\n"):
        top_text = top_text[:-1]
    # Resolving reads the file system (and, for a relative path, the working directory, which may have been
    # removed): an OSError here is cannot-evaluate, as a read error is, never an uncaught crash.
    try:
        top = Path(top_text).resolve()
        target = Path(path).resolve()
    except OSError as exc:
        raise CannotEvaluate("the {} path {!r} or the --repo work tree {!r} cannot be resolved: {}".format(
            what, path, top_text, exc)) from None
    try:
        rel = target.relative_to(top)
    except ValueError:
        return None
    return top, rel.as_posix()


def is_tracked(repo, path, what="ledger"):
    """True when git tracks path in repo's work tree (its index); a path outside the work tree is untracked.
    A git error (any exit but 0 tracked or 1 untracked, such as 128 on an unreadable index) is
    cannot-evaluate, never untracked. The index is not the candidate's tree: committed_at asks that. what
    names the path in each message ("ledger", or "anchor log")."""
    where = _work_tree_path(repo, path, what)
    if where is None:
        return False
    top, rel = where
    code, _out = _git(top, "ls-files", "--error-unmatch", "--", rel)
    if code in (0, 1):
        return code == 0
    raise CannotEvaluate("git ls-files --error-unmatch exited {} for the {} path: whether git tracks it "
                         "is unknown".format(code, what))


def committed_at(repo, revision, path, what="ledger"):
    """True when the tree of revision holds an entry at path (resolved, every symbolic link followed, then
    taken relative to repo's work tree; the name compared byte for byte), so that
    merging revision makes path tracked content even while repo's index does not hold it; a path outside
    the work tree is never committed. A git error while listing the tree is cannot-evaluate, never "not
    committed". what names the path in each message ("ledger", or "anchor log")."""
    where = _work_tree_path(repo, path, what)
    if where is None:
        return False
    top, rel = where
    code, out = _git(top, "ls-tree", "-z", "--full-tree", "--name-only", "--end-of-options", revision, "--", rel)
    if code != 0:
        raise CannotEvaluate("git ls-tree exited {} asking whether the candidate revision holds the {} path: "
                             "whether it commits the {} is unknown".format(code, what, what))
    return rel.encode("utf-8", "surrogateescape") in out.split(b"\0")


def read_ledger(path, what="ledger"):
    """The raw ledger bytes: a regular, non-empty, bounded file, opened without blocking on a FIFO. what
    names the input in every message ("ledger" for the ledger, so its messages are unchanged; read_anchor_log
    gives "anchor log")."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        raise CannotEvaluate("{} unreadable: {}".format(what, exc)) from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise CannotEvaluate("{} is not a regular file: {}".format(what, path))
        if info.st_nlink != 1:
            # Another link to the same file may be a tracked path that is_tracked, which judges this
            # path only, cannot see.
            raise CannotEvaluate("{} has {} hard links: another link may be a tracked path; keep the "
                                 "{} as a file with one link".format(what, info.st_nlink, what))
        # One bound, on the bytes actually read (a file that grows while it is read is bounded too); the
        # read stops at the first chunk past the bound, so an oversized ledger is never read whole.
        chunks, total = [], 0
        while True:
            chunk = os.read(fd, 1 << 16)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_LEDGER_BYTES:
                raise CannotEvaluate("{} exceeds {} bytes: {}".format(what, MAX_LEDGER_BYTES, path))
            chunks.append(chunk)
    except OSError as exc:
        raise CannotEvaluate("{} unreadable: {}".format(what, exc)) from None
    finally:
        os.close(fd)
    return b"".join(chunks)


def read_anchor_log(path):
    """The raw anchor log bytes, read as read_ledger reads the ledger (opened without following a symbolic
    link, a regular file with one hard link, bounded by MAX_LEDGER_BYTES), each message naming the anchor
    log. The path is checked first as check_arguments checks a path argument (text, no NUL, no lone
    surrogate), so a direct call is cannot-evaluate, never a crash (evaluate's check_arguments refuses such
    a --anchor-log first). evaluate asks whether the log path is tracked or committed at the candidate."""
    if not isinstance(path, str):
        raise CannotEvaluate("anchor log path must be text")
    if "\0" in path:
        raise CannotEvaluate("anchor log path holds a NUL character")
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        raise CannotEvaluate("anchor log path holds a lone surrogate (bytes that are not UTF-8, or an escape "
                             "that names no character)") from None
    return read_ledger(path, what="anchor log")


def parse_anchor_log(log_bytes):
    """[digest] in log order: the one place the anchor log's format is read. Format version 1, the only one
    (a later version extends this function alone): every line is one JSON object with exactly the keys
    version (the integer 1, never true or 1.0) and digest (a lowercase sha256 hex string, 64 characters),
    nothing before or after the object (no CR, space or tab), each line ending with LF, each line UTF-8.
    An empty log is cannot-evaluate, its message naming the anchor log as a whole, by role, not by path
    (it has no line to name, and this function is given bytes, not a path). A last line
    without LF, and per line: not UTF-8, whitespace around the object, not JSON (a duplicate key, a
    non-finite number, or nesting too deep to parse included), not an object, another key set, another
    version or type, or a digest not in that form, are each cannot-evaluate, the message naming the
    line."""
    if not log_bytes:
        raise CannotEvaluate("anchor log is empty (zero bytes): an emptied anchor log is never a clean pass")
    lines = log_bytes.split(b"\n")
    if lines[-1]:
        raise CannotEvaluate("anchor log line {} has no LF: a truncated or partial append".format(len(lines)))
    digests = []
    for number, line in enumerate(lines[:-1], 1):
        where = "anchor log line {}".format(number)
        try:
            text = line.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CannotEvaluate("{}: not valid UTF-8: {}".format(where, exc)) from None
        if text != text.strip(" \t\r"):
            raise CannotEvaluate("{}: whitespace (a CR, space or tab) before or after the JSON object".format(where))
        try:
            entry = json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant)
        except (ValueError, RecursionError) as exc:
            raise CannotEvaluate("{}: malformed JSON: {}".format(where, exc)) from None
        if not isinstance(entry, dict):
            raise CannotEvaluate("{}: not one JSON object".format(where))
        if set(entry) != ANCHOR_LOG_KEYS:
            raise CannotEvaluate("{}: the keys must be exactly digest and version, not {}".format(
                where, ", ".join(sorted(repr(key) for key in entry)) or "none"))
        if not (_is_int(entry["version"]) and entry["version"] == ANCHOR_LOG_VERSION):
            raise CannotEvaluate("{}: version must be the integer {} (the only anchor log format version)".format(
                where, ANCHOR_LOG_VERSION))
        if not (isinstance(entry["digest"], str) and HEX64.fullmatch(entry["digest"])):
            raise CannotEvaluate("{}: digest must be a lowercase sha256 hex string (64 characters)".format(where))
        digests.append(entry["digest"])
    return digests


def check_anchor_log(raw, rows, passes, log_bytes, anchor):
    """The positions (each the number of ledger lines its digest covers) the anchor log names, in log order,
    when the log binds every round's close; otherwise cannot-evaluate. raw is the ledger bytes, rows is
    parse_rows(raw) (each row's prev_chain already checked against the bytes before it) and passes is
    build_model's pass list. A boundary is the sha256 of the ledger's first N lines, for N from 0 to the
    line count: each row's prev_chain, then the digest of the whole file. The rules: every log line is a
    boundary of the current ledger (a row written before a logged close and later removed, edited or
    reordered, or a ledger rebuilt under a new anchor, leaves that line naming no boundary); positions never
    decrease (a repeated line is allowed); the last line equals anchor; and each round's logged close
    covers every row of that round: for each pass row k but the last, N equal to the line before pass row
    k+1 is logged (round k is pass row k and every row after it up to that line, so a close logged at pass
    row k, or at any other row before that line, leaves later rows of the round unlogged and is no close). The last
    round's close is the last line: it equals anchor, which evaluate has already matched to the whole file,
    so it covers the last round's rows and every disposition appended after them. COST: the matching
    loop (_first_unclosed_round) walks the ordered positions and the round ends (increasing, as the pass
    rows are) once together, so that loop is linear in the log and the pass count (the self-test counts
    its reads). That bounds the matching only: this function also lists every row's prev_chain, indexes
    them and hashes the whole ledger once, and parse_rows, run before it, hashes each row's prefix, which is
    not linear in the ledger's size. evaluate calls it right after build_model, so every ledger build_model
    refuses stops before the log is read."""
    digests = parse_anchor_log(log_bytes)
    boundaries = [row["prev_chain"] for _number, row in rows] + [hashlib.sha256(raw).hexdigest()]
    position = {digest: count for count, digest in enumerate(boundaries)}
    positions = []
    for number, digest in enumerate(digests, 1):
        if digest not in position:
            raise CannotEvaluate("anchor log line {}: {} is not the digest of the ledger's first N lines for any N "
                                 "(a row written before that close was removed, edited or reordered, or the "
                                 "ledger was rebuilt)".format(number, digest))
        if positions and position[digest] < positions[-1]:
            raise CannotEvaluate("anchor log line {} logs the ledger's first {} line(s), fewer than line {} logs "
                                 "({}): positions never decrease".format(number, position[digest], number - 1,
                                                                         positions[-1]))
        positions.append(position[digest])
    if digests[-1] != anchor:
        raise CannotEvaluate("anchor log's last line is not --anchor: the ledger's last append was not logged")
    ends = [passes[k]["line"] - 1 for k in range(1, len(passes))]
    unclosed = _first_unclosed_round(positions, ends)
    if unclosed is not None:
        k, end = unclosed + 1, ends[unclosed]
        raise CannotEvaluate("pass {} has no logged close: no anchor log line logs the ledger's first {} "
                             "line(s), its round (pass row {} at line {} and every row up to the line before "
                             "pass row {})".format(k, end, k, passes[k - 1]["line"], k + 1))
    return positions


def _first_unclosed_round(positions, ends):
    """The index into ends of the first round end no position equals, or None when every end is logged.
    positions never decrease and ends increase, so one index walks both once together and never goes back:
    the loop reads positions at most len(positions) + 2 * len(ends) times (each step of the index reads
    once, and each end reads at most twice more)."""
    index = 0
    for which, end in enumerate(ends):
        while index < len(positions) and positions[index] < end:
            index += 1
        if index == len(positions) or positions[index] != end:
            return which
    return None


def _no_duplicate_keys(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("duplicate key {!r}".format(key))
        seen[key] = value
    return seen


def _reject_constant(name):
    raise ValueError("non-finite number {}".format(name))


def _check_text(row, number):
    """Every key and string value in the row, at any depth, is text git and the digests can take: no NUL
    (a path git cannot be given) and no lone surrogate (a \\u escape that names no character, which UTF-8
    cannot encode); and the row is nested at most MAX_DEPTH levels deep. Iterative, so a row nested as
    deep as the parser allows cannot overflow the stack here, and the depth bound keeps every later step
    (each message formats ledger values with repr, which recurses) from meeting such a row."""
    stack = [(row, 1)]
    while stack:
        value, depth = stack.pop()
        if isinstance(value, (dict, list)):
            _need(depth <= MAX_DEPTH, number, "nesting deeper than {} levels".format(MAX_DEPTH))
        if isinstance(value, dict):
            stack.extend((key, depth + 1) for key in value.keys())
            stack.extend((item, depth + 1) for item in value.values())
        elif isinstance(value, list):
            stack.extend((item, depth + 1) for item in value)
        elif isinstance(value, str):
            _need("\0" not in value, number, "a key or string value holds a NUL character")
            try:
                value.encode("utf-8")
            except UnicodeEncodeError:
                raise CannotEvaluate("line {}: a key or string value holds a lone surrogate (an escape that names "
                                     "no character)".format(number)) from None


def parse_rows(raw):
    """[(line number, row dict)] after the byte, chain, JSON and text checks."""
    if not raw:
        raise CannotEvaluate("ledger is empty (zero bytes): an emptied ledger is never a clean pass")
    if not raw.endswith(b"\n"):
        raise CannotEvaluate("ledger's last line has no LF: a truncated or partial append")
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CannotEvaluate("ledger is not valid UTF-8: {}".format(exc)) from None
    rows, offset = [], 0
    for number, line in enumerate(raw[:-1].split(b"\n"), 1):
        expected = hashlib.sha256(raw[:offset]).hexdigest()
        offset += len(line) + 1
        try:
            row = json.loads(line.decode("utf-8"), object_pairs_hook=_no_duplicate_keys,
                             parse_constant=_reject_constant)
        except (ValueError, RecursionError) as exc:
            raise CannotEvaluate("line {}: malformed JSON: {}".format(number, exc)) from None
        if not isinstance(row, dict):
            raise CannotEvaluate("line {}: a row must be a JSON object".format(number))
        _check_text(row, number)
        for key in COMMON_KEYS:
            if key not in row:
                raise CannotEvaluate("line {}: missing key {!r}".format(number, key))
        if row["prev_chain"] != expected:
            raise CannotEvaluate("line {}: prev_chain does not match the ledger bytes before it (a row was "
                                 "removed, edited or reordered)".format(number))
        rows.append((number, row))
    return rows


def _need(cond, number, text):
    if not cond:
        raise CannotEvaluate("line {}: {}".format(number, text))


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _nonempty_str(value):
    return isinstance(value, str) and value.strip() != ""


def _closed(row, allowed, number):
    unknown = sorted(set(row) - allowed)
    _need(not unknown, number, "unknown key(s) {} for kind {!r}".format(", ".join(unknown), row["kind"]))


def _disposition_shape(row, number):
    """The closed schema of a disposition's state fields, for EVERY disposition row (a superseded row
    included): a field, when present, has its type, and an evidence object has exactly its keys, each of its
    type and non-empty (an empty evidence object or field is a shape error, exit 2). A missing commit,
    evidence, maintainer or rationale, or an empty commit, maintainer or rationale, is a finding on the
    effective row (judge_disposition), not a shape error. A missing or empty deferred item is cannot-evaluate
    here, for every deferred row (no row may defer to nothing, a superseded one included). A superseded row
    is never judged further (its revisions are not resolved, and its item is not looked up in the
    backlog)."""
    state = row["state"]
    if state == "deferred":
        _need(_nonempty_str(row.get("item")), number, "deferred needs an item")
    if state == "fixed" and "commit" in row:
        commit = row["commit"]
        _need(isinstance(commit, str) and (not commit.strip() or COMMIT_ID.fullmatch(commit)), number,
              "fixed commit must be a full lowercase commit id")
    elif state == "refuted" and "evidence" in row:
        ev = row["evidence"]
        _need(isinstance(ev, dict), number, "evidence must be an object")
        _need(set(ev) == EVIDENCE_KEYS, number, "evidence must have exactly {}".format(", ".join(sorted(EVIDENCE_KEYS))))
        _need(isinstance(ev["revision"], str) and COMMIT_ID.fullmatch(ev["revision"]), number,
              "evidence revision must be a full lowercase commit id")
        _need(_nonempty_str(ev["path"]) and _is_int(ev["start"]) and _is_int(ev["end"])
              and 1 <= ev["start"] <= ev["end"] and isinstance(ev["sha256"], str) and HEX64.fullmatch(ev["sha256"]),
              number, "evidence needs a path, 1 <= start <= end and a sha256")
    else:
        for field in STATE_FIELDS[state]:
            if field in row:
                _need(isinstance(row[field], str), number, "{} {} must be a string".format(state, field))


def build_model(rows):
    """Validate the closed schema and the references; returns (passes, findings, dispositions)."""
    passes, findings, dispositions = [], {}, {}
    for number, row in rows:
        kind = row["kind"]
        if kind == "pass":
            _need(not set(row) - PASS_KEYS, number, "unknown key(s) {} for kind {!r}".format(
                ", ".join(sorted(set(row) - PASS_KEYS)), row["kind"]))
            for key in PASS_KEYS:
                _need(key in row, number, "pass row missing key {!r}".format(key))
            _need(_is_int(row["pass"]) and row["pass"] == len(passes) + 1, number,
                  "pass must be {} (passes are numbered in ledger order)".format(len(passes) + 1))
            _need(isinstance(row["reviewed_revision"], str) and COMMIT_ID.fullmatch(row["reviewed_revision"]),
                  number, "reviewed_revision must be a full lowercase commit id")
            reviewers = row["reviewers"]
            _need(isinstance(reviewers, list) and reviewers, number, "reviewers must be a non-empty list")
            names = []
            for entry in reviewers:
                _need(isinstance(entry, dict) and set(entry) == {"name", "delivery"}, number,
                      "each reviewer must have exactly name and delivery")
                _need(_nonempty_str(entry["name"]) and entry["name"] not in names, number,
                      "reviewer names must be non-empty and unique")
                _need(entry["delivery"] in DELIVERIES, number,
                      "delivery must be one of {}".format(", ".join(DELIVERIES)))
                _need(entry["delivery"] == "complete", number,
                      "reviewer {!r} delivered incompletely: this pass's finding set is unknown, not "
                      "empty".format(entry["name"]))
                names.append(entry["name"])
            passes.append({"line": number, "revision": row["reviewed_revision"], "reviewers": names})
        elif kind == "finding":
            _need(not set(row) - FINDING_KEYS, number, "unknown key(s) {} for kind {!r}".format(
                ", ".join(sorted(set(row) - FINDING_KEYS)), row["kind"]))
            for key in FINDING_KEYS:
                _need(key in row, number, "finding row missing key {!r}".format(key))
            _need(_nonempty_str(row["id"]), number, "finding id must be a non-empty string")
            _need(row["id"] not in findings, number, "finding id {!r} is not unique".format(row["id"]))
            _need(_is_int(row["pass"]) and 1 <= row["pass"] <= len(passes), number,
                  "finding {!r} names no earlier pass".format(row["id"]))
            raised = passes[row["pass"] - 1]
            _need(row["reviewer"] in raised["reviewers"], number,
                  "finding {!r}: reviewer is not one dispatched in pass {}".format(row["id"], row["pass"]))
            _need(row["reviewed_revision"] == raised["revision"], number,
                  "finding {!r}: reviewed_revision differs from its pass's".format(row["id"]))
            _need(row["severity"] in SEVERITIES, number,
                  "severity must be one of {}".format(", ".join(SEVERITIES)))
            _need(_nonempty_str(row["path"]) and _nonempty_str(row["summary"]), number,
                  "path and summary must be non-empty strings")
            _need(row["line"] is None or (_is_int(row["line"]) and row["line"] >= 1), number,
                  "line must be a positive integer or null")
            _need(row["match_key"] == match_key(row["path"], row["summary"]), number,
                  "finding {!r}: match_key is not the digest of its normalized path and summary".format(row["id"]))
            findings[row["id"]] = {"line": number, "pass": row["pass"], "reviewer": row["reviewer"],
                                   "key": row["match_key"], "revision": row["reviewed_revision"],
                                   "severity": row["severity"]}
            dispositions[row["id"]] = []
        elif kind == "disposition":
            state = row.get("state")
            _need(isinstance(state, str) and state in STATE_FIELDS, number,
                  "state must be one of {}".format(", ".join(STATE_FIELDS)))
            _closed(row, frozenset(DISPOSITION_BASE + STATE_FIELDS[state] + ("supersedes",)), number)
            _need("finding_id" in row, number, "disposition row missing key 'finding_id'")
            _need(isinstance(row["finding_id"], str) and row["finding_id"] in findings, number,
                  "disposition names {!r}, which no earlier finding row holds".format(row["finding_id"]))
            _need(row.get("supersedes", True) is True, number, "supersedes, when present, must be true")
            _disposition_shape(row, number)
            dispositions[row["finding_id"]].append((number, row))
        else:
            raise CannotEvaluate("line {}: unknown kind {!r}".format(number, kind))
    if not passes:
        raise CannotEvaluate("ledger has no pass row")
    return passes, findings, dispositions


def _excerpt_digest(repo, revision, path, start, end):
    """The sha256 of lines start..end of path at revision, or None when the path is not a file at that
    revision or the span is absent (a zero-byte file has no lines). A git error while listing the tree or
    reading the blob is cannot-evaluate, never a mismatch."""
    # The path is a literal pathspec (_git passes --literal-pathspecs to every call).
    code, out = _git(repo, "ls-tree", "-z", "--full-tree", "--end-of-options", revision, "--", path)
    if code != 0:
        raise CannotEvaluate("git ls-tree exited {} listing {} at {}".format(code, path, revision))
    entries = [entry for entry in out.split(b"\0") if entry]
    blob = None
    for entry in entries:
        meta, _tab, name = entry.partition(b"\t")
        fields = meta.split()
        if name == path.encode("utf-8", "surrogateescape") and len(fields) == 3 and fields[1] == b"blob":
            blob = fields[2].decode("ascii", "replace")
    if blob is None:
        return None
    code, out = _git(repo, "cat-file", "blob", "--end-of-options", blob)
    if code != 0:
        raise CannotEvaluate("git cat-file exited {} reading {} at {}".format(code, path, revision))
    if not out:
        return None
    lines = out.split(b"\n")
    if out.endswith(b"\n"):
        lines = [ln + b"\n" for ln in lines[:-1]]
    else:
        lines = [ln + b"\n" for ln in lines[:-1]] + [lines[-1]]
    if end > len(lines):
        return None
    return hashlib.sha256(b"".join(lines[start - 1:end])).hexdigest()


def backlog_items(backlog):
    """{id: state} for every item the enumerator lists (state open, closed or proposed); an enumerator
    error is cannot-evaluate, and so is a backlog path the enumerator cannot be given (a NUL, or a lone
    surrogate outside U+DC80..U+DCFF, which subprocess refuses with ValueError; a surrogate in that range
    is passed as the non-UTF-8 byte it stands for, and the enumerator's own error, if any, is then
    cannot-evaluate as above). evaluate refuses every lone surrogate and NUL in --backlog on entry
    (check_arguments), so only a direct call reaches that catch; the self-test calls it directly."""
    try:
        proc = subprocess.run([sys.executable, "-I", "-B", str(ENUMERATOR), "--backlog", str(backlog), "--aei"],
                              capture_output=True, timeout=GIT_TIMEOUT, check=False)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("backlog enumerator could not run: {}".format(exc)) from None
    if proc.returncode != 0:
        raise CannotEvaluate("backlog enumerator exited {}: {}".format(
            proc.returncode, proc.stderr.decode("utf-8", "replace").strip()[:300]))
    try:
        items = {item["id"]: item["state"] for item in json.loads(proc.stdout)["items"]}
    except (ValueError, KeyError, TypeError) as exc:
        raise CannotEvaluate("backlog enumerator output unreadable: {}".format(exc)) from None
    if not all(isinstance(key, str) and isinstance(value, str) for key, value in items.items()):
        raise CannotEvaluate("backlog enumerator output unreadable: an item id or state is not a string")
    return items


def fix_postdates(ctx, resolved, finding):
    """True when the resolved fix commit is a strict descendant of the revision the finding was raised
    against: a commit at or before that revision was already in the tree the pass reviewed."""
    raised_at = resolve_commit(ctx["repo"], finding["revision"])
    return resolved != raised_at and is_ancestor(ctx["repo"], raised_at, resolved)


def judge_disposition(ctx, fid, number, row, out):
    """Append findings for one effective disposition; raise CannotEvaluate for a cannot-evaluate case. Every
    cannot-evaluate check of the row runs before any finding about it is appended, so exit 2 is never
    preempted by an early finding."""
    state = row["state"]
    finding = ctx["findings"][fid]
    where = "finding {!r} raised in pass {} (line {})".format(fid, finding["pass"], number)
    if state == "fixed":
        commit = row.get("commit")
        if not _nonempty_str(commit):
            out.append("{}: fixed with no commit".format(where))
            return
        # The commit's type and full-id form were checked by _disposition_shape in build_model.
        resolved = resolve_commit(ctx["repo"], commit)
        if not is_ancestor(ctx["repo"], resolved, ctx["candidate"]):
            raise CannotEvaluate("line {}: fixed commit {} is not an ancestor of the candidate revision".format(
                number, commit))
        if not fix_postdates(ctx, resolved, finding):
            out.append("{}: fixed by commit {}, which does not come after the revision {} the finding was raised "
                       "against".format(where, commit, finding["revision"]))
    elif state == "refuted":
        ev = row.get("evidence")
        if not isinstance(ev, dict):
            out.append("{}: refuted with no evidence".format(where))
            return
        # The evidence object's keys and types were checked by _disposition_shape in build_model. Both
        # revisions are resolved and the excerpt is read (each can be cannot-evaluate) before any finding.
        revision = resolve_commit(ctx["repo"], ev["revision"])
        raised_at = resolve_commit(ctx["repo"], finding["revision"])
        digest = _excerpt_digest(ctx["repo"], revision, ev["path"], ev["start"], ev["end"])
        if finding["severity"] in BLOCKING:
            out.append("{}: a {} finding is never closed by refutation; it blocks the change until it is fixed "
                       "or accepted by the maintainer with a rationale".format(where, finding["severity"]))
        elif revision != raised_at:
            out.append("{}: refuted with evidence at {}, not at the revision {} the finding was raised against "
                       "(a later pass over a different diff never closes an earlier finding)".format(
                           where, ev["revision"], finding["revision"]))
        elif digest != ev["sha256"]:
            out.append("{}: refuted, but the cited excerpt does not match {} at {} lines {}-{}".format(
                where, ev["path"], ev["revision"], ev["start"], ev["end"]))
    elif state == "accepted":
        for field in ("maintainer", "rationale"):
            if not _nonempty_str(row.get(field)):
                out.append("{}: accepted with no {}".format(where, field))
    elif state == "deferred":
        item = row.get("item")
        # A missing or empty item was refused by _disposition_shape in build_model, for every deferred row.
        # The backlog checks (each cannot-evaluate) run before the severity finding.
        if ctx["backlog"] is None:
            raise CannotEvaluate("line {}: a deferred disposition needs --backlog".format(number))
        if item not in ctx["backlog"]:
            raise CannotEvaluate("line {}: deferred item {!r} is not listed by the backlog enumerator".format(
                number, item))
        if finding["severity"] in BLOCKING:
            out.append("{}: a {} finding is never deferred; it blocks the change until it is fixed or accepted "
                       "by the maintainer with a rationale".format(where, finding["severity"]))
        elif ctx["backlog"][item] != "open":
            out.append("{}: deferred to {!r}, which the backlog enumerator lists as {}, not open".format(
                where, item, ctx["backlog"][item]))


def check_arguments(ledger, candidate, repo, backlog, anchor_log):
    """Every path or revision argument, checked once on entry before anything is read: a string with no NUL
    and no lone surrogate. A NUL cannot reach a system call or git; a lone surrogate either cannot be
    encoded (a crash) or, decoded from argument bytes that are not UTF-8, names a path or revision other
    than any text the ledger or a message can carry, so each is cannot-evaluate, never a crash or a pass."""
    for flag, value in (("--ledger", ledger), ("--anchor-log", anchor_log), ("--candidate", candidate),
                        ("--repo", repo), ("--backlog", backlog)):
        if value is None and flag == "--backlog":
            continue
        if not isinstance(value, str):
            raise CannotEvaluate("{} must be text".format(flag))
        if "\0" in value:
            raise CannotEvaluate("{} holds a NUL character".format(flag))
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise CannotEvaluate("{} holds a lone surrogate (bytes that are not UTF-8, or an escape that names "
                                 "no character)".format(flag)) from None


def evaluate(ledger, anchor, candidate, repo, backlog=None, *, anchor_log):
    """(exit code, message lines). Findings are collected and reported only when every check has run; a
    cannot-evaluate condition reports itself alone (exit 2), so no finding is ever printed ahead of it.
    anchor_log (--anchor-log) is required: keyword-only with no default, so no caller omits it."""
    messages, out = [], []
    try:
        check_arguments(ledger, candidate, repo, backlog, anchor_log)
        if not (isinstance(anchor, str) and HEX64.fullmatch(anchor)):
            raise CannotEvaluate("--anchor must be a lowercase sha256 hex digest")
        if is_tracked(repo, ledger):
            raise CannotEvaluate("ledger {} is a tracked path; keep it outside the tracked tree".format(ledger))
        if is_tracked(repo, anchor_log, "anchor log"):
            raise CannotEvaluate("anchor log {} is a tracked path; keep it outside the tracked tree".format(
                anchor_log))
        raw = read_ledger(ledger)
        if hashlib.sha256(raw).hexdigest() != anchor:
            raise CannotEvaluate("ledger digest does not match --anchor (rows removed from the end, or edited)")
        rows = parse_rows(raw)
        passes, findings, dispositions = build_model(rows)
        check_anchor_log(raw, rows, passes, read_anchor_log(anchor_log), anchor)
        cand = resolve_commit(repo, candidate)
        if committed_at(repo, cand, ledger):
            raise CannotEvaluate("ledger {} is a path the candidate revision {} commits (merging it would make the "
                                 "ledger tracked content); keep it outside the tracked tree".format(ledger, cand))
        if committed_at(repo, cand, anchor_log, "anchor log"):
            raise CannotEvaluate("anchor log {} is a path the candidate revision {} commits (merging it would make "
                                 "the anchor log tracked content); keep it outside the tracked tree".format(
                                     anchor_log, cand))
        for p in passes:
            resolve_commit(repo, p["revision"])
        needs_backlog = any(row["state"] == "deferred" for rows in dispositions.values() for _n, row in rows)
        items = None
        if needs_backlog and backlog is not None:
            items = backlog_items(backlog)
        ctx = {"repo": repo, "candidate": cand, "backlog": items, "findings": findings}
        last = passes[-1]
        if last["revision"] != cand:
            out.append("candidate {} is not the revision the last pass (pass {}) reviewed, {}".format(
                cand, len(passes), last["revision"]))
        def named(fid):
            # Every finding about a finding row names the pass that raised it.
            return "finding {!r} raised in pass {}".format(fid, findings[fid]["pass"])

        effective = {}
        for fid, rows in dispositions.items():
            if not rows:
                continue
            first_number, first = rows[0]
            if first.get("supersedes"):
                out.append("{} (line {}): supersedes, but there is no earlier disposition".format(
                    named(fid), first_number))
            for number, row in rows[1:]:
                if not row.get("supersedes"):
                    out.append("{} (line {}): a second disposition without supersedes".format(named(fid), number))
            effective[fid] = rows[-1]
        for fid in findings:
            if fid not in effective:
                info = findings[fid]
                same = sorted(other for other in findings
                              if other != fid and findings[other]["key"] == info["key"])
                hint = ""
                if same:
                    hint = "; it shares match_key with {}: record a duplicate link".format(", ".join(same))
                out.append("finding {!r} raised in pass {} by {} has no disposition{}".format(
                    fid, info["pass"], info["reviewer"], hint))
                continue
            number, row = effective[fid]
            if row["state"] == "duplicate":
                # Every finding about the chain is about fid alone and names fid and its pass. Each other
                # finding on the chain is judged, and reported, in its own turn of this loop, so a link
                # further along is named with the chain that reaches it (never as a repeat of that finding's
                # own message), and the canonical row is checked against fid only (never against another
                # linked finding, which would report that finding twice or under fid's name).
                seen, cur, cur_row = [fid], fid, row
                while cur_row is not None and cur_row["state"] == "duplicate":
                    target = cur_row.get("of")
                    if cur == fid:
                        link = "duplicate of {!r}".format(target)
                    else:
                        link = "duplicate chain {} links {!r} to {!r}".format(" -> ".join(seen), cur, target)
                    if not _nonempty_str(target) or target not in findings:
                        out.append("{}: {}, which no finding row holds".format(named(fid), link))
                        break
                    if target in seen:
                        out.append("{}: duplicate links loop ({})".format(
                            named(fid), " -> ".join(seen + [target])))
                        break
                    if SEVERITY_RANK[findings[target]["severity"]] < SEVERITY_RANK[findings[cur]["severity"]]:
                        out.append("{}: {}, a less severe finding ({} is not as severe as {})".format(
                            named(fid), link, findings[target]["severity"], findings[cur]["severity"]))
                        break
                    seen.append(target)
                    cur = target
                    cur_row = effective.get(target, (None, None))[1]
                    if len(seen) == 2:
                        end = "duplicate of {!r}".format(target)
                    else:
                        end = "duplicate chain {} ends at {!r}".format(" -> ".join(seen), target)
                    if cur_row is None:
                        out.append("{}: {}, which has no disposition".format(named(fid), end))
                    elif cur_row["state"] == "fixed" and isinstance(cur_row.get("commit"), str) \
                            and COMMIT_ID.fullmatch(cur_row["commit"]):
                        # The canonical fix closes fid, so it must come after fid, as fid's own fixed
                        # disposition would; the canonical row itself is judged when the loop reaches it.
                        resolved = resolve_commit(repo, cur_row["commit"])
                        if not fix_postdates(ctx, resolved, findings[fid]):
                            out.append("{}: {}, whose fix commit {} does not come after the revision {} {!r} was "
                                       "raised against".format(named(fid), end, cur_row["commit"],
                                                               findings[fid]["revision"], fid))
                    elif cur_row["state"] == "refuted" and isinstance(cur_row.get("evidence"), dict):
                        # The canonical refutation closes fid, so it must cite the revision fid was raised
                        # against, as fid's own refutation would (a later pass over a different diff never
                        # closes an earlier finding, nor an earlier pass a later one); the canonical row
                        # itself is judged when the loop reaches it.
                        cited = resolve_commit(repo, cur_row["evidence"]["revision"])
                        if cited != resolve_commit(repo, findings[fid]["revision"]):
                            out.append("{}: {}, whose refutation cites {}, not the revision {} {!r} was raised "
                                       "against".format(named(fid), end, cur_row["evidence"]["revision"],
                                                        findings[fid]["revision"], fid))
            else:
                judge_disposition(ctx, fid, number, row, out)
        messages.extend("FINDING: " + m for m in out)
        if out:
            return 1, messages
        messages.append("PASS: {} finding(s) over {} pass(es), each with one valid disposition".format(
            len(findings), len(passes)))
        return 0, messages
    except CannotEvaluate as exc:
        # The findings collected so far are dropped: a cannot-evaluate check of a disposition may run after a
        # finding about it was collected (a supersedes finding, a duplicate chain judged before its canonical
        # finding), and cannot-evaluate outranks every finding.
        return 2, ["CANNOT EVALUATE: {}".format(exc)]


def parse_args(argv):
    opts = {}
    allowed = ("--ledger", "--anchor", "--anchor-log", "--candidate", "--repo", "--backlog")
    i = 0
    while i < len(argv):
        flag = argv[i]
        if flag not in allowed or flag in opts or i + 1 >= len(argv):
            return None
        opts[flag] = argv[i + 1]
        i += 2
    if not {"--ledger", "--anchor", "--anchor-log", "--candidate"} <= set(opts):
        return None
    return opts


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--self-test"]:
        sys.path.insert(0, str(TOOLS))
        return self_test()
    opts = parse_args(argv)
    if opts is None:
        print(USAGE, file=sys.stderr)
        return 2
    code, messages = evaluate(opts["--ledger"], opts["--anchor"], opts["--candidate"],
                              opts.get("--repo", "."), opts.get("--backlog"), anchor_log=opts["--anchor-log"])
    for line in messages:
        print(line, file=sys.stdout if code == 0 else sys.stderr)
    return code


# ------------------------------------------------------------------------------------------- self-test
# Each case is one ledger built from rows (prev_chain filled in), judged against a fixture repository:
# (name, rows, expected exit, expected reason text, options). A guard is each branch that refuses an
# argument list, each cannot-evaluate branch (each exception class in a catch counted alone, and each key
# of the COMMON_KEYS loop) and each finding branch. Every guard but one has a red case that expects the
# reason text only that guard prints, or an input only that guard refuses, so with the guard disabled the
# case exits for another reason, or not at all, and the self-test fails; where a green twin is named, it
# differs from the red case only in the property the guard covers. Where a guard's condition has several
# parts, each part has its own red case only where this header names one for it (is_shallow's exit status
# and answer, check_arguments' text check for each flag, the backlog item's id and state, _is_int's bool
# exclusion); elsewhere a red case reaches at least one part. The one guard with no red case is the Python
# version gate: the self-test runs on the version that gate requires. Guards no ledger reaches have
# direct-call red cases: _git's three catch arms (git-arg-nul and git-arg-surrogate for ValueError,
# git-not-found with PATH holding no git for OSError, git-timeout with a stand-in git that outlasts a
# shortened GIT_TIMEOUT for SubprocessError); backlog_items' three catch arms (backlog-items-nul and
# backlog-items-surrogate; backlog-enumerator-not-found with sys.executable naming no file;
# backlog-enumerator-timeout with a stand-in enumerator that outlasts a shortened GIT_TIMEOUT); its output
# checks, one case for each exception class and each part (backlog-output-not-json, backlog-output-no-items,
# backlog-output-items-not-list, backlog-output-not-string, backlog-output-state-not-string, each with a
# stand-in enumerator); is_shallow's two parts (shallow-query-git-error, and shallow-query-exit-only and
# shallow-query-answer-only, each with a stand-in git); build_model's no-pass-row check (no-pass-row: in a
# ledger the first row is a pass row, or it already names no earlier pass or finding); read_ledger's read
# error (ledger-read-error, with os.read made to fail); check_arguments' text check (ledger-not-text,
# candidate-not-text, repo-not-text, backlog-not-text: the command line gives only text); and parse_args'
# refusals (args-unknown-flag, args-repeated-flag, and one case per required flag left out:
# args-missing-required for --ledger, args-missing-anchor, args-missing-candidate, args-missing-anchor-log;
# a dangling flag is the live usage case, and a live run without --anchor-log is live-entry-no-anchor-log). The depth
# cases derive their depths from MAX_DEPTH, so they pin the bound's position, not its value (32 is not
# pinned; deep-kind-stack pins stack safety by exit only). Every evaluate call is given an anchor log: run
# writes the default one (_default_anchor_log: the boundary just before each next pass row, then the whole
# file), so every ledger case keeps its exit. The anchor log cases (_anchor_log_checks) run through
# evaluate: a red case for each log rule (round-record-rewritten among them, a ledger that passes without
# the log; for the round close, anchor-log-close-at-pass-row, -close-mid-round and -three-rounds-second-mid),
# for each format refusal of parse_anchor_log (one per malformed-JSON branch: anchor-log-not-json,
# -duplicate-key, -non-finite, -deep-nesting, -not-object, -missing-key, -extra-key, -version-bool,
# -version-float, -version-two, -digest-not-string, -digest-upper; one per character and side of the
# whitespace refusal: -crlf, -leading-cr, -leading-space, -trailing-space, -leading-tab, -trailing-tab; and
# -empty, -no-final-lf, -not-utf8), for the tracked, committed and argument refusals of the log path, and
# green twins (anchor-log-default-green, anchor-log-reordered-keys-green, anchor-log-close-mid-round-green,
# anchor-log-three-rounds-green); read_anchor_log's file and path refusals have direct-call cases (green
# twin: anchor-log-read-green).


# File names that are pathspec magic when git reads them as pathspecs: ":(top)x.jsonl" names x.jsonl at the
# top level, so without --literal-pathspecs a tracked ledger of that name reads as untracked.
MAGIC_EVIDENCE = ":(top)c.txt"
MAGIC_LEDGER = ":(top)x.jsonl"


def _nest(value, depth):
    """value wrapped in depth nested lists."""
    for _ in range(depth):
        value = [value]
    return value


def _nest_objects(value, depth):
    """value wrapped in depth nested one-key objects."""
    for _ in range(depth):
        value = {"k": value}
    return value


def _deep_row_bytes(prefix, key, depth, rest):
    """One raw ledger row after prefix whose key holds a string nested depth lists deep, written without
    json (its encoder recurses): the row a parser accepts and a repr cannot print."""
    return (prefix + b'{"' + key.encode("ascii") + b'":' + b"[" * depth + b'"x"' + b"]" * depth + rest
            + b',"prev_chain":"' + hashlib.sha256(prefix).hexdigest().encode("ascii") + b'"}\n')


def _ledger_bytes(rows):
    raw = b""
    for row in rows:
        row = dict(row)
        row["prev_chain"] = hashlib.sha256(raw).hexdigest()
        raw += json.dumps(row, sort_keys=True).encode("utf-8") + b"\n"
    return raw


def _anchor_log_bytes(digests):
    """An anchor log (format version 1) logging digests in order, one JSON object per line."""
    return b"".join(json.dumps({"version": ANCHOR_LOG_VERSION, "digest": digest}, sort_keys=True).encode("ascii")
                    + b"\n" for digest in digests)


def _default_anchor_log(raw):
    """The anchor log an orchestrator keeps for raw: the boundary just before each next pass row (the close
    of every pass but the last), then the digest of the whole file. A ledger build_model refuses never has
    its log read, so a line that is not a JSON pass row is simply not a pass row here."""
    lines = raw.split(b"\n")[:-1] if raw.endswith(b"\n") else []
    starts = []
    for number, line in enumerate(lines, 1):
        try:
            row = json.loads(line)
        except Exception:  # noqa: BLE001 - a line that is not a row is not a pass row
            continue
        if isinstance(row, dict) and row.get("kind") == "pass":
            starts.append(number)
    closes = [hashlib.sha256(b"".join(line + b"\n" for line in lines[:start - 1])).hexdigest()
              for start in starts[1:]]
    return _anchor_log_bytes(closes + [hashlib.sha256(raw).hexdigest()])


def _fixture(tmp):
    from _git_fixture_env import git_fixture_env
    env = git_fixture_env(GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
                          GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid",
                          GIT_TERMINAL_PROMPT="0")
    repo = Path(tmp) / "repo"
    repo.mkdir()

    def git(*args):
        proc = subprocess.run(["git", "-C", str(repo)] + list(args), capture_output=True, env=env,
                              timeout=GIT_TIMEOUT, check=False)
        if proc.returncode != 0:
            raise RuntimeError("fixture git {} failed: {}".format(args, proc.stderr.decode("utf-8", "replace")))
        return proc.stdout.decode("ascii").strip()

    def commit(name, text, message):
        (repo / name).write_text(text, encoding="utf-8")
        git("add", "--", name)
        git("commit", "-q", "-m", message)
        return git("rev-parse", "HEAD")

    git("init", "-q")
    base = commit("a.txt", "one\ntwo\nthree\n", "base")
    fix = commit("b.txt", "fixed\n", "fix")
    # head also adds a zero-byte file, which has no line for a refutation to cite, and a file whose name is
    # pathspec magic (read as a pathspec, ":(top)c.txt" names c.txt).
    (repo / "empty.txt").write_bytes(b"")
    git("add", "--", "empty.txt")
    (repo / MAGIC_EVIDENCE).write_text("literal\n", encoding="utf-8")
    git("--literal-pathspecs", "add", "--", MAGIC_EVIDENCE)
    head = commit("c.txt", "head\n", "head")
    git("checkout", "-q", "-b", "side", base)
    side = commit("d.txt", "side\n", "side")
    git("checkout", "-q", head)
    for name in ("tracked.jsonl", MAGIC_LEDGER):
        (repo / name).write_text("", encoding="utf-8")
        git("--literal-pathspecs", "add", "--", name)
    git("commit", "-q", "-m", "tracked ledger paths")
    tracked_head = git("rev-parse", "HEAD")
    # ledger_head commits committed.jsonl; the work tree goes back to tracked_head, so the index does not
    # hold that path while the candidate ledger_head does.
    ledger_head = commit("committed.jsonl", "", "candidate commits a ledger path")
    git("checkout", "-q", tracked_head)
    return repo, {"base": base, "fix": fix, "head": head, "side": side, "tracked_head": tracked_head,
                  "ledger_head": ledger_head}


def _cases(c):
    """Every (name, rows, expected exit, reason, options) case."""
    def pass_row(n, rev, reviewers=(("reviewer-a", "complete"), ("reviewer-b", "complete"))):
        return {"kind": "pass", "pass": n, "reviewed_revision": rev,
                "reviewers": [{"name": a, "delivery": b} for a, b in reviewers]}

    def finding(fid, n, rev, reviewer="reviewer-a", path="a.txt", summary="an unchecked return value",
                severity="major"):
        return {"kind": "finding", "id": fid, "pass": n, "reviewer": reviewer, "reviewed_revision": rev,
                "severity": severity, "path": path, "line": 2, "summary": summary,
                "match_key": match_key(path, summary)}

    def disp(fid, state, **fields):
        row = {"kind": "disposition", "finding_id": fid, "state": state}
        row.update(fields)
        return row

    base, fix, head, side = c["base"], c["fix"], c["head"], c["side"]
    excerpt = hashlib.sha256(b"one\ntwo\n").hexdigest()
    evidence = {"revision": base, "path": "a.txt", "start": 1, "end": 2, "sha256": excerpt}
    two_passes = [pass_row(1, base), finding("alpha", 1, base),
                  pass_row(2, head), finding("beta", 2, head, summary="a second, different problem",
                                             severity="minor")]
    # beta is a minor finding raised against head, the candidate: no commit can fix it without another
    # pass, so the cases close it by refutation, citing the revision it was raised against.
    beta_ok = disp("beta", "refuted", evidence=dict(evidence, revision=head))
    clean = two_passes + [disp("alpha", "fixed", commit=fix), beta_ok]
    # The same ledger with alpha a minor finding: only a minor finding or a note may be deferred or
    # refuted.
    minor_passes = [pass_row(1, base), finding("alpha", 1, base, severity="minor")] + two_passes[2:]
    blocker_passes = [pass_row(1, base), finding("alpha", 1, base, severity="blocker")] + two_passes[2:]
    twin_a = finding("gamma", 1, base, reviewer="reviewer-a", summary="Shared  Summary")
    twin_b = finding("delta", 1, base, reviewer="reviewer-b", summary="shared summary")
    dup_base = [pass_row(1, base), twin_a, twin_b, pass_row(2, head)]
    cases = [
        ("clean-two-passes", clean, 0, "PASS", {}),
        ("dropped-between-passes", two_passes + [beta_ok], 1,
         "'alpha' raised in pass 1 by reviewer-a has no disposition", {}),
        ("dropped-between-passes-green", two_passes + [beta_ok,
                                                      disp("alpha", "fixed", commit=fix)], 0, "PASS", {}),
        ("deferred-row-missing", minor_passes + [disp("alpha", "deferred", item="LATER-B"),
                                               beta_ok], 2,
         "'LATER-B' is not listed by the backlog enumerator", {"backlog": "listed"}),
        ("deferred-row-present", minor_passes + [disp("alpha", "deferred", item="LATER-A"),
                                               beta_ok], 0, "PASS", {"backlog": "listed"}),
        ("deferred-affirmed-empty-backlog", minor_passes + [disp("alpha", "deferred", item="LATER-A"),
                                                          beta_ok], 2,
         "'LATER-A' is not listed by the backlog enumerator", {"backlog": "empty"}),
        ("deferred-enumerator-error", minor_passes + [disp("alpha", "deferred", item="LATER-A"),
                                                    beta_ok], 2,
         "backlog enumerator exited 3", {"backlog": "broken"}),
        ("deferred-without-backlog", minor_passes + [disp("alpha", "deferred", item="LATER-A"),
                                                   beta_ok], 2,
         "needs --backlog", {}),
        ("disposition-names-missing-finding", clean + [disp("omega", "fixed", commit=fix)], 2,
         "'omega', which no earlier finding row holds", {}),
        ("duplicate-unlinked", dup_base, 1, "shares match_key with delta: record a duplicate link", {}),
        ("duplicate-linked-canonical-fixed", dup_base + [disp("delta", "duplicate", of="gamma"),
                                                         disp("gamma", "fixed", commit=fix)], 0, "PASS", {}),
        ("duplicate-canonical-undisposed", dup_base + [disp("delta", "duplicate", of="gamma")], 1,
         "duplicate of 'gamma', which has no disposition", {}),
        ("duplicate-cycle", dup_base + [disp("delta", "duplicate", of="gamma"),
                                        disp("gamma", "duplicate", of="delta")], 1, "duplicate links loop", {}),
        ("duplicate-of-missing", dup_base + [disp("delta", "duplicate", of="nobody"),
                                             disp("gamma", "fixed", commit=fix)], 1,
         "duplicate of 'nobody', which no finding row holds", {}),
        ("duplicate-of-self", dup_base + [disp("delta", "duplicate", of="delta"),
                                          disp("gamma", "fixed", commit=fix)], 1, "duplicate links loop", {}),
        ("fixed-not-ancestor", two_passes + [disp("alpha", "fixed", commit=side),
                                             beta_ok], 2,
         "is not an ancestor of the candidate revision", {}),
        ("fixed-no-commit", two_passes + [disp("alpha", "fixed"), beta_ok], 1,
         "fixed with no commit", {}),
        ("refuted-no-evidence", two_passes + [disp("alpha", "refuted"), beta_ok], 1,
         "refuted with no evidence", {}),
        ("refuted-stale-excerpt", minor_passes + [disp("alpha", "refuted", evidence=dict(evidence, end=3)),
                                                  beta_ok], 1,
         "cited excerpt does not match", {}),
        # Severity: a blocker or major finding closes only by a fix or the maintainer's acceptance, never
        # by refutation (green twin: refuted-minor-green, the same refutation of a minor finding).
        # A finding about a finding row names the pass that raised it (here and in duplicate-major-into-refuted).
        ("refuted-major", two_passes + [disp("alpha", "refuted", evidence=evidence), beta_ok], 1,
         "'alpha' raised in pass 1 (line 5): a major finding is never closed by refutation", {}),
        ("refuted-blocker", blocker_passes + [disp("alpha", "refuted", evidence=evidence), beta_ok], 1,
         "'alpha' raised in pass 1 (line 5): a blocker finding is never closed by refutation", {}),
        ("refuted-minor-green", minor_passes + [disp("alpha", "refuted", evidence=evidence), beta_ok], 0,
         "PASS", {}),
        # A major finding linked to a later major finding that is refuted: the canonical refutation is
        # refused, so the duplicate chain does not close it (green twin: duplicate-linked-canonical-fixed).
        ("duplicate-major-into-refuted", two_passes[:3] + [dict(two_passes[3], severity="major"),
                                                           disp("alpha", "duplicate", of="beta"), beta_ok], 1,
         "'beta' raised in pass 2 (line 6): a major finding is never closed by refutation", {}),
        # A refuted canonical finding closes a linked finding only when the refutation cites the revision
        # that finding was raised against, in either direction (green twin:
        # duplicate-same-revision-into-refuted, both findings raised at the cited revision).
        ("duplicate-earlier-into-later-refuted", minor_passes + [disp("alpha", "duplicate", of="beta"), beta_ok], 1,
         "'alpha' raised in pass 1: duplicate of 'beta', whose refutation cites {}, not the revision {} 'alpha' "
         "was raised against".format(head, base), {}),
        ("duplicate-later-into-earlier-refuted", minor_passes + [disp("alpha", "refuted", evidence=evidence),
                                                                 disp("beta", "duplicate", of="alpha")], 1,
         "'beta' raised in pass 2: duplicate of 'alpha', whose refutation cites {}, not the revision {} 'beta' "
         "was raised against".format(base, head), {}),
        ("duplicate-same-revision-into-refuted", [pass_row(1, base), dict(twin_a, severity="minor"),
                                                  dict(twin_b, severity="minor"), pass_row(2, head),
                                                  disp("delta", "duplicate", of="gamma"),
                                                  disp("gamma", "refuted", evidence=evidence)], 0, "PASS", {}),
        # A refutation cites the revision the finding was raised against, never a later one (green twin:
        # refuted-minor-green, the same excerpt cited at that revision).
        ("refuted-later-revision", minor_passes + [disp("alpha", "refuted", evidence=dict(evidence, revision=head)),
                                                   beta_ok], 1,
         "refuted with evidence at {}, not at the revision {} the finding was raised against".format(head, base),
         {}),
        ("accepted-no-rationale", two_passes + [disp("alpha", "accepted", maintainer="the maintainer", rationale=" "),
                                                beta_ok], 1,
         "accepted with no rationale", {}),
        ("accepted-no-maintainer", two_passes + [disp("alpha", "accepted", rationale="out of scope"),
                                                 beta_ok], 1,
         "accepted with no maintainer", {}),
        ("accepted-green", two_passes + [disp("alpha", "accepted", maintainer="the maintainer",
                                              rationale="out of scope"),
                                         beta_ok], 0, "PASS", {}),
        ("conflicting-dispositions", clean + [disp("alpha", "accepted", maintainer="m", rationale="r")], 1,
         "a second disposition without supersedes", {}),
        ("superseded-disposition", clean + [disp("alpha", "accepted", maintainer="m", rationale="r",
                                                 supersedes=True)], 0, "PASS", {}),
        ("supersedes-nothing", two_passes + [disp("alpha", "fixed", commit=fix, supersedes=True),
                                             beta_ok], 1,
         "there is no earlier disposition", {}),
        ("incomplete-delivery", [pass_row(1, head, (("reviewer-a", "complete"), ("reviewer-b", "incomplete")))], 2,
         "delivered incompletely", {}),
        ("unknown-key", two_passes[:1] + [dict(finding("alpha", 1, base), extra=1)], 2, "unknown key(s) extra", {}),
        # The closed schema holds for each row kind on its own (green twins: clean-two-passes and accepted-green).
        ("pass-unknown-key", [dict(pass_row(1, head), extra=1)], 2, "unknown key(s) extra for kind 'pass'", {}),
        ("disposition-unknown-key", two_passes + [disp("alpha", "accepted", maintainer="m", rationale="r",
                                                       commit=fix), beta_ok], 2,
         "unknown key(s) commit for kind 'disposition'", {}),
        ("unknown-state", two_passes + [disp("alpha", "waived")], 2, "state must be one of", {}),
        ("unknown-kind", [pass_row(1, head), {"kind": "note"}], 2, "unknown kind 'note'", {}),
        ("finding-before-any-pass", [finding("alpha", 1, head)], 2, "'alpha' names no earlier pass", {}),
        ("finding-reviewer-not-dispatched", [pass_row(1, head), finding("alpha", 1, head, reviewer="reviewer-z")], 2,
         "reviewer is not one dispatched in pass 1", {}),
        ("finding-match-key-wrong", [pass_row(1, head), dict(finding("alpha", 1, head), match_key="0" * 64)], 2,
         "match_key is not the digest", {}),
        ("candidate-not-last-reviewed", [pass_row(1, base), finding("alpha", 1, base),
                                         disp("alpha", "fixed", commit=fix)], 1,
         "is not the revision the last pass (pass 1) reviewed", {}),
        # A fix must come after the finding (green twin: clean-two-passes, alpha fixed by fix).
        ("fixed-at-finding-revision", two_passes + [disp("alpha", "fixed", commit=base), beta_ok], 1,
         "fixed by commit {}, which does not come after the revision {}".format(base, base), {}),
        ("fixed-before-finding", two_passes + [disp("alpha", "fixed", commit=fix),
                                               disp("beta", "fixed", commit=fix)], 1,
         "fixed by commit {}, which does not come after the revision {}".format(fix, head), {}),
        # Severity: a blocker or major finding is never deferred (green twin: deferred-row-present).
        ("deferred-major", two_passes + [disp("alpha", "deferred", item="LATER-A"), beta_ok], 1,
         "a major finding is never deferred", {"backlog": "listed"}),
        ("deferred-blocker", blocker_passes + [disp("alpha", "deferred", item="LATER-A"), beta_ok], 1,
         "a blocker finding is never deferred", {"backlog": "listed"}),
        # Cannot-evaluate outranks findings within one disposition too: the backlog checks run before the
        # severity finding, and no finding is printed with the cannot-evaluate reason (green twin:
        # deferred-major, the same deferral with a backlog listing the item).
        ("deferred-major-without-backlog", two_passes + [disp("alpha", "deferred", item="LATER-A"), beta_ok], 2,
         "needs --backlog", {"forbid": "FINDING"}),
        ("deferred-major-unlisted-item", two_passes + [disp("alpha", "deferred", item="LATER-B"), beta_ok], 2,
         "'LATER-B' is not listed by the backlog enumerator", {"backlog": "listed", "forbid": "FINDING"}),
        # ... and across dispositions of every kind: a supersedes finding, or a duplicate chain's finding,
        # collected before a later cannot-evaluate check is never printed (green twins:
        # conflicting-dispositions and duplicate-of-less-severe, the same findings with nothing to stop them).
        ("second-disposition-then-cannot-evaluate", minor_passes + [disp("alpha", "accepted", maintainer="m",
                                                                         rationale="r"),
                                                                    disp("alpha", "deferred", item="LATER-A"),
                                                                    beta_ok], 2,
         "line 6: a deferred disposition needs --backlog", {"forbid": "FINDING"}),
        ("duplicate-chain-then-cannot-evaluate", two_passes + [disp("alpha", "duplicate", of="beta"),
                                                              disp("beta", "deferred", item="LATER-A")], 2,
         "line 6: a deferred disposition needs --backlog", {"forbid": "FINDING"}),
        # A superseded deferral still names an item: no row defers to nothing (green twin:
        # superseded-disposition, a well-formed row superseded).
        ("superseded-deferred-no-item", minor_passes + [disp("alpha", "deferred"),
                                                        disp("alpha", "fixed", commit=fix, supersedes=True),
                                                        beta_ok], 2,
         "line 5: deferred needs an item", {}),
        ("superseded-deferred-empty-item", minor_passes + [disp("alpha", "deferred", item=" "),
                                                           disp("alpha", "fixed", commit=fix, supersedes=True),
                                                           beta_ok], 2,
         "line 5: deferred needs an item", {}),
        # A row nested deeper than MAX_DEPTH is malformed, whichever value is nested (green twin:
        # unknown-kind, the same row with a flat kind; the stack-depth twins are deep-kind-stack and
        # deep-finding-id-stack in self_test). The bound is exact: the row object is level 1, so a kind
        # wrapped in MAX_DEPTH - 1 lists reaches level MAX_DEPTH and is judged for its kind, and one more
        # list is refused for its depth.
        ("nested-kind-at-bound", [pass_row(1, head), {"kind": _nest("note", MAX_DEPTH - 1)}], 2,
         "line 2: unknown kind", {}),
        ("nested-kind-past-bound", [pass_row(1, head), {"kind": _nest("note", MAX_DEPTH)}], 2,
         "line 2: nesting deeper than {} levels".format(MAX_DEPTH), {}),
        # The bound counts objects as it counts lists (green twin: nested-object-kind-at-bound, one object
        # fewer, judged for its kind).
        ("nested-object-kind-at-bound", [pass_row(1, head), {"kind": _nest_objects("note", MAX_DEPTH - 1)}], 2,
         "line 2: unknown kind", {}),
        ("nested-object-kind-past-bound", [pass_row(1, head), {"kind": _nest_objects("note", MAX_DEPTH)}], 2,
         "line 2: nesting deeper than {} levels".format(MAX_DEPTH), {}),
        ("nested-kind", [pass_row(1, head), {"kind": _nest("note", MAX_DEPTH + 8)}], 2,
         "line 2: nesting deeper than {} levels".format(MAX_DEPTH), {}),
        ("nested-finding-id", clean + [disp(_nest("alpha", MAX_DEPTH + 8), "accepted", maintainer="m",
                                            rationale="r")], 2,
         "line 7: nesting deeper than {} levels".format(MAX_DEPTH), {}),
        # A path given to git is a literal pathspec, never magic (green twin of the ls-tree read: a cited file
        # whose name, read as a pathspec, names c.txt instead).
        ("evidence-path-pathspec-magic", [pass_row(1, head), finding("alpha", 1, head, path=MAGIC_EVIDENCE,
                                                                     severity="minor"),
                                          disp("alpha", "refuted", evidence={
                                              "revision": head, "path": MAGIC_EVIDENCE, "start": 1, "end": 1,
                                              "sha256": hashlib.sha256(b"literal\n").hexdigest()})], 0, "PASS", {}),
        # A NUL or a lone surrogate in any key or string is a malformed ledger (exit 2), never a crash: git
        # cannot take a NUL, and UTF-8 cannot encode a lone surrogate.
        ("evidence-path-nul", minor_passes + [disp("alpha", "refuted", evidence=dict(evidence, path="a\0.txt")),
                                              beta_ok], 2, "line 5: a key or string value holds a NUL character", {}),
        ("evidence-path-surrogate", minor_passes + [disp("alpha", "refuted",
                                                         evidence=dict(evidence, path="a\ud800.txt")), beta_ok], 2,
         "line 5: a key or string value holds a lone surrogate", {}),
        ("finding-path-surrogate", [pass_row(1, head), dict(finding("alpha", 1, head), path="a\udfff.txt")], 2,
         "line 2: a key or string value holds a lone surrogate", {}),
        ("key-nul", [pass_row(1, head), dict(finding("alpha", 1, head), **{"x\0": 1})], 2,
         "line 2: a key or string value holds a NUL character", {}),
        # A deferral names an open item (green twin: deferred-row-present).
        ("deferred-closed-item", minor_passes + [disp("alpha", "deferred", item="LATER-C"), beta_ok], 1,
         "'LATER-C', which the backlog enumerator lists as closed, not open", {"backlog": "listed"}),
        ("deferred-proposed-item", minor_passes + [disp("alpha", "deferred", item="LATER-P"), beta_ok], 1,
         "'LATER-P', which the backlog enumerator lists as proposed, not open", {"backlog": "listed"}),
        # A duplicate names a finding at least as severe (green twin: duplicate-linked-canonical-fixed).
        ("duplicate-of-less-severe", [pass_row(1, base), dict(twin_a, severity="blocker"),
                                      dict(twin_b, severity="note"), pass_row(2, head),
                                      disp("gamma", "duplicate", of="delta"),
                                      disp("delta", "accepted", maintainer="m", rationale="r")], 1,
         "duplicate of 'delta', a less severe finding (note is not as severe as blocker)", {}),
        # A later finding linked to an earlier fix: the fix predates it (green twin:
        # duplicate-linked-canonical-fixed, both findings raised before the fix).
        ("duplicate-into-earlier-fix", two_passes + [disp("alpha", "fixed", commit=fix),
                                                     disp("beta", "duplicate", of="alpha")], 1,
         "duplicate of 'alpha', whose fix commit {} does not come after the revision {} 'beta'".format(fix, head),
         {}),
        ("pass-out-of-order", [pass_row(2, head)], 2, "pass must be 1", {}),
        # JSON true is not pass 1 (_is_int refuses a bool; green twin: pass-number-green, the same row numbered 1).
        ("pass-number-bool", [dict(pass_row(1, head), **{"pass": True})], 2, "pass must be 1", {}),
        ("pass-number-green", [pass_row(1, head)], 0, "PASS", {}),
        ("finding-revision-differs", [pass_row(1, head), finding("alpha", 1, base)], 2,
         "'alpha': reviewed_revision differs from its pass's", {}),
        ("finding-id-not-unique", [pass_row(1, head), finding("alpha", 1, head),
                                   finding("alpha", 1, head, summary="another problem")], 2,
         "finding id 'alpha' is not unique", {}),
        ("supersedes-not-true", clean + [disp("alpha", "accepted", maintainer="m", rationale="r",
                                              supersedes=False)], 2,
         "supersedes, when present, must be true", {}),
        ("pass-revision-unresolvable", [pass_row(1, "1" * 40), pass_row(2, head)], 2,
         "revision '{}' does not resolve".format("1" * 40), {}),
        # The closed schema, one field at a time (green twin: clean-two-passes).
        ("fixed-commit-short-id", two_passes + [disp("alpha", "fixed", commit=fix[:12]), beta_ok], 2,
         "fixed commit must be a full lowercase commit id", {}),
        ("evidence-extra-key", two_passes + [disp("alpha", "refuted", evidence=dict(evidence, note="x")), beta_ok], 2,
         "evidence must have exactly", {}),
        ("evidence-short-revision", two_passes + [disp("alpha", "refuted", evidence=dict(evidence, revision=base[:12])),
                                                  beta_ok], 2,
         "evidence revision must be a full lowercase commit id", {}),
        ("evidence-span-reversed", two_passes + [disp("alpha", "refuted", evidence=dict(evidence, start=2, end=1)),
                                                 beta_ok], 2,
         "evidence needs a path, 1 <= start <= end and a sha256", {}),
        ("evidence-span-past-end", minor_passes + [disp("alpha", "refuted", evidence=dict(
            evidence, end=4, sha256=hashlib.sha256(b"one\ntwo\nthree\n").hexdigest())), beta_ok], 1,
         "cited excerpt does not match", {}),
        # A zero-byte file has no line 1 (green twin: refuted-minor-green, a two-line excerpt).
        ("evidence-empty-file", [pass_row(1, head), finding("alpha", 1, head, path="empty.txt", severity="minor"),
                                 disp("alpha", "refuted", evidence={"revision": head, "path": "empty.txt", "start": 1,
                                                                    "end": 1, "sha256": EMPTY_SHA256})], 1,
         "cited excerpt does not match empty.txt", {}),
        # A cited path the revision does not hold has no excerpt (green twin: refuted-minor-green, a path base
        # holds).
        ("evidence-path-absent", minor_passes + [disp("alpha", "refuted", evidence=dict(evidence, path="absent.txt")),
                                                 beta_ok], 1,
         "cited excerpt does not match absent.txt", {}),
        # The closed schema holds for every disposition row, a superseded one included (green twin:
        # superseded-disposition, a well-formed row superseded).
        ("superseded-evidence-unknown-key", two_passes + [disp("alpha", "refuted", evidence={"unknown_key": 1}),
                                                          disp("alpha", "fixed", commit=fix, supersedes=True),
                                                          beta_ok], 2,
         "line 5: evidence must have exactly", {}),
        ("superseded-commit-wrong-type", two_passes + [disp("alpha", "fixed", commit=12345),
                                                       disp("alpha", "fixed", commit=fix, supersedes=True),
                                                       beta_ok], 2,
         "line 5: fixed commit must be a full lowercase commit id", {}),
        ("evidence-not-object", two_passes + [disp("alpha", "refuted", evidence=123), beta_ok], 2,
         "evidence must be an object", {}),
        ("duplicate-of-wrong-type", dup_base + [disp("delta", "duplicate", of=7),
                                                disp("gamma", "fixed", commit=fix)], 2,
         "duplicate of must be a string", {}),
        ("deferred-empty-item", minor_passes + [disp("alpha", "deferred", item=" "), beta_ok], 2,
         "deferred needs an item", {"backlog": "listed"}),
        ("delivery-unknown", [pass_row(1, head, (("reviewer-a", "partial"),))], 2, "delivery must be one of", {}),
        ("reviewers-empty", [dict(pass_row(1, head), reviewers=[])], 2, "reviewers must be a non-empty list", {}),
        ("reviewer-extra-key", [dict(pass_row(1, head), reviewers=[{"name": "reviewer-a", "delivery": "complete",
                                                                    "role": "x"}])], 2,
         "each reviewer must have exactly name and delivery", {}),
        ("reviewer-names-repeated", [pass_row(1, head, (("reviewer-a", "complete"), ("reviewer-a", "complete")))], 2,
         "reviewer names must be non-empty and unique", {}),
        ("pass-revision-short", [pass_row(1, head[:12])], 2, "reviewed_revision must be a full lowercase commit id", {}),
        ("pass-missing-key", [{k: v for k, v in pass_row(1, head).items() if k != "reviewers"}], 2,
         "pass row missing key 'reviewers'", {}),
        ("finding-missing-key", [pass_row(1, head), {k: v for k, v in finding("alpha", 1, head).items() if k != "line"}],
         2, "finding row missing key 'line'", {}),
        ("finding-id-empty", [pass_row(1, head), finding(" ", 1, head)], 2, "finding id must be a non-empty string", {}),
        ("severity-unknown", [pass_row(1, head), finding("alpha", 1, head, severity="critical")], 2,
         "severity must be one of", {}),
        ("summary-empty", [pass_row(1, head), finding("alpha", 1, head, summary=" ")], 2,
         "path and summary must be non-empty strings", {}),
        ("line-not-positive", [pass_row(1, head), dict(finding("alpha", 1, head), line=0)], 2,
         "line must be a positive integer or null", {}),
        ("disposition-missing-finding-id", clean + [{"kind": "disposition", "state": "accepted", "maintainer": "m",
                                                     "rationale": "r"}], 2,
         "disposition row missing key 'finding_id'", {}),
    ]
    cases.extend(_chain_cases(base, fix, head, pass_row, finding, disp, evidence))
    return cases


def _chain_cases(base, fix, head, pass_row, finding, disp, evidence):
    """Duplicate chains of two and three links (green twin: duplicate-linked-canonical-fixed, one link), each
    pinned by its whole message list, in order. Every message names the finding being evaluated and the
    pass that raised it; a link further along the chain is named with the chain that reaches it; and each
    finding on the chain is judged against the canonical finding in its own turn, never again under
    another finding's name (so no message is repeated and no finding is blamed for another's revision)."""
    def link(fid, n, severity="major"):
        return finding(fid, n, base if n == 1 else head, summary="chain problem " + fid, severity=severity)

    def dup(fid, of):
        return disp(fid, "duplicate", of=of)

    def named(fid, n):
        return "FINDING: finding {!r} raised in pass {}: ".format(fid, n)

    p1, p2 = pass_row(1, base), pass_row(2, head)
    less = "a less severe finding (note is not as severe as blocker)"
    late_fix = "whose fix commit {} does not come after the revision {} 'c2' was raised against".format(fix, head)
    late_cite = "whose refutation cites {}, not the revision {} 'c2' was raised against".format(base, head)
    minor = [p1, link("c1", 1, "minor"), link("c3", 1, "minor"), link("c4", 1, "minor"), p2, link("c2", 2, "minor")]
    chains = [
        ("duplicate-chain2-missing", [p1, link("c1", 1), p2, link("c2", 2), dup("c1", "c2"), dup("c2", "nobody")], [
            named("c1", 1) + "duplicate chain c1 -> c2 links 'c2' to 'nobody', which no finding row holds",
            named("c2", 2) + "duplicate of 'nobody', which no finding row holds"]),
        ("duplicate-chain3-missing", [p1, link("c1", 1), link("c2", 1), p2, link("c3", 2), dup("c1", "c2"),
                                      dup("c2", "c3"), dup("c3", "nobody")], [
            named("c1", 1) + "duplicate chain c1 -> c2 -> c3 links 'c3' to 'nobody', which no finding row holds",
            named("c2", 1) + "duplicate chain c2 -> c3 links 'c3' to 'nobody', which no finding row holds",
            named("c3", 2) + "duplicate of 'nobody', which no finding row holds"]),
        ("duplicate-chain2-less-severe", [p1, link("c1", 1, "blocker"), p2, link("c2", 2, "blocker"),
                                          link("c3", 2, "note"), dup("c1", "c2"), dup("c2", "c3"),
                                          disp("c3", "accepted", maintainer="m", rationale="r")], [
            named("c1", 1) + "duplicate chain c1 -> c2 links 'c2' to 'c3', " + less,
            named("c2", 2) + "duplicate of 'c3', " + less]),
        ("duplicate-chain3-less-severe", [p1, link("c1", 1, "blocker"), link("c2", 1, "blocker"), p2,
                                          link("c3", 2, "blocker"), link("c4", 2, "note"), dup("c1", "c2"),
                                          dup("c2", "c3"), dup("c3", "c4"),
                                          disp("c4", "accepted", maintainer="m", rationale="r")], [
            named("c1", 1) + "duplicate chain c1 -> c2 -> c3 links 'c3' to 'c4', " + less,
            named("c2", 1) + "duplicate chain c2 -> c3 links 'c3' to 'c4', " + less,
            named("c3", 2) + "duplicate of 'c4', " + less]),
        ("duplicate-chain2-loop", [p1, link("c1", 1), p2, link("c2", 2), dup("c1", "c2"), dup("c2", "c2")], [
            named("c1", 1) + "duplicate links loop (c1 -> c2 -> c2)",
            named("c2", 2) + "duplicate links loop (c2 -> c2)"]),
        ("duplicate-chain3-loop", [p1, link("c1", 1), link("c2", 1), p2, link("c3", 2), dup("c1", "c2"),
                                   dup("c2", "c3"), dup("c3", "c2")], [
            named("c1", 1) + "duplicate links loop (c1 -> c2 -> c3 -> c2)",
            named("c2", 1) + "duplicate links loop (c2 -> c3 -> c2)",
            named("c3", 2) + "duplicate links loop (c3 -> c2 -> c3)"]),
        # c2, raised at head, sits inside the chain; the canonical fix comes after base (c1 and c3) only.
        ("duplicate-chain2-fix-before-linked", [p1, link("c1", 1), link("c3", 1), p2, link("c2", 2), dup("c1", "c2"),
                                                dup("c2", "c3"), disp("c3", "fixed", commit=fix)], [
            named("c2", 2) + "duplicate of 'c3', " + late_fix]),
        ("duplicate-chain3-fix-before-linked", [p1, link("c1", 1), link("c3", 1), link("c4", 1), p2, link("c2", 2),
                                                dup("c1", "c2"), dup("c2", "c3"), dup("c3", "c4"),
                                                disp("c4", "fixed", commit=fix)], [
            named("c2", 2) + "duplicate chain c2 -> c3 -> c4 ends at 'c4', " + late_fix]),
        # The canonical refutation cites base, the revision c1, c3 and c4 were raised against, not c2's head.
        ("duplicate-chain2-refuted-other-revision", minor[:3] + minor[4:] + [
            dup("c1", "c2"), dup("c2", "c3"), disp("c3", "refuted", evidence=evidence)], [
            named("c2", 2) + "duplicate of 'c3', " + late_cite]),
        ("duplicate-chain3-refuted-other-revision", minor + [
            dup("c1", "c2"), dup("c2", "c3"), dup("c3", "c4"), disp("c4", "refuted", evidence=evidence)], [
            named("c2", 2) + "duplicate chain c2 -> c3 -> c4 ends at 'c4', " + late_cite]),
        ("duplicate-chain2-canonical-undisposed", [p1, link("c1", 1), p2, link("c2", 2), link("c3", 2),
                                                   dup("c1", "c2"), dup("c2", "c3")], [
            named("c1", 1) + "duplicate chain c1 -> c2 -> c3 ends at 'c3', which has no disposition",
            named("c2", 2) + "duplicate of 'c3', which has no disposition",
            "FINDING: finding 'c3' raised in pass 2 by reviewer-a has no disposition"]),
    ]
    return [(name, rows, 1, None, {"exact": exact}) for name, rows, exact in chains]


def _anchor_log_checks(tmp, clean, run, guarded, repo, c):
    """Anchor log cases: (name, (exit, messages), expected exit, expected reason text). A ledger case runs
    evaluate through run with the ledger and the given log (digests, or raw log bytes). clean is
    clean-two-passes: pass 1 (line 1), alpha (line 2), pass 2 (line 3), beta (line 4), alpha fixed (line 5),
    beta refuted (line 6). The default log (anchor-log-default-green, as run writes it) logs the boundary
    just before pass row 2 and the whole file. read_anchor_log's file and path refusals are direct calls."""
    def at(rows, count):
        # The boundary after the first count lines: the digest of a ledger holding those rows alone.
        return hashlib.sha256(_ledger_bytes(rows[:count])).hexdigest()

    def logged(rows, log):
        return run(rows, anchor_log=log if isinstance(log, bytes) else _anchor_log_bytes(log))

    def line(text):
        # One raw anchor log line, written by hand (json.dumps cannot write most malformed lines).
        return text.encode("utf-8") + b"\n"

    def read_direct(path, fail=False):
        # With fail, os.read is made to fail for this one call and is restored before any other code runs.
        saved_read = os.read

        def failing_read(_fd, _size):
            raise OSError(5, "injected read error")
        if fail:
            os.read = failing_read
        try:
            return 0, ["read_anchor_log returned {} bytes".format(len(read_anchor_log(path)))]
        except CannotEvaluate as exc:
            return 2, ["CANNOT EVALUATE: {}".format(exc)]
        except Exception as exc:  # noqa: BLE001 - any escape is the failure under test
            return -1, ["uncaught {}: {}".format(type(exc).__name__, exc)]
        finally:
            os.read = saved_read

    pass_1, alpha, pass_2, beta, alpha_fixed, beta_ok = clean
    first_close = at(clean, 2)
    # The record of pass 1 is rewritten under a new anchor: alpha's rows are gone and the chain is recomputed.
    # Without check_anchor_log this ledger passes (beta is refuted at head, the candidate), so the row is red.
    rewritten = [pass_1, pass_2, beta, beta_ok]
    # The same record of pass 1 continued by appends (green twin), and continued with alpha's disposition left
    # out, where the existing missing-disposition finding takes over.
    continued = [pass_1, alpha, pass_2, beta, beta_ok, alpha_fixed]
    dropped = [pass_1, alpha, pass_2, beta, beta_ok]
    final = at(clean, 6)
    mid_row = hashlib.sha256(_ledger_bytes(clean)[:10]).hexdigest()
    # The clean rows with alpha's disposition written in pass 1's round, and the same with a third pass over head
    # (the candidate) that raises nothing.
    early = [pass_1, alpha, alpha_fixed, pass_2, beta, beta_ok]
    three = early + [dict(pass_2, **{"pass": 3})]
    checks = [
        ("round-record-rewritten", logged(rewritten, [first_close, at(rewritten, 4)]), 2,
         "anchor log line 1: {} is not the digest of the ledger's first N lines".format(first_close)),
        ("round-record-continued", logged(continued, [first_close, at(continued, 6)]), 0, "PASS"),
        ("round-record-continued-dropped", logged(dropped, [first_close, at(dropped, 5)]), 1,
         "'alpha' raised in pass 1 by reviewer-a has no disposition"),
        ("anchor-log-default-green", logged(clean, [first_close, final]), 0, "PASS"),
        # Dispositions appended after the last round closed, with one more line logged: a count of one line
        # per pass row would refuse this log.
        ("anchor-log-late-dispositions-green", logged(clean, [first_close, at(clean, 4), final]), 0, "PASS"),
        ("anchor-log-repeated-line-green", logged(clean, [first_close, first_close, final, final]), 0, "PASS"),
        # The close of pass 1 logs its whole round: the line before pass row 2 (anchor-log-default-green). A
        # line logged at pass row 1 itself, before alpha (line 2) was written, leaves alpha unlogged, so a
        # later ledger without alpha would pass under it: it is no close (red; it passed while the close
        # could be logged anywhere from the pass row on).
        ("anchor-log-close-at-pass-row", logged(clean, [at(clean, 1), final]), 2, "pass 1 has no logged close"),
        ("anchor-log-round-unlogged", logged(clean, [final]), 2, "pass 1 has no logged close"),
        ("anchor-log-round-close-early", logged(clean, [at(clean, 0), final]), 2, "pass 1 has no logged close"),
        ("anchor-log-round-close-late", logged(clean, [at(clean, 3), final]), 2, "pass 1 has no logged close"),
        ("anchor-log-last-not-anchor", logged(clean, [first_close, at(clean, 5)]), 2,
         "anchor log's last line is not --anchor"),
        ("anchor-log-out-of-order", logged(clean, [final, first_close, final]), 2,
         "anchor log line 2 logs the ledger's first 2 line(s), fewer than line 1 logs (6): positions never decrease"),
        # A well-formed digest of a prefix that ends inside a row names no boundary.
        ("anchor-log-not-boundary", logged(clean, [first_close, mid_row, final]), 2,
         "anchor log line 2: {} is not the digest of the ledger's first N lines".format(mid_row)),
        # Pass 1's round holds alpha's disposition too (lines 1 to 3): a close logged after alpha (line 2) but before
        # its disposition leaves line 3 unlogged (red), and the close at line 3 covers the round (green twin).
        ("anchor-log-close-mid-round", logged(early, [at(early, 2), at(early, 6)]), 2, "pass 1 has no logged close"),
        ("anchor-log-close-mid-round-green", logged(early, [at(early, 3), at(early, 6)]), 0, "PASS"),
        # Three rounds (lines 1 to 3, 4 to 6, and pass row 3 at line 7): every round but the last needs its own
        # close, found in one walk over the ordered log. Pass 2's round closed before beta's disposition (line 6) is
        # no close (red); each round closed at its last row passes (green twin).
        ("anchor-log-three-rounds-green", logged(three, [at(three, 3), at(three, 6), at(three, 7)]), 0, "PASS"),
        ("anchor-log-three-rounds-second-mid", logged(three, [at(three, 3), at(three, 5), at(three, 7)]), 2,
         "pass 2 has no logged close"),
    ]
    # The format (version 1) is read by parse_anchor_log alone. Each case below logs pass 1's close on line 1
    # and the whole file on line 2, as anchor-log-default-green does, with one line malformed, so with that
    # refusal disabled the log is accepted (or another refusal speaks) and the case fails. Green twins:
    # anchor-log-default-green, and anchor-log-reordered-keys-green (the keys in the other order, with
    # spaces inside the object: the key order and the inner spacing are free).
    good_1, good_2 = _anchor_log_bytes([first_close]), _anchor_log_bytes([final])
    checks.extend([
        ("anchor-log-reordered-keys-green", logged(clean, line('{ "version" : 1 , "digest" : "' + first_close
                                                               + '" }') + good_2), 0, "PASS"),
        ("anchor-log-empty", logged(clean, b""), 2, "anchor log is empty"),
        ("anchor-log-no-final-lf", logged(clean, good_1 + good_2[:-1]), 2, "anchor log line 2 has no LF"),
        ("anchor-log-not-utf8", logged(clean, good_1 + good_2[:-2] + b"\xff\n"), 2,
         "anchor log line 2: not valid UTF-8"),
        ("anchor-log-crlf", logged(clean, good_1[:-1] + b"\r\n" + good_2), 2,
         "anchor log line 1: whitespace (a CR, space or tab) before or after the JSON object"),
        ("anchor-log-leading-space", logged(clean, good_1 + b" " + good_2), 2,
         "anchor log line 2: whitespace (a CR, space or tab) before or after the JSON object"),
        # Each other character and side of the whitespace refusal: JSON allows each of them around a value,
        # so only this refusal stops them.
        ("anchor-log-trailing-space", logged(clean, good_1 + good_2[:-1] + b" \n"), 2,
         "anchor log line 2: whitespace (a CR, space or tab) before or after the JSON object"),
        ("anchor-log-leading-tab", logged(clean, good_1 + b"\t" + good_2), 2,
         "anchor log line 2: whitespace (a CR, space or tab) before or after the JSON object"),
        ("anchor-log-trailing-tab", logged(clean, good_1 + good_2[:-1] + b"\t\n"), 2,
         "anchor log line 2: whitespace (a CR, space or tab) before or after the JSON object"),
        ("anchor-log-leading-cr", logged(clean, good_1 + b"\r" + good_2), 2,
         "anchor log line 2: whitespace (a CR, space or tab) before or after the JSON object"),
        ("anchor-log-blank-line", logged(clean, good_1 + b"\n" + good_2), 2, "anchor log line 2: malformed JSON"),
        ("anchor-log-not-json", logged(clean, good_1 + line(final)), 2, "anchor log line 2: malformed JSON"),
        # Without the duplicate-key refusal the last value would win, and both values are pass 1's close.
        ("anchor-log-duplicate-key", logged(clean, line('{"digest":"' + first_close + '","digest":"' + first_close
                                                        + '","version":1}') + good_2), 2,
         "anchor log line 1: malformed JSON: duplicate key 'digest'"),
        ("anchor-log-non-finite", logged(clean, good_1 + line('{"digest":"' + final + '","version":NaN}')), 2,
         "anchor log line 2: malformed JSON: non-finite number NaN"),
        ("anchor-log-deep-nesting", logged(clean, good_1 + line("[" * 200000)), 2,
         "anchor log line 2: malformed JSON"),
        ("anchor-log-not-object", logged(clean, good_1 + line('["' + final + '",1]')), 2,
         "anchor log line 2: not one JSON object"),
        ("anchor-log-missing-key", logged(clean, good_1 + line('{"version":1}')), 2,
         "anchor log line 2: the keys must be exactly digest and version, not 'version'"),
        ("anchor-log-extra-key", logged(clean, good_1 + line('{"digest":"' + final + '","note":"x","version":1}')), 2,
         "anchor log line 2: the keys must be exactly digest and version, not 'digest', 'note', 'version'"),
        ("anchor-log-version-bool", logged(clean, good_1 + line('{"digest":"' + final + '","version":true}')), 2,
         "anchor log line 2: version must be the integer 1"),
        ("anchor-log-version-float", logged(clean, good_1 + line('{"digest":"' + final + '","version":1.0}')), 2,
         "anchor log line 2: version must be the integer 1"),
        ("anchor-log-version-two", logged(clean, good_1 + line('{"digest":"' + final + '","version":2}')), 2,
         "anchor log line 2: version must be the integer 1"),
        ("anchor-log-digest-not-string", logged(clean, good_1 + line('{"digest":7,"version":1}')), 2,
         "anchor log line 2: digest must be a lowercase sha256 hex string"),
        ("anchor-log-digest-upper", logged(clean, good_1 + _anchor_log_bytes([final.upper()])), 2,
         "anchor log line 2: digest must be a lowercase sha256 hex string"),
    ])
    # The log path through evaluate: refused as the ledger path is (green twin: anchor-log-default-green, the
    # same ledger and log at an untracked path outside the work tree).
    raw = _ledger_bytes(clean)
    raw_anchor = hashlib.sha256(raw).hexdigest()
    ledger_file = Path(tmp) / "anchor-log-ledger.jsonl"
    ledger_file.write_bytes(raw)
    default_log = _default_anchor_log(raw)
    plain_log = Path(tmp) / "anchor-log-plain.jsonl"
    plain_log.write_bytes(default_log)

    def with_log(log_path, candidate=None, ledger=None):
        return guarded(str(ledger_file) if ledger is None else ledger, raw_anchor, candidate or c["head"], str(repo),
                       anchor_log=log_path)
    checks.append(("anchor-log-path-green", with_log(str(plain_log)), 0, "PASS"))
    # A tracked file (tracked.jsonl, as the fixture commits and indexes it) holding the log.
    tracked_log = repo / "tracked.jsonl"
    saved_tracked = tracked_log.read_bytes()
    tracked_log.write_bytes(default_log)
    try:
        checks.append(("anchor-log-tracked", with_log(str(tracked_log)), 2,
                       "anchor log {} is a tracked path".format(tracked_log)))
    finally:
        tracked_log.write_bytes(saved_tracked)
    # A log at a path the candidate commits while the index does not hold it (committed.jsonl at
    # ledger_head); the ledger reviews ledger_head and has no finding, so with the log path unasked it passes
    # (green twin: anchor-log-untracked-at-candidate, the same log at a path the candidate does not commit).
    cand_raw = _ledger_bytes([{"kind": "pass", "pass": 1, "reviewed_revision": c["ledger_head"],
                               "reviewers": [{"name": "reviewer-a", "delivery": "complete"}]}])
    cand_ledger = Path(tmp) / "anchor-log-cand.jsonl"
    cand_ledger.write_bytes(cand_raw)
    committed_log = repo / "committed.jsonl"
    untracked_log = repo / "untracked-anchor-log.jsonl"
    committed_log.write_bytes(_default_anchor_log(cand_raw))
    untracked_log.write_bytes(_default_anchor_log(cand_raw))
    try:
        for name, log_path, want, reason in (
                ("anchor-log-committed-at-candidate", committed_log, 2,
                 "anchor log {} is a path the candidate revision".format(committed_log)),
                ("anchor-log-untracked-at-candidate", untracked_log, 0, "PASS")):
            checks.append((name, guarded(str(cand_ledger), hashlib.sha256(cand_raw).hexdigest(), c["ledger_head"],
                                         str(repo), anchor_log=str(log_path)), want, reason))
    finally:
        committed_log.unlink()
        untracked_log.unlink()
    # A --anchor-log argument that is not text, or holds a NUL or a lone surrogate, is refused on entry by
    # check_arguments, before any git call or read (green twin: anchor-log-path-green).
    checks.append(("anchor-log-arg-not-text", with_log(None), 2, "--anchor-log must be text"))
    checks.append(("anchor-log-arg-nul", with_log(str(plain_log) + "\0"), 2, "--anchor-log holds a NUL character"))
    checks.append(("anchor-log-arg-surrogate", with_log(str(plain_log) + "\ud800"), 2,
                   "--anchor-log holds a lone surrogate"))
    # The file checks read_ledger makes, each naming the anchor log (green twin: anchor-log-read-green).
    log_file = Path(tmp) / "anchor.log"
    log_file.write_bytes(_anchor_log_bytes([first_close, final]))
    checks.append(("anchor-log-read-green", read_direct(str(log_file)), 0,
                   "read_anchor_log returned {} bytes".format(len(_anchor_log_bytes([first_close, final])))))
    checks.append(("anchor-log-absent", read_direct(str(Path(tmp) / "absent-anchor.log")), 2,
                   "anchor log unreadable: [Errno 2]"))
    symlink_log = Path(tmp) / "symlink-anchor.log"
    os.symlink(log_file, symlink_log)
    checks.append(("anchor-log-symlink", read_direct(str(symlink_log)), 2, "anchor log unreadable"))
    log_dir = Path(tmp) / "anchor-log-dir"
    log_dir.mkdir()
    checks.append(("anchor-log-directory", read_direct(str(log_dir)), 2, "anchor log is not a regular file"))
    linked_log = Path(tmp) / "linked-anchor.log"
    os.link(log_file, linked_log)
    try:
        checks.append(("anchor-log-hard-link", read_direct(str(linked_log)), 2, "anchor log has 2 hard links"))
    finally:
        linked_log.unlink()
    oversized_log = Path(tmp) / "oversized-anchor.log"
    with open(oversized_log, "wb") as handle:
        handle.truncate(MAX_LEDGER_BYTES + 1)
    checks.append(("anchor-log-oversized", read_direct(str(oversized_log)), 2, "anchor log exceeds"))
    checks.append(("anchor-log-read-error", read_direct(str(log_file), fail=True), 2,
                   "anchor log unreadable: [Errno 5] injected read error"))
    # The path itself, checked before anything is read: never a crash in os.open, and never a file reached
    # under other bytes (the name below holds byte 0xff, read as U+DCFF, and the file exists).
    odd_log = Path(tmp) / "anchor\udcff.log"
    odd_log.write_bytes(_anchor_log_bytes([first_close, final]))
    checks.append(("anchor-log-path-not-text", read_direct(None), 2, "anchor log path must be text"))
    checks.append(("anchor-log-nul", read_direct(str(log_file) + "\0"), 2, "anchor log path holds a NUL character"))
    checks.append(("anchor-log-surrogate", read_direct(str(log_file) + "\ud800"), 2,
                   "anchor log path holds a lone surrogate"))
    checks.append(("anchor-log-not-utf8-name", read_direct(str(odd_log)), 2, "anchor log path holds a lone surrogate"))
    return checks


class _CountingReads(list):
    """A list that counts its item reads (the self-test's measure of the round-end matching's work)."""
    reads = 0

    def __getitem__(self, key):
        self.reads += 1
        return super().__getitem__(key)


def self_test():
    import tempfile
    from _git_fixture_env import fixture_git_lifecycle
    failures, ran = [], 0

    def expect(name, got, want_code, want_text, forbid=None, exact=None):
        # forbid, when given, is text no message may hold (a finding printed ahead of a cannot-evaluate);
        # exact, when given, is the whole message list, in order (no message missing, added or repeated).
        code, messages = got
        joined = "\n".join(messages)
        if code != want_code or (want_text is not None and want_text not in joined) \
                or (forbid is not None and forbid in joined):
            failures.append("{}: want exit {} with {!r}{}, got exit {}: {}".format(
                name, want_code, want_text, "" if forbid is None else " and no {!r}".format(forbid), code,
                joined[:400]))
        elif exact is not None and list(messages) != list(exact):
            failures.append("{}: want exactly {!r}, got {!r}".format(name, list(exact), list(messages)))

    with fixture_git_lifecycle(), tempfile.TemporaryDirectory(prefix="aiqt-finding-dispositions-") as tmp:
        repo, c = _fixture(tmp)
        backlogs = {"listed": ("- LATER-A [ ] follow-up work\n- LATER-C [x] work already done\n"
                               "- LATER-P [ ] work only proposed :: proposed\n"),
                    "empty": "<!-- aei: empty backlog -->\n",
                    "broken": "| id | state |\n"}
        for key, body in backlogs.items():
            (Path(tmp) / (key + ".md")).write_text(body, encoding="utf-8")

        def guarded(*args, **kwargs):
            # An exception escaping evaluate is a crash (a traceback and exit 1 from the live entry), so the
            # case fails by name instead of stopping the self-test.
            try:
                return evaluate(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001 - any escape is the failure under test
                return -1, ["uncaught {}: {}".format(type(exc).__name__, exc)]

        def run(rows_or_raw, anchor=None, candidate=None, backlog=None, name="ledger.jsonl", anchor_log=None):
            # anchor_log, when given, is the anchor log's bytes; otherwise the default log of the ledger.
            raw = rows_or_raw if isinstance(rows_or_raw, bytes) else _ledger_bytes(rows_or_raw)
            path = Path(tmp) / name
            path.write_bytes(raw)
            log_path = Path(tmp) / "run-anchor-log.jsonl"
            log_path.write_bytes(_default_anchor_log(raw) if anchor_log is None else anchor_log)
            return guarded(str(path), anchor or hashlib.sha256(raw).hexdigest(), candidate or c["head"],
                           str(repo), str(Path(tmp) / (backlog + ".md")) if backlog else None,
                           anchor_log=str(log_path))

        cases = _cases(c)
        for name, rows, want, reason, opts in cases:
            ran += 1
            expect(name, run(rows, backlog=opts.get("backlog")), want, reason, opts.get("forbid"), opts.get("exact"))
        clean = next(rows for name, rows, *_rest in cases if name == "clean-two-passes")
        raw = _ledger_bytes(clean)
        # The default anchor log of raw, for every direct evaluate call below (outside the work tree).
        raw_log_file = Path(tmp) / "raw-anchor-log.jsonl"
        raw_log_file.write_bytes(_default_anchor_log(raw))
        raw_log = str(raw_log_file)
        lines = raw.split(b"\n")[:-1]
        # The chain: a reordered, a middle-removed and a tail-truncated ledger, each with the anchor of the
        # bytes as found (so only the chain can see the first two) and the tail cut with the recorded anchor.
        reordered = b"\n".join([lines[1], lines[0]] + lines[2:]) + b"\n"
        middle = b"\n".join(lines[:1] + lines[2:]) + b"\n"
        tail = b"\n".join(lines[:-1]) + b"\n"
        checks = [
            ("chain-reordered", run(reordered), 2, "prev_chain does not match"),
            ("chain-middle-removed", run(middle), 2, "prev_chain does not match"),
            ("chain-tail-truncated", run(tail, anchor=hashlib.sha256(raw).hexdigest()), 2,
             "does not match --anchor"),
            ("chain-intact-green", run(raw), 0, "PASS"),
            ("partial-last-line", run(raw[:-5]), 2, "has no LF"),
            ("emptied-ledger", run(b""), 2, "ledger is empty"),
            ("malformed-json", run(b"{not json}\n"), 2, "malformed JSON"),
            ("duplicate-json-key", run(b'{"kind":"pass","kind":"pass","prev_chain":"' + EMPTY_SHA256.encode()
                                       + b'"}\n'), 2, "duplicate key"),
            ("bad-anchor-shape", run(raw, anchor="xyz"), 2, "--anchor must be"),
            ("unresolvable-candidate", run(raw, candidate="0" * 40), 2, "does not resolve to a commit"),
            # A NUL or a lone surrogate in any path or revision argument is cannot-evaluate, checked once on
            # entry: never a crash, and never a pass with the argument ignored or read as other bytes (green
            # twin: chain-intact-green, the same ledger and arguments without the character).
            ("candidate-nul", run(raw, candidate="HEAD\0"), 2, "--candidate holds a NUL character"),
            ("candidate-surrogate", run(raw, candidate="HEAD\ud800"), 2, "--candidate holds a lone surrogate"),
        ]
        args_ledger = Path(tmp) / "args.jsonl"
        args_ledger.write_bytes(raw)
        # The ledger's own name holds byte 0xff, which is not UTF-8: Python reads it as the lone surrogate
        # U+DCFF, and the file exists, so only the entry check refuses it.
        odd_ledger = Path(tmp) / "args\udcff.jsonl"
        odd_ledger.write_bytes(raw)
        raw_anchor = hashlib.sha256(raw).hexdigest()
        for name, args in (("ledger-nul", (str(args_ledger) + "\0", str(repo), None)),
                           ("ledger-surrogate", (str(args_ledger) + "\ud800", str(repo), None)),
                           ("ledger-not-utf8-name", (str(odd_ledger), str(repo), None)),
                           ("repo-nul", (str(args_ledger), str(repo) + "\0", None)),
                           ("repo-surrogate", (str(args_ledger), str(repo) + "\ud800", None)),
                           # No deferred row: before the entry check, --backlog was never read and the run passed.
                           ("backlog-nul", (str(args_ledger), str(repo), str(Path(tmp) / "listed.md") + "\0")),
                           ("backlog-surrogate", (str(args_ledger), str(repo), str(Path(tmp) / "listed\ud800.md")))):
            flag = "--" + name.split("-")[0]
            reason = "{} holds a {}".format(flag, "NUL character" if name.endswith("nul") else "lone surrogate")
            checks.append((name, guarded(args[0], raw_anchor, c["head"], args[1], args[2], anchor_log=raw_log), 2,
                           reason))
        # A deferred row makes the enumerator read --backlog: a NUL there is cannot-evaluate, never a crash.
        deferred_rows = next(rows for name, rows, *_rest in cases if name == "deferred-row-present")
        checks.append(("backlog-nul-deferred", run(deferred_rows, backlog="listed\0"), 2,
                       "--backlog holds a NUL character"))
        # A row nested deep enough to overflow the stack in a repr, but not in the parser, is cannot-evaluate,
        # never a RecursionError (exit 1 from the live entry). Whether the parser or the depth bound refuses it
        # depends on the stack, so only the exit is pinned; nested-kind-at-bound and nested-kind-past-bound pin
        # the bound.
        first_row = lines[0] + b"\n"
        checks.append(("deep-kind-stack", run(_deep_row_bytes(b"", "kind", 50000, b"")), 2, None))
        checks.append(("deep-finding-id-stack", run(_deep_row_bytes(
            first_row, "finding_id", 50000, b',"kind":"disposition","state":"accepted"')), 2, None))
        tracked = repo / "tracked.jsonl"
        tracked.write_bytes(raw)
        checks.append(("tracked-ledger-path", evaluate(str(tracked), hashlib.sha256(raw).hexdigest(), c["head"],
                                                       str(repo), anchor_log=raw_log), 2, "is a tracked path"))
        # A tracked ledger whose name is pathspec magic is still refused: git reads the path literally (green
        # twin: tracked-ledger-path, a tracked ledger with a plain name).
        magic_ledger = repo / MAGIC_LEDGER
        magic_ledger.write_bytes(raw)
        checks.append(("tracked-ledger-pathspec-magic", guarded(str(magic_ledger), hashlib.sha256(raw).hexdigest(),
                                                                c["head"], str(repo), anchor_log=raw_log), 2,
                       "is a tracked path"))
        # A ledger at a path the candidate commits is refused although the --repo index does not hold that
        # path (green twin: ledger-untracked-at-candidate, the same bytes and candidate at a path the
        # candidate does not commit). The ledger reviews the candidate and has no finding, so it would pass.
        cand_raw = _ledger_bytes([{"kind": "pass", "pass": 1, "reviewed_revision": c["ledger_head"],
                                   "reviewers": [{"name": "reviewer-a", "delivery": "complete"}]}])
        cand_anchor = hashlib.sha256(cand_raw).hexdigest()
        cand_log_file = Path(tmp) / "cand-anchor-log.jsonl"
        cand_log_file.write_bytes(_default_anchor_log(cand_raw))
        cand_log = str(cand_log_file)
        committed_ledger = repo / "committed.jsonl"
        untracked_ledger = repo / "untracked.jsonl"
        committed_ledger.write_bytes(cand_raw)
        untracked_ledger.write_bytes(cand_raw)
        try:
            checks.append(("ledger-committed-at-candidate", guarded(str(committed_ledger), cand_anchor,
                                                                    c["ledger_head"], str(repo), anchor_log=cand_log),
                           2, "is a path the candidate revision"))
            checks.append(("ledger-untracked-at-candidate", guarded(str(untracked_ledger), cand_anchor,
                                                                    c["ledger_head"], str(repo), anchor_log=cand_log),
                           0, "PASS"))
            # A git error while listing the candidate's tree (here its root tree is missing) is
            # cannot-evaluate, never "not committed": read as not committed, this ledger would pass.
            _code, cand_tree = _git(repo, "rev-parse", "--verify", "--end-of-options", c["ledger_head"] + "^{tree}")
            cand_tree = cand_tree.decode("ascii").strip()
            cand_tree_file = repo / ".git" / "objects" / cand_tree[:2] / cand_tree[2:]
            saved_cand_tree = cand_tree_file.read_bytes()
            cand_tree_file.unlink()
            try:
                checks.append(("committed-path-git-error", guarded(str(untracked_ledger), cand_anchor,
                                                                   c["ledger_head"], str(repo), anchor_log=cand_log), 2,
                               "asking whether the candidate revision holds the ledger path"))
            finally:
                cand_tree_file.write_bytes(saved_cand_tree)
        finally:
            committed_ledger.unlink()
            untracked_ledger.unlink()
        checks.append(("unreadable-ledger", guarded(str(Path(tmp) / "absent.jsonl"), EMPTY_SHA256, c["head"],
                                                    str(repo), anchor_log=raw_log), 2, "ledger unreadable"))
        # A git error while asking whether the ledger path is tracked (an unreadable index) is
        # cannot-evaluate, never untracked: read as untracked, this tracked ledger would pass.
        index = repo / ".git" / "index"
        saved_index = index.read_bytes()
        index.write_bytes(b"not an index\n")
        try:
            checks.append(("tracked-path-git-error", evaluate(str(tracked), hashlib.sha256(raw).hexdigest(),
                                                              c["head"], str(repo), anchor_log=raw_log), 2,
                           "ls-files --error-unmatch exited"))
        finally:
            index.write_bytes(saved_index)
        # A directory is not a regular file (opening it succeeds; reading it would fail as unreadable).
        directory = Path(tmp) / "ledger-dir"
        directory.mkdir()
        checks.append(("non-regular-ledger", evaluate(str(directory), EMPTY_SHA256, c["head"], str(repo),
                                                      anchor_log=raw_log), 2, "is not a regular file"))
        # One byte over the bound, as a sparse file (no data blocks are written).
        oversized = Path(tmp) / "oversized.jsonl"
        with open(oversized, "wb") as handle:
            handle.truncate(MAX_LEDGER_BYTES + 1)
        checks.append(("oversized-ledger", evaluate(str(oversized), EMPTY_SHA256, c["head"], str(repo),
                                                    anchor_log=raw_log), 2, "ledger exceeds"))
        # Nesting deeper than the parser can follow is a malformed ledger, never an uncaught error.
        checks.append(("deep-nesting", run(b"[" * 200000 + b"\n"), 2, "malformed JSON"))
        checks.append(("non-utf8-ledger", run(b"\xff\n"), 2, "ledger is not valid UTF-8"))
        checks.append(("non-finite-number", run(b'{"kind":"pass","pass":NaN,"prev_chain":"' + EMPTY_SHA256.encode()
                                                + b'"}\n'), 2, "non-finite number"))
        checks.append(("row-not-object", run(b"[1]\n"), 2, "a row must be a JSON object"))
        checks.append(("row-missing-prev-chain", run(b'{"kind":"pass"}\n'), 2, "missing key 'prev_chain'"))
        # Each common key is checked on its own: a row with prev_chain but no kind is cannot-evaluate, never an
        # uncaught KeyError (green twin: chain-intact-green, whose rows carry both keys).
        checks.append(("row-missing-kind", run(b'{"prev_chain":"' + EMPTY_SHA256.encode() + b'"}\n'), 2,
                       "missing key 'kind'"))

        # A git error from the ancestry test (here an object id git does not hold) is cannot-evaluate,
        # never "not an ancestor".
        def ancestry_error():
            try:
                return 0, ["is_ancestor returned {}".format(is_ancestor(str(repo), "0" * 40, c["head"]))]
            except CannotEvaluate as exc:
                return 2, ["CANNOT EVALUATE: {}".format(exc)]
        checks.append(("ancestor-git-error", ancestry_error(), 2, "git merge-base --is-ancestor"))

        # A backlog path the enumerator cannot be given (a NUL, a lone surrogate) is cannot-evaluate in
        # backlog_items itself, never an uncaught ValueError. evaluate refuses such a path on entry
        # (backlog-nul-deferred), so only a direct call reaches this catch (green twin: deferred-row-present,
        # the enumerator reading listed.md).
        def backlog_direct(backlog):
            try:
                return 0, ["backlog_items returned {!r}".format(backlog_items(backlog))]
            except CannotEvaluate as exc:
                return 2, ["CANNOT EVALUATE: {}".format(exc)]
            except Exception as exc:  # noqa: BLE001 - any escape is the failure under test
                return -1, ["uncaught {}: {}".format(type(exc).__name__, exc)]
        checks.append(("backlog-items-nul", backlog_direct(str(Path(tmp) / "listed.md") + "\0"), 2,
                       "backlog enumerator could not run"))
        checks.append(("backlog-items-surrogate", backlog_direct(str(Path(tmp) / "listed\ud800.md")), 2,
                       "backlog enumerator could not run"))

        # An argument git cannot be given (a NUL, a lone surrogate outside U+DC80..U+DCFF) is
        # cannot-evaluate in _git itself, never an uncaught ValueError. evaluate gives git no such argument
        # (candidate-nul, candidate-surrogate, key-nul), so only a direct call reaches this catch (green
        # twin: git-arg-plain, the same call without the character).
        def git_direct(rev):
            try:
                return 0, ["_git returned {!r}".format(_git(repo, "rev-parse", "--verify", "--end-of-options", rev))]
            except CannotEvaluate as exc:
                return 2, ["CANNOT EVALUATE: {}".format(exc)]
            except Exception as exc:  # noqa: BLE001 - any escape is the failure under test
                return -1, ["uncaught {}: {}".format(type(exc).__name__, exc)]
        checks.append(("git-arg-plain", git_direct(c["head"]), 0, "_git returned (0, "))
        checks.append(("git-arg-nul", git_direct(c["head"] + "\0"), 2, "git could not run"))
        checks.append(("git-arg-surrogate", git_direct(c["head"] + "\ud800"), 2, "git could not run"))
        # A git that cannot start (PATH names only a directory holding no git) is cannot-evaluate in _git,
        # never an uncaught OSError (green twin: git-arg-plain).
        empty_bin = Path(tmp) / "empty-bin"
        empty_bin.mkdir()
        saved_path = os.environ.get("PATH")
        os.environ["PATH"] = str(empty_bin)
        try:
            checks.append(("git-not-found", git_direct(c["head"]), 2, "git could not run: [Errno 2]"))
        finally:
            if saved_path is None:
                os.environ.pop("PATH", None)
            else:
                os.environ["PATH"] = saved_path

        # A stand-in git (the only git on PATH) runs one direct call, with GIT_TIMEOUT shortened when timeout
        # is given; PATH and GIT_TIMEOUT are restored before any other code runs.
        def with_stand_in_git(name, source, call, timeout=None):
            bin_dir = Path(tmp) / ("stand-in-git-" + name)
            bin_dir.mkdir()
            script = bin_dir / "git"
            script.write_text("#!{} -I\n{}".format(sys.executable, source), encoding="utf-8")
            script.chmod(0o755)
            saved_path, saved_timeout = os.environ.get("PATH"), globals()["GIT_TIMEOUT"]
            os.environ["PATH"] = str(bin_dir)
            if timeout is not None:
                globals()["GIT_TIMEOUT"] = timeout
            try:
                return call()
            finally:
                globals()["GIT_TIMEOUT"] = saved_timeout
                if saved_path is None:
                    os.environ.pop("PATH", None)
                else:
                    os.environ["PATH"] = saved_path
        # A git that does not finish within GIT_TIMEOUT is cannot-evaluate in _git, never an uncaught
        # TimeoutExpired (green twin: git-arg-plain).
        checks.append(("git-timeout", with_stand_in_git("timeout", "import time\ntime.sleep(30)\n",
                                                        lambda: git_direct(c["head"]), timeout=0.5), 2,
                       "git could not run: Command"))

        # Enumerator output this check cannot read is cannot-evaluate, never an uncaught error or a backlog
        # holding non-text ids. The real enumerator always prints its own form, so a stand-in prints the
        # output (green twin: backlog-output-green, the stand-in printing a well-formed listing).
        def backlog_with(source, timeout=None):
            # GIT_TIMEOUT, when timeout is given, is shortened for this one direct call and then restored.
            fake = Path(tmp) / "stand-in-enumerator.py"
            fake.write_text(source, encoding="utf-8")
            saved_enumerator, saved_timeout = globals()["ENUMERATOR"], globals()["GIT_TIMEOUT"]
            globals()["ENUMERATOR"] = fake
            if timeout is not None:
                globals()["GIT_TIMEOUT"] = timeout
            try:
                return backlog_direct(str(Path(tmp) / "listed.md"))
            finally:
                globals()["ENUMERATOR"] = saved_enumerator
                globals()["GIT_TIMEOUT"] = saved_timeout

        def backlog_from(output):
            return backlog_with("import sys\nsys.stdout.write({!r})\n".format(output))
        checks.append(("backlog-output-green", backlog_from('{"items": [{"id": "LATER-A", "state": "open"}]}'), 0,
                       "backlog_items returned {'LATER-A': 'open'}"))
        checks.append(("backlog-output-not-json", backlog_from("not json\n"), 2,
                       "backlog enumerator output unreadable: Expecting value"))
        # One case for each exception class the output catch names: a missing key, and a value of the wrong type.
        checks.append(("backlog-output-no-items", backlog_from('{"listing": []}'), 2,
                       "backlog enumerator output unreadable: 'items'"))
        checks.append(("backlog-output-items-not-list", backlog_from('{"items": 7}'), 2,
                       "backlog enumerator output unreadable: 'int' object is not iterable"))
        checks.append(("backlog-output-not-string", backlog_from('{"items": [{"id": 7, "state": "open"}]}'), 2,
                       "backlog enumerator output unreadable: an item id or state is not a string"))
        checks.append(("backlog-output-state-not-string", backlog_from('{"items": [{"id": "LATER-A", "state": 7}]}'),
                       2, "backlog enumerator output unreadable: an item id or state is not a string"))
        # An enumerator that does not finish within GIT_TIMEOUT, or an interpreter that cannot start, is
        # cannot-evaluate, never an uncaught TimeoutExpired or OSError (green twin: backlog-output-green).
        checks.append(("backlog-enumerator-timeout", backlog_with("import time\ntime.sleep(30)\n", timeout=0.5), 2,
                       "backlog enumerator could not run: Command"))
        saved_executable = sys.executable
        sys.executable = str(Path(tmp) / "no-such-python")
        try:
            checks.append(("backlog-enumerator-not-found", backlog_direct(str(Path(tmp) / "listed.md")), 2,
                           "backlog enumerator could not run: [Errno 2]"))
        finally:
            sys.executable = saved_executable

        # A git error from the shallow query (here a --repo directory that does not exist) is cannot-evaluate,
        # never "not shallow". is_shallow runs only after merge-base answered "not an ancestor" in a working
        # repository, so only a direct call reaches it (green twin: shallow-query-green, the fixture repo).
        def shallow_direct(where):
            try:
                return 0, ["is_shallow returned {}".format(is_shallow(where))]
            except CannotEvaluate as exc:
                return 2, ["CANNOT EVALUATE: {}".format(exc)]
        checks.append(("shallow-query-green", shallow_direct(str(repo)), 0, "is_shallow returned False"))
        checks.append(("shallow-query-git-error", shallow_direct(str(Path(tmp) / "absent-repo")), 2,
                       "--is-shallow-repository exited"))
        # Each part of the check on its own, with a stand-in git: a non-zero exit with a well-formed answer, and
        # exit 0 with an answer that is neither true nor false.
        checks.append(("shallow-query-exit-only", with_stand_in_git(
            "exit-only", "import sys\nsys.stdout.write('true\\n')\nsys.exit(1)\n",
            lambda: shallow_direct(str(repo))), 2, "--is-shallow-repository exited 1"))
        checks.append(("shallow-query-answer-only", with_stand_in_git(
            "answer-only", "import sys\nsys.stdout.write('maybe\\n')\n",
            lambda: shallow_direct(str(repo))), 2, "--is-shallow-repository exited 0"))

        # A --repo that is not a work tree (here its .git directory) is cannot-evaluate: read as "outside the
        # work tree", neither ledger-path question would be asked (green twin: chain-intact-green, the same
        # ledger with the work tree as --repo).
        checks.append(("repo-not-work-tree", guarded(str(args_ledger), raw_anchor, c["head"], str(repo / ".git"),
                                                     anchor_log=raw_log), 2, "is not a git work tree"))

        # A ledger path that cannot be resolved (here a relative --ledger while the working directory has been
        # removed, so Path.resolve fails in os.getcwd) is cannot-evaluate, never an uncaught OSError (a
        # traceback and exit 1 from the live entry; green twin: ledger-relative-green, the same relative ledger
        # from a working directory that exists). The working directory is restored before any other code runs.
        def from_cwd(where, remove):
            saved_cwd = os.open(".", os.O_RDONLY)
            try:
                os.chdir(where)
                if remove:
                    os.rmdir(where)
                return guarded(args_ledger.name, raw_anchor, c["head"], str(repo), anchor_log=raw_log)
            finally:
                os.fchdir(saved_cwd)
                os.close(saved_cwd)
        checks.append(("ledger-relative-green", from_cwd(str(args_ledger.parent), False), 0, "PASS"))
        removed_cwd = Path(tmp) / "removed-cwd"
        removed_cwd.mkdir()
        checks.append(("ledger-unresolvable", from_cwd(str(removed_cwd), True), 2, "cannot be resolved"))

        # A ledger with no pass row is cannot-evaluate. No ledger reaches this check (an empty ledger is refused
        # on read, and a first row that is not a pass row names no earlier pass or finding), so only a direct
        # call does.
        def model_direct(rows):
            try:
                return 0, ["build_model returned {!r}".format(build_model(rows))]
            except CannotEvaluate as exc:
                return 2, ["CANNOT EVALUATE: {}".format(exc)]
        checks.append(("no-pass-row", model_direct([]), 2, "ledger has no pass row"))
        one_pass = {"kind": "pass", "pass": 1, "reviewed_revision": c["head"],
                    "reviewers": [{"name": "reviewer-a", "delivery": "complete"}], "prev_chain": EMPTY_SHA256}
        checks.append(("no-pass-row-green", model_direct([(1, one_pass)]), 0, "build_model returned"))

        # A read error after the ledger opened is cannot-evaluate, never an uncaught OSError. A regular file
        # read here does not fail, so os.read is made to fail for one direct call (it is restored before any
        # other code runs; subprocess also uses os.read, so evaluate is not called with it replaced; green twin:
        # chain-intact-green, the same bytes read without the injected error).
        def read_direct(path):
            saved_read = os.read

            def failing_read(_fd, _size):
                raise OSError(5, "injected read error")
            os.read = failing_read
            try:
                return 0, ["read_ledger returned {} bytes".format(len(read_ledger(path)))]
            except CannotEvaluate as exc:
                return 2, ["CANNOT EVALUATE: {}".format(exc)]
            except Exception as exc:  # noqa: BLE001 - any escape is the failure under test
                return -1, ["uncaught {}: {}".format(type(exc).__name__, exc)]
            finally:
                os.read = saved_read
        checks.append(("ledger-read-error", read_direct(str(args_ledger)), 2,
                       "ledger unreadable: [Errno 5] injected read error"))

        # A ledger path that is a symbolic link is refused, never read through (green twin: chain-intact-green,
        # the same bytes at a plain path).
        symlink_ledger = Path(tmp) / "symlink-ledger.jsonl"
        os.symlink(args_ledger, symlink_ledger)
        checks.append(("ledger-symlink", guarded(str(symlink_ledger), raw_anchor, c["head"], str(repo),
                                                 anchor_log=raw_log), 2, "ledger unreadable"))

        # A path or revision argument that is not text is cannot-evaluate, never a TypeError. The command line
        # gives only text, so only a direct call reaches this check (green twin: chain-intact-green).
        checks.append(("ledger-not-text", guarded(None, raw_anchor, c["head"], str(repo), anchor_log=raw_log), 2,
                       "--ledger must be text"))
        checks.append(("candidate-not-text", guarded(str(args_ledger), raw_anchor, None, str(repo), anchor_log=raw_log),
                       2, "--candidate must be text"))
        checks.append(("repo-not-text", guarded(str(args_ledger), raw_anchor, c["head"], None, anchor_log=raw_log), 2,
                       "--repo must be text"))
        checks.append(("backlog-not-text", guarded(str(args_ledger), raw_anchor, c["head"], str(repo), 7,
                                                   anchor_log=raw_log), 2, "--backlog must be text"))

        # Any argument list but the documented one is refused (exit 2 from main): an unknown flag, a repeated
        # flag, or a missing required flag (green twin: args-green, the four required flags).
        def args_direct(argv):
            opts = parse_args(argv)
            if opts is None:
                return 2, ["usage refused {!r}".format(argv)]
            return 0, ["parse_args returned {!r}".format(sorted(opts))]
        required = ["--ledger", "l", "--anchor", "a", "--candidate", "c", "--anchor-log", "g"]
        checks.append(("args-green", args_direct(required), 0,
                       "parse_args returned ['--anchor', '--anchor-log', '--candidate', '--ledger']"))
        checks.append(("args-unknown-flag", args_direct(required + ["--bogus", "x"]), 2, "usage refused"))
        checks.append(("args-repeated-flag", args_direct(required + ["--ledger", "m"]), 2, "usage refused"))
        # Each required flag left out alone is refused: --ledger (args-missing-required), --anchor, --candidate
        # and --anchor-log.
        checks.append(("args-missing-required", args_direct(required[2:]), 2, "usage refused"))
        checks.append(("args-missing-anchor", args_direct(required[:2] + required[4:]), 2, "usage refused"))
        checks.append(("args-missing-candidate", args_direct(required[:4] + required[6:]), 2, "usage refused"))
        checks.append(("args-missing-anchor-log", args_direct(required[:6]), 2, "usage refused"))
        # A graft that makes side read as head's parent must not make side's commit an ancestor of the
        # candidate (green twin of the ancestry check: fixed-not-ancestor, the same ledger with no graft).
        not_ancestor = next(rows for name, rows, *_rest in cases if name == "fixed-not-ancestor")
        grafts = repo / ".git" / "info" / "grafts"
        grafts.parent.mkdir(exist_ok=True)
        grafts.write_text("{} {}\n".format(c["head"], c["side"]), encoding="ascii")
        try:
            checks.append(("fixed-through-grafts", run(not_ancestor), 2,
                           "is not an ancestor of the candidate revision"))
        finally:
            grafts.unlink()
        # A git error while reading cited evidence (here its blob is missing from the object store) is
        # cannot-evaluate, never a mismatched excerpt (green twin: refuted-minor-green).
        refuted_minor = next(rows for name, rows, *_rest in cases if name == "refuted-minor-green")
        _code, blob_id = _git(repo, "rev-parse", "--verify", "--end-of-options", c["base"] + ":a.txt")
        blob_id = blob_id.decode("ascii").strip()
        blob_file = repo / ".git" / "objects" / blob_id[:2] / blob_id[2:]
        saved_blob = blob_file.read_bytes()
        blob_file.unlink()
        # The same git error under a refutation that is a finding anyway (a major finding refuted, or evidence
        # cited at a later revision) is still cannot-evaluate: the excerpt is read before any finding. beta is
        # accepted here, so only alpha's evidence reads the missing blob.
        beta_accepted = {"kind": "disposition", "finding_id": "beta", "state": "accepted", "maintainer": "m",
                         "rationale": "r"}
        refuted_major = next(rows for name, rows, *_rest in cases if name == "refuted-major")[:-1] + [beta_accepted]
        refuted_later = next(rows for name, rows, *_rest in cases
                             if name == "refuted-later-revision")[:-1] + [beta_accepted]
        # A duplicate chain judged before its canonical refutation collects a finding (the refutation cites
        # head, not base) before the canonical excerpt is read: that finding is never printed with the
        # cannot-evaluate reason.
        dup_refuted = next(rows for name, rows, *_rest in cases if name == "duplicate-earlier-into-later-refuted")
        try:
            checks.append(("evidence-blob-unreadable", run(refuted_minor), 2, "git cat-file exited"))
            checks.append(("evidence-blob-unreadable-major", run(refuted_major), 2, "git cat-file exited", "FINDING"))
            checks.append(("evidence-blob-unreadable-later-revision", run(refuted_later), 2, "git cat-file exited",
                           "FINDING"))
            checks.append(("duplicate-into-refuted-blob-unreadable", run(dup_refuted), 2, "git cat-file exited",
                           "FINDING"))
        finally:
            blob_file.write_bytes(saved_blob)
        # A git error while listing the cited tree (here base's root tree is missing) is cannot-evaluate,
        # never a mismatched excerpt (green twin: refuted-minor-green).
        _code, tree_id = _git(repo, "rev-parse", "--verify", "--end-of-options", c["base"] + "^{tree}")
        tree_id = tree_id.decode("ascii").strip()
        tree_file = repo / ".git" / "objects" / tree_id[:2] / tree_id[2:]
        saved_tree = tree_file.read_bytes()
        tree_file.unlink()
        try:
            checks.append(("evidence-tree-unreadable", run(refuted_minor), 2, "git ls-tree exited"))
        finally:
            tree_file.write_bytes(saved_tree)
        # A shallow clone cut at the fix hides that the fix comes after the finding: "not an ancestor" from a
        # shallow repo is cannot-evaluate, never a finding (green twin: chain-intact-green, the same ledger in
        # the full repo).
        shallow = repo / ".git" / "shallow"
        shallow.write_text(c["fix"] + "\n", encoding="ascii")
        try:
            checks.append(("fixed-in-shallow-clone", run(raw), 2, "is a shallow clone"))
        finally:
            shallow.unlink()
        # A hard link outside the work tree to the tracked ledger is refused, not judged as untracked (green
        # twin: chain-intact-green, the same bytes at an untracked one-link path).
        outside_link = Path(tmp) / "outside-link.jsonl"
        os.link(tracked, outside_link)
        try:
            checks.append(("ledger-hard-link", evaluate(str(outside_link), hashlib.sha256(raw).hexdigest(), c["head"],
                                                        str(repo), anchor_log=raw_log), 2, "ledger has 2 hard links"))
        finally:
            outside_link.unlink()
        # A work tree whose directory name ends with a space still refuses its tracked ledger (green twin:
        # tracked-ledger-path, the same work tree under its plain name).
        spaced = repo.with_name(repo.name + " ")
        repo.rename(spaced)
        try:
            checks.append(("tracked-ledger-spaced-toplevel", evaluate(str(spaced / "tracked.jsonl"),
                                                                      hashlib.sha256(raw).hexdigest(), c["head"],
                                                                      str(spaced), anchor_log=raw_log), 2,
                           "is a tracked path"))
        finally:
            spaced.rename(repo)
        checks.extend(_anchor_log_checks(tmp, clean, run, guarded, repo, c))
        for name, got, want, reason, *forbid in checks:
            ran += 1
            expect(name, got, want, reason, *forbid)
        # The live entry maps the verdict to the process exit (a finding run and a clean run), and refuses a
        # run without --anchor-log (live-entry-no-anchor-log: the clean run's arguments less that flag).
        ledger = Path(tmp) / "live.jsonl"
        live_log = Path(tmp) / "live-anchor-log.jsonl"
        dropped = next(rows for name, rows, *_rest in cases if name == "dropped-between-passes")
        for name, want, body, with_log in (("live-entry-finding", 1, _ledger_bytes(dropped), True),
                                           ("live-entry-clean", 0, raw, True),
                                           ("live-entry-no-anchor-log", 2, raw, False)):
            ran += 1
            ledger.write_bytes(body)
            live_log.write_bytes(_default_anchor_log(body))
            log_args = ["--anchor-log", str(live_log)] if with_log else []
            proc = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--ledger", str(ledger),
                                   "--anchor", hashlib.sha256(body).hexdigest(), "--candidate", c["head"],
                                   "--repo", str(repo)] + log_args, capture_output=True, timeout=GIT_TIMEOUT,
                                  check=False)
            if proc.returncode != want:
                failures.append("{}: want exit {}, got {}: {}".format(
                    name, want, proc.returncode, proc.stderr.decode("utf-8", "replace")[:400]))
        ran += 1
        proc = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--ledger"],
                              capture_output=True, timeout=GIT_TIMEOUT, check=False)
        if proc.returncode != 2:
            failures.append("usage: an incomplete argument list must exit 2, got {}".format(proc.returncode))
    # anchor-log-matching-linear: the round-end matching reads the positions at most len(positions) +
    # 2 * len(ends) times (a walk that restarts the index for each end reads about the sum of the ends,
    # here about 50 times more), and still finds every end and the first unlogged one.
    ran += 1
    for ends, want in ((list(range(20, 2001, 20)), None), (list(range(20, 2001, 20)) + [2003], 100)):
        positions = _CountingReads(range(2001))
        got = _first_unclosed_round(positions, ends)
        if got != want or positions.reads > len(positions) + 2 * len(ends):
            failures.append("anchor-log-matching-linear: want {} within {} reads, got {} after {} reads".format(
                want, len(positions) + 2 * len(ends), got, positions.reads))
    if failures:
        for line in failures:
            print("SELF-TEST FAIL: " + line, file=sys.stderr)
        return 1
    print("self-test OK ({} cases)".format(ran))
    return 0


if __name__ == "__main__":
    sys.exit(main())
