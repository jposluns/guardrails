#!/usr/bin/env python3
"""Shared, data-only release-manifest grammar.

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
            "error: _pack_manifest.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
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

# Required for direct execution under python3 -I: _semver sits beside this file.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _semver import _parse as _parse_version  # noqa: E402
from _semver import parse_tree_version as _parse_tree_version  # noqa: E402

# Inlined, so this module imports no _opf_* module: the status strings (opf/tools/_opf_store.py,
# re-exported by _opf_adopt), the parser caps (opf/tools/_opf_adopt_plan.py), and the result carrier
# and the two path and token predicates (opf/tools/_opf_adopt.py), byte for byte. Until the release
# that deletes opf/, opf/tools/_opf_pack_manifest.py keeps its own copy and no check holds the two alike.
# The two self-tests are not alike: four checks are new here, three vectors with a digest in capitals and one
# case that pins the four caps, and the opf file's self-test does not have them.
VALID = "VALID"
INVALID = "INVALID"                    # an opf store whose schema is violated (a fail-closed finding)
CANNOT_EVALUATE = "CANNOT-EVALUATE"    # unreadable/unresolvable/ambiguous: stop, never a silent pass

MAX_ENTRIES = 10000
MAX_DEPTH = 32
MAX_PATH_BYTES = 1024 * 1024
MAX_FILE_BYTES = 8 * 1024 * 1024


class AdoptValidation:
    __slots__ = ("status", "findings")

    def __init__(self, status, findings=None):
        self.status = status              # VALID / INVALID / CANNOT_EVALUATE
        self.findings = findings or []


def _is_contained_relpath(value):
    """A store-relative, contained path: a non-empty str with no control character, not absolute, and with
    no `.` or `..` component (guard-input-soundness: a plan/receipt path is an adopter-store-relative
    locator, never an absolute or traversing path). Every control character is rejected, mirroring
    `_is_token`'s no-control rule (C0 controls and DEL, the C1 controls 0x80-0x9F, and the Unicode line/
    paragraph separators U+2028/U+2029, so NUL is one case of the wider class): an embedded newline or tab
    in a path would otherwise be a latent line-injection vector for the line-oriented TOML the engine PRs
    parse. Windows drive/backslash forms are refused too."""
    if not isinstance(value, str) or not value:
        return False
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F or 0x80 <= ord(ch) <= 0x9F
           or ch in ("\u2028", "\u2029") for ch in value):
        return False
    if value.startswith("/") or value.startswith("\\"):
        return False
    if re.match(r"^[A-Za-z]:", value):        # a drive-lettered absolute path
        return False
    if "\\" in value:                         # any backslash is refused (no Windows path forms)
        return False
    if value == ".":                          # the store root itself (e.g. store_root = ".")
        return True
    parts = value.split("/")
    return all(p not in ("", ".", "..") for p in parts)


def _is_contained_filepath(value):
    """A store-relative, contained FILE path: `_is_contained_relpath` AND not the store-root directory `.`
    (guard-input-soundness / field-precision: a file operand names a FILE, so its locator can never be `.`,
    the directory itself). `_is_contained_relpath` already rejects every other pure-directory form (a
    trailing slash yields an empty component, refused), so `.` is the only extra case a file field must
    reject beyond the contained-relpath check. A store-root or directory field keeps the `.` allowance and
    uses `_is_contained_relpath`; a create/retire/move/import/enable-hook/record-adoption operand uses this."""
    return _is_contained_relpath(value) and value != "."


def _is_token(value):
    """A non-empty single-line string token (no control characters, no line breaks). Rejects C0 controls
    and DEL, the C1 controls (0x80-0x9F, which include NEL U+0085), and the Unicode line/paragraph
    separators U+2028/U+2029, so the guard matches its no-control/no-line-break contract across the whole
    code-point space rather than only the ASCII range."""
    if not isinstance(value, str) or not value:
        return False
    return not any(ord(ch) < 0x20 or ord(ch) == 0x7F or 0x80 <= ord(ch) <= 0x9F
                   or ch in ("\u2028", "\u2029") for ch in value)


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
    # Digests in capitals, each where no other refusal can hold it: the tree digest, a source row that no
    # artifact row repeats, and the managed-block row, which the source comparison does not cover.
    tree_digest = b"70dd851c0eb5019ec6ecf0c6b0470392160f4dbaaa34fd07a6f32e0ff122f45e"
    flip("tree-digest-upper", base, tree_digest, tree_digest.upper())
    flip("source-digest-upper", base, b'path = "a"\nbytes = 0\nsha256 = "' + b"0" * 64,
         b'path = "b"\nbytes = 0\nsha256 = "' + b"A" * 64)
    flip("block-digest-upper", base, b"1" * 64, b"B" * 64)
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


def self_test(vectors_only=False):
    """0 success, 1 discriminator failure, 2 harness cannot-evaluate.

    Guard mutations are local, restored by mock.patch, and judged solely by
    the same status discriminator used for the unmodified parser. They prove
    sensitivity only for the explicitly enumerated guards, not all mutations.
    vectors_only is kept so the signature matches the opf file; no caller in this repository
    passes it, and it changes nothing: the runner-registration
    leg reads opf/tools/run_all_checks.sh and stays with opf/tools/_opf_pack_manifest.py.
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

        check("caps/values", (MAX_ENTRIES, MAX_DEPTH, MAX_PATH_BYTES, MAX_FILE_BYTES)
              == (10000, 32, 1048576, 8388608))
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
