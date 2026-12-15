#!/usr/bin/env python3
"""The shared plugin-release contract test (split plan S), rule 1: the names, the packaging threshold and the
plugin set come only from component A, tools/_plugin_release_model.py. The builder keeps its own copies until
it moves onto A (split plan component D), and so does the checksum gate (component C) for the threshold, while
its archive names and plugin list come from calls into the builder, so those comparisons repeat the builder's;
gen_skill keeps its own copy of the
threshold and the skill archive name (A's module docstring names no component that moves gen_skill onto A); and
gen_hooks keeps its own plugin name rules until it moves onto A (component D). So this test pins A to those copies
as they stand: a change to one side that the other does not share fails a row here, for the changes each row
below names (the samples and expressions it compares).

Rows; each comparison row has a flip that runs the row again with one definition changed and requires the row to
report it (the plugin-set row's flip re-runs both its fixture leg and its live-marketplace leg; the fixture-layout
row named under gen_hooks ID_RE below runs no flip of its own). Each of the five flips replaces one of A's module
attributes at a time for the duration of the change, then puts it back; the gen_hooks ID_RE flip also rewrites
gen_hooks' ID_RE statement, the name re in its plain import and its RESERVED_NAME_PREFIXES statement in gen_hooks'
source text in memory (tools/gen_hooks.py is never written):
  - threshold: _plugin_release_model.PACKAGING_FIRST_VERSION equals build_plugin_release.PACKAGING_FIRST_VERSION,
    check_artifact_checksums.PACKAGING_FIRST_VERSION and gen_skill.PACK_ALIGN_FIRST_VERSION, and
    check_artifact_checksums.packaging_applies agrees with A's threshold on sample versions. A second row sets A's
    threshold in memory to each MALFORMED_THRESHOLDS sample that is not X.Y.Z (a development version, a leading
    zero, None, a list and a dict; no other value is tried) and requires this row and the plugin-set row to report
    each, naming the value (A's record reads refuse it with BuildError, which the plugin-set row reports), never to
    raise; this row compares the copies by ==, so an unhashable value is reported too;
  - names: A's site origin, path parts and archive names (site_origin, archive_name, latest_name,
    skill_archive_name, archive_rel, archive_url, SKILL_PLUGIN_NAME, SKILL_LATEST_NAME) give what the builder's
    copies give, the checksum gate's names (plugin_archive, skill_archive, the artifact root and recorded paths,
    required_artifacts) give the names A derives, and gen_skill.versioned_zip_basename gives A's skill archive name
    at and above the threshold;
  - grammar: A's archive, version, tree-version and plugin-name expressions equal the builder's (pattern and
    flags), the checksum gate's plain-version expression equals A's, version_tuple agrees across A, the builder
    and the checksum gate on sample inputs, and A's ARCHIVE_RE groups and parse_archive give the groups of the
    builder's ARCHIVE_RE on sample names (no builder function that uses those groups is called, so how the builder
    uses them is not compared; the checksum gate's archive parse is not compared here); A's bridge
    plugin name rules (RESERVED_NAME_PREFIXES and _HOOKS_PLUGIN_NAME_RE) equal gen_hooks' RESERVED_NAME_PREFIXES
    and ID_RE, read from tools/gen_hooks.py's syntax tree (gen_hooks is not imported), as the next row judges them.
    The samples hold no version with a component too long for int(): A's version_tuple gives None for one, and
    the builder's and the checksum gate's copies raise ValueError, a difference this row does not compare;
  - gen_hooks ID_RE: gen_hooks' ID_RE is bound once, to exactly re.compile(r"^[a-z][a-z0-9-]*$") (one pattern
    literal, no flags positional or keyword, no keyword, `re` bound once, by one plain `import re`, re alone or among
    other names), and its RESERVED_NAME_PREFIXES is bound once, to a literal; A's
    _HOOKS_PLUGIN_NAME_RE is exactly "[a-z][a-z0-9-]*" under re.ASCII alone; and the two, used with fullmatch as
    both modules use them, accept the same names over sample names and every code point of the Basic Multilingual
    Plane (alone, after a letter and before a newline). A gen_hooks pattern literal that does not compile is
    reported as a problem of this row, never an uncaught re.PatternError that stops the run. Its flip rewrites
    gen_hooks' ID_RE statement (a flag, a keyword, another callee, a non-literal pattern, a tightening, a pattern
    that does not compile, which must be reported as such, a second binding of each kind _bindings counts, a star
    import included), the name re in its plain import (rewritten to a non-plain import, the statement's other names
    kept) and its RESERVED_NAME_PREFIXES statement (a second binding, a non-literal value), and changes A's
    expression (a tightening the samples alone do not show, a flag added, re.ASCII dropped), and requires each to be
    reported; for the A-side tightening the samples alone do not show, it also requires the row itself to report a
    name outside the samples on which the two disagree (and the comparison past the samples to find one, so a row
    whose comparison does not run fails, though A's pattern pin still reports the change). The flip finds each
    statement it rewrites by the syntax tree, not by its exact text (the plain import by the rule the row reads it
    by), and runs again on gen_hooks with those statements in another layout (spacing, a comment, several lines, a
    line continuation), which must change each of them (each statement has two layouts, and the leg takes the first
    that changes it) and which the row must pass.
    A second row runs the row and the flip on gen_hooks with its plain import grouped with other names (re first,
    in the middle and last, whatever names the import already holds), each with the ID_RE statement on another line
    (moved there when gen_hooks has it on the import's line) and on the import's line after the whole statement and
    `;` (forms the row accepts; each position and layout read back from the form and each required), which the row
    must pass and the flip must still find and fail, and requires the row to report a grouped form that binds re
    twice, only with `as` or from another module. It also requires every module-level case list it and its flip
    read (GROUPED_ROW_CASE_LISTS, the forms each code point is tried in and the guards' own cases included) to hold
    its pinned cases (length and sha256: a list missing, mapped to None, cut or reordered is reported), and each of
    the fixture's guards to
    report a case dropped, relabelled or built in the other layout. A third row requires those
    fixtures (the grouped and same-line forms, the reformatting leg) to build a form the row accepts from gen_hooks
    in each layout the row accepts that they rewrite (re first, in the middle and last in a grouped import, each
    base built from gen_hooks' import as it stands and from it crowded, re between other names in the crowded start,
    read back and each required, each base's import holding its case's names in order, the bases built from the
    import as it stands run through the fixtures and each position required again from those run; its guards report
    a base dropped, relabelled, not built, left as the crowded start, or built with one name wrong, one name added
    or its names other than re reordered, a crowded start without re between other names and each base built
    from a crowded start that does not parse (by its case and start, never raised), and show that _unrun_bases
    reports a position no base it is given puts re in, not that the row calls it; the statements already in a
    reformatting layout, ID_RE on the import's line or sharing its own line).
    A form the syntax check does not read (gen_hooks matching with ID_RE.match instead of fullmatch, or
    binding a name through globals(), setattr or exec) is not judged. gen_hooks text that cannot be read as UTF-8
    or parsed (the parser's stack or the recursion limit exceeded included) is a harness error, exit 2, naming
    tools/gen_hooks.py, never a traceback; a value the row reads that is too deeply nested to show is reported as a
    problem, never raised;
  - plugin set: on a fixture tree, the plugin list A reads from the repository marketplace equals the builder's
    and check_artifact_checksums.plugin_names; on a fixture record, A's parse_releases and recorded_archives equal
    the builder's, and A's archives, as paths under DOWNLOADS_PARTS with their digests, equal the path-to-digest map
    check_artifact_checksums.earlier_plugin_archives gives; A's recorded_plugins for each fixture release equals the
    fixture marketplace's plugin names, sorted (none for the release below the threshold), and the names the builder's
    ARCHIVE_RE reads from the builder's recorded_archives for that release (the checksum gate is not compared on the
    plugin set of a release); the repository's own marketplace gives one plugin list through A and through the
    checksum gate.

Not judged here (later S rules, with B, C and D): verdicts across cuts, retained-archive bytes, symlinked shared
inputs in the three gates, and catalog sources.

  python3 tools/selftest_plugin_release_contract.py --self-test   from the repository root, Python 3.14 or newer
  (the file is not executable): exit 0 PASS, 1 FAIL, 2 harness error; the same with the execution gate's
  --execution-report ABS_PATH appended or alone (any other launch, bare included, is a usage error, exit 2)
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: selftest_plugin_release_contract.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import json
import os
import re
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _plugin_release_model as model  # noqa: E402
import build_plugin_release as builder  # noqa: E402
import check_artifact_checksums as checksums  # noqa: E402
import gen_skill  # noqa: E402

SUITE_ID = "plugin-release-contract-selftest"
ROOT = Path(__file__).resolve().parent.parent
EXECUTED = []

VERSIONS = ("0.0.0", "1.0.6", "1.1.0", "1.1.1", "1.1.2", "1.2.0", "2.0.0", "10.0.20")
PLUGINS = ("aiqt", "aiqt-hooks", "a", "x-9")
VERSION_SAMPLES = VERSIONS + ("1.1.1-dev", "01.1.1", "1.01.1", "1.1.01", "1.1.1\n", "1.1.1 ", "1.1", "", "v1.1.1",
                              None, 7)
ARCHIVE_SAMPLES = ("aiqt-plugin-1.1.1.zip", "aiqt-hooks-plugin-10.0.20.zip", "a-plugin-0.0.0.zip",
                   "aiqt-plugin-01.1.1.zip", "aiqt-plugin-1.1.1.zip\n", "aiqt-plugin-1.1.1-dev.zip",
                   "Aiqt-plugin-1.1.1.zip", "aiqt-plugin-latest.zip", "aiqt-1.1.1.zip", "aiqt-skill-1.1.1.zip",
                   "-plugin-1.1.1.zip", "")
PATH_PARTS = ("DOWNLOADS_PARTS", "CATALOG_PARTS", "SUMS_PARTS", "REDIRECTS_PARTS", "REPO_MARKETPLACE_PARTS",
              "CHANGELOG_PARTS", "VERSION_PARTS")
EXPRESSIONS = ("ARCHIVE_RE", "_PLAIN_VERSION_RE", "_TREE_VERSION_RE", "_PLUGIN_NAME_RE")
BRIDGE_NAME_SAMPLES = ("aiqt-hooks", "h9", "a", "x-", "9hooks", "0", "-x", "Aiqt", "a_b", "a b", "a\n", "", "éx",
                       "a١", "a--b", "z9-z", "h" * 300, "h" + "-" * 300, "a\U0001D41A", "Ka", "aſ")
# gen_hooks' ID_RE as this test holds it: exactly re.compile(<this one pattern literal>), with no other argument,
# no flags (positional or keyword) and no keyword, bound once at module level, with `re` bound once by `import re`.
# A's _HOOKS_PLUGIN_NAME_RE is the same expression without the anchors (both are used with fullmatch) under
# re.ASCII and no other flag.
GEN_HOOKS_ID_RE_PATTERN = r"^[a-z][a-z0-9-]*$"
A_HOOKS_NAME_PATTERN = r"[a-z][a-z0-9-]*"
A_HOOKS_NAME_FLAGS = re.compile(A_HOOKS_NAME_PATTERN, re.ASCII).flags
# The code points the name-rule comparison tries alone, after a letter and before a newline: the whole Basic
# Multilingual Plane, which holds every character that case folding maps onto an ASCII letter (U+0130, U+0131,
# U+017F, U+212A among them); characters above it are covered by the samples only.
NAME_RULE_CODE_POINTS = range(0x10000)
# The forms each NAME_RULE_CODE_POINTS code point is tried in, (before, after) around it: alone, after the letter a
# and before a newline (pinned with the grouped-import row's case lists, GROUPED_ROW_CASE_LISTS).
NAME_RULE_PROBES = (("", ""), ("a", ""), ("", "\n"))


def check(name):
    """Record one self-test leg as executed (after its assertions ran); a duplicate id is a harness error."""
    if name in EXECUTED:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name), file=sys.stderr)
        sys.exit(2)
    EXECUTED.append(name)


class _Patched:
    """Within the block, A's attribute `name` is `value` (the flip of a row); the original is put back on exit,
    whatever the block raised."""

    def __init__(self, name, value):
        self.name, self.value = name, value

    def __enter__(self):
        self.saved = getattr(model, self.name)
        setattr(model, self.name, self.value)
        return self

    def __exit__(self, *exc):
        setattr(model, self.name, self.saved)
        return False


def _first():
    return model.version_tuple(model.PACKAGING_FIRST_VERSION)


def threshold_problems(_root):
    """The threshold row's problems. The four copies are compared by ==, never hashed (a threshold set in memory to
    an unhashable value, a list or a dict, is reported, never an uncaught TypeError), and A's threshold that is not
    X.Y.Z is a problem naming it."""
    out = []
    values = {"_plugin_release_model.PACKAGING_FIRST_VERSION": model.PACKAGING_FIRST_VERSION,
              "build_plugin_release.PACKAGING_FIRST_VERSION": builder.PACKAGING_FIRST_VERSION,
              "check_artifact_checksums.PACKAGING_FIRST_VERSION": checksums.PACKAGING_FIRST_VERSION,
              "gen_skill.PACK_ALIGN_FIRST_VERSION": gen_skill.PACK_ALIGN_FIRST_VERSION}
    if any(v != model.PACKAGING_FIRST_VERSION for v in values.values()):
        out.append("the packaging threshold differs: " + ", ".join(
            "{} = {}".format(k, repr(v)[:60]) for k, v in sorted(values.items())))
    first = _first()
    if first is None:
        out.append(_unplain_threshold(model.PACKAGING_FIRST_VERSION))
    for v in VERSIONS:
        want = first is not None and model.version_tuple(v) >= first
        if checksums.packaging_applies(v) != want:
            out.append("check_artifact_checksums.packaging_applies({!r}) is {}, A's threshold gives {}".format(
                v, not want, want))
    return out


def _threshold_named(value):
    """The words that name a threshold value that is not X.Y.Z, as A's _packaging_first BuildError gives them and as
    the threshold row's problem gives them (a bare repr would match inside other text: "None" inside "NoneType")."""
    return "PACKAGING_FIRST_VERSION is {}, not X.Y.Z".format(repr(value)[:60])


def _unplain_threshold(value):
    """The threshold row's problem for A's threshold that is not X.Y.Z."""
    return "the packaging threshold _plugin_release_model." + _threshold_named(value)


# The values the malformed-threshold row sets A's threshold to: a development version, a leading zero, None, and
# two unhashable values (a list and a dict), which the threshold row must not put in a set. The row shows these
# samples only, not every value that is not X.Y.Z.
MALFORMED_THRESHOLDS = ("1.1.1-dev", "01.1.1", None, [1, 1, 1], {"v": "1.1.1"})


def malformed_threshold_failures(root, rows=None, samples=MALFORMED_THRESHOLDS):
    """The failures of the malformed-threshold row: with A's PACKAGING_FIRST_VERSION set in memory to each sample
    that is not X.Y.Z, the threshold row and the plugin-set row (on the fixture tree root; or rows, (label, fn)
    pairs) must each return problems, never raise, and one of each row's problems must name the value by the words
    _threshold_named gives (A's record reads refuse it with BuildError, which the plugin-set row reports)."""
    out = []
    rows = (("threshold", threshold_problems), ("plugin set", plugin_set_problems)) if rows is None else rows
    for bad in samples:
        with _Patched("PACKAGING_FIRST_VERSION", bad):
            for label, fn in rows:
                try:
                    problems = fn(root)
                except Exception as exc:  # noqa: BLE001  the row reports any exception as its failure
                    out.append("with A's threshold {}, the {} row raised {} ({})".format(
                        repr(bad)[:60], label, type(exc).__name__, str(exc)[:120]))
                    continue
                if not problems:
                    out.append("with A's threshold {}, the {} row passes".format(repr(bad)[:60], label))
                elif not any(_threshold_named(bad) in p for p in problems):
                    out.append("with A's threshold {}, the {} row does not name it: {}".format(
                        repr(bad)[:60], label, [p[:120] for p in problems]))
    return out


def malformed_threshold_guard_failures(root):
    """The failures of the malformed-threshold row's own guard: a stand-in plugin-set row whose only problem is the
    TypeError text a comparison with None gives (it holds "None" inside "NoneType" but does not name the value)
    must be reported by the row as not naming the threshold None."""
    def stand_in(_root):
        return ["the fixture record cannot be read: '<' not supported between instances of 'tuple' and 'NoneType'"]
    got = malformed_threshold_failures(root, rows=(("plugin set", stand_in),), samples=(None,))
    if not any("does not name it" in f for f in got):
        return ["malformed-threshold guard: a plugin-set row that reports only a NoneType TypeError text is "
                "taken as naming the threshold None"]
    return []


def _required_from_a(version, plugins):
    root = "/".join(model.DOWNLOADS_PARTS) + "/"
    return {root + model.skill_archive_name(version), root + "aiqt-instructions.md"} | {
        model.archive_rel(p, version) for p in plugins}


def name_problems(_root):
    out = []
    pairs = [("SITE_ORIGIN", model.SITE_ORIGIN, builder.SITE_ORIGIN),
             ("check_artifact_checksums.SITE_ORIGIN", model.SITE_ORIGIN, checksums.SITE_ORIGIN),
             ("site_origin()", model.site_origin(), builder.site_origin()),
             ("SKILL_PLUGIN_NAME", model.SKILL_PLUGIN_NAME, builder.SKILL_PLUGIN_NAME),
             ("SKILL_LATEST_NAME", model.SKILL_LATEST_NAME, builder.SKILL_LATEST_NAME),
             ("check_artifact_checksums.ARTIFACT_ROOT", "/".join(model.DOWNLOADS_PARTS) + "/",
              checksums.ARTIFACT_ROOT),
             ("check_artifact_checksums.CATALOG_PATH", "/".join(model.CATALOG_PARTS), checksums.CATALOG_PATH),
             ("check_artifact_checksums.SUMS_PATH", "/".join(model.SUMS_PARTS), checksums.SUMS_PATH),
             ("check_artifact_checksums.REDIRECTS_PATH", "/".join(model.REDIRECTS_PARTS), checksums.REDIRECTS_PATH)]
    pairs += [(name, getattr(model, name), getattr(builder, name)) for name in PATH_PARTS]
    for p in PLUGINS:
        pairs.append(("latest_name({!r})".format(p), model.latest_name(p), builder.latest_name(p)))
        for v in VERSIONS:
            for fn in ("archive_name", "archive_rel", "archive_url"):
                pairs.append(("{}({!r}, {!r})".format(fn, p, v), getattr(model, fn)(p, v), getattr(builder, fn)(p, v)))
            pairs.append(("check_artifact_checksums.plugin_archive({!r}, {!r})".format(p, v),
                          model.archive_name(p, v), checksums.plugin_archive(p, v)))
    first = _first()
    for v in VERSIONS:
        pairs.append(("skill_archive_name({!r})".format(v), model.skill_archive_name(v), builder.skill_archive_name(v)))
        pairs.append(("check_artifact_checksums.skill_archive({!r})".format(v), model.skill_archive_name(v),
                      checksums.skill_archive(v)))
        if first is not None and model.version_tuple(v) >= first:
            pairs.append(("gen_skill.versioned_zip_basename({!r})".format(v), model.skill_archive_name(v),
                          gen_skill.versioned_zip_basename(v)))
            pairs.append(("check_artifact_checksums.required_artifacts({!r})".format(v),
                          _required_from_a(v, PLUGINS), checksums.required_artifacts(v, PLUGINS)))
    for what, from_a, other in pairs:
        if from_a != other:
            out.append("{}: A gives {!r}, the copy gives {!r}".format(what, from_a, other))
    return out


class SourceError(Exception):
    """tools/gen_hooks.py (or a rewrite of its text) cannot be read or parsed, so no row can judge it: a harness
    error, which the command line reports as exit 2 (cannot evaluate), naming the input (_run), never a traceback."""


GEN_HOOKS_REL = "tools/gen_hooks.py"


def _gen_hooks_source(path=None):
    """The text of tools/gen_hooks.py (or of path); SourceError, naming the file, when it cannot be read as UTF-8."""
    path = ROOT / GEN_HOOKS_REL if path is None else path
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SourceError("cannot read {} as UTF-8 text: {}".format(GEN_HOOKS_REL if path == ROOT / GEN_HOOKS_REL
                                                                     else path, exc)) from None


def _parse_gen_hooks(source, what):
    """The syntax tree of source, gen_hooks' text as `what` names it; SourceError, naming it, when it does not parse
    (a syntax error, a NUL byte, an expression too deep for the parser's stack, MemoryError, or for the recursion
    limit, RecursionError): never an uncaught exception, and never a problem a row would read as reported."""
    import ast  # noqa: PLC0415  self-test only
    try:
        return ast.parse(source)
    except (SyntaxError, ValueError, MemoryError, RecursionError) as exc:
        raise SourceError("cannot parse {}: {}".format(what, exc)) from None


def _shown(node):
    """The source text of node (ast.unparse), cut to 120 characters, for a row's message; a node too deeply nested
    to unparse (RecursionError, MemoryError) is shown as such, so the row reports it as a problem instead of
    raising."""
    import ast  # noqa: PLC0415  self-test only
    try:
        return ast.unparse(node)[:120]
    except (RecursionError, MemoryError):
        return "an expression too deeply nested to show"


def _bindings(tree, names):
    """{name: count} of the nodes anywhere in tree, in any scope, that bind or unbind each of names: an assignment
    target (plain, annotated, augmented, walrus, for, with, a tuple or list element), a del target, a def (async
    included) or class, a function or lambda parameter, a type parameter (a TypeVar, `*name` or `**name`), an except
    name, a match capture (a name pattern, `*name` or `**name`), or an import of it (under its own name or as it). A
    star import (from ... import *), which may bind any name, counts as a binding of every one of names. A name bound
    another way (globals(), setattr, exec) is not counted."""
    import ast  # noqa: PLC0415  self-test only
    out = dict.fromkeys(names, 0)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            bound = (node.id,)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler, ast.MatchAs,
                               ast.MatchStar, ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)):
            bound = (node.name,)
        elif isinstance(node, ast.MatchMapping):
            bound = (node.rest,)
        elif isinstance(node, ast.arg):
            bound = (node.arg,)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            if any(a.name == "*" for a in node.names):
                bound = names
            else:
                bound = tuple(a.asname or a.name.split(".")[0] for a in node.names)
        else:
            continue
        for name in bound:
            if name in out:
                out[name] += 1
    return out


def _plain_import_re_names(tree):
    """[(statement, name)] for each name re with no `as` in a module-level `import` statement of tree: a plain
    `import re`, alone or among other names (`import os, re`), in any layout. The one rule both the row
    (_gen_hooks_assignments, which requires exactly one) and the flip's statement finder (_gen_hooks_statement_span)
    read the plain import by, so neither accepts an import form the other cannot find."""
    import ast  # noqa: PLC0415  self-test only
    return [(node, a) for node in tree.body if isinstance(node, ast.Import)
            for a in node.names if a.name == "re" and a.asname is None]


def _plain_import_re_statements(tree):
    """The module-level `import` statements of tree that hold a plain re (_plain_import_re_names), each once."""
    out = []
    for node, _name in _plain_import_re_names(tree):
        if not any(node is seen for seen in out):
            out.append(node)
    return out


def _gen_hooks_assignments(source=None):
    """{name: value} for gen_hooks' RESERVED_NAME_PREFIXES (a literal) and ID_RE (the pattern string), read from
    tools/gen_hooks.py's syntax tree (or from source); a name absent or of another shape is missing.
    RESERVED_NAME_PREFIXES is taken only when it is bound once (_bindings), at module level, to a literal;
    otherwise "RESERVED_NAME_PREFIXES problem" holds why. ID_RE is taken only when it is bound once, at module
    level, to exactly re.compile(<one string literal>) with no other argument and no keyword, and `re` is bound
    once, by a plain `import re` (re with no `as` in one module-level import statement, alone or among other names:
    _plain_import_re_statements); otherwise "ID_RE problem" holds why. A source that cannot be read or parsed is
    SourceError (_gen_hooks_source, _parse_gen_hooks)."""
    import ast  # noqa: PLC0415  self-test only
    out = {}
    if source is None:
        tree = _parse_gen_hooks(_gen_hooks_source(), GEN_HOOKS_REL)
    else:
        tree = _parse_gen_hooks(source, "the {} text the row was given (its own or a rewrite of it)".format(
            GEN_HOOKS_REL))
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)):
            continue
        name = node.targets[0].id
        if name == "RESERVED_NAME_PREFIXES":
            try:
                out[name] = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                out["RESERVED_NAME_PREFIXES problem"] = "it is {}, not a literal".format(_shown(node.value))
        elif name == "ID_RE":
            v = node.value
            if not (isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute) and v.func.attr == "compile"
                    and isinstance(v.func.value, ast.Name) and v.func.value.id == "re"):
                out["ID_RE problem"] = "it is {}, not a call of re.compile".format(_shown(v))
            elif len(v.args) != 1 or v.keywords:
                out["ID_RE problem"] = "it is {}, not re.compile with one pattern and no flags or keyword".format(
                    _shown(v))
            elif not (isinstance(v.args[0], ast.Constant) and isinstance(v.args[0].value, str)):
                out["ID_RE problem"] = "its pattern {} is not a string literal".format(_shown(v.args[0]))
            else:
                out[name] = v.args[0].value
    bound = _bindings(tree, ("ID_RE", "re", "RESERVED_NAME_PREFIXES"))
    if bound["RESERVED_NAME_PREFIXES"] != 1:
        out["RESERVED_NAME_PREFIXES problem"] = "RESERVED_NAME_PREFIXES is bound {} times, not once".format(
            bound["RESERVED_NAME_PREFIXES"])
    if "RESERVED_NAME_PREFIXES problem" in out:
        out.pop("RESERVED_NAME_PREFIXES", None)
    if bound["ID_RE"] != 1:
        out["ID_RE problem"] = "ID_RE is bound {} times, not once".format(bound["ID_RE"])
    plain_import = _plain_import_re_statements(tree)
    if bound["re"] != 1 or len(plain_import) != 1:
        out["ID_RE problem"] = "re is bound {} times and by {} plain `import re`, not once by one".format(
            bound["re"], len(plain_import))
    if "ID_RE problem" in out:
        out.pop("ID_RE", None)
    return out


_NAME_RULE_CACHE = {}


def _name_rule_disagreements(a, g):
    """The names on which a and g (each used with fullmatch) disagree: BRIDGE_NAME_SAMPLES, the empty name, and
    each code point of NAME_RULE_CODE_POINTS in each NAME_RULE_PROBES form (alone, after the letter a and before a
    newline). Cached by the two expressions' patterns and flags."""
    key = (a.pattern, a.flags, g.pattern, g.flags)
    if key not in _NAME_RULE_CACHE:
        fa, fg = a.fullmatch, g.fullmatch
        names = list(BRIDGE_NAME_SAMPLES) + [""]
        for cp in NAME_RULE_CODE_POINTS:
            c = chr(cp)
            names += [before + c + after for before, after in NAME_RULE_PROBES]
        _NAME_RULE_CACHE[key] = [n for n in names if (fa(n) is None) != (fg(n) is None)]
    return _NAME_RULE_CACHE[key]


def _gen_hooks_name_problems(source=None):
    """A's bridge plugin name rules against gen_hooks' (tools/gen_hooks.py, or source): RESERVED_NAME_PREFIXES
    equal, gen_hooks' bound once to a literal; gen_hooks' ID_RE exactly re.compile(GEN_HOOKS_ID_RE_PATTERN) with
    no flags or keyword (so a flag, a keyword, another callee, a non-literal pattern or a changed pattern fails),
    bound once, with `re` bound once by a plain `import re`; A's _HOOKS_PLUGIN_NAME_RE exactly
    A_HOOKS_NAME_PATTERN under re.ASCII alone; and the two, compiled as each module compiles it, accepting the same
    names over the samples and every code point of the Basic Multilingual Plane (_name_rule_disagreements). A
    gen_hooks pattern that does not compile (re.PatternError, OverflowError or RecursionError from re.compile) is
    reported as a problem, not raised."""
    out = []
    found = _gen_hooks_assignments(source)
    if "RESERVED_NAME_PREFIXES problem" in found:
        out.append("gen_hooks' RESERVED_NAME_PREFIXES: {}".format(found["RESERVED_NAME_PREFIXES problem"]))
    elif found.get("RESERVED_NAME_PREFIXES") != model.RESERVED_NAME_PREFIXES:
        out.append("RESERVED_NAME_PREFIXES: A has {!r}, gen_hooks {!r}".format(
            model.RESERVED_NAME_PREFIXES, found.get("RESERVED_NAME_PREFIXES")))
    a = model._HOOKS_PLUGIN_NAME_RE
    if (a.pattern, a.flags) != (A_HOOKS_NAME_PATTERN, A_HOOKS_NAME_FLAGS):
        out.append("A's _HOOKS_PLUGIN_NAME_RE is {!r} (flags {}), not {!r} (flags {}, re.ASCII only)".format(
            a.pattern, a.flags, A_HOOKS_NAME_PATTERN, A_HOOKS_NAME_FLAGS))
    if "ID_RE problem" in found:
        return out + ["gen_hooks' ID_RE: {}".format(found["ID_RE problem"])]
    if "ID_RE" not in found:
        return out + ["gen_hooks' ID_RE = re.compile(\"...\") was not found in tools/gen_hooks.py"]
    if found["ID_RE"] != GEN_HOOKS_ID_RE_PATTERN:
        out.append("gen_hooks' ID_RE pattern is {!r}, not {!r}".format(found["ID_RE"], GEN_HOOKS_ID_RE_PATTERN))
    try:
        g = re.compile(found["ID_RE"])
    except (re.PatternError, OverflowError, RecursionError) as exc:
        # A literal the syntax check accepts may still not compile (re.compile("[") raises PatternError, a repeat
        # count too large OverflowError, nesting too deep RecursionError): reported as a problem, so the row names
        # it and the run goes on to the other rows, never an uncaught exception.
        return out + ["gen_hooks' ID_RE pattern {!r} does not compile: {}".format(found["ID_RE"], exc)]
    differ = _name_rule_disagreements(a, g)
    for name in differ[:5]:
        took = a.fullmatch(name) is not None
        out.append("bridge plugin name {!r}: A's _HOOKS_PLUGIN_NAME_RE {}, gen_hooks' ID_RE {}".format(
            name, "accepts" if took else "refuses", "refuses" if took else "accepts"))
    if len(differ) > 5:
        out.append("and {} more name(s) on which they disagree".format(len(differ) - 5))
    return out


# The replacements of gen_hooks.py's ID_RE statement, ID_RE = re.compile(GEN_HOOKS_ID_RE_PATTERN), that the flip
# below makes (the statement is found by the syntax tree, _gen_hooks_statement_span, so any layout of it the syntax
# check reads the same is replaced): each a change of gen_hooks' ID_RE that A's rules do not share (a flag,
# positional or keyword; another callee; a non-literal pattern; a tightening that BRIDGE_NAME_SAMPLES alone does
# not show; a pattern literal that does not compile; a second binding of ID_RE or re).
# The replacements whose pattern does not compile (re.compile raises PatternError, OverflowError and RecursionError
# for them); each flip must also name the compile failure.
GEN_HOOKS_ID_RE_UNCOMPILABLE = ('ID_RE = re.compile("[")', 'ID_RE = re.compile("a{4294967296}")',
                                'ID_RE = re.compile("{}")'.format("(" * 3000 + ")" * 3000))
GEN_HOOKS_ID_RE_FLIPS = GEN_HOOKS_ID_RE_UNCOMPILABLE + (
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$", re.IGNORECASE)',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$", flags=re.I)',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$", re.ASCII)',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$", 0)',
    'ID_RE = re.compile(pattern=r"^[a-z][a-z0-9-]*$")',
    'ID_RE = regex.compile(r"^[a-z][a-z0-9-]*$")',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$".lower())',
    'ID_RE = re.compile(r"^[a-z][b-z0-9-]*$")',
    'ID_RE = re.compile(r"^[a-y][a-z0-9-]*$")',
    'ID_RE = re.compile(r"(?i)^[a-z][a-z0-9-]*$")',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nID_RE: object = re.compile(r"^[a-z]+$")',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nimport regex as re',
    # A second binding of ID_RE (or re) of each further kind _bindings counts, each a form the pattern pin and the
    # comparison do not see: a def (plain and async), a class, an except name, an import (from-import, a dotted
    # import, a star import), a del, a parameter, a type parameter (TypeVar, *name and **name), a match capture (a
    # name pattern, *name and **name), and an assignment target (augmented, walrus, for, with, a tuple element).
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\ndef ID_RE(name):\n    return name',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nasync def ID_RE(name):\n    return name',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nclass ID_RE:\n    pass',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\ntry:\n    pass\nexcept ValueError as ID_RE:\n    pass',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nfrom gen_rules import load_corpus as ID_RE',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nimport ID_RE.sub',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nfrom gen_rules import *',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\ndel ID_RE',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nfix = lambda ID_RE: ID_RE',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\ndef fix[ID_RE](name):\n    return name',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\ndef fix[*ID_RE](name):\n    return name',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\ndef fix[**ID_RE](name):\n    return name',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nmatch 0:\n    case ID_RE:\n        pass',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nmatch 0:\n    case [*ID_RE]:\n        pass',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nmatch 0:\n    case {**ID_RE}:\n        pass',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nID_RE += ""',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nif (ID_RE := None):\n    pass',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nfor ID_RE in ():\n    pass',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nwith open(__file__) as ID_RE:\n    pass',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\nID_RE, fix = None, None',
    'ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")\ndel re',
)
# Other gen_hooks.py statements the same flip rewrites (found by the syntax tree as ID_RE is), each with its
# rewrite: `re` bound once but by a non-plain import (the name re in its plain import rewritten, the statement's
# other names kept, so only the plain-import condition sees it), and RESERVED_NAME_PREFIXES bound a second time to a
# value that is not a literal (which would otherwise leave the first literal standing) or bound once to a
# non-literal. Each entry is (target, text, append) for _gen_hooks_statement_span's target: append True keeps what
# the target names and adds text after it, False replaces it with text.
GEN_HOOKS_OTHER_FLIPS = (
    ("import re", "regex as re", False),
    ("RESERVED_NAME_PREFIXES", "\nRESERVED_NAME_PREFIXES = tuple(RESERVED_NAME_PREFIXES[:3])", True),
    ("RESERVED_NAME_PREFIXES", "\nRESERVED_NAME_PREFIXES: tuple = ()", True),
    ("RESERVED_NAME_PREFIXES", 'RESERVED_NAME_PREFIXES = tuple(["claude-", "anthropic-", "anthropics-", "cc-plugin-"])',
     False),
)
# The targets the flip rewrites (_gen_hooks_statement_span); the reformatting leg must change the statement of each.
GEN_HOOKS_TARGETS = ("ID_RE", "import re", "RESERVED_NAME_PREFIXES")
# The reformatting leg: each target the flip rewrites, written in another layout the syntax check reads the same
# (spacing, a comment, several lines, a line continuation before the name re in its import); the row must pass
# gen_hooks so rewritten, and every flip must still fail on it, so neither depends on the exact text of a
# statement. Each target has two distinct layouts: the leg takes the first that changes the statement as it stands,
# so a gen_hooks already written in one of them (a layout the row accepts) gets the other, and the leg still has to
# change each statement. No layout ends in a comment, so a statement after it on the same line (after `;`) stays
# code.
GEN_HOOKS_REFORMATS = (
    ("ID_RE", ('ID_RE  =  re.compile(\n    r"^[a-z][a-z0-9-]*$"  # the bridge plugin name form\n)',
               'ID_RE=re.compile( r"^[a-z][a-z0-9-]*$" )')),
    ("import re", ("\\\n    re", "\\\n        re")),
    ("RESERVED_NAME_PREFIXES",
     ('RESERVED_NAME_PREFIXES = (\n    "claude-",\n    "anthropic-",\n    "anthropics-",\n    "cc-plugin-",\n)',
      'RESERVED_NAME_PREFIXES=("claude-","anthropic-","anthropics-","cc-plugin-")')),
)
# The grouped-import row's cases: (position, text), each `import <text>` replacing gen_hooks' whole plain import of
# re (its other names dropped: the fixture is only read, never run), so re sits first, in the middle (after a line
# continuation) or last whatever names that import already holds. Each is a form the row accepts (re bound once, by
# one plain import), so the row must pass it and the flip, both legs, must still fail every change on it; the same
# holds with the ID_RE statement on another line than that import and on that import's line, after the whole
# statement and `; ` (GEN_HOOKS_GROUPED_LAYOUTS).
GEN_HOOKS_GROUPED_IMPORTS = (("first", "re, textwrap"), ("middle", "textwrap, \\\n    re, shlex"),
                             ("last", "textwrap, re"))
# Where each grouped-import case puts the ID_RE statement: on another line than the import (a line ending between
# the two statements; the fixture moves it there when gen_hooks already has it on the import's line), and on the
# import's line after the whole import statement and `; ` (_grouped_form). Each GEN_HOOKS_GROUPED_IMPORTS case is
# built in each layout (_grouped_cases).
GEN_HOOKS_GROUPED_LAYOUTS = ("another line", "the import's line")
# Where the grouped-import fixture must put the name re, each in each GEN_HOOKS_GROUPED_LAYOUTS layout (both read
# back from each form, _re_position and _id_re_layout): a case dropped, or one that puts re or the ID_RE statement
# elsewhere than it names, is a failure of the fixture.
GEN_HOOKS_GROUPED_POSITIONS = ("first", "middle", "last")
# The fixture-layout row: gen_hooks' whole plain import of re rewritten (`import <text>`, its other names dropped) into
# a grouped form the row accepts, with re first, in the middle and last, each position read back from the base
# (_re_position), its import required to hold the case's names in order (_import_names, so a base left as its start
# is reported even where the start already puts re in the case's position) and each GEN_HOOKS_GROUPED_POSITIONS
# position required (_fixture_bases); the fixtures (the grouped forms, the same-line form, the reformatting leg) must
# build a form the row accepts from each of them (each base built from gen_hooks' import as it stands, each position
# required again from the bases run, _unrun_bases), as from gen_hooks already in each reformatting layout.
GEN_HOOKS_FIXTURE_IMPORT_BASES = (("first", "re, textwrap"), ("middle", "textwrap, re, shlex"),
                                  ("last", "textwrap, re"))
# Grouped forms that bind re other than once by one plain import (twice in one statement, only with `as`, only from
# another module): the row must report each.
GEN_HOOKS_GROUPED_REFUSED = ("re, re", "textwrap, re as re", "textwrap, regex as re")
# A's side of the same flip: an _HOOKS_PLUGIN_NAME_RE tightened past the samples, or with a flag added.
A_HOOKS_NAME_FLIPS = (
    ("_HOOKS_PLUGIN_NAME_RE", re.compile(r"[a-z][b-z0-9-]*", re.ASCII)),
    ("_HOOKS_PLUGIN_NAME_RE", re.compile(r"[a-z][a-z0-9-]*", re.ASCII | re.IGNORECASE)),
    ("_HOOKS_PLUGIN_NAME_RE", re.compile(r"[a-z][a-z0-9-]*")),
)
# The grouped-import fixture's guards (_grouped_guard_failures): the forms built wrong that it must report, and the
# cuts of each pinned case list that the case-list pin must report.
GROUPED_GUARD_BUILDS = ("each case's position relabelled", "each form built in the other layout")
GROUPED_GUARD_CUTS = ("missing its first case", "missing its last case", "with its cases in reverse order",
                      "mapped to None")
# Every module-level case list the grouped-import row and its flip leg read, each pinned by its length and the
# sha256 of its repr (_case_list_failures): a case dropped from any of them, or changed, or a list missing or mapped
# to None, fails the grouped-import row, so none of these lists can lose a case without the row failing. A deliberate
# change of a list updates its pin in the same edit. The grouped-import fixture's guards run the cases
# GROUPED_GUARD_BUILDS and GROUPED_GUARD_CUTS name, pinned here too. Tuples written inside a function (the names and
# node kinds _bindings counts) are code, not case lists, and are not pinned here.
GROUPED_ROW_CASE_LISTS = (
    ("GEN_HOOKS_GROUPED_IMPORTS", 3, "e26dd7be169a71077bb75493a911f22f40adf0fdb2801d56533078bce1ca9fa9"),
    ("GEN_HOOKS_GROUPED_LAYOUTS", 2, "3039c91b2da1f2d08840d6b1b1d70e8c1727c72459561b719f40de185431243f"),
    ("GEN_HOOKS_GROUPED_POSITIONS", 3, "adf32ec717d72aa4be255711fd457ac7dad4bd37a0a1a1644da7193f33000eed"),
    ("GEN_HOOKS_GROUPED_REFUSED", 3, "218b6789ed8551f9780dbdb0a9405b8cc9ac8caf4cefe56e5586270a8db1a333"),
    ("GEN_HOOKS_ID_RE_UNCOMPILABLE", 3, "8efe390abe9c10462e0beb30477be23f3f52768f1226e864369a9b79a510c71b"),
    ("GEN_HOOKS_ID_RE_FLIPS", 36, "5e902bb5a15da4edebf730e601dbdb6f378bacbb58427acaecafa965cb22b816"),
    ("GEN_HOOKS_OTHER_FLIPS", 4, "2056c70fcea4c433a2cd7a202bb5dd103a8f776903ffa2d605a7e480dfafb2d4"),
    ("GEN_HOOKS_TARGETS", 3, "5507c7ce51f811924db85cb256bbed8b28aa8c9b4470ae31b448859df849e023"),
    ("GEN_HOOKS_REFORMATS", 3, "0e159246dcc477fb448afdd22018a24ca6a3641622d26a33b5b6d9b7d7770521"),
    ("A_HOOKS_NAME_FLIPS", 3, "a6d2519d691319ab17365291a90e6760e90cd5a0a0efe7fd8eefe212b6b54d18"),
    ("BRIDGE_NAME_SAMPLES", 21, "4a64751f37bee4233cc3599a84b72cc5adc17824ff86ca690f8284ede680cb8f"),
    ("NAME_RULE_CODE_POINTS", 65536, "9b42f141a205ddbd6817268706acaba46d401bb7a3a33a7f55d4e581955461be"),
    ("NAME_RULE_PROBES", 3, "89f14d555a051b5107078b208f2074d244426a51acb3f571dd6949fefdedafdd"),
    ("GROUPED_GUARD_BUILDS", 2, "8739c6e9667cf2c09f5b4e1693b28aad9aee07f0d69b05e414fd097321e9838f"),
    ("GROUPED_GUARD_CUTS", 4, "f2e5e9e68a5e92faf5b2a4267df51215ec1b3063afd483ef37ec5923b66a25ec"),
)


def _gen_hooks_statement_span(source, target, whole=False):
    """(start, end) character offsets in source of what the gen_hooks flip rewrites for target, found by the syntax
    tree, so any layout the syntax check reads the same (spacing, a comment, a statement over several lines, another
    statement on the same line) is found too: for "ID_RE" or "RESERVED_NAME_PREFIXES", the one module-level
    assignment whose one target is that name; for "import re", the name re itself in the one plain import of it,
    found by the rule the row reads it by (_plain_import_re_names: re with no `as`, alone or among other names), so a
    rewrite keeps the statement's other names. whole: the span of the whole statement (for "import re", the import
    statement that holds the name). None when source holds no such statement or more than one (for "import re", no
    plain import of re or more than one, in one statement or several), or when the offsets do not give back the
    node's own source text."""
    import ast  # noqa: PLC0415  self-test only
    tree = _parse_gen_hooks(source, "the {} text the flip rewrites".format(GEN_HOOKS_REL))
    if target == "import re":
        found = [statement if whole else name for statement, name in _plain_import_re_names(tree)]
    else:
        found = [node for node in tree.body
                 if isinstance(node, ast.Assign) and len(node.targets) == 1
                 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == target]
    if len(found) != 1:
        return None
    node = found[0]
    # The syntax tree's lines end at \n, \r\n or \r, and its column offsets count UTF-8 bytes.
    lines = re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+\Z", source)

    def offset(lineno, col):
        return sum(len(line) for line in lines[:lineno - 1]) + len(
            lines[lineno - 1].encode("utf-8")[:col].decode("utf-8"))
    start, end = offset(node.lineno, node.col_offset), offset(node.end_lineno, node.end_col_offset)
    if source[start:end] != ast.get_source_segment(source, node):
        return None
    return start, end


_SPAN_CACHE = {}


def _cached_span(source, target, whole=False):
    """_gen_hooks_statement_span(source, target, whole), cached by source, target and whole (whole changes the span
    only for "import re", so the other targets share one entry). A source that does not parse is SourceError each
    time (never cached)."""
    key = (source, target, bool(whole) and target == "import re")
    if key not in _SPAN_CACHE:
        _SPAN_CACHE[key] = _gen_hooks_statement_span(source, target, whole)
    return _SPAN_CACHE[key]


def _statement_text(source, target):
    """The source text of the whole statement _gen_hooks_statement_span finds for target (for "import re", the
    import statement that holds the name), or None when it finds none (_cached_span)."""
    span = _cached_span(source, target, whole=True)
    return None if span is None else source[span[0]:span[1]]


def _flipped_source(source, target, text, append=False, whole=False):
    """source with what _gen_hooks_statement_span finds for target (one statement, or for "import re" the name re in
    its one plain import; whole: for "import re" the whole import statement that holds it) replaced by text (append:
    kept, with text added after it), or None when it finds none. The span is cached (_cached_span)."""
    span = _cached_span(source, target, whole)
    if span is None:
        return None
    start, end = span
    return source[:start] + (source[start:end] + text if append else text) + source[end:]


def _reformatted_gen_hooks(source):
    """source with each GEN_HOOKS_REFORMATS statement rewritten (_flipped_source) in the first of its layouts that
    changes the statement as it stands (_statement_text), or in its last layout when none does (the leg's check then
    reports it unchanged), or None when one of them is not found. A rewrite that does not parse is SourceError."""
    for target, layouts in GEN_HOOKS_REFORMATS:
        before, rewritten = _statement_text(source, target), source
        for text in layouts:
            rewritten = _flipped_source(source, target, text)
            if rewritten is None:
                return None
            if _statement_text(rewritten, target) != before:
                break
        source = rewritten
    return source


def _gen_hooks_flip_failures(source, label):
    """The gen_hooks-side failures of the flip on source (label names it in each message): each
    GEN_HOOKS_ID_RE_FLIPS replacement of its ID_RE statement and each GEN_HOOKS_OTHER_FLIPS rewrite must make
    _gen_hooks_name_problems report a problem, and each uncompilable pattern must be reported as such. A statement
    the flip cannot find is a failure of its own, never a source left unflipped."""
    out = []
    flips = ([("ID_RE", replacement, False) for replacement in GEN_HOOKS_ID_RE_FLIPS]
             + list(GEN_HOOKS_OTHER_FLIPS))
    for target, text, append in flips:
        flipped = _flipped_source(source, target, text, append)
        if flipped is None:
            out.append("flip gen_hooks ID_RE ({}): no one module-level {} to rewrite for {!r}".format(
                label, "plain import of re (alone or among other names)" if target == "import re"
                else target + " statement", text.strip()[:60]))
            continue
        named = _gen_hooks_name_problems(flipped)
        if not named:
            out.append("flip gen_hooks ID_RE ({}): with gen_hooks' {} {} {!r} the row still passes".format(
                label, "name re in its plain import" if target == "import re" else target + " statement",
                "followed by" if append else "written", text.strip()))
        # Each uncompilable pattern is reported by its compile failure, not only by the pattern pin (which reports
        # any changed pattern, so it alone would not show that the comparison step survives such a pattern).
        elif text in GEN_HOOKS_ID_RE_UNCOMPILABLE and not any("does not compile" in p for p in named):
            out.append("flip gen_hooks ID_RE ({}): with gen_hooks' ID_RE written {!r} the row does not report that "
                       "the pattern does not compile ({})".format(label, text[:60], [p[:120] for p in named]))
    return out


def _reformat_leg(source):
    """(reformatted, failures) for the reformatting leg on source (which parses): reformatted is source with each
    statement the flip rewrites in another layout (_reformatted_gen_hooks), or None when it cannot be built; failures
    holds why it cannot (a statement not found, a rewrite that does not parse: this leg's own failure, never a harness
    error), each GEN_HOOKS_TARGETS statement the leg left as it stands, and any problem the row reports on it."""
    out = []
    try:
        reformatted = _reformatted_gen_hooks(source)
        unchanged = None if reformatted is None else [
            t for t in GEN_HOOKS_TARGETS if _statement_text(source, t) == _statement_text(reformatted, t)]
    except SourceError as exc:
        # The source itself parsed, so a rewrite that does not is this leg's own failure.
        reformatted = None
        out.append("flip gen_hooks ID_RE: the reformatting leg gave text that does not parse ({})".format(
            str(exc)[:160]))
    else:
        if reformatted is None:
            out.append("flip gen_hooks ID_RE: tools/gen_hooks.py does not hold one module-level statement for each "
                       "of {}, so the reformatting leg cannot run".format([t for t, _text in GEN_HOOKS_REFORMATS]))
        elif unchanged:
            out.append("flip gen_hooks ID_RE: the reformatting leg left the statement of {} as it stands, so it "
                       "shows no other layout of it".format(unchanged))
    if reformatted is not None:
        problems = _gen_hooks_name_problems(reformatted)
        if problems:
            out.append("flip gen_hooks ID_RE: gen_hooks reformatted (the same statements in another layout) is "
                       "reported: {}".format([p[:120] for p in problems]))
    return reformatted, out


def gen_hooks_id_re_flip_failures(source=None):
    """The failures of the gen_hooks ID_RE flip on tools/gen_hooks.py (or source): the gen_hooks-side flips
    (_gen_hooks_flip_failures), on the source as it stands and again on it reformatted (_reformatted_gen_hooks:
    each statement the flip rewrites in another layout the syntax check reads the same, which the row must pass and
    the flips must still fail; the statement of each GEN_HOOKS_TARGETS target must differ from its text as it
    stands, so a leg that rewrites nothing is a failure, and a rewrite that does not parse is a failure, never a
    harness error); each A_HOOKS_NAME_FLIPS change of A must make _gen_hooks_name_problems report a
    problem; at least one A-side flip must agree with gen_hooks' ID_RE on BRIDGE_NAME_SAMPLES alone, and for at
    least one such flip (the tightening) the comparison past the samples (_name_rule_disagreements) must itself
    find a name outside the samples on which the two disagree, and the row run with that flip must report such a
    name itself (A's pattern pin reports every A-side flip too, so a reported problem alone would not show the
    comparison, and a separate call of the comparison would not show that the row runs it); and the source must
    give no problem once the flips are undone."""
    source = _gen_hooks_source() if source is None else source
    out = _gen_hooks_flip_failures(source, "as it stands")
    reformatted, failures = _reformat_leg(source)
    out += failures
    if reformatted is not None:
        out += _gen_hooks_flip_failures(reformatted, "reformatted")
    reported = []
    for name, value in A_HOOKS_NAME_FLIPS:
        with _Patched(name, value):
            problems = _gen_hooks_name_problems(source)
        reported.append(problems)
        if not problems:
            out.append("flip gen_hooks ID_RE: with A's {} {!r} (flags {}) the row still passes".format(
                name, value.pattern, value.flags))
    g = re.compile(GEN_HOOKS_ID_RE_PATTERN)
    past_samples = [(value, problems) for (_name, value), problems in zip(A_HOOKS_NAME_FLIPS, reported)
                    if not any((value.fullmatch(n) is None) != (g.fullmatch(n) is None) for n in BRIDGE_NAME_SAMPLES)]
    shown = ", ".join("{!r} (flags {})".format(v.pattern, v.flags) for v, _problems in past_samples)
    if not past_samples:
        out.append("flip gen_hooks ID_RE: every A-side flip already differs on BRIDGE_NAME_SAMPLES, so none shows "
                   "the comparison past the samples")
    # A's pattern pin reports every A-side flip on its own, so a reported problem does not show the comparison past
    # the samples; the tightening must give that comparison a name outside the samples, and the row run with it must
    # report such a name itself (a separate call of _name_rule_disagreements does not show that the row runs it).
    # (Dropping re.ASCII alone changes no name [a-z] accepts, so only the pin reports that flip.)
    elif not any(n not in BRIDGE_NAME_SAMPLES for v, _problems in past_samples for n in _name_rule_disagreements(v, g)):
        out.append("flip gen_hooks ID_RE: for no A-side flip that agrees with gen_hooks' ID_RE on BRIDGE_NAME_SAMPLES "
                   "({}) does the comparison past the samples (_name_rule_disagreements) find a name on which they "
                   "disagree".format(shown))
    elif not any(p.startswith("bridge plugin name {!r}: ".format(n)) for v, problems in past_samples
                 for n in _name_rule_disagreements(v, g) if n not in BRIDGE_NAME_SAMPLES for p in problems):
        out.append("flip gen_hooks ID_RE: for no A-side flip that agrees with gen_hooks' ID_RE on BRIDGE_NAME_SAMPLES "
                   "({}) does the row itself report a name outside the samples on which they disagree (it reports "
                   "{}), so the row's comparison past the samples is not shown to run".format(
                       shown, [p[:80] for _v, problems in past_samples for p in problems][:4]))
    if _gen_hooks_name_problems(source):
        out.append("flip gen_hooks ID_RE: the row reports a problem after the flips (an attribute of A was not "
                   "put back)")
    return out


def _id_re_on_import_line(source):
    """source with its ID_RE statement moved onto the line of its plain import of re, after the whole import
    statement (whatever names follow re in it) and `; `, its own place left as `pass` (so a statement sharing its
    line, before or after it, stays code), or None when source holds no one ID_RE statement or no one plain import
    of re (_gen_hooks_statement_span)."""
    id_text = _statement_text(source, "ID_RE")
    moved = None if id_text is None else _flipped_source(source, "ID_RE", "pass")
    return None if moved is None else _flipped_source(moved, "import re", "; " + id_text, append=True, whole=True)


def _re_position(statement):
    """Where the name re sits in the plain import of it (_plain_import_re_names) that statement (the text of one
    import statement, as _gen_hooks_statement_span finds it) holds, read from its syntax tree: "alone", "first",
    "middle" or "last"; None when it holds no plain import of re or more than one. Text that does not parse is
    SourceError."""
    found = _plain_import_re_names(_parse_gen_hooks(statement, "the {} import statement the grouped-import fixture "
                                                               "built".format(GEN_HOOKS_REL)))
    if len(found) != 1:
        return None
    node, name = found[0]
    i = next(k for k, alias in enumerate(node.names) if alias is name)
    if len(node.names) == 1:
        return "alone"
    return "first" if i == 0 else "last" if i == len(node.names) - 1 else "middle"


def _id_re_layout(source, imp, idr):
    """Where the ID_RE statement (span idr in source) sits against the plain import of re (span imp, the whole
    statement): "the import's line" when it follows the whole import statement after exactly `; `, "another line"
    when a line ending lies between the two statements, else "elsewhere on the import's line"."""
    if idr[0] >= imp[1] and source[imp[1]:idr[0]] == "; ":
        return "the import's line"
    first, second = sorted((imp, idr))
    return "another line" if re.search(r"[\r\n]", source[first[1]:second[0]]) else "elsewhere on the import's line"


def _id_re_on_another_line(source):
    """source with its ID_RE statement on another line than its plain import of re: as it stands when a line ending
    already lies between them (_id_re_layout), else moved to a line of its own right after the whole import
    statement, its own place left as `pass` (so a statement sharing its line stays code); None when source holds no
    one ID_RE statement or no one plain import of re (_gen_hooks_statement_span)."""
    imp, idr = _cached_span(source, "import re", whole=True), _cached_span(source, "ID_RE")
    if imp is None or idr is None:
        return None
    if _id_re_layout(source, imp, idr) == "another line":
        return source
    moved = _flipped_source(source, "ID_RE", "pass")
    return None if moved is None else _flipped_source(moved, "import re", "\n" + source[idr[0]:idr[1]], append=True,
                                                      whole=True)


def _grouped_form(source, text, layout):
    """source with `import <text>` in place of its whole plain import of re and the ID_RE statement in layout (a
    GEN_HOOKS_GROUPED_LAYOUTS layout: _id_re_on_another_line or _id_re_on_import_line), or None when either statement
    is not found."""
    built = _flipped_source(source, "import re", "import " + text, whole=True)
    if built is None:
        return None
    return _id_re_on_import_line(built) if layout == "the import's line" else _id_re_on_another_line(built)


def _grouped_cases():
    """The grouped-import fixture's cases, (position, text, layout): each GEN_HOOKS_GROUPED_IMPORTS case in each
    GEN_HOOKS_GROUPED_LAYOUTS layout."""
    return [(position, text, layout) for position, text in GEN_HOOKS_GROUPED_IMPORTS
            for layout in GEN_HOOKS_GROUPED_LAYOUTS]


def _missing_case(position, layout):
    """The fixture's failure for a position and layout that no grouped form covers (a case dropped)."""
    return "grouped import: no form puts re {} with the ID_RE statement on {} (a case is missing)".format(
        position, layout)


def _grouped_forms(source, cases=None, build=None):
    """(forms, failures) for the grouped-import fixture on source (which parses): forms holds (shown, text) for each
    case (_grouped_cases, or cases), built by _grouped_form (or build): `import <text>` in place of the whole plain
    import of re, with the ID_RE statement in the case's layout; failures holds each form that cannot be built (no
    one plain import of re or ID_RE statement, a rewrite that does not parse: the fixture's own failure, never a
    harness error), each form whose ID_RE statement is not in its case's layout (_id_re_layout), each form whose re
    is not where its case names (_re_position), and each GEN_HOOKS_GROUPED_POSITIONS position in each
    GEN_HOOKS_GROUPED_LAYOUTS layout that no form covers (a case dropped, _missing_case)."""
    cases, build = (_grouped_cases() if cases is None else cases), (_grouped_form if build is None else build)
    forms, out, covered = [], [], set()
    for position, text, layout in cases:
        label = "import {}{}".format(text, "; ID_RE = ..." if layout == "the import's line" else
                                     " (ID_RE on {})".format(layout))
        try:
            built = build(source, text, layout)
            imp = None if built is None else _cached_span(built, "import re", whole=True)
            idr = None if built is None else _cached_span(built, "ID_RE")
            found = None if imp is None else _re_position(built[imp[0]:imp[1]])
        except SourceError as exc:
            out.append("grouped import {!r}: the fixture gave text that does not parse ({})".format(
                label, str(exc)[:160]))
            continue
        if imp is None or idr is None:
            out.append("grouped import: tools/gen_hooks.py holds no one plain import of re and one ID_RE "
                       "statement to build {!r}".format(label))
        elif _id_re_layout(built, imp, idr) != layout:
            out.append("grouped import {!r}: the fixture puts the ID_RE statement on {}, not {}".format(
                label, _id_re_layout(built, imp, idr), layout))
        elif found != position:
            out.append("grouped import {!r}: the fixture puts re {}, not {}".format(label, found, position))
        else:
            covered.add((position, layout))
            forms.append(((built[imp[0]:imp[1]] + ("; " + built[idr[0]:idr[1]] if layout == "the import's line"
                                                   else " (ID_RE on {})".format(layout)))[:80], built))
    out += [_missing_case(position, layout) for position in GEN_HOOKS_GROUPED_POSITIONS
            for layout in GEN_HOOKS_GROUPED_LAYOUTS if (position, layout) not in covered]
    return forms, out


def _case_lists():
    """{name: value} of every module-level case list the grouped-import row and its flip leg read, as they stand when
    called; the names must be GROUPED_ROW_CASE_LISTS' (_case_list_failures)."""
    return {"GEN_HOOKS_GROUPED_IMPORTS": GEN_HOOKS_GROUPED_IMPORTS,
            "GEN_HOOKS_GROUPED_LAYOUTS": GEN_HOOKS_GROUPED_LAYOUTS,
            "GEN_HOOKS_GROUPED_POSITIONS": GEN_HOOKS_GROUPED_POSITIONS,
            "GEN_HOOKS_GROUPED_REFUSED": GEN_HOOKS_GROUPED_REFUSED,
            "GEN_HOOKS_ID_RE_UNCOMPILABLE": GEN_HOOKS_ID_RE_UNCOMPILABLE,
            "GEN_HOOKS_ID_RE_FLIPS": GEN_HOOKS_ID_RE_FLIPS,
            "GEN_HOOKS_OTHER_FLIPS": GEN_HOOKS_OTHER_FLIPS, "GEN_HOOKS_TARGETS": GEN_HOOKS_TARGETS,
            "GEN_HOOKS_REFORMATS": GEN_HOOKS_REFORMATS, "A_HOOKS_NAME_FLIPS": A_HOOKS_NAME_FLIPS,
            "BRIDGE_NAME_SAMPLES": BRIDGE_NAME_SAMPLES, "NAME_RULE_CODE_POINTS": NAME_RULE_CODE_POINTS,
            "NAME_RULE_PROBES": NAME_RULE_PROBES, "GROUPED_GUARD_BUILDS": GROUPED_GUARD_BUILDS,
            "GROUPED_GUARD_CUTS": GROUPED_GUARD_CUTS}


def _case_list_failures(lists=None):
    """The failures of the case-list pins: the lists _case_lists gives (or lists, {name: value}) must be exactly
    those GROUPED_ROW_CASE_LISTS pins, each once, and each must have its pinned length and the sha256 of its repr,
    so a case dropped or changed fails, and so does a list dropped from either side or mapped to a value that is
    not a list of cases (None included)."""
    import hashlib  # noqa: PLC0415  self-test only
    out = []
    lists = _case_lists() if lists is None else lists
    pinned = [name for name, _count, _digest in GROUPED_ROW_CASE_LISTS]
    if sorted(pinned) != sorted(lists):
        out.append("grouped import: the case lists pinned ({}) are not the case lists the row reads ({})".format(
            ", ".join(pinned), ", ".join(lists)))
    for name, count, digest in GROUPED_ROW_CASE_LISTS:
        if name not in lists:
            continue  # reported above: the lists pinned are not the lists the row reads
        value = lists[name]
        try:
            got = (len(value), hashlib.sha256(repr(value).encode("utf-8")).hexdigest())
        except TypeError:
            out.append("grouped import: the case list {} is {}, not a list of cases".format(name, repr(value)[:60]))
            continue
        if got != (count, digest):
            out.append("grouped import: the case list {} has {} case(s), sha256 {}, not the {} pinned, sha256 {} (a "
                       "case dropped or changed)".format(name, got[0], got[1][:16], count, digest[:16]))
    return out


def _grouped_guard_failures(source):
    """The failures of the grouped-import fixture's own guards, each run with a case it must report (so the row
    cannot pass without the code it names): with each _grouped_cases case dropped in turn, _grouped_forms must report
    the position and layout no form covers (_missing_case); with each case's position relabelled (each text given
    the next GEN_HOOKS_GROUPED_IMPORTS case's position), it must report every form whose re is not where its case
    names; with each form built in the other GEN_HOOKS_GROUPED_LAYOUTS layout, it must report every form whose ID_RE
    statement is not in its case's layout; and with each GROUPED_ROW_CASE_LISTS list missing its first case, again
    its last, again with its cases in reverse order (its length kept, so only the sha256 shows it), again mapped to
    None, and again missing from the lists the row reads (_case_lists), _case_list_failures must report it."""
    out = []
    cases = _grouped_cases()
    for k, (position, text, layout) in enumerate(cases):
        if _missing_case(position, layout) not in _grouped_forms(source, cases[:k] + cases[k + 1:])[1]:
            out.append("grouped-import guard: with the case {!r} (re {}, ID_RE on {}) dropped, the fixture does not "
                       "report it".format(text, position, layout))
    imports = GEN_HOOKS_GROUPED_IMPORTS
    shifted = {text: imports[(k + 1) % len(imports)][0] for k, (_position, text) in enumerate(imports)}
    other = {"another line": "the import's line", "the import's line": "another line"}
    # Each GROUPED_GUARD_BUILDS guard (pinned), by name; a name with no entry here raises KeyError, never a skip.
    builds = {"each case's position relabelled": ([(shifted[t], t, lay) for _p, t, lay in cases], None,
                                                  "the fixture puts re "),
              "each form built in the other layout": (cases, lambda s, t, lay: _grouped_form(s, t, other.get(lay, lay)),
                                                      "the fixture puts the ID_RE statement ")}
    for what in GROUPED_GUARD_BUILDS:
        guard_cases, build, marker = builds[what]
        reported = [f for f in _grouped_forms(source, guard_cases, build)[1] if marker in f]
        if len(reported) != len(cases):
            out.append("grouped-import guard: with {}, the fixture reports {} of the {} forms whose {} is not where "
                       "its case names".format(what, len(reported), len(cases),
                                               "re" if "re " in marker[-3:] else "ID_RE statement"))
    lists = _case_lists()
    for name, _count, _digest in GROUPED_ROW_CASE_LISTS:
        value = lists.get(name)
        if value is None:
            continue  # _case_list_failures reports a list missing or mapped to None (no cases to cut)
        # Each GROUPED_GUARD_CUTS cut (pinned), by name; a name with no entry here raises KeyError, never a skip.
        cuts = {"missing its first case": value[1:], "missing its last case": value[:-1],
                "with its cases in reverse order": value[::-1], "mapped to None": None}
        for what in GROUPED_GUARD_CUTS:
            if not _case_list_failures(dict(lists, **{name: cuts[what]})):
                out.append("grouped-import guard: with the case list {} {}, the case-list pin does not report "
                           "it".format(name, what))
        if not _case_list_failures({k: v for k, v in lists.items() if k != name}):
            out.append("grouped-import guard: with the case list {} missing from the lists the row reads, the "
                       "case-list pin does not report it".format(name))
    return out


def _refused_failures(source):
    """The failures of the refused grouped forms on source: each GEN_HOOKS_GROUPED_REFUSED text in place of the name
    re in its plain import (re bound other than once by one plain import) must be reported by the row."""
    out = []
    for text in GEN_HOOKS_GROUPED_REFUSED:
        refused = _flipped_source(source, "import re", text)
        if refused is None:
            out.append("grouped import: tools/gen_hooks.py holds no one plain import of re to rewrite as {!r}".format(
                "import " + text))
        elif not _gen_hooks_name_problems(refused):
            out.append("grouped import {!r}: the row passes it, though re is not bound once by one plain "
                       "import".format("import " + text))
    return out


def grouped_import_failures(source=None):
    """The failures of the grouped-import row on tools/gen_hooks.py (or source): with its plain `import re` grouped
    with other names (each GEN_HOOKS_GROUPED_IMPORTS case in place of the whole import: re first, in the middle,
    last), with the ID_RE statement on another line and on that import's line after the whole statement (each
    position and layout read back and each required, _grouped_forms), gen_hooks
    is a form the row accepts, so the row must pass it and the flip (gen_hooks_id_re_flip_failures, both legs) must
    still find each statement and fail every change on it, the row and its flip reading the plain import by one
    rule (_plain_import_re_names); each GEN_HOOKS_GROUPED_REFUSED form must be reported (_refused_failures); each
    module-level case list the row and its flip read must hold its pinned cases (_case_list_failures); and the
    fixture's guards
    must each report a case dropped, relabelled or built in the other layout (_grouped_guard_failures)."""
    source = _gen_hooks_source() if source is None else source
    forms, out = _grouped_forms(source)
    out += _case_list_failures() + _grouped_guard_failures(source)
    for shown, grouped in forms:
        problems = _gen_hooks_name_problems(grouped)
        if problems:
            out.append("grouped import {!r}: the row reports a form it accepts: {}".format(
                shown, [p[:120] for p in problems]))
        out += ["grouped import {!r}: {}".format(shown, f) for f in gen_hooks_id_re_flip_failures(grouped)]
    return out + _refused_failures(source)


# The starts each fixture-layout import base is built from: gen_hooks' plain import of re as it stands, and that
# import crowded (FIXTURE_CROWDED_IMPORT in its place, re between other names, which _fixture_bases reads back from
# the crowded start and requires), so a base that keeps the import's other names puts re in the middle and fails for
# re first and for re last even while gen_hooks imports re alone.
FIXTURE_BASE_STARTS = ("as it stands", "crowded")
FIXTURE_CROWDED_IMPORT = "import os, re, shutil"


def _missing_base(position, start):
    """The fixture-layout row's failure for a position no import base puts re in from a start (a base dropped or
    not built)."""
    return "fixture layout: no import base puts re {}, built from gen_hooks' import {} (a base is missing)".format(
        position, start)


def _import_names(statement):
    """The (name, asname) pairs, in order, of the one import statement that statement (the text of one statement)
    holds, read from its syntax tree; None when it holds anything else. Text that does not parse is SourceError."""
    import ast  # noqa: PLC0415  self-test only
    tree = _parse_gen_hooks(statement, "the {} import statement the fixture-layout row built".format(GEN_HOOKS_REL))
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Import):
        return None
    return tuple((alias.name, alias.asname) for alias in tree.body[0].names)


def _base_import(start, label, _start_label):
    """start (a FIXTURE_BASE_STARTS start, named by _start_label) with label (`import <text>`) in place of its whole
    plain import of re, or None when it holds no one plain import of re (_flipped_source)."""
    return _flipped_source(start, "import re", label, whole=True)


def _unrewritten_base(label, start_label):
    """The fixture-layout row's failure for a base whose import does not hold exactly its case's names, in order (a
    start left as it was, or rewritten into another import: a name missing, added, replaced or moved)."""
    return ("fixture layout {!r}: built from gen_hooks' import {}, the base's import does not hold exactly the case's "
            "names, in order (the import is not rewritten as the case names)".format(label, start_label))


def _unparsed_base(label, start_label, crowd):
    """The fixture-layout row's failure for a base of the case label (`import <text>`) that cannot be built, parsed or
    read back from the start start_label names (the crowded start being crowd in place of gen_hooks' import): it
    names the rewrite, the case's import and, for the crowded start, the crowd text, not tools/gen_hooks.py alone."""
    shown = "crowded ({!r} in its place)".format(crowd) if start_label == FIXTURE_BASE_STARTS[1] else start_label
    return ("fixture layout {!r}: built from gen_hooks' import {}, the fixture's rewrite cannot be built or does not "
            "parse".format(label, shown))


def _fixture_bases(source, bases=None, crowd=FIXTURE_CROWDED_IMPORT, build=None):
    """(built, failures) for the fixture-layout row's import bases on source (which parses): each
    GEN_HOOKS_FIXTURE_IMPORT_BASES case (or bases), `import <text>` in place of gen_hooks' whole plain import of re,
    is built (_base_import, or build) from each FIXTURE_BASE_STARTS start (the import as it stands, and it crowded:
    crowd in its place) and read back (_import_names, _re_position). built holds ("import <text>", base) for each base
    built from the import as it stands that holds its case's import and puts re where its case names; failures holds
    each base that cannot be built, parsed or read back (_unparsed_base, naming its case and start: the build runs
    inside the handler, so a start or rewrite that does not parse never escapes as SourceError), each base whose
    import does not hold exactly its case's names, in order (_unrewritten_base: a start left as it was is
    reported, even one that already puts re where the case names), each base whose re is not where its case
    names, each GEN_HOOKS_GROUPED_POSITIONS position that no base puts re in from a start (_missing_base: a case
    dropped, or a start that cannot be built), and a crowded start, read back as built, that does not put re
    between other names (_uncrowded_start)."""
    bases = GEN_HOOKS_FIXTURE_IMPORT_BASES if bases is None else bases
    build = _base_import if build is None else build
    built, out, covered = [], [], set()
    crowded = _flipped_source(source, "import re", crowd, whole=True)
    for position, text in bases:
        label = "import " + text
        for start, start_label in zip((source, crowded), FIXTURE_BASE_STARTS):
            try:
                # The build is inside the handler too: a start or a rewrite that does not parse (a malformed crowd
                # or case text) is this base's failure, named by its case and start, never a SourceError that
                # escapes the row naming tools/gen_hooks.py.
                base = None if start is None else build(start, label, start_label)
                span = None if base is None else _cached_span(base, "import re", whole=True)
                found = None if span is None else _re_position(base[span[0]:span[1]])
                names = None if span is None else _import_names(base[span[0]:span[1]])
                wanted = _import_names(label)
            except SourceError as exc:
                out.append(_unparsed_base(label, start_label, crowd) + " ({})".format(str(exc)[:160]))
                continue
            if span is None:
                out.append("fixture layout {!r}: built from gen_hooks' import {}, no base with one plain import of re "
                           "is built".format(label, start_label))
            elif wanted is None or names != wanted:
                out.append(_unrewritten_base(label, start_label))
            elif found != position:
                out.append("fixture layout {!r}: built from gen_hooks' import {}, the base puts re {}, not {}".format(
                    label, start_label, found, position))
            else:
                covered.add((position, start_label))
                if start_label == FIXTURE_BASE_STARTS[0]:
                    built.append((label, base))
    out += [_missing_base(position, start_label) for position in GEN_HOOKS_GROUPED_POSITIONS
            for start_label in FIXTURE_BASE_STARTS if (position, start_label) not in covered]
    # The crowded start, read back from what was built, must hold re between other names: a base that keeps the
    # import's other names then puts re in the middle, so it fails for re first and for re last.
    if crowded is not None:
        try:
            span = _cached_span(crowded, "import re", whole=True)
            crowding = None if span is None else _re_position(crowded[span[0]:span[1]])
        except SourceError as exc:
            crowding = "in text that does not parse ({})".format(str(exc)[:120])
        if crowding != "middle":
            out.append(_uncrowded_start(crowd, crowding))
    return built, out


def _uncrowded_start(crowd, crowding):
    """The fixture-layout row's failure for a crowded start (crowd in place of gen_hooks' import) that does not hold
    re between other names (crowding: where it puts re, _re_position, or None)."""
    return ("fixture layout: gen_hooks' import crowded ({!r}) {}, not between other names, so no base is shown to "
            "drop the import's other names".format(crowd, "holds no one plain import of re" if crowding is None
                                                   else "puts re " + crowding))


def _unrun_base(position):
    """The fixture-layout row's failure for a position no import base that went through the fixtures puts re in."""
    return ("fixture layout: no import base that puts re {}, built from gen_hooks' import {}, went through the "
            "fixtures (a base built but not run)".format(position, FIXTURE_BASE_STARTS[0]))


def _unrun_bases(run):
    """The fixture-layout row's failures for import bases built but not run: each GEN_HOOKS_GROUPED_POSITIONS position
    that no base in run (the import bases that went through every fixture check) puts re in, read back from the base
    (_re_position)."""
    found = set()
    for base in run:
        span = _cached_span(base, "import re", whole=True)
        found.add(None if span is None else _re_position(base[span[0]:span[1]]))
    return [_unrun_base(position) for position in GEN_HOOKS_GROUPED_POSITIONS if position not in found]


def _left_as_crowded_start(label):
    """A build for _fixture_bases that leaves the base of the case label (`import <text>`) from the crowded start as
    that start, and builds every other base as _base_import does."""
    def build(start, case, start_label):
        if case == label and start_label == FIXTURE_BASE_STARTS[1]:
            return start
        return _base_import(start, case, start_label)
    return build


def _rewritten_as(label, other):
    """A build for _fixture_bases that builds the base of the case label (`import <text>`) from the crowded start as
    other (another import statement than the case names), and builds every other base as _base_import does."""
    def build(start, case, start_label):
        if case == label and start_label == FIXTURE_BASE_STARTS[1]:
            return _base_import(start, other, start_label)
        return _base_import(start, case, start_label)
    return build


def _misnamed_imports(text):
    """(how, statement) for imports that do not hold exactly the case text's names in order: its last name other
    than re replaced by a name it does not hold (for the middle case, a name after re), a name added after its last,
    and, for a case with two or more names other than re, those names in reverse order with re kept in its place (the
    same names, so a check that ignores their order passes it, and re where the case puts it)."""
    names = [n.strip() for n in text.split(",")]
    spare = next(n for n in ("shutil", "os", "sys") if n not in names)
    replaced = list(names)
    replaced[max(k for k, n in enumerate(names) if n != "re")] = spare
    out = [("with its last name other than re replaced", "import " + ", ".join(replaced)),
           ("with a name added after its last", "import " + ", ".join(names + [spare]))]
    others = [n for n in names if n != "re"]
    if len(set(others)) > 1:
        flipped = iter(reversed(others))
        reordered = [n if n == "re" else next(flipped) for n in names]
        out.append(("with its names other than re reversed", "import " + ", ".join(reordered)))
    return tuple(out)


# A crowded start that does not parse: the fixture-layout guard requires each base built from it to be reported by
# its case and that start (_unparsed_base), never a SourceError that escapes the row naming tools/gen_hooks.py.
FIXTURE_UNPARSED_CROWD = "import os, re,, shutil"


def _fixture_base_guard_failures(source):
    """The failures of the import bases' own guards, each run with a case it must report (so each check below is
    shown to report its case; the guards do not cover the rest of the row): with each GEN_HOOKS_FIXTURE_IMPORT_BASES
    case dropped in turn, _fixture_bases must report its position missing from each start (_missing_base); with each
    case's position relabelled (each text given the next case's position), it must report every base, from each
    start, whose re is not where its case names; with the crowded start not built (a crowded import that holds no
    plain import of re), it must report each base from that start as not built; with each case's base from the
    crowded start left as that start in turn (the middle case's included, whose start already puts re in the middle),
    it must report that base (_unrewritten_base); with each case's base from the crowded start built with one name
    wrong (its last name other than re replaced, which for the middle case is a name after re), one name added or,
    for the middle case, its names other than re reversed (_misnamed_imports), it must report that base
    (_unrewritten_base), so a names check that compares only the first name, a prefix or the names without their
    order fails the guard; with a crowded start that does not parse (FIXTURE_UNPARSED_CROWD), it must
    return, reporting each base built from that start by its case and start (_unparsed_base), never raise
    SourceError; with the crowded start uncrowded (re alone, first or last), it must
    report that start (_uncrowded_start); and with each base it builds from the import as it stands left out of those
    given to _unrun_bases, _unrun_bases must report its position (_unrun_base). The last shows _unrun_bases alone,
    not that fixture_layout_failures calls it."""
    out = []
    bases = GEN_HOOKS_FIXTURE_IMPORT_BASES
    for k, (position, text) in enumerate(bases):
        failures = _fixture_bases(source, bases[:k] + bases[k + 1:])[1]
        if not all(_missing_base(position, start) in failures for start in FIXTURE_BASE_STARTS):
            out.append("fixture-layout guard: with the base {!r} (re {}) dropped, the row does not report it from "
                       "each start".format(text, position))
    shifted = [(bases[(k + 1) % len(bases)][0], text) for k, (_position, text) in enumerate(bases)]
    reported = [f for f in _fixture_bases(source, shifted)[1] if ", the base puts re " in f]
    if len(reported) != len(bases) * len(FIXTURE_BASE_STARTS):
        out.append("fixture-layout guard: with each base's position relabelled, the row reports {} of the {} bases "
                   "whose re is not where its case names".format(len(reported), len(bases) * len(FIXTURE_BASE_STARTS)))
    unbuilt = "built from gen_hooks' import {}, no base with one plain import of re".format(FIXTURE_BASE_STARTS[1])
    reported = [f for f in _fixture_bases(source, crowd="import os, regex as re")[1] if unbuilt in f]
    if len(reported) != len(bases):
        out.append("fixture-layout guard: with the crowded start not built, the row reports {} of the {} bases "
                   "built from it".format(len(reported), len(bases)))
    for position, text in bases:
        label = "import " + text
        left = _left_as_crowded_start(label)
        if _unrewritten_base(label, FIXTURE_BASE_STARTS[1]) not in _fixture_bases(source, build=left)[1]:
            out.append("fixture-layout guard: with the base {!r} (re {}) left as gen_hooks' import {}, the row does "
                       "not report it".format(text, position, FIXTURE_BASE_STARTS[1]))
        # One name wrong after the first (the middle case's last name kept from the crowded start among them), one
        # name added, or the middle case's names other than re reversed: a names check that compares less than the
        # whole import in order (its first name only, a prefix, or the names sorted) passes these bases, so the
        # guard shows the row reports each.
        for how, other in _misnamed_imports(text):
            if _unrewritten_base(label, FIXTURE_BASE_STARTS[1]) not in _fixture_bases(
                    source, build=_rewritten_as(label, other))[1]:
                out.append("fixture-layout guard: with the base {!r} (re {}) built from gen_hooks' import {} as {!r} "
                           "({}), the row does not report it".format(text, position, FIXTURE_BASE_STARTS[1], other,
                                                                     how))
    try:
        unparsed = _fixture_bases(source, crowd=FIXTURE_UNPARSED_CROWD)[1]
    except SourceError as exc:
        out.append("fixture-layout guard: with the crowded start {!r}, which does not parse, the row raised "
                   "SourceError ({}) instead of reporting each base built from it".format(
                       FIXTURE_UNPARSED_CROWD, str(exc)[:120]))
    else:
        for position, text in bases:
            shown = _unparsed_base("import " + text, FIXTURE_BASE_STARTS[1], FIXTURE_UNPARSED_CROWD)
            if not any(f.startswith(shown) for f in unparsed):
                out.append("fixture-layout guard: with the crowded start {!r}, which does not parse, the row does not "
                           "report the base {!r} (re {}) built from it by its case and start".format(
                               FIXTURE_UNPARSED_CROWD, text, position))
    for crowd, crowding in (("import re", "alone"), ("import re, os", "first"), ("import os, re", "last")):
        if _uncrowded_start(crowd, crowding) not in _fixture_bases(source, crowd=crowd)[1]:
            out.append("fixture-layout guard: with the crowded start {!r} (re {}), the row does not report it".format(
                crowd, crowding))
    built = [base for _label, base in _fixture_bases(source)[0]]
    for position in GEN_HOOKS_GROUPED_POSITIONS:
        run = [base for base in built if _unrun_base(position) in _unrun_bases([base])]
        if _unrun_base(position) not in _unrun_bases(run):
            out.append("fixture-layout guard: with the base that puts re {} left out of those run through the "
                       "fixtures, the row does not report it".format(position))
    return out


def fixture_layout_failures(source=None):
    """The failures of the fixture-layout row on tools/gen_hooks.py (or source): the flip's fixtures must build a
    form the row accepts from gen_hooks in each layout of the statements they rewrite that the row accepts, so a
    layout edit of gen_hooks cannot fail the suite. The layouts: its plain import grouped with other names, re
    first, in the middle and last (GEN_HOOKS_FIXTURE_IMPORT_BASES: the whole import replaced, each base built from
    gen_hooks' import as it stands and from it crowded, re between other names in the crowded start as built, each
    read back, each base's import required to hold exactly its case's names, in order, and each position required
    from each start, _fixture_bases; the bases built from the import as it stands are the ones run through the checks
    below, and each position is required again from the bases that went through every check, _unrun_bases; the guards
    must each report a base dropped, relabelled, not built, left as the crowded start, or built with one name wrong,
    one name added or its names other than re reordered, a crowded start that does not hold re between other
    names, and each base built from a crowded start that does not parse (by its case and start, never raised),
    and show that _unrun_bases reports a position no base it is given puts re in, _fixture_base_guard_failures);
    every statement the reformatting leg rewrites
    already in that leg's first layout, and in its second; the ID_RE statement already on the import's line;
    and the ID_RE statement followed by `; pass` on its own line. On each, which the row must pass: the reformatting leg
    (_reformat_leg) must change each statement and give a form the row passes; each grouped and same-line form
    (_grouped_forms) must be built, put re and the ID_RE statement where its case names, and be passed by the row,
    and together they must put re first, in the middle and last, each with the ID_RE statement on another line and
    on the import's line, whatever the layout's import holds; and each refused form must be reported
    (_refused_failures). The flips themselves are run on the grouped forms of gen_hooks as it stands
    (grouped_import_failures), not again on each layout here."""
    source = _gen_hooks_source() if source is None else source
    imports, out = _fixture_bases(source)
    out += _fixture_base_guard_failures(source)
    bases, run = list(imports), []
    for i in range(max(len(layouts) for _target, layouts in GEN_HOOKS_REFORMATS)):
        laid = source
        for target, layouts in GEN_HOOKS_REFORMATS:
            laid = None if laid is None else _flipped_source(laid, target, layouts[min(i, len(layouts) - 1)])
        bases.append(("every statement in reformatting layout {}".format(i + 1), laid))
    bases.append(("ID_RE on the import's line", _id_re_on_import_line(source)))
    bases.append(("ID_RE followed by `; pass`", _flipped_source(source, "ID_RE", "; pass", append=True)))
    for k, (label, base) in enumerate(bases):
        if base is None:
            out.append("fixture layout {!r}: tools/gen_hooks.py holds no one statement to write in it".format(label))
            continue
        try:
            problems = _gen_hooks_name_problems(base)
            if problems:
                out.append("fixture layout {!r}: the row reports it: {}".format(label, [p[:120] for p in problems]))
                continue
            _reformatted, failures = _reformat_leg(base)
            forms, grouped = _grouped_forms(base)
            failures += grouped
            for shown, form in forms:
                problems = _gen_hooks_name_problems(form)
                if problems:
                    failures.append("grouped import {!r}: the row reports a form it accepts: {}".format(
                        shown, [p[:120] for p in problems]))
            failures += _refused_failures(base)
            if k < len(imports):
                run.append(base)
        except SourceError as exc:
            failures = ["the layout gave text that does not parse ({})".format(str(exc)[:160])]
        out += ["fixture layout {!r}: {}".format(label, f) for f in failures]
    # Each import base built from the import as it stands must have gone through every check above, read back from
    # the base that did (_unrun_bases), so the row cannot pass with the bases built but never run.
    return out + _unrun_bases(run)


def source_error_failures(tmp):
    """The failures of the source-error row: gen_hooks text that does not parse (a syntax error, a NUL byte, an
    expression too deep for the parser's stack, which raises MemoryError, and a RecursionError from the parse, which
    the row injects because the depth that raises it depends on the C stack), given to the row or to the flip, and a
    gen_hooks file that cannot be read as UTF-8 (bytes that are not UTF-8, a directory; written under tmp), are
    SourceError naming tools/gen_hooks.py, never another exception and never a reported problem; gen_hooks text that
    parses but holds an ID_RE or RESERVED_NAME_PREFIXES value too deeply nested to show (ast.unparse raises
    RecursionError) is a problem the row reports, never an exception; and _run, the command line's boundary, turns a
    SourceError into exit 2 with one harness-error line on stderr that names the input."""
    import ast  # noqa: PLC0415  self-test only
    import contextlib  # noqa: PLC0415  self-test only
    import io  # noqa: PLC0415  self-test only
    out = []

    def outcome(fn, *args):
        try:
            value = fn(*args)
        except SourceError as exc:
            return "SourceError naming gen_hooks" if GEN_HOOKS_REL in str(exc) else "SourceError: {}".format(exc)
        except Exception as exc:  # noqa: BLE001  the row reports any other exception as its failure
            return "raised {} ({})".format(type(exc).__name__, str(exc)[:80])
        return "returned {!r}".format(value)[:120]
    unparsable = (("a syntax error", "import re\nID_RE = re.compile(\n"), ("a NUL byte", "import re\0\n"),
                  ("an expression too deep for the parser's stack", "import re\nID_RE = " + "-" * 200000 + "1\n"))
    for label, text in unparsable:
        for fn_label, fn in (("the row", _gen_hooks_name_problems), ("the statement finder",
                                                                    lambda s: _gen_hooks_statement_span(s, "ID_RE"))):
            got = outcome(fn, text)
            if got != "SourceError naming gen_hooks":
                out.append("{} on gen_hooks text with {}: {}, not a SourceError naming {}".format(
                    fn_label, label, got, GEN_HOOKS_REL))

    def too_deep(*_args, **_kwargs):
        raise RecursionError("maximum recursion depth exceeded (injected by the source-error row)")
    parse = ast.parse
    ast.parse = too_deep
    try:
        got = outcome(_gen_hooks_name_problems, "import re\n")
    finally:
        ast.parse = parse
    if got != "SourceError naming gen_hooks":
        out.append("the row on gen_hooks text whose parse raises RecursionError: {}, not a SourceError naming "
                   "{}".format(got, GEN_HOOKS_REL))
    gen_hooks = _gen_hooks_source()
    deep = "-" * 1500 + "1"
    for target, text in (("ID_RE", "ID_RE = " + deep), ("ID_RE", "ID_RE = re.compile(" + deep + ")"),
                         ("ID_RE", 'ID_RE = re.compile(r"^[a-z]$", ' + deep + ")"),
                         ("RESERVED_NAME_PREFIXES", "RESERVED_NAME_PREFIXES = " + deep)):
        rewritten = _flipped_source(gen_hooks, target, text)
        got = ("no one {} statement to rewrite".format(target) if rewritten is None
               else outcome(_gen_hooks_name_problems, rewritten))
        if not got.startswith("returned [") or got == "returned []":
            out.append("the row on gen_hooks with {!r}: {}, not a reported problem".format(text[:40] + "...", got))
    not_utf8 = Path(tmp) / "gen_hooks_not_utf8.py"
    not_utf8.write_bytes(b"import re\nX = '\xff'\n")
    a_directory = Path(tmp) / "gen_hooks_directory.py"
    a_directory.mkdir()
    for label, path in (("bytes that are not UTF-8", not_utf8), ("a directory", a_directory)):
        got = outcome(_gen_hooks_source, path)
        if not got.startswith("SourceError"):
            out.append("reading a gen_hooks file holding {}: {}, not SourceError".format(label, got))
    err, std = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(std):
        got = outcome(_run, lambda: _gen_hooks_name_problems(unparsable[0][1]))
    lines = err.getvalue().splitlines()
    if (got != "returned 2" or len(lines) != 1 or not lines[0].startswith("SELF-TEST HARNESS ERROR:")
            or GEN_HOOKS_REL not in lines[0] or std.getvalue()):
        out.append("the command line's boundary on a gen_hooks text that does not parse: {}, stderr {!r}, stdout "
                   "{!r}; it must return 2 with one harness-error line naming {}".format(
                       got, lines[:2], std.getvalue()[:80], GEN_HOOKS_REL))
    with contextlib.redirect_stderr(io.StringIO()):
        if outcome(_run, lambda: 0) != "returned 0" or outcome(_run, lambda: 1) != "returned 1":
            out.append("the command line's boundary changed an exit status it does not own (0 or 1)")
    return out


def grammar_problems(_root):
    out = []
    for name in EXPRESSIONS:
        a, b = getattr(model, name), getattr(builder, name)
        if (a.pattern, a.flags) != (b.pattern, b.flags):
            out.append("{}: A has {!r} (flags {}), the builder {!r} (flags {})".format(
                name, a.pattern, a.flags, b.pattern, b.flags))
    a, c = model._PLAIN_VERSION_RE, checksums.PLAIN_VERSION_RE
    if (a.pattern, a.flags) != (c.pattern, c.flags):
        out.append("check_artifact_checksums.PLAIN_VERSION_RE {!r} differs from A's {!r}".format(c.pattern, a.pattern))
    out += _gen_hooks_name_problems()
    for text in VERSION_SAMPLES:
        got = {"A": model.version_tuple(text), "build_plugin_release": builder.version_tuple(text),
               "check_artifact_checksums": checksums.version_tuple(text)}
        if len({repr(v) for v in got.values()}) != 1:
            out.append("version_tuple({!r}) disagrees: {}".format(text, got))
    for name in ARCHIVE_SAMPLES:
        ma, mb = model.ARCHIVE_RE.fullmatch(name), builder.ARCHIVE_RE.fullmatch(name)
        ga = ma.groups() if ma else None
        gb = mb.groups() if mb else None
        if ga != gb:
            out.append("ARCHIVE_RE on {!r}: A gives {}, the builder {}".format(name, ga, gb))
        parsed = model.parse_archive(name)
        if parsed != gb:
            out.append("parse_archive({!r}) gives {}, the builder's ARCHIVE_RE {}".format(name, parsed, gb))
    return out


FIXTURE_PLUGINS = (("aiqt", "./plugin/aiqt"), ("aiqt-hooks", "./plugin/aiqt-hooks/"))


def _hex(ch):
    return ch * 64


def _fixture_record():
    """A parsed changelog.toml: a release below the threshold, then two packaging releases."""
    def arts(version, digits):
        out = {"site/downloads/" + model.skill_archive_name(version): "sha256:" + _hex(digits[0]),
               "site/downloads/aiqt-instructions.md": "sha256:" + _hex(digits[1])}
        for (name, _src), d in zip(FIXTURE_PLUGINS, digits[2:]):
            out["site/downloads/{}-plugin-{}.zip".format(name, version)] = "sha256:" + _hex(d)
        return out
    return {"release": [{"version": "1.1.0"},
                        {"version": "1.1.1", "artifacts": arts("1.1.1", "abcd")},
                        {"version": "1.2.0", "artifacts": arts("1.2.0", "1234")}]}


def _make_fixture(root):
    (root / ".claude-plugin").mkdir(parents=True)
    for _name, src in FIXTURE_PLUGINS:
        (root / src[2:]).mkdir(parents=True, exist_ok=True)
    (root / ".claude-plugin" / "marketplace.json").write_text(json.dumps(
        {"name": "fixture", "plugins": [{"name": n, "source": s} for n, s in FIXTURE_PLUGINS]}), encoding="utf-8")


def plugin_set_problems(root):
    out = []
    try:
        from_a = model.plugin_roots(model.load_repo_marketplace(root))
        from_b = builder.plugin_roots(builder.load_repo_marketplace(root))
        from_c = list(checksums.plugin_names(root))
    except (model.BuildError, builder.BuildError, checksums.GateError) as exc:
        return ["the fixture marketplace cannot be read: {}".format(exc)]
    if from_a != from_b:
        out.append("marketplace plugin roots: A gives {}, the builder {}".format(from_a, from_b))
    if [n for n, _r in from_a] != from_c:
        out.append("marketplace plugin names: A gives {}, check_artifact_checksums.plugin_names {}".format(
            [n for n, _r in from_a], from_c))
    data = _fixture_record()
    try:
        rel_a, rel_b = model.parse_releases(data), builder.parse_releases(data)
        arch_a, arch_b = model.recorded_archives(rel_a), builder.recorded_archives(rel_b)
        earlier = checksums.earlier_plugin_archives(checksums.extract_releases(data), object())
        sets = {v: model.recorded_plugins(rel_a, v) for v in ("1.1.0", "1.1.1", "1.2.0")}
    except (model.BuildError, builder.BuildError, checksums.GateError) as exc:
        return out + ["the fixture record cannot be read: {}".format(exc)]
    if rel_a != rel_b:
        out.append("parse_releases: A gives {}, the builder {}".format(rel_a, rel_b))
    if arch_a != arch_b:
        out.append("recorded_archives: A gives {}, the builder {}".format(arch_a, arch_b))
    prefix = "/".join(model.DOWNLOADS_PARTS) + "/"
    from_a_paths = {prefix + base: hx for base, (_v, hx) in arch_a.items()}
    if from_a_paths != earlier:
        out.append("record archives: A gives {}, check_artifact_checksums.earlier_plugin_archives {}".format(
            from_a_paths, earlier))
    names = tuple(sorted(n for n, _r in from_a))
    for v, got in sorted(sets.items()):
        want = () if v == "1.1.0" else names
        by_builder = tuple(sorted(m.group(1) for m in (builder.ARCHIVE_RE.fullmatch(b) for b in arch_b)
                                  if m and m.group(2) == v))
        if got != want or got != by_builder:
            out.append("recorded_plugins(..., {!r}): A gives {}, the marketplace {} and the builder's record {}".format(
                v, got, want, by_builder))
    return out


def live_marketplace_problems():
    """The repository's own marketplace gives one plugin list through A and through the checksum gate."""
    try:
        from_a = [n for n, _r in model.plugin_roots(model.load_repo_marketplace(ROOT))]
        from_c = list(checksums.plugin_names(ROOT))
    except (model.BuildError, checksums.GateError) as exc:
        return ["the repository marketplace cannot be read through A and the checksum gate: {}".format(exc)]
    if from_a != from_c:
        return ["the repository marketplace: A gives {}, check_artifact_checksums.plugin_names {}".format(
            from_a, from_c)]
    return []


def _drop_last_root(original):
    return lambda mp: original(mp)[:-1]


def _drop_one_archive(original):
    return lambda releases: dict(sorted(original(releases).items())[:-1])


def _flip_failures(label, fn, root, flips, unflipped):
    """The failures of a row's flip: each (name, value) in flips, set on A for the duration, must make fn report a
    problem, and fn must give `unflipped` again once every flip is undone."""
    out = []
    for name, value in flips:
        with _Patched(name, value):
            flipped = fn(root)
        if not flipped:
            out.append("flip {}: with A's {} changed the row still passes".format(label, name))
    if fn(root) != unflipped:
        out.append("flip {}: the row gives another result after the flips (an attribute of A was not put "
                   "back)".format(label))
    return out


def self_test_main():
    failures = []
    with tempfile.TemporaryDirectory(prefix="aiqt-plugin-release-contract-selftest-") as tmp:
        root = Path(tmp) / "root"
        _make_fixture(root)

        problems = threshold_problems(root)
        failures += ["threshold: " + p for p in problems]
        check("contract/threshold-from-a")
        failures += _flip_failures("threshold", threshold_problems, root, (("PACKAGING_FIRST_VERSION", "1.1.2"),),
                                   problems)
        check("contract/threshold-flip-fails-without-change")
        # Each MALFORMED_THRESHOLDS value set as A's threshold (unhashable ones included) is reported by the threshold
        # row and the plugin-set row, each naming it, never raised out of the run before the findings already
        # collected are printed; the guard shows a NoneType TypeError text is not taken as naming None.
        failures += ["malformed threshold: " + p for p in malformed_threshold_failures(root)]
        failures += malformed_threshold_guard_failures(root)
        check("contract/threshold-malformed-reported")

        problems = name_problems(root)
        failures += ["names: " + p for p in problems]
        check("contract/names-from-a")
        failures += _flip_failures("names", name_problems, root, (
            ("archive_name", lambda p, v: "{}-plugin-v{}.zip".format(p, v)),
            # The earlier spelling aiqt-<V>.zip, which the builder, the checksum gate and gen_skill no longer write.
            ("skill_archive_name", lambda v: "aiqt-{}.zip".format(v)),
            ("SITE_ORIGIN", "https://example.invalid"),
            ("DOWNLOADS_PARTS", ("site", "dl"))), problems)
        check("contract/names-flip-fails-without-change")

        problems = grammar_problems(root)
        failures += ["grammar: " + p for p in problems]
        check("contract/grammar-from-a")
        failures += _flip_failures("grammar", grammar_problems, root, (
            ("ARCHIVE_RE", re.compile(r"([A-Za-z0-9][A-Za-z0-9-]*)-plugin-(" + model._SEMVER + r")\.zip", re.ASCII)),
            ("_PLAIN_VERSION_RE", re.compile(r"[0-9]+\.[0-9]+\.[0-9]+", re.ASCII)),
            ("RESERVED_NAME_PREFIXES", ("claude-", "anthropic-", "anthropics-")),
            ("_HOOKS_PLUGIN_NAME_RE", re.compile(r"[a-z0-9][a-z0-9-]*", re.ASCII))), problems)
        check("contract/grammar-flip-fails-without-change")

        # gen_hooks' ID_RE is exactly re.compile of the pinned pattern with no flags or keyword, A's
        # _HOOKS_PLUGIN_NAME_RE is the pinned pattern under re.ASCII alone, and the two accept the same names over
        # the samples and the Basic Multilingual Plane; the flip changes gen_hooks' source line or A's expression.
        problems = _gen_hooks_name_problems()
        failures += ["gen_hooks ID_RE: " + p for p in problems]
        check("contract/gen-hooks-id-re-pinned")
        failures += gen_hooks_id_re_flip_failures()
        check("contract/gen-hooks-id-re-flip-fails-without-change")

        # gen_hooks with its plain `import re` grouped with other names: the row accepts it, so the flip must find
        # and fail every change on it too, the row and its flip reading the plain import by one rule.
        failures += ["gen_hooks grouped import: " + p for p in grouped_import_failures()]
        check("contract/gen-hooks-grouped-import-flip-agrees")

        # The flip's fixtures (the grouped and same-line forms, the reformatting leg) build a form the row accepts
        # from gen_hooks in each layout the row accepts (re first, in the middle or last in a grouped import, the
        # statements already in a reformatting layout, ID_RE on the import's line or followed by `; pass`).
        failures += ["gen_hooks fixture layouts: " + p for p in fixture_layout_failures()]
        check("contract/gen-hooks-flip-fixtures-follow-layouts")

        # gen_hooks text that cannot be read or parsed is a harness error (exit 2) naming the file, never a
        # traceback (exit 1) and never a problem the flip would read as reported.
        failures += ["gen_hooks source error: " + p for p in source_error_failures(tmp)]
        check("contract/gen-hooks-source-error-exit-2")

        problems = plugin_set_problems(root)
        live = live_marketplace_problems()
        failures += ["plugin set: " + p for p in problems + live]
        check("contract/plugin-set-from-a")
        failures += _flip_failures("plugin set", plugin_set_problems, root, (
            ("plugin_roots", _drop_last_root(model.plugin_roots)),
            ("recorded_archives", _drop_one_archive(model.recorded_archives))), problems)
        failures += _flip_failures("plugin set (live marketplace)", lambda _r: live_marketplace_problems(), root, (
            ("plugin_roots", _drop_last_root(model.plugin_roots)),), live)
        check("contract/plugin-set-flip-fails-without-change")

    # A bare launch is a usage error (the reason tools/selftest_git_fixture_env.py's config lanes exclude it):
    # main() with no arguments, or with an argument it does not take, prints one usage line and returns 2, and runs
    # no self-test leg.
    failures += ["bare launch: " + p for p in model._bare_launch_failures(
        main, "usage: python3 tools/selftest_plugin_release_contract.py --self-test", EXECUTED)]
    check("cli/bare-launch-usage-exit-2")
    if failures:
        print("SELF-TEST FAIL:")
        for f in failures:
            print("  - " + f)
        return 1
    print("SELF-TEST PASS: against the other tools as they stand, A's packaging threshold equals "
          "build_plugin_release's, check_artifact_checksums' and gen_skill's, and each sampled threshold in A that is "
          "not X.Y.Z (a development version, a leading zero, None, a list and a dict) is reported, named, by the "
          "threshold and plugin-set rows, never raised; A's names equal the builder's and the "
          "checksum gate's, and its skill archive name gen_skill's at and above the threshold; A's expressions equal "
          "the builder's and its archive parse gives the builder's ARCHIVE_RE groups on the sample names, its "
          "plain-version "
          "expression equals the checksum gate's, and version_tuple agrees with both on the samples; on a fixture "
          "tree and record, A's marketplace plugin list equals the builder's and the checksum gate's plugin names, "
          "A's parsed releases and recorded archives equal the builder's, its archive paths and digests equal the "
          "checksum gate's earlier-archive map, and its plugins recorded for each release equal the fixture "
          "marketplace's names (none for the release below the threshold) and those the builder's ARCHIVE_RE reads "
          "from the builder's archive map (the checksum "
          "gate is not compared on a release's plugin set), and the repository marketplace gives one plugin list "
          "through A and the checksum gate; A's bridge plugin name rules "
          "equal gen_hooks' (its ID_RE exactly re.compile of the pinned pattern with no flags or keyword, bound "
          "once, re bound once by one plain import re, alone or grouped, its RESERVED_NAME_PREFIXES bound once to a "
          "literal, A's expression the same under re.ASCII alone, both accepting the same names over the samples and "
          "the Basic Multilingual Plane), and each comparison row, the live-marketplace leg included, fails with one "
          "of A's "
          "definitions or one of gen_hooks' ID_RE, import re and RESERVED_NAME_PREFIXES statements changed, those "
          "statements found by the syntax tree in any layout the reformatting leg shows (it changes each of them), "
          "with the plain import alone or grouped with other names, read by one rule in the row and its flip, and "
          "the flip's fixtures build a form the row accepts from each layout of those statements the row accepts (a "
          "check of the fixtures, which runs no flip of its own); "
          "gen_hooks text that cannot be read or parsed is a harness error (exit 2) naming the file; a bare launch "
          "prints one usage line and returns 2, running no leg")
    return 0


def _run(entry):
    """entry()'s exit status, as the command line runs the self-test: a SourceError (tools/gen_hooks.py cannot be
    read or parsed) is a harness error, exit 2 (cannot evaluate), reported as one line naming the input, never a
    traceback and exit 1."""
    try:
        return entry()
    except SourceError as exc:
        print("SELF-TEST HARNESS ERROR: {}; nothing was judged (cannot evaluate)".format(exc), file=sys.stderr)
        return 2


def main():
    args = sys.argv[1:]
    # The execution gate appends `--execution-report ABS_PATH` to the self-test launch; accepted only in that
    # trailing two-token form, with an absolute path, alone or after --self-test.
    if len(args) >= 2 and args[-2] == "--execution-report" and os.path.isabs(args[-1]) \
            and args[:-2] in ([], ["--self-test"]):
        # Finalized at interpreter exit by tools/_selftest_exit_report.py; nothing writes it in band.
        import _selftest_exit_report  # noqa: PLC0415
        _selftest_exit_report.arm(args[-1], SUITE_ID, EXECUTED)
        return _run(self_test_main)
    if args == ["--self-test"]:
        return _run(self_test_main)
    print("usage: python3 tools/selftest_plugin_release_contract.py --self-test (from the repository root); "
          "fail-closed", file=sys.stderr)
    return 2


if __name__ == "__main__":
    _code = main()
    _finalizer = sys.modules.get("_selftest_exit_report")
    (sys.exit if _finalizer is None else _finalizer.exit_with)(_code)
