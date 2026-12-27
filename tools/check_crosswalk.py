#!/usr/bin/env python3
"""Crosswalk gate (VER-CORE 8.2, 8.4, 8.5, 8.6, 9.1). Offline, stdlib only, fail-closed.

HONESTY LABEL (disclosed on every surface): the 8.5 semantic verdict and the 8.2 completeness verdict
are HUMAN-JUDGMENT. This gate proves the verdict fields are PRESENT, well-formed, carry the fixed token,
and name a reviewer distinct from the author with a distinct declared family; it CANNOT prove that a real
cross-family review occurred. The upgrade to authenticated result records is deferred to the adopter-
experience report envelope (spec lines 1199 to 1202). The archive/quote chain (leg 2, 3, 6) is the anti-
self-certification property: a quote must be a verbatim substring of the successor clause's DECLARED
canonical-text, whose predecessor mirror is span-consistent with the immutable archived bytes.

CLASS-C RESIDUALS (disclosed, deferred to Step 7 / pin.py, post-1.0.0, out of this slice):
  D5: the successor inventory is checked for clause-id uniqueness and per-row self-consistency (a declared
      span is 1-based with start <= end; a declared source-digest is 64-hex), and the quote is proven a
      verbatim substring of the row's DECLARED canonical-text. It is NOT resolved in the PINNED RELEASE, nor
      is the row's span-and-digest validated against that release's sources, so an adopter altering both a
      successor's canonical-text and its quote consistently is caught only by the pinned-release binding.
  D6: the gate validates STRUCTURAL completeness of the migration/archive state (a crosswalk requires its
      archive and the reviewed inventory to be present) but does NOT parse pin.toml for the migration MODE.

Exit convention: 0 clean, OR NOT APPLICABLE only when .aiqt/migration/, .aiqt/archive/, AND a migration-
mode pin are ALL structurally absent (a repo that never adopted); 1 a real finding; 2 malformed input, a
read error, or PARTIAL migration state (partial state is malformed, never dormant).

  check_crosswalk.py [--root DIR]   run the legs against an install (NA when not adopted)
  check_crosswalk.py --self-test    synthetic-tree honesty invariants
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_crosswalk.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import hashlib
import os
import re
import stat
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # not a version problem: every Python 3.14 ships tomllib
    import os
    try:
        sys.stderr.write(
            "error: check_crosswalk.py cannot import tomllib, part of the Python standard library; "
            "this installation is incomplete. Nothing was run (cannot evaluate).\n")
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "opf" / "tools"))  # _journal relocated to opf/tools (OPF-SELF-CONTAIN)
from _gen_common import repo_root  # noqa: E402
import _journal  # noqa: E402
# the SAME 9.1 component computation the engine binds cutovers to, and the SAME validated terminal
# classification the engine uses, so the gate never selects an invalid or non-cutover terminal.
from migrate import components, _validated_completed_cutover  # noqa: E402

MIGRATION_REL = ".aiqt/migration"
ARCHIVE_REL = ".aiqt/archive"
PIN_REL = ".aiqt/pin.toml"
CROSSWALK_REL = ".aiqt/migration/crosswalk.toml"
INVENTORY_REL = ".aiqt/migration/successor-inventory.toml"
JOURNAL_REL = ".aiqt/migration/journal"
# H1: EVERY hex-shape or id-shape gate matches with fullmatch, not match: `$` matches before a final LF,
# so a `<value>\n` (a real newline from a TOML `\n` escape) or an embedded-newline value would slip past
# match() yet is a malformed lexical shape; fullmatch requires the WHOLE string to be the exact shape.
PRED_ID_RE = re.compile(r"^pre-([0-9a-f]{12})\.([1-9][0-9]*)$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_VERDICT_SEMANTIC = "equal-or-stronger"
_VERDICT_COMPLETE = "complete"


class GateError(Exception):
    """A fail-closed condition (malformed input, unreadable state, partial adoption): exit 2."""


def _load_toml(path):
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh)
    except FileNotFoundError:
        raise GateError("required input {} is absent".format(path))
    # RecursionError too: tomllib raises it (a RuntimeError, not a ValueError) on a deeply nested
    # array or inline table, so a ValueError-only handler would miss it.
    except (OSError, ValueError, RecursionError, MemoryError, tomllib.TOMLDecodeError) as exc:
        raise GateError("cannot read {} ({})".format(path, exc))


def _validate_row_container(doc, where, keys):
    """Every array-of-tables the legs iterate MUST be a list of tables. A non-list value,
    or a non-dict row inside it, is a GateError (exit 2), never an uncaught AttributeError when a leg calls
    row.get(...) on a bare string or int."""
    for key in keys:
        val = doc.get(key)
        if val is None:
            continue
        if not isinstance(val, list):
            raise GateError("{}: [[{}]] must be an array of tables".format(where, key))
        for i, row in enumerate(val):
            if not isinstance(row, dict):
                raise GateError("{}: [[{}]] row {} is not a table".format(where, key, i))


# --- legs (each returns a list of finding strings; a GateError is exit 2) ------------------------------

def check_archive(cw, root):
    """8.2 archive-row schema, immutability, and predecessor-id type floor (C5). Per
    [[archive-file]] row: archive-sha256 is a 64-hex LOWERCASE digest resolving to <archive>/<sha>/payload
    whose recomputed digest equals it (immutability); the 8.2 REQUIRED fields legacy-path and owner are
    present and well-formed (8.2 spec: path, raw hash, predecessor-clause-ids, owner); a recorded size, when
    present, equals the archived payload length; and predecessor-clause-ids is a LIST of nonempty strings
    (a non-list or non-string element is a GateError exit 2, so a bare string can never satisfy membership
    as a substring) with NO duplicates, whose SET equals the exact set of [[predecessor]] ids declaring
    this archive hash (a phantom or missing id is a finding). An unreadable payload is fail-closed."""
    findings = []
    declared_by_hash = {}                                 # archive-sha256 -> set of [[predecessor]] ids (C5)
    for prow in cw.get("predecessor", []):
        psha, pid = prow.get("archive-sha256"), prow.get("clause-id")
        if isinstance(psha, str) and isinstance(pid, str):
            declared_by_hash.setdefault(psha, set()).add(pid)
    for row in cw.get("archive-file", []):
        sha = row.get("archive-sha256")
        if not (isinstance(sha, str) and HEX64_RE.fullmatch(sha)):
            findings.append("an archive-file row has no 64-hex lowercase archive-sha256")
            continue
        lp = row.get("legacy-path")
        if not (isinstance(lp, str) and lp.strip()):
            findings.append("archive-file {}: legacy-path is absent or not a non-empty string (8.2)"
                            .format(sha))
        owner = row.get("owner")
        if not ((isinstance(owner, str) and owner.strip())
                or (isinstance(owner, int) and not isinstance(owner, bool) and owner >= 0)):
            findings.append("archive-file {}: owner is absent or not a non-empty string or non-negative "
                            "uid (8.2)".format(sha))
        # C5 TYPE FLOOR: predecessor-clause-ids MUST be a list of nonempty strings (else exit 2), so no
        # bare string can satisfy the bidirectional membership check as a substring.
        pcids = row.get("predecessor-clause-ids")
        if not isinstance(pcids, list) or not all(isinstance(x, str) and x for x in pcids):
            raise GateError("archive-file {}: predecessor-clause-ids must be a list of nonempty strings "
                            "(C5 type floor; a bare string would satisfy membership as a substring)"
                            .format(sha))
        if len(pcids) != len(set(pcids)):
            findings.append("archive-file {}: predecessor-clause-ids has duplicate ids (C5)".format(sha))
        if set(pcids) != declared_by_hash.get(sha, set()):
            findings.append("archive-file {}: predecessor-clause-ids {} does not equal the exact set of "
                            "[[predecessor]] ids declaring this hash {} (phantom or missing id, C5)"
                            .format(sha, sorted(set(pcids)), sorted(declared_by_hash.get(sha, set()))))
        data = _read_archive_payload(root, sha)           # G8: no-follow read (a symlinked payload/ancestor is refused)
        if hashlib.sha256(data).hexdigest() != sha:
            findings.append("{}/{}/payload: archived bytes do not match their recorded hash"
                            .format(root / ARCHIVE_REL, sha))
        size = row.get("size")
        if size is not None and (isinstance(size, bool) or not isinstance(size, int)
                                 or size != len(data)):
            findings.append("archive-file {}: recorded size {!r} does not equal the archived payload "
                            "length {} (8.2)".format(sha, size, len(data)))
    return findings


def _read_all_fd(fd):
    chunks = []
    while True:
        block = os.read(fd, 1 << 20)
        if not block:
            break
        chunks.append(block)
    return b"".join(chunks)


def _open_archive_dir(root):
    """G8: open <root>/.aiqt/archive by opening the install root once and walking each ancestor component
    (.aiqt, archive) beneath it through an O_DIRECTORY|O_NOFOLLOW handle, so no symlinked ANCESTOR can
    redirect the archive read outside the tree. Returns the archive dir fd (caller closes). GateError
    (fail-closed) on a symlinked ancestor, a non-directory, or an I/O error."""
    try:
        fd = os.open(str(root), os.O_RDONLY | os.O_DIRECTORY)
    except OSError as exc:
        raise GateError("cannot open install root {} ({}); fail-closed".format(root, exc))
    try:
        for comp in ARCHIVE_REL.split("/"):
            nxt = os.open(comp, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            prev, fd = fd, nxt                              # held first: a raising close cannot strand nxt
            _journal._close_fd_propagating(prev)
    except OSError as exc:
        _journal._close_fd_yielding(fd)
        raise GateError("cannot open archive path component under {} through a no-follow handle ({}); a "
                        "symlinked ancestor is refused (8.2)".format(root, exc))
    return fd


def _read_archive_payload(root, sha):
    """G8 (8.2): read <root>/.aiqt/archive/<sha>/payload by opening the install root once and walking every
    component (.aiqt, archive, <sha>, payload) beneath it through NO-FOLLOW handles, so neither a symlinked
    ANCESTOR (.aiqt or archive) nor a symlinked <sha> entry or payload (which target-following
    exists()/read_bytes() would silently traverse to mutable external bytes) can redirect the read outside
    the tree. Each directory is opened O_DIRECTORY|O_NOFOLLOW and the payload O_NOFOLLOW, and the opened fd
    is fstat'd to require a REGULAR file before its bytes are hashed (the predecessor is PERMANENTLY retained
    in the archive as immutable bytes, never a redirectable link). GateError (fail-closed) on any symlink, a
    non-regular payload, or an I/O error."""
    archfd = _open_archive_dir(root)
    try:
        try:
            shafd = os.open(sha, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=archfd)
        except OSError as exc:
            raise GateError("cannot open archive entry {}/{} through a no-follow handle ({}); a symlinked "
                            "archive entry is refused (8.2)".format(root / ARCHIVE_REL, sha, exc))
        try:
            try:
                pfd = os.open("payload", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=shafd)
            except OSError as exc:
                raise GateError("cannot open archived payload for {} through a no-follow handle ({}); a "
                                "symlinked payload is refused (8.2)".format(sha, exc))
            try:
                if not stat.S_ISREG(os.fstat(pfd).st_mode):
                    raise GateError("archived payload for {} is not a regular file (8.2)".format(sha))
                return _read_all_fd(pfd)
            finally:
                _journal._close_fd_yielding(pfd)
        finally:
            _journal._close_fd_yielding(shafd)
    finally:
        _journal._close_fd_yielding(archfd)


def _archived_text(root, sha):
    try:
        return _read_archive_payload(root, sha).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GateError("cannot decode archived payload for {} ({})".format(sha, exc))


def check_predecessors(cw, root):
    """8.2/8.3/7.2 (C5): predecessor ids well-formed in the pre-<archive-hash-prefix>.<ordinal> namespace,
    prefix consistent with the row's archive hash, and unique; EVERY predecessor MUST carry a 64-hex
    LOWERCASE sha256 (a finding when absent or malformed, NEVER a silent skip that lets an empty hash
    bypass the span gate); source-digest equals the archive hash; the hash resolves BIDIRECTIONALLY to a
    declared [[archive-file]] row (its sha is declared AND that row lists this predecessor); the archived
    payload's digest is RECOMPUTED and must equal the declared sha (archive identity, never row-to-row
    equality); and the SPAN-AND-DIGEST TIE runs whenever the recomputed digest matches (a digest mismatch
    is itself a finding and short-circuits the span check, since a span against the wrong bytes is moot),
    never bypassed by an empty or malformed hash (7.2: the source span is a TIGHT whole-line window
    [start-line, end-line], and the canonical text is byte-exactly THAT window of the immutable archived
    bytes, never a mere substring)."""
    findings, seen = [], set()
    archive_index = {}                                    # archive-sha256 -> [[archive-file]] rows (C5)
    for arow in cw.get("archive-file", []):
        ash = arow.get("archive-sha256")
        if isinstance(ash, str):
            archive_index.setdefault(ash, []).append(arow)
    for row in cw.get("predecessor", []):
        pid = row.get("clause-id", "")
        # fold: type-check the id BEFORE the regex and before the hashable `seen` membership test, so a
        # non-string clause-id (e.g. a TOML int or array) fails CLOSED (GateError, exit 2) rather than
        # raising an uncaught TypeError inside PRED_ID_RE.fullmatch or `pid in seen`.
        if not isinstance(pid, str):
            raise GateError("predecessor row clause-id must be a string, got {}".format(type(pid).__name__))
        sha = row.get("archive-sha256", "")
        # fullmatch, not match: `$` matches before a trailing LF, so a `pre-<hex>.<ordinal>\n` id would slip
        # past match() yet is malformed; fullmatch requires the WHOLE string to be the exact 8.3 shape.
        m = PRED_ID_RE.fullmatch(pid)
        if not m:
            findings.append("predecessor id {!r} is not in the 8.3 pre-<prefix>.<ordinal> namespace"
                            .format(pid))
        if pid in seen:
            findings.append("duplicate predecessor id {!r}".format(pid))
        seen.add(pid)
        # C5: a 64-hex lowercase archive-sha256 is REQUIRED; an absent/malformed hash is a finding and the
        # remaining hash-keyed checks cannot run (never a silent bypass of the span gate by "" == "").
        if not isinstance(sha, str) or not HEX64_RE.fullmatch(sha):
            findings.append("predecessor {!r}: archive-sha256 must be a 64-hex lowercase sha256 (absent or "
                            "malformed; the span gate is never bypassed by an empty hash)".format(pid))
            continue
        if m and m.group(1) != sha[:12]:
            findings.append("predecessor id {!r} hash-prefix disagrees with its archive-sha256".format(pid))
        if row.get("source-digest") != sha:
            findings.append("predecessor {!r}: source-digest must equal the archive-sha256 (8.2)".format(pid))
        # C5: resolve the hash bidirectionally to a declared [[archive-file]] row.
        arows = archive_index.get(sha, [])
        if not arows:
            findings.append("predecessor {!r}: archive-sha256 resolves to no declared [[archive-file]] row"
                            .format(pid))
        elif not any(pid in (a.get("predecessor-clause-ids") or []) for a in arows):
            findings.append("predecessor {!r}: its [[archive-file]] row does not list it in "
                            "predecessor-clause-ids (bidirectional resolution)".format(pid))
        # C5: RECOMPUTE the resolved payload's digest (archive identity), never trust row-to-row equality.
        data = _read_archive_payload(root, sha)           # G8: no-follow read (a symlinked payload/ancestor is refused)
        if hashlib.sha256(data).hexdigest() != sha:
            findings.append("predecessor {!r}: recomputed archived payload digest does not equal its "
                            "archive-sha256 (archive identity)".format(pid))
            continue                                       # wrong bytes: a span check against them is moot
        text = row.get("canonical-text", "")
        if not text:
            findings.append("predecessor {!r}: empty canonical-text".format(pid))
        else:                                              # C5: ALWAYS run the span check (never behind elif sha)
            findings += _check_predecessor_span(pid, row, root, sha, text)
    return findings


def _whole_line_window(text, start, end):
    """The byte-exact whole-line window [start, end] (1-based inclusive) of text, or None when the range
    exceeds the file's actual content lines. Lines are split on LF (3.2 byte-literal, no normalization);
    the window runs from the start of start-line through the end of end-line, WITHOUT a trailing LF, so it
    is the canonical text the 7.2 tight window records. A terminating LF yields a trailing empty element
    that is NOT a real content line; end-line must never address that PHANTOM element beyond the file's
    actual content lines (claude N2), so a single trailing empty element is dropped from the addressable
    range."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    if start < 1 or end > len(lines):
        return None
    return "\n".join(lines[start - 1:end])


def _substring_offsets(window, text):
    """Every start offset (including overlapping) at which text occurs as a contiguous byte-exact substring
    of window. Overlapping matches are counted (find at i+1), so an ambiguous window is caught, never
    silently reduced to a single hit."""
    offsets, i = [], window.find(text)
    while i != -1:
        offsets.append(i)
        i = window.find(text, i + 1)
    return offsets


def _check_predecessor_span(pid, row, root, sha, text):
    """The 7.2 tight whole-line window (spec 7.2, which supersedes the earlier 'byte-identical to the
    span's content' wording): start-line and end-line are 1-based integers with start-line <= end-line, and
    the canonical-text occurs EXACTLY ONCE as a contiguous byte-exact SUBSTRING within the
    [start-line, end-line] whole-line window of the archived bytes, BEGINNING on start-line and ENDING on
    end-line (a tight window). Zero or more than one occurrence is a FAIL and the gate never picks the first
    occurrence. This is the 8.2 span-and-digest tie against the immutable archived bytes; a canonical-text
    that merely shares its first/last line with markdown (a common heading/list prefix) is a valid substring
    of the window, not a rejection. A malformed, missing, or out-of-range span is a finding (fail-closed
    toward FAIL); an unreadable archived payload fails closed (GateError, via _archived_text)."""
    start = row.get("start-line")
    end = row.get("end-line")
    if (not isinstance(start, int) or not isinstance(end, int)
            or isinstance(start, bool) or isinstance(end, bool)):
        return ["predecessor {!r}: start-line and end-line must be integers (7.2 source span)".format(pid)]
    if start < 1 or end < start:
        return ["predecessor {!r}: source span [{}, {}] is not a valid 1-based whole-line window "
                "(start-line >= 1 and start-line <= end-line)".format(pid, start, end)]
    window = _whole_line_window(_archived_text(root, sha), start, end)
    if window is None:
        return ["predecessor {!r}: source span [{}, {}] exceeds the archived file's line count"
                .format(pid, start, end)]
    offsets = _substring_offsets(window, text)
    if len(offsets) == 0:
        return ["predecessor {!r}: canonical-text is not a byte-exact substring of the archived lines "
                "[{}, {}] (span-and-digest disagreement, 8.2/7.2)".format(pid, start, end)]
    if len(offsets) > 1:
        return ["predecessor {!r}: canonical-text occurs {} times in the window [{}, {}]; 7.2 requires "
                "EXACTLY ONE occurrence (the gate never picks the first)".format(pid, len(offsets), start, end)]
    s = offsets[0]
    # BEGINS on start-line (no newline precedes the match in the window) and ENDS on end-line (no newline
    # follows the match), so the declared window is TIGHT rather than loosely enclosing the canonical text.
    if "\n" in window[:s] or "\n" in window[s + len(text):]:
        return ["predecessor {!r}: canonical-text does not begin on start-line {} and end on end-line {} "
                "(the declared window is not tight, 7.2)".format(pid, start, end)]
    return []


def check_completeness(cw):
    """8.2 completeness attestation (HUMAN-JUDGMENT), 8.5 identity model: the fixed verdict token, and the
    identity fields PRESENT before the distinctness checks so an OMITTED enumerator or enumerator-family
    cannot pass the anti-self-certification floor vacuously (reconciliation 6). Presence: enumerator,
    enumerator-family, reviewer, reviewer-family; THEN reviewer name-distinct from the enumerator and
    reviewer-family distinct from the enumerator-family."""
    er = cw.get("enumeration-review")
    if not isinstance(er, dict):
        return ["no [enumeration-review] completeness attestation (8.2)"]
    findings = []
    if er.get("verdict") != _VERDICT_COMPLETE:
        findings.append("completeness verdict missing or not the fixed token {!r}".format(_VERDICT_COMPLETE))
    # C6: each identity field must be a NON-EMPTY, NON-WHITESPACE string (a whitespace-only or non-string
    # value never passes vacuously); distinctness compares the STRIPPED canonical values.
    vals = {}
    for field in ("enumerator", "enumerator-family", "reviewer", "reviewer-family"):
        v = er.get(field)
        if not (isinstance(v, str) and v.strip()):
            findings.append("completeness review: {} is absent or not a non-empty string (identity floor, "
                            "8.2/8.5)".format(field))
        else:
            vals[field] = v.strip()
    if "enumerator" in vals and "reviewer" in vals and vals["reviewer"] == vals["enumerator"]:
        findings.append("completeness reviewer is identical to the enumerator")
    if ("enumerator-family" in vals and "reviewer-family" in vals
            and vals["reviewer-family"] == vals["enumerator-family"]):
        findings.append("completeness reviewer family is identical to the enumerator family")
    return findings


def check_zero_unmapped(cw):
    """8.4/8.2: computed as set(predecessor ids) - set(mapping predecessor ids), NEVER trusted from an
    asserted unmatched list."""
    pred = {r.get("clause-id") for r in cw.get("predecessor", [])}
    mapped = {m.get("predecessor-clause-id") for m in cw.get("mapping", [])}
    missing = sorted(x for x in (pred - mapped) if x)
    return ["predecessor {!r} has no mapping (zero-unmapped violation, 8.4)".format(p) for p in missing]


def check_mapping_referential_integrity(cw):
    """Bidirectional referential integrity (reconciliation 6): check_zero_unmapped covers the
    predecessor->mapping direction; this covers mapping->predecessor. Every mapping row's
    predecessor-clause-id MUST resolve to a declared [[predecessor]] row; a mapping citing a nonexistent
    predecessor is a finding."""
    pred_ids = {r.get("clause-id") for r in cw.get("predecessor", [])}
    findings = []
    for row in cw.get("mapping", []):
        pid = row.get("predecessor-clause-id")
        if pid not in pred_ids:
            findings.append("mapping cites predecessor {!r} which resolves to no predecessor row "
                            "(referential integrity)".format(pid))
    return findings


def check_quote(row, inventory):
    """8.4: the successor id resolves in the pinned inventory and the successor-quote is a non-empty
    verbatim contiguous substring of THAT clause's canonical text. A Coverage phrase is never a quote."""
    sid = row.get("successor-clause-id")
    clause = inventory.get(sid)
    if clause is None:
        return "successor id {!r} does not resolve in the pinned inventory".format(sid)
    q = row.get("successor-quote", "")
    ct = clause.get("canonical-text", "")
    # a non-string successor-quote (or a non-string successor canonical-text) would raise an uncaught
    # TypeError at the substring membership below; a controlled GateError (exit 2) fails closed instead.
    if not isinstance(q, str) or not isinstance(ct, str):
        raise GateError("mapping {!r}: successor-quote and the successor canonical-text must be strings "
                        "(a non-string scalar would raise TypeError at substring membership)".format(sid))
    if not q or q not in ct:
        return "successor-quote for {!r} is not a verbatim contiguous substring of the canonical text" \
            .format(sid)
    return None


def check_verdict(row):
    """8.5/8.6 mechanical floor: the fixed token, and the identity fields PRESENT before the distinctness
    checks so an OMITTED author or author-family cannot pass the anti-self-certification floor vacuously
    (reconciliation 6: an absent author made reviewer!=author trivially true). Presence: author,
    author-family, reviewer, reviewer-family (the identity floor 8.5/8.6 requires); THEN reviewer
    name-distinct from the author and reviewer-family distinct from the author-family. rationale and
    reviewed-utc are schema fields the spec does not gate for presence, so they are not required here."""
    problems = []
    if row.get("semantic-verdict") != _VERDICT_SEMANTIC:
        problems.append("verdict token missing or not {!r}".format(_VERDICT_SEMANTIC))
    # C6: each identity field must be a NON-EMPTY, NON-WHITESPACE string (a whitespace-only value like
    # " " or a truthy non-string never passes vacuously); distinctness compares STRIPPED canonical values.
    vals = {}
    for field in ("author", "author-family", "reviewer", "reviewer-family"):
        v = row.get(field)
        if not (isinstance(v, str) and v.strip()):
            problems.append("{} is absent or not a non-empty string (identity floor, 8.5)".format(field))
        else:
            vals[field] = v.strip()
    if "author" in vals and "reviewer" in vals and vals["reviewer"] == vals["author"]:
        problems.append("reviewer is identical to the author")
    if ("author-family" in vals and "reviewer-family" in vals
            and vals["reviewer-family"] == vals["author-family"]):
        problems.append("reviewer family is identical to the author family")
    return problems


def check_inventory(inv_rows):
    """D5 (spec 1193/1196), the CHEAP part fixed within this slice: the successor inventory's clause-ids
    are UNIQUE (a duplicate is a finding, never silently deduped to last-wins), and each row is
    SELF-CONSISTENT: a non-empty clause-id and canonical-text; and, WHERE PRESENT, a valid 7.2 source span
    (start-line and end-line 1-based integers with start-line <= end-line) and a 64-hex lowercase
    source-digest.

    DISCLOSED RESIDUAL (disclose-guard-residuals, class-c): this gate proves the successor-quote is a
    verbatim substring of the row's DECLARED canonical-text and that the row is internally well-formed; it
    does NOT resolve the successor clause in the PINNED RELEASE, nor validate the row's span-and-digest
    against that release's sources. Binding the inventory to a pinned release identity is Step-7 (pin.py)
    territory, OUT of this slice, so an adopter who alters both a successor's canonical-text and the
    quote consistently is caught only by that pinned-release binding, a tracked post-1.0.0 hardening."""
    findings, seen = [], set()
    for i, row in enumerate(inv_rows):
        cid = row.get("clause-id")
        if not (isinstance(cid, str) and cid.strip()):
            findings.append("successor inventory row {}: clause-id is absent or not a non-empty string"
                            .format(i))
        else:
            if cid in seen:
                findings.append("successor inventory has a duplicate clause-id {!r} (uniqueness, 7.2)"
                                .format(cid))
            seen.add(cid)
        ct = row.get("canonical-text")
        if not (isinstance(ct, str) and ct):
            findings.append("successor inventory {!r}: canonical-text is absent or not a non-empty string"
                            .format(cid))
        # 7.2 span/digest self-consistency WHERE PRESENT (their TRUTH against the pinned release sources is
        # deferred to Step 7; see the disclosed residual above).
        start, end = row.get("start-line"), row.get("end-line")
        if start is not None or end is not None:
            if (not isinstance(start, int) or isinstance(start, bool)
                    or not isinstance(end, int) or isinstance(end, bool) or start < 1 or end < start):
                findings.append("successor inventory {!r}: a declared source span must be 1-based integers "
                                "with start-line <= end-line (7.2 self-consistency)".format(cid))
        sd = row.get("source-digest")
        if sd is not None and not (isinstance(sd, str) and HEX64_RE.fullmatch(sd)):
            findings.append("successor inventory {!r}: source-digest, when present, must be a 64-hex "
                            "lowercase sha256 (7.2 self-consistency)".format(cid))
    return findings


def check_mappings(cw, inventory):
    """8.4/8.5/8.6: per mapping row, the quote chain and the verdict floor. Folds and splits are covered
    because EACH successor carries its own full row (8.6 lines 1223 to 1226)."""
    findings = []
    for row in cw.get("mapping", []):
        pid = row.get("predecessor-clause-id")
        q = check_quote(row, inventory)
        if q:
            findings.append("mapping {}: {}".format(pid, q))
        for p in check_verdict(row):
            findings.append("mapping {}: {}".format(pid, p))
    return findings


def pointer_warnings(cw):
    """8.6 lines 1220 to 1222: a pointer that is absent, present, or DISAGREEING changes NO verdict.
    Disagreement is an author-facing WARNING on stderr; the mapping row governs. Returns warning
    strings (never findings)."""
    warnings = []
    mapped = {}
    for m in cw.get("mapping", []):
        mapped.setdefault(m.get("predecessor-clause-id"), set()).add(m.get("successor-clause-id"))
    for h in cw.get("pointer-hint", []):
        pid = h.get("predecessor-clause-id")
        # fold: type-check the id list BEFORE set(), so a non-list expected-successor-ids (a non-iterable
        # like an int, or a bare string that set() would explode into characters) fails CLOSED (GateError,
        # exit 2) rather than raising an uncaught TypeError or silently mis-comparing.
        raw_expected = h.get("expected-successor-ids", [])
        if not isinstance(raw_expected, list):
            raise GateError("pointer-hint expected-successor-ids must be an array, got {}"
                            .format(type(raw_expected).__name__))
        expected = set(raw_expected)
        if expected and expected != mapped.get(pid, set()):
            warnings.append("pointer for {!r} disagrees with the reviewed mapping (hint only, no verdict "
                            "change)".format(pid))
    return warnings


def _lstat_beneath_root(root, rel):
    """lstat the entry at rel beneath a handle opened on the root, following no link: its stat result, or
    None when that entry or a directory above it is not there. A look that fails raises JournalError or
    OSError, and the caller says what could not be looked at."""
    root_fd = os.open(str(root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        return _journal._lstat_contained(root_fd, rel)
    finally:
        _journal._close_fd_yielding(root_fd)


def _not_a_directory_words(st):
    """What to call an entry that is no directory, for the refusals of the journal leg."""
    return ("a symbolic link (not followed)" if stat.S_ISLNK(st.st_mode)
            else "a regular file" if stat.S_ISREG(st.st_mode)
            else "an entry that is not a directory")


def _journal_names(jr_fd, where):
    """The names of the entries in the journal open at jr_fd, sorted, listed through that handle. A listing
    that fails is a GateError (exit 2)."""
    try:
        return sorted(_journal._listdir_fresh(jr_fd, "the journal directory"))
    except _journal.JournalError as exc:
        raise GateError("cannot list {} ({}), so completed cutovers were not checked; make sure that you can "
                        "read and enter the journal directory, and run this gate again".format(where, exc))


def _moved_words(name, where, what):
    """The refusal of an entry that did not stay as it was while this gate looked at it."""
    return ("the entry {!r} in {} was listed and {}, so completed cutovers were not checked; make sure that "
            "nothing is changing the journal, and run this gate again".format(name, where, what))


def _leads_to_directory(jr_fd, name):
    """True when the link name in the journal open at jr_fd leads to a directory. This look follows the link;
    nothing behind it is opened. A link whose target cannot be looked at reads as False."""
    try:
        return stat.S_ISDIR(os.stat(name, dir_fd=jr_fd).st_mode)
    except OSError:
        return False


def _look_at_entry(jr_fd, name, where):
    """lstat one entry of the journal open at jr_fd: its stat result when it is a directory, or None when it
    is to be skipped. Skipped is an entry named lock or lock.break that is gone again or is no directory,
    except a link that is seen to lead to a directory. A look that fails, any other entry that is gone again
    and any other entry that is not a directory are each a GateError (exit 2)."""
    lock_name = name in ("lock", "lock.break")
    try:
        st = _journal._lstat_at(jr_fd, name)
    except _journal.JournalError as exc:
        raise GateError("cannot look at the entry {!r} in {} ({}), so completed cutovers were not "
                        "checked; make sure that you can read and enter the journal directory, and run "
                        "this gate again".format(name, where, exc))
    if st is None:
        if lock_name:
            return None
        raise GateError(_moved_words(name, where, "is gone again"))
    if stat.S_ISDIR(st.st_mode):
        return st
    if not lock_name:
        raise GateError("the entry {!r} in {} is {} where only transaction directories, lock and "
                        "lock.break belong, so completed cutovers were not checked; put the real "
                        "transaction directory back, or move the entry out of the journal if it never "
                        "was one, and run this gate again"
                        .format(name, where, _not_a_directory_words(st)))
    if stat.S_ISLNK(st.st_mode) and _leads_to_directory(jr_fd, name):
        raise GateError("the entry {!r} in {} is a symbolic link to a directory (not followed), which a "
                        "cutover never makes, so completed cutovers were not checked; put the real directory "
                        "back, or move the link out of the journal if it never was one, and run this gate "
                        "again".format(name, where))
    return None


def _read_transaction(jr_fd, name, where, judge):
    """Look at the entry name of the journal open at jr_fd, open it if it is a directory, and read it through
    that one handle (_read_held_transaction), which is closed on every way out. The INTENT object of a
    completed cutover goes to judge(name, intent), which returns a list of findings. Returns (True, those
    findings) for a completed cutover, else (False, []). A directory that is gone when it is opened, one that
    cannot be opened, and one without a finding that no longer stands at its name (_check_still_there) are
    each a GateError (exit 2)."""
    seen = _look_at_entry(jr_fd, name, where)
    if seen is None:
        return False, []
    try:
        txn_fd = _journal._open_txn_beneath(jr_fd, name)
    except FileNotFoundError:
        raise GateError(_moved_words(name, where, "is gone again"))
    except OSError as exc:
        raise GateError(_unread_words(name, where, exc))
    try:
        intent = _read_held_transaction(jr_fd, txn_fd, name, where, seen)
        findings = [] if intent is None else judge(name, intent)
        if not findings:
            _check_still_there(jr_fd, txn_fd, name, where)
        return intent is not None, findings
    finally:
        _journal._close_fd_yielding(txn_fd)


def _check_still_there(jr_fd, txn_fd, name, where):
    """A GateError (exit 2) unless the directory open at txn_fd still stands at name in the journal open at
    jr_fd. If it does not, what stands there now was not read. A cutover that goes on or is taken back
    changes what is in its directory and never which directory stands at the name."""
    try:
        held = os.fstat(txn_fd)
        still = _journal._lstat_at(jr_fd, name)
    except (_journal.JournalError, OSError) as exc:
        raise GateError(_unread_words(name, where, exc))
    if still is None:
        raise GateError(_moved_words(name, where, "is gone again"))
    if (still.st_dev, still.st_ino) != (held.st_dev, held.st_ino):
        raise GateError(_moved_words(name, where, "was replaced"))


def _unread_words(name, where, exc):
    """The refusal of a transaction whose directory or log could not be read."""
    return ("the transaction {!r} in {} could not be read ({}), so completed cutovers were not checked; make "
            "sure that you can read and enter its directory and read its log, a regular file named "
            "frames.log, and run this gate again".format(name, where, exc))


def _look_beside_log(txn_fd, inside, name, where):
    """Look at what the transaction directory open at txn_fd holds beside its log; inside is its listing.
    tools/migrate.py makes only frames.log and the directory preimages there, and only files in preimages.
    Any other directory beside the log is a GateError (exit 2) that names it, since a transaction in it would
    not be read; so is a look that fails. Any other entry beside the log, a directory in preimages, and a
    preimages that cannot be listed each get a note, which changes no exit."""
    others = sorted(set(inside) - {"frames.log", "preimages"})
    try:
        folders = [entry for entry in others if _is_directory(txn_fd, entry)]
    except _journal.JournalError as exc:
        raise GateError(_unread_words(name, where, exc))
    if folders:
        raise GateError("the transaction directory {!r} in {} holds, beside its frames.log, a directory that no "
                        "cutover makes there ({}), so what is in it was not read and completed cutovers were not "
                        "checked; a likely cause is a transaction or a whole journal that was moved or copied "
                        "into this one; move each transaction that the journal lacks up into the journal "
                        "directory itself, move the rest out of the journal, and run this gate again"
                        .format(name, where, ", ".join(repr(entry) for entry in folders)))
    if others:
        print("note: the transaction directory {!r} in {} holds, beside its frames.log, what no cutover makes "
              "there ({}); it was not read, so a log among it was not checked"
              .format(name, where, ", ".join(repr(entry) for entry in others)), file=sys.stderr)
    if "preimages" not in inside:
        return
    try:
        pre_fd = os.open("preimages", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=txn_fd)
        try:
            folders = [entry for entry in sorted(_journal._listdir_fresh(pre_fd, "the preimages directory"))
                       if _is_directory(pre_fd, entry)]
        finally:
            _journal._close_fd_yielding(pre_fd)
    except (_journal.JournalError, OSError) as exc:
        print("note: the entry preimages of the transaction {!r} in {} could not be listed ({}), so it is not "
              "known whether a transaction was moved into it".format(name, where, exc), file=sys.stderr)
        return
    if folders:
        print("note: the preimages directory of the transaction {!r} in {} holds a directory, which no cutover "
              "makes there ({}); it was not read; if it is a transaction, move it up into the journal directory "
              "itself".format(name, where, ", ".join(repr(entry) for entry in folders)), file=sys.stderr)


def _is_directory(dir_fd, name):
    """True when the entry name of the directory open at dir_fd is a real directory; a link is none. A look
    that fails raises JournalError."""
    st = _journal._lstat_at(dir_fd, name)
    return st is not None and stat.S_ISDIR(st.st_mode)


def _read_held_transaction(jr_fd, txn_fd, name, where, seen):
    """Read the transaction directory open at txn_fd; seen is what the look at its name found. Returns the
    INTENT object of a completed cutover (_validated_completed_cutover), else None.

    A directory that is not empty and holds no frames.log is a GateError (exit 2): the record of a
    transaction is missing, or it never was a transaction, or an older tools/migrate.py stopped there before
    its cutover began. For a directory named lock or lock.break that is no fault, and it is skipped. An empty
    directory passes, if it is unchanged since the look and still stands at its name. A directory that was
    replaced before it was opened, a log that is gone when it is read, and a log that cannot be read or is
    corrupt are each a GateError (exit 2). What stands beside a log is looked at by _look_beside_log.

    The log is read once, and that read is judged: a log that is changed afterwards changes nothing here.

    One note is printed for a log that ends without the frame that finishes the transaction, and for one with
    left-over bytes behind its last whole frame. A note changes no exit."""
    try:
        inside = _journal._listdir_fresh(txn_fd, "the transaction directory")
        # Looked at after the listing: the tools/migrate.py of today makes the log before anything else here.
        log = _journal._lstat_at(txn_fd, "frames.log")
        held = os.fstat(txn_fd)
        still = _journal._lstat_at(jr_fd, name)
        # A directory that was emptied, removed or made anew since the look lists as empty, like one that
        # always was, and a new one can get the old inode number. One that no one touched keeps both times of
        # the look and still stands at its name. In one that changed, a cutover may have made its log since.
        untouched = (still is not None and (still.st_dev, still.st_ino) == (held.st_dev, held.st_ino)
                     and (held.st_mtime_ns, held.st_ctime_ns) == (seen.st_mtime_ns, seen.st_ctime_ns))
        if log is None and not inside and not untouched:
            log = _journal._lstat_at(txn_fd, "frames.log")
    except (_journal.JournalError, OSError) as exc:
        raise GateError(_unread_words(name, where, exc))
    if (held.st_dev, held.st_ino) != (seen.st_dev, seen.st_ino):
        raise GateError(_moved_words(name, where, "was replaced"))
    if log is None and not inside:
        if untouched:
            return None
        raise GateError(_moved_words(name, where, "is gone again" if still is None else "was replaced or changed"))
    if log is None:
        if name in ("lock", "lock.break"):
            return None
        raise GateError("the transaction directory {!r} in {} is not empty and holds no frames.log, so the "
                        "record of the transaction is missing and completed cutovers were not checked; likely "
                        "causes are an ignore rule that keeps the log out of a commit, a journal that was "
                        "copied one level too deep, and a log that was renamed or lost; bring the record back "
                        "from where the journal was written; an older version of tools/migrate.py also leaves "
                        "such a directory when it stops before its cutover begins; if this is one, or if it never "
                        "was a transaction, move the directory out of the journal; then run this gate again"
                        .format(name, where))
    _look_beside_log(txn_fd, inside, name, where)
    try:
        frames, torn, _ = _journal.read_frames(jr_fd, name, txn_fd=txn_fd)
        if not frames and not torn:                       # an absent log reads like one of 0 bytes
            log = _journal._lstat_at(txn_fd, "frames.log")
        intent = _validated_completed_cutover(jr_fd, name, frames=frames)
    except (_journal.JournalError, OSError) as exc:
        # The system refused a read, as itself or as the cause of a JournalError; the log is not judged.
        if isinstance(exc, OSError) or isinstance(exc.__context__, OSError):
            raise GateError(_unread_words(name, where, exc))
        raise GateError("corrupt journal transaction {!r} in {} ({}), so completed cutovers were not checked; "
                        "bring its log back whole from where the journal was written, and run this gate again"
                        .format(name, where, exc))
    if log is None:
        raise GateError(_moved_words(name, where, "lost its frames.log"))
    finished = bool(frames) and frames[-1][0] in (_journal.F_COMPLETE, _journal.F_RC)
    if intent is None and not finished:
        why = ("its log ends without the frame that finishes it" if frames
               else "its log holds no whole frame" if torn else "its log is empty")
        if torn:
            why += ", and left-over bytes stand at its end"
        print("note: the transaction {!r} in {} was not checked: {}; a cutover that is still running, was "
              "stopped or was refused before it began leaves such a log, and so does a log that was cut short"
              .format(name, where, why), file=sys.stderr)
    elif finished and torn:
        print("note: the transaction {!r} in {} has left-over bytes behind the last whole frame of its log; "
              "it was read up to that frame, and those bytes were not checked".format(name, where),
              file=sys.stderr)
    return intent


def check_unit_coverage(root, cw):
    """9.1 (C7): each executed (COMPLETE) cutover transaction MUST have covered a WHOLE crosswalk
    component. do_cutover binds a cutover to a real connected component (rejecting an unknown --unit) and
    records the component's mapped predecessor set in the INTENT header; this leg re-derives the canonical
    components from the crosswalk (the SAME components() the engine used) and FAILs a completed cutover
    whose named unit is not a component, or whose recorded component-predecessor set does not equal that
    component's mapped predecessor set (a per-file / partial-component promotion). un-adopt reversals are
    exempt (they reverse a prior cutover, not a component).

    DISCLOSED RESIDUAL (disclose-guard-residuals): the binding is at CLAUSE-ID granularity. The gate ties
    the transaction's DECLARED whole-component membership to the crosswalk's components; the data model
    carries no map from individual file OPS to clause-ids, so the gate does not cross-check each file op
    against a clause-id. An engine-produced transaction always records the full component (do_cutover
    derives it from components(), never a subset), so this catches an unknown unit and a tampered or
    hand-written partial-component header; a forged header claiming a whole component it did not touch is
    outside this clause-level binding, exactly as the journal's accident-recovery model is.

    THE JOURNAL PATH: before anything in the journal is read, its path is looked at beneath an open handle
    on the root, without following a link. No entry there is taken as no journal, and this leg reports
    nothing. A real directory is read. Any other entry (a regular file, or a symlink, wherever it leads), a
    symlinked directory above it, and a look that fails are each a GateError (exit 2) that names the path
    and what was found or what failed.

    THE JOURNAL ENTRIES: they are listed once through the open journal handle, then taken one at a time; what
    arrives after that listing is not seen. Each real directory is opened at the look and read through that
    one handle (_read_transaction). One that is not empty and holds no frames.log is a GateError (exit 2),
    since no record of a transaction is there to read. An empty one passes when nothing touched it between
    the look and the read; one that was touched is a GateError (exit 2), unless a log stands in it by then,
    which is read. An entry named lock or lock.break is read only when it is a directory with a frames.log,
    and is else skipped, except that a link of that name that is seen to lead to a directory is a GateError
    (exit 2), and so is a directory of that name that changes hands under this leg. Every other entry that is
    not a directory, a directory that goes away or is replaced before it is opened, a directory other than
    preimages beside a frames.log, and a fault of the listing of the journal or of a transaction directory, of
    a look at an entry of either, or of the read of a log, are each a GateError (exit 2).

    ONE READ: each log is read once and judged from that read. When that gives no finding, the name must still
    hold the directory that was read, else that is a GateError (exit 2). A finding stands without that look.

    THE NOTES: a transaction whose log ends without the frame that finishes it is not checked, left-over bytes
    behind the last whole frame of a log are not read as a frame, and what else stands beside a log or as a
    directory in preimages is not read. Each gets a note on stderr, which is no finding and changes no
    exit."""
    try:
        st = _lstat_beneath_root(root, JOURNAL_REL)
    except (_journal.JournalError, OSError) as exc:
        raise GateError("cannot look at the journal path {} under {} ({}), so completed cutovers were not "
                        "checked; make sure that every directory above the journal is a real directory you "
                        "can read, not a link, and run this gate again".format(JOURNAL_REL, root, exc))
    if st is None:
        return []
    if not stat.S_ISDIR(st.st_mode):
        raise GateError("the journal path {} under {} holds {} where the journal directory belongs, so "
                        "completed cutovers were not checked; put the real journal directory back, or remove "
                        "the entry if no cutover ever ran here, and run this gate again"
                        .format(JOURNAL_REL, root, _not_a_directory_words(st)))
    findings = []
    comps = components(cw)
    component_preds = {key: sorted({m.get("predecessor-clause-id") for m in rows})
                       for key, rows in comps.items()}
    component_succs = {key: sorted({m.get("successor-clause-id") for m in rows})
                       for key, rows in comps.items()}
    have_completed = False
    where = "the journal {} under {}".format(JOURNAL_REL, root)

    def coverage(name, intent):
        """The findings on one completed cutover, given its INTENT object."""
        header = intent.get("header", {})
        unit = header.get("unit")
        if not unit:
            return ["terminal transaction {} names no unit (9.1)".format(name)]
        if unit not in component_preds:
            return ["terminal transaction {} names unit {!r} which is not a connected component of the "
                    "crosswalk (9.1)".format(name, unit)]
        # C7: the recorded predecessor AND successor sets must each be a list of strings that
        # equals the component's canonical mapped set. A split-component cutover that omits a successor
        # is caught here, not only a missing predecessor.
        recorded_p = header.get("component-predecessors")
        recorded_s = header.get("component-successors")
        if not _is_str_list(recorded_p) or not _is_str_list(recorded_s):
            return ["terminal transaction {} records a non-list component-predecessors/successors header "
                    "(9.1)".format(name)]
        found = []
        if sorted(recorded_p) != component_preds[unit]:
            found.append("terminal transaction {} did not cover the whole component {!r}: its "
                         "recorded predecessor set {} does not equal the component's mapped "
                         "predecessor set {} (9.1)".format(name, unit, sorted(recorded_p),
                                                            component_preds[unit]))
        if sorted(recorded_s) != component_succs[unit]:
            found.append("terminal transaction {} did not cover the whole component {!r}: its "
                         "recorded successor set {} does not equal the component's mapped "
                         "successor set {} (9.1)".format(name, unit, sorted(recorded_s),
                                                          component_succs[unit]))
        return found

    # F1: read each txn journal contained beneath a trusted journal-root handle reached by a no-follow
    # walk from the repo root, so an ancestor symlink on the txn path cannot redirect the read off-tree.
    try:
        jr_fd = _journal.open_journal_root_from_path(root, JOURNAL_REL)
    except (_journal.JournalError, OSError) as exc:
        raise GateError("cannot open {} ({}), so completed cutovers were not checked; make sure that it is a "
                        "real directory you can read and enter, and run this gate again".format(where, exc))
    try:
        for name in _journal_names(jr_fd, where):
            # Route through the SINGLE validated classification. Only a genuinely COMPLETE cutover
            # ([INTENT, COMPLETE] AND header kind == "cutover") is coverage-gated; a mismatched-txn or
            # invalid-sequence journal fails closed (GateError), and a rolled-back, open, un-adopt, or
            # other non-cutover terminal is not mis-selected as a completed cutover.
            completed, found = _read_transaction(jr_fd, name, where, coverage)
            have_completed = have_completed or completed
            findings += found
    finally:
        _journal._close_fd_yielding(jr_fd)
    if have_completed and not cw.get("mapping"):
        findings.append("a completed cutover exists but the crosswalk has no mapping rows (9.1)")
    return findings


def _is_str_list(value):
    """A list of strings (C7 type-checked equality): a header field that is not a list of strings
    cannot be trusted as a recorded component membership set."""
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


# --- applicability + orchestration --------------------------------------------------------------------

def _present_or_fail(path, expect_dir):
    """STRUCTURAL presence via os.lstat, never target-following .exists() (which reads a broken
    symlink, or a cannot-evaluate error, as absence). Returns True for a real (non-symlink) entry of the
    expected kind, False on genuine ENOENT (true structural absence). A symlink where a real dir/file is
    expected, an entry of the wrong kind, or any other OSError (permission / I/O: cannot-evaluate) is a
    GateError (exit 2, fail-closed), NEVER read as NA."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise GateError("cannot evaluate migration state at {} ({}); fail-closed (never NA)"
                        .format(path, exc))
    kind = "directory" if expect_dir else "file"
    if stat.S_ISLNK(st.st_mode):
        raise GateError("migration state path {} is a symlink where a real {} is expected; fail-closed "
                        "(never NA)".format(path, kind))
    if expect_dir and not stat.S_ISDIR(st.st_mode):
        raise GateError("migration state path {} is not a directory; fail-closed".format(path))
    if not expect_dir and not stat.S_ISREG(st.st_mode):
        raise GateError("migration state path {} is not a regular file; fail-closed".format(path))
    return True


def _migration_state_present(root):
    """(migration_dir, archive_dir, pin) STRUCTURAL-presence booleans via os.lstat. TOTAL absence
    of all three is NA; ANY present with the crosswalk missing is PARTIAL (exit 2). A broken symlink or a
    cannot-evaluate at any of the three fails closed (GateError), never NA (structural absence must be
    proven, not conflated with an unreadable or symlinked path)."""
    return (_present_or_fail(root / MIGRATION_REL, True),
            _present_or_fail(root / ARCHIVE_REL, True),
            _present_or_fail(root / PIN_REL, False))


def run(root):
    """Run every leg against the install at root: 0 clean or not applicable, 1 with findings printed. A
    GateError (exit 2) is left to the caller. The look at the crosswalk file follows no link: nothing there
    is partial state, and a look that fails is refused as a migration directory that could not be read. A
    link there is not refused by that look; _load_toml follows it."""
    mig, arc, pin = _migration_state_present(root)
    if not (mig or arc or pin):
        print("NOT APPLICABLE: no migration state (.aiqt/migration, .aiqt/archive, and a pin are all "
              "absent); this repo is not an adopter install")
        return 0
    cw_path = root / CROSSWALK_REL
    try:
        cw_st = _lstat_beneath_root(root, CROSSWALK_REL)
    except (_journal.JournalError, OSError) as exc:
        raise GateError("the migration directory {} under {} could not be read ({}), so it is not known "
                        "whether {} is there; make sure that this directory and every directory above it is "
                        "a real directory you can read and enter, not a link, and run this gate again"
                        .format(MIGRATION_REL, root, exc, CROSSWALK_REL))
    if cw_st is None:
        raise GateError("PARTIAL migration state: {} is present but {} is absent (partial state is "
                        "malformed, never dormant)".format(
                            MIGRATION_REL if mig else (ARCHIVE_REL if arc else PIN_REL), CROSSWALK_REL))
    # D6: STRUCTURAL COMPLETENESS. A crosswalk exists, so its immutable archive MUST be structurally present
    # too; an empty crosswalk with no archive is PARTIAL (fail-open no more), never a clean PASS. The
    # reviewed successor inventory is likewise required (its absence fails closed via _load_toml below). The
    # state matrix: all three of (migration dir, archive, pin) absent is NA; a crosswalk present with the
    # archive absent is PARTIAL (exit 2). DISCLOSED RESIDUAL (class-c): this validates STRUCTURAL
    # completeness of the migration/archive state; it does NOT parse pin.toml for the migration MODE, which
    # is Step-7 (pin.py) territory, deferred out of this slice.
    if not arc:
        raise GateError("PARTIAL migration state: {} is present but the archive {} is structurally absent "
                        "(a crosswalk requires its immutable archive; partial state is malformed, never "
                        "dormant)".format(CROSSWALK_REL, ARCHIVE_REL))
    cw = _load_toml(cw_path)
    _validate_row_container(cw, CROSSWALK_REL, ("archive-file", "predecessor", "mapping", "pointer-hint"))
    inv_doc = _load_toml(root / INVENTORY_REL)
    _validate_row_container(inv_doc, INVENTORY_REL, ("clause",))
    inv_rows = inv_doc.get("clause", [])
    inventory = {r.get("clause-id"): r for r in inv_rows}
    findings = []
    findings += check_archive(cw, root)
    findings += check_predecessors(cw, root)
    findings += check_completeness(cw)
    findings += check_inventory(inv_rows)                  # D5: inventory uniqueness + row self-consistency
    findings += check_zero_unmapped(cw)
    findings += check_mapping_referential_integrity(cw)
    findings += check_mappings(cw, inventory)
    findings += check_unit_coverage(root, cw)
    for w in pointer_warnings(cw):
        print("warning: {}".format(w), file=sys.stderr)
    if findings:
        print("FAIL: {} crosswalk finding(s):".format(len(findings)), file=sys.stderr)
        for f in findings:
            print("  - " + f, file=sys.stderr)
        return 1
    print("PASS: crosswalk archive/quote/verdict fields are well-formed (verdict truth is HUMAN-JUDGMENT; "
          "this gate proves field presence and distinctness, never that a real cross-family review "
          "occurred). DISCLOSED (class-c, deferred to Step 7 / pin.py, post-1.0.0): the successor-quote is "
          "proven a verbatim substring of the row's DECLARED canonical-text, NOT resolved against the "
          "pinned release; and structural completeness of the migration/archive state is validated, but the "
          "pin is not parsed for the migration MODE.")
    return 0


def main():
    args = sys.argv[1:]
    if "--self-test" in args:
        return self_test()
    root = repo_root()
    if "--root" in args:
        root = Path(args[args.index("--root") + 1]).resolve()
    try:
        return run(root)
    except GateError as exc:
        print("error: {}; fail-closed".format(exc), file=sys.stderr)
        return 2


# --- self-test ----------------------------------------------------------------------------------------
# Honesty invariants over synthetic trees: a clean one-to-one, a fold, and a split PASS; each violation
# class FAILs (wrong archive hash, span/text/digest disagreement, unmapped predecessor, unresolvable
# successor, a non-verbatim quote, a cross-clause quote, a missing/same-author/same-family verdict, a
# missing completeness review); a pointer disagreement changes NO verdict; malformed input exits 2; and
# PARTIAL migration state (a migration dir with no crosswalk) exits 2 while TOTAL absence is NA.

_SUCC_A = "The successor obligation is at least as strong as before."
_SUCC_B = "A second successor clause that folds two predecessors together."
_LEGACY_ONE = "Old obligation one, its full paragraph of legacy text."
_LEGACY_TWO = "Old obligation two, a different legacy paragraph entirely."


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _build_install(base, crosswalk_text, legacy_files, inventory_rows, tamper=None):
    """A synthetic adopter install: archive each legacy file, write the crosswalk, the successor
    inventory, and a pin (so state is non-NA). `tamper` mutates an archived payload after capture."""
    root = base
    (root / ARCHIVE_REL).mkdir(parents=True, exist_ok=True)
    (root / MIGRATION_REL).mkdir(parents=True, exist_ok=True)
    for text in legacy_files:
        sha = _sha(text)
        entry = root / ARCHIVE_REL / sha
        entry.mkdir(parents=True, exist_ok=True)
        (entry / "payload").write_text(text if tamper is None or tamper != sha else text + "X",
                                       encoding="utf-8")
    _write(root / CROSSWALK_REL, crosswalk_text)
    inv = ["schema-version = 1"]
    for cid, ctext in inventory_rows:
        inv += ["", "[[clause]]", 'clause-id = "{}"'.format(cid),
                'canonical-text = "{}"'.format(ctext.replace('"', '\\"'))]
    _write(root / INVENTORY_REL, "\n".join(inv) + "\n")
    _write(root / PIN_REL, 'schema-version = 1\nadoption-path = "migration"\n')
    return root


def _clean_crosswalk(fold=False, split=False):
    sha1, sha2 = _sha(_LEGACY_ONE), _sha(_LEGACY_TWO)
    p1 = "pre-{}.1".format(sha1[:12])
    p2 = "pre-{}.1".format(sha2[:12])
    rows = ['schema-version = 1', '',
            '[enumeration-review]', 'enumerator = "ann"', 'enumerator-family = "claude"',
            'verdict = "complete"', 'rationale = "all enumerated"', 'reviewer = "bob"',
            'reviewer-family = "codex"', 'reviewed-utc = "2026-08-26T00:00:00Z"', '',
            '[[archive-file]]', 'legacy-path = "one.md"', 'archive-sha256 = "{}"'.format(sha1),
            'size = {}'.format(len(_LEGACY_ONE.encode())), 'owner = 0',
            'predecessor-clause-ids = ["{}"]'.format(p1), '',
            '[[archive-file]]', 'legacy-path = "two.md"', 'archive-sha256 = "{}"'.format(sha2),
            'size = {}'.format(len(_LEGACY_TWO.encode())), 'owner = 0',
            'predecessor-clause-ids = ["{}"]'.format(p2), '',
            '[[predecessor]]', 'clause-id = "{}"'.format(p1), 'archive-sha256 = "{}"'.format(sha1),
            'start-line = 1', 'end-line = 1',
            'canonical-text = "{}"'.format(_LEGACY_ONE), 'source-digest = "{}"'.format(sha1), '',
            '[[predecessor]]', 'clause-id = "{}"'.format(p2), 'archive-sha256 = "{}"'.format(sha2),
            'start-line = 1', 'end-line = 1',
            'canonical-text = "{}"'.format(_LEGACY_TWO), 'source-digest = "{}"'.format(sha2), '']

    def mapping(pid, sid, quote):
        return ['[[mapping]]', 'predecessor-clause-id = "{}"'.format(pid),
                'successor-clause-id = "{}"'.format(sid),
                'successor-quote = "{}"'.format(quote), 'author = "carol"', 'author-family = "claude"',
                'semantic-verdict = "equal-or-stronger"', 'rationale = "stronger"',
                'reviewer = "dave"', 'reviewer-family = "gemini"', 'reviewed-utc = "2026-08-26T00:00:00Z"',
                '']
    if fold:                                              # two predecessors -> one successor
        rows += mapping(p1, "succ.a", _SUCC_A) + mapping(p2, "succ.a", _SUCC_A)
    elif split:                                           # one predecessor -> two successors
        rows += mapping(p1, "succ.a", _SUCC_A) + mapping(p1, "succ.b", _SUCC_B)
        rows += mapping(p2, "succ.a", _SUCC_A)
    else:
        rows += mapping(p1, "succ.a", _SUCC_A) + mapping(p2, "succ.a", _SUCC_A)
    return "\n".join(rows) + "\n", p1, p2, sha1, sha2


def _close_vectors(base):
    """#378: _read_archive_payload's payload close, the representative _close_fd_yielding site. A close that
    fails while an exception unwinds lets that exception through as the same object; one that fails on the
    normal path raises; neither leaves a descriptor open (_journal._st_close_check runs them and the flips)."""
    (base / ARCHIVE_REL / "entry").mkdir(parents=True)
    (base / ARCHIVE_REL / "entry" / "payload").write_bytes(b"payload")
    ns = globals()
    sent = _journal._StSentinel("in flight at _read_archive_payload")

    def read_payload(raise_sent):
        def call(fault):
            real = ns["_read_all_fd"]

            def spy(fd):
                fault.arm(fd)
                if raise_sent:
                    raise sent
                return real(fd)
            ns["_read_all_fd"] = spy
            try:
                _read_archive_payload(base, "entry")
            finally:
                ns["_read_all_fd"] = real
        return call

    return (("check_crosswalk site _read_archive_payload: finally while an exception unwinds", True, "AR",
             read_payload(True), lambda e: e is sent),
            ("check_crosswalk site _read_archive_payload: normal path", False, "BR", read_payload(False), None))


def _row_install(base, name):
    """A clean install at base / name, with no journal, for the rows on the journal and the crosswalk."""
    return _build_install(base / name, _clean_crosswalk()[0], [_LEGACY_ONE, _LEGACY_TWO],
                          [("succ.a", _SUCC_A), ("succ.b", _SUCC_B)])


def _row_outcome(call, *args):
    """call(*args) with its output dropped, as (what it returned, ""), or (2, the words) for a GateError."""
    import io
    from contextlib import redirect_stdout, redirect_stderr
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        try:
            return call(*args), ""
        except GateError as exc:
            return 2, str(exc)
        except Exception as exc:    # noqa: BLE001  a crash is a red row, never the end of the self-test
            return type(exc).__name__, str(exc)


def _row_denied(path, label, look=os.lstat):
    """True when this user may not look at path (or do what look does with it). Else say aloud that the row
    was not run, and False."""
    try:
        look(path)
    except PermissionError:
        return True
    except FileNotFoundError:
        pass
    print("SELF-TEST NOTE: the row for {} was NOT RUN and is not counted: the mode set for it does "
          "not stop this user (root?)".format(label))
    return False


def _journal_path_rows(base):
    """What stands at the journal path of an otherwise clean install. A regular file, a pipe, a symlink that
    leads nowhere and a symlink to a real directory are refused (exit 2), and nothing behind the last one is
    listed or read; a directory above the journal that cannot be read, a look that raises OSError and a root
    that is itself a link are refused; no entry at all passes. Returns (failures, number of rows run)."""
    ns = globals()
    outcome = _row_outcome
    failures, ran = [], 0

    def install(name):
        return _row_install(base, name)

    regular = install("journal-regular-file")
    (regular / JOURNAL_REL).write_text("not a directory\n", encoding="utf-8")
    got, words = outcome(run, regular)
    if got != 2 or JOURNAL_REL not in words or "holds a regular file" not in words:
        failures.append("journal path: a regular file there must be refused by name (exit 2), got {} {!r}"
                        .format(got, words))
    ran += 1

    pipe = install("journal-pipe")
    os.mkfifo(str(pipe / JOURNAL_REL))
    got, words = outcome(run, pipe)
    if got != 2 or JOURNAL_REL not in words or "holds an entry that is not a directory" not in words:
        failures.append("journal path: a pipe there must be refused by name (exit 2), got {} {!r}"
                        .format(got, words))
    ran += 1

    dangling = install("journal-dangling-link")
    os.symlink("missing-journal-target", str(dangling / JOURNAL_REL))
    got, words = outcome(run, dangling)
    if got != 2 or JOURNAL_REL not in words or "holds a symbolic link" not in words:
        failures.append("journal path: a link that leads nowhere must be refused by name (exit 2), got {} "
                        "{!r}".format(got, words))
    ran += 1

    # The directory behind the link holds one empty transaction directory: followed, it is listed, read as
    # nothing opened, and the gate passes (0).
    linked = install("journal-link-to-directory")
    (base / "journal-elsewhere" / "txn.behind").mkdir(parents=True)
    os.symlink(str(base / "journal-elsewhere"), str(linked / JOURNAL_REL))
    behind = []
    real_list, real_read = _journal._listdir_fresh, ns["_validated_completed_cutover"]

    def list_spy(held_fd, label):
        behind.append("list {}".format(label))
        return real_list(held_fd, label)

    def read_spy(jr_fd, entry, **held):
        behind.append("read {}".format(entry))
        return real_read(jr_fd, entry, **held)
    _journal._listdir_fresh, ns["_validated_completed_cutover"] = list_spy, read_spy
    try:
        got, words = outcome(run, linked)
    finally:
        _journal._listdir_fresh, ns["_validated_completed_cutover"] = real_list, real_read
    if got != 2 or behind:
        failures.append("journal path: a link to a real directory must be refused (exit 2) with nothing "
                        "behind it read, got {} {!r}, touched {}".format(got, words, behind))
    ran += 1

    got, words = outcome(run, install("journal-absent"))
    if got != 0:
        failures.append("journal path: an install with no journal must pass (0), got {} {!r}"
                        .format(got, words))
    ran += 1

    faulty = install("journal-look-raises")
    real_look = ns.get("_lstat_beneath_root")

    def look_spy(root, rel):
        if rel == JOURNAL_REL:
            raise OSError("injected at the look")
        return real_look(root, rel)
    ns["_lstat_beneath_root"] = look_spy
    try:
        got, words = outcome(run, faulty)
    finally:
        ns["_lstat_beneath_root"] = real_look
    if got != 2 or "cannot look at the journal path" not in words or "injected at the look" not in words:
        failures.append("journal path: a look that raises OSError must be refused (exit 2), got {} {!r}"
                        .format(got, words))
    ran += 1

    # Called directly: run() already refuses a root that is a link, at its look at the crosswalk file.
    os.symlink(str(faulty), str(base / "journal-root-link"))
    got, words = outcome(check_unit_coverage, base / "journal-root-link", _load_toml(faulty / CROSSWALK_REL))
    if got != 2 or "cannot look at the journal path" not in words:
        failures.append("journal path: a root that is a link must be refused at the look (exit 2), got {} {!r}"
                        .format(got, words))
    ran += 1

    # Called directly: run() already refuses an unreadable migration directory before this leg.
    shut = install("journal-parent-unreadable")
    cw = _load_toml(shut / CROSSWALK_REL)
    os.chmod(shut / MIGRATION_REL, 0)
    try:
        if _row_denied(shut / JOURNAL_REL, "an unreadable directory above the journal"):
            got, words = outcome(check_unit_coverage, shut, cw)
            if got != 2 or "cannot look at the journal path {}".format(JOURNAL_REL) not in words:
                failures.append("journal path: an unreadable directory above it must be refused (exit 2), "
                                "got {} {!r}".format(got, words))
            ran += 1
    finally:
        os.chmod(shut / MIGRATION_REL, 0o755)
    return failures, ran


def _journal_entry_rows(base):
    """The entries of the journal of an otherwise clean install. A link, wherever it leads, a regular file, a
    pipe, an entry that cannot be looked at, an entry that is gone again and a journal that can be listed but
    not entered are refused (exit 2); the journal of a real cutover passes with no note. The entries named
    lock and lock.break have rows of their own (_lock_name_rows). Returns (failures, number of rows run)."""
    import migrate
    failures, ran = [], 0
    real_list, real_open = _journal._listdir_fresh, _journal.open_journal_root_from_path

    def journal(name):
        root = _row_install(base, name)
        (root / JOURNAL_REL / "txn.one").mkdir(parents=True)
        return root

    def expect(label, root, want, *said):
        got, words = _row_outcome(run, root)
        if got != want or any(part not in words for part in said):
            failures.append("journal entry: {} must give exit {} and say {}, got {} {!r}"
                            .format(label, want, list(said), got, words))
        return 1

    dangling = journal("entry-dangling-link")
    os.symlink("missing-transaction", str(dangling / JOURNAL_REL / "txn.link"))
    ran += expect("a link that leads nowhere", dangling, 2, JOURNAL_REL, "'txn.link'", "is a symbolic link")

    linked = journal("entry-link-to-directory")
    (base / "transaction-elsewhere").mkdir()
    os.symlink(str(base / "transaction-elsewhere"), str(linked / JOURNAL_REL / "txn.link"))
    ran += expect("a link to a real directory", linked, 2, JOURNAL_REL, "'txn.link'", "is a symbolic link")

    regular = journal("entry-regular-file")
    (regular / JOURNAL_REL / "txn.file").write_text("not a directory\n", encoding="utf-8")
    ran += expect("a regular file", regular, 2, JOURNAL_REL, "'txn.file'", "is a regular file")

    pipe = journal("entry-pipe")
    os.mkfifo(str(pipe / JOURNAL_REL / "txn.pipe"))
    ran += expect("a pipe", pipe, 2, JOURNAL_REL, "'txn.pipe'", "is an entry that is not a directory")

    # Mode 0444 lets this user open the journal but not enter it. The first row accepts a refusal at the
    # listing or at the look at an entry; on Linux it comes at the listing, which opens the journal again
    # through its handle. The second row hands the listing back from the handle itself, so the look at the
    # entry is what fails.
    shut = journal("entry-journal-not-entered")
    os.chmod(shut / JOURNAL_REL, 0o444)
    try:
        if _row_denied(shut / JOURNAL_REL / "txn.one", "a journal that can be listed but not entered"):
            ran += expect("a journal that can be listed but not entered", shut, 2, JOURNAL_REL,
                          "completed cutovers were not checked")
            _journal._listdir_fresh = lambda held_fd, label: os.listdir(held_fd)
            ran += expect("an entry that cannot be looked at", shut, 2, JOURNAL_REL,
                          "cannot look at the entry 'txn.one'")
    finally:
        _journal._listdir_fresh = real_list
        os.chmod(shut / JOURNAL_REL, 0o755)

    _journal._listdir_fresh = lambda held_fd, label: real_list(held_fd, label) + ["txn.gone"]
    try:
        ran += expect("an entry that is gone again", journal("entry-gone"), 2, JOURNAL_REL, "'txn.gone'")
    finally:
        _journal._listdir_fresh = real_list

    # An empty directory takes the place of the journal after it was opened: the entries are still those of
    # the open one, which holds a regular file.
    swapped = journal("entry-journal-swapped")
    (swapped / JOURNAL_REL / "txn.file").write_text("not a directory\n", encoding="utf-8")

    def open_then_swap(root, rel):
        held = real_open(root, rel)
        os.rename(str(root / rel), str(root / "journal-moved"))
        (root / rel).mkdir()
        return held
    _journal.open_journal_root_from_path = open_then_swap
    try:
        ran += expect("a journal swapped after it was opened", swapped, 2, JOURNAL_REL, "'txn.file'")
    finally:
        _journal.open_journal_root_from_path = real_open

    honest = _row_install(base, "entry-real-cutover")
    staged = base / "entry-real-cutover-staged"
    _write(staged / "quiescence.ok", "ok\n")
    _write(staged / "payload" / "moved.md", "moved\n")
    _write(staged / "plan.json", '{"ops": [{"op": "create", "path": "moved.md"}]}')
    unit = sorted(components(_load_toml(honest / CROSSWALK_REL)))[0]
    got, words = _row_outcome(migrate.do_cutover, honest, staged, unit)
    if got != 0:
        failures.append("journal entry: the cutover for the row did not complete, got {} {!r}"
                        .format(got, words))
    ran += _row_expect(failures, "journal entry: the journal of a real cutover", honest, 0)
    return failures, ran


def _row_log(root, rel, types=None, whole=True, tail=b""):
    """Write a frames.log into the directory rel of the journal of the install root, made if it is not
    there: one frame for each of types (by default a finished cutover), then the bytes tail. The recorded
    unit is the first component of the crosswalk; with whole=False one of its two predecessors is left out,
    which the gate reports as a finding (1) if it reads the log."""
    import json
    unit, rows = sorted(components(_load_toml(root / CROSSWALK_REL)).items())[0]
    preds = sorted({m["predecessor-clause-id"] for m in rows})
    succs = sorted({m["successor-clause-id"] for m in rows})
    intent = {"txn": "row", "ops": [], "header": {"unit": unit, "kind": "cutover",
                                                  "component-predecessors": preds if whole else preds[:1],
                                                  "component-successors": succs}}
    data = b"".join(_journal._frame(ftype, json.dumps(intent if ftype == _journal.F_INTENT
                                                      else {"txn": "row"}).encode())
                    for ftype in types or (_journal.F_INTENT, _journal.F_COMPLETE))
    folder = root / JOURNAL_REL / rel
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "frames.log").write_bytes(data + tail)


def _row_expect(failures, label, root, want, said=(), unsaid=(), note=None):
    """Run the gate on root and add a failure unless it gives the exit want, says every part of said and no
    part of unsaid in its refusal, and prints exactly one note, which holds every part of note, or none when
    note is None. Returns 1, the number of rows run."""
    import io
    from contextlib import redirect_stdout, redirect_stderr
    err = io.StringIO()
    with redirect_stdout(io.StringIO()), redirect_stderr(err):
        try:
            got, words = run(root), ""
        except GateError as exc:
            got, words = 2, str(exc)
        except Exception as exc:    # noqa: BLE001  a crash is a red row, never the end of the self-test
            got, words = type(exc).__name__, str(exc)
    notes = [line for line in err.getvalue().splitlines() if line.startswith("note:")]
    if (got != want or any(part not in words for part in said) or any(part in words for part in unsaid)
            or len(notes) != (note is not None) or any(part not in notes[0] for part in note or ())):
        failures.append("{} must give exit {}, say {} and not {}, and note {}, got {} {!r}, notes {}"
                        .format(label, want, list(said), list(unsaid), note, got, words, notes))
    return 1


def _transaction_log_rows(base):
    """What a transaction directory holds. One that is not empty and has no frames.log is refused (exit 2);
    an empty one passes. A log that is not finished, or has left-over bytes at its end, gets one note and
    changes no exit; a finished cutover and a finished rollback get none. A log or a directory that cannot be
    read is refused, and is not called corrupt. Returns (failures, number of rows run)."""
    failures, ran = [], 0
    missing = ("is not empty and holds no frames.log", "ignore rule", "one level too deep", "renamed or lost",
               "bring the record back", "an older version of tools/migrate.py also leaves such a directory",
               "never was a transaction, move the directory out of the journal")
    intent, complete, rip, rc = _journal.F_INTENT, _journal.F_COMPLETE, _journal.F_RIP, _journal.F_RC

    def install(name):
        return _row_install(base, name)

    bare = install("log-ignored")
    _write(bare / JOURNAL_REL / "txn.bare" / "preimages" / "0", "old bytes\n")
    ran += _row_expect(failures, "missing log: preimages with no log", bare, 2, ("'txn.bare'",) + missing)

    # An older tools/migrate.py made preimages before the log: a plan that only creates left it empty.
    older = install("log-older-version")
    (older / JOURNAL_REL / "txn.older" / "preimages").mkdir(parents=True)
    ran += _row_expect(failures, "missing log: an empty preimages, as an older version leaves it", older, 2,
                       ("'txn.older'",) + missing)

    deep = install("log-one-level-too-deep")
    _row_log(deep, "journal/txn.bad", whole=False)
    ran += _row_expect(failures, "missing log: a journal one level too deep", deep, 2, ("'journal'",) + missing)

    renamed = install("log-renamed")
    _row_log(renamed, "txn.bad", whole=False)
    os.rename(str(renamed / JOURNAL_REL / "txn.bad" / "frames.log"),
              str(renamed / JOURNAL_REL / "txn.bad" / "frames.log.old"))
    ran += _row_expect(failures, "missing log: a renamed log", renamed, 2, ("'txn.bad'",) + missing)

    empty = install("log-empty-directory")
    (empty / JOURNAL_REL / "txn.empty").mkdir(parents=True)
    ran += _row_expect(failures, "missing log: an empty transaction directory", empty, 0)

    cut = _journal._frame(complete, b'{"txn":"row"}')[:20]
    for label, types, tail, note in (
            ("a log with no finishing frame", (intent,), b"", ("'txn.x'", "was not checked", "without the frame")),
            ("a rollback that did not end", (intent, rip), b"", ("'txn.x'", "was not checked", "without the frame")),
            ("a log whose last frame is cut", (intent,), cut,
             ("'txn.x'", "was not checked", "without the frame", "left-over bytes")),
            ("a log whose first frame is cut", None, cut, ("'txn.x'", "was not checked", "no whole frame")),
            ("a log of 0 bytes", None, b"", ("'txn.x'", "was not checked", "its log is empty",
                                             "or was refused before it began")),
            ("a rollback that ended", (intent, rip, rc), b"", None),
            ("a finished cutover", (intent, complete), b"", None)):
        root = install("log-note-" + label.replace(" ", "-"))
        _row_log(root, "txn.x", types=types, tail=tail)
        if types is None:
            (root / JOURNAL_REL / "txn.x" / "frames.log").write_bytes(tail)
        ran += _row_expect(failures, "note: " + label, root, 0, note=note)

    extra = install("log-note-left-over")
    _row_log(extra, "txn.x", whole=False, tail=b"left-over")
    ran += _row_expect(failures, "note: left-over bytes behind a finished cutover, which is still checked", extra,
                       1, note=("'txn.x'", "left-over bytes behind the last whole frame"))

    corrupt = install("log-corrupt")
    _write(corrupt / JOURNAL_REL / "txn.x" / "frames.log", "not a frame\nnot a frame\n")
    ran += _row_expect(failures, "log: a corrupt log", corrupt, 2,
                       ("corrupt journal transaction 'txn.x'", "bring its log back whole"))

    shut = install("log-unreadable")
    _row_log(shut, "txn.x")
    log = shut / JOURNAL_REL / "txn.x" / "frames.log"
    os.chmod(log, 0)
    try:
        if _row_denied(log, "a log that this user may not read", look=lambda path: open(path, "rb").close()):
            ran += _row_expect(failures, "log: a log that this user may not read", shut, 2,
                               ("the transaction 'txn.x'", "could not be read", "make sure that you can read"),
                               unsaid=("corrupt",))
    finally:
        os.chmod(log, 0o600)

    # The look at the name succeeds and the open is refused: a cutover that left out a predecessor is in there.
    barred = install("log-directory-unreadable")
    _row_log(barred, "txn.x", whole=False)
    folder = barred / JOURNAL_REL / "txn.x"
    os.chmod(folder, 0)
    try:
        if _row_denied(folder, "a transaction directory that this user may not open", look=os.listdir):
            ran += _row_expect(failures, "log: a transaction directory that this user may not open", barred, 2,
                               ("the transaction 'txn.x'", "could not be read", "read and enter its directory"),
                               unsaid=("corrupt",))
    finally:
        os.chmod(folder, 0o755)

    closed = install("log-journal-not-opened")
    (closed / JOURNAL_REL).mkdir()
    os.chmod(closed / JOURNAL_REL, 0)
    try:
        if _row_denied(closed / JOURNAL_REL / "x", "a journal that this user may not open"):
            ran += _row_expect(failures, "log: a journal that this user may not open", closed, 2,
                               ("cannot open the journal {}".format(JOURNAL_REL), "make sure that it is a real "
                                "directory you can read and enter", "run this gate again"))
    finally:
        os.chmod(closed / JOURNAL_REL, 0o755)
    return failures, ran


def _beside_log_rows(base):
    """What stands beside the log of a transaction. A directory other than preimages is refused by name (exit
    2): a transaction moved into another one, and a journal copied into one. A second log, a directory in
    preimages and a preimages that is no directory each get one note and change no exit. A log and preimages
    with files get no word. Returns (failures, number of rows run)."""
    failures, ran = [], 0

    def install(name):
        root = _row_install(base, name)
        _row_log(root, "txn.a")
        return root, root / JOURNAL_REL / "txn.a"

    root, entry = install("beside-clean")
    _write(entry / "preimages" / "0", "old bytes\n")
    ran += _row_expect(failures, "beside the log: preimages with a file", root, 0)

    way_on = ("'txn.a'", "beside its frames.log", "up into the journal directory itself")
    root, entry = install("beside-moved")
    _row_log(root, "txn.b", whole=False)
    os.rename(str(entry.parent / "txn.b"), str(entry / "txn.b"))
    ran += _row_expect(failures, "beside the log: a transaction moved into another one", root, 2,
                       ("('txn.b')",) + way_on)

    root, entry = install("beside-journal")
    _row_log(root, "txn.a/journal/txn.b", whole=False)
    ran += _row_expect(failures, "beside the log: a journal copied into a transaction", root, 2,
                       ("('journal')",) + way_on)

    root, entry = install("beside-second-log")
    _row_log(root, "txn.b", whole=False)
    os.rename(str(entry.parent / "txn.b" / "frames.log"), str(entry / "frames.log.old"))
    (entry.parent / "txn.b").rmdir()
    ran += _row_expect(failures, "beside the log: a second log", root, 0,
                       note=("'txn.a'", "('frames.log.old')", "it was not read"))

    root, entry = install("beside-in-preimages")
    _write(entry / "preimages" / "0", "old bytes\n")
    _row_log(root, "txn.a/preimages/txn.b", whole=False)
    ran += _row_expect(failures, "beside the log: a transaction moved into preimages", root, 0,
                       note=("'txn.a'", "preimages", "('txn.b')", "it was not read"))

    root, entry = install("beside-preimages-file")
    _write(entry / "preimages", "not a directory\n")
    ran += _row_expect(failures, "beside the log: preimages is a regular file", root, 0,
                       note=("'txn.a'", "preimages", "could not be listed"))
    return failures, ran


def _fault_rows(base):
    """A system error at each step of the journal leg that opens, looks or reads, injected there: the opening
    of the journal, the first and the second look at the open transaction directory, a look at what stands
    beside the log, and the look at the open log. Each is refused (exit 2) and none ends in a traceback.
    Returns (failures, number of rows run)."""
    failures, ran = [], 0
    real_stat, real_look = os.fstat, _journal._lstat_at
    real_open = _journal.open_journal_root_from_path
    unread = ("the transaction 'txn.x'", "could not be read", "injected", "run this gate again")
    for i, (label, step, after, said) in enumerate((
            ("the opening of the journal", "open", 0, ("cannot open the journal", "injected")),
            ("the first look at the open directory", "txn.x", 0, unread),
            ("the second look at the open directory", "txn.x", 1, unread),
            ("a look beside the log", "other", 0, unread),
            ("the look at the open log", "txn.x/frames.log", 0, unread))):
        root = _row_install(base, "fault-{}".format(i))
        _row_log(root, "txn.x")
        if step == "other":
            _write(root / JOURNAL_REL / "txn.x" / "other", "x\n")
        target = None if step in ("open", "other") else os.lstat(root / JOURNAL_REL / step)
        passes = [None] * after

        def open_spy(at, rel):
            if step == "open":
                raise OSError("injected")
            return real_open(at, rel)

        def stat_spy(fd):
            found = real_stat(fd)
            if target is not None and (found.st_dev, found.st_ino) == (target.st_dev, target.st_ino):
                if not passes:
                    raise OSError("injected")
                passes.pop()
            return found

        def look_spy(pfd, name):
            if step == name == "other":
                raise _journal.JournalError("injected")
            return real_look(pfd, name)
        os.fstat, _journal._lstat_at, _journal.open_journal_root_from_path = stat_spy, look_spy, open_spy
        try:
            ran += _row_expect(failures, "fault: " + label, root, 2, said, unsaid=("corrupt",))
        finally:
            os.fstat, _journal._lstat_at, _journal.open_journal_root_from_path = real_stat, real_look, real_open
    return failures, ran


def _lock_name_rows(base):
    """The entries named lock and lock.break. A directory of either name that holds a frames.log is read like
    a transaction: a whole cutover passes, one that left out a predecessor is a finding (1), a corrupt log is
    refused (exit 2). A link to a real directory is refused (exit 2). A regular file, a directory with no log,
    a link that leads nowhere, a link behind a directory that this user may not enter and an entry that is
    gone again are skipped (0). Returns (failures, number of rows run)."""
    failures, ran = [], 0
    for name in ("lock", "lock.break"):
        def install(what):
            root = _row_install(base, "{}-{}".format(name, what))
            (root / JOURNAL_REL).mkdir()
            return root, root / JOURNAL_REL / name

        root, entry = install("file")
        entry.write_text("{}", encoding="utf-8")
        ran += _row_expect(failures, "{}: a regular file".format(name), root, 0)

        root, entry = install("empty-directory")
        entry.mkdir()
        ran += _row_expect(failures, "{}: an empty directory".format(name), root, 0)

        root, entry = install("directory-with-no-log")
        _write(entry / "other", "x\n")
        ran += _row_expect(failures, "{}: a directory with no log".format(name), root, 0)

        root, entry = install("whole")
        _row_log(root, name)
        ran += _row_expect(failures, "{}: a directory with a whole cutover".format(name), root, 0)

        root, entry = install("half")
        _row_log(root, name, whole=False)
        ran += _row_expect(failures, "{}: a directory with a cutover that left out a predecessor".format(name),
                           root, 1)

        root, entry = install("corrupt")
        _write(entry / "frames.log", "not a frame\nnot a frame\n")
        ran += _row_expect(failures, "{}: a directory with a corrupt log".format(name), root, 2,
                           ("corrupt journal transaction {!r}".format(name),))

        root, entry = install("link-to-directory")
        _row_log(root, "../../../lock-elsewhere", whole=False)
        os.symlink(str(root / "lock-elsewhere"), str(entry))
        ran += _row_expect(failures, "{}: a link to a real directory".format(name), root, 2,
                           ("the entry {!r}".format(name), "a symbolic link to a directory"))

        root, entry = install("dead-link")
        os.symlink("missing-target", str(entry))
        ran += _row_expect(failures, "{}: a link that leads nowhere".format(name), root, 0)

        root, entry = install("link-behind-a-shut-directory")
        _row_log(root, "../../../shut/elsewhere", whole=False)
        os.symlink(str(root / "shut" / "elsewhere"), str(entry))
        os.chmod(root / "shut", 0)
        try:
            if _row_denied(root / "shut" / "elsewhere", "{} as a link behind a shut directory".format(name)):
                ran += _row_expect(failures, "{}: a link behind a shut directory".format(name), root, 0)
        finally:
            os.chmod(root / "shut", 0o755)

        root, entry = install("gone-again")
        real_list = _journal._listdir_fresh
        _journal._listdir_fresh = lambda held_fd, label: real_list(held_fd, label) + [name]
        try:
            ran += _row_expect(failures, "{}: listed and gone again".format(name), root, 0)
        finally:
            _journal._listdir_fresh = real_list
    return failures, ran


def _moved_transaction_rows(base):
    """A transaction directory that changes while the gate looks at it. Removed, renamed or replaced before it
    is opened, it is refused (exit 2). Renamed or replaced after that, it is still read through the open
    handle: a cutover that left out a predecessor is a finding (1), and any other one is refused (exit 2),
    since what stands at the name was not read. One that is emptied, removed or made anew before its log is
    read is refused (exit 2), and so is an empty one that is removed or replaced. A log that changes after it
    was read changes no answer. A cutover that starts, finishes or is taken back meanwhile is no change to
    refuse. Returns (failures, number of rows run)."""
    import shutil
    import time
    failures, ran = [], 0
    real_open, real_read = _journal._open_txn_beneath, _journal.read_frames
    real_list, real_look, real_stat = _journal._listdir_fresh, _journal._lstat_at, os.fstat

    def replace(entry):
        os.rename(str(entry), str(entry.parent.parent / "moved"))
        entry.mkdir()

    def rename(entry):
        os.rename(str(entry), str(entry.parent.parent / "moved"))

    def drop_log(entry):
        (entry / "frames.log").unlink()

    def remake(entry):
        shutil.rmtree(entry)
        entry.mkdir()

    def start(entry):
        _row_log(entry.parents[3], entry.name, whole=False)

    def replace_whole(entry):
        replace(entry)
        _row_log(entry.parents[3], entry.name)

    def drop_log_and_set_time_back(entry):
        drop_log(entry)
        before = os.lstat(entry).st_ctime_ns
        for _ in range(200):    # until a coarse clock has moved on; the times of the look are older still
            os.utime(entry, (0, 0))
            if os.lstat(entry).st_ctime_ns != before:
                break
            time.sleep(0.01)

    def trade_names(entry):
        spare = entry.parent.parent / "spare"
        os.rename(str(entry), str(spare))
        os.rename(str(entry.parent / "txn.other"), str(entry))
        os.rename(str(spare), str(entry.parent / "txn.other"))

    def new_log(entry, **log):
        drop_log(entry)
        _row_log(entry.parents[3], entry.name, **log)

    def open_log(entry):
        new_log(entry, whole=False, types=(_journal.F_INTENT,))

    def whole_log(entry):
        new_log(entry)

    def empty_log(entry):
        drop_log(entry)
        (entry / "frames.log").write_bytes(b"")

    def finish(entry):
        _row_log(entry.parents[3], entry.name)

    def take_back(entry):
        _row_log(entry.parents[3], entry.name, types=(_journal.F_INTENT, _journal.F_RIP, _journal.F_RC))

    for i, (when, change, log, want, said, note) in enumerate((
            ("before the open", shutil.rmtree, "half", 2, "is gone again", None),
            ("before the open", rename, "half", 2, "is gone again", None),
            ("before the open", replace, "half", 2, "was replaced", None),
            ("before the open", remake, "half", 2, "was replaced", None),
            ("before the open", replace_whole, "half", 2, "was replaced", None),
            ("after the open", shutil.rmtree, "half", 2, "is gone again", None),
            ("after the open", rename, "half", 1, "", None),
            ("after the open", replace, "half", 1, "", None),
            ("after the open", rename, "open", 2, "is gone again", ("without the frame",)),
            ("after the open", rename, "whole", 2, "is gone again", None),
            ("after the open", replace, "whole", 2, "was replaced", None),
            ("after the open", trade_names, "whole", 2, "was replaced", None),
            ("after the read", open_log, "half", 1, "", None),
            ("after the read", whole_log, "half", 1, "", None),
            ("after the read", empty_log, "half", 1, "", None),
            ("after the read", drop_log, "half", 1, "", None),
            ("after the read", finish, "open", 0, "", ("without the frame",)),
            ("after the read", take_back, "open", 0, "", ("without the frame",)),
            ("before the listing", drop_log_and_set_time_back, "half", 2, "was replaced or changed", None),
            ("before the listing", shutil.rmtree, "half", 2, "is gone again", None),
            ("before the listing", remake, "half", 2, "was replaced", None),
            ("before the listing", drop_log, "half", 2, "was replaced or changed", None),
            ("before the read", drop_log, "half", 2, "lost its frames.log", None),
            ("before the open", shutil.rmtree, "no", 2, "is gone again", None),
            ("after the open", shutil.rmtree, "no", 2, "is gone again", None),
            ("after the open", replace, "no", 2, "was replaced", None),
            ("after the listing", start, "no", 1, "", None),
            ("after the look at the log", start, "no", 1, "", None),
            ("after the times were read", shutil.rmtree, "no", 2, "is gone again", None),
            ("after the times were read", replace, "no", 2, "was replaced or changed", None))):
        root = _row_install(base, "moved-{}".format(i))
        entry = root / JOURNAL_REL / "txn.moved"
        if log == "no":
            entry.mkdir(parents=True)
        else:
            _row_log(root, "txn.moved", whole=log == "whole",
                     types=(_journal.F_INTENT,) if log == "open" else None)
        if change is trade_names:
            _row_log(root, "txn.other", whole=False)
        os.utime(entry, (0, 0))    # an old directory, so that one made anew differs on a coarse clock too
        left, opened = [change], []

        def act(now):
            if now == when and left:
                left.pop()(entry)

        def open_spy(jr_fd, txn_dir):
            act("before the open")
            held = real_open(jr_fd, txn_dir)
            opened.append(held)
            act("after the open")
            return held

        def stat_spy(fd):
            found = real_stat(fd)
            if fd in opened:
                act("after the times were read")
            return found

        def list_spy(held_fd, label):
            if label != "the transaction directory":
                return real_list(held_fd, label)
            act("before the listing")
            listed = real_list(held_fd, label)
            act("after the listing")
            return listed

        def look_spy(pfd, name):
            found = real_look(pfd, name)
            if name == "frames.log":
                act("after the look at the log")
            return found

        def read_spy(*args, **kwargs):
            act("before the read")
            found = real_read(*args, **kwargs)
            act("after the read")
            return found
        _journal._open_txn_beneath, _journal.read_frames = open_spy, read_spy
        _journal._listdir_fresh, _journal._lstat_at, os.fstat = list_spy, look_spy, stat_spy
        try:
            ran += _row_expect(failures, "moved transaction: {} {}, {} log".format(change.__name__, when, log),
                               root, want, (said,), note=note)
        finally:
            _journal._open_txn_beneath, _journal.read_frames = real_open, real_read
            _journal._listdir_fresh, _journal._lstat_at, os.fstat = real_list, real_look, real_stat
        if left:
            failures.append("moved transaction: the change {} {} was never made".format(change.__name__, when))
    return failures, ran


def _journal_handle_rows(base):
    """Each handle the journal leg opens is closed again: the open descriptors of this process before and
    after a call are compared (migrate._fd_leak_check). The look beneath the root, a journal that passes, one
    with a finding, and four refusals on different ways out are each a row. Returns (failures, number of
    rows run); where the descriptors cannot be listed, a row is not run, and that is said aloud."""
    import migrate
    failures, ran = [], 0

    def install(name, **log):
        root = _row_install(base, "handles-" + name)
        _row_log(root, "txn.x", **log)
        return root

    whole = install("whole")
    _write(whole / JOURNAL_REL / "txn.x" / "preimages" / "0", "old bytes\n")
    nested = install("nested")
    (nested / JOURNAL_REL / "txn.x" / "txn.y").mkdir()
    no_log = install("no-log")
    os.rename(str(no_log / JOURNAL_REL / "txn.x" / "frames.log"), str(no_log / JOURNAL_REL / "txn.x" / "other"))
    corrupt = install("corrupt", tail=b"not a frame\nnot a frame\n")
    stray = install("stray")
    (stray / JOURNAL_REL / "txn.y").write_text("not a directory\n", encoding="utf-8")
    ns = globals()
    for label, call, want in (
            ("the look beneath the root", lambda: _lstat_beneath_root(whole, JOURNAL_REL) and 0, 0),
            ("a journal that passes", lambda: run(whole), 0),
            ("a journal with a finding", lambda: run(install("half", whole=False)), 1),
            ("a missing log", lambda: run(no_log), 2),
            ("a directory beside the log", lambda: run(nested), 2),
            ("a corrupt log", lambda: run(corrupt), 2),
            ("a regular file as an entry", lambda: run(stray), 2)):
        got = []
        verdict, detail = migrate._fd_leak_check(lambda: got.append(ns["_row_outcome"](call)))
        if verdict is None:
            print("SELF-TEST NOTE: the row for the handles of {} was NOT RUN and is not counted: {}"
                  .format(label, detail))
            continue
        if verdict is not True or got[0][0] != want:
            failures.append("journal handles: {} must give {} and leave no handle open, got {}, {}"
                            .format(label, want, got[0], detail))
        ran += 1
    return failures, ran


def _crosswalk_file_rows(base):
    """The look at the crosswalk file of an otherwise clean install: nothing there is partial state, a link
    to the real file passes, and a migration directory that cannot be read is refused as that and not as
    an absent crosswalk. Returns (failures, number of rows run)."""
    failures, ran = [], 0

    missing = _row_install(base, "crosswalk-missing")
    (missing / CROSSWALK_REL).unlink()
    got, words = _row_outcome(run, missing)
    if got != 2 or "PARTIAL" not in words or "{} is absent".format(CROSSWALK_REL) not in words:
        failures.append("crosswalk file: nothing there must be called absent (exit 2), got {} {!r}"
                        .format(got, words))
    ran += 1

    linked = _row_install(base, "crosswalk-link")
    os.rename(str(linked / CROSSWALK_REL), str(linked / "crosswalk-elsewhere.toml"))
    os.symlink(str(linked / "crosswalk-elsewhere.toml"), str(linked / CROSSWALK_REL))
    got, words = _row_outcome(run, linked)
    if got != 0:
        failures.append("crosswalk file: a link to the real file must pass (0), got {} {!r}"
                        .format(got, words))
    ran += 1

    shut = _row_install(base, "crosswalk-directory-unreadable")
    os.chmod(shut / MIGRATION_REL, 0)
    try:
        if _row_denied(shut / CROSSWALK_REL, "an unreadable migration directory"):
            got, words = _row_outcome(run, shut)
            if (got != 2 or "is absent" in words
                    or "migration directory {} under".format(MIGRATION_REL) not in words):
                failures.append("crosswalk file: an unreadable migration directory must be refused as that "
                                "(exit 2), got {} {!r}".format(got, words))
            ran += 1
    finally:
        os.chmod(shut / MIGRATION_REL, 0o755)
    return failures, ran


def self_test():
    import io
    import shutil
    import tempfile
    from contextlib import redirect_stdout, redirect_stderr

    inv = [("succ.a", _SUCC_A), ("succ.b", _SUCC_B)]

    def run_quiet(root):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            try:
                return run(Path(root))
            except GateError:
                return 2

    try:
        tmp = Path(tempfile.mkdtemp(prefix="aiqt-check-crosswalk-selftest-"))
    except OSError as exc:
        print("SELF-TEST ERROR: no writable temporary directory: {}".format(exc), file=sys.stderr)
        return 2
    failures = []
    n = 0
    # A parser overflow makes tomllib raise RecursionError (a RuntimeError,
    # not a ValueError); _load_toml must still refuse with GateError (exit 2) carrying the overflow.
    # The overflow is INJECTED (tomllib.loads and tomllib.load raise RecursionError on a marked, otherwise valid
    # input) rather than provoked by a deeply nested body: the depth at which tomllib overflows is an
    # interpreter limit, so a fixed body overflows under one recursion limit and parses (or trips an unrelated
    # refusal) under another.
    deep = tmp / "deep-nesting.toml"
    deep.write_text("deep = 1  # injected-overflow\n", encoding="utf-8")
    real_loads, real_load = tomllib.loads, tomllib.load

    def overflowing_loads(text, **kwargs):
        if "injected-overflow" in text:
            raise RecursionError("injected parser overflow")
        return real_loads(text, **kwargs)

    tomllib.loads = overflowing_loads
    tomllib.load = lambda fp, **kwargs: overflowing_loads(fp.read().decode("utf-8"), **kwargs)
    try:
        _load_toml(deep)
        failures.append("a TOML parser overflow must be refused (exit 2)")
    except GateError as exc:
        if "injected parser overflow" not in str(exc):
            failures.append("a TOML parser overflow was refused without its finding ({})".format(exc))
    except RecursionError:
        failures.append("a TOML parser overflow let a bare RecursionError escape _load_toml (exit 2 expected)")
    finally:
        tomllib.loads, tomllib.load = real_loads, real_load
    try:
        # Clean one-to-one, fold, split all PASS.
        for label, kw in (("one-to-one", {}), ("fold", {"fold": True}), ("split", {"split": True})):
            text, p1, p2, s1, s2 = _clean_crosswalk(**kw)
            root = _build_install(tmp / ("clean-" + label), text, [_LEGACY_ONE, _LEGACY_TWO], inv)
            if run_quiet(root) != 0:
                failures.append("clean {} expected PASS (0)".format(label))
            n += 1

        base_text, p1, p2, s1, s2 = _clean_crosswalk()

        # TOTAL absence -> NA (0); PARTIAL (migration dir, no crosswalk) -> 2.
        na = tmp / "na"
        na.mkdir()
        if run_quiet(na) != 0:
            failures.append("total absence expected NA (0)")
        partial = tmp / "partial"
        (partial / MIGRATION_REL).mkdir(parents=True)
        if run_quiet(partial) != 2:
            failures.append("partial migration state expected exit 2")
        n += 2

        def broken(mutator, expect=1):
            text = mutator(base_text)
            root = _build_install(tmp / ("bad{}".format(n)), text, [_LEGACY_ONE, _LEGACY_TWO], inv)
            return run_quiet(root) == expect

        # Wrong archive hash: tamper an archived payload after capture -> archive mismatch (1).
        tampered_root = _build_install(tmp / "tamper", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv,
                                       tamper=s1)
        if run_quiet(tampered_root) != 1:
            failures.append("a tampered archived payload expected FAIL (1)")
        n += 1

        checks = [
            ("span/text disagreement",
             lambda t: t.replace('canonical-text = "{}"'.format(_LEGACY_ONE),
                                  'canonical-text = "text not in the archived bytes"', 1)),
            ("source-digest mismatch",
             lambda t: t.replace('source-digest = "{}"'.format(s1),
                                 'source-digest = "{}"'.format("0" * 64), 1)),
            ("unmapped predecessor",
             lambda t: t.replace('[[mapping]]\npredecessor-clause-id = "{}"'.format(p2),
                                 '[[mapping]]\npredecessor-clause-id = "unused.x"', 1)),
            ("unresolvable successor",
             lambda t: t.replace('successor-clause-id = "succ.a"',
                                 'successor-clause-id = "ghost.z"', 1)),
            ("non-verbatim quote",
             lambda t: t.replace('successor-quote = "{}"'.format(_SUCC_A),
                                 'successor-quote = "a quote that is not present"', 1)),
            ("same-author reviewer",
             lambda t: t.replace('reviewer = "dave"', 'reviewer = "carol"')),
            ("same-family reviewer",
             lambda t: t.replace('reviewer-family = "gemini"', 'reviewer-family = "claude"')),
            ("missing semantic verdict",
             lambda t: t.replace('semantic-verdict = "equal-or-stronger"', 'semantic-verdict = ""')),
            ("missing completeness review",
             lambda t: t.replace('verdict = "complete"', 'verdict = "partial"')),
            ("bad 8.3 predecessor id",
             lambda t: t.replace('clause-id = "{}"'.format(p1), 'clause-id = "notpre.1"')),
            # C3: an 8.3 id ending in a trailing LF passes `$` (which matches before a final newline) yet is
            # malformed. With a CONSISTENT LF across the predecessor row, its archive predecessor-clause-ids,
            # and its mapping, every membership check still resolves, so ONLY the fullmatch shape leg catches
            # it; a plain match() would let it through (exit 0). tomllib parses the `\n` escape as a newline.
            ("trailing-LF 8.3 predecessor id",
             lambda t: t.replace(p1 + '"', p1 + '\\n"')),
            # A missing or out-of-range predecessor span (both would PASS the old substring check).
            ("missing predecessor span",
             lambda t: t.replace('start-line = 1\nend-line = 1\n', '', 1)),
            ("out-of-range predecessor span",
             lambda t: t.replace('start-line = 1\nend-line = 1', 'start-line = 5\nend-line = 9', 1)),
            # An omitted identity field must FAIL the floor before any distinctness check.
            ("omitted mapping author",
             lambda t: t.replace('author = "carol"\n', '', 1)),
            ("omitted mapping author-family",
             lambda t: t.replace('author-family = "claude"\n', '', 1)),
            ("omitted mapping reviewer-family",
             lambda t: t.replace('reviewer-family = "gemini"\n', '', 1)),
            ("omitted completeness enumerator-family",
             lambda t: t.replace('enumerator-family = "claude"\n', '', 1)),
            # A mapping citing a nonexistent predecessor fails referential integrity (the other
            # direction from zero-unmapped; every real predecessor here stays mapped).
            ("mapping cites nonexistent predecessor",
             lambda t: t + ('\n[[mapping]]\npredecessor-clause-id = "pre-ffffffffffff.9"\n'
                            'successor-clause-id = "succ.a"\nsuccessor-quote = "{}"\nauthor = "carol"\n'
                            'author-family = "claude"\nsemantic-verdict = "equal-or-stronger"\n'
                            'rationale = "x"\nreviewer = "dave"\nreviewer-family = "gemini"\n'
                            'reviewed-utc = "2026-08-26T00:00:00Z"\n'.format(_SUCC_A))),
        ]
        for label, mut in checks:
            root = _build_install(tmp / ("bad-" + label.replace("/", "_").replace(" ", "_")),
                                  mut(base_text), [_LEGACY_ONE, _LEGACY_TWO], inv)
            if run_quiet(root) != 1:
                failures.append("{} expected FAIL (1)".format(label))
            n += 1

        # Over a MULTI-LINE archived file, a canonical-text that is PRESENT in the file but NOT at
        # the declared whole-line span FAILs (the tightened window, not a mere substring); the same text at
        # its CORRECT span PASSes. This is the case the old substring check let through.
        multi = "First line of the legacy rule.\nSecond obligation line here.\nThird trailing line.\n"
        msha = _sha(multi)
        mp = "pre-{}.1".format(msha[:12])

        def _span_crosswalk(start, end):
            rows = ['schema-version = 1', '',
                    '[enumeration-review]', 'enumerator = "ann"', 'enumerator-family = "claude"',
                    'verdict = "complete"', 'rationale = "x"', 'reviewer = "bob"',
                    'reviewer-family = "codex"', 'reviewed-utc = "2026-08-26T00:00:00Z"', '',
                    '[[archive-file]]', 'legacy-path = "m.md"', 'archive-sha256 = "{}"'.format(msha),
                    'size = {}'.format(len(multi.encode())), 'owner = 0',
                    'predecessor-clause-ids = ["{}"]'.format(mp), '',
                    '[[predecessor]]', 'clause-id = "{}"'.format(mp),
                    'archive-sha256 = "{}"'.format(msha),
                    'start-line = {}'.format(start), 'end-line = {}'.format(end),
                    'canonical-text = "Second obligation line here."',
                    'source-digest = "{}"'.format(msha), '',
                    '[[mapping]]', 'predecessor-clause-id = "{}"'.format(mp),
                    'successor-clause-id = "succ.a"', 'successor-quote = "{}"'.format(_SUCC_A),
                    'author = "carol"', 'author-family = "claude"',
                    'semantic-verdict = "equal-or-stronger"', 'rationale = "x"', 'reviewer = "dave"',
                    'reviewer-family = "gemini"', 'reviewed-utc = "2026-08-26T00:00:00Z"', '']
            return "\n".join(rows) + "\n"

        bad_span = _build_install(tmp / "span-mismatch", _span_crosswalk(1, 1), [multi], inv)
        if run_quiet(bad_span) != 1:
            failures.append("canonical-text present but NOT at the declared span expected FAIL (1)")
        n += 1
        ok_span = _build_install(tmp / "span-ok", _span_crosswalk(2, 2), [multi], inv)
        if run_quiet(ok_span) != 0:
            failures.append("a correct declared whole-line span expected PASS (0)")
        n += 1

        # A pointer disagreement is a WARNING, not a finding: still PASS (0).
        ptext = base_text + ('\n[[pointer-hint]]\npredecessor-clause-id = "{}"\n'
                             'expected-successor-ids = ["succ.b"]\ncoverage = ""\ncarrier = "body"\n'
                             .format(p1))
        proot = _build_install(tmp / "pointer", ptext, [_LEGACY_ONE, _LEGACY_TWO], inv)
        if run_quiet(proot) != 0:
            failures.append("a disagreeing pointer must not change the verdict (expected PASS 0)")
        n += 1

        # Malformed TOML -> exit 2.
        malformed = _build_install(tmp / "malformed", "schema-version = 1\n[[mapping\n",
                                   [_LEGACY_ONE, _LEGACY_TWO], inv)
        if run_quiet(malformed) != 2:
            failures.append("malformed crosswalk TOML expected exit 2")
        n += 1

        # C5: an empty archive-sha256 (with an empty source-digest) BYPASSED the old span gate ("" == "");
        # it now FAILs. Target only the p1 predecessor row (clause-id is unique to it).
        def _c5(mut):
            root = _build_install(tmp / ("c5-{}".format(n)), mut(base_text), [_LEGACY_ONE, _LEGACY_TWO], inv)
            return run_quiet(root)

        empty_sha = (base_text
                     .replace('clause-id = "{}"\narchive-sha256 = "{}"'.format(p1, s1),
                              'clause-id = "{}"\narchive-sha256 = ""'.format(p1))
                     .replace('source-digest = "{}"'.format(s1), 'source-digest = ""'))
        if _c5(lambda _t: empty_sha) != 1:
            failures.append("C5: an empty archive-sha256 must FAIL (span gate never bypassed by '' == '')")
        n += 1
        # uppercase sha: not a 64-hex LOWERCASE value -> FAIL (old code reached an unreadable payload).
        upper_sha = (base_text
                     .replace('clause-id = "{}"\narchive-sha256 = "{}"'.format(p1, s1),
                              'clause-id = "{}"\narchive-sha256 = "{}"'.format(p1, s1.upper()))
                     .replace('source-digest = "{}"'.format(s1), 'source-digest = "{}"'.format(s1.upper())))
        if _c5(lambda _t: upper_sha) != 1:
            failures.append("C5: an uppercase archive-sha256 must FAIL (64-hex lowercase required)")
        n += 1
        # a predecessor whose hash is NOT listed in any [[archive-file]] row FAILs bidirectional resolution.
        not_in_archive = base_text.replace('predecessor-clause-ids = ["{}"]'.format(p1),
                                            'predecessor-clause-ids = ["pre-000000000000.9"]')
        if _c5(lambda _t: not_in_archive) != 1:
            failures.append("C5: a predecessor hash not listed in [[archive-file]] must FAIL")
        n += 1

        # C5 (claude N2): a trailing-newline PHANTOM end-line (end-line addressing the empty element a
        # terminating LF produces, beyond the file's real content lines) FAILs; the correct in-range span
        # passes. The old split-on-LF window let end-line = content+1 address that phantom.
        phantom = "Alpha\nBeta\n"                          # 2 content lines + terminating LF -> phantom "" 3rd
        phsha = _sha(phantom)
        php = "pre-{}.1".format(phsha[:12])

        def _phantom_crosswalk(end, canonical):
            rows = ['schema-version = 1', '',
                    '[enumeration-review]', 'enumerator = "ann"', 'enumerator-family = "claude"',
                    'verdict = "complete"', 'rationale = "x"', 'reviewer = "bob"',
                    'reviewer-family = "codex"', 'reviewed-utc = "2026-08-26T00:00:00Z"', '',
                    '[[archive-file]]', 'legacy-path = "p.md"', 'archive-sha256 = "{}"'.format(phsha),
                    'size = {}'.format(len(phantom.encode())), 'owner = 0',
                    'predecessor-clause-ids = ["{}"]'.format(php), '',
                    '[[predecessor]]', 'clause-id = "{}"'.format(php),
                    'archive-sha256 = "{}"'.format(phsha),
                    'start-line = 1', 'end-line = {}'.format(end),
                    'canonical-text = "{}"'.format(canonical),
                    'source-digest = "{}"'.format(phsha), '',
                    '[[mapping]]', 'predecessor-clause-id = "{}"'.format(php),
                    'successor-clause-id = "succ.a"', 'successor-quote = "{}"'.format(_SUCC_A),
                    'author = "carol"', 'author-family = "claude"',
                    'semantic-verdict = "equal-or-stronger"', 'rationale = "x"', 'reviewer = "dave"',
                    'reviewer-family = "gemini"', 'reviewed-utc = "2026-08-26T00:00:00Z"', '']
            return "\n".join(rows) + "\n"

        bad_phantom = _build_install(tmp / "phantom-bad", _phantom_crosswalk(3, "Alpha\\nBeta\\n"),
                                     [phantom], inv)
        if run_quiet(bad_phantom) != 1:
            failures.append("C5: a phantom trailing-newline end-line expected FAIL (1)")
        n += 1
        ok_phantom = _build_install(tmp / "phantom-ok", _phantom_crosswalk(2, "Alpha\\nBeta"),
                                    [phantom], inv)
        if run_quiet(ok_phantom) != 0:
            failures.append("C5: a correct in-range end-line expected PASS (0)")
        n += 1

        # C6: whitespace-only and non-string identity fields FAIL (they passed vacuously before); a
        # stripped-identical reviewer collides with the author. Valid rows still pass (covered by clean).
        for label, mut in (
                ("whitespace mapping author",
                 lambda t: t.replace('author = "carol"', 'author = " "')),
                ("non-string mapping author",
                 lambda t: t.replace('author = "carol"', 'author = 5')),
                ("stripped-identical reviewer",
                 lambda t: t.replace('reviewer = "dave"', 'reviewer = " carol "')),
                ("whitespace completeness enumerator",
                 lambda t: t.replace('enumerator = "ann"', 'enumerator = " "'))):
            root = _build_install(tmp / ("c6-" + label.replace(" ", "_")), mut(base_text),
                                  [_LEGACY_ONE, _LEGACY_TWO], inv)
            if run_quiet(root) != 1:
                failures.append("C6: {} expected FAIL (1)".format(label))
            n += 1

        # C7: a COMPLETE journal transaction must cover a WHOLE crosswalk component. A whole-component txn
        # PASSes; a partial (subset) membership or an unknown unit FAILs the 9.1 leg.
        def _write_journal_txn(root, name, header):
            td = root / JOURNAL_REL / name
            td.mkdir(parents=True, exist_ok=True)
            _jr = _journal.open_journal_root_from_path(root, JOURNAL_REL)
            try:
                _journal.publish(_jr, td, _journal.F_INTENT, {"txn": name, "header": header, "ops": []})
                _journal.publish(_jr, td, _journal.F_COMPLETE, {"txn": name})
            finally:
                os.close(_jr)

        c7ok = _build_install(tmp / "c7-ok", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        groups7 = components(_load_toml(c7ok / CROSSWALK_REL))
        ukey = sorted(groups7)[0]
        wpreds = sorted({m["predecessor-clause-id"] for m in groups7[ukey]})
        wsuccs = sorted({m["successor-clause-id"] for m in groups7[ukey]})
        _write_journal_txn(c7ok, "txn.ok", {"unit": ukey, "kind": "cutover",
                                            "component-predecessors": wpreds,
                                            "component-successors": wsuccs})
        if run_quiet(c7ok) != 0:
            failures.append("C7: a whole-component cutover expected PASS (0)")
        n += 1
        c7part = _build_install(tmp / "c7-partial", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        _write_journal_txn(c7part, "txn.partial", {"unit": ukey, "kind": "cutover",
                                                   "component-predecessors": wpreds[:1],
                                                   "component-successors": wsuccs})
        if run_quiet(c7part) != 1:
            failures.append("C7: a partial-component (missing predecessor) cutover expected FAIL (1)")
        n += 1
        # Full predecessor set but a MISSING successor also FAILs (successors gated too).
        c7succ = _build_install(tmp / "c7-succ", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        _write_journal_txn(c7succ, "txn.succ", {"unit": ukey, "kind": "cutover",
                                                "component-predecessors": wpreds,
                                                "component-successors": wsuccs[:-1]})
        if run_quiet(c7succ) != 1:
            failures.append("a cutover omitting a component successor expected FAIL (1)")
        n += 1
        # A non-list component-successors header fails closed as a clean finding via the
        # type-checked equality (without the _is_str_list guard, sorted() on a non-list would crash).
        c7type = _build_install(tmp / "c7-type", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        _write_journal_txn(c7type, "txn.type", {"unit": ukey, "kind": "cutover",
                                                "component-predecessors": wpreds,
                                                "component-successors": 5})
        if run_quiet(c7type) != 1:
            failures.append("a non-list component-successors header expected FAIL (1)")
        n += 1
        c7unk = _build_install(tmp / "c7-unknown", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        _write_journal_txn(c7unk, "txn.unknown", {"unit": "not-a-component", "kind": "cutover",
                                                  "component-predecessors": [], "component-successors": []})
        if run_quiet(c7unk) != 1:
            failures.append("C7: an unknown-unit cutover expected FAIL (1)")
        n += 1
        # C2 in check_unit_coverage: a mismatched-txn terminal journal fails closed (exit 2),
        # routed through the same validated classification the engine uses, not a bare COMPLETE acceptance.
        c7mm = _build_install(tmp / "c7-mismatch", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        mmtd = c7mm / JOURNAL_REL / "txn.mismatch"
        mmtd.mkdir(parents=True, exist_ok=True)
        _mmjr = _journal.open_journal_root_from_path(c7mm, JOURNAL_REL)
        try:
            _journal.publish(_mmjr, mmtd, _journal.F_INTENT,
                             {"txn": "A", "header": {"unit": ukey, "kind": "cutover",
                              "component-predecessors": wpreds, "component-successors": wsuccs}, "ops": []})
            _journal.publish(_mmjr, mmtd, _journal.F_COMPLETE, {"txn": "B"})
        finally:
            os.close(_mmjr)
        if run_quiet(c7mm) != 2:
            failures.append("a mismatched-txn terminal must fail the coverage leg closed (exit 2)")
        n += 1
        # A completed NON-cutover terminal (kind != cutover) is NOT mis-gated as a cutover; it is
        # simply not coverage-gated, so a whole-component real cutover alongside it still PASSes.
        c7nc = _build_install(tmp / "c7-noncutover", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        _write_journal_txn(c7nc, "txn.other", {"unit": "irrelevant", "kind": "un-adopt",
                                               "component-predecessors": [], "component-successors": []})
        _write_journal_txn(c7nc, "txn.real", {"unit": ukey, "kind": "cutover",
                                              "component-predecessors": wpreds,
                                              "component-successors": wsuccs})
        if run_quiet(c7nc) != 0:
            failures.append("a non-cutover terminal must not be mis-gated (real cutover PASSes)")
        n += 1

        # A non-dict row container is a GateError (exit 2), never an uncaught AttributeError.
        badrow = _build_install(tmp / "badrow", 'schema-version = 1\narchive-file = ["x"]\n',
                                [_LEGACY_ONE, _LEGACY_TWO], inv)
        if run_quiet(badrow) != 2:
            failures.append("a non-dict archive-file row expected exit 2")
        n += 1

        # a NON-STRING scalar successor-quote (e.g. an integer) must become a controlled GateError (exit 2),
        # never an uncaught TypeError at the substring membership `q not in canonical-text`.
        nonstr_q = base_text.replace('successor-quote = "{}"'.format(_SUCC_A), 'successor-quote = 5', 1)
        if run_quiet(_build_install(tmp / "nonstr-quote", nonstr_q, [_LEGACY_ONE, _LEGACY_TWO], inv)) != 2:
            failures.append("a non-string successor-quote must fail closed (exit 2), not TypeError-crash")
        n += 1

        # C5 type floor: a STRING predecessor-clause-ids (not a list) fails CLOSED (exit 2), so a
        # bare "pre-<prefix>.1" can never satisfy the bidirectional membership check as a substring.
        str_pcids = base_text.replace('predecessor-clause-ids = ["{}"]'.format(p1),
                                      'predecessor-clause-ids = "{}"'.format(p1))
        if run_quiet(_build_install(tmp / "c5-str-pcids", str_pcids, [_LEGACY_ONE, _LEGACY_TWO], inv)) != 2:
            failures.append("a non-list predecessor-clause-ids must fail closed (exit 2)")
        n += 1
        # A PHANTOM id in the archive-file row (one no [[predecessor]] declares) fails the exact-set
        # equality; a MISSING id (a predecessor declaring the hash but absent from the row) fails too.
        phantom_id = base_text.replace('predecessor-clause-ids = ["{}"]'.format(p1),
                                       'predecessor-clause-ids = ["{}", "pre-000000000000.9"]'.format(p1))
        if run_quiet(_build_install(tmp / "c5-phantom", phantom_id, [_LEGACY_ONE, _LEGACY_TWO], inv)) != 1:
            failures.append("a phantom archive-file predecessor-clause-id must FAIL (1)")
        n += 1
        missing_id = base_text.replace('predecessor-clause-ids = ["{}"]'.format(p1),
                                       'predecessor-clause-ids = []')
        if run_quiet(_build_install(tmp / "c5-missing", missing_id, [_LEGACY_ONE, _LEGACY_TWO], inv)) != 1:
            failures.append("an archive-file row missing a declared predecessor id must FAIL (1)")
        n += 1
        # An archive-file row missing the 8.2-required owner FAILs; a wrong recorded size FAILs.
        no_owner = base_text.replace('owner = 0\n', '', 1)
        if run_quiet(_build_install(tmp / "c6-no-owner", no_owner, [_LEGACY_ONE, _LEGACY_TWO], inv)) != 1:
            failures.append("an archive-file row with no owner must FAIL (1)")
        n += 1
        bad_size = base_text.replace('size = {}'.format(len(_LEGACY_ONE.encode())), 'size = 999999', 1)
        if run_quiet(_build_install(tmp / "c6-bad-size", bad_size, [_LEGACY_ONE, _LEGACY_TWO], inv)) != 1:
            failures.append("an archive-file recorded size that mismatches the payload must FAIL (1)")
        n += 1

        # NA proves STRUCTURAL absence. A BROKEN SYMLINK where .aiqt/migration is expected is a
        # cannot-evaluate, not absence, so it fails closed (exit 2), never NA.
        brk = tmp / "brokenlink"
        (brk / ".aiqt").mkdir(parents=True)
        os.symlink(str(brk / "nonexistent-target"), str(brk / MIGRATION_REL))
        if run_quiet(brk) != 2:
            failures.append("a broken symlink at .aiqt/migration must fail closed (exit 2, never NA)")
        n += 1

        # G7: the 7.2 tight window is an exact-ONCE SUBSTRING beginning on start-line and ending on end-line,
        # NOT the whole window. A canonical-text that shares its first/last line with markdown (a heading
        # prefix) is a valid substring and PASSes (the regression the '== window' check wrongly REJECTED);
        # zero or two occurrences FAIL; a loose (not-tight) window FAILs.
        g7file = "## The retention obligation\nThe system MUST retain every record.\n"
        g7sha = _sha(g7file)
        g7p = "pre-{}.1".format(g7sha[:12])

        def _g7_crosswalk(start, end, canonical):
            rows = ['schema-version = 1', '',
                    '[enumeration-review]', 'enumerator = "ann"', 'enumerator-family = "claude"',
                    'verdict = "complete"', 'rationale = "x"', 'reviewer = "bob"',
                    'reviewer-family = "codex"', 'reviewed-utc = "2026-08-26T00:00:00Z"', '',
                    '[[archive-file]]', 'legacy-path = "g.md"', 'archive-sha256 = "{}"'.format(g7sha),
                    'size = {}'.format(len(g7file.encode())), 'owner = 0',
                    'predecessor-clause-ids = ["{}"]'.format(g7p), '',
                    '[[predecessor]]', 'clause-id = "{}"'.format(g7p),
                    'archive-sha256 = "{}"'.format(g7sha),
                    'start-line = {}'.format(start), 'end-line = {}'.format(end),
                    'canonical-text = "{}"'.format(canonical),
                    'source-digest = "{}"'.format(g7sha), '',
                    '[[mapping]]', 'predecessor-clause-id = "{}"'.format(g7p),
                    'successor-clause-id = "succ.a"', 'successor-quote = "{}"'.format(_SUCC_A),
                    'author = "carol"', 'author-family = "claude"',
                    'semantic-verdict = "equal-or-stronger"', 'rationale = "x"', 'reviewer = "dave"',
                    'reviewer-family = "gemini"', 'reviewed-utc = "2026-08-26T00:00:00Z"', '']
            return "\n".join(rows) + "\n"

        # a substring that DROPS the '## ' heading prefix: begins mid start-line, ends on end-line -> PASS.
        g7_sub = "The retention obligation\\nThe system MUST retain every record."
        g7ok = _build_install(tmp / "g7-substring-ok", _g7_crosswalk(1, 2, g7_sub), [g7file], inv)
        if run_quiet(g7ok) != 0:
            failures.append("G7: a canonical-text substring beginning on start-line and ending on end-line "
                            "must PASS (0)")
        n += 1
        # a not-tight window (canonical entirely on line 2, but start-line declared 1) -> FAIL.
        g7loose = _build_install(tmp / "g7-loose", _g7_crosswalk(1, 2, "The system MUST retain every record."),
                                 [g7file], inv)
        if run_quiet(g7loose) != 1:
            failures.append("G7: a loose window (canonical not beginning on start-line) must FAIL (1)")
        n += 1
        # two occurrences within the window -> ambiguous -> FAIL.
        g7twice = "AA\nAA\n"
        g7twsha = _sha(g7twice)
        g7twp = "pre-{}.1".format(g7twsha[:12])

        def _g7_twice(canonical):
            rows = ['schema-version = 1', '',
                    '[enumeration-review]', 'enumerator = "ann"', 'enumerator-family = "claude"',
                    'verdict = "complete"', 'rationale = "x"', 'reviewer = "bob"',
                    'reviewer-family = "codex"', 'reviewed-utc = "2026-08-26T00:00:00Z"', '',
                    '[[archive-file]]', 'legacy-path = "t.md"', 'archive-sha256 = "{}"'.format(g7twsha),
                    'size = {}'.format(len(g7twice.encode())), 'owner = 0',
                    'predecessor-clause-ids = ["{}"]'.format(g7twp), '',
                    '[[predecessor]]', 'clause-id = "{}"'.format(g7twp),
                    'archive-sha256 = "{}"'.format(g7twsha),
                    'start-line = 1', 'end-line = 2', 'canonical-text = "{}"'.format(canonical),
                    'source-digest = "{}"'.format(g7twsha), '',
                    '[[mapping]]', 'predecessor-clause-id = "{}"'.format(g7twp),
                    'successor-clause-id = "succ.a"', 'successor-quote = "{}"'.format(_SUCC_A),
                    'author = "carol"', 'author-family = "claude"',
                    'semantic-verdict = "equal-or-stronger"', 'rationale = "x"', 'reviewer = "dave"',
                    'reviewer-family = "gemini"', 'reviewed-utc = "2026-08-26T00:00:00Z"', '']
            return "\n".join(rows) + "\n"

        g7two = _build_install(tmp / "g7-twice", _g7_twice("AA"), [g7twice], inv)
        if run_quiet(g7two) != 1:
            failures.append("G7: a canonical-text occurring more than once in the window must FAIL (1)")
        n += 1

        # G8: an archived payload that is a SYMLINK (to external, matching bytes) is refused (exit 2); a
        # target-following read would have accepted the redirectable bytes.
        g8 = _build_install(tmp / "g8-symlink", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        g8payload = g8 / ARCHIVE_REL / s1 / "payload"
        g8ext = tmp / "g8-external-bytes"
        g8ext.write_text(_LEGACY_ONE, encoding="utf-8")     # matching bytes, so a following read would pass
        g8payload.unlink()
        os.symlink(str(g8ext), str(g8payload))
        if run_quiet(g8) != 2:
            failures.append("G8: a symlinked archived payload must be refused (exit 2, no-follow)")
        n += 1

        # G8 ANCESTOR: a symlinked .aiqt ANCESTOR (its target holding the real, matching archive) redirects
        # the whole archive; a target-following read would PASS (the presence lstats resolve through the
        # link and the moved bytes match). The no-follow ANCESTOR walk from the install root refuses it, so
        # the gate fails closed (exit 2), never a silent clean PASS on bytes reached through the link.
        g8anc = _build_install(tmp / "g8-ancestor", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        g8anc_real = tmp / "g8-ancestor-real-aiqt"
        shutil.move(str(g8anc / ".aiqt"), str(g8anc_real))
        os.symlink(str(g8anc_real), str(g8anc / ".aiqt"))
        if run_quiet(g8anc) != 2:
            failures.append("G8: a symlinked .aiqt ancestor must be refused (exit 2, no-follow ancestor walk)")
        n += 1

        # D5: successor-inventory self-consistency (cheap part). A DUPLICATE clause-id FAILs; a malformed
        # declared span or source-digest FAILs. (The pinned-release binding is disclosed, not gated.)
        dupinv = _build_install(tmp / "d5-dup", base_text, [_LEGACY_ONE, _LEGACY_TWO],
                                inv + [("succ.a", _SUCC_A)])
        if run_quiet(dupinv) != 1:
            failures.append("D5: a duplicate successor-inventory clause-id must FAIL (1)")
        n += 1
        d5span = _build_install(tmp / "d5-span", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        _write(d5span / INVENTORY_REL,
               'schema-version = 1\n\n[[clause]]\nclause-id = "succ.a"\n'
               'canonical-text = "{}"\nstart-line = 5\nend-line = 2\n\n[[clause]]\nclause-id = "succ.b"\n'
               'canonical-text = "{}"\n'.format(_SUCC_A.replace('"', '\\"'), _SUCC_B.replace('"', '\\"')))
        if run_quiet(d5span) != 1:
            failures.append("D5: a malformed successor-inventory source span must FAIL (1)")
        n += 1
        d5dig = _build_install(tmp / "d5-digest", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        _write(d5dig / INVENTORY_REL,
               'schema-version = 1\n\n[[clause]]\nclause-id = "succ.a"\n'
               'canonical-text = "{}"\nsource-digest = "NOTHEX"\n\n[[clause]]\nclause-id = "succ.b"\n'
               'canonical-text = "{}"\n'.format(_SUCC_A.replace('"', '\\"'), _SUCC_B.replace('"', '\\"')))
        if run_quiet(d5dig) != 1:
            failures.append("D5: a malformed successor-inventory source-digest must FAIL (1)")
        n += 1
        # H1: a successor-inventory source-digest ending in a trailing LF passes `$` (which matches before a
        # final newline) yet is a malformed 64-hex shape; ONLY fullmatch catches it (a plain match() would
        # let it through, exit 0). Alongside the existing trailing-LF 8.3-id case. tomllib parses `\n` as a
        # real newline. Every other row is clean, so the digest shape is the sole finding.
        d5lf = _build_install(tmp / "d5-digest-lf", base_text, [_LEGACY_ONE, _LEGACY_TWO], inv)
        _write(d5lf / INVENTORY_REL,
               'schema-version = 1\n\n[[clause]]\nclause-id = "succ.a"\n'
               'canonical-text = "{}"\nsource-digest = "{}\\n"\n\n[[clause]]\nclause-id = "succ.b"\n'
               'canonical-text = "{}"\n'.format(_SUCC_A.replace('"', '\\"'), "0" * 64,
                                                _SUCC_B.replace('"', '\\"')))
        if run_quiet(d5lf) != 1:
            failures.append("H1: a trailing-LF successor-inventory source-digest must FAIL (fullmatch, "
                            "not match); a plain match() would let it through")
        n += 1

        # D6: structural completeness. A crosswalk present with the ARCHIVE structurally ABSENT is PARTIAL
        # state and fails closed (exit 2), even when the crosswalk carries only an enumeration-review and no
        # rows (which reached PASS before: an empty-migration fail-open).
        d6 = tmp / "d6-partial"
        (d6 / MIGRATION_REL).mkdir(parents=True)
        _write(d6 / CROSSWALK_REL,
               'schema-version = 1\n\n[enumeration-review]\nenumerator = "ann"\nenumerator-family = "claude"\n'
               'verdict = "complete"\nrationale = "x"\nreviewer = "bob"\nreviewer-family = "codex"\n'
               'reviewed-utc = "2026-08-26T00:00:00Z"\n')
        _write(d6 / INVENTORY_REL, 'schema-version = 1\n')   # note: no .aiqt/archive, no pin
        if run_quiet(d6) != 2:
            failures.append("D6: a crosswalk with the archive structurally absent must fail closed (exit 2)")
        n += 1

        # (fold) a NON-STRING predecessor clause-id fails CLOSED (GateError), never an uncaught TypeError
        # inside PRED_ID_RE.fullmatch or the hashable `seen` membership test.
        try:
            check_predecessors({"predecessor": [{"clause-id": 123, "archive-sha256": "0" * 64}]}, tmp)
            failures.append("fold: a non-string predecessor clause-id must fail closed (GateError)")
        except GateError:
            pass
        n += 1

        # (fold) a NON-LIST pointer-hint expected-successor-ids fails CLOSED (GateError), never a TypeError
        # from set() over a non-iterable (or a silent character-set from a bare string).
        try:
            pointer_warnings({"pointer-hint": [{"predecessor-clause-id": "pre-abc.1",
                                                "expected-successor-ids": 5}]})
            failures.append("fold: a non-list pointer expected-successor-ids must fail closed (GateError)")
        except GateError:
            pass
        n += 1

        # What stands at the journal path: anything but a real directory or nothing at all is refused.
        path_failures, path_runs = _journal_path_rows(tmp / "journal-path")
        failures.extend(path_failures)
        n += path_runs

        # The entries of the journal, what the transaction directories hold, and the look at the crosswalk file.
        for rows, name in ((_journal_entry_rows, "journal-entry"), (_transaction_log_rows, "transaction-log"),
                           (_beside_log_rows, "beside-log"), (_fault_rows, "fault"), (_lock_name_rows, "lock-name"), (_moved_transaction_rows, "moved-transaction"),
                           (_journal_handle_rows, "journal-handle"), (_crosswalk_file_rows, "crosswalk-file")):
            row_failures, row_runs = rows(tmp / name)
            failures.extend(row_failures)
            n += row_runs

        # #378: the representative _close_fd_yielding site, each vector green and red under its flip.
        close_failures, close_runs = _journal._st_close_check(vars(_journal), _close_vectors(tmp / "close"))
        failures.extend(close_failures)
        n += close_runs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print("SELF-TEST FAIL:")
        for f in failures:
            print("  - " + f)
        return 1
    print("SELF-TEST PASS: clean one-to-one, fold, and split crosswalks pass across {} scenarios; a "
          "tampered archive, a span/text or source-digest disagreement, an unmapped predecessor, an "
          "unresolvable successor, a non-verbatim quote, a same-author or same-family verdict, a missing "
          "completeness review, and a malformed 8.3 id each FAIL; a disagreeing pointer is a warning that "
          "changes no verdict; malformed TOML and partial migration state fail closed (exit 2) while "
          "total absence is NA.".format(n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
