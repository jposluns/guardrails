#!/usr/bin/env python3
"""The bare-SemVer parser, the ONE shared source (OPF-SELF-CONTAIN).

This is the single implementation of the pack's `MAJOR.MINOR.PATCH` grammar (policy R5). It was extracted
from `check_versions._parse` so the OPF tooling under `opf/tools/` is dependency-closed (imports nothing
upward into `tools/`), while AIQT's `tools/check_versions.py` re-imports `_parse` (and `SEMVER`) from here,
keeping ONE source with no fork. Offline, stdlib only, pure.

It also holds the one tree-version grammar (`parse_tree_version`): between release cuts the root VERSION file
and the manifest release-version carry the planned next version with the fixed `-dev` suffix, `X.Y.Z-dev`,
and at a cut or tag the bare `X.Y.Z`. That grammar is closed: no counter, no other suffix, no build metadata.
Every other version (release rows, tags, declarations, opf-version, born-release) keeps the bare grammar.
"""
import re

# Bare SemVer only: no leading zeros, no pre-release/build identifiers (policy R5). The digit class is the
# explicit ASCII [0-9], never `\d`, and the pattern is compiled with re.ASCII (belt-and-suspenders): `\d`
# matches Unicode decimal digits, so `1٢.0.0` (an Arabic-Indic two) matched `[1-9]\d*` and int() then
# read it as 12, letting a non-ASCII-digit version pass every SemVer parse path. ASCII-only closes that gap.
SEMVER = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$", re.ASCII)


def _parse(version):
    """Return the (major, minor, patch) int tuple for a well-formed version, or None if malformed. Uses
    fullmatch, not match: the `$`-anchored SEMVER pattern otherwise accepts a trailing newline (Python's
    `$` matches before a final newline), so `_parse("1.0.0\\n")` was truthy. fullmatch requires the whole
    string to match, closing that trailing-whitespace acceptance. This helper feeds every version
    comparison the release gates make, so the tightening is load-bearing; no legitimate caller passes
    trailing whitespace.

    The int() conversions are guarded: a component within the SemVer grammar can still exceed CPython's
    integer-string-conversion digit limit (default 4300) and raise ValueError. An oversized component is
    malformed input, so it returns None (a cannot-evaluate that every caller already handles as a
    fail-closed malformation) rather than propagating a ValueError up through the release gates."""
    m = SEMVER.fullmatch(version)
    if m is None:
        return None
    try:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


# The fixed development suffix. Generators append it to the authored [unreleased] version; it is never
# authored, and it carries no counter, so every development build of one planned version shares one string.
DEV_SUFFIX = "-dev"
# The tree-version grammar: exactly a bare X.Y.Z, or a bare X.Y.Z followed by DEV_SUFFIX. Same ASCII digit
# class and re.ASCII flag as SEMVER; matched with fullmatch, so a trailing newline is refused.
TREE_VERSION = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-dev)?$", re.ASCII)


def parse_tree_version(text):
    """Return ((major, minor, patch), is_dev) for exactly `X.Y.Z` or `X.Y.Z-dev`, else None.

    Anything else is None: a non-string, `-dev.0`, `-DEV`, `-rc1`, `+dev`, a leading zero, surrounding or
    trailing whitespace (a trailing newline included). The int() conversions are guarded as in _parse."""
    if type(text) is not str:
        return None
    m = TREE_VERSION.fullmatch(text)
    if m is None:
        return None
    try:
        parsed = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return parsed, m.group(4) is not None


def tree_precedence(parsed_tree_version):
    """The SemVer precedence key of a parse_tree_version result: X.Y.Z-dev sorts below X.Y.Z, and both
    below any greater X.Y.Z, so 1.0.5 < 1.1.1-dev < 1.1.1 < 1.1.2-dev."""
    triple, is_dev = parsed_tree_version
    return triple + (0 if is_dev else 1,)


# The one exemption from the direct-successor rule (successor_problem): the first aligned pack release.
# The pack's only recorded release is 1.0.5 and its planned release is 1.1.1, the first version from which
# component versions must equal the pack version (tools/gen_skill.py PACK_ALIGN_FIRST_VERSION = "1.1.1").
# 1.0.5 -> 1.1.1 is not a direct successor, so this exact (latest, planned) pair, compared as whole strings
# on both members, is admitted and no other: once 1.1.1 is released every later latest is above 1.0.5, so
# the pair can never match again. Delete this constant after the 1.1.1 cut.
SUCCESSOR_EXEMPT_PAIR = ("1.0.5", "1.1.1")


def successor_problem(latest, planned):
    """Return why `planned` is not the direct successor of the release `latest`, else None.

    The next version after X.Y.Z is exactly X.Y.(Z+1), X.(Y+1).0 or (X+1).0.0: a version that jumps a rank
    by more than one skips a version, and one that raises a rank without resetting the lower ranks to 0
    over-raises. The single exemption is SUCCESSOR_EXEMPT_PAIR, matched as an exact string pair. A
    malformed version on either side is a problem, never a pass. Whether planned is above latest at all is
    the caller's earlier comparison, reported with its own wording."""
    if (latest, planned) == SUCCESSOR_EXEMPT_PAIR:
        return None
    old = _parse(latest) if isinstance(latest, str) else None
    new = _parse(planned) if isinstance(planned, str) else None
    if old is None or new is None:
        return "cannot compare {!r} with {!r} as bare SemVer X.Y.Z".format(latest, planned)
    allowed = ((old[0], old[1], old[2] + 1), (old[0], old[1] + 1, 0), (old[0] + 1, 0, 0))
    if new in allowed:
        return None
    if new <= old:
        return "is not above the latest release {}".format(latest)
    rank = next(index for index in range(3) if new[index] != old[index])
    kind = ("skips a version" if new[rank] > old[rank] + 1
            else "over-raises (the ranks below the raised one must reset to 0)")
    return "is not a direct successor of the latest release {} ({}; the next version is one of {})".format(
        latest, kind, ", ".join("{}.{}.{}".format(*v) for v in allowed))


# The optional changelog.toml [unreleased] table: the planned next version (bare X.Y.Z, required) plus an
# optional title and optional items, the release notes collected before the cut folds them into a release.
UNRELEASED_KEYS = frozenset({"version", "title", "items"})


def unreleased_problem(table):
    """Return why a changelog.toml [unreleased] table is malformed, or None when its shape is valid.

    Shape only: a table whose keys are a subset of version, title and items; version present and a bare
    X.Y.Z (the -dev suffix is generated, never authored); title, when present, a nonblank string; items,
    when present, an array of strings. Whether version is above the latest release is the caller's
    comparison, because callers report it with their own exit code."""
    if not isinstance(table, dict):
        return "[unreleased] must be a table"
    extra = sorted(str(key) for key in set(table) - UNRELEASED_KEYS)
    if extra:
        return "[unreleased] carries unsupported key(s) {} (allowed: items, title, version)".format(
            ", ".join(extra))
    if "version" not in table:
        return "[unreleased] has no version"
    value = table["version"]
    if not isinstance(value, str) or _parse(value) is None:
        return ("[unreleased] version {!r} is not a bare SemVer X.Y.Z (the {} suffix is generated, never "
                "authored)".format(value, DEV_SUFFIX))
    if "title" in table and not (isinstance(table["title"], str) and table["title"].strip()):
        return "[unreleased] title must be a nonblank string"
    if "items" in table and not (isinstance(table["items"], list)
                                 and all(isinstance(item, str) for item in table["items"])):
        return "[unreleased] items must be an array of strings"
    return None
