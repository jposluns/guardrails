#!/usr/bin/env python3
"""Shared, data-only release-manifest grammar (PR-C1).

ROOT hashes exact bytes, never parsed/re-serialized TOML. TREE hashes source
rows in their supplied order. VALID means schema-valid, not authenticated.
TREE equality and actual content/ownership checks remain consumer obligations.
release-version is X.Y.Z. A development build between release cuts carries
X.Y.Z-dev, which parse_manifest refuses by default (a development manifest is
never a release, so it must not present itself as one or be adopted); only a
caller passing development_ok=True, one reading this repository's own working
tree, admits it. opf-version stays a bare X.Y.Z.

R6: coverage is bounded to the manifest and consumer contract; a managed-block
digest covers only that block, never the whole containing file.
R7: input caps are not a process sandbox or a transport/quarantine boundary.
R10: a larger release or changed publisher format refuses until reviewed update.
R11: the generator remains a separate emitter; repository parity is required.

Both rosters are required and nonempty. Repeated artifact coverage is permitted
only with equal digests and distinct artifact-ids. Source/file-artifact digests
must agree; source/managed-block digests have different subjects.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: _opf_pack_manifest.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import argparse
import hashlib
import re
import tomllib
from pathlib import Path

# Required for direct execution under python3 -I, including an opf-only copy.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _opf_adopt import (  # noqa: E402
    VALID, INVALID, CANNOT_EVALUATE, AdoptValidation,
    _is_contained_filepath, _is_token,
)
from _opf_adopt_plan import (  # noqa: E402
    MAX_FILE_BYTES, MAX_ENTRIES, MAX_PATH_BYTES, MAX_DEPTH,
)
from _semver import _parse as _parse_version  # noqa: E402
from _semver import parse_tree_version as _parse_tree_version  # noqa: E402

MANIFEST_TOP_KEYS = frozenset({
    "format-version", "release-version", "genesis", "tree-sha256",
    "sources", "artifacts",
})
# OPF's own release version (opf/VERSION), present where the pack carries OPF; a bare SemVer when present.
# The adopt apply gate refuses a manifest without it, so it binds only manifests that state it.
MANIFEST_OPTIONAL_KEYS = frozenset({"opf-version"})
SOURCE_ROW_KEYS = frozenset({"path", "bytes", "sha256"})
ARTIFACT_KINDS = ("file", "managed-block")
_ARTIFACT_REQUIRED = frozenset({"artifact-id", "path", "kind", "sha256"})
_ROOT_LINE_RE = re.compile(r"^sha256:[0-9a-f]{64}\n\Z")
_HEX_RE = re.compile(r"[0-9a-f]{64}\Z")


class _Refusal(Exception):
    def __init__(self, status, guard):
        super().__init__(guard)
        self.status = status


def _require(condition, guard, status=INVALID):
    """Named checks also identify the precise guard disabled by mutation tests."""
    if not condition:
        raise _Refusal(status, guard)


def _hex_ok(value):
    return type(value) is str and _HEX_RE.fullmatch(value) is not None


def _path_ok(value):
    if type(value) is not str or not _is_contained_filepath(value):
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def compute_root(manifest_bytes: bytes) -> str:
    """SHA-256 of exact bytes, including comments, whitespace and line endings."""
    if type(manifest_bytes) is not bytes:
        raise TypeError("ROOT requires exact bytes")
    return hashlib.sha256(manifest_bytes).hexdigest()


def compute_tree(source_rows) -> str:
    """Hash mappings with path/sha256 in supplied order; caller validates rows.

    Size is intentionally absent from TREE. This helper neither sorts nor
    normalizes paths and makes no claim about file availability or contents.
    """
    raw = "".join(
        "{}\t{}\n".format(row["path"], row["sha256"]) for row in source_rows
    ).encode("utf-8")
    return compute_root(raw)


def parse_root_txt(raw):
    """Return 64 lowercase hex, or an AdoptValidation refusal."""
    if type(raw) is not bytes:
        return AdoptValidation(CANNOT_EVALUATE, ["root.txt bytes unavailable"])
    # Bound decoding even when a caller passes a huge root.txt response.
    if len(raw) != 72:
        return AdoptValidation(INVALID, ["root.txt byte grammar"])
    try:
        text = raw.decode("ascii")
    except UnicodeError:
        return AdoptValidation(INVALID, ["root.txt ASCII grammar"])
    if _ROOT_LINE_RE.fullmatch(text) is None:
        return AdoptValidation(INVALID, ["root.txt byte grammar"])
    return text[7:-1]


def _parse_manifest(raw, development_ok=False):
    _require(type(raw) is bytes, "manifest-bytes", CANNOT_EVALUATE)
    _require(
        all(type(n) is int and n > 0 for n in
            (MAX_FILE_BYTES, MAX_ENTRIES, MAX_PATH_BYTES, MAX_DEPTH)),
        "invalid-parser-bounds", CANNOT_EVALUATE,
    )
    _require(len(raw) <= MAX_FILE_BYTES, "manifest-byte-bound")
    try:
        document = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError, MemoryError) as exc:
        raise _Refusal(CANNOT_EVALUATE, "manifest-unparseable") from exc

    _require(type(document) is dict, "manifest-table", CANNOT_EVALUATE)
    _require(MANIFEST_TOP_KEYS <= set(document) <= MANIFEST_TOP_KEYS | MANIFEST_OPTIONAL_KEYS,
             "manifest-keys")
    _require(type(document["format-version"]) is int, "format-type")
    _require(document["format-version"] == 1, "format-vocabulary", CANNOT_EVALUATE)
    _require(type(document["genesis"]) is bool, "genesis-type")
    # release-version is the tree version: a bare X.Y.Z on a cut or tag tree, or X.Y.Z-dev on main between
    # cuts (exactly that suffix, no counter; _semver.parse_tree_version). The development form is refused
    # unless the caller passes development_ok=True, mirroring tools/_release_schema.strict_manifest: a
    # development manifest is never a release. opf-version stays bare.
    tree_version = (_parse_tree_version(document["release-version"])
                    if type(document["release-version"]) is str else None)
    _require(tree_version is not None, "release-version")
    _require(tree_version is None or not tree_version[1] or development_ok is True,
             "release-version-development")
    _require(
        "opf-version" not in document
        or (type(document["opf-version"]) is str
            and _parse_version(document["opf-version"]) is not None),
        "opf-version",
    )
    _require(_hex_ok(document["tree-sha256"]), "tree-digest")

    for name in ("sources", "artifacts"):
        rows = document[name]
        _require(type(rows) is list, name + "-array", CANNOT_EVALUATE)
        _require(bool(rows), name + "-nonempty")
    _require(
        len(document["sources"]) + len(document["artifacts"]) <= MAX_ENTRIES,
        "manifest-entry-bound",
    )
    for name in ("sources", "artifacts"):
        for row in document[name]:
            _require(type(row) is dict, name + "-row-table", CANNOT_EVALUATE)

    source_digests = {}
    path_bytes = 0
    for row in document["sources"]:
        _require(set(row) == SOURCE_ROW_KEYS, "source-keys")
        _require(_path_ok(row["path"]), "source-path")
        _require(len(row["path"].split("/")) <= MAX_DEPTH, "source-depth")
        _require(type(row["bytes"]) is int and row["bytes"] >= 0, "source-size")
        _require(_hex_ok(row["sha256"]), "source-digest")
        _require(row["path"] not in source_digests, "source-unique")
        source_digests[row["path"]] = row["sha256"]
        path_bytes += len(row["path"].encode("utf-8"))

    paths = [row["path"] for row in document["sources"]]
    _require(
        paths == sorted(paths, key=lambda path: path.encode("utf-8")),
        "source-order",
    )

    artifact_ids = set()
    coverage = {}
    for row in document["artifacts"]:
        _require(
            _ARTIFACT_REQUIRED <= set(row) <= _ARTIFACT_REQUIRED | {"block-id"},
            "artifact-keys",
        )
        _require(type(row["kind"]) is str, "artifact-kind-type")
        _require(row["kind"] in ARTIFACT_KINDS, "artifact-kind", CANNOT_EVALUATE)
        _require(_path_ok(row["path"]), "artifact-path")
        _require(len(row["path"].split("/")) <= MAX_DEPTH, "artifact-depth")
        _require(_is_token(row["artifact-id"]), "artifact-id")
        _require(row["artifact-id"] not in artifact_ids, "artifact-unique")
        artifact_ids.add(row["artifact-id"])
        _require(_hex_ok(row["sha256"]), "artifact-digest")

        if row["kind"] == "managed-block":
            # Block identifiers are opaque nonempty single-line tokens. Do not
            # invent an uppercase/length vocabulary from the current publisher.
            _require(_is_token(row.get("block-id")), "block-id")
        else:
            _require("block-id" not in row, "file-block-id")
            if row["path"] in source_digests:
                _require(
                    row["sha256"] == source_digests[row["path"]],
                    "source-artifact-consistency",
                )

        key = (row["path"], row["kind"], row.get("block-id", ""))
        _require(
            key not in coverage or coverage[key] == row["sha256"],
            "artifact-coverage-consistency",
        )
        coverage[key] = row["sha256"]
        path_bytes += len(row["path"].encode("utf-8"))
    _require(path_bytes <= MAX_PATH_BYTES, "manifest-path-byte-bound")
    return document


def parse_manifest(raw, development_ok=False):
    """Return (document, VALID), or (None, INVALID/CANNOT_EVALUATE).

    Containers and unknown closed tokens are CANNOT_EVALUATE. Parseable schema
    violations, including empty required rosters and exceeded caps, are INVALID.
    A shape-valid but incorrect TREE is left to the consumer's recomputation.
    A release-version of X.Y.Z-dev is INVALID (release-version-development)
    unless development_ok is True; pass True only when reading this
    repository's own working-tree manifest, never a release being adopted.
    """
    try:
        return _parse_manifest(raw, development_ok), AdoptValidation(VALID, [])
    except _Refusal as exc:
        return None, AdoptValidation(exc.status, [str(exc)])
    except Exception as exc:
        # Unexpected runtime failures refuse; cancellation (BaseException)
        # propagates. No partially validated document escapes.
        return None, AdoptValidation(
            CANNOT_EVALUATE, ["manifest evaluation failed: " + type(exc).__name__],
        )


def _fixture():
    """Pinned generator-shaped bytes, independent of the emitter under test."""
    return (
        b'format-version = 1\n'
        b'release-version = "1.0.0"\n'
        b'genesis = true\n'
        b'tree-sha256 = "70dd851c0eb5019ec6ecf0c6b0470392160f4dbaaa34fd07a6f32e0ff122f45e"\n'
        b'\n[[sources]]\npath = "a"\nbytes = 0\nsha256 = "' + b"0" * 64 + b'"\n'
        b'\n[[artifacts]]\nartifact-id = "file:a"\npath = "a"\nkind = "file"\n'
        b'sha256 = "' + b"0" * 64 + b'"\n'
        b'\n[[artifacts]]\nartifact-id = "block:a"\npath = "a"\n'
        b'kind = "managed-block"\nblock-id = "RULES-INDEX"\n'
        b'sha256 = "' + b"1" * 64 + b'"\n'
    )


def _test_vectors():
    """One-change cases from a passing fixture; expected statuses are literal.

    Independent malformed TOML and inline-table forms additionally exercise
    paths that the generator-shaped fixture cannot produce.
    """
    import json

    base = _fixture()
    header, rest = base.split(b"\n[[sources]]", 1)
    source, artifacts = (b"\n[[sources]]" + rest).split(b"\n[[artifacts]]", 1)
    artifacts = b"\n[[artifacts]]" + artifacts
    file_row, block_row = artifacts.split(b"\n[[artifacts]]", 2)[1:]
    file_row = b"\n[[artifacts]]" + file_row
    block_row = b"\n[[artifacts]]" + block_row
    cases = [("generator-shaped", base, VALID)]

    def flip(name, raw, old, new, status=INVALID):
        if raw.count(old) != 1:
            raise AssertionError("ambiguous fixture edit: " + name)
        cases.append((name, raw.replace(old, new, 1), status))

    def source_flip(name, old, new, status=INVALID):
        flip(name, source, old, new, status)
        label, changed, want = cases.pop()
        cases.append((label, header + changed + artifacts, want))

    def artifact_flip(name, old, new, status=INVALID):
        flip(name, file_row, old, new, status)
        label, changed, want = cases.pop()
        cases.append((label, header + source + changed + block_row, want))

    flip("unknown-top", base, b"genesis = true", b"genesis = true\nextra = 1")
    flip("missing-top", base, b"genesis = true\n", b"")
    for value, want in ((b"2", CANNOT_EVALUATE), (b"true", INVALID),
                        (b"1.0", INVALID), (b'"1"', INVALID)):
        flip("format-" + value.decode(), base, b"format-version = 1",
             b"format-version = " + value, want)
    flip("genesis", base, b"genesis = true", b"genesis = 1")
    for value in (b'"01.0.0"', b'"1.0.0\\n"', b'"1.0.0-beta"', b"1"):
        flip("version-" + value.decode(), base, b'release-version = "1.0.0"',
             b"release-version = " + value)
    # Main between release cuts declares the development form X.Y.Z-dev (exactly that suffix, no counter).
    # By default it is INVALID: a development manifest must not present itself as a released version. Only
    # a caller passing development_ok=True admits it (self_test checks that case beside these vectors);
    # every other pre-release or build form stays INVALID either way, and opf-version stays bare.
    flip("version-development", base, b'release-version = "1.0.0"',
         b'release-version = "1.0.0-dev"')
    for value in (b'"1.0.0-dev.0"', b'"1.0.0-rc1"', b'"1.0.0-DEV"', b'"1.0.0+dev"',
                  b'"1.0.0-dev\\n"', b'"01.0.0-dev"'):
        flip("version-" + value.decode(), base, b'release-version = "1.0.0"',
             b"release-version = " + value)
    flip("opf-version-development", base, b'release-version = "1.0.0"',
         b'release-version = "1.0.0"\nopf-version = "2.0.0-dev"')
    with_opf = b'release-version = "1.0.0"\nopf-version = "2.0.0"'
    flip("opf-version", base, b'release-version = "1.0.0"', with_opf, VALID)
    for value in (b'"01.0.0"', b'"2.0.0\\n"', b'"2.0.0-beta"', b'"2.0"', b"2", b"true"):
        flip("opf-version-" + value.decode(), base, b'release-version = "1.0.0"',
             b'release-version = "1.0.0"\nopf-version = ' + value)
    flip("tree-digest", base, b'tree-sha256 = "70dd', b'tree-sha256 = "G0dd')
    for value in (b"true", b"-1", b"0.0", b'"0"'):
        source_flip("size-" + value.decode(), b"bytes = 0", b"bytes = " + value)
    source_flip("source-extra", b"bytes = 0", b"bytes = 0\nextra = 1")
    source_flip("source-missing", b"bytes = 0\n", b"")
    source_flip("source-digest", b"0" * 64, b"g" * 64)
    artifact_flip("artifact-extra", b'kind = "file"', b'kind = "file"\nextra = 1')
    artifact_flip("artifact-missing", b'artifact-id = "file:a"\n', b"")
    artifact_flip("unknown-kind", b'kind = "file"', b'kind = "future"', CANNOT_EVALUATE)
    artifact_flip("kind-type", b'kind = "file"', b"kind = 1")
    artifact_flip("empty-id", b'"file:a"', b'""')
    artifact_flip("control-id", b'"file:a"', b'"file:\\u0085a"')
    artifact_flip("artifact-digest", b"0" * 64, b"A" * 64)
    artifact_flip("digest-conflict", b"0" * 64, b"2" * 64)
    artifact_flip("file-block-id", b'kind = "file"',
                  b'kind = "file"\nblock-id = "RULES-INDEX"')
    flip("block-missing", base, b'block-id = "RULES-INDEX"\n', b"")
    flip("block-empty", base, b'block-id = "RULES-INDEX"', b'block-id = ""')
    flip("block-type", base, b'block-id = "RULES-INDEX"', b"block-id = 1")
    flip("duplicate-id", base, b'"block:a"', b'"file:a"')
    cases += [
        ("duplicate-source", header + source + source + artifacts, INVALID),
        ("unsorted-source", header + source + source.replace(b'"a"', b'"0"')
         + artifacts, INVALID),
        ("equal-coverage", base + block_row.replace(b'"block:a"', b'"other:a"'), VALID),
        ("coverage-conflict", base + block_row.replace(b'"block:a"', b'"other:a"')
         .replace(b"1" * 64, b"2" * 64), INVALID),
    ]
    # JSON quoting is also valid TOML basic-string quoting for these characters.
    for index, path in enumerate((
        ".", "..", "../a", "/a", "C:/a", "a\\b", "a//b", "a/./b",
        "a/../b", "a/", "a\tb", "a\nb", "a\x00b", "a\x7fb",
        "a\u0085b", "a\u2028b", "a\u2029b",
    )):
        replacement = b"path = " + json.dumps(path, ensure_ascii=True).encode("ascii")
        source_flip("source-path-" + str(index), b'path = "a"', replacement)
        artifact_flip("artifact-path-" + str(index), b'path = "a"', replacement)
    # Independently authored containers, not emitted by the generator.
    for value, status in ((b"[]", INVALID), (b"{}", CANNOT_EVALUATE),
                          (b"1", CANNOT_EVALUATE), (b"[1]", CANNOT_EVALUATE),
                          (b"[{}]", INVALID)):
        cases.append(("sources-" + value.decode(),
                      header + b"\nsources = " + value + b"\n" + artifacts, status))
        cases.append(("artifacts-" + value.decode(),
                      header + b"\nartifacts = " + value + b"\n" + source, status))
    cases += [
        ("utf8", b"\xff", CANNOT_EVALUATE),
        ("duplicate-toml-key", base + b'kind = "file"\n', CANNOT_EVALUATE),
        ("independent-duplicate-key", b"x=1\nx=2\n", CANNOT_EVALUATE),
        ("independent-syntax", b"[", CANNOT_EVALUATE),
        ("independent-missing", b"x=1\n", INVALID),
        ("wrong-input-type", "not bytes", CANNOT_EVALUATE),
    ]
    return cases


def _case_passes(case, **options):
    _, raw, expected = case
    parsed, result = parse_manifest(raw, **options)
    return (
        isinstance(result, AdoptValidation)
        and result.status == expected
        and ((type(parsed) is dict and not result.findings) if expected == VALID
             else (parsed is None and bool(result.findings)))
    )


# Prefixed to the runner text in place of a python3 shell function. A
# read-only PATH pins executable lookup for the runner's own shell, so bare
# python3 keeps resolving to the executable fixture.
_RUNNER_PATH_PIN = "readonly PATH\n"


def _runner_check(expected, text=None, *, fail_own=0):
    """Prove exact dispatch using the real shell text, as the P0 suite does.

    Intercepted Python gates reach an executable PATH fixture that records
    every call; no shell function stands in for python3. Only this parser's
    vector leg runs, avoiding recursive registration checks. The scope is
    this suite's dispatch and the recorded call roster.
    """
    import ast
    import errno
    import fcntl
    import os
    import shlex
    import shutil
    import signal
    import subprocess
    import stat
    import tempfile
    from contextlib import ExitStack

    identity = "runner/pack-manifest-registration"
    # Vector-only entry points never call this registration check.
    # Refuse an escaped fixture invocation before any shell can launch.
    if "manifest_log" in os.environ:
        raise RuntimeError(identity + "/cannot-evaluate/recursion")
    # env -i removes the environment marker, but preserves pass_fds. Both
    # twins recognize the same private-file payload, without an env-supplied
    # descriptor number. /dev/fd must be enumerable; inspection errors refuse.
    marker_bytes = b"OPF runner registration recursion v1\n"
    try:
        for entry in os.listdir("/dev/fd"):
            fd = int(entry)
            try:
                info = os.fstat(fd)
            except OSError as exc:
                # The descriptor used to list /dev/fd has already closed.
                if exc.errno == errno.EBADF:
                    continue
                raise
            if stat.S_ISREG(info.st_mode) and info.st_size == len(marker_bytes):
                # Admit only readable descriptors. O_PATH has O_RDONLY access
                # bits but cannot be read. A failed flag query still refuses.
                flags = fcntl.fcntl(fd, fcntl.F_GETFL)
                if (flags & getattr(os, "O_PATH", 0)
                        or flags & os.O_ACCMODE not in (os.O_RDONLY, os.O_RDWR)):
                    continue
                # Readable candidates still fail closed on inspection errors.
                if os.pread(fd, len(marker_bytes), 0) == marker_bytes:
                    raise RuntimeError(identity + "/cannot-evaluate/recursion")
    except (OSError, ValueError) as exc:
        raise RuntimeError(identity + "/cannot-evaluate/recursion-marker") from exc
    if type(fail_own) is not int or fail_own not in (0, 1, 2, 7):
        raise ValueError(identity + "/invalid-failure-code")
    here = Path(__file__).resolve().parent
    runner = here / "run_all_checks.sh"
    source = runner.read_text(encoding="utf-8") if text is None else text
    bash = shutil.which("bash")
    if bash is None:
        raise RuntimeError(identity + "/cannot-evaluate/bash")
    bash = os.path.abspath(bash)
    # The on-disk runner is the call roster, including for a mutated source.
    # This parser covers its one-line run_gate registrations, not general
    # shell; malformed registrations or unresolved dollars refuse before launch.
    own_argv = tuple(os.fsencode(arg) for arg in (
        "-I", "-B", str(here / "_opf_pack_manifest.py"), "--self-test"))
    roster = []
    try:
        for line in runner.read_text(encoding="utf-8").splitlines():
            if line.lstrip().startswith("run_gate "):
                words = [word.replace("$here", str(here)) for word in shlex.split(line)]
                if (any("$" in word for word in words)
                        or len(words) < 6 or words[2:5] != ["python3", "-I", "-B"]):
                    raise ValueError(line)
                roster.append(tuple(os.fsencode(word) for word in words[3:]))
    except (OSError, ValueError) as exc:
        raise RuntimeError(identity + "/cannot-evaluate/roster") from exc
    if roster.count(own_argv) != 1:
        raise RuntimeError(identity + "/cannot-evaluate/roster")

    # This self-test asserts that the runner dispatches THIS suite exactly
    # once with its exact argv (RED duplicate-own-call and wrong-own-argv,
    # using the runtime argv log), and propagates exits 1, 2 and 7 (RED
    # own-suite-failure variants, discriminated by swallowed-own-failure
    # and tolerate-1/tolerate-2). Other nonzero statuses are not injected.
    # An injected own-suite failure must also be named, as a GATE FAILED
    # line with its exit status and in the FAILED GATES list directly before
    # the subset's FAILED line (RED unnamed-own-failure, unlisted-own-failure).
    # Every recorded call is also reconciled against the on-disk run_gate
    # roster (/invocations; RED unexpected-call and dropped-sibling): each
    # registered gate once, in order, with its exact argv, and no other
    # python3 call. Sibling suites are not run, so their own assertions
    # remain outside this check.
    # Fix-4 accounting: in-runner PATH changes remain covered, now by the
    # read-only PATH pin rather than a shell function (PASS in-runner-path;
    # RED removed-path-pin, which removes the pin). No function or
    # alias stands in for python3. Shells: bash --noprofile --norc runs the
    # runner, /bin/sh the fixture. The PATH fixture also covers child
    # shells, command and env forms, each run as a dispatch route
    # (PASS route-command, route-env, route-child-shell).
    # PD-SFS-THREAT-BOUND: runners written to defeat this check are outside
    # scope, including wrappers recognizing injected output and swallowing
    # real SELF-TEST FAIL, PACK-MANIFEST FAIL or CANNOT diagnostics, and bare
    # alternate interpreter names such as python3.14. No mechanism covers them.
    # Absolute paths, command -p, hash -p, and a PATH replaced in a child
    # process (env PATH=... or a child shell that reassigns it) remain outside
    # interception: the pin binds only the runner's own shell. This runner
    # does not set -e: a rejected PATH assignment can abort the rest of its
    # line while later lines continue; a prefix assignment runs the command
    # with the pinned PATH. Skipped or unintercepted registered calls fail
    # invocation reconciliation; this detects bypasses, not prevents them.
    # Deliberately closing inherited descriptors
    # while clearing the environment can bypass recursion refusal and spawn
    # nested sessions outside timeout killpg containment. Not a process sandbox.
    # Intercepted siblings return 0; their failure propagation is outside
    # this check too.
    # The runner, its fixtures, this harness, and the fixed mutations exercised
    # here launch no route to python3 other than the executable fixtures or the
    # declared interpreter by absolute path on declared suite inputs (their
    # other launches: bash, /bin/sh running the fixture, env, and dirname). The
    # forwarded --vectors-only run and the modules it imports, themselves
    # declared suite inputs, take no process-launching or service route on that
    # path, and the environment filter below drops credential carriers from the
    # passed environment. This bounded code review, not PATH interception
    # alone, is the basis for omitting isolation.
    fixture = r'''#!/bin/sh
printf '%s\0' "$#" "$@" >> "$manifest_log" || exit 2
if [ "$#" -eq 4 ] && [ "$1" = "-I" ] && [ "$2" = "-B" ] \
    && [ "$3" = "$manifest_test" ] && [ "$4" = "--self-test" ]; then
  if [ "$manifest_fail_own" -ne 0 ]; then
    "$manifest_python" -I -B "$manifest_test" --self-test --vectors-only || exit "$?"
    exit "$manifest_fail_own"
  fi
  exec "$manifest_python" -I -B "$manifest_test" --self-test --vectors-only
fi
case " $* " in *_opf_pack_manifest.py*) exit 2;; esac
exit 0
'''
    # Preserve ordinary caller variables (including CI) so conditional
    # dispatch is exercised. Remove the execution controls and the credential
    # carriers matched below, then pin configuration and fixture variables;
    # not an environment sandbox: only the named patterns are dropped.
    # Preserve the pack twin's existing scratch cwd; caller-cwd dispatch is
    # outside this twin's coverage.
    with tempfile.TemporaryDirectory(prefix="opf-pack-registration-") as tmp, ExitStack() as resources:
        os.chmod(tmp, 0o700)
        marker = resources.enter_context(tempfile.TemporaryFile(dir=tmp))
        marker.write(marker_bytes)
        marker.flush()
        if os.pathsep in tmp:
            raise RuntimeError(identity + "/cannot-evaluate/pathsep")
        executable = Path(tmp) / "python3"
        executable.write_text(fixture, encoding="utf-8")
        executable.chmod(0o700)
        log = Path(tmp) / "argv.log"
        log.write_bytes(b"")
        log.chmod(0o600)
        env = {name: value for name, value in os.environ.items()
               if name not in ("BASH_ENV", "ENV", "SHELLOPTS", "BASHOPTS", "PS4")
               and not name.upper().startswith(("GIT_", "BASH_FUNC_", "PYTHON", "LD_",
                                                "SSH_", "AWS_", "GPG_"))
               and not any(marker in name.upper() for marker in
                           ("TOKEN", "SECRET", "PASSWORD", "PASSPHRASE",
                            "CREDENTIAL", "APIKEY", "API_KEY", "ACCESS_KEY",
                            "AUTH"))}
        env.update({name: tmp for name in env if name.startswith("XDG_")})
        env.update({"PATH": tmp + os.pathsep + os.defpath, "TMPDIR": tmp,
                    "HOME": tmp, "XDG_CONFIG_HOME": tmp, "XDG_CACHE_HOME": tmp,
                    "XDG_DATA_HOME": tmp, "XDG_STATE_HOME": tmp,
                    "XDG_CONFIG_DIRS": tmp, "XDG_DATA_DIRS": tmp,
                    "XDG_RUNTIME_DIR": tmp, "LC_ALL": "C",
                    "PYTHONDONTWRITEBYTECODE": "1", "manifest_log": str(log),
                    "manifest_python": sys.executable,
                    "manifest_test": str(here / "_opf_pack_manifest.py"),
                    "manifest_fail_own": str(fail_own)})

        def run_shell(body):
            with subprocess.Popen(
                    [bash, "--noprofile", "--norc", "-c", body, str(runner)],
                    cwd=tmp, env=env, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True, start_new_session=True,
                    pass_fds=(marker.fileno(),)) as proc:
                try:
                    stdout, stderr = proc.communicate(timeout=30)
                except subprocess.TimeoutExpired:
                    # Kill descendants even when the shell itself has exited.
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    try:
                        proc.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        # An escaped session may still hold a pipe. Closing it
                        # bounds collection; such processes are not contained.
                        proc.stdout.close()
                        proc.stderr.close()
                    raise RuntimeError(identity + "/cannot-evaluate/timeout") from None
                return subprocess.CompletedProcess(proc.args, proc.returncode, stdout, stderr)

        # Probe with exactly the runner's cwd, flags and environment. A noexec
        # fixture or unusable PATH must never fall through to the real gates.
        # Requires dirname on this PATH and executable /bin/sh; absence
        # fails closed as cannot-evaluate/interception, never a clean skip.
        probe = run_shell("type -P dirname >/dev/null && test -x /bin/sh && "
                          "type -P python3")
        if probe.returncode != 0 or probe.stdout != str(executable) + "\n":
            raise RuntimeError(identity + "/cannot-evaluate/interception")
        # No function stands in for python3: the pin keeps bare lookup on
        # the executable fixture even when the runner assigns PATH itself.
        proc = run_shell(_RUNNER_PATH_PIN + source)
        try:
            argv_log = log.read_bytes()
        except OSError as exc:
            raise RuntimeError(identity + "/cannot-evaluate/argv-log") from exc

    # NUL-framed records begin with argc. Any argument containing THIS
    # basename counts as an own-call attempt, even embedded -c source; require
    # one exact argv. Incidental mentions are conservatively attempts too.
    # Dynamically constructed names without that substring are not classified.
    # Diagnose malformed own calls before their exit or missing output.
    # Absent calls retain the existing return-code/pass-lines identities.
    fields = argv_log.split(b"\0")
    if fields.pop() != b"":
        raise AssertionError(identity + "/own-argv")
    own = []
    calls = []
    offset = 0
    basename = os.fsencode(Path(env["manifest_test"]).name)
    while offset < len(fields):
        count = fields[offset]
        offset += 1
        try:
            argc = int(count)
        except ValueError as exc:
            raise AssertionError(identity + "/own-argv") from exc
        if count != str(argc).encode("ascii") or argc < 0 or argc > len(fields) - offset:
            raise AssertionError(identity + "/own-argv")
        argv = tuple(fields[offset:offset + argc])
        offset += argc
        calls.append(argv)
        if any(basename in arg for arg in argv):
            own.append(argv)
    if own and own != [own_argv]:
        raise AssertionError(identity + "/own-argv")

    if proc.returncode != 0:
        # Only THIS suite is failed by the fixture, so it alone is named.
        lines = proc.stdout.splitlines()
        if fail_own and (
                "GATE FAILED: opf-pack-manifest-selftest (exit {})".format(fail_own)
                not in lines
                or lines[-2:] != ["FAILED GATES: opf-pack-manifest-selftest",
                                  "OPF STANDALONE SUBSET: FAILED"]):
            raise AssertionError(identity + "/failure-naming")
        raise AssertionError(identity + "/return-code")
    try:
        reports = [ast.literal_eval(line[len("PACK-MANIFEST "):])
                   for line in proc.stdout.splitlines()
                   if line.startswith("PACK-MANIFEST ")]
    except (SyntaxError, ValueError) as exc:
        raise AssertionError(identity + "/pass-lines") from exc
    if reports != [{"executed": expected, "failures": []}]:
        raise AssertionError(identity + "/pass-lines")

    if own != [own_argv]:
        raise AssertionError(identity + "/own-argv")
    # Missing, extra, reordered or re-argued sibling calls are unexpected
    # invocation evidence, even when every earlier identity passed.
    if calls != roster:
        raise AssertionError(identity + "/invocations")
    return roster


def _runner_routes(identity):
    import os
    import shlex
    import shutil

    # Declared dispatch routes beyond run_gate's direct "$@": command
    # (which bypasses shell functions), env, and a child bash process.
    # Each reaches python3 by PATH lookup, so only the fixture can answer.
    runner = Path(__file__).resolve().parent / "run_all_checks.sh"
    source = runner.read_text(encoding="utf-8")
    dispatch = 'if "$@"; then'
    if source.count(dispatch) != 1:
        raise AssertionError(identity + "/red-fixture")
    bash = shutil.which("bash")
    if bash is None:
        raise RuntimeError(identity + "/cannot-evaluate/bash")
    child = shlex.quote(os.path.abspath(bash)) + """ --noprofile --norc -c 'exec "$@"' _"""
    for route, prefix in (("command", "command"), ("env", "env"),
                          ("child-shell", child)):
        yield route, source.replace(dispatch, "if " + prefix + ' "$@"; then', 1)


def _runner_non_readable_fd_checks():
    import os
    import subprocess
    import tempfile

    kinds = [("write-only", os.O_WRONLY | os.O_APPEND)]
    if hasattr(os, "O_PATH"):
        kinds.append(("path", os.O_PATH))
    # Run the full self-test once per non-readable inherited 37-byte fd kind.
    # Suppress only this self-spawning helper in each child; keep its other
    # vectors, registration checks and REDs enabled.
    for kind, flags in kinds:
        identity = "runner/pack-manifest-registration/inherited-" + kind + "-fd"
        with tempfile.TemporaryDirectory(prefix="opf-" + kind + "-fd-") as tmp:
            os.chmod(tmp, 0o700)
            log = Path(tmp) / "ordinary.log"
            log.write_bytes(b"x" * 37)
            log.chmod(0o600)
            fd = os.open(log, flags)
            try:
                child = (
                    "import fcntl, importlib, os, sys\n"
                    "from pathlib import Path\n"
                    "from unittest.mock import patch\n"
                    f"assert os.fstat({fd}).st_size == 37\n"
                    f"flags = fcntl.fcntl({fd}, fcntl.F_GETFL)\n"
                    f"assert flags & os.O_ACCMODE == {flags & os.O_ACCMODE}\n"
                    f"assert flags & {flags} == {flags}\n"
                    "sys.argv = sys.argv[1:]\n"
                    "sys.path.insert(0, str(Path(sys.argv[0]).parent))\n"
                    "module = importlib.import_module(Path(sys.argv[0]).stem)\n"
                    "with patch.object(module, '_runner_non_readable_fd_checks'):\n"
                    "    raise SystemExit(module.main())\n")
                try:
                    # Deliberate fast-fail ceiling for this regression child.
                    proc = subprocess.run(
                        [sys.executable, "-I", "-B", "-c", child,
                         str(Path(__file__).resolve()), "--self-test"],
                        pass_fds=(fd,), capture_output=True, text=True, timeout=300)
                except Exception as exc:
                    print(identity + ": child launch failed: {!r}".format(exc), file=sys.stderr)
                    raise AssertionError(identity) from exc
                if proc.returncode != 0:
                    # Surface the child's own diagnostics; the identity stays exact.
                    print(identity + ": child rc={}\n{}".format(proc.returncode, proc.stderr),
                          file=sys.stderr)
                    raise AssertionError(identity)
            finally:
                os.close(fd)
        print("PASS " + identity)


def _runner_red_checks(expected):
    import os
    import shlex
    import subprocess
    import tempfile
    from unittest.mock import patch

    runner = Path(__file__).resolve().parent / "run_all_checks.sh"
    source = runner.read_text(encoding="utf-8")
    identity = "runner/pack-manifest-registration"
    anchor = '  local name="$1"; shift\n'
    if source.count(anchor) != 1:
        raise AssertionError(identity + "/red-fixture")

    def red(label, call, error, wanted):
        try:
            call()
        except error as exc:
            if str(exc) != wanted:
                raise AssertionError(identity + "/" + label + "/wrong-red") from exc
        except Exception as exc:
            raise AssertionError(identity + "/" + label + "/wrong-error") from exc
        else:
            raise AssertionError(identity + "/" + label + "/not-red")
        print("RED {} -> {}".format(label, wanted))

    # Exercise the actual environment passed to the runner, using synthetic
    # values only. Check lowercase and mixed-case credential names as well as
    # uppercase names, while preserving ordinary conditional-dispatch inputs.
    credentials = ("GH_TOKEN", "api_token", "GitHub_ToKeN", "client_secret",
                   "db_password", "key_passphrase", "cloud_credential",
                   "service_apikey", "service_api_key", "service_access_key",
                   "npm_config__authToken", "ssh_agent", "Aws_Profile", "gpg_home")
    popen = subprocess.Popen

    def checked_environment(*args, **kwargs):
        env = kwargs["env"]
        if any(name in env for name in credentials):
            raise AssertionError(identity + "/credential-environment")
        if env.get("CI") != "true" or env.get("BUILD_NUMBER") != "fixture-build":
            raise AssertionError(identity + "/ordinary-environment")
        return popen(*args, **kwargs)

    with patch.dict(os.environ, dict.fromkeys(credentials, "synthetic-only") | {
            "CI": "true", "BUILD_NUMBER": "fixture-build"}), \
            patch("subprocess.Popen", side_effect=checked_environment) as launch:
        _runner_check(expected)
        if not launch.called:
            raise AssertionError(identity + "/environment-not-exercised")
    print("PASS " + identity + "/credential-environment")

    # Unsupported expansion in any registration word refuses before launch.
    original_read_text = Path.read_text
    for label, old, new in (
        ("roster-braced-here", "$here/", "${here}/"),
        ("roster-variable", "$here/", "$other/"),
        ("roster-name-variable", "opf-homes-selftest", "opf-$other-selftest"),
    ):
        roster_source = source.replace(old, new, 1)
        if roster_source == source:
            raise AssertionError(identity + "/red-fixture")

        def read_roster(path, *args, **kwargs):
            if path == runner:
                return roster_source
            return original_read_text(path, *args, **kwargs)

        with patch.object(Path, "read_text", read_roster), \
                patch("subprocess.Popen", side_effect=AssertionError(
                    identity + "/roster/unexpected-launch")) as launch:
            red(label, lambda: _runner_check(expected), RuntimeError,
                identity + "/cannot-evaluate/roster")
            if launch.called:
                raise AssertionError(identity + "/roster/unexpected-launch")

    # Set CI in the caller, not in the constructed runner environment.
    with patch.dict(os.environ, {"CI": "true"}):
        red("ci-conditional-skip", lambda: _runner_check(
            expected, source.replace(
                anchor, anchor + '  case "${CI:-}:$name" in '
                '?*:opf-pack-manifest-selftest) return 0;; esac\n', 1)),
            AssertionError, identity + "/pass-lines")

    # Exit from the dispatcher before the runner can report success.
    red("return-code", lambda: _runner_check(
        expected, source.replace(anchor, anchor + "  exit 1\n", 1)),
        AssertionError, identity + "/return-code")

    # Run the real vector leg, then fail THIS suite inside the fixture.
    def own_failure(text, status=7):
        label = "own-suite-failure" if status == 7 else "own-suite-failure-" + str(status)
        red(label, lambda: _runner_check(
            expected, text, fail_own=status), AssertionError, identity + "/return-code")

    for status in (1, 2, 7):
        own_failure(source, status)
    propagation = ('  if "$@"; then :; else\n'
                   '    local rc=$?\n'
                   '    failed=1\n'
                   '    failed_names="${failed_names:+${failed_names}, }${name}"\n'
                   '    echo "GATE FAILED: ${name} (exit ${rc})"\n'
                   '  fi')
    if source.count(propagation) != 1:
        raise AssertionError(identity + "/red-fixture")

    # The failure RED must go not-red if run_gate swallows the suite's exit.
    red("swallowed-own-failure", lambda: own_failure(
        source.replace(propagation, '  "$@" || true', 1)),
        AssertionError, identity + "/own-suite-failure/not-red")

    # A failure that still propagates must also be named and listed.
    listing = '  echo "FAILED GATES: ${failed_names}"\n'
    if source.count(listing) != 1:
        raise AssertionError(identity + "/red-fixture")
    for label, text in (
        ("unnamed-own-failure", source.replace(
            propagation, '  if "$@"; then :; else failed=1; fi', 1)),
        ("unlisted-own-failure", source.replace(listing, "", 1)),
    ):
        red(label, lambda text=text: _runner_check(expected, text, fail_own=7),
            AssertionError, identity + "/failure-naming")

    # Selective wrappers must defeat the corresponding failure RED.
    for status in (1, 2):
        wrapper = ('tolerate_own() { "$@"; local rc=$?; if [ "$rc" -eq '
                   + str(status) + ' ]; then return 0; fi; return "$rc"; }\n')
        mutant = wrapper + source.replace(
            anchor, anchor + '  set -- tolerate_own "$@"\n', 1)
        red("tolerate-" + str(status),
            lambda: own_failure(mutant, status), AssertionError,
            identity + "/own-suite-failure-" + str(status) + "/not-red")

    # Suppressed output cannot hide additional or re-argued own-suite calls.
    for label, command in (
        ("duplicate-own-call", '  "$@" >/dev/null 2>&1'),
        ("wrong-own-argv", '  "$@" --unexpected >/dev/null 2>&1 || true'),
        ("embedded-own-call", '  python3 -I -B -c "import runpy; '
         "runpy.run_path('$here/_opf_pack_manifest.py', run_name='__main__')"
         '" --self-test >/dev/null 2>&1 || true'),
    ):
        red(label, lambda command=command: _runner_check(
            expected, source.replace(propagation, propagation + "\n" + command, 1)),
            AssertionError, identity + "/own-argv")

    # Drop a required flag from exactly this suite's registration.
    own_lines = [line for line in source.splitlines(keepends=True)
                 if line.startswith('run_gate "opf-pack-manifest-selftest"')]
    if len(own_lines) != 1 or own_lines[0].count(" --self-test") != 1:
        raise AssertionError(identity + "/red-fixture")
    red("dropped-own-flag", lambda: _runner_check(
        expected, source.replace(own_lines[0],
                                 own_lines[0].replace(" --self-test", "", 1), 1)),
        AssertionError, identity + "/own-argv")

    # Extra or missing sibling calls are unexpected invocation evidence.
    siblings = [line for line in source.splitlines(keepends=True)
                if line.startswith("run_gate ") and line not in own_lines]
    if not siblings:
        raise AssertionError(identity + "/red-fixture")
    for label, text in (
        ("unexpected-call", source.replace(
            propagation, propagation + "\n  python3 -I -B -c pass >/dev/null 2>&1 || true", 1)),
        ("dropped-sibling", source.replace(siblings[0], "", 1)),
    ):
        red(label, lambda text=text: _runner_check(expected, text),
            AssertionError, identity + "/invocations")

    # Presence, including an empty value, must refuse before any bash launch.
    for value in ("", "nested-argv.log"):
        with patch.dict(os.environ, {"manifest_log": value}):
            with patch("subprocess.Popen", side_effect=AssertionError(
                    identity + "/recursion/unexpected-launch")) as launch:
                red("nested-invocation", lambda: _runner_check(expected), RuntimeError,
                    identity + "/cannot-evaluate/recursion")
                if launch.call_count:
                    raise AssertionError(identity + "/recursion/unexpected-launch")

    # Scrub only our registration's environment. Substitute a bounded entry
    # probe for the suite script: it loads the real runner_check, but forbids
    # every nested Popen even if the recursion guard is reverted. A nonzero
    # outer runner exit alone is insufficient: require the exact refusal and
    # zero launch attempts recorded by the child after env -i.
    # Replacing sys.executable with PATH-selected python3 is non-discriminating
    # on a host where sys.executable is /usr/bin/python3; this case alone
    # does not verify alternate-interpreter selection on that host.
    with tempfile.TemporaryDirectory(prefix="opf-recursion-red-") as tmp:
        os.chmod(tmp, 0o700)
        report = Path(tmp) / "refusal.txt"
        nested = Path(tmp) / Path(__file__).name
        nested.write_text(
            "import os, runpy\n"
            "from pathlib import Path\n"
            "from unittest.mock import patch\n"
            f"scope = runpy.run_path({str(Path(__file__).resolve())!r})\n"
            f"assert {'manifest_log'!r} not in os.environ\n"
            "with patch('subprocess.Popen', side_effect=AssertionError('nested launch')) as launch:\n"
            "    try:\n"
            "        scope['_runner_check'](())\n"
            "    except RuntimeError as exc:\n"
            "        assert not launch.called\n"
            f"        Path({str(report)!r}).write_text(str(exc), encoding='utf-8')\n"
            "    else:\n"
            "        raise AssertionError('recursion accepted')\n"
            "raise SystemExit(2)\n", encoding="utf-8")
        nested.chmod(0o600)
        own_line = own_lines[0]
        script_arg = '"$here/_opf_pack_manifest.py"'
        if own_line.count("python3 ") != 1 or own_line.count(script_arg) != 1:
            raise AssertionError(identity + "/red-fixture")
        scrubbed = own_line.replace(
            "python3 ", "env -i PATH=/usr/bin:/bin " + shlex.quote(sys.executable) + " ",
            1).replace(script_arg, shlex.quote(str(nested)), 1)
        refusal_identity = identity + "/scrubbed-environment/wrong-refusal"
        try:
            try:
                _runner_check(expected, source.replace(own_line, scrubbed, 1))
            except AssertionError as exc:
                if str(exc) != identity + "/return-code":
                    raise
            else:
                raise AssertionError("scrubbed runner accepted")
            refusal = report.read_text(encoding="utf-8")
        except Exception as exc:
            # Missing/unreadable reports and unexpected runner outcomes are
            # failures of this RED, not harness cannot-evaluate outcomes.
            raise AssertionError(refusal_identity) from exc
        if refusal != identity + "/cannot-evaluate/recursion":
            raise AssertionError(refusal_identity)
        # The child writes this exact report only after asserting zero Popen
        # attempts. Announce the RED only once that evidence has been read.
        print("RED scrubbed-environment -> " + identity + "/cannot-evaluate/recursion")
        print("PASS " + identity + "/scrubbed-environment/no-nested-launch")

    # A harmless competing executable makes removing the PATH pin safe.
    # Check its own evidence too: zero calls with the pin, the complete
    # on-disk roster without it. Exact NUL framing rejects malformed logs.
    with tempfile.TemporaryDirectory(prefix="opf-runner-path-") as tmp:
        os.chmod(tmp, 0o700)
        if os.pathsep in tmp:
            raise RuntimeError(identity + "/cannot-evaluate/pathsep")
        competing_log = Path(tmp) / "competing-argv.log"
        competing_log.write_bytes(b"")
        competing_log.chmod(0o600)
        stub = Path(tmp) / "python3"
        stub.write_text(
            "#!/bin/sh\nprintf '%s\\0' \"$#\" \"$@\" >> "
            + shlex.quote(str(competing_log)) + " || exit 2\nexit 0\n", encoding="utf-8")
        stub.chmod(0o700)

        def check_competing_log(calls):
            try:
                actual = competing_log.read_bytes()
            except OSError as exc:
                raise RuntimeError(identity + "/cannot-evaluate/competing-argv-log") from exc
            wanted = b"".join(
                b"\0".join((str(len(argv)).encode("ascii"), *argv)) + b"\0"
                for argv in calls)
            if actual != wanted:
                raise AssertionError(identity + "/competing-invocations")

        changed_path = "PATH=" + shlex.quote(tmp) + ":$PATH\n" + source
        roster = _runner_check(expected, changed_path)
        check_competing_log([])
        print("PASS " + identity + "/in-runner-path")

        original_popen = subprocess.Popen
        removed = 0

        def without_pin(*args, **kwargs):
            nonlocal removed
            command = list(args[0])
            if command[4].startswith(_RUNNER_PATH_PIN):
                command[4] = command[4][len(_RUNNER_PATH_PIN):]
                removed += 1
            return original_popen(command, *args[1:], **kwargs)

        with patch("subprocess.Popen", side_effect=without_pin):
            red("removed-path-pin", lambda: _runner_check(expected, changed_path),
                AssertionError, identity + "/pass-lines")
        if removed != 1:
            raise AssertionError(identity + "/in-runner-path/removed-count")

        check_competing_log(roster)
        print("PASS " + identity + "/removed-path-pin/invocations")
        # The empty-log assertion discriminates: without the pin, calls appear.
        red("competing-log-not-empty", lambda: check_competing_log([]),
            AssertionError, identity + "/competing-invocations")
        competing_log.unlink()
        red("missing-competing-log", lambda: check_competing_log(roster),
            RuntimeError, identity + "/cannot-evaluate/competing-argv-log")
        competing_log.write_bytes(b"malformed")
        red("malformed-competing-log", lambda: check_competing_log(roster),
            AssertionError, identity + "/competing-invocations")

    # Remove every execute bit, including for root. Permit only the probe:
    # a reverted interception guard must never launch the real runner.
    original_chmod = Path.chmod
    original_popen = subprocess.Popen
    launches = 0
    probe_body = ("type -P dirname >/dev/null && test -x /bin/sh && "
                  "type -P python3")

    def non_executable(path, mode, *args, **kwargs):
        if path.name == "python3":
            mode = 0o600
        return original_chmod(path, mode, *args, **kwargs)

    def probe_only(*args, **kwargs):
        nonlocal launches
        launches += 1
        command = args[0] if args else kwargs.get("args", ())
        if (launches > 1 or len(command) != 6 or command[3] != "-c"
                or command[4] != probe_body):
            raise AssertionError(identity + "/interception/unexpected-launch")
        return original_popen(*args, **kwargs)

    with patch.object(Path, "chmod", non_executable), \
            patch("subprocess.Popen", side_effect=probe_only):
        red("non-executable-fixture", lambda: _runner_check(expected), RuntimeError,
            identity + "/cannot-evaluate/interception")
        if launches != 1:
            raise AssertionError(identity + "/interception/launch-count")

    # Remove dirname from the probe's PATH while retaining the fixture.
    # The exact-body/launch-count guard also prevents a bypassed probe from
    # reaching a real runner when this interception check is reverted.
    launches = 0

    def without_dirname(*args, **kwargs):
        kwargs["env"] = dict(kwargs["env"], PATH=kwargs["cwd"])
        return probe_only(*args, **kwargs)

    with patch("subprocess.Popen", side_effect=without_dirname):
        red("missing-dirname", lambda: _runner_check(expected), RuntimeError,
            identity + "/cannot-evaluate/interception")
        if launches != 1:
            raise AssertionError(identity + "/interception/launch-count")

    # Discriminates only where TMPDIR has no default ACL and the process
    # lacks CAP_DAC_OVERRIDE (root commonly has it in CI containers).
    # Either a default ACL overriding umask or that capability makes this
    # case non-discriminating: it can pass with or without the chmods.
    saved = os.umask(0o200)
    try:
        try:
            _runner_check(expected)
        except Exception as exc:
            raise AssertionError(identity + "/umask-0200") from exc
    finally:
        os.umask(saved)
    print("PASS " + identity + "/umask-0200")

    # Block every launch so a reverted guard cannot execute a real gate.
    # Reset tempfile's cache as well as TMPDIR to exercise this exact directory.
    with tempfile.TemporaryDirectory(prefix="opf-path" + os.pathsep) as tmp:
        with patch.dict(os.environ, {"TMPDIR": tmp}), patch.object(tempfile, "tempdir", tmp):
            with patch("subprocess.Popen", side_effect=AssertionError(
                    identity + "/pathsep/unexpected-launch")) as launch:
                red("tmpdir-pathsep", lambda: _runner_check(expected), RuntimeError,
                    identity + "/cannot-evaluate/pathsep")
                if launch.call_count:
                    raise AssertionError(identity + "/pathsep/unexpected-launch")

    _runner_non_readable_fd_checks()


def _runner_registration_test(expected):
    runner = Path(__file__).resolve().parent / "run_all_checks.sh"
    source = runner.read_text(encoding="utf-8")
    _runner_check(expected, source)
    print("PASS runner/pack-manifest-registration")
    for route, text in _runner_routes("runner/pack-manifest-registration"):
        _runner_check(expected, text)
        print("PASS runner/pack-manifest-registration/route-" + route)
    lines = [line for line in source.splitlines(keepends=True)
             if line.startswith('run_gate "opf-pack-manifest-selftest"')]
    if len(lines) != 1:
        raise AssertionError("runner/pack-manifest-unique-registration")
    # Delete only this registration; a manifest refresh cannot repair the
    # dedicated assertion because it never reads the release manifest.
    try:
        _runner_check(expected, source.replace(lines[0], "", 1))
    except AssertionError as exc:
        if str(exc) != "runner/pack-manifest-registration/pass-lines":
            raise
    else:
        raise AssertionError("runner/pack-manifest-registration-not-red")
    print("RED own-dispatch -> runner/pack-manifest-registration/pass-lines")
    _runner_red_checks(expected)


def self_test(vectors_only=False):
    """0 success, 1 discriminator failure, 2 harness cannot-evaluate.

    Guard mutations are local, restored by mock.patch, and judged solely by
    the same status discriminator used for the unmodified parser. They prove
    sensitivity only for the explicitly enumerated guards, not all mutations.
    """
    from unittest.mock import patch

    failures = []
    executed = []

    def check(name, condition):
        executed.append(name)
        if not condition:
            failures.append(name)

    try:
        empty = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        check("TG-23/root-empty", compute_root(b"") == empty)
        check("TG-23/root-abc", compute_root(b"abc") ==
              "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        check("TG-23/tree-empty", compute_tree([]) == empty)
        check("TG-23/tree-row", compute_tree([{"path": "a", "sha256": "0" * 64}]) ==
              "70dd851c0eb5019ec6ecf0c6b0470392160f4dbaaa34fd07a6f32e0ff122f45e")
        check("TG-23/root-fixture", compute_root(_fixture()) ==
              "f1f587808aa56bb3b0efe155d37e99fa9bce284b3c5251c27ca61275bc799c7d")
        # Encoding/order vector includes UTF-8 and unequal, nonempty rows.
        rows = [{"path": "\u00e9", "sha256": "2" * 64},
                {"path": "z", "sha256": "1" * 64}]
        check("TG-23/tree-utf8-order", compute_tree(rows) ==
              "81a456976d598ff5643e1c54395e9f8f364a6578db971c7a5d3c95db3920022b")
        check("TG-19/positive", parse_root_txt(b"sha256:" + b"a" * 64 + b"\n") == "a" * 64)
        root_bad = (
            b"sha256:" + b"a" * 63 + b"\n",
            b"sha256:" + b"A" * 64 + b"\n",
            b"sha256:" + b"a" * 64,
            b"sha256:" + b"a" * 64 + b"\n\n",
            b"sha256:" + b"a" * 64 + b"\r\n",
            b"sha256:" + b"a" * 63 + b"\xff\n",
            b"sha512:" + b"a" * 64 + b"\n",
        )
        for index, raw in enumerate(root_bad):
            result = parse_root_txt(raw)
            check("TG-19/invalid-" + str(index),
                  isinstance(result, AdoptValidation) and result.status == INVALID)
        for raw in (None, "", bytearray(b"x")):
            result = parse_root_txt(raw)
            check("TG-19/type-" + type(raw).__name__,
                  isinstance(result, AdoptValidation) and result.status == CANNOT_EVALUATE)

        cases = _test_vectors()
        for case in cases:
            check("TG-24/" + case[0], _case_passes(case))
        by_name = {case[0]: case for case in cases}
        check("unique-case-names", len(by_name) == len(cases))
        # development_ok=True (a caller reading this repository's own working-tree manifest) admits exactly
        # X.Y.Z-dev and nothing else the default refuses: every other release-version vector stays INVALID.
        development = by_name["version-development"][1]
        check("TG-24/version-development-ok",
              _case_passes(("version-development-ok", development, VALID), development_ok=True))
        for name, raw, want in cases:
            if name.startswith("version-") and name != "version-development":
                check("TG-24/" + name + "/development-ok",
                      _case_passes((name, raw, want), development_ok=True))

        # Inclusive caps, then one unit over; no huge allocations are needed.
        module = sys.modules[__name__]
        base = _fixture()
        for cap, boundary in (("MAX_FILE_BYTES", len(base)),
                              ("MAX_ENTRIES", 3), ("MAX_PATH_BYTES", 3)):
            with patch.object(module, cap, boundary):
                check(cap + "/at", _case_passes(("at", base, VALID)))
            with patch.object(module, cap, boundary - 1):
                check(cap + "/over", _case_passes(("over", base, INVALID)))
        for cap in ("MAX_FILE_BYTES", "MAX_ENTRIES", "MAX_PATH_BYTES", "MAX_DEPTH"):
            with patch.object(module, cap, True):
                check(cap + "/bad-control",
                      _case_passes(("control", base, CANNOT_EVALUATE)))
        # Separate source and artifact depth discriminators, still one field.
        for locus, old in (
            ("source", b'[[sources]]\npath = "a"'),
            ("artifact", b'artifact-id = "file:a"\npath = "a"'),
        ):
            changed = base.replace(old, old.replace(b'"a"', b'"a/b"'), 1)
            with patch.object(module, "MAX_DEPTH", 2):
                check(locus + "-depth/at", _case_passes(("depth", changed, VALID)))
            with patch.object(module, "MAX_DEPTH", 1):
                check(locus + "-depth/over", _case_passes(("depth", changed, INVALID)))
        utf8_paths = base.replace(b'path = "a"', 'path = "\\u00e9"'.encode("utf-8"))
        with patch.object(module, "MAX_PATH_BYTES", 6):
            check("utf8-path-budget/at", _case_passes(("utf8", utf8_paths, VALID)))
        with patch.object(module, "MAX_PATH_BYTES", 5):
            check("utf8-path-budget/over", _case_passes(("utf8", utf8_paths, INVALID)))
        with patch.object(tomllib, "loads", return_value=[]):
            check("top-container", _case_passes(("top", base, CANNOT_EVALUATE)))
        with patch.object(tomllib, "loads", side_effect=RecursionError):
            check("recursion", _case_passes(("recursion", base, CANNOT_EVALUATE)))
        with patch.object(tomllib, "loads", side_effect=OSError):
            check("unexpected-error", _case_passes(("error", base, CANNOT_EVALUATE)))
        with patch.object(tomllib, "loads", side_effect=KeyboardInterrupt):
            try:
                parse_manifest(base)
            except KeyboardInterrupt:
                check("cancellation", True)
            else:
                check("cancellation", False)

        # Deliberately remove exactly one named guard. The unchanged negative
        # fixture must now yield VALID AND its original discriminator go red.
        mutations = (
            ("manifest-keys", "unknown-top"),
            ("release-version", "version-\"1.0.0-rc1\""),
            ("release-version-development", "version-development"),
            ("opf-version", "opf-version-\"2.0\""),
            ("format-vocabulary", "format-2"),
            ("source-size", "size-true"),
            ("source-unique", "duplicate-source"),
            ("source-order", "unsorted-source"),
            ("artifact-kind", "unknown-kind"),
            ("artifact-unique", "duplicate-id"),
            ("source-artifact-consistency", "digest-conflict"),
            ("artifact-coverage-consistency", "coverage-conflict"),
        )
        original = _require
        for guard, name in mutations:
            def disabled(condition, candidate_guard, status=INVALID, skip=guard):
                if candidate_guard != skip:
                    original(condition, candidate_guard, status)
            with patch.object(module, "_require", disabled):
                case = by_name[name]
                _, result = parse_manifest(case[1])
                check("RED/" + guard,
                      result.status == VALID and not _case_passes(case))
        for cap, boundary, guard in (
            ("MAX_FILE_BYTES", len(base), "manifest-byte-bound"),
            ("MAX_ENTRIES", 3, "manifest-entry-bound"),
            ("MAX_PATH_BYTES", 3, "manifest-path-byte-bound"),
        ):
            def disabled(condition, candidate_guard, status=INVALID, skip=guard):
                if candidate_guard != skip:
                    original(condition, candidate_guard, status)
            with patch.object(module, cap, boundary - 1):
                with patch.object(module, "_require", disabled):
                    check("RED/" + guard,
                          _case_passes(("disabled", base, VALID))
                          and not _case_passes(("over", base, INVALID)))
        if not vectors_only and not failures:
            _runner_registration_test(executed)
    except AssertionError as exc:
        print("PACK-MANIFEST FAIL:", str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print("PACK-MANIFEST CANNOT_EVALUATE:", type(exc).__name__, str(exc),
              file=sys.stderr)
        return 2
    print("PACK-MANIFEST", {"executed": executed, "failures": failures})
    return int(bool(failures))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--vectors-only", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if not args.self_test:
        parser.error("--self-test is required; use the library for parsing")
    return self_test(vectors_only=args.vectors_only)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    sys.exit(main())
