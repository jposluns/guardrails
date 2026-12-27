#!/usr/bin/env python3
"""Shared plugin-release definitions (split plan component A): the names, versions, confined reads, strict JSON,
repository-marketplace model, [bridge] parser and release-record parser that the plugin release builder, the
release-delta gate, the checksum gate and gen_hooks share. Offline, stdlib only, fail-closed.

Taken from tools/build_plugin_release.py on merge-train-20261205i at 36e443f3 (the definitions section 1 "A -
Shared definitions" of the split plan lists). Its importers: tools/selftest_plugin_release_contract.py (split
plan S, rule 1), and, as each moves onto it, the release-delta gate (split plan component B), the checksum gate
(component C), and the builder and gen_hooks (component D). The copies these tools keep are pinned to this module
by that contract test: the builder's and the checksum gate's until they move, gen_skill's copy of the threshold
and the skill archive name (no component moves gen_skill onto this module), and gen_hooks' plugin name rules.
Behaviours new here, each pinned by a self-test row:
  - strict_json refuses a JSON object that repeats a key (json.loads keeps the last one by default, so a repeated
    "plugins" or "source" key would be read as whichever came last), and reports JSON nested too deep for
    json.loads as ValueError rather than letting RecursionError escape;
  - a confined read refuses a file larger than MAX_READ_BYTES (exit 2), where the builder at 36e443f3 reads it
    whole: by fstat before any byte is read (read_confined and open_toml_confined), and, in read_confined only,
    by a read that stops one byte past the bound for a file that grows after the fstat (open_toml_confined hands
    its descriptor to load_toml, which reads the file as it then is);
  - a confined read refuses a malformed final component (empty, `.`, `..`, one holding / or a NUL byte, or no
    component at all), a component at any depth that UTF-8 or the file system encoding cannot encode (any lone
    surrogate: \\ud800, for which os.open raises UnicodeEncodeError, and \\udc80 to \\udcff, which surrogateescape
    would turn into a name that is not UTF-8; refused before any open or mkdir, so no descriptor is left open and
    no such directory is made), a parts value that is not a tuple, and a directory at the final component (exit 2, by
    fstat before any read, and never handed to os.fdopen or open, which raise IsADirectoryError for one) instead
    of opening it or raising an uncaught OSError, ValueError or IndexError; read_tree_version and load_releases
    refuse a directory at VERSION or changelog.toml the same way;
  - open_dir, and so every confined read, refuses a base that os.open cannot take as a path (a NUL byte, or a
    character the file system encoding cannot encode) with BuildError (exit 2), never an uncaught ValueError or
    UnicodeEncodeError;
  - version_tuple gives None for a component the X.Y.Z grammar admits but int() cannot convert (more digits than
    the integer string conversion limit), never an uncaught ValueError, so parse_releases, load_releases,
    recorded_archives and recorded_plugins refuse such a version (exit 2), and read_tree_version refuses such a
    VERSION (exit 2) before release_state compares it;
  - a packaging threshold that is not X.Y.Z (PACKAGING_FIRST_VERSION changed in memory, as the contract test's
    flip changes it) is BuildError (exit 2) naming it from release_state, recorded_archives and recorded_plugins,
    never an uncaught TypeError from comparing a version with None (recorded_archives, which recorded_plugins calls
    after checking its version argument, checks the record's shape first, so a malformed record or version
    argument gets its own BuildError, which does not name the threshold);
  - open_dir refuses a parts value that is not a tuple (a one-pass iterator, a string, a set, a list) before any
    open or mkdir, as the confined reads do, instead of walking a spent iterator or single letters or raising an
    uncaught TypeError with its base descriptor still open;
  - recorded_archives refuses a releases value that is not a list or a tuple (a one-pass iterator would be spent
    by its first pass), an entry that is not a (version, artifacts) pair, a version that is not X.Y.Z and a version
    two entries hold (a direct caller's list; parse_releases refuses one too), and
    recorded_plugins refuses a version argument that is not X.Y.Z (a development version included);
  - parse_releases refuses an empty [[release]] array (exit 2), as check_artifact_checksums and check_versions
    refuse a record with no release, where the builder's own parse_releases returns an empty list;
  - parse_bridge refuses a bridge plugin name that starts with a digit or with a RESERVED_NAME_PREFIXES member,
    as tools/gen_hooks.py refuses a [plugin] name;
  - parse_bridge refuses a [bridge] key that is not a string, and recorded_archives an artifacts key that is not a
    string, with BuildError (exit 2) instead of an uncaught TypeError or AttributeError (tomllib gives only string
    keys, so only an in-memory caller can pass one);
  - a platform without O_NONBLOCK imports the module and refuses every confined read (exit 2). The import half is
    a lint of source shape, not an import on such a platform: a self-test row scans this file and
    tools/_gen_common.py (which it imports) for four forms only: an optional open flag read as an attribute,
    imported by name, read by a getattr with no default, or read by a subscript of its name
    (os.__dict__["O_NOFOLLOW"]). Any other form is not judged, whether the flag name is not a literal
    (getattr(os, name)) or is a literal the four forms do not cover (os.__getattribute__("O_NONBLOCK")).

The confined reads read_confined, open_toml_confined and open_dir are public: the release-delta gate and the
checksum gate (split plan components B and C) call them. _read_confined, _open_toml_confined and _open_dir name
the same functions, kept for those callers until they move to the public names.

Which exception each public helper raises. strict_json raises ValueError (its json.loads hooks
_refuse_json_constant, _finite_float and _refuse_duplicate_keys too), as json.loads does, so a caller that
catches ValueError for json.loads catches every strict_json refusal; version_tuple returns None for anything not
X.Y.Z, and for an X.Y.Z with a component too long to convert, and raises nothing; name_problem takes a str and
returns a reason or None (it does not check the type, and for a value that is not a str its result is unspecified:
None or an int raises AttributeError, and another such value may raise, give a reason or give None, so None is no
evidence of a str and a caller checks that it is a str first); plugin_root_link_problem
returns a reason or None, and raises
BuildError for a component (or a root) it cannot examine; parse_archive returns None for a name it does not
accept. These
raise BuildError, which each caller reports as exit 2 (cannot evaluate), and never read a refused input as absent
or empty: read_tree_version, release_state, load_repo_marketplace, parse_repo_marketplace, parse_bridge,
load_releases, parse_releases, recorded_plugins, recorded_archives and the confined reads read_confined,
open_toml_confined and open_dir.
The name helpers (site_origin, archive_name, latest_name, skill_archive_name, archive_rel, archive_url),
sha256_hex, plugin_roots and bridge_reserved compute a value from an input of the shape they document and refuse
nothing themselves.

  python3 tools/_plugin_release_model.py --self-test   from the repository root, Python 3.14 or newer (the file is
  not executable): temp-root fixtures for the component A acceptance rows
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: _plugin_release_model.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import errno
import hashlib
import json
import math
import os
import re
import stat
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import load_toml  # noqa: E402

# The first pack release that ships the plugin archives; equal to gen_skill.PACK_ALIGN_FIRST_VERSION,
# build_plugin_release.PACKAGING_FIRST_VERSION and check_artifact_checksums.PACKAGING_FIRST_VERSION.
# tools/selftest_plugin_release_contract.py pins this copy to those three (check_artifact_checksums' self-test pins
# the three together; the builder's self-test pins its own copy to gen_skill's only).
PACKAGING_FIRST_VERSION = "1.1.1"
# The public origin, a literal: the hosted marketplace bytes never depend on the environment (T12).
SITE_ORIGIN = "https://aiqt.ai"
DOWNLOADS_PARTS = ("site", "downloads")
CATALOG_PARTS = ("site", "marketplace.json")
SUMS_PARTS = ("site", "downloads", "SHA256SUMS")
REDIRECTS_PARTS = ("site", "_redirects")
REPO_MARKETPLACE_PARTS = (".claude-plugin", "marketplace.json")
CHANGELOG_PARTS = ("changelog.toml",)
VERSION_PARTS = ("VERSION",)
# The one plugin whose archive may carry a skills/ member (T15): the skill plugin carries the chat skill, and the
# hooks plugin depends on it rather than carrying a copy.
SKILL_PLUGIN_NAME = "aiqt"

_SEMVER = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
_PLAIN_VERSION_RE = re.compile(_SEMVER, re.ASCII)
_TREE_VERSION_RE = re.compile(r"(" + _SEMVER + r")(-dev)?\n", re.ASCII)
ARCHIVE_RE = re.compile(r"([a-z0-9][a-z0-9-]*)-plugin-(" + _SEMVER + r")\.zip", re.ASCII)
# A versioned skill zip name of any X.Y.Z: aiqt-skill-<V>.zip (skill_archive_name gives it back) or the earlier
# spelling aiqt-<V>.zip, as tools/gen_skill.py _VERSIONED_ZIP reads both. recorded_archives refuses one that is not
# its release's own skill_archive_name: another version's, in either spelling, or the earlier spelling of its own.
_SKILL_ARCHIVE_RE = re.compile(r"aiqt-(?:skill-)?(" + _SEMVER + r")\.zip", re.ASCII)
_PLUGIN_NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]*", re.ASCII)
# A bridge plugin name is held to tools/gen_hooks.py's own name rules for a [plugin] name (parse_bridge): its ID_RE
# form, which starts with a letter, and none of its RESERVED_NAME_PREFIXES (the fleet distribution standard,
# section 1). tools/selftest_plugin_release_contract.py pins both to gen_hooks' as they stand.
_HOOKS_PLUGIN_NAME_RE = re.compile(r"[a-z][a-z0-9-]*", re.ASCII)
RESERVED_NAME_PREFIXES = ("claude-", "anthropic-", "anthropics-", "cc-plugin-")
_DIGEST_RE = re.compile(r"sha256:([0-9a-f]{64})", re.ASCII)

# The largest file a confined read accepts. It equals tools/check_leaks.py MAX_ARCHIVE_FILE_SIZE (16 MiB plus
# 1 MiB), the size bound that gate applies to a ZIP archive it scans, so a plugin archive within the leak gate's
# bound is within this one too. The value is a choice of this module, not a measured need. A larger file is
# BuildError (exit 2).
MAX_READ_BYTES = 16 * 1024 * 1024 + 1024 * 1024


class BuildError(Exception):
    """An input the tool cannot read, parse or accept: reported as exit 2, writing nothing (except that open_dir
    with create leaves in place a directory it made before refusing a later component)."""


def site_origin():
    return SITE_ORIGIN


def archive_name(plugin, version):
    return "{}-plugin-{}.zip".format(plugin, version)


def latest_name(plugin):
    return "{}-plugin-latest.zip".format(plugin)


def skill_archive_name(version):
    """The versioned skill archive, one spelling for every skill version: aiqt-skill-<V>.zip (the builder's
    skill_archive_name, the checksum gate's skill_archive and gen_skill's versioned_zip_basename give the same)."""
    return "aiqt-skill-{}.zip".format(version)


# The skill's latest alias (the 1.1.1 freeze writes its 302 line; no bytes of its own, never in SHA256SUMS).
SKILL_LATEST_NAME = "aiqt-latest.zip"


def archive_rel(plugin, version):
    return "/".join(DOWNLOADS_PARTS + (archive_name(plugin, version),))


def archive_url(plugin, version):
    return site_origin() + "/downloads/" + archive_name(plugin, version)


def version_tuple(text):
    """(X, Y, Z) for a plain X.Y.Z with no leading zeros and nothing after it (no -dev, no newline), else None.
    A component the grammar admits but int() cannot convert (more digits than the interpreter's integer string
    conversion limit, sys.get_int_max_str_digits(), 4300 by default) is None too, never an uncaught ValueError,
    as opf/tools/_semver.py _parse treats it: every caller already refuses None (BuildError, exit 2)."""
    if not isinstance(text, str) or _PLAIN_VERSION_RE.fullmatch(text) is None:
        return None
    try:
        return tuple(int(p) for p in text.split("."))
    except ValueError:
        return None


def _packaging_first():
    """version_tuple(PACKAGING_FIRST_VERSION), the packaging threshold every comparison here uses; a threshold that
    is not X.Y.Z (only an in-memory change can set one, such as the contract test's flip) is BuildError (exit 2)
    naming the value, never an uncaught TypeError from comparing a version with None."""
    first = version_tuple(PACKAGING_FIRST_VERSION)
    if first is None:
        raise BuildError("the packaging threshold PACKAGING_FIRST_VERSION is {}, not X.Y.Z".format(
            repr(PACKAGING_FIRST_VERSION)[:60]))
    return first


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


# --- inputs -------------------------------------------------------------------------------------------

# Confinement. Every file the confined reads (read_confined, open_toml_confined) open under a base directory is
# reached one component at a time beneath the handle of the directory above it: each directory is opened with
# O_DIRECTORY and O_NOFOLLOW relative to its parent's descriptor (dir_fd), and the last component is opened with
# O_NOFOLLOW, so a symlink at any component below the base, dangling or not, is refused (exit 2) instead of being
# followed out of the repository. Each component is checked first (_component_problem), so none can carry a / that
# would let the open walk, and follow links, past this scheme. The base itself is opened as given and is not
# judged, but a base os.open cannot take (a NUL byte, an unencodable character) is BuildError, as an unopenable
# one is (open_dir). Not confined this way: plugin_root_link_problem, which examines a plugin root by lstat of
# path names (a check by name, not a held handle, so a component swapped for a link after the check is not caught
# there).
# A platform without O_DIRECTORY, O_NOFOLLOW, O_NONBLOCK and dir_fd support for open, stat, mkdir, unlink and
# rename (which os.replace shares) still imports this module, and every confined read refuses its path (exit 2)
# rather than fall back to following names.
_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_O_DIRECTORY = getattr(os, "O_DIRECTORY", None)
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", None)
_O_NONBLOCK = getattr(os, "O_NONBLOCK", None)


def _confinement_available():
    return (_O_DIRECTORY is not None and _O_NOFOLLOW is not None and _O_NONBLOCK is not None
            # os.replace takes src_dir_fd and dst_dir_fd through the same renameat as os.rename, but CPython lists
            # only os.rename in supports_dir_fd, so os.rename stands for both.
            and all(f in os.supports_dir_fd for f in (os.open, os.stat, os.mkdir, os.unlink, os.rename))
            and os.stat in os.supports_follow_symlinks and os.listdir in os.supports_fd)


def _component_problem(parts):
    """Why a tuple of path components cannot be opened beneath a handle, or None: each must be a non-empty string,
    neither `.` nor `..`, with no / and no NUL byte, that UTF-8 encodes (strictly, so no lone surrogate at all) and
    that the file system encoding can encode (os.fsencode, the encoding os.open applies to a str path). A lone
    surrogate such as \\ud800 cannot be encoded under UTF-8, and os.open would raise UnicodeEncodeError for it; one
    of \\udc80 to \\udcff is what the surrogateescape handler of a UTF-8 file system encoding gives a non-UTF-8 byte,
    so os.fsencode takes it and os.open (or os.mkdir, with create) would use a name that is not UTF-8: both are
    refused, so every component a message shows can be written as UTF-8."""
    for part in parts:
        if not isinstance(part, str) or part in ("", ".", "..") or "/" in part or "\0" in part:
            return "path {!r} has a component that is empty, `.` or `..`, or holds / or a NUL byte".format(
                "/".join(str(p) for p in parts))
        try:
            part.encode("utf-8")
            os.fsencode(part)
        except UnicodeEncodeError:
            return "path {!r} has a component that UTF-8 or the file system encoding ({}) cannot encode".format(
                "/".join(str(p) for p in parts), sys.getfilesystemencoding())
    return None


def _close_fd_propagating(fd):
    """Close a descriptor on a FAIL-CLOSED path: the close error PROPAGATES. Single close (P1, #378):
    exactly ONE os.close; if it raises, the number counts as released (close(2) on Linux releases it early,
    even when the close then reports EINTR or EIO, and a retry can close another thread's reused
    descriptor: man 2 close), so it is never probed or closed again, and the ORIGINAL close error
    propagates unchanged. Inlined from opf/tools/_journal._close_fd_propagating (the same body) so this
    module never imports opf/tools; it still imports its sibling tools/_gen_common (load_toml), so it does
    not run shipped without tools/."""
    os.close(fd)


def _close_fd_yielding(fd):
    """Close a descriptor from an `except` handler or a `finally` block without letting a close error
    REPLACE the exception already in flight there: when an exception is unwinding through, or being handled
    in, the CALLING frame, the same single close still runs (P1: one os.close, the number released either
    way and never touched again) but its close error is dropped so the ORIGINAL exception keeps
    propagating; on the normal path this is exactly _close_fd_propagating, so a close error still fails
    closed. A reduced copy of opf/tools/_journal._close_fd_yielding, not its body: that one also yields a
    close exception other than OSError to the one in flight (_yield_close_exceptions) and marks one that
    leaves it (_mark_fd_release_raised), while here only an OSError is dropped and any other close exception
    propagates. The body is the one tools/check_release_cut.py inlines; it is inlined here so this module never
    imports opf/tools."""
    tb = sys.exc_info()[2]
    if tb is None or tb.tb_frame is not sys._getframe(1):
        _close_fd_propagating(fd)
        return
    try:
        _close_fd_propagating(fd)
    except OSError:
        pass                                      # the in-flight exception wins; the fd was still released


def open_dir(base, parts, create=False):
    """A descriptor of the directory base/parts, or None when a component is missing and create is False (create True
    makes each missing one with mkdir beneath its parent's handle). base itself is opened as given (the repository
    root, or a new --out directory, is not judged); each component below it is opened with O_DIRECTORY and
    O_NOFOLLOW relative to the descriptor of the one above. BuildError (exit 2), never followed: a component that is
    a symlink (dangling or not) or not a directory, a malformed component (_component_problem, which refuses one
    UTF-8 or the file system encoding cannot encode before any open or mkdir, so no descriptor is left open and no
    directory with a name that is not UTF-8 is made), one that cannot be opened, a base that cannot be opened (its
    message shows the base with any character UTF-8 cannot encode escaped, _shown_path), a base os.open cannot take
    as a path (a NUL byte, or a character the file system encoding cannot encode: ValueError from os.open, never
    uncaught), and a platform without the calls this needs (_confinement_available). base must be a str, bytes or
    os.PathLike path; a value of another type (None, an integer) is the caller's error and raises os.open's
    TypeError, not judged here. parts must be a tuple (the empty
    tuple names base itself); any other value (a one-pass iterator, which the component check would spend before the
    walk, a string, walked one letter at a time, a set, a list) is BuildError before any open or mkdir. With create,
    a directory made before a later component is refused (one whose open fails, such as a name too long for the file
    system) is left in place. The caller closes the descriptor."""
    if not _confinement_available():
        raise BuildError("this platform cannot open a path beneath a directory handle without following links "
                         "or blocking (O_DIRECTORY, O_NOFOLLOW, O_NONBLOCK and dir_fd), so no repository path can be "
                         "confined; refused")
    if not isinstance(parts, tuple):
        raise BuildError("path {} is not a tuple of components: open_dir takes a tuple, never a {}".format(
            _shown_parts(parts), type(parts).__name__))
    problem = _component_problem(parts)
    if problem is not None:
        raise BuildError(problem)
    try:
        fd = os.open(base, os.O_RDONLY | _O_DIRECTORY | _O_CLOEXEC)
    except OSError as exc:
        # Shown by _shown_path: a base os.open takes may still hold a character UTF-8 cannot encode (\udc80, the
        # surrogateescape form of a non-UTF-8 byte), which the message shows escaped, so it can be written.
        raise BuildError("cannot open the directory {}: {}".format(_shown_path(base), exc))
    except ValueError as exc:
        # A base os.open cannot take as a path (a NUL byte, or a character the file system encoding cannot encode,
        # UnicodeEncodeError). Shown by repr, so the message holds no NUL or lone surrogate and can be written.
        raise BuildError("cannot open the directory {!r}: {}".format(base, exc))
    flags = os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW | _O_CLOEXEC
    for depth, part in enumerate(parts, 1):
        # _open_dir_step owns fd from here: it closes it exactly once on every path (P1, #378), so the walk only
        # binds the child it hands back (None: a missing component, create False, with fd already closed).
        fd = _open_dir_step(fd, part, flags, create, parts[:depth])
        if fd is None:
            return None
    return fd


def _open_dir_child(fd, part, flags, create):
    """The descriptor of the directory part beneath fd, or None when it is missing and create is False (create True
    makes it with mkdir beneath fd first, an existing one taken as it is). It only opens: fd is never closed here,
    and an OSError propagates to _open_dir_step, the one owner of fd."""
    try:
        return os.open(part, flags, dir_fd=fd)
    except FileNotFoundError:
        if not create:
            return None
    try:
        os.mkdir(part, 0o777, dir_fd=fd)
    except FileExistsError:
        pass
    return os.open(part, flags, dir_fd=fd)


def _open_dir_step(fd, part, flags, create, shown_parts):
    """One step of open_dir's walk, which takes ownership of fd: the descriptor of the directory part beneath fd
    (None when it is missing and create is False), with fd closed exactly once on every path, through the P1 helpers
    (#378: a close that raises has still released the number, so it is never probed or closed again). A component
    that cannot be opened or made closes fd once (_close_fd_yielding, so the BuildError is not replaced by a close
    error) and is BuildError; any other exception there (not an OSError) closes fd once the same way and propagates
    unchanged, as _open_beneath does. Otherwise the child is held before fd is closed (_close_fd_propagating), so a
    close error propagates unchanged and the child is closed once on the way out, never stranded."""
    try:
        nfd = _open_dir_child(fd, part, flags, create)
    except OSError as exc:
        _close_fd_yielding(fd)
        shown = _shown_parts(shown_parts)
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise BuildError("{} is not a directory (a symlink or a file); a path under it is reached only through "
                             "real directories beneath the repository root, never through a link".format(shown))
        raise BuildError("{} cannot be opened: {}".format(shown, exc))
    except BaseException:
        _close_fd_yielding(fd)
        raise
    try:
        _close_fd_propagating(fd)
    except BaseException:
        if nfd is not None:
            _close_fd_yielding(nfd)
        raise
    return nfd


# The private name the checksum gate and the builder call on their split plan branches (components C and D);
# the same function, kept until they move to open_dir.
_open_dir = open_dir


# A platform without O_NONBLOCK or O_NOFOLLOW never reaches an open with these flags (_confinement_available).
_FILE_FLAGS = os.O_RDONLY | (_O_NONBLOCK or 0) | _O_CLOEXEC | (_O_NOFOLLOW or 0)


def _shown_parts(parts):
    """parts as a slash-joined path for a message, whatever its shape. A character UTF-8 cannot encode (a lone
    surrogate, which _component_problem refuses) is shown as its \\u escape, so the message itself can be written."""
    if isinstance(parts, tuple):
        return "/".join(str(p) for p in parts).encode("utf-8", "backslashreplace").decode("utf-8")
    return repr(parts)


def _shown_path(path):
    """A base path (str, bytes or os.PathLike) for a message, as str() shows it, with a character UTF-8 cannot encode
    (a lone surrogate, such as the \\udc80 that surrogateescape gives a non-UTF-8 byte) shown as its \\u escape, so
    the message itself can be written."""
    return str(path).encode("utf-8", "backslashreplace").decode("utf-8")


def _open_beneath(base, parts, missing_ok=False):
    """A read-only descriptor of base/parts, opened with O_NOFOLLOW and O_NONBLOCK beneath the handle of its directory
    (open_dir), or None when missing_ok and it or a directory above it is missing. parts must be a non-empty tuple
    whose every component, the last included, passes _component_problem; anything else is BuildError before any
    open, so a /, `..`, empty, NUL-holding or unencodable component is never opened, never read as missing, and
    never raises ValueError (UnicodeEncodeError included) or IndexError. A linked or non-directory component above
    it is BuildError (open_dir); the open's own failure (ELOOP for a symlink at the last component, ENOENT when
    missing_ok is False) is raised as OSError. The caller checks fstat and closes the descriptor. The directory
    descriptor is closed exactly once on every path, as _open_dir_step closes its own (P1, #378): a failed open
    closes it with _close_fd_yielding, so a close error never replaces the open's OSError; otherwise the file's
    descriptor (or None, missing with missing_ok) is held before it is closed with _close_fd_propagating, so a close
    error propagates unchanged and the file's descriptor is closed once on the way out, never stranded."""
    if not isinstance(parts, tuple) or not parts:
        raise BuildError("path {} names no file: a confined read takes a non-empty tuple of components".format(
            _shown_parts(parts)))
    problem = _component_problem(parts)
    if problem is not None:
        raise BuildError(problem)
    dfd = open_dir(base, parts[:-1])
    if dfd is None:
        if missing_ok:
            return None
        raise FileNotFoundError(errno.ENOENT, "a directory above it is missing", "/".join(parts))
    try:
        fd = os.open(parts[-1], _FILE_FLAGS, dir_fd=dfd)
    except FileNotFoundError:
        if not missing_ok:
            _close_fd_yielding(dfd)
            raise
        fd = None
    except BaseException:
        _close_fd_yielding(dfd)
        raise
    try:
        _close_fd_propagating(dfd)
    except BaseException:
        if fd is not None:
            _close_fd_yielding(fd)
        raise
    return fd


def _over_bound(size):
    """True when a file of `size` bytes is larger than a confined read accepts (MAX_READ_BYTES)."""
    return size > MAX_READ_BYTES


def _read_at_most(fd, limit):
    """Up to `limit` bytes read from fd until end of file (os.read in chunks; OSError propagates)."""
    chunks, total = [], 0
    while total < limit:
        chunk = os.read(fd, min(limit - total, 1024 * 1024))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks)


def read_confined(base, parts, what, missing_ok=False):
    """The bytes of the regular file base/parts read beneath directory handles (_open_beneath), or None when missing_ok
    and it is missing. BuildError (exit 2), never followed and never read as absent: a malformed, empty or non-tuple
    parts (_open_beneath), a symlink at any component below base, a directory above it that is a file, an entry that
    fstat does not show as a regular file once opened (a directory or a FIFO at the final component, refused before
    any read), a file larger than MAX_READ_BYTES, and one that cannot be opened or read. The size bound is judged
    twice: by fstat, before any byte is read, and on the bytes read, by a read that stops one byte past the bound,
    so a file that grows past the bound after the fstat is refused too. It reads at most MAX_READ_BYTES + 1 bytes,
    never more."""
    rel = _shown_parts(parts)
    try:
        fd = _open_beneath(base, parts, missing_ok)
    except BuildError as exc:
        raise BuildError("cannot read {} ({}): {}".format(what, rel, exc))
    except OSError as exc:
        raise BuildError("cannot read {} ({}): {}".format(what, rel, exc))
    if fd is None:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise BuildError("cannot read {} ({}): it is not a regular file (a directory or a FIFO)".format(
                what, rel))
        if _over_bound(st.st_size):
            raise BuildError("cannot read {} ({}): it is larger than {} bytes (by fstat)".format(
                what, rel, MAX_READ_BYTES))
        data = _read_at_most(fd, MAX_READ_BYTES + 1)
    except OSError as exc:
        raise BuildError("cannot read {} ({}): {}".format(what, rel, exc))
    finally:
        _close_fd_yielding(fd)                    # P1, #378: a close error never replaces an exception in flight
    if _over_bound(len(data)):
        raise BuildError("cannot read {} ({}): it is larger than {} bytes (it grew after the fstat)".format(
            what, rel, MAX_READ_BYTES))
    return data


def open_toml_confined(base, parts, what):
    """A descriptor of the regular file base/parts for load_toml (which closes it), opened beneath directory handles.
    BuildError (exit 2) as read_confined; the size bound is judged by fstat only, since load_toml reads the
    descriptor itself (a file that grows after the fstat is read by load_toml as it then is). Two exceptions are
    not BuildError: a close error on the refusal of a file that is not regular or is over the bound, made before
    that BuildError is raised, propagates as the OSError it is (P1, #378: _close_fd_propagating), and an exception
    other than OSError from the fstat (an interrupt) closes the descriptor once and propagates unchanged, as
    _open_beneath does."""
    rel = _shown_parts(parts)
    try:
        fd = _open_beneath(base, parts)
    except (BuildError, OSError) as exc:
        raise BuildError("cannot read {} ({}): {}".format(what, rel, exc))
    try:
        st = os.fstat(fd)
    except OSError as exc:
        _close_fd_yielding(fd)                    # P1, #378: a close error never replaces the OSError handled here
        raise BuildError("cannot read {} ({}): {}".format(what, rel, exc))
    except BaseException:
        _close_fd_yielding(fd)                    # P1, #378: closed once, and the exception in flight propagates
        raise
    if not stat.S_ISREG(st.st_mode):
        _close_fd_propagating(fd)
        raise BuildError("cannot read {} ({}): it is not a regular file (a directory or a FIFO)".format(what, rel))
    if _over_bound(st.st_size):
        _close_fd_propagating(fd)
        raise BuildError("cannot read {} ({}): it is larger than {} bytes".format(what, rel, MAX_READ_BYTES))
    return fd


# The private names the release-delta gate, the checksum gate and the builder call on their split plan branches
# (components B, C and D); the same functions, kept until they move to read_confined and open_toml_confined.
_read_confined = read_confined
_open_toml_confined = open_toml_confined


def _read_bytes(root, parts, what):
    return read_confined(root, tuple(parts), what)


def read_tree_version(root):
    """(plain X.Y.Z, is_dev) from VERSION; exit 2 on anything else, a component version_tuple cannot convert (one
    longer than the integer string conversion limit) included, so release_state and every caller that compares the
    plain version never meet an unconvertible one."""
    return parse_tree_version(_read_bytes(root, VERSION_PARTS, "the pack version"))


def parse_tree_version(raw):
    """read_tree_version on the bytes of VERSION, wherever they were read."""
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        raise BuildError("VERSION is not ASCII")
    m = _TREE_VERSION_RE.fullmatch(text)
    if m is None:
        raise BuildError("VERSION {!r} is not X.Y.Z or X.Y.Z-dev followed by one newline".format(text[:40]))
    if version_tuple(m.group(1)) is None:
        raise BuildError("VERSION {!r}... has a component too long to read as an integer (more than {} digits)".format(
            text[:40], sys.get_int_max_str_digits()))
    return m.group(1), m.group(2) is not None


def release_state(root):
    """The release version when the tree is between the freeze and the reopening of a packaging release,
    else None (development state, or a pack version below PACKAGING_FIRST_VERSION). A threshold that is not X.Y.Z
    is BuildError (exit 2) naming it (_packaging_first), in the development state too."""
    return release_of(read_tree_version(root))


def release_of(tree_version):
    """release_state on (plain, is_dev) as read_tree_version or parse_tree_version gives it."""
    plain, is_dev = tree_version
    first = _packaging_first()
    if is_dev or version_tuple(plain) < first:
        return None
    return plain


def load_repo_marketplace(root):
    """The repository marketplace read from the tree (parse_repo_marketplace), with every plugin root held inside
    the repository on disk too (plugin_root_link_problem): a symlink at any component of a plugin root, or a
    non-directory at a component above the plugin root itself, is BuildError (exit 2), since a link there could lead
    outside root. The plugin root itself is not required to exist or to be a directory here: a missing root, or a
    file at the root, is the caller's to name (open_dir, for one, refuses a non-directory component). root is a str,
    bytes or os.PathLike path, as open_dir takes: the marketplace read and every plugin root check take the same
    root, so a bytes root reads and judges the same tree as its str form."""
    mp = parse_repo_marketplace(_read_bytes(root, REPO_MARKETPLACE_PARTS, "the repository marketplace"))
    for name, rel in plugin_roots(mp):
        problem = plugin_root_link_problem(root, rel)
        if problem is not None:
            raise BuildError("plugin {} root {}: {}; a plugin root is read only through real directories inside the "
                             "repository, never through a link".format(name, rel, problem))
    return mp


def plugin_root_link_problem(root, rel):
    """Why the repository-relative plugin root rel cannot be trusted to stay inside root on disk, or None: by lstat,
    no component of it (plugin, then plugin/aiqt) may be a symlink, and none above the last may be other than a
    directory. rel is first judged by name_problem (a non-string rel, a leading /, an empty, `.` or `..` component,
    a NUL byte and the rest name_problem refuses is a reason, never examined), so `..` cannot step out of root. A
    missing component is None (the callers name a missing root). One that cannot be examined is BuildError (exit
    2), never a pass, and so is a root os.lstat cannot take as a path (a NUL byte, or a character the file system
    encoding cannot encode: ValueError from os.lstat, never uncaught) and an empty root ("" or b"", which names no
    directory, as open_dir refuses it, and would otherwise be read as the current directory). root is a str, bytes
    or os.PathLike path, as open_dir takes (os.fsdecode, so a bytes root names the same bytes on disk); a value of
    another type (None, an integer) is the caller's error and raises TypeError, not judged here. A check by path name
    (lstat), not beneath a held handle: a component replaced by a link after this check is not caught here."""
    problem = name_problem(rel) if isinstance(rel, str) else "is not a string"
    if problem is not None:
        return "the path {!r} {}".format(rel, problem)
    top = os.fsdecode(root)
    if not top:
        raise BuildError("the root {!r} is empty: it names no directory, so {} cannot be examined".format(root, rel))
    parts = rel.split("/")
    for depth in range(1, len(parts) + 1):
        shown = "/".join(parts[:depth])
        try:
            st = os.lstat(os.path.join(top, *parts[:depth]))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            raise BuildError("{} cannot be examined: {}".format(shown, exc))
        if stat.S_ISLNK(st.st_mode):
            return "{} is a symlink".format(shown)
        if depth < len(parts) and not stat.S_ISDIR(st.st_mode):
            return "{} is not a directory".format(shown)
    return None


def name_problem(rel):
    """Why a member name, a plugin source path or a registry path (rel, a str) is unsafe, or None: not ASCII; a NUL
    byte or another control character (0x00 to 0x1f, 0x7f), so no path reaches an os call that raises ValueError on a
    NUL; a backslash or a colon; a leading / or an empty, `.` or `..` component. rel's type is not checked, and what
    it does for a value that is not a str is unspecified: None or an int raises AttributeError, and another such
    value may raise, give a reason or give None (a str-like object can pass), so None is no evidence that rel was a
    str, and a caller holding a raw field checks that it is a str first."""
    try:
        rel.encode("ascii")
    except UnicodeEncodeError:
        return "is not ASCII"
    if any(ord(c) < 0x20 or ord(c) == 0x7f for c in rel):
        return "holds a NUL byte or another control character"
    if "\\" in rel or ":" in rel:
        return "holds a backslash or a colon"
    parts = rel.split("/")
    if rel.startswith("/") or any(p in ("", ".", "..") for p in parts):
        return "has an empty, `.` or `..` component"
    return None


# --- strict JSON and the repository marketplace ----------------------------------------------------------------

def _refuse_json_constant(name):
    raise ValueError("non-standard JSON constant {} (RFC 8259 has no NaN or Infinity)".format(name))


def _finite_float(text):
    """json.loads' parse_float hook: a number literal that overflows to an infinite float (1e999, an RFC 8259 number)
    is refused, since json.dumps would write it as the non-RFC-8259 constant Infinity."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("JSON number {} is outside the finite double range (it would be written as Infinity)".format(
            text[:40]))
    return value


def _refuse_duplicate_keys(pairs):
    """json.loads' object_pairs_hook: an object that names one key twice is refused (ValueError). json.loads keeps
    the last value by default, so a repeated key would be read as whichever came last, unseen."""
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("JSON object repeats the key {!r}".format(key[:40]))
        obj[key] = value
    return obj


def _surrogate_problem(obj):
    """A message for the first string (key or value), in document order, in a parsed JSON value that holds a lone
    UTF-16 surrogate, else None. Iterative, so the nesting json.loads accepted never raises RecursionError here: the
    stack is last in, first out, so each container's members are pushed in reverse (an object as key, value, key,
    value) and so popped in the order the text gives them."""
    stack = [obj]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            stack.extend(reversed([member for pair in item.items() for member in pair]))
        elif isinstance(item, list):
            stack.extend(reversed(item))
        elif isinstance(item, str) and any(0xD800 <= ord(c) <= 0xDFFF for c in item):
            return "JSON string {!r} holds a lone UTF-16 surrogate, which UTF-8 cannot encode".format(item[:40])
    return None


def strict_json(text):
    """json.loads of text refusing NaN, Infinity and -Infinity (ValueError), which json.loads accepts by default and
    the builder's render_catalog would copy into the hosted marketplace as non-RFC-8259 JSON. A number literal that
    overflows to an infinite float (1e999) is refused the same way; so is a string holding a lone UTF-16 surrogate
    (\\ud800), which UTF-8 cannot encode; and so is an object that repeats a key (_refuse_duplicate_keys). Every JSON
    input the plugin release tools read from the tree or an archive is meant to go through it. Text nested too deep
    for json.loads (which raises RecursionError, not ValueError) is ValueError too, so every refusal of strict_json
    is ValueError and a caller catching ValueError never sees a traceback."""
    try:
        obj = json.loads(text, parse_constant=_refuse_json_constant, parse_float=_finite_float,
                         object_pairs_hook=_refuse_duplicate_keys)
    except RecursionError as exc:
        raise ValueError("JSON text is nested too deeply to parse ({})".format(exc)) from None
    problem = _surrogate_problem(obj)
    if problem is not None:
        raise ValueError(problem)
    return obj


def parse_repo_marketplace(raw):
    """The repository marketplace from its bytes (load_repo_marketplace reads them from the tree); raises
    BuildError on anything it does not accept. Each plugin source is ./ and then a repository-relative path whose
    components are all non-empty and none `.` or `..` (name_problem; trailing slashes are dropped), so plugin_roots
    never yields an absolute path (.//tmp/x), the repository root (./.) or a doubled slash (./plugin//aiqt)."""
    try:
        mp = strict_json(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise BuildError("the repository marketplace is not UTF-8 JSON: {}".format(exc))
    if not isinstance(mp, dict) or not isinstance(mp.get("name"), str) or not mp["name"]:
        raise BuildError("the repository marketplace has no string name")
    plugins = mp.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        raise BuildError("the repository marketplace lists no plugins")
    seen = set()
    for entry in plugins:
        if not isinstance(entry, dict):
            raise BuildError("a repository marketplace plugin entry is not an object")
        name, source = entry.get("name"), entry.get("source")
        if not isinstance(name, str) or _PLUGIN_NAME_RE.fullmatch(name) is None or name in seen:
            raise BuildError("plugin entry name {!r} is missing, malformed or repeated".format(name))
        seen.add(name)
        rel = source[2:].rstrip("/") if isinstance(source, str) and source.startswith("./") else None
        problem = "is not a string starting ./" if rel is None else "is empty" if not rel else name_problem(rel)
        if problem is not None:
            raise BuildError("plugin {} source {!r} is not a relative ./ path inside the repository (its path "
                             "{})".format(name, source, problem))
    return mp


def plugin_roots(mp):
    """[(plugin name, repository-relative plugin root)] in marketplace order."""
    return [(e["name"], e["source"][2:].rstrip("/")) for e in mp["plugins"]]


# --- the [bridge] table of the hooks manifest ----------------------------------------------------------------

def parse_bridge(table, reserved=None):
    """The bridge plugins a [bridge] table declares, sorted: the table holds exactly one key, plugins, a non-empty
    array of distinct plugin names. Each name is held to the rules tools/gen_hooks.py holds a [plugin] name to: the
    grammar [a-z][a-z0-9-]* (_HOOKS_PLUGIN_NAME_RE, gen_hooks' ID_RE), a lowercase ASCII letter followed by any
    lowercase ASCII letters, digits and hyphens, so a digit-leading name is refused and repeated or trailing hyphens
    (a--b, x-) are accepted, and no RESERVED_NAME_PREFIXES member at its start. reserved ({plugin name: what it
    is}, from the caller's hooks manifest) holds the skill plugin and the enforcement plugin: a bridge plugin
    depends on exactly those two (preflight leg (c)), and the builder's dependency_problems refuses a plugin naming
    itself, so a declared name in reserved is refused here, by its role. Raises BuildError (exit 2) on any other
    shape, a key that is not a string included; the caller decides what an absent table means."""
    if not isinstance(table, dict):
        raise BuildError("[bridge] is not a table")
    odd = [k for k in table if not isinstance(k, str)]
    if odd:
        # tomllib gives only string keys; an in-memory table may not, and sorting or joining it would raise.
        raise BuildError("[bridge] has a key that is not a string: {}".format(repr(odd[0])[:60]))
    extra = set(table) - {"plugins"}
    if extra:
        raise BuildError("[bridge] has unknown key(s): {}".format(", ".join(sorted(extra))))
    plugins = table.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        raise BuildError("[bridge] plugins must be a non-empty array of plugin names")
    for name in plugins:
        if not isinstance(name, str) or _PLUGIN_NAME_RE.fullmatch(name) is None:
            raise BuildError("[bridge] plugins entry {!r} is not a bridge plugin name (a string matching "
                             "^[a-z][a-z0-9-]*$)".format(name))
        if _HOOKS_PLUGIN_NAME_RE.fullmatch(name) is None:
            raise BuildError("[bridge] plugins entry {!r} must match ^[a-z][a-z0-9-]*$ (a lowercase ASCII letter, "
                             "then any lowercase ASCII letters, digits and hyphens, repeated or trailing hyphens "
                             "included: the form tools/gen_hooks.py requires of a [plugin] name)".format(name))
        prefix = next((p for p in RESERVED_NAME_PREFIXES if name.startswith(p)), None)
        if prefix is not None:
            raise BuildError("[bridge] plugins entry name {!r} must not start with {!r} (a reserved prefix)".format(
                name, prefix))
    for name in plugins:
        if reserved and name in reserved:
            raise BuildError("[bridge] plugins entry {!r} is {}; a bridge plugin depends on the skill plugin and the "
                             "enforcement plugin (preflight leg (c)), so it is neither".format(name, reserved[name]))
    if len(set(plugins)) != len(plugins):
        raise BuildError("[bridge] plugins names a plugin more than once")
    return tuple(sorted(plugins))


ROLE_SKILL = "the skill plugin"
ROLE_ENFORCEMENT = "the enforcement plugin ([plugin] name)"


def bridge_reserved(data):
    """{plugin name: role} a bridge plugin may not be, from a parsed hooks manifest: the skill plugin
    (SKILL_PLUGIN_NAME and any [skill-plugin] name) and the enforcement plugin (the [plugin] name). Names that are
    absent or not strings are skipped; the caller requires what it needs."""
    reserved = {SKILL_PLUGIN_NAME: ROLE_SKILL}
    for key, role in (("skill-plugin", ROLE_SKILL), ("plugin", ROLE_ENFORCEMENT)):
        table = data.get(key)
        if isinstance(table, dict) and isinstance(table.get("name"), str):
            reserved.setdefault(table["name"], role)
    return reserved


# --- the release record (changelog.toml) --------------------------------------------------------------------

def load_releases(root):
    """parse_releases of changelog.toml, read beneath directory handles (open_toml_confined: a symlinked
    changelog.toml is BuildError, exit 2, never followed)."""
    try:
        data = load_toml(open_toml_confined(root, CHANGELOG_PARTS, "changelog.toml"))
    except (OSError, ValueError) as exc:
        raise BuildError("cannot read changelog.toml: {}".format(exc))
    return parse_releases(data)


def parse_releases(data):
    """[(version, artifacts table or None)] for every [[release]] of a parsed changelog.toml (load_releases
    reads and parses it from the tree). It judges the record's shape and versions only: BuildError for a record
    that is not a table, one with no [[release]] array, a release that is not a table, a version that is missing
    or not X.Y.Z (recorded_archives and every version comparison would otherwise skip it unseen), a version an
    earlier release holds, and an artifacts value that is not a table. An empty [[release]] array is BuildError
    (exit 2) too, as check_artifact_checksums and check_versions refuse a record with no release: it is never read
    as a record with nothing armed. An artifacts value of None (only an in-memory caller can give one; TOML has no
    null) is read as no artifacts table, as an omitted key is, and returned as None. The artifacts table is
    returned as it stands, not judged here. recorded_archives judges its keys' type in every release, and digests
    only in a release at or above the threshold, and there only for the release's own plugin archives and its own
    versioned skill zip (aiqt-skill-<V>.zip); there it refuses another release's plugin archive or skill zip, and a
    skill zip in the earlier spelling aiqt-<V>.zip, whatever its value, and does not judge the value of any other key
    (site/downloads/aiqt-instructions.md, or a path outside site/downloads/)."""
    if not isinstance(data, dict):
        raise BuildError("changelog.toml is not a table")
    releases = data.get("release")
    if not isinstance(releases, list):
        raise BuildError("changelog.toml has no [[release]] array")
    if not releases:
        raise BuildError("changelog.toml has an empty [[release]] array; a release record holds at least one release")
    out = []
    seen = set()
    for rel in releases:
        if not isinstance(rel, dict):
            raise BuildError("a changelog release is not a table")
        if version_tuple(rel.get("version")) is None:
            raise BuildError("a changelog release has version {!r}, not X.Y.Z".format(rel.get("version")))
        if rel["version"] in seen:
            # A second [[release]] of one version would replace the first one's recorded digests
            # in recorded_archives unseen; a release is recorded once (recorded_archives refuses it too).
            raise BuildError("changelog.toml records release {} more than once".format(rel["version"]))
        seen.add(rel["version"])
        arts = rel.get("artifacts")
        if arts is not None and not isinstance(arts, dict):
            raise BuildError("release {} has a non-table artifacts value".format(rel.get("version")))
        out.append((rel.get("version"), arts))
    return out


def parse_archive(name):
    """(plugin, version) for a plugin archive basename, or None. The one parse of a plugin archive name that
    recorded_plugins uses: a name counts only when archive_name gives it back. With archive_name and ARCHIVE_RE as
    they stand every ARCHIVE_RE match is given back, so the comparison refuses nothing today; it refuses a name
    ARCHIVE_RE still matches once archive_name changes without it (the self-test row
    archive/parse-refuses-name-archive-name-does-not-give runs parse_archive under such a changed archive_name)."""
    m = ARCHIVE_RE.fullmatch(name) if isinstance(name, str) else None
    if m is None or archive_name(m.group(1), m.group(2)) != name:
        return None
    return m.group(1), m.group(2)


def recorded_plugins(releases, version):
    """C3': the plugins whose archives the release record for `version` carries, sorted: the plugin set of a
    release read from its own record, not from today's repository marketplace (which may move on after the
    cut). `releases` is parse_releases' list of (version, artifacts) pairs; a releases value that is not a list or a
    tuple, and any other entry shape (such as check_artifact_checksums.extract_releases' dicts, which tuple unpacking
    would read as their two key names and so as an empty set), is a BuildError (exit 2), as is a version that is not
    X.Y.Z or that two entries hold (recorded_archives). The `version` argument must be X.Y.Z too (version_tuple):
    any other value (a development version such as 1.1.1-dev, a leading zero, None) is BuildError (exit 2), never an
    empty result. recorded_archives checks every release in `releases` before any is matched to `version`, so a
    record it refuses (such as a malformed plugin archive digest in another release) is BuildError for any `version`,
    one below the threshold included. Otherwise, for a version below the packaging threshold
    (PACKAGING_FIRST_VERSION) the result is always empty, even when that release's record holds plugin archives,
    because recorded_archives reads no release below the threshold; so an empty result there is not evidence that
    the record holds no plugin archive. Any other empty result for an X.Y.Z version is the caller's finding."""
    if version_tuple(version) is None:
        raise BuildError("recorded_plugins takes a release version X.Y.Z, not {}".format(repr(version)[:60]))
    out = set()
    for base, (rel_version, _hx) in recorded_archives(releases).items():
        parsed = parse_archive(base)
        if rel_version == version and parsed is not None and parsed[1] == version:
            out.add(parsed[0])
    return tuple(sorted(out))


def recorded_archives(releases):
    """{archive basename: (release version, hex)} over every armed release at or above the threshold. A plugin
    archive of the release's own version recorded with a value other than sha256 and 64 lowercase hex is
    BuildError (exit 2), as check_artifact_checksums R2 refuses it: it is never skipped as though not recorded. A
    plugin archive key naming another version than its release is BuildError (exit 2) too, and so is the
    release's own versioned skill zip (skill_archive_name, aiqt-skill-<V>.zip) recorded with such a value, and,
    whatever its value, a versioned skill zip key (_SKILL_ARCHIVE_RE) that is not the release's own: another
    version's in either spelling, or the earlier spelling aiqt-<V>.zip of its own; the skill zip is not added to the
    map. `releases` is parse_releases' list of (version, artifacts) pairs: a releases value that is not a list or
    a tuple (a one-pass iterator would be spent by the shape check below and then read as no release), an entry of
    any other shape (such as check_artifact_checksums.extract_releases' dicts, which tuple unpacking would read as
    their two key names), a version that is not X.Y.Z, a version that two entries hold (parse_releases refuses it
    too; a direct caller's second pair would otherwise replace the first one's digests), an artifacts value that is
    neither None nor a table and an artifacts table with a key that is not a string (in any release, at any version,
    with an artifacts table or not) are BuildError (exit 2), never skipped as though not armed. So is a packaging
    threshold that is not X.Y.Z (_packaging_first, naming it), for a record that passes those shape checks; a
    record that fails one is refused by its own BuildError first, which does not name the threshold."""
    if not isinstance(releases, (list, tuple)):
        raise BuildError("the release record takes parse_releases' list of (version, artifacts) pairs, not a "
                         "{}".format(type(releases).__name__))
    seen = set()
    for entry in releases:
        if not isinstance(entry, tuple) or len(entry) != 2:
            raise BuildError("the release record takes (version, artifacts) pairs from parse_releases, not a {} "
                             "entry".format(type(entry).__name__))
        if version_tuple(entry[0]) is None:
            raise BuildError("a release in the record has version {!r}, not X.Y.Z".format(entry[0]))
        if entry[0] in seen:
            # A direct caller's list can hold one version twice, which parse_releases refuses; the second pair
            # would replace the first one's digests in the map below unseen. A release is recorded once.
            raise BuildError("the release record holds release {} more than once".format(entry[0]))
        seen.add(entry[0])
        if entry[1] is not None and not isinstance(entry[1], dict):
            raise BuildError("release {} has a non-table artifacts value".format(entry[0]))
        odd = [k for k in (entry[1] or ()) if not isinstance(k, str)]
        if odd:
            raise BuildError("release {} has an artifacts key that is not a string: {}".format(
                entry[0], repr(odd[0])[:60]))
    first = _packaging_first()
    out = {}
    prefix = "/".join(DOWNLOADS_PARTS) + "/"
    for version, arts in releases:
        vt = version_tuple(version)
        if arts is None or vt < first:
            continue
        for path, value in arts.items():
            base = path[len(prefix):] if path.startswith(prefix) else None
            m = ARCHIVE_RE.fullmatch(base or "")
            if not m:
                if base == skill_archive_name(version):
                    # The release's own versioned skill zip is judged here,
                    # in every state and for every armed release, not only where SHA256SUMS is rendered.
                    if (_DIGEST_RE.fullmatch(value) if isinstance(value, str) else None) is None:
                        raise BuildError("release {} records {} as {!r}, not sha256 and 64 lowercase hex".format(
                            version, path, value))
                else:
                    sm = _SKILL_ARCHIVE_RE.fullmatch(base or "")
                    if sm is not None and skill_archive_name(sm.group(1)) == base:
                        # A versioned skill zip of another version is refused as a plugin
                        # archive of another version is (below), whatever its value, never skipped unseen.
                        raise BuildError("release {} records {}, the skill zip of release {}; a release records only "
                                         "its own versioned skill zip".format(version, path, sm.group(1)))
                    if sm is not None:
                        # The earlier spelling aiqt-<V>.zip (gen_skill reads it as a stale versioned zip), of this
                        # release or another, is refused whatever its value, never skipped as some other key.
                        raise BuildError("release {} records {}, the earlier spelling of the skill zip of release {}; "
                                         "a release records its own versioned skill zip as {}".format(
                                             version, path, sm.group(1), skill_archive_name(version)))
                continue
            if m.group(2) != version:
                # A release records only its own plugin archives; a key of another version
                # is never skipped unseen, whatever its value. This is stricter than check_artifact_checksums R2 as
                # it stands: its earlier_plugin_archives skips such a key in an earlier packaging release and refuses
                # (exit 2) only a release that records no plugin archive of its own version.
                raise BuildError("release {} records {}, a plugin archive of release {}; a release records only its "
                                 "own plugin archives".format(version, path, m.group(2)))
            d = _DIGEST_RE.fullmatch(value) if isinstance(value, str) else None
            if d is None:
                raise BuildError("release {} records {} as {!r}, not sha256 and 64 lowercase hex".format(
                    version, path, value))
            out[base] = (version, d.group(1))
    return out


# --- self-test ----------------------------------------------------------------------------------------

# The registered execution-suite identity (tools/selftest_checks.toml) and the executed-leg record each completed
# self-test leg appends to (check); tools/check_selftest_execution.py reconciles the report against the registry.
SUITE_ID = "plugin-release-model-selftest"
EXECUTED = []


def check(name):
    """Record one self-test leg as executed (after its assertions ran); a duplicate id is a harness error."""
    if name in EXECUTED:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name), file=sys.stderr)
        sys.exit(2)
    EXECUTED.append(name)


def _keep_last_value(pairs):
    """json.loads' default object construction (the last value of a repeated key wins): the duplicate-key flip."""
    return dict(pairs)


def _never_over_bound(size):
    """No size is over the bound: the size-bound flip."""
    return False


class _Flipped:
    """Within the block, this module's global `name` is `replacement`, so a row runs against the module with the
    change it pins switched off (strict_json and the confined reads look the hook up at call time); the original is
    put back on exit, whatever the block raised."""

    def __init__(self, name, replacement):
        self.module = sys.modules[__name__]
        self.name, self.replacement = name, replacement

    def __enter__(self):
        self.saved = getattr(self.module, self.name)
        setattr(self.module, self.name, self.replacement)
        return self

    def __exit__(self, *exc):
        setattr(self.module, self.name, self.saved)
        return False


def _refused(fn, *args):
    """The message when fn(*args) raises ValueError or BuildError, else None (it returned)."""
    try:
        fn(*args)
    except (ValueError, BuildError) as exc:
        return str(exc) or type(exc).__name__
    return None


# The open and os.mkdir audit events (os.open and os.mkdir raise them once the path is converted, before the call),
# recorded only while a row's call runs (_audited). The hook is added once, on first use, and stays for the process.
_AUDITED = {"installed": False, "active": False, "events": []}


def _audit_open_mkdir(event, _args):
    if _AUDITED["active"] and event in ("open", "os.mkdir"):
        _AUDITED["events"].append(event)


def _audited(fn, *args):
    """(_outcome of fn(*args), the open and os.mkdir audit events raised while it ran), so a row can show that a
    refusal came before any open or mkdir: a descriptor opened and closed again leaves no other trace."""
    if not _AUDITED["installed"]:
        sys.addaudithook(_audit_open_mkdir)
        _AUDITED["installed"] = True
    _AUDITED["events"] = []
    _AUDITED["active"] = True
    try:
        got = _outcome(fn, *args)
    finally:
        _AUDITED["active"] = False
    return got, list(_AUDITED["events"])


def _read_outcome(mod, base, parts):
    """How mod's confined reads treat base/parts: "refused" when read_confined (with missing_ok False and True) and
    open_toml_confined all raise mod.BuildError, else a description of what one of them returned."""
    for missing_ok in (False, True):
        try:
            data = mod.read_confined(base, parts, "fixture", missing_ok=missing_ok)
        except mod.BuildError:
            continue
        except Exception as exc:  # noqa: BLE001  the row reports any other exception as its failure
            return "read_confined(missing_ok={}) raised {} ({}), not BuildError".format(
                missing_ok, type(exc).__name__, exc)
        return "read_confined(missing_ok={}) returned {}".format(
            missing_ok, "None" if data is None else "{} bytes".format(len(data)))
    try:
        fd = mod.open_toml_confined(base, parts, "fixture")
    except mod.BuildError:
        return "refused"
    except Exception as exc:  # noqa: BLE001  the row reports any other exception as its failure
        return "open_toml_confined raised {} ({}), not BuildError".format(type(exc).__name__, exc)
    os.close(fd)
    return "open_toml_confined returned a descriptor"


def _outcome(fn, *args):
    """"BuildError" or "ValueError" when fn(*args) raises that, "raised <type>" for any other exception, else
    "returned <value>"."""
    try:
        value = fn(*args)
    except BuildError:
        return "BuildError"
    except ValueError:
        return "ValueError"
    except Exception as exc:  # noqa: BLE001  the row reports any other exception as its failure
        return "raised {} ({})".format(type(exc).__name__, str(exc)[:80])
    return "returned {!r}".format(value)[:120]


def _bare_launch_failures(entry, usage, executed):
    """The failures of a bare launch of entry (a main() that reads sys.argv): with no arguments, and with arguments it
    does not take (a misspelt flag, a trailing argument, a relative execution-report path), it must return 2, print
    exactly one line, starting with usage, on stderr and nothing on stdout, and record no self-test leg in executed.
    sys.argv is put back afterwards, whatever the call did."""
    import contextlib  # noqa: PLC0415  self-test only
    import io  # noqa: PLC0415  self-test only
    out = []
    for argv in ([], ["--selftest"], ["--self-test", "extra"], ["--execution-report", "relative.json"]):
        saved, before = sys.argv, list(executed)
        err, std = io.StringIO(), io.StringIO()
        sys.argv = [saved[0]] + argv
        try:
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(std):
                got = _outcome(entry)
        finally:
            sys.argv = saved
        lines = err.getvalue().splitlines()
        if (got != "returned 2" or len(lines) != 1 or not lines[0].startswith(usage) or std.getvalue()
                or executed != before):
            out.append("a launch with the arguments {!r}: {}, stderr {!r}, stdout {!r}, {} self-test leg(s) run; it "
                       "must return 2 with one usage line and run no leg".format(
                           argv, got, lines[:2], std.getvalue()[:80], len(executed) - len(before)))
    return out


def _sparse_file(path, size):
    with open(path, "wb") as fh:
        fh.truncate(size)


# The open flags a platform may lack; the module reads each with getattr (the no-O_NONBLOCK row).
_OPTIONAL_OPEN_FLAGS = ("O_CLOEXEC", "O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK")
# The files whose import-time code the no-O_NONBLOCK row scans: this module and the tools module it imports.
_IMPORT_CLOSURE = ("_plugin_release_model.py", "_gen_common.py")


def _plain_flag_reads(source):
    """The line numbers in source where an optional open flag is read in a way that raises at import on a platform
    without it: an attribute of that name on any object (os.O_NONBLOCK, or _os.O_NONBLOCK after `import os as _os`),
    a `from ... import` of that name, a getattr call naming it as a string literal with no default (two arguments;
    getattr(os, "O_NONBLOCK") raises AttributeError), and a subscript by that name as a string literal
    (os.__dict__["O_NOFOLLOW"] or vars(os)["O_NOFOLLOW"] raises KeyError). A getattr with a default (three
    arguments) is not counted. Only these four forms are counted: a name the source does not spell as a literal
    (getattr(os, name)) is not seen, nor is a literal name read another way (os.__getattribute__("O_NONBLOCK"))."""
    import ast  # noqa: PLC0415  self-test only

    def names_flag(node):
        return isinstance(node, ast.Constant) and node.value in _OPTIONAL_OPEN_FLAGS
    lines = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and node.attr in _OPTIONAL_OPEN_FLAGS:
            lines.add(node.lineno)
        elif isinstance(node, ast.ImportFrom) and any(a.name in _OPTIONAL_OPEN_FLAGS for a in node.names):
            lines.add(node.lineno)
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr"
              and len(node.args) == 2 and not node.keywords and names_flag(node.args[1])):
            lines.add(node.lineno)
        elif isinstance(node, ast.Subscript) and names_flag(node.slice):
            lines.add(node.lineno)
    return sorted(lines)

# Deep enough that json.loads raises RecursionError under the default recursion limit.
_DEEP_JSON = 200000


def _drifted_archive_name(plugin, version):
    """An archive_name that no longer gives back what ARCHIVE_RE matches: the parse_archive comparison row."""
    return "{}-plugin-v{}.zip".format(plugin, version)


def _unguarded_version_tuple(text):
    """version_tuple without its guard on the int() conversion (an over-long component raises ValueError): the
    oversized-component flip."""
    if not isinstance(text, str) or _PLAIN_VERSION_RE.fullmatch(text) is None:
        return None
    return tuple(int(p) for p in text.split("."))


def _threshold_outcomes(tmp):
    """{call: outcome} of recorded_archives, recorded_plugins and release_state (VERSION a release and a development
    version) under PACKAGING_FIRST_VERSION as it then is: "BuildError naming the threshold" when the call raises
    BuildError whose message holds the threshold's repr, else "BuildError: <message>", "raised <type>" or
    "returned <value>"; tmp is a directory for the VERSION fixture."""
    shown = repr(PACKAGING_FIRST_VERSION)[:60]
    record = [("1.1.0", None), ("1.1.1", {"site/downloads/aiqt-plugin-1.1.1.zip": "sha256:" + "a" * 64})]

    def outcome(fn, *args):
        try:
            value = fn(*args)
        except BuildError as exc:
            return "BuildError naming the threshold" if shown in str(exc) else "BuildError: " + str(exc)[:80]
        except Exception as exc:  # noqa: BLE001  the row reports any other exception as its failure
            return "raised {} ({})".format(type(exc).__name__, str(exc)[:80])
        return "returned {!r}".format(value)[:120]
    out = {"recorded_archives": outcome(recorded_archives, record),
           "recorded_plugins": outcome(recorded_plugins, record, "1.1.1")}
    tree = Path(tmp)
    for text in ("1.2.0", "1.2.0-dev"):
        (tree / "VERSION").write_bytes((text + "\n").encode("ascii"))
        out["release_state " + text] = outcome(release_state, tree)
    return out


def _oversized_version_outcomes(tmp):
    """{label: outcome} of each caller path on a version whose one component has one digit more than the integer
    string conversion limit (_outcome's words), with the limit set to CPython's default for the call and put back
    after; tmp is a directory for the VERSION and changelog.toml fixtures."""
    saved = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(sys.int_info.default_max_str_digits)
    try:
        huge = "1" * (sys.get_int_max_str_digits() + 1)
        out = {}
        for i, text in enumerate((huge + ".0.0", "0." + huge + ".0", "0.0." + huge)):
            out["version_tuple #{}".format(i)] = _outcome(version_tuple, text)
            out["parse_releases #{}".format(i)] = _outcome(parse_releases, {"release": [{"version": text}]})
            out["recorded_archives #{}".format(i)] = _outcome(recorded_archives, [(text, None)])
            out["recorded_plugins record #{}".format(i)] = _outcome(recorded_plugins, [(text, None)], "1.1.1")
            out["recorded_plugins version #{}".format(i)] = _outcome(recorded_plugins, [("1.1.1", None)], text)
        tree = Path(tmp)
        for suffix in ("", "-dev"):
            (tree / "VERSION").write_bytes((huge + ".0.0" + suffix + "\n").encode("ascii"))
            out["read_tree_version" + suffix] = _outcome(read_tree_version, tree)
            out["release_state" + suffix] = _outcome(release_state, tree)
        (tree / "changelog.toml").write_text('[[release]]\nversion = "0.0.{}"\n'.format(huge), encoding="utf-8")
        out["load_releases"] = _outcome(load_releases, tree)
        at_limit = "1" * sys.get_int_max_str_digits()
        out["at the limit"] = "returned the tuple" if version_tuple("0.0." + at_limit) == (0, 0, int(at_limit)) \
            else "not the tuple"
    finally:
        sys.set_int_max_str_digits(saved)
    return out


def _close_vectors(base):
    """#378: the close vectors for this module's _close_fd_propagating and _close_fd_yielding copies and their
    sites, through the harness the other inlined-helper tools share (tools/_close_selftest.py), each failing the
    close of one descriptor: a directory's, except in the held vector of _open_beneath, which fails the close of the
    file's descriptor it holds. open_dir's walk (_open_dir_step): a component that cannot be opened (a file,
    a symlink) closes its parent while BuildError is raised, and that BuildError must reach the caller (red by
    MASKED when that close propagates, flip A); a component that opens, or is missing without create, closes its
    parent on the normal path, and the close error must raise with no descriptor left open (the child is closed
    once). _open_beneath: a final component that is a symlink, or missing without missing_ok, closes its directory
    while the open's OSError is raised, and that OSError must reach the caller; one that opens, or is missing with
    missing_ok, closes it on the normal path, and the close error must raise with no descriptor left open (the
    file's descriptor is closed once). A child open that raises an exception other than OSError closes its parent
    while that exception propagates. The close of a held descriptor while a raising parent or directory close is in
    flight (the child in _open_dir_step, the file's descriptor in _open_beneath) is reached with one injected close
    failure: the parent's close really closes and then raises a sentinel, and the fault fails the held one's close,
    so a site that closes it with a raw os.close is red by MASKED. Each vector is also run under the flips R (the
    pre-P1 reclose body), P and F (a probe of the released number), and the helpers' own vectors (V1, V2) run too.
    base holds site/real.txt, the symlinks site/final-link.txt and parent-link, and no site/absent.txt or
    absent-dir. Returns (failures, runs); a descriptor census that cannot read a descriptor raises
    _close_selftest._StCensusError."""
    import _close_selftest  # noqa: PLC0415  self-test only
    ns = globals()

    def walk(parts, target):
        """open_dir(base, parts), the fault armed on the descriptor of the parent of the component `target`."""
        def call(fault):
            real_child = ns["_open_dir_child"]

            def child_spy(fd, part, flags, create):
                if part == target:
                    fault.arm(fd)
                return real_child(fd, part, flags, create)
            ns["_open_dir_child"] = child_spy
            try:
                open_dir(base, parts)
            finally:
                ns["_open_dir_child"] = real_child
        return call

    def beneath(parts, missing_ok):
        """_open_beneath(base, parts, missing_ok), the fault armed on the directory descriptor open_dir gives it."""
        def call(fault):
            real_open_dir = ns["open_dir"]

            def open_dir_spy(*args):
                return fault.arm(real_open_dir(*args))
            ns["open_dir"] = open_dir_spy
            try:
                _open_beneath(base, parts, missing_ok)
            finally:
                ns["open_dir"] = real_open_dir
        return call

    def build_error(exc):
        return type(exc) is BuildError

    # One in-flight exception that is no close error and no OSError, for the three vectors below that each need one
    # (a child open that raises it; a close that really closes and then raises it), so each still injects exactly
    # one close failure (the harness's one-fault rule, tools/_close_selftest.py _st_close_run).
    sent = _close_selftest._StSentinel("in flight in the walk or in _open_beneath")

    def child_raises(fault):
        """open_dir(base, ("site",)), the child open raising `sent` with the fault armed on its parent: the parent
        must be closed once, its close error dropped, and `sent` must reach the caller."""
        real_child = ns["_open_dir_child"]

        def child_spy(fd, part, flags, create):
            fault.arm(fd)
            raise sent
        ns["_open_dir_child"] = child_spy
        try:
            open_dir(base, ("site",))
        finally:
            ns["_open_dir_child"] = real_child

    def step_holds_child(fault):
        """open_dir(base, ("site",)), the parent's close in _open_dir_step really closing it and then raising `sent`,
        the fault armed on the child the step holds: the step's close of the child, made while `sent` is in flight,
        is the one injected close failure, and `sent` must reach the caller."""
        real_child, real_prop = ns["_open_dir_child"], ns["_close_fd_propagating"]
        parent = []

        def child_spy(fd, part, flags, create):
            parent.append(fd)
            return fault.arm(real_child(fd, part, flags, create))

        def prop_spy(fd):
            real_prop(fd)
            if parent and fd == parent[0]:
                parent.clear()
                raise sent
        ns["_open_dir_child"], ns["_close_fd_propagating"] = child_spy, prop_spy
        try:
            open_dir(base, ("site",))
        finally:
            ns["_open_dir_child"], ns["_close_fd_propagating"] = real_child, real_prop

    def beneath_holds_file(fault):
        """_open_beneath(base, ("site", "real.txt")), the close of its directory really closing it and then raising
        `sent`, the fault armed on the file's descriptor it holds (armed as os.open returns it beneath that
        directory; the os.open stand-in is put in place only once open_dir has returned, so its capability check,
        _confinement_available, sees the real os.open): the close of that descriptor, made while `sent` is in
        flight, is the one injected close failure, and `sent` must reach the caller."""
        real_open_dir, real_prop, real_open = ns["open_dir"], ns["_close_fd_propagating"], os.open
        held = []

        def open_spy(path, flags, *args, **kwargs):
            os.open = real_open
            fd = real_open(path, flags, *args, **kwargs)
            if held and kwargs.get("dir_fd") == held[0]:
                fault.arm(fd)
            return fd

        def open_dir_spy(*args):
            held.append(real_open_dir(*args))
            os.open = open_spy
            return held[0]

        def prop_spy(fd):
            real_prop(fd)
            if held and fd == held[0]:
                held.clear()
                raise sent
        ns["open_dir"], ns["_close_fd_propagating"] = open_dir_spy, prop_spy
        try:
            _open_beneath(base, ("site", "real.txt"))
        finally:
            ns["open_dir"], ns["_close_fd_propagating"], os.open = real_open_dir, real_prop, real_open

    vectors = (("open_dir: a component that is a file closes its parent while BuildError is raised", True, "ARPF",
                walk(("site", "real.txt"), "real.txt"), build_error),
               ("open_dir: a component that is a symlink closes its parent while BuildError is raised", True, "ARPF",
                walk(("parent-link",), "parent-link"), build_error),
               ("open_dir: a component that opens closes its parent on the normal path", False, "RPF",
                walk(("site",), "site"), None),
               ("open_dir: a missing component (create False) closes its parent on the normal path", False, "RPF",
                walk(("site", "absent-dir"), "absent-dir"), None),
               ("_open_beneath: a symlink at the final component closes its directory while the open's OSError is "
                "raised", True, "ARPF", beneath(("site", "final-link.txt"), False),
                lambda e: type(e) is OSError and e.errno == errno.ELOOP),
               ("_open_beneath: a missing final component (missing_ok False) closes its directory while "
                "FileNotFoundError is raised", True, "ARPF", beneath(("site", "absent.txt"), False),
                lambda e: type(e) is FileNotFoundError),
               ("_open_beneath: a final component that opens closes its directory on the normal path", False, "RPF",
                beneath(("site", "real.txt"), False), None),
               ("_open_beneath: a missing final component (missing_ok True) closes its directory on the normal path",
                False, "RPF", beneath(("site", "absent.txt"), True), None),
               ("open_dir: a child open that raises other than OSError closes its parent while that exception "
                "propagates", True, "ARPF", child_raises, lambda e: e is sent),
               ("open_dir: a parent close that raises closes the held child while that exception propagates", True,
                "ARPF", step_holds_child, lambda e: e is sent),
               ("_open_beneath: a directory close that raises closes the held file descriptor while that exception "
                "propagates", True, "ARPF", beneath_holds_file, lambda e: e is sent)
               ) + _close_selftest._st_helper_vectors(ns)
    return _close_selftest._st_close_check(ns, vectors)


def _confined_read_fd_vectors(base):
    """#378: the close vectors for the file's descriptor in read_confined and open_toml_confined, through the same
    harness as _close_vectors, each failing that descriptor's one close (armed as _open_beneath returns it).
    read_confined: a directory at the final component is BuildError raised in the body, closed in its finally while
    that BuildError unwinds, and the BuildError must reach the caller; a regular file is read and closed on the
    normal path, and the close error must raise. open_toml_confined: an fstat that fails (injected once) closes the
    descriptor in its except handler while BuildError is raised for it, and that BuildError must reach the caller;
    an fstat that raises an exception other than OSError (injected once) closes it while that exception propagates,
    and that exception must reach the caller (red by NOFIRE and LEAK without the handler that closes it);
    a directory at the final component, and a file over the bound (_over_bound replaced for the run), close it on
    the normal path before BuildError is raised, and the close error must raise. Each is also run under the flips R,
    P and F, and each with an exception in flight under A, so a site that closes with a raw os.close is red. base
    holds site/real.txt. Returns (failures, runs); a descriptor census that cannot read a descriptor raises
    _close_selftest._StCensusError. Its name holds no "close": the release-cut close sweep reads a call whose name
    does as a close of its first argument, so a second such call on base in self_test_main would read as a second
    close of base."""
    import _close_selftest  # noqa: PLC0415  self-test only
    ns = globals()
    # The exception other than OSError the fstat raises in the vector that needs one; no close error, so that vector
    # still injects exactly one close failure (the harness's one-fault rule).
    sent = _close_selftest._StSentinel("in flight from the fstat in open_toml_confined")

    def armed(run, fstat_fails=False, over_bound=False, fstat_raises=None):
        """run(), the fault armed on the descriptor _open_beneath returns; with fstat_fails, the first os.fstat of
        that descriptor raises EIO (later ones, a flip's probe among them, are the real call), and with fstat_raises
        it raises that exception instead; with over_bound, every size is over the bound."""
        def call(fault):
            real_beneath, real_bound, real_fstat = ns["_open_beneath"], ns["_over_bound"], os.fstat
            held = []

            def beneath_spy(*args):
                fd = real_beneath(*args)
                if fd is not None:
                    held.append(fault.arm(fd))
                return fd

            def fstat_spy(fd, *args, **kwargs):
                if held and fd == held[0]:
                    held.clear()
                    if fstat_raises is not None:
                        raise fstat_raises
                    raise OSError(errno.EIO, "self-test injected fstat failure")
                return real_fstat(fd, *args, **kwargs)
            ns["_open_beneath"] = beneath_spy
            if over_bound:
                ns["_over_bound"] = lambda size: True
            if fstat_fails or fstat_raises is not None:
                os.fstat = fstat_spy
            try:
                run()
            finally:
                ns["_open_beneath"], ns["_over_bound"], os.fstat = real_beneath, real_bound, real_fstat
        return call

    def build_error(exc):
        return type(exc) is BuildError

    vectors = (("read_confined: a directory at the final component closes its descriptor in the finally while "
                "BuildError unwinds", True, "ARPF", armed(lambda: read_confined(base, ("site",), "fixture")),
                build_error),
               ("read_confined: a regular file closes its descriptor on the normal path", False, "RPF",
                armed(lambda: read_confined(base, ("site", "real.txt"), "fixture")), None),
               ("open_toml_confined: an fstat that fails closes its descriptor while BuildError is raised for it",
                True, "ARPF", armed(lambda: open_toml_confined(base, ("site", "real.txt"), "fixture"),
                                    fstat_fails=True), build_error),
               ("open_toml_confined: an fstat that raises other than OSError closes its descriptor while that "
                "exception propagates", True, "ARPF",
                armed(lambda: open_toml_confined(base, ("site", "real.txt"), "fixture"), fstat_raises=sent),
                lambda e: e is sent),
               ("open_toml_confined: a directory at the final component closes its descriptor on the normal path",
                False, "RPF", armed(lambda: open_toml_confined(base, ("site",), "fixture")), None),
               ("open_toml_confined: a file over the bound closes its descriptor on the normal path", False, "RPF",
                armed(lambda: open_toml_confined(base, ("site", "real.txt"), "fixture"), over_bound=True), None))
    return _close_selftest._st_close_check(ns, vectors)


def self_test_main():
    import tempfile  # noqa: PLC0415  self-test only
    failures = []

    # Strict JSON: a repeated object key is refused (new), at the top level and nested, and the flip shows the
    # row fails without the object_pairs_hook.
    for text in ('{"plugins": [], "plugins": []}', '{"plugins": [{"name": "a", "name": "b"}]}'):
        if _refused(strict_json, text) is None:
            failures.append("strict_json accepted a repeated object key: {}".format(text))
    if strict_json('{"a": 1, "b": {"a": 2}}') != {"a": 1, "b": {"a": 2}}:
        failures.append("strict_json changed an object with one key per object")
    raw_dup = b'{"name": "m", "plugins": [{"name": "aiqt", "source": "./plugin/aiqt"}], ' \
              b'"plugins": [{"name": "x", "source": "./x"}]}'
    if _refused(parse_repo_marketplace, raw_dup) is None:
        failures.append("parse_repo_marketplace accepted a repeated plugins key")
    check("json/duplicate-key-refused")

    with _Flipped("_refuse_duplicate_keys", _keep_last_value):
        flipped = _refused(strict_json, '{"plugins": [], "plugins": [1]}')
    if flipped is not None:
        failures.append("flip duplicate-keys: with the hook switched off the row still refuses ({})".format(flipped))
    if _refused(strict_json, '{"plugins": [], "plugins": [1]}') is None:
        failures.append("flip duplicate-keys: after the flip strict_json accepts a repeated key (the hook is missing "
                        "from strict_json, or was not restored)")
    check("json/duplicate-key-flip-fails-without-change")

    # NaN, Infinity, an overflowing number literal and a lone surrogate stay refused.
    for text in ('{"v": NaN}', '[NaN]'):
        if _refused(strict_json, text) is None:
            failures.append("strict_json accepted {}".format(text))
    check("json/nan-refused")
    for text in ('{"v": Infinity}', '{"v": -Infinity}'):
        if _refused(strict_json, text) is None:
            failures.append("strict_json accepted {}".format(text))
    check("json/infinity-refused")
    for text in ('{"v": 1e999}', '{"v": -1e999}', '[1.5e400]'):
        if _refused(strict_json, text) is None:
            failures.append("strict_json accepted the overflowing literal {}".format(text))
    if strict_json('{"v": 1.5e300}') != {"v": 1.5e300}:
        failures.append("strict_json refused a finite number literal")
    check("json/overflow-refused")
    for text in ('{"v": "\\ud800"}', '{"\\udfff": 1}', '["a", ["\\ud83d"]]'):
        if _refused(strict_json, text) is None:
            failures.append("strict_json accepted a lone surrogate: {}".format(text))
    if strict_json('{"v": "\\ud83d\\ude00"}') != {"v": "\U0001F600"}:
        failures.append("strict_json refused a surrogate pair")
    # When several strings hold one, the message names the first in document order (a key before its value, an
    # earlier member before a later one, an outer string before a later nested one).
    for text, first in (('["\\ud800a", "\\udc00b"]', "\ud800a"), ('{"\\ud800k": "\\udc00v"}', "\ud800k"),
                        ('{"k": "\\udc00v", "\\ud801k2": 1}', "\udc00v"), ('["\\ud800a", ["\\udc00b"]]', "\ud800a"),
                        ('[["\\ud800a"], "\\udc00b"]', "\ud800a")):
        msg = _refused(strict_json, text)
        if msg is None or repr(first) not in msg:
            failures.append("strict_json on {} named {}, not the first lone surrogate {!r}".format(text, msg, first))
    check("json/lone-surrogate-refused")

    # JSON nested deeper than json.loads can parse is ValueError from strict_json (json.loads raises RecursionError),
    # and so BuildError from parse_repo_marketplace, which catches ValueError only.
    deep = "[" * _DEEP_JSON + "]" * _DEEP_JSON
    got = _outcome(strict_json, deep)
    if got != "ValueError":
        failures.append("strict_json on JSON nested {} deep: {}, not ValueError".format(_DEEP_JSON, got))
    got = _outcome(parse_repo_marketplace, deep.encode("ascii"))
    if got != "BuildError":
        failures.append("parse_repo_marketplace on JSON nested {} deep: {}, not BuildError".format(_DEEP_JSON, got))
    check("json/deep-nesting-is-valueerror")

    # Confined reads: a symlink at the final or a parent component, a FIFO and an oversized file each fail closed
    # (BuildError, exit 2), never read as absent or empty, with missing_ok False or True.
    with tempfile.TemporaryDirectory(prefix="aiqt-plugin-release-model-selftest-") as tmp:
        base = Path(tmp) / "root"
        (base / "site").mkdir(parents=True)
        (base / "site" / "real.txt").write_bytes(b"x\n")
        (base / "outside").mkdir()
        (base / "outside" / "target.txt").write_bytes(b"outside\n")
        try:
            os.symlink(base / "site" / "real.txt", base / "site" / "final-link.txt")
            os.symlink(base / "outside", base / "parent-link")
        except OSError as exc:
            failures.append("NOT RUN: cannot create a symlink fixture: {}".format(exc))
        if read_confined(base, ("site", "real.txt"), "fixture") != b"x\n":
            failures.append("a confined read of a regular file did not return its bytes")
        outcome = _read_outcome(sys.modules[__name__], base, ("site", "final-link.txt"))
        if outcome != "refused":
            failures.append("a symlink at the final component was not refused: {}".format(outcome))
        check("read/symlink-final-cannot-evaluate")
        outcome = _read_outcome(sys.modules[__name__], base, ("parent-link", "target.txt"))
        if outcome != "refused":
            failures.append("a symlink at a parent component was not refused: {}".format(outcome))
        check("read/symlink-parent-cannot-evaluate")
        try:
            os.mkfifo(base / "site" / "fifo")
        except (OSError, AttributeError) as exc:
            failures.append("NOT RUN: cannot create a FIFO fixture: {}".format(exc))
        outcome = _read_outcome(sys.modules[__name__], base, ("site", "fifo"))
        if outcome != "refused":
            failures.append("a FIFO was not refused: {}".format(outcome))
        check("read/fifo-cannot-evaluate")

        # A malformed final component, no component at all, or parts that are not a tuple (a list naming a real
        # file) is BuildError before any open: never opened through the / it holds (which would walk, and follow,
        # parent-link), never read as missing under missing_ok, never an uncaught ValueError (NUL) or IndexError
        # (empty tuple). No open or mkdir audit event is raised while it runs, so the refusal comes before any open.
        for parts in (("parent-link/target.txt",), (str(base / "outside" / "target.txt"),), ("site", ".."),
                      ("site", "."), ("site", ""), ("",), ("site", "a\0b"), ("site", "missing-dir/missing.txt"),
                      (), ["site", "real.txt"]):
            outcome, events = _audited(_read_outcome, sys.modules[__name__], base, parts)
            if outcome != "returned 'refused'" or events:
                failures.append("a malformed final component {!r} was not refused before any open: {}, audit "
                                "events {}".format(parts, outcome, events))
        check("read/malformed-final-component-cannot-evaluate")

        # open_dir, public, takes only a tuple of components: a one-pass iterator (which the component check would
        # spend, so the walk would open nothing and hand back the base, even past a symlinked component), a string
        # (walked one letter at a time, and with create made into one-letter directories), a set or a frozenset (an
        # uncaught TypeError with the base descriptor left open), a value that is not iterable at all (None, an
        # integer: an uncaught TypeError) or a list is BuildError before any open or mkdir, and no
        # descriptor is left open (the lowest free descriptor number is the same before and after), and no open or
        # mkdir audit event is raised while it runs. A tuple, the empty one included, still opens.
        def lowest_free_fd():
            probe = os.open(base, os.O_RDONLY | _O_CLOEXEC)
            os.close(probe)
            return probe

        def opened(parts, create):
            fd = open_dir(base, parts, create)
            if fd is not None:
                os.close(fd)
            return "a descriptor" if fd is not None else None
        for label, make, create in (("iter(('parent-link',))", lambda: iter(("parent-link",)), False),
                                    ("iter(('site',))", lambda: iter(("site",)), False),
                                    ("a generator of ('site',)", lambda: (p for p in ("site",)), False),
                                    ("the string 'site'", lambda: "site", False),
                                    ("the string 'zq' with create", lambda: "zq", True),
                                    ("the set {'site'}", lambda: {"site"}, False),
                                    ("the frozenset {'site'}", lambda: frozenset({"site"}), False),
                                    ("None", lambda: None, False),
                                    ("the integer 5", lambda: 5, False),
                                    ("the list ['site']", lambda: ["site"], False),
                                    ("the list ['zq'] with create", lambda: ["zq"], True)):
            before = lowest_free_fd()
            got, events = _audited(opened, make(), create)
            leaked = lowest_free_fd() != before
            if got != "BuildError" or leaked or events:
                failures.append("open_dir on {}: {}{}, audit events {}; it must be BuildError before any open or "
                                "mkdir with no descriptor left open".format(
                                    label, got, ", with a descriptor left open" if leaked else "", events))
        for made in ("z", "zq"):
            if (base / made).exists():
                failures.append("open_dir made the directory {} from parts that are not a tuple".format(made))
        for parts in (("site",), ()):
            got = _outcome(lambda p: os.close(open_dir(base, p)), parts)
            if got != "returned None":
                failures.append("open_dir on the tuple {!r}: {}, not a descriptor".format(parts, got))
        check("read/open-dir-refuses-non-tuple-parts")

        # A component UTF-8 or the file system encoding cannot encode (any lone surrogate: \ud800, which os.open
        # cannot encode under UTF-8, and \udc80 to \udcff, which surrogateescape turns into a byte that is not UTF-8),
        # at the final component or above it, is BuildError from read_confined (missing_ok False and True),
        # open_toml_confined and open_dir (create False and True) before any open: never an uncaught
        # UnicodeEncodeError from os.open, no descriptor left open (open_dir's base descriptor included), no open or
        # mkdir audit event while it runs (so the base is not opened and closed again before the refusal), no
        # directory made whose name is not UTF-8, and a message that can be written as UTF-8.
        control = _audited(lambda: os.close(os.open(base, os.O_RDONLY | _O_CLOEXEC)))
        if control != ("returned None", ["open"]):
            failures.append("the open audit control (one os.open of the base) gave {}, not one open event, so the "
                            "row cannot show that a refusal comes before any open".format(control))
        for parts in (("\ud800",), ("site", "\ud800"), ("\udfff", "real.txt"), ("site", "a\ud83db"), ("\udc80",),
                      ("site", "a\udcffb"), ("\udc80", "real.txt")):
            before = lowest_free_fd()
            outcome, events = _audited(_read_outcome, sys.modules[__name__], base, parts)
            leaked = lowest_free_fd() != before
            if outcome != "returned 'refused'" or leaked or events:
                failures.append("an unencodable component {!r} in a confined read: {}{}{}; it must be refused before "
                                "any open, with no descriptor left open".format(
                                    parts, outcome, ", a descriptor left open" if leaked else "",
                                    ", after {}".format(", ".join(events)) if events else ""))
            # The refusal's message shows the component escaped, so a caller can write it as UTF-8.
            for fn in (read_confined, open_toml_confined):
                msg = _refused(fn, base, parts, "fixture")
                if msg is not None and _outcome(msg.encode, "utf-8").startswith("ValueError"):
                    failures.append("{} on the unencodable {!r}: its message cannot be written as UTF-8".format(
                        fn.__name__, parts))
            for create in (False, True):
                before = lowest_free_fd()
                got, events = _audited(open_dir, base, parts, create)
                leaked = lowest_free_fd() != before
                if got != "BuildError" or leaked or events:
                    failures.append("open_dir on the unencodable {!r} (create={}): {}{}{}; it must be BuildError "
                                    "before any open or mkdir, with no descriptor left open".format(
                                        parts, create, got, ", a descriptor left open" if leaked else "",
                                        ", after {}".format(", ".join(events)) if events else ""))
        for top in (base, base / "site"):
            for raw in os.listdir(os.fsencode(top)):
                if _outcome(raw.decode, "utf-8").startswith("ValueError"):
                    failures.append("open_dir with create made {!r} under {}, a name that is not UTF-8".format(
                        raw, top.name))
        check("read/unencodable-component-cannot-evaluate")

        # A base os.open cannot take as a path (a NUL byte, in a str, bytes or Path base, or a character the file
        # system encoding cannot encode) is BuildError from open_dir (create False and True, with and without
        # components), read_confined (missing_ok False and True), open_toml_confined, read_tree_version,
        # release_state and load_releases: never an uncaught ValueError or UnicodeEncodeError, no descriptor left
        # open, and a message with no NUL byte that can be written as UTF-8. So is a missing base that os.open takes
        # but whose str form UTF-8 cannot encode (\udc80, the surrogateescape form of a non-UTF-8 byte): the open
        # fails (ENOENT), and the message shows the base escaped (_shown_path).
        bad_bases = [str(base) + "\0", os.fsencode(str(base)) + b"\0", base / "a\0b"]
        if _outcome(os.fsencode, "\ud800").startswith("returned "):
            failures.append("NOT RUN: the file system encoding {} encodes \\ud800, so no unencodable base".format(
                sys.getfilesystemencoding()))
        else:
            bad_bases.append(str(base / "\ud800"))
        if not _outcome(os.fsencode, "\udc80").startswith("returned "):
            failures.append("NOT RUN: the file system encoding {} cannot encode \\udc80, so no missing base that "
                            "os.open takes holds one".format(sys.getfilesystemencoding()))
        else:
            bad_bases.append(str(base / "missing-\udc80"))
        for bad in bad_bases:
            for label, fn, args in (("open_dir", open_dir, (bad, ())), ("open_dir", open_dir, (bad, ("site",))),
                                    ("open_dir with create", open_dir, (bad, ("made-from-bad-base",), True)),
                                    ("read_confined", read_confined, (bad, ("site", "real.txt"), "fixture")),
                                    ("read_confined with missing_ok", read_confined,
                                     (bad, ("site", "real.txt"), "fixture", True)),
                                    ("open_toml_confined", open_toml_confined, (bad, ("site", "real.txt"), "fixture")),
                                    ("read_tree_version", read_tree_version, (bad,)),
                                    ("release_state", release_state, (bad,)), ("load_releases", load_releases, (bad,))):
                before = lowest_free_fd()
                try:
                    value = fn(*args)
                except BuildError as exc:
                    got = "BuildError"
                    if "\0" in str(exc) or _outcome(str(exc).encode, "utf-8").startswith("ValueError"):
                        got = "BuildError with a message that holds a NUL byte or cannot be written as UTF-8"
                except Exception as exc:  # noqa: BLE001  the row reports any other exception as its failure
                    got = "raised {} ({})".format(type(exc).__name__, ascii(str(exc))[:80])
                else:
                    got = "returned {}".format(type(value).__name__)
                    if label.startswith("open") and isinstance(value, int):
                        os.close(value)
                leaked = lowest_free_fd() != before
                if got != "BuildError" or leaked:
                    failures.append("{} on the base {}: {}{}; it must be BuildError with no descriptor left "
                                    "open".format(label, ascii(bad), got, ", a descriptor left open" if leaked
                                                  else ""))
        if (base / "made-from-bad-base").exists():
            failures.append("open_dir with create on a base it cannot open made a directory under the fixture root")
        check("read/invalid-base-cannot-evaluate")

        # A directory at the final component is BuildError, not IsADirectoryError, and it is refused by fstat before
        # any read (the reader is never called). Without the regular-file check a read of the directory still fails
        # (EISDIR, which read_confined reports as BuildError), but only once the reader has been called.
        real_reader, calls = _read_at_most, []

        def counting_reader(fd, limit):
            calls.append(limit)
            return real_reader(fd, limit)
        for parts in (("site",), ("outside",)):
            calls.clear()
            with _Flipped("_read_at_most", counting_reader):
                outcome = _read_outcome(sys.modules[__name__], base, parts)
            if outcome != "refused" or calls:
                failures.append("a directory at the final component {!r} was {} after {} read call(s); it must be "
                                "refused before any read".format(parts, outcome, len(calls)))
        # The same through the readers of named inputs: a directory at VERSION or changelog.toml is BuildError from
        # read_tree_version, release_state and load_releases, never IsADirectoryError (which os.fdopen or open of a
        # directory descriptor raises) and never read as absent.
        dir_tree = Path(tmp) / "dir-tree"
        (dir_tree / "VERSION").mkdir(parents=True)
        (dir_tree / "changelog.toml").mkdir()
        for fn in (read_tree_version, release_state, load_releases):
            got = _outcome(fn, dir_tree)
            if got != "BuildError":
                failures.append("{} on a directory at its input: {}, not BuildError".format(fn.__name__, got))
        check("read/directory-final-cannot-evaluate")

        # The positive halves of the confined reads: with missing_ok a missing final component, or a missing
        # directory above it, is None (a missing input the caller names), while without missing_ok it is BuildError;
        # open_dir without create gives None for a missing component, and with create makes each missing one
        # (beneath its parent's handle) and gives a descriptor of the new directory.
        for parts in (("site", "absent.txt"), ("absent-dir", "absent.txt")):
            got = (_outcome(read_confined, base, parts, "fixture", True),
                   _outcome(read_confined, base, parts, "fixture", False))
            if got != ("returned None", "BuildError"):
                failures.append("read_confined of the missing {!r} with missing_ok True and False gave {}, not None "
                                "and BuildError".format(parts, got))
        if _outcome(open_dir, base, ("absent-dir", "deeper")) != "returned None":
            failures.append("open_dir without create did not give None for a missing component")
        if (base / "absent-dir").exists():
            failures.append("open_dir without create made a directory")
        try:
            made = open_dir(base, ("made", "deeper"), True)
        except Exception as exc:  # noqa: BLE001  the row reports any exception as its failure
            failures.append("open_dir with create raised {} ({})".format(type(exc).__name__, exc))
        else:
            same = made is not None and os.path.samestat(os.fstat(made), os.stat(base / "made" / "deeper"))
            if made is not None:
                os.close(made)
            if not same or not (base / "made" / "deeper").is_dir():
                failures.append("open_dir with create did not make made/deeper and give a descriptor of it")
        check("read/missing-ok-none-and-create-makes")

        # #378: a failing close of a descriptor in open_dir's walk or in _open_beneath (a directory's, or the file's
        # that _open_beneath holds) never replaces the
        # error in flight there, propagates on the normal path, closes no number twice and leaves no descriptor
        # open (_close_vectors, through the shared harness tools/_close_selftest.py; each vector is red under the
        # harness's flips). A descriptor census that cannot read a descriptor is cannot-evaluate (exit 2).
        import _close_selftest  # noqa: PLC0415  self-test only
        try:
            close_failures, close_runs = _close_vectors(base)
        except _close_selftest._StCensusError as exc:
            print("SELF-TEST ERROR: the #378 close vectors cannot evaluate: {}".format(exc), file=sys.stderr)
            return 2
        failures += ["#378 close vector {}".format(f) for f in close_failures]
        if close_runs < 1:
            failures.append("#378 close vectors: no run")
        check("read/close-vectors-open-dir-and-open-beneath")

        # #378: the same for the file's descriptor in read_confined and open_toml_confined (_confined_read_fd_vectors).
        try:
            close_failures, close_runs = _confined_read_fd_vectors(base)
        except _close_selftest._StCensusError as exc:
            print("SELF-TEST ERROR: the #378 read close vectors cannot evaluate: {}".format(exc), file=sys.stderr)
            return 2
        failures += ["#378 read close vector {}".format(f) for f in close_failures]
        if close_runs < 1:
            failures.append("#378 read close vectors: no run")
        check("read/close-vectors-read-confined-and-open-toml-confined")

        _sparse_file(base / "site" / "at-bound.bin", MAX_READ_BYTES)
        data = read_confined(base, ("site", "at-bound.bin"), "fixture")
        if data is None or len(data) != MAX_READ_BYTES:
            failures.append("a file of exactly MAX_READ_BYTES was not read whole")
        _sparse_file(base / "site" / "oversized.bin", MAX_READ_BYTES + 1)
        outcome = _read_outcome(sys.modules[__name__], base, ("site", "oversized.bin"))
        if outcome != "refused":
            failures.append("a file of MAX_READ_BYTES + 1 bytes was not refused: {}".format(outcome))
        check("read/oversized-cannot-evaluate")

        # The fstat bound on its own: an oversized file is refused before any byte of it is read (the reader is
        # never called). Without the fstat check the post-read check still refuses it, but only after reading it.
        calls.clear()
        with _Flipped("_read_at_most", counting_reader):
            outcome = _read_outcome(sys.modules[__name__], base, ("site", "oversized.bin"))
        if outcome != "refused" or calls:
            failures.append("the fstat bound: an oversized file was {} after {} read call(s); it must be refused "
                            "before any read".format(outcome, len(calls)))
        check("read/oversized-fstat-bound-reads-nothing")

        # The post-read bound on its own: a file of 4 bytes at the fstat that grows to MAX_READ_BYTES + 1 before the
        # read (the reader grows it, then reads it as read_confined does) is refused. load_toml's route is judged by
        # fstat only (disclosed in open_toml_confined), so the row reads through read_confined.
        grows = base / "site" / "grows.bin"

        def growing_reader(fd, limit):
            calls.append(limit)
            with open(grows, "r+b") as fh:
                fh.truncate(MAX_READ_BYTES + 1)
            return real_reader(fd, limit)
        for missing_ok in (False, True):
            grows.write_bytes(b"tiny")
            calls.clear()
            with _Flipped("_read_at_most", growing_reader):
                got = _outcome(read_confined, base, ("site", "grows.bin"), "fixture", missing_ok)
            if got != "BuildError" or not calls:
                failures.append("the post-read bound: a file that grew past the bound after the fstat gave {} "
                                "(missing_ok={}, {} read call(s)), not BuildError".format(got, missing_ok, len(calls)))
        check("read/oversized-growth-bound-cannot-evaluate")

        # With the bound switched off, read_confined returns the whole oversized file, MAX_READ_BYTES + 1 bytes: not
        # merely something other than a refusal (another exception, a short read and None each fail the row).
        with _Flipped("_over_bound", _never_over_bound):
            outcome = _read_outcome(sys.modules[__name__], base, ("site", "oversized.bin"))
        if outcome != "read_confined(missing_ok=False) returned {} bytes".format(MAX_READ_BYTES + 1):
            failures.append("flip size-bound: with the bound switched off the oversized file gave {}, not "
                            "MAX_READ_BYTES + 1 bytes from read_confined".format(outcome))
        if _read_outcome(sys.modules[__name__], base, ("site", "oversized.bin")) != "refused":
            failures.append("flip size-bound: after the flip the oversized file is not refused (the bound is "
                            "missing, or was not restored)")
        check("read/oversized-flip-fails-without-change")

        # A platform without O_NONBLOCK: neither this module nor the tools module it imports reads an optional open
        # flag as an attribute of any object, imports it by name, reads it by a getattr with no default or by a
        # subscript of its name (an AttributeError, ImportError or KeyError at import there; judged on the files'
        # syntax trees by _plain_flag_reads, a lint of source shape, since the row cannot remove the flag
        # from this platform's os module), and with _O_NONBLOCK None, as getattr leaves it there, every confined
        # read refuses a regular file (exit 2).
        here = Path(__file__).resolve().parent
        for name in _IMPORT_CLOSURE:
            plain = _plain_flag_reads((here / name).read_text(encoding="utf-8"))
            if plain:
                failures.append("tools/{} reads an optional open flag as an attribute, by an import of its name, by "
                                "a getattr with no default or by a subscript of its name (AttributeError, ImportError "
                                "or KeyError at import on a platform without it) at line(s) {}".format(name, plain))
        # The lint itself: each form that raises at import without the flag is counted, and a getattr with a
        # default is not.
        for snippet, want in (('import os\nx = getattr(os, "O_NONBLOCK")\n', [2]),
                              ('import os\nx = os.__dict__["O_NOFOLLOW"]\n', [2]),
                              ('import os\nx = vars(os)["O_DIRECTORY"]\n', [2]),
                              ('import os\nx = os.O_CLOEXEC\n', [2]),
                              ('from os import O_NONBLOCK\n', [1]),
                              ('import os\nx = getattr(os, "O_NONBLOCK", None)\n', []),
                              ('import os\nx = getattr(os, "O_RDONLY")\ny = {"O_NONBLOCK": 1}\n', [])):
            got_lines = _plain_flag_reads(snippet)
            if got_lines != want:
                failures.append("the optional-flag lint gave line(s) {} for {!r}, not {}".format(
                    got_lines, snippet, want))
        with _Flipped("_O_NONBLOCK", None):
            outcome = _read_outcome(sys.modules[__name__], base, ("site", "real.txt"))
        if outcome != "refused":
            failures.append("without O_NONBLOCK a confined read was not refused: {}".format(outcome))
        check("read/no-nonblock-platform-cannot-evaluate")

        # plugin_root_link_problem judges rel with name_problem before any lstat, so `..`, an absolute path, an
        # empty component, a NUL byte or another control character, a backslash, a colon or a name that is not ASCII
        # is a reason, never examined (and never an uncaught ValueError): os.lstat is not called while it runs.
        real_lstat, lstats = os.lstat, []

        def lstat_spy(*args, **kwargs):
            lstats.append(args[:1])
            return real_lstat(*args, **kwargs)
        os.lstat = lstat_spy
        try:
            for rel in ("../outside", "site/../outside", str(base / "outside"), "site//real.txt", "a\0b", None,
                        "site\\real.txt", "site:real.txt", "site/a\x01b", "site/a\x7fb", "site/caf\xe9"):
                got = _outcome(plugin_root_link_problem, base, rel)
                if not got.startswith("returned ") or got == "returned None":
                    failures.append("plugin_root_link_problem({!r}) gave {}, not a reason".format(rel, got))
        finally:
            os.lstat = real_lstat
        if lstats:
            failures.append("plugin_root_link_problem called os.lstat on {} before refusing a name name_problem "
                            "refuses".format(lstats[:3]))
        if _outcome(plugin_root_link_problem, base, "site") != "returned None":
            failures.append("plugin_root_link_problem refused a real directory inside root")
        check("link/plugin-root-name-problem-first")

        # The root load_repo_marketplace and plugin_root_link_problem take is a str, bytes or os.PathLike path, as
        # open_dir takes: a bytes root reads the same marketplace and gives the same plugin roots as its str and
        # Path forms (never a TypeError after the read), and every refusal stays a refusal with it (a symlinked
        # plugin root, a symlink and a file above a plugin root). A root os.lstat cannot take (a NUL byte, or a
        # character the file system encoding cannot encode) is BuildError, never an uncaught ValueError, and so is an
        # empty root ("" or b"", as open_dir refuses it), never read as the current directory.
        mp_root = Path(tmp) / "mp-root"
        for rel in ("plugin/aiqt", "plugin/aiqt-hooks"):
            (mp_root / rel).mkdir(parents=True)
        (mp_root / ".claude-plugin").mkdir()
        (mp_root / ".claude-plugin" / "marketplace.json").write_text(json.dumps(
            {"name": "fixture", "plugins": [{"name": "aiqt", "source": "./plugin/aiqt"},
                                            {"name": "aiqt-hooks", "source": "./plugin/aiqt-hooks/"}]}),
            encoding="utf-8")
        roots = [("Path", mp_root), ("str", str(mp_root)), ("bytes", os.fsencode(str(mp_root)))]
        want = "returned [('aiqt', 'plugin/aiqt'), ('aiqt-hooks', 'plugin/aiqt-hooks')]"
        for label, root in roots:
            got = _outcome(lambda r: plugin_roots(load_repo_marketplace(r)), root)
            if got != want:
                failures.append("load_repo_marketplace with a {} root gave {}, not both plugin roots".format(
                    label, got))
        for label, root in [("str", str(base)), ("bytes", os.fsencode(str(base)))]:
            for rel, reason in (("parent-link", "returned 'parent-link is a symlink'"),
                                ("parent-link/target.txt", "returned 'parent-link is a symlink'"),
                                ("site/real.txt/x", "returned 'site/real.txt is not a directory'"),
                                ("site", "returned None")):
                got = _outcome(plugin_root_link_problem, root, rel)
                if got != reason:
                    failures.append("plugin_root_link_problem({!r}) with a {} root gave {}, not {}".format(
                        rel, label, got, reason))
        try:
            os.symlink(base / "outside", mp_root / "plugin" / "aiqt-hooks-link")
        except OSError as exc:
            failures.append("NOT RUN: cannot create a symlinked plugin root fixture: {}".format(exc))
        (mp_root / ".claude-plugin" / "marketplace.json").write_text(json.dumps(
            {"name": "fixture", "plugins": [{"name": "aiqt-hooks", "source": "./plugin/aiqt-hooks-link"}]}),
            encoding="utf-8")
        for label, root in roots:
            got = _outcome(load_repo_marketplace, root)
            if got != "BuildError":
                failures.append("load_repo_marketplace with a {} root and a symlinked plugin root gave {}, not "
                                "BuildError".format(label, got))
        bad_roots = [str(base) + "\0", os.fsencode(str(base)) + b"\0", "", b""]
        if not _outcome(os.fsencode, "\ud800").startswith("returned "):
            bad_roots.append(str(base / "\ud800"))
        for root in bad_roots:
            got = _outcome(plugin_root_link_problem, root, "site")
            if got != "BuildError":
                failures.append("plugin_root_link_problem with the root {} gave {}, not BuildError".format(
                    ascii(root), got))
        check("link/plugin-root-bytes-root-same-as-str")

        # open_toml_confined hands back a descriptor (an integer, never a path) of a regular file, which load_toml
        # reads and closes: no descriptor is left open (the lowest free descriptor number is the same after).
        (base / "site" / "ok.toml").write_text('k = "v"\n', encoding="utf-8")
        handed = []

        def toml_table():
            fd = open_toml_confined(base, ("site", "ok.toml"), "fixture")
            try:
                handed.append(type(fd) is int and stat.S_ISREG(os.fstat(fd).st_mode))
            except BaseException:
                os.close(fd)
                raise
            return load_toml(fd)
        before = lowest_free_fd()
        got = _outcome(toml_table)
        leaked = lowest_free_fd() != before
        if got != "returned {'k': 'v'}" or handed != [True] or leaked:
            failures.append("load_toml of open_toml_confined on a regular TOML file gave {}{}{}, not its table from "
                            "a regular file's descriptor, closed".format(
                                got, "" if handed == [True] else ", not a regular file's descriptor",
                                ", with a descriptor left open" if leaked else ""))
        check("read/open-toml-confined-returns-regular-file")

        # load_releases reads changelog.toml beneath directory handles and parses it with parse_releases; an empty
        # [[release]] array, a file that is not TOML, a symlinked changelog.toml and a missing one are BuildError.
        tree = Path(tmp) / "tree"
        tree.mkdir()
        log = tree / "changelog.toml"
        log.write_text('[[release]]\nversion = "1.1.0"\n\n[[release]]\nversion = "1.1.1"\n\n[release.artifacts]\n'
                       '"site/downloads/aiqt-plugin-1.1.1.zip" = "sha256:' + "c" * 64 + '"\n', encoding="utf-8")
        want = [("1.1.0", None), ("1.1.1", {"site/downloads/aiqt-plugin-1.1.1.zip": "sha256:" + "c" * 64})]
        try:
            got = load_releases(tree)
        except Exception as exc:  # noqa: BLE001  the row reports any exception as its failure
            got = "raised {} ({})".format(type(exc).__name__, str(exc)[:80])
        if got != want:
            failures.append("load_releases on a two-release changelog.toml gave {!r}, not {!r}".format(got, want))
        for label, text in (("an empty [[release]] array", 'title = "C"\nrelease = []\n'),
                            ("no [[release]] array", 'title = "C"\n'), ("text that is not TOML", "[[release]\n")):
            log.write_text(text, encoding="utf-8")
            got = _outcome(load_releases, tree)
            if got != "BuildError":
                failures.append("load_releases on {}: {}, not BuildError".format(label, got))
        linked = Path(tmp) / "linked"
        linked.mkdir()
        log.write_text('[[release]]\nversion = "1.1.0"\n', encoding="utf-8")
        try:
            os.symlink(log, linked / "changelog.toml")
        except OSError as exc:
            failures.append("NOT RUN: cannot create a symlink fixture: {}".format(exc))
        for label, where in (("a symlinked changelog.toml", linked), ("a missing changelog.toml", base)):
            got = _outcome(load_releases, where)
            if got != "BuildError":
                failures.append("load_releases on {}: {}, not BuildError".format(label, got))
        check("record/load-releases-reads-changelog")

        # read_tree_version gives (X.Y.Z, is_dev) for VERSION holding X.Y.Z or X.Y.Z-dev and one newline, and
        # release_state the version only for a release (not -dev) at or above PACKAGING_FIRST_VERSION; any other
        # VERSION, and a missing one, is BuildError from both.
        for text, want_pair, want_state in ((b"1.1.1\n", ("1.1.1", False), "1.1.1"),
                                            (b"1.2.0\n", ("1.2.0", False), "1.2.0"),
                                            (b"1.1.1-dev\n", ("1.1.1", True), None),
                                            (b"1.1.0\n", ("1.1.0", False), None),
                                            (b"1.0.6\n", ("1.0.6", False), None)):
            (tree / "VERSION").write_bytes(text)
            got = (_outcome(read_tree_version, tree), _outcome(release_state, tree))
            if got != ("returned {!r}".format(want_pair), "returned {!r}".format(want_state)):
                failures.append("VERSION {!r}: read_tree_version and release_state gave {}, not {}".format(
                    text, got, (want_pair, want_state)))
        for text in (b"1.1.1", b"1.1.1\n\n", b"1.1.1\r\n", b"01.1.1\n", b"1.1.1-rc\n", b"v1.1.1\n", b"\xff\n", b"",
                     "1.1.1é\n".encode("utf-8")):
            (tree / "VERSION").write_bytes(text)
            got = (_outcome(read_tree_version, tree), _outcome(release_state, tree))
            if got != ("BuildError", "BuildError"):
                failures.append("VERSION {!r}: read_tree_version and release_state gave {}, not BuildError".format(
                    text, got))
        got = (_outcome(read_tree_version, base), _outcome(release_state, base))
        if got != ("BuildError", "BuildError"):
            failures.append("a missing VERSION: read_tree_version and release_state gave {}, not BuildError".format(
                got))
        check("version/tree-version-and-release-state")

    # recorded_archives (and so recorded_plugins) refuses an entry that is not a (version, artifacts) pair, such as
    # check_artifact_checksums.extract_releases' dicts, and a version that is not X.Y.Z, instead of reading them as
    # unarmed and returning an empty map.
    hx_a, hx_b = "a" * 64, "b" * 64
    arts = {"site/downloads/aiqt-plugin-1.1.1.zip": "sha256:" + hx_a,
            "site/downloads/aiqt-skill-1.1.1.zip": "sha256:" + hx_b}
    clean = [("1.1.0", None), ("1.1.1", arts)]
    if recorded_archives(clean) != {"aiqt-plugin-1.1.1.zip": ("1.1.1", hx_a)} \
            or recorded_plugins(clean, "1.1.1") != ("aiqt",):
        failures.append("recorded_archives or recorded_plugins changed a clean record")
    for bad in ([{"version": "1.1.1", "artifacts": arts}], [("1.1.1", arts, "extra")], [["1.1.1", arts]]):
        for fn in (recorded_archives, recorded_plugins):
            got = _outcome(fn, bad) if fn is recorded_archives else _outcome(fn, bad, "1.1.1")
            if got != "BuildError":
                failures.append("{} on the entry {!r}: {}, not BuildError".format(fn.__name__, bad[0], got))
    check("record/archives-refuse-non-pair")
    for bad in ([("1.1.1-dev", arts)], [(None, arts)], [("01.1.1", None)], [("1.1.1", ["not", "a", "table"])]):
        for fn in (recorded_archives, recorded_plugins):
            got = _outcome(fn, bad) if fn is recorded_archives else _outcome(fn, bad, "1.1.1")
            if got != "BuildError":
                failures.append("{} on the entry {!r}: {}, not BuildError".format(fn.__name__, bad[0], got))
    check("record/archives-refuse-non-semver")

    # A one-pass iterator of pairs is refused (BuildError), never spent by the shape check and then read as no
    # release (an empty map), even when it holds a refused digest; a tuple of the same pairs reads as the list does.
    bad_digest = [("1.1.1", {"site/downloads/aiqt-plugin-1.1.1.zip": "sha256:" + "A" * 64})]
    for label, make in (("iter(clean)", lambda: iter(clean)), ("a generator of clean", lambda: (e for e in clean)),
                        ("iter(bad digest)", lambda: iter(bad_digest))):
        for fn in (recorded_archives, recorded_plugins):
            got = _outcome(fn, make()) if fn is recorded_archives else _outcome(fn, make(), "1.1.1")
            if got != "BuildError":
                failures.append("{} on {}: {}, not BuildError".format(fn.__name__, label, got))
    if recorded_archives(tuple(clean)) != recorded_archives(clean):
        failures.append("recorded_archives read a tuple of pairs differently from the list")
    check("record/archives-refuse-one-pass-iterator")

    # A version that two entries of a list or tuple passed directly hold is BuildError from recorded_archives and
    # recorded_plugins, as parse_releases refuses a repeated [[release]]: the second pair never replaces the first
    # one's digest unseen. A repeat with the same table, with one table missing, or below the threshold is refused
    # the same way.
    once_key = "site/downloads/aiqt-plugin-1.1.1.zip"
    twice = [("1.1.1", {once_key: "sha256:" + hx_a}), ("1.1.1", {once_key: "sha256:" + hx_b})]
    for label, record in (("a list repeating 1.1.1 with two digests", twice),
                          ("a tuple repeating 1.1.1 with two digests", tuple(twice)),
                          ("a list repeating 1.1.1 with one artifacts table", [("1.1.1", arts), ("1.1.1", None)]),
                          ("a list repeating 1.1.1 with the same table",
                           [("1.1.0", None), ("1.1.1", arts), ("1.2.0", None), ("1.1.1", arts)]),
                          ("a list repeating 1.1.0, below the threshold", [("1.1.0", None), ("1.1.0", None)])):
        for fn in (recorded_archives, recorded_plugins):
            got = _outcome(fn, record) if fn is recorded_archives else _outcome(fn, record, "1.1.1")
            if got != "BuildError":
                failures.append("{} on {}: {}, not BuildError".format(fn.__name__, label, got))
    check("record/archives-refuse-repeated-release")

    # An armed release's plugin archive or own skill zip recorded with a value other than sha256 and 64 lowercase
    # hex, a plugin archive of another release and a skill zip of another release are BuildError from
    # recorded_archives and recorded_plugins (as a list, not only through the one-pass iterator guard above).
    # recorded_archives does not judge the values of a release below the packaging threshold, even one with an
    # artifacts table (which check_artifact_checksums counts as armed at any version, check_ratchet).
    # The skill zip is aiqt-skill-<V>.zip; a key in the earlier spelling aiqt-<V>.zip, of this release (with a good
    # digest) or of another, is refused whatever its value, as gen_skill names a stale zip of either spelling.
    plugin_key, skill_key = "site/downloads/aiqt-plugin-1.1.1.zip", "site/downloads/aiqt-skill-1.1.1.zip"
    for label, record in (("an upper-case plugin digest", [("1.1.1", {plugin_key: "sha256:" + "A" * 64})]),
                          ("a plugin digest without sha256:", [("1.1.1", {plugin_key: hx_a})]),
                          ("a short plugin digest", [("1.1.1", {plugin_key: "sha256:" + hx_a[:63]})]),
                          ("a plugin digest that is not a string", [("1.1.1", {plugin_key: 7})]),
                          ("an upper-case skill zip digest", [("1.1.1", {skill_key: "sha256:" + "B" * 64})]),
                          ("a skill zip digest that is not a string", [("1.1.1", {skill_key: None})]),
                          ("a plugin archive of another release",
                           [("1.1.1", {"site/downloads/aiqt-plugin-1.1.0.zip": "sha256:" + hx_a})]),
                          ("a skill zip of another release",
                           [("1.1.1", {"site/downloads/aiqt-skill-1.1.0.zip": "sha256:" + hx_b})]),
                          ("the earlier spelling of the release's own skill zip",
                           [("1.1.1", {plugin_key: "sha256:" + hx_a,
                                       "site/downloads/aiqt-1.1.1.zip": "sha256:" + hx_b})]),
                          ("the earlier spelling of another release's skill zip",
                           [("1.1.1", {plugin_key: "sha256:" + hx_a,
                                       "site/downloads/aiqt-1.1.0.zip": "sha256:" + hx_b})]),
                          ("a later release's malformed digest",
                           [("1.1.1", arts), ("1.2.0", {"site/downloads/aiqt-plugin-1.2.0.zip": "sha256:x"})])):
        for fn in (recorded_archives, recorded_plugins):
            got = _outcome(fn, record) if fn is recorded_archives else _outcome(fn, record, "1.1.1")
            if got != "BuildError":
                failures.append("{} on {}: {}, not BuildError".format(fn.__name__, label, got))
    if _outcome(recorded_archives, [("1.1.0", {"site/downloads/aiqt-plugin-1.1.0.zip": "x"})]) != "returned {}":
        failures.append("recorded_archives judged the values of a release below the threshold")
    check("record/archives-refuse-bad-digest-and-foreign-release")

    # A key that is not a string, in a [bridge] table or in a release's artifacts table, is BuildError, never an
    # uncaught TypeError (sorting or joining the [bridge] keys) or AttributeError (path.startswith).
    for table in ({"plugins": ["aiqt-bridge"], 1: "x"}, {1: "x", "a": 2}, {None: 1}, {("t",): 1, "plugins": ["b"]}):
        got = _outcome(parse_bridge, table)
        if got != "BuildError":
            failures.append("parse_bridge on the table {!r}: {}, not BuildError".format(table, got))
    for record in ([("1.1.1", {1: "sha256:" + hx_a})], [("1.1.1", {None: "x", plugin_key: "sha256:" + hx_a})],
                   [("1.1.0", {7: "x"})], [("1.1.1", arts), ("1.2.0", {b"site/downloads/x": "x"})]):
        for fn in (recorded_archives, recorded_plugins):
            got = _outcome(fn, record) if fn is recorded_archives else _outcome(fn, record, "1.1.1")
            if got != "BuildError":
                failures.append("{} on {!r}: {}, not BuildError".format(fn.__name__, record, got))
    check("record/non-string-keys-cannot-evaluate")

    # recorded_plugins refuses a version argument that is not X.Y.Z (BuildError), never reading a development or
    # malformed version as a release that records no plugin (an empty result, which its callers report as a finding);
    # an X.Y.Z version still reads its record, the one that records none included.
    for version in ("1.1.1-dev", "01.1.1", "1.1", "1.1.1\n", "", None, 111, b"1.1.1"):
        got = _outcome(recorded_plugins, clean, version)
        if got != "BuildError":
            failures.append("recorded_plugins for the version {!r}: {}, not BuildError".format(version, got))
    if _outcome(recorded_plugins, clean, "1.1.1") != "returned ('aiqt',)" \
            or _outcome(recorded_plugins, clean, "1.1.0") != "returned ()":
        failures.append("recorded_plugins changed its result for an X.Y.Z version")
    check("record/plugins-refuse-non-semver-version")

    # A packaging threshold that is not X.Y.Z (PACKAGING_FIRST_VERSION changed in memory, as the contract test's
    # flip changes it) is BuildError naming it from recorded_archives, recorded_plugins and release_state, a
    # development VERSION included, never an uncaught TypeError; the threshold as it stands gives the usual results.
    with tempfile.TemporaryDirectory(prefix="aiqt-plugin-release-model-selftest-") as tmp:
        for bad in ("1.1.1-dev", "01.1.1", "1.1", "", None, 111, (1, 1, 1)):
            with _Flipped("PACKAGING_FIRST_VERSION", bad):
                got = _threshold_outcomes(tmp)
            for label, outcome in sorted(got.items()):
                if outcome != "BuildError naming the threshold":
                    failures.append("the packaging threshold {!r}: {} gave {}, not BuildError naming it".format(
                        bad, label, outcome))
        want = {"recorded_archives": "returned {}".format({"aiqt-plugin-1.1.1.zip": ("1.1.1", "a" * 64)}),
                "recorded_plugins": "returned ('aiqt',)", "release_state 1.2.0": "returned '1.2.0'",
                "release_state 1.2.0-dev": "returned None"}
        got = _threshold_outcomes(tmp)
        if got != want:
            failures.append("the packaging threshold as it stands: {}, not {}".format(got, want))
    check("record/malformed-threshold-cannot-evaluate")

    # A version component the X.Y.Z grammar admits but int() cannot convert (one digit past the integer string
    # conversion limit, set to CPython's default for the row) is None from version_tuple and BuildError from every
    # caller path (parse_releases, load_releases, recorded_archives, recorded_plugins for a record or a version
    # argument, read_tree_version and release_state, -dev included), never an uncaught ValueError; a component at
    # the limit still converts. The flip runs the same paths with version_tuple's guard removed and requires the
    # ValueError to escape from every one of them (all but the at-the-limit control), so the row fails without the
    # change.
    with tempfile.TemporaryDirectory(prefix="aiqt-plugin-release-model-selftest-") as tmp:
        got = _oversized_version_outcomes(tmp)
        for label, outcome in sorted(got.items()):
            want = "returned None" if label.startswith("version_tuple") else \
                "returned the tuple" if label == "at the limit" else "BuildError"
            if outcome != want:
                failures.append("an over-long version component, {}: {}, not {}".format(label, outcome, want))
        check("version/oversized-component-cannot-evaluate")
        with _Flipped("version_tuple", _unguarded_version_tuple):
            flipped = _oversized_version_outcomes(tmp)
        escaped = sorted(label for label, outcome in flipped.items() if outcome == "ValueError")
        if sorted(flipped) != sorted(got):
            failures.append("flip oversized-component: the flipped run gave the paths {}, not {}".format(
                sorted(flipped), sorted(got)))
        for label in sorted(got):
            if label != "at the limit" and label not in escaped:
                failures.append("flip oversized-component: with version_tuple's guard removed, {} gave {}, not the "
                                "ValueError the row refuses".format(label, flipped.get(label)))
        if _oversized_version_outcomes(tmp) != got:
            failures.append("flip oversized-component: after the flip the outcomes differ (version_tuple was not "
                            "restored)")
        check("version/oversized-component-flip-fails-without-change")

    # parse_releases refuses an empty [[release]] array (BuildError), as check_artifact_checksums and
    # check_versions refuse a record with no release, never returning an empty list a caller would read as a record
    # with nothing armed; a record of one release still parses.
    for data in ({"release": []}, {"title": "C", "note": "N", "release": []}):
        got = _outcome(parse_releases, data)
        if got != "BuildError":
            failures.append("parse_releases on {!r}: {}, not BuildError".format(data, got))
    if _outcome(parse_releases, {"release": [{"version": "1.1.0"}]}) != "returned [('1.1.0', None)]":
        failures.append("parse_releases changed a record of one release")
    check("record/releases-refuse-empty-array")

    # parse_releases refuses a record that is not a table, has no [[release]] array, or holds a release that is not
    # a table, whose version is missing or not X.Y.Z, that repeats an earlier release's version, or whose artifacts
    # value is not a table; a clean record reads as its (version, artifacts) pairs in order.
    for data in ([], None, "release", {}, {"release": {"version": "1.1.0"}}, {"release": [1]},
                 {"release": [{}]}, {"release": [{"version": "1.1.1-dev"}]}, {"release": [{"version": 111}]},
                 {"release": [{"version": "1.1.0"}, {"version": "1.1.1"}, {"version": "1.1.0"}]},
                 {"release": [{"version": "1.1.1", "artifacts": ["x"]}]},
                 {"release": [{"version": "1.1.1", "artifacts": "sha256:" + hx_a}]}):
        got = _outcome(parse_releases, data)
        if got != "BuildError":
            failures.append("parse_releases on {!r}: {}, not BuildError".format(data, got))
    record = {"release": [{"version": "1.1.0", "title": "T"}, {"version": "1.1.1", "artifacts": arts}]}
    if _outcome(parse_releases, record) != "returned {!r}".format(clean)[:120] or parse_releases(record) != clean:
        failures.append("parse_releases changed a clean record")
    check("record/releases-refuse-malformed")

    # parse_archive round-trips with archive_name, and refuses a name archive_name does not give back.
    for plugin, version in (("aiqt", "1.1.1"), ("aiqt-hooks", "10.0.20"), ("a", "0.0.0"), ("x-9", "2.3.4")):
        if parse_archive(archive_name(plugin, version)) != (plugin, version):
            failures.append("parse_archive(archive_name({!r}, {!r})) does not give the pair back".format(
                plugin, version))
    for name in ("aiqt-plugin-01.1.1.zip", "aiqt-plugin-1.1.1.zip\n", "aiqt-plugin-1.1.1-dev.zip",
                 "Aiqt-plugin-1.1.1.zip", "aiqt-plugin-latest.zip", "aiqt-1.1.1.zip", "aiqt-skill-1.1.1.zip", None, 7):
        if parse_archive(name) is not None:
            failures.append("parse_archive accepted {!r}".format(name))
    check("archive/parse-round-trip")

    # The comparison in parse_archive refuses nothing while archive_name and ARCHIVE_RE agree; under an archive_name
    # changed without ARCHIVE_RE, a name ARCHIVE_RE still matches is refused because archive_name no longer gives it.
    with _Flipped("archive_name", _drifted_archive_name):
        got = _outcome(parse_archive, "aiqt-plugin-1.1.1.zip")
    if got != "returned None":
        failures.append("under a changed archive_name, parse_archive accepted a name archive_name does not give "
                        "back: {}".format(got))
    check("archive/parse-refuses-name-archive-name-does-not-give")

    # parse_bridge holds each bridge plugin name to gen_hooks' [plugin] name rules: a name starting with a digit is
    # BuildError naming the ^[a-z][a-z0-9-]*$ form, and so is a name the plugin-name grammar refuses (a_b, Aiqt) or
    # a value that is not a str, never a grammar that admits a leading digit; one starting with a reserved prefix is
    # BuildError naming the prefix, while a name that starts with a letter, or holds a reserved word later on, is
    # accepted.
    for ok in (["aiqt-bridge"], ["h9"], ["my-claude-hooks", "claudehooks", "cc-pluginx"]):
        got = _outcome(parse_bridge, {"plugins": ok})
        if got != "returned {!r}".format(tuple(sorted(ok))):
            failures.append("parse_bridge refused the bridge plugins {!r}: {}".format(ok, got))
    for names in (["9hooks"], ["aiqt-bridge", "0x"], ["1-claude-hooks"]):
        msg = _refused(parse_bridge, {"plugins": names})
        if msg is None or "must match ^[a-z][a-z0-9-]*$" not in msg:
            failures.append("parse_bridge on the digit-leading bridge plugins {!r}: {}, not BuildError naming "
                            "^[a-z][a-z0-9-]*$".format(names, msg))
    for names in (["a_b"], ["Aiqt"], [7]):
        msg = _refused(parse_bridge, {"plugins": names})
        if msg is None or "^[a-z][a-z0-9-]*$" not in msg or "[a-z0-9]" in msg:
            failures.append("parse_bridge on the malformed bridge plugins {!r}: {}, not BuildError naming "
                            "^[a-z][a-z0-9-]*$ alone".format(names, msg))
    check("bridge/digit-leading-name-cannot-evaluate")
    for prefix in RESERVED_NAME_PREFIXES:
        for names in ([prefix + "hooks"], ["aiqt-bridge", prefix + "x"]):
            msg = _refused(parse_bridge, {"plugins": names})
            if msg is None or "must not start with {!r}".format(prefix) not in msg:
                failures.append("parse_bridge on the reserved-prefix bridge plugins {!r}: {}, not BuildError naming "
                                "{!r}".format(names, msg, prefix))
    if RESERVED_NAME_PREFIXES != ("claude-", "anthropic-", "anthropics-", "cc-plugin-"):
        failures.append("RESERVED_NAME_PREFIXES is {!r}, not the four prefixes of the fleet distribution standard, "
                        "section 1".format(RESERVED_NAME_PREFIXES))
    check("bridge/reserved-prefix-cannot-evaluate")

    # bridge_reserved gives the skill plugin (SKILL_PLUGIN_NAME and any [skill-plugin] name) and the enforcement
    # plugin ([plugin] name) by role, skipping a name that is absent or not a string and keeping the skill role for
    # a [plugin] that reuses the skill plugin's name; parse_bridge refuses each name it gives, naming the role.
    manifest = {"skill-plugin": {"name": "aiqt-skill"}, "plugin": {"name": "aiqt-enforce"}}
    want = {SKILL_PLUGIN_NAME: ROLE_SKILL, "aiqt-skill": ROLE_SKILL, "aiqt-enforce": ROLE_ENFORCEMENT}
    for data, expected in (({}, {SKILL_PLUGIN_NAME: ROLE_SKILL}), (manifest, want),
                           ({"skill-plugin": {"name": 7}, "plugin": "aiqt-enforce"}, {SKILL_PLUGIN_NAME: ROLE_SKILL}),
                           ({"plugin": {"name": SKILL_PLUGIN_NAME}}, {SKILL_PLUGIN_NAME: ROLE_SKILL})):
        try:
            got = bridge_reserved(data)
        except Exception as exc:  # noqa: BLE001  the row reports any exception as its failure
            got = "raised {} ({})".format(type(exc).__name__, str(exc)[:80])
        if got != expected:
            failures.append("bridge_reserved({!r}) gave {!r}, not {!r}".format(data, got, expected))
    for name, role in sorted(want.items()):
        msg = _refused(parse_bridge, {"plugins": ["aiqt-bridge", name]}, want)
        if msg is None or "is {};".format(role) not in msg:
            failures.append("parse_bridge with the reserved name {!r}: {}, not BuildError naming {}".format(
                name, msg, role))
    if _outcome(parse_bridge, {"plugins": ["aiqt-bridge"]}, want) != "returned ('aiqt-bridge',)":
        failures.append("parse_bridge refused a bridge plugin that is not reserved")
    check("bridge/reserved-from-manifest")

    # The confined reads are public; the private names the release-delta gate, the checksum gate and the builder
    # call on their split plan branches are the same functions, so those callers read through the same code.
    for public, private in (("read_confined", "_read_confined"), ("open_toml_confined", "_open_toml_confined"),
                            ("open_dir", "_open_dir")):
        module = sys.modules[__name__]
        if getattr(module, private, None) is not getattr(module, public, None) or not callable(getattr(
                module, public, None)):
            failures.append("{} is not the same function as {}".format(private, public))
    check("read/public-names-keep-private-aliases")

    # version_tuple rejects -dev, leading zeros and a trailing newline.
    if version_tuple("1.1.1") != (1, 1, 1) or version_tuple("0.10.0") != (0, 10, 0):
        failures.append("version_tuple refused a plain X.Y.Z")
    for text in ("1.1.1-dev", "1.2.0-dev"):
        if version_tuple(text) is not None:
            failures.append("version_tuple accepted {!r}".format(text))
    check("version/rejects-dev")
    for text in ("01.1.1", "1.01.1", "1.1.01", "00.0.0"):
        if version_tuple(text) is not None:
            failures.append("version_tuple accepted {!r}".format(text))
    check("version/rejects-leading-zero")
    for text in ("1.1.1\n", "1.1.1\r\n", "1.1.1 "):
        if version_tuple(text) is not None:
            failures.append("version_tuple accepted {!r}".format(text))
    check("version/rejects-trailing-newline")

    # A bare launch is a usage error (the reason tools/selftest_git_fixture_env.py's config lanes exclude it):
    # main() with no arguments, or with an argument it does not take, prints one usage line and returns 2, and runs
    # no self-test leg.
    failures += _bare_launch_failures(main, "usage: python3 tools/_plugin_release_model.py --self-test", EXECUTED)
    check("cli/bare-launch-usage-exit-2")

    if failures:
        print("SELF-TEST FAIL:")
        for f in failures:
            print("  - " + f)
        return 1
    print("SELF-TEST PASS: strict JSON refuses a repeated key (and accepts it with the hook switched off), NaN, "
          "Infinity, an overflowing literal and a lone surrogate (naming the first in document order), and reports "
          "too-deep nesting as ValueError; a confined read refuses a symlink at the final or a parent component, a "
          "malformed final component, a missing one unless missing_ok (then None), non-tuple parts, a directory "
          "(before any read, VERSION and changelog.toml included) and a FIFO at the final component, and an "
          "oversized file by fstat before any read and after a read when it grew (and read_confined returns "
          "MAX_READ_BYTES + 1 bytes of it with the bound switched off), and refuses every path on a platform without "
          "O_NONBLOCK, where a source-shape check finds none of the four forms it counts (an attribute read, an "
          "import by name, a getattr with no default and a subscript by name) in this module and _gen_common; "
          "open_dir refuses parts that are not a tuple before any open, leaving no descriptor open, gives None for "
          "a missing component and makes it with create; a failing directory close in open_dir and _open_beneath "
          "and a failing close of the file's descriptor in read_confined and open_toml_confined (an fstat in "
          "open_toml_confined that raises, an OSError or another exception, included) pass the #378 close vectors "
          "(each red under the harness's flips); open_dir and the confined reads "
          "refuse a component UTF-8 "
          "or the file system encoding cannot encode (any lone surrogate) before any open or mkdir, leaving no "
          "descriptor open and making no directory, and a base os.open cannot take (a NUL byte, an unencodable "
          "character) as BuildError, and show a missing base escaped; plugin_root_link_problem judges the name "
          "first, and it and load_repo_marketplace take a bytes root as its str form, refusals included, and refuse "
          "a root lstat cannot take, and plugin_root_link_problem an empty root; open_toml_confined opens a regular "
          "file for load_toml; "
          "load_releases reads changelog.toml and refuses an empty, non-TOML, symlinked or missing one; "
          "read_tree_version and release_state read VERSION and refuse any other shape; recorded_archives refuses "
          "a non-pair entry, a non-X.Y.Z version, a version two entries hold, a one-pass iterator and a key that is "
          "not a string in any release, and, in a release at or above the threshold only, a malformed digest of "
          "its own plugin archive or versioned skill zip (no other digest is judged) and an archive of another "
          "release (a release below the threshold is not read for either), and recorded_plugins a "
          "non-X.Y.Z version argument; a packaging threshold that is not X.Y.Z is BuildError naming it from "
          "recorded_archives, recorded_plugins and release_state; parse_releases refuses a record that is not a "
          "table, a missing or empty "
          "[[release]] array, a release that is not a table, a missing, non-X.Y.Z or repeated version and a "
          "non-table artifacts value (it leaves the artifacts table to recorded_archives); parse_archive round-trips "
          "with archive_name and refuses a name a changed archive_name does not give back; parse_bridge refuses a "
          "digit-leading and a reserved-prefix bridge plugin name, a key that is not a string and each name "
          "bridge_reserved gives; the private confined-read names are the public functions; version_tuple rejects "
          "-dev, leading zeros and a trailing newline, and gives None for a component too long to convert, which "
          "every caller path refuses (and the row fails with the guard removed); a bare launch prints one usage line "
          "and returns 2, running no leg")
    return 0


def main():
    args = sys.argv[1:]
    # The execution gate appends `--execution-report ABS_PATH` to the self-test launch; accepted only in that
    # trailing two-token form, with an absolute path, alone or after --self-test.
    if len(args) >= 2 and args[-2] == "--execution-report" and os.path.isabs(args[-1]) \
            and args[:-2] in ([], ["--self-test"]):
        # Finalized at interpreter exit by tools/_selftest_exit_report.py; nothing writes it in band.
        import _selftest_exit_report  # noqa: PLC0415
        _selftest_exit_report.arm(args[-1], SUITE_ID, EXECUTED)
        return self_test_main()
    if args == ["--self-test"]:
        return self_test_main()
    print("usage: python3 tools/_plugin_release_model.py --self-test (from the repository root); fail-closed",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    _code = main()
    _finalizer = sys.modules.get("_selftest_exit_report")
    (sys.exit if _finalizer is None else _finalizer.exit_with)(_code)
