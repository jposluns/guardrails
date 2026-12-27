#!/usr/bin/env python3
"""Migration engine for the OPT-IN adopter path (VER-CORE 9.1 to 9.3, Section 12 step 6). Stdlib only.

  migrate.py plan     --root DIR                          crosswalk connected components (units, 9.1)
  migrate.py cutover  --root DIR --staged DIR --unit ID   journaled transactional apply (9.2, 9.3)
  migrate.py recover  --root DIR                          reconcile an open journal (idempotent, 9.3)
  migrate.py status   --root DIR                          report journal / transaction state
  migrate.py --self-test                                  the MANDATORY crash-injection gate (9.3)

Exit convention: 0 clean/NA, 1 finding, 2 malformed input, a read error, or a refused precondition. An
interpreter older than Python 3.14 that can start this file is refused at exit 2 before anything runs. One
that cannot start it fails with Python's own error first, and that exit is Python's: 1 for a compile
failure, which reads as a finding, or 2 for an interpreter predating -I when run with it.

The engine consumes two interfaces owed by the adopter-experience spec and refuses without their evidence
(fail-closed, never a silent proceed): QUIESCENCE of the effective tree (a `quiescence.ok` marker the
adopter-experience hook drops in the staged unit) and the OFF-PATH placement of the staged unit (asserted
here: the staged tree must resolve outside the adopter root, so a cutover can never stage into a location
that auto-loads). It also fails closed before the lock on a platform without the race-free containment
primitive (3.6b). The 9.3 crash-safety model, the seven normative steps, and the recovery election live
in opf/tools/_journal.py; this CLI wires the staged-unit contract, the lock reconcile, and the self-test.

Staged-unit contract (the off-path tree a verified, green step-2/3 build produced, 9.2):
  <staged>/quiescence.ok        the adopter-experience quiescence evidence (its presence is required)
  <staged>/plan.json            {"ops": [ ... ]} in DEPENDENCY ORDER (parents-before-children creates,
                                children-before-parents removes); each op is {"op", "path"[, "mode"]}
                                with op one of write|create|remove|mkdir|rmdir
  <staged>/payload/<path>       the exact new bytes for every write and create op
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: migrate.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import hashlib
import json
import os
import stat
import subprocess
import time
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError as exc:  # not a version problem: every Python 3.14 ships tomllib
    if exc.name != "tomllib":
        raise  # a dependency missing while tomllib loads keeps its own diagnostic
    import os
    try:
        sys.stderr.write(
            "error: migrate.py cannot import tomllib, part of the Python standard library; "
            "this installation is incomplete. Nothing was run (cannot evaluate).\n")
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "opf" / "tools"))  # _journal relocated to opf/tools (OPF-SELF-CONTAIN)
import _journal  # noqa: E402

JOURNAL_REL = ".aiqt/migration/journal"
CROSSWALK_REL = ".aiqt/migration/crosswalk.toml"


class RefuseError(Exception):
    """A refused precondition (missing quiescence evidence, an on-path staged tree, a bad staged plan):
    fail-closed, exit 2."""


# --- units: connected components of the crosswalk graph (9.1) ------------------------------------------

def components(crosswalk):
    """9.1: a UNIT is a connected component of the crosswalk graph over predecessor-successor edges, so a
    fold (many predecessors, one successor) or a split (one predecessor, many successors) moves as ONE
    unit. Union-find over the mapping rows; returns {root-key: [mapping-row, ...]} deterministically."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        root = x
        while parent[root] != root:
            root = parent[root]
        while parent[x] != root:
            parent[x], x = root, parent[x]
        return root

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    for m in crosswalk.get("mapping", []):
        union("p:" + m["predecessor-clause-id"], "s:" + m["successor-clause-id"])
    groups = {}
    for m in crosswalk.get("mapping", []):
        groups.setdefault(find("p:" + m["predecessor-clause-id"]), []).append(m)
    return groups


def _component_membership(rows):
    """The mapped predecessor and successor clause-id sets of one component (9.1), sorted and unique, as
    recorded in the cutover INTENT header and gated by check_crosswalk's whole-component-coverage leg."""
    return {"predecessors": sorted({m["predecessor-clause-id"] for m in rows}),
            "successors": sorted({m["successor-clause-id"] for m in rows})}


def load_crosswalk(root):
    path = root / CROSSWALK_REL
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh)
    except FileNotFoundError:
        raise RefuseError("no crosswalk at {} (nothing to plan)".format(CROSSWALK_REL))
    # RecursionError too: tomllib raises it (a RuntimeError, not a ValueError) on a deeply nested
    # array or inline table (F-TOML-BARE-VALUEERROR-CLASS).
    except (OSError, ValueError, RecursionError, MemoryError, tomllib.TOMLDecodeError) as exc:
        raise RefuseError("cannot read {} ({})".format(CROSSWALK_REL, exc))


# --- staged-unit contract -----------------------------------------------------------------------------

def _read_staged_plan(staged):
    """Parse and validate <staged>/plan.json into an ordered op list; compute each op's poststate from
    the staged payload (content digest for write/create) so the INTENT records the intended result."""
    plan_path = staged / "plan.json"
    try:
        raw = plan_path.read_bytes()
    except OSError as exc:
        raise RefuseError("cannot read staged plan {} ({})".format(plan_path, exc))
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise RefuseError("staged plan.json is not valid JSON ({})".format(exc))
    if not isinstance(doc, dict) or not isinstance(doc.get("ops"), list) or not doc["ops"]:
        raise RefuseError("staged plan.json must carry a non-empty 'ops' array")
    ops = []
    for i, raw_op in enumerate(doc["ops"]):
        where = "plan.json ops[{}]".format(i)
        if not isinstance(raw_op, dict):
            raise RefuseError("{}: not an object".format(where))
        kind = raw_op.get("op")
        path = raw_op.get("path")
        if kind not in _journal.OP_KINDS:
            raise RefuseError("{}: op must be one of {}".format(where, "/".join(_journal.OP_KINDS)))
        if not isinstance(path, str) or not path:
            raise RefuseError("{}: path must be a non-empty string".format(where))
        op = {"op": kind, "path": path}
        if kind in ("write", "create"):
            payload = _read_payload(staged, path, where)
            op["poststate"] = {"kind": "file", "content-sha256": hashlib.sha256(payload).hexdigest()}
            if kind == "create":
                op["poststate"]["mode"] = _mode_of(raw_op, 0o644)
        elif kind == "mkdir":
            op["poststate"] = {"kind": "dir", "mode": _mode_of(raw_op, 0o755)}
        else:                                             # remove, rmdir
            op["poststate"] = {"kind": "absent"}
        ops.append(op)
    return ops


def _mode_of(raw_op, default):
    mode = raw_op.get("mode", default)
    # bool subclasses int: a JSON true or false is refused, never taken as mode 0o1 or 0o0
    if not isinstance(mode, int) or isinstance(mode, bool) or not 0 <= mode <= 0o7777:
        raise RefuseError("op mode must be an octal int in [0, 0o7777]")
    return mode


def _read_payload(staged, relpath, where):
    _journal._check_rel(relpath)                          # reject traversal in a staged payload path
    try:
        return (staged / "payload" / relpath).read_bytes()
    except OSError as exc:
        raise RefuseError("{}: missing staged payload for {!r} ({})".format(where, relpath, exc))


def _staged_reader(staged):
    def reader(op):
        return (staged / "payload" / op["path"]).read_bytes()
    return reader


def _assert_off_path(root, staged):
    """9.2: the staged unit must resolve OUTSIDE the adopter root, so a cutover can never promote from a
    location the tree auto-loads. Fail-closed on an on-path or equal staged tree."""
    r = root.resolve()
    s = staged.resolve()
    if s == r or r in s.parents:
        raise RefuseError("staged tree {} is inside the adopter root {} (must be off-path, 9.2)"
                          .format(s, r))


def _require_quiescence(staged):
    if not (staged / "quiescence.ok").is_file():
        raise RefuseError("staged unit carries no quiescence evidence (quiescence.ok); the engine "
                          "refuses a cutover outside proven quiescence (adopter-experience hook)")


# --- subcommands --------------------------------------------------------------------------------------

def _open_root_fd(root):
    # O_NOFOLLOW binds the adopter root itself against a final-component symlink swap (codex crash-safety
    # hardening): a root whose final component is a symlink is refused rather than followed off-tree.
    return os.open(str(root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)


def _open_root_or_none(root):
    """Open the adopter root fd with O_NOFOLLOW; return (fd, None) on success or (None, message) so a
    symlinked or unreadable --root is REFUSED at the CLI (exit 2) rather than crashing with a traceback
    (fix #8: main keeps an unresolved abspath root, so O_NOFOLLOW here is the leg that actually refuses a
    symlinked final root component)."""
    try:
        return _open_root_fd(root), None
    except OSError as exc:
        return None, ("cannot open --root {} ({}); a symlinked or unreadable root is refused "
                      "(O_NOFOLLOW, 3.6b); fail-closed".format(root, exc))


def _validated_completed_cutover(jr_fd, txn_dir, frames=None):
    """Fix #3 (C2 in all consumers): classify a transaction through the SINGLE validated terminal state
    machine and return its INTENT object ONLY when it is a genuinely COMPLETE cutover eligible for
    coverage-gating (and, in Step 7, reverse-replay): the frame sequence is exactly [INTENT, COMPLETE]
    (via classify_state, which runs _validate_terminal_agreement, so a mismatched-txn or invalid sequence
    is rejected) AND the INTENT header names kind == "cutover". Returns the INTENT dict for such a
    transaction, or None when it is not a completed cutover (a rolled-back, still-open, un-adopt, or other
    non-cutover terminal journal). JournalError (fail-closed) on a corrupt or invalid-sequence journal.
    Used by check_crosswalk's whole-component coverage gate; it exposes no un-adopt CLI (that is Step 7).
    frames: the frames of a log that the caller has read (_journal.read_frames). When given, they are
    judged and nothing is read here."""
    if frames is not None:
        _journal._validate_terminal_agreement(frames)     # the C2 validator; raises on an invalid sequence
    else:
        if _journal.classify_state(jr_fd, txn_dir) != "complete":  # runs the C2 validator; raises on an invalid sequence
            return None
        frames, _torn, _ = _journal.read_frames(jr_fd, txn_dir)
    if [t for t, _ in frames] != [_journal.F_INTENT, _journal.F_COMPLETE]:
        return None
    intent = _journal._first(frames, _journal.F_INTENT)
    header = (intent or {}).get("header", {})
    if not isinstance(header, dict) or header.get("kind") != "cutover":
        return None
    return intent


def _claim_recover_lock(journal_root, jr_fd, root_fd):
    """Atomically claim the journal lock for recovery (fix #3, hardened for C1 and E4). Returns 'acquired'
    when this process now owns the lock (the lock was absent, or a confirmed-dead stale lock was reconciled
    and broken), or 'possibly-live' when a lock whose owner may still be alive holds it (never seized, the
    concurrency-lease rule). The confirmed-dead case is SERIALIZED under a kernel arbitration lock
    (reconcile_and_claim_stale, C1+E4): it re-reads the CURRENT owner, and per spec 1262 breaks the stale
    lock ONLY after reconciling every journal to a terminal state while RETAINING the stale lease, never
    unlinking a lock a concurrent recoverer already re-acquired live. Fail-closed (JournalError) on an
    unreadable lock, a lost O_EXCL race, or a journal that does not reconcile to terminal."""
    owner = _journal.read_lock_owner(journal_root)
    if owner is None:
        _journal.acquire_lock(journal_root, session_id="recover")
        return "acquired"
    if not _journal.owner_confirmed_dead(owner):
        return "possibly-live"
    # Confirmed dead: reconcile-then-break under the kernel arbitration lock (E4, spec 1262): the stale
    # lease is the recovery claim, retained until every journal validates terminal, and only then broken.
    return _journal.reconcile_and_claim_stale(journal_root, jr_fd, root_fd, session_id="recover")


def do_plan(root):
    cw = load_crosswalk(root)
    groups = components(cw)
    print("units (connected components of the crosswalk graph): {}".format(len(groups)))
    for key in sorted(groups):
        preds = sorted({m["predecessor-clause-id"] for m in groups[key]})
        succs = sorted({m["successor-clause-id"] for m in groups[key]})
        print("  unit {}: predecessors={} successors={}".format(key, preds, succs))
    return 0


def do_cutover(root, staged, unit):
    try:
        _journal.require_containment()
    except _journal.JournalError as exc:
        print("error: {}".format(exc), file=sys.stderr)
        return 2
    # E3 (spec 1291/1300 posture): open and VALIDATE --root FIRST (unresolved abspath, O_NOFOLLOW), before
    # ANY root-relative read, write, or lock, so a symlinked root is refused (exit 2) with no crosswalk read,
    # no journal dir created, and no lock left behind.
    root_fd, err = _open_root_or_none(root)                # fix #8 / E3: refuse a symlinked root at the CLI
    if err:
        print("error: {}".format(err), file=sys.stderr)
        return 2
    jr_fd = None
    try:
        try:
            _assert_off_path(root, staged)
            _require_quiescence(staged)
            ops = _read_staged_plan(staged)
            # C7: bind the cutover to a REAL connected component of the crosswalk (9.1). Reject an unknown
            # --unit BEFORE locking (exit 2), and record the component's mapped predecessor/successor
            # clause-id set in the INTENT header so check_crosswalk can gate whole-component coverage.
            cw = load_crosswalk(root)
            groups = components(cw)
            if unit not in groups:
                raise RefuseError("unknown --unit {!r}: not a connected component of the crosswalk; run "
                                  "`plan` to list units (9.1)".format(unit))
            member = _component_membership(groups[unit])
        except RefuseError as exc:
            print("error: {}; fail-closed".format(exc), file=sys.stderr)
            return 2
        journal_root = root / JOURNAL_REL
        try:
            # J1: create the journal hierarchy durably (fsync each newly-created parent) BEFORE any INTENT
            # or apply, so a crash cannot keep an applied tree mutation while losing the journal subtree
            # (which recovery would then miss, falsely reporting nothing to recover).
            _journal.ensure_journal_dirs(root_fd, JOURNAL_REL)
            # F1: reach the journal root ONCE by a contained no-follow walk from the trusted root fd, and
            # thread that stable handle to run_transaction so every framed record is written beneath it,
            # never through a re-resolved txn-dir absolute path an ancestor symlink could redirect.
            jr_fd = _journal.open_journal_root_fd(root_fd, JOURNAL_REL)
        except (_journal.JournalError, OSError) as exc:
            print("error: {}; fail-closed".format(exc), file=sys.stderr)
            return 2
        txn_id = "{}.{}.{}".format(_slug(unit), os.getpid(), time.time_ns())
        try:
            _journal.acquire_lock(journal_root, session_id="cutover")
        except _journal.JournalError as exc:
            print("error: {}; fail-closed".format(exc), file=sys.stderr)
            return 2
        header = {"unit": unit, "kind": "cutover",
                  "component-predecessors": member["predecessors"],
                  "component-successors": member["successors"]}
        txn_dir = journal_root / txn_id
        try:
            _journal.run_transaction(root_fd, jr_fd, journal_root, txn_id, header, ops,
                                     _staged_reader(staged), session_id="cutover")
        except _journal.JournalError as exc:
            return _settle_failed_transaction(journal_root, jr_fd, txn_dir, exc, "cutover")
        _journal.release_lock(journal_root)
    finally:
        try:
            if jr_fd is not None:
                _journal._close_fd_yielding(jr_fd)
        finally:
            _journal._close_fd_yielding(root_fd)
    print("cutover complete: unit {} txn {}".format(unit, txn_id))
    return 0


def _settle_failed_transaction(journal_root, jr_fd, txn_dir, exc, what):
    """A JournalError escaped run_transaction. Classify the VALIDATED journal state via the C2 state
    machine (classify_state), never a bare is_terminal that reads True on a NO-INTENT journal and so
    falsely reports a pre-INTENT failure as 'rolled back' (C4). Three cases:
      (a) 'nothing-opened' (pre-INTENT / capture-phase failure, nothing applied): release the lock and
          report 'aborted before opening (no change applied)', NOT rolled back, exit 2;
      (b) 'rolled-back' ([INTENT,RIP,RC] terminal rollback, tree back at its prestate): release the lock
          and report the clean rollback, exit 2;
      (c) otherwise ('open': the rollback itself failed, or an unreadable/invalid journal): RETAIN the
          lock, leave the transaction open for a later `recover`, claim no rollback, exit 2."""
    try:
        state = _journal.classify_state(jr_fd, txn_dir)
    except _journal.JournalError:
        state = "open"                                    # unreadable/invalid journal: fail-closed, retain lock
    if state == "nothing-opened":
        _journal.release_lock(journal_root)
        print("error: {} aborted before opening (no change applied) ({}); fail-closed".format(what, exc),
              file=sys.stderr)
    elif state == "rolled-back":
        _journal.release_lock(journal_root)
        print("error: {} aborted and rolled back ({}); fail-closed".format(what, exc), file=sys.stderr)
    else:
        print("error: {} FAILED and the rollback did not complete ({}); the transaction is left open "
              "under the retained lock for `recover`; fail-closed".format(what, exc), file=sys.stderr)
    return 2


def do_recover(root):
    try:
        _journal.require_containment()
    except _journal.JournalError as exc:
        print("error: {}".format(exc), file=sys.stderr)
        return 2
    # E3: open and VALIDATE --root FIRST (O_NOFOLLOW), before ANY root-relative read or lock, so a symlinked
    # root is refused (exit 2) before the journal is inspected or any lock is claimed.
    root_fd, err = _open_root_or_none(root)                # fix #8 / E3: refuse a symlinked root at the CLI
    if err:
        print("error: {}".format(err), file=sys.stderr)
        return 2
    jr_fd = None
    try:
        journal_root = root / JOURNAL_REL
        # F-R17-C1: classify the journal path no-follow. Only a CONFIRMED-absent journal is exit-0
        # "nothing to recover"; a regular file or a symlink (dangling or not) at the journal path is
        # MALFORMED and fails closed (exit 2), never silently followed or read as absent.
        journal_state = _classify_journal(root_fd)
        if journal_state == "absent":
            print("recover: no journal at {} (nothing to recover)".format(JOURNAL_REL))
            return 0
        if journal_state == "malformed":
            print("error: journal path {} is present but is not a directory (a regular file or a symlink is "
                  "refused, not followed); fail-closed".format(JOURNAL_REL), file=sys.stderr)
            return 2
        # F1: reach the journal root ONCE by a contained no-follow walk from the trusted root fd, and
        # thread that stable handle to the lock reconcile and every recover() so each txn journal is read
        # and its terminal frames written beneath it, never through a re-resolved txn-dir absolute path.
        try:
            jr_fd = _journal.open_journal_root_fd(root_fd, JOURNAL_REL)
        except (_journal.JournalError, OSError) as exc:
            print("error: {}; fail-closed".format(exc), file=sys.stderr)
            return 2
        # Atomically CLAIM the lock before touching any transaction (fix #3): acquire an absent lock, or
        # (E4) reconcile-then-break a confirmed-dead stale lock under the arbitration lock; a possibly-live
        # owner is NEVER seized. Only the lock THIS recover owns is released, after every txn is terminal.
        try:
            claim = _claim_recover_lock(journal_root, jr_fd, root_fd)
        except _journal.JournalError as exc:
            print("error: {}; fail-closed".format(exc), file=sys.stderr)
            return 2
        if claim == "possibly-live":
            owner = _journal.read_lock_owner(journal_root)
            print("recover: journal lock is held by a possibly-live owner (pid {}); NOT seized"
                  .format((owner or {}).get("pid")), file=sys.stderr)
            return 1
        outcomes = {}
        try:
            recover_txns = _txn_dirs(jr_fd, journal_root)   # F-R17-C1 / F-R18-JTOCTOU: fd-relative, symlink raises
        except _journal.JournalError as exc:
            print("error: {}; fail-closed".format(exc), file=sys.stderr)
            return 2                                        # lock RETAINED: the journal is not terminal
        for txn_dir in recover_txns:
            try:
                outcomes[txn_dir.name] = _journal.recover(jr_fd, txn_dir, root_fd)
            except _journal.JournalError as exc:
                print("error: cannot recover {} ({}); fail-closed".format(txn_dir.name, exc),
                      file=sys.stderr)
                return 2                                   # lock RETAINED: the journal is not terminal
        _journal.release_lock(journal_root)               # release only the lock THIS recover owns
        if outcomes:
            for name, outcome in sorted(outcomes.items()):
                print("recover: txn {} -> {}".format(name, outcome))
        else:
            print("recover: no transactions to recover")
        return 0
    finally:
        try:
            if jr_fd is not None:
                _journal._close_fd_yielding(jr_fd)
        finally:
            _journal._close_fd_yielding(root_fd)


def do_status(root):
    journal_root = root / JOURNAL_REL
    # E3 / F-R17-C1: open and VALIDATE --root FIRST (O_NOFOLLOW), then classify the journal path no-follow.
    # A regular file or a symlink (dangling or not) at the journal path is MALFORMED and fails closed (exit
    # 2), never silently read as "not adopted"; only a CONFIRMED-absent journal is exit-0 "not adopted".
    root_fd, err = _open_root_or_none(root)
    if err:
        print("error: {}".format(err), file=sys.stderr)
        return 2
    try:
        journal_state = _classify_journal(root_fd)
    finally:
        _journal._close_fd_yielding(root_fd)
    if journal_state == "absent":
        print("status: not adopted (no journal)")
        return 0
    if journal_state == "malformed":
        print("error: journal path {} is present but is not a directory (a regular file or a symlink is "
              "refused, not followed); fail-closed".format(JOURNAL_REL), file=sys.stderr)
        return 2
    try:                                                  # F1: read each txn journal contained beneath a
        jr_fd = _journal.open_journal_root_from_path(root, JOURNAL_REL)   # trusted journal-root handle
    except (_journal.JournalError, OSError) as exc:
        print("error: cannot open journal root ({}); fail-closed".format(exc), file=sys.stderr)
        return 2
    open_txns = []
    try:
        try:
            status_txns = _txn_dirs(jr_fd, journal_root)  # F-R17-C1 / F-R18-JTOCTOU: fd-relative, symlink raises
        except _journal.JournalError as exc:
            print("error: {}; fail-closed".format(exc), file=sys.stderr)
            return 2
        for txn_dir in status_txns:
            try:
                terminal = _journal.is_terminal(jr_fd, txn_dir)
            except _journal.JournalError as exc:
                print("error: corrupt journal {} ({}); fail-closed".format(txn_dir.name, exc),
                      file=sys.stderr)
                return 2
            state = "terminal" if terminal else "OPEN"
            print("status: txn {} -> {}".format(txn_dir.name, state))
            if not terminal:
                open_txns.append(txn_dir.name)
    finally:
        _journal._close_fd_yielding(jr_fd)
    lock = _journal.read_lock_owner(journal_root)
    if lock is not None:
        print("status: journal lock held by pid {}".format(lock.get("pid")))
    if open_txns:
        print("status: {} OPEN transaction(s) need recovery".format(len(open_txns)), file=sys.stderr)
        return 1
    return 0


def _classify_journal(root_fd):
    """Classify the cutover journal path beneath the trusted root fd by CONTAINED no-follow inspection,
    aligning migrate's recover/status with the store reader. Returns 'absent' (CONFIRMED no journal: the
    only 'nothing to recover' exit-0 case), 'present' (a real directory), or 'malformed' (present but not a
    directory: a regular file, or a symlink -- dangling or not -- refused, not followed; or a symlinked
    intermediate component). A read error is 'malformed' (fail-closed), never silently 'absent'; the old
    Path.is_dir() conflated all of these into False (F-R17-C1)."""
    try:
        st = _journal._lstat_contained(root_fd, JOURNAL_REL)
    except (_journal.JournalError, OSError):
        return "malformed"
    if st is None:
        return "absent"
    if stat.S_ISDIR(st.st_mode):
        return "present"
    return "malformed"


def _txn_dirs(jr_fd, journal_root):
    """The journal's transaction subdirectories, sorted, classified no-follow so a symlinked entry is
    REFUSED (JournalError -> the caller exits 2), never followed or silently skipped, aligning with the
    _journal sibling (F-R17-C1). Raises JournalError on an unreadable listing (fail-closed). F-R18-JTOCTOU:
    enumeration is bound to the TRUSTED already-open journal-root descriptor `jr_fd` (fd-relative), never a
    re-resolved journal path, so a swapped journal ancestor between open and enumerate cannot redirect the
    listing onto a decoy and report false-clean. F-JOURNAL-HELD-FD-LISTING: the delegate reads each
    enumeration through a fresh "." descriptor opened beneath jr_fd, so a transaction directory created
    after jr_fd was opened is still enumerated (a listing read through the held descriptor itself can
    miss entries created since its open)."""
    return _journal._journal_txn_dirs(jr_fd, journal_root)


def _slug(value):
    return "".join(ch if (ch.isalnum() or ch in "-._") else "_" for ch in str(value))[:120] or "unit"


# --- main ---------------------------------------------------------------------------------------------

def _arg(args, name):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return None


def main():
    args = sys.argv[1:]
    if "--self-test" in args:
        return self_test()
    if not args:
        print(__doc__, file=sys.stderr)
        return 2
    cmd = args[0]
    root = _arg(args, "--root")
    if cmd in ("plan", "cutover", "recover", "status") and root is None:
        print("error: --root DIR is required", file=sys.stderr)
        return 2
    # fix #8: keep an ABSOLUTE but UNRESOLVED root (os.path.abspath does not follow symlinks), so a
    # symlinked final --root component survives to _open_root_fd's O_NOFOLLOW and is refused there rather
    # than silently followed off-tree by an early resolve().
    root = Path(os.path.abspath(root)) if root else None
    if cmd == "plan":
        return do_plan(root)
    if cmd == "cutover":
        staged, unit = _arg(args, "--staged"), _arg(args, "--unit")
        if not staged or not unit:
            print("error: cutover requires --staged DIR and --unit ID", file=sys.stderr)
            return 2
        return do_cutover(root, Path(staged).resolve(), unit)
    if cmd == "recover":
        return do_recover(root)
    if cmd == "status":
        return do_status(root)
    print("error: unknown subcommand {!r}".format(cmd), file=sys.stderr)
    return 2


# --- self-test: the mandatory crash-injection matrix (9.3, spec lines 1354 to 1359) -------------------
# For EVERY kill point, a cutover runs in a real subprocess that os._exit(137)s exactly there, leaving
# only what was already fsync'd; a fresh process then runs `recover` (twice, proving idempotency) and the
# harness asserts the tree byte-compares to EXACTLY the prestate or the verified poststate, that the
# journal is terminal, and that the second recover is a no-op. Both directions are proven from the
# journal alone: the roll-FORWARD election (crash after the last apply, before COMPLETE) and rollback
# (crash mid-apply, plus injected crashes mid-rollback and mid-publication of both rollback markers).
# A torn-payload mid-write kill crashes DURING a data-file payload write, leaving a partially-written
# payload that can never satisfy poststate verification, so recovery must elect rollback and land the
# prestate EXACTLY (never an op-boundary poststate), exercising the post-restore preimage digest check.
# Four synthetic off-path cases over three tree structures exercise flat files, a nested directory
# create, a nested directory remove, and a umask-reduced-mode remove variant, so reverse-dependency
# ordering, domain-separated post-states, and directory mode-resume are covered in both directions.
# A final block exercises the INERT 10.6 reverse-replay primitive (build_inverse_ops) directly over a
# completed cutover's INTENT ops; the un-adopt CLI/workflow is Section 12 step 7, not this step-6 slice.

_CASES = {
    "flat-files": {
        "pre_files": {"dataA": (b"old-A\n", 0o644), "dataB": (b"old-B\n", 0o644)},
        "pre_dirs": {},
        "payload": {"dataA": b"new-A\n", "dataC": b"new-C\n"},
        "ops": [{"op": "write", "path": "dataA"},
                {"op": "create", "path": "dataC", "mode": 0o644},
                {"op": "remove", "path": "dataB"}],
    },
    "nested-create": {
        "pre_files": {},
        "pre_dirs": {},
        "payload": {"d/e/f": b"leaf\n"},
        "ops": [{"op": "mkdir", "path": "d", "mode": 0o755},
                {"op": "mkdir", "path": "d/e", "mode": 0o755},
                {"op": "create", "path": "d/e/f", "mode": 0o644}],
    },
    "nested-remove": {
        "pre_files": {"d/e/f": (b"leaf\n", 0o644)},
        "pre_dirs": {"d": 0o755, "d/e": 0o755},
        "payload": {},
        "ops": [{"op": "remove", "path": "d/e/f"},
                {"op": "rmdir", "path": "d/e"},
                {"op": "rmdir", "path": "d"}],
    },
    # A removed directory (d/e) carries a mode with a bit the umask clears, so a rollback that recreates it
    # exercises the rmdir-undo mode-resume: a crash between the mkdir and the chmod leaves a umask-reduced
    # mode that a fresh recover must re-apply to its exact prestate (fix #1 torn-mode test, block H).
    "mode-remove": {
        "pre_files": {"d/e/f": (b"leaf\n", 0o644)},
        "pre_dirs": {"d": 0o755, "d/e": 0o770},
        "payload": {},
        "ops": [{"op": "remove", "path": "d/e/f"},
                {"op": "rmdir", "path": "d/e"},
                {"op": "rmdir", "path": "d"}],
    },
}


_SELFTEST_UNIT = "p:p"   # the components() key of the one-mapping crosswalk each case ships (C7 binding)


def _write_selftest_crosswalk(root):
    """Ship a minimal crosswalk (one mapping p->s) so do_cutover's C7 component binding resolves the
    self-test unit; components() keys the single component 'p:p'. It lives under .aiqt, which _snapshot
    excludes, so it never perturbs a pre/post tree comparison."""
    cw = root / CROSSWALK_REL
    cw.parent.mkdir(parents=True, exist_ok=True)
    cw.write_text('schema-version = 1\n\n[[mapping]]\n'
                  'predecessor-clause-id = "p"\nsuccessor-clause-id = "s"\n', encoding="utf-8")


def _build_case_root(base, case):
    root = base
    root.mkdir(parents=True, exist_ok=True)
    spec = _CASES[case]
    for rel, mode in spec["pre_dirs"].items():
        d = root / rel
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, mode)
    for rel, (data, mode) in spec["pre_files"].items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        os.chmod(f, mode)
    _write_selftest_crosswalk(root)                       # C7: a real component for the cutover to bind to
    return root


def _build_staged(base, case):
    staged = base
    (staged / "payload").mkdir(parents=True, exist_ok=True)
    (staged / "quiescence.ok").write_text("ok\n", encoding="utf-8")
    for rel, data in _CASES[case]["payload"].items():
        p = staged / "payload" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    (staged / "plan.json").write_text(json.dumps({"ops": _CASES[case]["ops"]}), encoding="utf-8")
    return staged


def _snapshot(root):
    """A stable snapshot of the data tree (paths -> mode+digest for files, mode for dirs), EXCLUDING the
    .aiqt control namespace, whose journal legitimately changes. Comparable across runs."""
    root = Path(root)
    out = set()
    for dirpath, dirnames, filenames in os.walk(root):
        dp = Path(dirpath)
        if ".aiqt" in dp.relative_to(root).parts:
            dirnames[:] = []
            continue
        for d in list(dirnames):
            full = dp / d
            if full.relative_to(root).parts[0] == ".aiqt":
                continue
            out.add((str(full.relative_to(root)), "dir", stat_mode(full)))
        for f in filenames:
            full = dp / f
            out.add((str(full.relative_to(root)), "file", stat_mode(full),
                     hashlib.sha256(full.read_bytes()).hexdigest()))
    return frozenset(out)


def stat_mode(path):
    import stat as _stat
    return _stat.S_IMODE(os.stat(path, follow_symlinks=False).st_mode)


def _kill_points(case):
    n = len(_CASES[case]["ops"])
    points = ["after-lock"]
    points += ["after-preimage-{}".format(i) for i in range(n)]
    points += ["after-preimages", "torn:INTENT", "after-publish-INTENT"]
    points += ["after-apply-{}".format(i) for i in range(n)]
    points += ["torn:COMPLETE", "after-publish-COMPLETE"]
    return points


def _rollback_kill_points(n):
    return (["torn:ROLLBACK-IN-PROGRESS"]
            + ["after-restore-{}".format(i) for i in range(n)]
            + ["torn:ROLLBACK-COMPLETE"])


def _run(argv, kill=None):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    if kill is not None:
        env[_journal.KILL_ENV] = kill
    else:
        env.pop(_journal.KILL_ENV, None)
    return subprocess.call([sys.executable, os.path.abspath(__file__)] + argv, env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _all_terminal(root):
    journal_root = Path(root) / JOURNAL_REL
    # F-R17-C1: classify the journal path no-follow. Absent -> nothing open (True); a malformed path (a
    # regular file or a symlink) fails closed (False), never silently "all terminal".
    root_fd, err = _open_root_or_none(root)
    if err or root_fd is None:
        return False
    try:
        journal_state = _classify_journal(root_fd)
    finally:
        os.close(root_fd)
    if journal_state == "absent":
        return True
    if journal_state == "malformed":
        return False
    try:
        jr_fd = _journal.open_journal_root_from_path(root, JOURNAL_REL)
    except (_journal.JournalError, OSError):
        return False
    try:
        try:
            terminals = _txn_dirs(jr_fd, journal_root)      # F-R17-C1 / F-R18-JTOCTOU: fd-relative, symlink raises
        except _journal.JournalError:
            return False
        for txn_dir in terminals:
            try:
                if not _journal.is_terminal(jr_fd, txn_dir):
                    return False
            except _journal.JournalError:
                return False
        # Beneath the handle already open, following no link: an entry named lock of any type, and a look
        # that fails, both mean not all is finished.
        try:
            lock = _journal._lstat_contained(jr_fd, "lock")
        except (_journal.JournalError, OSError):
            return False
    finally:
        os.close(jr_fd)
    return lock is None


def _lock_entry_rows(base):
    """_all_terminal and the entry named lock: a regular file there, a link that leads nowhere planted there
    after the listing, and a look at it that fails, mean not all is finished (False); no journal at all, and
    a journal without a lock, both read as finished (True). Returns (failures, number of rows run)."""
    failures = []
    rows = (("a regular file as the lock", True, True, False),
            ("no journal", False, False, True),
            ("a journal without a lock", True, False, True))
    for i, (label, journal, lock, want) in enumerate(rows):
        root = base / "root-{}".format(i)
        root.mkdir(parents=True)
        if journal:
            (root / JOURNAL_REL).mkdir(parents=True)
        if lock:
            (root / JOURNAL_REL / "lock").write_bytes(b"{}")
        got = _all_terminal(root)
        if got is not want:
            failures.append("lock entry: _all_terminal with {} must return {}, got {!r}"
                            .format(label, want, got))

    # The listing refuses a link, so this one is planted once the listing is over: only the look at lock
    # itself can see it.
    late = base / "root-late-link"
    (late / JOURNAL_REL).mkdir(parents=True)
    ns = globals()
    real_txn_dirs = ns["_txn_dirs"]

    def list_then_plant(jr_fd, journal_root):
        listed = real_txn_dirs(jr_fd, journal_root)
        os.symlink("missing-lock-target", "lock", dir_fd=jr_fd)
        return listed
    ns["_txn_dirs"] = list_then_plant
    try:
        got = _all_terminal(late)
    finally:
        ns["_txn_dirs"] = real_txn_dirs
    if got is not False:
        failures.append("lock entry: _all_terminal with a link planted as the lock after the listing must "
                        "return False, got {!r}".format(got))

    # Only the look at lock fails, in each of the two ways it can; the journal holds nothing else.
    faulty = base / "root-look-fails"
    (faulty / JOURNAL_REL).mkdir(parents=True)
    real_lstat = _journal._lstat_contained
    faults = (_journal.JournalError("injected at the lock"), OSError("injected at the lock"))
    for fault in faults:
        def lstat_spy(root_fd, relpath):
            if relpath == "lock":
                raise fault
            return real_lstat(root_fd, relpath)
        _journal._lstat_contained = lstat_spy
        try:
            got = _all_terminal(faulty)
        except Exception as exc:    # noqa: BLE001  a crash is a red row, never the end of the self-test
            got = exc
        finally:
            _journal._lstat_contained = real_lstat
        if got is not False:
            failures.append("lock entry: _all_terminal must return False when the look at lock raises {}, "
                            "got {!r}".format(type(fault).__name__, got))
    return failures, len(rows) + 1 + len(faults)


def _given_frames_rows(base):
    """_validated_completed_cutover gives the same answer whether it reads the log or is given its frames: the
    INTENT object for a finished cutover, None for an open log, a finished rollback, an empty log and a
    finished transaction of another kind, and a JournalError for a last frame that names another
    transaction. The frames are given with a name that is not in the journal. Returns (failures, number of
    rows run)."""
    failures = []
    intent, complete = _journal.F_INTENT, _journal.F_COMPLETE
    cutover = {"txn": "row", "ops": [], "header": {"kind": "cutover"}}
    other, end = dict(cutover, header={"kind": "un-adopt"}), {"txn": "row"}
    rows = (("a finished cutover", [(intent, cutover), (complete, end)], cutover),
            ("an open log", [(intent, cutover)], None),
            ("a finished rollback", [(intent, cutover), (_journal.F_RIP, end), (_journal.F_RC, end)], None),
            ("an empty log", [], None),
            ("a finished transaction of another kind", [(intent, other), (complete, end)], None),
            ("a last frame of another transaction", [(intent, cutover), (complete, {"txn": "else"})],
             "JournalError"))
    base.mkdir(parents=True)
    jr_fd = os.open(str(base), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    def answer(name, **given):
        try:
            return _validated_completed_cutover(jr_fd, name, **given)
        except _journal.JournalError:
            return "JournalError"
    try:
        for i, (label, frames, want) in enumerate(rows):
            txn = base / "txn.{}".format(i)
            txn.mkdir()
            (txn / "frames.log").write_bytes(b"".join(_journal._frame(ftype, json.dumps(obj).encode())
                                                      for ftype, obj in frames))
            got = (answer(txn.name), answer("txn.absent", frames=frames))
            if got != (want, want):
                failures.append("given frames: {} must be answered {!r} both ways, got {!r}"
                                .format(label, want, got))
    finally:
        os.close(jr_fd)
    return failures, len(rows)


def _close_vectors(base):
    """#378: do_status's root close, the representative _close_fd_yielding site. A close that fails while
    an exception unwinds lets that exception through as the same object; one that fails on the normal path
    raises; neither leaves a descriptor open (_journal._st_close_check runs them and the flips)."""
    import io
    from contextlib import redirect_stdout
    base.mkdir()
    ns = globals()
    sent = _journal._StSentinel("in flight at do_status")

    def status(raise_sent):
        def call(fault):
            real_open, real_classify = ns["_open_root_or_none"], ns["_classify_journal"]

            def open_spy(root):
                fd, err = real_open(root)
                return fault.arm(fd), err

            def classify_spy(root_fd):
                if raise_sent:
                    raise sent
                return real_classify(root_fd)
            ns["_open_root_or_none"], ns["_classify_journal"] = open_spy, classify_spy
            try:
                with redirect_stdout(io.StringIO()):
                    do_status(base)
            finally:
                ns["_open_root_or_none"], ns["_classify_journal"] = real_open, real_classify
        return call

    return (("migrate site do_status: finally while an exception unwinds", True, "AR", status(True),
             lambda e: e is sent),
            ("migrate site do_status: normal path", False, "BR", status(False), None))


class FdCensusError(RuntimeError):
    """A descriptor census that could not be read: the listing failed, or a listed descriptor failed
    to read with anything other than EBADF. A leak check never passes on one."""


class FdCensusUnavailable(FdCensusError):
    """This host has no /proc/self/fd, so no census can be taken: a leak check built on one cannot
    evaluate. It neither passes nor reports a leak; the self-test says it cannot evaluate."""


def _fd_pair_census():
    """The open descriptors as a frozenset of (number, identity) pairs, identity being (st_dev, st_ino,
    the file type bits of st_mode, access mode). Each part stays fixed while a descriptor stays open:
    the permission bits are left out because chmod or fchmod changes them under a kept descriptor, and
    the access-mode bits are the F_GETFL bits F_SETFL cannot change. A number closed and reopened on
    another file, or on the same file with another access mode, changes its pair; a count sees neither.

    Coverage boundary: two descriptors with the same identity at the same number read as one pair. So
    an anonymous-inode descriptor (eventfd, signalfd, timerfd, epoll and the like share one inode)
    closed and re-created at the same number reads as unchanged; so does the same file closed and
    reopened at the same number with the same access mode; and so does a deleted file closed at a
    number and a new file of the same type opened there with the same access mode after taking the
    deleted file's freed inode number on the same device (st_ino names a file only while it exists,
    and a filesystem may give a freed number to the next file it creates). The census looks no
    further: the offset (os.lseek(fd, 0, SEEK_CUR)) and the /proc/self/fdinfo pos and flags lines
    change under a kept descriptor that is read, written or given F_SETFL, so comparing them would
    report a kept descriptor as a leak. A descriptor gained at a number that was free before is
    always seen.

    Only EBADF reads as closed (the listing's own descriptor is gone by the time it is read); any other
    listing, fstat or flag failure raises FdCensusError naming the listing or the descriptor. A listing
    that does not exist (ENOENT, ENOTDIR) raises FdCensusUnavailable."""
    import errno
    import fcntl
    try:
        names = os.listdir("/proc/self/fd")
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR):
            raise FdCensusUnavailable("descriptor census: this host has no /proc/self/fd ({})".format(
                exc)) from exc
        raise FdCensusError("descriptor census: cannot list /proc/self/fd: {}".format(exc)) from exc
    access = os.O_ACCMODE | getattr(os, "O_PATH", 0)
    pairs = set()
    for name in names:
        fd = int(name)
        try:
            st = os.fstat(fd)
            flags = fcntl.fcntl(fd, fcntl.F_GETFL)
        except OSError as exc:
            if exc.errno == errno.EBADF:
                continue
            raise FdCensusError("descriptor census: cannot read descriptor {}: {}".format(fd, exc)) from exc
        pairs.add((fd, (st.st_dev, st.st_ino, stat.S_IFMT(st.st_mode), flags & access)))
    return frozenset(pairs)


def _fd_leak_check(action):
    """Run action() between two pair censuses and return (verdict, detail). The verdict is True when no
    pair is present after that was absent before; False on a gained pair (a leak, including a number
    reopened on another file or with another access mode) or on an unreadable census; None when the
    host has no /proc/self/fd (cannot evaluate, never a pass). action() runs even when the first
    census fails, so the caller still sees its outcome."""
    try:
        before = _fd_pair_census()
    except FdCensusError as exc:
        action()
        return (None if isinstance(exc, FdCensusUnavailable) else False), str(exc)
    action()
    try:
        after = _fd_pair_census()
    except FdCensusError as exc:
        return (None if isinstance(exc, FdCensusUnavailable) else False), str(exc)
    gained = sorted(after - before)
    return not gained, "gained {}".format(gained)


def self_test():
    import importlib.util
    import io
    import shutil
    import tempfile
    from contextlib import redirect_stderr

    try:
        _journal.require_containment()
    except _journal.JournalError as exc:
        print("SELF-TEST ERROR: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    try:
        tmp = Path(tempfile.mkdtemp(prefix="aiqt-migrate-selftest-"))
    except OSError as exc:
        print("SELF-TEST ERROR: no writable temporary directory: {}".format(exc), file=sys.stderr)
        return 2

    failures = []
    cannot_evaluate = []                    # checks this host cannot run (no /proc/self/fd)
    checked = 0
    # A 3.14 interpreter that cannot import tomllib is an incomplete install, not an old one; the module
    # refuses at exit 2 with one error line naming tomllib (never a traceback, never the version refusal)
    # and an empty stdout. The guard ends its process through os._exit, which an in-process load would
    # turn into the end of this self-test run itself, so the refusal is exercised in a REAL subprocess:
    # the child loads the module afresh from this file with tomllib blocked (None in sys.modules makes
    # the import fail); its trailing sentinel (one 'loaded' line, exit 86) is reached only if the guard
    # does not refuse.
    nt = subprocess.run(
        [sys.executable, "-I", "-B", "-c",
         'import importlib.util, sys\n'
         'sys.modules["tomllib"] = None\n'
         'spec = importlib.util.spec_from_file_location("_migrate_no_tomllib", sys.argv[1])\n'
         'spec.loader.exec_module(importlib.util.module_from_spec(spec))\n'
         'sys.stderr.write("loaded with tomllib blocked\\n")\n'
         'sys.exit(86)\n', os.path.abspath(__file__)],
        capture_output=True, text=True, timeout=600)
    nt_lines = nt.stderr.splitlines()
    if not (nt.returncode == 2 and nt.stdout == "" and len(nt_lines) == 1 and nt_lines[0].startswith(
            "error: migrate.py cannot import tomllib, part of the Python standard library")
            and "requires Python" not in nt_lines[0]):
        failures.append("a missing tomllib on a 3.14 interpreter must be one exit-2 'cannot import' line "
                        "with empty stdout, got {} with {!r} and stdout {!r}".format(
                            nt.returncode, nt_lines, nt.stdout))
    checked += 1
    # A ModuleNotFoundError for a DIFFERENT module, raised while tomllib is being imported (a missing
    # dependency of tomllib), is not a missing tomllib: it propagates unchanged (the same exception object, no
    # error line, no exit). tomllib is taken out of sys.modules and a finder placed first on sys.meta_path
    # fails its load with that error; both are put back afterwards.
    nd_exc = ModuleNotFoundError("No module named '_aiqt_absent_dependency'", name="_aiqt_absent_dependency")

    class _NestedMissingFinder:
        def find_spec(self, name, path=None, target=None):
            return importlib.util.spec_from_loader(name, self) if name == "tomllib" else None

        def create_module(self, spec):
            return None

        def exec_module(self, module):
            raise nd_exc

    nd_err = io.StringIO()
    nd_finder = _NestedMissingFinder()
    nd_saved = sys.modules.pop("tomllib", None), list(sys.path)
    sys.meta_path.insert(0, nd_finder)
    try:
        nd_spec = importlib.util.spec_from_file_location("_migrate_nested_missing", os.path.abspath(__file__))
        with redirect_stderr(nd_err):
            nd_spec.loader.exec_module(importlib.util.module_from_spec(nd_spec))
        nd_outcome = "loaded"
    except SystemExit as exc:
        nd_outcome = "exit {}".format(exc.code)
    except ModuleNotFoundError as exc:
        nd_outcome = exc
    finally:
        sys.meta_path.remove(nd_finder)
        sys.modules.pop("tomllib", None)
        if nd_saved[0] is not None:
            sys.modules["tomllib"] = nd_saved[0]
        sys.path[:] = nd_saved[1]
    if not (nd_outcome is nd_exc and nd_exc.name == "_aiqt_absent_dependency" and nd_err.getvalue() == ""):
        failures.append("a missing dependency raised while tomllib loads must propagate unchanged, "
                        "got {!r} with {!r}".format(nd_outcome, nd_err.getvalue()))
    checked += 1
    # F-TOML-BARE-VALUEERROR-CLASS: a parser overflow makes tomllib raise RecursionError (a RuntimeError, not
    # a ValueError); load_crosswalk must still refuse with RefuseError carrying the overflow.
    # The overflow is INJECTED (tomllib.loads and tomllib.load raise RecursionError on a marked, otherwise valid
    # input) rather than provoked by a deeply nested body: the depth at which tomllib overflows is an
    # interpreter limit, so a fixed body overflows under one recursion limit and parses (or trips an unrelated
    # refusal) under another.
    deep_root = tmp / "deep-crosswalk"
    (deep_root / CROSSWALK_REL).parent.mkdir(parents=True)
    (deep_root / CROSSWALK_REL).write_text("deep = 1  # injected-overflow\n", encoding="utf-8")
    real_loads, real_load = tomllib.loads, tomllib.load

    def overflowing_loads(text, **kwargs):
        if "injected-overflow" in text:
            raise RecursionError("injected parser overflow")
        return real_loads(text, **kwargs)

    tomllib.loads = overflowing_loads
    tomllib.load = lambda fp, **kwargs: overflowing_loads(fp.read().decode("utf-8"), **kwargs)
    try:
        load_crosswalk(deep_root)
        failures.append("a TOML crosswalk parser overflow must be refused")
    except RefuseError as exc:
        if "injected parser overflow" not in str(exc):
            failures.append("a crosswalk parser overflow was refused without its finding ({})".format(exc))
    except RecursionError:
        failures.append("a TOML crosswalk parser overflow let a bare RecursionError escape load_crosswalk")
    finally:
        tomllib.loads, tomllib.load = real_loads, real_load
    checked += 1
    try:
        # Per-case pre/post baselines, derived from a real clean cutover (never hand-written).
        baselines = {}
        for case in _CASES:
            broot = _build_case_root(tmp / (case + "-base") / "root", case)
            bstaged = _build_staged(tmp / (case + "-base") / "staged", case)
            pre = _snapshot(broot)
            if _run(["cutover", "--root", str(broot), "--staged", str(bstaged), "--unit", _SELFTEST_UNIT]) != 0:
                failures.append("{}: clean cutover expected exit 0".format(case))
            post = _snapshot(broot)
            baselines[case] = (pre, post)
            if pre == post:
                failures.append("{}: pre and post snapshots are identical (case is trivial)".format(case))

        # (A) Cutover-phase kill matrix: crash at each point, recover twice, assert pre-or-post + terminal.
        for case in _CASES:
            pre, post = baselines[case]
            for point in _kill_points(case):
                iroot = _build_case_root(tmp / case / point.replace(":", "_") / "root", case)
                istaged = _build_staged(tmp / case / point.replace(":", "_") / "staged", case)
                rc = _run(["cutover", "--root", str(iroot), "--staged", str(istaged), "--unit", _SELFTEST_UNIT],
                          kill=point)
                if rc != 137:
                    failures.append("{} @ {}: cutover expected to die (137), got {}".format(case, point, rc))
                    continue
                if _run(["recover", "--root", str(iroot)]) != 0:
                    failures.append("{} @ {}: first recover expected exit 0".format(case, point))
                if _run(["recover", "--root", str(iroot)]) != 0:
                    failures.append("{} @ {}: second recover (idempotency) expected exit 0"
                                    .format(case, point))
                state = _snapshot(iroot)
                if state not in (pre, post):
                    failures.append("{} @ {}: recovered tree is neither prestate nor verified poststate"
                                    .format(case, point))
                elif not _all_terminal(iroot):
                    failures.append("{} @ {}: journal not terminal after recovery".format(case, point))
                checked += 1

        # (B) Rollback-phase injected crashes: crash the cutover mid-apply, then crash the RECOVER at each
        #     rollback point (mid-restore and mid-publication of both rollback markers); a final clean
        #     recover must still land the tree on the prestate, terminal and idempotent.
        for case in _CASES:
            pre, _post = baselines[case]
            n = len(_CASES[case]["ops"])
            mid = "after-apply-{}".format(max(0, n - 2))   # partial apply: at least one op left undone
            for rpoint in _rollback_kill_points(n):
                iroot = _build_case_root(tmp / (case + "-rb") / rpoint.replace(":", "_") / "root", case)
                istaged = _build_staged(tmp / (case + "-rb") / rpoint.replace(":", "_") / "staged", case)
                if _run(["cutover", "--root", str(iroot), "--staged", str(istaged), "--unit", _SELFTEST_UNIT],
                        kill=mid) != 137:
                    failures.append("{} rb {}: setup cutover expected to die at {}".format(case, rpoint, mid))
                    continue
                rrc = _run(["recover", "--root", str(iroot)], kill=rpoint)
                if rrc != 137:
                    failures.append("{} rb {}: injected recover expected to die (137), got {}"
                                    .format(case, rpoint, rrc))
                if _run(["recover", "--root", str(iroot)]) != 0:
                    failures.append("{} rb {}: clean recover expected exit 0".format(case, rpoint))
                if _run(["recover", "--root", str(iroot)]) != 0:
                    failures.append("{} rb {}: second clean recover expected exit 0".format(case, rpoint))
                state = _snapshot(iroot)
                if state != pre:
                    failures.append("{} rb {}: rollback did not restore the prestate".format(case, rpoint))
                elif not _all_terminal(iroot):
                    failures.append("{} rb {}: journal not terminal after rollback".format(case, rpoint))
                checked += 1

        # (C) Torn payload mid-write: crash DURING a data-file payload write, leaving a torn (partially-
        #     written) payload. A torn payload can never satisfy poststate verification, so recovery must
        #     ELECT ROLLBACK and land on the prestate EXACTLY (never the poststate), exercising the
        #     pre-restore preimage digest check on the rollback path (_journal.py verifies the preimage
        #     hashes to the recorded prestate digest immediately BEFORE it rewrites the prior bytes).
        for case in _CASES:
            pre, _post = baselines[case]
            for i, op in enumerate(_CASES[case]["ops"]):
                if op["op"] not in ("write", "create"):
                    continue
                point = "torn-payload:{}".format(i)
                iroot = _build_case_root(tmp / (case + "-tp") / "op-{}".format(i) / "root", case)
                istaged = _build_staged(tmp / (case + "-tp") / "op-{}".format(i) / "staged", case)
                rc = _run(["cutover", "--root", str(iroot), "--staged", str(istaged), "--unit", _SELFTEST_UNIT],
                          kill=point)
                if rc != 137:
                    failures.append("{} @ {}: cutover expected to die (137), got {}".format(case, point, rc))
                    continue
                if _run(["recover", "--root", str(iroot)]) != 0:
                    failures.append("{} @ {}: first recover expected exit 0".format(case, point))
                if _run(["recover", "--root", str(iroot)]) != 0:
                    failures.append("{} @ {}: second recover (idempotency) expected exit 0"
                                    .format(case, point))
                state = _snapshot(iroot)
                if state != pre:
                    failures.append("{} @ {}: a torn payload must roll back to the prestate exactly"
                                    .format(case, point))
                elif not _all_terminal(iroot):
                    failures.append("{} @ {}: journal not terminal after recovery".format(case, point))
                checked += 1

        # (D) INERT 10.6 reverse-replay primitive (build_inverse_ops): over a real completed cutover's
        #     INTENT ops, it inverts each op in REVERSE dependency order (write->write prior bytes,
        #     create->remove, remove->create, mkdir->rmdir, rmdir->mkdir). The un-adopt CLI/workflow is
        #     Section 12 step 7 (spec 1586-1590), NOT this step-6 slice, which exposes no un-adopt
        #     subcommand; here only the inert primitive Step 7 builds on is covered.
        _INVERSE_KIND = {"write": "write", "create": "remove", "remove": "create",
                         "mkdir": "rmdir", "rmdir": "mkdir"}
        for case in _CASES:
            uroot = _build_case_root(tmp / (case + "-inverse") / "root", case)
            ustaged = _build_staged(tmp / (case + "-inverse") / "staged", case)
            if _run(["cutover", "--root", str(uroot), "--staged", str(ustaged), "--unit", _SELFTEST_UNIT]) != 0:
                failures.append("{} inverse: setup cutover expected exit 0".format(case))
                continue
            txn = _latest_txn(uroot)
            if txn is None:
                failures.append("{} inverse: no completed cutover txn to invert".format(case))
                continue
            _ujr = _journal.open_journal_root_from_path(uroot, JOURNAL_REL)
            try:
                frames, _torn, _good = _journal.read_frames(_ujr, uroot / JOURNAL_REL / txn)
            finally:
                os.close(_ujr)
            src_ops = (_journal._first(frames, _journal.F_INTENT) or {}).get("ops", [])
            inverse = _journal.build_inverse_ops(src_ops)
            expected = [(_INVERSE_KIND[o["op"]], o["path"]) for o in reversed(src_ops)]
            if [(iop["op"], iop["path"]) for iop in inverse] != expected:
                failures.append("{} inverse: build_inverse_ops must invert each op in reverse dependency "
                                "order".format(case))
            checked += 1

        # (E) Fail-closed preconditions: missing quiescence evidence, and an on-path staged tree.
        froot = _build_case_root(tmp / "fc" / "root", "flat-files")
        fstaged = _build_staged(tmp / "fc" / "staged", "flat-files")
        (fstaged / "quiescence.ok").unlink()
        if _run(["cutover", "--root", str(froot), "--staged", str(fstaged), "--unit", _SELFTEST_UNIT]) != 2:
            failures.append("missing quiescence evidence expected exit 2 (refused)")
        checked += 1
        onpath = _build_case_root(tmp / "onpath" / "root", "flat-files")
        instaged = _build_staged(onpath / "inside-staged", "flat-files")
        if _run(["cutover", "--root", str(onpath), "--staged", str(instaged), "--unit", _SELFTEST_UNIT]) != 2:
            failures.append("an on-path staged tree expected exit 2 (refused)")
        checked += 1

        # (F) The possibly-live lock is never seized: a lock owned by THIS (live) process blocks recover.
        lroot = _build_case_root(tmp / "livelock" / "root", "flat-files")
        (lroot / JOURNAL_REL).mkdir(parents=True, exist_ok=True)
        _journal.acquire_lock(lroot / JOURNAL_REL, session_id="live")
        if _run(["recover", "--root", str(lroot)]) != 1:
            failures.append("recover against a possibly-live lock expected exit 1 (never seized)")
        _journal.release_lock(lroot / JOURNAL_REL)
        checked += 1

        # (G) A mid-log (non-tail) corrupt frame is a FAIL, never skipped: status fails closed (exit 2).
        croot = _build_case_root(tmp / "corrupt" / "root", "flat-files")
        cstaged = _build_staged(tmp / "corrupt" / "staged", "flat-files")
        _run(["cutover", "--root", str(croot), "--staged", str(cstaged), "--unit", _SELFTEST_UNIT])
        ctxn = _latest_txn(croot)
        log = croot / JOURNAL_REL / ctxn / "frames.log"
        raw = bytearray(log.read_bytes())
        raw[0:1] = b"Z"                                    # break the FIRST (non-tail) frame's magic
        log.write_bytes(bytes(raw))
        if _run(["status", "--root", str(croot)]) != 2:
            failures.append("a mid-log corrupt frame expected status exit 2 (fail-closed, never skipped)")
        checked += 1

        # (H) FIX #1 rmdir-undo MODE-RESUME: crash a rollback's directory recreation BETWEEN the mkdir and
        #     the chmod (the new torn-mode kill), leaving it at a umask-reduced mode; a fresh recover must
        #     RE-APPLY the exact prestate mode (idempotent mode-resume). umask is pinned so the crash state
        #     is observably reduced (the property under test): mkdir(0o770) yields 0o750 until the chmod.
        old_umask = os.umask(0o022)
        try:
            case = "mode-remove"
            pre, _post = baselines[case]
            nops = len(_CASES[case]["ops"])
            mid = "after-apply-{}".format(nops - 2)         # d/e/f and d/e removed, d not yet: rolls back
            iroot = _build_case_root(tmp / "mode-resume" / "root", case)
            istaged = _build_staged(tmp / "mode-resume" / "staged", case)
            if _run(["cutover", "--root", str(iroot), "--staged", str(istaged), "--unit", _SELFTEST_UNIT],
                    kill=mid) != 137:
                failures.append("mode-resume: setup cutover expected to die at {}".format(mid))
            elif _run(["recover", "--root", str(iroot)], kill="torn-mode:1") != 137:
                failures.append("mode-resume: recover expected to die mid mkdir->chmod (torn-mode:1)")
            else:
                if _run(["recover", "--root", str(iroot)]) != 0:
                    failures.append("mode-resume: clean recover expected exit 0")
                if _run(["recover", "--root", str(iroot)]) != 0:
                    failures.append("mode-resume: second recover (idempotency) expected exit 0")
                if _snapshot(iroot) != pre:
                    failures.append("mode-resume: recover must re-apply the recreated directory's exact "
                                    "prestate mode (mode-resume)")
                elif not _all_terminal(iroot):
                    failures.append("mode-resume: journal not terminal after recovery")
            checked += 1
        finally:
            os.umask(old_umask)

        # (I) FIX #1 FAIL-CLOSED: a non-directory where a mkdir/rmdir restore expects a directory raises
        #     JournalError (never a silent skip), matching the write/remove non-regular branch (-> exit 2
        #     when a CLI maps it, as do_recover does).
        nd = _build_case_root(tmp / "nondir" / "root", "flat-files")
        ndfd = os.open(str(nd), os.O_RDONLY | os.O_DIRECTORY)
        try:
            (nd / "collide").write_bytes(b"not-a-dir\n")    # a regular file where a directory is expected
            for kind, prestate in (("mkdir", {"kind": "absent"}),
                                   ("rmdir", {"kind": "dir", "mode": 0o755})):
                try:
                    # mkdir/rmdir undo never reads a payload preimage, so the jr_fd arg is unused here; pass
                    # the same dir fd to satisfy the (jr_fd, txn_dir, root_fd, op) signature.
                    _journal._restore_preimage(ndfd, nd / "txn", ndfd,
                                               {"op": kind, "path": "collide", "prestate": prestate})
                    failures.append("{}-undo on a non-directory must raise JournalError".format(kind))
                except _journal.JournalError:
                    pass
        finally:
            os.close(ndfd)
        checked += 1

        # (K) PREIMAGE-SLOT EXCLUSIVE CREATE: capture_preimages creates each payload slot with O_EXCL (no
        #     O_TRUNC), so a pre-planted HARD LINK to a victim regular file at preimages/<seq> is REFUSED
        #     (JournalError), never truncated and overwritten through the shared inode. Reverted (O_TRUNC),
        #     the open succeeds on the planted link and rewrites the victim's bytes, so the victim-intact
        #     assertion below flips red. (A hard link, not a FIFO, so the buggy O_WRONLY open cannot block.)
        kroot = _build_case_root(tmp / "exclcap" / "root", "flat-files")   # has regular file dataA
        kjr = tmp / "exclcap" / "journal"; (kjr / "t1" / "preimages").mkdir(parents=True)
        kvictim = tmp / "exclcap" / "victim"; kvictim.write_bytes(b"VICTIM-INTACT")
        os.link(str(kvictim), str(kjr / "t1" / "preimages" / "0"))         # slot 0: a hard link to the victim
        kjr_fd = os.open(str(kjr), os.O_RDONLY | os.O_DIRECTORY)
        kroot_fd = os.open(str(kroot), os.O_RDONLY | os.O_DIRECTORY)
        try:
            _journal.capture_preimages(kjr_fd, kjr / "t1", kroot_fd, [{"op": "write", "path": "dataA"}])
            failures.append("capture_preimages must refuse a pre-planted payload slot (O_EXCL), not overwrite it")
        except _journal.JournalError:
            pass
        finally:
            os.close(kjr_fd)
            os.close(kroot_fd)
        if kvictim.read_bytes() != b"VICTIM-INTACT":
            failures.append("capture_preimages truncated/overwrote a hard-linked victim at the payload slot")
        checked += 1

        # (L) PREIMAGE READ CONTAINED + BOUNDED: _restore_preimage reads the retained preimage through a
        #     contained dir-fd walk beneath the journal-root fd, BOUNDED by the recorded prestate size, so an
        #     oversized preimage is refused AT the read cap before it is read whole and only then digested.
        #     Reverted to an unbounded absolute-path read_bytes(), the whole file is read and the failure is
        #     a DIGEST mismatch instead, so the "read cap" message below no longer appears.
        lroot = tmp / "boundpre" / "root"; lroot.mkdir(parents=True)
        (lroot / "dataA").write_bytes(b"live\n")
        ljr = tmp / "boundpre" / "journal"; (ljr / "t1" / "preimages").mkdir(parents=True)
        (ljr / "t1" / "preimages" / "0").write_bytes(b"X" * 4096)          # far larger than the recorded size
        _small = b"orig\n"
        _lop = {"op": "write", "path": "dataA",
                "prestate": {"kind": "file", "mode": 0o644, "size": len(_small), "payload": "0",
                             "sha256": hashlib.sha256(_small).hexdigest()}}
        ljr_fd = os.open(str(ljr), os.O_RDONLY | os.O_DIRECTORY)
        lroot_fd = os.open(str(lroot), os.O_RDONLY | os.O_DIRECTORY)
        _lmsg = ""
        try:
            _journal._restore_preimage(ljr_fd, ljr / "t1", lroot_fd, _lop)
            failures.append("_restore_preimage must refuse an oversized preimage at the recorded-size cap")
        except _journal.JournalError as exc:
            _lmsg = str(exc)
        finally:
            os.close(ljr_fd)
            os.close(lroot_fd)
        if "read cap" not in _lmsg:
            failures.append("_restore_preimage did not bound the preimage read by the recorded size "
                            "(failure was {!r}, expected a read-cap refusal)".format(_lmsg))
        checked += 1

        # (M) RESTORE-PATH POST-OPEN IDENTITY: the regular-file restore decides S_ISREG from the PRE-open
        #     lstat, then opens the name O_NOFOLLOW and ftruncate+rewrites it. O_NOFOLLOW refuses a symlink
        #     but NOT a hardlink or a regular-file swap raced in between the lstat and the open (both regular,
        #     so a post-open S_ISREG alone would not catch it). The fix re-fstats the OPENED fd and refuses
        #     (JournalError) unless it is the SAME object (S_ISREG + st_ino/st_dev) the lstat saw, mirroring
        #     the apply path's _verify_fd_prestate. Simulate the swap by making _lstat_at return a DECOY
        #     regular file's stat (a different inode) while the real name on disk is the victim: post-fix the
        #     identity mismatch is refused and the victim's bytes are intact; reverted (no post-open check)
        #     the victim is truncated and overwritten through the swapped-in inode, flipping both asserts red.
        mroot = tmp / "restoreswap" / "root"; mroot.mkdir(parents=True)
        mvictim = mroot / "dataA"; mvictim.write_bytes(b"VICTIM-INTACT")
        mdecoy = tmp / "restoreswap" / "decoy"; mdecoy.write_bytes(b"decoy")   # a DIFFERENT inode, regular
        mjr = tmp / "restoreswap" / "journal"; (mjr / "t1" / "preimages").mkdir(parents=True)
        _mpre = b"restored\n"
        (mjr / "t1" / "preimages" / "0").write_bytes(_mpre)
        _mop = {"op": "write", "path": "dataA",
                "prestate": {"kind": "file", "mode": 0o644, "size": len(_mpre), "payload": "0",
                             "sha256": hashlib.sha256(_mpre).hexdigest()}}
        _decoy_st = os.lstat(str(mdecoy))          # regular, but a DIFFERENT st_ino/st_dev than the victim
        _orig_lstat_at = _journal._lstat_at
        _journal._lstat_at = lambda pfd, name: _decoy_st
        mjr_fd = os.open(str(mjr), os.O_RDONLY | os.O_DIRECTORY)
        mroot_fd = os.open(str(mroot), os.O_RDONLY | os.O_DIRECTORY)
        _m_refused = False
        try:
            _journal._restore_preimage(mjr_fd, mjr / "t1", mroot_fd, _mop)
        except _journal.JournalError:
            _m_refused = True
        finally:
            _journal._lstat_at = _orig_lstat_at
            os.close(mjr_fd)
            os.close(mroot_fd)
        if not _m_refused:
            failures.append("_restore_preimage must refuse a regular-file/hardlink swap detected on the "
                            "opened fd (post-open identity check missing)")
        if mvictim.read_bytes() != b"VICTIM-INTACT":
            failures.append("_restore_preimage truncated/overwrote a swapped-in victim regular file")
        checked += 1

        # (N) FRAMES.LOG HARDLINK DEFENCE (codex round-6): a frames.log that is a HARD LINK to an out-of-tree
        #     victim regular file passes O_NOFOLLOW + S_ISREG (a hardlink IS a regular file), so pre-fix
        #     publish would APPEND its frame onto the victim's inode and recover's _truncate_log would
        #     FTRUNCATE it. The per-open st_nlink==1 identity check refuses a link count above 1 on the
        #     publish (append), read, AND truncate (recover) paths; reverted, publish rewrites and
        #     _truncate_log zeroes the victim, flipping the victim-intact assert red.
        nroot = tmp / "frameslink" / "root"; nroot.mkdir(parents=True)
        njr = tmp / "frameslink" / "journal"; (njr / "t1").mkdir(parents=True)
        nvictim = tmp / "frameslink" / "victim"; nvictim.write_bytes(b"VICTIM-INTACT")
        os.link(str(nvictim), str(njr / "t1" / "frames.log"))   # frames.log: a hard link to the victim
        njr_fd = os.open(str(njr), os.O_RDONLY | os.O_DIRECTORY)
        try:
            _pub_refused = False
            try:
                _journal.publish(njr_fd, njr / "t1", _journal.F_INTENT,
                                 {"txn": "t1", "header": {}, "ops": []})
            except _journal.JournalError:
                _pub_refused = True
            if not _pub_refused:
                failures.append("publish must refuse a hard-linked frames.log (st_nlink!=1), not append to "
                                "the out-of-tree victim")
            _tr_refused = False
            try:
                _journal._truncate_log(njr_fd, njr / "t1", 0)
            except _journal.JournalError:
                _tr_refused = True
            if not _tr_refused:
                failures.append("_truncate_log (recover) must refuse a hard-linked frames.log (st_nlink!=1), "
                                "not truncate the out-of-tree victim")
            _rd_msg = ""
            try:
                _journal.read_frames(njr_fd, njr / "t1")
                failures.append("read_frames must refuse a hard-linked frames.log (st_nlink!=1)")
            except _journal.JournalError as exc:
                _rd_msg = str(exc)
            if "hard link" not in _rd_msg:
                failures.append("read_frames refused a hard-linked frames.log for the wrong reason "
                                "(expected an st_nlink identity refusal, got {!r})".format(_rd_msg))
        finally:
            os.close(njr_fd)
        if nvictim.read_bytes() != b"VICTIM-INTACT":
            failures.append("a hard-linked frames.log was appended-to/truncated through the shared inode "
                            "(victim not intact)")
        checked += 1

        # (O) FRAMES.LOG EXCLUSIVE FIRST-CREATE (codex round-6): a full cutover creates frames.log with
        #     O_CREAT|O_EXCL in the fresh txn dir, so a pre-planted entry at that name is refused. Here that
        #     path is exercised indirectly by the crash-injection cutovers below (every cutover creates its
        #     frames.log exclusively); a direct pre-plant is not reachable because each cutover mints a fresh
        #     txn id whose dir is created by us. The st_nlink==1 check in (N) is the reopen-time identity
        #     guarantee that complements it. (P2) below now covers the exclusive-create DIRECTLY (finding 4).

        # (P) PRODUCT-FILE HARDLINK DEFENCE (codex round-8, finding 1): a product file (a root/data file the
        #     engine mutates) that is a HARD LINK to an out-of-tree victim passes O_NOFOLLOW + S_ISREG (a
        #     hardlink IS a regular file), so pre-fix capture_preimages accepted the nlink-2 target, apply_ops
        #     (ftruncate+write) mutated the victim through the shared inode, and _restore_preimage
        #     (ftruncate+rewrite) did the same. The st_nlink==1 product-file check on the OPENED fd (apply:
        #     _verify_fd_prestate; restore: the post-open identity check) and the capture-time early reject
        #     refuse a link count above 1; reverted, the victim's bytes are clobbered, flipping the
        #     victim-intact asserts red. This is the PRODUCT-FILE sibling of the frames.log defence in (N).
        _pw_bytes = b"VICTIM-INTACT"
        _pw_sha = hashlib.sha256(_pw_bytes).hexdigest()
        # (P-apply) apply_ops must REFUSE a hard-linked write target and leave the victim intact.
        aproot = tmp / "prodlink-apply" / "root"; aproot.mkdir(parents=True)
        avictim = tmp / "prodlink-apply" / "victim"; avictim.write_bytes(_pw_bytes)
        os.chmod(str(avictim), 0o644)
        os.link(str(avictim), str(aproot / "dataA"))          # dataA: a hard link to the out-of-tree victim
        _apply_op = {"op": "write", "path": "dataA",
                     "prestate": {"kind": "file", "mode": 0o644, "size": len(_pw_bytes), "payload": "0",
                                  "sha256": _pw_sha},
                     "poststate": {"content-sha256": hashlib.sha256(b"NEWDATA").hexdigest()}}
        aproot_fd = os.open(str(aproot), os.O_RDONLY | os.O_DIRECTORY)
        _apply_refused = False
        try:
            _journal.apply_ops(aproot_fd, [_apply_op], lambda _o: b"NEWDATA")
        except _journal.JournalError:
            _apply_refused = True
        finally:
            os.close(aproot_fd)
        if not _apply_refused:
            failures.append("apply_ops must refuse a hard-linked product file (st_nlink!=1), not write "
                            "through the shared inode to an out-of-tree victim")
        if avictim.read_bytes() != _pw_bytes:
            failures.append("apply_ops truncated/overwrote a hard-linked out-of-tree victim (product file)")
        checked += 1
        # (P-capture) capture_preimages must REFUSE a hard-linked write target (defence in depth).
        cproot = tmp / "prodlink-cap" / "root"; cproot.mkdir(parents=True)
        cvictim = tmp / "prodlink-cap" / "victim"; cvictim.write_bytes(_pw_bytes)
        os.chmod(str(cvictim), 0o644)
        os.link(str(cvictim), str(cproot / "dataA"))
        cjr = tmp / "prodlink-cap" / "journal"; (cjr / "t1").mkdir(parents=True)
        cproot_fd = os.open(str(cproot), os.O_RDONLY | os.O_DIRECTORY)
        cjr_fd = os.open(str(cjr), os.O_RDONLY | os.O_DIRECTORY)
        _cap_refused = False
        try:
            _journal.capture_preimages(cjr_fd, cjr / "t1", cproot_fd, [{"op": "write", "path": "dataA"}])
        except _journal.JournalError:
            _cap_refused = True
        finally:
            os.close(cproot_fd)
            os.close(cjr_fd)
        if not _cap_refused:
            failures.append("capture_preimages must refuse a hard-linked `write` target (st_nlink!=1) "
                            "before the transaction opens")
        if cvictim.read_bytes() != _pw_bytes:
            failures.append("capture_preimages disturbed a hard-linked out-of-tree victim")
        checked += 1
        # (P-restore) _restore_preimage must REFUSE a hard-linked target and leave the victim intact.
        rproot = tmp / "prodlink-restore" / "root"; rproot.mkdir(parents=True)
        rvictim = tmp / "prodlink-restore" / "victim"; rvictim.write_bytes(_pw_bytes)
        os.chmod(str(rvictim), 0o644)
        os.link(str(rvictim), str(rproot / "dataA"))
        rjr = tmp / "prodlink-restore" / "journal"; (rjr / "t1" / "preimages").mkdir(parents=True)
        _rpre = b"RESTORED-BYTES\n"
        (rjr / "t1" / "preimages" / "0").write_bytes(_rpre)
        _restore_op = {"op": "write", "path": "dataA",
                       "prestate": {"kind": "file", "mode": 0o644, "size": len(_rpre), "payload": "0",
                                    "sha256": hashlib.sha256(_rpre).hexdigest()}}
        rjr_fd = os.open(str(rjr), os.O_RDONLY | os.O_DIRECTORY)
        rproot_fd = os.open(str(rproot), os.O_RDONLY | os.O_DIRECTORY)
        _restore_refused = False
        try:
            _journal._restore_preimage(rjr_fd, rjr / "t1", rproot_fd, _restore_op)
        except _journal.JournalError:
            _restore_refused = True
        finally:
            os.close(rjr_fd)
            os.close(rproot_fd)
        if not _restore_refused:
            failures.append("_restore_preimage must refuse a hard-linked product file (st_nlink!=1), not "
                            "rewrite through the shared inode to an out-of-tree victim")
        if rvictim.read_bytes() != _pw_bytes:
            failures.append("_restore_preimage truncated/overwrote a hard-linked out-of-tree victim")
        checked += 1

        # (P2) FRAMES.LOG EXCLUSIVE FIRST-CREATE, DIRECT (codex round-8, finding 4): the (O) note said a
        #     pre-plant was "not reachable" because each cutover mints a fresh txn dir, so removing O_EXCL from
        #     _create_frames_excl left this self-test at exit 0 (the discrimination GAP). Cover it DIRECTLY:
        #     pre-plant a frames.log in a txn dir, then call _create_frames_excl in-process (so THIS self-test
        #     process, which imports _journal, catches the mutant). O_CREAT|O_EXCL must REFUSE the pre-existing
        #     entry (JournalError); reverted (O_EXCL dropped), the open succeeds, no JournalError is raised,
        #     and this flips red.
        xroot = tmp / "exclcreate" / "journal"; (xroot / "t1").mkdir(parents=True)
        (xroot / "t1" / "frames.log").write_bytes(b"PRE-PLANTED")     # a pre-existing entry at that name
        xjr_fd = os.open(str(xroot), os.O_RDONLY | os.O_DIRECTORY)
        _excl_refused = False
        try:
            _journal._create_frames_excl(xjr_fd, xroot / "t1")
        except _journal.JournalError:
            _excl_refused = True
        finally:
            os.close(xjr_fd)
        if not _excl_refused:
            failures.append("_create_frames_excl must refuse a pre-existing frames.log (O_CREAT|O_EXCL); a "
                            "dropped O_EXCL silently accepts a pre-planted log (finding 4)")
        checked += 1

        # (P3) CONTAINED-WALK CLEANUP-CLOSE GUARD (codex round-8, finding 8-2): the contained-walk cleanup
        #     loops (_open_parent / _open_dir_contained / ensure_journal_dirs) close several opened dir fds in
        #     a `finally`. A raw os.close there, when one close raised (EINTR/EIO), abandoned the REMAINING
        #     sibling fds (a leak) and let a raw OSError escape the finally. The guarded close
        #     (_journal._close_fd_quietly) swallows and continues so the walk COMPLETES and no sibling leaks.
        #     Inject the close(2) shape (P1, #378: the number is RELEASED, then the close raises) into a
        #     DEEP _open_parent walk (>=2 intermediate dirs => >=2 opened fds): post-fix _open_parent
        #     returns and the process fd count is unchanged; pre-fix the first raise aborts the loop, the
        #     second fd leaks, and the raw OSError escapes.
        def _w_case(label, after_walk=None):
            """Run the P3 check on a fresh tree and return (failure text or None, leak verdict, census
            detail); after_walk, when given, runs inside the censused action after the walk."""
            wroot = tmp / "walkclose" / label / "root"; (wroot / "a" / "b").mkdir(parents=True)
            (wroot / "a" / "b" / "dataA").write_bytes(b"x")
            wroot_fd = os.open(str(wroot), os.O_RDONLY | os.O_DIRECTORY)
            _w_real_close = os.close
            _w_state = {"n": 0}

            def _w_boom_close(fd):
                _w_state["n"] += 1
                if _w_state["n"] == 1:
                    _w_real_close(fd)                                        # released first (close(2))
                    raise OSError(5, "EIO (self-test injected, after release)")
                return _w_real_close(fd)

            _w = {"outcome": None}

            def _w_walk():
                _w_pfd = None
                try:
                    os.close = _w_boom_close
                    try:
                        _w_pfd, _w_name = _journal._open_parent(wroot_fd, "a/b/dataA")
                        _w["outcome"] = "returned"
                    except OSError:
                        _w["outcome"] = "raised"
                finally:
                    os.close = _w_real_close
                if _w_pfd is not None:
                    _w_real_close(_w_pfd)                    # real close so the test itself leaks nothing
                if after_walk is not None:
                    after_walk()

            # A (number, identity) pair census: a leaked sibling fd is a pair gained, and an unreadable
            # census FAILS this check (it once read as None and let the comparison be skipped).
            try:
                _w_leak_ok, _w_detail = _fd_leak_check(_w_walk)
            finally:
                os.close(wroot_fd)
            if _w["outcome"] == "returned" and _w_leak_ok is not False:
                return None, _w_leak_ok, _w_detail
            return ("_open_parent contained-walk cleanup must GUARD each close so a raising close "
                    "neither aborts the walk nor leaks a sibling fd (outcome={}, census {}; "
                    "finding 8-2)".format(_w["outcome"], _w_detail)), _w_leak_ok, _w_detail

        _w_failure, _w_verdict, _w_detail = _w_case("p3")
        if _w_failure is not None:
            failures.append(_w_failure)
        elif _w_verdict is None:
            cannot_evaluate.append("P3 walk-cleanup descriptor leak check (the walk itself returned): "
                                   + _w_detail)
        checked += 1

        # (P3b) THE LEAK CHECK ABOVE IS A PAIR CENSUS OF FIXED IDENTITIES THAT FAILS CLOSED: (i) a number
        #     closed and reopened on a different file, or (ii) on the same file with another access mode,
        #     between the censuses is a leak (a count is unchanged); (iii) a chmod of a kept descriptor is
        #     not; (iv) an injected EIO on the listing, on one descriptor's fstat, or on its F_GETFL makes
        #     the check fail naming the listing or the descriptor, never pass; (v) a missing listing
        #     cannot evaluate, never passes; (vi) EBADF alone reads as closed. On a host with no
        #     /proc/self/fd none of this can run: it is reported as cannot-evaluate, not as a failure.
        import fcntl
        if _fd_leak_check(lambda: None)[0] is None:
            cannot_evaluate.append("P3b and P3c descriptor census checks: this host has no /proc/self/fd")
        else:
            _c_a = tmp / "fdcensus-a"; _c_a.write_bytes(b"a")
            _c_b = tmp / "fdcensus-b"; _c_b.write_bytes(b"b")
            for _c_label, _c_second, _c_mode in (("another file", _c_b, os.O_RDONLY),
                                                 ("the same file with another access mode", _c_a, os.O_RDWR)):
                _c_fd = os.open(str(_c_a), os.O_RDONLY)
                _c_held = [_c_fd]

                def _c_reuse():
                    os.close(_c_held.pop())
                    _c_held.append(os.open(str(_c_second), _c_mode))   # lowest free number: the one just closed

                _c_ok, _c_detail = _fd_leak_check(_c_reuse)
                _c_same = _c_held == [_c_fd]
                for _c_value in _c_held:
                    os.close(_c_value)
                if not _c_same or _c_ok is not False:
                    failures.append("the descriptor leak check must see a number closed and reopened on {} "
                                    "(same number: {}, leak-free: {}, census {})".format(
                                        _c_label, _c_same, _c_ok, _c_detail))
                checked += 1

            _c_kept = os.open(str(_c_a), os.O_RDONLY)
            try:
                os.fchmod(_c_kept, 0o644)   # an explicit starting mode: the chmod below then changes the
                                            # permission bits whatever umask created the file
                _c_ok, _c_detail = _fd_leak_check(lambda: os.fchmod(_c_kept, 0o600))
                _c_changed = stat.S_IMODE(os.fstat(_c_kept).st_mode) == 0o600
            finally:
                os.close(_c_kept)
            if not _c_changed or _c_ok is not True:
                failures.append("a chmod of a kept descriptor changes no identity and must not read as a leak "
                                "(mode changed from 0644 to 0600: {}, leak-free: {}, census {})".format(
                                    _c_changed, _c_ok, _c_detail))
            checked += 1

            _c_real_listdir, _c_real_fstat, _c_real_fcntl = os.listdir, os.fstat, fcntl.fcntl
            _c_probe = os.open(str(_c_a), os.O_RDONLY)

            def _c_errno_listdir(code):
                def _listdir(path=".", *args):
                    if str(path) == "/proc/self/fd":
                        raise OSError(code, "self-test injected on the descriptor listing")
                    return _c_real_listdir(path, *args)
                return _listdir

            def _c_errno_fstat(code):
                def _fstat(fd, *args):
                    if fd == _c_probe:
                        raise OSError(code, "self-test injected on descriptor {}".format(fd))
                    return _c_real_fstat(fd, *args)
                return _fstat

            def _c_eio_fcntl(fd, cmd, *args):
                if fd == _c_probe and cmd == fcntl.F_GETFL:
                    raise OSError(5, "self-test injected on the F_GETFL of descriptor {}".format(fd))
                return _c_real_fcntl(fd, cmd, *args)

            _c_results = {}
            for _c_label, _c_listdir, _c_fstat, _c_fcntl in (
                    ("listing EIO", _c_errno_listdir(5), _c_real_fstat, _c_real_fcntl),
                    ("listing ENOENT", _c_errno_listdir(2), _c_real_fstat, _c_real_fcntl),
                    ("fstat EIO", _c_real_listdir, _c_errno_fstat(5), _c_real_fcntl),
                    ("F_GETFL EIO", _c_real_listdir, _c_real_fstat, _c_eio_fcntl),
                    ("fstat EBADF", _c_real_listdir, _c_errno_fstat(9), _c_real_fcntl)):
                os.listdir, os.fstat, fcntl.fcntl = _c_listdir, _c_fstat, _c_fcntl
                try:
                    _c_results[_c_label] = _fd_leak_check(lambda: None)
                finally:
                    os.listdir, os.fstat, fcntl.fcntl = _c_real_listdir, _c_real_fstat, _c_real_fcntl
            os.close(_c_probe)
            _c_list_ok, _c_list_detail = _c_results["listing EIO"]
            _c_gone_ok, _c_gone_detail = _c_results["listing ENOENT"]
            _c_badf_ok, _c_badf_detail = _c_results["fstat EBADF"]
            if _c_list_ok is not False or "/proc/self/fd" not in _c_list_detail:
                failures.append("an unreadable descriptor listing must FAIL the leak check naming the listing, "
                                "never pass it (leak-free: {}, detail: {})".format(_c_list_ok, _c_list_detail))
            if _c_gone_ok is not None or "no /proc/self/fd" not in _c_gone_detail:
                failures.append("a missing descriptor listing must leave the leak check unable to evaluate, "
                                "never pass it (leak-free: {}, detail: {})".format(_c_gone_ok, _c_gone_detail))
            for _c_label in ("fstat EIO", "F_GETFL EIO"):
                _c_ok, _c_detail = _c_results[_c_label]
                if _c_ok is not False or "descriptor {}:".format(_c_probe) not in _c_detail:
                    failures.append("an injected {} must FAIL the leak check naming descriptor {} (leak-free: "
                                    "{}, detail: {})".format(_c_label, _c_probe, _c_ok, _c_detail))
            if _c_badf_ok is not True:
                failures.append("an fstat EBADF reads as a closed descriptor and must not fail an unchanged "
                                "census (detail: {})".format(_c_badf_detail))
            checked += 1

            # (P3c) THE P3 CHECK ITSELF FAILS CLOSED, not only the helper it calls: run P3's own code once
            #     under an injected listing EIO and once with a number closed and reopened on another file
            #     inside the censused walk; each must report P3's failure. Reverting P3 to a count that
            #     skips an unreadable listing, or to any count, fails here.
            os.listdir = _c_errno_listdir(5)
            try:
                _c_p3_failure, _c_p3_verdict, _c_p3_detail = _w_case("p3c-listing")
            finally:
                os.listdir = _c_real_listdir
            if _c_p3_failure is None or "/proc/self/fd" not in _c_p3_failure:
                failures.append("the P3 walk-cleanup check must FAIL under an unreadable descriptor listing, "
                                "naming it (verdict: {}, detail: {})".format(_c_p3_verdict, _c_p3_detail))
            checked += 1
            _c_held = [os.open(str(_c_a), os.O_RDONLY)]

            def _c_p3_reuse():
                os.close(_c_held.pop())
                _c_held.append(os.open(str(_c_b), os.O_RDONLY))

            _c_p3_failure, _c_p3_verdict, _c_p3_detail = _w_case("p3c-reuse", _c_p3_reuse)
            for _c_value in _c_held:
                os.close(_c_value)
            if _c_p3_failure is None:
                failures.append("the P3 walk-cleanup check must FAIL when a number is closed and reopened on "
                                "another file inside the walk (verdict: {}, detail: {})".format(
                                    _c_p3_verdict, _c_p3_detail))
            checked += 1

        # (F2) FIX #3 OWNERSHIP-CHECKED RELEASE: a lock NOT owned by this process is never unlinked.
        jr2 = tmp / "foreignlock" / JOURNAL_REL
        jr2.mkdir(parents=True)
        (jr2 / "lock").write_bytes(json.dumps(
            {"uid": os.getuid(), "pid": os.getpid(), "session": "foreign", "pid-start": "not-ours",
             "utc": "2026-01-01T00:00:00Z"}, sort_keys=True).encode())
        _journal.release_lock(jr2)
        if not (jr2 / "lock").exists():
            failures.append("release_lock must never delete a lock this process does not own")
        checked += 1

        # (F3) FIX #3 CLAIM: recover claims an ABSENT lock before touching txns and releases it after the
        #      txn reaches a terminal state.
        aroot = _build_case_root(tmp / "absentlock" / "root", "flat-files")
        astaged = _build_staged(tmp / "absentlock" / "staged", "flat-files")
        an = len(_CASES["flat-files"]["ops"])
        _run(["cutover", "--root", str(aroot), "--staged", str(astaged), "--unit", _SELFTEST_UNIT],
             kill="after-apply-{}".format(max(0, an - 2)))  # crash mid-apply: an OPEN txn plus a stale lock
        (aroot / JOURNAL_REL / "lock").unlink()             # remove the lock: recover must claim the absent one
        if _run(["recover", "--root", str(aroot)]) != 0:
            failures.append("recover must claim an absent lock and recover the open txn (exit 0)")
        if (aroot / JOURNAL_REL / "lock").exists():
            failures.append("recover must release the lock it claimed after reaching a terminal state")
        checked += 1

        # (J) FIX #4: a rollback that ITSELF fails must not release the lock or claim "rolled back". A plan
        #     whose apply fails (a duplicate create) triggers rollback; an injected preimage-restore failure
        #     leaves the journal NON-TERMINAL. do_cutover must retain the lock, leave the txn open, exit 2,
        #     and never report a completed rollback.
        rbroot = _build_case_root(tmp / "rbfail" / "root", "flat-files")
        rbstaged = tmp / "rbfail" / "staged"
        (rbstaged / "payload").mkdir(parents=True)
        (rbstaged / "quiescence.ok").write_text("ok\n", encoding="utf-8")
        (rbstaged / "payload" / "dupe").write_bytes(b"dup\n")
        (rbstaged / "plan.json").write_text(json.dumps({"ops": [
            {"op": "create", "path": "dupe", "mode": 0o644},
            {"op": "create", "path": "dupe", "mode": 0o644}]}), encoding="utf-8")
        orig_restore = _journal._restore_preimage

        def _boom(*_a, **_k):
            raise _journal.JournalError("injected preimage-restore failure")

        buf = io.StringIO()
        _journal._restore_preimage = _boom
        try:
            with redirect_stderr(buf):
                rc = do_cutover(Path(rbroot).resolve(), rbstaged.resolve(), _SELFTEST_UNIT)
        finally:
            _journal._restore_preimage = orig_restore
        jr = Path(rbroot) / JOURNAL_REL
        nonterminal = False
        _jr_fd = _journal.open_journal_root_from_path(rbroot, JOURNAL_REL)
        try:
            for td in _txn_dirs(_jr_fd, jr):
                try:
                    if not _journal.is_terminal(_jr_fd, td):
                        nonterminal = True
                except _journal.JournalError:
                    nonterminal = True
        finally:
            os.close(_jr_fd)
        if rc != 2:
            failures.append("fix4: do_cutover on a failed rollback must exit 2")
        if not (jr / "lock").exists():
            failures.append("fix4: do_cutover must RETAIN the lock when the rollback itself failed")
        if not nonterminal:
            failures.append("fix4: a failed rollback must leave the journal non-terminal")
        if "rolled back" in buf.getvalue():
            failures.append("fix4: a failed rollback must not be reported as 'rolled back'")
        _journal.release_lock(jr)                           # clean up the lock we deliberately left retained
        checked += 1

        # (K) FIX #2: a mismatched-txn terminal frame (a stray/crafted frame) fails closed (exit 2). Both
        #     frames are checksum-valid; recovery rejects the disagreement rather than trusting it.
        mroot = _build_case_root(tmp / "mismatch" / "root", "flat-files")
        mtxn = mroot / JOURNAL_REL / "sometxn"
        mtxn.mkdir(parents=True)
        _mjr = _journal.open_journal_root_from_path(mroot, JOURNAL_REL)
        try:
            _journal.publish(_mjr, mtxn, _journal.F_INTENT, {"txn": "A", "header": {}, "ops": []})
            _journal.publish(_mjr, mtxn, _journal.F_COMPLETE, {"txn": "B"})
        finally:
            os.close(_mjr)
        if _run(["recover", "--root", str(mroot)]) != 2:
            failures.append("fix2: a mismatched-txn terminal frame must fail closed (exit 2)")
        checked += 1

        # (L) C2 accepted-sequence state machine: sequences the OLD ad-hoc checks let through are now
        #     rejected by the explicit accepted-sequence set, from the SAME validator recover() and
        #     is_terminal() use. TWO NULL-TXN INTENTs (the old `intent_txn is not None` sentinel missed
        #     them) and RC-BEFORE-RIP (the old check only required RIP "somewhere", never before RC).
        for label, frames_spec in (
                ("two null-txn INTENTs",
                 [(_journal.F_INTENT, {"txn": None, "header": {}, "ops": []}),
                  (_journal.F_INTENT, {"txn": None, "header": {}, "ops": []})]),
                ("RC before RIP",
                 [(_journal.F_INTENT, {"txn": "A", "header": {}, "ops": []}),
                  (_journal.F_RC, {"txn": "A"}),
                  (_journal.F_RIP, {"txn": "A"})])):
            stxn = tmp / "c2" / label.replace(" ", "_")
            stxn.mkdir(parents=True)
            _sjr = os.open(str(stxn.parent), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                for ftype, obj in frames_spec:
                    _journal.publish(_sjr, stxn, ftype, obj)
                try:
                    _journal.classify_state(_sjr, stxn)
                    failures.append("C2: {} must be rejected by the state machine".format(label))
                except _journal.JournalError:
                    pass
            finally:
                os.close(_sjr)
            checked += 1
        # is_terminal invokes the SAME validator (C2): an INTENT then RC (no preceding RIP) is not an
        # accepted sequence, so is_terminal fails closed there too, classifying identically to recover.
        itxn = tmp / "c2-isterm"
        itxn.mkdir(parents=True)
        _ijr = os.open(str(itxn.parent), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            _journal.publish(_ijr, itxn, _journal.F_INTENT, {"txn": "A", "header": {}, "ops": []})
            _journal.publish(_ijr, itxn, _journal.F_RC, {"txn": "A"})
            try:
                _journal.is_terminal(_ijr, itxn)
                failures.append("C2: is_terminal must reject an invalid frame sequence (same validator)")
            except _journal.JournalError:
                pass
        finally:
            os.close(_ijr)
        checked += 1

        # (M) C3: COMPLETE means the poststate was installed. A staged payload whose bytes do NOT match the
        #     INTENT poststate content-sha256 (the staged tree changed after planning) must FAIL CLOSED and
        #     roll back to the prestate, never publishing a false COMPLETE.
        c3root = _build_case_root(tmp / "c3" / "root", "flat-files")   # has dataA = old-A\n
        c3jr = c3root / JOURNAL_REL
        c3jr.mkdir(parents=True, exist_ok=True)
        c3fd = os.open(str(c3root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        c3jrfd = _journal.open_journal_root_fd(c3fd, JOURNAL_REL)
        try:
            planned = {"op": "write", "path": "dataA",
                       "poststate": {"kind": "file",
                                     "content-sha256": hashlib.sha256(b"PLANNED-A\n").hexdigest()}}
            pre3 = _snapshot(c3root)
            try:
                _journal.run_transaction(c3fd, c3jrfd, c3jr, "c3txn", {"unit": "x", "kind": "cutover"},
                                         [planned], lambda op: b"MUTATED-A\n", session_id="c3")
                failures.append("C3: a staged/INTENT digest mismatch must raise (no false COMPLETE)")
            except _journal.JournalError:
                pass
            ftypes = [t for t, _ in _journal.read_frames(c3jrfd, c3jr / "c3txn")[0]]
            if _journal.F_COMPLETE in ftypes:
                failures.append("C3: a digest mismatch must NEVER publish COMPLETE")
            if _snapshot(c3root) != pre3:
                failures.append("C3: a digest mismatch must roll back to the prestate exactly")
        finally:
            os.close(c3jrfd)
            os.close(c3fd)
        checked += 1

        # (N) C4: a PRE-INTENT / capture-phase failure (a write op on an absent path fails in
        #     capture_preimages, before any INTENT) reports 'aborted before opening', NOT 'rolled back',
        #     and RELEASES the lock (is_terminal would have read True on the no-INTENT journal and falsely
        #     claimed a rollback).
        c4root = _build_case_root(tmp / "c4" / "root", "flat-files")
        c4staged = tmp / "c4" / "staged"
        (c4staged / "payload").mkdir(parents=True)
        (c4staged / "quiescence.ok").write_text("ok\n", encoding="utf-8")
        (c4staged / "payload" / "ghost").write_bytes(b"nope\n")
        (c4staged / "plan.json").write_text(json.dumps({"ops": [{"op": "write", "path": "ghost"}]}),
                                            encoding="utf-8")
        buf4 = io.StringIO()
        with redirect_stderr(buf4):
            rc4 = do_cutover(c4root.resolve(), c4staged.resolve(), _SELFTEST_UNIT)
        out4 = buf4.getvalue()
        if rc4 != 2:
            failures.append("C4: a pre-INTENT capture failure must exit 2")
        if (c4root / JOURNAL_REL / "lock").exists():
            failures.append("C4: a pre-INTENT failure must RELEASE the lock")
        if "aborted before opening" not in out4:
            failures.append("C4: a pre-INTENT failure must report 'aborted before opening'")
        if "rolled back" in out4:
            failures.append("C4: a pre-INTENT failure must NOT be reported as rolled back")
        checked += 1

        # (O) C1: reconcile_and_claim_stale never unlinks a live current lock. Seed a LIVE lock owned by THIS
        #     process, then attempt a stale-break: it re-reads the current owner under the arbitration lock,
        #     finds it live, and refuses (possibly-live), leaving the live lock intact. The old code
        #     re-confirmed the STALE owner and would have unlinked whatever lock was there (the race).
        c1jr = tmp / "c1" / JOURNAL_REL
        c1jr.mkdir(parents=True)
        c1fd = os.open(str(tmp / "c1"), os.O_RDONLY | os.O_DIRECTORY)
        c1jrfd = _journal.open_journal_root_fd(c1fd, JOURNAL_REL)
        try:
            _journal.acquire_lock(c1jr, session_id="live-holder")
            res1 = _journal.reconcile_and_claim_stale(c1jr, c1jrfd, c1fd, session_id="recover")
            if res1 != "possibly-live":
                failures.append("C1: reconcile_and_claim_stale must report possibly-live for a live lock")
            if not (c1jr / "lock").exists():
                failures.append("C1: reconcile_and_claim_stale must NEVER unlink a live current lock")
            owner1 = _journal.read_lock_owner(c1jr)
            if not (owner1 and owner1.get("pid") == os.getpid()):
                failures.append("C1: the live current lock owner must be left unchanged")
            _journal.release_lock(c1jr)
        finally:
            os.close(c1jrfd)
            os.close(c1fd)
        checked += 1

        # (O2) F3 (round-10): reconcile_and_claim_stale refuses a MULTIPLY-LINKED arbitration inode. A
        #      hardlinked <journal>/lock.break (st_nlink > 1) is a second name for the same inode, so a
        #      foreign flock holder on the other name could block the LOCK_EX indefinitely and wedge
        #      stale-lock recovery. The nlink==1 guard (class-consistent with the frames.log/product-file
        #      write-path nlink checks) fires right after the open, before flock/owner-read, so it refuses
        #      with a JournalError. Reverting the guard lets the break proceed (no live lock -> "acquired"),
        #      flipping this red.
        f3root = tmp / "f3-hardlink-lockbreak"
        f3jr = f3root / JOURNAL_REL
        f3jr.mkdir(parents=True)
        (f3jr / "lock.break").write_bytes(b"")               # a regular arbitration file...
        os.link(str(f3jr / "lock.break"), str(f3root / "evil-hardlink"))  # ...with a SECOND hard link
        f3fd = os.open(str(f3root), os.O_RDONLY | os.O_DIRECTORY)
        f3jrfd = _journal.open_journal_root_fd(f3fd, JOURNAL_REL)
        try:
            try:
                _journal.reconcile_and_claim_stale(f3jr, f3jrfd, f3fd, session_id="recover")
                failures.append("F3: reconcile_and_claim_stale must refuse a hardlinked (nlink>1) lock.break")
            except _journal.JournalError as exc:
                if "hard link" not in str(exc):
                    failures.append("F3: the hardlinked-lock.break refusal must name the hard-link count "
                                    "(got {!r})".format(str(exc)))
            if (f3jr / "lock").exists():
                failures.append("F3: a refused hardlinked-lock.break break must NOT acquire a fresh lock")
        finally:
            os.close(f3jrfd)
            os.close(f3fd)
        checked += 1

        # (O3) F4 (round-12): read_lock_owner refuses a MULTIPLY-LINKED `lock` inode, class-consistent with
        #      the frames.log/product-file/lock.break nlink==1 identity guards. A `lock` hardlinked to an
        #      out-of-tree victim (st_nlink > 1) passes O_NOFOLLOW + S_ISREG (a hardlink is a regular file,
        #      not the symlink O_NOFOLLOW catches), so pre-fix it was read through the victim's inode. The
        #      nlink==1 guard fires right after the fstat, before the size/JSON read, refusing with a
        #      JournalError that names the link count; reverting it lets the hardlinked lock be read. A
        #      singly-linked lock (nlink==1) is still read normally, so the guard does not over-reject.
        f4root = tmp / "f4-hardlink-lock"
        f4jr = f4root / JOURNAL_REL
        f4jr.mkdir(parents=True)
        _f4_owner = {"uid": os.getuid(), "pid": os.getpid(), "session": "s",
                     "pid-start": _journal._pid_start(os.getpid()),
                     "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        (f4jr / "lock").write_text(json.dumps(_f4_owner, sort_keys=True), encoding="utf-8")
        os.link(str(f4jr / "lock"), str(f4root / "evil-lock-hardlink"))   # a SECOND hard link -> nlink==2
        try:
            _journal.read_lock_owner(f4jr)
            failures.append("F4: read_lock_owner must refuse a hardlinked (nlink>1) lock")
        except _journal.JournalError as exc:
            if "hard link" not in str(exc):
                failures.append("F4: the hardlinked-lock refusal must name the hard-link count "
                                "(got {!r})".format(str(exc)))
        # regression: a singly-linked lock (the normal case) is still read, so the guard does not over-reject.
        f4ok = tmp / "f4-single-lock"
        f4okjr = f4ok / JOURNAL_REL
        f4okjr.mkdir(parents=True)
        (f4okjr / "lock").write_text(json.dumps(_f4_owner, sort_keys=True), encoding="utf-8")
        if _journal.read_lock_owner(f4okjr) is None:
            failures.append("F4: read_lock_owner must still read a singly-linked lock (no over-reject)")
        checked += 1

        # (P) C7: an unknown --unit (not a connected component of the crosswalk) is REJECTED before locking
        #     (exit 2), leaving no journal lock behind.
        ukroot = _build_case_root(tmp / "unknown-unit" / "root", "flat-files")
        ukstaged = _build_staged(tmp / "unknown-unit" / "staged", "flat-files")
        if _run(["cutover", "--root", str(ukroot), "--staged", str(ukstaged),
                 "--unit", "no-such-component"]) != 2:
            failures.append("C7: an unknown --unit must be rejected (exit 2)")
        if (ukroot / JOURNAL_REL / "lock").exists():
            failures.append("C7: an unknown --unit must be rejected BEFORE locking")
        checked += 1

        # (Q) codex hardening: _open_root_fd binds the adopter root with O_NOFOLLOW, so a root whose final
        #     component is a symlink is refused rather than followed off-tree; a real directory still opens.
        realdir = tmp / "nofollow" / "real"
        realdir.mkdir(parents=True)
        linkdir = tmp / "nofollow" / "link"
        os.symlink(str(realdir), str(linkdir))
        try:
            os.close(_open_root_fd(linkdir))
            failures.append("codex: _open_root_fd must refuse a symlinked root (O_NOFOLLOW)")
        except OSError:
            pass
        os.close(_open_root_fd(realdir))
        checked += 1

        # (R) FIX #1 directory-mode DURABILITY: crash a rollback's directory recreation immediately AFTER
        #     its exact mode is set and the directory's OWN fd is fsync'd (the durability point, a kill that
        #     exists only on the fixed durable path). A fresh recover must still land the exact prestate
        #     mode, terminal and idempotent. Without the durable dir-fsync the kill point is absent and the
        #     injected recover never dies (rc != 137), so this fails closed against a regression.
        old_umask = os.umask(0o022)
        try:
            case = "mode-remove"
            pre, _post = baselines[case]
            nops = len(_CASES[case]["ops"])
            mid = "after-apply-{}".format(nops - 2)
            iroot = _build_case_root(tmp / "dir-durable" / "root", case)
            istaged = _build_staged(tmp / "dir-durable" / "staged", case)
            if _run(["cutover", "--root", str(iroot), "--staged", str(istaged), "--unit", _SELFTEST_UNIT],
                    kill=mid) != 137:
                failures.append("dir-durable: setup cutover expected to die at {}".format(mid))
            elif _run(["recover", "--root", str(iroot)], kill="torn-dirsync:1") != 137:
                failures.append("dir-durable: recover expected to die AFTER the dir-mode durability fsync "
                                "(torn-dirsync:1); the durable dir-fsync path is missing")
            else:
                if _run(["recover", "--root", str(iroot)]) != 0:
                    failures.append("dir-durable: clean recover expected exit 0")
                if _run(["recover", "--root", str(iroot)]) != 0:
                    failures.append("dir-durable: second recover (idempotency) expected exit 0")
                if _snapshot(iroot) != pre:
                    failures.append("dir-durable: recover must land the recreated directory's exact durable "
                                    "prestate mode")
                elif not _all_terminal(iroot):
                    failures.append("dir-durable: journal not terminal after recovery")
            checked += 1
        finally:
            os.umask(old_umask)

        # (U) FIX #8: through the REAL CLI, a symlinked --root is REFUSED (exit 2), not followed. main keeps
        #     an unresolved abspath so _open_root_fd's O_NOFOLLOW refuses the symlinked final component; an
        #     early resolve() would have followed it off-tree.
        ureal = _build_case_root(tmp / "cli-nofollow" / "real", "flat-files")
        ustg = _build_staged(tmp / "cli-nofollow" / "staged", "flat-files")
        ulink = tmp / "cli-nofollow" / "link"
        os.symlink(str(ureal), str(ulink))
        if _run(["cutover", "--root", str(ulink), "--staged", str(ustg), "--unit", _SELFTEST_UNIT]) != 2:
            failures.append("fix8: a symlinked --root must be refused at the CLI (exit 2)")
        if (ureal / JOURNAL_REL / "lock").exists():
            failures.append("fix8: a refused symlinked root must not leave a journal lock")
        checked += 1

        # (V) HARDENING: _verify_staged_digest rejects a missing / non-string / uppercase / non-64-hex
        #     expected digest immediately (never a silent skip that would install an undescribed payload);
        #     a well-formed matching digest still passes.
        for bad in ({"kind": "file"}, {"kind": "file", "content-sha256": None},
                    {"kind": "file", "content-sha256": "A" * 64},
                    {"kind": "file", "content-sha256": "zz"}):
            try:
                _journal._verify_staged_digest({"path": "x", "poststate": bad}, b"data")
                failures.append("hardening: a malformed poststate content-sha256 ({!r}) must raise"
                                .format(bad))
            except _journal.JournalError:
                pass
        _journal._verify_staged_digest(
            {"path": "x", "poststate": {"kind": "file",
                                        "content-sha256": hashlib.sha256(b"data").hexdigest()}}, b"data")
        checked += 1

        # (W) HARDENING: a non-dict lock JSON fails closed in read_lock_owner (never an AttributeError in
        #     owner_confirmed_dead / _owner_is_current); a symlinked lock.break is refused by O_NOFOLLOW.
        wjr = tmp / "nondict-lock" / JOURNAL_REL
        wjr.mkdir(parents=True)
        (wjr / "lock").write_bytes(b"[1, 2, 3]")            # a JSON array, not an object
        try:
            _journal.read_lock_owner(wjr)
            failures.append("hardening: a non-dict lock JSON must fail closed (JournalError)")
        except _journal.JournalError:
            pass
        ajr = tmp / "arb-symlink" / JOURNAL_REL
        ajr.mkdir(parents=True)
        os.symlink(str(tmp / "arb-symlink" / "elsewhere"), str(ajr / "lock.break"))
        awfd = os.open(str(tmp / "arb-symlink"), os.O_RDONLY | os.O_DIRECTORY)
        awjrfd = _journal.open_journal_root_fd(awfd, JOURNAL_REL)
        try:
            _journal.reconcile_and_claim_stale(ajr, awjrfd, awfd, session_id="recover")
            failures.append("hardening: a symlinked lock.break must be refused (O_NOFOLLOW, fail-closed)")
        except _journal.JournalError:
            pass
        finally:
            os.close(awjrfd)
            os.close(awfd)
        checked += 1

        # (B2) malformed lock identity fails closed to possibly-live (spec 1262 to 1265): a valid JSON
        #      object with a LIVE pid but a NON-STRING truthy pid-start (e.g. 1), or a BOOLEAN pid (bool is
        #      an int subclass), must NEVER read as confirmed-dead, which would let recovery unlink a LIVE
        #      owner's lock. owner_confirmed_dead defensively returns False even handed the malformed dict;
        #      read_lock_owner rejects the malformed lock (JournalError); and recover leaves it in place.
        live_pid = os.getpid()
        if _journal.owner_confirmed_dead(
                {"uid": os.getuid(), "pid": live_pid, "pid-start": 1, "session": "x"}):
            failures.append("B2: a live pid with a non-string pid-start must read as possibly-live (never seized)")
        if _journal.owner_confirmed_dead({"uid": os.getuid(), "pid": True, "pid-start": ""}):
            failures.append("B2: a boolean pid must read as possibly-live (never seized)")
        b2root = tmp / "malformed-lock"
        b2jr = b2root / JOURNAL_REL
        b2jr.mkdir(parents=True)
        (b2jr / "lock").write_bytes(json.dumps(
            {"uid": os.getuid(), "pid": live_pid, "pid-start": 1, "session": "x"}).encode())
        try:
            _journal.read_lock_owner(b2jr)
            failures.append("B2: a lock with a non-string pid-start must fail closed (JournalError)")
        except _journal.JournalError:
            pass
        if _run(["recover", "--root", str(b2root)]) == 0:
            failures.append("B2: recover over a malformed live lock must not report success")
        if not (b2jr / "lock").exists():
            failures.append("B2: recover must NEVER unlink a malformed (possibly-live) lock")
        checked += 1

        # (B2b) FIX F1: pid-start must be EMPTY or the canonical /proc decimal start time. A live pid with a
        #       truthy STRING pid-start that is NOT a decimal (garbage, or whitespace-padded) would otherwise
        #       differ from the real start time and read as CONFIRMED-DEAD, seizing a LIVE owner's lock. It
        #       must read possibly-live: owner_confirmed_dead returns False on the malformed dict, read_lock_
        #       owner rejects the lock (JournalError), and recover leaves it in place. An EMPTY pid-start with
        #       a live pid stays possibly-live (the disclosed non-Linux/unreadable case).
        for bad_start in ("garbage", " 12345 ", "12 34", "0x1f"):
            if _journal.owner_confirmed_dead(
                    {"uid": os.getuid(), "pid": live_pid, "pid-start": bad_start, "session": "x"}):
                failures.append("B2b: a live pid with a non-decimal pid-start ({!r}) must read as "
                                "possibly-live (never seized)".format(bad_start))
        if _journal.owner_confirmed_dead({"uid": os.getuid(), "pid": live_pid, "pid-start": "", "session": "x"}):
            failures.append("B2b: an empty pid-start with a live pid must stay possibly-live (never seized)")
        b2broot = tmp / "malformed-lock-str"
        b2bjr = b2broot / JOURNAL_REL
        b2bjr.mkdir(parents=True)
        (b2bjr / "lock").write_bytes(json.dumps(
            {"uid": os.getuid(), "pid": live_pid, "pid-start": "garbage", "session": "x"}).encode())
        try:
            _journal.read_lock_owner(b2bjr)
            failures.append("B2b: a lock with a non-decimal pid-start must fail closed (JournalError)")
        except _journal.JournalError:
            pass
        if _run(["recover", "--root", str(b2broot)]) == 0:
            failures.append("B2b: recover over a malformed-pid-start live lock must not report success")
        if not (b2bjr / "lock").exists():
            failures.append("B2b: recover must NEVER unlink a malformed (possibly-live) lock")
        checked += 1

        # (B2c) FIX F2: acquire_lock publishes via a direct O_CREAT|O_EXCL|O_WRONLY open; a SECOND concurrent
        #       acquire against the same journal root fails closed (FileExistsError -> JournalError), proving
        #       the O_EXCL create is the mutual-exclusion point (one open transaction at a time).
        xjr = tmp / "dup-acquire" / JOURNAL_REL
        xjr.mkdir(parents=True)
        _journal.acquire_lock(xjr, session_id="first")
        try:
            _journal.acquire_lock(xjr, session_id="second")
            failures.append("B2c: a second concurrent acquire must fail closed (JournalError)")
        except _journal.JournalError:
            pass
        _journal.release_lock(xjr)
        checked += 1

        # (B2d) COMPLETE owner-identity validation (spec 1262: UID, PID, session, and UTC): the FULL owner
        #       record is validated BEFORE any liveness call, so NO malformed field can let a LIVE owner read
        #       as confirmed-dead and be seized (possibly-live-never-seized, spec 1262 to 1265). Each variant
        #       below carries a LIVE pid yet must (i) read possibly-live via owner_confirmed_dead, (ii) fail
        #       closed in read_lock_owner (JournalError), and (iii) never be seized by recover (exit != 0, the
        #       lock left in place): (a) an OVERLONG/out-of-range decimal pid-start ("9"*1000) that the old
        #       unbounded ^[0-9]+$ gate accepted and that, differing from the real /proc start time, read as
        #       confirmed-DEAD and seized a live owner; (b) a missing or empty session; (c) a missing or empty
        #       utc; (d) a non-int/boolean pid. real_start is this live process's genuine canonical start (or
        #       "" off Linux), so (b) and (c) are otherwise well-formed and isolate the session/utc defect.
        real_start = _journal._pid_start(live_pid)          # the genuine canonical start (or "" off Linux)
        base_utc = "2026-01-01T00:00:00Z"
        malformed_owners = [
            ("overlong-pid-start",
             {"uid": os.getuid(), "pid": live_pid, "pid-start": "9" * 1000, "session": "x", "utc": base_utc}),
            ("empty-session",
             {"uid": os.getuid(), "pid": live_pid, "pid-start": real_start, "session": "", "utc": base_utc}),
            ("missing-session",
             {"uid": os.getuid(), "pid": live_pid, "pid-start": real_start, "utc": base_utc}),
            ("empty-utc",
             {"uid": os.getuid(), "pid": live_pid, "pid-start": real_start, "session": "x", "utc": ""}),
            ("missing-utc",
             {"uid": os.getuid(), "pid": live_pid, "pid-start": real_start, "session": "x"}),
            ("boolean-pid",
             {"uid": os.getuid(), "pid": True, "pid-start": "", "session": "x", "utc": base_utc}),
            ("non-int-pid",
             {"uid": os.getuid(), "pid": "1234", "pid-start": "", "session": "x", "utc": base_utc}),
        ]
        for label, owner in malformed_owners:
            if _journal.owner_confirmed_dead(owner):
                failures.append("B2d/{}: a live owner with a malformed identity must read possibly-live "
                                "(never seized)".format(label))
        for idx, (label, owner) in enumerate(malformed_owners):
            mroot = tmp / ("malformed-owner-{}".format(idx))
            mjr = mroot / JOURNAL_REL
            mjr.mkdir(parents=True)
            (mjr / "lock").write_bytes(json.dumps(owner, sort_keys=True).encode())
            try:
                _journal.read_lock_owner(mjr)
                failures.append("B2d/{}: read_lock_owner must fail closed on a malformed lock "
                                "(JournalError)".format(label))
            except _journal.JournalError:
                pass
            if _run(["recover", "--root", str(mroot)]) == 0:
                failures.append("B2d/{}: recover over a malformed live lock must not report success"
                                .format(label))
            if not (mjr / "lock").exists():
                failures.append("B2d/{}: recover must NEVER unlink a malformed (possibly-live) lock"
                                .format(label))
        checked += 1

        # (B2e) FIX C2: a numeric identity field OUT OF RANGE must fail closed WITHOUT crashing, where the
        #       old code let an uncaught exception escape. (a) A pid-start past CPython's ~4300-digit int()
        #       conversion limit ("9"*5000) made _is_canonical_pid_start raise ValueError (the "int() cannot
        #       fail" comment was false), crashing read_lock_owner and owner_confirmed_dead. (b) An ENORMOUS
        #       pid larger than pid_t made os.kill raise OverflowError, uncaught. Both must now read
        #       possibly-live (owner_confirmed_dead False) and never crash; the overlong pid-start also fails
        #       closed in read_lock_owner (JournalError); and recover never seizes the live lock.
        overlong = "9" * 5000                               # past the ~4300-digit int() conversion limit
        enormous_pid = 1 << 70                              # far larger than any pid_t: os.kill raises OverflowError
        c2_owners = [
            ("overlong-pid-start-5000",
             {"uid": os.getuid(), "pid": live_pid, "pid-start": overlong, "session": "x", "utc": base_utc}),
            ("enormous-pid",
             {"uid": os.getuid(), "pid": enormous_pid, "pid-start": "", "session": "x", "utc": base_utc}),
        ]
        for label, owner in c2_owners:
            try:
                if _journal.owner_confirmed_dead(owner):
                    failures.append("B2e/{}: a live owner must read possibly-live (never seized)".format(label))
            except Exception as exc:                        # ANY exception is the C2 crash the fix must prevent
                failures.append("B2e/{}: owner_confirmed_dead crashed instead of reading possibly-live "
                                "({}: {})".format(label, type(exc).__name__, exc))
        try:
            if _journal._is_canonical_pid_start(overlong):
                failures.append("B2e: an overlong pid-start must not be canonical")
        except Exception as exc:
            failures.append("B2e: _is_canonical_pid_start crashed on an overlong value ({})"
                            .format(type(exc).__name__))
        c2root = tmp / "c2-overlong-lock"
        c2jr = c2root / JOURNAL_REL
        c2jr.mkdir(parents=True)
        (c2jr / "lock").write_bytes(json.dumps(
            {"uid": os.getuid(), "pid": live_pid, "pid-start": overlong, "session": "x", "utc": base_utc},
            sort_keys=True).encode())
        try:
            _journal.read_lock_owner(c2jr)
            failures.append("B2e: read_lock_owner must fail closed on an overlong pid-start (JournalError)")
        except _journal.JournalError:
            pass
        except Exception as exc:                            # a non-JournalError crash is the C2 defect
            failures.append("B2e: read_lock_owner crashed on an overlong pid-start instead of failing "
                            "closed ({})".format(type(exc).__name__))
        if _run(["recover", "--root", str(c2root)]) == 0:
            failures.append("B2e: recover over an overlong-pid-start live lock must not report success")
        if not (c2jr / "lock").exists():
            failures.append("B2e: recover must NEVER unlink the overlong-pid-start (possibly-live) lock")
        checked += 1

        # (E1) The remove/rmdir prestate check and the mutation bind to the SAME pre-opened parent handle,
        #      so an ANCESTOR SWAP injected between the bind and the check cannot redirect the unlinkat/rmdir
        #      (spec 1291/1300). The swap is injected by wrapping _open_parent to rename the real parent
        #      aside and a decoy (matching the prestate) into its NAME on the first bind; the fd-bound check
        #      then sees the REAL (drifted) target and REFUSES, where a re-walk from root would have
        #      validated the decoy and clobbered the real target.
        for kind, mk_real, mk_decoy, prestate in (
                ("remove",
                 lambda d: ((d / "t").write_bytes(b"DRIFTED\n"), os.chmod(d / "t", 0o644)),
                 lambda d: ((d / "t").write_bytes(b"REAL\n"), os.chmod(d / "t", 0o644)),
                 {"kind": "file", "mode": 0o644, "size": len(b"REAL\n"),
                  "sha256": hashlib.sha256(b"REAL\n").hexdigest()}),
                ("rmdir",
                 lambda d: ((d / "t").mkdir(), os.chmod(d / "t", 0o700)),
                 lambda d: ((d / "t").mkdir(), os.chmod(d / "t", 0o755)),
                 {"kind": "dir", "mode": 0o755})):
            e1 = tmp / ("e1-" + kind)
            (e1 / "P").mkdir(parents=True)
            (e1 / "D").mkdir()
            mk_real(e1 / "P")
            mk_decoy(e1 / "D")
            e1fd = os.open(str(e1), os.O_RDONLY | os.O_DIRECTORY)
            orig_open_parent = _journal._open_parent
            e1state = {"swapped": False}

            def _swapping_open_parent(root_fd, relpath, _orig=orig_open_parent, _e1=e1, _st=e1state):
                res = _orig(root_fd, relpath)
                if not _st["swapped"]:
                    _st["swapped"] = True
                    os.rename(str(_e1 / "P"), str(_e1 / "P_old"))   # real parent aside (pfd already bound to it)
                    os.rename(str(_e1 / "D"), str(_e1 / "P"))       # decoy into the real parent's NAME
                return res

            _journal._open_parent = _swapping_open_parent
            raised = False
            try:
                _journal.apply_ops(e1fd, [{"op": kind, "path": "P/t", "prestate": prestate}], lambda op: b"")
            except _journal.JournalError:
                raised = True
            finally:
                _journal._open_parent = orig_open_parent
                os.close(e1fd)
            if not raised:
                failures.append("E1/{}: an ancestor swap between check and mutate must be caught by the "
                                "fd-bound prestate check".format(kind))
            if not (e1 / "P_old" / "t").exists():
                failures.append("E1/{}: the fd-bound mutation must not clobber the real target validated "
                                "against a decoy".format(kind))
            checked += 1

        # (E3) root-validation order: a symlinked --root is refused (exit 2) BEFORE any root-relative read,
        #      write, or lock, in cutover AND recover: no journal dir is created and no lock is left. Without
        #      the fix, cutover mkdir's the journal dir and recover claims/leaves a lock before the root is
        #      ever validated.
        e3real = _build_case_root(tmp / "e3" / "real", "flat-files")
        e3staged = _build_staged(tmp / "e3" / "staged", "flat-files")
        e3link = tmp / "e3" / "link"
        os.symlink(str(e3real), str(e3link))
        if _run(["cutover", "--root", str(e3link), "--staged", str(e3staged), "--unit", _SELFTEST_UNIT]) != 2:
            failures.append("E3: cutover via a symlinked --root must be refused (exit 2)")
        if (e3real / JOURNAL_REL).exists():
            failures.append("E3: cutover via a symlinked --root must create NO journal dir")
        if _run(["recover", "--root", str(e3link)]) != 2:
            failures.append("E3: recover via a symlinked --root must be refused (exit 2)")
        if (e3real / JOURNAL_REL / "lock").exists():
            failures.append("E3: recover via a symlinked --root must leave no lock")
        checked += 1

        # (E4) a confirmed-DEAD stale lock is NOT broken until reconciliation establishes terminal state
        #      (spec 1262). Over an UNRECONCILABLE journal (an invalid frame sequence recover() rejects), the
        #      stale lease with the DEAD owner MUST remain (fail-closed, exit 2). Without reconcile-before-
        #      break, the dead lock is unlinked and replaced by this recover's own lock before reconciliation.
        e4root = _build_case_root(tmp / "e4" / "root", "flat-files")
        e4jr = e4root / JOURNAL_REL
        e4jr.mkdir(parents=True, exist_ok=True)
        badtxn = e4jr / "badtxn"
        badtxn.mkdir()
        _e4jrfd = _journal.open_journal_root_from_path(e4root, JOURNAL_REL)
        try:
            _journal.publish(_e4jrfd, badtxn, _journal.F_INTENT, {"txn": "A", "header": {}, "ops": []})
            _journal.publish(_e4jrfd, badtxn, _journal.F_RC, {"txn": "A"})  # INTENT then RC (no RIP): recover() rejects
        finally:
            os.close(_e4jrfd)
        dead = subprocess.Popen([sys.executable, "-c", "pass"])   # a pid that is confirmed dead once reaped
        dead.wait()
        (e4jr / "lock").write_bytes(json.dumps(
            {"uid": os.getuid(), "pid": dead.pid, "session": "dead", "pid-start": "",
             "utc": "2026-01-01T00:00:00Z"}, sort_keys=True).encode())
        if _run(["recover", "--root", str(e4root)]) != 2:
            failures.append("E4: recover over an unreconcilable journal must fail closed (exit 2)")
        owner4 = _journal.read_lock_owner(e4jr)
        if not (owner4 and owner4.get("pid") == dead.pid):
            failures.append("E4: a stale lock must NOT be broken until reconciliation establishes terminal "
                            "state (the dead owner's lease must remain when a journal fails to reconcile)")
        checked += 1

        # (J1) FIX J1 (journal-hierarchy crash durability): the directory that HOLDS the journal dir entry
        #      (.aiqt/migration) is fsync'd BEFORE the first INTENT, so a power loss cannot keep an applied
        #      tree mutation while losing the never-fsynced journal subtree (which recovery would then miss,
        #      falsely reporting 'no journal, nothing to recover' for a transaction whose mutation began).
        #      The cutover runs IN-PROCESS with os.fsync and publish wrapped: os.fsync records each fsync'd
        #      directory inode, and the set is frozen at the FIRST INTENT. Without the fix the journal dirs
        #      are created by a bare mkdir(parents=True) that never fsyncs the parent, so the parent inode is
        #      absent from the pre-INTENT fsync set and this fails closed against the regression.
        j1root = _build_case_root(tmp / "j1" / "root", "flat-files")
        j1staged = _build_staged(tmp / "j1" / "staged", "flat-files")
        j1_recorded = set()
        j1_at_intent = {"inos": None}
        j1_orig_fsync, j1_orig_publish = os.fsync, _journal.publish

        def _tracking_fsync(fd, _orig=j1_orig_fsync, _rec=j1_recorded):
            try:
                st = os.fstat(fd)
                _rec.add((st.st_dev, st.st_ino))
            except OSError:
                pass
            return _orig(fd)

        def _snapshot_publish(jr_fd, txn_dir, ftype, obj, _orig=j1_orig_publish, _s=j1_at_intent,
                              _rec=j1_recorded):
            if ftype == _journal.F_INTENT and _s["inos"] is None:
                _s["inos"] = set(_rec)                        # freeze the fsync'd set at the FIRST INTENT
            return _orig(jr_fd, txn_dir, ftype, obj)

        os.fsync = _tracking_fsync
        _journal.publish = _snapshot_publish
        try:
            rc_j1 = do_cutover(j1root.resolve(), j1staged.resolve(), _SELFTEST_UNIT)
        finally:
            os.fsync = j1_orig_fsync
            _journal.publish = j1_orig_publish
        if rc_j1 != 0:
            failures.append("J1: setup cutover expected exit 0")
        try:
            j1pst = os.stat(j1root / ".aiqt" / "migration")   # the dir that holds the `journal` entry
            j1_parent_ino = (j1pst.st_dev, j1pst.st_ino)
        except OSError:
            j1_parent_ino = None
        if j1_at_intent["inos"] is None:
            failures.append("J1: no INTENT was published in the tracked cutover")
        elif j1_parent_ino is None or j1_parent_ino not in j1_at_intent["inos"]:
            failures.append("J1: the journal-hierarchy parent dir must be fsync'd BEFORE INTENT so the "
                            "journal subtree is crash-durable (a crash before it is durable must not make "
                            "recovery falsely report no journal to recover)")
        checked += 1

        # (F-R17-A2) journal budget: a transaction whose serialized INTENT+rollback frames would exceed the
        # recovery reader's cap is REFUSED before any product mutation and before the txn dir is created. A
        # 17 MiB header is the padding vector; a reverted budget check would APPLY (mutating the tree), which
        # this detects, and would leave a journal recovery could not re-read.
        a2root = _build_case_root(tmp / "a2-root", "flat-files")    # dataA = old-A\n
        a2jr = a2root / JOURNAL_REL
        a2jr.mkdir(parents=True, exist_ok=True)
        a2fd = os.open(str(a2root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        a2jrfd = _journal.open_journal_root_fd(a2fd, JOURNAL_REL)
        try:
            pre_a2 = _snapshot(a2root)
            big_header = {"unit": "x", "kind": "cutover", "pad": "P" * (17 << 20)}   # >16 MiB serialized
            a2plan = {"op": "write", "path": "dataA",
                      "poststate": {"kind": "file",
                                    "content-sha256": hashlib.sha256(b"PLANNED-A\n").hexdigest()}}
            try:
                _journal.run_transaction(a2fd, a2jrfd, a2jr, "a2txn", big_header, [a2plan],
                                         lambda op: b"PLANNED-A\n", "a2")
                failures.append("A2: an over-cap transaction journal must be refused, not applied")
            except _journal.JournalError:
                pass
            if _snapshot(a2root) != pre_a2:
                failures.append("A2: an over-cap transaction must NOT mutate the product tree")
            if (a2jr / "a2txn").exists():
                failures.append("A2: an over-cap transaction must be refused BEFORE creating the txn dir")
            if not (17 << 20) > _journal._MAX_JOURNAL_READ_BYTES:
                failures.append("A2: fixture header is not actually over the reader cap (test is inert)")
        finally:
            os.close(a2jrfd)
            os.close(a2fd)
        checked += 1

        # (F-R18-A2BUD) FINALIZED-envelope budget re-check: capture_preimages grows each op with prestate
        # metadata AFTER the pre-mutation budget, so a BOUNDARY transaction whose PRE-capture ops fit the
        # reader cap but whose POST-capture INTENT+ROLLBACK does not must be refused BEFORE any product
        # mutation. Construct exactly that boundary: pad the header so the pre-capture budget EQUALS the cap
        # (passes the pre-check), while the post-capture INTENT+RIP+RC exceeds it. A reverted re-check would
        # publish INTENT, APPLY (mutating dataA), then fail to publish the terminal frame over the append cap;
        # the tree changing detects that. WITH the re-check the tree is untouched and the journal is terminal.
        abroot = _build_case_root(tmp / "a2bud-root", "flat-files")   # dataA = old-A\n
        abjr = abroot / JOURNAL_REL
        abjr.mkdir(parents=True, exist_ok=True)
        _ab_cap = _journal._MAX_JOURNAL_READ_BYTES

        def _ab_bf(ftype, obj):
            return _journal._frame(ftype, json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                                     ensure_ascii=True).encode())

        _ab_txn = "a2budtxn"
        _ab_data = (abroot / "dataA").read_bytes()
        _ab_mode = stat.S_IMODE(os.stat(str(abroot / "dataA")).st_mode)
        _ab_prestate = {"kind": "file", "mode": _ab_mode, "size": len(_ab_data),
                        "payload": "0", "sha256": hashlib.sha256(_ab_data).hexdigest()}
        _ab_op_wo = {"op": "write", "path": "dataA",
                     "poststate": {"kind": "file",
                                   "content-sha256": hashlib.sha256(b"PLANNED-A\n").hexdigest()}}
        _ab_op_w = dict(_ab_op_wo)
        _ab_op_w["prestate"] = _ab_prestate           # exactly what capture_preimages adds (seq 0 -> payload "0")
        _ab_rip = len(_ab_bf(_journal.F_RIP, {"txn": _ab_txn}))
        _ab_rc = len(_ab_bf(_journal.F_RC, {"txn": _ab_txn}))
        _ab_complete = len(_ab_bf(_journal.F_COMPLETE, {"txn": _ab_txn}))
        _ab_delta = (len(_ab_bf(_journal.F_INTENT, {"txn": _ab_txn, "header": {}, "ops": [_ab_op_w]}))
                     - len(_ab_bf(_journal.F_INTENT, {"txn": _ab_txn, "header": {}, "ops": [_ab_op_wo]})))
        # Solve the header pad so the PRE-capture budget (INTENT_pre + RIP + RC) lands at the cap. The solve
        # must ITERATE because _frame embeds str(len(payload)) whose decimal width grows with the pad, so a
        # single linear estimate is off by the width change; converge until INTENT_pre == cap - RIP - RC.
        _ab_want_pre = _ab_cap - _ab_rip - _ab_rc
        _ab_pad = _ab_want_pre - len(_ab_bf(_journal.F_INTENT,
                                            {"txn": _ab_txn, "header": {"unit": "x", "kind": "cutover", "pad": ""},
                                             "ops": [_ab_op_wo]}))
        for _ab_iter in range(8):
            _ab_cur = len(_ab_bf(_journal.F_INTENT,
                                 {"txn": _ab_txn,
                                  "header": {"unit": "x", "kind": "cutover", "pad": "P" * max(0, _ab_pad)},
                                  "ops": [_ab_op_wo]}))
            if _ab_cur == _ab_want_pre:
                break
            _ab_pad += _ab_want_pre - _ab_cur
        # never let the pre-capture budget exceed the cap (that would refuse before capture, not at the re-check).
        while (len(_ab_bf(_journal.F_INTENT,
                          {"txn": _ab_txn,
                           "header": {"unit": "x", "kind": "cutover", "pad": "P" * max(0, _ab_pad)},
                           "ops": [_ab_op_wo]})) + _ab_rip + _ab_rc) > _ab_cap and _ab_pad > 0:
            _ab_pad -= 1
        # discrimination window: INTENT_post < cap (INTENT publishes -> apply) AND INTENT_post + COMPLETE > cap
        # (terminal publish fails) hold iff delta < RIP+RC and delta + COMPLETE > RIP+RC.
        if _ab_pad < 0:
            failures.append("A2BUD: fixture cannot reach the cap boundary (pad negative; test inert)")
        if not (_ab_delta < _ab_rip + _ab_rc and _ab_delta + _ab_complete > _ab_rip + _ab_rc):
            failures.append("A2BUD: prestate delta does not straddle the terminal-frame boundary (test inert)")
        _ab_header = {"unit": "x", "kind": "cutover", "pad": "P" * max(0, _ab_pad)}
        abfd = os.open(str(abroot), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        abjrfd = _journal.open_journal_root_fd(abfd, JOURNAL_REL)
        try:
            pre_ab = _snapshot(abroot)
            try:
                _journal.run_transaction(abfd, abjrfd, abjr, _ab_txn, _ab_header, [dict(_ab_op_wo)],
                                         lambda op: b"PLANNED-A\n", "a2bud")
                failures.append("A2BUD: an over-cap FINALIZED envelope must be refused, not applied")
            except _journal.JournalError:
                pass
            if _snapshot(abroot) != pre_ab:
                failures.append("A2BUD: a boundary transaction must NOT mutate the product tree (the "
                                "post-capture re-check must refuse BEFORE apply)")
            if not (abjr / _ab_txn).exists():
                failures.append("A2BUD: expected the txn dir to exist (the refusal must be at the "
                                "post-capture re-check, after the pre-capture check passed)")
            elif not _journal.is_terminal(abjrfd, abjr / _ab_txn):
                failures.append("A2BUD: a refused boundary transaction must leave a terminal (recoverable) "
                                "journal, not an open one")
        finally:
            os.close(abjrfd)
            os.close(abfd)
        checked += 1

        # (F-R18-APPCAP) the publish() cumulative append-cap admits an EXACT-FIT terminal frame and REFUSES a
        # ONE-OVER one, so no recovery publish (COMPLETE / RIP / RC) can ever write a journal it cannot
        # re-read. Pre-fill frames.log to (cap - frame_len [+0 exact / +1 over]) and publish each terminal
        # frame type. A reverted append-cap would ADMIT the one-over append (an unrecoverable over-cap log).
        for _ap_ftype in (_journal.F_COMPLETE, _journal.F_RIP, _journal.F_RC):
            for _ap_label, _ap_extra, _ap_expect_ok in (("exact-fit", 0, True), ("one-over", 1, False)):
                _ap_root = _build_case_root(tmp / ("appcap-" + _ap_ftype + "-" + _ap_label) / "root",
                                            "flat-files")
                _ap_jr = _ap_root / JOURNAL_REL
                (_ap_jr / "aptxn").mkdir(parents=True, exist_ok=True)
                _ap_frame = _journal._frame(_ap_ftype, json.dumps({"txn": "aptxn"}, sort_keys=True,
                                                                  separators=(",", ":")).encode())
                _ap_fill = _journal._MAX_JOURNAL_READ_BYTES - len(_ap_frame) + _ap_extra
                (_ap_jr / "aptxn" / "frames.log").write_bytes(b"x" * _ap_fill)
                _ap_fd = os.open(str(_ap_root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                _ap_jrfd = _journal.open_journal_root_fd(_ap_fd, JOURNAL_REL)
                try:
                    try:
                        _journal.publish(_ap_jrfd, _ap_jr / "aptxn", _ap_ftype, {"txn": "aptxn"})
                        _ap_got_ok = True
                    except _journal.JournalError:
                        _ap_got_ok = False
                finally:
                    os.close(_ap_jrfd)
                    os.close(_ap_fd)
                if _ap_got_ok != _ap_expect_ok:
                    failures.append("APPCAP {} {}: publish append-cap expected {}".format(
                        _ap_ftype, _ap_label, "success" if _ap_expect_ok else "refusal"))
                checked += 1

        # (F-R18-JTOCTOU) fd-relative enumeration: _journal_txn_dirs enumerates on the TRUSTED already-open
        # journal descriptor, so a journal path SWAPPED to an empty decoy AFTER the open cannot hide an open
        # txn. Open jr_fd on a journal holding one txn, then replace the journal dir at its path with an empty
        # decoy; fd-relative enumeration still sees the real txn. A path-based revert (iterdir on the path)
        # would follow to the decoy and report zero -> false-clean.
        _jt_root = tmp / "jtoctou" / "root"
        (_jt_root / JOURNAL_REL / "txn1").mkdir(parents=True)
        _jt_rfd = os.open(str(_jt_root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        _jt_jrfd = _journal.open_journal_root_fd(_jt_rfd, JOURNAL_REL)
        try:
            _jt_jpath = _jt_root / JOURNAL_REL
            os.rename(str(_jt_jpath), str(_jt_root / "journal-real"))   # move the real journal aside
            _jt_jpath.mkdir()                                           # empty decoy at the journal path
            _jt_dirs = _journal._journal_txn_dirs(_jt_jrfd, _jt_jpath)
            if not (len(_jt_dirs) == 1 and _jt_dirs[0].name == "txn1"):
                failures.append("JTOCTOU: fd-relative enumeration must see the open txn on the trusted "
                                "descriptor, not a swapped-in empty decoy (got {})".format(
                                    [d.name for d in _jt_dirs]))
        finally:
            os.close(_jt_jrfd)
            os.close(_jt_rfd)
        checked += 1

        # (F-JOURNAL-HELD-FD-LISTING, direct, native) a transaction directory created AFTER the
        # journal-root descriptor was opened is enumerated by the FIRST _journal_txn_dirs call: the
        # listing reads through a fresh "." descriptor opened beneath the held jr_fd, never through jr_fd
        # itself. FILESYSTEM-DEPENDENT integration evidence: it discriminates only where a held
        # descriptor's listing is stale (btrfs, which snapshots a readdir upper bound at open time; not
        # tmpfs). The seam leg below discriminates on any filesystem.
        _hl_root = tmp / "heldfd" / "root"
        (_hl_root / JOURNAL_REL / "txnA").mkdir(parents=True)
        _hl_rfd = os.open(str(_hl_root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        _hl_jrfd = _journal.open_journal_root_fd(_hl_rfd, JOURNAL_REL)
        try:
            os.mkdir("txnB", dir_fd=_hl_jrfd)               # created AFTER _hl_jrfd was opened
            _hl_names = sorted(d.name for d in _journal._journal_txn_dirs(
                _hl_jrfd, _hl_root / JOURNAL_REL))
            if _hl_names != ["txnA", "txnB"]:
                failures.append("HELDFD: the first enumeration after a late mkdir must see the new "
                                "transaction directory through a fresh listing descriptor (got "
                                "{})".format(_hl_names))
        finally:
            os.close(_hl_jrfd)
            os.close(_hl_rfd)
        checked += 1

        # (F-JOURNAL-HELD-FD-LISTING, direct, seam) the same late transaction directory under
        # _journal._StStaleListing, which serves the STALE view (the entries at the held open) through
        # jr_fd and every descriptor sharing its open file description (a dup), and the current view
        # only through a "." descriptor opened relative to jr_fd: on ANY filesystem the enumeration
        # must see txnB, and every listing of the journal root must be a fresh one.
        _hs_root = tmp / "heldfd-seam" / "root"
        (_hs_root / JOURNAL_REL / "txnA").mkdir(parents=True)
        _hs_rfd = os.open(str(_hs_root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        _hs_jrfd = _journal.open_journal_root_fd(_hs_rfd, JOURNAL_REL)
        try:
            with _journal._StStaleListing() as _hs_seam:
                _hs_seam.hold(_hs_jrfd)
                os.mkdir("txnB", dir_fd=_hs_jrfd)           # created AFTER _hs_jrfd was opened
                _hs_names = sorted(d.name for d in _journal._journal_txn_dirs(
                    _hs_jrfd, _hs_root / JOURNAL_REL))
            if _hs_names != ["txnA", "txnB"] or not _hs_seam.views or "stale" in _hs_seam.views:
                failures.append("HELDFD-SEAM: under the stale-listing seam the enumeration must read "
                                "through a fresh descriptor and see the late transaction directory (got "
                                "{}, listing views {})".format(_hs_names, _hs_seam.views))
        finally:
            os.close(_hs_jrfd)
            os.close(_hs_rfd)
        checked += 1

        # (F-JOURNAL-HELD-FD-LISTING, reconcile, native) the stale-lock reconcile must enumerate an OPEN
        # transaction created after jr_fd was opened: the late open transaction is recovered to terminal,
        # and only then is the dead owner's stale lock broken. A reconcile whose first listing misses it
        # leaves it unrecovered: when the validation listing then sees it, the reconcile refuses to break
        # the lock (the parent's observed behaviour on btrfs: fail-closed, recovery unavailable); only
        # when both listings miss it is the lock broken with the transaction still open. This native leg
        # is FILESYSTEM-DEPENDENT integration evidence (it discriminates only where a held descriptor's
        # listing is stale, e.g. btrfs); the seam leg after it discriminates on any filesystem.
        _hr_root = _build_case_root(tmp / "heldfd-reconcile" / "root", "flat-files")
        _hr_jr = _hr_root / JOURNAL_REL
        _hr_jr.mkdir(parents=True, exist_ok=True)
        _hr_rfd = os.open(str(_hr_root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        _hr_jrfd = _journal.open_journal_root_from_path(_hr_root, JOURNAL_REL)
        try:
            _hr_dead = subprocess.Popen([sys.executable, "-c", "pass"])
            _hr_dead.wait()                                 # a pid that is confirmed dead once reaped
            (_hr_jr / "lock").write_bytes(json.dumps(
                {"uid": os.getuid(), "pid": _hr_dead.pid, "session": "dead", "pid-start": "",
                 "utc": "2026-01-01T00:00:00Z"}, sort_keys=True).encode())
            os.mkdir("late-open", dir_fd=_hr_jrfd)          # created AFTER _hr_jrfd was opened
            _journal.publish(_hr_jrfd, _hr_jr / "late-open", _journal.F_INTENT,
                             {"txn": "A", "header": {}, "ops": []})   # INTENT, no terminal: OPEN
            try:
                _hr_res = _journal.reconcile_and_claim_stale(_hr_jr, _hr_jrfd, _hr_rfd,
                                                             "heldfd-selftest")
            except _journal.JournalError as exc:
                _hr_res = "JournalError({})".format(exc)
            try:
                _hr_terminal = _journal.is_terminal(_hr_jrfd, _hr_jr / "late-open")
            except _journal.JournalError:
                _hr_terminal = "unreadable"
            if _hr_res != "acquired" or _hr_terminal is not True:
                failures.append("HELDFD-RECONCILE: an open transaction created after jr_fd was opened "
                                "must be enumerated and recovered before the stale lock is broken, "
                                "never read as 'all terminal' (result {}, late txn terminal "
                                "{})".format(_hr_res, _hr_terminal))
            _journal.release_lock(_hr_jr)
        finally:
            os.close(_hr_jrfd)
            os.close(_hr_rfd)
        checked += 1

        # (F-JOURNAL-HELD-FD-LISTING, reconcile, seam) the same late open transaction under
        # _journal._StStaleListing, held from the jr_fd open: on ANY filesystem both of the reconcile's
        # listings must read through fresh descriptors, so the transaction is recovered before the stale
        # lock is broken. A listing through jr_fd or a dup of it is served the stale view, under which
        # both listings miss the transaction and the lock is broken with it still open.
        _hq_root = _build_case_root(tmp / "heldfd-reconcile-seam" / "root", "flat-files")
        _hq_jr = _hq_root / JOURNAL_REL
        _hq_jr.mkdir(parents=True, exist_ok=True)
        _hq_rfd = os.open(str(_hq_root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        _hq_jrfd = _journal.open_journal_root_from_path(_hq_root, JOURNAL_REL)
        try:
            with _journal._StStaleListing() as _hq_seam:
                _hq_seam.hold(_hq_jrfd)
                _hq_dead = subprocess.Popen([sys.executable, "-c", "pass"])
                _hq_dead.wait()                             # a pid that is confirmed dead once reaped
                (_hq_jr / "lock").write_bytes(json.dumps(
                    {"uid": os.getuid(), "pid": _hq_dead.pid, "session": "dead", "pid-start": "",
                     "utc": "2026-01-01T00:00:00Z"}, sort_keys=True).encode())
                os.mkdir("late-open", dir_fd=_hq_jrfd)      # created AFTER _hq_jrfd was opened
                _journal.publish(_hq_jrfd, _hq_jr / "late-open", _journal.F_INTENT,
                                 {"txn": "A", "header": {}, "ops": []})   # INTENT, no terminal: OPEN
                try:
                    _hq_res = _journal.reconcile_and_claim_stale(_hq_jr, _hq_jrfd, _hq_rfd,
                                                                 "heldfd-seam-selftest")
                except _journal.JournalError as exc:
                    _hq_res = "JournalError({})".format(exc)
            try:
                _hq_terminal = _journal.is_terminal(_hq_jrfd, _hq_jr / "late-open")
            except _journal.JournalError:
                _hq_terminal = "unreadable"
            if (_hq_res != "acquired" or _hq_terminal is not True or not _hq_seam.views
                    or "stale" in _hq_seam.views):
                failures.append("HELDFD-RECONCILE-SEAM: under the stale-listing seam the reconcile must list "
                                "through fresh descriptors and recover the late open transaction before the "
                                "stale lock is broken (result {}, late txn terminal {}, listing views "
                                "{})".format(_hq_res, _hq_terminal, _hq_seam.views))
            try:
                _journal.release_lock(_hq_jr)
            except (_journal.JournalError, OSError):
                pass                                        # a failing leg may hold no lock to release
        finally:
            os.close(_hq_jrfd)
            os.close(_hq_rfd)
        checked += 1

        # (F-R18-OSESC) an enumeration OSError (e.g. EIO) escapes as a CONTEXTUAL JournalError, not a raw
        # OSError, so the CLI maps it to exit 2 and _all_terminal to False. Inject a scandir failure.
        _ose_root = tmp / "osesc" / "root"
        (_ose_root / JOURNAL_REL).mkdir(parents=True)
        _ose_rfd = os.open(str(_ose_root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        _ose_jrfd = _journal.open_journal_root_fd(_ose_rfd, JOURNAL_REL)
        _ose_real_scandir = os.scandir

        def _ose_boom(*_a, **_k):
            raise OSError(5, "injected-eio")                            # EIO
        os.scandir = _ose_boom
        try:
            try:
                _journal._journal_txn_dirs(_ose_jrfd, _ose_root / JOURNAL_REL)
                failures.append("OSESC: an enumeration OSError must be wrapped in JournalError")
            except _journal.JournalError:
                pass
            except OSError:
                failures.append("OSESC: a raw OSError escaped enumeration (must be a contextual JournalError)")
        finally:
            os.scandir = _ose_real_scandir
            os.close(_ose_jrfd)
            os.close(_ose_rfd)
        checked += 1

        # (F-R17-C1) journal-state classification: recover/status distinguish a CONFIRMED-absent journal
        # (exit 0) from a MALFORMED one (a regular file OR a symlink at the journal path, exit 2), and REFUSE
        # a symlinked txn entry (exit 2). The old Path.is_dir() conflated absent/regular/symlink into False.
        c1_absent = tmp / "c1-absent"
        c1_absent.mkdir()
        if _run(["recover", "--root", str(c1_absent)]) != 0:
            failures.append("C1: recover on a confirmed-absent journal must exit 0")
        if _run(["status", "--root", str(c1_absent)]) != 0:
            failures.append("C1: status on a confirmed-absent journal must exit 0")
        checked += 1
        for _kind in ("regular", "dangling"):
            c1_root = tmp / ("c1-" + _kind)
            (c1_root / JOURNAL_REL).parent.mkdir(parents=True)
            _jpath = c1_root / JOURNAL_REL
            if _kind == "regular":
                _jpath.write_bytes(b"not a directory")
            else:
                os.symlink("missing-journal-target", str(_jpath))
            if _run(["status", "--root", str(c1_root)]) != 2:
                failures.append("C1: status must exit 2 on a {} journal path".format(_kind))
            if _run(["recover", "--root", str(c1_root)]) != 2:
                failures.append("C1: recover must exit 2 on a {} journal path".format(_kind))
            checked += 1
        c1_txn = tmp / "c1-symlink-txn"
        (c1_txn / JOURNAL_REL).mkdir(parents=True)
        os.symlink("missing-txn-target", str(c1_txn / JOURNAL_REL / "txn-link"))
        if _run(["status", "--root", str(c1_txn)]) != 2:
            failures.append("C1: status must refuse a symlinked txn entry (exit 2)")
        if _run(["recover", "--root", str(c1_txn)]) != 2:
            failures.append("C1: recover must refuse a symlinked txn entry (exit 2)")
        checked += 1

        # (F-R18-C1HELP) the _all_terminal and _latest_txn helpers each fail closed on a MALFORMED journal
        # INDEPENDENTLY of the CLI: a regular file where the journal dir belongs, and a symlinked txn ENTRY
        # under a real journal dir. _all_terminal must return False (never "all terminal" -> True) and
        # _latest_txn must RAISE its documented JournalError (never silently return None). Reverting either
        # helper's malformed handling to the parent reds the matching assertion.
        for _c1h_kind in ("regular", "symlink-txn"):
            _c1h_root = tmp / ("c1help-" + _c1h_kind)
            if _c1h_kind == "regular":
                (_c1h_root / JOURNAL_REL).parent.mkdir(parents=True)
                (_c1h_root / JOURNAL_REL).write_bytes(b"not a directory")
            else:
                (_c1h_root / JOURNAL_REL).mkdir(parents=True)
                os.symlink("missing-txn-target", str(_c1h_root / JOURNAL_REL / "txn-link"))
            if _all_terminal(_c1h_root) is not False:
                failures.append("C1HELP: _all_terminal must return False on a {} journal".format(_c1h_kind))
            try:
                _latest_txn(_c1h_root)
                failures.append("C1HELP: _latest_txn must RAISE on a {} journal".format(_c1h_kind))
            except _journal.JournalError:
                pass
            checked += 1

        # The entry named lock, as _all_terminal reads it.
        lock_failures, lock_runs = _lock_entry_rows(tmp / "lock-entry")
        failures.extend(lock_failures)
        checked += lock_runs

        # A log that is read here, and the same frames given by the caller.
        frame_failures, frame_runs = _given_frames_rows(tmp / "given-frames")
        failures.extend(frame_failures)
        checked += frame_runs

        # FIX-HOOK-BOOL-AS-NUMBER: a plan op mode of JSON true or false is a bool, which subclasses int; it is
        # refused, never read as mode 0o1 or 0o0, while an int mode and the default still hold.
        for _bm in (True, False):
            try:
                _mode_of({"mode": _bm}, 0o644)
                failures.append("bool-mode: a plan op mode of {!r} must be refused".format(_bm))
            except RefuseError:
                pass
        if _mode_of({"mode": 0o600}, 0o644) != 0o600 or _mode_of({}, 0o755) != 0o755:
            failures.append("bool-mode: an int op mode and the default must still be accepted")
        checked += 1

        # #378: the representative _close_fd_yielding site, each vector green and red under its flip.
        close_failures, close_runs = _journal._st_close_check(vars(_journal), _close_vectors(tmp / "close"))
        failures.extend(close_failures)
        checked += close_runs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print("SELF-TEST FAIL:")
        for f in failures:
            print("  - " + f)
        return 1
    if cannot_evaluate:
        print("SELF-TEST CANNOT EVALUATE: these checks could not run on this host, so the self-test does not "
              "pass (the rest passed; {} scenarios ran):".format(checked))
        for c in cannot_evaluate:
            print("  - " + c)
        return 2
    print("SELF-TEST PASS: crash-injection recovery proven from the journal alone across {} scenarios "
          "over 4 synthetic off-path cases across 3 tree structures (flat files, nested create, nested "
          "remove, plus a umask-reduced-mode remove variant). Every cutover-"
          "phase kill point (after-lock, each preimage, after-preimages, torn INTENT, after INTENT, each "
          "apply, torn COMPLETE, after COMPLETE) recovers the tree to EXACTLY the prestate or the "
          "verified poststate, terminal and idempotent (a second recover is a no-op); mid-rollback and "
          "torn-rollback-marker crashes still land the prestate; a torn payload mid-write rolls back to "
          "the prestate exactly; the inert 10.6 reverse-replay primitive inverts a completed cutover's "
          "ops in reverse dependency order; and missing quiescence "
          "evidence, an on-path staged tree, a possibly-live lock, and a "
          "mid-log corrupt frame each fail closed.".format(checked))
    return 0


def _latest_txn(root):
    journal_root = Path(root) / JOURNAL_REL
    best = None
    # F-R17-C1: classify the journal path no-follow. Absent -> None; a malformed path (a regular file or a
    # symlink) fails closed rather than being followed or read as absent.
    root_fd, err = _open_root_or_none(root)
    if err or root_fd is None:
        raise _journal.JournalError("cannot safely open product root for _latest_txn")
    try:
        journal_state = _classify_journal(root_fd)
    finally:
        os.close(root_fd)
    if journal_state == "absent":
        return None
    if journal_state == "malformed":
        raise _journal.JournalError("journal path is present but is not a directory (fail-closed)")
    jr_fd = _journal.open_journal_root_from_path(root, JOURNAL_REL)
    try:
        for txn_dir in _txn_dirs(jr_fd, journal_root):
            if "unadopt" in txn_dir.name:
                continue
            try:
                if _journal.F_COMPLETE in [t for t, _ in _journal.read_frames(jr_fd, txn_dir)[0]]:
                    best = txn_dir.name
            except _journal.JournalError:
                continue
    finally:
        os.close(jr_fd)
    return best


if __name__ == "__main__":
    sys.exit(main())
