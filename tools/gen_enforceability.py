#!/usr/bin/env python3
"""Generate .aiqt/enforceability.json, the machine-readable enforceability ledger (EN-5 PR-E).

For every rule in the corpus the ledger records which shipped mechanical controls cite it: the runtime
hooks from .aiqt/core/hooks/manifest.toml, the preview-channel hooks from .aiqt/core/hooks/preview.toml
(standalone .preview/ files, not plugin hooks; each row carries "channel": "preview" and its "file"), and
the deterministic repository gates from .aiqt/core/gates/manifest.toml. Each control carries its own
residue verbatim (what it does NOT catch), so linkage and its honest gap travel together. The manifests
are the single edit points; this ledger is generated and drift-gated, so the two can never fork. It
reuses the sibling generators' validated loaders (gen_rules.load_corpus, gen_hooks.load_manifest) so the
plugin hooks-manifest validation is never forked, and _gen_common.reconcile for the drift/write step. The
preview manifest has its own loader (load_preview_manifest, a different key set: a file, no stage), which
reuses gen_hooks' event sets for the same matcher, warn, and cannot-block rules, adds PostToolUseFailure
and PreCompact (held to a warn default by this pack's own choice, not by a claim about the platform),
requires each file to be a readable regular file, and reads the manifest itself only as a regular file
(an absent one is an empty channel; a symlink, dangling or not, or another type fails closed).

GIT-SIDE HOOKS. .aiqt/core/githooks/manifest.toml declares the git hooks (pre-commit, pre-merge-commit,
pre-push, ...) that are rule-linked controls installed per clone and run by git; they are not Claude Code
hooks and not in the plugin's hooks.json. load_githooks_manifest reads it with the same absent-is-empty,
symlink-or-other-type-fails-closed rule as the preview manifest and validates an exact key set (id, rules,
events, entry, install, default, class, residue): a kebab-case id unique across githooks, hooks and gates,
a non-empty sorted list of corpus ids present in the corpus, a non-empty list of known git hook events,
default block, class b or c, and a non-empty residue. Each rule entry carries a `githooks` array of rows
(id, events, entry, install, platform "git", default, class, residue).

HONEST BOUNDARY. See the BOUNDARY constant below, emitted verbatim into the ledger.

STATUS DERIVATION. A non-empty `gates` array makes a rule gate-linked; else a non-empty `hooks` or
`githooks` array makes it hook-linked; else prose-only. The label names the most deterministic linkage
point only; the arrays carry the FULL linkage, so the precedence collapses nothing (a rule cited by both a
hook and a gate reads gate-linked yet still lists its hook). Each gate, hook and githook row carries its
class letter, so a rule linked only through class c gates reads as such from its rows.

PREVIEW HOOKS. The hooks published in .preview/ are not shipped controls: they are not in the plugin and
nothing installs them. .aiqt/core/hooks/preview.toml declares each one and the corpus ids its own module
docstring names (an entry may name none). The ledger lists every declared preview at the top level and, per
rule, the ids of the previews that name it; a preview never changes a status. The declaration is checked
fail-closed against .preview/ in both directions (a published hook with no entry, or an entry with no
published hook, exits 2). Every declared hook file is validated whether or not its entry lists rules: the
file itself (the final path component) must be a regular file, so a symlink (even to a valid file) or a
directory is rejected, while the directories above it are resolved as usual; it must be readable, valid
UTF-8 with no coding cookie other than UTF-8 (a UTF-8 byte order mark is allowed), parse as Python from its
BYTES (so the docstring checked is the one Python sees), and carry a non-blank module docstring. A docstring
NAMES a rule when the rule's slug appears in it, its ASCII letters in either case, with no word character,
hyphen or combining mark directly on either side. Linkage is checked both ways: each declared corpus id must
resolve in the corpus AND be named, and every corpus rule the docstring names must be declared, so an entry
can neither claim a link its hook does not name nor hide one its hook does. Those .preview/ reads are
validation only and never change the ledger bytes, so .preview/ is not a GENSRC_OUTPUTS source.

GRADING RUBRIC (the class letter grades a control's DECISION PROCEDURE against the rule's violation
surface; the a-versus-c line is TOTALITY over the examined class, not determinism of the scan):
  a, deterministic gate: a machine predicate over committed artefacts whose verdict is total for what it
    examines; the same tree always yields the same verdict, and a violation inside the examined class
    cannot pass. The byte-identity drift gates are the archetype: a drifted target cannot pass --check.
  b, hook-detectable: a runtime interception judging an ACTION at execution time, lexically or
    heuristically, best-effort against the accidental case. It lives only in the hooks manifest; it
    never appears in a gates manifest.
  c, partial: a control, deterministic in execution, that covers a recognizable SUBSET of the surface.
    check_secrets.py is class c even though the same input always yields the same verdict, because a
    high-entropy secret with no telltale shape passes the gate while the rule is still violated.
  d, judgement: compliance is decidable only by human or model judgement over intent and context. d is
    never authored on a control row: a control graded d would claim mechanical enforcement of a
    judgement call, and that claim would itself be the fabrication this ledger exists to prevent. A
    judgement rule appears as status prose-only with no control rows, and this tool fails closed
    (exit 2) on any control carrying d.

AUTHOR-GRADED LIMIT. The class letter and the residue are maintainer-authored assertions; this generator
validates only their PRESENCE and SHAPE (vocabulary and non-emptiness), never their TRUTH - a wrong class
or a stale residue survives the gate and is caught only by review.

  gen_enforceability.py             regenerate .aiqt/enforceability.json
  gen_enforceability.py --check     fail (exit 1) on drift; exit 2 on a bad input or a read/write error
  gen_enforceability.py --self-test build synthetic trees and assert the generator's own fail-closed invariants

Exit convention: 0 clean; 1 EXCLUSIVELY ledger byte-drift; 2 for everything else: an unreadable or
absent gates manifest or roster file; a malformed manifest; an orphan corpus-id; a class-d control; a
roster mismatch in either direction (or a local/CI roster asymmetry); a missing gate
script file; or a write error (reconcile's own SystemExit(2)). An unreadable or absent corpus or hooks
manifest likewise exits 2, but through the reused loaders (gen_rules.load_corpus, gen_hooks.load_manifest)
which raise on that input; those delegated loader paths are covered by their own suites, not this
self-test (see the self-test note).

PROTOCOL LIMITS. The inverse roster check sees only isolated `python3 -I -B tools/*.py` steps (the house
launcher grammar the check_python_launcher_isolation gate enforces); the gitleaks binary step, any
non-`python3 tools/*.py` gate, and any gate wired WITHOUT the `-I -B` isolation flags are invisible to it
and carry no manifest entry by that route (a manifest-listed gate wired un-isolated therefore falls out
of the roster parse and fails reconciliation, a second enforcement layer). That check is a line-based
lexical scan of trusted, controlled roster files; a `python3 -I -B tools/*.py` token embedded in a quoted
argument, a heredoc, or an eval string may be miscounted. The authoritative single-source of the roster
(generating both runners from this manifest) is deferred.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: gen_enforceability.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import codecs
import io
import json
import os
import re
import stat
import tokenize
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import linked_dir_failures, repo_root, load_toml, reconcile, unknown_args_refused  # noqa: E402
from _standards import dir_or_absent, dir_present  # noqa: E402
from gen_rules import load_corpus  # noqa: E402
from gen_hooks import (load_manifest, ID_RE, CID_RE, KNOWN_EVENTS,  # noqa: E402  reuse the hooks loader and shapes
                       WARN_EVENTS, NONBLOCK_EVENTS)

LEDGER_REL = ".aiqt/enforceability.json"
GATES_MANIFEST_REL = ".aiqt/core/gates/manifest.toml"
HOOKS_MANIFEST_REL = ".aiqt/core/hooks/manifest.toml"
PREVIEW_MANIFEST_REL = ".aiqt/core/hooks/preview.toml"
PREVIEW_KEYS = {"id", "file", "rules", "platform", "event", "matcher", "default", "class", "residue"}
PREVIEW_EVENTS = set(KNOWN_EVENTS) | {"PostToolUseFailure", "PreCompact"}
PREVIEW_TOOL_EVENTS = {"PreToolUse", "PostToolUse", "PostToolUseFailure"}
# gen_hooks' warn rule (warn is legal on every event but PreToolUse; a preview hook has no bake stage) and
# its cannot-block rule (NONBLOCK_EVENTS), extended to the two preview-only events: PostToolUseFailure
# follows PostToolUse, and a PreCompact control is held to a warn default by this pack's own choice (a
# preview hook does not refuse a compaction). That choice is the pack's rule; it states nothing about
# whether the platform lets a PreCompact hook block.
PREVIEW_WARN_EVENTS = set(WARN_EVENTS) | {"PostToolUseFailure", "PreCompact"}
PREVIEW_WARN_ONLY_EVENTS = set(NONBLOCK_EVENTS) | {"PreCompact"}
PREVIEW_FILE_RE = re.compile(r"^\.preview/[a-z0-9][a-z0-9-]*\.py$")
GITHOOKS_MANIFEST_REL = ".aiqt/core/githooks/manifest.toml"
GITHOOK_KEYS = {"id", "rules", "events", "entry", "install", "default", "class", "residue"}
GITHOOK_EVENTS = {"pre-commit", "pre-merge-commit", "pre-push", "commit-msg", "pre-rebase"}
RULES_DIR_REL = ".aiqt/core/rules"
PREVIEW_DECL_REL = ".aiqt/core/hooks/preview.toml"
PREVIEW_DIR_REL = ".preview"
PREVIEW_DECL_KEYS = {"id", "rules"}
# The Quality roster: the local mirror plus its CI workflows. Reading them to scan their gate steps is a
# VALIDATION-ONLY read that never changes the ledger bytes, so they are deliberately NOT GENSRC_OUTPUTS
# sources (the exclusion gen_gensrc's docstring defines; gen_hooks reading the corpus to cross-check ids
# is the cited precedent).
LOCAL_ROSTER = "tools/run_all_checks.sh"
CI_ROSTER_FILES = (".github/workflows/quality.yml", ".github/workflows/msg-leaks.yml")  # CI side: their union
ROSTER_FILES = (LOCAL_ROSTER,) + CI_ROSTER_FILES

GATE_KEYS = {"id", "script", "rules", "platform", "default", "class", "residue"}
PLATFORMS = {"ci"}
DEFAULTS = {"block"}
CLASSES = {"a", "c"}   # b is the hook axis; d is never authored on a control (see the rubric)
SCRIPT_RE = re.compile(r"^(?:opf/)?tools/[A-Za-z0-9_]+\.py$")  # opf/ accepted toward OPF-SELF-CONTAIN; inert until an opf/tools path exists
# Matches the isolated python3 -I -B tools/*.py roster steps (the house launcher grammar the
# check_python_launcher_isolation gate enforces), so the inverse roster check sees exactly those steps:
# the gitleaks binary step is a shell step, invisible to this regex, and carries no manifest entry by
# design; a gate wired WITHOUT the -I -B flags likewise falls out of this parse, so an un-isolated
# manifest-listed gate fails reconciliation (a second enforcement layer). roster_scripts strips an inline
# comment before matching, so a trailing-comment token is not miscounted; this remains a line-based
# lexical scan of trusted, controlled roster files, so a `python3 -I -B tools/*.py` token embedded in a
# quoted argument, a heredoc, or an eval string may still be miscounted. The authoritative single-source
# of the roster (generating both runners from this manifest) is deferred.
ROSTER_RE = re.compile(r"python3 -I -B ((?:opf/)?tools/[A-Za-z0-9_]+\.py)")  # opf/ accepted toward OPF-SELF-CONTAIN; inert until an opf/tools path exists

# The BOUNDARY string carried at the ledger top level: the honest half of the artefact, in the file.
BOUNDARY = (
    "This ledger records LINKAGE, not coverage. A status says which shipped mechanical controls cite a "
    "rule, and each control carries a residue naming what it does not catch; the residue is the honest "
    "half of every claim. None of the statuses means a rule is enforced: gate-linked means at least one "
    "deterministic repository gate cites the rule, hook-linked means at least one runtime hook cites it "
    "and no gate does, prose-only means no shipped control cites it and the rule binds through the "
    "governing prose alone. Each gate and hook row carries its class letter; a rule linked only through "
    "class c gates is linked only for a recognizable subset of its surface. A preview hook is not a shipped "
    "control: it is published in .preview/ for manual installation, outside the plugin. The previews list "
    "names the declared preview hooks whose own description names the rule, and a declaration never "
    "changes a status; a hook row carrying channel preview is a preview-channel hook, which links its rule "
    "as any hook row does. A githook row is a git hook installed per clone: git runs it on the events it "
    "names only in a clone that installed it, it is not a Claude Code hook, and it links its rule as a hook "
    "row does (hook-linked when no gate cites the rule). Nothing in this "
    "file is a completeness or coverage measure, and deriving a score from it misreads it.")

# Declares this generator's outputs for the gensrc registry (tools/gen_gensrc.py); additive metadata
# only, it does not affect what this generator produces. Sources are the content-bearing inputs the
# ledger DERIVES from (the corpus and the four manifests, the preview manifest also holding the preview
# declarations); the roster files are excluded (see ROSTER_FILES).
GENSRC_OUTPUTS = (
    {"target": ".aiqt/enforceability.json", "kind": "file",
     "sources": (".aiqt/core/rules/", ".aiqt/core/hooks/manifest.toml",
                 ".aiqt/core/hooks/preview.toml", ".aiqt/core/gates/manifest.toml",
                 ".aiqt/core/githooks/manifest.toml"),
     "regenerate": "python3 tools/gen_enforceability.py"},
)


def _exists(path):
    """Fail-closed existence probe (the gen_hooks idiom): Path.stat() raises on EACCES so an unreadable
    parent surfaces as OSError (the caller maps it to exit 2), rather than Path.exists() swallowing it
    and masking a present-but-unreadable target as absent."""
    try:
        path.stat()
    except FileNotFoundError:
        return False
    return True


def _readable_regular(path):
    """True when `path` is a regular file (not a symlink, directory, or FIFO) that opens and reads; an
    absent, unreadable, or other-typed path is False, so a preview row never names a file it cannot use."""
    try:
        if not stat.S_ISREG(os.lstat(str(path)).st_mode):
            return False
        with open(str(path), "rb") as fh:
            fh.read(1)
    except OSError:
        return False
    return True


def _req_str(table, key, where):
    value = table.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError("{}: field '{}' must be a non-empty string".format(where, key))
    return value


def load_gates_manifest(path, root):
    """Parse and fully validate the gates manifest; return the list of gate tables. Raises ValueError on
    any malformed field (tomllib.TOMLDecodeError subclasses ValueError) and OSError on an unreadable
    file; the caller's fail-closed try maps both to exit 2. Only SHAPE is validated here; each `rules`
    id's EXISTENCE is cross-checked against the corpus in cross_checks (the no-orphan pattern)."""
    data = load_toml(path)
    name = path.name
    top_extra = set(data) - {"gate"}
    if top_extra:
        raise ValueError("{}: unknown top-level key(s): {}".format(name, ", ".join(sorted(top_extra))))
    gates = data.get("gate")
    if not isinstance(gates, list) or not gates:
        raise ValueError("{}: at least one [[gate]] entry is required".format(name))
    seen_ids = set()
    seen_scripts = set()
    for gate in gates:
        if not isinstance(gate, dict):
            raise ValueError("{}: every [[gate]] must be a table".format(name))
        missing = GATE_KEYS - set(gate)
        if missing:
            raise ValueError("{}: [[gate]] missing key(s): {}".format(name, ", ".join(sorted(missing))))
        extra = set(gate) - GATE_KEYS
        if extra:
            raise ValueError("{}: [[gate]] unknown key(s): {}".format(name, ", ".join(sorted(extra))))
        gid = _req_str(gate, "id", "{}: [[gate]]".format(name))
        where = "{}: [[gate]] {}".format(name, gid)
        if not ID_RE.fullmatch(gid):
            raise ValueError("{}: id must match ^[a-z][a-z0-9-]*$ (a kebab-case control id)".format(where))
        if gid in seen_ids:
            raise ValueError("{}: duplicate gate id".format(where))
        seen_ids.add(gid)
        script = _req_str(gate, "script", where)
        if not SCRIPT_RE.fullmatch(script):
            raise ValueError("{}: script must be a repo-relative tools/<name>.py".format(where))
        if script in seen_scripts:
            raise ValueError("{}: duplicate script '{}' (one entry per gate script)".format(where, script))
        seen_scripts.add(script)
        if not _exists(root / script):
            raise ValueError("{}: script '{}' does not exist on disk".format(where, script))
        rules = gate.get("rules")
        if not isinstance(rules, list) or not all(isinstance(r, str) and r for r in rules):
            raise ValueError("{}: rules must be a list of corpus-id strings (it may be empty)".format(where))
        for rule in rules:
            if not CID_RE.fullmatch(rule):
                raise ValueError("{}: rules entry '{}' is not a corpus-id shape (^[a-z0-9]{{6,}}$)"
                                 .format(where, rule))
        if _req_str(gate, "platform", where) not in PLATFORMS:
            raise ValueError("{}: platform must be one of {}".format(where, "/".join(sorted(PLATFORMS))))
        if _req_str(gate, "default", where) not in DEFAULTS:
            raise ValueError("{}: default must be one of {}".format(where, "/".join(sorted(DEFAULTS))))
        if _req_str(gate, "class", where) not in CLASSES:
            raise ValueError("{}: class must be one of {} (b is the hook axis; d is never authored on a "
                             "control)".format(where, "/".join(sorted(CLASSES))))
        _req_str(gate, "residue", where)  # required, never empty: the gate's honest residue gap
    return gates


def _published_previews(root):
    """The stems of the hook files published in .preview/ (every *.py entry), or an empty set when the
    directory is absent. A .preview path that is present but unreadable raises OSError (fail-closed)."""
    try:
        names = sorted(entry.name for entry in (root / PREVIEW_DIR_REL).iterdir())
    except FileNotFoundError:
        return set()
    return {name[:-3] for name in names if name.endswith(".py")}


def _refusal(exc):
    """The reason text for an exception raised while decoding or parsing a preview hook's bytes: a
    SyntaxError's own message, otherwise the exception's type and message."""
    if isinstance(exc, SyntaxError):
        return exc.msg
    return "{}: {}".format(type(exc).__name__, exc)


def _preview_docstring(root, rel):
    """The module docstring of the declared preview hook file root/rel, exactly as Python sees it,
    validated before any of its rules are read. The file itself (the final path component) must be a
    regular file: a symlink, even to a valid file, or a directory is rejected, while the directories above
    it are resolved as usual. It must be readable; its bytes must be valid UTF-8 (a UTF-8 byte order mark
    is allowed) with no PEP 263 coding cookie or one naming UTF-8, so the text Python decodes is the text
    checked here; it must parse as Python from those BYTES, so Python's own source decoding applies; and
    its module docstring must be non-blank. The cookie is looked for where Python looks: on line 1 or 2,
    with LF, CRLF and a lone CR each ending a line. An unreadable file raises OSError; every other failure
    raises ValueError naming the file. Every exception that decoding, cookie detection or parsing raises
    on the file's content is converted, whatever its class (a SyntaxError, the LookupError of a cookie
    naming a codec that is not a text encoding, the MemoryError or RecursionError of a file too complex to
    parse, or any other), so run() fails closed with exit 2 either way and never shows a traceback."""
    path = root / rel
    if not stat.S_ISREG(path.lstat().st_mode):  # lstat raises OSError on an absent or unreadable path
        raise ValueError("{} is not a regular file".format(rel))
    raw = path.read_bytes()  # OSError on an unreadable file
    try:
        raw.decode("utf-8")
    except Exception as exc:  # noqa: BLE001  any refusal of the bytes is a refusal of the file
        raise ValueError("{} is not valid UTF-8 ({})".format(rel, _refusal(exc))) from None
    # detect_encoding's readline ends a line at LF only, so it reads a copy with every line ending made LF;
    # the original bytes are what is parsed below.
    lf = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    try:
        encoding = tokenize.detect_encoding(io.BytesIO(lf).readline)[0]
        codec = codecs.lookup(encoding).name
    except Exception as exc:  # noqa: BLE001  e.g. an unknown or non-text codec, or a BOM by another cookie
        raise ValueError("{} fails source encoding detection ({})".format(rel, _refusal(exc))) from None
    if codec not in ("utf-8", "utf-8-sig"):
        raise ValueError("{} declares coding {}; a preview hook must be UTF-8 with no other coding "
                         "cookie".format(rel, encoding))
    try:
        tree = ast.parse(raw, filename=rel)
    except SyntaxError as exc:
        raise ValueError("{} does not parse as Python ({}, line {})".format(
            rel, exc.msg, exc.lineno)) from None
    except (MemoryError, RecursionError) as exc:
        raise ValueError("{} is too complex to parse as Python ({}: {})".format(
            rel, type(exc).__name__, exc)) from None
    except Exception as exc:  # noqa: BLE001  e.g. the ValueError for null bytes on a Python before 3.12
        raise ValueError("{} does not parse as Python ({})".format(rel, _refusal(exc))) from None
    doc = ast.get_docstring(tree)
    if not doc or not doc.strip():
        raise ValueError("{} has no module docstring (a blank one counts as none)".format(rel))
    return doc


def _names_slug(doc, slug):
    """True when the docstring NAMES the slug: the slug appears, each ASCII letter in either case (no other
    case folding, so a Kelvin sign is not a k), with no word character (a letter, digit or underscore), no
    hyphen and no combining mark directly on either side. The forward check (a declared rule must be named)
    and the reverse check (a named rule must be declared) share this one predicate, so the two directions
    cannot disagree about what naming is. It is lexical: it does not read Markdown or meaning."""
    body = "".join("[{}{}]".format(c.lower(), c.upper()) if c.isascii() and c.isalpha() else re.escape(c)
                   for c in slug)
    for match in re.finditer(r"(?<![\w-]){}(?![\w-])".format(body), doc):
        start, end = match.span()
        beside = (doc[i] for i in (start - 1, end) if 0 <= i < len(doc))
        if not any(unicodedata.category(ch).startswith("M") for ch in beside):
            return True
    return False


def load_previews(root, slugs):
    """Parse and validate the preview declaration against .preview/ and the corpus; return its entries
    sorted by id, each as {id, file, rules}. `slugs` maps corpus id to slug. The file is shared with the
    preview-channel hooks manifest (load_preview_manifest validates its [[hook]] rows): every published
    preview hook has exactly one entry, a [[preview]] declaration here or a [[hook]] row naming its file, so
    a hook with both, or with neither, is refused. An absent declaration with no published preview hook is
    an empty list; every other disagreement raises ValueError (exit 2)."""
    published = _published_previews(root)
    decl = root / PREVIEW_DECL_REL
    if not _exists(decl):
        if published:
            raise ValueError("{} is absent but .preview/ publishes hook(s): {}".format(
                PREVIEW_DECL_REL, ", ".join(sorted(published))))
        return []
    data = load_toml(decl)
    top_extra = set(data) - {"preview", "hook"}
    if top_extra:
        raise ValueError("{}: unknown top-level key(s): {}".format(PREVIEW_DECL_REL,
                                                                  ", ".join(sorted(top_extra))))
    entries = data.get("preview", [])
    if not isinstance(entries, list):
        raise ValueError("{}: preview must be an array of tables".format(PREVIEW_DECL_REL))
    channel = data.get("hook", [])
    linked = set()
    for hook in channel if isinstance(channel, list) else []:
        if isinstance(hook, dict) and isinstance(hook.get("file"), str) and PREVIEW_FILE_RE.fullmatch(hook["file"]):
            linked.add(hook["file"][len(PREVIEW_DIR_REL) + 1:-len(".py")])
    out = []
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != PREVIEW_DECL_KEYS:
            raise ValueError("{}: every [[preview]] must be a table with exactly the keys {}".format(
                PREVIEW_DECL_REL, ", ".join(sorted(PREVIEW_DECL_KEYS))))
        pid = _req_str(entry, "id", "{}: [[preview]]".format(PREVIEW_DECL_REL))
        where = "{}: [[preview]] {}".format(PREVIEW_DECL_REL, pid)
        if not ID_RE.fullmatch(pid):
            raise ValueError("{}: id must match ^[a-z][a-z0-9-]*$".format(where))
        if any(p["id"] == pid for p in out):
            raise ValueError("{}: duplicate preview id".format(where))
        rules = entry["rules"]
        if not isinstance(rules, list) or not all(isinstance(r, str) for r in rules):
            raise ValueError("{}: rules must be a list of corpus-id strings (it may be empty)".format(where))
        if rules != sorted(set(rules)):
            raise ValueError("{}: rules must be unique and sorted".format(where))
        rel = "{}/{}.py".format(PREVIEW_DIR_REL, pid)
        if pid not in published:
            raise ValueError("{}: no published preview hook {}".format(where, rel))
        if pid in linked:
            raise ValueError("{}: {} also has a [[hook]] row; a published preview hook has exactly one "
                             "entry".format(where, rel))
        doc = _preview_docstring(root, rel)  # every declared file, whether or not it lists rules
        for rule in rules:
            if rule not in slugs:
                raise ValueError("{}: cites corpus-id '{}' not in .aiqt/core/rules/".format(where, rule))
            if not _names_slug(doc, slugs[rule]):
                raise ValueError("{}: the module docstring of {} does not name rule '{}' (slug {})".format(
                    where, rel, rule, slugs[rule]))
        unlisted = sorted(cid for cid, slug in slugs.items() if cid not in rules and _names_slug(doc, slug))
        if unlisted:
            raise ValueError("{}: the module docstring of {} names rule(s) the entry does not list: "
                             "{}".format(where, rel, ", ".join("{} (slug {})".format(cid, slugs[cid])
                                                               for cid in unlisted)))
        out.append({"id": pid, "file": rel, "rules": rules})
    undeclared = sorted(published - {p["id"] for p in out} - linked)
    if undeclared:
        raise ValueError("{}: published preview hook(s) with no entry: {}".format(
            PREVIEW_DECL_REL, ", ".join(undeclared)))
    return sorted(out, key=lambda p: p["id"])


def load_preview_manifest(path, root, plugin_ids):
    """Parse and validate the preview-channel hooks manifest; return its [[hook]] tables. Only a GENUINELY
    ABSENT file is an empty list (retiring the channel needs no edit here): the path is examined with lstat,
    which does not follow a link, so a symlink (dangling or not), a directory, or another non-regular file
    raises ValueError, and an unreadable or malformed one raises (ValueError/OSError -> exit 2). Each id must
    be unique here and absent from the plugin hooks manifest, and each file must be a readable regular
    .preview/<name>.py. The same file holds the [[preview]] declarations load_previews validates, so a file
    with no [[hook]] row is an empty channel."""
    try:
        st = os.lstat(str(path))
    except FileNotFoundError:
        return []
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("{}: the preview manifest must be a regular file, not a symlink or another file "
                         "type".format(path.name))
    data = load_toml(path)
    extra = set(data) - {"hook", "preview"}
    if extra:
        raise ValueError("{}: unknown top-level key(s): {}".format(path.name, ", ".join(sorted(extra))))
    hooks = data.get("hook", [])
    if not isinstance(hooks, list):
        raise ValueError("{}: hook must be an array of [[hook]] tables".format(path.name))
    seen = set()
    for hook in hooks:
        if not isinstance(hook, dict):
            raise ValueError("{}: every [[hook]] must be a table".format(path.name))
        unknown = set(hook) - PREVIEW_KEYS
        if unknown:
            raise ValueError("{}: [[hook]] unknown key(s): {}".format(path.name, ", ".join(sorted(unknown))))
        hid = _req_str(hook, "id", "{}: [[hook]]".format(path.name))
        where = "{}: [[hook]] {}".format(path.name, hid)
        if not ID_RE.fullmatch(hid):
            raise ValueError("{}: id must match ^[a-z][a-z0-9-]*$ (a kebab-case control id)".format(where))
        if hid in seen or hid in plugin_ids:
            raise ValueError("{}: duplicate hook id (unique across both hooks manifests)".format(where))
        seen.add(hid)
        rel = _req_str(hook, "file", where)
        if not PREVIEW_FILE_RE.fullmatch(rel) or not _readable_regular(root / rel):
            raise ValueError("{}: file must name a readable regular .preview/<name>.py".format(where))
        rules = hook.get("rules")
        if not isinstance(rules, list) or not rules or not all(isinstance(r, str) and CID_RE.fullmatch(r)
                                                                for r in rules):
            raise ValueError("{}: rules must be a non-empty list of corpus-id strings".format(where))
        if _req_str(hook, "platform", where) != "claude-code":
            raise ValueError("{}: platform must be claude-code".format(where))
        event = _req_str(hook, "event", where)
        if event not in PREVIEW_EVENTS:
            raise ValueError("{}: event '{}' is not a known hook event".format(where, event))
        if event in PREVIEW_TOOL_EVENTS:
            matcher = _req_str(hook, "matcher", where)
            try:
                re.compile(matcher)
            except re.error as exc:
                raise ValueError("{}: matcher is not a valid regex: {}".format(where, exc))
        elif "matcher" in hook:
            raise ValueError("{}: matcher is forbidden on the non-tool event {}".format(where, event))
        default = _req_str(hook, "default", where)
        if default not in ("block", "warn"):
            raise ValueError("{}: default must be block or warn".format(where))
        if default == "warn" and event not in PREVIEW_WARN_EVENTS:
            raise ValueError("{}: default 'warn' is not legal on {} (a preview hook has no bake stage)".format(
                where, event))
        if event in PREVIEW_WARN_ONLY_EVENTS and default != "warn":
            why = ("cannot block at the platform" if event in NONBLOCK_EVENTS else
                   "is held to a warn default by this pack's own choice (a preview hook does not refuse a "
                   "compaction)")
            raise ValueError("{}: event {} {}, so default must be 'warn'".format(where, event, why))
        if _req_str(hook, "class", where) not in ("b", "c"):
            raise ValueError("{}: class must be b or c (a is the gate axis; d is never authored)".format(where))
        _req_str(hook, "residue", where)  # required, never empty
    return hooks


def load_githooks_manifest(path, corpus_ids, taken_ids):
    """Parse and validate the git-side hooks manifest (.aiqt/core/githooks/manifest.toml); return its
    [[githook]] tables. A git hook is installed per clone and run by git, not by Claude Code, so it is
    neither a plugin hook nor a gate. Only a GENUINELY ABSENT file is an empty list: the path is examined
    with lstat, which does not follow a link, so a symlink (dangling or not), a directory, or another
    non-regular file raises ValueError, and an unreadable or malformed one raises (ValueError/OSError ->
    exit 2). The keys are exactly GITHOOK_KEYS; the id must be unique here and absent from `taken_ids` (the
    hook and gate ids); rules must be a non-empty, sorted, duplicate-free list of corpus ids that resolve in
    `corpus_ids`; events a non-empty, duplicate-free list drawn from GITHOOK_EVENTS; default block; class b
    or c; residue non-empty."""
    try:
        st = os.lstat(str(path))
    except FileNotFoundError:
        return []
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("{}: the githooks manifest must be a regular file, not a symlink or another file "
                         "type".format(GITHOOKS_MANIFEST_REL))
    data = load_toml(path)
    name = GITHOOKS_MANIFEST_REL
    extra = set(data) - {"version", "githook"}
    if extra:
        raise ValueError("{}: unknown top-level key(s): {}".format(name, ", ".join(sorted(extra))))
    # an exact int: a TOML true is a Python int equal to 1 and 1.0 a float equal to it, neither a version
    if type(data.get("version")) is not int or data.get("version") != 1:
        raise ValueError("{}: version must be the integer 1".format(name))
    githooks = data.get("githook", [])
    if not isinstance(githooks, list):
        raise ValueError("{}: githook must be an array of [[githook]] tables".format(name))
    seen = set()
    for gh in githooks:
        if not isinstance(gh, dict):
            raise ValueError("{}: every [[githook]] must be a table".format(name))
        missing = GITHOOK_KEYS - set(gh)
        if missing:
            raise ValueError("{}: [[githook]] missing key(s): {}".format(name, ", ".join(sorted(missing))))
        unknown = set(gh) - GITHOOK_KEYS
        if unknown:
            raise ValueError("{}: [[githook]] unknown key(s): {}".format(name, ", ".join(sorted(unknown))))
        gid = _req_str(gh, "id", "{}: [[githook]]".format(name))
        where = "{}: [[githook]] {}".format(name, gid)
        if not ID_RE.match(gid):
            raise ValueError("{}: id must match ^[a-z][a-z0-9-]*$ (a kebab-case control id)".format(where))
        if gid in seen or gid in taken_ids:
            raise ValueError("{}: duplicate id (unique across the githook, hook and gate ids)".format(where))
        seen.add(gid)
        rules = gh["rules"]
        if not isinstance(rules, list) or not rules or not all(isinstance(r, str) and CID_RE.match(r)
                                                                for r in rules):
            raise ValueError("{}: rules must be a non-empty list of corpus-id strings".format(where))
        if rules != sorted(set(rules)):
            raise ValueError("{}: rules must be unique and sorted".format(where))
        for rule in rules:
            if rule not in corpus_ids:
                raise ValueError("{}: cites corpus-id '{}' not in .aiqt/core/rules/".format(where, rule))
        events = gh["events"]
        if not isinstance(events, list) or not events or not all(isinstance(e, str) for e in events):
            raise ValueError("{}: events must be a non-empty list of git hook names".format(where))
        if len(set(events)) != len(events):
            raise ValueError("{}: events must not repeat".format(where))
        unknown_events = [e for e in events if e not in GITHOOK_EVENTS]
        if unknown_events:
            raise ValueError("{}: event(s) {} not one of {}".format(
                where, ", ".join(unknown_events), ", ".join(sorted(GITHOOK_EVENTS))))
        _req_str(gh, "entry", where)
        _req_str(gh, "install", where)
        if _req_str(gh, "default", where) != "block":
            raise ValueError("{}: default must be block".format(where))
        if _req_str(gh, "class", where) not in ("b", "c"):
            raise ValueError("{}: class must be b or c (a is the gate axis; d is never authored)".format(where))
        _req_str(gh, "residue", where)  # required, never empty
    return githooks


def roster_scripts(root):
    """Return (union, per_file): the isolated python3 -I -B tools/*.py scripts the roster files invoke, as a union set
    and as a per-file dict. Each ROSTER_FILES entry is read (an absent or unreadable roster raises
    OSError, fail-closed per the check-fails-closed rule, never an empty set); comment lines are dropped;
    ROSTER_RE matches are collected per file. A roster that parses to zero scripts is malformed
    (ValueError), mirroring gen_gensrc's zero-generators guard."""
    per_file = {}
    for rel in ROSTER_FILES:
        text = (root / rel).read_text(encoding="utf-8")  # OSError -> caller's fail-closed try
        scripts = set()
        for line in text.splitlines():
            # Strip an inline comment before matching (a conservative lexical cut, documented at
            # ROSTER_RE): the first space- or tab-preceded `#` ends a trailing comment, so
            # `true # python3 -I -B tools/ghost.py` (space or tab before the #) no longer miscounts ghost.py;
            # a leading "#" then drops a whole comment line. This does not parse the shell, so a token
            # inside a quoted argument or a heredoc may still be miscounted.
            code = re.split(r"[ \t]#", line, maxsplit=1)[0]
            if code.lstrip().startswith("#"):
                continue
            scripts.update(ROSTER_RE.findall(code))
        if not scripts:
            raise ValueError("roster {} names no python3 -I -B tools/*.py gate step (malformed)".format(rel))
        per_file[rel] = scripts
    union = set().union(*per_file.values())
    return union, per_file


def cross_checks(gates, hooks, corpus_ids, roster_union, per_file):
    """The manifests' outward references and the inverse roster, all fail-closed (ValueError -> exit 2)."""
    # No orphans: every rules element of every gate AND every hook resolves in the corpus.
    for gate in gates:
        for rule in gate["rules"]:
            if rule not in corpus_ids:
                raise ValueError("gates manifest: gate '{}' cites corpus-id '{}' not in .aiqt/core/rules/"
                                 .format(gate["id"], rule))
    for hook in hooks:
        for rule in hook["rules"]:
            if rule not in corpus_ids:
                raise ValueError("hooks manifest: hook '{}' cites corpus-id '{}' not in .aiqt/core/rules/"
                                 .format(hook["id"], rule))
    # Class d is never authored on a control (the rubric). Gates are already restricted to {a, c} by
    # load_gates_manifest; hooks reach a-d through gen_hooks.load_manifest, so re-check them here at the
    # ledger boundary (and re-check gates too, as defence in depth against a future loader change).
    for gate in gates:
        if gate["class"] == "d":
            raise ValueError("gates manifest: gate '{}' is class d; d is never authored on a control"
                             .format(gate["id"]))
    for hook in hooks:
        if hook["class"] == "d":
            raise ValueError("hooks manifest: hook '{}' is class d; d is never authored on a control"
                             .format(hook["id"]))
    # Inverse roster, bidirectional AND symmetric across the local mirror and CI. A roster script with no
    # manifest entry is an uncatalogued gate; a manifest entry whose script runs in no roster is a
    # linkage claim with no roster step; a script on one side only is an asymmetry
    # between the local mirror and the union of the CI workflows. All fail closed.
    manifest_scripts = {gate["script"] for gate in gates}
    local = per_file[LOCAL_ROSTER]
    ci = set().union(*(per_file[rel] for rel in CI_ROSTER_FILES))
    if local != ci:
        ci_name = " + ".join(CI_ROSTER_FILES)
        raise ValueError("roster asymmetry: {} and {} do not invoke the same gate scripts; only in {}: "
                         "{}; only in {}: {}".format(LOCAL_ROSTER, ci_name, LOCAL_ROSTER,
                                                     sorted(local - ci), ci_name, sorted(ci - local)))
    uncatalogued = sorted(roster_union - manifest_scripts)
    if uncatalogued:
        raise ValueError("roster script(s) with no gates-manifest entry (an uncatalogued gate): {}"
                         .format(", ".join(uncatalogued)))
    no_gate = sorted(manifest_scripts - roster_union)
    if no_gate:
        raise ValueError("gates-manifest script(s) run in no roster (a linkage claim with no roster step): "
                         "{}".format(", ".join(no_gate)))


def _hook_row(hook):
    """The ledger linkage row for one hook: id, event, optional matcher, platform, default, class,
    residue, carried verbatim from the manifest so the ledger cannot fork from its single edit point."""
    row = {"id": hook["id"], "event": hook["event"], "platform": hook["platform"],
           "default": hook["default"], "class": hook["class"], "residue": hook["residue"]}
    if "file" in hook:  # a preview-channel hook (preview.toml): name the channel and its shipped file
        row["channel"] = "preview"
        row["file"] = hook["file"]
    if "matcher" in hook:
        row["matcher"] = hook["matcher"]
    return row


def _gate_row(gate):
    """The ledger linkage row for one gate: id, script, platform, default, class, residue, verbatim."""
    return {"id": gate["id"], "script": gate["script"], "platform": gate["platform"],
            "default": gate["default"], "class": gate["class"], "residue": gate["residue"]}


def _githook_row(githook):
    """The ledger linkage row for one git-side hook: id, events, entry, install, default, class, residue,
    verbatim from the githooks manifest, and platform "git" (git runs it, in a clone that installed it)."""
    return {"id": githook["id"], "events": list(githook["events"]), "entry": githook["entry"],
            "install": githook["install"], "platform": "git", "default": githook["default"],
            "class": githook["class"], "residue": githook["residue"]}


def build_ledger(root):
    """The full .aiqt/enforceability.json text, rendered json.dumps(indent=2, sort_keys=True) plus a
    trailing newline for a deterministic byte-identity target. Raises ValueError/OSError on a malformed
    or unreadable input; the caller maps those to exit 2."""
    rules_dir = root / RULES_DIR_REL
    # dir_or_absent (not is_dir): an unreadable .aiqt/ parent must fail closed as exit 2, not
    # read as an absent corpus (which would emit an empty ledger, a false clean), and a corpus that is there
    # but cannot be read as a directory (a regular file, or a symlink that is dangling, whose target is not a
    # directory or resolves outside the root) is never read; a symlink to a directory inside the root is read.
    # dir_present, bound beneath root, then judges every component above it the same way.
    _present, problem = dir_or_absent(rules_dir, root)
    if problem is not None:
        raise ValueError("cannot build the ledger: {} {} (cannot evaluate)".format(rules_dir, problem))
    if not dir_present(rules_dir, root=root):
        raise ValueError("cannot build the ledger: no {} to load".format(rules_dir))
    corpus = load_corpus(rules_dir)
    corpus_ids = {str(fm["corpus-id"]) for _src, fm, _rel in corpus}
    slugs = {str(fm["corpus-id"]): str(fm["slug"]) for _src, fm, _rel in corpus}
    _plugin, hooks = load_manifest(root / HOOKS_MANIFEST_REL)
    hooks = list(hooks) + load_preview_manifest(root / PREVIEW_MANIFEST_REL, root, {h["id"] for h in hooks})
    gates = load_gates_manifest(root / GATES_MANIFEST_REL, root)
    roster_union, per_file = roster_scripts(root)
    cross_checks(gates, hooks, corpus_ids, roster_union, per_file)
    githooks = load_githooks_manifest(root / GITHOOKS_MANIFEST_REL, corpus_ids,
                                      {h["id"] for h in hooks} | {g["id"] for g in gates})
    previews = load_previews(root, slugs)

    entries = []
    for src, fm, _rel in sorted(corpus, key=lambda t: str(t[1]["corpus-id"])):
        cid = str(fm["corpus-id"])
        rule_hooks = sorted((h for h in hooks if cid in h["rules"]), key=lambda h: h["id"])
        rule_gates = sorted((g for g in gates if cid in g["rules"]), key=lambda g: g["id"])
        rule_githooks = sorted((g for g in githooks if cid in g["rules"]), key=lambda g: g["id"])
        if rule_gates:
            status = "gate-linked"
        elif rule_hooks or rule_githooks:
            status = "hook-linked"
        else:
            status = "prose-only"
        entries.append({
            "corpus-id": cid,
            "source": src.relative_to(root).as_posix(),
            "family": str(fm["family"]),
            "status": status,
            "hooks": [_hook_row(h) for h in rule_hooks],
            "gates": [_gate_row(g) for g in rule_gates],
            "githooks": [_githook_row(g) for g in rule_githooks],
            "previews": [p["id"] for p in previews if cid in p["rules"]],
        })
    obj = {"version": 1, "boundary": BOUNDARY, "rules": entries, "previews": previews}
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


def run(root, check):
    """Render the ledger into root/.aiqt/enforceability.json, or (check mode) report drift. Fail-closed
    (exit 2) on a bad input or an unreadable/unwritable file, mirroring the sibling generators."""
    try:
        text = build_ledger(root)
    except (ValueError, OSError) as exc:
        print("error: cannot build {} ({}); fail-closed".format(LEDGER_REL, exc), file=sys.stderr)
        return 2
    drifted = reconcile(root / LEDGER_REL, text, check, root)  # shared reconcile fail-closes (exit 2) on an
                                                         # OSError or an invalid-UTF-8 target
    if drifted:
        print("drift: {} is out of date; run tools/gen_enforceability.py".format(LEDGER_REL),
              file=sys.stderr)
        return 1
    if not check:
        # A console-only status summary; the artefact itself carries no counts and no score.
        obj = json.loads(text)
        counts = {}
        for entry in obj["rules"]:
            counts[entry["status"]] = counts.get(entry["status"], 0) + 1
        summary = ", ".join("{} {}".format(counts[s], s) for s in sorted(counts))
        print("wrote {} ({} rules: {})".format(LEDGER_REL, len(obj["rules"]), summary))
    return 0


def main():
    args = sys.argv[1:]
    if unknown_args_refused(args, "gen_enforceability.py [--check | --self-test]"):
        return 2
    if "--self-test" in args:
        return self_test_main()
    return run(repo_root(), "--check" in args)


# --- self-test ----------------------------------------------------------------------------------------
# Proves the generator's own fail-closed invariants against synthetic trees (the gen_hooks/gen_gensrc
# pattern), so gen_enforceability never becomes an ungated generator:
#   (a) a conformant tree generates (exit 0) and re-checks drift-clean (exit 0); the ledger exists, all
#       four synthetic rules derive the correct status (a hook+gate rule reads gate-linked yet still
#       lists its hook), and the boundary string is present at the top level,
#   (b) a mutated ledger fails --check (exit 1),
#   (c) a gates manifest citing an unknown corpus-id fails closed (exit 2): the no-orphan cross-check,
#   (d) an empty gate residue fails closed (exit 2),
#   (e) a gate class outside {a, c} (both "b" and a nonsense letter) fails closed (exit 2),
#   (f) a hook mutated to class "d" fails closed (exit 2): d never authored, even where gen_hooks accepts it,
#   (g) a roster script with no manifest entry fails closed (exit 2): the uncatalogued-gate direction,
#   (h) a manifest entry whose script runs in no roster fails closed (exit 2): a gate claim with no gate,
#   (i) a manifest `script` absent on disk fails closed (exit 2),
#   (j) an unreadable gates manifest fails closed (exit 2); skipped when the runner reads a chmod-0 file,
#   (k) a duplicate gate id, and separately a duplicate script, each fail closed (exit 2),
#   (l) a gates manifest absent entirely fails closed (exit 2): absence is never an empty roster,
#   (m) a roster file absent, and separately one yielding zero scripts, each fail closed (exit 2),
#   (n) a hooks manifest citing an unknown corpus-id fails closed (exit 2): the hook no-orphan direction,
#   (o) a gates manifest with an unknown top-level key, and separately an unknown [[gate]] entry key,
#       each fail closed (exit 2): the load_gates_manifest shape validation,
#   (p) a roster whose ONLY occurrence of a manifest script is inside an inline comment does not
#       enumerate that script, so its manifest entry reads as a linkage claim with no roster step and
#       fails closed (exit 2): proves the roster inline-comment strip (the quoted-argument / heredoc residual
#       stays a disclosed limit and is deliberately not asserted here).
#   (q) a tree with published preview hooks and a matching declaration lists every preview at the top
#       level and per rule, and a rule named only by a preview stays prose-only (a preview is never a
#       shipped control); with no .preview/ and no declaration every rule lists no preview,
#   (r) a published preview hook with no declaration entry, (s) an entry naming no published hook, (t) an
#       entry citing a rule whose slug the hook's own docstring does not name, (u) an entry citing an
#       unknown corpus-id, and (v) published preview hooks with the declaration absent each fail closed
#       (exit 2),
#   (w) a declared preview file that lists NO rules is still validated: one that is unreadable, not
#       UTF-8, a directory, a symlink, unparseable, too complex to parse (MemoryError or RecursionError),
#       coded other than UTF-8 (a lone-CR line 2 cookie included), with a cookie naming an unknown codec or
#       one that is not a text encoding (rot13, hex), or has no module docstring each fails closed (exit 2),
#   (x) a linked preview file that does not parse returns exit 2 from run() instead of raising,
#   (y) a slug with a letter (either case), digit, underscore or hyphen directly beside it is not named,
#       while the slug in another letter case between punctuation is named, and
#   (z) an entry whose docstring names a corpus slug it does not list fails closed (exit 2), with
#       naming defined exactly as in (y);
#   (ab) the preview-channel [[hook]] rows (the inline cases (ab) to (ab3)), and
#   (ac) one preview manifest holding both kinds generates (exit 0), each kind in its own ledger field,
#       while a published hook with an entry of each kind fails closed (exit 2);
#   (ad) a corpus symlinked to a directory inside the root is read, while one symlinked outside the root
#       fails closed (exit 2) with no ledger written;
#   (ae) a conformant githooks manifest is read into its rules' githooks rows (a githook alone makes a rule
#       hook-linked), an absent one is empty, and a bad [[githook]] entry or a non-regular manifest fails
#       closed (exit 2).
# These cases exercise this tool's OWN logic (the gates manifest shape, the class-d ledger boundary, the
# hook and gate no-orphan checks, the roster reconciliation, and drift). The corpus and hooks-manifest
# read-failure paths and the empty-hook-residue path are validated fail-closed by the reused loaders
# (gen_rules.load_corpus, gen_hooks.load_manifest) and covered by THEIR suites, so they are not
# re-tested here.
# A raised SystemExit anywhere in a run() call is caught by run_quiet and recorded as a FAILURE, so the
# self-test can never itself exit early (green or otherwise) on an unexpected raise.

_APEX = """---
corpus-id: apex01
origin: pack
family: aiqt
apex: true
slug: project-integrity
---
# Project integrity

The apex rule for the self-test corpus.
"""


def _rule_src(cid, facet, slug):
    return ("---\ncorpus-id: {}\norigin: pack\nfamily: aiqt\ntier: 10\nfacet: {}\nslug: {}\n---\n"
            "# {}\n\nA rule for the gen_enforceability self-test corpus.\n".format(cid, facet, slug, slug))


_HOOKS = """[plugin]
name = "aiqt-selftest-hooks"
version = "0.1.0"
description = "Self-test plugin."
author-name = "Self Test"
author-email = "selftest@example.invalid"
homepage = "https://example.invalid"
repository = "https://example.invalid/selftest"
license = "Apache-2.0"

[[hook]]
id = "hook-rule1"
rules = ["ruleaa"]
platform = "claude-code"
event = "PreToolUse"
matcher = "Bash"
handler = "h_one"
default = "block"
class = "b"
residue = "A self-test hook on rule 1."

[[hook]]
id = "hook-rule3"
rules = ["rulecc"]
platform = "claude-code"
event = "Stop"
handler = "h_two"
default = "warn"
class = "b"
residue = "A self-test hook on rule 3."
"""

_GATES = """[[gate]]
id = "gate-alpha"
script = "tools/g_alpha.py"
rules = ["ruleaa", "rulebb"]
platform = "ci"
default = "block"
class = "a"
residue = "A self-test drift gate."

[[gate]]
id = "gate-empty"
script = "tools/g_empty.py"
rules = []
platform = "ci"
default = "block"
class = "a"
residue = "A self-test explicit-empty gate."
"""

_ROSTER_SH = """#!/usr/bin/env bash
# a self-test roster mirror
run_gate "alpha-selftest" python3 -I -B tools/g_alpha.py --self-test
run_gate "alpha" python3 -I -B tools/g_alpha.py --check
run_gate "empty" python3 -I -B tools/g_empty.py
"""

_ROSTER_YML = """name: Quality
jobs:
  quality:
    steps:
      # a self-test CI roster
      - run: python3 -I -B tools/g_alpha.py --self-test
      - run: python3 -I -B tools/g_alpha.py --check
"""

_ROSTER_MSG_YML = """name: Message leaks
jobs:
  msg-leaks:
    steps:
      - run: python3 -I -B tools/g_empty.py
"""


_PREVIEW_ONE = '''"""A self-test preview hook motivated by the selftest-rule-dd rule."""
'''
_PREVIEW_TWO = '''"""A self-test preview hook whose docstring names no rule."""
'''
_PREVIEW_DECL = """[[preview]]
id = "p-one"
rules = ["ruledd"]

[[preview]]
id = "p-two"
rules = []
"""


def _add_previews(base):
    """Publish two preview hooks in .preview/ (one naming rule dd by slug, one naming no rule), a README
    that is not a hook, and a declaration matching them."""
    preview = base / ".preview"
    preview.mkdir()
    (preview / "README.md").write_text("# self-test preview channel\n", encoding="utf-8")
    (preview / "p-one.py").write_text(_PREVIEW_ONE, encoding="utf-8")
    (preview / "p-two.py").write_text(_PREVIEW_TWO, encoding="utf-8")
    (base / PREVIEW_DECL_REL).write_text(_PREVIEW_DECL, encoding="utf-8")
    return base


def _build(base):
    """A conformant synthetic tree: a mini corpus (apex + 4 rules), a hooks manifest citing rule 1 and
    rule 3, a gates manifest citing rule 1 (so one rule is hook+gate) and rule 2 plus an explicit-empty
    gate, the two gate script files, and the three roster files invoking exactly the manifest's scripts."""
    rules = base / ".aiqt" / "core" / "rules"
    rules.mkdir(parents=True)
    (rules / "00-project-integrity.md").write_text(_APEX, encoding="utf-8")
    (rules / "rule-aa.md").write_text(_rule_src("ruleaa", "TRUST", "selftest-rule-aa"), encoding="utf-8")
    (rules / "rule-bb.md").write_text(_rule_src("rulebb", "INTEG", "selftest-rule-bb"), encoding="utf-8")
    (rules / "rule-cc.md").write_text(_rule_src("rulecc", "QUALI", "selftest-rule-cc"), encoding="utf-8")
    (rules / "rule-dd.md").write_text(_rule_src("ruledd", "ACCUR", "selftest-rule-dd"), encoding="utf-8")
    hooks_dir = base / ".aiqt" / "core" / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / "manifest.toml").write_text(_HOOKS, encoding="utf-8")
    gates_dir = base / ".aiqt" / "core" / "gates"
    gates_dir.mkdir(parents=True)
    (gates_dir / "manifest.toml").write_text(_GATES, encoding="utf-8")
    tools = base / "tools"
    tools.mkdir(parents=True)
    (tools / "g_alpha.py").write_text("# self-test gate script\n", encoding="utf-8")
    (tools / "g_empty.py").write_text("# self-test gate script\n", encoding="utf-8")
    (tools / "run_all_checks.sh").write_text(_ROSTER_SH, encoding="utf-8")
    workflows = base / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "quality.yml").write_text(_ROSTER_YML, encoding="utf-8")
    (workflows / "msg-leaks.yml").write_text(_ROSTER_MSG_YML, encoding="utf-8")
    return base


def self_test_main():
    import io
    import os
    import shutil
    import tempfile
    from contextlib import redirect_stdout, redirect_stderr

    def run_quiet(root, check):
        # A raised SystemExit (e.g. reconcile's OSError path) is caught and returned as a non-int
        # sentinel so it registers as a FAILURE against any expected exit code, rather than aborting the
        # self-test or letting it exit early green.
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            try:
                return run(root, check)
            except SystemExit as exc:
                return "raised SystemExit({!r})".format(exc.code)

    def run_caught(root, check):
        # Like run_quiet, but an unexpected exception of any kind is also returned as a non-int
        # sentinel, so a case expecting exit 2 records a failure rather than crashing the self-test.
        try:
            return run_quiet(root, check)
        except Exception as exc:  # noqa: BLE001  the escape itself is what the case detects
            return "raised {}".format(type(exc).__name__)

    def replace_in(path, old, new):
        text = path.read_text(encoding="utf-8")
        if old not in text:
            failures.append("self-test setup: {!r} not found in {}".format(old, path.name))
        path.write_text(text.replace(old, new), encoding="utf-8")

    try:
        tmp = Path(tempfile.mkdtemp(prefix="aiqt-gen-enforceability-selftest-"))
    except OSError as exc:
        print("SELF-TEST ERROR: no writable temporary directory: {}".format(exc), file=sys.stderr)
        return 2
    failures = []
    skipped = []
    unread_manifest = None
    unread_previews = []

    # (opf) OPF-SELF-CONTAIN grammar-widening (change-carries-check): SCRIPT_RE and ROSTER_RE now
    # accept an opf/tools/*.py path as well as the current tools/*.py, while staying anchored so a
    # path under any other parent is still rejected. These module-level assertions fail without the
    # widening and are independent of the synthetic-tree cases below.
    if not SCRIPT_RE.fullmatch("tools/g_alpha.py"):
        failures.append("opf: SCRIPT_RE must still accept a current tools/*.py script")
    if not SCRIPT_RE.fullmatch("opf/tools/g_alpha.py"):
        failures.append("opf: SCRIPT_RE must accept an opf/tools/*.py script (grammar-widening)")
    if SCRIPT_RE.fullmatch("evil/tools/g_alpha.py"):
        failures.append("opf: SCRIPT_RE must stay anchored (no parent prefix other than opf/)")
    if ROSTER_RE.findall("python3 -I -B tools/g_alpha.py --check") != ["tools/g_alpha.py"]:
        failures.append("opf: ROSTER_RE must still extract a current tools/*.py roster step")
    if ROSTER_RE.findall("python3 -I -B opf/tools/g_alpha.py --check") != ["opf/tools/g_alpha.py"]:
        failures.append("opf: ROSTER_RE must extract an opf/tools/*.py roster step (grammar-widening)")

    try:
        # (a) Conformant tree: generate, re-check drift-clean, statuses correct, boundary present.
        good = tmp / "good"
        _build(good)
        if run_quiet(good, check=False) != 0:
            failures.append("conformant tree: generation expected exit 0")
        if run_quiet(good, check=True) != 0:
            failures.append("conformant tree: regeneration expected drift-clean exit 0")
        ledger = good / LEDGER_REL
        if not ledger.is_file():
            failures.append("conformant tree: expected {} to be written".format(LEDGER_REL))
        else:
            obj = json.loads(ledger.read_text(encoding="utf-8"))
            by_id = {e["corpus-id"]: e for e in obj.get("rules", [])}
            expected = {"ruleaa": "gate-linked", "rulebb": "gate-linked", "rulecc": "hook-linked",
                        "ruledd": "prose-only", "apex01": "prose-only"}
            for cid, status in expected.items():
                if cid not in by_id:
                    failures.append("conformant tree: rule {} missing from the ledger".format(cid))
                elif by_id[cid]["status"] != status:
                    failures.append("conformant tree: rule {} status {!r}, expected {!r}".format(
                        cid, by_id[cid]["status"], status))
            if "ruleaa" in by_id and (not by_id["ruleaa"]["hooks"] or not by_id["ruleaa"]["gates"]):
                failures.append("conformant tree: the hook+gate rule must list BOTH its hook and its gate")
            if obj.get("boundary") != BOUNDARY:
                failures.append("conformant tree: the boundary string is absent or altered")
            if obj.get("previews") != [] or any(e.get("previews") != [] for e in by_id.values()):
                failures.append("conformant tree: with no .preview/ every rule must list no preview")

        # (b) Mutated ledger fails --check (exit 1).
        if ledger.is_file():
            ledger.write_text(ledger.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            if run_quiet(good, check=True) != 1:
                failures.append("mutated {} expected exit 1 (drift)".format(LEDGER_REL))

        # (c) Gates manifest citing an unknown corpus-id fails closed (exit 2).
        unk = _build(tmp / "unknown-cid")
        replace_in(unk / GATES_MANIFEST_REL, 'rules = ["ruleaa", "rulebb"]', 'rules = ["nosuch9"]')
        if run_quiet(unk, check=True) != 2:
            failures.append("unknown corpus-id in the gates manifest expected exit 2 (fail-closed)")

        # (d) An empty gate residue fails closed (exit 2).
        dres = _build(tmp / "empty-residue")
        replace_in(dres / GATES_MANIFEST_REL, 'residue = "A self-test explicit-empty gate."',
                   'residue = ""')
        if run_quiet(dres, check=True) != 2:
            failures.append("empty gate residue expected exit 2 (fail-closed)")

        # (e) A gate class outside {a, c} fails closed (exit 2): both "b" and a nonsense letter.
        for bad in ("b", "z"):
            ecls = _build(tmp / ("bad-gate-class-" + bad))
            replace_in(ecls / GATES_MANIFEST_REL,
                       'class = "a"\nresidue = "A self-test drift gate."',
                       'class = "{}"\nresidue = "A self-test drift gate."'.format(bad))
            if run_quiet(ecls, check=True) != 2:
                failures.append("gate class {!r} outside {{a, c}} expected exit 2 (fail-closed)".format(bad))

        # (f) A hook mutated to class "d" fails closed (exit 2), even though gen_hooks would accept d.
        fhd = _build(tmp / "hook-class-d")
        replace_in(fhd / HOOKS_MANIFEST_REL,
                   'class = "b"\nresidue = "A self-test hook on rule 1."',
                   'class = "d"\nresidue = "A self-test hook on rule 1."')
        if run_quiet(fhd, check=True) != 2:
            failures.append("a hook control at class d expected exit 2 (d never authored)")

        # (g) A roster script with no manifest entry fails closed (exit 2): the uncatalogued-gate
        #     direction. Added to EVERY roster file so the sides stay symmetric and the uncatalogued check
        #     (not the asymmetry check) is the one exercised.
        gex = _build(tmp / "roster-extra")
        for rel in ROSTER_FILES:
            p = gex / rel
            p.write_text(p.read_text(encoding="utf-8") +
                         "\n# extra step\nrun: python3 -I -B tools/g_extra.py\n",
                         encoding="utf-8")
        if run_quiet(gex, check=True) != 2:
            failures.append("a roster script with no manifest entry expected exit 2 (uncatalogued gate)")

        # (h) A manifest entry whose script runs in no roster fails closed (exit 2): a gate claim with no
        #     gate. The script exists on disk (so load passes) but is absent from both rosters.
        hng = _build(tmp / "gate-no-roster")
        (hng / "tools" / "g_orphan.py").write_text("# self-test gate script\n", encoding="utf-8")
        gm = hng / GATES_MANIFEST_REL
        gm.write_text(gm.read_text(encoding="utf-8") +
                      '\n[[gate]]\nid = "gate-orphan"\nscript = "tools/g_orphan.py"\nrules = []\n'
                      'platform = "ci"\ndefault = "block"\nclass = "a"\n'
                      'residue = "A self-test orphan gate."\n', encoding="utf-8")
        if run_quiet(hng, check=True) != 2:
            failures.append("a manifest gate whose script runs in no roster expected exit 2 (no gate)")

        # (i) A manifest `script` absent on disk fails closed (exit 2): the stat probe in load.
        ims = _build(tmp / "gate-missing-script")
        gm = ims / GATES_MANIFEST_REL
        gm.write_text(gm.read_text(encoding="utf-8") +
                      '\n[[gate]]\nid = "gate-ghost"\nscript = "tools/g_ghost.py"\nrules = []\n'
                      'platform = "ci"\ndefault = "block"\nclass = "a"\n'
                      'residue = "A self-test ghost gate."\n', encoding="utf-8")
        if run_quiet(ims, check=True) != 2:
            failures.append("a manifest gate whose script is absent on disk expected exit 2 (fail-closed)")

        # (j) An unreadable gates manifest fails closed (exit 2). Skipped where the runner can still read
        #     a chmod-0 file (root/DAC-bypass), observed via os.access, as the sibling generators do.
        unread = _build(tmp / "unreadable-gates")
        unread_manifest = unread / GATES_MANIFEST_REL
        os.chmod(unread_manifest, 0)
        if os.access(unread_manifest, os.R_OK):
            skipped.append("j unreadable-gates-manifest")
        elif run_quiet(unread, check=True) != 2:
            failures.append("an unreadable gates manifest expected exit 2 (fail-closed)")
        os.chmod(unread_manifest, 0o644)  # restore so cleanup can remove it
        unread_manifest = None

        # (k) A duplicate gate id, and separately a duplicate script, each fail closed (exit 2).
        kid = _build(tmp / "dup-id")
        replace_in(kid / GATES_MANIFEST_REL, 'id = "gate-empty"', 'id = "gate-alpha"')
        if run_quiet(kid, check=True) != 2:
            failures.append("a duplicate gate id expected exit 2 (fail-closed)")
        kscript = _build(tmp / "dup-script")
        replace_in(kscript / GATES_MANIFEST_REL, 'script = "tools/g_empty.py"',
                   'script = "tools/g_alpha.py"')
        if run_quiet(kscript, check=True) != 2:
            failures.append("a duplicate gate script expected exit 2 (fail-closed)")
        # (k2) A gate id with a trailing newline (the TOML \n escape) fails closed (exit 2): ID_RE ends in $,
        #      which also matches just before a final newline, so only fullmatch refuses it.
        knl = _build(tmp / "id-newline")
        replace_in(knl / GATES_MANIFEST_REL, 'id = "gate-alpha"', 'id = "gate-alpha\\n"')
        if run_quiet(knl, check=True) != 2:
            failures.append("a gate id with a trailing newline expected exit 2 (fail-closed)")

        # (l) A gates manifest absent entirely fails closed (exit 2): absence is never an empty roster.
        lab = _build(tmp / "no-gates-manifest")
        (lab / GATES_MANIFEST_REL).unlink()
        if run_quiet(lab, check=True) != 2:
            failures.append("an absent gates manifest expected exit 2 (fail-closed)")

        # (m) A roster file absent, and separately one yielding zero scripts, each fail closed (exit 2).
        mabs = _build(tmp / "roster-absent")
        (mabs / ROSTER_FILES[0]).unlink()
        if run_quiet(mabs, check=True) != 2:
            failures.append("an absent roster file expected exit 2 (fail-closed)")
        mzero = _build(tmp / "roster-zero")
        (mzero / ROSTER_FILES[1]).write_text("name: Quality\n# no python3 gate steps here\n",
                                             encoding="utf-8")
        if run_quiet(mzero, check=True) != 2:
            failures.append("a roster file yielding zero scripts expected exit 2 (fail-closed)")
        rmsg = _build(tmp / "roster-ci-workflow-absent")
        (rmsg / CI_ROSTER_FILES[1]).unlink()
        if run_quiet(rmsg, check=True) != 2:
            failures.append("an absent second CI workflow expected exit 2 (fail-closed, never an empty side)")
        rasym = _build(tmp / "roster-asymmetry")
        replace_in(rasym / CI_ROSTER_FILES[1], "tools/g_empty.py", "tools/g_alpha.py --check")
        if run_quiet(rasym, check=True) != 2:
            failures.append("a gate script in the local mirror but in no CI workflow expected exit 2 "
                            "(roster asymmetry)")
        rci = _build(tmp / "roster-ci-only")
        replace_in(rci / LOCAL_ROSTER, "run_gate \"empty\" python3 -I -B tools/g_empty.py\n", "")
        if run_quiet(rci, check=True) != 2:
            failures.append("a gate script in a CI workflow but not in the local mirror expected exit 2 "
                            "(roster asymmetry)")

        # (n) A hooks manifest citing an unknown corpus-id fails closed (exit 2): the hook no-orphan
        #     direction, re-checked at the ledger boundary (case (c) is its gate twin).
        nhk = _build(tmp / "hook-unknown-cid")
        replace_in(nhk / HOOKS_MANIFEST_REL, 'rules = ["ruleaa"]', 'rules = ["nosuch9"]')
        if run_quiet(nhk, check=True) != 2:
            failures.append("an unknown corpus-id in the hooks manifest expected exit 2 (fail-closed)")

        # (o) A gates manifest with an unknown top-level key, and separately an unknown [[gate]] entry
        #     key, each fail closed (exit 2): the load_gates_manifest shape validation.
        otop = _build(tmp / "gates-unknown-top-key")
        gm = otop / GATES_MANIFEST_REL
        gm.write_text("bogus = 1\n" + gm.read_text(encoding="utf-8"), encoding="utf-8")
        if run_quiet(otop, check=True) != 2:
            failures.append("an unknown top-level key in the gates manifest expected exit 2 (fail-closed)")
        oent = _build(tmp / "gates-unknown-entry-key")
        replace_in(oent / GATES_MANIFEST_REL,
                   'class = "a"\nresidue = "A self-test drift gate."',
                   'class = "a"\nbogus = 1\nresidue = "A self-test drift gate."')
        if run_quiet(oent, check=True) != 2:
            failures.append("an unknown [[gate]] entry key expected exit 2 (fail-closed)")

        # (p) A roster whose ONLY occurrence of a manifest script is inside a TRAILING inline comment does
        #     not enumerate that script (the inline-comment strip), so its manifest entry reads as a linkage claim
        #     with no roster step and fails closed (exit 2). Without the strip the commented token would
        #     enumerate and the tree would read clean, so this case proves the tightened parser. Added to
        #     EVERY roster file so the sides stay symmetric and the no-roster (not the asymmetry) check
        #     fires. The quoted-argument / heredoc residual stays a disclosed limit, not asserted here.
        pinl = _build(tmp / "roster-inline-comment")
        (pinl / "tools" / "g_inline.py").write_text("# self-test gate script\n", encoding="utf-8")
        gm = pinl / GATES_MANIFEST_REL
        gm.write_text(gm.read_text(encoding="utf-8") +
                      '\n[[gate]]\nid = "gate-inline"\nscript = "tools/g_inline.py"\nrules = []\n'
                      'platform = "ci"\ndefault = "block"\nclass = "a"\n'
                      'residue = "A self-test inline-comment gate."\n', encoding="utf-8")
        for rel in ROSTER_FILES:
            p = pinl / rel
            p.write_text(p.read_text(encoding="utf-8") +
                         "\ntrue  # a commented step: python3 -I -B tools/g_inline.py --check\n",
                         encoding="utf-8")
        if run_quiet(pinl, check=True) != 2:
            failures.append("a manifest script named only in a roster inline comment must not enumerate "
                            "(inline-comment strip); expected exit 2 (a linkage claim with no roster step)")
        # (q) Published preview hooks with a matching declaration: listed at the top level and per rule,
        #     and a rule named only by a preview keeps its prose-only status.
        qtree = _add_previews(_build(tmp / "previews"))
        if run_quiet(qtree, check=False) != 0:
            failures.append("preview tree: generation expected exit 0")
        else:
            qobj = json.loads((qtree / LEDGER_REL).read_text(encoding="utf-8"))
            want = [{"id": "p-one", "file": ".preview/p-one.py", "rules": ["ruledd"]},
                    {"id": "p-two", "file": ".preview/p-two.py", "rules": []}]
            if qobj.get("previews") != want:
                failures.append("preview tree: top-level previews {!r}, expected {!r}".format(
                    qobj.get("previews"), want))
            qby = {e["corpus-id"]: e for e in qobj.get("rules", [])}
            if qby.get("ruledd", {}).get("previews") != ["p-one"]:
                failures.append("preview tree: rule dd must list the preview that names it")
            if qby.get("ruledd", {}).get("status") != "prose-only":
                failures.append("preview tree: a preview must never change a status (rule dd prose-only)")
            if qby.get("ruleaa", {}).get("previews") != []:
                failures.append("preview tree: a rule no preview names must list none")

        # (r) A published preview hook with no declaration entry fails closed.
        rtree = _add_previews(_build(tmp / "preview-undeclared"))
        (rtree / ".preview" / "p-three.py").write_text(_PREVIEW_TWO, encoding="utf-8")
        if run_quiet(rtree, check=False) != 2:
            failures.append("a published preview hook with no declaration entry expected exit 2")
        # (s) A declaration entry naming no published hook fails closed.
        stree = _add_previews(_build(tmp / "preview-unpublished"))
        (stree / ".preview" / "p-two.py").unlink()
        if run_quiet(stree, check=False) != 2:
            failures.append("a declaration entry with no published hook expected exit 2")
        # (t) A declared rule the hook's own docstring does not name fails closed.
        ttree = _add_previews(_build(tmp / "preview-unnamed-rule"))
        replace_in(ttree / PREVIEW_DECL_REL, 'id = "p-two"\nrules = []', 'id = "p-two"\nrules = ["rulecc"]')
        if run_quiet(ttree, check=False) != 2:
            failures.append("a declared rule the preview's docstring does not name expected exit 2")
        # (u) A declared unknown corpus-id fails closed.
        utree = _add_previews(_build(tmp / "preview-unknown-cid"))
        replace_in(utree / PREVIEW_DECL_REL, 'rules = ["ruledd"]', 'rules = ["nosuch9"]')
        if run_quiet(utree, check=False) != 2:
            failures.append("a declared unknown corpus-id expected exit 2")
        # (v) Published preview hooks with the declaration absent fail closed.
        vtree = _add_previews(_build(tmp / "preview-no-decl"))
        (vtree / PREVIEW_DECL_REL).unlink()
        if run_quiet(vtree, check=False) != 2:
            failures.append("published preview hooks with no declaration expected exit 2")
        # (w) A declared file that lists no rules is validated all the same.
        wcases = (
            ("not UTF-8", lambda f: f.write_bytes(b"\xff\n")),
            ("a directory", lambda f: (f.unlink(), f.mkdir())),
            ("a symlink", lambda f: (f.unlink(), f.with_name("target.txt").write_text(
                '"""A valid hook body reached through a link."""\n', encoding="utf-8"),
                f.symlink_to("target.txt"))),
            ("unparseable", lambda f: f.write_text("def (:\n", encoding="utf-8")),
            ("without a module docstring", lambda f: f.write_text("X = 1\n", encoding="utf-8")),
            ("with a whitespace-only module docstring",
             lambda f: f.write_text('""" \n """\n', encoding="utf-8")),
            ("with an unknown coding cookie",
             lambda f: f.write_bytes(b'# coding: not_an_encoding\n"""No named rule."""\n')),
            ("with a latin-1 coding cookie",
             lambda f: f.write_bytes(b'# -*- coding: latin-1 -*-\n"""A doc."""\n')),
            ("with a byte order mark beside a latin-1 cookie",
             lambda f: f.write_bytes(b'\xef\xbb\xbf# coding: latin-1\n"""A doc."""\n')),
            ("too complex to parse", lambda f: f.write_text('"""A doc."""\nx = ' + "-" * 100000 + "1\n",
                                                            encoding="utf-8")),
            ("too deep to compile (RecursionError)", lambda f: f.write_text(
                '"""A doc."""\nx = ' + "+".join(["1"] * 200000) + "\n", encoding="utf-8")),
            ("with a rot13 coding cookie (a codec that is not a text encoding: LookupError)",
             lambda f: f.write_bytes(b'# coding: rot13\n"""A doc."""\n')),
            ("with a hex coding cookie", lambda f: f.write_bytes(b'# coding: hex\n"""A doc."""\n')),
            ("with a latin-1 cookie on a lone-CR line 2",
             lambda f: f.write_bytes(b'\r# coding: latin-1\r"""Doc caf\xc3\xa9."""\r')),
            ("with a latin-1 cookie on a lone-CR line 2 in an LF-ended file",
             lambda f: f.write_bytes(b'\r# coding: latin-1\r"""Doc caf\xc3\xa9."""\n')),
        )
        for wi, (wname, wmutate) in enumerate(wcases):
            wtree = _add_previews(_build(tmp / "preview-empty-bad-{}".format(wi)))
            wmutate(wtree / ".preview" / "p-two.py")
            got = run_caught(wtree, check=False)
            if got != 2:
                failures.append("a rule-less declared preview file {} expected exit 2, got {!r}".format(
                    wname, got))
        wtree = _add_previews(_build(tmp / "preview-empty-unreadable"))
        wfile = wtree / ".preview" / "p-two.py"
        os.chmod(wfile, 0)
        try:
            if os.access(wfile, os.R_OK):
                skipped.append("w unreadable-preview")
            else:
                got = run_caught(wtree, check=False)
                if got != 2:
                    failures.append("an unreadable rule-less preview file expected exit 2, got "
                                    "{!r}".format(got))
        finally:
            os.chmod(wfile, 0o644)
        # (x) A linked preview file that does not parse returns exit 2 rather than raising SyntaxError.
        xtree = _add_previews(_build(tmp / "preview-linked-syntax"))
        (xtree / ".preview" / "p-one.py").write_text("def (:\n", encoding="utf-8")
        got = run_caught(xtree, check=True)
        if got != 2:
            failures.append("a linked preview file that does not parse expected exit 2, got {!r}".format(got))
        # (y) The slug boundary: any word character or hyphen beside the slug means it is not named.
        for yi, (ydoc, ywant) in enumerate((
                ("Xselftest-rule-ddX", 2), ("xselftest-rule-ddx", 2), ("_selftest-rule-dd_", 2),
                ("9selftest-rule-dd", 2), ("selftest-rule-dd-x", 2), ("-selftest-rule-dd", 2),
                ("selftest-rule-dd\u00e9", 2), ("\u017felftest-rule-dd", 2), ("selftest-rule-dd\u0301", 2),
                ("e\u0301selftest-rule-dd", 2), ("Motivated by (SELFTEST-RULE-DD).", 0))):
            ytree = _add_previews(_build(tmp / "preview-boundary-{}".format(yi)))
            (ytree / ".preview" / "p-one.py").write_text('"""{}"""\n'.format(ydoc), encoding="utf-8")
            got = run_caught(ytree, check=False)
            if got != ywant:
                failures.append("a p-one docstring {!r} expected exit {}, got {!r}".format(ydoc, ywant, got))
        # (z) The reverse direction: a docstring naming a corpus slug its entry does not list fails closed,
        #     so an entry cannot hide a rule behind rules = [] (same naming predicate as (y)).
        for zi, (zdoc, zwant) in enumerate((
                ("Motivated by selftest-rule-cc.", 2), ("Motivated by Selftest-Rule-CC.", 2),
                ("Motivated by selftest-rule-ccx.", 0), ("Motivated by selftest_rule_cc.", 0))):
            ztree = _add_previews(_build(tmp / "preview-unlisted-{}".format(zi)))
            (ztree / ".preview" / "p-two.py").write_text('"""{}"""\n'.format(zdoc), encoding="utf-8")
            got = run_caught(ztree, check=False)
            if got != zwant:
                failures.append("a rule-less p-two docstring {!r} expected exit {}, got {!r}".format(
                    zdoc, zwant, got))
        # (aa) The bytes Python reads decide: the docstring checked is the one Python sees. A unicode_escape
        #      cookie that makes Python's docstring name rule cc behind rules = [] fails closed; a UTF-8 byte
        #      order mark is Python and is accepted, and the reverse check still reads through it; a cookie
        #      naming UTF-8 is accepted. A lone CR ends a line for Python, so cookie-like text inside a docstring on
        #      a CR-delimited line 2, or a cookie on line 3, is no cookie and the file is accepted.
        for ai, (abytes, awant) in enumerate((
                (b'# coding: unicode_escape\nr"""Motivated by \\x73elftest-rule-cc."""\n', 2),
                (b'\xef\xbb\xbf"""A self-test preview hook whose docstring names no rule."""\n', 0),
                (b'\xef\xbb\xbf"""Motivated by selftest-rule-cc."""\n', 2),
                (b'# -*- coding: utf-8 -*-\n"""A doc."""\n', 0), (b'# coding: utf8\n"""A doc."""\n', 0),
                (b'# comment\r"""# coding: latin-1"""\r', 0),
                (b'# comment\r"""# coding: not_an_encoding"""\r', 0),
                (b'# a\r# b\r# coding: latin-1\r"""A doc."""\r', 0),
                (b'# a\r\n"""A doc."""\r\n', 0))):
            atree = _add_previews(_build(tmp / "preview-bytes-{}".format(ai)))
            (atree / ".preview" / "p-two.py").write_bytes(abytes)
            got = run_caught(atree, check=False)
            if got != awant:
                failures.append("a rule-less p-two file {!r} expected exit {}, got {!r}".format(
                    abytes, awant, got))

        # (ac) One preview manifest holding both kinds: p-one and p-two declared by [[preview]] and a third
        #      published hook linked by a [[hook]] row generate (exit 0), each kind in its own ledger field;
        #      a [[hook]] row naming a declared hook's file gives it two entries and fails closed (exit 2).
        both_hook = ("\n[[hook]]\nid = \"pv-both\"\nfile = \".preview/{}.py\"\nrules = [\"rulebb\"]\n"
                     "platform = \"claude-code\"\nevent = \"Stop\"\ndefault = \"block\"\nclass = \"b\"\n"
                     "residue = \"A self-test preview-channel hook.\"\n")
        ctree = _add_previews(_build(tmp / "preview-both-kinds"))
        (ctree / ".preview" / "p-three.py").write_text("# self-test preview hook\n", encoding="utf-8")
        cdecl = ctree / PREVIEW_DECL_REL
        cdecl.write_text(cdecl.read_text(encoding="utf-8") + both_hook.format("p-three"), encoding="utf-8")
        if run_quiet(ctree, check=False) != 0:
            failures.append("preview manifest with both kinds: generation expected exit 0")
        else:
            cobj = json.loads((ctree / LEDGER_REL).read_text(encoding="utf-8"))
            crows = {e["corpus-id"]: e for e in cobj.get("rules", [])}.get("rulebb", {}).get("hooks", [])
            if [p["id"] for p in cobj.get("previews", [])] != ["p-one", "p-two"] or not any(
                    r.get("id") == "pv-both" and r.get("channel") == "preview" for r in crows):
                failures.append("preview manifest with both kinds: each kind must land in its own ledger field")
        dtree = _add_previews(_build(tmp / "preview-two-entries"))
        ddecl = dtree / PREVIEW_DECL_REL
        ddecl.write_text(ddecl.read_text(encoding="utf-8") + both_hook.format("p-two"), encoding="utf-8")
        if run_quiet(dtree, check=False) != 2:
            failures.append("a published hook with a [[preview]] entry and a [[hook]] row expected exit 2")

        # (ab) The preview-channel manifest: a conformant preview hook links its rule as a hook row that
        #     carries "channel": "preview" and its file (rule dd turns hook-linked), and a SessionStart warn
        #     row is accepted; a preview file that is absent, a directory, a FIFO, a symlink, or unreadable,
        #     an id that duplicates a plugin hook id, an unknown corpus-id, a class a or d, an unknown entry
        #     key, an unknown platform, event, or default, a tool event without a matcher or with an invalid
        #     one, a matcher on a non-tool event, a block default on SessionStart or PreCompact, and a warn
        #     default on PreToolUse each fail closed (exit 2).
        def preview_tree(name, hid="pv-hook", rule="ruledd", cls="b", extra="", make_file="file",
                         event="Stop", default="block", platform="claude-code"):
            t = _build(tmp / name)
            (t / ".preview").mkdir()
            target = t / ".preview" / "pv-hook.py"
            if make_file in ("file", "unreadable"):
                target.write_text("# self-test preview hook\n", encoding="utf-8")
                if make_file == "unreadable":
                    target.chmod(0)
                    unread_previews.append(target)
            elif make_file == "dir":
                target.mkdir()
            elif make_file == "fifo":
                os.mkfifo(str(target))
            elif make_file == "symlink":
                (t / ".preview" / "real.py").write_text("# self-test preview hook\n", encoding="utf-8")
                target.symlink_to("real.py")
            (t / PREVIEW_MANIFEST_REL).write_text(
                '[[hook]]\nid = "{}"\nfile = ".preview/pv-hook.py"\nrules = ["{}"]\nplatform = "{}"\n'
                'event = "{}"\ndefault = "{}"\nclass = "{}"\n{}residue = "A self-test preview hook."\n'
                .format(hid, rule, platform, event, default, cls, extra), encoding="utf-8")
            return t
        qgood = preview_tree("preview-good")
        if run_quiet(qgood, check=False) != 0:
            failures.append("preview: a conformant preview manifest expected exit 0")
        else:
            entry = {e["corpus-id"]: e for e in json.loads((qgood / LEDGER_REL).read_text(
                encoding="utf-8"))["rules"]}.get("ruledd", {})
            rows = entry.get("hooks", [])
            if entry.get("status") != "hook-linked" or len(rows) != 1 or rows[0].get("channel") != "preview" \
                    or rows[0].get("file") != ".preview/pv-hook.py":
                failures.append("preview: the preview hook must link ruledd as a preview-channel hook row")
        if run_quiet(preview_tree("preview-sessionstart-warn", event="SessionStart", default="warn"),
                     check=False) != 0:
            failures.append("preview: a SessionStart warn preview hook expected exit 0")
        bash = 'matcher = "Bash"\n'
        cases = [("preview-no-file", dict(make_file=None)), ("preview-dir-file", dict(make_file="dir")),
                 ("preview-fifo-file", dict(make_file="fifo")), ("preview-symlink", dict(make_file="symlink")),
                 ("preview-dup-id", dict(hid="hook-rule1")), ("preview-orphan", dict(rule="nosuch9")),
                 ("preview-class-d", dict(cls="d")), ("preview-class-a", dict(cls="a")),
                 ("preview-unknown-key", dict(extra="bogus = 1\n")), ("preview-platform", dict(platform="cursor")),
                 ("preview-event", dict(event="NoSuchEvent")), ("preview-default", dict(default="ask")),
                 ("preview-no-matcher", dict(event="PostToolUse")),
                 ("preview-bad-matcher", dict(event="PostToolUse", extra='matcher = "("\n')),
                 ("preview-stray-matcher", dict(extra=bash)),
                 ("preview-sessionstart-block", dict(event="SessionStart")),
                 ("preview-precompact-block", dict(event="PreCompact")),
                 ("preview-pretooluse-warn", dict(event="PreToolUse", default="warn", extra=bash))]
        if os.geteuid() != 0:  # a privileged process reads a mode-000 file, so the case cannot fail there
            cases.append(("preview-unreadable-file", dict(make_file="unreadable")))
        else:
            skipped.append("preview-unreadable-file")
        for name, kwargs in cases:
            if run_quiet(preview_tree(name, **kwargs), check=False) != 2:
                failures.append("preview: case {} expected exit 2 (fail-closed)".format(name))
        # (ab2) Only a genuinely absent preview manifest is an empty channel (exit 0); a manifest that is a
        #      dangling symlink, a symlink to a conformant manifest, or a directory fails closed (exit 2).
        if run_quiet(_build(tmp / "preview-manifest-absent"), check=False) != 0:
            failures.append("preview: an absent preview manifest expected exit 0 (an empty channel)")
        for name in ("preview-manifest-dangling", "preview-manifest-symlink", "preview-manifest-dir"):
            t = preview_tree(name)
            m = t / PREVIEW_MANIFEST_REL
            if name.endswith("dangling"):
                m.unlink()
                m.symlink_to("missing-preview.toml")
            elif name.endswith("symlink"):
                m.rename(m.with_name("real-preview.toml"))
                m.symlink_to("real-preview.toml")
            else:
                m.unlink()
                m.mkdir()
            if run_quiet(t, check=False) != 2:
                failures.append("preview: case {} expected exit 2 (fail-closed)".format(name))
        # (ab3) The PreCompact warn rule is the pack's own choice: its refusal must not claim a platform limit.
        pc = preview_tree("preview-precompact-reason", event="PreCompact")
        try:
            load_preview_manifest(pc / PREVIEW_MANIFEST_REL, pc, set())
            failures.append("preview: a PreCompact block default must be refused")
        except ValueError as exc:
            if "cannot block at the platform" in str(exc) or "own choice" not in str(exc):
                failures.append("preview: the PreCompact refusal must state the pack's own choice, not a "
                                "platform limit")
        # (ad) A .aiqt/core/rules that is a symlink to the corpus moved elsewhere inside the root is read (exit 0,
        #      the ledger written); one to the corpus moved outside the root (so following it would build a
        #      clean ledger) fails closed (exit 2) with no ledger written, never followed out of the repository.
        for where, want in (("in-root", 0), ("outside", 2)):
            t = _build(tmp / ("corpus-" + where))
            corpus = t / RULES_DIR_REL
            target = t / "shared" / "rules" if where == "in-root" else tmp / "outside-corpus"
            target.parent.mkdir(exist_ok=True)
            shutil.move(str(corpus), str(target))
            corpus.symlink_to(target if where == "outside" else os.path.relpath(target, corpus.parent))
            got = run_caught(t, check=False)
            if got != want or (t / LEDGER_REL).is_file() != (want == 0):
                failures.append("a corpus that is a symlink {} expected exit {} with the ledger {}, got {}".format(
                    where, want, "written" if want == 0 else "not written", got))

        # (ae) The git-side hooks manifest: a conformant [[githook]] row is read into the ledger as a githook
        #      row on its rule (rule dd turns hook-linked, rule aa stays gate-linked yet lists its githook),
        #      every rule carries a githooks array, and a bad entry fails closed (exit 2).
        def githook_tree(name, body=None, rules='["ruleaa", "ruledd"]', hid="gh-one", events='["pre-commit", '
                         '"pre-push"]', default="block", cls="c", extra="", residue="A self-test git hook."):
            t = _build(tmp / name)
            ghdir = t / ".aiqt" / "core" / "githooks"
            ghdir.mkdir(parents=True)
            if body is None:
                body = ('version = 1\n\n[[githook]]\nid = "{}"\nrules = {}\nevents = {}\nentry = "run me"\n'
                        'install = "install me"\ndefault = "{}"\nclass = "{}"\n{}residue = "{}"\n'
                        .format(hid, rules, events, default, cls, extra, residue))
            (ghdir / "manifest.toml").write_text(body, encoding="utf-8")
            return t
        egood = githook_tree("githook-good")
        if run_quiet(egood, check=False) != 0 or run_quiet(egood, check=True) != 0:
            failures.append("githook: a conformant githooks manifest expected exit 0 and a drift-clean check")
        else:
            eby = {e["corpus-id"]: e for e in json.loads((egood / LEDGER_REL).read_text(
                encoding="utf-8"))["rules"]}
            want_row = {"id": "gh-one", "events": ["pre-commit", "pre-push"], "entry": "run me",
                        "install": "install me", "platform": "git", "default": "block", "class": "c",
                        "residue": "A self-test git hook."}
            if eby.get("ruledd", {}).get("githooks") != [want_row] or \
                    eby.get("ruledd", {}).get("status") != "hook-linked":
                failures.append("githook: rule dd must list the githook row and read hook-linked")
            if eby.get("ruleaa", {}).get("status") != "gate-linked" or \
                    eby.get("ruleaa", {}).get("githooks") != [want_row]:
                failures.append("githook: rule aa must stay gate-linked and list its githook row")
            if any(e.get("githooks") != [] for c, e in eby.items() if c not in ("ruleaa", "ruledd")):
                failures.append("githook: a rule no githook cites must list an empty githooks array")
        if run_quiet(_build(tmp / "githook-absent"), check=False) != 0:
            failures.append("githook: an absent githooks manifest expected exit 0 (no githook)")
        ecases = [("githook-orphan", dict(rules='["nosuch9"]')),
                  ("githook-empty-rules", dict(rules="[]")),
                  ("githook-unsorted-rules", dict(rules='["ruledd", "ruleaa"]')),
                  ("githook-bad-id", dict(hid="Bad_Id")),
                  ("githook-gate-id", dict(hid="gate-alpha")),
                  ("githook-hook-id", dict(hid="hook-rule1")),
                  ("githook-bad-event", dict(events='["post-commit"]')),
                  ("githook-no-events", dict(events="[]")),
                  ("githook-warn", dict(default="warn")),
                  ("githook-class-a", dict(cls="a")),
                  ("githook-class-d", dict(cls="d")),
                  ("githook-unknown-key", dict(extra="bogus = 1\n")),
                  ("githook-empty-residue", dict(residue="")),
                  ("githook-no-version", dict(body='[[githook]]\nid = "gh-one"\n')),
                  ("githook-dup-id", dict(body=None))]
        for name, kwargs in ecases:
            t = githook_tree(name, **kwargs)
            if name == "githook-dup-id":
                m = t / GITHOOKS_MANIFEST_REL
                text = m.read_text(encoding="utf-8")
                m.write_text(text + text[text.index("[[githook]]"):], encoding="utf-8")
            got = run_caught(t, check=False)
            if got != 2:
                failures.append("githook: case {} expected exit 2 (fail-closed), got {!r}".format(name, got))
        for name in ("githook-manifest-symlink", "githook-manifest-dir"):
            t = githook_tree(name)
            m = t / GITHOOKS_MANIFEST_REL
            if name.endswith("symlink"):
                m.rename(m.with_name("real.toml"))
                m.symlink_to("real.toml")
            else:
                m.unlink()
                m.mkdir()
            if run_caught(t, check=False) != 2:
                failures.append("githook: case {} expected exit 2 (fail-closed)".format(name))
        # A TOML true is a Python int equal to 1 and 1.0 a float equal to it: neither is the integer version 1,
        # so each fails closed by its version check (githook-good, the same manifest at version = 1, is the
        # control that reads).
        version_got = []
        for value in ("true", "1.0"):
            t = githook_tree("githook-version-" + value.replace(".", "-"))
            replace_in(t / GITHOOKS_MANIFEST_REL, "version = 1\n", "version = {}\n".format(value))
            try:
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    load_githooks_manifest(t / GITHOOKS_MANIFEST_REL, set(), set())
                version_got.append("reads")
            except ValueError as exc:
                version_got.append("refused by version" if "version must be the integer 1" in str(exc)
                                   else str(exc))
            got = run_caught(t, check=False)
            version_got.append(got)
        if version_got != ["refused by version", 2, "refused by version", 2]:
            failures.append("githook: version = true and version = 1.0 expected a version refusal and exit 2, "
                            "got {!r}".format(version_got))

        # .aiqt/ above the ledger symlinked outside the root fails closed (exit 2) in --check and write mode with
        # the ledger there untouched; symlinked inside the root, it is read and the ledger rewritten there.
        failures.extend(linked_dir_failures(tmp, "aiqt", _build, run, ".aiqt", LEDGER_REL))
    finally:
        if unread_manifest is not None:
            os.chmod(unread_manifest, 0o644)  # restore even on an unexpected early exit
        for path in unread_previews:
            os.chmod(str(path), 0o644)
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print("SELF-TEST FAIL:")
        for failure in failures:
            print("  - " + failure)
        return 1
    note = ("" if not skipped else
            " NOTE: skipped {} case(s) the runner cannot exercise (chmod-0 still readable): {}"
            .format(len(skipped), ", ".join(skipped)))
    print("SELF-TEST PASS: a conformant tree generates and regenerates drift-clean with every rule's "
          "status derived correctly (a hook+gate rule reads gate-linked yet lists both controls) and the "
          "boundary string present; a mutated ledger fails --check (exit 1); and an unknown corpus-id, an "
          "empty gate residue, a gate class outside {a, c}, a hook at class d, a roster script with no "
          "manifest entry, a manifest gate running in no roster, a missing gate script, an unreadable "
          "gates manifest, a duplicate gate id, a duplicate gate script, an absent gates manifest, an "
          "absent roster file, a roster with zero scripts, an unknown corpus-id in the hooks manifest, an "
          "unknown gates-manifest top-level key, an unknown [[gate]] entry key, and a manifest script "
          "named only inside a roster inline comment all fail closed (exit 2); preview hooks are listed "
          "at the top level and per rule without changing a status, and an undeclared or unpublished "
          "preview, a declared rule the hook's docstring does not name, a docstring naming a rule its entry "
          "does not list (read from the bytes Python reads, a UTF-8 byte order mark included), a declared "
          "preview file that is unreadable, not UTF-8, coded other than UTF-8 (a cookie on a lone-CR line "
          "included) or with a cookie naming an unknown or non-text codec, not a regular file, unparseable, too complex to parse, or without a non-blank docstring "
          "(rules listed or not), an unknown declared corpus-id, and an absent declaration beside published "
          "previews all fail closed (exit 2); a preview-channel hook links its rule as a preview row and a "
          "SessionStart warn preview row is accepted, and a preview hook whose file is absent, a directory, a "
          "FIFO, a symlink, or unreadable, or with a duplicate id, an unknown corpus-id, class a or d, an "
          "unknown key, platform, event, or default, a missing, invalid, or stray matcher, a block default on "
          "SessionStart or PreCompact (the latter refused as the pack's own choice, not as a platform limit), "
          "or a warn default on PreToolUse fails closed (exit 2); an absent preview manifest is an empty "
          "channel, and one that is a dangling symlink, a symlink, or a directory fails closed (exit 2); one "
          "manifest holding both kinds generates, and a published hook with an entry of each kind fails "
          "closed (exit 2); a corpus symlinked inside the root is read, and one symlinked outside the root "
          "fails closed (exit 2) with no ledger written; a githooks manifest row is read into its rules' "
          "githooks arrays (a githook alone makes a rule hook-linked), an absent githooks manifest is "
          "empty, and a githook with an orphan, empty or unsorted rules list, a bad or colliding id, an "
          "unknown or empty events list, a non-block default, class a or d, an unknown key, an empty "
          "residue, a missing version, a duplicate id, or a manifest that is a symlink or a directory "
          "fails closed (exit 2)" + note)
    return 0


if __name__ == "__main__":
    sys.exit(main())
