#!/usr/bin/env python3
"""Plugin release builder: the byte-deterministic plugin archives and the hosted marketplace. Stdlib only,
offline, fail-closed.

Packaging change 3. It packs each plugin root the repository marketplace (.claude-plugin/marketplace.json)
lists into one zip, and renders the hosted marketplace a url marketplace source points at. The fleet plugin
distribution standard of 2026-11-15 sets the names and places:

  site/downloads/<plugin>-plugin-<V>.zip  served at SITE_ORIGIN + /downloads/<plugin>-plugin-<V>.zip
  site/marketplace.json                   served at SITE_ORIGIN + /marketplace.json (the site root)
  site/downloads/SHA256SUMS               the versioned zips' digests, sha256sum format (no alias, no
                                          unversioned file)
  site/_redirects (one generated block)   /downloads/<plugin>-plugin-latest.zip answering 302 (never 301)
                                          to the current versioned archive; an alias has no bytes of its own

The skill plugin's archive is aiqt-plugin-<V>.zip as the standard names it. The hooks plugin's archive is
aiqt-hooks-plugin-<V>.zip, the same <plugin>-plugin-<V> rule, as the maintainer ruled for the two-plugin
layout (the standard names one plugin per project): each archive has its own SHA256SUMS line and its own
latest alias. The versioned skill archive is aiqt-skill-<V>.zip for every skill version (skill_archive_name,
the one spelling this tool and check_artifact_checksums use, with no change of name at 1.1.1);
tools/gen_skill.py writes it and the 1.1.1 freeze owns its
/downloads/aiqt-latest.zip 302 line in site/_redirects. That line sits outside the generated block, so this
tool keeps it byte for byte and never lists the alias in SHA256SUMS.

The archive (deterministic_zip). Members are every regular file under the plugin root, sorted by their
ASCII path relative to that root, so the root sits at the top of the zip (.claude-plugin/plugin.json has no
prefix directory). Each member has the date 1980-01-01 00:00:00, STORED (no compression, so the bytes never
depend on the zlib version), create_system 3, mode 0644 and no extra field or comment; there are no
directory entries. These are the settings gen_skill.render_zip pins for the skill zip, and the self-test
compares the bytes with gen_skill._contract_zip, the byte-level oracle. The member walk reads with lstat and
refuses (exit 2, writing nothing) a symlink, a hard link (st_nlink other than 1), a FIFO or other non-regular
entry, a name that is not ASCII or holds a backslash, a colon or a `..` component, a file that no target in
.aiqt/gensrc.json covers (a stray such as __pycache__), and any member named marketplace.json (the digest
cycle guard below). Each file is then opened with O_NOFOLLOW and O_NONBLOCK and refused when fstat does not
show a regular file, so an entry swapped after the lstat neither follows a link nor blocks on a FIFO. The
self-test T4 asserts each refusal by its own reason, not by the exit code alone.

Identity and dependency gate, read from the plugin.json inside each built archive (never from disk): name
equals the marketplace entry name and the plugin directory name; version equals the release version <V> and
the marketplace entry version when that is present. Each dependency names another plugin of the same
marketplace, written "<name>", "<name>@<marketplace>" or an object with name, an optional marketplace equal
to this marketplace and an optional version equal to <V> exactly; a foreign marketplace (it would escape the
pin), an unknown plugin or any range is refused (exit 2). The range grammar is undocumented (plan U4).
Skill placement, read from the same built archives: only the skill plugin aiqt (SKILL_PLUGIN_NAME) may carry a
member under skills/. The hooks plugin declares a dependency on it instead of carrying a copy, and plugin skills
are namespaced, so a skills/ member in any other archive would load the chat skill twice: refused (exit 2, T15).

The hosted marketplace (render_catalog) copies the repository marketplace, key order kept, and replaces only
each plugin entry's source with {"source": "archive", "url": "https://aiqt.ai/downloads/<plugin>-plugin-
<V>.zip", "sha256": "<64 lowercase hex>"}. The URL prefix is the literal SITE_ORIGIN, never the
AIQT_SITE_HOST override of _gen_common, so the bytes never depend on the environment. The sha256 is copied
from the release record (changelog.toml [release.artifacts] for <V>), never typed and never taken from the
working tree alone; the check also compares it with the archive bytes. The spelling of the archive source
discriminator key is undocumented in the consumer facts (plan U1).

Digest cycle. The archives are built first; the maintainer records their digests in changelog.toml
(RELEASING.md step 2); a second run renders the marketplace, SHA256SUMS and the alias block from that
record. The marketplace sits outside every plugin root and no member may be named marketplace.json, so no
file holds a hash of something that holds it (self-test T9).

Lifecycle. The release files are a frozen record, written at the cut and never rebuilt after it.
  VERSION X.Y.Z-dev, or below PACKAGING_FIRST_VERSION: the default run writes nothing (NOT APPLICABLE).
  VERSION X.Y.Z at or above PACKAGING_FIRST_VERSION (from the freeze to the reopening): the default run
  writes the archives, refusing (exit 2) bytes that differ from a digest already recorded for <V>; once the
  record carries both archive digests it also writes the marketplace, SHA256SUMS and the alias block.
  Every write goes through one write set (write_set): each file is first written to an exclusive temporary
  beside it, then all are renamed into place. A write error (an OSError: a stale temporary, a full disk) is
  exit 2 and the rollback is attempted, not guaranteed: every temporary this run created is removed, and
  each file already renamed into place is removed when it did not exist before, or else gets its earlier
  bytes back through a second write (its earlier bytes only; its inode, mode and times are not kept). A
  failure in phase 1 renames nothing, so every file of the set keeps its earlier bytes. When a restore
  write, a removal or a temporary's removal itself fails, the rollback is incomplete: the error names each
  such file, that file may hold this run's bytes or a truncated copy of its earlier bytes, and the set on
  disk may be partial. Only an OSError starts the rollback; a run killed or interrupted during the renames
  rolls nothing back and can leave a partial set and its temporaries.
  --check, in every state: an archive on disk that no armed release records (and that is not the current
  release's) is an orphan (exit 1); a recorded archive missing on disk is drift (exit 1); every archive on
  disk or recorded must be in the ownership [checkout] binary list and in check_portability BINARY_ALLOW
  (both read statically: tomllib, and ast without importing the gate) (exit 1); the hosted marketplace on
  disk must name archive sources of its release with the recorded digests, equal to the archive bytes
  (exit 1); an entry named skills at the root of any plugin other than the skill plugin (skill_dir_problems,
  T15), which --out refuses, is a finding (exit 1); the versioned skill archive name must be one name across
  its producers and RELEASING.md (skill_name_problems, S0): gen_skill.versioned_zip_basename, skill_archive_name
  and the N form of RELEASING.md step 2's four-file sha256sum command must agree at PACKAGING_FIRST_VERSION and
  at a release VERSION, RELEASING.md must not spell a bare placeholder name (aiqt-<old>.zip and the like), and
  its checklist section must name no bare skill zip (aiqt-<x>.zip with x a placeholder, N or a version) (exit 1; an
  unreadable RELEASING.md is exit 2). In the release state --check also rebuilds the archives and renders the marketplace, SHA256SUMS
  and alias block, and byte-compares each (drift, exit 1), and compares the hosted marketplace with the
  repository marketplace outside the sources (exit 1). Between cuts the repository marketplace may move on,
  so that comparison is not made in the development state. Once the release record carries this release's
  plugin archives, --check also applies N3 (packaging change 6, hosted_alignment_problems): every hosted
  entry version, every X.Y.Z segment of an archive URL path and every archive file name must equal VERSION
  (exit 1), so a hosted marketplace left at the previous release fails by name. N3 skips on an X.Y.Z-dev
  VERSION like the other alignment checks, and before the record (the step 1 freeze, when the hosted file
  still names the previous release until step 3's second run renders it).

This tool is not a gen_*.py generator and registers no GENSRC_OUTPUTS: every gen_*.py must declare a
non-empty output list, a declared target missing on disk fails closed, and no release file exists before the
first cut. The release-state files are protected by the recorded digests, which
tools/check_artifact_checksums.py compares on release commits only, and by this tool's --check.

Not implemented here (stated, not guessed), and this is the one place each residue is stated:
  - The git index mode check on members that the plan's 1.2 lists is not built in packaging changes 3 and
    4; it is residue, not covered by another check. This tool reads the working tree, never the git index.
    The archive bytes do not depend on a member's mode (deterministic_zip writes 0644 for every member; T1
    varies the modes and the umask), and a symlink on disk is refused by T4. What stays unchecked is a
    member tracked at 100755 (or another mode than 100644): it would be packed as 0644 without a refusal,
    so its executable bit would be lost in the archive. Every tracked file under plugin/ was at 100644 when
    this was written (git ls-files -s, 10 files).
  - Any claude CLI validation or install test (plan section 4, U1 to U7, undocumented and left to change 5).

  build_plugin_release.py              write the release files for the current release (release state only)
  build_plugin_release.py --check      verify the release files (exit 1 on drift)
  build_plugin_release.py --out DIR    build both archives, marketplace.json and SHA256SUMS into a new
                                       directory DIR at the plugins' own version (any state; pre-cut checks)
  build_plugin_release.py --self-test  temp-root fixtures; an unavailable temp directory is a NOT RUN failure

Exit convention: 0 clean or NOT APPLICABLE, 1 drift or a finding, 2 fail-closed (unreadable or malformed
input, a refused member, a refused identity or dependency, a refused overwrite).
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: build_plugin_release.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import hashlib
import io
import json
import os
import re
import stat
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import repo_root, load_toml  # noqa: E402

# The first pack release that ships the plugin archives; equal to gen_skill.PACK_ALIGN_FIRST_VERSION (the
# self-test pins the two together) and to check_artifact_checksums.PACKAGING_FIRST_VERSION.
PACKAGING_FIRST_VERSION = "1.1.1"
# The public origin, a literal: the hosted marketplace bytes never depend on the environment (T12).
SITE_ORIGIN = "https://aiqt.ai"
DOWNLOADS_PARTS = ("site", "downloads")
CATALOG_PARTS = ("site", "marketplace.json")
SUMS_PARTS = ("site", "downloads", "SHA256SUMS")
REDIRECTS_PARTS = ("site", "_redirects")
REPO_MARKETPLACE_PARTS = (".claude-plugin", "marketplace.json")
GENSRC_PARTS = (".aiqt", "gensrc.json")
OWNERSHIP_PARTS = (".aiqt", "core", "ownership.toml")
PORTABILITY_PARTS = ("tools", "check_portability.py")
CHANGELOG_PARTS = ("changelog.toml",)
VERSION_PARTS = ("VERSION",)
RELEASING_PARTS = ("RELEASING.md",)
MANIFEST_MEMBER = ".claude-plugin/plugin.json"
CYCLE_MEMBER = "marketplace.json"
# The one plugin whose archive may carry a skills/ member (T15): the skill plugin carries the chat skill, and the
# hooks plugin depends on it rather than carrying a copy.
SKILL_PLUGIN_NAME = "aiqt"
ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)
REDIRECT_BEGIN = "# BEGIN plugin latest aliases (generated by tools/build_plugin_release.py; do not edit)"
REDIRECT_END = "# END plugin latest aliases"

_SEMVER = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
_PLAIN_VERSION_RE = re.compile(_SEMVER, re.ASCII)
_TREE_VERSION_RE = re.compile(r"(" + _SEMVER + r")(-dev)?\n", re.ASCII)
ARCHIVE_RE = re.compile(r"([a-z0-9][a-z0-9-]*)-plugin-(" + _SEMVER + r")\.zip", re.ASCII)
_HEX64_RE = re.compile(r"[0-9a-f]{64}", re.ASCII)
_PLUGIN_NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]*", re.ASCII)


class BuildError(Exception):
    """An input the tool cannot read, parse or accept: reported as exit 2, writing nothing (its subclass
    WriteSetError instead states what the write set's rollback left)."""


def site_origin():
    return SITE_ORIGIN


def archive_name(plugin, version):
    return "{}-plugin-{}.zip".format(plugin, version)


def latest_name(plugin):
    return "{}-plugin-latest.zip".format(plugin)


def skill_archive_name(version):
    """The versioned skill archive, one spelling for every skill version: aiqt-skill-<V>.zip."""
    return "aiqt-skill-{}.zip".format(version)


# The skill's latest alias (the 1.1.1 freeze writes its 302 line; no bytes of its own, never in SHA256SUMS).
SKILL_LATEST_NAME = "aiqt-latest.zip"

# The documented skill archive name: RELEASING.md step 2's four-file sha256sum command names it first, in its N
# form (N the release version), before the instruction file and the two plugin archives.
_DOC_SKILL_ARCHIVE_RE = re.compile(
    r"sha256sum\s+site/downloads/(\S+)\s+site/downloads/aiqt-instructions\.md\s+site/downloads/aiqt-plugin-N\.zip")
# The placeholder spellings of the bare skill zip name, a finding anywhere in RELEASING.md: the producers write
# aiqt-skill-<V>.zip for every skill version, so the bare aiqt-<placeholder>.zip names no file they write. A name
# right after a letter, a digit, _, . or - is part of a longer name (other-aiqt-<old>.zip) and is not read.
_DOC_BARE_SKILL_PLACEHOLDER_RE = re.compile(r"(?<![A-Za-z0-9_.-])aiqt-<(?:skill version|old|new)>\.zip")
# The checklists that run with each cut: from the version bump checklist up to the next checklist that is not about
# the skill or plugin archives. Inside it every bare skill zip name is a finding: aiqt- followed directly by a
# placeholder (<V>, <old>), N or a version in the VERSION shape, X.Y.Z or X.Y.Z-dev (aiqt-1.1.1.zip), and not
# right after a letter, a digit, _, . or - (other-aiqt-1.1.1.zip is part of a longer name; aiqt-2026-notes.zip
# names no version). By its shape the pattern does not match the plugin archives (aiqt-plugin-N.zip,
# aiqt-hooks-plugin-N.zip), the aliases (aiqt-latest.zip, aiqt-skill.zip, aiqt-skill-latest.zip) or any
# aiqt-skill-<x>.zip. A placeholder is 1 to 40 characters other than >, a backtick or a line end (so it may hold a
# space or a slash); a version is digits and dots (and -dev). Neither crosses a line end, so a name broken across a
# line is not read (stated in skill_name_problems).
_DOC_CHECKLIST_START = "Version bump checklist."
_DOC_CHECKLIST_END = "OPF declaration checklist"
_DOC_BARE_SKILL_NAME_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])aiqt-(<[^>`\n]{1,40}>|N|[0-9]+\.[0-9]+\.[0-9]+(?:-dev)?)\.zip")


def skill_name_problems(root, versions):
    """S0: the versioned skill archive name the producers spell must be the one RELEASING.md documents. For each
    version in `versions` (each at or above PACKAGING_FIRST_VERSION), gen_skill.versioned_zip_basename (which
    names the zip gen_skill.py writes), skill_archive_name (SHA256SUMS, the skill alias line and, through it,
    check_artifact_checksums) and the N form of RELEASING.md step 2's four-file sha256sum command must give one
    name. A RELEASING.md without that command is a finding too, and so is one that spells a bare placeholder
    name anywhere (aiqt-<skill version>.zip, aiqt-<old>.zip or aiqt-<new>.zip), one without the checklist section
    (_DOC_CHECKLIST_START up to _DOC_CHECKLIST_END), and one whose checklist section names any bare skill zip
    (_DOC_BARE_SKILL_NAME_RE: aiqt-<placeholder>.zip, aiqt-N.zip or aiqt-<version>.zip, the version X.Y.Z or
    X.Y.Z-dev). Step 2's command is the first match of _DOC_SKILL_ARCHIVE_RE anywhere in the text, and only its
    first three file arguments (the skill archive, aiqt-instructions.md and aiqt-plugin-N.zip) are read.
    Residue, not judged: no aiqt-skill-<x>.zip anywhere in the text is judged, whatever x is (a stale
    aiqt-skill-1.0.9.zip in the checklist passes; only the step 2 name is compared with the producers); an
    earlier text matching the command shadows the real step 2, whose bare name then goes unread; a fourth file
    argument missing or other than aiqt-hooks-plugin-N.zip; a name broken across a line or split by a backtick; a
    case variant of the prefix (AIQT-); a bare name right after a letter, a digit, _, . or - (other-aiqt-1.1.1.zip);
    a bare name whose part after aiqt- is no placeholder, N or version (aiqt-X.Y.Z.zip, aiqt-v1.1.1.zip,
    aiqt-1.1.zip); and a bare name outside the checklist section other than the three placeholders. The patterns
    have no right boundary, so a longer name such as aiqt-1.1.1.zipx is read as aiqt-1.1.1.zip. An unreadable or
    non-UTF-8 RELEASING.md is a BuildError (exit 2)."""
    import gen_skill  # noqa: PLC0415  lazy, as in the self-test: gen_skill is the producer judged here
    raw = _read_bytes(root, RELEASING_PARTS, "the release protocol")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise BuildError("RELEASING.md is not UTF-8")
    findings = []
    m = _DOC_SKILL_ARCHIVE_RE.search(text)
    template = m.group(1).strip("`") if m is not None else None
    if template is None or template.count("N") != 1:
        findings.append("S0 RELEASING.md step 2 gives no four-file sha256sum command naming the skill archive as "
                        "site/downloads/<name with N>, so the documented skill archive name cannot be compared")
        template = None
    bare_names = set(_DOC_BARE_SKILL_PLACEHOLDER_RE.findall(text))
    start = text.find(_DOC_CHECKLIST_START)
    end = text.find(_DOC_CHECKLIST_END, start + 1) if start != -1 else -1
    if start == -1 or end == -1:
        findings.append("S0 RELEASING.md has no checklist section from {!r} to {!r}, so the skill zip names the cut "
                        "uses cannot be judged".format(_DOC_CHECKLIST_START, _DOC_CHECKLIST_END))
    else:
        for m in _DOC_BARE_SKILL_NAME_RE.finditer(text, start, end):
            bare_names.add(m.group(0))
    for bare in sorted(bare_names):
        findings.append("S0 RELEASING.md spells the bare skill zip name {} where the checklist needs {}".format(
            bare, skill_archive_name("<V>")))
    for v in versions:
        names = {"gen_skill.versioned_zip_basename": gen_skill.versioned_zip_basename(v),
                 "skill_archive_name": skill_archive_name(v)}
        if template is not None:
            names["RELEASING.md step 2"] = template.replace("N", v)
        if len(set(names.values())) != 1:
            findings.append("S0 the skill archive name for {} disagrees: {}".format(
                v, ", ".join("{} gives {}".format(k, n) for k, n in sorted(names.items()))))
    return findings


def archive_rel(plugin, version):
    return "/".join(DOWNLOADS_PARTS + (archive_name(plugin, version),))


def archive_url(plugin, version):
    return site_origin() + "/downloads/" + archive_name(plugin, version)


def version_tuple(text):
    if not isinstance(text, str) or _PLAIN_VERSION_RE.fullmatch(text) is None:
        return None
    return tuple(int(p) for p in text.split("."))


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


# --- inputs -------------------------------------------------------------------------------------------

def _read_bytes(root, parts, what):
    try:
        return root.joinpath(*parts).read_bytes()
    except OSError as exc:
        raise BuildError("cannot read {} ({}): {}".format(what, "/".join(parts), exc))


def read_tree_version(root):
    """(plain X.Y.Z, is_dev) from VERSION; exit 2 on anything else."""
    raw = _read_bytes(root, VERSION_PARTS, "the pack version")
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        raise BuildError("VERSION is not ASCII")
    m = _TREE_VERSION_RE.fullmatch(text)
    if m is None:
        raise BuildError("VERSION {!r} is not X.Y.Z or X.Y.Z-dev followed by one newline".format(text[:40]))
    return m.group(1), m.group(2) is not None


def release_state(root):
    """The release version when the tree is between the freeze and the reopening of a packaging release,
    else None (development state, or a pack version below PACKAGING_FIRST_VERSION)."""
    plain, is_dev = read_tree_version(root)
    if is_dev or version_tuple(plain) < version_tuple(PACKAGING_FIRST_VERSION):
        return None
    return plain


def load_repo_marketplace(root):
    return parse_repo_marketplace(_read_bytes(root, REPO_MARKETPLACE_PARTS, "the repository marketplace"))


def parse_repo_marketplace(raw):
    """The repository marketplace from its bytes (load_repo_marketplace reads them from the tree); raises
    BuildError on anything it does not accept."""
    try:
        mp = json.loads(raw.decode("utf-8"))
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
        if not isinstance(source, str) or not source.startswith("./") or ".." in source.split("/") \
                or "\\" in source or source.rstrip("/") == ".":
            raise BuildError("plugin {} source {!r} is not a relative ./ path inside the repository".format(
                name, source))
    return mp


def plugin_roots(mp):
    """[(plugin name, repository-relative plugin root)] in marketplace order."""
    return [(e["name"], e["source"][2:].rstrip("/")) for e in mp["plugins"]]


def gensrc_coverage(root):
    """(file targets, tree prefixes) of .aiqt/gensrc.json: what counts as a generated, owned file."""
    raw = _read_bytes(root, GENSRC_PARTS, "the gensrc registry")
    try:
        data = json.loads(raw.decode("utf-8"))
        entries = data["generated"]
        files = {e["target"] for e in entries if e["kind"] == "file"}
        trees = tuple(e["target"] for e in entries if e["kind"] == "tree")
    except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
        raise BuildError("the gensrc registry is malformed: {}".format(exc))
    return files, trees


def is_covered(repo_rel, coverage):
    files, trees = coverage
    return repo_rel in files or any(t.endswith("/") and repo_rel.startswith(t) for t in trees)


# --- the member walk and the archive -------------------------------------------------------------------

def name_problem(rel):
    """Why a member name is unsafe, or None."""
    try:
        rel.encode("ascii")
    except UnicodeEncodeError:
        return "is not ASCII"
    if "\\" in rel or ":" in rel:
        return "holds a backslash or a colon"
    parts = rel.split("/")
    if rel.startswith("/") or any(p in ("", ".", "..") for p in parts):
        return "has an empty, `.` or `..` component"
    return None


def member_problem(repo_rel, rel, st, coverage):
    """T4: why an entry may not be an archive member, or None."""
    if stat.S_ISLNK(st.st_mode):
        return "is a symlink"
    if not stat.S_ISREG(st.st_mode):
        return "is not a regular file"
    if st.st_nlink != 1:
        return "is a hard link (st_nlink {})".format(st.st_nlink)
    problem = name_problem(rel)
    if problem:
        return problem
    if not is_covered(repo_rel, coverage):
        return "is covered by no .aiqt/gensrc.json target (a stray)"
    return None


def cycle_problem(rel):
    """T9: a member named marketplace.json would let an archive hold a hash of itself."""
    if rel.split("/")[-1] == CYCLE_MEMBER:
        return "is named {} (digest cycle guard)".format(CYCLE_MEMBER)
    return None


def collect_members(root, plugin_rel, coverage):
    """{member name: bytes} for every regular file under root/plugin_rel. Raises BuildError (exit 2)."""
    base = root / plugin_rel
    try:
        bst = os.lstat(base)
    except OSError as exc:
        raise BuildError("plugin root {} cannot be read: {}".format(plugin_rel, exc))
    if not stat.S_ISDIR(bst.st_mode):
        raise BuildError("plugin root {} is not a directory (or is a symlink)".format(plugin_rel))
    members = {}
    errors = []

    def onerror(exc):
        errors.append(exc)

    try:
        for dirpath, dirnames, filenames in os.walk(base, onerror=onerror, followlinks=False):
            for d in list(dirnames):
                full = Path(dirpath) / d
                if stat.S_ISLNK(os.lstat(full).st_mode):
                    filenames.append(d)
                    dirnames.remove(d)
            for f in filenames:
                full = Path(dirpath) / f
                rel = full.relative_to(base).as_posix()
                repo_rel = plugin_rel + "/" + rel
                st = os.lstat(full)
                problem = member_problem(repo_rel, rel, st, coverage) or cycle_problem(rel)
                if problem:
                    raise BuildError("{} {}; refused, nothing written".format(repo_rel, problem))
                fd = os.open(full, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, "rb") as fh:
                    if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                        raise BuildError("{} changed type after its lstat (not a regular file when opened); "
                                         "refused, nothing written".format(repo_rel))
                    members[rel] = fh.read()
    except OSError as exc:
        raise BuildError("cannot read plugin root {}: {}".format(plugin_rel, exc))
    if errors:
        raise BuildError("cannot walk plugin root {}: {}".format(plugin_rel, errors[0]))
    if MANIFEST_MEMBER not in members:
        raise BuildError("plugin root {} has no {}".format(plugin_rel, MANIFEST_MEMBER))
    return members


def deterministic_zip(members):
    """The archive for members ({name: bytes}): sorted names, fixed date, STORED, unix, 0644, no
    directory entries, no extra field, no comment."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o644 << 16
            zf.writestr(info, members[name])
    return buf.getvalue()


def build_archive(root, plugin_rel, coverage):
    return deterministic_zip(collect_members(root, plugin_rel, coverage))


def manifest_from_archive(blob, plugin):
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            data = json.loads(zf.read(MANIFEST_MEMBER).decode("utf-8"))
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError, ValueError) as exc:
        raise BuildError("plugin {}: {} cannot be read from the built archive: {}".format(
            plugin, MANIFEST_MEMBER, exc))
    if not isinstance(data, dict):
        raise BuildError("plugin {}: {} is not an object".format(plugin, MANIFEST_MEMBER))
    return data


def identity_problems(manifest, entry, plugin_rel, version):
    """T5: name and version agreement, read from inside the archive."""
    out = []
    name = entry["name"]
    if manifest.get("name") != name or plugin_rel.split("/")[-1] != name:
        out.append("plugin {}: archive plugin.json name {!r} and directory {!r} must both equal the "
                   "marketplace entry name".format(name, manifest.get("name"), plugin_rel.split("/")[-1]))
    if manifest.get("version") != version:
        out.append("plugin {}: archive plugin.json version {!r} is not the release version {} (a plugin.json "
                   "with no version satisfies no constraint)".format(name, manifest.get("version"), version))
    if "version" in entry and entry["version"] != version:
        out.append("plugin {}: marketplace entry version {!r} is not the release version {}".format(
            name, entry["version"], version))
    return out


def dependency_problems(manifest, plugin, mp_name, plugin_names, version):
    """T6: each dependency names another plugin of this marketplace, pinned to nothing but <V>."""
    deps = manifest.get("dependencies")
    if deps is None:
        return []
    if not isinstance(deps, list):
        return ["plugin {}: dependencies is not an array".format(plugin)]
    out = []
    for dep in deps:
        name, market, want = None, None, None
        if isinstance(dep, str):
            name, _sep, market = dep.partition("@")
            market = market or None
        elif isinstance(dep, dict) and set(dep) <= {"name", "marketplace", "version"}:
            name, market, want = dep.get("name"), dep.get("marketplace"), dep.get("version")
        else:
            out.append("plugin {}: dependency {!r} has an unknown shape".format(plugin, dep))
            continue
        if name not in plugin_names or name == plugin:
            out.append("plugin {}: dependency {!r} names no other plugin of marketplace {}".format(
                plugin, dep, mp_name))
        if market is not None and market != mp_name:
            out.append("plugin {}: dependency {!r} names marketplace {!r}, which escapes the release pin".format(
                plugin, dep, market))
        if want is not None and want != version:
            out.append("plugin {}: dependency {!r} carries version {!r}; only absent or exactly {} is accepted "
                       "until the range grammar is settled (U4)".format(plugin, dep, want, version))
    return out


def skill_member_problems(blob, plugin):
    """T15: only SKILL_PLUGIN_NAME carries the chat skill. Any other plugin's archive (the hooks plugin's) with a
    member under skills/ is a problem: that plugin declares a dependency on the skill plugin instead, and plugin
    skills are namespaced, so a second copy would load the skill twice. Read from the built archive."""
    if plugin == SKILL_PLUGIN_NAME:
        return []
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            names = zf.namelist()
    except zipfile.BadZipFile as exc:
        return ["plugin {}: the built archive cannot be read: {}".format(plugin, exc)]
    held = sorted(n for n in names if n.split("/")[0] == "skills")
    if not held:
        return []
    return ["plugin {}: the archive carries {} under skills/ ({}); only the skill plugin {} carries the chat skill, "
            "and a second copy would load it twice; remove plugin/{}/skills/".format(
                plugin, len(held), ", ".join(held), SKILL_PLUGIN_NAME, plugin)]


def skill_dir_problems(root, mp):
    """T15 on the working tree, for --check in every state: any entry named skills (a directory, a file or a
    symlink) at the root of a plugin other than SKILL_PLUGIN_NAME is a problem, as it is to --out, which
    refuses it as a stray or, where a gensrc target covers it, as a skills/ member of the built archive. A
    development tree builds no archive under --check, so this is the check that sees it there."""
    out = []
    for name, rel in plugin_roots(mp):
        if name == SKILL_PLUGIN_NAME:
            continue
        path = root / rel / "skills"
        try:
            os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            out.append("T15 plugin {}: {}/skills cannot be examined ({})".format(name, rel, exc))
            continue
        out.append("T15 plugin {}: {}/skills exists; only the skill plugin {} carries the chat skill, and a second "
                   "copy would load it twice; remove {}/skills".format(name, rel, SKILL_PLUGIN_NAME, rel))
    return out


def build_archives(root, mp, version):
    """{plugin name: archive bytes} for every plugin, after the identity, dependency and skill-placement gate
    (exit 2)."""
    coverage = gensrc_coverage(root)
    names = [n for n, _r in plugin_roots(mp)]
    out, problems = {}, []
    for entry, (name, rel) in zip(mp["plugins"], plugin_roots(mp)):
        blob = build_archive(root, rel, coverage)
        manifest = manifest_from_archive(blob, name)
        problems += identity_problems(manifest, entry, rel, version)
        problems += dependency_problems(manifest, name, mp["name"], names, version)
        problems += skill_member_problems(blob, name)
        out[name] = blob
    if problems:
        raise BuildError("; ".join(problems))
    return out


# --- the hosted marketplace, SHA256SUMS and the alias block ------------------------------------------

def render_catalog(mp, version, digests):
    """The hosted marketplace bytes: the repository marketplace with each source replaced by the archive
    source carrying the recorded digest."""
    obj = {}
    for key, value in mp.items():
        if key != "plugins":
            obj[key] = value
            continue
        entries = []
        for entry in value:
            new = {}
            for k, v in entry.items():
                new[k] = {"source": "archive", "url": archive_url(entry["name"], version),
                          "sha256": digests[entry["name"]]} if k == "source" else v
            entries.append(new)
        obj[key] = entries
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def parse_catalog(raw):
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise BuildError("the hosted marketplace is not UTF-8 JSON: {}".format(exc))
    if not isinstance(obj, dict) or not isinstance(obj.get("plugins"), list):
        raise BuildError("the hosted marketplace has no plugins array")
    return obj


def catalog_version(catalog):
    """The single release version the hosted marketplace's archive URLs name, or None."""
    found = set()
    for entry in catalog["plugins"]:
        src = entry.get("source") if isinstance(entry, dict) else None
        url = src.get("url") if isinstance(src, dict) else None
        if isinstance(url, str):
            m = ARCHIVE_RE.fullmatch(url.rsplit("/", 1)[-1])
            if m:
                found.add(m.group(2))
    return found.pop() if len(found) == 1 else None


def catalog_source_problems(catalog, version):
    """T7: every plugin source is the archive object for this release, https, with a well-formed digest."""
    out = []
    for entry in catalog["plugins"]:
        name = entry.get("name") if isinstance(entry, dict) else None
        src = entry.get("source") if isinstance(entry, dict) else None
        if not isinstance(src, dict) or set(src) != {"source", "url", "sha256"} or src.get("source") != "archive":
            out.append("T7 hosted plugin {!r}: source {!r} is not an archive source object".format(name, src))
            continue
        if src.get("url") != archive_url(name, version):
            out.append("T7 hosted plugin {!r}: url {!r} is not {}".format(name, src.get("url"),
                                                                          archive_url(name, version)))
        if not isinstance(src.get("sha256"), str) or _HEX64_RE.fullmatch(src["sha256"]) is None:
            out.append("T7 hosted plugin {!r}: sha256 {!r} is not 64 lowercase hex".format(name, src.get("sha256")))
    return out


def catalog_digest_problems(catalog, digests, label):
    """T8: every hosted sha256 equals the digest of the same plugin from `label` (the record, the bytes)."""
    out = []
    names = []
    for entry in catalog["plugins"]:
        name = entry.get("name") if isinstance(entry, dict) else None
        names.append(name)
        src = entry.get("source") if isinstance(entry, dict) else None
        got = src.get("sha256") if isinstance(src, dict) else None
        if name not in digests:
            out.append("T8 hosted plugin {!r} has no digest in {}".format(name, label))
        elif got != digests[name]:
            out.append("T8 hosted plugin {!r}: sha256 {!r} differs from {} {}".format(name, got, label,
                                                                                      digests[name]))
    for name in sorted(set(digests) - set(names)):
        out.append("T8 {} names plugin {!r}, which the hosted marketplace lacks".format(label, name))
    return out


def _strip_sources(obj):
    copy = dict(obj)
    copy["plugins"] = [{k: v for k, v in e.items() if k != "source"} if isinstance(e, dict) else e
                       for e in obj.get("plugins", [])]
    return copy


def catalog_shape_problems(catalog, mp):
    """T10: the hosted marketplace equals the repository marketplace outside the sources, in key order."""
    if json.dumps(_strip_sources(catalog)) != json.dumps(_strip_sources(mp)):
        return ["T10 the hosted marketplace differs from the repository marketplace outside the plugin "
                "sources (one marketplace, two routes)"]
    return []


_URL_VERSION_RE = re.compile(r"(?<![0-9.])" + _SEMVER + r"(?![0-9]|\.[0-9])", re.ASCII)


def hosted_alignment_problems(catalog, version):
    """N3 (packaging change 6): in the release state, once the release record carries this release's plugin
    archives, every hosted entry version (when present), every X.Y.Z segment of an archive URL path and every
    archive file name equals the release version, which is VERSION. Catches a hosted marketplace left at the
    previous release. A source that is not an archive object is left to T7."""
    out = []
    fix = ("rerun python3 -I -B tools/build_plugin_release.py, which renders site/marketplace.json from the "
           "repository marketplace and the release record")
    for entry in catalog["plugins"]:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if "version" in entry and entry["version"] != version:
            out.append("N3 hosted plugin {!r}: entry version {!r} is not VERSION {}; {}".format(
                name, entry["version"], version, fix))
        src = entry.get("source")
        url = src.get("url") if isinstance(src, dict) else None
        if not isinstance(url, str):
            continue
        path = url[len(SITE_ORIGIN):] if url.startswith(SITE_ORIGIN + "/") else url
        stale = [m.group(0) for m in _URL_VERSION_RE.finditer(path) if m.group(0) != version]
        if stale:
            out.append("N3 hosted plugin {!r}: url {!r} names version {} in its path, not VERSION {}; {}".format(
                name, url, ", ".join(stale), version, fix))
        base = path.rsplit("/", 1)[-1]
        if base != archive_name(name, version):
            out.append("N3 hosted plugin {!r}: archive name {!r} is not {} for VERSION {}; {}".format(
                name, base, archive_name(name, version), version, fix))
    return out


def render_sums(entries):
    """SHA256SUMS bytes for [(basename, hex)]: sha256sum format, sorted, versioned files only."""
    return "".join("{}  {}\n".format(h, n) for n, h in sorted(entries)).encode("ascii")


def render_redirects(existing, plugins, version):
    """site/_redirects with its generated alias block replaced (or appended): one 302 per plugin."""
    lines = existing.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    begins = [i for i, line in enumerate(lines) if line == REDIRECT_BEGIN]
    ends = [i for i, line in enumerate(lines) if line == REDIRECT_END]
    if len(begins) > 1 or len(ends) > 1 or len(begins) != len(ends) or (begins and ends[0] < begins[0]):
        raise BuildError("site/_redirects has a malformed generated alias block")
    if begins:
        del lines[begins[0]:ends[0] + 1]
    block = [REDIRECT_BEGIN] + ["/downloads/{} /downloads/{} 302".format(latest_name(p), archive_name(p, version))
                                for p in plugins] + [REDIRECT_END]
    return "\n".join(lines + block) + "\n"


# --- the release record and the binary lists ----------------------------------------------------------

def load_releases(root):
    try:
        data = load_toml(root.joinpath(*CHANGELOG_PARTS))
    except (OSError, ValueError) as exc:
        raise BuildError("cannot read changelog.toml: {}".format(exc))
    return parse_releases(data)


def parse_releases(data):
    """[(version, artifacts table or None)] for every [[release]] of a parsed changelog.toml (load_releases
    reads and parses it from the tree); raises BuildError on a malformed record."""
    if not isinstance(data, dict):
        raise BuildError("changelog.toml is not a table")
    releases = data.get("release")
    if not isinstance(releases, list):
        raise BuildError("changelog.toml has no [[release]] array")
    out = []
    for rel in releases:
        if not isinstance(rel, dict):
            raise BuildError("a changelog release is not a table")
        arts = rel.get("artifacts")
        if arts is not None and not isinstance(arts, dict):
            raise BuildError("release {} has a non-table artifacts value".format(rel.get("version")))
        out.append((rel.get("version"), arts))
    return out


def recorded_archives(releases):
    """{archive basename: (release version, hex)} over every armed release at or above the threshold."""
    out = {}
    prefix = "/".join(DOWNLOADS_PARTS) + "/"
    for version, arts in releases:
        vt = version_tuple(version)
        if arts is None or vt is None or vt < version_tuple(PACKAGING_FIRST_VERSION):
            continue
        for path, value in arts.items():
            base = path[len(prefix):] if path.startswith(prefix) else None
            m = ARCHIVE_RE.fullmatch(base or "")
            if m and m.group(2) == version and isinstance(value, str) and value.startswith("sha256:"):
                out[base] = (version, value[len("sha256:"):])
    return out


def record_digests(releases, version, plugins):
    """{plugin: hex} when the release record for version carries every plugin archive, else None."""
    rec = recorded_archives(releases)
    out = {}
    for p in plugins:
        hit = rec.get(archive_name(p, version))
        if hit is None:
            return None
        out[p] = hit[1]
    return out


def release_downloads(releases, mp):
    """The top-level site/downloads basenames this tool writes for the releases changelog.toml records, by the
    rules run_write and run_check use: the archive of every plugin the repository marketplace lists, at the
    newest [[release]] version when that is at or above PACKAGING_FIRST_VERSION (the release the cut folds in;
    run_write writes these once VERSION is that plain version, before their digests are recorded); every
    archive an armed release records (recorded_archives: earlier releases' archives stay published, and
    lifecycle_problems requires each on disk); and SHA256SUMS once a release records archive digests
    (derived_files renders it from that record). Empty while no release at or above the threshold is recorded
    (the development state before the first packaging cut, when run_write writes nothing). tools/gen_skill.py
    admits exactly these names beside its own outputs, so its site/downloads allow-list cannot drift from
    this tool."""
    names = set()
    versions = [version_tuple(v) for v, _arts in releases]
    newest = max((vt for vt in versions if vt is not None), default=None)
    if newest is not None and newest >= version_tuple(PACKAGING_FIRST_VERSION):
        version = ".".join(str(n) for n in newest)
        names.update(archive_name(p, version) for p, _r in plugin_roots(mp))
    recorded = recorded_archives(releases)
    names.update(recorded)
    if recorded:
        names.add(SUMS_PARTS[-1])
    return names


def binary_lists(root):
    """(ownership [checkout] binary, check_portability BINARY_ALLOW), both read statically."""
    try:
        own = load_toml(root.joinpath(*OWNERSHIP_PARTS))["checkout"]["binary"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise BuildError("cannot read the ownership [checkout] binary list: {}".format(exc))
    src = _read_bytes(root, PORTABILITY_PARTS, "the portability gate")
    allow = None
    try:
        for node in ast.parse(src).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "BINARY_ALLOW"
                                                    for t in node.targets):
                allow = ast.literal_eval(node.value)
    except (SyntaxError, ValueError) as exc:
        raise BuildError("cannot read BINARY_ALLOW: {}".format(exc))
    if not isinstance(own, list) or not isinstance(allow, (set, frozenset, list, tuple)):
        raise BuildError("the ownership binary list or BINARY_ALLOW is missing or not a literal collection")
    return set(own), set(allow)


def list_problems(rels, own, allow):
    """T13: every plugin archive is in both binary lists."""
    out = []
    for rel in sorted(rels):
        if rel not in own:
            out.append("T13 {} is missing from the ownership [checkout] binary list".format(rel))
        if rel not in allow:
            out.append("T13 {} is missing from check_portability BINARY_ALLOW".format(rel))
    return out


def archives_on_disk(root):
    d = root.joinpath(*DOWNLOADS_PARTS)
    try:
        names = os.listdir(d)
    except FileNotFoundError:
        return set()
    except OSError as exc:
        raise BuildError("cannot list site/downloads: {}".format(exc))
    return {n for n in names if ARCHIVE_RE.fullmatch(n)}


def lifecycle_problems(on_disk, recorded, current, plugins):
    """T11: orphans and missing retained archives."""
    out = []
    current_names = {archive_name(p, current) for p in plugins} if current else set()
    for name in sorted(on_disk - set(recorded) - current_names):
        out.append("T11 site/downloads/{} is an orphan: no armed release records it".format(name))
    for name in sorted(set(recorded) - on_disk):
        out.append("T11 site/downloads/{} is recorded by release {} but missing (a pinned catalog would point "
                   "at a dead link)".format(name, recorded[name][0]))
    return out


def overwrite_problem(rel, data, recorded_hex):
    """T11: a recorded release's archive is never rewritten with other bytes."""
    if recorded_hex is not None and sha256_hex(data) != recorded_hex:
        return "{} is recorded as sha256:{} but the build gives sha256:{}; a released archive is never " \
               "rewritten".format(rel, recorded_hex, sha256_hex(data))
    return None


def sums_entries(releases, version, plugins, record):
    """The versioned files SHA256SUMS lists: every retained recorded plugin archive, plus the current
    release's versioned skill zip when its record carries one."""
    entries = {name: hx for name, (_v, hx) in recorded_archives(releases).items()}
    for v, arts in releases:
        if v == version and arts:
            skill = "/".join(DOWNLOADS_PARTS + (skill_archive_name(version),))
            value = arts.get(skill)
            if isinstance(value, str) and value.startswith("sha256:"):
                entries[skill.rsplit("/", 1)[-1]] = value[len("sha256:"):]
    for p in plugins:
        entries[archive_name(p, version)] = record[p]
    return sorted(entries.items())


# --- writing ------------------------------------------------------------------------------------------

TMP_SUFFIX = ".tmp-build-plugin-release"
# The rename the write set uses; a module seam so the self-test can inject a rename failure (T11).
_REPLACE = os.replace
# The write that puts a renamed file's earlier bytes back; a module seam so the self-test can inject a
# restore failure (T11).
_RESTORE = Path.write_bytes


class WriteSetError(BuildError):
    """A write_set failure (exit 2). Its message states what the rollback left on disk, so a caller never
    adds "nothing written" to it."""


def write_set(files):
    """Write {Path: bytes} as one set, rolling back on an OSError. Phase 1 writes every file to an exclusive
    temporary beside it (a stale temporary is refused, never reused or removed); phase 2 renames each into
    place. On an OSError the rollback is attempted: the temporaries this call created are removed, and each
    file already renamed is removed when it did not exist before, or else gets its earlier bytes back
    through _RESTORE, a second write (bytes only: the inode, mode and times are the new file's). Then
    WriteSetError (exit 2) is raised. Its message says the rollback completed, or names every file whose
    restore or removal failed: such a file may hold this run's bytes or a truncated copy of its earlier
    bytes, so the set may be partial. Any other exception (an interrupt) skips the rollback."""
    made, done, before = [], [], {}
    try:
        for path, data in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + TMP_SUFFIX)
            with open(tmp, "xb") as fh:
                made.append(tmp)
                fh.write(data)
            try:
                before[path] = path.read_bytes()
            except FileNotFoundError:
                before[path] = None
        for path in files:
            _REPLACE(path.with_name(path.name + TMP_SUFFIX), path)
            done.append(path)
    except OSError as exc:
        problems = []
        for path in done:
            if before[path] is None:
                try:
                    path.unlink()
                except OSError as undo:
                    problems.append("{} could not be removed ({}); it holds this run's bytes".format(path, undo))
            else:
                try:
                    _RESTORE(path, before[path])
                except OSError as undo:
                    problems.append("{} could not be restored ({}); it may hold this run's bytes or a truncated "
                                    "copy of its earlier bytes".format(path, undo))
        for tmp in made:
            try:
                tmp.unlink()
            except FileNotFoundError:
                pass
            except OSError as undo:
                problems.append("{} could not be removed ({}); remove it before a rerun".format(tmp, undo))
        if problems:
            raise WriteSetError("write failed ({}); rollback incomplete, so the set on disk may be partial: "
                                "{}".format(exc, "; ".join(problems)))
        if not done:
            raise WriteSetError("write failed ({}) before any file was renamed into place; every temporary "
                                "this run created is removed, nothing written".format(exc))
        raise WriteSetError("write failed ({}) after {} file(s) were renamed into place; rolled back: each "
                            "was removed (new) or rewritten with its earlier bytes, and every temporary this "
                            "run created is removed".format(exc, len(done)))


def failure_text(exc):
    """The stderr line for a refused run: a write-set error states what its rollback left, so only another
    BuildError is reported as nothing written."""
    if isinstance(exc, WriteSetError):
        return "error: {}; fail-closed".format(exc)
    return "error: {}; fail-closed, nothing written".format(exc)


def derived_files(root, mp, version, releases, record):
    """{repo-relative path: bytes} of the marketplace, SHA256SUMS and the alias block for version."""
    plugins = [n for n, _r in plugin_roots(mp)]
    try:
        existing = root.joinpath(*REDIRECTS_PARTS).read_text(encoding="utf-8")
    except FileNotFoundError:
        existing = ""
    except (OSError, ValueError) as exc:
        raise BuildError("cannot read site/_redirects: {}".format(exc))
    return {
        "/".join(CATALOG_PARTS): render_catalog(mp, version, record),
        "/".join(SUMS_PARTS): render_sums(sums_entries(releases, version, plugins, record)),
        "/".join(REDIRECTS_PARTS): render_redirects(existing, plugins, version).encode("utf-8"),
    }


def run_write(root):
    try:
        version = release_state(root)
        if version is None:
            print("plugin-release: NOT APPLICABLE (development tree or a pack version below {}): nothing "
                  "written".format(PACKAGING_FIRST_VERSION))
            return 0
        mp = load_repo_marketplace(root)
        plugins = [n for n, _r in plugin_roots(mp)]
        releases = load_releases(root)
        archives = build_archives(root, mp, version)
        recorded = recorded_archives(releases)
        problems = []
        for p in plugins:
            hit = recorded.get(archive_name(p, version))
            problem = overwrite_problem(archive_rel(p, version), archives[p], hit[1] if hit else None)
            if problem:
                problems.append(problem)
        if problems:
            raise BuildError("; ".join(problems))
        record = record_digests(releases, version, plugins)
        derived = derived_files(root, mp, version, releases, record) if record else {}
        files = {root / archive_rel(p, version): archives[p] for p in plugins}
        files.update({root / rel: data for rel, data in derived.items()})
        write_set(files)
    except BuildError as exc:
        print(failure_text(exc), file=sys.stderr)
        return 2
    if record:
        print("plugin-release: wrote release {}: {} archive(s), the hosted marketplace, SHA256SUMS and the "
              "latest aliases".format(version, len(plugins)))
    else:
        print("plugin-release: wrote release {}: {} archive(s); record their digests in changelog.toml "
              "[release.artifacts] (RELEASING.md step 2), then rerun to write the hosted marketplace, "
              "SHA256SUMS and the latest aliases".format(version, len(plugins)))
    return 0


def run_check(root):
    findings = []
    try:
        version = release_state(root)
        mp = load_repo_marketplace(root)
        plugins = [n for n, _r in plugin_roots(mp)]
        releases = load_releases(root)
        recorded = recorded_archives(releases)
        on_disk = archives_on_disk(root)
        findings += lifecycle_problems(on_disk, recorded, version, plugins)
        findings += skill_dir_problems(root, mp)
        findings += skill_name_problems(root, sorted({PACKAGING_FIRST_VERSION} | ({version} if version else set()),
                                                     key=version_tuple))
        own, allow = binary_lists(root)
        findings += list_problems({"site/downloads/" + n for n in on_disk | set(recorded)}, own, allow)
        record = None
        if version is not None:
            archives = build_archives(root, mp, version)
            for p in plugins:
                rel = archive_rel(p, version)
                try:
                    disk = (root / rel).read_bytes()
                except FileNotFoundError:
                    disk = None
                if disk != archives[p]:
                    findings.append("{} is {} the build; run tools/build_plugin_release.py".format(
                        rel, "missing from" if disk is None else "out of date with"))
            record = record_digests(releases, version, plugins)
            if record:
                for rel, data in derived_files(root, mp, version, releases, record).items():
                    try:
                        disk = (root / rel).read_bytes()
                    except FileNotFoundError:
                        disk = None
                    if disk != data:
                        findings.append("{} is {} the render from the release record".format(
                            rel, "missing from" if disk is None else "out of date with"))
        catalog_path = root.joinpath(*CATALOG_PARTS)
        if catalog_path.exists():
            catalog = parse_catalog(catalog_path.read_bytes())
            cv = version if record else catalog_version(catalog)
            if cv is None:
                findings.append("T7 the hosted marketplace names no single release version")
            else:
                findings += catalog_source_problems(catalog, cv)
                rec = record_digests(releases, cv, plugins)
                if rec is None:
                    findings.append("T8 release {} records no digest for every plugin archive".format(cv))
                else:
                    findings += catalog_digest_problems(catalog, rec, "the release record")
                disk = {}
                for p in plugins:
                    try:
                        disk[p] = sha256_hex((root / archive_rel(p, cv)).read_bytes())
                    except FileNotFoundError:
                        pass
                findings += catalog_digest_problems(catalog, disk, "the archive bytes")
                if record:
                    findings += catalog_shape_problems(catalog, mp)
            if record:
                findings += hosted_alignment_problems(catalog, version)
        elif recorded:
            findings.append("site/marketplace.json is missing while a release records plugin archives")
    except (BuildError, OSError) as exc:
        print("error: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    if findings:
        print("FAIL: {} plugin-release finding(s)".format(len(findings)))
        for f in findings:
            print("  " + f)
        return 1
    print("PASS: plugin release files hold ({})".format(
        "release {}".format(version) if version else "development state: retained releases only"))
    return 0


def run_out(root, out_dir):
    """Build the release set into a new directory at the plugins' own version (pre-cut validation)."""
    try:
        if out_dir.exists():
            raise BuildError("--out directory {} already exists; give a new path".format(out_dir))
        mp = load_repo_marketplace(root)
        plugins = [n for n, _r in plugin_roots(mp)]
        coverage = gensrc_coverage(root)
        first = collect_members(root, plugin_roots(mp)[0][1], coverage)
        version = json.loads(first[MANIFEST_MEMBER].decode("utf-8")).get("version")
        if version_tuple(version) is None:
            raise BuildError("plugin {} version {!r} is not X.Y.Z".format(plugins[0], version))
        archives = build_archives(root, mp, version)
        digests = {p: sha256_hex(b) for p, b in archives.items()}
        files = {out_dir / archive_name(p, version): archives[p] for p in plugins}
        files[out_dir / "marketplace.json"] = render_catalog(mp, version, digests)
        files[out_dir / "SHA256SUMS"] = render_sums([(archive_name(p, version), digests[p]) for p in plugins])
        try:
            out_dir.mkdir(parents=True)
        except OSError as exc:
            raise BuildError("cannot create --out directory {}: {}".format(out_dir, exc))
        write_set(files)
    except (BuildError, ValueError) as exc:
        print(failure_text(exc), file=sys.stderr)
        return 2
    print("plugin-release: built version {} into {}".format(version, out_dir))
    return 0


# --- self-test ----------------------------------------------------------------------------------------

_FX_V = "1.1.1"


def _fx_manifest(name, version, deps=None):
    obj = {"name": name, "version": version, "description": "d", "license": "Apache-2.0"}
    if deps is not None:
        obj["dependencies"] = deps
    return json.dumps(obj, indent=2) + "\n"


def _fx_marketplace(version, description="skill"):
    return json.dumps({"name": "mk", "owner": {"name": "o"}, "plugins": [
        {"name": "aiqt", "source": "./plugin/aiqt", "description": description, "version": version},
        {"name": "aiqt-hooks", "source": "./plugin/aiqt-hooks", "description": "hooks", "version": version},
    ]}, indent=2) + "\n"


def _fx_changelog(records):
    """records: [(version, {basename: hex} or None)]."""
    lines = ['title = "c"', 'note = "n"', ""]
    for version, arts in records:
        lines += ["[[release]]", 'title = "r"', 'version = "{}"'.format(version), 'date = "2026-01-01"',
                  'items = ["x"]']
        if arts is not None:
            lines.append("[release.artifacts]")
            for name, hx in sorted(arts.items()):
                lines.append('"site/downloads/{}" = "sha256:{}"'.format(name, hx))
        lines.append("")
    return "\n".join(lines)


def _fx_lists(names):
    rels = ["site/downloads/" + n for n in names]
    own = '[checkout]\nbinary = [{}]\n'.format(", ".join('"{}"'.format(r) for r in rels))
    allow = "BINARY_ALLOW = {{{}}}\n".format(", ".join('"{}"'.format(r) for r in rels) or "\"x\"")
    return own, allow


# The fixture release protocol: the checklist section naming a published zip and the placeholders, and step 2's
# four-file command, in the shape RELEASING.md gives them (S0).
_FX_RELEASING = ("   Version bump checklist. Remove the stale zip with `git rm site/downloads/aiqt-skill-<old>.zip` (at\n"
                 "   the 1.1.1 cut, `git rm site/downloads/aiqt-skill-1.0.6.zip`), then stage `aiqt-skill-<new>.zip`.\n"
                 "   OPF declaration checklist.\n"
                 "2. Compute. From the 1.1.1 pack\n   release on, compute over four files: "
                 "`sha256sum site/downloads/aiqt-skill-N.zip\n"
                 "   site/downloads/aiqt-instructions.md site/downloads/aiqt-plugin-N.zip\n"
                 "   site/downloads/aiqt-hooks-plugin-N.zip`.\n")


def _fx_tree(base, tree_version="1.1.1\n", plugin_version=_FX_V, deps=("aiqt",), records=(), listed=()):
    files = {
        "VERSION": tree_version,
        ".claude-plugin/marketplace.json": _fx_marketplace(plugin_version),
        "plugin/aiqt/.claude-plugin/plugin.json": _fx_manifest("aiqt", plugin_version),
        "plugin/aiqt/LICENSE": "licence\n",
        "plugin/aiqt/skills/aiqt/SKILL.md": "# skill\n",
        "plugin/aiqt-hooks/.claude-plugin/plugin.json": _fx_manifest("aiqt-hooks", plugin_version,
                                                                     list(deps) if deps is not None else None),
        "plugin/aiqt-hooks/LICENSE": "licence\n",
        "plugin/aiqt-hooks/hooks/hooks.json": "{}\n",
        ".aiqt/gensrc.json": json.dumps({"version": 1, "generated": [
            {"kind": "file", "target": t} for t in (
                "plugin/aiqt/.claude-plugin/plugin.json", "plugin/aiqt/LICENSE",
                "plugin/aiqt-hooks/.claude-plugin/plugin.json", "plugin/aiqt-hooks/LICENSE")] + [
            {"kind": "tree", "target": t} for t in (
                "plugin/aiqt/skills/", "plugin/aiqt-hooks/hooks/")]}),
        "changelog.toml": _fx_changelog(list(records) or [("1.0.5", None)]),
        "site/_redirects": "/rule1 /rules/#rule1 301\n",
        "RELEASING.md": _FX_RELEASING,
    }
    own, allow = _fx_lists(listed)
    files[".aiqt/core/ownership.toml"] = own
    files["tools/check_portability.py"] = allow
    for rel, text in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return base


def _quiet(fn, *args):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return fn(*args)


def _released_tree(base):
    """A tree in the release state with both archives written and recorded, and the derived files written."""
    names = [archive_name("aiqt", _FX_V), archive_name("aiqt-hooks", _FX_V)]
    return _released_tree_from(_fx_tree(base, listed=names), names)


def _released_tree_from(base, names):
    """Bring a fixture tree in the release state through both runs (archives, then the derived files)."""
    if _quiet(run_write, base) != 0 or not all((base / "site/downloads" / n).is_file() for n in names):
        return None
    digests = {n: sha256_hex((base / "site/downloads" / n).read_bytes()) for n in names}
    (base / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (_FX_V, digests)]), encoding="utf-8")
    if _quiet(run_write, base) != 0:
        return None
    return base


def self_test_main(_mkdtemp=None):
    import shutil
    import tempfile
    failures = []

    def expect(tag, cond, text):
        if not cond:
            failures.append("{} {}".format(tag, text))

    import gen_skill
    expect("constant", PACKAGING_FIRST_VERSION == gen_skill.PACK_ALIGN_FIRST_VERSION,
           "PACKAGING_FIRST_VERSION must equal gen_skill.PACK_ALIGN_FIRST_VERSION")

    try:
        tmp = Path((_mkdtemp or tempfile.mkdtemp)(prefix="aiqt-plugin-release-selftest-"))
    except OSError as exc:
        failures.append("NOT RUN: the temp-root cases T1..T13: no writable temp directory ({}); coverage that "
                        "did not run FAILS the self-test".format(exc))
        tmp = None
    if tmp is not None:
        try:
            _self_test_cases(tmp, expect, gen_skill)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if failures:
        print("SELF-TEST FAIL:")
        for f in failures:
            print("  - " + f)
        return 1
    print("SELF-TEST PASS: T1 determinism, T2 byte layout, T3 root layout, T4 members, T5 identity, "
          "T6 dependency, T7 sources, T8 digest coupling, T9 no cycle, T10 single source, T11 lifecycle, "
          "T12 environment, T13 lists, T14 skill archive and alias, T15 skill placement (no skills/ in the hooks "
          "archive or, under --check, the hooks plugin root), S0 one skill archive name across gen_skill, this tool "
          "and RELEASING.md, N3 hosted version alignment, T16 the site/downloads names it writes, and the threshold "
          "constant all hold")
    return 0


def _self_test_cases(tmp, expect, gen_skill):
    v = _FX_V
    a_rel, h_rel = archive_rel("aiqt", v), archive_rel("aiqt-hooks", v)

    # T1 determinism: different roots, mtimes and modes give identical bytes.
    r1 = _fx_tree(tmp / "t1a")
    r2 = _fx_tree(tmp / "t1b")
    for dirpath, _d, files in os.walk(r2 / "plugin"):
        for f in files:
            os.chmod(Path(dirpath) / f, 0o600)
            os.utime(Path(dirpath) / f, (2000000000, 2000000000))
    cov1, cov2 = gensrc_coverage(r1), gensrc_coverage(r2)
    expect("T1", build_archive(r1, "plugin/aiqt-hooks", cov1) == build_archive(r2, "plugin/aiqt-hooks", cov2),
           "two builds with different mtimes and modes must give identical bytes")
    # T1 umask (plan 3.1): trees created under umask 077 and 000 (so their files carry modes 0600 and 0666)
    # build to the same bytes as the default tree.
    for mask in (0o077, 0o000):
        old = os.umask(mask)
        try:
            ru = _fx_tree(tmp / "t1-umask-{:03o}".format(mask))
            blob = build_archive(ru, "plugin/aiqt-hooks", gensrc_coverage(ru))
        finally:
            os.umask(old)
        expect("T1", blob == build_archive(r1, "plugin/aiqt-hooks", cov1),
               "a tree written under umask {:03o} must build to identical bytes".format(mask))

    # T2 byte layout: equal to the gen_skill byte-level oracle.
    members = collect_members(r1, "plugin/aiqt-hooks", cov1)
    expect("T2", build_archive(r1, "plugin/aiqt-hooks", cov1) == gen_skill._contract_zip(members),
           "the archive must equal gen_skill._contract_zip(members)")

    # T3 root layout: no directory entries, the manifest at the top with no prefix directory.
    with zipfile.ZipFile(io.BytesIO(build_archive(r1, "plugin/aiqt", cov1))) as zf:
        names = zf.namelist()
    expect("T3", MANIFEST_MEMBER in names and not any(n.endswith("/") for n in names)
           and not any(n.startswith("aiqt/") or n.startswith("plugin/") for n in names),
           "the plugin root must be the zip top with no directory entries (got {})".format(names))

    # T4 members: each unsafe entry is exit 2, writes nothing, and is refused for its own reason (one row per
    # refusal kind, so a removed branch that another later step would still trip goes red here).
    def t4(label, mutate, reason):
        r = _fx_tree(tmp / ("t4-" + label))
        mutate(r)
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            rc = run_write(r)
        expect("T4", rc == 2 and not (r / a_rel).exists() and not (r / h_rel).exists() and reason in err.getvalue(),
               "a {} member must be exit 2 writing nothing, refused as {!r} (got exit {}: {!r})".format(
                   label, reason, rc, err.getvalue()[-200:]))

    t4("stray", lambda r: (r / "plugin/aiqt/stray.txt").write_text("x"), "is covered by no .aiqt/gensrc.json")
    t4("symlink", lambda r: os.symlink("LICENSE", r / "plugin/aiqt/skills/aiqt/link.md"), "is a symlink")
    t4("dir-symlink", lambda r: os.symlink(".", r / "plugin/aiqt/skills/aiqt/loop"), "is a symlink")
    t4("hardlink", lambda r: os.link(r / "plugin/aiqt/LICENSE", r / "plugin/aiqt/skills/aiqt/hard.md"),
       "is a hard link")
    t4("fifo", lambda r: os.mkfifo(r / "plugin/aiqt/skills/aiqt/pipe.md"), "is not a regular file")
    t4("non-ascii", lambda r: (r / "plugin/aiqt/skills/aiqt/café.md").write_text("x"), "is not ASCII")
    t4("backslash", lambda r: (r / "plugin/aiqt/skills/aiqt/a\\b.md").write_text("x"),
       "holds a backslash or a colon")
    t4("colon", lambda r: (r / "plugin/aiqt/skills/aiqt/a:b.md").write_text("x"), "holds a backslash or a colon")
    # A `..`, `.` or empty component cannot be created on disk, so name_problem is asserted directly.
    for bad in ("skills/../x.md", "skills/./x.md", "skills//x.md", "/skills/x.md"):
        expect("T4", name_problem(bad) == "has an empty, `.` or `..` component",
               "member name {!r} must be refused as an empty, `.` or `..` component".format(bad))
    expect("T4", name_problem("skills/aiqt/SKILL.md") is None, "a plain member name must be accepted")

    # T5 identity.
    r = _fx_tree(tmp / "t5-version", plugin_version="1.1.0")
    (r / ".claude-plugin/marketplace.json").write_text(_fx_marketplace(v))
    expect("T5", _quiet(run_write, r) == 2, "a plugin.json version other than the release must be exit 2")
    r = _fx_tree(tmp / "t5-name")
    (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("other", v))
    expect("T5", _quiet(run_write, r) == 2, "a plugin.json name other than the entry must be exit 2")
    expect("T5", identity_problems({"name": "aiqt"}, {"name": "aiqt"}, "plugin/aiqt", v) != [],
           "a plugin.json with no version must be a problem")

    # T6 dependency.
    for label, deps in (("foreign", ["aiqt@other"]), ("unknown", ["nope"]),
                        ("range", [{"name": "aiqt", "version": ">=1.0.0"}])):
        r = _fx_tree(tmp / ("t6-" + label), deps=deps)
        expect("T6", _quiet(run_write, r) == 2, "a {} dependency must be exit 2".format(label))
    expect("T6", dependency_problems({"dependencies": ["aiqt", {"name": "aiqt", "version": v}]},
                                     "aiqt-hooks", "mk", ["aiqt", "aiqt-hooks"], v) == [],
           "a bare or exactly pinned dependency on the sibling plugin must pass")

    # T15 skill placement: in a clean tree the hooks archive carries no skills/ member while the skill plugin's
    # carries skills/aiqt/SKILL.md; a hooks plugin that still carries skills/aiqt/SKILL.md (a gensrc tree target
    # covering it, as before the hooks plugin dropped its copy) is exit 2 writing nothing, refused naming the
    # member. Red when the fixture puts the skill back in the hooks plugin, or the gate is reverted out of
    # build_archives.
    r = _fx_tree(tmp / "t15-clean")
    cov = gensrc_coverage(r)
    with zipfile.ZipFile(io.BytesIO(build_archive(r, "plugin/aiqt-hooks", cov))) as zf:
        hooks_names = zf.namelist()
    with zipfile.ZipFile(io.BytesIO(build_archive(r, "plugin/aiqt", cov))) as zf:
        skill_names = zf.namelist()
    expect("T15", not any(n.split("/")[0] == "skills" for n in hooks_names) and "skills/aiqt/SKILL.md" in skill_names,
           "the hooks archive must carry no skills/ member and the skill archive skills/aiqt/SKILL.md (got {} and "
           "{})".format(hooks_names, skill_names))
    r = _fx_tree(tmp / "t15-hooks-skill")
    (r / "plugin/aiqt-hooks/skills/aiqt").mkdir(parents=True, exist_ok=True)
    (r / "plugin/aiqt-hooks/skills/aiqt/SKILL.md").write_text("# skill\n", encoding="utf-8")
    gensrc = json.loads((r / ".aiqt/gensrc.json").read_text(encoding="utf-8"))
    gensrc["generated"].append({"kind": "tree", "target": "plugin/aiqt-hooks/skills/"})
    (r / ".aiqt/gensrc.json").write_text(json.dumps(gensrc), encoding="utf-8")
    err = io.StringIO()
    with redirect_stdout(io.StringIO()), redirect_stderr(err):
        rc = run_write(r)
    expect("T15", rc == 2 and not (r / a_rel).exists() and not (r / h_rel).exists()
           and "plugin aiqt-hooks: the archive carries 1 under skills/ (skills/aiqt/SKILL.md)" in err.getvalue(),
           "a hooks plugin carrying skills/aiqt/SKILL.md must be exit 2 writing nothing, naming the member (got exit "
           "{}: {!r})".format(rc, err.getvalue()[-300:]))
    # T15 under --check: a development tree builds no archive, so the stray skills directory in the hooks plugin
    # that --out refuses is a --check finding by itself (exit 1, naming it); a clean development tree still
    # passes (T11). Red when skill_dir_problems is reverted out of run_check (the development tree then passes).
    r = _fx_tree(tmp / "t15-check-dev", tree_version="1.1.1-dev\n")
    (r / "plugin/aiqt-hooks/skills/aiqt").mkdir(parents=True, exist_ok=True)
    (r / "plugin/aiqt-hooks/skills/aiqt/SKILL.md").write_text("# skill\n", encoding="utf-8")
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        rc = run_check(r)
    expect("T15", rc == 1 and "T15 plugin aiqt-hooks: plugin/aiqt-hooks/skills exists" in out.getvalue(),
           "--check on a development tree with a stray plugin/aiqt-hooks/skills must be exit 1 naming it (got exit "
           "{}: {!r})".format(rc, out.getvalue()[-300:]))
    r = _fx_tree(tmp / "t15-check-file", tree_version="1.1.1-dev\n")
    (r / "plugin/aiqt-hooks/skills").write_text("x", encoding="utf-8")
    expect("T15", _quiet(run_check, r) == 1, "--check must fail on a file named skills in the hooks plugin root")

    # A released tree for T7..T13.
    rel = _released_tree(tmp / "rel")
    expect("T11", rel is not None, "the release state must write the archives and, once recorded, the catalog")
    if rel is None:
        return
    expect("T11", _quiet(run_check, rel) == 0, "a clean released tree must pass --check")
    catalog = parse_catalog((rel / "site/marketplace.json").read_bytes())
    good_src = catalog["plugins"][0]["source"]

    # T7 sources.
    for label, src in (("relative", "./plugin/aiqt"),
                       ("http", dict(good_src, url=good_src["url"].replace("https:", "http:"))),
                       ("wrong-version", dict(good_src, url=archive_url("aiqt", "1.1.2"))),
                       ("bad-sha", dict(good_src, sha256="Z" * 64))):
        bad = json.loads(json.dumps(catalog))
        bad["plugins"][0]["source"] = src
        expect("T7", any(f.startswith("T7") for f in catalog_source_problems(bad, v)),
               "a {} source must be a T7 problem".format(label))
    bad = json.loads(json.dumps(catalog))
    bad["plugins"][0]["source"] = dict(good_src, url=good_src["url"].replace("https:", "http:"))
    r = _released_tree(tmp / "t7-check")
    (r / "site/marketplace.json").write_text(json.dumps(bad, indent=2) + "\n")
    expect("T7", _quiet(run_check, r) == 1, "an http source in the hosted marketplace must fail --check")

    # T8 digest coupling: one flipped archive byte.
    r = _released_tree(tmp / "t8")
    data = bytearray((r / a_rel).read_bytes())
    data[-30] ^= 0x01
    (r / a_rel).write_bytes(bytes(data))
    disk = {"aiqt": sha256_hex(bytes(data)), "aiqt-hooks": sha256_hex((r / h_rel).read_bytes())}
    expect("T8", any(f.startswith("T8") for f in catalog_digest_problems(catalog, disk, "the archive bytes")),
           "a flipped archive byte must be a T8 marketplace digest mismatch")
    (r / "VERSION").write_text("1.1.2-dev\n")
    expect("T8", _quiet(run_check, r) == 1, "a flipped archive byte must fail --check after the reopening")

    # T9 no cycle: rebuilding after writing the catalog gives identical bytes; a marketplace.json member
    # is refused.
    expect("T9", build_archive(rel, "plugin/aiqt", gensrc_coverage(rel)) == (rel / a_rel).read_bytes(),
           "rebuilding after the catalog is written must give identical bytes")
    r = _fx_tree(tmp / "t9-member")
    (r / "plugin/aiqt/skills/aiqt/marketplace.json").write_text("{}")
    expect("T9", _quiet(run_write, r) == 2, "a marketplace.json member must be exit 2")

    # T10 single source.
    mp = load_repo_marketplace(rel)
    shifted = json.loads(json.dumps(catalog))
    shifted["plugins"][0]["description"] = "changed"
    expect("T10", catalog_shape_problems(shifted, mp) != [], "a hosted copy differing outside source is drift")
    r = _released_tree(tmp / "t10-check")
    (r / ".claude-plugin/marketplace.json").write_text(_fx_marketplace(v, description="changed"))
    expect("T10", any(f.startswith("T10") for f in
                      catalog_shape_problems(parse_catalog((r / "site/marketplace.json").read_bytes()),
                                             load_repo_marketplace(r))),
           "a repository marketplace that moved must differ from the hosted copy")

    # N3 hosted version alignment (packaging change 6), at VERSION 1.1.1 with the release recorded. T7, T10 and
    # the render drift also fail these trees, so each row asserts the N3 finding itself, not the exit alone.
    def n3_check(r):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            rc = run_check(r)
        return rc, [line.strip() for line in out.getvalue().split("\n") if line.strip().startswith("N3 ")]

    def n3_mutate(r, mutate):
        hosted = parse_catalog((r / "site/marketplace.json").read_bytes())
        mutate(hosted["plugins"][0])
        (r / "site/marketplace.json").write_text(json.dumps(hosted, indent=2) + "\n")

    for label, mutate, reason in (
            ("entry", lambda e: e.__setitem__("version", "1.1.0"), "entry version '1.1.0' is not VERSION 1.1.1"),
            ("url-segment", lambda e: e["source"].__setitem__(
                "url", SITE_ORIGIN + "/downloads/plugins/1.1.0/" + archive_name("aiqt", v)),
             "names version 1.1.0 in its path, not VERSION 1.1.1"),
            ("archive-name", lambda e: e["source"].__setitem__("url", archive_url("aiqt", "1.1.0")),
             "archive name {!r} is not {}".format(archive_name("aiqt", "1.1.0"), archive_name("aiqt", v)))):
        r = _released_tree(tmp / ("n3-" + label))
        n3_mutate(r, mutate)
        rc, lines = n3_check(r)
        expect("N3", rc == 1 and any(reason in line for line in lines),
               "a hosted {} at 1.1.0 under VERSION 1.1.1 must fail --check with an N3 finding {!r} (got exit {}: "
               "{})".format(label, reason, rc, lines))
    rc, lines = n3_check(rel)
    expect("N3", rc == 0 and lines == [], "a clean released tree must give no N3 finding (got {})".format(lines))
    # The dev skip: the same stale entry under VERSION 1.1.2-dev gives no N3 finding.
    r = _released_tree(tmp / "n3-dev")
    n3_mutate(r, lambda e: e.__setitem__("version", "1.1.0"))
    (r / "VERSION").write_text("1.1.2-dev\n")
    rc, lines = n3_check(r)
    expect("N3", rc == 0 and lines == [], "N3 must skip on an X.Y.Z-dev VERSION (got exit {}: {})".format(rc, lines))
    # Before the record (the step 1 freeze of 1.1.2): the archives are written, the hosted file still names
    # 1.1.1, and N3 does not refuse that state.
    names2 = [archive_name(p, ver) for ver in (v, "1.1.2") for p in ("aiqt", "aiqt-hooks")]
    r = _released_tree(tmp / "n3-freeze")
    (r / "VERSION").write_text("1.1.2\n")
    (r / ".claude-plugin/marketplace.json").write_text(_fx_marketplace("1.1.2"))
    (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt", "1.1.2"))
    (r / "plugin/aiqt-hooks/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt-hooks", "1.1.2", ["aiqt"]))
    own, allow = _fx_lists(names2)
    (r / ".aiqt/core/ownership.toml").write_text(own)
    (r / "tools/check_portability.py").write_text(allow)
    wrote = _quiet(run_write, r)
    rc, lines = n3_check(r)
    expect("N3", wrote == 0 and rc == 0 and lines == [],
           "a 1.1.2 freeze before its record, with the hosted file at 1.1.1, must pass --check with no N3 finding "
           "(got write exit {}, check exit {}: {})".format(wrote, rc, lines))

    # T11 lifecycle.
    r = _fx_tree(tmp / "t11-dev", tree_version="1.1.1-dev\n")
    expect("T11", _quiet(run_write, r) == 0 and not (r / "site/downloads").exists(),
           "the development state must write nothing")
    expect("T11", _quiet(run_check, r) == 0, "a development tree with no release must pass --check")
    r = _released_tree(tmp / "t11-overwrite")
    (r / "plugin/aiqt/skills/aiqt/SKILL.md").write_text("# changed after the cut\n")
    expect("T11", _quiet(run_write, r) == 2, "overwriting a recorded release with other bytes must be exit 2")
    r = _released_tree(tmp / "t11-orphan")
    (r / "VERSION").write_text("1.1.2-dev\n")
    (r / "site/downloads" / archive_name("aiqt", "1.0.9")).write_bytes(b"x")
    expect("T11", any(f.startswith("T11") for f in
                      lifecycle_problems(archives_on_disk(r), recorded_archives(load_releases(r)), None,
                                         ["aiqt", "aiqt-hooks"])),
           "an orphan archive must be a T11 finding")
    expect("T11", _quiet(run_check, r) == 1, "an orphan archive must fail --check")
    r = _released_tree(tmp / "t11-missing")
    (r / "VERSION").write_text("1.1.2-dev\n")
    (r / h_rel).unlink()
    expect("T11", any(f.startswith("T11") for f in
                      lifecycle_problems(archives_on_disk(r), recorded_archives(load_releases(r)), None,
                                         ["aiqt", "aiqt-hooks"])),
           "a missing retained archive must be a T11 finding")
    expect("T11", _quiet(run_check, r) == 1, "a missing retained archive must fail --check")

    # T11 write set: a stale temporary beside the second archive is exit 2 (never a traceback), the first
    # archive is not left written, and the stale temporary is left alone.
    names = [archive_name("aiqt", v), archive_name("aiqt-hooks", v)]
    r = _fx_tree(tmp / "t11-stale-tmp", listed=names)
    stale = r / (h_rel + TMP_SUFFIX)
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_bytes(b"stale")
    try:
        rc = _quiet(run_write, r)
    except Exception as exc:  # an escaped error is the failure this row guards against
        rc = "raised {}".format(type(exc).__name__)
    expect("T11", rc == 2 and not (r / a_rel).exists() and not (r / h_rel).exists()
           and not (r / (a_rel + TMP_SUFFIX)).exists() and stale.read_bytes() == b"stale",
           "a stale temporary must be exit 2 leaving no archive and no temporary of this run (got {})".format(rc))
    # A rename failure in phase 2 removes the new file already renamed (it did not exist before).
    global _REPLACE
    calls = []

    def failing_replace(src, dst):
        calls.append(dst)
        if len(calls) == 2:
            raise OSError("injected rename failure")
        os.replace(src, dst)

    r = _fx_tree(tmp / "t11-rename", listed=names)
    saved_replace = _REPLACE
    _REPLACE = failing_replace
    try:
        try:
            rc = _quiet(run_write, r)
        except Exception as exc:
            rc = "raised {}".format(type(exc).__name__)
    finally:
        _REPLACE = saved_replace
    leftovers = [p for p in (r / "site/downloads").iterdir()] if (r / "site/downloads").is_dir() else []
    expect("T11", rc == 2 and len(calls) == 2 and leftovers == [],
           "a failed second rename must be exit 2 with the first archive rolled back and no temporary left "
           "(got {}, left {})".format(rc, sorted(p.name for p in leftovers)))

    # A rename failure after an existing file was renamed over: the earlier file gets its earlier bytes back
    # through the restore write, the new file is removed, and the message says rolled back.
    def ws_case(label, restore):
        global _REPLACE, _RESTORE
        d = tmp / ("t11-ws-" + label)
        d.mkdir()
        old, new = d / "old.txt", d / "new.txt"
        old.write_bytes(b"earlier")
        calls.clear()
        saved = (_REPLACE, _RESTORE)
        _REPLACE, _RESTORE = failing_replace, restore
        try:
            try:
                write_set({old: b"this run", new: b"n"})
                err = None
            except WriteSetError as exc:
                err = exc
            except Exception as exc:
                err = "raised {}".format(type(exc).__name__)
        finally:
            _REPLACE, _RESTORE = saved
        return d, old, new, err

    d, old, new, err = ws_case("restored", _RESTORE)
    expect("T11", isinstance(err, WriteSetError) and old.read_bytes() == b"earlier" and not new.exists()
           and sorted(p.name for p in d.iterdir()) == ["old.txt"] and "rolled back" in str(err)
           and "nothing written" not in failure_text(err),
           "a failed rename after an existing file must restore its earlier bytes, remove the new file and "
           "every temporary, and say rolled back (got {!r})".format(err))

    def failing_restore(path, data):
        raise OSError("injected restore failure")

    d, old, new, err = ws_case("restore-fails", failing_restore)
    expect("T11", isinstance(err, WriteSetError) and old.read_bytes() == b"this run" and not new.exists()
           and "rollback incomplete" in str(err) and "{} could not be restored".format(old) in str(err)
           and "nothing written" not in failure_text(err),
           "a failed restore write must be named as an incomplete rollback, never as nothing written "
           "(got {!r})".format(err))

    # The derived run of a release (the second run): the archives and site/_redirects already exist. A
    # failure at the last rename leaves the archives and site/_redirects with their earlier bytes, removes the
    # new marketplace and SHA256SUMS, leaves no temporary, and reports a rollback, not nothing written.
    r = _fx_tree(tmp / "t11-derived", listed=names)
    first = _quiet(run_write, r)
    digests = {n: sha256_hex((r / "site/downloads" / n).read_bytes()) for n in names} if first == 0 else {}
    (r / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (v, digests)]), encoding="utf-8")
    kept = ("site/_redirects", a_rel, h_rel)
    earlier = {rel_: (r / rel_).read_bytes() for rel_ in kept if (r / rel_).is_file()}
    calls.clear()

    def failing_last_replace(src, dst):
        calls.append(dst)
        if dst.name == "_redirects":
            raise OSError("injected rename failure")
        os.replace(src, dst)

    err = io.StringIO()
    saved_replace = _REPLACE
    _REPLACE = failing_last_replace
    try:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                rc = run_write(r)
        except Exception as exc:
            rc = "raised {}".format(type(exc).__name__)
    finally:
        _REPLACE = saved_replace
    temps = [p.name for p in (r / "site").rglob("*" + TMP_SUFFIX)]
    expect("T11", first == 0 and rc == 2 and len(calls) == 5 and len(earlier) == 3
           and all((r / rel_).read_bytes() == data for rel_, data in earlier.items())
           and not (r / "site/marketplace.json").exists() and not (r / "site/downloads/SHA256SUMS").exists()
           and temps == [] and "rolled back" in err.getvalue() and "nothing written" not in err.getvalue(),
           "a failed rename in the derived run must leave the earlier files as they were and report a rollback "
           "(got {}, {} renames, temporaries {}: {!r})".format(rc, len(calls), temps, err.getvalue()[-200:]))

    # T14 skill archive and alias: SHA256SUMS lists aiqt-skill-<V>.zip (never the bare aiqt-<V>.zip, never the
    # alias), and the freeze's skill latest line outside the generated block is kept.
    plug = {"aiqt": "a" * 64, "aiqt-hooks": "b" * 64}
    for spelling, listed_ok in ((skill_archive_name(v), True), ("aiqt-{}.zip".format(v), False)):
        arts = {"site/downloads/" + spelling: "sha256:" + "c" * 64}
        arts.update({"site/downloads/" + archive_name(p, v): "sha256:" + hx for p, hx in plug.items()})
        got = dict(sums_entries([(v, arts)], v, ["aiqt", "aiqt-hooks"], plug))
        expect("T14", (got.get(spelling) == "c" * 64) == listed_ok and SKILL_LATEST_NAME not in got,
               "SHA256SUMS must {}list a recorded {}".format("" if listed_ok else "not ", spelling))
    skill_line = "/downloads/{} /downloads/{} 302".format(SKILL_LATEST_NAME, skill_archive_name(v))
    r = _fx_tree(tmp / "t14-alias", listed=names)
    (r / "site/_redirects").write_text("/rule1 /rules/#rule1 301\n" + skill_line + "\n", encoding="utf-8")
    r = _released_tree_from(r, names)
    expect("T14", r is not None and skill_line in (r / "site/_redirects").read_text(encoding="utf-8").split("\n")
           and _quiet(run_check, r) == 0,
           "the skill latest 302 line must survive the alias block render and pass --check")

    # S0 skill archive name: gen_skill.versioned_zip_basename, skill_archive_name and RELEASING.md step 2 give one
    # name. Each break below is one finding and fails --check (exit 1); an absent RELEASING.md is exit 2.
    r = _fx_tree(tmp / "s0", tree_version="1.1.1-dev\n")
    got = skill_name_problems(r, [PACKAGING_FIRST_VERSION, "1.2.0"])
    expect("S0", got == [] and _quiet(run_check, r) == 0,
           "the producers and RELEASING.md must agree on aiqt-skill-<V>.zip (got {})".format(got))
    # Clean checklists: aiqt-skill-<V>.zip, aiqt-skill-N.zip and aiqt-skill-latest.zip are no bare skill zip name
    # (each a finding under the pre-1.1.1 prefix rule), and by shape neither are the plugin archives and aliases.
    for label, doc in (("aiqt-skill-<V>.zip in the checklist", _FX_RELEASING.replace(
                           "stage `aiqt-skill-<new>.zip`", "stage `aiqt-skill-<V>.zip`")),
                       ("aiqt-skill-N.zip, aiqt-skill-1.1.1.zip and aiqt-skill-latest.zip in the checklist",
                        _FX_RELEASING.replace("stage `aiqt-skill-<new>.zip`", "stage `aiqt-skill-N.zip`\n"
                                              "   (`aiqt-skill-1.1.1.zip`) beside `aiqt-skill-latest.zip`")),
                       ("plugin archives and aliases in the checklist", _FX_RELEASING.replace(
                           "stage `aiqt-skill-<new>.zip`", "stage `aiqt-skill-<new>.zip`, `aiqt-plugin-N.zip`,\n"
                           "   `aiqt-hooks-plugin-N.zip`, `aiqt-skill.zip` and `aiqt-latest.zip`")),
                       # A longer name holding a bare one, and a digit-led tail that is no version, are no bare
                       # skill zip name (each a finding without the left boundary or the version shape).
                       ("other-aiqt-1.1.1.zip in the checklist", _FX_RELEASING.replace(
                           "stage `aiqt-skill-<new>.zip`", "stage `aiqt-skill-<new>.zip` beside `other-aiqt-1.1.1.zip`")),
                       ("other-aiqt-<old>.zip outside the checklist",
                        _FX_RELEASING + "keep site/downloads/other-aiqt-<old>.zip\n"),
                       ("aiqt-2026-notes.zip in the checklist", _FX_RELEASING.replace(
                           "stage `aiqt-skill-<new>.zip`", "stage `aiqt-skill-<new>.zip` beside `aiqt-2026-notes.zip`"))):
        (r / "RELEASING.md").write_text(doc, encoding="utf-8")
        got = skill_name_problems(r, [PACKAGING_FIRST_VERSION])
        expect("S0", got == [] and _quiet(run_check, r) == 0,
               "{} must be no S0 finding and pass --check (got {})".format(label, got))
    # Each break is one finding that names its cause.
    for label, doc, named in (
            ("the bare name in step 2", _FX_RELEASING.replace("aiqt-skill-N.zip", "aiqt-N.zip"),
             "RELEASING.md step 2 gives aiqt-1.1.1.zip"),
            ("no step 2 command", _FX_RELEASING.partition("2. Compute.")[0] + "2. Compute.\n",
             "no four-file sha256sum command"),
            ("a bare placeholder outside the checklist",
             _FX_RELEASING + "git add site/downloads/aiqt-<skill version>.zip\n", "aiqt-<skill version>.zip"),
            ("a bare <old> placeholder in the checklist", _FX_RELEASING.replace(
                "stage `aiqt-skill-<new>.zip`", "stage `aiqt-<old>.zip`"), "aiqt-<old>.zip"),
            ("a bare <V> placeholder in the checklist", _FX_RELEASING.replace(
                "stage `aiqt-skill-<new>.zip`", "stage `aiqt-<V>.zip`"), "aiqt-<V>.zip"),
            ("a bare N placeholder in the checklist", _FX_RELEASING.replace(
                "stage `aiqt-skill-<new>.zip`", "stage `aiqt-N.zip`"), "aiqt-N.zip"),
            ("a bare release version in the checklist", _FX_RELEASING.replace(
                "stage `aiqt-skill-<new>.zip`", "stage `aiqt-1.1.1.zip`"), "aiqt-1.1.1.zip"),
            ("a bare dev version in the checklist", _FX_RELEASING.replace(
                "stage `aiqt-skill-<new>.zip`", "stage `aiqt-1.1.1-dev.zip`"), "aiqt-1.1.1-dev.zip"),
            ("a bare path after a slash in the checklist", _FX_RELEASING.replace(
                "site/downloads/aiqt-skill-1.0.6.zip", "site/downloads/aiqt-1.0.6.zip"), "aiqt-1.0.6.zip"),
            ("no checklist section", _FX_RELEASING.replace("Version bump checklist.", "Bump."),
             "no checklist section")):
        (r / "RELEASING.md").write_text(doc, encoding="utf-8")
        got = skill_name_problems(r, [PACKAGING_FIRST_VERSION])
        expect("S0", len(got) == 1 and named in got[0] and _quiet(run_check, r) == 1,
               "{} must be one S0 finding naming {} and fail --check (got {})".format(label, named, got))
    (r / "RELEASING.md").write_text(_FX_RELEASING, encoding="utf-8")
    saved_basename = gen_skill.versioned_zip_basename
    try:
        gen_skill.versioned_zip_basename = "aiqt-{}.zip".format
        got = skill_name_problems(r, [PACKAGING_FIRST_VERSION])
        rc = _quiet(run_check, r)
    finally:
        gen_skill.versioned_zip_basename = saved_basename
    expect("S0", len(got) == 1 and "gen_skill.versioned_zip_basename gives aiqt-1.1.1.zip" in got[0] and rc == 1,
           "a producer writing the bare name must be one S0 finding and fail --check (got {}, {})".format(got, rc))
    (r / "RELEASING.md").unlink()
    expect("S0", _quiet(run_check, r) == 2, "an absent RELEASING.md must fail closed (exit 2)")

    # T16 the site/downloads names this tool writes: release_downloads (the set tools/gen_skill.py admits beside
    # its own outputs) equals what run_write leaves in site/downloads at each point of the cut: none in the
    # development state, the two archives after the freeze run, SHA256SUMS too after the derived run, and the
    # next cut's archives beside the earlier release's. A rule that drops SHA256SUMS, the retained archives or
    # the current release's archives makes a row red.
    def downloads_listed(tree):
        d = tree / "site/downloads"
        return set(os.listdir(d)) if d.is_dir() else set()

    def downloads_admitted(tree):
        return release_downloads(load_releases(tree), load_repo_marketplace(tree))

    r = _fx_tree(tmp / "t16-dev", tree_version="1.1.1-dev\n")
    expect("T16", _quiet(run_write, r) == 0 and downloads_listed(r) == downloads_admitted(r) == set(),
           "the development state before the first cut must write and admit nothing (admits {})".format(
               sorted(downloads_admitted(r))))
    r = _fx_tree(tmp / "t16-cut", listed=names, records=[("1.0.5", None), (v, None)])
    wrote = _quiet(run_write, r)
    expect("T16", wrote == 0 and downloads_listed(r) == downloads_admitted(r) == set(names),
           "the freeze run must write exactly the admitted names (wrote {}, admits {})".format(
               sorted(downloads_listed(r)), sorted(downloads_admitted(r))))
    r = _released_tree_from(r, names)
    expect("T16", r is not None and downloads_listed(r) == downloads_admitted(r) == set(names) | {SUMS_PARTS[-1]},
           "the derived run must write exactly the admitted names, SHA256SUMS included (wrote {}, admits {})".format(
               sorted(downloads_listed(r)) if r else None, sorted(downloads_admitted(r)) if r else None))
    if r is not None:
        later = "1.1.2"
        later_names = [archive_name(p, later) for p in ("aiqt", "aiqt-hooks")]
        digests = {n: sha256_hex((r / "site/downloads" / n).read_bytes()) for n in names}
        (r / "VERSION").write_text(later + "\n")
        (r / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (v, digests), (later, None)]),
                                          encoding="utf-8")
        (r / ".claude-plugin/marketplace.json").write_text(_fx_marketplace(later))
        (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt", later))
        (r / "plugin/aiqt-hooks/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt-hooks", later, ["aiqt"]))
        own, allow = _fx_lists(names + later_names)
        (r / ".aiqt/core/ownership.toml").write_text(own)
        (r / "tools/check_portability.py").write_text(allow)
        wrote = _quiet(run_write, r)
        want = set(names) | set(later_names) | {SUMS_PARTS[-1]}
        expect("T16", wrote == 0 and downloads_listed(r) == downloads_admitted(r) == want,
               "the next cut's freeze run must keep the earlier archives and add its own, all admitted (wrote {}, "
               "admits {})".format(sorted(downloads_listed(r)), sorted(downloads_admitted(r))))

    # T12 environment.
    saved = os.environ.get("AIQT_SITE_HOST")
    try:
        before = render_catalog(mp, v, {"aiqt": "0" * 64, "aiqt-hooks": "1" * 64})
        os.environ["AIQT_SITE_HOST"] = "elsewhere.example"
        after = render_catalog(mp, v, {"aiqt": "0" * 64, "aiqt-hooks": "1" * 64})
    finally:
        if saved is None:
            os.environ.pop("AIQT_SITE_HOST", None)
        else:
            os.environ["AIQT_SITE_HOST"] = saved
    expect("T12", before == after and b"https://aiqt.ai/downloads/" in after,
           "AIQT_SITE_HOST must leave the hosted marketplace bytes unchanged")

    # T13 lists.
    for label, which in (("ownership", 0), ("BINARY_ALLOW", 1)):
        r = _released_tree(tmp / ("t13-" + label))
        own, allow = _fx_lists([archive_name("aiqt", v)])
        full_own, full_allow = _fx_lists([archive_name("aiqt", v), archive_name("aiqt-hooks", v)])
        (r / ".aiqt/core/ownership.toml").write_text(own if which == 0 else full_own)
        (r / "tools/check_portability.py").write_text(allow if which == 1 else full_allow)
        expect("T13", _quiet(run_check, r) == 1, "an archive missing from {} must fail --check".format(label))


def _parse_args(argv):
    if argv == []:
        return ("write", None)
    if argv == ["--check"]:
        return ("check", None)
    if argv == ["--self-test"]:
        return ("self-test", None)
    if len(argv) == 2 and argv[0] == "--out" and argv[1] and not argv[1].startswith("-"):
        return ("out", Path(argv[1]))
    return None


def main():
    parsed = _parse_args(sys.argv[1:])
    if parsed is None:
        print("usage: build_plugin_release.py [--check | --self-test | --out DIR]; fail-closed", file=sys.stderr)
        return 2
    mode, out = parsed
    if mode == "self-test":
        return self_test_main()
    root = repo_root()
    if mode == "check":
        return run_check(root)
    if mode == "out":
        return run_out(root, out.resolve())
    return run_write(root)


if __name__ == "__main__":
    sys.exit(main())
