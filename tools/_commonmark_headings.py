#!/usr/bin/env python3
"""Project-owned CommonMark heading recognition for the OPF changelog gate (U5).

This is the NARROW adapter over the vendored Marko 2.2.4 parser (tools/_vendor/marko/). It answers exactly
one question: which top-level (direct-child-of-Document) CommonMark level-2 headings does a changelog carry,
and where does each begin. The changelog gate, `_opf_changelog._changelog_entries`, asks it of the copy under
opf/tools/; under tools/ only tools/selftest_commonmark_headings.py asks it. Two other files use other parts
of this copy: tools/selftest_commonmark_conformance.py its loader, and tools/_input_declarations.py its check
of the vendored folder and its bytecode switch (no_bytecode_written). It replaces the bespoke line scanner
and its documented incomplete fenced-code approximation that used to live in `_opf_changelog.py`, so a `## `
that merely looks like an entry heading,
one inside a fenced or indented code block, an HTML block, a block quote, or a list, is no longer mistaken for
an entry boundary, and a real top-level H2 (ATX or setext) is not missed.

Design (from the settled tri-family plan; parse-only, import-pinned, fail-closed):

  - Marko is imported ONLY from the vendored tree. At first use the adapter asserts the resolved marko module
    path is under tools/_vendor/ (an absolute-path containment check, not a name check) AND that
    marko.__version__ is exactly 2.2.4, and it applies the same absolute-path check to the two submodules it
    explicitly imports (marko.block, marko.parser). The check validates each module's REPORTED file path
    (module.__file__), so an ambient install taking precedence over the root package, and an import hook that
    supplies one of those three checked modules from an external true path, are caught: a mismatch is a
    fail-closed HeadingScanError, never a silent fallback. tools/_vendor is made importable deterministically
    from THIS file's own location (an explicit front-inserted absolute path derived from __file__, never the
    CWD). Coverage is BOUNDED to those three modules: the other parse-path submodules (marko.inline,
    inline_parser, patterns, element, helpers, source) are not individually origin-checked; absent an
    in-process import hook they are pinned by construction, resolved from the verified vendored package's own
    __path__ rather than sys.path. Because __file__ is self-reported and a meta-path hook runs ahead of that
    __path__ resolution, the check does NOT defend against a malicious loader that FORGES a vendored __file__,
    that supplies an unchecked submodule from an external path, or an in-process attacker who patches this
    adapter's own code or sys.modules; all are interpreter compromise, outside the adapter's threat scope.

  - A FRESH marko.parser.Parser() is instantiated per call, with NO extensions. Marko's higher-level Markdown
    object is documented not-thread-safe and its convert / renderer / GFM / named-extension paths are never
    touched; the extension-loading facility is never invoked, and no extension name or configuration is ever
    taken from changelog content.

  - CRLF and lone CR are normalized to LF ONCE; that same normalized string is what is parsed AND what the
    caller slices and digests. Marko records source-span offsets into ITS preprocessed buffer, which applies
    two further LENGTH-PRESERVING substitutions on top of LF normalization (form-feed -> LF, and NUL -> the
    replacement character); because they preserve length, the offsets are valid indices into the LF-normalized
    string this adapter returns, and slicing that string keeps the entry's original form-feed and NUL bytes
    intact (matching the freeze-digest normalization in `_opf_changelog._normalize_lf`, spec 7.2). The adapter
    asserts the document span covers the whole normalized string, so a future change to Marko's preprocessing
    that is NOT length-preserving is caught here rather than silently mis-slicing.

  - An input-size ceiling is enforced BEFORE parsing: MAX_CHANGELOG_BYTES (1 MiB), a named, documented policy
    constant. Oversized input is a distinct fail-closed HeadingScanError. This ceiling bounds MEMORY, not CPU:
    Marko's parse is worst-case superlinear (roughly quadratic) on crafted pathological input (long runs of
    brackets or spaces, or many repeated reference definitions) far below the ceiling, so a maliciously-shaped
    input within the byte limit can be slow to parse. The residual is availability, never a wrong verdict: the
    changelog this gate reads is maintainer-authored in-repo content, and a slow parse never yields a wrong
    result. An ordinary exception raised during the parse is wrapped as a fail-closed parser-exception; a
    KeyboardInterrupt propagates and a killed process (or an external timeout) ends the run with no verdict at
    all, so an interruption is at worst an unsuccessful run, never a silent pass. A caller that runs this over
    adversary-authored content should additionally bound wall-clock time (the gate step carries no timeout of
    its own).

  - Entry boundaries: only DIRECT children of the Document are examined; a Heading (ATX) or SetextHeading node
    whose level == 2 is selected. Each selected H2's raw source is taken from its source span; ATX vs setext is
    classified only after the AST has established it is a heading, and the heading payload (the text the caller
    applies its covers-token / date grammar to) is extracted from that bounded source. The caller delimits each
    entry from its H2 start offset to the next direct H2's start offset (or end of file). Every recognized
    direct H2 is returned as a boundary even when its payload is empty or malformed, so the caller can report a
    malformed entry rather than silently omit it or merge its content into the previous entry.

  - FAIL CLOSED with a DISTINCT cannot-evaluate result (an HeadingScanError carrying a .reason, never an empty
    or "no entries" list) on: a parser exception or a structurally-degenerate parse result (a document with no
    children list, or a heading node with no integer level), a missing or invalid source span, a provenance /
    version / import-origin mismatch, an unreadable vendored file, or oversized input. A cannot-evaluate is
    terminal and named; it is not collapsed into a definite verdict (guard-input-soundness;
    check-fails-closed-on-unreadable).

  - CommonMark conformance is exactly Marko 2.2.4's. The adapter recognizes headings by what MARKO parses, so
    it inherits Marko's conformance boundary: about 97.5% of the CommonMark 0.31.2 spec example suite renders
    identically (636 of 652; see tools/selftest_commonmark_conformance.py), and on rare adversarial edge inputs
    Marko diverges from the spec's block/inline grammar (for instance a non-breaking space accepted where an
    ATX heading requires an ASCII space, a form feed treated as a line ending, or a malformed `<!` opening a
    spurious HTML block), so a hand-crafted line can be recognized or missed against a strict reading of the
    spec. This is acceptable for the maintainer-authored changelog this gate reads; a use over
    adversary-authored content inherits the same boundary.

  - The selected parse path performs no network, filesystem, subprocess, eval, or exec: it normalizes a string,
    constructs a Parser, parses, and slices. The vendored bytes are imported once at first use (a module import,
    not a per-parse read). The AUTHORITATIVE per-push byte gate over the vendored tree is the release manifest
    (tools/check_manifest.py re-hashes every vendored file against .aiqt/manifest.toml).
    `verify_vendor_manifest` below is an additional adapter-side check of the vendored tree against its own
    sha256sum-format manifest and _VENDOR_UNLISTED: it refuses a file of tools/_vendor that neither of the two
    names, a file that one of them names and that is absent or does not match the sha256 given for it there,
    and a symbolic link.

  - THE FOLDER IS JUDGED BEFORE ITS CODE RUNS. Once tools/_vendor is first on sys.path, Python can take a
    module from it in place of its own of the same name, so a planted file could run at the import and hide
    itself from a later check. Both loaders under tools/, `_load_marko` below and the one of
    tools/_input_declarations.py, therefore call `verify_vendor_manifest` before they put the folder on
    sys.path. Each loader keeps what it loaded, so it judges once in a process; the parse child of
    tools/_input_declarations.py is a process of its own for each text, so each child judges once.
    Each loader imports the parser with Python's writing of bytecode switched off (no_bytecode_written), so a
    load without -B leaves no __pycache__ folder there for the next judging to refuse.
    LIMITS: a file written after the check is not seen; and tools/check_clauses.py reads
    marko/renderer.py as text without judging the folder, because it runs none of its code.

This module's top level imports NO third-party code: marko is imported lazily inside `_load_marko`, so importing
this module (for `verify_vendor_manifest`, or before the vendored tree exists) never requires marko to be present.
"""
import contextlib
import hashlib
import os
import re
import sys

# --- policy constants ---------------------------------------------------------------------------------

MAX_CHANGELOG_BYTES = 1048576             # 1 MiB input ceiling, enforced before parsing (named policy value)
MARKO_VERSION = "2.2.4"                    # the exact vendored pin; any other resolved version fails closed
MANIFEST_NAME = "marko-2.2.4.manifest.sha256"   # sha256sum-format per-file manifest of the vendored tree

# The files of the vendored tree that are not rows of the manifest: path under tools/_vendor -> sha256, or None
# where no digest is compared here. verify_vendor_manifest refuses a file that is neither a manifest row nor
# listed here, so this list is what lets these three stand there, and it refuses a tree in which one of them
# is absent. tools/selftest_commonmark_headings.py pins this list and the digest of the manifest.
_VENDOR_UNLISTED = {
    MANIFEST_NAME: None,                       # a file cannot hold its own digest
    # This repository's own record about the parser, not a file of it.
    "marko-2.2.4.provenance.toml":
        "d64c84c97c74c6a0e20644cc9afe9da8462f9d0ab2a1205b41461a9bd58f8c4b",
    # The specification's examples come from CommonMark, not from the parser the manifest inventories.
    "commonmark-spec-0.31.2/spec-0.31.2-examples.json":
        "d431b29d97b6f73e69d547109cf5081578fac931e72afe95639ebe766c1b2a20",
}

# What ends every refusal of the vendored tree and of what was loaded from it, in both loaders under tools/ and in
# the first checks of tools/selftest_commonmark_headings.py (with_refused_again).
REFUSED_AGAIN = (". If it is refused again: leave this folder as it is, since it can hold changes of your own, make a "
                 "fresh clone of this repository's main branch in another folder, and run the tool there in a new "
                 "process, with -I and a Python that has no other marko installed")
# Before it stand the likely causes, each with a step, and the step for a change that is meant.
_WHERE_LISTED = ("list it: a file of the parser in tools/_vendor/{}, any other file, with its sha256, in "
                 "_VENDOR_UNLISTED of tools/_commonmark_headings.py".format(MANIFEST_NAME))
# Of another sha256: first for one that stands in _VENDOR_UNLISTED, then for one in a row of the manifest.
_IF_MEANT = ("; put the file back, or, if its change is meant, write the new sha256 in _VENDOR_UNLISTED of "
             "tools/_commonmark_headings.py and in CLOSED_LIST of tools/selftest_commonmark_headings.py")
_IF_MEANT_ROW = ("; put the file back, or, if its change is meant, write the new sha256 in its row of tools/_vendor/{} "
                 "and that of the manifest in DIGEST_LIST_SHA256 of "
                 "tools/selftest_commonmark_headings.py".format(MANIFEST_NAME))
_GET_RIGHT = "; give yourself the right to read it and to enter the folders above it"
_GET_RIGHT_TO_READ = "; give yourself the right to read it"
_PUT_NAMED_BACK = ("; put it back, or, if it was taken out on purpose, take its name out of the manifest or of "
                   "_VENDOR_UNLISTED of tools/_commonmark_headings.py")
_PUT_FOLDER_BACK = "; put the folder back"
_PUT_MANIFEST_BACK = "; put the manifest back"
_PUT_LIST_BACK = ("; put back the list that names it, the manifest or _VENDOR_UNLISTED of "
                  "tools/_commonmark_headings.py")
# Of a parser that is refused although the folder passed, said by both loaders.
IF_OTHER_ORIGIN = "; another marko was probably loaded first: run the tool in a new process"
_CAME_FIRST = ("; another marko, or a file in tools/ that is named like a module of Python, can have come first: use a "
               "Python without that marko, rename that file, or put back ")
IF_BROKEN = _CAME_FIRST + "tools/_vendor"
IF_OTHER_VERSION = _CAME_FIRST + ("what was changed; if a new version in tools/_vendor is meant, write it in "
                                  "MARKO_VERSION of tools/_commonmark_headings.py and of tools/_input_declarations.py")

KIND_ATX = "atx"                          # a level-2 ATX heading ("## title")
KIND_SETEXT = "setext"                    # a level-2 setext heading ("title\n---")

# Distinct cannot-evaluate categories (each terminal and named, never a clean pass).
REASON_OVERSIZED = "oversized"            # input over MAX_CHANGELOG_BYTES
REASON_PARSER = "parser-exception"        # marko raised while parsing
REASON_INVALID_SPAN = "invalid-span"      # a node's source span is missing, malformed, or out of range
REASON_PROVENANCE = "provenance"          # wrong version or import origin outside the vendored tree
REASON_VENDOR_UNREADABLE = "vendor-unreadable"   # the vendored marko cannot be imported / a vendored file cannot be read
REASON_MANIFEST_DRIFT = "manifest-drift"  # a vendored file differs from, or is missing/extra against, the manifest
REASON_INVALID_INPUT = "invalid-input"    # the content handed to the adapter is not text

# tools/_vendor, derived from THIS file's own absolute location (never the CWD): consistent with the repo's
# absolute-paths rule and stable across working directories, subprocesses, and sessions.
_VENDOR_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_vendor")

_MANIFEST_LINE_RE = re.compile(r"^([0-9a-f]{64})  (.+)$")   # sha256sum default format: hex, two spaces, path

_MARKO = None                             # the verified vendored marko module, cached after first successful load
_MISSING = object()                       # sentinel: an attribute genuinely absent (a degenerate parse result)


def with_refused_again(words):
    """`words`, what a refusal says, ended by REFUSED_AGAIN, which is not added a second time."""
    return words if words.endswith(REFUSED_AGAIN) else words + REFUSED_AGAIN


class HeadingScanError(Exception):
    """A distinct fail-closed cannot-evaluate outcome from the heading scanner. It is never an empty or
    "no entries" result: a caller catches it and reports cannot-evaluate. `reason` is one of the REASON_*
    categories so a caller can distinguish oversized input, a parser fault, an invalid span, a provenance
    mismatch, an unreadable vendored tree, or manifest drift."""

    def __init__(self, message, reason):
        super().__init__(message)
        self.reason = reason


class H2Heading:
    """One recognized top-level level-2 heading. `start` is its offset into the normalized source (the
    entry's start); `payload` is the heading's text content, with the ATX marker or setext underline
    removed and surrounding whitespace stripped (a multiline setext payload keeps its interior newline, so
    the caller's single-line title grammar can reject it); `kind` is KIND_ATX or KIND_SETEXT."""

    __slots__ = ("start", "payload", "kind")

    def __init__(self, start, payload, kind):
        self.start = start
        self.payload = payload
        self.kind = kind


class ScanResult:
    """The result of a successful scan. `normalized_text` is the LF-normalized source the caller MUST use
    for slicing and digesting (the same string the parser saw); `headings` is the tuple of H2Heading
    boundaries in document order, including any with an empty or malformed payload."""

    __slots__ = ("normalized_text", "headings")

    def __init__(self, normalized_text, headings):
        self.normalized_text = normalized_text
        self.headings = headings


# --- normalization ------------------------------------------------------------------------------------

def _normalize_lf(text):
    """LF-normalize line endings once (spec 7.2 line endings). This mirrors `_opf_changelog._normalize_lf`
    exactly, so the offsets this adapter returns index the same bytes the caller slices and digests. Marko
    additionally maps form-feed to LF and NUL to the replacement character inside its own buffer, but both
    are length-preserving, so the offsets stay valid indices into this LF-normalized string and slicing it
    keeps the entry's original form-feed and NUL bytes."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


# --- vendored-marko import, pinned and containment-checked --------------------------------------------

def _verify_module_origin(module, vendor_dir):
    """Assert `module` (the root package OR a submodule the parse path uses) is resolved from a file
    physically under `vendor_dir` (an absolute realpath containment check, not a name check). Raises
    HeadingScanError(reason=REASON_PROVENANCE) if the module exposes no file path or resolves outside the
    vendored tree, so an ambient install or an import hook that supplies THIS module from an external true
    path fails closed (a forged __file__ is out of the check's scope; see the module header)."""
    module_file = getattr(module, "__file__", None)
    if not module_file:
        raise HeadingScanError(
            with_refused_again("vendored module {!r} exposes no file path{}".format(
                getattr(module, "__name__", module), IF_OTHER_ORIGIN)),
            REASON_PROVENANCE)
    resolved = os.path.realpath(module_file)
    anchor = os.path.realpath(vendor_dir) + os.sep
    if not resolved.startswith(anchor):
        raise HeadingScanError(
            with_refused_again("module {!r} resolved from {!r}, outside the vendored tree {!r}{}".format(
                getattr(module, "__name__", module), resolved, vendor_dir, IF_OTHER_ORIGIN)),
            REASON_PROVENANCE)


def _verify_marko_provenance(module, vendor_dir):
    """Assert `module` is the vendored, pinned marko: version exactly MARKO_VERSION and resolved from a file
    physically under `vendor_dir`. Raises HeadingScanError(reason=REASON_PROVENANCE) on any mismatch, so an
    ambient install taking precedence, a drifted version, or a module with no file path fails closed."""
    version = getattr(module, "__version__", None)
    if version != MARKO_VERSION:
        raise HeadingScanError(
            with_refused_again("vendored marko version is {!r}, expected {!r}{}".format(
                version, MARKO_VERSION, IF_OTHER_VERSION)),
            REASON_PROVENANCE)
    _verify_module_origin(module, vendor_dir)


@contextlib.contextmanager
def no_bytecode_written():
    """Switch Python's writing of bytecode off (sys.dont_write_bytecode) for the body, and put the earlier value
    back after it, also when the body raises. Both loaders under tools/ import the vendored parser in it."""
    earlier = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        yield
    finally:
        sys.dont_write_bytecode = earlier


def _load_marko():
    """Judge the vendored tree (verify_vendor_manifest), import the vendored marko once, verify its
    provenance, and cache it. The judging comes first, because the import runs code of that folder. The import
    writes no bytecode (no_bytecode_written).
    Front-inserts tools/_vendor on sys.path (in a tree that passed, marko is the one Python package there, so
    no standard-library module is shadowed) and fails closed if the vendored tree is refused, cannot be
    imported or does not pass the provenance check. Never falls back to an ambient install."""
    global _MARKO
    if _MARKO is not None:
        return _MARKO
    verify_vendor_manifest()              # before the folder is importable, so none of its code has run yet
    if _VENDOR_DIR not in sys.path:
        sys.path.insert(0, _VENDOR_DIR)
    try:
        with no_bytecode_written():
            import marko            # noqa: E402  vendored, provenance-checked immediately below
            import marko.block      # noqa: E402,F401  block AST classes (Heading / SetextHeading)
            import marko.parser     # noqa: E402,F401  the parse-only Parser
    except Exception as exc:    # an unreadable / broken vendored tree is fail-closed, not a silent skip
        raise HeadingScanError(
            with_refused_again("cannot import the vendored marko parser from {}: {}{}".format(
                _VENDOR_DIR, exc, IF_BROKEN)),
            REASON_VENDOR_UNREADABLE) from exc
    _verify_marko_provenance(marko, _VENDOR_DIR)
    # Containment is not only the root package: the two submodules this function explicitly imports
    # (marko.block, marko.parser) are origin-checked too, so an import hook cannot supply either of them from
    # an external true path while the root marko loads from the vendored tree. The other parse-path submodules
    # (inline, inline_parser, patterns, element, helpers, source) are not individually checked; absent an
    # in-process hook they resolve normally from the verified package's own __path__, and a meta-path hook
    # overriding that resolution to supply one of them externally is the interpreter compromise that is out of
    # scope (see the module header).
    _verify_module_origin(marko.block, _VENDOR_DIR)
    _verify_module_origin(marko.parser, _VENDOR_DIR)
    _MARKO = marko
    return marko


def _new_parser(marko):
    """Construct a FRESH, extension-free parser. Factored out so a self-test can substitute a parser that
    raises or returns a degenerate document, to exercise the fail-closed paths."""
    return marko.parser.Parser()


# --- span and payload helpers -------------------------------------------------------------------------

def _valid_span(span):
    """True when `span` is a usable (start, end) offset pair: a 2-tuple of ints with 0 <= start <= end."""
    if not (isinstance(span, tuple) and len(span) == 2):
        return False
    start, end = span
    return isinstance(start, int) and isinstance(end, int) and 0 <= start <= end


def _atx_payload(marko, raw):
    """Extract an ATX heading's payload from its raw source span, using marko's OWN Heading grammar so the
    payload is defined by exactly the same rule the parser used to recognize the heading (single source of
    the grammar; the opening `#` run and any optional closing `#` run are removed, then stripped). Raises
    HeadingScanError(reason=REASON_INVALID_SPAN) if the raw source does not re-match, which would mean the
    span and the AST classification disagree."""
    match = marko.block.Heading.pattern.match(raw)
    if match is None:
        raise HeadingScanError(
            "an ATX heading source span did not re-match the heading grammar", REASON_INVALID_SPAN)
    return match.group(2).strip()


def _setext_payload(raw):
    """Extract a setext heading's payload from its raw source span, mirroring marko's SetextHeading: drop
    the trailing underline line and join the remaining lines with each line's leading whitespace stripped,
    then strip the whole. A multiline setext keeps its interior newline, so the caller's single-line title
    grammar rejects it. Raises HeadingScanError(reason=REASON_INVALID_SPAN) if the span is too short to
    contain both a text line and an underline."""
    lines = raw.splitlines(keepends=True)
    if len(lines) < 2:
        raise HeadingScanError(
            "a setext heading source span is too short to contain an underline", REASON_INVALID_SPAN)
    text_lines = lines[:-1]               # the last line is the '=' or '-' underline
    return "".join(line.lstrip() for line in text_lines).strip()


# --- the scan -----------------------------------------------------------------------------------------

def scan_entry_headings(text):
    """Parse `text` as CommonMark and return a ScanResult of its top-level level-2 heading boundaries.

    Fails closed with HeadingScanError (never an empty result) on: non-text input, oversized input (over
    MAX_CHANGELOG_BYTES), a parser exception, a missing or invalid source span, or a vendored-import /
    provenance mismatch. On success, `ScanResult.normalized_text` is the LF-normalized source the caller
    must slice and digest, and `ScanResult.headings` is every direct-child H2 in document order (ATX or
    setext), including those with an empty or malformed payload."""
    if not isinstance(text, str):
        raise HeadingScanError("changelog content is not text", REASON_INVALID_INPUT)

    size = len(text.encode("utf-8"))      # ceiling enforced BEFORE parsing (guard-input-soundness)
    if size > MAX_CHANGELOG_BYTES:
        raise HeadingScanError(
            "changelog is {} bytes, over the {}-byte ceiling".format(size, MAX_CHANGELOG_BYTES),
            REASON_OVERSIZED)

    marko = _load_marko()
    norm = _normalize_lf(text)

    try:
        parser = _new_parser(marko)
        document = parser.parse(norm)
    except HeadingScanError:
        raise                             # a fail-closed error from the parser factory propagates unchanged
    except Exception as exc:              # any other parser fault is a fail-closed cannot-evaluate
        raise HeadingScanError(
            "marko failed to parse the changelog: {}".format(exc), REASON_PARSER) from exc

    # The parser records offsets into its own preprocessed buffer; confirm that buffer is exactly as long as
    # `norm` so those offsets are valid indices into `norm` (marko's extra form-feed / NUL substitutions are
    # length-preserving, so this holds; a future non-length-preserving change is caught here, not mis-sliced).
    doc_span = getattr(document, "source_span", None)
    if not _valid_span(doc_span) or doc_span[0] != 0 or doc_span[1] != len(norm):
        raise HeadingScanError(
            "the marko document span does not cover the normalized source", REASON_INVALID_SPAN)

    heading_cls = marko.block.Heading
    setext_cls = marko.block.SetextHeading

    children = getattr(document, "children", _MISSING)
    if children is _MISSING or not isinstance(children, list):
        # a real marko Document always exposes a children LIST (empty for an empty document). Its absence,
        # or a non-list, is a structurally-degenerate parse result: a fail-closed cannot-evaluate, never an
        # empty "no headings" pass (guard-input-soundness).
        raise HeadingScanError("the marko document exposes no children list", REASON_PARSER)

    headings = []
    for child in children:
        is_atx = isinstance(child, heading_cls)
        is_setext = isinstance(child, setext_cls)
        if not (is_atx or is_setext):     # only direct-child headings are entry boundaries
            continue
        level = getattr(child, "level", _MISSING)
        if not isinstance(level, int):    # a heading node with no integer level is a malformed structure,
            # not a boundary to skip: fail closed rather than silently under-recognize a real H2.
            raise HeadingScanError("a heading node has a missing or non-integer level", REASON_PARSER)
        if level != 2:                    # a top-level H1/H3.. is not an entry boundary
            continue
        span = getattr(child, "source_span", None)
        if not _valid_span(span) or span[1] > len(norm):
            raise HeadingScanError(
                "a level-2 heading has a missing or out-of-range source span", REASON_INVALID_SPAN)
        raw = norm[span[0]:span[1]]
        if is_atx:
            payload, kind = _atx_payload(marko, raw), KIND_ATX
        else:
            payload, kind = _setext_payload(raw), KIND_SETEXT
        headings.append(H2Heading(span[0], payload, kind))

    return ScanResult(norm, tuple(headings))


# --- vendored-tree byte integrity (judged before the first import, kept OFF the per-parse path) -------

def _safe_join(base, rel, contain_base=None):
    """Join a manifest-declared relative path under `base`, refusing a control character, an absolute path, a parent
    traversal, or any result that escapes `contain_base` (default `base`); tool-argument / path-traversal validation.
    The committed manifest records repository-root-relative paths (so `sha256sum -c` from the repo root
    verifies them), so `base` is the repo root while `contain_base` is the vendored tree the paths must stay
    within. Returns the realpath of the target; raises HeadingScanError(reason=REASON_MANIFEST_DRIFT) on an
    unsafe path."""
    if any(ord(char) < 32 or 127 <= ord(char) < 160 for char in rel):   # NUL would end in a bare ValueError below
        raise HeadingScanError(with_refused_again(
            "manifest path {!r} holds a control character{}, or name the file without that character".format(
                rel, _PUT_LIST_BACK)), REASON_MANIFEST_DRIFT)
    if rel.startswith("/") or rel.startswith("\\") or ".." in rel.replace("\\", "/").split("/"):
        raise HeadingScanError(with_refused_again("unsafe manifest path {!r}{}".format(rel, _PUT_LIST_BACK)),
                               REASON_MANIFEST_DRIFT)
    contain_real = os.path.realpath(contain_base if contain_base is not None else base)
    target = os.path.realpath(os.path.join(base, rel))
    if not (target == contain_real or target.startswith(contain_real + os.sep)):
        raise HeadingScanError(with_refused_again("manifest path {!r} escapes the vendored tree{}".format(
            rel, _PUT_LIST_BACK)), REASON_MANIFEST_DRIFT)
    return target


def _enumerate_vendored_entries(vendor_dir, root):
    """Return (files, folders): the posix paths, relative to `root`, of every file and every folder under
    `vendor_dir`, whatever its name (__pycache__ and .pyc included). Raises
    HeadingScanError(reason=REASON_MANIFEST_DRIFT) on a symbolic link (`vendor_dir` itself included), on an
    entry that is neither a file nor a folder, and if the marko package folder is absent; and
    HeadingScanError(reason=REASON_VENDOR_UNREADABLE) on a folder it cannot list and on an entry in a folder it
    may not enter."""
    def unlistable(exc):
        raise HeadingScanError(with_refused_again("cannot list a folder of the vendored tree: {}{}".format(
            exc, _GET_RIGHT)), REASON_VENDOR_UNREADABLE) from exc

    def refuse_unreadable(path):
        """Refuse `path` if this process may not look at it. Asked only where the caller refuses it in any case."""
        try:
            os.lstat(path)
        except PermissionError as exc:
            raise HeadingScanError(with_refused_again("cannot read an entry of the vendored tree: {}{}".format(
                exc, _GET_RIGHT)), REASON_VENDOR_UNREADABLE) from exc
        except OSError:
            pass                          # no matter of rights: the caller's own refusal follows

    def posix(path):
        return os.path.relpath(path, root).replace(os.sep, "/")

    def refuse_link(path):
        if os.path.islink(path):
            raise HeadingScanError(with_refused_again(
                "symbolic link {!r} in the vendored tree, where no link is accepted: remove it, or, if its target "
                "belongs there, put the target itself in its place".format(posix(path))), REASON_MANIFEST_DRIFT)

    refuse_link(vendor_dir)
    if not os.path.isdir(os.path.join(vendor_dir, "marko")):
        refuse_unreadable(os.path.join(vendor_dir, "marko"))
        raise HeadingScanError(with_refused_again("vendored marko package directory is absent under {}{}".format(
            vendor_dir, _PUT_FOLDER_BACK)), REASON_MANIFEST_DRIFT)
    files, folders = [], []
    for dirpath, dirnames, filenames in os.walk(vendor_dir, onerror=unlistable):
        for name in sorted(dirnames + filenames):
            path = os.path.join(dirpath, name)
            refuse_link(path)
            if os.path.isdir(path):
                folders.append(posix(path))
            elif os.path.isfile(path):
                files.append(posix(path))
            else:
                refuse_unreadable(path)
                raise HeadingScanError(with_refused_again(
                    "{!r} in the vendored tree is neither a file nor a folder: remove it".format(posix(path))),
                    REASON_MANIFEST_DRIFT)
    return files, folders


def _refuse_strays(files, folders, named):
    """Raise HeadingScanError(reason=REASON_MANIFEST_DRIFT) if a file of `files` is not in `named`, or a
    folder of `folders` is not on the path of a file in `named`. The message names a stray folder once, by
    the folder and not by what stands in it, and says what to do about each kind: a folder of bytecode, a folder
    in the place of a named file, and any other entry."""
    stray_folders = [rel for rel in folders if not any(name.startswith(rel + "/") for name in named)]
    strays = [rel for rel in files if rel not in named] + stray_folders
    outermost = sorted(rel for rel in strays if not any(rel.startswith(top + "/") for top in stray_folders))
    if not outermost:
        return
    caches = [rel for rel in outermost if rel in stray_folders and rel.split("/")[-1] == "__pycache__"]
    in_place = [rel for rel in outermost if rel in stray_folders and rel in named]
    others = [rel for rel in outermost if rel not in caches + in_place]
    said = []
    if caches:
        said.append("vendored tree holds {}, a folder of Python's bytecode, which no loader under tools/ writes: "
                    "delete that folder and run again".format(", ".join(repr(rel) for rel in caches)))
    if in_place:
        said.append("vendored tree holds {}, which neither the manifest nor _VENDOR_UNLISTED names as a folder: "
                    "put the file back in its place".format(", ".join(repr(rel) for rel in in_place)))
    if others:
        said.append("vendored tree holds {}, which neither the manifest nor _VENDOR_UNLISTED names: remove it, "
                    "or, if it belongs there, {}".format(", ".join(repr(rel) for rel in others), _WHERE_LISTED))
    raise HeadingScanError(with_refused_again("; ".join(said)), REASON_MANIFEST_DRIFT)


def verify_vendor_manifest(vendor_dir=None, manifest_path=None, root=None):
    """Verify the vendored tree against its sha256sum-format manifest and _VENDOR_UNLISTED, bidirectionally:
    every named file exists, is readable, and hashes to the digest given for it, where one is given; and every
    entry of the whole tree is named. A file is named when it is a manifest row or stands in _VENDOR_UNLISTED;
    a folder is named when it is on the path of a named file. Fails closed with
    HeadingScanError(reason=REASON_MANIFEST_DRIFT or REASON_VENDOR_UNREADABLE) on a symbolic link (one with a
    named path included), a folder or an entry that is closed to this process, a missing or unreadable manifest
    (one that is not UTF-8 included), a malformed or duplicate line, an empty manifest, a missing or unreadable
    named file, a hash mismatch, or an entry that is not named. Each loader under tools/ calls this before its
    first import of the vendored tree, and no parse in the same process calls it again. A file written after this
    check is not seen. Returns the number of manifest rows verified on success."""
    vendor_dir = os.path.abspath(vendor_dir) if vendor_dir else _VENDOR_DIR
    # The committed manifest records REPOSITORY-ROOT-relative paths (tools/_vendor/marko/...), so `sha256sum
    # -c` from the repo root verifies it directly; `root` is that base. It defaults to the directory two
    # levels above the vendored tree (tools/_vendor -> tools -> the repo root). A synthetic self-test whose
    # manifest is laid out vendor-relative passes root=vendor_dir.
    root = os.path.abspath(root) if root else os.path.dirname(os.path.dirname(vendor_dir))
    manifest_path = manifest_path or os.path.join(vendor_dir, MANIFEST_NAME)
    files, folders = _enumerate_vendored_entries(vendor_dir, root)   # links are refused before a file is read
    try:
        with open(manifest_path, "r", encoding="utf-8") as handle:
            manifest_lines = handle.read().splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise HeadingScanError(with_refused_again("cannot read the vendored-marko manifest {}: {}{}".format(
            manifest_path, exc, _PUT_MANIFEST_BACK)), REASON_VENDOR_UNREADABLE) from exc

    recorded = {}
    for lineno, line in enumerate(manifest_lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _MANIFEST_LINE_RE.match(line)
        if match is None:
            raise HeadingScanError(with_refused_again("malformed manifest line {} in {}{}".format(
                lineno, manifest_path, _PUT_MANIFEST_BACK)), REASON_MANIFEST_DRIFT)
        digest, rel = match.group(1), match.group(2).replace("\\", "/")
        if rel in recorded:
            raise HeadingScanError(with_refused_again("duplicate manifest entry {!r}{}".format(
                rel, _PUT_MANIFEST_BACK)), REASON_MANIFEST_DRIFT)
        recorded[rel] = digest
    if not recorded:
        raise HeadingScanError(with_refused_again("the vendored-marko manifest lists no files" + _PUT_MANIFEST_BACK),
                               REASON_MANIFEST_DRIFT)

    prefix = os.path.relpath(vendor_dir, root).replace(os.sep, "/") + "/" if vendor_dir != root else ""
    unlisted = {prefix + rel: digest for rel, digest in _VENDOR_UNLISTED.items()}
    named = set(recorded) | set(unlisted)
    _refuse_strays(files, folders, named)   # reverse: every entry of the tree is named

    # forward: each named file is there and matches, and a refusal names the list that holds the other sha256
    for rel, digest, if_meant in (*((rel, digest, _IF_MEANT_ROW) for rel, digest in recorded.items()),
                                  *((rel, digest, _IF_MEANT) for rel, digest in unlisted.items())):
        target = _safe_join(root, rel, contain_base=vendor_dir)
        try:
            with open(target, "rb") as handle:
                actual = hashlib.sha256(handle.read()).hexdigest()
        except OSError as exc:
            raise HeadingScanError(with_refused_again("listed file {} is missing or unreadable: {}{}".format(
                rel, exc, _GET_RIGHT_TO_READ if isinstance(exc, PermissionError) else _PUT_NAMED_BACK)),
                REASON_MANIFEST_DRIFT) from exc
        if digest is not None and actual != digest:
            raise HeadingScanError(with_refused_again(
                "manifest drift: {} has sha256 {}, the recorded digest is {}{}".format(
                    rel, actual, digest, if_meant)), REASON_MANIFEST_DRIFT)

    return len(recorded)
