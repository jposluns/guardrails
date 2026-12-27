#!/usr/bin/env python3
"""Pin lifecycle (VER-CORE 10.1 to 10.6, Section 12 step 7): pin, re-pin, rollback, un-adopt. Stdlib only.

  pin.py pin       --root DIR --staged DIR                   initial onboarding pin (pre-adoption capture)
  pin.py recover   --root DIR                                reconcile an interrupted pin-transition (10.3);
                                                             keeps and names what the pin did not write whole
  pin.py un-adopt  --root DIR [auth flags]                   reverse the onboarding pin to pre-adoption (10.6);
                                                             stops, naming them, at edited or own files
  pin.py status    --root DIR                                report pin / transition / history state
  pin.py repin     --root DIR ...                            DEFERRED at 1.0.0 (anchored validation, 10.4/10.5)
  pin.py carve-out --root DIR ...                            DEFERRED at 1.0.0 (adopter-experience quiescence)
  pin.py --self-test                                         adversarial synthetic-tree flow invariants

Authorization flags (required on rollback, carve-out, and un-adopt): --authorizer WHO --reason WHY.

HONESTY LIMIT, disclosed everywhere it surfaces (10.2): with no keys the pin-history chain is tamper-
evident against a CASUAL in-place edit of an INTERIOR (non-tail) row ONLY. It is NOT truncation-evident
(deleting a valid tail leaves a valid chain), NOT tail-edit-evident (editing the sole or last row leaves a
valid chain, since no successor commits its hash), and NOT splice-proof (a writer with full tree access can
insert a genuine old release's row and recompute the suffix), so history proves NOTHING and authorizes
NOTHING on its own. A rollback always
requires wholesale anchored validation of the target release PLUS explicit recorded adopter authorization
(10.4); the pin-history match only classifies and locates. Defeating truncation and splice needs an
authenticated external append-only head ledger, a deferred ceiling-raiser recorded with the 5.6 deferrals.

CONTAINMENT: every privileged path open uses the fd-bound, no-follow discipline of tools/_journal.py
(dir-fd-relative open with O_NOFOLLOW), reused here rather than forked. The ordinary re-pin preimage copy
and contained swap use those shared low-level helpers and NO part of the 9.3 journal transaction (no
INTENT/COMPLETE framing, no lock); the onboarding un-adopt and the recover reversal are CONTAINED reverse
swaps too (10.3/10.6), with NO 9.3 journal and NO lock. The corrupt-state carve-out and forward re-pin are
DEFERRED at this release (they refuse fail-closed); a migration cutover journal is DETECTED (it blocks a pin)
but is reconciled by the deferred migration tool, never here.

BEFORE IT REMOVES: un-adopt, and a recover that finishes an interrupted un-adopt, look at every path the pin
installed, into every folder it made and into its own store .aiqt/pin-preimages. If a file was edited or
replaced, if a folder holds something the pin did not put there, if files cannot be removed from a folder, or if
a path cannot be judged, they name every such path, remove nothing and exit 2. Move the named files out of the
folder, or put right what the line says, and run the same command again. A pinned file that is already gone does
not stop them. A changed mode alone does not stop them, as long as the file can still be read and its folder
written. A file in which every LF became CR LF, as a checkout can make it, counts as unedited when it holds no
NUL byte: before the first removal one line gives the number of such files and up to five names. A file with only
some line ends changed, or with a NUL byte, is named like an edited one (_pinned_fault). Each file is compared
once more right before it is removed; a write that lands between that comparison and the removal is still lost
(_reverse_swap). Every other recover that clears .aiqt/pin-preimages looks into it first in the same way, and in
that store only folders are ever removed, never a file. NOT COMPARED: the tool writes over or removes its own state
files in .aiqt without comparing them, so a note a person added to one of them can be lost.

BEFORE IT WRITES: pin looks at every path of the plan first. A path where something stands already, a path named
twice and a path whose parent folder neither stands nor is made by an earlier entry are refused at exit 2 with
nothing written. What appears after that look is met by a second look or by the exclusive create, and neither
writes over it.

WHAT RECOVER TAKES BACK: a recover that takes back an unfinished pin removes a file at a path of that pin only
when it is a regular file with the whole planned content and the planned mode, and a folder only when it is empty.
It keeps everything else there, a file the pin had half written too, and names it. A folder the pin made that holds
a named path stays; it is normally not named itself. It takes back the rest, keeps the pin's record and exits 2.
Move the named paths away and run recover again. With a pin-history that cannot be used it exits 2 before it removes
anything, and says what to do about that file. When it finds nothing to recover it says whether the pack still
counts as pinned here, or, where it cannot know, what it did not look at, and how to go on. NOT TOLD APART: the
record does not show which paths the pin came to,
so a file a person put there with that same content and mode, and an empty folder a person made there, count as the
pin's and are removed. Each path is judged right before its removal; a write to a file that lands between
the two is lost (_take_back_pin).

Exit convention: 0 clean/NA, 1 finding, 2 malformed input, a read error, or a refused precondition. An
interpreter older than Python 3.14 that can start this file is refused at exit 2 before anything runs. One
that cannot start it fails with Python's own error first, and that exit is Python's: 1 for a compile
failure, which reads as a finding, or 2 for an interpreter predating -I when run with it.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: pin.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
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
            "error: pin.py cannot import tomllib, part of the Python standard library; "
            "this installation is incomplete. Nothing was run (cannot evaluate).\n")
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

# Set before the first import from the pack's own folders. When this file is the pinned copy, a __pycache__ that
# Python writes beside _journal.py is an entry the pin did not put there, and un-adopt would stop at it in every
# run. The setting holds for each later import too, and a child that runs this file sets it for itself.
sys.dont_write_bytecode = True

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _journal  # noqa: E402  the 9.3 engine: contained fd-bound helpers (open/read/lstat/apply/is_terminal)
import _optlevel  # noqa: E402  level-0 source parse for the docstring check

EXIT_OK = 0
EXIT_FINDING = 1
EXIT_MALFORMED = 2

PIN_REL = ".aiqt/pin.toml"
HISTORY_REL = ".aiqt/pin-history.toml"
TRANSITION_REL = ".aiqt/pin-transition.toml"
PREIMAGES_REL = ".aiqt/pin-preimages"
REPOINTS_REL = ".aiqt/migration/repoints.toml"
JOURNAL_REL = ".aiqt/migration/journal"   # the shared 9.3 journal root (deferred carve-out / forward migration); the 1.0.0 un-adopt uses a contained reverse-swap, NOT this journal
MIGRATION_REL = ".aiqt/migration"          # the adopter-created migration-state namespace (journal, repoints, crosswalk)
UNADOPT_REL = ".aiqt/pin-unadopt.toml"     # the un-adopt INTENT marker (class adopter-state): written before the reverse swap, removed last

# The most the check before a removal reads of one file. It is twice the bound the pin itself had: do_pin
# publishes no pin until _journal._poststate_verifies has read each installed file back under that ceiling, and a
# checkout that writes each LF as CR LF at most doubles a file. So a larger file at a pinned path is never the
# file the pin installed, and no unedited file is refused by it. The recover of an unfinished pin keeps a larger
# file and says that it cannot be read; there it can be the pin's own.
COMPARE_MAX_BYTES = 2 * _journal._MAX_PRODUCT_READ_BYTES
# How many names the line on files that match only by their line ends gives; the rest is counted.
LINE_END_NAMES = 5
# How many folders deep the check names the content of a folder the pin did not make. That folder is itself
# named, so a tree that goes deeper stops the removal all the same; only its deeper names are not printed.
SEARCH_MAX_DEPTH = 64

CHAIN_DOMAIN = b"aiqt-pin-history-row-v1\n"
GENESIS = hashlib.sha256(b"aiqt-pin-history-genesis-v1").hexdigest()
ACTIONS = ("pin", "re-pin", "rollback", "un-adopt")   # un-adopt: build reconciliation 6 vs the 10.2 enum

PHASES = ("prepared", "applied", "committed")

# The end of a text that asks for a step by hand and then names a command, with the command put in. It does not say
# that the next run will work.
THEN_RUN = "Then run {} again; it says what is still wrong, if anything"
# What a person does after a removal that stopped half way. The tool's own files may be among those removed.
FINISH = ("If files of the tool itself are already gone here, take another copy of the pack for the next run. "
          + THEN_RUN.format("`recover`"))
# What a person does before the recover of a pin that is not finished: the one file it cannot tell from the pin's
# own (_take_back_pin).
COPY_OUT = ("copy out any file that you put at a path of the pack yourself with the pack's own content and mode, "
            "because `recover` cannot tell it from the pin's file and removes it when it takes the pin back; a file "
            "with other content or another mode it keeps and names")
UNFINISHED_PIN = COPY_OUT + ("; then run `recover`, which finishes that pin or takes it back, or says what to put "
                             "right first")
# What a person does when an un-adopt intent is there. `recover` can refuse before it goes by the intent, for an open
# migration journal, and can refuse the intent itself.
UNFINISHED_UN_ADOPT = "`recover`, which completes it or says what to put right first"
# Once the project folder is open, both commands print one of these lines after an error they catch that is no
# PinError, such as a close that failed, because that error names no next step. un-adopt has two, one for each side
# of the moment it starts to write its intent.
NOT_BEGUN = ("This run removed nothing. If the error names something to put right, do that. "
             + THEN_RUN.format("the same command"))
MAY_HAVE_BEGUN = ("The un-adopt may have begun, and pinned files may be gone. If the error names something to put "
                  "right, do that. " + FINISH + ". When it says that there is nothing to recover and the pack is "
                  "still in the project, run `un-adopt` again")
RECOVER_AGAIN = ("This run may have removed files before the error. If the error names something to put right, do "
                 "that. " + FINISH)


class PinError(Exception):
    """A malformed or unreadable pin-state input, or a refused precondition: fail-closed, exit 2."""


# --- pin-history chain (reconciliation 9) -------------------------------------------------------------

_ROW_SCHEMA = (("seq", int), ("version", str), ("tag-object-sha", str), ("commit-sha", str),
               ("root", str), ("quorum", int), ("utc", str), ("action", str),
               ("corruption-finding", str), ("chain", str))
_AUTH_KEYS = ("authorizer", "utc", "reason")


def _validate_row_schema(row, index):
    """Strict schema for a pin-history row (reconciliation 9, hardened): the row is a table carrying
    EXACTLY the fixed key set (plus the authorization sub-table), every field of its declared TYPE with NO
    coercion, action in the enum, and seq equal to the row index. Rejecting coercion is what closes the
    quorum=1 vs quorum="1" canonical-collision (an interior type edit is a schema FAIL, not a silent
    equivalence); rejecting unknown keys stops a smuggled field riding along uncanonicalized. Raises
    PinError (fail-closed) on any violation."""
    if not isinstance(row, dict):
        raise PinError("history row {}: not a table".format(index))
    allowed = {k for k, _ in _ROW_SCHEMA} | {"authorization"}
    unknown = set(row) - allowed
    if unknown:
        raise PinError("history row {}: unknown key(s) {}".format(index, sorted(unknown)))
    for key, typ in _ROW_SCHEMA:
        if key not in row:
            raise PinError("history row {}: missing required key {!r}".format(index, key))
        val = row[key]
        # bool is a subclass of int in Python; an int field must not accept True/False.
        if typ is int and (not isinstance(val, int) or isinstance(val, bool)):
            raise PinError("history row {}: {!r} must be an integer, not {}"
                           .format(index, key, type(val).__name__))
        if typ is str and not isinstance(val, str):
            raise PinError("history row {}: {!r} must be a string, not {}"
                           .format(index, key, type(val).__name__))
    if row["seq"] != index:
        raise PinError("history row {}: seq {} does not equal the row index {}"
                       .format(index, row["seq"], index))
    if row["action"] not in ACTIONS:
        raise PinError("history row {}: unknown action {!r}".format(index, row["action"]))
    auth = row.get("authorization")
    if not isinstance(auth, dict):
        raise PinError("history row {}: authorization must be a table".format(index))
    unknown_auth = set(auth) - set(_AUTH_KEYS)
    if unknown_auth:
        raise PinError("history row {}: authorization has unknown key(s) {}"
                       .format(index, sorted(unknown_auth)))
    for key in _AUTH_KEYS:
        if not isinstance(auth.get(key, ""), str):
            raise PinError("history row {}: authorization.{} must be a string".format(index, key))


def _canonical_projection(row):
    """The canonical projection of a SCHEMA-VALIDATED row for the chain hash: the fixed key set with every
    value at its validated native type (NO str()/int() coercion, so an int and a string that stringify
    alike stay distinct) and the authorization sub-table with its three fixed string fields, present with
    empty defaults rather than elided (reconciliation 9)."""
    auth = row.get("authorization") or {}
    out = {key: row[key] for key, _ in _ROW_SCHEMA}
    out["authorization"] = {"authorizer": auth.get("authorizer", ""), "utc": auth.get("utc", ""),
                            "reason": auth.get("reason", "")}
    return out


def canonical_row_bytes(row):
    """Canonical bytes for the 10.2 chain: the domain-prefixed canonical JSON (sorted keys, compact
    separators, ensure_ascii) of the row's schema-validated typed projection INCLUDING its own chain field,
    so links are transitive and reproducible regardless of TOML formatting, and an int vs string type edit
    changes the bytes (JSON encodes 1 and "1" differently). The row MUST already be schema-validated."""
    return CHAIN_DOMAIN + json.dumps(_canonical_projection(row), sort_keys=True,
                                     separators=(",", ":"), ensure_ascii=True).encode()


def next_chain(prev_row):
    """The chain field a new row must carry: the SHA-256 of the previous row's canonical bytes, or the
    genesis sentinel for the first row."""
    if prev_row is None:
        return GENESIS
    return hashlib.sha256(canonical_row_bytes(prev_row)).hexdigest()


def verify_chain(rows):
    """End-to-end chain validation (10.2): each row is schema-validated (strict types, no coercion, known
    keys, seq==index) THEN its recorded chain field is checked against the recomputed hash of the previous
    row. A schema violation or a chain break is a FAIL. A rollback or un-adopt row without explicit recorded
    authorization is a FAIL (a history match never authorizes). Returns a list of findings (empty = valid).
    HONESTY: a valid chain is tamper-evident against a casual in-place edit of an INTERIOR (non-tail) row
    ONLY; it is NOT truncation-evident, NOT tail-edit-evident, and NOT splice-proof, so it proves nothing
    and authorizes nothing on its own."""
    prev, findings = GENESIS, []
    for i, row in enumerate(rows):
        try:
            _validate_row_schema(row, i)
        except PinError as exc:
            findings.append(str(exc))
            return findings                                # a schema-invalid row cannot be canonicalized
        if row["action"] in ("rollback", "un-adopt"):
            auth = row.get("authorization") or {}
            if not (auth.get("authorizer") and auth.get("utc") and auth.get("reason")):
                findings.append("row {}: {} without explicit recorded authorization (a history match "
                                "never authorizes, 10.4)".format(i, row["action"]))
        if row["chain"] != prev:
            findings.append("row {}: chain break (recomputed {} != recorded {})".format(
                i, prev, row["chain"]))
        prev = hashlib.sha256(canonical_row_bytes(row)).hexdigest()
    return findings


# --- fail-closed contained reads of the pin-state files -----------------------------------------------

def _open_root_fd(root):
    """Open the adopter root fd with O_NOFOLLOW, so a symlinked final root component is refused rather
    than followed off-tree (the migrate.py idiom). Raises OSError, mapped to exit 2 by the caller."""
    return os.open(str(root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)


def _read_contained_toml(root_fd, relpath):
    """Read and parse a contained TOML file beneath root_fd, no-follow. Returns the parsed dict, or None
    when the file (or a parent) is absent. PinError (exit 2) on an unreadable file or a TOML/parse error:
    an unreadable input is a failure, never an empty pass (fail-closed reads)."""
    st = _journal._lstat_contained(root_fd, relpath)
    if st is None:
        return None
    try:
        data, _ = _journal._read_contained(root_fd, relpath)
    except _journal.JournalError as exc:
        raise PinError("cannot read {} ({})".format(relpath, exc))
    try:
        return tomllib.loads(data.decode("utf-8"))
    # ValueError and RecursionError too: tomllib raises a BARE ValueError (not TOMLDecodeError) on an
    # integer literal past CPython's 4300-digit int-string limit, and a RecursionError (a RuntimeError)
    # on a deeply nested array or inline table; neither is a TOMLDecodeError.
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        raise PinError("cannot parse {} ({})".format(relpath, exc))


def read_pin(root_fd):
    """The parsed pin.toml, or None when the file is absent. PinError on a file that cannot be read or parsed, and,
    in the words for one that cannot be read, on a release that is there and is no table: the only table of
    pin.toml that a caller takes a value out of."""
    data = _read_contained_toml(root_fd, PIN_REL)
    if data is not None and not isinstance(data.get("release", {}), dict):
        raise PinError("cannot read {} (its release is not a table)".format(PIN_REL))
    return data


def read_history(root_fd):
    """The pin-history transition rows in file order, or None when the file is absent. PinError on an
    unreadable or malformed file, or on a row that is not a table."""
    data = _read_contained_toml(root_fd, HISTORY_REL)
    if data is None:
        return None
    rows = data.get("transition", [])
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise PinError("{}: [[transition]] must be a list of tables".format(HISTORY_REL))
    return rows


def read_transition(root_fd):
    return _read_contained_toml(root_fd, TRANSITION_REL)


def read_repoints(root_fd):
    data = _read_contained_toml(root_fd, REPOINTS_REL)
    if data is None:
        return None
    rows = data.get("repoint", [])
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise PinError("{}: [[repoint]] must be a list of tables".format(REPOINTS_REL))
    return rows


def read_unadopt(root_fd):
    """The un-adopt INTENT record, or None when absent. Its presence means an un-adopt is in progress (or
    was interrupted) and `recover` must complete it before any new pin operation (10.6)."""
    return _read_contained_toml(root_fd, UNADOPT_REL)


def _render_unadopt(intent):
    """Render the un-adopt INTENT: the transition being reversed, the target version, quorum, UTC, and the
    authorization, so recover can complete an interrupted un-adopt under the same authorization it began."""
    lines = ["# .aiqt/pin-unadopt.toml (VER-CORE 10.6): the un-adopt INTENT, written BEFORE the reverse",
             "# swap so recover can COMPLETE an interrupted un-adopt idempotently; removed LAST. Generated;",
             "# do not hand-edit.", "",
             "schema-version = 1",
             "transition-id = {}".format(_toml_str(intent["transition-id"])),
             "target-version = {}".format(_toml_str(intent.get("target-version", ""))),
             "quorum = {}".format(int(intent.get("quorum", 1))),
             "utc = {}".format(_toml_str(intent.get("utc", ""))),
             "authorization = {}".format(_auth_inline(intent.get("authorization") or {})),
             ""]
    return "\n".join(lines) + "\n"


# --- TOML writers (atomic whole-file replace; the append-only file keeps a chain-verified prefix) ------

def _toml_str(value):
    """A minimal, deterministic TOML basic-string encoding for the constrained values this tool writes
    (release ids, UTC stamps, reasons). Escapes backslash, double-quote, and the control characters TOML
    forbids bare, so a hostile reason string cannot break out of its quotes (output encoding for the TOML
    sink)."""
    out = []
    for ch in str(value):
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif ord(ch) < 0x20 or ord(ch) == 0x7f:
            out.append("\\u{:04x}".format(ord(ch)))
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _auth_inline(auth):
    return "{{ authorizer = {}, utc = {}, reason = {} }}".format(
        _toml_str(auth.get("authorizer", "")), _toml_str(auth.get("utc", "")),
        _toml_str(auth.get("reason", "")))


def _render_history(rows):
    lines = ["# .aiqt/pin-history.toml (VER-CORE 10.2): append-only, hash-chained pin-transition rows.",
             "#",
             "# HONESTY LIMIT: with no keys this chain is tamper-evident against a CASUAL in-place edit of an",
             "# INTERIOR (non-tail) row ONLY. It is NOT truncation-evident, NOT tail-edit-evident, and NOT",
             "# splice-proof, so it proves nothing and",
             "# authorizes nothing on its own; a rollback needs wholesale anchored validation of the",
             "# target plus explicit recorded adopter authorization (10.4). Generated; do not hand-edit.",
             "", "schema-version = 1", ""]
    for row in rows:
        # A history row read back from disk is re-rendered at its own type, never converted: int() would
        # rewrite a TOML true as 1, 1.5 as 1 and "2" as 2. An absent quorum keeps its 0 default.
        seq, quorum = row.get("seq"), row.get("quorum", 0)
        if type(seq) is not int:
            raise PinError("{}: transition seq {!r} is not an integer; refusing".format(HISTORY_REL, seq))
        if type(quorum) is not int:
            raise PinError("{}: transition quorum {!r} is not an integer; refusing".format(HISTORY_REL, quorum))
        lines.append("[[transition]]")
        lines.append("seq = {}".format(seq))
        lines.append("version = {}".format(_toml_str(row.get("version", ""))))
        lines.append("tag-object-sha = {}".format(_toml_str(row.get("tag-object-sha", ""))))
        lines.append("commit-sha = {}".format(_toml_str(row.get("commit-sha", ""))))
        lines.append("root = {}".format(_toml_str(row.get("root", ""))))
        lines.append("quorum = {}".format(quorum))
        lines.append("utc = {}".format(_toml_str(row.get("utc", ""))))
        lines.append("action = {}".format(_toml_str(row.get("action", ""))))
        lines.append("corruption-finding = {}".format(_toml_str(row.get("corruption-finding", ""))))
        lines.append("authorization = {}".format(_auth_inline(row.get("authorization") or {})))
        lines.append("chain = {}".format(_toml_str(row.get("chain", ""))))
        lines.append("")
    return "\n".join(lines) + "\n"


def _render_pin(pin):
    rel = pin["release"]
    auth = pin.get("rollback-authorization") or {}
    lines = ["# .aiqt/pin.toml (VER-CORE 10.1): the installed release pin (class adopter-state).",
             "# Generated by tools/pin.py; do not hand-edit.", "",
             "schema-version = 1",
             "adoption-path = {}".format(_toml_str(pin.get("adoption-path", "onboarding"))),
             "quorum = {}".format(int(pin.get("quorum", 1))),
             "verified-utc = {}".format(_toml_str(pin.get("verified-utc", ""))),
             "ownership-map-identity = {}".format(_toml_str(pin.get("ownership-map-identity", ""))),
             "transition-id = {}".format(_toml_str(pin.get("transition-id", ""))),
             "references-consulted = []",
             "",
             "[release]",
             "version = {}".format(_toml_str(rel.get("version", ""))),
             "tag-object-sha = {}".format(_toml_str(rel.get("tag-object-sha", ""))),
             "commit-sha = {}".format(_toml_str(rel.get("commit-sha", ""))),
             "root = {}".format(_toml_str(rel.get("root", ""))),
             "manifest-digest = {}".format(_toml_str(rel.get("manifest-digest", ""))),
             "",
             "[rollback-authorization]",
             "authorizer = {}".format(_toml_str(auth.get("authorizer", ""))),
             "utc = {}".format(_toml_str(auth.get("utc", ""))),
             "reason = {}".format(_toml_str(auth.get("reason", ""))),
             "",
             "[adopter-experience]",
             "# Reserved slots only; fields are defined in the adopter-experience spec.",
             "adapters = []",
             "profiles = []",
             "overlay-digest = \"\"",
             "exclusion-ledger-identity = \"\"",
             ""]
    return "\n".join(lines) + "\n"


def _op_inline(sub):
    parts = []
    for k in sorted(sub):
        v = sub[k]
        parts.append("{} = {}".format(k, v if isinstance(v, int) and not isinstance(v, bool)
                                      else _toml_str(v)))
    return "{ " + ", ".join(parts) + " }"


def _render_transition(txn):
    lines = ["# .aiqt/pin-transition.toml (VER-CORE 10.3, reconciliation 4): the two-phase re-pin",
             "# transition record. phase advances prepared -> applied -> committed; a non-committed phase",
             "# read by the doctor is an interrupted transition reported with its safe recovery direction.",
             "# Generated by tools/pin.py; do not hand-edit.", "",
             "schema-version = 1",
             "transition-id = {}".format(_toml_str(txn["transition-id"])),
             "action = {}".format(_toml_str(txn["action"])),
             "phase = {}".format(_toml_str(txn["phase"])),
             "from-pin-digest = {}".format(_toml_str(txn.get("from-pin-digest", ""))),
             "target-version = {}".format(_toml_str(txn.get("target-version", ""))),
             ""]
    for op in txn["ops"]:
        lines.append("[[op]]")
        lines.append("op = {}".format(_toml_str(op["op"])))
        lines.append("path = {}".format(_toml_str(op["path"])))
        lines.append("prestate = {}".format(_op_inline(op["prestate"])))
        lines.append("poststate = {}".format(_op_inline(op["poststate"])))
        lines.append("")
    return "\n".join(lines) + "\n"


def _ensure_parent_dirs(root_fd, relpath):
    """Create the parent directory chain of relpath CONTAINED (no-follow, dir-fd-relative, idempotent), so
    a symlinked ancestor cannot redirect a subsequent publish off-tree. A no-op for a single-component
    relpath (its parent is root)."""
    parts = relpath.split("/")
    if len(parts) > 1:
        _journal.ensure_journal_dirs(root_fd, "/".join(parts[:-1]))


def _atomic_publish(root, relpath, text):
    """Write text to relpath atomically AND contained: the parent is resolved through held no-follow
    dir fds, the sibling temp is created via openat O_CREAT|O_EXCL|O_NOFOLLOW, fsync'd, renameat'd into
    place (the atomic publication point, 2.4 discipline), and the parent fd fsync'd; a symlinked parent
    component or target is refused rather than followed. A crash leaves either the old file or the new,
    never a torn one."""
    data = text.encode("utf-8")
    root_fd = _open_root_fd(root)
    pfd = None
    try:
        _ensure_parent_dirs(root_fd, relpath)
        pfd, name = _journal._open_parent(root_fd, relpath)
    finally:
        # pfd is HELD across the root close (the _journal.open_journal_root_from_path idiom): a raising
        # root close releases pfd quietly and keeps propagating, so neither descriptor stays open.
        try:
            _journal._close_fd_yielding(root_fd)
        except OSError:
            if pfd is not None:
                _journal._close_fd_quietly(pfd)
            raise
    tmpname = name + ".tmp.{}".format(os.getpid())
    try:
        fd = os.open(tmpname, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o644, dir_fd=pfd)
        try:
            _journal._write_all(fd, data)
            os.fsync(fd)
        finally:
            _journal._close_fd_yielding(fd)
        os.replace(tmpname, name, src_dir_fd=pfd, dst_dir_fd=pfd)
        os.fsync(pfd)
    finally:
        _journal._close_fd_yielding(pfd)


def _remove_contained(root, relpath):
    """Remove a contained file (no-follow, dir-fd-relative) and fsync its parent fd. A no-op when the
    file or a parent component is already absent. Any other error on opening the parent (a symlinked component,
    a folder that cannot be opened) is raised, so a file that stays is never taken for one that is gone."""
    root_fd = _open_root_fd(root)
    pfd = None
    try:
        try:
            pfd, name = _journal._open_parent(root_fd, relpath)
        except FileNotFoundError as exc:
            _journal._fd_release_fault(exc)               # a close's exception is never read as absent
            return
    finally:
        try:
            _journal._close_fd_yielding(root_fd)
        except OSError:
            if pfd is not None:
                _journal._close_fd_quietly(pfd)          # pfd held across the root close: never stranded
            raise
    try:
        try:
            os.unlink(name, dir_fd=pfd)
        except FileNotFoundError:
            return
        os.fsync(pfd)
    finally:
        _journal._close_fd_yielding(pfd)


# --- op construction and the staged reader ------------------------------------------------------------

def _staged_reader(staged):
    def reader(op):
        return (staged / "payload" / op["path"]).read_bytes()
    return reader


# _preimage_reader was removed: the onboarding reverse is a CONTAINED reverse swap (10.3/10.6)
# with no retained-byte reads, so no absolute-path preimage reader exists (closes the off-tree reader leg).


def _load_staged_ops(staged):
    """Read <staged>/plan.json {"ops":[...]} plus poststate for every write/create from the staged bytes,
    so the shared apply leg (_journal.apply_ops) can verify the installed digest against the plan."""
    plan = json.loads((staged / "plan.json").read_text(encoding="utf-8"))
    ops = plan["ops"]
    for op in ops:
        kind = op["op"]
        if kind in ("write", "create"):
            data = (staged / "payload" / op["path"]).read_bytes()
            op["poststate"] = {"kind": "file", "mode": op.get("mode", 0o644),
                               "content-sha256": hashlib.sha256(data).hexdigest()}
        elif kind == "mkdir":
            op["poststate"] = {"kind": "dir", "mode": op.get("mode", 0o755)}
        else:
            op["poststate"] = {"kind": "absent"}
    return ops


def _utc_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _require_auth(authorizer, reason):
    if not authorizer or not reason:
        raise PinError("this operation requires explicit recorded authorization (--authorizer and "
                       "--reason); a history match never authorizes (10.4)")
    for flag, words in (("--authorizer", authorizer), ("--reason", reason)):
        try:
            words.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise PinError("the words given to {} cannot be written as UTF-8 ({}). This run wrote and removed "
                           "nothing. Run the same command again with other words there".format(flag, exc))
    return {"authorizer": authorizer, "utc": _utc_now(), "reason": reason}


# --- the ordinary preimage copy + contained swap (NO journal engine) ----------------------------------

def _capture_pin_preimages(root, root_fd, transition_id, ops):
    """The onboarding/re-pin PREIMAGE COPY (10.3), standalone: durable prior bytes and metadata (prior-
    absence for creates, existence + mode for directories) under .aiqt/pin-preimages/<transition-id>/,
    fsync'd, BEFORE any swap. The .aiqt/pin-preimages hierarchy and the per-transition directory are created
    CONTAINED (no-follow, dir-fd-relative), so a symlinked .aiqt/pin-preimages cannot redirect the preimage
    store off-tree; the engine's capture_preimages then writes into that verified-real directory. Uses
    NO part of the 9.3 journal transaction (no INTENT/COMPLETE framing, no lock). Mutates each op in place,
    adding its prestate. Refuses (fail-closed) if the per-transition directory already exists."""
    _journal.ensure_journal_dirs(root_fd, PREIMAGES_REL)
    pfd, name = _journal._open_parent(root_fd, "{}/{}".format(PREIMAGES_REL, transition_id))
    try:
        try:
            os.mkdir(name, 0o755, dir_fd=pfd)
        except FileExistsError:
            raise PinError("preimage transition dir {!r} already exists; refusing to reuse".format(name))
        os.fsync(pfd)
        # F1: pfd is the CONTAINED pin-preimages dir fd (reached by a no-follow walk from root_fd); pass it
        # so capture_preimages opens the transition dir and writes/fsyncs its payloads beneath it, never via
        # a re-resolved absolute path an ancestor symlink could redirect off-tree.
        _journal.capture_preimages(pfd, root / PREIMAGES_REL / transition_id, root_fd, ops)
    finally:
        _journal._close_fd_yielding(pfd)


def _contained_swap(root_fd, ops, staged_reader):
    """The contained forward swap (3.6c), reusing the engine's fd-bound apply leg: each change is applied
    beneath the pre-opened directory handle with no-follow semantics, its prestate re-verified on the bound
    fd, then every poststate is verified. A prestate or digest mismatch raises JournalError (fail-closed)."""
    _journal.apply_ops(root_fd, ops, staged_reader)
    if not all(_journal._poststate_verifies(root_fd, op) for op in ops):
        raise _journal.JournalError("post-swap poststate verification failed; refusing to publish the pin")


# --- flows --------------------------------------------------------------------------------------------

def _read_release(staged):
    """Read and VALIDATE the staged release record (guard-input-soundness on do_pin's DIRECT input):
    every identity field must be a non-empty string and quorum a positive int, with NO coercion. A
    malformed or empty release record is a fail-closed PinError (exit 2), never a pin published over empty
    identity."""
    try:
        data = tomllib.loads((staged / "release.toml").read_text(encoding="utf-8"))
    except (ValueError, RecursionError, MemoryError) as exc:
        # A ValueError (a TOMLDecodeError or an over-long integer literal) passes unchanged to do_pin's
        # ValueError-family handler. tomllib raises RecursionError (a RuntimeError, not a ValueError) on a deeply
        # nested array or inline table and, from CPython 3.14.8, on a key of more than 1000 dotted parts, and
        # MemoryError on a many-part key under a memory limit, which that handler would not catch
        # (RecursionError and MemoryError are not ValueErrors).
        if isinstance(exc, ValueError):
            raise
        raise PinError("cannot parse release.toml ({})".format(exc)) from exc
    rel = data.get("release", {})
    if not isinstance(rel, dict):
        raise PinError("release.toml [release] must be a table")
    out = {}
    for key in ("version", "tag-object-sha", "commit-sha", "root", "manifest-digest"):
        val = rel.get(key)
        if not isinstance(val, str) or not val:
            raise PinError("release.toml [release].{} must be a non-empty string".format(key))
        out[key] = val
    quorum = data.get("quorum", 1)
    if not isinstance(quorum, int) or isinstance(quorum, bool) or quorum < 1:
        raise PinError("release.toml quorum must be a positive integer")
    return out, quorum


def _history_rows_and_prev(root_fd):
    rows = read_history(root_fd)
    if rows is None:
        return [], None
    return rows, rows[-1] if rows else None


def _append_history_row(root, rows, prev, seq, release, quorum, action, authorization, corruption):
    row = {"seq": seq, "version": release["version"], "tag-object-sha": release["tag-object-sha"],
           "commit-sha": release["commit-sha"], "root": release["root"], "quorum": quorum,
           "utc": _utc_now(), "action": action,
           "authorization": authorization or {"authorizer": "", "utc": "", "reason": ""},
           "corruption-finding": corruption or "", "chain": next_chain(prev)}
    _atomic_publish(root, HISTORY_REL, _render_history(rows + [row]))
    return row


def _blocking_open_transition(root_fd):
    """The OPEN transition record that blocks any new pin operation (4.4), or None. A record whose phase is
    committed is the normal resting state left by the last successful pin and never blocks; one with any other
    phase, or with none, does. The caller words its refusal from the record returned here and reads it no second
    time, so a record that changes meanwhile cannot change what is said."""
    txn = read_transition(root_fd)
    return txn if txn is not None and txn.get("phase") != "committed" else None


def _blocking_open_journal(root, root_fd):
    """True if the migration cutover journal holds any OPEN (non-terminal) transaction, which blocks a new
    pin operation until recovered (the 9.3 gate line / 4.4). Enumerated through a no-follow dir fd,
    rejecting a symlinked journal root or a symlinked entry (containment); an unreadable or corrupt
    journal fails closed (blocks). A journal holding only terminal transactions does not block. The
    entries are listed through a FRESH descriptor reopened as "." beneath the held journal fd
    (a listing read through a descriptor held from an earlier open can miss
    entries created since that open, so an open transaction created after the journal fd was opened
    would slip past this gate); each entry's stat and frame reads stay bound to the held fd (no path
    re-resolution)."""
    st = _journal._lstat_contained(root_fd, JOURNAL_REL)
    if st is None:
        return False
    if not stat.S_ISDIR(st.st_mode):
        return True                                       # a non-directory journal path is malformed: block
    journal_root = root / JOURNAL_REL
    try:
        pfd, name = _journal._open_parent(root_fd, JOURNAL_REL)
    except (OSError, _journal.JournalError):
        return True
    try:
        jfd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=pfd)
    except OSError:
        _journal._close_fd_yielding(pfd)
        return True
    try:
        for entry in _journal._listdir_fresh(jfd, JOURNAL_REL):
            est = os.stat(entry, dir_fd=jfd, follow_symlinks=False)
            if stat.S_ISLNK(est.st_mode):
                return True                               # a symlinked journal entry is never followed (block)
            if stat.S_ISDIR(est.st_mode) and not _journal.is_terminal(jfd, journal_root / entry):  # F1: contained
                return True
        return False
    except (OSError, _journal.JournalError):
        return True                                       # fail closed on any read/parse error
    finally:
        try:
            _journal._close_fd_yielding(jfd)
        finally:
            _journal._close_fd_yielding(pfd)


def do_pin(root, staged, transition_id=None):
    """Initial onboarding pin (10.1) WITH pre-adoption state capture (10.3/10.6): the first pin's
    preimages capture the pre-adoption prior bytes and prior-ABSENCE of every path it installs, so
    un-adopting even the first pin restores the exact pre-adoption state. Before anything is written each path
    of the plan is looked at: one that exists, one named twice and one whose parent folder neither stands nor is
    made by an earlier mkdir of the plan are refused. That look is no promise for what comes after it: the
    capture looks again, and the exclusive create has the last word."""
    try:
        _journal.require_containment()
    except _journal.JournalError as exc:
        return _fail(exc)
    root_fd = _open_root_fd(root)
    try:
        if read_pin(root_fd) is not None:
            raise PinError("a pin already exists; use `repin` to advance it (10.3)")
        if _journal._lstat_contained(root_fd, UNADOPT_REL) is not None:   # ahead of the record, as in recover
            raise PinError("an un-adopt is in progress (pin-unadopt.toml present); before a new pin operation run "
                           + UNFINISHED_UN_ADOPT)
        open_rec = _blocking_open_transition(root_fd)
        if open_rec is not None:
            raise PinError("an open pin-transition blocks a new pin operation (4.4): {}"
                           .format(_not_committed(root_fd, open_rec, False)))
        if _blocking_open_journal(root, root_fd):
            raise PinError("an open migration cutover journal blocks a new pin operation (9.3/4.4); "
                           "recover it first")
        _hist = read_history(root_fd)
        if _hist and _hist[-1].get("action") != "un-adopt":
            raise PinError("a dangling pin-history is present with no live pin (last action {!r}, not a "
                           "terminal un-adopt); the state is malformed. Before onboarding run `recover`, which says "
                           "how to go on".format(_hist[-1].get("action")))
        if _hist:                                          # chain-validate BEFORE any capture/mutate
            _cf = verify_chain(_hist)
            if _cf:
                raise PinError("onboarding pin requires a chain-valid pin-history before it mutates state; "
                               "the chain is invalid: {}".format("; ".join(_cf)))
        if _journal._lstat_contained(root_fd, MIGRATION_REL) is not None:   # migration-gate consistency
            raise PinError("migration state (.aiqt/migration) is present; onboarding pin is refused while any "
                           "migration state exists (a pin created over it could not later be un-adopted, "
                           "10.6); resolve the migration first")
        release, quorum = _read_release(staged)
        ops = _load_staged_ops(staged)
        planned = {}
        for op in ops:
            if op.get("op") not in ("create", "mkdir"):
                raise PinError("onboarding pin installs new paths only; op {!r} on {!r} is not create/mkdir "
                               "(overwriting or removing an existing path is an adopter-experience overlay "
                               "concern, deferred at this release)".format(op.get("op"), op.get("path")))
            _p = op.get("path") or ""
            if _p == ".aiqt" or _p.startswith(".aiqt/"):
                raise PinError("onboarding pin refuses to install into the .aiqt/ adopter-state namespace "
                               "(op path {!r}); the pin manages that namespace itself".format(_p))
            if _p in planned:
                raise PinError("onboarding pin: the plan names {!r} twice; nothing was written. Correct the plan. {}"
                               .format(_p, THEN_RUN.format("the same command")))
            if _journal._lstat_contained(root_fd, _p) is not None:
                raise PinError("onboarding pin: {!r} already exists; nothing was written. Move it away or correct "
                               "the plan. {}".format(_p, THEN_RUN.format("the same command")))
            _parent = _p.rpartition("/")[0]
            if (_parent and planned.get(_parent) != "mkdir"
                    and _journal._lstat_contained(root_fd, _parent) is None):
                raise PinError("onboarding pin: the parent folder of {!r} does not exist and no earlier mkdir in the "
                               "plan makes it; nothing was written. Make that folder or correct the plan. {}"
                               .format(_p, THEN_RUN.format("the same command")))
            planned[_p] = op["op"]
        transition_id = transition_id or "pin.{}.{}".format(os.getpid(), time.time_ns())
        _capture_pin_preimages(root, root_fd, transition_id, ops)
        txn = {"transition-id": transition_id, "action": "pin", "phase": "prepared",
               "from-pin-digest": "", "target-version": release["version"], "ops": ops}
        _atomic_publish(root, TRANSITION_REL, _render_transition(txn))
        _contained_swap(root_fd, ops, _staged_reader(staged))
        txn["phase"] = "applied"
        _atomic_publish(root, TRANSITION_REL, _render_transition(txn))
        rows, prev = _history_rows_and_prev(root_fd)
        _append_history_row(root, rows, prev, len(rows), release, quorum, "pin", None, None)
        pin = {"adoption-path": "onboarding", "quorum": quorum, "verified-utc": _utc_now(),
               "ownership-map-identity": release.get("manifest-digest", ""),
               "transition-id": transition_id, "release": release}
        _atomic_publish(root, PIN_REL, _render_pin(pin))
        txn["phase"] = "committed"
        _atomic_publish(root, TRANSITION_REL, _render_transition(txn))
    except (PinError, _journal.JournalError, OSError, KeyError, ValueError) as exc:
        return _fail(exc)
    finally:
        _journal._close_fd_yielding(root_fd)
    print("pin: onboarding pin at {} (transition {})".format(release["version"], transition_id))
    return EXIT_OK


def do_repin(root):
    """Forward re-pin and authorized rollback (10.3 to 10.5). DEFERRED at this release. These flows REQUIRE
    wholesale anchored validation of the target (10.4/10.5: check_manifest --anchored recomputing the ROOT
    at the recorded quorum, plus check_release_delta --repin), and that anchored validation is not enacted
    at 1.0.0 (the 5.7 anchored-recording branch is a deferred no-op and check_release_delta --repin is a
    fail-closed stub). Per guard-input-soundness and fail-closed, re-pin CANNOT validate a target here, so it
    REFUSES rather than advance the pin on a caller-creatable marker: authenticity is the anchored proof,
    never a marker or a history match (10.4). The flow lands when the anchored validators do (the adopter-
    experience release). Use `pin` for the initial onboarding pin, `un-adopt` to reverse it, or `recover` to
    reconcile an interrupted transition."""
    return _fail(PinError(
        "re-pin is deferred at this release: its required wholesale anchored target validation "
        "(check_manifest --anchored + check_release_delta --repin, 10.4/10.5) is not enacted at 1.0.0, so "
        "re-pin cannot validate a target and refuses rather than trust an unvalidated marker"))


def do_carve_out(root, target_seq):
    """Corrupt-state recovery carve-out (10.3). DEFERRED at this release. The carve-out must FIRST preserve
    the corrupt current state WHOLESALE (the quiesced affected tree) before any rollback (10.3, and the
    verified-restore-path rule), and that wholesale affected-tree set is supplied by the adopter-experience
    quiescence hook, which is not enacted at 1.0.0. A capture that is not wholesale is not a verified restore
    path, so the carve-out REFUSES rather than preserve a partial, non-restorable state or fabricate a
    corruption finding it never observed. It lands with the adopter-experience quiescence layer."""
    return _fail(PinError(
        "carve-out is deferred at this release: it must preserve the corrupt current state wholesale (the "
        "quiesced affected tree) before any rollback (10.3), and that wholesale set is supplied by the "
        "adopter-experience quiescence hook, not enacted at 1.0.0; refusing rather than capture a partial, "
        "non-restorable state"))


def do_un_adopt(root, authorizer, reason):
    """Un-adopt and the one-reverse-step guarantee (10.6): reverse the ONBOARDING pin to pre-adoption via the
    CONTAINED reverse swap (NO 9.3 journal and NO lock; the journal engine is the deferred migration path's,
    not onboarding's). Crash-safe via a durable un-adopt INTENT written BEFORE the reversal, so `recover`
    completes an interrupted un-adopt idempotently. Requires explicit authorization. Refuses if coupled gate
    re-points are recorded (overlay inversion deferred) or an un-adopt is already in progress. Looks at every
    path and into the preimage store first (_refuse_unless_removable): when a path was edited, replaced, added
    by a person, cannot be judged or cannot be removed, it names them all, writes no intent, removes nothing and
    exits 2. NEVER deletes archives."""
    authorization = None
    begun, told = False, None
    try:
        try:
            _journal.require_containment()
        except _journal.JournalError as exc:
            raise PinError("un-adopt fails closed: the race-free containment primitive is absent ({}); it "
                           "never leaves the tree silently stranded (3.6/10.6)".format(exc))
        authorization = _require_auth(authorizer, reason)
        root_fd = _open_root_fd(root)
    except (PinError, OSError) as exc:
        return _fail(exc)
    try:
        _refuse_unusable_state_folder(root_fd)
        if _journal._lstat_contained(root_fd, MIGRATION_REL) is not None:
            raise PinError("migration state (.aiqt/migration) is present; un-adopt is refused while any "
                           "migration journal or migration-created state exists, open OR terminal, because "
                           "reconciling or removing it is the deferred migration tool's responsibility (10.6, "
                           "not enacted at 1.0.0) and un-adopt must not orphan it into a doctor-malformed "
                           "state (4.4); resolve it with the migration tool first")
        if read_unadopt(root_fd) is not None:
            raise PinError("an un-adopt is already in progress (pin-unadopt.toml present); before starting another run "
                           + UNFINISHED_UN_ADOPT)
        current = read_pin(root_fd)
        if current is None:
            open_rec = _blocking_open_transition(root_fd)
            if open_rec is not None:
                raise PinError("no pin to un-adopt: {} is not there, and {}"
                               .format(PIN_REL, _not_committed(root_fd, open_rec, False)))
            raise PinError("no pin to un-adopt: {} is not there. If the project still holds the pack: {}"
                           .format(PIN_REL, _put_back(PIN_REL)))
        if read_repoints(root_fd):                # a NON-EMPTY repoint list; an empty/absent file is fine
            raise PinError("un-adopt with recorded coupled gate re-points is deferred at this release: "
                           "inverting live gate re-points (10.6) is the adopter-experience overlay's "
                           "responsibility, not enacted at 1.0.0; refusing rather than leave re-points "
                           "un-inverted")
        txn_rec = read_transition(root_fd)
        if txn_rec is None:
            raise PinError("un-adopt requires a committed transition record to reverse, and {} is missing. {}"
                           .format(TRANSITION_REL, _put_back(TRANSITION_REL)))
        if txn_rec.get("phase") != "committed":
            raise PinError("un-adopt requires a committed transition record to reverse (4.4), and {}"
                           .format(_not_committed(root_fd, txn_rec, True)))
        _refuse_spoiled_history(root_fd)
        ops = _transition_ops(txn_rec)
        # The pin's quorum is carried into the intent only as an exact positive int, never converted: int()
        # would read a TOML true as 1, 1.5 as 1 and "2" as 2 (the same bar recover holds the intent to).
        quorum = current.get("quorum", 1)
        if type(quorum) is not int or quorum < 1:
            raise PinError("pin.toml quorum is not a positive integer; refusing. {}".format(_put_back(PIN_REL)))
        converted = _refuse_unless_removable(
            root_fd, ops, txn_rec["transition-id"], "nothing was removed and the pin still stands. Move every path "
            "named above out of its folder, or put right what its line says. " + THEN_RUN.format("the same command"))
        # Publish the durable un-adopt INTENT BEFORE any reversal, so a crash at any later point is COMPLETED
        # by `recover` (10.6), never stranded. Then complete the un-adopt idempotently.
        intent = {"transition-id": txn_rec["transition-id"],
                  "target-version": txn_rec.get("target-version", ""),
                  "quorum": quorum, "utc": _utc_now(),
                  "authorization": authorization}
        text = _render_unadopt(intent)
        begun = True
        _atomic_publish(root, UNADOPT_REL, text)
        _complete_un_adopt(root, root_fd, ops, intent, converted)
    except (PinError, _journal.JournalError, OSError, KeyError, ValueError) as exc:
        told = _with_way_on(exc, root_fd)
    finally:                                              # the one close of root_fd, on every way out
        try:
            _journal._close_fd_yielding(root_fd)
        except OSError as exc:
            told = told or exc                            # an error that came first is the one told
    if told is not None:
        code = _fail(told)
        if not isinstance(told, PinError):
            print(MAY_HAVE_BEGUN if begun else NOT_BEGUN, file=sys.stderr)
        return code
    print("un-adopt: reversed transition {} to pre-adoption and recorded the terminal history row"
          .format(txn_rec["transition-id"]))
    return EXIT_OK


def _put_back(*rels, then="the same command", without=None):
    """What a person does when the pin-state files rels are missing or spoiled: the way on with a copy of each,
    which ends with THEN_RUN for the command then, and the way out of the pack without one, which says where the
    list of the pack's files stands. Where the tool can go on once the file is moved out, without is the step after
    that, and no file of the pack is taken out by hand: for pin.toml the caller passes what _without_pin answers, and
    for the pin-history it is always THEN_RUN for the command then, because un-adopt and recover go on when that
    file is missing."""
    again = THEN_RUN.format(then)
    if rels == (HISTORY_REL,):
        without = "keep that file; the history then begins anew. " + again
    if without is not None:
        return ("Put {} back as the pin wrote it, from version control or a backup. {}. Without a copy, move it "
                "out of the project and {}".format(rels[0], again, without))
    return ("Put {} back as the pin wrote {}, from version control or a backup. {}. "
            "Without a copy this tool cannot take the pack out: take the files of the pack out by hand (each line "
            "`path = ` in {} names one; if that file is gone or cannot be read, or holds no such line, a copy of the "
            "pack of the same version shows them), then move {}, {}, {}, {} and {} out of the project, those of them "
            "that are there; the project then counts as not adopted"
            .format(" and ".join(rels), "it" if len(rels) == 1 else "them", again, TRANSITION_REL,
                    PIN_REL, HISTORY_REL, TRANSITION_REL, UNADOPT_REL, PREIMAGES_REL))


def _not_committed(root_fd, txn_rec, pin_there):
    """What pin, un-adopt and the doctor say of a transition record whose phase is not committed, with the next
    step: `recover` for a record it can finish or take back, else the record to put back. The operations are asked
    of the functions recover asks: _transition_ops, and _refuse_foreign_ops unless recover rolls that pin FORWARD
    (_pin_transition_complete), which it does without asking the second one. The answer holds only without an
    un-adopt intent, because `recover` then goes by the record; no caller asks while there is one. Each text that
    asks for the record says to put pin.toml back too when pin_there is False."""
    way = _put_back(TRANSITION_REL)
    both = ("" if pin_there else "If that pin had finished, put {} back too. ".format(PIN_REL)) + way
    phase, action = txn_rec.get("phase"), txn_rec.get("action")
    if phase in ("prepared", "applied") and action == "pin":
        try:
            ops = _transition_ops(txn_rec)
        except PinError as exc:
            return str(exc).removesuffix(way) + both
        try:
            _refuse_foreign_ops(ops)
        except PinError as exc:
            if phase == "prepared" or not _rolls_forward(root_fd, txn_rec, ops):
                return str(exc).removesuffix(way) + both
        return "a pin was interrupted in the phase {!r}. First {}".format(phase, UNFINISHED_PIN)
    return ("{} holds the phase {!r} and the action {!r}, with which `recover` cannot go on. {}"
            .format(TRANSITION_REL, phase, action, both))


def _rolls_forward(root_fd, txn_rec, ops):
    """_pin_transition_complete for a text: False too when pin.toml or the history cannot be read. An error of a
    close is raised as itself."""
    try:
        return _pin_transition_complete(root_fd, txn_rec, ops)
    except (PinError, OSError, _journal.JournalError) as exc:
        _journal._fd_release_fault(exc)
        return False


def _read_past_close(read, root_fd):
    """read(root_fd), and once more when a close fails in it. A failed close has released its descriptor and says
    nothing of the file, so its error is dropped here: only what words another error calls this, and that error is
    the one told, at exit 2. An error of a close in the second read is raised."""
    try:
        return read(root_fd)
    except (PinError, OSError, _journal.JournalError) as exc:
        if not _journal._fd_release_raised(exc):
            raise
    return read(root_fd)


def _without_pin(root_fd, intent_counts=True):
    """The step that takes the pack out when pin.toml is out of the project, or None when `recover` cannot do it
    then: it can finish an un-adopt whose intent fits a usable record, and take back a pin whose usable record says
    prepared or applied. That record's operations are not asked of _refuse_foreign_ops here: with one that no pin
    writes the step is `recover` all the same, which then refuses the record and names it as the file to put back.
    An intent that does not fit is passed over, and the step then moves it out too. With
    intent_counts False the intent is not looked at, for a caller that has it moved out. A file that cannot be read
    gives None. Closes that fail in both reads of a file (_read_past_close) do not: the step is then `recover`, which
    looks for itself."""
    first = ""
    try:
        txn_rec = _read_past_close(read_transition, root_fd)
        if txn_rec is None:
            return None
        _transition_ops(txn_rec)
        intent = _read_past_close(read_unadopt, root_fd) if intent_counts else None
        if intent is not None:
            try:
                _validate_unadopt_intent(intent, txn_rec, False)
                return "run `recover`, which completes the un-adopt or says what to put right first"
            except PinError:
                first = "move {} out of the project too, then ".format(UNADOPT_REL)
    except (PinError, OSError, _journal.JournalError) as exc:
        return UNFINISHED_PIN if _journal._fd_release_raised(exc) else None
    if txn_rec.get("phase") in ("prepared", "applied") and txn_rec.get("action") == "pin":
        return first + UNFINISHED_PIN
    return None


def _drop_intent(root_fd):
    """The way on from an un-adopt intent that recover cannot use, by which of pin.toml and the record are there.
    With both, un-adopt makes its check anew and skips what is gone. un-adopt needs both, so one that is missing
    is to be put back; with a record of an unfinished pin and no pin.toml `recover` is next instead (_without_pin).
    With neither, the un-adopt had come to its last steps, which `recover` finishes without the intent, or both
    files were lost while the pack still stands. A pin.toml that is there and that read_pin refuses is named in
    the same text, because un-adopt would stop at it. A look that fails counts as there. A spoiled record is not
    named here: the command that is run next then says what is wrong with that file."""
    def there(rel):
        try:
            return _journal._lstat_contained(root_fd, rel) is not None
        except (OSError, _journal.JournalError):
            return True

    def pin_spoiled():
        try:
            _read_past_close(read_pin, root_fd)
        except PinError:
            return True
        except (OSError, _journal.JournalError):
            pass
        return False
    missing = [rel for rel in (PIN_REL, TRANSITION_REL) if not there(rel)]
    move, afresh = "Move {} out of the project".format(UNADOPT_REL), "`un-adopt`"
    if PIN_REL not in missing and pin_spoiled():
        return "{}. This run cannot use {}. {}".format(move, PIN_REL, _put_back(
            PIN_REL, *missing, then=afresh, without=None if missing else _without_pin(root_fd, False)))
    if not missing:
        return "{}. {}".format(move, THEN_RUN.format(afresh))
    if len(missing) == 1:
        way_out = _without_pin(root_fd, False) if missing == [PIN_REL] else None
        if way_out is not None:
            return "{} and {}".format(move, way_out)
        return "{}. {}".format(move, _put_back(*missing, then=afresh))
    return ("{}. {}. If the project still holds files of the pack after that: {}"
            .format(move, THEN_RUN.format("`recover`"), _put_back(*missing, then=afresh)))


def _with_way_on(exc, root_fd):
    """The error un-adopt and recover print for exc: exc itself, or, when _read_contained_toml could not read or
    parse one of the pin-state files, read_history found no list of tables, or read_pin a release that is no table,
    a PinError with the same words and what to do about that file. An error that already ends in FINISH stays as
    it is: that text gives its own way on. The end decides, because an error can quote those words from a file.
    root_fd is the open project folder, or None once it is closed, when no such error can come any more."""
    if str(exc).endswith(FINISH):
        return exc
    for rel in (PIN_REL, HISTORY_REL, TRANSITION_REL, UNADOPT_REL):
        if str(exc).startswith(("cannot read {} (".format(rel), "cannot parse {} (".format(rel),
                                "{}: [[transition]] must be".format(rel))):
            return PinError("{}. {}".format(
                exc, _drop_intent(root_fd) if rel == UNADOPT_REL
                else _put_back(rel, without=_without_pin(root_fd) if rel == PIN_REL else None)))
    return exc


def _refuse_unusable_state_folder(root_fd):
    """The first look of un-adopt and recover into the project: raise PinError, with the way on, when .aiqt is a
    link or a file, or a folder this user cannot open or look into. A project without it passes."""
    st = _journal._lstat_at(root_fd, ".aiqt")
    if st is None:
        return
    if not stat.S_ISDIR(st.st_mode):
        raise PinError(".aiqt is a link or a file, not the folder that holds the pin's state. This run removed "
                       "nothing. Put that folder itself in its place. " + THEN_RUN.format("the same command"))
    try:
        dfd = os.open(".aiqt", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
        try:
            os.stat(".", dir_fd=dfd)                      # fails without search permission
        finally:
            _journal._close_fd_yielding(dfd)
    except OSError as exc:
        _journal._fd_release_fault(exc)
        raise PinError("the folder .aiqt cannot be used ({}). This run removed nothing. {}. {}".format(
            exc, "Give this user read, write and search permission on it" if isinstance(exc, PermissionError)
            else "Put right what the error says", THEN_RUN.format("the same command")))


def _refuse_spoiled_history(root_fd):
    """Raise PinError, naming the pin-history and the way on, when it cannot be read, is no list of tables or has
    no valid chain. un-adopt and a recover that finishes one call it before the first removal, because both write
    a row chained to the last one there once the pack's files are gone. A recover that takes back an unfinished pin
    calls it before the first removal too, because it then takes that pin's row out and writes the older rows again.
    A missing history passes, and so does one that already ends in this un-adopt's own row."""
    try:
        findings = verify_chain(read_history(root_fd) or [])
    except PinError as exc:
        findings = [str(exc)]
    if findings:
        raise PinError("the pin-history {} cannot be used: {}. This run removed nothing. {}"
                       .format(HISTORY_REL, "; ".join(findings), _put_back(HISTORY_REL)))


def _transition_ops(txn_rec):
    """The engine op list (with prestate and poststate) of a transition record, and THE CHECK of that record:
    every reader of its operations goes through here. Raises PinError, naming the record, when it holds no
    transition-id, no non-empty list of operations, or a value of another type than _render_transition writes,
    so a spoiled record is refused before anything is removed and is never read as a pin with nothing in it.
    A value of the right type that no pin writes is left to _unremovable_paths and _refuse_foreign_ops."""
    def refuse(what):
        raise PinError("the pin's record {} cannot be used: {}. This run removed nothing. {}"
                       .format(TRANSITION_REL, what, _put_back(TRANSITION_REL)))
    if type(txn_rec.get("schema-version", 1)) is not int:
        refuse("its schema-version is not an integer")
    for key in ("transition-id", "action", "phase", "from-pin-digest", "target-version"):
        if not isinstance(txn_rec.get(key, ""), str):
            refuse("its {} is not a string".format(key))
    if not txn_rec.get("transition-id"):
        refuse("it has no transition-id")
    rows = txn_rec.get("op")
    if not isinstance(rows, list) or not rows:
        refuse("it holds no list of operations")
    ops = []
    for i, raw in enumerate(rows):
        if not isinstance(raw, dict):
            refuse("operation {} is not a table".format(i))
        for key, kind, words in (("op", str, "string"), ("path", str, "string"), ("prestate", dict, "table"),
                                 ("poststate", dict, "table")):
            if not isinstance(raw.get(key), kind):
                refuse("the {} of operation {} is missing or is not a {}".format(key, i, words))
        for state in ("prestate", "poststate"):
            for key, value in raw[state].items():
                if type(value) is not (int if key in ("mode", "size") else str):
                    refuse("the {} of operation {} holds a {} of the wrong type".format(state, i, key))
        ops.append({"op": raw["op"], "path": raw["path"],
                    "prestate": dict(raw["prestate"]), "poststate": dict(raw["poststate"])})
    return ops


# _op_at_prestate was removed: unused after the contained reverse-swap redesign (dead code).

def _is_store_folder(path, transition_id):
    """True when path, beneath .aiqt/pin-preimages, has the place and the name of a folder the pin makes there:
    <transition>, which is the recorded transition_id or a name that starts with "pin." (one an earlier crash
    left), and <transition>/preimages. The pin writes no FILE in the store: it installs new paths only, so there
    are no prior bytes to keep. An empty folder a person gave such a name is taken for the pin's."""
    parts = path.split("/")[2:]
    return (bool(parts) and (parts[0] == transition_id or parts[0].startswith("pin."))
            and parts[1:] in ([], ["preimages"]))


def _sweep_orphan_preimages(root_fd, transition_id):
    """Remove the folders the pin made in .aiqt/pin-preimages (_is_store_folder) and then the store itself,
    contained and no-follow, fsyncing the parent. It only ever calls rmdir, which removes no file and no filled
    folder, so an entry a person put there is kept even when it came after the check: the store then stays and
    PinError says what to do. Preimages are captured BEFORE the transition record is published, so a folder left
    with no live transition is a leftover from a crash before that publish (nothing was applied). Called by
    recover after a reversal (all preimages spent), when there is no transition record at all (a pre-intent
    crash), and by _complete_un_adopt. Returns 1, or 0 when there is no store."""
    if _journal._lstat_contained(root_fd, PREIMAGES_REL) is None:
        return 0

    def clear(pfd, name, path):
        dfd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=pfd)
        try:
            for child in _journal._listdir_fresh(dfd, repr(path)):
                if _is_store_folder("{}/{}".format(path, child), transition_id):
                    clear(dfd, child, "{}/{}".format(path, child))
        finally:
            _journal._close_fd_yielding(dfd)
        os.rmdir(name, dir_fd=pfd)
    pfd, name = _journal._open_parent(root_fd, PREIMAGES_REL)
    try:
        clear(pfd, name, PREIMAGES_REL)
        os.fsync(pfd)
    except (OSError, _journal.JournalError) as exc:
        _journal._fd_release_fault(exc)
        raise PinError("cannot remove the folder {} ({}). If it holds something the pin did not put there, move "
                       "that out of it. {}".format(PREIMAGES_REL, exc, FINISH))
    finally:
        _journal._close_fd_yielding(pfd)
    return 1


# What the check says of a folder that _can_remove_in answers False for.
CLOSED_FOLDER = ("files cannot be removed from this folder (its mode, or a read-only file system, forbids it); make it "
                 "writable")


def _can_remove_in(dfd):
    """Whether this user may remove an entry from the open folder dfd, as the system answers it for the
    effective user: write permission, and no read-only file system. For root the answer is yes whatever the
    mode. A folder without search permission needs no question here: the look at an entry in it fails, and the
    check names that. Not seen: a sticky folder that holds another user's file, and an immutable flag; there
    the removal itself fails, and _reverse_swap says what to do."""
    own = {"effective_ids": True} if os.access in os.supports_effective_ids else {}
    return os.access(".", os.W_OK, dir_fd=dfd, **own)


def _pinned_fault(pfd, name, op, converted):
    """What stands at one pinned path (name beneath the held parent descriptor pfd) that a removal would
    lose, in plain words, or None when the path is gone or holds what the pin installed: for a mkdir a
    folder, for a create a regular file with the recorded digest. The mode is not judged. No link is
    followed. A path that cannot be read, or that the record does not describe well enough to judge, is a
    fault, never a None.
    LINE ENDS: a file whose digest differs, that holds no NUL byte and in which a CR stands before every LF, is
    compared once more with each CR LF read as LF, because a checkout can write every line end that way. A match
    counts as unedited, and the path is added to the list converted, which both callers use so that no such file
    goes without a word. A person who changed every line end to CR LF themselves is not told apart from a checkout,
    and neither is a CR put before every LF of a file that is no text but holds no NUL byte. A file with only some
    line ends changed, or with a NUL byte, is named. A file whose pinned bytes hold CR LF, alone or beside LF,
    matches by its digest while untouched. With its CR LF changed to LF it is named. When each LF in it got one
    more CR, those after a CR too, it counts as unedited. One pinned with both kinds and then checked out with
    CR LF throughout is named, though nobody edited it."""
    try:
        st = _journal._lstat_at(pfd, name)
        if st is None:
            return None
        if op["op"] not in ("create", "mkdir"):
            return ("the pin's record lists it as {!r}, not as a file or a folder the pin made, so it cannot be "
                    "judged".format(op["op"]))
        made = "folder" if op["op"] == "mkdir" else "file"
        if stat.S_ISLNK(st.st_mode):
            return "it is a link now, not the {} the pin installed".format(made)
        if op["op"] == "mkdir":
            return None if stat.S_ISDIR(st.st_mode) else "it is no longer the folder the pin installed"
        if not stat.S_ISREG(st.st_mode):
            return "it is no longer the file the pin installed"
        want = op["poststate"].get("content-sha256")
        if not (isinstance(want, str) and len(want) == 64 and set(want) <= set("0123456789abcdef")):
            return "the pin's record holds no usable digest for it, so it cannot be compared"
        if st.st_size > COMPARE_MAX_BYTES:
            return ("it is larger than the {} bytes this tool compares, so it is not the file the pin installed"
                    .format(COMPARE_MAX_BYTES))
        data, opened = _journal._read_at(pfd, name, op["path"], cap=COMPARE_MAX_BYTES)
        same = hashlib.sha256(data).hexdigest() == want
        if not same and not (b"\0" not in data
                             and data.count(b"\n") == data.count(b"\r\n")
                             and hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() == want):
            return "it was edited or replaced after the pin installed it"
        now = _journal._lstat_at(pfd, name)
        if now is not None and any(getattr(now, key) != getattr(opened, key)
                                   for key in ("st_dev", "st_ino", "st_size", "st_mtime_ns")):
            return "it changed while it was being compared"
        if not same:
            converted.append(op["path"])
        return None
    except FileNotFoundError as exc:
        _journal._fd_release_fault(exc)                   # a close's exception is never read as gone
        return None
    except (OSError, _journal.JournalError) as exc:
        _journal._fd_release_fault(exc)
        return "it cannot be read ({})".format(exc)


def _search_folder(dfd, folder, pinned, found, depth):
    """Add to found, by path, every entry beneath the open folder dfd that is not in pinned: files, links
    and folders, the content of those folders included, down to SEARCH_MAX_DEPTH. An entry in pinned is left
    to its own operation. No link is followed: each folder is opened O_NOFOLLOW beneath the one that holds
    it. Raises OSError or JournalError only when dfd itself cannot be listed."""
    for name in _journal._listdir_fresh(dfd, repr(folder)):
        path = "{}/{}".format(folder, name)
        if path in pinned:
            continue
        words = "the pin did not put it there"
        try:
            st = _journal._lstat_at(dfd, name)
            if st is None:
                continue                                  # gone since the listing
            if stat.S_ISDIR(st.st_mode):
                words = "the pin did not make this folder"
                if depth >= SEARCH_MAX_DEPTH:
                    raise _journal.JournalError("more than {} folders deep".format(SEARCH_MAX_DEPTH))
                cfd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dfd)
                try:
                    _search_folder(cfd, path, pinned, found, depth + 1)
                finally:
                    _journal._close_fd_yielding(cfd)
        except (OSError, _journal.JournalError) as exc:
            _journal._fd_release_fault(exc)
            words += "; what it holds is not named here ({})".format(exc)
        found[path] = words


def _unremovable_paths(root_fd, ops, converted):
    """THE CHECK before an un-adopt removes anything: {path: what is wrong with it} over every path the pin
    installed and every entry in a folder it made, empty when all of them can be removed with nothing lost but
    what _pinned_fault and _can_remove_in say they do not see. The list converted gets the path of each file
    that matched only by its line ends (_pinned_fault). The store in .aiqt is _preimage_faults' part.
    It only reads, and it answers after it has seen all of them. A path that is gone is never in the answer,
    so once every named path is moved away the answer is empty, but for two things a line says to put right: a
    folder that stood before the pin and became a link or cannot be opened, and a folder, pinned or not (the
    project's own is "."), that holds a pinned path and from which files cannot be removed. A folder that stood
    before the pin is never searched. Beneath a pinned folder that is itself named (a link,
    another kind of object, unreadable) nothing is judged. Raises PinError for a record no moved file can
    mend: a path that is not a clean relative one or lies in .aiqt/, or a prestate other than absent, which
    _reverse_swap refuses."""
    seen, twice = {}, set()
    for i, op in enumerate(ops):
        path = op["path"]
        try:
            written = _journal._check_rel(path)[0] != ".aiqt" and op["prestate"].get("kind") == "absent"
        except _journal.JournalError:
            written = False
        if not written:
            raise PinError("the pin's record {} holds an entry no pin writes, for {!r}. This run removed nothing. "
                           "{}".format(TRANSITION_REL, path, _put_back(TRANSITION_REL)))
        if path in seen:
            twice.add(path)
        seen.setdefault(path, i)
    found, closed = {}, set()
    for i, op in enumerate(ops):
        path = op["path"]
        parts = path.split("/")
        above = ["/".join(parts[:n]) for n in range(1, len(parts))]
        if any(folder in closed for folder in above):
            continue
        try:
            pfd, name = _journal._open_parent(root_fd, path)
        except FileNotFoundError as exc:
            _journal._fd_release_fault(exc)
            continue                                      # its folder is gone, so it is gone too
        except (OSError, _journal.JournalError) as exc:
            _journal._fd_release_fault(exc)
            found[path] = ("a folder above it is a link now, is no folder or cannot be opened ({}); put that "
                           "folder right first".format(exc))
            continue
        try:
            words = _pinned_fault(pfd, name, op, converted)
            stands = _journal._lstat_at(pfd, name) is not None
            if stands and not _can_remove_in(pfd):
                found.setdefault(above[-1] if above else ".", CLOSED_FOLDER)
            if words is None and stands:
                if path in twice:
                    words = "the pin's record lists it twice, so it cannot be judged"
                elif any(seen.get(folder, -1) > i for folder in above):
                    words = "the pin's record lists it before the folder it is in, so it cannot be removed in order"
                elif op["op"] == "mkdir":
                    dfd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=pfd)
                    try:
                        _search_folder(dfd, path, seen, found, 0)
                    finally:
                        _journal._close_fd_yielding(dfd)
        except (OSError, _journal.JournalError) as exc:
            _journal._fd_release_fault(exc)
            words = "it cannot be read ({}), so what it holds was not checked".format(exc)
        finally:
            _journal._close_fd_yielding(pfd)
        if words is not None:
            found[path] = words
            if op["op"] == "mkdir" and path not in twice:
                closed.add(path)
    return found


def _preimage_faults(root_fd, transition_id):
    """The part of the check for .aiqt/pin-preimages: {path: what is wrong with it} for every entry in it, at
    every depth, that is not a folder the pin makes there (_is_store_folder), for a link or a file in the place
    of such a folder, and for one of these folders, or .aiqt itself, from which nothing can be removed. It only
    reads and follows no link. Empty when there is no store."""
    found = {}

    def look(pfd, name, path):
        try:
            st = _journal._lstat_at(pfd, name)
            if st is None:
                return
            if not stat.S_ISDIR(st.st_mode):
                found[path] = "it is a file or a link, not a folder the pin made"
                return
            dfd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=pfd)
            try:
                own = [child for child in _journal._listdir_fresh(dfd, repr(path))
                       if _is_store_folder("{}/{}".format(path, child), transition_id)]
                if own and not _can_remove_in(dfd):
                    found[path] = CLOSED_FOLDER
                _search_folder(dfd, path, {"{}/{}".format(path, child) for child in own}, found, 0)
                for child in own:
                    look(dfd, child, "{}/{}".format(path, child))
            finally:
                _journal._close_fd_yielding(dfd)
        except (OSError, _journal.JournalError) as exc:
            _journal._fd_release_fault(exc)
            found[path] = "it cannot be read ({}), so what it holds was not checked".format(exc)
    try:
        pfd, name = _journal._open_parent(root_fd, PREIMAGES_REL)
    except FileNotFoundError as exc:
        _journal._fd_release_fault(exc)
        return found
    try:
        if not _can_remove_in(pfd):
            found[PREIMAGES_REL.split("/")[0]] = CLOSED_FOLDER
        look(pfd, name, PREIMAGES_REL)
    finally:
        _journal._close_fd_yielding(pfd)
    return found


def _refuse_unless_removable(root_fd, ops, transition_id, what_next):
    """Run the check, over the pinned paths of ops (none for a recover that is no un-adopt) and over the preimage
    store, and, when it found anything, print one line for each path on stderr and raise PinError
    with what_next (nothing was removed, and what to do), which the caller prints last at exit 2. Every path
    is printed, however many there are, in path order, a folder ahead of what it holds. A path is printed as
    repr() writes it: on one line, a line end, a control or an undecodable byte as an escape, a printable
    letter outside ASCII as itself.
    When it found nothing it returns the paths of the files that match only by their line ends (_pinned_fault),
    in path order, and, when there are any, prints one line first: how many, at most LINE_END_NAMES of them by
    name, and that this run removes them. That line goes to stderr too, which prints a letter the terminal cannot
    show as an escape where stdout would raise. A run that is refused does not print it."""
    converted = []
    found = _unremovable_paths(root_fd, ops, converted)
    found.update(_preimage_faults(root_fd, transition_id))
    if found:
        print("{} path(s) stop the removal:".format(len(found)), file=sys.stderr)
        for path in sorted(found, key=lambda p: p.split("/")):
            print("  {!r}: {}".format(path, found[path]), file=sys.stderr)
        raise PinError(what_next)
    converted.sort(key=lambda p: p.split("/"))
    if converted:
        more = len(converted) - LINE_END_NAMES
        print("{} file(s) match what the pin installed only with each CR LF read as LF; they count as unedited and "
              "this run removes them: {}{}".format(len(converted), ", ".join(map(repr, converted[:LINE_END_NAMES])),
                                                   " and {} more".format(more) if more > 0 else ""), file=sys.stderr)
    return converted


def _reverse_swap(root, root_fd, ops, converted=()):
    """The reverse swap of an UN-ADOPT and of its recover (10.6): reverse a pin-transition's create/mkdir ops by
    CONTAINED removal in reverse-dependency order, with NO 9.3 journal and NO lock (the journal engine is the
    migration path's, not onboarding's). Idempotent: for each op whose prestate is prior-absence, if the target
    still EXISTS it is unlinked (file) or rmdir'd (directory); an already-absent target is skipped. A
    re-run reverses only what remains. Refuses a non-absence prestate (a write/remove op needs a preimage and
    is not an onboarding op; do_pin restricts onboarding to create/mkdir). A directory that still holds
    something is left in place and raises PinError, so the reverse stops there (never destroy adopter content).
    So does a file or a directory the system does not let go: the error gives its full path and the way on.
    Right before each removal the path is judged once more (_pinned_fault), and one that no longer holds what the
    pin installed is kept and raises PinError. So is one that matches only by its line ends and is not in
    converted, the files the check found that way and told of. By then other files may be gone, and the intent
    stands, so `recover` goes on once the person has moved that file.
    THE WINDOW THAT STAYS: a write that lands between that last comparison and the unlink right after it is
    lost with the file. No system call removes a name only while its content is unchanged."""
    for op in reversed(ops):
        path = op["path"]
        pre = op.get("prestate") or {}
        if pre.get("kind") != "absent":
            raise PinError("reverse-swap: {!r} prestate is {!r}, not prior-absence; the onboarding reverse "
                           "handles create/mkdir only (a write/remove op needs a preimage and is deferred)"
                           .format(path, pre.get("kind")))
        st = _journal._lstat_contained(root_fd, path)
        if st is None:
            continue                                      # already at prior-absence
        pfd, name = _journal._open_parent(root_fd, path)
        try:
            late = []
            words = _pinned_fault(pfd, name, op, late)
            if words is None and late and path not in converted:
                words = "its line ends became CR LF after the check"
            if words is not None:
                raise PinError("stopped at {!r}: {}. It was kept; pinned files removed before it are gone. Move "
                               "it out of its folder. {}".format(path, words, FINISH))
            if stat.S_ISDIR(st.st_mode):
                try:
                    os.rmdir(name, dir_fd=pfd)
                except FileNotFoundError:
                    pass                                  # already removed (idempotent re-run)
                except OSError as exc:
                    raise PinError("reverse-swap: cannot remove pin-created directory {!r} ({}); pinned files "
                                   "removed before it are gone. If it holds something the pin did not install, "
                                   "move that out of it, else put right what the error says. {}"
                                   .format(path, exc, FINISH))
            else:
                try:
                    os.unlink(name, dir_fd=pfd)
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    raise PinError("reverse-swap: cannot remove {!r} ({}); pinned files removed before it are gone. "
                                   "Put right what the error says. {}".format(path, exc, FINISH))
            os.fsync(pfd)
        finally:
            _journal._close_fd_yielding(pfd)


def _unfinished_fault(pfd, name, op):
    """Why recover must keep what stands at one path of an unfinished pin (name beneath the held parent descriptor
    pfd), in plain words, or None when it may be removed: the path is gone, a mkdir path holds a folder (rmdir
    then removes it only when it is empty), or a create path holds a regular file whose WHOLE content has the
    planned digest and whose mode is the planned one. The rule of un-adopt on line ends does not hold here: a
    file with CR LF for each LF is kept. The mode of a folder is not judged. No link is followed."""
    try:
        st = _journal._lstat_at(pfd, name)
        if st is None:
            return None
        if stat.S_ISLNK(st.st_mode):
            return "it is a link, and a pin makes none"
        if op["op"] == "mkdir":
            return None if stat.S_ISDIR(st.st_mode) else "it is no folder, and the pin was to make one there"
        if not stat.S_ISREG(st.st_mode):
            return "it is no regular file, and the pin was to write one there"
        data, opened = _journal._read_at(pfd, name, op["path"], cap=COMPARE_MAX_BYTES)
        if hashlib.sha256(data).hexdigest() != op["poststate"]["content-sha256"]:
            return ("it does not hold the whole content the pin was to write there: the pin stopped before that was "
                    "done, or it was made or edited by hand or by another program")
        mode, want = stat.S_IMODE(opened.st_mode), op["poststate"]["mode"]
        if mode != want:
            return "it holds the content the pin was to write there, but its mode is {:o}, not {:o}".format(mode, want)
        now = _journal._lstat_at(pfd, name)
        if now is not None and any(getattr(now, key) != getattr(opened, key)
                                   for key in ("st_dev", "st_ino", "st_size", "st_mtime_ns")):
            return "it changed while it was being compared"
        return None
    except FileNotFoundError as exc:
        _journal._fd_release_fault(exc)                   # a close's exception is never read as gone
        return None
    except (OSError, _journal.JournalError) as exc:
        _journal._fd_release_fault(exc)
        return "it cannot be read ({})".format(exc)


def _refuse_foreign_ops(ops):
    """Raise PinError, naming the record and the way on, when ops of an unfinished pin hold an entry no pin writes: a
    path that is not a clean relative one or lies in .aiqt/, another op than create or mkdir, a prestate other than
    absent, or a create without its digest or mode."""
    for op in ops:
        path, post = op["path"], op["poststate"]
        try:
            written = (_journal._check_rel(path)[0] != ".aiqt" and op["prestate"].get("kind") == "absent"
                       and (op["op"] == "mkdir" or op["op"] == "create" and {"content-sha256", "mode"} <= set(post)))
        except _journal.JournalError:
            written = False
        if not written:
            raise PinError("the pin's record {} holds an entry no pin writes, for {!r}. This run removed nothing. "
                           "{}".format(TRANSITION_REL, path, _put_back(TRANSITION_REL)))


def _take_back_pin(root_fd, ops):
    """Take back an unfinished PIN (10.3): CONTAINED removal of its paths in reverse-dependency order, each judged
    right before its own removal (_unfinished_fault), with NO 9.3 journal and NO lock. A path that must stay is
    kept and the rest goes on. A folder is only ever removed by rmdir, so one that holds something stays, and what
    must stay in it is named (_name_content). A folder the pin made that holds a named path stays; it is normally
    not named itself. A path the system does not let go is kept and named too. Prints one line for each kept path on
    stderr, in path order, also when an error ends the run early, and returns them as {path: what is wrong with it}.
    Safe to re-run: a path that is gone is passed over. Raises PinError before the first removal for a
    record with an entry no pin writes (_refuse_foreign_ops).
    WHOSE FILE: do_pin writes its record once before the first create, and it is not written again until all of them
    are done, so it does not show which creates succeeded. A file a person put at a path of the pin with the planned
    content and mode is therefore taken for the pin's and removed, and so is an empty folder.
    THE WINDOW THAT STAYS: a write that lands between the comparison and the unlink right after it is lost with
    the file."""
    _refuse_foreign_ops(ops)
    planned, kept, judged = {op["path"] for op in ops}, {}, set()
    try:
        for op in reversed(ops):
            path = op["path"]
            judged.add(path)
            try:
                pfd, name = _journal._open_parent(root_fd, path)
            except FileNotFoundError as exc:
                _journal._fd_release_fault(exc)
                continue                                  # its folder is gone, so it is gone too
            except (OSError, _journal.JournalError) as exc:
                _journal._fd_release_fault(exc)
                kept[path] = ("a folder above it is a link, is no folder or cannot be opened ({}); put that folder "
                              "right first".format(exc))
                continue
            try:
                words = _unfinished_fault(pfd, name, op)
                if words is None:
                    try:
                        if op["op"] == "mkdir":
                            os.rmdir(name, dir_fd=pfd)
                        else:
                            os.unlink(name, dir_fd=pfd)
                    except FileNotFoundError:
                        pass                              # already gone (idempotent re-run)
                    except OSError as exc:
                        words = "it cannot be removed ({})".format(exc)
                        if op["op"] == "mkdir":
                            _name_content(pfd, name, path, planned, kept, judged)
                            if any(other.startswith(path + "/") for other in kept):
                                continue                  # what is named in it is enough to go on
                if words is None:
                    os.fsync(pfd)
                else:
                    kept[path] = words
            finally:
                _journal._close_fd_yielding(pfd)
    finally:
        if kept:
            print("recover kept {} path(s):".format(len(kept)), file=sys.stderr)
            for path in sorted(kept, key=lambda p: p.split("/")):
                print("  {!r}: {}".format(path, kept[path]), file=sys.stderr)
    return kept


def _name_content(pfd, name, path, planned, kept, judged):
    """Add to kept what the pin did not put into its folder path (name beneath pfd), by _search_folder, and each
    planned path right in that folder that had its turn in this run (judged), was not kept then, holds no kept
    path and stands there all the same: something made it again. A folder that cannot be opened or listed adds
    nothing: the caller then names the folder itself."""
    try:
        dfd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=pfd)
        try:
            _search_folder(dfd, path, planned, kept, 0)
            for child in judged:
                above, _, last = child.rpartition("/")
                if (above == path and child not in kept and not any(other.startswith(child + "/") for other in kept)
                        and _journal._lstat_at(dfd, last) is not None):
                    kept[child] = "it was gone after its turn in this run, and it stands there again"
        finally:
            _journal._close_fd_yielding(dfd)
    except (OSError, _journal.JournalError) as exc:
        _journal._fd_release_fault(exc)


def _trim_last_pin_row(root, root_fd, txn):
    """Restore the pin-history to its pre-transition state during a rollback: drop the single `pin` row THIS
    transition appended (identified as the LAST row iff it is a `pin` action for the transition's target
    version), keeping every prior row (a re-adoption after un-adopt leaves [pin, un-adopt, pin...]). An empty
    result removes the file. If the last row is not this transition's (a crash before the row was appended,
    or any other shape), the history is left unchanged, never dropping a foreign row (fail-closed-safe)."""
    rows = read_history(root_fd)
    if not rows:
        return
    last = rows[-1]
    if last.get("action") == "pin" and last.get("version") == txn.get("target-version"):
        remaining = rows[:-1]
        if remaining:
            _atomic_publish(root, HISTORY_REL, _render_history(remaining))
        else:
            _remove_contained(root, HISTORY_REL)


def _complete_un_adopt(root, root_fd, ops, intent, converted):
    """Complete an un-adopt idempotently from the durable intent (10.6): reverse the onboarding ops
    (contained, each path compared once more right before it is removed), append the terminal `un-adopt`
    history row if it is not already the last row, remove pin.toml and the transition record, sweep the spent
    preimages, and remove the intent marker LAST.
    Safe to re-run at ANY crash point: every step is idempotent, so recover completes an interrupted un-adopt
    to the same terminal state. Both callers run _refuse_spoiled_history and _refuse_unless_removable first, and
    converted is what the second one returned; when the comparison here still finds a changed path, this raises
    PinError with the intent, the pin and the record in place. Each PinError raised here says that `recover` is
    next. An error of a close is raised as itself, because it can also come after the intent is gone; both callers
    print the next step after it."""
    try:
        _reverse_swap(root, root_fd, ops, converted=converted)
        rows, prev = _history_rows_and_prev(root_fd)
        if not rows or rows[-1].get("action") != "un-adopt":
            release = {"version": "", "tag-object-sha": "", "commit-sha": "", "root": "", "manifest-digest": ""}
            _append_history_row(root, rows, prev, len(rows), release, int(intent.get("quorum", 1)),
                                "un-adopt", intent.get("authorization"), None)
        _remove_contained(root, PIN_REL)
        _remove_contained(root, TRANSITION_REL)
        _sweep_orphan_preimages(root_fd, intent["transition-id"])
        _remove_contained(root, UNADOPT_REL)
    except (PinError, _journal.JournalError, OSError) as exc:
        _journal._fd_release_fault(exc)                   # a close's exception stays itself: all may be done
        if str(exc).endswith(FINISH):                     # the end, not a name that holds these words
            raise
        raise PinError("{}. The un-adopt may be unfinished and pinned files may be gone already. Put right what the "
                       "error says. {}".format(exc, FINISH)) from exc


def _pin_transition_complete(root_fd, txn, ops):
    """True if a pin.toml plus a chain-valid terminal history row already exist and agree with an APPLIED
    transition, so it is a fully-published pin missing only its committed marker; recovery then rolls
    FORWARD (mark committed) rather than tearing down a successful pin."""
    current = read_pin(root_fd)
    if current is None:
        return False
    rows = read_history(root_fd)
    if not rows or verify_chain(rows):
        return False
    last = rows[-1]
    if last.get("version") != (current.get("release") or {}).get("version"):
        return False
    if last.get("version") != txn.get("target-version"):
        return False
    return all(_journal._poststate_verifies(root_fd, op) for op in ops)


def _validate_unadopt_intent(intent, txn_rec, pin_present):
    """Validate a durable un-adopt INTENT before recover acts on it (guard-input-soundness): a well-formed
    record with a non-empty transition-id, complete authorization, and a positive-int quorum, that BINDS to
    the live state - either its transition-id matches the present pin-transition, or the transition AND the
    pin are both already absent (the un-adopt passed pin+transition removal, only terminal-row/intent cleanup
    remains). Any other shape is forged or inconsistent and is refused fail-closed, so recover never mutates
    on an unvalidated marker (a genuine crash always leaves a well-formed, authorized intent)."""
    if not isinstance(intent, dict):
        raise PinError("recover: un-adopt intent is not a table; refusing (guard-input-soundness)")
    tid = intent.get("transition-id")
    if not isinstance(tid, str) or not tid:
        raise PinError("recover: un-adopt intent lacks a valid transition-id; refusing")
    auth = intent.get("authorization")
    if not isinstance(auth, dict):
        raise PinError("recover: un-adopt intent authorization is not a table; refusing")
    for _k in ("authorizer", "utc", "reason"):
        if not isinstance(auth.get(_k), str) or not auth.get(_k):
            raise PinError("recover: un-adopt intent authorization.{} must be a non-empty string; refusing "
                           "(a recovery never fabricates an unauthorized reversal, 10.4)".format(_k))
    q = intent.get("quorum", 1)
    if not isinstance(q, int) or isinstance(q, bool) or q < 1:
        raise PinError("recover: un-adopt intent quorum is not a positive integer; refusing")
    if txn_rec is not None:
        if txn_rec.get("transition-id") != tid:
            raise PinError("recover: un-adopt intent transition-id {!r} does not match the present transition "
                           "{!r}; refusing a forged/mismatched intent".format(tid, txn_rec.get("transition-id")))
    elif pin_present:
        raise PinError("recover: un-adopt intent with a live pin but no matching transition record "
                       "(inconsistent/forged); refusing")


# _recover_open_journal was removed: pin DETECTS+BLOCKS an open migration journal
# (do_pin / do_recover / doctor) but does NOT recover it - reconciling a migration journal is
# the deferred migration tool's job, and recovering it here reached the engine's absolute-path
# preimage restore (an off-tree write). Detection uses is_terminal read-only (bounded R2).

def _what_stands(root_fd, recorded, dangling_pin):
    """What recover adds when it found nothing to recover, so that no one takes that for a project without the pack:
    whether the pack still counts as pinned here, or, where it cannot know, what it did not look at, and how to go
    on. recorded says that a committed record is there: with pin.toml beside it the pack counts as pinned, and
    pin.toml is not read. Without a record the list of the pack's files is gone, and it goes by what pin.toml says,
    when that can be read, or by dangling_pin (the last row of the history is no un-adopt). Every text says that no
    file of the pack was looked at."""
    pin_there, note = _journal._lstat_contained(root_fd, PIN_REL) is not None, ""
    take_out = "`un-adopt`"
    if recorded and pin_there:
        return ("This run removed nothing and looked at no file of the pack. {} is there beside its committed record, "
                "so the pack counts as pinned in this project. To take it out, run {}".format(PIN_REL, take_out))
    if recorded:
        return ("This run removed nothing and looked at no file of the pack, and {} is not there. If the project still "
                "holds files of the pack: {}".format(PIN_REL, _put_back(PIN_REL, then=take_out)))
    try:
        pin_says = read_pin(root_fd) is not None
    except PinError:
        pin_says = False
    if pin_there and not pin_says:                        # it can go between the look above and the read
        note = ("{} is there, but this run cannot use it. " if _journal._lstat_contained(root_fd, PIN_REL)
                is not None else "{} is not there any more. ").format(PIN_REL)
    way = _put_back(*(() if pin_says else (PIN_REL,)), TRANSITION_REL, then=take_out)
    if pin_says or dangling_pin:
        return ("But the pack still stands in this project by what {} says. This run looked at no file of the pack, "
                "because the list of them stood in the missing record {}. To take the pack out: {}"
                .format(PIN_REL if pin_says else HISTORY_REL, TRANSITION_REL, way))
    return ("{}This run looked only at the pin's own files in .aiqt, and at no file of the pack, because the list of "
            "them stands in {}, which is not there. If the project still holds files of the pack: {}"
            .format(note, TRANSITION_REL, way))


def do_recover(root):
    """Reconcile any interrupted pin operation (10.3/10.6), idempotently and from on-disk state alone. In
    order: an interrupted UN-ADOPT (pin-unadopt.toml present) -> refuse a spoiled pin-history before anything
    more is removed (_refuse_spoiled_history), make un-adopt's check on what is left, then complete it, or, when
    a path was edited, replaced, added, cannot be judged or cannot be removed, name them all, remove nothing
    more, keep the intent and exit 2 (move them and run recover again); a committed or absent pin-transition ->
    nothing to recover (sweeping orphan preimages from a pre-intent crash, but NEVER while a pin is live), and it
    says whether the pack still counts as pinned here, or, where it cannot know, what it did not look at, and how to
    go on (_what_stands); an unfinished pin (prepared or applied) -> refuse a spoiled pin-history before anything is
    removed; then an APPLIED transition whose pin +
    terminal history row already agree -> roll FORWARD (mark committed); otherwise (prepared, or
    applied-but-incomplete) roll BACK via the contained _take_back_pin, trimming this transition's
    history row (restoring a prior un-adopted state on a re-adoption) and removing the partial
    pin/transition/preimages. When _take_back_pin kept and named a path, the history row and pin.toml go all the
    same, the transition record and the preimage store stay, and the exit is 2: the person moves the named paths
    away and runs recover again, which then ends the way back. Before either sweep of the preimage store it looks
    into the store (_preimage_faults): an entry the pin did not make there is named, nothing is removed and the
    exit is 2. Only an initial-pin transition is recoverable here. Never touches archives.
    Idempotent."""
    try:
        _journal.require_containment()
    except _journal.JournalError as exc:
        return _fail(exc)
    try:
        root_fd = _open_root_fd(root)
    except OSError as exc:
        return _fail(exc)
    told = None
    try:
        try:
            _refuse_unusable_state_folder(root_fd)
            if _blocking_open_journal(root, root_fd):
                raise PinError("recover: an open migration cutover journal is present; pin does not reconcile "
                               "migration journals (that is the deferred migration tool's job); resolve it there")
            intent = read_unadopt(root_fd)
            if intent is not None:
                txn_rec = read_transition(root_fd)
                pin_there = read_pin(root_fd) is not None     # its own error gets the text on pin.toml alone
                try:
                    _validate_unadopt_intent(intent, txn_rec, pin_there)
                except PinError as exc:
                    raise PinError("{}. This recover removed nothing. {}".format(exc, _drop_intent(root_fd)))
                if _journal._lstat_contained(root_fd, MIGRATION_REL) is not None:   # mirror do_un_adopt's B1 gate
                    raise PinError("recover: migration state (.aiqt/migration) is present; refusing to complete "
                                   "the interrupted un-adopt while migration state exists (completing it would "
                                   "orphan that state into a MALFORMED post-state, 10.6); resolve the migration first")
                _refuse_spoiled_history(root_fd)
                ops = _transition_ops(txn_rec) if txn_rec is not None else []
                converted = _refuse_unless_removable(
                    root_fd, ops, intent["transition-id"], "this recover removed nothing and the un-adopt is still "
                    "unfinished. Move every path named above out of its folder, or put right what its line says. "
                    + THEN_RUN.format("`recover`"))
                _complete_un_adopt(root, root_fd, ops, intent, converted)
                fd, root_fd = root_fd, None
                os.close(fd)
                print("recover: completed an interrupted un-adopt (transition {})"
                      .format(intent.get("transition-id")))
                if txn_rec is None:
                    print("recover: {} was missing, so this run looked at no file of the pack. An un-adopt that had come "
                          "to its last steps left none. If the project still holds files of the pack: {}".format(
                              TRANSITION_REL, _put_back(PIN_REL, TRANSITION_REL, then="`un-adopt`")))
                return EXIT_OK
            txn = read_transition(root_fd)
            if txn is None:
                preimages_present = _journal._lstat_contained(root_fd, PREIMAGES_REL) is not None
                _h = read_history(root_fd)
                dangling_pin = bool(_h) and _h[-1].get("action") != "un-adopt"
                if preimages_present and (read_pin(root_fd) is not None or dangling_pin):
                    raise PinError("recover: preimages are present alongside a live pin or a dangling (non-"
                                   "terminal) pin-history but no transition record (a tampered/partial state); "
                                   "refusing to sweep reversal preimages that may still be needed. {}"
                                   .format(_put_back(TRANSITION_REL)))
                if preimages_present:
                    _refuse_unless_removable(root_fd, [], None, "this recover removed nothing. Move every path named "
                                             "above out of its folder, or put right what its line says. "
                                             + THEN_RUN.format("`recover`"))
                stands = _what_stands(root_fd, False, dangling_pin)
                removed = _sweep_orphan_preimages(root_fd, None) if preimages_present else 0
                fd, root_fd = root_fd, None
                os.close(fd)
                if removed:
                    print("recover: no transition record; swept the orphan preimage store, as a crash before the "
                          "transition was published leaves it. {}".format(stands))
                else:
                    print("recover: no transition record; nothing to recover. {}".format(stands))
                return EXIT_OK
            phase = txn.get("phase")
            if phase == "committed":
                stands = _what_stands(root_fd, True, False)
                fd, root_fd = root_fd, None
                os.close(fd)
                print("recover: transition {} is committed; nothing to recover. {}"
                      .format(txn.get("transition-id"), stands))
                return EXIT_OK
            if phase not in ("prepared", "applied"):
                raise PinError("transition carries an unknown phase {!r}; cannot recover. {}"
                               .format(phase, _put_back(TRANSITION_REL)))
            if txn.get("action") != "pin":
                raise PinError("recover supports an interrupted initial-pin transition only; action {!r} is "
                               "deferred at this release. If the pin did not write that action: {}"
                               .format(txn.get("action"), _put_back(TRANSITION_REL)))
            ops = _transition_ops(txn)
            transition_id = txn["transition-id"]
            _refuse_spoiled_history(root_fd)
            if phase == "applied" and _pin_transition_complete(root_fd, txn, ops):
                committed = dict(txn)
                committed["phase"] = "committed"
                committed["ops"] = ops
                _atomic_publish(root, TRANSITION_REL, _render_transition(committed))
                fd, root_fd = root_fd, None
                os.close(fd)
                print("recover: transition {} was fully applied; rolled FORWARD to committed"
                      .format(transition_id))
                return EXIT_OK
            _refuse_unless_removable(root_fd, [], transition_id, "this recover removed nothing and the pin is still "
                                     "interrupted. Move every path named above out of its folder, or put right what "
                                     "its line says, and " + COPY_OUT + ". " + THEN_RUN.format("`recover`"))
            kept = _take_back_pin(root_fd, ops)
            _trim_last_pin_row(root, root_fd, txn)
            _remove_contained(root, PIN_REL)
            if kept:
                raise PinError("the pin is still interrupted and its record stays; everything else the pin installed "
                               "was taken back, but for the folders that hold a path named above. Move every path named "
                               "above away, or put right what its line says. " + FINISH)
            _remove_contained(root, TRANSITION_REL)
            _sweep_orphan_preimages(root_fd, transition_id)
        except (PinError, _journal.JournalError, OSError, KeyError, ValueError) as exc:
            told = _with_way_on(exc, root_fd)
    except BaseException:                                 # an interrupt, or an error of another kind
        if root_fd is not None:
            _journal._close_fd_yielding(root_fd)
        raise
    try:
        if root_fd is not None:                           # None once a close above released it (P1, #378): a
            _journal._close_fd_propagating(root_fd)       # failed close is never closed again
    except OSError as exc:
        told = told or exc                                # an error that came first is the one told
    if told is not None:
        code = _fail(told)
        if not isinstance(told, PinError):
            print(RECOVER_AGAIN, file=sys.stderr)
        return code
    print("recover: transition {} reversed to the prior state; re-run `pin` to retry".format(transition_id))
    return EXIT_OK


def do_status(root):
    try:
        root_fd = _open_root_fd(root)
    except OSError as exc:
        return _fail(exc)
    try:
        pin = read_pin(root_fd)
        rows = read_history(root_fd)
        txn = read_transition(root_fd)
    except PinError as exc:
        _journal._close_fd_yielding(root_fd)
        return _fail(exc)
    except BaseException:
        _journal._close_fd_quietly(root_fd)              # a raw error (e.g. a failing close below) never strands root_fd
        raise
    _journal._close_fd_propagating(root_fd)
    if pin is None and rows is None and txn is None:
        print("status: not adopted (no pin state)")
        return EXIT_OK
    print("status: pin {} history {} rows, transition phase {}".format(
        "present" if pin else "ABSENT",
        len(rows) if rows else 0,
        (txn or {}).get("phase", "none")))
    return EXIT_OK


def _fail(exc):
    print("error: {}; fail-closed".format(exc), file=sys.stderr)
    return EXIT_MALFORMED


# --- CLI ----------------------------------------------------------------------------------------------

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
        return EXIT_MALFORMED
    cmd = args[0]
    root = _arg(args, "--root")
    if root is None:
        print("error: --root DIR is required", file=sys.stderr)
        return EXIT_MALFORMED
    root = Path(os.path.abspath(root))
    authorizer, reason = _arg(args, "--authorizer"), _arg(args, "--reason")
    if cmd == "pin":
        staged = _arg(args, "--staged")
        if not staged:
            print("error: pin requires --staged DIR", file=sys.stderr)
            return EXIT_MALFORMED
        return do_pin(root, Path(staged).resolve())
    if cmd == "repin":
        return do_repin(root)
    if cmd == "carve-out":
        target = _arg(args, "--target-seq")
        try:
            target_seq = int(target) if target is not None else -1
        except ValueError:
            print("error: --target-seq must be an integer", file=sys.stderr)
            return EXIT_MALFORMED
        return do_carve_out(root, target_seq)
    if cmd == "recover":
        return do_recover(root)
    if cmd == "un-adopt":
        return do_un_adopt(root, authorizer, reason)
    if cmd == "status":
        return do_status(root)
    print("error: unknown subcommand {!r}".format(cmd), file=sys.stderr)
    return EXIT_MALFORMED


# --- self-test (plan 4.5) -----------------------------------------------------------------------------

def _write_staged(base, ops, payloads, release, markers):
    staged = base
    (staged / "payload").mkdir(parents=True, exist_ok=True)
    for rel, data in payloads.items():
        p = staged / "payload" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    (staged / "plan.json").write_text(json.dumps({"ops": ops}), encoding="utf-8")
    lines = ['[release]']
    for k, v in release.items():
        lines.append('{} = "{}"'.format(k, v))
    lines.append("quorum = {}".format(release.get("_quorum", 1)))
    (staged / "release.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for m in markers:
        (staged / m).write_text("ok\n", encoding="utf-8")
    return staged


def _run_cli(argv):
    """Drive the CLI in-process, capturing the exit code, with a clean KILL_ENV so no crash injection
    leaks in from the migrate self-test's environment."""
    import io
    from contextlib import redirect_stdout, redirect_stderr
    saved = list(sys.argv)
    sys.argv = ["pin.py"] + argv
    buf = io.StringIO()
    try:
        with redirect_stdout(buf), redirect_stderr(buf):
            rc = main()
    finally:
        sys.argv = saved
    return rc, buf.getvalue()


def _close_vectors(base):
    """#378: _remove_contained's parent close, the representative _close_fd_yielding site. A close that
    fails while an exception unwinds lets that exception through as the same object; one that fails on the
    normal path raises; neither leaves a descriptor open (_journal._st_close_check runs them and the flips)."""
    (base / "d").mkdir(parents=True)
    ns = vars(_journal)
    sent = _journal._StSentinel("in flight at _remove_contained")

    def remove(raise_sent):
        def call(fault):
            (base / "d" / "f").write_bytes(b"x")
            real_parent, real_unlink = ns["_open_parent"], os.unlink

            def parent_spy(root_fd, relpath):
                pfd, name = real_parent(root_fd, relpath)
                return fault.arm(pfd), name

            def unlink_spy(*args, **kwargs):
                if raise_sent:
                    raise sent
                return real_unlink(*args, **kwargs)
            ns["_open_parent"], os.unlink = parent_spy, unlink_spy
            try:
                _remove_contained(base, "d/f")
            finally:
                ns["_open_parent"], os.unlink = real_parent, real_unlink
        return call

    return (("pin site _remove_contained: finally while an exception unwinds", True, "AR", remove(True),
             lambda e: e is sent),
            ("pin site _remove_contained: normal path", False, "BR", remove(False), None))


def _recover_close_vectors(base, onop, onpay, rel1):
    """#378 P1: do_recover's four early closes of root_fd (un-adopt completed, no transition record,
    committed, rolled FORWARD). Each close fails after releasing its number to a reuser; the failure must
    surface through _fail and the closes after them must not close the number again. Returns (vectors, reverted,
    prints): the vectors run against do_recover; `reverted` runs the same four against the pre-fix
    do_recover (a bare os.close(root_fd), then an unguarded close after it), which the caller requires
    red by REUSE; `prints` runs, fixed and pre-fix, a print that raises after a successful close."""
    import errno
    import inspect
    import io
    from contextlib import redirect_stderr, redirect_stdout
    count = iter(range(1 << 16))

    def fixture(kind):
        root = base / "{}-{}".format(kind, next(count)) / "root"
        root.mkdir(parents=True)
        if kind == "none":
            return root
        _run_cli(["pin", "--root", str(root), "--staged",
                  str(_write_staged(root.parent / "s", onop, onpay, rel1, []))])
        with _RootFd(root) as fd:
            txn = read_transition(fd)
        if kind == "unadopt":
            _atomic_publish(root, UNADOPT_REL, _render_unadopt({
                "transition-id": txn["transition-id"], "target-version": txn.get("target-version", ""),
                "quorum": 1, "utc": _utc_now(),
                "authorization": {"authorizer": "ops", "utc": _utc_now(), "reason": "reverse"}}))
        elif kind == "applied":
            applied = dict(txn, phase="applied", ops=_transition_ops(txn))
            _atomic_publish(root, TRANSITION_REL, _render_transition(applied))
        return root

    def recover(kind, fn):
        def call(fault):
            root = fixture(kind)
            g = fn.__globals__
            real_open, real_fail = g["_open_root_fd"], g["_fail"]

            def open_spy(path):
                g["_open_root_fd"] = real_open
                return fault.arm(real_open(path))

            def fail_spy(exc):
                raise exc
            g["_open_root_fd"], g["_fail"] = open_spy, fail_spy
            try:
                with redirect_stdout(io.StringIO()):
                    fn(root)
            finally:
                g["_open_root_fd"], g["_fail"] = real_open, real_fail
        return call

    def printing(fn):
        """A print that raises after the close succeeded, its number already taken by a reuser: returns
        (exit code, whether the reuser still owns the number). The root descriptor's close puts the reuser's
        pipe on the number with dup2 instead of freeing it (#378 P1), so the number is never free for a
        real lane to take meanwhile and is closed here only while it still names that pipe."""
        root, g = fixture("none"), fn.__globals__
        real_open, real_close, seen = g["_open_root_fd"], os.close, {}

        def open_spy(path):
            seen["fd"] = real_open(path)
            return seen["fd"]

        def close_spy(fd):
            if fd != seen.get("fd") or "ident" in seen:
                return real_close(fd)
            rfd, wfd = os.pipe()                          # opened while the number is still held
            try:
                os.dup2(rfd, fd)                          # the close: the number goes straight to the reuser
                st = os.fstat(fd)
                seen["ident"] = (st.st_dev, st.st_ino)
            finally:
                real_close(rfd)
                real_close(wfd)

        def print_spy(*args, **kwargs):
            del g["print"]                                # one shot: _fail's own print is the real one
            raise OSError(errno.EPIPE, "self-test injected print failure")
        g["_open_root_fd"], g["print"] = open_spy, print_spy
        os.close = close_spy
        try:
            with redirect_stderr(io.StringIO()):
                rc = fn(root)
        finally:
            os.close = real_close
            g["_open_root_fd"] = real_open
            g.pop("print", None)
        try:
            st = os.fstat(seen["fd"])
            owned = (st.st_dev, st.st_ino) == seen["ident"]
        except (KeyError, OSError):
            owned = False
        if owned:
            os.close(seen["fd"])
        return rc, owned

    source = inspect.getsource(do_recover)
    for new, old, n in (("fd, root_fd = root_fd, None\n                os.close(fd)\n", "os.close(root_fd)\n", 4),
                        ("if root_fd is not None:", "if True:", 2)):
        if source.count(new) != n:
            raise AssertionError("do_recover close revert: {!r} found {} times, not {}".format(
                new, source.count(new), n))
        source = source.replace(new, old)
    ns = dict(globals())
    exec(compile(source, __file__, "exec"), ns)
    kinds = ("unadopt", "none", "committed", "applied")
    vectors = tuple(("pin site do_recover ({}): the early close of root_fd".format(kind), False, "",
                     recover(kind, do_recover), None) for kind in kinds)
    return vectors, tuple((kind, recover(kind, ns["do_recover"])) for kind in kinds), \
        (lambda: printing(do_recover), lambda: printing(ns["do_recover"]))


def _removal_rows(base, rel, check, dr):
    """T32 to T59: what un-adopt and recover do with a file a person edited or added, with a folder, a record or a
    system call that stops them, and where the refusal texts lead. T60 to T71: what the recover of an unfinished pin
    removes and keeps. T72 to T79: what pin refuses before it writes. T80 to T98: a pin-history that cannot be used
    or is missing, more texts that name a next step, and parts of the three commands, each alone. T99 to T102: the
    texts followed step by step from each state of the pin's files, and single words of them. T103 to T109: what the
    doctor says of a record beside what recover does with it, a record that changes and a close that fails while a
    text is worded, and first texts that the end alone would not show to be wrong. T110 and T111: an interrupt while a
    text is worded, and what the three commands say beside an open migration journal. T112 to T119: the doctor beside
    an intent, a pin.toml with a release of another type or one that goes away, closes that fail in the doctor and
    while a text is worded, the closed sentence of the texts, the one close of the project folder, and a .aiqt that
    cannot be opened. T120: an un-adopt after a run of the pinned doctor. Most rows pin the same
    small plan into a tree of their own: a folder d with d/f, d/g and d/sub/h, and top beside notes.txt. check(name,
    cond) records a row; dr(root) is the doctor's exit code. A row a mode cannot build for root prints SKIP and is not
    counted."""
    import ast
    import io
    import re
    import subprocess
    from contextlib import redirect_stdout
    plan = [{"op": "mkdir", "path": "d", "mode": 0o755}, {"op": "create", "path": "d/f", "mode": 0o644},
            {"op": "create", "path": "d/g", "mode": 0o644}, {"op": "mkdir", "path": "d/sub", "mode": 0o755},
            {"op": "create", "path": "d/sub/h", "mode": 0o644}, {"op": "create", "path": "top", "mode": 0o644}]
    bytes_of = {"d/f": b"f\n", "d/g": b"g\n", "d/sub/h": b"h\n", "top": b"top\n"}

    def pinned(case, plan=plan, bytes_of=bytes_of, stood=()):
        """A tree of its own with the plan pinned into it; stood names files of the person's that stand first."""
        root = base / case / "root"
        root.mkdir(parents=True)
        for own in ("notes.txt",) + tuple(stood):
            (root / own).parent.mkdir(exist_ok=True)
            (root / own).write_bytes(b"mine, beside the pin\n")
        ops = [dict(op) for op in plan]
        rc, _ = _run_cli(["pin", "--root", str(root), "--staged",
                          str(_write_staged(base / case / "s", ops, bytes_of, rel, []))])
        check("{}: the fixture pin exits 0".format(case), rc == 0)
        return root

    def tree(root):
        """Every path beneath root with its kind and bytes, or its link target."""
        out = {}
        for path in sorted(root.rglob("*")):
            key = str(path.relative_to(root))
            out[key] = (("link", os.readlink(path)) if path.is_symlink() else ("dir", b"") if path.is_dir()
                        else ("file", path.read_bytes()))
        return out

    heard = []                                            # what hear is given, for T116

    def hear(got):
        heard.append(got[1])
        return got

    def un_adopt(root):
        return hear(_run_cli(["un-adopt", "--root", str(root), "--authorizer", "ops", "--reason", "reverse"]))

    def recover(root):
        return hear(_run_cli(["recover", "--root", str(root)]))

    def named(out):
        """The paths the refusal names, in its order, each as printed."""
        return [line[2:].split(": ", 1)[0] for line in out.splitlines() if line.startswith("  ")]

    def move(root, rel_path):
        if os.path.lexists(root / rel_path):              # gone only when the row before it is red already
            os.rename(root / rel_path, base / "moved-{}".format(len(list(base.glob("moved-*")))))

    def finished(case, root, rc):
        with _RootFd(root) as fd:
            rows = read_history(fd) or [{}]
        check("{}: it then exits 0 with the terminal history row, and only the person's file is left"
              .format(case),
              rc == 0 and rows[-1].get("action") == "un-adopt" and dr(str(root)) == 0
              and left(root) == ["notes.txt"] and not os.path.lexists(root / PREIMAGES_REL))

    def left(root):
        return sorted(k for k in tree(root) if not k.startswith(".aiqt"))

    def write_intent(root):
        with _RootFd(root) as fd:
            txn = read_transition(fd)
        _atomic_publish(root, UNADOPT_REL, _render_unadopt({
            "transition-id": txn["transition-id"], "target-version": txn.get("target-version", ""),
            "quorum": 1, "utc": _utc_now(),
            "authorization": {"authorizer": "ops", "utc": _utc_now(), "reason": "reverse"}}))

    # T32: one edited and one own file: both named, nothing removed, no intent; then moved, and finished.
    t = pinned("T32")
    (t / "d" / "f").write_bytes(b"f, edited\n")
    (t / "d" / "own.txt").write_bytes(b"mine\n")
    before = tree(t)
    rc, out = un_adopt(t)
    check("T32: an edited and an own file stop un-adopt at exit 2, both named in order, never notes.txt",
          rc == 2 and named(out) == ["'d/f'", "'d/own.txt'"] and "nothing was removed" in out)
    check("T32: nothing was removed or changed, and no intent was written",
          tree(t) == before and not (t / UNADOPT_REL).exists())
    rc, _ = recover(t)
    check("T32: recover after the refusal exits 0 and changes nothing", rc == 0 and tree(t) == before)
    move(t, "d/f")
    move(t, "d/own.txt")
    finished("T32", t, un_adopt(t)[0])

    # T33: only an edited file. A pinned file already deleted and a mode changed alone do not stop it.
    t = pinned("T33")
    (t / "top").write_bytes(b"top, edited\n")
    (t / "d" / "g").unlink()
    os.chmod(t / "d" / "f", 0o600)
    os.chmod(t / "d" / "sub", 0o700)
    before = tree(t)
    rc, out = un_adopt(t)
    check("T33: only the edited file is named, not the deleted one or a changed mode; exit 2, nothing removed",
          rc == 2 and named(out) == ["'top'"] and tree(t) == before)
    move(t, "top")
    finished("T33", t, un_adopt(t)[0])

    # T34: a pinned file and a pinned folder replaced by links: named, not followed, their targets kept.
    t = pinned("T34")
    outside = base / "T34" / "outside"
    outside.mkdir()
    (outside / "h").write_bytes(b"h\n")
    move(t, "top")
    move(t, "d/sub")
    os.symlink(str(outside / "h"), str(t / "top"))
    os.symlink(str(outside), str(t / "d" / "sub"))
    before = tree(t)
    rc, out = un_adopt(t)
    check("T34: a link in place of a pinned file or folder is named, exit 2, nothing removed",
          rc == 2 and named(out) == ["'d/sub'", "'top'"] and out.count("it is a link now") == 2
          and tree(t) == before)
    move(t, "top")
    move(t, "d/sub")
    finished("T34", t, un_adopt(t)[0])
    check("T34: the link's target is untouched", (outside / "h").read_bytes() == b"h\n")

    # T35: own files in deeper folders, __pycache__ included, and names that are not plain ASCII or one line.
    t = pinned("T35")
    (t / "d" / "sub" / "deep" / "er").mkdir(parents=True)
    (t / "d" / "sub" / "deep" / "er" / "own").write_bytes(b"mine\n")
    (t / "d" / "__pycache__").mkdir()
    (t / "d" / "__pycache__" / "x.pyc").write_bytes(b"x")
    (t / "d" / "two\nlines").write_bytes(b"mine\n")
    (t / "d" / "caf\u00e9").write_bytes(b"mine\n")
    before = tree(t)
    rc, out = un_adopt(t)
    check("T35: every own entry is named by its path, one line each, a line end escaped",
          rc == 2 and tree(t) == before and named(out) == [
              "'d/__pycache__'", "'d/__pycache__/x.pyc'", "'d/caf\u00e9'", "'d/sub/deep'", "'d/sub/deep/er'",
              "'d/sub/deep/er/own'", "'d/two\\nlines'"])
    check("T35: the doctor still calls the pin whole after the refusal", dr(str(t)) == 0)
    for own in ("d/__pycache__", "d/caf\u00e9", "d/sub/deep", "d/two\nlines"):
        move(t, own)
    finished("T35", t, un_adopt(t)[0])

    # T36: a file that cannot be read, and one too large to compare. A mode stops no read by root, so for
    # root (and only then) the read of that one name is made to fail the way it fails for anyone else.
    t = pinned("T36")
    os.chmod(t / "d" / "f", 0)
    os.truncate(t / "top", COMPARE_MAX_BYTES + 1)
    real_read = _journal._read_at

    def read_spy(pfd, name, relpath, cap=None):
        if relpath == "d/f" and os.geteuid() == 0:
            raise PermissionError(13, "Permission denied", name)
        return real_read(pfd, name, relpath, cap=cap)
    _journal._read_at = read_spy
    try:
        rc, out = un_adopt(t)
    finally:
        _journal._read_at = real_read
    check("T36: an unreadable and an oversize pinned file are named, exit 2, nothing removed, no intent",
          rc == 2 and named(out) == ["'d/f'", "'top'"] and "it cannot be read" in out
          and "larger than the" in out and (t / "d" / "g").is_file() and (t / "top").is_file()
          and not (t / UNADOPT_REL).exists())
    move(t, "d/f")
    move(t, "top")
    finished("T36", t, un_adopt(t)[0])

    # T37: a half finished un-adopt (intent present, some files gone) and a file edited meanwhile.
    t = pinned("T37")
    write_intent(t)
    (t / "top").unlink()
    (t / "d" / "sub" / "h").unlink()
    (t / "d" / "f").write_bytes(b"f, edited\n")
    before = tree(t)
    rc, out = recover(t)
    check("T37: recover names only the edited file, exits 2, and keeps the file, the intent and the rest",
          rc == 2 and named(out) == ["'d/f'"] and tree(t) == before and (t / UNADOPT_REL).is_file())
    move(t, "d/f")
    finished("T37", t, recover(t)[0])

    # T38: a file edited between the check and its own removal, by the _open_parent seam _close_vectors uses:
    # the edit lands when the reverse, with top already gone, comes to d/f.
    t = pinned("T38")
    real_parent = _journal._open_parent

    def parent_spy(root_fd, relpath):
        if relpath == "d/f" and not (t / "top").exists():
            (t / "d" / "f").write_bytes(b"f, edited late\n")
        return real_parent(root_fd, relpath)
    _journal._open_parent = parent_spy
    try:
        rc, out = un_adopt(t)
    finally:
        _journal._open_parent = real_parent
    check("T38: a file edited after the check is kept, exit 2, it is named and the intent stands",
          rc == 2 and "stopped at 'd/f'" in out and (t / "d" / "f").is_file()
          and (t / "d" / "f").read_bytes() == b"f, edited late\n" and not (t / "top").exists()
          and (t / UNADOPT_REL).is_file() and (t / PIN_REL).is_file())
    rc, out = un_adopt(t)
    check("T38: a second un-adopt says to run recover", rc == 2 and "run `recover`" in out)
    rc, out = recover(t)
    check("T38: recover names the kept file, exits 2 and keeps it",
          rc == 2 and named(out) == ["'d/f'"] and (t / "d" / "f").is_file())
    move(t, "d/f")
    finished("T38", t, recover(t)[0])

    # T39: a record edited by hand. An entry that cannot be judged is named and moving the file goes on; a
    # prestate no pin writes is refused before anything is removed, where the reverse would stop half way.
    t = pinned("T39")
    record = (t / TRANSITION_REL).read_text(encoding="utf-8")
    digest = hashlib.sha256(bytes_of["d/f"]).hexdigest()
    absent = 'path = "d"\nprestate = { kind = "absent" }'
    check("T39: the fixture record holds the digest and the prestate the row edits",
          record.count(digest) == 1 and record.count(absent) == 1)
    (t / TRANSITION_REL).write_text(record.replace(absent, 'path = "d"\nprestate = { kind = "dir" }'),
                                    encoding="utf-8")
    before = tree(t)
    rc, out = un_adopt(t)
    check("T39: a prestate no pin writes is refused with nothing removed and no intent",
          rc == 2 and "an entry no pin writes" in out and tree(t) == before)
    (t / TRANSITION_REL).write_text(record.replace(digest, ""), encoding="utf-8")
    before = tree(t)
    rc, out = un_adopt(t)
    check("T39: a file whose digest is missing from the record is named, nothing removed",
          rc == 2 and named(out) == ["'d/f'"] and "no usable digest" in out and tree(t) == before)
    move(t, "d/f")
    finished("T39", t, un_adopt(t)[0])

    # T40: the control, an untouched pin: nothing is named and un-adopt finishes.
    t = pinned("T40")
    rc, out = un_adopt(t)
    check("T40: an untouched pin is removed with no path named", named(out) == [])
    finished("T40", t, rc)

    # T41: the check alone, over records no pin writes and over a folder deeper than it names.
    t = base / "T41" / "root"
    deep = t.joinpath("deep", *["n"] * (SEARCH_MAX_DEPTH + 3))
    deep.mkdir(parents=True)
    (t / "d").mkdir()
    (t / "d" / "f").write_bytes(b"f\n")
    (t / "real").mkdir()
    os.symlink("real", str(t / "old"))

    def op(kind, path, prestate="absent"):
        return {"op": kind, "path": path, "prestate": {"kind": prestate},
                "poststate": {"content-sha256": hashlib.sha256(b"f\n").hexdigest()}}

    def judged(*ops):
        with _RootFd(t) as fd:
            try:
                return _unremovable_paths(fd, list(ops), [])
            except PinError as exc:
                return "refused" if "an entry no pin writes" in str(exc) else str(exc)
    folder, one = op("mkdir", "d"), op("create", "d/f")
    shapes = (("listed twice", "lists it twice", (folder, one, one)),
              ("listed before its folder", "before the folder it is in", (one, folder)),
              ("of another kind", "lists it as 'write'", (folder, op("write", "d/f"))))
    for what, words, ops in shapes:
        found = judged(*ops)
        check("T41: a pinned file {} is named".format(what), list(found) == ["d/f"] and words in found["d/f"])
    found = judged(op("create", "old/x"))
    check("T41: a path beneath a folder that became a link is named, and its line names the cause",
          list(found) == ["old/x"] and "a folder above it is a link now" in found["old/x"])
    check("T41: a path in .aiqt/ or one that climbs out is refused as no entry a pin writes",
          judged(op("create", ".aiqt/pin.toml")) == "refused" and judged(op("create", "../x")) == "refused")
    found = judged(op("mkdir", "deep"))
    last = "/".join(["deep"] + ["n"] * (SEARCH_MAX_DEPTH + 1))
    check("T41: a folder too deep to search is named and its line says that its content is not",
          len(found) == SEARCH_MAX_DEPTH + 1 and "is not named here" in found.get(last, ""))
    (t / "d" / "f").unlink()
    check("T41: once the file is moved away none of the three records stops the removal",
          all(judged(*ops) == {} for _what, _words, ops in shapes))

    def store_of(root):
        """The inner folder the pin made in its preimage store, relative to root."""
        return str(next((root / PREIMAGES_REL).glob("pin.*/preimages")).relative_to(root))

    def interrupt(root):
        """Turn a finished pin into one that was interrupted before it was published."""
        with _RootFd(root) as fd:
            txn = read_transition(fd)
        _atomic_publish(root, TRANSITION_REL, _render_transition(dict(txn, phase="prepared",
                                                                      ops=_transition_ops(txn))))
        _remove_contained(root, PIN_REL)

    # T42: own files in the preimage store, one of them deeper: named, and kept even when one comes late.
    t = pinned("T42")
    inner = store_of(t)
    mine = PREIMAGES_REL + "/mine.txt"
    (t / mine).write_bytes(b"mine\n")
    (t / inner / "own.txt").write_bytes(b"mine too\n")
    before = tree(t)
    rc, out = un_adopt(t)
    check("T42: own files in the preimage store stop un-adopt at exit 2, both named, nothing removed, no intent",
          rc == 2 and named(out) == [repr(mine), repr(inner + "/own.txt")] and tree(t) == before)
    move(t, mine)
    move(t, inner + "/own.txt")
    late, real_parent = PREIMAGES_REL + "/late.txt", _journal._open_parent

    def late_spy(root_fd, relpath):
        if relpath == TRANSITION_REL and not (t / PIN_REL).exists():
            (t / late).write_bytes(b"mine, late\n")
        return real_parent(root_fd, relpath)
    _journal._open_parent = late_spy
    try:
        rc, out = un_adopt(t)
    finally:
        _journal._open_parent = real_parent
    check("T42: an own file that comes into the store after the check is kept, exit 2, and recover is named",
          rc == 2 and "run `recover`" in out and (t / late).is_file() and (t / UNADOPT_REL).is_file())
    check("T42: that refusal names the store and says to move the own file out of it",
          "cannot remove the folder {}".format(PREIMAGES_REL) in out and "move that out of it" in out)
    rc, out = recover(t)
    check("T42: recover names that file, exits 2 and keeps it",
          rc == 2 and named(out) == [repr(late)] and (t / late).is_file())
    move(t, late)
    finished("T42", t, recover(t)[0])

    # T43: the same through each recover that clears the store: of an un-adopt, of a pin, and with no record.
    t = pinned("T43")
    write_intent(t)
    inner = store_of(t)
    (t / mine).write_bytes(b"mine\n")
    (t / inner / "own.txt").write_bytes(b"mine too\n")
    before = tree(t)
    rc, out = recover(t)
    check("T43: recover of an interrupted un-adopt names both own files in the store, exit 2, nothing removed",
          rc == 2 and named(out) == [repr(mine), repr(inner + "/own.txt")] and tree(t) == before)
    move(t, mine)
    move(t, inner + "/own.txt")
    finished("T43", t, recover(t)[0])
    t = pinned("T43-pin")
    interrupt(t)
    inner = store_of(t)
    (t / inner / "own.txt").write_bytes(b"mine\n")
    before = tree(t)
    rc, out = un_adopt(t)
    advice = "copy out any file that you put at a path of the pack yourself with the pack's own content and mode"
    check("T43: un-adopt of an interrupted pin says to run recover, and which own file to copy out first",
          rc == 2 and "run `recover`" in out and advice in out)
    rc, out = recover(t)
    check("T43: recover of an interrupted pin names an own file in the store, exit 2, nothing removed",
          rc == 2 and named(out) == [repr(inner + "/own.txt")] and tree(t) == before)
    check("T43: that refusal says which own file to copy out before the next recover too", advice in out)
    move(t, inner + "/own.txt")
    rc, _ = recover(t)
    check("T43: it then exits 0 and the pin's own entries in the store are gone",
          rc == 0 and left(t) == ["notes.txt"] and not (t / PREIMAGES_REL).exists() and dr(str(t)) == 0)
    (t / PREIMAGES_REL / "pin.1.1" / "preimages").mkdir(parents=True)
    (t / PREIMAGES_REL / "pin.1.1" / "own.txt").write_bytes(b"mine\n")
    before = tree(t)
    rc, out = recover(t)
    check("T43: recover with no record names an own file in the store, exit 2, nothing removed",
          rc == 2 and named(out) == [repr(PREIMAGES_REL + "/pin.1.1/own.txt")] and tree(t) == before)
    move(t, PREIMAGES_REL + "/pin.1.1/own.txt")
    rc, _ = recover(t)
    check("T43: with no record it then exits 0 and the store is gone",
          rc == 0 and not (t / PREIMAGES_REL).exists() and dr(str(t)) == 0)

    # T44: the PINNED copy of this tool, run in the plain form with no option and no PYTHON variable, takes
    # itself out: nothing it imports leaves a __pycache__ in a folder of the pack.
    pack = Path(__file__).resolve().parent.parent
    copied = ("tools/_journal.py", "tools/_optlevel.py", "tools/pin.py")
    t = pinned("T44", [{"op": "mkdir", "path": "tools"}] + [{"op": "create", "path": path} for path in copied],
               {path: (pack / path).read_bytes() for path in copied})
    plain = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    child = subprocess.run([sys.executable, str(t / "tools" / "pin.py"), "un-adopt", "--root", str(t),
                            "--authorizer", "ops", "--reason", "reverse"],
                           env=plain, capture_output=True, text=True, timeout=120)
    check("T44: the pinned copy of the tool names nothing of its own making", named(child.stderr) == [])
    finished("T44", t, child.returncode)

    # T45: line ends. A checkout wrote CR LF everywhere: unedited. One more edited line, or a file pinned with
    # CR LF that holds LF now: named.
    def checked_out(root):
        for path in bytes_of:
            (root / path).write_bytes(bytes_of[path].replace(b"\n", b"\r\n"))
    t = pinned("T45")
    checked_out(t)
    rc, out = un_adopt(t)
    check("T45: files whose line ends alone became CR LF are not named", named(out) == [])
    finished("T45", t, rc)
    t = pinned("T45-edited", bytes_of=dict(bytes_of, top=b"a\r\nb\r\n"))
    checked_out(t)
    (t / "top").write_bytes(b"a\nb\n")
    (t / "d" / "f").write_bytes(b"f\r\none more\r\n")
    before = tree(t)
    rc, out = un_adopt(t)
    check("T45: a CR LF file with one more line and a file that lost its pinned CR LF are named, nothing removed",
          rc == 2 and named(out) == ["'d/f'", "'top'"] and tree(t) == before)
    move(t, "d/f")
    move(t, "top")
    finished("T45-edited", t, un_adopt(t)[0])

    # T46: folders from which files cannot be removed: one the pin made, one that stood before it, and the store.
    if os.geteuid() == 0:
        print("SKIP T46 read-only folders: running as root, whom a mode does not stop")
    else:
        t = pinned("T46", plan + [{"op": "create", "path": "old/p", "mode": 0o644}],
                   dict(bytes_of, **{"old/p": b"p\n"}), stood=("old/own.txt",))
        closed = ("d/sub", "old", PREIMAGES_REL)
        for folder in closed:
            os.chmod(t / folder, 0o555)
        before = tree(t)
        rc, out = un_adopt(t)
        check("T46: read-only folders that hold what must go are named, exit 2, nothing removed, no intent",
              rc == 2 and named(out) == [repr(PREIMAGES_REL), "'d/sub'", "'old'"]
              and out.count("files cannot be removed from this folder") == 3 and tree(t) == before)
        for folder in closed:
            os.chmod(t / folder, 0o755)
        rc, _ = un_adopt(t)
        check("T46: once they are writable it exits 0 and only the person's files are left",
              rc == 0 and left(t) == ["notes.txt", "old", "old/own.txt"])

    # T47: a file the system does not let go although the check passed, by an os.unlink that fails on it: one
    # of the pack, and the pin's own pin.toml after the pack is gone.
    def stubborn(root, held, call=un_adopt):
        """call(root), un-adopt if not named, with an os.unlink that fails on the name held."""
        real_unlink = os.unlink

        def unlink_spy(path, *args, **kwargs):
            if path == held:
                raise PermissionError(13, "Permission denied", path)
            return real_unlink(path, *args, **kwargs)
        os.supports_dir_fd.add(unlink_spy)                # or require_containment refuses before anything
        os.unlink = unlink_spy
        try:
            return call(root)
        finally:
            os.unlink = real_unlink
            os.supports_dir_fd.discard(unlink_spy)
    t = pinned("T47")
    rc, out = stubborn(t, "h")
    check("T47: a failed removal gives the full path, says that files are gone and that recover is next",
          rc == 2 and "cannot remove 'd/sub/h'" in out and "removed before it are gone" in out
          and "run `recover`" in out and not (t / "top").exists() and (t / UNADOPT_REL).is_file())
    finished("T47", t, recover(t)[0])
    t = pinned("T47-state")
    rc, out = stubborn(t, "pin.toml")
    check("T47: a failed removal of the pin's own state says that the un-adopt may be unfinished and recover is next",
          rc == 2 and "The un-adopt may be unfinished" in out and "run `recover`" in out
          and (t / PIN_REL).is_file() and (t / UNADOPT_REL).is_file())
    finished("T47-state", t, recover(t)[0])

    # T48: the record is missing. The text is followed word for word, both ways it gives.
    for case in ("T48-copy", "T48-hand"):
        t = pinned(case)
        os.rename(t / TRANSITION_REL, base / case / "copy")
        before = tree(t)
        rc, out = recover(t)
        check("{}: recover without the record exits 2, names it, removes nothing and advises no un-adopt".format(case),
              rc == 2 and "Put {} back".format(TRANSITION_REL) in out and "un-adopt" not in out.split("Put ")[0]
              and tree(t) == before)
        rc, again = un_adopt(t)
        check("{}: un-adopt without the record gives the same way on".format(case),
              rc == 2 and again.split("Put ")[1:] == out.split("Put ")[1:] and tree(t) == before)
        check("{}: the text says that a copy of the pack shows its files when the record is gone or lists none"
              .format(case), "if that file is gone or cannot be read, or holds no such line, a copy of the pack of the "
              "same version shows them" in out)
        if case == "T48-copy":                            # "Put it back ... Then run the same command again"
            os.rename(base / case / "copy", t / TRANSITION_REL)
            check("T48-copy: with the record back recover exits 0", recover(t)[0] == 0)
            finished(case, t, un_adopt(t)[0])
            continue
        move(t, "d")                                      # "take the files of the pack out by hand"
        move(t, "top")
        for state in re.findall(r"\.aiqt/[a-z-]+(?:\.toml)?", out.split("then move ")[-1]):
            move(t, state)
        rc, out = recover(t)
        check("T48-hand: with the pack and the named state out, recover exits 0 and the doctor sees no pin",
              rc == 0 and "nothing to recover" in out and dr(str(t)) == 0 and left(t) == ["notes.txt"])
        rc, _ = _run_cli(["pin", "--root", str(t), "--staged", str(base / case / "s")])
        check("T48-hand: the project can be pinned again", rc == 0 and dr(str(t)) == 0)

    # T49: a record without operations, or with a wrong type in it: refused by every reader, nothing removed.
    def outcome(call, root):
        try:
            return call(root)
        except Exception as exc:                          # a traceback is a red row, not the end of the run
            return "raised", repr(exc)
    t = pinned("T49")
    record = (t / TRANSITION_REL).read_text(encoding="utf-8")
    head = record.split("[[op]]")[0]
    absent = 'prestate = { kind = "absent" }'
    spoiled = (("no op", head), ("op = []", head + "op = []\n"), ("op = {}", head + "op = {}\n"),
               ("op = 5", head + "op = 5\n"), ("op = true", head + "op = true\n"),
               ('op = "x"', head + 'op = "x"\n'), ("op = [1]", head + "op = [1]\n"),
               ("prestate = 5", record.replace(absent, "prestate = 5", 1)),
               ("poststate = true", re.sub(r"(?m)^poststate = .*$", "poststate = true", record, count=1)),
               ("a path that is a number", re.sub(r"(?m)^path = .*$", "path = 5", record, count=1)),
               ("a digest that is a number", re.sub(r'content-sha256 = "\w+"', "content-sha256 = 5", record, count=1)),
               ("a mode that is a string", re.sub(r"mode = \d+", 'mode = "x"', record, count=1)),
               ("a schema-version that is a string", record.replace("schema-version = 1", 'schema-version = "1"')),
               ("an action that is a number", re.sub(r"(?m)^action = .*$", "action = 5", record)),
               ("a from-pin-digest that is a number", re.sub(r"(?m)^from-pin-digest = .*$", "from-pin-digest = 5",
                                                             record)),
               ("a target-version that is a number", re.sub(r"(?m)^target-version = .*$", "target-version = 5",
                                                            record)),
               ("a phase that is a number", re.sub(r"(?m)^phase = .*$", "phase = 5", record)),
               ("no transition-id", re.sub(r"(?m)^transition-id = .*\n", "", record)),
               ("a transition-id that is a number", re.sub(r"(?m)^transition-id = .*$", "transition-id = 5", record)))
    for what, body in spoiled:
        (t / TRANSITION_REL).write_text(body, encoding="utf-8")
        before = tree(t)
        if what != "a phase that is a number":            # un-adopt and the doctor refuse any odd phase: T53
            rc, out = outcome(un_adopt, t)
            check("T49: un-adopt refuses a record with {} at exit 2, names it and removes nothing".format(what),
                  body != record and rc == 2 and "{} cannot be used".format(TRANSITION_REL) in out
                  and tree(t) == before)
            if what != "a path that is a number":         # the doctor's own read of such a path fails as well
                check("T49: the doctor calls a record with {} malformed".format(what),
                      outcome(lambda root: (dr(str(root)), ""), t)[0] == 2)
        if "transition-id" not in what:                   # without a usable one the intent matches no record: T52
            (t / TRANSITION_REL).write_text(record, encoding="utf-8")
            write_intent(t)
            (t / TRANSITION_REL).write_text(body, encoding="utf-8")
            before = tree(t)
            rc, out = outcome(recover, t)
            check("T49: recover refuses a record with {} at exit 2, names it and removes nothing".format(what),
                  rc == 2 and "{} cannot be used".format(TRANSITION_REL) in out and tree(t) == before)
            _remove_contained(t, UNADOPT_REL)
    (t / TRANSITION_REL).write_text(record, encoding="utf-8")
    finished("T49", t, un_adopt(t)[0])

    # T50: four parts of the check, each alone: a file that changes under the comparison, a pinned folder that
    # cannot be read, the promised order, and another kind of object in the place of a file.
    t = pinned("T50-changing")

    def changing_read(pfd, name, relpath, cap=None):
        got = real_read(pfd, name, relpath, cap=cap)
        if relpath == "d/f":
            (t / "d" / "f").write_bytes(b"f, edited while it was read\n")
        return got
    _journal._read_at = changing_read
    try:
        rc, out = un_adopt(t)
    finally:
        _journal._read_at = real_read
    check("T50: a file that changes while it is compared is named, exit 2, and kept",
          rc == 2 and named(out) == ["'d/f'"] and "it changed while it was being compared" in out
          and (t / "d" / "f").read_bytes() == b"f, edited while it was read\n" and (t / "top").is_file())
    move(t, "d/f")
    finished("T50-changing", t, un_adopt(t)[0])

    t = pinned("T50-unreadable")
    real_list = _journal._listdir_fresh

    def list_spy(held_fd, label):                         # for root alone, whom a mode does not stop
        if label == "'d/sub'" and os.geteuid() == 0:
            raise _journal.JournalError("cannot list {}".format(label))
        return real_list(held_fd, label)
    os.chmod(t / "d" / "sub", 0)
    _journal._listdir_fresh = list_spy
    try:
        rc, out = un_adopt(t)
    finally:
        _journal._listdir_fresh = real_list
        os.chmod(t / "d" / "sub", 0o755)
    check("T50: a pinned folder that cannot be read is named, exit 2, and nothing is removed",
          rc == 2 and named(out) == ["'d/sub'"] and "so what it holds was not checked" in out
          and (t / "d" / "sub" / "h").is_file() and (t / "top").is_file())
    finished("T50-unreadable", t, un_adopt(t)[0])

    t = pinned("T50-order")
    (t / "d" / "s").mkdir()
    (t / "d" / "s" / "x").write_bytes(b"mine\n")
    (t / "d" / "s-own").write_bytes(b"mine\n")
    rc, out = un_adopt(t)
    check("T50: a folder is named right ahead of what it holds, before a name that only starts like it",
          rc == 2 and named(out) == ["'d/s'", "'d/s/x'", "'d/s-own'"])
    move(t, "d/s")
    move(t, "d/s-own")
    finished("T50-order", t, un_adopt(t)[0])

    t = pinned("T50-kind")
    move(t, "d/f")
    move(t, "top")
    (t / "d" / "f").mkdir()
    (t / "d" / "f" / "own").write_bytes(b"mine\n")
    os.mkfifo(t / "top")
    rc, out = un_adopt(t)
    check("T50: a folder and a pipe in the place of pinned files are named as another kind, exit 2, and kept",
          rc == 2 and "'top'" in named(out) and "'d/f'" in named(out)
          and out.count("it is no longer the file the pin installed") == 2
          and (t / "d" / "f" / "own").is_file() and os.path.lexists(t / "top") and (t / "d" / "g").is_file())
    move(t, "d/f")
    move(t, "top")
    finished("T50-kind", t, un_adopt(t)[0])

    # T51: an own file in a folder that stood before the pin: not named, and kept.
    t = pinned("T51", [{"op": "create", "path": "old/p", "mode": 0o644}], {"old/p": b"p\n"}, stood=("old/own.txt",))
    rc, out = un_adopt(t)
    check("T51: an own file in a folder that stood before the pin does not stop un-adopt and is kept",
          rc == 0 and named(out) == [] and left(t) == ["notes.txt", "old", "old/own.txt"]
          and (t / "old" / "own.txt").read_bytes() == b"mine, beside the pin\n")

    # T52: an intent recover cannot trust or parse: its text leads out, where un-adopt points to recover.
    for case, new in (("T52-other", 'transition-id = "other.'), ("T52-unparsable", "<<<<<<< ours\n")):
        t = pinned(case)
        write_intent(t)
        (t / UNADOPT_REL).write_text((t / UNADOPT_REL).read_text(encoding="utf-8").replace(
            'transition-id = "', new), encoding="utf-8")
        before = tree(t)
        rc, out = recover(t)
        check("{}: recover refuses the intent, exit 2, removes nothing and says to move it out".format(case),
              rc == 2 and "Move {} out of the project. Then run `un-adopt` again".format(UNADOPT_REL) in out
              and tree(t) == before)
        move(t, UNADOPT_REL)
        finished(case, t, un_adopt(t)[0])

    # The same intent with pin.toml, the record or both missing: the advice fits what is there, and is followed.
    for case, gone in (("T52-record", (TRANSITION_REL,)), ("T52-pin", (PIN_REL,)),
                       ("T52-neither", (PIN_REL, TRANSITION_REL))):
        t = pinned(case)
        write_intent(t)
        (t / UNADOPT_REL).write_text("<<<<<<< ours\n", encoding="utf-8")
        for state in gone:
            os.rename(t / state, base / case / Path(state).name)
        before = tree(t)
        rc, out = recover(t)
        check("{}: recover says to move the intent out and which files to put back before un-adopt, exit 2, nothing "
              "removed".format(case),
              rc == 2 and "Move {} out of the project".format(UNADOPT_REL) in out
              and "Put {} back as the pin wrote".format(" and ".join(gone)) in out
              and "Then run `un-adopt` again" in out and tree(t) == before)
        move(t, UNADOPT_REL)
        for state in gone:
            os.rename(base / case / Path(state).name, t / state)
        finished(case, t, un_adopt(t)[0])
    t = pinned("T52-last")
    stubborn(t, Path(UNADOPT_REL).name)
    (t / UNADOPT_REL).write_text("<<<<<<< ours\n", encoding="utf-8")
    rc, out = recover(t)
    check("T52-last: with all but the intent gone recover says to move it out and to run recover, exit 2",
          rc == 2 and "Move {} out of the project. Then run `recover` again".format(UNADOPT_REL) in out)
    move(t, UNADOPT_REL)
    finished("T52-last", t, recover(t)[0])

    # T53: another state file missing or spoiled: the text names the file to put back, and that leads out.
    for case, state, old, new in (("T53-pin", PIN_REL, None, None),
                                  ("T53-quorum", PIN_REL, "quorum = 1", "quorum = 0"),
                                  ("T53-history", HISTORY_REL, 'chain = "', 'chain = "0'),
                                  ("T53-unparsable", TRANSITION_REL, "[[op]]", "<<<<<<< ours\n[[op]]"),
                                  ("T53-action", TRANSITION_REL, 'action = "pin"\nphase = "committed"',
                                   'action = "odd"\nphase = "prepared"'),
                                  ("T53-phase", TRANSITION_REL, 'phase = "committed"', 'phase = "odd"')):
        t = pinned(case)
        kept = (t / state).read_text(encoding="utf-8")
        if old is None:
            (t / state).unlink()
        else:
            (t / state).write_text(kept.replace(old, new), encoding="utf-8")
        before = tree(t)
        rc, out = un_adopt(t)
        said = un_adopt if "run the same command again" in out else recover    # the command that text names
        check("{}: un-adopt names the state file to put back and sends no one to a recover that refuses, exit 2, "
              "nothing removed".format(case),
              rc == 2 and "Put {} back".format(state) in out and "run `recover`" not in out and tree(t) == before)
        if state == TRANSITION_REL:
            rc, out = recover(t)
            check("{}: recover names the same file to put back, exit 2, nothing removed".format(case),
                  rc == 2 and "Put {} back".format(state) in out and tree(t) == before)
        (t / state).write_text(kept, encoding="utf-8")
        if state == TRANSITION_REL:
            check("{}: with the file back recover, the command its text names, exits 0 and the pin is whole"
                  .format(case), "run the same command again" in out and recover(t)[0] == 0 and dr(str(t)) == 0)
        finished(case, t, said(t)[0])                     # the command that un-adopt's text names, to its end
    t = pinned("T53-both")
    kept, live = ((t / state).read_text(encoding="utf-8") for state in (TRANSITION_REL, PIN_REL))
    (t / TRANSITION_REL).write_text(kept.replace('phase = "committed"', 'phase = "odd"'), encoding="utf-8")
    (t / PIN_REL).unlink()
    before = tree(t)
    rc, out = un_adopt(t)
    check("T53-both: with pin.toml gone too un-adopt names both files, exit 2, nothing removed",
          rc == 2 and "Put {} back".format(TRANSITION_REL) in out and "put {} back too".format(PIN_REL) in out
          and "run `recover`" not in out and tree(t) == before)
    (t / TRANSITION_REL).write_text(kept, encoding="utf-8")
    (t / PIN_REL).write_text(live, encoding="utf-8")
    finished("T53-both", t, un_adopt(t)[0])

    # T54: line ends, by the bytes. Only a file in which every LF became CR LF, with no NUL byte, is unedited, and
    # it is told of before the first removal.
    def told(out):
        """The lines on files that match only by their line ends."""
        return [line for line in out.splitlines() if "only with each CR LF read as LF" in line]
    t = pinned("T54", bytes_of={"d/f": b"a\nb\n", "d/g": b"a\0b\n", "d/sub/h": b"a\nb\n", "top": b"a\nb\r\n"})
    (t / "d" / "f").write_bytes(b"a\r\nb\n")
    (t / "d" / "g").write_bytes(b"a\0b\r\n")
    (t / "d" / "sub" / "h").write_bytes(b"a\r\nb\r\n")
    before = tree(t)
    rc, out = un_adopt(t)
    check("T54: a file with one changed line end is named, exit 2, nothing removed",
          rc == 2 and "'d/f'" in named(out) and tree(t) == before)
    check("T54: a binary file with a CR put before its LF is named, exit 2, nothing removed",
          rc == 2 and "'d/g'" in named(out) and tree(t) == before)
    check("T54: an untouched file pinned with both kinds of line end is not named",
          rc == 2 and "'top'" not in named(out))
    check("T54: a run that is refused does not say that it removes a file", rc == 2 and told(out) == [])
    move(t, "d/f")
    move(t, "d/g")
    rc, out = un_adopt(t)
    check("T54: a file whose line ends all became CR LF is told of by number and name, and the mixed one is not",
          len(told(out)) == 1 and told(out)[0].startswith("1 file(s) ") and told(out)[0].endswith(": 'd/sub/h'"))
    finished("T54", t, rc)

    many = ["m{}".format(i) for i in range(LINE_END_NAMES + 2)]
    flat = [{"op": "create", "path": path, "mode": 0o644} for path in many]
    t = pinned("T54-many", flat, dict.fromkeys(many, b"a\n"))
    for path in many:
        (t / path).write_bytes(b"a\r\n")
    rc, out = stubborn(t, many[-1])
    wanted = ": {} and 2 more".format(", ".join(map(repr, many[:LINE_END_NAMES])))
    check("T54: more than five such files are told of by their number, five names and the number of the rest",
          len(told(out)) == 1 and told(out)[0].startswith("{} file(s) ".format(len(many)))
          and told(out)[0].endswith(wanted) and "this run removes them" in told(out)[0])
    check("T54: that line comes before the first removal",
          rc == 2 and -1 < out.find("read as LF") < out.find("cannot remove") and left(t) == many + ["notes.txt"])
    for path in many[:LINE_END_NAMES]:
        (t / path).unlink()
    rc, out = recover(t)
    check("T54: recover tells only of the files that are still there",
          len(told(out)) == 1 and told(out)[0].startswith("2 file(s) ")
          and told(out)[0].endswith(": {!r}, {!r}".format(*many[LINE_END_NAMES:])))
    finished("T54-many", t, rc)

    t = pinned("T54-late")

    def late_ends_spy(root_fd, relpath):
        if relpath == "d/f" and not (t / "top").exists():
            (t / "d" / "f").write_bytes(b"f\r\n")
        return real_parent(root_fd, relpath)
    _journal._open_parent = late_ends_spy
    try:
        rc, out = un_adopt(t)
    finally:
        _journal._open_parent = real_parent
    check("T54: a file whose line ends change after the check is named and kept, exit 2",
          rc == 2 and "stopped at 'd/f': its line ends became CR LF after the check" in out
          and (t / "d" / "f").read_bytes() == b"f\r\n")
    rc, out = recover(t)
    check("T54: recover then tells of it", len(told(out)) == 1 and told(out)[0].endswith(": 'd/f'"))
    finished("T54-late", t, rc)

    lines = b"\n" * (_journal._MAX_PRODUCT_READ_BYTES // 2 + 1)
    t = pinned("T54-size", bytes_of=dict(bytes_of, top=lines))
    (t / "top").write_bytes(b"\r" + lines.replace(b"\n", b"\n\r")[:-1])
    rc, out = un_adopt(t)
    check("T54: a file that CR LF made larger than the pin's own bound is still compared", named(out) == [])
    finished("T54-size", t, rc)

    # T55: a pin-history spoiled under an interrupted un-adopt: refused before anything is removed.
    for case, what, old, new in (
            ("T55-utc", "no utc", r"(?m)^utc = .*\n", ""),
            ("T55-authorization", "an authorization that is a string", r"(?m)^authorization = .*$",
             'authorization = "x"'),
            ("T55-list", "no list of tables", r"(?s)\[\[transition\]\].*", "transition = 5\n")):
        t = pinned(case)
        kept = (t / HISTORY_REL).read_text(encoding="utf-8")
        write_intent(t)
        (t / HISTORY_REL).write_text(re.sub(old, new, kept), encoding="utf-8")
        before = tree(t)
        rc, out = outcome(recover, t)
        check("{}: recover of an un-adopt refuses a history with {}, exit 2, names it to put back, removes nothing"
              .format(case, what), rc == 2 and "Put {} back".format(HISTORY_REL) in out and tree(t) == before)
        move(t, UNADOPT_REL)
        before = tree(t)
        rc, out = outcome(un_adopt, t)
        check("{}: un-adopt refuses it in the same way".format(case),
              rc == 2 and "Put {} back".format(HISTORY_REL) in out and tree(t) == before)
        write_intent(t)
        (t / HISTORY_REL).write_text(kept, encoding="utf-8")
        finished(case, t, recover(t)[0])

    # T56: a system call that fails: the folder of pin.toml that cannot be opened, and a close at each moment.
    t = pinned("T56-open")

    def shut_spy(root_fd, relpath):
        if relpath == PIN_REL and not (t / "top").exists():
            raise _journal.JournalError("cannot open contained directory component '.aiqt'")
        return real_parent(root_fd, relpath)
    _journal._open_parent = shut_spy
    try:
        rc, out = un_adopt(t)
    finally:
        _journal._open_parent = real_parent
    check("T56: when the folder of pin.toml cannot be opened no success is told, exit 2, and recover is next",
          rc == 2 and "un-adopt: reversed" not in out and "run `recover`" in out and (t / PIN_REL).is_file())
    finished("T56-open", t, recover(t)[0])

    def close_fails(call, root, when, skip=0):
        """call(root) with one close that fails after it released its number: the one after skip others, from the
        moment when() is true."""
        real_release, seen = _journal._close_fd_propagating, []

        def release_spy(number):
            real_release(number)
            if when():
                seen.append(number)
                if len(seen) == skip + 1:
                    raise OSError(5, "Input/output error")
        _journal._close_fd_propagating = release_spy
        try:
            return outcome(call, root)
        finally:
            _journal._close_fd_propagating = real_release
    t = pinned("T56-before")
    before = tree(t)
    rc, out = close_fails(un_adopt, t, lambda: True)
    check("T56: a close that fails before the intent is written: exit 2, nothing removed, run un-adopt again",
          rc == 2 and "Input/output error" in out and "This run removed nothing" in out
          and "Then run the same command again" in out and tree(t) == before)
    finished("T56-before", t, un_adopt(t)[0])
    t = pinned("T56-while")
    rc, out = close_fails(un_adopt, t, lambda: not (t / "top").exists())
    check("T56: a close that fails while files go: exit 2, the intent stands and recover is next",
          rc == 2 and "Input/output error" in out and "Then run `recover` again" in out and (t / UNADOPT_REL).is_file())
    rc, out = close_fails(recover, t, lambda: not (t / "d" / "g").exists())
    check("T56: the same in recover: exit 2, the intent stands and recover is to be run again",
          rc == 2 and "Input/output error" in out and "Then run `recover` again" in out
          and (t / UNADOPT_REL).is_file())
    finished("T56-while", t, recover(t)[0])
    for case, skip, what in (("T56-after", 0, "right after the intent is gone"),
                             ("T56-last", 1, "as the last one of the run")):
        t = pinned(case)
        rc, out = close_fails(un_adopt, t, lambda: not (t / "top").exists() and not (t / UNADOPT_REL).exists(), skip)
        check("{}: a close that fails {}: exit 2, not called unfinished, and recover is next".format(case, what),
              rc == 2 and "Input/output error" in out and "Then run `recover` again" in out
              and "The un-adopt may be unfinished" not in out and not (t / PIN_REL).exists())
        rc, out = recover(t)
        check("{}: recover then says that nothing is left to do".format(case), "nothing to recover" in out)
        finished(case, t, rc)
    t = pinned("T56-pin")
    interrupt(t)
    rc, out = close_fails(recover, t, lambda: not (t / PREIMAGES_REL).exists(), 1)
    check("T56: the last close of the recover of a pin fails: exit 2 and recover is to be run again",
          rc == 2 and "Input/output error" in out and "Then run `recover` again" in out)
    rc, out = recover(t)
    check("T56: that recover then says that nothing is left to do", rc == 0 and "nothing to recover" in out)

    # T57: .aiqt itself is a link, or closed to this user: both commands say so first, and what to do leads on.
    shapes = [("T57-link", None)]
    if os.geteuid() == 0:
        print("SKIP T57 closed .aiqt: running as root, whom a mode does not stop")
    else:
        shapes += [("T57-closed", 0), ("T57-search", 0o600)]
    for case, mode in shapes:
        t = pinned(case)
        state = base / case / "state"
        if mode is None:
            os.rename(t / ".aiqt", state)
            os.symlink(str(state), str(t / ".aiqt"))
        else:
            os.chmod(t / ".aiqt", mode)
        words = "Put that folder itself in its place" if mode is None else "Give this user read, write and search"
        for what, call in (("un-adopt", un_adopt), ("recover", recover)):
            rc, out = outcome(call, t)
            check("{}: {} says what is wrong with .aiqt and what to do, exit 2, nothing removed".format(case, what),
                  rc == 2 and words in out and "Then run the same command again" in out
                  and (mode is None or "the folder .aiqt cannot be used (" in out)
                  and (t / "d" / "f").is_file() and (t / "top").is_file())
        if mode is None:
            (t / ".aiqt").unlink()
            os.rename(state, t / ".aiqt")
        else:
            os.chmod(t / ".aiqt", 0o755)
        check("{}: once that is put right recover exits 0".format(case), recover(t)[0] == 0)
        finished(case, t, un_adopt(t)[0])

    # T58: other shapes of the store, and the folders above what must go.
    for case, what in (("T58-link", "a link"), ("T58-file", "a file")):
        t = pinned(case)
        move(t, PREIMAGES_REL)
        outside = base / case / "outside"
        outside.mkdir()
        (outside / "own").write_bytes(b"mine\n")
        if case == "T58-link":
            os.symlink(str(outside), str(t / PREIMAGES_REL))
        else:
            (t / PREIMAGES_REL).write_bytes(b"mine\n")
        before = tree(t)
        rc, out = un_adopt(t)
        check("{}: {} in the place of the store is named as one, exit 2, nothing removed".format(case, what),
              rc == 2 and named(out) == [repr(PREIMAGES_REL)] and "it is a file or a link, not a folder" in out
              and tree(t) == before and (outside / "own").is_file())
        move(t, PREIMAGES_REL)
        finished(case, t, un_adopt(t)[0])
    t = pinned("T58-names")
    own = [PREIMAGES_REL + "/pin.1.1/other", PREIMAGES_REL + "/pin.1.1/preimages/deeper"]
    for path in own:
        (t / path).mkdir(parents=True)
    before = tree(t)
    rc, out = un_adopt(t)
    check("T58: a folder in the store at a place or with a name the pin does not use is named, nothing removed",
          rc == 2 and named(out) == [repr(path) for path in own] and tree(t) == before)
    for path in own:
        move(t, path)
    finished("T58-names", t, un_adopt(t)[0])
    if os.geteuid() == 0:
        print("SKIP T58 closed folders: running as root, whom a mode does not stop")
    else:
        for case, folder, mode, words in (("T58-shut", PREIMAGES_REL, 0, "so what it holds was not checked"),
                                          ("T58-project", ".", 0o555, CLOSED_FOLDER),
                                          ("T58-state", ".aiqt", 0o555, CLOSED_FOLDER)):
            t = pinned(case)
            os.chmod(t / folder, mode)
            before = tree(t)
            rc, out = un_adopt(t)
            unchanged = tree(t) == before
            os.chmod(t / folder, 0o755)
            check("{}: {!r} at mode {:o} is named, exit 2, nothing removed, no intent".format(case, folder, mode),
                  rc == 2 and named(out) == [repr(folder)] and words in out and unchanged)
            finished(case, t, un_adopt(t)[0])

    # T59: the way out by hand with the record still there: the list the text points to holds every file.
    t = pinned("T59")
    (t / PIN_REL).write_text("<<<<<<< ours\n", encoding="utf-8")
    rc, out = un_adopt(t)
    check("T59: the text says which file lists the pack's files",
          rc == 2 and "each line `path = ` in {} names one".format(TRANSITION_REL) in out)
    listed = re.findall(r'(?m)^path = "(.*)"$', (t / TRANSITION_REL).read_text(encoding="utf-8"))
    for path in reversed(listed):
        move(t, path)
    for state in re.findall(r"\.aiqt/[a-z-]+(?:\.toml)?", out.split("then move ")[-1]):
        move(t, state)
    check("T59: with the listed files and the named state out only the person's file is left and no pin is seen",
          left(t) == ["notes.txt"] and recover(t)[0] == 0 and dr(str(t)) == 0)

    # T60 to T71: the recover of a pin that stopped half way removes only what holds the planned content and mode.
    def staged(case, ops, payloads, stood=()):
        """A tree with notes.txt and the files stood of the person's, and a staged pack beside it; nothing pinned."""
        root = base / case / "root"
        root.mkdir(parents=True)
        for own in ("notes.txt",) + tuple(stood):
            (root / own).parent.mkdir(exist_ok=True)
            (root / own).write_bytes(b"mine, beside the pin\n")
        _write_staged(base / case / "s", [dict(one) for one in ops], payloads, rel, [])
        return root

    def pin_it(root):
        return hear(_run_cli(["pin", "--root", str(root), "--staged", str(root.parent / "s")]))

    def pin_after(root, early):
        """pin, with early() run right before its swap, when both of its looks and its record are behind it."""
        real_apply = _journal.apply_ops

        def apply_spy(*args):
            early()
            return real_apply(*args)
        _journal.apply_ops = apply_spy
        try:
            return pin_it(root)
        finally:
            _journal.apply_ops = real_apply

    def ended(case, root, only):
        """The way on after the move: recover ends clean and leaves only the paths only."""
        rc, out = recover(root)
        check("{}: after the move recover exits 0 and the project is as before the pin".format(case),
              rc == 0 and named(out) == [] and left(root) == only and dr(str(root)) == 0
              and not (root / TRANSITION_REL).exists() and not (root / PREIMAGES_REL).exists())

    def creates(*paths):
        return [{"op": "create", "path": path, "mode": 0o644} for path in paths]
    own_words = b"MINE, a person's own words\n"

    t = staged("T60", creates("a.txt", "nodir/f"), {"a.txt": b"a\n", "nodir/f": b"planned\n"})
    rc, _ = pin_it(t)
    (t / "nodir").mkdir()
    (t / "nodir" / "f").write_bytes(own_words)
    after, _ = recover(t)
    check("T60: a file made at a planned path after a pin refused for its missing folder survives recover, exit 0",
          rc == 2 and after == 0 and (t / "nodir" / "f").is_file()
          and (t / "nodir" / "f").read_bytes() == own_words)
    t = staged("T60-late", creates("a.txt", "old/f"), {"a.txt": b"a\n", "old/f": b"planned\n"}, stood=("old/x",))
    rc, out = pin_after(t, lambda: (move(t, "old/x"), (t / "old").rmdir()))
    check("T60-late: the pin stops where a folder went away while it ran, exit 2, with a.txt installed",
          rc == 2 and "cannot open parent of 'old/f'" in out and (t / "a.txt").is_file())
    (t / "old").mkdir()
    (t / "old" / "f").write_bytes(own_words)
    rc, out = recover(t)
    check("T60-late: recover keeps and names the person's file, exit 2, the record stays and the rest is gone",
          rc == 2 and named(out) == ["'old/f'"] and left(t) == ["notes.txt", "old", "old/f"]
          and (t / "old" / "f").read_bytes() == own_words and (t / TRANSITION_REL).is_file())
    move(t, "old/f")
    ended("T60-late", t, ["notes.txt", "old"])

    t = staged("T61", creates("a.txt", "z.txt"), {"a.txt": b"a\n", "z.txt": b"planned\n"})
    rc, out = pin_after(t, lambda: (t / "z.txt").write_bytes(own_words))
    check("T61: the pin does not write over a file that appears while it runs, exit 2",
          rc == 2 and "apply of create 'z.txt' failed" in out and (t / "z.txt").read_bytes() == own_words)
    rc, out = recover(t)
    check("T61: recover keeps and names that file, exit 2, the record stays and the pin's a.txt is gone",
          rc == 2 and named(out) == ["'z.txt'"] and left(t) == ["notes.txt", "z.txt"]
          and (t / "z.txt").read_bytes() == own_words and (t / TRANSITION_REL).is_file())
    move(t, "z.txt")
    ended("T61", t, ["notes.txt"])

    # T62: the pin itself stops inside a file: half of it written, or created with nothing done to it yet.
    real_torn, real_fchmod = _journal._maybe_torn_payload, os.fchmod

    def torn_spy(fd, data, i):
        if i == 1:
            os.write(fd, data[:len(data) // 2])
            raise OSError(28, "No space left on device")

    def fchmod_spy(fd, mode):
        if (t / "b.txt").exists():
            raise OSError(5, "Input/output error")
        return real_fchmod(fd, mode)
    for case, half in (("T62-half", b"plan"), ("T62-empty", b"")):
        t = staged(case, creates("a.txt", "b.txt"), {"a.txt": b"a\n", "b.txt": b"planned\n"})
        if half:
            _journal._maybe_torn_payload = torn_spy
        else:
            os.fchmod = fchmod_spy
        try:
            rc, _ = pin_it(t)
        finally:
            _journal._maybe_torn_payload, os.fchmod = real_torn, real_fchmod
        check("{}: the pin stops inside b.txt, exit 2".format(case),
              rc == 2 and (t / "b.txt").is_file() and (t / "b.txt").read_bytes() == half)
        rc, out = recover(t)
        check("{}: recover keeps and names the file the pin did not finish, exit 2, and a.txt is gone".format(case),
              rc == 2 and named(out) == ["'b.txt'"] and "it does not hold the whole content" in out
              and left(t) == ["b.txt", "notes.txt"] and (t / TRANSITION_REL).is_file())
        move(t, "b.txt")
        ended(case, t, ["notes.txt"])

    # T63: while a kept file stands: recover says the same again, and the other commands lead to recover.
    t = staged("T63", creates("a.txt", "z.txt"), {"a.txt": b"a\n", "z.txt": b"planned\n"})
    pin_after(t, lambda: (t / "z.txt").write_bytes(own_words))
    rc, first = recover(t)
    before = tree(t)
    again, out = recover(t)
    check("T63: recover run again without the move says the same, exit 2, and changes nothing",
          rc == 2 and again == 2 and out == first and "Then run `recover` again" in out and tree(t) == before)
    rc, out = _run_cli(["status", "--root", str(t)])
    check("T63: status tells the open phase", rc == 0 and "pin ABSENT" in out and "phase prepared" in out)
    rc, out = pin_it(t)
    check("T63: a new pin is refused and sends the person to recover",
          rc == 2 and "then run `recover`" in out and tree(t) == before)
    rc, out = un_adopt(t)
    check("T63: un-adopt is refused and sends the person to recover, and the doctor does not pass",
          rc == 2 and "then run `recover`" in out and tree(t) == before and dr(str(t)) == 2)
    move(t, "z.txt")
    ended("T63", t, ["notes.txt"])

    t = pinned("T64")
    interrupt(t)
    rc, out = recover(t)
    check("T64: what the pin wrote whole is removed with nothing named, exit 0",
          rc == 0 and named(out) == [] and left(t) == ["notes.txt"] and dr(str(t)) == 0
          and not (t / TRANSITION_REL).exists() and not (t / PREIMAGES_REL).exists())

    t = pinned("T65")
    interrupt(t)
    (t / "d" / "sub" / "own.txt").write_bytes(own_words)
    rc, out = recover(t)
    check("T65: a file of the person's in a folder the pin made is kept with that folder and named alone, exit 2",
          rc == 2 and named(out) == ["'d/sub/own.txt'"]
          and left(t) == ["d", "d/sub", "d/sub/own.txt", "notes.txt"]
          and (t / "d" / "sub" / "own.txt").read_bytes() == own_words)
    move(t, "d/sub/own.txt")
    ended("T65", t, ["notes.txt"])

    # T66: a file the pin wrote whole that is not the same any more: another mode, an edit, other line ends.
    for case, change, words in (
            ("T66-mode", lambda path: os.chmod(path, 0o600), "its mode is 600, not 644"),
            ("T66-edited", lambda path: path.write_bytes(b"f, edited\n"), "it does not hold the whole content"),
            ("T66-ends", lambda path: path.write_bytes(b"f\r\n"), "it does not hold the whole content")):
        t = pinned(case)
        interrupt(t)
        change(t / "d" / "f")
        kept = (t / "d" / "f").read_bytes()
        rc, out = recover(t)
        check("{}: the file is kept and named with what is wrong, exit 2, and the rest is gone".format(case),
              rc == 2 and named(out) == ["'d/f'"] and words in out and left(t) == ["d", "d/f", "notes.txt"]
              and (t / "d" / "f").read_bytes() == kept)
        move(t, "d/f")
        ended(case, t, ["notes.txt"])

    # T67: something else stands at a planned path: links, a folder for a file, a file for a folder.
    t = pinned("T67")
    interrupt(t)
    outside = base / "T67" / "outside"
    outside.mkdir()
    (outside / "h").write_bytes(b"h\n")
    for path in ("top", "d/sub", "d/g"):
        move(t, path)
    os.symlink(str(outside / "h"), str(t / "top"))
    os.symlink(str(outside), str(t / "d" / "sub"))
    (t / "d" / "g").mkdir()
    rc, out = recover(t)
    check("T67: links and a folder at planned paths are kept and named, exit 2, and the links' targets stay",
          rc == 2 and named(out) == ["'d/g'", "'d/sub'", "'d/sub/h'", "'top'"] and out.count("it is a link, and") == 2
          and "'d/g': it is no regular file" in out and "'d/sub/h': a folder above it is a link" in out
          and left(t) == ["d", "d/g", "d/sub", "notes.txt", "top"] and (outside / "h").read_bytes() == b"h\n")
    for path in ("top", "d/sub", "d/g"):
        move(t, path)
    ended("T67", t, ["notes.txt"])
    t = pinned("T67-file")
    interrupt(t)
    move(t, "d/sub")
    (t / "d" / "sub").write_bytes(own_words)
    rc, out = recover(t)
    check("T67-file: a file at the path of a planned folder is kept and named, exit 2",
          rc == 2 and "'d/sub': it is no folder" in out and (t / "d" / "sub").is_file())
    move(t, "d/sub")
    ended("T67-file", t, ["notes.txt"])

    # T68: what the record cannot show. A person's file with the planned content and mode, and an empty folder of
    # theirs, count as the pin's: they go, and the text a person reads before that recover says so of the file.
    t = staged("T68", creates("a.txt", "z.txt") + [{"op": "mkdir", "path": "e", "mode": 0o755}],
               {"a.txt": b"a\n", "z.txt": b"planned\n"})

    def same_file():
        (t / "z.txt").write_bytes(b"planned\n")
        os.chmod(t / "z.txt", 0o644)
        (t / "e").mkdir()
    rc, _ = pin_after(t, same_file)
    record = (t / TRANSITION_REL).read_text(encoding="utf-8")
    refused, out = un_adopt(t)
    check("T68: before recover un-adopt says to copy out an own file with the pack's own content and mode",
          rc == 2 and refused == 2 and "copy out any file that you put at a path of the pack yourself with the "
          "pack's own content and mode" in out and "removes it when it takes the pin back" in out)
    check("T68: the record holds the same for the file the pin made and the one it did not",
          record.count('prestate = { kind = "absent" }') == 3 and 'phase = "prepared"' in record)
    rc, out = recover(t)
    check("T68: recover takes that file and the empty folder for the pin's",
          rc == 0 and named(out) == [] and left(t) == ["notes.txt"])

    # T69: the system fails in the middle: what was kept is still named, and the next run finishes.
    t = pinned("T69")
    interrupt(t)
    rc, out = stubborn(t, "h", recover)
    check("T69: a file the system does not let go is kept and named, exit 2, and the rest is gone",
          rc == 2 and named(out) == ["'d/sub/h'"] and "it cannot be removed (" in out
          and left(t) == ["d", "d/sub", "d/sub/h", "notes.txt"])
    ended("T69", t, ["notes.txt"])
    t = pinned("T69-close")
    interrupt(t)
    (t / "top").write_bytes(own_words)
    rc, out = close_fails(recover, t, lambda: not (t / "d" / "sub" / "h").exists())
    check("T69-close: an error that ends the run early still leaves the kept path named, and recover is to be run again",
          rc == 2 and named(out) == ["'top'"] and "Input/output error" in out and "Then run `recover` again" in out
          and (t / "d" / "f").is_file() and (t / TRANSITION_REL).is_file())
    rc, out = recover(t)
    check("T69-close: the next recover takes back the rest and names the kept file",
          rc == 2 and named(out) == ["'top'"] and left(t) == ["notes.txt", "top"])
    move(t, "top")
    ended("T69-close", t, ["notes.txt"])

    # A folder that does not go, a file that cannot be read and one that changes under the comparison: each is kept
    # and named, and never taken for one that is gone.
    real_rmdir = os.rmdir

    def rmdir_spy(path, *args, **kwargs):
        if path == "sub":
            raise PermissionError(13, "Permission denied", path)
        return real_rmdir(path, *args, **kwargs)

    def shut_read(pfd, name, relpath, cap=None):
        if relpath == "d/f":
            raise PermissionError(13, "Permission denied", name)
        return real_read(pfd, name, relpath, cap=cap)
    for case, read, path, words, only in (
            ("T69-folder", real_read, "d/sub", "it cannot be removed (", ["d", "d/sub", "notes.txt"]),
            ("T69-read", shut_read, "d/f", "it cannot be read (", ["d", "d/f", "notes.txt"]),
            ("T69-changing", changing_read, "d/f", "it changed while it was being compared",
             ["d", "d/f", "notes.txt"])):
        t = pinned(case)
        interrupt(t)
        _journal._read_at = read
        if read is real_read:
            os.supports_dir_fd.add(rmdir_spy)             # or require_containment refuses before anything
            os.rmdir = rmdir_spy
        try:
            rc, out = recover(t)
        finally:
            _journal._read_at, os.rmdir = real_read, real_rmdir
            os.supports_dir_fd.discard(rmdir_spy)
        check("{}: {} is kept and named with what is wrong, exit 2, and the rest is gone".format(case, path),
              rc == 2 and named(out) == [repr(path)] and words in out and left(t) == only
              and (t / TRANSITION_REL).is_file())
        if read is changing_read:
            move(t, path)
        ended(case, t, ["notes.txt"])

    # T70: all but the last mark was written, and a file was edited: no pin and no history row are left behind.
    import doctor
    t = pinned("T70")
    with _RootFd(t) as fd:
        txn = read_transition(fd)
    _atomic_publish(t, TRANSITION_REL, _render_transition(dict(txn, phase="applied", ops=_transition_ops(txn))))
    (t / "top").write_bytes(own_words)
    rc, out = recover(t)
    with _RootFd(t) as fd:
        detail = doctor.assert_transition(fd, str(t)).detail
    check("T70: recover keeps the edited file, takes pin.toml and the history row back, and the record stays, exit 2",
          rc == 2 and named(out) == ["'top'"] and left(t) == ["notes.txt", "top"] and not (t / PIN_REL).exists()
          and not (t / HISTORY_REL).exists() and (t / TRANSITION_REL).is_file() and (t / PREIMAGES_REL).is_dir())
    check("T70: the doctor does not pass and says that a recover may have kept a path",
          dr(str(t)) == 2 and "or taken back by a `recover` that kept a path" in detail and "run `recover`" in detail)
    move(t, "top")
    ended("T70", t, ["notes.txt"])

    # T71: a record edited by hand: refused before the first removal, where the way back would stop half way.
    t = pinned("T71")
    interrupt(t)
    record = (t / TRANSITION_REL).read_text(encoding="utf-8")
    first_op = 'path = "d"\nprestate = { kind = "absent" }'
    for what, body in (("a prestate that is not absent", record.replace(first_op, first_op.replace("absent", "dir"))),
                       ("another op", record.replace('op = "mkdir"', 'op = "rmdir"', 1)),
                       ("a path in .aiqt", record.replace('path = "d"\n', 'path = ".aiqt/d"\n')),
                       ("no digest", re.sub(r'content-sha256 = "\w+", ', "", record, count=1))):
        (t / TRANSITION_REL).write_text(body, encoding="utf-8")
        before = tree(t)
        rc, out = outcome(recover, t)
        check("T71: recover of a pin refuses a record with {}, exit 2, names it to put back, removes nothing"
              .format(what), body != record and rc == 2 and "an entry no pin writes" in out
              and "Put {} back".format(TRANSITION_REL) in out and tree(t) == before)
    (t / TRANSITION_REL).write_text(record, encoding="utf-8")
    ended("T71", t, ["notes.txt"])

    # T72 to T79: pin looks at every target before it writes: a refusal leaves the whole tree and the doctor's
    # answer as they were.
    folder = {"op": "mkdir", "path": "d", "mode": 0o755}
    for case, what, ops, stood, words in (
            ("T72", "a target file that exists", creates("a.txt"), ("a.txt",), "'a.txt' already exists"),
            ("T73", "the second of two targets that exists", creates("a.txt", "b.txt"), ("b.txt",),
             "'b.txt' already exists"),
            ("T74", "a target folder that exists", [folder], ("d/own.txt", ".aiqt/own.txt"), "'d' already exists"),
            ("T75", "a path named twice", creates("a.txt", "b.txt", "a.txt"), (), "names 'a.txt' twice"),
            ("T76", "a parent folder that neither stands nor is planned", creates("a.txt", "nodir/f"), (),
             "the parent folder of 'nodir/f' does not exist"),
            ("T77-link", "a parent folder that is a link", creates("a.txt", "away/f"), (), "component 'away'"),
            ("T77-file", "a parent folder that is a file", creates("a.txt", "away/f"), ("away",), "component 'away'")):
        t = staged(case, ops, {one["path"]: b"planned\n" for one in ops if one["op"] == "create"}, stood)
        if case == "T77-link":
            (base / case / "outside").mkdir()
            os.symlink(str(base / case / "outside"), str(t / "away"))
        before, health = tree(t), dr(str(t))
        rc, out = pin_it(t)
        check("{}: pin refuses {}, exit 2, names it and leaves the whole tree and the doctor's exit as they were"
              .format(case, what),
              rc == 2 and words in out and tree(t) == before and health == 0 and dr(str(t)) == 0)
    t = staged("T78", [folder] + creates("d/f", "old/p"), {"d/f": b"f\n", "old/p": b"p\n"}, stood=("old/own.txt",))
    rc, _ = pin_it(t)
    check("T78: a planned folder with a file in it, and a file in a folder of the person's, are pinned, exit 0",
          rc == 0 and dr(str(t)) == 0
          and left(t) == ["d", "d/f", "notes.txt", "old", "old/own.txt", "old/p"])
    t = pinned("T79")
    un_adopt(t)
    (t / "d").mkdir()
    before = tree(t)
    rc, out = pin_it(t)
    check("T79: after an un-adopt a pin is refused for an empty folder at a planned path, and nothing changes",
          rc == 2 and "'d' already exists" in out and tree(t) == before and dr(str(t)) == 0)
    move(t, "d")
    rc, _ = pin_it(t)
    check("T79: with that folder moved away the pin exits 0", rc == 0 and dr(str(t)) == 0)

    # T80: a history that cannot be used stops the recover of an unfinished pin before it removes anything, and each
    # of the two ways on that its text gives is followed to the end. The project was pinned, un-adopted and pinned
    # again, so the history holds older rows.
    def set_phase(root, phase):
        with _RootFd(root) as fd:
            txn = read_transition(fd)
        _atomic_publish(root, TRANSITION_REL, _render_transition(dict(txn, phase=phase, ops=_transition_ops(txn))))

    def way_on(out):
        """Whether out gives both ways on for the history, and neither sends a person to take files out by hand."""
        return ("Put {} back".format(HISTORY_REL) in out and "by hand" not in out
                and "Without a copy, move it out of the project and keep that file; the history then begins anew. "
                "Then run the same command again" in out)
    spoilings = (("list", "no list of tables", r"(?s)\[\[transition\]\].*", "transition = 5\n"),
                 ("unparsable", "text that is no TOML", r"(?s)\A", "<<<<<<< ours\n"),
                 ("chain", "a broken chain", r'chain = "', 'chain = "0'),
                 ("authorization", "a wrong authorization type in an older row", r"(?m)^authorization = .*$",
                  'authorization = "x"'))
    for shape, what, old, new in spoilings:
        for way in ("back", "out"):
            case = "T80-{}-{}".format(shape, way)
            t = pinned(case)
            un_adopt(t)
            pin_it(t)
            interrupt(t)
            kept = (t / HISTORY_REL).read_text(encoding="utf-8")
            (t / HISTORY_REL).write_text(re.sub(old, new, kept, count=1), encoding="utf-8")
            before = tree(t)
            rc, out = outcome(recover, t)
            check("{}: recover of a pin refuses a history with {}, exit 2, gives both ways on, removes nothing"
                  .format(case, what), rc == 2 and way_on(out) and tree(t) == before)
            if way == "back":
                (t / HISTORY_REL).write_text(kept, encoding="utf-8")
            else:
                move(t, HISTORY_REL)
            rc, _ = outcome(recover, t)
            check("{}: the same command then exits 0, the doctor passes and the next pin goes through".format(case),
                  rc == 0 and left(t) == ["notes.txt"] and dr(str(t)) == 0
                  and (t / HISTORY_REL).exists() == (way == "back") and pin_it(t)[0] == 0 and dr(str(t)) == 0)
    t = pinned("T80-applied")
    set_phase(t, "applied")
    kept = (t / HISTORY_REL).read_text(encoding="utf-8")
    (t / HISTORY_REL).write_text(kept.replace('chain = "', 'chain = "0'), encoding="utf-8")
    before = tree(t)
    rc, out = recover(t)
    check("T80-applied: a pin that lacks only its last mark is not taken back over a spoiled history, exit 2",
          rc == 2 and way_on(out) and tree(t) == before)
    (t / HISTORY_REL).write_text(kept, encoding="utf-8")
    rc, out = recover(t)
    check("T80-applied: with the history back recover finishes that pin",
          rc == 0 and "FORWARD" in out and dr(str(t)) == 0)

    # T81: un-adopt, the recover that finishes one, and a recover with no record give the same words for the history.
    for case, call in (("T81-un-adopt", un_adopt), ("T81-recover", recover)):
        t = pinned(case)
        if call is recover:
            write_intent(t)
        (t / HISTORY_REL).write_text("<<<<<<< ours\n", encoding="utf-8")
        before = tree(t)
        rc, out = call(t)
        check("{}: a spoiled history is refused with both ways on, exit 2, nothing removed".format(case),
              rc == 2 and way_on(out) and tree(t) == before)
        move(t, HISTORY_REL)
        finished(case, t, call(t)[0])
    t = pinned("T81-none")
    un_adopt(t)
    (t / HISTORY_REL).write_text("transition = 5\n", encoding="utf-8")
    rc, out = recover(t)
    check("T81-none: with no record recover gives both ways on for a history that is no list, exit 2",
          rc == 2 and way_on(out))
    move(t, HISTORY_REL)
    check("T81-none: with the history moved out it exits 0", recover(t)[0] == 0 and dr(str(t)) == 0)

    # T82: the history cannot be read once files are gone: the error says to run recover, and nothing is added to it.
    t = pinned("T82")
    real_contained = _journal._read_contained

    def history_shut(root_fd, relpath, *args, **kwargs):
        if relpath == HISTORY_REL and not (t / "top").exists():
            raise _journal.JournalError("cannot read contained file {!r}".format(relpath))
        return real_contained(root_fd, relpath, *args, **kwargs)
    _journal._read_contained = history_shut
    try:
        rc, out = un_adopt(t)
    finally:
        _journal._read_contained = real_contained
    check("T82: a history that cannot be read in the middle of un-adopt gives one way on, recover, exit 2",
          rc == 2 and "cannot read {}".format(HISTORY_REL) in out and "run `recover`" in out
          and "Put {} back".format(HISTORY_REL) not in out and "run the same command again" not in out)
    finished("T82", t, recover(t)[0])

    # T83: recover finishes an un-adopt whose record is missing. It says that it looked at no file of the pack, which
    # is right when the files are gone and leads on when they still stand.
    t = pinned("T83-lost")
    write_intent(t)
    for state in (PIN_REL, TRANSITION_REL):
        os.rename(t / state, base / "T83-lost" / Path(state).name)
    pack_files = left(t)
    rc, out = recover(t)
    check("T83-lost: recover says that it looked at no file of the pack and what to do if some still stand, exit 0",
          rc == 0 and "looked at no file of the pack" in out and left(t) == pack_files
          and "Put {} and {} back as the pin wrote them".format(PIN_REL, TRANSITION_REL) in out
          and "Then run `un-adopt` again" in out)
    for state in (PIN_REL, TRANSITION_REL):
        os.rename(base / "T83-lost" / Path(state).name, t / state)
    finished("T83-lost", t, un_adopt(t)[0])
    t = pinned("T83-last")
    stubborn(t, Path(UNADOPT_REL).name)
    rc, out = recover(t)
    check("T83-last: the text also fits an un-adopt that had come to its last steps",
          "An un-adopt that had come to its last steps left none. If the project still holds files" in out)
    finished("T83-last", t, rc)
    t = pinned("T83-record")
    write_intent(t)
    rc, out = recover(t)
    check("T83-record: with the record there recover does not say so", rc == 0 and "looked at no file" not in out)

    # T84: a missing history stops none of the three.
    for case, call in (("T84-un-adopt", un_adopt), ("T84-recover", recover)):
        t = pinned(case)
        if call is recover:
            write_intent(t)
        (t / HISTORY_REL).unlink()
        rc, _ = outcome(call, t)
        check("{}: a missing history does not stop it".format(case), rc == 0)
        finished(case, t, rc)
    t = pinned("T84-pin")
    interrupt(t)
    (t / HISTORY_REL).unlink()
    rc, _ = outcome(recover, t)
    check("T84-pin: a missing history does not stop the recover of a pin",
          rc == 0 and left(t) == ["notes.txt"] and dr(str(t)) == 0)

    # T85: the write of the intent fails, after it stands and before: the text sends to recover, and says when to run
    # un-adopt again.
    def publish_fails(root, written):
        real_publish = globals()["_atomic_publish"]

        def publish_spy(where, relpath, text):
            if relpath != UNADOPT_REL or written:
                real_publish(where, relpath, text)
            if relpath == UNADOPT_REL:
                raise OSError(5, "Input/output error")
        globals()["_atomic_publish"] = publish_spy
        try:
            return un_adopt(root)
        finally:
            globals()["_atomic_publish"] = real_publish
    t = pinned("T85-written")
    rc, out = publish_fails(t, True)
    check("T85-written: a fault right after the intent is written says that the un-adopt may have begun, exit 2",
          rc == 2 and "The un-adopt may have begun" in out and "Then run `recover` again" in out
          and (t / UNADOPT_REL).is_file())
    finished("T85-written", t, recover(t)[0])
    t = pinned("T85-not")
    before = tree(t)
    rc, out = publish_fails(t, False)
    check("T85-not: a fault before the intent is written says when to run un-adopt again, exit 2",
          rc == 2 and "When it says that there is nothing to recover and the pack is still in the project, run "
          "`un-adopt` again" in out and tree(t) == before)
    rc, out = recover(t)
    check("T85-not: recover says that there is nothing to recover and the pack is still there",
          rc == 0 and "nothing to recover" in out and tree(t) == before)
    finished("T85-not", t, un_adopt(t)[0])

    # T86: the last steps of an un-adopt, with the record gone, over a history with a broken chain.
    t = pinned("T86")
    stubborn(t, Path(UNADOPT_REL).name)
    kept = (t / HISTORY_REL).read_text(encoding="utf-8")
    (t / HISTORY_REL).write_text(kept.replace('chain = "', 'chain = "0', 1), encoding="utf-8")
    before = tree(t)
    rc, out = recover(t)
    check("T86: with the record gone recover still refuses a spoiled history, exit 2, and changes nothing",
          rc == 2 and not (t / TRANSITION_REL).exists() and way_on(out) and tree(t) == before)
    (t / HISTORY_REL).write_text(kept, encoding="utf-8")
    finished("T86", t, recover(t)[0])

    # T87: a close that fails with the error of a missing file: pin.toml is not taken for one that is gone.
    t = pinned("T87")

    def close_spy(root_fd, relpath):
        if relpath == PIN_REL and not (t / "top").exists():
            fault = FileNotFoundError(2, "No such file or directory")
            _journal._mark_fd_release_raised(fault)
            raise fault
        return real_parent(root_fd, relpath)
    _journal._open_parent = close_spy
    try:
        rc, out = un_adopt(t)
    finally:
        _journal._open_parent = real_parent
    check("T87: a close fault on the way to pin.toml is no success, exit 2, and recover is next",
          rc == 2 and "un-adopt: reversed" not in out and "run `recover`" in out and (t / PIN_REL).is_file())
    finished("T87", t, recover(t)[0])

    # T88: the last fsync fails after the intent is gone: nothing is left to do, and the text does not deny it.
    def sync_fails(call, root, when):
        """call(root) with an os.fsync that fails while when() is true."""
        real_sync = os.fsync

        def sync_spy(number):
            if when():
                raise OSError(5, "Input/output error")
            return real_sync(number)
        os.fsync = sync_spy
        try:
            return call(root)
        finally:
            os.fsync = real_sync
    t = pinned("T88")
    rc, out = sync_fails(un_adopt, t, lambda: not (t / "top").exists() and not (t / UNADOPT_REL).exists())
    check("T88: an fsync that fails after the intent is gone says that the un-adopt may be unfinished, exit 2",
          rc == 2 and "The un-adopt may be unfinished" in out and "run `recover`" in out)
    rc, out = recover(t)
    check("T88: recover then says that nothing is left to do", "nothing to recover" in out)
    finished("T88", t, rc)

    # T89: words that cannot be written as UTF-8, as an undecodable byte on the command line gives them.
    for flag, good in (("--reason", "--authorizer"), ("--authorizer", "--reason")):
        case = "T89" + flag[1:]
        t = pinned(case)
        before = tree(t)
        rc, out = _run_cli(["un-adopt", "--root", str(t), good, "ops", flag, "caf\udce9"])
        check("{}: such words are refused by the name of their option, exit 2, and nothing is written".format(case),
              rc == 2 and "the words given to {} cannot be written".format(flag) in out and "run `recover`" not in out
              and tree(t) == before)
        finished(case, t, _run_cli(["un-adopt", "--root", str(t), good, "ops", flag, "caf\u00e9"])[0])
    t = pinned("T89-render")
    before = tree(t)
    real_render = globals()["_render_unadopt"]

    def render_spy(intent):
        raise ValueError("no text for this intent")
    globals()["_render_unadopt"] = render_spy
    try:
        rc, out = un_adopt(t)
    finally:
        globals()["_render_unadopt"] = real_render
    check("T89-render: an intent that cannot be put into words is no un-adopt that may have begun, exit 2",
          rc == 2 and "This run removed nothing" in out and "may have begun" not in out and tree(t) == before)

    # T90: what the doctor says of the phase prepared, while a half file of the pin stands and after recover kept it.
    t = staged("T90", creates("a.txt", "b.txt"), {"a.txt": b"a\n", "b.txt": b"planned\n"})
    _journal._maybe_torn_payload = torn_spy
    try:
        pin_it(t)
    finally:
        _journal._maybe_torn_payload = real_torn
    said_of = []
    for _turn in range(2):
        with _RootFd(t) as fd:
            said_of.append(doctor.assert_transition(fd, str(t)).detail)
        recover(t)
    check("T90: the doctor says that files of the pin may be there or that a recover kept a path, before and after",
          (t / "b.txt").read_bytes() == b"plan" and all(
              "files of the pin may already be there, or a `recover` kept a path" in detail
              and "no swap applied" not in detail for detail in said_of))

    # T91: the straight way from a pin that stopped to recover: pin run again says which own file to copy out first.
    t = staged("T91", creates("a.txt", "z.txt") + [{"op": "mkdir", "path": "e", "mode": 0o755}],
               {"a.txt": b"a\n", "z.txt": b"planned\n"})
    pin_after(t, same_file)
    before = tree(t)
    rc, out = pin_it(t)
    check("T91: a new pin over an open one is refused with the word on own files with the pack's content, exit 2",
          rc == 2 and advice in out and "then run `recover`" in out and tree(t) == before)

    # T92: a planned path that another program makes again behind the look is named in the same run. One that has not
    # had its turn yet, in a record that lists a file before its folder, is not.
    t = pinned("T92")
    interrupt(t)
    (t / "d" / "own.txt").write_bytes(own_words)

    def remade_spy(path, *args, **kwargs):
        if path == "d":
            (t / "d" / "f").write_bytes(own_words)
        return real_rmdir(path, *args, **kwargs)
    os.supports_dir_fd.add(remade_spy)                    # or require_containment refuses before anything
    os.rmdir = remade_spy
    try:
        rc, out = recover(t)
    finally:
        os.rmdir = real_rmdir
        os.supports_dir_fd.discard(remade_spy)
    check("T92: a planned path that stands there again is kept and named beside the own file, exit 2",
          rc == 2 and named(out) == ["'d/f'", "'d/own.txt'"] and "'d/f': it was gone after its turn" in out
          and (t / "d" / "f").read_bytes() == own_words)
    move(t, "d/f")
    move(t, "d/own.txt")
    ended("T92", t, ["notes.txt"])
    t = pinned("T92-order")
    interrupt(t)
    with _RootFd(t) as fd:
        txn = read_transition(fd)
    ops = _transition_ops(txn)
    _atomic_publish(t, TRANSITION_REL, _render_transition(dict(txn, ops=[ops[1], ops[0]] + ops[2:])))
    rc, out = recover(t)
    check("T92-order: a planned file that is only judged after its folder is not named, exit 2, and it goes",
          rc == 2 and named(out) == ["'d'"] and left(t) == ["d", "notes.txt"])
    ended("T92-order", t, ["notes.txt"])

    # T93: a record that holds no mode for a file: refused before the first removal.
    t = pinned("T93")
    interrupt(t)
    record = (t / TRANSITION_REL).read_text(encoding="utf-8")
    body = re.sub(r'(content-sha256 = "\w+", kind = "file"), mode = \d+', r"\1", record, count=1)
    (t / TRANSITION_REL).write_text(body, encoding="utf-8")
    before = tree(t)
    rc, out = outcome(recover, t)
    check("T93: recover of a pin refuses a record with no mode for a file, exit 2, removes nothing",
          body != record and rc == 2 and "an entry no pin writes" in out and tree(t) == before)
    (t / TRANSITION_REL).write_text(record, encoding="utf-8")
    ended("T93", t, ["notes.txt"])

    # T94: each removal is put on the disk before the next one: an fsync that fails right after the first stops there.
    t = pinned("T94")
    interrupt(t)
    rc, out = sync_fails(recover, t, lambda: not (t / "top").exists() and (t / "d" / "sub" / "h").exists())
    check("T94: recover of a pin calls fsync after a removal, before the next: a fault there ends the run, exit 2",
          rc == 2 and "Input/output error" in out and "Then run `recover` again" in out
          and left(t) == ["d", "d/f", "d/g", "d/sub", "d/sub/h", "notes.txt"])
    ended("T94", t, ["notes.txt"])

    # T95: a whole file above the bound at which the pin itself gives up: recover still compares it and removes it.
    t = staged("T95", creates("big"), {"big": b"b" * (_journal._MAX_PRODUCT_READ_BYTES + 1)})
    rc, _ = pin_it(t)
    check("T95: the pin stops at a file above its own read bound, exit 2, with that file whole",
          rc == 2 and (t / "big").stat().st_size == _journal._MAX_PRODUCT_READ_BYTES + 1)
    ended("T95", t, ["notes.txt"])

    # T96: a planned file is no parent folder.
    t = staged("T96", creates("a") + [{"op": "mkdir", "path": "a/b", "mode": 0o755}], {"a": b"a\n"})
    before = tree(t)
    rc, out = pin_it(t)
    check("T96: pin refuses a path beneath a planned file, exit 2, and leaves the whole tree as it was",
          rc == 2 and "the parent folder of 'a/b' does not exist and no earlier mkdir" in out and tree(t) == before)

    # T97: a close that fails while recover names what a kept folder holds is told, not dropped.
    t = pinned("T97")
    interrupt(t)
    (t / "d" / "sub" / "own.txt").write_bytes(own_words)
    real_search, searched = globals()["_search_folder"], []

    def search_spy(*args):
        real_search(*args)
        searched.append(args[1])
    globals()["_search_folder"] = search_spy
    try:
        rc, out = close_fails(recover, t, lambda: searched[-1:] == ["d/sub"])
    finally:
        globals()["_search_folder"] = real_search
    check("T97: a close that fails in the search of a kept folder ends the run with that error, exit 2",
          rc == 2 and "Input/output error" in out and "Then run `recover` again" in out
          and named(out) == ["'d/sub/own.txt'"] and (t / "d" / "g").is_file())
    move(t, "d/sub/own.txt")
    ended("T97", t, ["notes.txt"])

    # T98: the promised order of the kept lines.
    t = pinned("T98")
    interrupt(t)
    (t / "d" / "s").mkdir()
    (t / "d" / "s" / "x").write_bytes(own_words)
    (t / "d" / "s-own").write_bytes(own_words)
    rc, out = recover(t)
    check("T98: recover names a folder right ahead of what it holds, before a name that only starts like it",
          rc == 2 and named(out) == ["'d/s'", "'d/s/x'", "'d/s-own'"])
    move(t, "d/s")
    move(t, "d/s-own")
    ended("T98", t, ["notes.txt"])

    # T99: the printed text is followed, by a person with a copy of the pin's state files and by one without. Each row
    # makes one state of those files, runs one command and takes every step of its text in the order given, then those
    # of the text the last step printed, until a text names no step. The files decide: the pack is out, or it stands
    # whole where that is what the text says.
    # "re-run `pin` to retry", the last words of a recover that took a pin back, offers a new pin. That is no step that
    # takes the pack out, so (?<!re-) passes it over.
    a_state = r"\.aiqt/[a-z-]+(?:\.toml)?"
    a_step = re.compile(
        r"[Mm]ove (?P<out>it|{0}(?:(?:, | and ){0})*) out of the project"
        r"|[Pp]ut (?P<back>{0}(?: and {0})?) back(?P<too> too)?"
        r"|(?P<hand>take the files of the pack out by hand)|(?P<same>run the same command again)"
        r"|(?<!re-)[Rr]un `(?P<run>recover|un-adopt|pin)`"
        r"|(?P<gate>If the project still holds )|(?P<none>Without a copy)"
        .format(a_state))

    def ask(root, command):
        """The text the command prints; for the doctor the lines of its two checks that name a step."""
        if command == "doctor":
            with _RootFd(root) as fd:
                return hear((0, " ".join(look(fd, str(root)).detail for look in (
                    doctor.assert_transition, doctor.assert_unadopt_intent))))[1]
        return outcome({"pin": pin_it, "un-adopt": un_adopt, "recover": recover}[command], root)[1]

    def follow(root, command, copies):
        """Take the steps the texts give, from command on. copies maps each state file to its bytes, empty for a person
        without any. Returns the last text and the steps taken, the last of them "and so on" when no end came."""
        went, out = [command], ask(root, command)
        for _turn in range(12):
            text, ran, last, skip = " ".join(out.split()), None, None, False
            for step in a_step.finditer(text):
                if step["none"]:
                    if copies:
                        break                             # the rest is for a person without a copy
                    skip = False
                elif step["gate"] and left(root) == ["notes.txt"]:
                    break
                elif step["back"]:
                    last = re.findall(a_state, step["back"])
                    skip = not copies and not step["too"]     # up to "Without a copy" the text is for who has one
                    for state in last if copies else ():
                        (root / state).write_bytes(copies[state])
                        went.append("put back " + state)
                elif skip:
                    continue
                elif step["out"]:
                    for state in last if step["out"] == "it" else re.findall(a_state, step["out"]):
                        move(root, state)
                        went.append("move out " + state)
                elif step["hand"]:
                    record = root / TRANSITION_REL
                    body = record.read_text(encoding="utf-8") if record.exists() else ""
                    listed = re.findall(r'(?m)^path = "(.*)"$', body)
                    for path in reversed(listed or [one["path"] for one in plan]):
                        move(root, path)
                    went.append("by hand")
                elif step["same"] or step["run"]:
                    ran = step["run"] or command
                    out = ask(root, ran)
                    went.append(ran)
            if ran is None:
                return out, went
            command = ran
        return out, went + ["and so on"]

    def make_state(case, pin_toml, record, intent="none", history="right", store="there"):
        """A finished pin whose state files are then put into the named state. Returns the tree and the good files."""
        def swapped(text, old, new):
            """text with the first old in it made new; the check counts the new ones, or, for a cut, the old ones."""
            changed = text.replace(old, new, 1)
            check("{}: of the text {!r}, which its state replaces, exactly one place changed".format(case, old),
                  (changed.count(new) - text.count(new) if new else text.count(old) - changed.count(old)) == 1)
            return changed
        root = pinned(case)
        copies = {state: (root / state).read_bytes() for state in (PIN_REL, HISTORY_REL, TRANSITION_REL)}
        if intent != "none":
            write_intent(root)
        if intent == "spoiled":
            (root / UNADOPT_REL).write_text("<<<<<<< ours\n", encoding="utf-8")
        elif intent in ("other id", "no authorization"):
            old, new = {"other id": ('transition-id = "', 'transition-id = "other-'),
                        "no authorization": ('authorizer = "ops"', 'authorizer = ""')}[intent]
            text = (root / UNADOPT_REL).read_text(encoding="utf-8")
            (root / UNADOPT_REL).write_text(swapped(text, old, new), encoding="utf-8")
        if store == "gone":
            for folder in (store_of(root), str(Path(store_of(root)).parent), PREIMAGES_REL):
                os.rmdir(root / folder)
        body = copies[TRANSITION_REL].decode()
        listed_ops = "[[op]]" + body.partition("[[op]]")[2]
        for old, new in {"applied": [('phase = "committed"', 'phase = "applied"')],
                         "prepared": [('phase = "committed"', 'phase = "prepared"')],
                         "odd phase": [('phase = "committed"', 'phase = "odd"')],
                         "no phase": [('phase = "committed"\n', "")],
                         "re-pin": [('action = "pin"\nphase = "committed"', 'action = "re-pin"\nphase = "applied"')],
                         "no operations": [('phase = "committed"', 'phase = "applied"'),
                                           (listed_ops, "")],
                         "no operations, committed": [(listed_ops, "")],
                         "another op, prepared": [('phase = "committed"', 'phase = "prepared"'),
                                                  ('op = "mkdir"', 'op = "rmdir"')],
                         "another op, applied": [('phase = "committed"', 'phase = "applied"'),
                                                 ('op = "mkdir"', 'op = "rmdir"')],
                         "spoiled": [("[[op]]", "<<<<<<< ours\n[[op]]")]}.get(record, ()):
            body = swapped(body, old, new)
        (root / TRANSITION_REL).write_text(body, encoding="utf-8")
        for state, what in ((PIN_REL, pin_toml), (HISTORY_REL, history), (TRANSITION_REL, record)):
            if what == "gone":
                (root / state).unlink()
            elif what == "spoiled" and state != TRANSITION_REL:
                (root / state).write_text("<<<<<<< ours\n", encoding="utf-8")
        return root, copies

    # The state, the command, and for each person the end: "out" by the tool alone, "hand" when the files of the pack
    # are taken out by hand, or words of the last text when the pack stands whole.
    forward, stands_pinned, whole = "rolled FORWARD to committed", "a pin already exists", "is committed"
    ends = [(("spoiled", "applied"), "recover", forward, "out"), (("spoiled", "applied"), "un-adopt", forward, "out"),
            (("spoiled", "prepared"), "un-adopt", "out", "out"), (("spoiled", "committed"), "un-adopt", "out", "hand"),
            (("spoiled", "committed", "there"), "recover", "out", "out"),
            (("spoiled", "applied", "there"), "recover", "out", "out"),
            (("spoiled", "committed", "there"), "un-adopt", "out", "out"),
            (("spoiled", "gone", "there"), "recover", "out", "hand"),
            (("gone", "applied", "spoiled"), "recover", "out", "out"),
            (("there", "applied"), "un-adopt", forward, forward),
            (("there", "re-pin"), "un-adopt", "out", "hand"), (("there", "no operations"), "un-adopt", "out", "hand"),
            (("gone", "committed"), "un-adopt", "out", "hand"), (("gone", "gone"), "un-adopt", "out", "hand"),
            (("gone", "prepared"), "pin", "out", "out"), (("gone", "prepared", "none", "spoiled"), "pin", "out", "out"),
            (("gone", "odd phase"), "pin", stands_pinned, "hand"),
            (("gone", "no phase"), "pin", stands_pinned, "hand"), (("gone", "re-pin"), "pin", stands_pinned, "hand"),
            (("gone", "no operations"), "pin", stands_pinned, "hand"),
            (("gone", "odd phase", "there"), "pin", "out", "out"),
            (("gone", "committed", "spoiled"), "pin", "out", "hand"), (("gone", "committed"), "pin", "out", "hand"),
            (("gone", "gone"), "pin", "out", "hand"), (("gone", "gone", "none", "right", "gone"), "pin", "out", "hand"),
            (("there", "committed"), "recover", "out", "out"), (("gone", "committed"), "recover", "out", "hand"),
            (("there", "gone", "none", "right", "gone"), "recover", "out", "hand"),
            (("gone", "gone", "none", "right", "gone"), "recover", "out", "hand"),
            (("gone", "gone", "none", "gone", "there"), "recover", "out", "hand"),
            (("gone", "gone", "none", "gone", "gone"), "recover", "out", "hand"),
            (("there", "odd phase"), "recover", "out", "hand"), (("there", "re-pin"), "recover", "out", "hand"),
            (("there", "spoiled"), "recover", "out", "hand"),
            (("gone", "prepared"), "doctor", "out", "out"), (("there", "applied"), "doctor", forward, forward),
            (("there", "re-pin"), "doctor", whole, "hand"), (("there", "no operations"), "doctor", whole, "hand"),
            (("there", "committed", "there"), "doctor", "out", "out")]
    bare = "no operations, committed"
    for command, two, states in (
            ("recover", ("out", "out"), (
                ("there", "committed", "spoiled"), ("there", "odd phase", "there"), ("there", "prepared", "spoiled"),
                ("spoiled", "prepared", "spoiled"), ("spoiled", "odd phase", "there"))),
            ("recover", (forward, forward), (("there", "applied"), ("there", "applied", "spoiled"))),
            ("recover", (forward, "out"), (("spoiled", "applied", "spoiled"),)),
            ("recover", ("out", "hand"), (
                ("there", bare), ("there", "no operations", "there"), ("there", "odd phase", "spoiled"),
                ("there", "no operations", "spoiled"), ("there", "gone", "there"), ("spoiled", "committed"),
                ("spoiled", "committed", "spoiled"), ("spoiled", bare), ("spoiled", bare, "there"),
                ("spoiled", "odd phase"), ("spoiled", "odd phase", "spoiled"), ("spoiled", "no operations", "spoiled"),
                ("spoiled", "spoiled", "there"), ("spoiled", "gone"), ("spoiled", "gone", "none", "right", "gone"),
                ("spoiled", "gone", "spoiled"), ("gone", "committed", "spoiled"), ("gone", bare),
                ("gone", "odd phase"), ("gone", "odd phase", "spoiled"), ("gone", "gone", "there"),
                ("gone", "gone", "spoiled"), ("gone", "gone", "spoiled", "gone"))),
            ("un-adopt", ("out", "out"), (("there", "prepared"),)),
            ("un-adopt", ("out", "hand"), (
                ("there", "gone"), ("spoiled", "gone"), ("spoiled", "no operations"), ("gone", "odd phase"),
                ("gone", "no operations"), ("gone", "spoiled"))),
            ("pin", ("out", "hand"), (("gone", bare),)),
            ("doctor", ("out", "out"), (("there", "prepared"),)),
            ("doctor", (forward, "out"), (("spoiled", "applied"),)),
            ("doctor", (whole, "hand"), (("gone", "re-pin"), ("spoiled", "re-pin"), ("gone", "no operations"))),
            ("recover", ("out", "out"), (("spoiled", "prepared", "other id"),
                                         ("spoiled", "prepared", "no authorization"))),
            ("recover", (forward, "out"), (("spoiled", "applied", "other id"),
                                           ("spoiled", "applied", "no authorization"))),
            ("recover", ("out", "hand"), (("spoiled", "committed", "other id"),)),
            ("pin", (stands_pinned, "hand"), (("gone", "another op, applied"),)),
            ("doctor", ("out", "out"), (("there", "odd phase", "there"),)),
            ("doctor", (forward, "out"), (("spoiled", "applied", "other id"),)),
            ("doctor", (forward, forward), (("there", "another op, applied"),)),
            ("doctor", (whole, "hand"), (("there", "odd phase"), ("there", "no phase"), ("gone", "odd phase"),
                                         ("there", "another op, prepared"), ("gone", "another op, applied")))):
        ends += [(state, command) + two for state in states]
    # The doctor's text on the record speaks of the record alone: a pin.toml that is spoiled or gone still fails it.
    for number, (state, command, *both) in enumerate(ends):
        for who, end in zip(("a copy", "no copy"), both):
            t, copies = make_state("T99-{}-{}".format(number, who.split()[0]), *state)
            out, went = follow(t, command, copies if who == "a copy" else {})
            gone = left(t) == ["notes.txt"] and ("by hand" in went) == (end == "hand")
            stood = left(t) == ["d", "d/f", "d/g", "d/sub", "d/sub/h", "notes.txt", "top"] and end in out
            check("T99 [{}: pin.toml {}, record {}{}; {}] ends with {}, by the steps: {}".format(
                command, *state[:2], "".join(", {} {}".format(*pair) for pair in
                                             zip(("intent", "history", "store"), state[2:])), who,
                "the pack out" if end in ("out", "hand") else "the pack whole", ", ".join(went)),
                  (gone if end in ("out", "hand") else stood)
                  and (dr(str(t)) == 0 or end == whole and state[0] != "there")
                  and (t / "notes.txt").read_bytes() == b"mine, beside the pin\n")

    # T100: what single texts say. One text gives one way on, and none calls a project clean that it did not look at.
    t, _ = make_state("T100-one", "spoiled", "committed", "there")
    rc, out = recover(t)
    check("T100-one: with pin.toml spoiled beside an intent recover speaks of pin.toml alone, exit 2",
          rc == 2 and "Put {} back".format(PIN_REL) in out and "Move {}".format(UNADOPT_REL) not in out
          and "by hand" not in out)
    t, _ = make_state("T100-copy-out", "spoiled", "applied")
    rc, out = un_adopt(t)
    check("T100-copy-out: the way to a recover that takes the pin back says first which own file to copy out",
          rc == 2 and advice in out and out.index(advice) < out.index("then run `recover`"))
    t, _ = make_state("T100-first", "gone", "prepared", "none", "spoiled")
    rc, out = pin_it(t)
    check("T100-first: pin over an unfinished pin says that recover can name something to put right first, exit 2",
          rc == 2 and "or says what to put right first" in out and way_on(recover(t)[1]))
    for what in ("odd phase", "no phase", "re-pin", "no operations"):
        t, _ = make_state("T100-pin-" + what.replace(" ", "-"), "gone", what)
        before = tree(t)
        rc, out = pin_it(t)
        check("T100-pin: over a record with {} pin promises no recover, exit 2, and changes nothing".format(what),
              rc == 2 and "run `recover`" not in out and "Put {} back".format(TRANSITION_REL) in out
              and tree(t) == before)
    for case, state, words in (
            ("pinned", ("there", "gone", "none", "gone", "gone"), "still stands in this project by what " + PIN_REL),
            ("history", ("gone", "gone", "none", "right", "gone"),
             "still stands in this project by what " + HISTORY_REL),
            ("both", ("gone", "gone", "none", "right", "gone"),
             "Put {} and {} back as the pin wrote them".format(PIN_REL, TRANSITION_REL)),
            ("unknown", ("gone", "gone", "none", "gone", "gone"), "at no file of the pack, because the list of them"),
            ("swept", ("gone", "gone", "none", "gone", "there"), "at no file of the pack, because the list of them"),
            ("committed", ("there", "committed"), "the pack counts as pinned in this project"),
            ("no-pin", ("gone", "committed"), "looked at no file of the pack, and {} is not there".format(PIN_REL))):
        t, _ = make_state("T100-nothing-" + case, *state)
        rc, out = recover(t)
        check("T100-nothing-{}: recover finds nothing to do and says that the pack stands or what it did not look at, "
              "exit 0".format(case), rc == 0 and words in out and "run `un-adopt`" in out)

    # T101: a file's own words, or a path's, do not switch a way on off or on.
    doubled = '["{0}"]\n["{0}"]\n'.format(FINISH)
    t, _ = make_state("T101-pin", "there", "committed")
    (t / PIN_REL).write_text(doubled, encoding="utf-8")
    rc, out = un_adopt(t)
    check("T101-pin: a pin.toml that holds the words of the last step twice still gets its way on, exit 2",
          rc == 2 and "cannot parse {} (".format(PIN_REL) in out and FINISH in out
          and "Put {} back".format(PIN_REL) in out)
    t = pinned("T101-history")

    def doubled_history(root_fd, relpath, *args, **kwargs):
        if relpath == HISTORY_REL and not (t / "top").exists():
            (t / HISTORY_REL).write_text(doubled, encoding="utf-8")
        return real_contained(root_fd, relpath, *args, **kwargs)
    kept = (t / HISTORY_REL).read_text(encoding="utf-8")
    _journal._read_contained = doubled_history
    try:
        rc, out = un_adopt(t)
    finally:
        _journal._read_contained = real_contained
    check("T101-history: a history that comes to hold those words while files go still gets the last step, exit 2",
          rc == 2 and "cannot parse {} (".format(HISTORY_REL) in out and "The un-adopt may be unfinished" in out)
    (t / HISTORY_REL).write_text(kept, encoding="utf-8")
    finished("T101-history", t, recover(t)[0])

    # T102: the two clauses of the refusal of a history, each alone, and that they are true.
    t, copies = make_state("T102", "there", "committed", "none", "spoiled")
    before = tree(t)
    rc, out = un_adopt(t)
    check("T102: the refusal of a history says that this run removed nothing, and nothing was, exit 2",
          rc == 2 and "This run removed nothing." in out and tree(t) == before)
    check("T102: it says to keep the file that is moved out and that the history then begins anew",
          "keep that file; the history then begins anew" in out)
    move(t, HISTORY_REL)
    rc, _ = un_adopt(t)
    with _RootFd(t) as fd:
        rows = read_history(fd)
    check("T102: without that file un-adopt exits 0 and the history begins anew with its own row",
          rc == 0 and [(one["seq"], one["action"]) for one in rows] == [(0, "un-adopt")])

    # T103: what the doctor says of a record beside what recover does with it: refused with the file to put back, rolled
    # forward although the record holds an entry no pin writes, or passed over for the intent of an un-adopt.
    def doctor_says(root):
        with _RootFd(root) as fd:
            return doctor.assert_transition(fd, str(root))
    for what, pin_toml, status in (("odd phase", "there", doctor.MALFORMED), ("no phase", "there", doctor.MALFORMED),
                                   ("another op, prepared", "there", doctor.FAIL),
                                   ("another op, applied", "gone", doctor.FAIL)):
        t, _ = make_state("T103-" + what.replace(", ", "-").replace(" ", "-"), pin_toml, what)
        before = tree(t)
        said, (rc, out) = doctor_says(t), recover(t)
        back = "Put {} back".format(TRANSITION_REL)
        check("T103: of a record with {} the doctor says {} and names the file recover asks for, and gives no direction"
              .format(what, status), said.status == status and back in said.detail and "FORWARD" not in said.detail
              and "REVERSE" not in said.detail and rc == 2 and back in out and tree(t) == before)
    t, _ = make_state("T103-forward", "there", "another op, applied")
    said, (rc, out) = doctor_says(t), recover(t)
    check("T103-forward: where recover rolls a pin with such an entry forward the doctor asks for no file",
          said.status == doctor.FAIL and "Put " not in said.detail and "FORWARD" in said.detail
          and rc == 0 and "rolled FORWARD" in out)
    t, _ = make_state("T103-intent", "there", "odd phase", "there")
    said, (rc, out) = doctor_says(t), recover(t)
    check("T103-intent: beside an intent the doctor asks for no record, and recover finishes the un-adopt without it",
          said.status == doctor.MALFORMED and "unknown phase 'odd'" in said.detail and "Put " not in said.detail
          and rc == 0 and left(t) == ["notes.txt"])

    # T104: an intent that does not fit, beside a pin.toml that is spoiled: the first text names both files to move out.
    for what in ("other id", "no authorization"):
        for phase in ("prepared", "applied"):
            t, _ = make_state("T104-{}-{}".format(what.replace(" ", "-"), phase), "spoiled", phase, what)
            before = tree(t)
            rc, out = recover(t)
            check("T104: recover of a record {} beside an intent with {} asks for no work by hand, exit 2, and names "
                  "both files".format(phase, what), rc == 2 and "by hand" not in out and tree(t) == before
                  and "move it out of the project and move {} out of the project too, then copy out".format(UNADOPT_REL)
                  in out)

    # T105: pin and un-adopt word their refusal from the one read that found the open record, whatever becomes of it.
    for command, call in (("pin", pin_it), ("un-adopt", un_adopt)):
        for change in ("gone", "committed", "spoiled"):
            t, _ = make_state("T105-{}-{}".format(command, change), "gone", "prepared")
            right, record, reads = call(t), t / TRANSITION_REL, []

            def changed_after(root_fd, relpath, *args, **kwargs):
                got = real_contained(root_fd, relpath, *args, **kwargs)
                if relpath == TRANSITION_REL:
                    reads.append(relpath)
                    if len(reads) > 1:
                        return got
                    if change == "gone":
                        record.unlink()
                    elif change == "committed":
                        record.write_text(got[0].decode().replace('"prepared"', '"committed"'), encoding="utf-8")
                    else:
                        record.write_text("<<<<<<< ours\n", encoding="utf-8")
                return got
            _journal._read_contained = changed_after
            try:
                got = outcome(call, t)
            finally:
                _journal._read_contained = real_contained
            check("T105: {} reads the record once, and says the same when it is {} right after, exit 2"
                  .format(command, change), got == right and got[0] == 2 and advice in got[1] and len(reads) == 1)

    # T106: a close that fails while the way on is worded, each in its turn: the text stays the one for the state.
    def closes_in(part, call, root, failing):
        """call(root) with each close inside the function named part that failing(its number) is true of raising after
        it released its descriptor. Returns the outcome, the number of closes there and whether none stayed open."""
        real_without, real_drop = globals()["_without_pin"], globals()["_drop_intent"]
        real_forward = globals()["_rolls_forward"]
        real_part = {"_without_pin": real_without, "_drop_intent": real_drop, "_rolls_forward": real_forward}[part]
        real_release, inside, seen = _journal._close_fd_propagating, [], []

        def part_spy(*args):
            inside.append(part)
            try:
                return real_part(*args)
            finally:
                inside.pop()

        def release_spy(number):
            real_release(number)
            if inside:
                seen.append(number)
                if failing(len(seen)):
                    raise OSError(5, "Input/output error")

        def numbers():
            out = []
            for number in range(256):
                try:
                    os.fstat(number)
                except OSError:
                    continue
                out.append(number)
            return out
        stood = numbers()
        if part == "_without_pin":
            globals()["_without_pin"] = part_spy
        elif part == "_rolls_forward":
            globals()["_rolls_forward"] = part_spy
        else:
            globals()["_drop_intent"] = part_spy
        _journal._close_fd_propagating = release_spy
        try:
            got = outcome(call, root)
        finally:
            globals()["_without_pin"], globals()["_drop_intent"] = real_without, real_drop
            globals()["_rolls_forward"] = real_forward
            _journal._close_fd_propagating = real_release
        return got, len(seen), numbers() == stood
    for case, part, call, state in (
            ("fits", "_without_pin", recover, ("spoiled", "applied", "there")),
            ("no-intent", "_without_pin", un_adopt, ("spoiled", "prepared")),
            ("other-id", "_without_pin", recover, ("spoiled", "applied", "other id")),
            ("spoiled-intent", "_drop_intent", recover, ("spoiled", "applied", "spoiled"))):
        t, _ = make_state("T106-" + case, *state)
        right, closes, _ = closes_in(part, call, t, lambda number: False)
        check("T106-{}: the text for the state asks for no work by hand, and there are closes on its way".format(case),
              right[0] == 2 and "by hand" not in right[1] and closes >= 3)
        for turn in range(1, closes + 1):
            got, _, none_open = closes_in(part, call, t, lambda number: number == turn)
            check("T106-{}: with close {} on that way failing the text is the same, exit 2, and none stays open"
                  .format(case, turn), got == right and none_open)
    t, _ = make_state("T106-all", "spoiled", "prepared")
    before = tree(t)
    got, _, none_open = closes_in("_without_pin", un_adopt, t, lambda number: True)
    check("T106-all: with every close there failing the text sends to recover, not to work by hand, exit 2",
          got[0] == 2 and "by hand" not in got[1] and "then run `recover`" in got[1] and none_open
          and tree(t) == before)

    # T107: with pin.toml and the intent both spoiled one text names both, and the steps go straight to the end.
    for case, state, way, end in (
            ("copy", ("spoiled", "committed", "spoiled"), True, ["put back " + PIN_REL, "un-adopt"]),
            ("no-copy", ("spoiled", "applied", "spoiled"), False, ["move out " + PIN_REL, "recover"]),
            ("other-command", ("spoiled", "prepared", "spoiled"), False, ["move out " + PIN_REL, "recover"])):
        t, copies = make_state("T107-" + case, *state)
        command = "un-adopt" if case == "other-command" else "recover"
        out = ask(t, command)
        check("T107-{}: the first text names pin.toml and the intent".format(case),
              "Move {} out of the project. This run cannot use {}. Put {} back".format(
                  UNADOPT_REL, PIN_REL, PIN_REL) in out)
        out, went = follow(t, command, copies if way else {})
        check("T107-{}: its steps take the pack out with one more run".format(case),
              went == [command, "move out " + UNADOPT_REL] + end and left(t) == ["notes.txt"] and dr(str(t)) == 0)
    t, _ = make_state("T107-record", "spoiled", "gone", "spoiled")
    rc, out = recover(t)
    check("T107-record: with the record gone too the text names pin.toml and the record to put back, exit 2",
          rc == 2 and "Put {} and {} back as the pin wrote them".format(PIN_REL, TRANSITION_REL) in out)

    # T108: the first text where a wrong one would only cost a needless round, and single words of the texts.
    for case, call, state in (("operations", un_adopt, ("spoiled", "no operations")),
                              ("fit", recover, ("spoiled", "committed", "other id")),
                              ("action", un_adopt, ("spoiled", "re-pin"))):
        t, _ = make_state("T108-" + case, *state)
        rc, out = call(t)
        check("T108-{}: where recover cannot go on without pin.toml the first text says so, exit 2".format(case),
              rc == 2 and "Put {} back".format(PIN_REL) in out and "move it out of the project" not in out
              and "Without a copy this tool cannot take the pack out" in out)
        check("T108-{}: of the state files it asks only for those that are there".format(case),
              "out of the project, those of them that are there; the project then counts as not adopted" in out)
    t, _ = make_state("T108-fits", "spoiled", "committed", "there")
    rc, out = recover(t)
    check("T108-fits: with pin.toml moved out recover completes the un-adopt or says what to put right first, exit 2",
          rc == 2 and "move it out of the project and run `recover`, which completes the un-adopt or says what to put "
          "right first" in out)
    t, _ = make_state("T108-dangling", "gone", "gone")
    rc, out = pin_it(t)
    check("T108-dangling: pin over a dangling history says that recover says how to go on, exit 2",
          rc == 2 and "run `recover`, which says how to go on" in out)
    t, _ = make_state("T108-short", "there", "committed", "none", "spoiled")
    rc, out = un_adopt(t)
    check("T108-short: the short text says where a copy can come from, exit 2",
          rc == 2
          and "from version control or a backup. Then run the same command again; it says what is still wrong, if "
          "anything. Without a copy, move it" in out)
    for case, call, state in (("pin", pin_it, ("gone", "committed", "there")),
                              ("un-adopt", un_adopt, ("there", "committed", "there")),
                              ("doctor", lambda root: (2, ask(root, "doctor")), ("there", "committed", "there"))):
        t, _ = make_state("T108-intent-" + case, *state)
        rc, out = call(t)
        check("T108-intent: {} says that recover completes an un-adopt or says what to put right first".format(case),
              rc == 2 and "run `recover`, which completes it or says what to put right first" in out)

    # T109: with nothing to recover each text says that no file of the pack was looked at, and goes by what pin.toml
    # says only where it can be read.
    by_pin = "still stands in this project by what {} says".format(PIN_REL)
    for case, state, words, wrong in (
            ("pinned", ("there", "committed"), "the pack counts as pinned in this project", by_pin),
            ("spoiled-pin", ("spoiled", "committed"), "beside its committed record", by_pin),
            ("no-pin", ("gone", "committed"), "{} is not there".format(PIN_REL), "counts as pinned"),
            ("no-record", ("there", "gone", "none", "right", "gone"), by_pin, "counts as pinned"),
            ("history", ("spoiled", "gone", "none", "right", "gone"), "by what {} says".format(HISTORY_REL), by_pin),
            ("unknown", ("spoiled", "gone", "none", "gone", "gone"),
             "{} is there, but this run cannot use it".format(PIN_REL), "still stands in this project")):
        t, _ = make_state("T109-" + case, *state)
        before = tree(t)
        rc, out = recover(t)
        check("T109-{}: recover says what it goes by and that it looked at no file of the pack, exit 0".format(case),
              rc == 0 and words in out and wrong not in out and "at no file of the pack" in out and tree(t) == before)

    # T110: an interrupt, or an error of another kind, while the way on is worded: it goes on as it is, and the project
    # folder is closed once. A recover that had closed it before does not close it again.
    def way_on_breaks(call, root, planted, early=False):
        """call(root) with planted raised where the way on is worded, or, when early, at the first look into the
        project, and with each close of the project folder failing after it released the number. With planted None
        nothing is raised there. Returns what was raised, or what call returned, the number of that folder and the
        closes of it."""
        real_open, real_way_on, real_close = globals()["_open_root_fd"], globals()["_with_way_on"], os.close
        real_look = globals()["_refuse_unusable_state_folder"]
        held, closed, raised = [], [], None

        def open_spy(path):
            held.append(real_open(path))
            return held[-1]

        def way_on_spy(exc, root_fd):
            if planted is None:
                return real_way_on(exc, root_fd)
            raise planted

        def look_spy(root_fd):
            raise planted

        def close_spy(number):
            if held and (number is None or number == held[0]):
                closed.append(number)
            real_close(number)
            if number in held:
                raise OSError(5, "Input/output error")
        globals()["_open_root_fd"], globals()["_with_way_on"], os.close = open_spy, way_on_spy, close_spy
        if early:
            globals()["_refuse_unusable_state_folder"] = look_spy
        try:
            raised = call(root)
        except BaseException as exc:                      # the planted interrupt too: a row judges what came
            raised = exc
        finally:
            globals()["_open_root_fd"], globals()["_with_way_on"], os.close = real_open, real_way_on, real_close
            globals()["_refuse_unusable_state_folder"] = real_look
        return raised, held, closed
    for case, call, state in (("un-adopt", un_adopt, ("spoiled", "committed")),
                              ("recover", recover, ("spoiled", "committed", "there")),
                              ("recover-closed", recover, ("there", "committed"))):
        for planted in (KeyboardInterrupt("planted"), RuntimeError("planted")):
            what = type(planted).__name__
            t, _ = make_state("T110-{}-{}".format(case, what), *state)
            before = tree(t)
            raised, held, closed = way_on_breaks(call, t, planted)
            check("T110-{}: a {} while the way on is worded goes on as it is, and the project folder is closed once"
                  .format(case, what), raised is planted and len(held) == 1 and closed == held and tree(t) == before)

    # T111: beside an open migration journal un-adopt refuses for the migration state, and recover for the journal,
    # before they read a state file. pin reads pin.toml, looks for an intent and reads the record first. Where its text
    # then names `recover`, that command refuses for the journal and says to resolve it.
    def open_journal(root):
        with _RootFd(root) as fd:
            _journal.ensure_journal_dirs(fd, JOURNAL_REL)
        (root / JOURNAL_REL / "txn-open").mkdir()
        held = _journal.open_journal_root_from_path(root, JOURNAL_REL)
        try:
            _journal.publish(held, root / JOURNAL_REL / "txn-open", _journal.F_INTENT,
                             {"txn": "txn-open", "header": {}, "ops": []})
        finally:
            os.close(held)
    journal_first = "an open migration cutover journal blocks a new pin operation"
    under_way, open_record = "an un-adopt is in progress", "an open pin-transition blocks a new pin operation (4.4): "
    for number, (state, words, sent) in enumerate((
            (("gone", "gone", "none", "gone", "gone"), journal_first, []),
            (("gone", "committed"), journal_first, []), (("gone", "committed", "none", "spoiled"), journal_first, []),
            (("there", "committed"), "a pin already exists", ["`repin`"]),
            (("spoiled", "committed"), "cannot parse {} (".format(PIN_REL), []),
            (("spoiled", "committed", "spoiled"), "cannot parse {} (".format(PIN_REL), []),
            (("gone", "committed", "there"), under_way, ["`recover`"]),
            (("gone", "spoiled", "spoiled"), under_way, ["`recover`"]),
            (("gone", "spoiled"), "cannot parse {} (".format(TRANSITION_REL), []),
            (("gone", "prepared"), open_record + "a pin was interrupted", ["`recover`"]),
            (("gone", "odd phase"), open_record + "{} holds the phase 'odd'".format(TRANSITION_REL),
             ["the same command"]))):
        t, _ = make_state("T111-{}".format(number), *state)
        open_journal(t)
        before = tree(t)
        for command, call, first, runs in (
                ("pin", pin_it, words, sent),
                ("un-adopt", un_adopt, "migration state (.aiqt/migration) is present; un-adopt is refused", []),
                ("recover", recover, "recover: an open migration cutover journal is present", [])):
            rc, out = outcome(call, t)
            check("T111 [{}: pin.toml {}, record {}{}] beside an open journal says first: {}; the command it names "
                  "next: {}; exit 2, and nothing changes".format(command, *state[:2], "".join(
                      ", {} {}".format(*pair) for pair in zip(("intent", "history", "store"), state[2:])), first,
                      ", ".join(runs) or "none"),
                  rc == 2 and out.startswith("error: " + first) and tree(t) == before
                  and re.findall(r"\b(?:[Rr]un|use) (`[a-z-]+`|the same command)", out) == runs)

    # T112: beside an intent, the doctor's line on a record that is not committed names the phase and says that recover
    # looks at that intent before this record. In the four rows below the intent fits and nothing else is wrong, and
    # recover finishes the un-adopt. When the intent does not parse and the record says prepared, recover says to move
    # the intent out, and the next one takes that pin back.
    intent_first = ", which `recover` looks at before this record"
    for name, phase, status, words in (
            ("T112: beside an intent that fits the doctor says of the phase prepared that recover looks at the intent "
             "before the record, and recover finishes the un-adopt",
             "prepared", doctor.FAIL, "carries the phase 'prepared'; an un-adopt intent is there"),
            ("T112: beside an intent that fits the doctor says of the phase applied that recover looks at the intent "
             "before the record, and recover finishes the un-adopt",
             "applied", doctor.FAIL, "carries the phase 'applied'; an un-adopt intent is there"),
            ("T112: beside an intent that fits the doctor says of an odd phase that recover looks at the intent "
             "before the record, and recover finishes the un-adopt",
             "odd phase", doctor.MALFORMED, "carries an unknown phase 'odd'; an un-adopt intent is there"),
            ("T112: beside an intent that fits the doctor says of a missing phase that recover looks at the intent "
             "before the record, and recover finishes the un-adopt",
             "no phase", doctor.MALFORMED, "carries an unknown phase None; an un-adopt intent is there")):
        t, _ = make_state("T112-" + phase.replace(" ", "-"), "there", phase, "there")
        said, (rc, out) = doctor_says(t), recover(t)
        check(name, said.status == status and said.detail.endswith(words + intent_first)
              and not any(word in said.detail for word in ("FORWARD", "REVERSE", "Put ", "copy out"))
              and rc == 0 and "completed an interrupted un-adopt" in out and left(t) == ["notes.txt"])
    t, _ = make_state("T112-spoiled", "gone", "prepared", "spoiled", "gone")
    (t / "top").unlink()                                  # as a pin that stopped in its swap leaves it
    before = tree(t)
    said, (rc, out) = doctor_says(t), _run_cli(["recover", "--root", str(t)])
    stays = tree(t) == before
    move(t, UNADOPT_REL)
    after, last = _run_cli(["recover", "--root", str(t)])
    check("T112: beside an intent that does not parse the doctor says of the phase prepared that recover looks at the "
          "intent before the record; recover says to move the intent out, exit 2, and the next one takes that pin back, exit 0",
          said.status == doctor.FAIL
          and said.detail.endswith("carries the phase 'prepared'; an un-adopt intent is there" + intent_first)
          and rc == 2 and "cannot parse {} (".format(UNADOPT_REL) in out and stays
          and "Move {} out of the project and copy out".format(UNADOPT_REL) in out
          and after == 0 and "reversed to the prior state" in last and left(t) == ["notes.txt"])

    # T113: a pin.toml that parses and whose release is no table is met like one that cannot be read, by each command
    # and by the doctor. A recover beside a committed record does not read pin.toml, and ends as it does over a spoiled
    # one.
    def doctor_runs(root):
        """The doctor's exit code and what it printed."""
        printed = io.StringIO()
        with redirect_stdout(printed):
            code = doctor.run(str(root))
        return code, printed.getvalue()
    a_text, a_list, a_number = 'release = "1.0.0"', "release = [1]", "release = 5"
    done, odd_op = "committed", "another op, applied"
    for name, call, shape, record in (
            ("T113: un-adopt, release a text, the record committed", un_adopt, a_text, done),
            ("T113: un-adopt, release a list, the record committed", un_adopt, a_list, done),
            ("T113: un-adopt, release a number, the record committed", un_adopt, a_number, done),
            ("T113: un-adopt, release a text, applied with an operation no pin writes", un_adopt, a_text, odd_op),
            ("T113: un-adopt, release a list, applied with an operation no pin writes", un_adopt, a_list, odd_op),
            ("T113: un-adopt, release a number, applied with an operation no pin writes", un_adopt, a_number, odd_op),
            ("T113: recover, release a text, the record committed", recover, a_text, done),
            ("T113: recover, release a list, the record committed", recover, a_list, done),
            ("T113: recover, release a number, the record committed", recover, a_number, done),
            ("T113: recover, release a text, applied with an operation no pin writes", recover, a_text, odd_op),
            ("T113: recover, release a list, applied with an operation no pin writes", recover, a_list, odd_op),
            ("T113: recover, release a number, applied with an operation no pin writes", recover, a_number, odd_op),
            ("T113: the doctor, release a text, the record committed", doctor_runs, a_text, done),
            ("T113: the doctor, release a list, the record committed", doctor_runs, a_list, done),
            ("T113: the doctor, release a number, the record committed", doctor_runs, a_number, done),
            ("T113: the doctor, release a text, applied with an operation no pin writes", doctor_runs, a_text, odd_op),
            ("T113: the doctor, release a list, applied with an operation no pin writes", doctor_runs, a_list, odd_op),
            ("T113: the doctor, release a number, applied with an operation no pin writes", doctor_runs, a_number,
             odd_op)):
        t, _ = make_state("T113-{}".format(len(list(base.glob("T113-*")))), "there", record)
        text = (t / PIN_REL).read_text(encoding="utf-8")
        (t / PIN_REL).write_text(shape + "\n" + text.partition("[release]")[0], encoding="utf-8")
        before = tree(t)
        rc, out = outcome(call, t)
        refusal = "cannot read {} (its release is not a table)".format(PIN_REL)
        if call is recover and record == done:
            fits = rc == 0 and "{} is there beside its committed record".format(PIN_REL) in out
        elif call is doctor_runs:
            fits = rc == 2 and "history-chain     MALFORMED - " + refusal in out
        else:
            fits = rc == 2 and "error: {}. Put {} back".format(refusal, PIN_REL) in out
        check(name, fits and tree(t) == before)

    # T114: a close that fails while the doctor judges an applied record is a result of that one check, and the next
    # check still runs. An error that no close raised goes on as it is.
    t, _ = make_state("T114", "there", "another op, applied")
    real_verifies, real_release, judging = _journal._poststate_verifies, _journal._close_fd_propagating, []

    def verifies_spy(*args):
        judging.append(True)
        try:
            return real_verifies(*args)
        finally:
            judging.pop()

    def judged_release_spy(number):
        real_release(number)
        if judging:
            raise OSError(5, "Input/output error")
    _journal._poststate_verifies, _journal._close_fd_propagating = verifies_spy, judged_release_spy
    try:
        rc, out = outcome(doctor_runs, t)
    finally:
        _journal._poststate_verifies, _journal._close_fd_propagating = real_verifies, real_release
    check("T114: a close that fails while an applied record is judged is a cannot-read result, exit 2, and the next "
          "check runs", rc == 2 and "assert_transition MALFORMED - cannot read the pin state (a close failed: [Errno 5] "
          "Input/output error)" in out and "unadopt-intent    NOT APPLICABLE" in out)
    real_assertions, not_a_close = doctor.ASSERTIONS, OSError(5, "Input/output error")

    def breaks(root_fd, root):
        raise not_a_close
    doctor.ASSERTIONS = (breaks,)
    try:
        came = outcome(doctor_runs, t)
    finally:
        doctor.ASSERTIONS = real_assertions
    check("T114: an error of the system that no close raised still leaves the doctor's run",
          came == ("raised", repr(not_a_close)))

    # T115: pin.toml goes away while recover words what stands: between its two looks, and between the second look and
    # the read. The text is the one for a pin.toml that is gone, and says that it is.
    real_look = _journal._lstat_contained
    for name, at_read in (
            ("T115: a pin.toml that goes before the look of its read is said to be gone, not to be unreadable", False),
            ("T115: a pin.toml that goes right before it is opened is said to be gone, not to be unreadable", True)):
        t, _ = make_state("T115-{}".format(at_read), "there", "gone", "none", "gone", "gone")
        looks = []

        def look_then_gone(root_fd, relpath):
            if relpath == PIN_REL:
                looks.append(relpath)
                if len(looks) == 2 and not at_read:
                    (t / PIN_REL).unlink()
            return real_look(root_fd, relpath)

        def gone_then_read(root_fd, relpath, *args, **kwargs):
            if relpath == PIN_REL and at_read:
                (t / PIN_REL).unlink()
            return real_contained(root_fd, relpath, *args, **kwargs)
        _journal._lstat_contained, _journal._read_contained = look_then_gone, gone_then_read
        try:
            rc, out = outcome(recover, t)
        finally:
            _journal._lstat_contained, _journal._read_contained = real_look, real_contained
        note = "{} is not there any more. ".format(PIN_REL)
        check(name, rc == 0 and note in out and "is there, but" not in out
              and (rc, out.replace(note, "")) == recover(t))

    # T116: but for the texts in keeps, each text read here that asks for a step by hand and then names a command ends
    # that way on with one closed sentence. Read are the texts in heard, and the literals of tools/pin.py without its
    # docstrings, its two sys.path calls, self_test and _removal_rows. In heard is what pin_it, un_adopt and recover
    # returned in the rows before, and what ask read of the doctor: its transition and unadopt-intent details. Not in
    # heard is what goes past these four, such as doctor_runs in T113 and T114, doctor_says, and the line of status in
    # T63.
    named = r"\b[Rr]un (?:`(?:pin|recover|un-adopt)`|the same (?:`un-adopt` )?command)"
    closed = r"Then run (?:`recover`|`un-adopt`|the same command) again; it says what is still wrong, if anything"
    keeps = ("run `recover`, which finishes that pin or takes it back, or says what to put right first",
             "run `recover`, which completes it or says what to put right first",
             "run `recover`, which completes the un-adopt or says what to put right first",
             "run `recover`, which says how to go on", "To take it out, run `un-adopt`",
             "still in the project, run `un-adopt` again", "re-run `pin` to retry",
             "Run the same command again with other words there")

    def open_ends(text):
        """What names a command in text and is neither the closed sentence nor one of the texts that keep their words."""
        return re.findall(named, re.sub("|".join([closed] + [re.escape(one) for one in keeps]), "", text))
    source = _optlevel.parse(Path(__file__).read_text(encoding="utf-8"), __file__)
    literals = []
    for part in source.body:
        if getattr(part, "name", "") not in ("_removal_rows", "self_test") and not isinstance(part, ast.Expr):
            docs = [one.body[0].value for one in ast.walk(part) if isinstance(one, (ast.FunctionDef, ast.ClassDef))
                    and isinstance(one.body[0], ast.Expr)]
            literals += [one.value for one in ast.walk(part) if isinstance(one, ast.Constant)
                         and isinstance(one.value, str) and one not in docs]
    check("T116: but for the texts in keeps, no text that pin_it, un_adopt or recover returned before, or that ask read "
          "of the doctor, names a command after a step by hand in other words",
          heard and [end for text in heard for end in open_ends(text)] == [])
    check("T116: but for the texts in keeps, no literal read here of tools/pin.py names a command after a step by hand "
          "in other words",
          any("which says how to go on" in one for one in literals)
          and [end for one in literals for end in open_ends(one)] == [])
    too = "If that pin had finished, put {} back too. Put {} back as the pin wrote it".format(PIN_REL, TRANSITION_REL)
    for name, record in (
            ("T116: with pin.toml gone the refusal of a record without operations says to put pin.toml back too",
             "no operations"),
            ("T116: with pin.toml gone the refusal of an operation no pin writes says to put pin.toml back too",
             "another op, prepared")):
        t, _ = make_state("T116-" + record.replace(", ", "-").replace(" ", "-"), "gone", record)
        both = [call(t) for call in (pin_it, un_adopt)]
        t, _ = make_state("T116-there-" + record.replace(", ", "-").replace(" ", "-"), "there", record)
        check(name, all(rc == 2 and too in out for rc, out in both) and "back too" not in un_adopt(t)[1])
    for name, command, second in (
            ("T116: over such a record un-adopt, with both files back, takes the pack out", "un-adopt",
             "un-adopt: reversed"),
            ("T116: over such a record pin, with both files back, says that the pack is pinned", "pin",
             stands_pinned)):
        t, copies = make_state("T116-steps-" + command, "gone", "another op, applied")
        ask(t, command)
        for state in (PIN_REL, TRANSITION_REL):
            (t / state).write_bytes(copies[state])
        check(name, second in ask(t, command))
    t, copies = make_state("T116-unfinished", "spoiled", "prepared", "spoiled")
    first = ask(t, "recover")
    move(t, UNADOPT_REL)
    (t / PIN_REL).write_bytes(copies[PIN_REL])
    second = ask(t, "un-adopt")
    check("T116: the way on over a spoiled intent, pin.toml and an unfinished pin does not promise an un-adopt, and the "
          "second command says what is still wrong",
          "Then run `un-adopt` again; it says what is still wrong, if anything" in first and "afresh" not in first
          and "a pin was interrupted in the phase 'prepared'" in second and "then run `recover`, which" in second
          and recover(t)[0] == 0 and left(t) == ["notes.txt"])

    # T117: an error of another kind, or an interrupt, inside un-adopt and recover: it goes on as it is, and the project
    # folder is closed once, also when that close fails.
    for name, call, planted in (
            ("T117: un-adopt closes the project folder once when an error of another kind ends it", un_adopt,
             RuntimeError("planted")),
            ("T117: un-adopt closes the project folder once when an interrupt ends it", un_adopt,
             KeyboardInterrupt("planted")),
            ("T117: recover closes the project folder once when an error of another kind ends it", recover,
             RuntimeError("planted")),
            ("T117: recover closes the project folder once when an interrupt ends it", recover,
             KeyboardInterrupt("planted"))):
        t, _ = make_state("T117-{}".format(len(list(base.glob("T117-*")))), "there", "committed")
        before = tree(t)
        raised, held, closes = way_on_breaks(call, t, planted, early=True)
        check(name, raised is planted and len(held) == 1 and closes == held and tree(t) == before)
    for name, call in (("T117: a close that fails after un-adopt refused does not take the place of the refusal", un_adopt),
                       ("T117: a close that fails after recover refused does not take the place of the refusal", recover)):
        t, _ = make_state("T117-refused-{}".format(len(list(base.glob("T117-refused-*")))), "there", "odd phase")
        right = call(t)
        got, held, closes = way_on_breaks(call, t, None)
        check(name, right[0] == 2 and got == right and len(held) == 1 and closes == held)

    # T118: .aiqt that cannot be opened: the advice on permission comes only for an error that is one of permission.
    real_os_open = os.open
    for name, fault, advised in (
            ("T118: a .aiqt that this user may not open gets the advice on permission",
             PermissionError(13, "Permission denied"), "Give this user read, write and search permission on it"),
            ("T118: a .aiqt that another error keeps shut gets the system's words and no advice on permission",
             OSError(24, "Too many open files"), "Put right what the error says")):
        t = pinned("T118-{}".format(fault.errno))
        before = tree(t)

        def open_fails(path, *args, **kwargs):
            if path == ".aiqt":
                raise fault
            return real_os_open(path, *args, **kwargs)
        os.supports_dir_fd.add(open_fails)                # or require_containment refuses before anything
        os.open = open_fails
        try:
            both = [un_adopt(t), recover(t)]
        finally:
            os.open = real_os_open
            os.supports_dir_fd.discard(open_fails)
        check(name, tree(t) == before and all(
            rc == 2 and "the folder .aiqt cannot be used ({}). This run removed nothing. {}. Then run the same command "
            "again".format(fault, advised) in out for rc, out in both))

    # T119: a close that fails while a text is worded, in the two places where another answer would be a wrong one.
    t, _ = make_state("T119-forward", "there", "another op, applied")
    got, closes, none_open = closes_in("_rolls_forward", un_adopt, t, lambda number: number == 1)
    check("T119: a close that fails while un-adopt asks whether recover rolls that pin forward is told as itself",
          got[0] == 2 and "error: [Errno 5] Input/output error" in got[1] and closes == 1 and none_open
          and "holds an entry no pin writes" not in got[1])
    t, _ = make_state("T119-spoiled", "there", "committed", "spoiled")
    right = recover(t)
    got, _, none_open = closes_in("_drop_intent", recover, t, lambda number: True)
    check("T119: closes that fail in both reads of a good pin.toml do not make the text call it spoiled",
          got == right and none_open and "cannot use" not in right[1])

    # T120: the PINNED doctor, run in the plain form as in T44, leaves no __pycache__ in a folder of the pack, and
    # the pinned copy of this tool then takes the pack out.
    copied = ("tools/_journal.py", "tools/_optlevel.py", "tools/doctor.py", "tools/pin.py")
    t = pinned("T120", [{"op": "mkdir", "path": "tools"}] + [{"op": "create", "path": path} for path in copied],
               {path: (pack / path).read_bytes() for path in copied})
    before = tree(t)
    child = subprocess.run([sys.executable, str(t / "tools" / "doctor.py"), "--root", str(t)],
                           env=plain, capture_output=True, text=True, timeout=120)
    check("T120: the pinned doctor exits 0 and leaves every path of the project as it was",
          child.returncode == 0 and tree(t) == before)
    child = subprocess.run([sys.executable, str(t / "tools" / "pin.py"), "un-adopt", "--root", str(t),
                            "--authorizer", "ops", "--reason", "reverse"],
                           env=plain, capture_output=True, text=True, timeout=120)
    finished("T120", t, child.returncode)


def self_test():
    """Adversarial synthetic-tree flow invariants (a shallow suite would hide
    B1-B9). Each scenario asserts the FAIL/refuse path first, so the guard is proven to bite, then the clean
    path. Real subprocess crash-injection (the engine KILL hook) exercises the recovery command."""
    import importlib.util
    import io
    import shutil
    import subprocess
    import tempfile
    from contextlib import redirect_stdout, redirect_stderr
    import doctor  # companion assertions, driven over the same synthetic installs

    try:
        _journal.require_containment()
    except _journal.JournalError as exc:
        print("SELF-TEST ERROR: {}; fail-closed".format(exc), file=sys.stderr)
        return EXIT_MALFORMED
    tmp = Path(tempfile.mkdtemp(prefix="aiqt-pin-selftest-"))
    failures = []
    checked = 0

    def check(name, cond):
        nonlocal checked
        checked += 1
        if not cond:
            failures.append(name)

    def dr(root):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            return doctor.run(root)

    def crash(argv, kill_label):
        env = dict(os.environ)
        env[_journal.KILL_ENV] = kill_label
        return subprocess.run([sys.executable, os.path.abspath(__file__)] + argv,
                              env=env, capture_output=True).returncode

    rel1 = {"version": "1.0.0", "tag-object-sha": "t1", "commit-sha": "c1", "root": "r1",
            "manifest-digest": "m1"}
    onop = [{"op": "create", "path": "aiqt-file", "mode": 0o644}]
    onpay = {"aiqt-file": b"release-1.0.0\n"}

    def row(seq, quorum, chain, action="pin", version="1.0.0", auth=None):
        return {"seq": seq, "version": version, "tag-object-sha": "t", "commit-sha": "c", "root": "r",
                "quorum": quorum, "utc": "2020-01-01T00:00:00Z", "action": action,
                "authorization": auth or {"authorizer": "", "utc": "", "reason": ""},
                "corruption-finding": "", "chain": chain}

    try:
        # ---- TNOTOML: a 3.14 interpreter that cannot import tomllib is an incomplete install, not an old
        # one; the module refuses at exit 2 with one error line naming tomllib (never a traceback, never the
        # version refusal) and an empty stdout. The guard ends its process through os._exit, which an
        # in-process load would turn into the end of this self-test run itself, so the refusal is exercised
        # in a REAL subprocess: the child loads the module afresh from this file with tomllib blocked (None
        # in sys.modules makes the import fail); its trailing sentinel (one 'loaded' line, exit 86) is
        # reached only if the guard does not refuse. ----
        nt = subprocess.run(
            [sys.executable, "-I", "-B", "-c",
             'import importlib.util, sys\n'
             'sys.modules["tomllib"] = None\n'
             'spec = importlib.util.spec_from_file_location("_pin_no_tomllib", sys.argv[1])\n'
             'spec.loader.exec_module(importlib.util.module_from_spec(spec))\n'
             'sys.stderr.write("loaded with tomllib blocked\\n")\n'
             'sys.exit(86)\n', os.path.abspath(__file__)],
            capture_output=True, text=True, timeout=600)
        nt_lines = nt.stderr.splitlines()
        check("TNOTOML: a missing tomllib on a 3.14 interpreter is one exit-2 'cannot import' line with "
              "empty stdout, got {} with {!r} and stdout {!r}".format(nt.returncode, nt_lines, nt.stdout),
              nt.returncode == 2 and nt.stdout == "" and len(nt_lines) == 1
              and nt_lines[0].startswith("error: pin.py cannot import "
              "tomllib, part of the Python standard library") and "requires Python" not in nt_lines[0])

        # ---- TNESTED: a ModuleNotFoundError for a DIFFERENT module, raised while tomllib is being imported
        # (a missing dependency of tomllib), is not a missing tomllib: it propagates unchanged (the same
        # exception object, no error line, no exit). tomllib is taken out of sys.modules and a finder placed
        # first on sys.meta_path fails its load with that error; both are put back afterwards. ----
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
            nd_spec = importlib.util.spec_from_file_location("_pin_nested_missing", os.path.abspath(__file__))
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
        check("TNESTED: a missing dependency raised while tomllib loads propagates unchanged, got {!r} with "
              "{!r}".format(nd_outcome, nd_err.getvalue()),
              nd_outcome is nd_exc and nd_exc.name == "_aiqt_absent_dependency" and nd_err.getvalue() == "")

        # ---- TBIG (a bare parser ValueError): an integer literal past CPython's 4300-digit int-string
        # limit makes tomllib raise a BARE ValueError (not TOMLDecodeError); the contained TOML reader must
        # still refuse with PinError (exit 2), never let the ValueError escape (do_un_adopt catches only
        # PinError/OSError). The digit limit is pinned to the default 4300 (test-hermeticity). ----
        # A parser overflow (RecursionError, not a ValueError) is refused the same way, both by the contained
        # reader and by do_pin's staged release.toml reader (_read_release), with the overflow in the refusal.
        # The overflow is INJECTED (tomllib.loads and tomllib.load raise RecursionError on a marked, otherwise
        # valid input) rather than provoked by a deeply nested body: the depth at which tomllib overflows is an
        # interpreter limit, so a fixed body overflows under one recursion limit and parses (or trips an
        # unrelated refusal) under another.
        for bi_label, bi_value in (("an over-long integer literal", "9" * 4400),
                                   ("a parser overflow", "1  # injected-overflow")):
            bi = Path(tempfile.mkdtemp(prefix="bigint-", dir=str(tmp))) / "root"
            (bi / PIN_REL).parent.mkdir(parents=True)
            (bi / PIN_REL).write_text("over-long = " + bi_value + "\n", encoding="utf-8")
            (bi / "release.toml").write_text("over-long = " + bi_value + "\n", encoding="utf-8")
            bi_fd = _open_root_fd(bi)
            bi_overflow = "injected-overflow" in bi_value
            prev_digits = sys.get_int_max_str_digits()
            sys.set_int_max_str_digits(4300)
            real_loads, real_load = tomllib.loads, tomllib.load

            def overflowing_loads(text, **kwargs):
                if "injected-overflow" in text:
                    raise RecursionError("injected parser overflow")
                return real_loads(text, **kwargs)

            tomllib.loads = overflowing_loads
            tomllib.load = lambda fp, **kwargs: overflowing_loads(fp.read().decode("utf-8"), **kwargs)
            try:
                bi_readers = [("pin record", lambda: read_pin(bi_fd))]
                if bi_overflow:
                    # _read_release leaves the ValueError family to do_pin's handler by design, so only the
                    # RecursionError member is asserted at that locus.
                    bi_readers.append(("staged release.toml", lambda: _read_release(bi)))
                for bi_reader, bi_call in bi_readers:
                    try:
                        bi_call()
                        bi_outcome = "parsed"
                    except PinError as exc:
                        bi_outcome = ("refused" if not bi_overflow or "injected parser overflow" in str(exc)
                                      else "refused without the finding")
                    except (ValueError, RecursionError):
                        bi_outcome = "escaped"
                    check("TBIG: {} in the {} is a PinError, never an escaped ValueError or "
                          "RecursionError".format(bi_label, bi_reader), bi_outcome == "refused")
            finally:
                tomllib.loads, tomllib.load = real_loads, real_load
                sys.set_int_max_str_digits(prev_digits)
                os.close(bi_fd)

        # ---- T1/T2/T14: initial pin real; doctor catches a byte-mutation and a mode-change ----
        a = tmp / "A" / "root"; a.mkdir(parents=True)
        s = _write_staged(tmp / "A" / "s", onop, onpay, rel1, [])
        rc, _ = _run_cli(["pin", "--root", str(a), "--staged", str(s)])
        check("T1a: initial pin exits 0", rc == 0)
        check("T1a: installed file present", (a / "aiqt-file").read_bytes() == b"release-1.0.0\n")
        check("T14: doctor clean after a real pin (recorded digest == installed)", dr(str(a)) == 0)
        (a / "aiqt-file").write_bytes(b"tampered\n")
        check("T1: doctor FAILs a direct byte mutation of an installed file", dr(str(a)) == 1)
        (a / "aiqt-file").write_bytes(b"release-1.0.0\n")
        check("T1: doctor clean again after restore", dr(str(a)) == 0)
        os.chmod(a / "aiqt-file", 0o600)
        check("T2: doctor FAILs a mode change of an installed file", dr(str(a)) == 1)
        os.chmod(a / "aiqt-file", 0o644)
        check("T2: doctor clean again after mode restore", dr(str(a)) == 0)

        # ---- T7: un-adopt one-reverse-step restores pre-adoption ----
        rc, _ = _run_cli(["un-adopt", "--root", str(a), "--authorizer", "ops", "--reason", "reverse"])
        check("T7: un-adopt exits 0", rc == 0)
        check("T7: installed file gone (prior-absence restored)", not (a / "aiqt-file").exists())
        check("T7: pin.toml removed by un-adopt", not (a / PIN_REL).exists())
        check("T7: doctor accepts the terminal un-adopted state", dr(str(a)) == 0)

        # ---- T5: forward re-pin is DEFERRED and REFUSES; a forged marker cannot bypass ----
        b = tmp / "B" / "root"; b.mkdir(parents=True)
        _run_cli(["pin", "--root", str(b), "--staged",
                  str(_write_staged(tmp / "B" / "s1", onop, onpay, rel1, []))])
        rel2 = {"version": "1.1.0", "tag-object-sha": "t2", "commit-sha": "c2", "root": "r2",
                "manifest-digest": "m2"}
        s2 = _write_staged(tmp / "B" / "s2", [{"op": "write", "path": "aiqt-file", "mode": 0o644}],
                           {"aiqt-file": b"release-1.1.0\n"}, rel2,
                           ["disposition.ok", "target-validated.ok"])   # forged markers
        rc, out = _run_cli(["repin", "--root", str(b), "--staged", str(s2)])
        check("T5: re-pin REFUSES (deferred) exit 2", rc == 2 and "deferred" in out.lower())
        check("T5: a forged marker does NOT advance the pin (file unchanged)",
              (b / "aiqt-file").read_bytes() == b"release-1.0.0\n")
        with _RootFd(b) as fd:
            check("T5: still exactly one history row (no re-pin appended)", len(read_history(fd)) == 1)

        # ---- T6: carve-out is DEFERRED and REFUSES; no rollback row fabricated ----
        rc, out = _run_cli(["carve-out", "--root", str(b), "--target-seq", "0"])
        check("T6: carve-out REFUSES (deferred) exit 2", rc == 2 and "deferred" in out.lower())
        with _RootFd(b) as fd:
            check("T6: no rollback row fabricated", len(read_history(fd)) == 1)

        # ---- T8: un-adopt with recorded repoints is DEFERRED and REFUSES; pin intact ----
        (b / REPOINTS_REL).parent.mkdir(parents=True, exist_ok=True)
        (b / REPOINTS_REL).write_text(
            'schema-version = 1\n\n[[repoint]]\npath = "gate.conf"\npoststate-sha256 = "{}"\n'.format(
                hashlib.sha256(b"x").hexdigest()), encoding="utf-8")
        rc, out = _run_cli(["un-adopt", "--root", str(b), "--authorizer", "ops", "--reason", "x"])
        check("T8: un-adopt with repoints REFUSES (deferred) exit 2", rc == 2 and "deferred" in out.lower())
        check("T8: pin intact after the refused un-adopt", (b / PIN_REL).is_file())
        (b / REPOINTS_REL).unlink()

        # ---- T8b: un-adopt REFUSES a pin.toml quorum that is not an exact positive integer ----
        # A TOML true is a Python int equal to 1 (bool subclasses int), so int() would carry it, 1.5 or "1"
        # into the un-adopt intent as quorum 1; each is refused before any intent or reversal instead, while
        # the same fresh pin with its quorum = 1 restored then un-adopts (the control: nothing else refuses).
        t8b = tmp / "T8b" / "root"; t8b.mkdir(parents=True)
        _run_cli(["pin", "--root", str(t8b), "--staged",
                  str(_write_staged(tmp / "T8b" / "s", onop, onpay, rel1, []))])
        _pin_b = (t8b / PIN_REL).read_text(encoding="utf-8")
        check("T8b: the fixture pin.toml carries quorum = 1", "\nquorum = 1\n" in _pin_b)
        # quorum = 0 is refused too (an exact int, but not positive), and a valid quorum above 1 still un-adopts.
        for _bad_q in ("true", "1.5", '"1"', "0"):
            (t8b / PIN_REL).write_text(_pin_b.replace("\nquorum = 1\n", "\nquorum = {}\n".format(_bad_q), 1),
                                       encoding="utf-8")
            rc, out = _run_cli(["un-adopt", "--root", str(t8b), "--authorizer", "ops", "--reason", "x"])
            check("T8b: un-adopt with pin.toml quorum = {} REFUSES exit 2".format(_bad_q),
                  rc == 2 and "pin.toml quorum" in out)
            check("T8b: pin intact and no intent after the refused quorum = {}".format(_bad_q),
                  (t8b / PIN_REL).is_file() and not (t8b / UNADOPT_REL).exists())
        (t8b / PIN_REL).write_text(_pin_b, encoding="utf-8")
        rc, out = _run_cli(["un-adopt", "--root", str(t8b), "--authorizer", "ops", "--reason", "x"])
        check("T8b: the control un-adopt with quorum = 1 exits 0", rc == 0 and not (t8b / PIN_REL).exists())
        t8q2 = tmp / "T8b" / "root-q2"; t8q2.mkdir(parents=True)
        _run_cli(["pin", "--root", str(t8q2), "--staged",
                  str(_write_staged(tmp / "T8b" / "s-q2", onop, onpay, rel1, []))])
        (t8q2 / PIN_REL).write_text((t8q2 / PIN_REL).read_text(encoding="utf-8").replace(
            "\nquorum = 1\n", "\nquorum = 2\n", 1), encoding="utf-8")
        check("T8b: the quorum-2 fixture pin.toml carries quorum = 2",
              "\nquorum = 2\n" in (t8q2 / PIN_REL).read_text(encoding="utf-8"))
        rc, out = _run_cli(["un-adopt", "--root", str(t8q2), "--authorizer", "ops", "--reason", "x"])
        check("T8b: un-adopt with pin.toml quorum = 2 exits 0", rc == 0 and not (t8q2 / PIN_REL).exists())
        with _RootFd(t8q2) as _fdq2:
            _rows_q2 = read_history(_fdq2) or []
        check("T8b: the quorum-2 un-adopt row records quorum 2 at its own type",
              bool(_rows_q2) and _rows_q2[-1].get("action") == "un-adopt"
              and type(_rows_q2[-1].get("quorum")) is int and _rows_q2[-1].get("quorum") == 2)

        # ---- T8c: a history row re-rendered on rollback keeps its seq and quorum at their own type ----
        # _render_history re-renders rows read back from disk (recover's _trim_last_pin_row); int() would
        # rewrite a TOML true as 1, 1.5 as 1 and "1" as 1. Each is refused, while an exact int renders as is
        # and an absent quorum keeps its 0 default.
        for _field, _bad in (("seq", True), ("seq", 1.0), ("seq", "0"), ("quorum", True), ("quorum", False),
                             ("quorum", 1.5), ("quorum", "1")):
            _r8c = row(0, 1, GENESIS)
            _r8c[_field] = _bad
            try:
                _render_history([_r8c])
                _got8c = "rendered"
            except PinError as exc:
                _got8c = "refused" if "transition {}".format(_field) in str(exc) else str(exc)
            check("T8c: a history row with {} = {!r} is refused on re-render".format(_field, _bad),
                  _got8c == "refused")
        _ok8c = _render_history([row(0, 1, GENESIS), row(1, 2, "c1")])
        check("T8c: exact-int seq and quorum render unchanged",
              "\nseq = 0\n" in _ok8c and "\nseq = 1\n" in _ok8c and "\nquorum = 1\n" in _ok8c
              and "\nquorum = 2\n" in _ok8c)
        _r8c = row(0, 1, GENESIS)
        del _r8c["quorum"]
        check("T8c: an absent quorum renders its 0 default", "\nquorum = 0\n" in _render_history([_r8c]))

        # ---- T3: crash during preimage capture (before the transition) -> recover sweeps + clean ----
        c = tmp / "C" / "root"; c.mkdir(parents=True)
        sc = _write_staged(tmp / "C" / "s", onop, onpay, rel1, [])
        rc = crash(["pin", "--root", str(c), "--staged", str(sc)], "after-preimages")
        check("T3: injected crash after preimages killed the child", rc == 137)
        check("T3: preimages present, no transition, no pin, no swap",
              (c / PREIMAGES_REL).exists() and not (c / TRANSITION_REL).exists()
              and not (c / PIN_REL).exists() and not (c / "aiqt-file").exists())
        check("T3: doctor flags the orphan preimage state (not NA, not clean)", dr(str(c)) != 0)
        rc, _ = _run_cli(["recover", "--root", str(c)])
        check("T3: recover exits 0", rc == 0)
        check("T3: recover swept the orphan preimages (back to pre-adoption)",
              not (c / PREIMAGES_REL).exists())
        check("T3: doctor clean (not adopted) after recover", dr(str(c)) == 0)
        rc, _ = _run_cli(["recover", "--root", str(c)])
        check("T3: recover is idempotent (no-op second run)", rc == 0)
        rc, _ = _run_cli(["pin", "--root", str(c), "--staged",
                          str(_write_staged(tmp / "C" / "s2", onop, onpay, rel1, []))])
        check("T3: pin succeeds after a clean recover", rc == 0 and dr(str(c)) == 0)

        # ---- T4: crash mid-swap (op 0 applied, op 1 not; transition 'prepared') -> recover rolls back ----
        d = tmp / "D" / "root"; d.mkdir(parents=True)
        twop = [{"op": "create", "path": "f1", "mode": 0o644},
                {"op": "create", "path": "f2", "mode": 0o644}]
        sd = _write_staged(tmp / "D" / "s", twop, {"f1": b"one\n", "f2": b"two\n"}, rel1, [])
        rc = crash(["pin", "--root", str(d), "--staged", str(sd)], "after-apply-0")
        check("T4: injected crash mid-swap killed the child", rc == 137)
        check("T4: a partial swap is present (f1 installed, f2 not)",
              (d / "f1").exists() and not (d / "f2").exists())
        check("T4: doctor flags the interrupted transition", dr(str(d)) != 0)
        rc, _ = _run_cli(["recover", "--root", str(d)])
        check("T4: recover exits 0 on a partial swap", rc == 0)
        check("T4: recover reversed the partial swap (f1 removed)", not (d / "f1").exists())
        check("T4: doctor clean after recover", dr(str(d)) == 0)

        # ---- roll-FORWARD: an 'applied' transition with a complete pin is finished, not torn down ----
        e = tmp / "E" / "root"; e.mkdir(parents=True)
        _run_cli(["pin", "--root", str(e), "--staged",
                  str(_write_staged(tmp / "E" / "s", onop, onpay, rel1, []))])
        with _RootFd(e) as fd:
            parsed = read_transition(fd)
        applied_txn = {"transition-id": parsed["transition-id"], "action": parsed["action"],
                       "phase": "applied", "from-pin-digest": parsed.get("from-pin-digest", ""),
                       "target-version": parsed.get("target-version", ""),
                       "ops": _transition_ops(parsed)}
        _atomic_publish(e, TRANSITION_REL, _render_transition(applied_txn))
        check("roll-forward: doctor FAILs an applied (non-committed) transition", dr(str(e)) == 1)
        rc, out = _run_cli(["recover", "--root", str(e)])
        check("roll-forward: recover rolls FORWARD (exit 0, 'FORWARD')", rc == 0 and "forward" in out.lower())
        check("roll-forward: pin + file preserved", (e / PIN_REL).is_file()
              and (e / "aiqt-file").read_bytes() == b"release-1.0.0\n")
        check("roll-forward: doctor clean after roll-forward", dr(str(e)) == 0)

        # ---- T9: chain type-coercion + strict schema (synthetic histories) ----
        r0 = row(0, 1, GENESIS)
        r1 = row(1, 1, next_chain(r0), version="1.1.0")
        check("T9: a valid 2-row chain verifies", verify_chain([r0, r1]) == [])
        check("T9: quorum as a string is a schema FAIL (no coercion collision)",
              any("integer" in f for f in verify_chain([row(0, "1", GENESIS)])))
        r0_edit = dict(r0); r0_edit["quorum"] = 2
        check("T9: an interior quorum edit breaks the chain",
              any("chain break" in f for f in verify_chain([r0_edit, r1])))
        r0_extra = dict(r0); r0_extra["smuggled"] = "x"
        check("T9: an unknown row key is a schema FAIL",
              any("unknown key" in f for f in verify_chain([r0_extra])))
        check("T9: seq != row index is a schema FAIL",
              any("seq" in f for f in verify_chain([row(5, 1, GENESIS)])))

        # ---- honesty note discloses the truncation/splice limit; residuals demonstrated ----
        note = doctor.chain_honesty_note().lower()
        check("honesty: not-truncation-evident disclosed", "not truncation-evident" in note)
        check("honesty: splice disclosed", "splice" in note)
        check("honesty: proves-nothing disclosed", "proves nothing" in note)
        check("honesty: a truncated tail leaves a valid chain", verify_chain([r0]) == [])
        check("honesty: a spliced suffix re-validates",
              verify_chain([dict(r0), row(1, 1, next_chain(r0), version="0.9.0", action="re-pin")]) == [])

        # ---- M1: a TAIL-row in-place edit is uncaught (matches the disclosed interior-only limit) ----
        r1_tailedit = dict(r1); r1_tailedit["version"] = "9.9.9"
        check("honesty: tail-edit disclosed", "tail-edit" in note)
        check("honesty: a tail-row in-place edit re-validates (uncaught; no successor commits its hash)",
              verify_chain([r0, r1_tailedit]) == [])

        # ---- B2: a symlinked journal frames.log fails closed (no-follow), never read as empty/terminal ----
        jb2 = tmp / "JB2" / "txn"; jb2.mkdir(parents=True)
        os.symlink(str(tmp / "JB2" / "nowhere"), str(jb2 / "frames.log"))
        b2_caught = False
        _jb2jr = os.open(str(jb2.parent), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            _journal.is_terminal(_jb2jr, str(jb2))
        except _journal.JournalError:
            b2_caught = True
        finally:
            os.close(_jb2jr)
        check("B2: a symlinked frames.log fails closed (no-follow), not read as empty/terminal", b2_caught)

        # ---- B1: un-adopt REFUSES while migration state (.aiqt/migration) is present ----
        ub1 = tmp / "UB1" / "root"; ub1.mkdir(parents=True)
        _run_cli(["pin", "--root", str(ub1), "--staged",
                  str(_write_staged(tmp / "UB1" / "s", onop, onpay, rel1, []))])
        (ub1 / MIGRATION_REL).mkdir(parents=True)
        rc_ub1, _ = _run_cli(["un-adopt", "--root", str(ub1), "--authorizer", "t", "--reason", "r"])
        check("B1: un-adopt refuses while .aiqt/migration state is present (exit 2)", rc_ub1 == 2)
        check("B1: pin still present after the refused un-adopt", (ub1 / PIN_REL).is_file())

        # ---- N2: onboarding pin REFUSES while migration state is present (mirror of B1) ----
        n2r = tmp / "N2" / "root"; n2r.mkdir(parents=True)
        (n2r / MIGRATION_REL).mkdir(parents=True)
        rc_n2, _ = _run_cli(["pin", "--root", str(n2r), "--staged",
                             str(_write_staged(tmp / "N2" / "s", onop, onpay, rel1, []))])
        check("N2: onboarding pin refuses while .aiqt/migration is present (exit 2)", rc_n2 == 2)
        check("N2: no pin created after the refused onboarding", not (n2r / PIN_REL).is_file())

        # ---- B3: onboarding pin CHAIN-VALIDATES the history BEFORE it mutates ----
        b3 = tmp / "B3" / "root"; b3.mkdir(parents=True)
        _run_cli(["pin", "--root", str(b3), "--staged",
                  str(_write_staged(tmp / "B3" / "s1", onop, onpay, rel1, []))])
        _run_cli(["un-adopt", "--root", str(b3), "--authorizer", "ops", "--reason", "reverse"])
        _hpb3 = b3 / HISTORY_REL                          # corrupt the INTERIOR pin row (breaks the chain at the tail un-adopt row)
        _hpb3.write_text(_hpb3.read_text().replace('version = "1.0.0"', 'version = "9.9.9"', 1))
        rc_b3, _ = _run_cli(["pin", "--root", str(b3), "--staged",
                             str(_write_staged(tmp / "B3" / "s2", onop, onpay, rel1, []))])
        check("B3: onboarding refuses over a chain-invalid (interior-corrupt) history (exit 2)", rc_b3 == 2)
        check("B3: no pin installed after the refused onboarding (no mutation)", not (b3 / PIN_REL).is_file())

        # ---- N3: recover REFUSES to complete an interrupted un-adopt while migration is present ----
        n3 = tmp / "N3" / "root"; n3.mkdir(parents=True)
        _run_cli(["pin", "--root", str(n3), "--staged",
                  str(_write_staged(tmp / "N3" / "s", onop, onpay, rel1, []))])
        with _RootFd(n3) as _fdn3:
            _trn3 = read_transition(_fdn3)
        _intent_n3 = {"transition-id": _trn3["transition-id"], "target-version": _trn3.get("target-version", ""),
                      "quorum": 1, "utc": _utc_now(),
                      "authorization": {"authorizer": "ops", "utc": _utc_now(), "reason": "reverse"}}
        _atomic_publish(n3, UNADOPT_REL, _render_unadopt(_intent_n3))   # interrupted un-adopt (intent present)
        (n3 / MIGRATION_REL).mkdir(parents=True)                        # migration appears mid-interruption
        rc_n3, _ = _run_cli(["recover", "--root", str(n3)])
        check("N3: recover refuses to complete the un-adopt while migration is present (exit 2)", rc_n3 == 2)
        check("N3: the un-adopt intent survives the refused recover", (n3 / UNADOPT_REL).is_file())

        # ---- M2: every honesty-disclosure surface carries the interior/tail-edit/truncation qualifiers ----
        _hdr_m2 = _render_history([row(0, 1, GENESIS)]).lower()
        for _tok in ("interior", "tail-edit", "truncation"):
            check("M2: generated pin-history header discloses '{}'".format(_tok), _tok in _hdr_m2)
        _vdoc_m2 = (_optlevel.source_docstring(__file__, "verify_chain") or "").lower()
        check("M2: verify_chain docstring discloses interior-only + tail-edit",
              "interior" in _vdoc_m2 and "tail-edit" in _vdoc_m2)

        # ---- T13: partial state MALFORMED; total absence NA ----
        g = tmp / "G" / "root"; (g / ".aiqt").mkdir(parents=True)
        check("T13: total absence is NA (exit 0)", dr(str(g)) == 0)
        (g / HISTORY_REL).write_text(_render_history([row(0, 1, GENESIS)]), encoding="utf-8")
        check("T13: history without a pin (no terminal un-adopt) is MALFORMED (exit 2)", dr(str(g)) == 2)

        # ---- T10: a symlinked pin-preimages dir -> pin REFUSES (write-path containment) ----
        h = tmp / "H" / "root"; (h / ".aiqt").mkdir(parents=True)
        outside = tmp / "H-outside"; outside.mkdir()
        os.symlink(str(outside), str(h / PREIMAGES_REL))
        rc, out = _run_cli(["pin", "--root", str(h), "--staged",
                            str(_write_staged(tmp / "H" / "s", onop, onpay, rel1, []))])
        check("T10: pin REFUSES when pin-preimages is a symlink (containment) exit 2", rc == 2)
        check("T10: nothing written off-tree via the symlink", not any(outside.iterdir()))

        # ---- T11: a symlinked journal root is refused, not followed ----
        jj = tmp / "J" / "root"; (jj / ".aiqt" / "migration").mkdir(parents=True)
        outside2 = tmp / "J-outside"; outside2.mkdir()
        os.symlink(str(outside2), str(jj / JOURNAL_REL))
        with _RootFd(jj) as fd:
            check("T11: a symlinked journal root is treated as blocking, not followed",
                  _blocking_open_journal(jj, fd) is True)

        # ---- T12: an OPEN journal blocks a new pin and is not read as NA; recover reconciles it ----
        k = tmp / "K" / "root"; k.mkdir(parents=True)
        with _RootFd(k) as fd:
            _journal.ensure_journal_dirs(fd, JOURNAL_REL)
        txn_open = k / JOURNAL_REL / "txn-open"
        txn_open.mkdir()
        _kjr = _journal.open_journal_root_from_path(k, JOURNAL_REL)
        try:
            _journal.publish(_kjr, txn_open, _journal.F_INTENT,
                             {"txn": "txn-open", "header": {}, "ops": []})   # valid INTENT, no COMPLETE = OPEN
        finally:
            os.close(_kjr)
        with _RootFd(k) as fd:
            check("T12: a present migration journal is NOT read as clean absence (B7)",
                  not doctor._adoption_absent(fd))
        check("T12: doctor FAILs on the open journal", dr(str(k)) != 0)
        rc, out = _run_cli(["pin", "--root", str(k), "--staged",
                            str(_write_staged(tmp / "K" / "s", onop, onpay, rel1, []))])
        check("T12: a new pin is BLOCKED by the open journal exit 2", rc == 2 and "journal" in out.lower())
        rc, out = _run_cli(["recover", "--root", str(k)])
        check("T12: recover REFUSES an open migration journal (pin does not reconcile it) exit 2",
              rc == 2 and "migration" in out.lower())

        # ===== regressions, group 3 =====
        # T15: a TORN payload mid-write -> recover keeps and names the torn create, and ends clean once it is moved.
        t15 = tmp / "T15" / "root"; t15.mkdir(parents=True)
        s15 = _write_staged(tmp / "T15" / "s", onop, onpay, rel1, [])
        rc = crash(["pin", "--root", str(t15), "--staged", str(s15)], "torn-payload:0")
        check("T15: torn-payload crash killed the child", rc == 137)
        check("T15: a torn file is on disk (partial create)", (t15 / "aiqt-file").exists())
        rc, out = _run_cli(["recover", "--root", str(t15)])
        check("T15: recover names the torn file and exits 2",
              rc == 2 and "\n  'aiqt-file': it does not hold the whole content" in out)
        check("T15: recover kept the torn file and the record",
              (t15 / "aiqt-file").exists() and (t15 / TRANSITION_REL).is_file())
        if (t15 / "aiqt-file").exists():                  # gone only when the row before it is red already
            os.rename(t15 / "aiqt-file", tmp / "T15" / "moved")
        rc, _ = _run_cli(["recover", "--root", str(t15)])
        check("T15: with the torn file moved away recover exits 0", rc == 0 and not (t15 / "aiqt-file").exists())
        check("T15: doctor clean after recover", dr(str(t15)) == 0)

        # T16: a malformed (empty-field) release record -> pin REFUSES, nothing published.
        t16 = tmp / "T16" / "root"; t16.mkdir(parents=True)
        badrel = {"version": "", "tag-object-sha": "t", "commit-sha": "c", "root": "r", "manifest-digest": "m"}
        s16 = _write_staged(tmp / "T16" / "s", onop, onpay, badrel, [])
        rc, out = _run_cli(["pin", "--root", str(t16), "--staged", str(s16)])
        check("T16: pin REFUSES a malformed release (empty version) exit 2", rc == 2)
        check("T16: no pin published on a malformed release", not (t16 / PIN_REL).exists())

        # T17: an onboarding plan with a write op -> pin REFUSES (create/mkdir only).
        t17 = tmp / "T17" / "root"; t17.mkdir(parents=True)
        s17 = _write_staged(tmp / "T17" / "s", [{"op": "write", "path": "aiqt-file", "mode": 0o644}],
                            onpay, rel1, [])
        rc, out = _run_cli(["pin", "--root", str(t17), "--staged", str(s17)])
        check("T17: pin REFUSES a write op in an onboarding plan exit 2", rc == 2 and "create/mkdir" in out)

        # T18: a directory-mode change on an installed mkdir -> doctor FAIL.
        t18 = tmp / "T18" / "root"; t18.mkdir(parents=True)
        s18 = _write_staged(tmp / "T18" / "s",
                            [{"op": "mkdir", "path": "d", "mode": 0o750},
                             {"op": "create", "path": "d/f", "mode": 0o644}],
                            {"d/f": b"x\n"}, rel1, [])
        rc, _ = _run_cli(["pin", "--root", str(t18), "--staged", str(s18)])
        check("T18: pin with a dir exits 0 and doctor clean", rc == 0 and dr(str(t18)) == 0)
        os.chmod(t18 / "d", 0o777)
        check("T18: doctor FAILs a directory-mode change", dr(str(t18)) == 1)
        os.chmod(t18 / "d", 0o750)

        # T19: deleting the transition record must NOT let the doctor pass over a tampered file,
        # and recover must NOT sweep a live pin's preimages.
        t19 = tmp / "T19" / "root"; t19.mkdir(parents=True)
        _run_cli(["pin", "--root", str(t19), "--staged",
                  str(_write_staged(tmp / "T19" / "s", onop, onpay, rel1, []))])
        (t19 / TRANSITION_REL).unlink()
        (t19 / "aiqt-file").write_bytes(b"tampered\n")
        check("T19: doctor is MALFORMED (not clean) with the transition deleted", dr(str(t19)) == 2)
        rc, out = _run_cli(["recover", "--root", str(t19)])
        check("T19: recover REFUSES to sweep a live pin's preimages exit 2", rc == 2)
        check("T19: the pin and its preimages survive the refused recover",
              (t19 / PIN_REL).is_file() and (t19 / PREIMAGES_REL).exists())

        # T20: an interrupted un-adopt (intent present) -> doctor FAILs, recover COMPLETES it.
        t20 = tmp / "T20" / "root"; t20.mkdir(parents=True)
        _run_cli(["pin", "--root", str(t20), "--staged",
                  str(_write_staged(tmp / "T20" / "s", onop, onpay, rel1, []))])
        with _RootFd(t20) as fd:
            tr = read_transition(fd)
        intent = {"transition-id": tr["transition-id"], "target-version": tr.get("target-version", ""),
                  "quorum": 1, "utc": _utc_now(),
                  "authorization": {"authorizer": "ops", "utc": _utc_now(), "reason": "reverse"}}
        _atomic_publish(t20, UNADOPT_REL, _render_unadopt(intent))     # simulate a crash right after the intent
        check("T20: doctor FAILs an interrupted un-adopt", dr(str(t20)) == 1)
        rc, _ = _run_cli(["recover", "--root", str(t20)])
        check("T20: recover completes the un-adopt exit 0", rc == 0)
        check("T20: file gone, pin gone, intent gone after completion",
              not (t20 / "aiqt-file").exists() and not (t20 / PIN_REL).exists()
              and not (t20 / UNADOPT_REL).exists())
        check("T20: doctor clean (terminal un-adopted) after recover", dr(str(t20)) == 0)
        rc, _ = _run_cli(["recover", "--root", str(t20)])
        check("T20: recover idempotent after completion", rc == 0)

        # T21: a crashed RE-ADOPTION (pin -> un-adopt -> pin) recovers to the prior un-adopted state.
        t21 = tmp / "T21" / "root"; t21.mkdir(parents=True)
        _run_cli(["pin", "--root", str(t21), "--staged",
                  str(_write_staged(tmp / "T21" / "s1", onop, onpay, rel1, []))])
        _run_cli(["un-adopt", "--root", str(t21), "--authorizer", "ops", "--reason", "reverse"])
        _run_cli(["pin", "--root", str(t21), "--staged",
                  str(_write_staged(tmp / "T21" / "s2", onop, onpay, rel1, []))])   # re-adoption (succeeds)
        with _RootFd(t21) as fd:
            tr2 = read_transition(fd)
            hrows = read_history(fd)
        check("T21: re-adoption gives a 3-row history [pin,un-adopt,pin]",
              hrows is not None and len(hrows) == 3)
        applied = {"transition-id": tr2["transition-id"], "action": tr2["action"], "phase": "applied",
                   "from-pin-digest": tr2.get("from-pin-digest", ""),
                   "target-version": tr2.get("target-version", ""), "ops": _transition_ops(tr2)}
        _atomic_publish(t21, TRANSITION_REL, _render_transition(applied))    # simulate a crashed re-adoption
        _remove_contained(t21, PIN_REL)
        rc, _ = _run_cli(["recover", "--root", str(t21)])
        check("T21: recover exits 0 on a crashed re-adoption", rc == 0)
        with _RootFd(t21) as fd:
            hrows2 = read_history(fd)
        check("T21: recover trimmed to the prior [pin,un-adopt] history (2 rows)",
              hrows2 is not None and len(hrows2) == 2 and hrows2[-1]["action"] == "un-adopt")
        check("T21: no pin, no installed file after recover; doctor clean",
              not (t21 / PIN_REL).exists() and not (t21 / "aiqt-file").exists() and dr(str(t21)) == 0)

        # T22: a symlinked journal ENTRY -> doctor open-journal MALFORMED (never followed).
        t22 = tmp / "T22" / "root"; (t22 / JOURNAL_REL).mkdir(parents=True)
        out22 = tmp / "T22-out"; out22.mkdir()
        os.symlink(str(out22), str(t22 / JOURNAL_REL / "txn-sym"))
        check("T22: doctor is MALFORMED on a symlinked journal entry (not followed)", dr(str(t22)) == 2)

        # ===== regressions, group 4 =====
        # T23: recover REFUSES a forged/authless/mismatched un-adopt intent (never mutates on it).
        t23 = tmp / "T23" / "root"; t23.mkdir(parents=True)
        _run_cli(["pin", "--root", str(t23), "--staged",
                  str(_write_staged(tmp / "T23" / "s", onop, onpay, rel1, []))])
        with _RootFd(t23) as fd:
            tr23 = read_transition(fd)
        forged = {"transition-id": tr23["transition-id"], "target-version": tr23.get("target-version", ""),
                  "quorum": 1, "utc": _utc_now(), "authorization": {"authorizer": "", "utc": "", "reason": ""}}
        _atomic_publish(t23, UNADOPT_REL, _render_unadopt(forged))
        rc, out = _run_cli(["recover", "--root", str(t23)])
        check("T23: recover REFUSES an authless un-adopt intent exit 2", rc == 2 and "authorization" in out.lower())
        check("T23: pin+file survive the refused recover", (t23 / PIN_REL).is_file() and (t23 / "aiqt-file").exists())
        mism = dict(forged); mism["transition-id"] = "pin.forged.999"
        mism["authorization"] = {"authorizer": "ops", "utc": _utc_now(), "reason": "x"}
        _atomic_publish(t23, UNADOPT_REL, _render_unadopt(mism))
        rc, out = _run_cli(["recover", "--root", str(t23)])
        check("T23: recover REFUSES a mismatched-transition intent exit 2", rc == 2)
        check("T23: pin intact after the mismatched refusal", (t23 / PIN_REL).is_file())

        # T24: un-adopt SURFACES (never silently succeeds) when adopter content sits under a pin dir.
        t24 = tmp / "T24" / "root"; t24.mkdir(parents=True)
        s24 = _write_staged(tmp / "T24" / "s", [{"op": "mkdir", "path": "d", "mode": 0o755},
                                                {"op": "create", "path": "d/f", "mode": 0o644}],
                            {"d/f": b"x\n"}, rel1, [])
        _run_cli(["pin", "--root", str(t24), "--staged", str(s24)])
        (t24 / "d" / "adopter.txt").write_text("mine\n", encoding="utf-8")
        rc, out = _run_cli(["un-adopt", "--root", str(t24), "--authorizer", "ops", "--reason", "reverse"])
        check("T24: un-adopt SURFACES a non-removable pin-created dir exit 2", rc == 2)
        check("T24: the adopter file is preserved (never deleted)", (t24 / "d" / "adopter.txt").exists())
        check("T24: un-adopt did not falsely succeed (the pin remains and no intent stands)",
              (t24 / PIN_REL).is_file() and not (t24 / UNADOPT_REL).exists())

        # T25: do_pin REFUSES over a dangling non-terminal history (pin.toml deleted).
        t25 = tmp / "T25" / "root"; t25.mkdir(parents=True)
        _run_cli(["pin", "--root", str(t25), "--staged",
                  str(_write_staged(tmp / "T25" / "s1", onop, onpay, rel1, []))])
        (t25 / PIN_REL).unlink()
        rc, out = _run_cli(["pin", "--root", str(t25), "--staged",
                            str(_write_staged(tmp / "T25" / "s2", onop, onpay, rel1, []))])
        check("T25: do_pin REFUSES over a dangling non-terminal history exit 2",
              rc == 2 and "malformed" in out.lower())

        # T26: a hardlinked installed file -> doctor FAIL.
        t26 = tmp / "T26" / "root"; t26.mkdir(parents=True)
        _run_cli(["pin", "--root", str(t26), "--staged",
                  str(_write_staged(tmp / "T26" / "s", onop, onpay, rel1, []))])
        check("T26: doctor clean after pin", dr(str(t26)) == 0)
        os.link(str(t26 / "aiqt-file"), str(t26 / "hardlink-copy"))
        check("T26: doctor FAILs a hardlinked installed file", dr(str(t26)) == 1)
        (t26 / "hardlink-copy").unlink()
        check("T26: doctor clean after removing the hardlink", dr(str(t26)) == 0)

        # T27: a standalone .aiqt/migration file with no pin -> MALFORMED, not NA.
        t27 = tmp / "T27" / "root"; (t27 / MIGRATION_REL).mkdir(parents=True)
        (t27 / MIGRATION_REL / "crosswalk.toml").write_text("x = 1\n", encoding="utf-8")
        check("T27: a standalone migration file (no pin) is MALFORMED, not NA", dr(str(t27)) == 2)

        # ===== regressions, group 5 =====
        # T28: orphan preimages over a TERMINAL un-adopt history -> recover SWEEPS (not stranded).
        t28 = tmp / "T28" / "root"; t28.mkdir(parents=True)
        _run_cli(["pin", "--root", str(t28), "--staged",
                  str(_write_staged(tmp / "T28" / "s", onop, onpay, rel1, []))])
        _run_cli(["un-adopt", "--root", str(t28), "--authorizer", "ops", "--reason", "reverse"])
        (t28 / PREIMAGES_REL / "pin.orphan.1" / "preimages").mkdir(parents=True)   # crashed-re-adoption orphan
        check("T28: doctor MALFORMED on orphan preimages over a terminal history", dr(str(t28)) == 2)
        rc, out = _run_cli(["recover", "--root", str(t28)])
        check("T28: recover SWEEPS the orphan (not stranded) exit 0", rc == 0)
        check("T28: preimages gone; doctor clean (terminal un-adopted)",
              not (t28 / PREIMAGES_REL).exists() and dr(str(t28)) == 0)

        # T29: un-adopt BLOCKS on an open migration journal (consistency with do_pin/do_recover).
        t29 = tmp / "T29" / "root"; t29.mkdir(parents=True)
        _run_cli(["pin", "--root", str(t29), "--staged",
                  str(_write_staged(tmp / "T29" / "s", onop, onpay, rel1, []))])
        with _RootFd(t29) as fd:
            _journal.ensure_journal_dirs(fd, JOURNAL_REL)
        (t29 / JOURNAL_REL / "txn-open").mkdir()
        _t29jr = _journal.open_journal_root_from_path(t29, JOURNAL_REL)
        try:
            _journal.publish(_t29jr, t29 / JOURNAL_REL / "txn-open", _journal.F_INTENT,
                             {"txn": "txn-open", "header": {}, "ops": []})
        finally:
            os.close(_t29jr)
        rc, out = _run_cli(["un-adopt", "--root", str(t29), "--authorizer", "ops", "--reason", "x"])
        check("T29: un-adopt BLOCKS on an open migration journal exit 2", rc == 2 and "journal" in out.lower())

        # T30: a symlinked .aiqt/migration -> doctor MALFORMED, NOT an uncaught traceback/crash.
        t30 = tmp / "T30" / "root"; (t30 / ".aiqt").mkdir(parents=True)
        out30 = tmp / "T30-out"; out30.mkdir()
        os.symlink(str(out30), str(t30 / MIGRATION_REL))
        check("T30: doctor is MALFORMED (not a crash) on a symlinked .aiqt/migration", dr(str(t30)) == 2)

        # T31: do_pin REFUSES an op targeting the .aiqt/ adopter-state namespace.
        t31 = tmp / "T31" / "root"; t31.mkdir(parents=True)
        s31 = _write_staged(tmp / "T31" / "s", [{"op": "create", "path": ".aiqt/evil", "mode": 0o644}],
                            {".aiqt/evil": b"x\n"}, rel1, [])
        rc, out = _run_cli(["pin", "--root", str(t31), "--staged", str(s31)])
        check("T31: do_pin REFUSES an op targeting .aiqt/ exit 2", rc == 2 and ".aiqt" in out)

        # T32 to T59: un-adopt, and the recover that finishes one, look at every path before they remove one.
        # T60 to T71: the recover of an unfinished pin removes only what holds the planned content and mode.
        # T72 to T79: pin looks at every target before it writes.
        # T80 to T98: a history that cannot be used, more texts that name a next step, and single parts.
        # T99 to T102: the texts followed step by step from each state of the pin's files.
        # T103 to T109: the doctor beside recover, a text whose reads are disturbed, and first texts.
        # T110 and T111: an interrupt while a text is worded, and the three commands beside an open migration journal.
        # T112 to T119: the doctor beside an intent, other faults of pin.toml and of a close, and how the texts end.
        _removal_rows(tmp / "removal", rel1, check, dr)

        # An open cutover transaction created AFTER the journal fd was
        # opened still blocks a new pin operation: _blocking_open_journal lists the journal through a
        # FRESH descriptor reopened beneath the held one (a held descriptor's listing can miss entries
        # created since its open). The os.open spy creates the open (INTENT-only) transaction right
        # after the gate opens the journal fd, inside its own open-to-list window. FILESYSTEM-DEPENDENT
        # integration evidence: this native leg discriminates only where a held descriptor's listing is
        # stale (btrfs, not tmpfs); the seam leg after it discriminates on any filesystem.
        hf_root = tmp / "heldfd-gate"
        (hf_root / JOURNAL_REL).mkdir(parents=True)
        hf_rfd = os.open(str(hf_root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        hf_real_open = os.open
        hf_state = {"fired": False}
        hf_jname = JOURNAL_REL.rsplit("/", 1)[-1]

        def hf_spy(path, flags, *a, **k):
            fd = hf_real_open(path, flags, *a, **k)
            if not hf_state["fired"] and path == hf_jname and k.get("dir_fd") is not None:
                hf_state["fired"] = True
                os.mkdir("late-open-txn", dir_fd=fd)
                _journal.publish(fd, hf_root / JOURNAL_REL / "late-open-txn", _journal.F_INTENT,
                                 {"txn": "A", "header": {}, "ops": []})
            return fd

        os.open = hf_spy
        try:
            hf_blocking = _blocking_open_journal(hf_root, hf_rfd)
        finally:
            os.open = hf_real_open
            os.close(hf_rfd)
        check("HELDFD: an open transaction created after the journal fd was opened still blocks "
              "(the gate lists through a fresh descriptor)",
              hf_state["fired"] and hf_blocking is True)
        # The same late open transaction under _journal._StStaleListing: the journal fd is held from the
        # gate's own open and the transaction created right after it; the seam serves the stale view
        # through the held fd and any dup of it, and the current view only through a "." descriptor
        # opened relative to it, so on ANY filesystem the gate must list through a fresh descriptor.
        hs_root = tmp / "heldfd-gate-seam"
        (hs_root / JOURNAL_REL).mkdir(parents=True)
        hs_rfd = os.open(str(hs_root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        hs_seam = _journal._StStaleListing()

        def hs_txn(fd):
            os.mkdir("late-open-txn", dir_fd=fd)
            _journal.publish(fd, hs_root / JOURNAL_REL / "late-open-txn", _journal.F_INTENT,
                             {"txn": "A", "header": {}, "ops": []})

        hs_seam.hold_on_open(lambda path, kwargs: path == hf_jname and kwargs.get("dir_fd") is not None,
                             hs_txn)
        try:
            with hs_seam:
                hs_blocking = _blocking_open_journal(hs_root, hs_rfd)
        finally:
            os.close(hs_rfd)
        check("HELDFD-SEAM: under the stale-listing seam, an open transaction created after the journal fd "
              "was opened still blocks (the gate lists through a fresh descriptor)",
              hs_seam.views and "stale" not in hs_seam.views
              and hs_blocking is True)

        # #378: the representative _close_fd_yielding site, each vector green and red under its flip.
        close_failures, close_runs = _journal._st_close_check(vars(_journal), _close_vectors(tmp / "close"))
        failures.extend(close_failures)
        checked += close_runs
        # #378 P1: do_recover's early closes, each green, and red by REUSE alone under the pre-fix code.
        recover_vectors, reverted, prints = _recover_close_vectors(tmp / "recover-close", onop, onpay, rel1)
        close_failures, close_runs = _journal._st_close_check(vars(_journal), recover_vectors)
        failures.extend(close_failures)
        checked += close_runs
        for kind, call in reverted:
            red = _journal._st_close_run(call, False, None, False)
            check("do_recover ({}) under the pre-fix close: expected red by REUSE alone, got {}".format(
                kind, red or "green"), [p.split(":")[0] for p in red] == ["REUSE"])
        check("do_recover: a print raising after a successful close fails closed and leaves the number's "
              "reuser open", prints[0]() == (EXIT_MALFORMED, True))
        check("do_recover under the pre-fix close: a print raising after a successful close closes the "
              "number's reuser", prints[1]() == (EXIT_MALFORMED, False))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print("PIN SELF-TEST: FAIL ({} of {} checks failed)".format(len(failures), checked))
        for f in failures:
            print("  FAILED: {}".format(f))
        return EXIT_FINDING
    print("PIN SELF-TEST: PASS ({} adversarial checks over the Path-B flow invariants)".format(checked))
    return EXIT_OK

class _RootFd:
    """A tiny context manager for an O_NOFOLLOW root fd in the self-test."""

    def __init__(self, root):
        self.root = root

    def __enter__(self):
        self.fd = _open_root_fd(self.root)
        return self.fd

    def __exit__(self, *exc):
        os.close(self.fd)


def _raise_no_primitive():
    raise _journal.JournalError("race-free containment primitive absent (self-test forced)")


if __name__ == "__main__":
    sys.exit(main())
