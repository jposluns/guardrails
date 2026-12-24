#!/usr/bin/env python3
"""Generate the universal AIQT chat-assistant skill from a single source, drift-gated like the others.

The shipped chat artefacts (the SKILL.md the zip carries, the aiqt-instructions.md fallback) were
hand-maintained copies sitting one layer above the gated rule corpus, with nothing checking them
against it. This generator closes that gap the same way the rest of the pack is closed: one canonical
source, .aiqt/core/skill/skill-source.md, carries the distilled chat standard (the apex, the four
facet definitions, the five-rule surfacing loop, and the chat-applicable security cut), and every
security rule and the apex are cited BY corpus-id and resolved against the live .aiqt/core/rules/
corpus (via gen_rules.load_corpus). An id that does not resolve is a fail-closed exit 2: the skill can
never cite a rule that does not exist. The rendered body is time-independent (the build date lives
only in the manifest and provenance), so --check is a pure byte comparison like the sibling gates.

Outputs (three in the reserved site/downloads/aiqt/ subtree, the standalone instructions file and the two zips
beside it in site/downloads/, and the skill plugin's copy of SKILL.md, written only where that plugin root exists):
  site/downloads/aiqt/SKILL.md        the generated skill body (the text the zip carries)
  site/downloads/aiqt/manifest.json   version, date, source-corpus hash, included corpus-ids
  site/downloads/aiqt/provenance.md   human-readable provenance for the same facts
  site/downloads/aiqt-instructions.md   the same body wrapped in the no-Skills-feature preamble
  site/downloads/aiqt-skill.zip       the public download, packed deterministically from that SKILL.md
  site/downloads/aiqt-skill-1.0.6.zip the version-numbered copy the site links to (byte-identical alias)
  plugin/aiqt/skills/aiqt/SKILL.md    the same skill inside the Claude Code skill plugin aiqt: the SAME bytes as
                                      site/downloads/aiqt/SKILL.md (one render, no plugin variant)

The skill plugin's skills/ tree is owned by this generator alone (tools/gen_hooks.py never writes, prunes or
judges it) and is orphan-scanned in full like the reserved tree: only aiqt/ and aiqt/SKILL.md may sit there.
--check also compares the plugin copy on disk with site/downloads/aiqt/SKILL.md on disk (the pair leg), so the
copy cannot diverge. The plugin copy is pack content, not a separate release artefact (RELEASING.md). It is
written only when its plugin root (PLUGIN_ROOTS) already exists: a tree without the skill plugin gets nothing
under plugin/. The hooks plugin aiqt-hooks carries NO copy: it declares a dependency on the skill plugin
instead, and a second copy there would load the skill twice (plugin skills are namespaced, so nothing turns
either copy off). A plugin/aiqt-hooks/skills/ entry an earlier release wrote is a leftover
(retired_skills_leftovers): named for removal, never deleted, like an orphan (a normal run exits 2 before
writing anything, --check exits 1). The skill-only zip is
also held to the chat upload shape (skill_zip_shape_problems): exactly one SKILL.md, no .claude-plugin/
entry and at most SKILL_ZIP_MAX_FILES files.

Latest only, allow-listed: only the current skill version is served, and the top
level of site/downloads admits ONLY declared outputs: this generator's (aiqt-instructions.md,
aiqt-skill.zip, the current version-numbered zip: aiqt-skill-<version>.zip for every skill version, see
versioned_zip_basename), the generated aiqt/ directory, and the top-level
outputs of the two sibling owners, read from each owner's own table (gen_mappings.GENSRC_OUTPUTS:
mappings.csv and mappings.json; check_sized_instructions.SIZED: the two sized condensations), and the files
the plugin release builder writes for the releases changelog.toml records, by the builder's own rule
(build_plugin_release.release_downloads: the plugin archives and SHA256SUMS; consulted only for an entry no
other rule admits, reading changelog.toml and .claude-plugin/marketplace.json). Any OTHER
entry, whatever its name, case or type (a stale versioned zip, a backup, a case or separator variant, a
symlink, directory or special file), fails closed, naming the entry for the maintainer to remove (git rm
if tracked, rm if untracked: an interrupted run's leftover temporary file is untracked). A normal run exits 2
before writing anything; --check exits 1. The generator never deletes a file ANYWHERE: an orphan in the
reserved site/downloads/aiqt/ tree is likewise named for removal (normal run exit 2 before writing anything,
--check exit 1), never unlinked. Every output, and every input this generator reads itself apart from the rule corpus (see the
threat model), is read (and every output written) relative to directory descriptors: the repository root is opened ONCE per run, before any
input is read, and every walk starts from that one descriptor; each parent component
is opened with O_DIRECTORY|O_NOFOLLOW from it, the temporary file is created O_EXCL|O_NOFOLLOW at the
parent's descriptor, fsynced, and renamed over the target with os.replace anchored to the same descriptor.

Threat model: the generator defends against hostile STATIC tree state, anything a
hostile commit can plant (a symlink at any component, a hard link, a FIFO or device, a wrong type, an orphan,
an unknown entry), and fails closed on it: such an entry is refused or named, never read through, written
through or deleted. That holds for every output and for every other input this generator reads: LICENSE,
skill-source.md, the hooks manifest, the evidence page and the pack VERSION (read only for the skill/pack
version alignment rule, and only in the authoring tree; see resolve_pack_version), and changelog.toml and the
repository marketplace (read only to judge a site/downloads entry no other rule admits; see
_release_builder_downloads) are each read through the descriptor-anchored
reader (O_NOFOLLOW on every component, O_NONBLOCK, fstat a regular file with exactly one link), so a hard link at a
declared output or at one of those four inputs is refused, never read and accepted (so a hard-link-copied
checkout, made with cp -al, is refused; an input's refusal says to break the link by copying the file and
moving the copy over it, never to git rm it). The rule corpus is NOT read
that way: it is read by gen_rules.load_corpus, a shared loader this generator does not change, and then this
generator's own _rule_body rereads each included rule by plain path (for the source-corpus hash, over the rule's
full render, gen_rules.full_body, so a source using the `## Detail` split hashes as its core render, a
blank line and its detail layer), with
no link or type check. tools/check_manifest.py refuses a symlinked corpus source (exit 2), but neither it, the
loader nor _rule_body refuses a FIFO at a corpus path (each blocks on it; load_corpus reaches it first): a disclosed
gap in the corpus reads, outside the descriptor reader. It does NOT claim defence against a CONCURRENT writer racing the run inside the
checkout: whoever can write the checkout during the run can rewrite this generator itself. Disclosed
residual: a held descriptor pins a directory's inode, not its ancestry, so a directory renamed out of the
repository mid-run, or a file moved onto this run's temporary name during the run, is out of scope.

  gen_skill.py            regenerate every output
  gen_skill.py --check    fail (exit 1) on drift; exit 2 on a malformed source or an unknown corpus-id
  gen_skill.py --self-test  prove the gate fails on drift, an unknown id, an orphan output, a bad target
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: gen_skill.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import errno
import hashlib
import io
import json
import os
import re
import stat
import struct
import subprocess
import tomllib
import zipfile
import zlib
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # not a version problem: every Python 3.14 ships tomllib
    import os
    try:
        sys.stderr.write(
            "error: gen_skill.py cannot import tomllib, part of the Python standard library; "
            "this installation is incomplete. Nothing was run (cannot evaluate).\n")
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import repo_root, reconcile, unknown_args_refused  # noqa: E402
from _standards import dir_or_absent, dir_present  # noqa: E402
from gen_rules import full_body, load_corpus, read_rule_source  # noqa: E402

# The canonical apex ordering. It MUST appear verbatim in the apex rule body (prjint1), so the skill's
# top-line ordering is tied to the corpus and cannot silently drift from it.
CANON_ORDERING = "(Accuracy = Integrity = Quality = Trust) > Progress > Speed > Cost"
# The security family's CIA-plus-privacy order, matching gen_agents.CIA_FACET_ORDER, so the rendered
# security entries sort deterministically the same way the rest of the pack orders that family.
CIA_FACET_ORDER = {"SECC": 0, "SECI": 1, "SECA": 2, "SECP": 3}
# AIQT-facet order for the conduct block (accuracy, integrity, quality, trust, progress), so the
# non-security conduct rules render in a stable, facet-grouped order the same way the security block does.
AIQT_FACET_ORDER = {"ACCUR": 0, "INTEG": 1, "QUALI": 2, "TRUST": 3, "PROGR": 4}

# Output locations, as relative parts joined under the repo root (or a --self-test temp root).
RESERVED_PARTS = ("site", "downloads", "aiqt")            # 100% generated: orphan-scanned in full
INSTRUCTIONS_PARTS = ("site", "downloads", "aiqt-instructions.md")  # a standalone named output
ZIP_PARTS = ("site", "downloads", "aiqt-skill.zip")       # a standalone named BINARY output: the stable
# "latest" alias, kept byte-identical to the version-numbered copy so a direct link never breaks across
# releases. The site links to the version-numbered copy; both are written from the same bytes, so
# gen_skill --check (which compares each to disk) keeps the two byte-identical.
ZIP_VERSIONED_PARTS = ("site", "downloads", "aiqt-skill-1.0.6.zip")  # the version-numbered copy the site
# links to. The literal version here is tied to the skill meta version (skill-source.md) by a fail-closed
# assertion in build_outputs, so a skill bump that forgets to update this name fails closed.
# Skill version policy: the skill is versioned on its own before the 1.1.1 pack release (skill 1.0.6 under
# pack release 1.0.5). From the 1.1.1 pack release on, the skill version equals the pack version: build_outputs
# refuses (exit 2) a skill meta version that differs from the pack version once it is at or above
# PACK_ALIGN_FIRST_VERSION (pack_alignment_problem). The rule is a release-time rule of the authoring
# repository: it is enforced only in the authoring tree, where the root VERSION is the pack version
# (resolve_pack_version); an adopter tree is not re-checked (a release ships only after the authoring check
# passed). Below the first version the two stay independent, so a tree at pack 1.0.5 with skill 1.0.6 still
# builds. Between release cuts the authoring tree's VERSION carries the planned next version with the fixed
# development suffix (X.Y.Z-dev, generated from changelog.toml [unreleased]); the rule does not apply to such a
# development VERSION (components stay independently versioned on main) and re-arms when the cut makes VERSION a
# bare X.Y.Z again. Component versions (the skill meta version, the plugin version) stay bare MAJOR.MINOR.PATCH.
# The skill plugin carries the chat skill (the two-plugin layout decided on 2026-11-14): its copy under the
# PLUGIN_ROOTS root is written from the SAME string as the reserved SKILL.md (one source, no plugin-specific
# variant), so the copies are byte-identical by construction, and --check also compares it on disk (the pair
# leg). The root's skills/ tree is 100% generated by this generator (tools/gen_hooks.py never writes or prunes it)
# and orphan-scanned in full; the only entries it may hold are PLUGIN_SKILL_REL_PARTS and its parent directory.
# The copy is written only where its plugin root already exists: a tree without it gets nothing under plugin/.
# Since the maintainer's decision of 2026-11-29 the hooks plugin carries no copy (it declares a dependency on the
# skill plugin, so installing it installs the skill); RETIRED_PLUGIN_SKILLS_PARTS is the skills/ tree it carried
# before, which this generator now only names as a leftover (retired_skills_leftovers), never writes or deletes.
SKILL_PLUGIN_ROOT_PARTS = ("plugin", "aiqt")
PLUGIN_SKILL_REL_PARTS = ("aiqt", "SKILL.md")   # relative to a plugin root's skills/ tree
PLUGIN_ROOTS = (SKILL_PLUGIN_ROOT_PARTS,)
RETIRED_PLUGIN_SKILLS_PARTS = ("plugin", "aiqt-hooks", "skills")
# Published skill downloads pinned by sha256: {basename: 64 lowercase hex}. A key is a versioned skill zip name in
# the one aiqt-skill- spelling (versioned_zip_basename or flat_zip_basename) or that name plus '.sha256'
# (_PIN_KEY); any other key or a malformed digest is exit 2 where the map is judged (RETAINED_DOWNLOADS in every
# tree, PUBLISHED_CURRENT in the authoring tree only).
# RETAINED_DOWNLOADS: earlier published archives kept under site/downloads beside the current outputs
# (latest_only_problems). In every tree one that is present must be a regular file, judged without following a
# link, whose sha256 equals its pin; one that is absent is a problem in the authoring tree only; a key that is
# also a current output of this generator is exit 2.
# PUBLISHED_CURRENT: current outputs as published (published_pin_problems, authoring tree only): a build whose
# bytes for a pinned name differ from the pin, a pinned name that is no current output, and a name in both maps
# are exit 2 before any write.
RETAINED_DOWNLOADS = {}
PUBLISHED_CURRENT = {}
_PIN_KEY = re.compile(r"aiqt-skill-(?:flat-)?[0-9]+\.[0-9]+\.[0-9]+\.zip(?:\.sha256)?")
_PIN_HEX = re.compile(r"[0-9a-f]{64}")
# The skill-only zip's upload shape (the maintainer's packaging requirement of 2026-11-15: one SKILL.md, no
# .claude-plugin/ entry, at most 200 files).
SKILL_ZIP_MAX_FILES = 200
SKILL_SRC_PARTS = (".aiqt", "core", "skill", "skill-source.md")
# The pack version file (generated from changelog.toml by tools/gen_changelog.py), read for the alignment rule
# in the authoring tree only (resolve_pack_version); its read is bounded like opf/VERSION's in
# tools/gen_manifest.py.
PACK_VERSION_PARTS = ("VERSION",)
PACK_VERSION_REL = "/".join(PACK_VERSION_PARTS)
PACK_VERSION_MAX_BYTES = 64
# The most characters of a refused input's text an error message echoes.
_ECHO_MAX_CHARS = 80
# The first pack version from which a component version (the chat skill here, the hooks plugin in
# tools/gen_hooks.py, which imports this constant) must equal the pack version. One constant for both rules,
# so the two cannot start at different releases. Exact MAJOR.MINOR.PATCH, compared numerically.
PACK_ALIGN_FIRST_VERSION = "1.1.1"
# The fixed development suffix of a tree version between release cuts. The reference grammar is
# opf/tools/_semver.py (DEV_SUFFIX, parse_tree_version, re-exported by tools/check_versions.py); it is held here
# as a self-contained copy rather than imported, because importing either module would add files to this
# generator's declared import closure (.aiqt/core/renderers.toml) and to gen_hooks', which imports this module.
_PACK_DEV_SUFFIX = "-dev"
# A pack VERSION file is exactly a bare MAJOR.MINOR.PATCH, optionally followed by exactly _PACK_DEV_SUFFIX, and
# one LF (the tree-version grammar of _semver.parse_tree_version plus the file's single LF): [0-9] never \d, no
# leading zero, \Z never $, the suffix literal and case-sensitive (no counter, no other pre-release or build tag).
_PACK_VERSION_FILE = re.compile(
    r"((?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-dev)?)\n\Z")
_PLAIN_SEMVER = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")
# The pack version as parse_pack_version returns it (no LF): the same tree-version grammar.
_PACK_TREE_VERSION = re.compile(r"((?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))(-dev)?\Z")


def _semver_tuple(text):
    """(MAJOR, MINOR, PATCH) as integers for a strict plain SemVer string, or None for anything else."""
    if not isinstance(text, str) or not _PLAIN_SEMVER.match(text):
        return None
    return tuple(int(part) for part in text.split("."))


def _pack_tree_version(text):
    """((MAJOR, MINOR, PATCH), is_dev) for exactly X.Y.Z or X.Y.Z-dev, or None for anything else (the
    grammar of _semver.parse_tree_version: no other suffix, no trailing newline)."""
    if not isinstance(text, str):
        return None
    m = _PACK_TREE_VERSION.match(text)
    if m is None:
        return None
    return _semver_tuple(m.group(1)), m.group(2) is not None


def _echo(raw, limit=_ECHO_MAX_CHARS):
    """repr of raw for an error message, cut to limit characters, so a large hostile file never floods a log."""
    text = repr(raw)
    return text if len(text) <= limit else "{}... (cut from {} characters)".format(text[:limit], len(text))


def parse_pack_version(raw, where="VERSION"):
    """The pack version a VERSION file's raw text declares, without its LF and with any development suffix
    kept ("1.1.1" or "1.1.1-dev"). Raises ValueError unless the text is exactly a bare MAJOR.MINOR.PATCH,
    optionally followed by exactly _PACK_DEV_SUFFIX ("-dev": no counter, no other suffix, case-sensitive),
    followed by one LF (no CR, no other whitespace, no prefix). The text is echoed cut to _ECHO_MAX_CHARS
    characters."""
    m = _PACK_VERSION_FILE.match(raw) if isinstance(raw, str) else None
    if m is None:
        raise ValueError("{} {} is not a bare MAJOR.MINOR.PATCH (or MAJOR.MINOR.PATCH{}) followed by one newline; "
                         "fail-closed".format(where, _echo(raw), _PACK_DEV_SUFFIX))
    return m.group(1)


def authoring_marker_tracked(root, marker_rel):
    """True when the git index of the repository holding root tracks root/marker_rel (`git ls-files -z
    --cached -- marker_rel`, run in root), else False. This is the second sign of the authoring repository that
    resolve_pack_version consults when the marker file itself is absent: the authoring repository tracks its
    marker (tools/gen_manifest.py check_authoring_only refuses a tracked marker that is missing on disk), and no
    release, pin or install carries it (.aiqt/core/ownership.toml excludes it by an exact literal), so an
    adopter's index never tracks it. Only a positive answer counts: a root that is not in a git work tree, a
    missing git binary, a nonzero exit or a timeout is False (an adopter tree need not be a git repository, and
    the parent behaviour judged such a tree without git). The call is pinned like gen_manifest.git_tracked on the
    hook and transport options only: the GIT_* environment is scrubbed, core.fsmonitor=false (a repository-config
    fsmonitor hook is attacker-chosen code), protocol.allow=never and GIT_NO_LAZY_FETCH=1; unlike git_tracked it
    passes neither --no-replace-objects nor core.commitGraph=false (ls-files --cached reads the index, not objects
    or the commit graph). ls-files --cached runs no filter, hook or transport."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_NO_LAZY_FETCH"] = "1"
    try:
        proc = subprocess.run(["git", "-C", str(root), "-c", "core.fsmonitor=false", "-c", "protocol.allow=never",
                               "ls-files", "-z", "--cached", "--", marker_rel],
                              capture_output=True, timeout=60, env=env, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and bool(proc.stdout.strip(b"\x00"))


def _authoring_scope(root, what="pack version alignment"):
    """True when root is the pack authoring tree (it carries the authoring marker, gen_hooks.authoring_tree),
    False for any other tree (an adopter's). A marker that is absent on disk but tracked in the tree's git index
    (authoring_marker_tracked) is the authoring repository with its marker deleted, never an adopter tree:
    ValueError (exit 2) naming the restore, with what naming the rule that cannot be evaluated. The residual
    resolve_pack_version discloses (no usable git, or the marker also untracked) applies here too."""
    # Lazy by design: gen_hooks imports this module at load, so the marker reader is imported at call time.
    import gen_hooks  # noqa: PLC0415
    if gen_hooks.authoring_tree(root):
        return True
    if authoring_marker_tracked(root, gen_hooks.AUTHORING_MARKER_REL):
        raise ValueError("{1} cannot be evaluated: the authoring marker {0} is tracked in "
                         "this tree's git index but absent on disk, so this is the authoring repository with "
                         "its marker deleted, never an adopter tree; restore it (git checkout -- {0}) and "
                         "rerun; fail-closed".format(gen_hooks.AUTHORING_MARKER_REL, what))
    return False


def resolve_pack_version(root, root_fd=None):
    """(pack_version, source) for the tree at root when the component/pack alignment rule (pack_alignment_problem)
    applies to it, else None. The rule is a release-time rule of the pack authoring repository: it applies only
    in the tree that carries the authoring marker (gen_hooks.authoring_tree, the marker gen_hooks and
    gensrc_guard already read), where the root VERSION is the pack version; there VERSION is read through the
    descriptor-anchored reader (_read_output: no symlink, hard link or non-regular entry, bounded) and an absent
    VERSION cannot be evaluated (exit 2). In any other tree (an adopter's) the rule is not re-checked, because a
    release ships only after the authoring check passed: None, and the adopter's root VERSION (its own project
    version) and its installed .aiqt/manifest.toml are never read for it, so an adopter tree is judged as before
    the rule existed.

    A missing marker must not silently turn the authoring repository into an adopter tree (deleting the marker
    would switch the rule off). So when the marker file is absent, the second sign of the authoring repository is
    consulted: its git index tracks the marker (authoring_marker_tracked). A tracked but absent marker is exit 2
    (ValueError), naming the restore. Disclosed residual: the second sign needs the tree to be a git work tree
    with a usable git; in an export of the authoring tree without its .git (an archive, a copy), or with the
    marker deleted AND untracked in the same change (git rm, which tools/gen_manifest.py check_authoring_only
    still refuses while .claude/settings.json is tracked, and which review sees), a missing marker reads as an
    adopter tree and the rule is not applied. The root VERSION and the generators are no sign: VERSION and
    tools/** are shipped pack content (.aiqt/core/ownership.toml classes them pack-immutable), so an adopter tree
    carries them too.

    Raises ValueError (cannot evaluate, exit 2) or OSError (unreadable, exit 2); the caller fails closed on the
    pack surfaces it builds, never on anything else."""
    if root_fd is None:
        own_fd = _open_root(root)
        try:
            return resolve_pack_version(root, own_fd)
        finally:
            os.close(own_fd)
    if not _authoring_scope(root):
        return None
    raw = _read_output(root_fd, root, root.joinpath(*PACK_VERSION_PARTS), False, single_link=True,
                       is_input=True, max_bytes=PACK_VERSION_MAX_BYTES)
    if raw is None:
        raise ValueError("pack version alignment cannot be evaluated: the pack VERSION file is absent in the "
                         "authoring tree (VERSION is a declared input of the rule; tools/gen_changelog.py "
                         "generates it); fail-closed")
    return parse_pack_version(raw), PACK_VERSION_REL


def pack_alignment_problem(component, component_version, pack_version, first=None, source=PACK_VERSION_REL):
    """None when the alignment rule is satisfied, else the refusal message. The pack version is a declared
    input of the rule, so pack_version None (no pack version source in the tree) means the rule cannot be
    evaluated: it raises ValueError (exit 2, per the check-fails-closed-on-unreadable rule), never a silent pass
    that would let deleting the source turn the rule off. A pack version below first (PACK_ALIGN_FIRST_VERSION
    when None) leaves the component independently versioned. At or above it, the component version must equal
    the pack version exactly. source names where the pack version was read (resolve_pack_version), for the
    message. The rule is a release-time rule: a development pack version (X.Y.Z-dev, main between release cuts)
    is not judged (None, whatever the component version), and the rule re-arms when the cut makes the pack
    version a bare X.Y.Z again. Any other pack version form (another suffix, a counter, build metadata) cannot be
    compared: ValueError."""
    if pack_version is None:
        raise ValueError("{} version alignment cannot be evaluated: the pack VERSION file is absent (VERSION is "
                         "a declared input of the rule; tools/gen_changelog.py generates it); fail-closed".format(
                             component))
    first = PACK_ALIGN_FIRST_VERSION if first is None else first
    first_t = _semver_tuple(first)
    pack_parsed = _pack_tree_version(pack_version)
    if first_t is None or pack_parsed is None:
        raise ValueError("pack alignment: cannot compare pack version {!r} with first version {!r}".format(
            pack_version, first))
    pack_t, pack_is_dev = pack_parsed
    if pack_is_dev:
        return None
    if pack_t < first_t or component_version == pack_version:
        return None
    return ("{} version {!r} differs from the pack version {!r} ({}); from pack {} on the {} version "
            "equals the pack version, so set it to {}".format(
                component, component_version, pack_version, source, first, component, pack_version))


CORPUS_PARTS = (".aiqt", "core", "rules")
# The single canonical operator-identity source (the same file the hooks generator and the portability
# gate read from). The public attribution line is built from the [plugin] author-name here plus
# the pack's public source URL, so the maintainer's name is never a literal in any scanned source file;
# it enters the two download artefacts only, where the portability gate carries its narrow exemption.
IDENTITY_MANIFEST_PARTS = (".aiqt", "core", "hooks", "manifest.toml")
ATTRIBUTION_SOURCE_URL = "https://github.com/jposluns/guardrails"
# The hand-authored evidence page source names the skill version served from the install page in one
# sentence; --check ties that sentence to the declared skill version (via the build-time assertion, the
# ZIP_VERSIONED_PARTS literal equals the skill meta version whenever a build succeeds), so a skill bump
# that forgets the evidence page is caught as drift. The page itself stays hand-authored (gen_site renders
# it to site/evidence.html); this gate verifies, it never writes there.
EVIDENCE_PARTS = ("docs", "evidence.md")
# Canonical form, judged on the RAW page text (comments and markup included), so the gate never models how a
# styled form renders. Scope: the check catches a FORGOTTEN bump, a stale or missing
# plain sentence; it is not a defence against a deliberately misleading page. What the counter checks: the
# phrase 'served from the' with plain whitespace between its words (any case, any whitespace run, so a wrapped
# line counts) must occur EXACTLY ONCE, and that one occurrence must be the plain canonical sentence 'served
# from the install page is X.Y.Z' (lower-case, single-spaced, not after a '<!--' that no '-->' closes before
# it) with X.Y.Z the declared version, followed only by the end of the text, a space, tab or newline, or a '.'
# that is itself followed by the end of the text, a space, tab, newline or '<'. So a second plain-whitespace
# mention (stale, styled, linked, commented or capitalized) fails; a capitalized, wrapped or commented
# canonical sentence, or one with markup or an entity between the phrase and the version, fails; and so do
# '1.0.6&#45;rc1', '1.0.6.9', '1.0.6-rc1', '**1.0.6**', '1.0.6<span>-rc1</span>', '1.0.6<!---->-rc1' and any
# other character (a non-ASCII space too) straight after the version. Out of scope, not reliably detected:
# deliberate markup or entities around or inside the phrase or the version (some forms pass, for example
# '1.0.6.<!---->9', 'served <b>from</b> the', 'served&nbsp;from the' or 'served *from* the' (not counted as
# a mention), and a styled whole sentence ('<b>The chat skill now served from the install page is 1.0.6.</b>');
# some are refused, for example '**1.0.6**', listed above). The one canonical sentence passes wherever it sits
# in the raw text
# (inside a title attribute or a script block too). Known false refusal: the comment test is textual, so a
# '<!--' earlier on the page inside an attribute value (title="<!--") counts as an open comment and refuses
# the plain sentence; reword that value.
_EVIDENCE_MENTION = re.compile(r"served\s+from\s+the", re.I)
_EVIDENCE_CANON = "served from the install page is "
_EVIDENCE_VERSION_END = re.compile(r"(?:\Z|[ \t\n]|\.(?:\Z|[ \t\n]|<))")

# Declares this generator's outputs for the gensrc registry (tools/gen_gensrc.py); additive metadata
# only, it does not affect what this generator produces.
# Renderer identity for the manifest-covered declaration (tools/gen_renderers.py; VER-CORE 6.5).
RENDERER_DECL = {"renderer-id": "skill", "semantics-revision": 2}
# GENSRC_OUTPUTS is STATICALLY parsed by gen_gensrc.py and must be a LITERAL (a tuple of dict literals),
# so each source list is inlined rather than shared through a name. The hooks manifest is a content-bearing
# source: the public attribution line is rendered from its [plugin] author-name, so a change to that
# name changes these outputs and must re-trigger regeneration. LICENSE is likewise a content-bearing source
# of the two download zips: render_zip packs it as a member, so a LICENSE edit changes those archives. The pack
# version source (resolve_pack_version) is NOT declared: the alignment check reads it and it changes no output
# byte, so it is not a content-bearing source (gen_hooks' GENSRC_OUTPUTS leaves it out for the same reason).
GENSRC_OUTPUTS = (
    {"target": "site/downloads/aiqt/", "kind": "tree",
     "sources": (".aiqt/core/skill/skill-source.md", ".aiqt/core/rules/",
                 ".aiqt/core/hooks/manifest.toml"),
     "regenerate": "python3 tools/gen_skill.py"},
    {"target": "site/downloads/aiqt-instructions.md", "kind": "file",
     "sources": (".aiqt/core/skill/skill-source.md", ".aiqt/core/rules/",
                 ".aiqt/core/hooks/manifest.toml"),
     "regenerate": "python3 tools/gen_skill.py"},
    {"target": "site/downloads/aiqt-skill.zip", "kind": "file",
     "sources": (".aiqt/core/skill/skill-source.md", ".aiqt/core/rules/",
                 ".aiqt/core/hooks/manifest.toml", "LICENSE"),
     "regenerate": "python3 tools/gen_skill.py"},
    {"target": "site/downloads/aiqt-skill-1.0.6.zip", "kind": "file",
     "sources": (".aiqt/core/skill/skill-source.md", ".aiqt/core/rules/",
                 ".aiqt/core/hooks/manifest.toml", "LICENSE"),
     "regenerate": "python3 tools/gen_skill.py"},
    {"target": "plugin/aiqt/skills/", "kind": "tree",
     "sources": (".aiqt/core/skill/skill-source.md", ".aiqt/core/rules/",
                 ".aiqt/core/hooks/manifest.toml"),
     "regenerate": "python3 tools/gen_skill.py"},
)

# The public download is packed deterministically so its bytes never depend on the wall clock, the host
# OS, or the zlib version: a fixed ZIP-epoch timestamp, members in sorted order, a fixed unix mode, and
# STORED (uncompressed) entries. STORED also keeps the member text in the clear, so the leak gates read
# the real SKILL.md rather than an opaque compressed blob, and --check can byte-compare the archive.
ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)
ZIP_MEMBER = "SKILL.md"
LICENSE_MEMBER = "LICENSE"        # the canonical Apache License 2.0, packed alongside SKILL.md so a
                                  # recipient of the download alone also gets the licence terms (the
                                  # licence's redistribution terms). Read from the pack root at build time (fail-closed).
LICENSE_PARTS = ("LICENSE",)      # LICENSE lives at the pack root, beside README/NOTICE
# The nested skill zip's single top folder (render_zip_nested): the skill's slug, the name skill-source.md
# declares (name: aiqt), with no -skill variant. No declared output carries a nested zip yet.
SKILL_ZIP_TOP = "aiqt"

_SECTION = re.compile(r"^=== (\S+) ===$")
_ENTRY = re.compile(r"^\[([a-z0-9]{6,})\]$")
_META = re.compile(r"^([a-z0-9-]+):\s*(.*)$")

REQUIRED_SECTIONS = ("meta", "description", "instructions-preamble", "body-aiqt", "body-rules",
                     "conduct-intro", "conduct-unconditional", "conduct-conditional",
                     "security-intro", "security-unconditional", "security-conditional",
                     "security-capability-note")
REQUIRED_META = ("name", "version", "license", "date", "apex-id")
# The always-on core carrier of the aiqt plugin (tools/gen_hooks.py core_carrier_files writes it to
# plugin/aiqt/hooks/core/aiqt-core.md). Its one source is this optional section of skill-source.md: the
# corpus-ids, one per line, whose skill paragraphs it carries. Every paragraph is taken from the same resolve()
# data as SKILL.md and appears there verbatim (core_problems), in SKILL.md's order. The section is optional
# here, so a skill source without it renders the skill as before; tools/gen_hooks.py requires it (core_text)
# wherever it renders the carrier. The text as injected (this render plus the script's end line, CORE_END_CHARS
# long) is at most CORE_MAX_CHARS characters, inside the platform's 10,000-character cap on one hook output; a
# longer render is a ValueError (exit 2), never split. The size leg renders with CORE_VERSION_PROBE, a version
# longer than any real one, so the check is conservative.
CORE_SECTION = "core-carrier"
CORE_MAX_CHARS = 8000
CORE_END_FORMAT = "AIQT-CORE-END 1/1 sha256:{}"
CORE_END_CHARS = len(CORE_END_FORMAT.format("0" * 64))
CORE_VERSION_PROBE = "999.999.999"
CORE_FOOTER = "End of the AIQT Guardrails core."
CORE_HEADER = ("AIQT Guardrails core, version {version}. A start hook of the AIQT Guardrails plugin aiqt, which "
               "is enabled in this session, added this text. The paragraphs below are a fixed excerpt of the aiqt "
               "skill the plugin ships, not the whole standard. Corpus-ids: {ids}. Where a project rule file with "
               "the same corpus-id exists (as under .claude/rules/), it holds the full text of that rule.")
_CORE_ID = re.compile(r"[a-z0-9]{6,}")


def _split_sections(text):
    """Split the source into named `=== name ===` sections. A line before the first header is an error
    (nothing should sit outside a section), caught as a ValueError so a malformed source is exit 2."""
    sections = {}
    current = None
    buf = []
    for line in text.splitlines():
        m = _SECTION.match(line)
        if m:
            if current is not None:
                sections[current] = "\n".join(buf).strip("\n")
            current = m.group(1)
            if current in sections:
                raise ValueError("duplicate section '{}' in skill source".format(current))
            buf = []
        else:
            if current is None:
                if line.strip():
                    raise ValueError("content before the first '=== section ===' in skill source")
                continue
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip("\n")
    return sections


def _parse_meta(block):
    meta = {}
    for line in block.splitlines():
        if not line.strip():
            continue
        m = _META.match(line)
        if not m:
            raise ValueError("bad meta line {!r} in skill source".format(line))
        key, val = m.group(1), m.group(2).strip()
        if key in meta:
            raise ValueError("duplicate meta key '{}' in skill source".format(key))
        meta[key] = val
    return meta


def _parse_entries(block, label):
    """Parse a security block into an ordered list of (corpus-id, distilled-text) pairs. Any text before
    the first [corpus-id] marker is a malformed source (exit 2)."""
    entries = []
    cid = None
    buf = []
    for line in block.splitlines():
        m = _ENTRY.match(line)
        if m:
            if cid is not None:
                entries.append((cid, "\n".join(buf).strip("\n")))
            cid = m.group(1)
            buf = []
        else:
            if cid is None:
                if line.strip():
                    raise ValueError("text before the first [corpus-id] in {} block".format(label))
                continue
            buf.append(line)
    if cid is not None:
        entries.append((cid, "\n".join(buf).strip("\n")))
    if not entries:
        raise ValueError("no rule entries in {} block".format(label))
    for c, txt in entries:
        if not txt:
            raise ValueError("empty distilled text for '{}' in {} block".format(c, label))
    return entries


def parse_source(path):
    """Read and structure skill-source.md by path, for a caller that imports it; this
    generator's build_outputs reads the source through the descriptor-anchored reader and calls
    parse_source_text. Raises ValueError on any malformed shape and lets an OSError (an unreadable or absent
    required source) propagate: both become a fail-closed exit 2 in the caller."""
    return parse_source_text(path.read_text(encoding="utf-8"))


def parse_source_text(text):
    """Structure the skill-source.md text (see parse_source); a malformed shape raises ValueError."""
    sections = _split_sections(text)
    missing = [s for s in REQUIRED_SECTIONS if s not in sections]
    if missing:
        raise ValueError("skill source missing section(s): {}".format(", ".join(missing)))
    meta = _parse_meta(sections["meta"])
    missing_meta = [k for k in REQUIRED_META if k not in meta]
    if missing_meta:
        raise ValueError("skill source meta missing key(s): {}".format(", ".join(missing_meta)))
    return {
        "meta": meta,
        "description": sections["description"],
        "preamble": sections["instructions-preamble"],
        "body_aiqt": sections["body-aiqt"],
        "body_rules": sections["body-rules"],
        "security_intro": sections["security-intro"],
        "capability_note": sections["security-capability-note"],
        "conduct_intro": sections["conduct-intro"],
        "conduct_unconditional": _parse_entries(sections["conduct-unconditional"], "conduct-unconditional"),
        "conduct_conditional": _parse_entries(sections["conduct-conditional"], "conduct-conditional"),
        "unconditional": _parse_entries(sections["security-unconditional"], "security-unconditional"),
        "conditional": _parse_entries(sections["security-conditional"], "security-conditional"),
        "core_ids": _parse_core_ids(sections[CORE_SECTION]) if CORE_SECTION in sections else None,
    }


def _parse_core_ids(block):
    """The corpus-ids of the core-carrier section, one per non-blank line, in source order. A line that is not
    one id, a duplicate and an empty section are each a ValueError (exit 2)."""
    ids = []
    for line in block.splitlines():
        if not line.strip():
            continue
        if not _CORE_ID.fullmatch(line):
            raise ValueError("bad {} line {!r} in skill source".format(CORE_SECTION, line))
        if line in ids:
            raise ValueError("{} names '{}' more than once".format(CORE_SECTION, line))
        ids.append(line)
    if not ids:
        raise ValueError("the {} section names no corpus-id".format(CORE_SECTION))
    return ids


def _rule_body(path):
    """The body of the rule's full render (gen_rules.full_body, the text gen_rules writes to the .claude/rules/
    read tree, so a source using the `## Detail` split reads as its core render, which ends in the blank
    line or lines directly above the split, and its detail layer) with its YAML
    frontmatter stripped (same extraction as gen_agents.body_of, without the H1 demotion). Used only for the
    deterministic source-corpus hash and the apex ordering check, never rendered into the body. Read by plain
    path, with no link or type check (a FIFO here blocks, as it already does in load_corpus): the disclosed
    corpus gap in the module threat model."""
    text = full_body(read_rule_source(path), path.name)
    end = text.find("\n---\n", 4)
    return text[end + 5:].strip()


def resolve(source, corpus):
    """Tie the source to the live corpus: resolve every cited corpus-id, fail closed on an unknown or
    duplicated one (the anti-fabrication gate), verify the apex still carries the canonical ordering, and
    compute the deterministic source-corpus hash over the included rules. Returns a render-ready dict.

    Raises ValueError on any unresolved/duplicate id or a drifted apex, so the caller exits 2."""
    by_id = {}
    for src, fm, _rel in corpus:
        by_id[str(fm["corpus-id"])] = (fm, _rule_body(src))

    apex_id = source["meta"]["apex-id"]
    if apex_id not in by_id:
        raise ValueError("skill source cites unknown corpus-id '{}' (apex)".format(apex_id))
    if CANON_ORDERING not in by_id[apex_id][1]:
        raise ValueError("apex rule '{}' no longer carries the canonical AIQT ordering".format(apex_id))

    included = [apex_id]

    def resolve_group(entries, group, facet_order):
        out = []
        for cid, text in entries:
            if cid not in by_id:
                raise ValueError("skill source cites unknown corpus-id '{}'".format(cid))
            if cid in included:
                raise ValueError("skill source cites corpus-id '{}' more than once".format(cid))
            included.append(cid)
            fm = by_id[cid][0]
            out.append((cid, text, fm.get("facet", ""), str(fm.get("slug", ""))))
        # A rule's facet must belong to this block's facet set: a security rule may not sit in the
        # conduct block, nor a conduct rule in the security block (silent misplacement guard).
        for _cid, _text, _facet, _slug in out:
            if _facet not in facet_order:
                raise ValueError("skill source places '{}' (facet {}) in the {} block, which does not "
                                 "accept that facet".format(_cid, _facet or "none", group))
        # Deterministic facet order (per the passed facet_order), then slug, matching gen_agents.
        out.sort(key=lambda e: (facet_order[e[2]], e[3]))
        return [(cid, text) for cid, text, _f, _s in out]

    conduct_uncond = resolve_group(source["conduct_unconditional"], "conduct-unconditional", AIQT_FACET_ORDER)
    conduct_cond = resolve_group(source["conduct_conditional"], "conduct-conditional", AIQT_FACET_ORDER)
    uncond = resolve_group(source["unconditional"], "unconditional", CIA_FACET_ORDER)
    cond = resolve_group(source["conditional"], "conditional", CIA_FACET_ORDER)
    conduct_uncond_texts = [t for _c, t in conduct_uncond]
    conduct_cond_texts = [t for _c, t in conduct_cond]
    uncond_texts = [t for _c, t in uncond]
    cond_texts = [t for _c, t in cond]

    digest = hashlib.sha256()
    for cid in sorted(included):
        digest.update("{}\n{}\n".format(cid, by_id[cid][1]).encode("utf-8"))

    return {
        "meta": source["meta"],
        "description": source["description"],
        "preamble": source["preamble"],
        "body_aiqt": source["body_aiqt"],
        "body_rules": source["body_rules"],
        "security_intro": source["security_intro"],
        "capability_note": source["capability_note"],
        "conduct_intro": source["conduct_intro"],
        "conduct_uncond_texts": conduct_uncond_texts,
        "conduct_cond_texts": conduct_cond_texts,
        "uncond_texts": uncond_texts,
        "cond_texts": cond_texts,
        "included_ids": sorted(included),
        "corpus_hash": "sha256:" + digest.hexdigest(),
        # The (corpus-id, paragraph) pairs in SKILL.md order, and the core-carrier selection (None when the
        # source has no such section): render_core's inputs.
        "rendered_entries": conduct_uncond + conduct_cond + uncond + cond,
        "core_ids": source.get("core_ids"),
    }


def _frontmatter(data):
    # Only `name` and `description` (matching the cleanlanguage skill). The version and licence are NOT
    # frontmatter keys: they are carried in the visible `# AIQT™` header block below. A sanitizing skill
    # viewer that surfaces the tail of the frontmatter would otherwise render the `license`/`version`
    # keys as stray text between the description and that header block, so they are kept out of the
    # frontmatter entirely (the meta version/licence still drive the header line and the zip name).
    desc = "\n".join("  " + line for line in data["description"].splitlines())
    return ("---\n"
            "name: {name}\n"
            "description: >-\n{desc}\n"
            "---").format(name=data["meta"]["name"], desc=desc)


def _conduct_block(data):
    blocks = ["# Conduct", data["conduct_intro"]]
    blocks += data["conduct_uncond_texts"]
    blocks.append("## If your platform exposes tools, browsing, retrieval, or persistent memory")
    blocks += data["conduct_cond_texts"]
    return "\n\n".join(blocks)


def _security_block(data):
    blocks = ["# Security", data["security_intro"]]
    blocks += data["uncond_texts"]
    blocks.append("## If your platform exposes tools, browsing, retrieval, or persistent memory")
    blocks += data["cond_texts"]
    blocks.append(data["capability_note"])
    return "\n\n".join(blocks)


def _header_block(data):
    """The visible metadata block (cleanlanguage-style) placed directly under the SKILL.md `# AIQT™` H1:
    five fields, each on its own rendered line. The first four lines end in a two-space CommonMark hard
    break (markdownlint MD009 br_spaces=2), exactly as the cleanlanguage skill does, so the block renders
    as five lines even in sanitizing markdown viewers that honour neither a trailing-backslash break nor
    an inline <br>. The shipped-surface byte-canon gate forbids trailing whitespace in general; a single,
    disclosed, path-scoped hard-break allowance (byte-canon.toml [[hardbreak]] for this SKILL.md) permits
    EXACTLY two trailing spaces on a non-blank line and nothing else, so the gate is honoured, not weakened.
    The portability author-header exemption (check_portability.author_header_line) matches this Author line
    by its STRIPPED content, so its two trailing spaces are transparent to that match. Website is the
    [plugin] homepage value verbatim from the identity manifest (e.g. https://aiqt.ai)."""
    return ("Version: {version}  \n"
            "Author: {name}  \n"
            "Website: {homepage}  \n"
            "GitHub: {github}  \n"
            "Licence: Apache License 2.0 (https://www.apache.org/licenses/LICENSE-2.0)").format(
                version=data["meta"]["version"], name=data["identity_name"],
                homepage=data["identity_homepage"], github=ATTRIBUTION_SOURCE_URL)


def render_skill(data):
    blocks = [
        _frontmatter(data),
        "# AIQT™\n\n" + _header_block(data) + "\n\n" + data["body_aiqt"],
        "# Rules\n\n" + data["body_rules"],
        _conduct_block(data),
        _security_block(data),
        # Public attribution footer: attributes both the project and the maintainer under the
        # pack's Apache License 2.0. The portability gate carries a narrow, reviewed exemption for exactly this line.
        "---\n\n" + data["attribution"],
    ]
    return "\n\n".join(blocks) + "\n"


def render_core(data, version):
    """The core carrier text (the file plugin/aiqt/hooks/core/aiqt-core.md): CORE_HEADER with the version and the
    corpus-ids, the skill's body-aiqt and body-rules, then the paragraph of each core-carrier id in SKILL.md's
    order, then CORE_FOOTER, paragraphs joined by one blank line, ending in one newline. The hook script adds the
    end line. A source without the core-carrier section, an id with no skill paragraph, and a text that with its
    end line is over CORE_MAX_CHARS characters are each a ValueError (exit 2)."""
    wanted = data.get("core_ids")
    if not wanted:
        raise ValueError("the skill source has no {} section, which the core carrier needs".format(CORE_SECTION))
    known = [cid for cid, _t in data["rendered_entries"]]
    for cid in wanted:
        if cid not in known:
            raise ValueError("{} names '{}', which has no paragraph in the skill".format(CORE_SECTION, cid))
    chosen = [(cid, text) for cid, text in data["rendered_entries"] if cid in set(wanted)]
    ids = ", ".join([data["meta"]["apex-id"]] + [cid for cid, _t in chosen])
    paras = [data["body_aiqt"], data["body_rules"]] + [text for _c, text in chosen]
    text = (CORE_HEADER.format(version=version, ids=ids) + "\n\n" + "\n\n".join(paras)
            + "\n\n" + CORE_FOOTER + "\n")
    if len(text) + CORE_END_CHARS > CORE_MAX_CHARS:
        raise ValueError("the core carrier is {} characters with its end line, over {}".format(
            len(text) + CORE_END_CHARS, CORE_MAX_CHARS))
    return text


def core_problems(data, skill_md):
    """Each paragraph of render_core(data, CORE_VERSION_PROBE), the header (first) and the footer (last) left out
    by position, that is not a verbatim substring of skill_md, the rendered SKILL.md (empty when all are)."""
    pieces = render_core(data, CORE_VERSION_PROBE).rstrip("\n").split("\n\n")
    return [p for p in pieces[1:-1] if p not in skill_md]


def core_text(root, version):
    """The core carrier text for the tree at root, rendered with version (tools/gen_hooks.py passes the [plugin]
    version): the corpus and skill source read as build_outputs reads them, the same resolve() data as SKILL.md,
    and the verbatim leg (core_problems) against SKILL.md rendered from that data. Raises ValueError or OSError,
    which the caller maps to exit 2."""
    root_fd = _open_root(root)
    try:
        corpus = load_corpus(root.joinpath(*CORPUS_PARTS))
        data = resolve(parse_source_text(_read_input(root_fd, root, SKILL_SRC_PARTS)), corpus)
        name, homepage = plugin_identity(root, root_fd)
    finally:
        os.close(root_fd)
    data["identity_name"] = name
    data["identity_homepage"] = homepage
    data["attribution"] = attribution_string(name)
    missing = core_problems(data, render_skill(data))
    if missing:
        raise ValueError("core carrier paragraph not in SKILL.md: {!r}".format(missing[0][:80]))
    return render_core(data, version)


# The version-numbered skill zip's name prefix, one spelling for every skill version: aiqt-skill-<version>.zip,
# the name the published zips carry, RELEASING.md step 2 requires and build_plugin_release.skill_archive_name
# spells (its --check fails when the three disagree). The name does not change at PACK_ALIGN_FIRST_VERSION.
_SKILL_ZIP_PREFIX = "aiqt-skill-"


def versioned_zip_basename(version):
    """The version-numbered download filename for a skill version: 'aiqt-skill-<version>.zip' for every
    version (e.g. 'aiqt-skill-1.0.6.zip' and 'aiqt-skill-1.1.1.zip'), the one spelling with no change of name
    at PACK_ALIGN_FIRST_VERSION. This is the shared SHAPE helper: it spells the filename PATTERN in one place, so the
    build-time match assertion and any other caller derive the name the same way. It is NOT the
    single source of the concrete versioned name: that name is spelled as a literal in several spots (the
    four in RELEASING.md's bump checklist: the skill-source.md meta version, the ZIP_VERSIONED_PARTS literal
    and its GENSRC_OUTPUTS target, check_portability.BINARY_ALLOW, and ownership.toml [checkout].binary).
    Those literals are kept consistent by the fail-closed version-match assertion in build_outputs plus the
    bump checklist, not by true single-sourcing."""
    return "{}{}.zip".format(_SKILL_ZIP_PREFIX, version)


def flat_zip_basename(version):
    """The flat skill zip's download filename for a skill version: 'aiqt-skill-flat-<version>.zip' (e.g.
    'aiqt-skill-flat-1.0.7.zip'). A shape helper like versioned_zip_basename. No output of this generator
    carries the name: none is declared, so latest_only_problems names one found under site/downloads as a
    stale versioned zip (is_versioned_zip reads it as one)."""
    return "{}flat-{}.zip".format(_SKILL_ZIP_PREFIX, version)


# A versioned skill zip is exactly 'aiqt-skill-<MAJOR>.<MINOR>.<PATCH>.zip', the flat
# 'aiqt-skill-flat-<MAJOR>.<MINOR>.<PATCH>.zip' or the earlier 'aiqt-<MAJOR>.<MINOR>.<PATCH>.zip' (strict,
# case-sensitive), so a stale zip of any of these names is named as one. _VERSIONED_SHA is exactly such a name
# followed by '.sha256' (a per-zip checksum file), so a stale one is named the same way.
_VERSIONED_ZIP_NAME = r"aiqt-(?:skill-(?:flat-)?)?[0-9]+\.[0-9]+\.[0-9]+\.zip"
_VERSIONED_ZIP = re.compile(r"^" + _VERSIONED_ZIP_NAME + r"$")
_VERSIONED_SHA = re.compile(r"^" + _VERSIONED_ZIP_NAME + r"\.sha256$")


def _sibling_downloads_outputs():
    """Basenames of the top-level site/downloads entries owned by the OTHER tools, read from each owner's
    own declared output table, never from a name pattern: gen_mappings.GENSRC_OUTPUTS (mappings.csv,
    mappings.json) and check_sized_instructions.SIZED (the two hand-authored sized condensations).
    Imported lazily so the module import graph stays acyclic at load time (check_sized_instructions itself
    imports gen_skill for its parsers; by the time a scan runs, this module is fully loaded)."""
    import gen_mappings           # noqa: PLC0415  lazy by design, see docstring
    import check_sized_instructions  # noqa: PLC0415  lazy by design, see docstring
    prefix = "site/downloads/"
    names = []
    for out in gen_mappings.GENSRC_OUTPUTS:
        target = out["target"]
        if target.startswith(prefix) and "/" not in target[len(prefix):]:
            names.append(target[len(prefix):])
    for rel, _cap in check_sized_instructions.SIZED:
        if rel.startswith(prefix) and "/" not in rel[len(prefix):]:
            names.append(rel[len(prefix):])
    return names


def _release_builder_downloads(root_fd, root):
    """(basenames, None) of the top-level site/downloads entries the plugin release builder writes for the
    releases changelog.toml records (build_plugin_release.release_downloads: the plugin archives of the newest
    packaging release and of every release that records them, and SHA256SUMS once a release records them), or
    (empty set, reason) when that rule cannot be evaluated here: the builder module is absent (a tree that does
    not carry it), or changelog.toml or the repository marketplace is absent, unreadable or malformed. Both
    inputs, at the paths the builder names (CHANGELOG_PARTS, REPO_MARKETPLACE_PARTS), are read through the
    descriptor-anchored _read_output like every other input (a symlink, hard link or special file at either is
    refused, OSError, exit 2; one over 4 MiB is ValueError, exit 2). Called only for an entry no other rule
    admits, so a tree without such an entry never reads these inputs; on an unevaluable rule the entry stays
    refused and the reason is named with it. Imported lazily, like _sibling_downloads_outputs."""
    try:
        import build_plugin_release  # noqa: PLC0415  lazy by design, see docstring
    except ImportError as exc:
        return set(), "the plugin release builder cannot be imported ({})".format(exc)
    raw = {}
    for what, parts in (("release record", build_plugin_release.CHANGELOG_PARTS),
                        ("repository marketplace", build_plugin_release.REPO_MARKETPLACE_PARTS)):
        data = _read_output(root_fd, root, root.joinpath(*parts), True, single_link=True, is_input=True,
                            max_bytes=4 * 1024 * 1024)
        if data is None:
            return set(), "the {} {} is absent".format(what, "/".join(parts))
        raw[what] = data
    try:
        # A ValueError covers invalid UTF-8 and a TOMLDecodeError; tomllib raises RecursionError on deep nesting
        # and MemoryError on a many-part key, so each is named here too, never passed on as a traceback.
        record = tomllib.loads(raw["release record"].decode("utf-8"))
    except (ValueError, RecursionError, MemoryError) as exc:
        return set(), "the release record cannot be parsed ({}: {})".format(type(exc).__name__, exc)
    try:
        names = build_plugin_release.release_downloads(
            build_plugin_release.parse_releases(record),
            build_plugin_release.parse_repo_marketplace(raw["repository marketplace"]))
    except build_plugin_release.BuildError as exc:
        return set(), "the release builder's outputs cannot be read ({})".format(exc)
    return set(names), None


def is_versioned_zip(filename):
    """True for a version-numbered skill zip basename, strictly 'aiqt-skill-<MAJOR>.<MINOR>.<PATCH>.zip', the flat
    'aiqt-skill-flat-<MAJOR>.<MINOR>.<PATCH>.zip' or the earlier 'aiqt-<MAJOR>.<MINOR>.<PATCH>.zip'. A plugin
    archive (aiqt-plugin-<V>.zip) has no version right after 'aiqt-', 'aiqt-skill-' or 'aiqt-skill-flat-', so it
    does not match. The stable alias aiqt-skill.zip and aiqt-skill-latest.zip have no version segment, so they
    do not match. A backup, a 'v' prefix, a case variant or a suffix (aiqt-skill-backup.zip, AIQT-skill-1.0.5.zip,
    aiqt-skill-1.0.5.ZIP, aiqt-skill-1.0.5.zip.sha256) does not match either; latest_only_problems refuses those
    as entries it does not admit (a checksum file name is is_versioned_sha's)."""
    return _VERSIONED_ZIP.fullmatch(filename) is not None


def is_versioned_sha(filename):
    """True for a version-numbered skill zip's checksum file basename: exactly a name is_versioned_zip accepts
    followed by '.sha256' (e.g. 'aiqt-skill-1.0.5.zip.sha256', 'aiqt-skill-flat-1.0.5.zip.sha256'). The same
    strictness applies: aiqt-skill.zip.sha256, a case variant or a further suffix does not match."""
    return _VERSIONED_SHA.fullmatch(filename) is not None


def _is_regular(path):
    """lstat path (never following a link): None when absent, True for a regular file, False for a symlink,
    a directory or a special file. Other OSErrors propagate so an unreadable entry fails closed."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    return stat.S_ISREG(st.st_mode)


def versioned_zips(root):
    """The sorted version-numbered skill zip basenames directly under root's site/downloads that are REGULAR
    files by lstat (top level only; the reserved aiqt/ subtree is not a download location). An absent dir has
    none; an unreadable one, or a symlink at site or downloads that is dangling or whose target is not a
    directory or resolves outside root, raises OSError, which run_gen surfaces as exit 2 (a symlink to a
    directory inside root is read)."""
    downloads_dir = root.joinpath(*ZIP_PARTS[:-1])
    if not dir_present(downloads_dir, root=root):
        return []
    return sorted(fn for fn in os.listdir(downloads_dir)
                  if is_versioned_zip(fn) and _is_regular(os.path.join(downloads_dir, fn)))


def _remove_hint(rel_posix):
    """The removal instruction for a refused entry. git rm works only on a tracked path; an untracked entry
    (an interrupted run's leftover temporary file, a .DS_Store) needs a plain rm, so both are named."""
    return "remove it with git rm {0} if tracked, or rm {0} if untracked".format(rel_posix)


def _pin_sort_key(name):
    """The order a pin map's keys are judged and reported in: str keys first in their own order, then any other
    key by its repr, so keys of mixed types sort without a TypeError and a malformed map is reported (exit 2)."""
    return (0, name, "") if isinstance(name, str) else (1, "", repr(name))


def _pin_map_problems(map_name, pins):
    """The malformed entries of a pin map (RETAINED_DOWNLOADS or PUBLISHED_CURRENT), as messages: a key that is
    not a versioned skill zip name in the aiqt-skill- spelling or that name plus '.sha256' (_PIN_KEY; the earlier
    bare aiqt-<version>.zip spelling is not admitted), or a value that is not 64 lowercase hex characters."""
    problems = []
    for name in sorted(pins, key=_pin_sort_key):
        if not isinstance(name, str) or _PIN_KEY.fullmatch(name) is None:
            problems.append("{} key {!r} is not a versioned skill zip name (aiqt-skill-<version>.zip or "
                            "aiqt-skill-flat-<version>.zip) or its .sha256 file".format(map_name, name))
        elif not isinstance(pins[name], str) or _PIN_HEX.fullmatch(pins[name]) is None:
            problems.append("{} pin for {} is not 64 lowercase hex characters".format(map_name, name))
    return problems


def _retained_sha256(dfd, fn, rel):
    """The sha256 hex digest of the retained archive fn, opened relative to the site/downloads descriptor dfd with
    O_NOFOLLOW and O_NONBLOCK and fstat-verified a regular file before it is read, so an entry that became a
    symlink or a non-regular file after the scan's lstat is refused (OSError, exit 2), never read through. Read
    in chunks. Any other failure to open or read it is an OSError (exit 2) naming rel as a retained archive
    pinned in RETAINED_DOWNLOADS (_retained_read_error)."""
    try:
        fd = os.open(fn, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise _refusal(rel, rel, "regular file") from exc
        raise _retained_read_error(rel, exc) from exc
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise _refusal(rel, rel, "regular file")
        digest = hashlib.sha256()
        try:
            while True:
                chunk = os.read(fd, 1 << 20)
                if not chunk:
                    break
                digest.update(chunk)
        except OSError as exc:
            raise _retained_read_error(rel, exc) from exc
    finally:
        os.close(fd)
    return digest.hexdigest()


def _retained_read_error(rel, exc):
    """The OSError (exit 2) for a retained archive at rel that cannot be opened or read: it names rel, says the
    file is pinned in RETAINED_DOWNLOADS so its digest cannot be checked, and carries the system's reason."""
    return OSError(exc.errno, "cannot read the retained archive {} pinned in RETAINED_DOWNLOADS ({}), so its "
                   "digest cannot be checked; make it readable or restore the published file, and "
                   "rerun".format(rel, exc.strerror or exc))


def latest_only_problems(root_fd, current_versioned, require_current, root=None, *, authoring,
                         retained_problems=None):
    """Latest-only plus ALLOW-LIST scan of the top level of site/downloads, opened from
    the run's root descriptor by _open_dir_fd and judged by lstat relative to it, never following a link. The
    only entries permitted are this generator's declared outputs (the instructions file, the alias
    aiqt-skill.zip, and current_versioned), each a regular file, the retained archives (RETAINED_DOWNLOADS), each
    a regular file whose sha256 equals its pin (opened relative to the directory descriptor without following a
    link; another digest is a problem in every tree), the sibling owners' declared top-level
    outputs (_sibling_downloads_outputs, read from their own tables), the files the plugin release builder
    writes for the releases changelog.toml records (_release_builder_downloads, by the builder's own rule;
    read only when an entry no other rule admits is present, and only with root given), each a regular file,
    and the reserved aiqt/ directory, which
    must be a real directory by lstat (anything else at that name raises OSError: fail-closed exit 2 in both
    modes, since every generated read and write runs under it). Every OTHER entry, whatever its name, type or
    case, is a problem, never skipped and never deleted: a stale versioned zip (is_versioned_zip, the flat
    name included), a stale versioned zip checksum file (is_versioned_sha), an undeclared name (a backup,
    a leftover temporary file, a case or separator variant, an unrelated file), or a symlink, directory or
    special file. require_current adds a missing current versioned zip as a problem (--check; a normal run
    writes it). authoring (keyword, required; the caller's _authoring_scope) adds each absent retained archive as
    a problem; outside the authoring tree an absent one is not judged. A RETAINED_DOWNLOADS key that is also one of
    this generator's current outputs here, or a malformed entry (_pin_map_problems), raises ValueError (exit 2 in
    both modes) in every tree. Returns a list of messages, empty when clean; an unreadable dir raises OSError
    (exit 2). retained_problems (keyword, optional), when a list, also receives each message about a retained
    archive's bytes or absence (the ones whose repair is a restore, never a removal)."""
    retained = dict(RETAINED_DOWNLOADS)
    overlap = sorted(set(retained) & {INSTRUCTIONS_PARTS[-1], ZIP_PARTS[-1], current_versioned})
    if overlap:
        raise ValueError("RETAINED_DOWNLOADS names {} as a retained archive, but it is a current output of this "
                         "generator; a name is either current or retained, never both".format(", ".join(overlap)))
    malformed = _pin_map_problems("RETAINED_DOWNLOADS", retained)
    if malformed:
        raise ValueError("; ".join(malformed))
    problems = []
    dl_rel = "/".join(ZIP_PARTS[:-1])
    dfd = _open_dir_fd(root_fd, ZIP_PARTS[:-1], dl_rel)
    current_present = False
    retained_seen = set()
    if dfd is not None:
        try:
            alias = ZIP_PARTS[-1]
            reserved_name = RESERVED_PARTS[-1]
            allowed = {INSTRUCTIONS_PARTS[-1], alias, current_versioned}
            allowed.update(_sibling_downloads_outputs())
            release_names, release_note = None, None
            for fn in sorted(os.listdir(dfd)):
                rel = "{}/{}".format(dl_rel, fn)
                try:
                    st = os.lstat(fn, dir_fd=dfd)
                except FileNotFoundError:  # vanished between listdir and lstat: nothing there to judge
                    continue
                if fn in retained:
                    retained_seen.add(fn)
                if fn == reserved_name:
                    if not stat.S_ISDIR(st.st_mode):
                        raise OSError("refusing {}: it is a symlink or not a directory, so the generated tree "
                                      "under it is not written or read through ({}, and rerun)".format(
                                          rel, _remove_hint(rel)))
                    continue
                if not stat.S_ISREG(st.st_mode):
                    problems.append("{} is a symlink, directory or special file, not a regular file (refused; "
                                    "{})".format(fn, _remove_hint(rel)))
                elif fn in retained:
                    got = _retained_sha256(dfd, fn, rel)
                    if got != retained[fn]:
                        problems.append("retained archive {} is not the pinned sha256 (RETAINED_DOWNLOADS pins {}, "
                                        "found {}): a published archive keeps its bytes; restore the published "
                                        "file".format(fn, retained[fn], got))
                        if retained_problems is not None:
                            retained_problems.append(problems[-1])
                elif fn in allowed:
                    current_present = current_present or fn == current_versioned
                    continue
                elif is_versioned_zip(fn):
                    problems.append("{} is a stale versioned zip; only {} is served ({})".format(
                        fn, current_versioned, _remove_hint(rel)))
                elif is_versioned_sha(fn):
                    problems.append("{} is a stale versioned zip checksum file; it is not a declared output (the "
                                    "current versioned zip is {}) ({})".format(fn, current_versioned,
                                                                              _remove_hint(rel)))
                else:
                    if release_names is None:
                        if root is None:
                            release_names, release_note = set(), "the release builder's outputs were not read"
                        else:
                            release_names, release_note = _release_builder_downloads(root_fd, root)
                    if fn in release_names:
                        continue
                    release_text = ", ".join(sorted(release_names)) or "none: {}".format(
                        release_note or "no release at or above {} is recorded".format(PACK_ALIGN_FIRST_VERSION))
                    problems.append("{} is not an allowed entry; only the declared outputs ({}), the plugin release "
                                    "builder's outputs for the releases changelog.toml records ({}) and the "
                                    "generated {}/ directory may sit here ({})".format(
                                        fn, ", ".join(sorted(allowed)), release_text, reserved_name,
                                        _remove_hint(rel)))
                if fn == current_versioned:
                    current_present = True  # present but refused above: named there, not as missing
        finally:
            os.close(dfd)
    if authoring:
        for fn in sorted(set(retained) - retained_seen):
            problems.append("retained archive {} is missing (RETAINED_DOWNLOADS pins it at {}): the authoring tree "
                            "keeps every retained archive; restore the published file".format(fn, retained[fn]))
            if retained_problems is not None:
                retained_problems.append(problems[-1])
    if require_current and not current_present:
        problems.append("the current versioned zip {} is missing (found 0; run tools/gen_skill.py)".format(
            current_versioned))
    return problems


def _refusal(rel_posix, comp_posix, kind):
    """The shared fail-closed refusal for a component that is a symlink or not the expected kind."""
    return OSError("refusing {}: {} is a symlink or not a {}, so it is not written or read through "
                   "({}, and rerun)".format(rel_posix, comp_posix, kind, _remove_hint(comp_posix)))


def _open_root(root):
    """Open the repository root ONCE per run; every walk below starts from this one descriptor, never from a
    re-resolved root path. The root is opened without O_NOFOLLOW: a checkout legitimately reachable through
    a symlinked ancestor (e.g. /var/tmp) is the trusted anchor. The caller must os.close it."""
    return os.open(str(root), os.O_RDONLY | os.O_DIRECTORY)


def _open_dir_fd(root_fd, rel_parts, target_rel, create=False):
    """Open the directory <root>/<rel_parts> and return a NEW file descriptor for it, walking from the run's
    root descriptor root_fd (see _open_root) ONE COMPONENT AT A TIME with
    os.open(O_RDONLY | O_DIRECTORY | O_NOFOLLOW, dir_fd=<previous component's fd>). A symlink or
    non-directory anywhere on the walk is refused by the kernel (ELOOP/ENOTDIR, surfaced as the shared
    refusal OSError), so static tree state planted by a commit is never walked through. With create=True an
    absent component is created (os.mkdir with dir_fd, then reopened with O_NOFOLLOW, so a link found at the
    name on reopen is refused); with create=False an absent component returns None. root_fd stays open and
    owned by the caller; the caller must os.close the returned fd. target_rel is the output's repo-relative
    posix path, used only in the refusal message."""
    fd = os.dup(root_fd)
    try:
        for i, part in enumerate(rel_parts):
            comp = "/".join(rel_parts[:i + 1])
            try:
                nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    nxt = None
                else:
                    try:
                        os.mkdir(part, dir_fd=fd)
                    except FileExistsError:
                        pass  # already there; the O_NOFOLLOW reopen below still refuses a link
                    try:
                        nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    except OSError as exc:
                        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                            raise _refusal(target_rel, comp, "directory") from exc
                        raise
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise _refusal(target_rel, comp, "directory") from exc
                raise
            prev, fd = fd, nxt  # held first: a raising close cannot strand nxt, and the handler never closes prev
            os.close(prev)
            if fd is None:
                return None
    except BaseException:
        if fd is not None:
            os.close(fd)
        raise
    return fd


def _input_refusal(rel_posix):
    """The fail-closed refusal for an INPUT that is a symlink or not a regular file. An input is never removed
    (RELEASING.md: never git rm an input), so the message says to put a regular file back, never to remove it."""
    return OSError("refusing {0}: it is an input and is a symlink or not a regular file, so it is not read "
                   "through; replace it with the regular file it should be (never git rm an input), and "
                   "rerun".format(rel_posix))


def _read_output(root_fd, root, path, binary, single_link=False, is_input=False, max_bytes=None):
    """The current content of a generated output (or an input the gate reads: LICENSE, skill-source.md, the
    hooks manifest, the evidence page, the pack version source), or None when absent. Descriptor-anchored: the
    parent is opened by _open_dir_fd from the run's root descriptor and the target with O_NOFOLLOW relative to
    it, then fstat-verified a regular file on the raw descriptor (before any file object is made, so a
    directory is refused by this check and its descriptor closed, never leaked), so a symlink or non-regular
    file at the path, or a symlink anywhere on the parent walk, is refused with OSError (exit 2), never read
    through (O_NONBLOCK keeps a FIFO at the name from blocking the open; it is then refused by the fstat check).
    With single_link (every declared output,
    every _read_input input and the evidence page) a file with more than one hard link is refused too: its bytes are shared with a name outside this
    generator's control, so it is never read and accepted as the output. With is_input (the inputs) that
    refusal, and the refusal of a symlink or non-regular entry at the input itself, names the file as an input
    and says to break the link or put the regular file back, never to remove it; an output's refusal names the
    removal (_remove_hint). With max_bytes, at most max_bytes + 1 bytes are read and a longer file raises
    ValueError (exit 2), so an oversized input is never read whole or echoed."""
    rel = Path(path).relative_to(root)
    parent_fd = _open_dir_fd(root_fd, rel.parts[:-1], rel.as_posix())
    if parent_fd is None:
        return None
    try:
        try:
            fd = os.open(rel.parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
        except FileNotFoundError:
            return None
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                if is_input:
                    raise _input_refusal(rel.as_posix()) from exc
                raise _refusal(rel.as_posix(), rel.as_posix(), "regular file") from exc
            raise
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                if is_input:
                    raise _input_refusal(rel.as_posix())
                raise _refusal(rel.as_posix(), rel.as_posix(), "regular file")
            fh = os.fdopen(fd, "rb")
        except BaseException:
            os.close(fd)
            raise
        with fh:
            if single_link and st.st_nlink != 1 and is_input:
                raise OSError("refusing {0}: it is an input with {1} hard links (its bytes are shared with a name "
                              "outside this generator's control, as in a hard-link-copied checkout such as cp -al), "
                              "so it is not read; break the link by copying the file and moving the copy over it "
                              "(cp {0} {0}.copy, then mv {0}.copy {0}), never git rm it, and rerun".format(
                                  rel.as_posix(), st.st_nlink))
            if single_link and st.st_nlink != 1:
                raise OSError("refusing {0}: it has {1} hard links, so it is not read, accepted or written as a "
                              "generated output (remove the other link, or {2}, and rerun)".format(
                                  rel.as_posix(), st.st_nlink, _remove_hint(rel.as_posix())))
            data = fh.read() if max_bytes is None else fh.read(max_bytes + 1)
    finally:
        os.close(parent_fd)
    if max_bytes is not None and len(data) > max_bytes:
        raise ValueError("refusing {}: it is over {} bytes, so it is not read; fail-closed".format(
            rel.as_posix(), max_bytes))
    return data if binary else data.decode("utf-8")


def _read_input(root_fd, root, parts):
    """A required input file (LICENSE, skill-source.md, the hooks manifest) as UTF-8 text, read through the
    descriptor-anchored _read_output with single_link, so a symlink, hard link, FIFO, device or other
    non-regular entry at it, or a symlink on its parent walk, is refused (OSError, exit 2), never read through,
    accepted or blocked on. An absent input raises
    FileNotFoundError (exit 2); invalid UTF-8 raises UnicodeDecodeError, a ValueError (exit 2)."""
    text = _read_output(root_fd, root, root.joinpath(*parts), False, single_link=True, is_input=True)
    if text is None:
        raise FileNotFoundError(errno.ENOENT, "required source is missing", "/".join(parts))
    return text


def _temp_name(name):
    """The temporary name beside output `name` (the self-test patches this to force a collision)."""
    return ".{}.{}.tmp".format(name, os.urandom(4).hex())


def _write_output(root_fd, root, path, content):
    """Write a generated output anchored to its parent directory's descriptor, never a re-resolved path:
    _open_dir_fd walks (and with create, makes) every parent component from the run's root descriptor under
    O_NOFOLLOW; a symlink or non-regular file already at the target name is refused (lstat relative to the
    held descriptor); the temporary file is created with O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW at that
    descriptor (an existing file at the temporary name is never opened, truncated or reused: another name is
    tried), written, flushed and fsynced; then os.replace(src_dir_fd=..., dst_dir_fd=...) renames it over the
    target within the SAME held directory, replacing the directory entry rather than writing through it (a
    hard-linked output keeps its other name's bytes). Under the static threat model (module docstring) this
    means a link, hard link or special file planted in the tree is never written through and nothing outside
    the repository is written. Disclosed residual, out of scope by that model: the held descriptor pins the
    directory's inode, not its ancestry, so a CONCURRENT writer that renames the directory out of the
    repository mid-run, swaps the final name for a symlink after the lstat (the rename then replaces that
    symlink entry), or moves another file onto this run's temporary name before the cleanup unlink below,
    is not defended against. The mode follows the umask like a fresh write; text is encoded UTF-8 with
    newlines untouched, byte-identical to the previous writer on POSIX."""
    rel = Path(path).relative_to(root)
    parent_fd = _open_dir_fd(root_fd, rel.parts[:-1], rel.as_posix(), create=True)
    try:
        name = rel.parts[-1]
        try:
            st = os.lstat(name, dir_fd=parent_fd)
        except FileNotFoundError:
            st = None
        if st is not None and not stat.S_ISREG(st.st_mode):
            raise _refusal(rel.as_posix(), rel.as_posix(), "regular file")
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        tfd = None
        for _ in range(64):  # O_EXCL retry on a name collision; never opens an existing file
            tmp = _temp_name(name)
            try:
                tfd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o666,
                              dir_fd=parent_fd)
                break
            except FileExistsError:
                continue
        if tfd is None:
            raise OSError("could not create a temporary file beside {}".format(rel.as_posix()))
        try:
            with os.fdopen(tfd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
        except BaseException:
            try:
                os.unlink(tmp, dir_fd=parent_fd)  # the temporary name this run created (static model)
            except OSError:
                pass
            raise
    finally:
        os.close(parent_fd)


def zip_versioned_version():
    """The version substring embedded in the ZIP_VERSIONED_PARTS basename ('aiqt-skill-<v>.zip'). Lets the
    self-test and conformance fixtures pin their skill meta version to the shipped literal, so the
    version-match assertion in build_outputs passes for a well-formed fixture and fires only on a mismatch."""
    base = ZIP_VERSIONED_PARTS[-1]
    return base[len(_SKILL_ZIP_PREFIX):-len(".zip")]


def render_zip(data, license_text):
    """The public aiqt-skill.zip, built in memory from the SAME SKILL.md the reserved subtree carries, so
    the zip's SKILL.md member is byte-identical to the tracked SKILL.md. It also carries the canonical
    LICENSE (Apache License 2.0) so a recipient of the download alone also receives the licence terms,
    as the licence's redistribution terms require. Deterministic (see ZIP_EPOCH note): fixed timestamp, sorted
    members, STORED compression, fixed unix mode, no wall-clock, so two runs produce identical bytes and
    --check can byte-compare the archive."""
    return _pack_zip({
        ZIP_MEMBER: render_skill(data).encode("utf-8"),
        LICENSE_MEMBER: license_text.encode("utf-8"),
    })


def render_zip_nested(data, license_text):
    """The nested skill zip: the same SKILL.md and LICENSE bytes render_zip packs, each under the single top
    folder SKILL_ZIP_TOP (SKILL_ZIP_TOP/LICENSE and SKILL_ZIP_TOP/SKILL.md), with no directory entry for that
    folder. Packed by the same _pack_zip as render_zip, so it has the same determinism: two runs give identical
    bytes. No declared output is written from it yet."""
    return _pack_zip({
        SKILL_ZIP_TOP + "/" + ZIP_MEMBER: render_skill(data).encode("utf-8"),
        SKILL_ZIP_TOP + "/" + LICENSE_MEMBER: license_text.encode("utf-8"),
    })


def _pack_zip(members):
    """Pack members ({archive name: bytes}) deterministically (see ZIP_EPOCH note): fixed timestamp, sorted
    members, STORED compression, fixed unix mode, no wall-clock, and one entry per member (no directory
    entries), so the same members always give the same bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3            # unix, fixed so the byte layout never depends on the host OS
            info.external_attr = 0o644 << 16  # -rw-r--r--, fixed rather than inherited from any real file
            zf.writestr(info, members[name])
    return buf.getvalue()


def render_sha256_file(name, blob):
    """The checksum file text for the download basename name holding bytes blob, in the sha256sum line form:
    64 lowercase hex, two spaces, the name, one LF. A name sha256sum would escape (one holding a backslash,
    CR or LF) or one that is not a bare basename (empty, or holding '/') is refused (ValueError). No declared
    output is written from it yet."""
    if not name or any(c in name for c in "/\\\r\n"):
        raise ValueError("a .sha256 file names one download basename, got {!r}".format(name))
    return "{}  {}\n".format(hashlib.sha256(blob).hexdigest(), name)


def render_instructions(data):
    header = ("AIQT™: a standard for your AI assistant\n"
              "Version {v} . Licensed under the Apache License 2.0 "
              "(https://www.apache.org/licenses/LICENSE-2.0)\n"
              "{attr}").format(v=data["meta"]["version"], attr=data["attribution"])
    blocks = [
        header,
        data["preamble"],
        "=" * 60,
        "# AIQT\n\n" + data["body_aiqt"],
        "# Rules\n\n" + data["body_rules"],
        _conduct_block(data),
        _security_block(data),
    ]
    return "\n\n".join(blocks) + "\n"


def render_manifest(data):
    obj = {
        "name": data["meta"]["name"],
        "version": data["meta"]["version"],
        "license": data["meta"]["license"],
        "date": data["meta"]["date"],
        "generator": "tools/gen_skill.py",
        "generator-version": "2",
        "source-corpus-hash": data["corpus_hash"],
        "included-rule-ids": data["included_ids"],
    }
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


def render_provenance(data):
    m = data["meta"]
    lines = [
        "# AIQT skill provenance",
        "",
        "Generated by tools/gen_skill.py from .aiqt/core/skill/skill-source.md and the "
        ".aiqt/core/rules/ corpus. Do not hand-edit; edit the source and regenerate.",
        "",
        "- Skill: {}".format(m["name"]),
        "- Version: {}".format(m["version"]),
        "- Licence: Apache License 2.0 (https://www.apache.org/licenses/LICENSE-2.0)",
        "- Date: {}".format(m["date"]),
        "- Source corpus hash: {}".format(data["corpus_hash"]),
        "- Included rules (by corpus id): {}".format(", ".join(data["included_ids"])),
        "",
        "The published aiqt-skill.zip and its version-numbered copy {} are "
        "byte-identical, packed deterministically by the same generator: each carries this same SKILL.md "
        "(byte-identical to the text recorded here) and the canonical LICENSE (Apache License 2.0), so a "
        "recipient of the download alone also receives the licence terms.".format(
            versioned_zip_basename(m["version"])),
    ]
    return "\n".join(lines) + "\n"


def _read_identity_manifest(root, root_fd):
    """The canonical identity manifest (IDENTITY_MANIFEST_PARTS) parsed as TOML, read through the
    descriptor-anchored reader (_read_input) from root_fd, so a link or FIFO at it is refused. The one reader
    plugin_identity and renders_skill_plugin share. Raises OSError or ValueError, which build_outputs surfaces
    as exit 2: a parser overflow (RecursionError) or a memory failure (MemoryError) is mapped into ValueError."""
    path = root.joinpath(*IDENTITY_MANIFEST_PARTS)
    try:
        return tomllib.loads(_read_input(root_fd, root, IDENTITY_MANIFEST_PARTS))
    except (ValueError, RecursionError, MemoryError) as exc:
        # A ValueError (a TOMLDecodeError or an over-long integer literal) is already the family
        # build_outputs surfaces as exit 2 and passes unchanged. tomllib raises RecursionError (a RuntimeError)
        # on a deeply nested array or inline table and, from CPython 3.14.8, on a key of more than 1000 dotted
        # parts, and MemoryError on a many-part key under a memory limit; map each into that family
        # (RecursionError and MemoryError are not ValueErrors). A MemoryError is named as the resource failure it
        # is, never as nesting.
        if isinstance(exc, ValueError):
            raise
        if isinstance(exc, MemoryError):
            raise ValueError("{}: out of memory parsing TOML ({})".format(path, exc)) from exc
        raise ValueError("{}: TOML nesting is too deep to parse ({})".format(path, exc)) from exc


def plugin_identity(root, root_fd=None):
    """Read the operator NAME and HOMEPAGE from the [plugin] table of the canonical identity manifest, so
    neither is ever a literal in a scanned source file. Returns (name, homepage). The manifest is read
    through the descriptor-anchored reader from root_fd (opened here when None), so a link or FIFO at it is
    refused. An absent, unparseable, name-less, or homepage-less manifest is fail-closed (OSError/ValueError,
    which build_outputs surfaces as exit 2)."""
    if root_fd is None:
        own_fd = _open_root(root)
        try:
            return plugin_identity(root, own_fd)
        finally:
            os.close(own_fd)
    data = _read_identity_manifest(root, root_fd)
    plugin = data.get("plugin") if isinstance(data, dict) else None
    name = plugin.get("author-name") if isinstance(plugin, dict) else None
    homepage = plugin.get("homepage") if isinstance(plugin, dict) else None
    if not isinstance(name, str) or not name.strip():
        raise ValueError("identity manifest {} has no [plugin] author-name".format(
            "/".join(IDENTITY_MANIFEST_PARTS)))
    if not isinstance(homepage, str) or not homepage.strip():
        raise ValueError("identity manifest {} has no [plugin] homepage".format(
            "/".join(IDENTITY_MANIFEST_PARTS)))
    return name.strip(), homepage.strip()


def attribution_string(name):
    """The public attribution line, built from the operator name plus the pack's public source URL,
    so the maintainer's name is never a literal in a scanned source file. The exact string must match the
    portability gate's exempt line."""
    return "AIQT Guardrails by {}, {}, Apache License 2.0".format(name, ATTRIBUTION_SOURCE_URL)


def renders_skill_plugin(root, root_fd):
    """True when tools/gen_hooks.py renders the skill plugin, and with it the core carrier, for the tree at root:
    the authoring tree (gen_hooks.authoring_tree) whose hooks manifest, read through the descriptor-anchored
    reader from root_fd, has a [skill-plugin] table. build_outputs asks only when the skill source has no
    core-carrier section. Raises ValueError or OSError (exit 2)."""
    # Lazy by design, as in _authoring_scope: gen_hooks imports this module at load.
    import gen_hooks  # noqa: PLC0415
    if not gen_hooks.authoring_tree(root):
        return False
    manifest = _read_identity_manifest(root, root_fd)
    return isinstance(manifest, dict) and "skill-plugin" in manifest


def build_outputs(root, root_fd=None):
    """Load the corpus and skill source under root and render every output. Returns
    (reserved_map, standalone, binary): reserved_map is {filename: text} for the reserved
    site/downloads/aiqt/ subtree, standalone is [(abs_path, text)] for named text outputs beside it, and
    binary is [(abs_path, bytes)] for named binary outputs beside it (the deterministic download zip).
    Raises ValueError/OSError (an unknown id, a malformed or unreadable source): the caller fails closed.
    Parameterized on root so the conformance suite and the self-test can call it off the real tree. The
    inputs this generator reads itself (skill-source.md, the hooks manifest, LICENSE) are read through the
    descriptor-anchored reader from root_fd, the run's root descriptor (opened here when None); the corpus is
    read by gen_rules.load_corpus (see the module threat model). The pack version source (resolve_pack_version)
    is read the same way, for the skill/pack alignment rule only (it changes no output byte)."""
    if root_fd is None:
        own_fd = _open_root(root)
        try:
            return build_outputs(root, own_fd)
        finally:
            os.close(own_fd)
    corpus = load_corpus(root.joinpath(*CORPUS_PARTS))
    source = parse_source_text(_read_input(root_fd, root, SKILL_SRC_PARTS))
    data = resolve(source, corpus)
    # Fail-closed version-match gate (runs in CI via gen_skill --check): the shipped version-numbered zip
    # literal MUST spell the skill meta version, so a skill bump that forgets to update ZIP_VERSIONED_PARTS
    # (and the GENSRC_OUTPUTS target beside it) fails closed rather than shipping a stale filename.
    expected_basename = versioned_zip_basename(data["meta"]["version"])
    if ZIP_VERSIONED_PARTS[-1] != expected_basename:
        raise ValueError(
            "versioned zip name {!r} does not match the skill meta version {!r} (expected {!r}); bump "
            "ZIP_VERSIONED_PARTS and its GENSRC_OUTPUTS target when the skill version changes".format(
                ZIP_VERSIONED_PARTS[-1], data["meta"]["version"], expected_basename))
    # Fail-closed skill/pack alignment (pack_alignment_problem): from pack PACK_ALIGN_FIRST_VERSION on, the
    # skill meta version must equal the root VERSION in the authoring tree (resolve_pack_version), read through
    # the descriptor-anchored reader (a symlink, hard link, FIFO or other non-regular entry at it is refused,
    # exit 2); a malformed or oversized one is exit 2; an absent one means the rule cannot be evaluated (exit
    # 2), and so does a marker tracked in git but deleted. An adopter tree is not re-checked (None).
    resolved = resolve_pack_version(root, root_fd)
    problem = None if resolved is None else pack_alignment_problem(
        "skill", data["meta"]["version"], resolved[0], source=resolved[1])
    if problem is not None:
        raise ValueError("{} in {} (meta version), with ZIP_VERSIONED_PARTS and the rest of RELEASING.md's "
                         "version bump checklist".format(problem, "/".join(SKILL_SRC_PARTS)))
    name, homepage = plugin_identity(root, root_fd)
    data["identity_name"] = name
    data["identity_homepage"] = homepage
    data["attribution"] = attribution_string(name)
    reserved_map = {
        "SKILL.md": render_skill(data),
        "manifest.json": render_manifest(data),
        "provenance.md": render_provenance(data),
    }
    # The core carrier legs, when the source declares the core-carrier section: the size leg (render_core, a
    # ValueError over CORE_MAX_CHARS) and the verbatim leg (every carrier paragraph a substring of SKILL.md). Both
    # run in --check and in a write run; no output of this generator changes.
    # A source without the section is refused by name where the tree renders the skill plugin, whose core carrier
    # needs it (renders_skill_plugin); any other tree renders as before.
    if data["core_ids"] is not None:
        missing = core_problems(data, reserved_map["SKILL.md"])
        if missing:
            raise ValueError("core carrier paragraph not in SKILL.md: {!r}".format(missing[0][:80]))
    elif renders_skill_plugin(root, root_fd):
        raise ValueError("{} has no {} section, which the core carrier of the skill plugin needs".format(
            "/".join(SKILL_SRC_PARTS), CORE_SECTION))
    standalone = [(root.joinpath(*INSTRUCTIONS_PARTS), render_instructions(data))]
    # Both zips are written from the SAME bytes, so the version-numbered copy and the stable "latest" alias
    # are byte-identical by construction; gen_skill --check compares each to disk, so a divergence is caught.
    # The canonical LICENSE is packed into the archive (fail-closed: a missing, unreadable, linked or
    # non-regular LICENSE raises OSError, which the caller surfaces as exit 2) so the download alone carries
    # the Apache License 2.0.
    license_text = _read_input(root_fd, root, LICENSE_PARTS)
    zip_bytes = render_zip(data, license_text)
    # The skill-only zip's upload shape, fail-closed (exit 2): a render that would ship a second SKILL.md, a
    # .claude-plugin/ entry or more than SKILL_ZIP_MAX_FILES files is refused before anything is written.
    shape = skill_zip_shape_problems(zip_bytes)
    if shape:
        raise ValueError("the skill-only zip breaks its upload shape: {}".format("; ".join(shape)))
    binary = [(root.joinpath(*ZIP_PARTS), zip_bytes),
              (root.joinpath(*ZIP_VERSIONED_PARTS), zip_bytes)]
    # Published-bytes pin (published_pin_problems), in the authoring tree only, before anything is written: a
    # build that would change a published current output, a pin for a name that is no current output, or a name
    # pinned in both maps is exit 2 in both modes. Not consulted while PUBLISHED_CURRENT is empty.
    _published_pin_gate(root, standalone + binary)
    return reserved_map, standalone, binary


def _published_pin_gate(root, outputs):
    """Apply published_pin_problems to outputs in the authoring tree only (_authoring_scope), raising ValueError
    (exit 2 in both modes) when any pin does not hold. Not consulted while PUBLISHED_CURRENT is empty. build_outputs
    calls it with what it built, and run_gen with no outputs when the corpus is absent, so there every pinned key
    is no current output."""
    if PUBLISHED_CURRENT and _authoring_scope(root, "the published skill output pins"):
        pinned = published_pin_problems(outputs)
        if pinned:
            raise ValueError("published pin: {}".format("; ".join(pinned)))


def published_pin_problems(outputs):
    """The PUBLISHED_CURRENT refusals for outputs, the [(path, content)] site/downloads outputs build_outputs
    formed (content is text, hashed as its UTF-8 bytes as _write_output writes it, or bytes), as messages: a
    malformed entry (_pin_map_problems); a key also in RETAINED_DOWNLOADS; a key that is no output's basename
    (move it to RETAINED_DOWNLOADS); and a key whose built sha256 differs from its pin. Empty when every pin
    holds. The caller applies it in the authoring tree only."""
    problems = _pin_map_problems("PUBLISHED_CURRENT", PUBLISHED_CURRENT)
    built = {}
    for path, content in outputs:
        blob = content if isinstance(content, bytes) else content.encode("utf-8")
        built[Path(path).name] = hashlib.sha256(blob).hexdigest()
    for name in sorted(PUBLISHED_CURRENT, key=_pin_sort_key):
        pin = PUBLISHED_CURRENT[name]
        if name in RETAINED_DOWNLOADS:
            problems.append("{} is pinned in both PUBLISHED_CURRENT and RETAINED_DOWNLOADS; a published name is "
                            "either current or retained, never both".format(name))
        elif name not in built:
            problems.append("{} is pinned as published but is no longer a current output: move it to "
                            "RETAINED_DOWNLOADS".format(name))
        elif built[name] != pin:
            problems.append("published skill output {} would change (pinned {}, built {}): a change to a declared "
                            "source of a published skill zip needs a skill version bump first (RELEASING.md's "
                            "version bump checklist, spot a)".format(name, pin, built[name]))
    return problems


def skill_zip_shape_problems(blob):
    """Every way the zip bytes blob break the skill-only upload shape, as a list of messages (empty
    when it holds): exactly one member whose final path component is SKILL.md, no member whose path has a
    .claude-plugin component (the archive is a skill, never a plugin), and at most SKILL_ZIP_MAX_FILES file
    members. An archive zipfile cannot read is itself a problem."""
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            names = [info.filename for info in archive.infolist()]
    except (zipfile.BadZipFile, ValueError, OSError) as exc:
        return ["not a readable zip ({})".format(exc)]
    problems = []
    skills = [n for n in names if n.rstrip("/").split("/")[-1] == ZIP_MEMBER]
    if len(skills) != 1:
        problems.append("expected exactly one {}, found {}".format(ZIP_MEMBER, len(skills)))
    plugin_meta = [n for n in names if ".claude-plugin" in n.split("/")]
    if plugin_meta:
        problems.append("a .claude-plugin entry is not allowed ({})".format(", ".join(plugin_meta)))
    files = [n for n in names if not n.endswith("/")]
    if len(files) > SKILL_ZIP_MAX_FILES:
        problems.append("{} files, over the {}-file limit".format(len(files), SKILL_ZIP_MAX_FILES))
    return problems


def plugin_skill_map(reserved_map):
    """{path relative to a plugin skills/ tree: text} for each plugin's copy of the skill: the SAME
    string build_outputs rendered for the reserved SKILL.md (one source, no plugin-specific variant), so the
    two copies are byte-identical by construction. Empty when nothing was built (the absent-corpus transition),
    so every surviving entry of the plugin skills/ tree is then named as an orphan, never deleted."""
    if "SKILL.md" not in reserved_map:
        return {}
    return {"/".join(PLUGIN_SKILL_REL_PARTS): reserved_map["SKILL.md"]}


def _tree_orphans(root_fd, root, parts, allowed):
    """Orphan scan of the 100% generated tree <root>/<parts>: every entry (file, directory, symlink or special
    file) whose posix path relative to the tree is not in allowed is named, never deleted. The tree is opened
    from the run's root descriptor with O_NOFOLLOW on every component (a symlink at it or a parent is refused,
    OSError, exit 2), and os.fwalk lists it relative to that descriptor without following a link. An absent
    tree has no orphans."""
    def _raise(exc):
        raise exc
    orphans = []
    tree_dir = root.joinpath(*parts)
    tfd = _open_dir_fd(root_fd, parts, "/".join(parts))
    if tfd is not None:
        try:
            for dirpath, dirs, filenames, _dfd in os.fwalk(".", onerror=_raise, dir_fd=tfd):
                dirs.sort()  # in place, so the walk descends in sorted order and the orphans come out in one order
                for fn in dirs + sorted(filenames):
                    rel = os.path.normpath(os.path.join(dirpath, fn)).replace(os.sep, "/")
                    if rel not in allowed:
                        orp = (tree_dir / rel).relative_to(root).as_posix()
                        orphans.append("orphan {} (not a generated output; {})".format(orp, _remove_hint(orp)))
        finally:
            os.close(tfd)
    return orphans


def retired_skills_leftovers(root_fd):
    """The leftover of the hooks plugin's retired copy of the chat skill: a list with one message naming
    RETIRED_PLUGIN_SKILLS_PARTS when anything sits at that name (a directory, empty or not, a file, or a symlink,
    dangling or not), else empty. An earlier release wrote plugin/aiqt-hooks/skills/aiqt/SKILL.md there; the hooks
    plugin now depends on the skill plugin instead, and a copy left in place would load the skill a second time.
    The entry is judged by lstat relative to the hooks plugin root's descriptor (opened from the run's root
    descriptor with O_NOFOLLOW on every component, so a symlink at plugin/ or plugin/aiqt-hooks/ is refused,
    OSError, exit 2), never followed: a symlink there is named, not read through. A real directory is listed with
    os.fwalk relative to its own O_NOFOLLOW descriptor, so the message names every entry under it, the one file the
    earlier generator wrote and anything else. Nothing is ever deleted: like an orphan, the caller fails a normal
    run closed (exit 2, before any write) and reports --check drift (exit 1). An absent hooks plugin root has no
    leftover."""
    def _raise(exc):
        raise exc
    rel = "/".join(RETIRED_PLUGIN_SKILLS_PARTS)
    name = RETIRED_PLUGIN_SKILLS_PARTS[-1]
    pfd = _open_dir_fd(root_fd, RETIRED_PLUGIN_SKILLS_PARTS[:-1], rel)
    if pfd is None:
        return []
    try:
        try:
            st = os.lstat(name, dir_fd=pfd)
        except FileNotFoundError:
            return []
        if stat.S_ISDIR(st.st_mode):
            entries = []
            try:
                sfd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=pfd)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise _refusal(rel, rel, "directory") from exc
                raise
            try:
                for dirpath, dirs, filenames, _dfd in os.fwalk(".", onerror=_raise, dir_fd=sfd):
                    # Sorted in place, so the walk also descends in sorted order: the listing is then one order
                    # whatever order the filesystem lists entries in.
                    dirs.sort()
                    for fn in dirs + sorted(filenames):
                        entries.append(os.path.normpath(os.path.join(dirpath, fn)).replace(os.sep, "/"))
            finally:
                os.close(sfd)
            what = "a directory holding {}".format(", ".join(entries) if entries else "nothing")
        elif stat.S_ISLNK(st.st_mode):
            what = "a symlink, not followed"
        else:
            what = "not a directory"
    finally:
        os.close(pfd)
    return ["leftover {0} ({1}): the hooks plugin no longer carries the chat skill (the skill plugin aiqt, which it "
            "depends on, carries it), and a skills/ tree left there would load a second copy; remove it with "
            "git rm -r {0} if tracked, or rm -r {0} if untracked".format(rel, what)]


def run_gen(root, check):
    """Reconcile every output under root. Exit 0 in sync, 1 on drift (check mode), 2 on a malformed
    source, an unknown corpus-id, or a read/write failure. Mirrors gen_cursor.main()'s fail-closed shape:
    dir_or_absent (not is_dir) so an unreadable .aiqt/ parent, or a corpus path that cannot be read as a
    directory, fails closed, and a walk whose errors raise so an
    unreadable output dir fails closed instead of concealing an orphan. The repository root is opened ONCE
    (_open_root), before any input is read, and that one descriptor anchors every input read, scan, output
    read and write of the run. Every refusal of static tree state happens BEFORE the first write: the input
    reads (LICENSE, skill-source.md, the hooks manifest), the allow-list scan, the reserved-tree orphan scan,
    and a pre-write pass that reads every declared output that exists through the descriptor reader (each
    must be a regular file reached without a link, not a symlink, FIFO, device or directory, with exactly
    one link, and a text output must decode as UTF-8), so a normal run that refuses writes nothing. Not a
    refusal and so outside that promise: an I/O failure of a write itself (a full disk, a permission error)
    can stop the run after earlier outputs were written."""
    corpus_dir = root.joinpath(*CORPUS_PARTS)
    reserved_dir = root.joinpath(*RESERVED_PARTS)
    drift = []

    def _raise(exc):
        raise exc
    root_fd = None
    try:
        # The root is opened ONCE, first, so the inputs are read from the same descriptor as everything else.
        root_fd = _open_root(root)
        # An absent corpus is a transition state (desired empty): the scan below then names every surviving
        # output as an orphan for removal, never concealed and never deleted. A PRESENT corpus with a
        # missing/unreadable skill source is malformed (the
        # OSError from parse_source propagates here as exit 2), which is the correct fail-closed outcome.
        # A corpus path that is there but cannot be read as a directory is a refusal (exit 2), never that
        # transition; a symlink to a directory inside the root is read.
        # dir_present, bound beneath root, then judges every component above it the same way.
        _present, problem = dir_or_absent(corpus_dir, root)
        if problem is not None:
            raise NotADirectoryError("{} {} (cannot evaluate)".format(corpus_dir, problem))
        if dir_present(corpus_dir, root=root):
            reserved_map, standalone, binary = build_outputs(root, root_fd)
        else:
            reserved_map, standalone, binary = {}, [], []
            # Nothing is built, so in the authoring tree every PUBLISHED_CURRENT key is no current output (exit 2).
            _published_pin_gate(root, [])
    except (ValueError, OSError) as exc:
        if root_fd is not None:
            os.close(root_fd)
        print("error: {}".format(exc))
        return 2
    try:
        # Latest-only plus allow-list, run FIRST, before any write: exactly one
        # version-numbered skill zip is served, named for the skill meta version (build_outputs has already
        # asserted ZIP_VERSIONED_PARTS spells it), beside the alias, and the ONLY other top-level entries
        # permitted are the declared sibling outputs and the reserved aiqt/ directory. The generator never
        # deletes here: an undeclared entry, whatever its name, type or case, is named for the maintainer to
        # remove (git rm if tracked, rm if untracked). On --check that (or a missing current copy) is drift
        # (exit 1); a normal run fails closed (exit 2) before touching any output. An extra entry is not an
        # output, so the byte comparison below never sees it: this scan is the only detection for it.
        # The retained-archive pins (RETAINED_DOWNLOADS) are judged in the same scan; an absent retained archive is
        # a problem in the authoring tree only (_authoring_scope, consulted only while the map is not empty). A
        # malformed map, or a retained name that is a current output, is exit 2 in both modes. A retained archive
        # named for its bytes or its absence is to be restored, never removed, and --check's last line says so.
        retained_named = []
        try:
            authoring = bool(RETAINED_DOWNLOADS) and _authoring_scope(root, "the retained download pins")
            problems = latest_only_problems(root_fd, ZIP_VERSIONED_PARTS[-1], check and bool(binary), root,
                                            authoring=authoring, retained_problems=retained_named)
        except ValueError as exc:
            print("error: {}".format(exc))
            return 2
        if problems:
            msg = ("latest-only: expected exactly one versioned skill zip under site/downloads, {} (the "
                   "declared skill version), beside {}, the retained archives pinned in RETAINED_DOWNLOADS "
                   "and the other declared outputs: {}".format(
                       ZIP_VERSIONED_PARTS[-1], ZIP_PARTS[-1], "; ".join(problems)))
            if not check:
                print("error: " + msg)
                return 2
            # --check reports this alone (exit 1) before reading any output, so a link at an output name
            # is named here rather than surfacing as the read refusal below.
            print("drift: " + msg)
            if not retained_named:
                print("remove each named entry (git rm if tracked, rm if untracked), then run tools/gen_skill.py")
            elif len(retained_named) == len(problems):
                print("restore each retained archive named above from its published file (never remove it), then "
                      "run tools/gen_skill.py")
            else:
                print("restore each retained archive named above from its published file (never remove it); for "
                      "each other named entry follow its own instruction, then run tools/gen_skill.py")
            return 1
        # Orphan scan over the reserved subtree ONLY (it is 100% generated), also BEFORE any write. An entry
        # with no backing output (a stale SKILL.md, a leftover temporary file, a references/ directory or
        # file, ANY subdirectory or symlink: the generated tree is flat) is an orphan. The generator NEVER
        # deletes it: a normal run fails closed (exit 2, having written nothing) and --check reports drift
        # (exit 1), each naming the entry and how to remove it. The reserved dir is opened from the root
        # descriptor with O_NOFOLLOW on every component (a symlinked reserved dir or parent is refused, exit
        # 2), and os.fwalk lists it relative to that descriptor without following a link.
        orphans = []
        rfd = _open_dir_fd(root_fd, RESERVED_PARTS, "/".join(RESERVED_PARTS))
        if rfd is not None:
            try:
                for dirpath, dirs, filenames, _dfd in os.fwalk(".", onerror=_raise, dir_fd=rfd):
                    dirs.sort()  # in place, so the walk descends in sorted order and the orphans come out in one order
                    for fn in dirs + sorted(filenames):
                        rel = os.path.normpath(os.path.join(dirpath, fn)).replace(os.sep, "/")
                        if rel not in reserved_map:
                            orp = (reserved_dir / rel).relative_to(root).as_posix()
                            orphans.append("orphan {} (not a generated output; {})".format(
                                orp, _remove_hint(orp)))
            finally:
                os.close(rfd)
        # The skill plugin's skills/ tree (PLUGIN_ROOTS) is 100% generated by this generator too, so it is
        # orphan-scanned in full the same way, BEFORE any write: the only entries allowed are the plugin copy of
        # SKILL.md and its parent directory (none at all when nothing was built). A LICENSE, a references/ entry,
        # another skill, a symlink or a leftover temporary file there is named for removal, never deleted. The
        # plugin copy is written ONLY when its plugin root already exists, so a tree without the skill plugin
        # gets nothing under plugin/. The root is opened from the root descriptor with O_NOFOLLOW on every
        # component, so a symlink at it or a parent is refused (exit 2) rather than read as absent. The hooks
        # plugin's retired skills/ tree, when anything is left there, is named the same way (never deleted).
        orphans.extend(retired_skills_leftovers(root_fd))
        plugin_outputs = []
        for root_parts in PLUGIN_ROOTS:
            skills_parts = root_parts + ("skills",)
            prfd = _open_dir_fd(root_fd, root_parts, "/".join(root_parts))
            if prfd is None:
                plugin_map = {}
            else:
                os.close(prfd)
                plugin_map = plugin_skill_map(reserved_map)
            plugin_allowed = set(plugin_map)
            for rel in plugin_map:
                plugin_allowed.update("/".join(rel.split("/")[:i]) for i in range(1, rel.count("/") + 1))
            orphans.extend(_tree_orphans(root_fd, root, skills_parts, plugin_allowed))
            plugin_outputs.extend((root.joinpath(*skills_parts, *rel.split("/")), content)
                                  for rel, content in sorted(plugin_map.items()))
        if orphans:
            if not check:
                print("error: the generator never deletes a file; " + "; ".join(orphans))
                return 2
            drift.extend(orphans)
        # Pre-write pass, the last refusal point before any write: EVERY declared output that exists is read
        # through the descriptor reader (single_link), so a symlink, FIFO, device, directory or hard link at
        # any of them, a link on a parent walk, or a non-UTF-8 text output is refused (exit 2) before the
        # first write, never after another output was already rewritten. Named binary outputs (the download
        # zips) reconcile on bytes, so a stale or hand-swapped archive is caught by the same drift gate as the
        # text surfaces.
        outputs = ([(path, content, False) for path, content in standalone]
                   + [(path, content, True) for path, content in binary]
                   + [(reserved_dir / name, content, False) for name, content in sorted(reserved_map.items())]
                   + [(path, content, False) for path, content in plugin_outputs])
        currents = [_read_output(root_fd, root, path, is_binary, single_link=True)
                    for path, _content, is_binary in outputs]
        for (path, content, _is_binary), current in zip(outputs, currents):
            if current != content:
                drift.append(path.relative_to(root).as_posix())
                if not check:
                    _write_output(root_fd, root, path, content)
        # Pair leg (--check): each plugin copy on disk must be byte-identical to site/downloads/aiqt/SKILL.md on
        # disk (all were read above through the descriptor reader, as bytes decoded without newline translation,
        # so a line-ending change differs), so a hand edit to any copy is named as a pair mismatch as well as
        # drift. Only for the copies something was built for.
        if check and plugin_outputs:
            by_path = {path: current for (path, _c, _b), current in zip(outputs, currents)}
            reserved_md = reserved_dir / "SKILL.md"
            for plugin_md, _content in plugin_outputs:
                if by_path.get(reserved_md) != by_path.get(plugin_md):
                    drift.append("pair mismatch: {} is not byte-identical to {} (the plugin copy is the same "
                                 "skill, never a variant)".format(plugin_md.relative_to(root).as_posix(),
                                                                 reserved_md.relative_to(root).as_posix()))
        # Evidence currency (--check only; the page is hand-authored, so a normal run cannot fix it):
        # docs/evidence.md must mention 'served from the' EXACTLY ONCE, in the one plain canonical sentence
        # naming the declared skill version (_EVIDENCE_MENTION). A missing page is drift, named;
        # the self-test fixtures carry the page explicitly (_write_fixture), so nothing is skipped for them.
        # Not run when there is no build (absent-corpus transition: no declared version to compare). The page
        # is read through the same descriptor-anchored reader (a symlink, hard link, FIFO or non-UTF-8 page
        # fails closed, exit 2).
        evidence_problem = None
        if check and binary:
            want = zip_versioned_version()
            text = _read_output(root_fd, root, root.joinpath(*EVIDENCE_PARTS), False, single_link=True,
                                is_input=True)
            evidence_problem = evidence_sentence_problem(text, want)
    except (OSError, UnicodeError) as exc:
        # UnicodeError (UnicodeDecodeError) covers the generated-TARGET reads above (the standalone text
        # output and the reserved-subtree targets): a non-UTF-8 target decodes as UTF-8 there, so a
        # corrupt target fails closed (exit 2) rather than a raw traceback, the same OSError path (a
        # read-only fs, a permission error, a full disk) already fails closed on. The binary zip target
        # reconciles on bytes (read_bytes), so it is untouched by this widening.
        print("error: {}".format(exc))
        return 2
    finally:
        if root_fd is not None:
            os.close(root_fd)
    if check and (drift or evidence_problem):
        if drift:
            print("drift: " + "; ".join(drift))
            print("run tools/gen_skill.py to regenerate")
        if evidence_problem:
            print("drift: " + evidence_problem)
        return 1
    return 0


def evidence_sentence_problem(text, want):
    """None when the evidence page text (None when the page is absent) mentions 'served from the' exactly
    once and that mention is the plain canonical sentence naming want (the rule at _EVIDENCE_MENTION);
    otherwise the drift message naming docs/evidence.md, what was found, and the one sentence to write."""
    canon = _EVIDENCE_CANON + want
    rule = ("docs/evidence.md must mention 'served from the' (counted with plain whitespace between its words) "
            "exactly once, in the one plain canonical sentence '{}' (the declared skill version; lower-case and "
            "single-spaced on one line, not after an unclosed '<!--' (one inside an attribute value counts too), "
            "with no markup, link or entity between the phrase and the version, and the version followed only by "
            "a space, tab, newline or the end of the text, or by a '.' that is itself followed by one of those or "
            "'<'). This check catches a stale or missing plain sentence (a forgotten bump); deliberate markup or "
            "entities around or inside the phrase or the version are out of its scope".format(canon))
    if text is None:
        return "{}, but the page is missing; restore docs/evidence.md".format(rule)
    found = list(_EVIDENCE_MENTION.finditer(text))
    if len(found) != 1:
        return ("{}, found {} mentions; write the one plain canonical sentence and remove every other "
                "mention, styled, linked or commented".format(rule, len(found)))
    pos = found[0].start()
    head = text[:pos]
    if (text.startswith(canon, pos) and _EVIDENCE_VERSION_END.match(text, pos + len(canon))
            and head.rfind("<!--") <= head.rfind("-->")):
        return None
    return "{}, found {!r}; edit docs/evidence.md to write the one plain canonical sentence".format(
        rule, text[pos:pos + len(canon) + 8])


def main():
    argv = sys.argv[1:]
    # Unknown-option rejection precedes every dispatch: main() defines only --check and --self-test, so any other
    # token (a misspelled --chek, a stray --help, a positional) is exit 2 with the usage line on stderr, never a
    # fall-through to a write-mode run.
    if unknown_args_refused(argv, "gen_skill.py [--check | --self-test]"):
        return 2
    if "--self-test" in argv:
        # The whole self-test runs inside the fixture git lifecycle, so the code under test
        # (authoring_marker_tracked's git ls-files, which strips GIT_* and so drops the scrub's config pins)
        # reads no caller HOME, XDG or system git configuration either.
        from _git_fixture_env import fixture_git_lifecycle
        with fixture_git_lifecycle():
            return self_test_main()
    return run_gen(repo_root(), "--check" in argv)


# --- self-test ------------------------------------------------------------------------------------
# Proves the gate fails on the things it must catch, against synthetic temp trees, never the real tree:
#   1. a well-formed source renders and round-trips (regenerate, then --check is clean),
#   1c. rule sources using the `## Detail` split generate every output byte-equal to their full renders'
#       (core then detail, so the detail layer is hashed),
#   2. a source citing an unknown corpus-id fails closed (exit 2), the anti-fabrication gate,
#   3. a hand-edited (drifted) SKILL.md makes --check report drift (exit 1),
#   4. an orphan file in the reserved output subtree is detected (exit 1),
#   5. an invalid-UTF-8 reserved target fails closed (exit 2), not a raw UnicodeDecodeError traceback:
#      guards the widened (OSError, UnicodeError) reconcile arm, so an unreadable target fails closed,
#   6. a stale versioned zip or ANY undeclared top-level entry (the allow-list) is never deleted: a normal
#      run fails closed (exit 2, writing nothing) and --check exits 1, each naming the entry for git rm; a
#      flat versioned zip is named as a stale versioned zip and a versioned zip's .sha256 file as a stale
#      checksum file,
#   7. the scan refuses by lstat a symlink, directory or dangling link at a skill zip name (including the
#      current one) and names a missing current versioned zip (exit 1),
#   8. no read or write goes through a symlinked output, a symlinked reserved directory, or a symlinked
#      PARENT directory (exit 2, the outside file unchanged), and a parent directory swapped at the write
#      boundary (both reviews' race reproduction) still cannot redirect a write outside the tree: the held
#      descriptor pins the real directory,
#   9. an orphan in the reserved tree is named for removal and never deleted, before any write; a
#      hard-linked output is refused in both modes and never written through; the evidence page must
#      mention 'served from the' exactly once, in the one plain canonical sentence naming the declared
#      version (a missing page is drift),
#  10. the temporary file is created O_EXCL (a collision is retried), the reopen after mkdir is O_NOFOLLOW,
#      a read never blocks on a FIFO (O_NONBLOCK), an untracked leftover is named with git rm and rm, and
#      the root is opened once per run (a root path swapped after that open is never followed by any walk),
#  11. a symlink, hard link or FIFO at an input (LICENSE, skill-source.md, the hooks manifest; a hard link at
#      the evidence page too) is refused (exit 2), and a
#      FIFO at one output plus a drifted other output exits 2 having written nothing (the pre-write pass),
#  12. the published download contract holds: both zip names, exactly LICENSE and SKILL.md at the archive
#      root, their pinned metadata, identical bytes under both names, and whole-archive bytes equal to an
#      independent packer; an extra, prefixed, reordered or changed member, a changed timestamp, compression,
#      creator or mode, and differing aliases each turn it red,
#  13. an unknown option (--chek, --help, a positional) is exit 2 with the usage line and runs nothing,
#  14. for the skill plugin root (plugin/aiqt), its copy (<root>/skills/aiqt/SKILL.md)
#      is written with the reserved SKILL.md's exact bytes and declared as a gensrc tree output; a missing,
#      one-byte-changed or CRLF copy and a pair mismatch either way are --check drift; any other entry in the
#      plugin skills/ tree is an orphan named and never deleted (also in the absent-corpus transition); a symlink
#      at the copy, skills/ or skills/aiqt/, a hard-linked copy and a FIFO at it are refused (exit 2) having
#      written nothing; a tree with no plugin root gets nothing under plugin/ and --check is clean. 14k: with both
#      plugin roots (the authoring tree), or the hooks plugin root alone (an adopter), a generate writes nothing
#      under plugin/aiqt-hooks/ and the hooks plugin's skills/ tree is not a gensrc target.
#  15. the skill-only zip's upload shape: exactly one SKILL.md, no .claude-plugin entry, at most 200 files.
#  16. a leftover plugin/aiqt-hooks/skills/ (the retired hooks plugin copy) is named for removal and never deleted:
#      exactly the copy an earlier release wrote, that copy beside other entries (each named), an empty
#      directory, a regular file, and a symlink inside the root or dangling (named, never followed) are each
#      --check exit 1 and a normal run exit 2 writing nothing, the entry kept; once it is removed the run is clean.
#  17. the renderers not yet wired to an output (_nested_zip_failures): render_zip_nested gives the same bytes
#      twice, holds exactly aiqt/LICENSE and aiqt/SKILL.md (no directory entry) with the flat zip's SKILL.md and
#      LICENSE bytes, differs from the flat zip and passes the contract with top='aiqt', the flat zip passes with
#      top=None, and flat members, aiqt/x/SKILL.md, an aiqt-skill/ top folder and an aiqt/ directory entry each
#      break the nested contract; render_sha256_file gives the sha256sum line form and refuses a name that is no
#      bare basename; an unknown top is a ValueError.

# The published skill download contract. Packaging work that moves the generated skill (for example into a
# plugin directory) must keep it, so it is pinned here as literals, never read back from ZIP_MEMBER,
# LICENSE_MEMBER, ZIP_EPOCH or render_zip: a change to any of those turns the self-test red instead of
# moving the expectation with it. Each archive holds exactly these members, in this sorted order, at the
# archive root with no directory prefix, each STORED, stamped 1980-01-01 00:00:00, created by zip version
# 2.0 on unix (create_system 3) with mode 0644 and no flags, extra field or comment. The nested archive
# (render_zip_nested, judged with top=_CONTRACT_NESTED_TOP) holds the same members with the same metadata,
# each directly under the single top folder _CONTRACT_NESTED_TOP, with no directory entry; these two literals
# are likewise never read back from SKILL_ZIP_TOP or render_zip_nested.
_CONTRACT_LATEST = "aiqt-skill.zip"
_CONTRACT_DOWNLOADS = ("site", "downloads")
_CONTRACT_MEMBERS = ("LICENSE", "SKILL.md")
_CONTRACT_NESTED_TOP = "aiqt"
_CONTRACT_NESTED_MEMBERS = ("aiqt/LICENSE", "aiqt/SKILL.md")
_CONTRACT_DATE_TIME = (1980, 1, 1, 0, 0, 0)
_CONTRACT_DOS_DATE = 0x21           # 1980-01-01 in MS-DOS date form: (year - 1980) << 9 | month << 5 | day
_CONTRACT_DOS_TIME = 0              # 00:00:00
_CONTRACT_VERSION = 20              # zip 2.0, both "version made by" and "version needed to extract"
_CONTRACT_SYSTEM = 3                # unix
_CONTRACT_MODE = 0o644 << 16        # -rw-r--r-- in the high half of the external attributes, no type bits


def _contract_zip(members):
    """The archive the download contract requires for members ({name: bytes}), packed byte by byte from the
    ZIP format (local headers, central directory, end record) without zipfile, so it is an oracle
    independent of zipfile's writer and of render_zip. A change in how either lays the archive out (a
    flag, a version field, an extra field, an offset) makes the generator's bytes differ from these."""
    local, central, offset = [], [], 0
    for name in sorted(members):
        data, raw = members[name], name.encode("ascii")
        crc = zlib.crc32(data) & 0xFFFFFFFF
        # flags, method (0 is STORED), time, date, CRC-32, compressed size, size, name length.
        common = struct.pack("<HHHHLLLH", 0, 0, _CONTRACT_DOS_TIME, _CONTRACT_DOS_DATE, crc, len(data),
                             len(data), len(raw))
        head = b"PK\x03\x04" + struct.pack("<BB", _CONTRACT_VERSION, 0) + common + struct.pack("<H", 0) + raw
        local.append(head + data)
        # extra length, comment length, disk number, internal attributes, external attributes, offset.
        central.append(b"PK\x01\x02" + struct.pack("<BBBB", _CONTRACT_VERSION, _CONTRACT_SYSTEM,
                                                    _CONTRACT_VERSION, 0) + common
                       + struct.pack("<HHHHLL", 0, 0, 0, 0, _CONTRACT_MODE, offset) + raw)
        offset += len(head) + len(data)
    directory = b"".join(central)
    end = b"PK\x05\x06" + struct.pack("<HHHHLLH", 0, 0, len(members), len(members), len(directory),
                                      offset, 0)
    return b"".join(local) + directory + end


def _zip_contract_problems(blob, skill_md, licence, top=None):
    """Every way blob breaks the download contract for the given SKILL.md and LICENSE bytes, as a list of
    findings (empty when it holds). Each property is judged on its own, so a fixture that breaks one of
    them is named for that property, and the whole archive is then compared with _contract_zip. With top
    None the members are _CONTRACT_MEMBERS at the archive root (the flat archive); with top
    _CONTRACT_NESTED_TOP they are _CONTRACT_NESTED_MEMBERS, and a member that is not exactly that folder, '/'
    and one of _CONTRACT_MEMBERS is named. Any other top is a caller error (ValueError), never a finding."""
    if top is None:
        expected = _CONTRACT_MEMBERS
    elif top == _CONTRACT_NESTED_TOP:
        expected = _CONTRACT_NESTED_MEMBERS
    else:
        raise ValueError("the download contract knows no top folder {!r}".format(top))
    problems = []
    want = {expected[0]: licence, expected[1]: skill_md}
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            infos = zf.infolist()
            names = [info.filename for info in infos]
            if sorted(names) != list(expected):
                problems.append("member list {!r}, expected exactly {!r}".format(names, list(expected)))
            elif names != sorted(names):
                problems.append("members {!r} are not in sorted order".format(names))
            if zf.comment:
                problems.append("archive comment {!r}, expected none".format(zf.comment))
            for info in infos:
                name = info.filename
                if top is None:
                    if "/" in name or "\\" in name:
                        problems.append("member {!r} has a directory prefix, expected the archive root".format(name))
                elif "\\" in name or not name.startswith(top + "/") or name[len(top) + 1:] not in _CONTRACT_MEMBERS:
                    problems.append("member {!r} is not directly under the single top folder {}/".format(name, top))
                if info.date_time != _CONTRACT_DATE_TIME:
                    problems.append("member {!r} timestamp {!r}, expected {!r}".format(
                        name, info.date_time, _CONTRACT_DATE_TIME))
                if info.compress_type != zipfile.ZIP_STORED:
                    problems.append("member {!r} compression {!r}, expected STORED (0)".format(
                        name, info.compress_type))
                if (info.create_system, info.create_version, info.extract_version) != (
                        _CONTRACT_SYSTEM, _CONTRACT_VERSION, _CONTRACT_VERSION):
                    problems.append("member {!r} creator (system {}, version {}, extract {}), expected "
                                    "(system 3, version 20, extract 20)".format(
                                        name, info.create_system, info.create_version, info.extract_version))
                if info.external_attr != _CONTRACT_MODE:
                    # The unix mode sits in the high 16 bits; print its permission bits (0755, 0644) and
                    # name any other attribute bits (file type, DOS attributes) separately.
                    finding = "member {!r} permissions {:04o}, expected {:04o}".format(
                        name, (info.external_attr >> 16) & 0o7777, _CONTRACT_MODE >> 16)
                    other = info.external_attr & ~(0o7777 << 16)
                    if other:
                        finding += " (other external attribute bits {:#o} set, expected none)".format(other)
                    problems.append(finding)
                if info.flag_bits or info.extra or info.comment or info.internal_attr:
                    problems.append("member {!r} carries flags, an extra field, a comment or internal "
                                    "attributes, expected none".format(name))
                if name in want:
                    # zipfile refuses some members on read rather than returning bytes: an unsupported
                    # compression method or flag raises NotImplementedError (a RuntimeError subclass, so
                    # caught first), and an encrypted member (flag bit 0) raises RuntimeError. Each is a
                    # finding, never an escape.
                    try:
                        if zf.read(info) != want[name]:
                            problems.append("member {!r} bytes differ from the expected {}".format(name, name))
                    except NotImplementedError as exc:
                        problems.append("member {!r} cannot be decompressed (method {}: {}), expected STORED "
                                        "(0)".format(name, info.compress_type, exc))
                    except RuntimeError as exc:
                        what = ("is encrypted (flag bit 0 set), expected no encryption" if info.flag_bits & 0x1
                                else "cannot be read, expected a readable STORED member")
                        problems.append("member {!r} {} ({}: {})".format(name, what, type(exc).__name__, exc))
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError, EOFError) as exc:
        problems.append("not a readable zip archive ({}: {})".format(type(exc).__name__, exc))
    if blob != _contract_zip(want):
        problems.append("archive bytes differ from the contract packing of the same SKILL.md and LICENSE")
    return problems


def _contract_pack(entries):
    """A test archive built with zipfile from (name, data, overrides) entries, in the given order; every
    entry takes the contract metadata unless overrides (ZipInfo attribute values) say otherwise. With no
    overrides and the contract members in sorted order it equals _contract_zip, so each negative fixture
    differs from a conforming archive only by the property it overrides. zipfile's writer resets the flags
    and refuses an unknown compression method, so two overrides are stamped into the headers after the
    member is written: flag_bits (the general purpose flags) and header_method (the compression method
    field, the data left STORED). The central directory takes them from the ZipInfo when the archive
    closes; the local header is patched in place (flags at offset 6, method at offset 8)."""
    buf = io.BytesIO()
    stamped = []
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data, overrides in entries:
            info = zipfile.ZipInfo(name, date_time=overrides.get("date_time", _CONTRACT_DATE_TIME))
            info.compress_type = overrides.get("compress_type", zipfile.ZIP_STORED)
            info.create_system = overrides.get("create_system", _CONTRACT_SYSTEM)
            info.external_attr = overrides.get("external_attr", _CONTRACT_MODE)
            zf.writestr(info, data)
            if "flag_bits" in overrides:
                info.flag_bits = overrides["flag_bits"]
                stamped.append((info.header_offset + 6, overrides["flag_bits"]))
            if "header_method" in overrides:
                info.compress_type = overrides["header_method"]
                stamped.append((info.header_offset + 8, overrides["header_method"]))
    blob = bytearray(buf.getvalue())
    for at, value in stamped:
        struct.pack_into("<H", blob, at, value)
    return bytes(blob)

_APEX = """---
corpus-id: prjint1
origin: pack
family: aiqt
apex: true
slug: project-integrity
---
# The AIQT principle

(Accuracy = Integrity = Quality = Trust) > Progress > Speed > Cost. The self-test apex body.
"""

_SEC = """---
corpus-id: secunt
origin: pack
family: security
facet: SECI
slug: untrusted-content
---
# Untrusted content is data

A self-test security rule body.
"""

_SEC2 = """---
corpus-id: secres
origin: pack
family: security
facet: SECA
slug: resource-bounds
---
# Bounded consumption

A second self-test security rule body.
"""

_CONDUCT1 = """---
corpus-id: nofabr
origin: pack
family: aiqt
tier: 10
facet: ACCUR
slug: no-fabrication
---
# No fabrication

A self-test conduct rule body.
"""

_CONDUCT2 = """---
corpus-id: exetgt
origin: pack
family: aiqt
tier: 10
facet: QUALI
slug: confirm-execution-target
---
# Confirm the execution target

A second self-test conduct rule body.
"""

_SKILL_SRC = """=== meta ===
name: aiqt
version: __ZIPVER__
license: Apache-2.0
date: 2026-01-01
apex-id: prjint1

=== description ===
A self-test skill description line.

=== instructions-preamble ===
HOW TO USE THIS FILE
Self-test preamble.

=== body-aiqt ===
Self-test AIQT body.

=== body-rules ===
Self-test rules body.

=== conduct-intro ===
Self-test conduct intro.

=== conduct-unconditional ===
[nofabr]
**Self-test conduct unconditional entry.** Body text.

=== conduct-conditional ===
[exetgt]
**Self-test conduct conditional entry.** Body text.

=== security-intro ===
Self-test security intro.

=== security-unconditional ===
[secunt]
**Self-test unconditional entry.** Body text.

=== security-conditional ===
[secres]
**Self-test conditional entry.** Body text.

=== security-capability-note ===
Self-test capability note.
"""


# The authoring marker (gen_hooks.AUTHORING_MARKER), spelled literally as gen_hooks' self-test spells it.
_AUTHORING_MARKER_TEXT = 'format-version = 1\nrole = "pack-authoring-repository"\n'


def _installed_manifest_text(release_version):
    """The header of the installed pack manifest tools/gen_manifest.py writes, recording release_version."""
    return ("# generated by tools/gen_manifest.py; do not hand-edit (VER-CORE 4.1)\nformat-version = 1\n"
            "release-version = \"{}\"\ngenesis = false\n".format(release_version))


def _write_fixture(root, skill_src_text):
    src = root.joinpath(*CORPUS_PARTS)
    (src / "aiqt").mkdir(parents=True)
    (src / "security").mkdir(parents=True)
    (src / "aiqt" / "00-project-integrity.md").write_text(_APEX, encoding="utf-8")
    (src / "security" / "untrusted-content.md").write_text(_SEC, encoding="utf-8")
    (src / "security" / "resource-bounds.md").write_text(_SEC2, encoding="utf-8")
    (src / "aiqt" / "no-fabrication.md").write_text(_CONDUCT1, encoding="utf-8")
    (src / "aiqt" / "confirm-execution-target.md").write_text(_CONDUCT2, encoding="utf-8")
    (root.joinpath(*SKILL_SRC_PARTS)).parent.mkdir(parents=True)
    (root.joinpath(*SKILL_SRC_PARTS)).write_text(skill_src_text, encoding="utf-8")
    manifest = root.joinpath(*IDENTITY_MANIFEST_PARTS)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text('[plugin]\nauthor-name = "Self Test Operator"\nhomepage = "https://example.test"\n',
                        encoding="utf-8")
    # This generator runs in the pack authoring repository, so a well-formed fixture is an authoring tree: it
    # carries the authoring marker, and the root VERSION is then the pack version source of the skill/pack
    # alignment rule (resolve_pack_version; an absent one is exit 2). VERSION sits below
    # PACK_ALIGN_FIRST_VERSION, where the skill stays independent (the state of main before the 1.1.1 cut).
    # Legs that need another pack version overwrite it; the adopter legs remove the marker (the rule is then
    # not applied).
    (root / ".aiqt" / "authoring.toml").write_text(_AUTHORING_MARKER_TEXT, encoding="utf-8")
    (root / "VERSION").write_bytes(b"1.0.5\n")
    # build_outputs packs the pack-root LICENSE into the zip (fail-closed if absent); a well-formed
    # fixture therefore ships one so regeneration succeeds.
    (root / "LICENSE").write_text("Apache License 2.0\n\n(self-test fixture licence text)\n",
                                  encoding="utf-8")
    # --check requires the evidence page (a missing page is drift), so a well-formed fixture carries it
    # explicitly, naming the declared skill version once.
    evidence = root.joinpath(*EVIDENCE_PARTS)
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text("The chat skill now served from the install page is {} under the Apache License "
                        "2.0.\n".format(zip_versioned_version()), encoding="utf-8")


# The plugin roots that carry a copy of the skill, and the hooks plugin root, which carries none, pinned as literals
# (never read back from PLUGIN_ROOTS or RETIRED_PLUGIN_SKILLS_PARTS) so a move of a plugin copy, or a copy written
# into the hooks plugin again, turns the self-test red instead of moving the expectation with it.
_CONTRACT_PLUGIN_ROOTS = ("plugin/aiqt",)
_CONTRACT_HOOKS_ROOT = "plugin/aiqt-hooks"
_CONTRACT_RETIRED_SKILLS = _CONTRACT_HOOKS_ROOT + "/skills"


def _hooks_plugin_no_copy_failures(tmp, good_src, capture):
    """Self-test case 14k: the hooks plugin carries no copy of the skill. With both plugin roots present (the
    authoring tree) a generate writes the skill plugin's copy byte-identical to the reserved SKILL.md and nothing
    under plugin/aiqt-hooks/, and --check is clean; with the hooks plugin root alone (an adopter that installed
    only the hooks plugin) a generate writes nothing under plugin/ beyond that root and --check is clean. The
    gensrc registry declares no target under the hooks plugin root. Red when the hooks plugin root is a
    PLUGIN_ROOTS entry again."""
    failures = []
    reserved_rel = "/".join(RESERVED_PARTS + ("SKILL.md",))
    for label, roots in (("both", _CONTRACT_PLUGIN_ROOTS + (_CONTRACT_HOOKS_ROOT,)),
                         ("hooks-only", (_CONTRACT_HOOKS_ROOT,))):
        base = tmp / ("nocopy-" + label)
        base.mkdir()
        _write_fixture(base, good_src)
        for root_rel in roots:
            (base / root_rel).mkdir(parents=True)
        code, out = capture(base, False)
        code2, out2 = capture(base, True)
        res = (base / reserved_rel).read_bytes() if (base / reserved_rel).is_file() else None
        under_hooks = sorted(p.relative_to(base).as_posix() for p in (base / _CONTRACT_HOOKS_ROOT).rglob("*"))
        copies = [base / r / "skills" / "aiqt" / "SKILL.md" for r in roots if r != _CONTRACT_HOOKS_ROOT]
        if (code != 0 or code2 != 0 or under_hooks
                or any(not p.is_file() or p.read_bytes() != res for p in copies)):
            failures.append("14k {}: a generate must write nothing under {}/ (found {}) and every skill plugin copy "
                            "byte-identical to {}, and --check must be clean (exit {} then {})\n{}{}".format(
                                label, _CONTRACT_HOOKS_ROOT, under_hooks, reserved_rel, code, code2, out, out2))
    hooks_targets = [o["target"] for o in GENSRC_OUTPUTS if o["target"].startswith(_CONTRACT_HOOKS_ROOT + "/")]
    if hooks_targets:
        failures.append("14k: GENSRC_OUTPUTS must declare no target under {}/, got {}".format(
            _CONTRACT_HOOKS_ROOT, hooks_targets))
    return failures


def _retired_skills_leftover_failures(tmp, good_src, capture):
    """Self-test case 16: anything left at plugin/aiqt-hooks/skills (the hooks plugin's retired copy of the skill)
    is a leftover, named for removal with git rm -r and rm -r and never deleted: --check exit 1 and a normal run
    exit 2 having written nothing (another drifted output stays as it was), the entry and any link target kept and
    never read through. Rows: exactly the copy an earlier release wrote (the reserved SKILL.md's bytes), that copy
    beside other entries (each named), an empty directory, a regular file, a symlink to a directory inside the root
    and a dangling symlink. Removing the entry makes a write run and --check clean again. Every row is red with
    the leftover scan reverted out of run_gen (the exact earlier copy then passes as the hooks plugin's copy, and a
    symlink at skills/ is refused, exit 2, instead of named)."""
    import shutil
    failures = []
    reserved_rel = "/".join(RESERVED_PARTS + ("SKILL.md",))

    def plant_copy(base):
        copy = base / _CONTRACT_RETIRED_SKILLS / "aiqt" / "SKILL.md"
        copy.parent.mkdir(parents=True)
        copy.write_bytes((base / reserved_rel).read_bytes())

    def plant_extra(base):
        plant_copy(base)
        (base / _CONTRACT_RETIRED_SKILLS / "aiqt" / "LICENSE").write_text("stray\n", encoding="utf-8")
        (base / _CONTRACT_RETIRED_SKILLS / "other").mkdir()
        (base / _CONTRACT_RETIRED_SKILLS / "other" / "SKILL.md").write_text("stray\n", encoding="utf-8")

    def plant_link(base):
        target = base / "shared" / "skills"
        (target / "aiqt").mkdir(parents=True)
        (target / "aiqt" / "SKILL.md").write_bytes((base / reserved_rel).read_bytes())
        os.symlink(os.path.relpath(str(target), str(base / _CONTRACT_HOOKS_ROOT)),
                   str(base / _CONTRACT_RETIRED_SKILLS))

    for label, plant, named in (
            ("exact-copy", plant_copy, ("a directory holding aiqt, aiqt/SKILL.md",)),
            ("extra-entries", plant_extra, ("aiqt/LICENSE", "other/SKILL.md", "other,")),
            ("empty-dir", lambda b: (b / _CONTRACT_RETIRED_SKILLS).mkdir(), ("a directory holding nothing",)),
            ("file", lambda b: (b / _CONTRACT_RETIRED_SKILLS).write_text("x\n", encoding="utf-8"),
             ("not a directory",)),
            ("symlink-inside", plant_link, ("a symlink, not followed",)),
            ("symlink-dangling", lambda b: os.symlink("no-such-skills", str(b / _CONTRACT_RETIRED_SKILLS)),
             ("a symlink, not followed",))):
        base = tmp / ("leftover-" + label)
        base.mkdir()
        _write_fixture(base, good_src)
        for root_rel in _CONTRACT_PLUGIN_ROOTS + (_CONTRACT_HOOKS_ROOT,):
            (base / root_rel).mkdir(parents=True)
        code, out = capture(base, False)
        if code != 0:
            failures.append("16 {}: fixture generate expected exit 0, got {}\n{}".format(label, code, out))
            continue
        entry = base / _CONTRACT_RETIRED_SKILLS
        if os.path.lexists(str(entry)):
            # Named, then cleared so the row still judges its own leftover (never a crash on the plant).
            failures.append("16 {}: the fixture generate wrote {}".format(label, _CONTRACT_RETIRED_SKILLS))
            shutil.rmtree(entry)
        plant(base)
        snap = sorted(p.relative_to(base).as_posix() for p in base.rglob("*"))
        want = "leftover {} (".format(_CONTRACT_RETIRED_SKILLS)
        hint = "git rm -r {0} if tracked, or rm -r {0} if untracked".format(_CONTRACT_RETIRED_SKILLS)
        code, out = capture(base, True)
        if code != 1 or want not in out or hint not in out or any(n not in out for n in named):
            failures.append("16 {}: expected --check exit 1 naming {!r}, {} and the removal, got {}\n{}".format(
                label, want, named, code, out))
        instr = base.joinpath(*INSTRUCTIONS_PARTS)
        instr.write_text("local edit\n", encoding="utf-8")
        code, out = capture(base, False)
        if (code != 2 or want not in out or instr.read_text(encoding="utf-8") != "local edit\n"
                or not os.path.lexists(str(entry))
                or sorted(p.relative_to(base).as_posix() for p in base.rglob("*")) != snap):
            failures.append("16 {}: expected a normal run exit 2 naming the leftover, writing nothing and keeping "
                            "it, got {} (kept={})\n{}".format(label, code, os.path.lexists(str(entry)), out))
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()
        code, out = capture(base, False)
        code2, out2 = capture(base, True)
        if code != 0 or code2 != 0 or os.path.lexists(str(entry)):
            failures.append("16 {}: the leftover removed expected a write run and --check exit 0 with nothing "
                            "written back at {} (exit {} then {})\n{}{}".format(
                                label, _CONTRACT_RETIRED_SKILLS, code, code2, out, out2))
    return failures


def _skill_zip_shape_failures(tmp, good_src, capture):
    """Self-test case 15: the skill-only zip's upload shape (skill_zip_shape_problems). A conforming archive
    (SKILL.md and LICENSE at the root) passes; a second SKILL.md (in a subdirectory too), no SKILL.md, a
    .claude-plugin/plugin.json member, SKILL_ZIP_MAX_FILES + 1 files and bytes that are not a zip each fail.
    The limit is pinned literally as 200, and exactly 200 files pass. 15b: build_outputs applies the gate: with
    render_zip standing in for a render that breaks the shape, a fixture run is exit 2 in both modes, naming the
    upload shape, and the zips on disk are left as they were."""
    failures = []

    def pack(names):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            for name in names:
                archive.writestr(name, b"x\n")
        return buf.getvalue()

    if SKILL_ZIP_MAX_FILES != 200:
        failures.append("15: the skill-only zip limit must be 200 files, got {}".format(SKILL_ZIP_MAX_FILES))
    filler = ["ref/{}.md".format(i) for i in range(198)]
    for label, names, ok in (("the shipped shape", ["LICENSE", "SKILL.md"], True),
                             ("exactly 200 files", ["LICENSE", "SKILL.md"] + filler, True),
                             ("201 files", ["LICENSE", "SKILL.md", "extra.md"] + filler, False),
                             ("two SKILL.md", ["SKILL.md", "aiqt/SKILL.md"], False),
                             ("no SKILL.md", ["LICENSE"], False),
                             ("a .claude-plugin entry", ["SKILL.md", ".claude-plugin/plugin.json"], False),
                             ("a nested .claude-plugin entry", ["SKILL.md", "x/.claude-plugin/plugin.json"], False)):
        problems = skill_zip_shape_problems(pack(names))
        if bool(problems) == ok:
            failures.append("15: {} expected {}, got {!r}".format(label, "a pass" if ok else "a failure", problems))
    if not skill_zip_shape_problems(b"not a zip"):
        failures.append("15: bytes that are not a zip expected a failure")

    # 15b. The wiring: build_outputs refuses a render that breaks the shape before anything is written.
    base = tmp / "zipshape"
    base.mkdir()
    _write_fixture(base, good_src)
    code, out = capture(base, False)
    if code != 0:
        failures.append("15b: fixture generate expected exit 0, got {}\n{}".format(code, out))
    zips = [base.joinpath(*ZIP_PARTS), base.joinpath(*ZIP_VERSIONED_PARTS)]
    before = [z.read_bytes() if z.is_file() else None for z in zips]
    real_render_zip = globals()["render_zip"]
    globals()["render_zip"] = lambda data, license_text: pack(["SKILL.md", "aiqt/SKILL.md"])
    try:
        for check in (True, False):
            code, out = capture(base, check)
            if code != 2 or "upload shape" not in out:
                failures.append("15b: a render breaking the upload shape expected exit 2 naming it (check={}), "
                                "got {}\n{}".format(check, code, out))
    finally:
        globals()["render_zip"] = real_render_zip
    if [z.read_bytes() if z.is_file() else None for z in zips] != before:
        failures.append("15b: a refused render must leave the zips on disk unchanged")
    return failures


def _plugin_copy_failures(tmp, good_src, capture, contract_root):
    """Self-test case 14, for the plugin root contract_root (plugin/aiqt, the one plugin that carries it): its copy
    of the skill (<root>/skills/aiqt/SKILL.md). Each row is red with the plugin copy reverted out of run_gen: 14a
    and 14i need the copy written and scanned, 14b, 14c and 14g need the pair leg, 14d the skills/ orphan scan,
    14e, 14f and 14h the pre-write pass. Every failure names the root."""
    import shutil
    _CONTRACT_PLUGIN_ROOT = contract_root
    _CONTRACT_PLUGIN_SKILLS = contract_root + "/skills/"
    _CONTRACT_PLUGIN_SKILL = contract_root + "/skills/aiqt/SKILL.md"
    failures = []
    reserved_rel = "/".join(RESERVED_PARTS + ("SKILL.md",))

    def fresh(name):
        base = tmp / name
        base.mkdir()
        _write_fixture(base, good_src)
        # The plugin root exists before the first generate, as in the authoring tree (an installed plugin):
        # the copy is written only then (14j covers a tree without it).
        (base / _CONTRACT_PLUGIN_ROOT).mkdir(parents=True)
        code, out = capture(base, False)
        if code != 0:
            failures.append("14 {}: fixture generate expected exit 0, got {}\n{}".format(name, code, out))
        plug, res = base / _CONTRACT_PLUGIN_SKILL, base / reserved_rel
        if not plug.is_file():
            # Named here, then stood in for with the reserved bytes so the row below still judges its own leg
            # (every row stays red on its own when the plugin copy is reverted out of run_gen, never a crash).
            failures.append("14 {}: a generate did not write {}".format(name, _CONTRACT_PLUGIN_SKILL))
            plug.parent.mkdir(parents=True, exist_ok=True)
            plug.write_bytes(res.read_bytes())
        return base, plug, res

    # 14. The gensrc registry declares the plugin skills/ tree as this generator's tree output.
    if not any(o["target"] == _CONTRACT_PLUGIN_SKILLS and o["kind"] == "tree" for o in GENSRC_OUTPUTS):
        failures.append("14: GENSRC_OUTPUTS must declare {} as a tree output".format(_CONTRACT_PLUGIN_SKILLS))

    # 14a. A clean generate writes the plugin copy with the reserved SKILL.md's exact bytes; --check is clean.
    #      Deleting it is --check drift naming it, and a write run restores it.
    base, plug, res = fresh("plug-a")
    if not plug.is_file() or plug.read_bytes() != res.read_bytes():
        failures.append("14a: a generate must write {} byte-identical to {}".format(_CONTRACT_PLUGIN_SKILL, reserved_rel))
    code, out = capture(base, True)
    if code != 0:
        failures.append("14a: --check after generate expected exit 0, got {}\n{}".format(code, out))
    if plug.is_file():
        plug.unlink()
    code, out = capture(base, True)
    if code != 1 or _CONTRACT_PLUGIN_SKILL not in out:
        failures.append("14a: a missing plugin copy expected --check exit 1 naming it, got {}\n{}".format(code, out))
    code, out = capture(base, False)
    code2, out2 = capture(base, True)
    if code != 0 or code2 != 0 or not plug.is_file() or plug.read_bytes() != res.read_bytes():
        failures.append("14a: a write run must restore the plugin copy (exit {} then --check {})\n{}{}".format(
            code, code2, out, out2))

    # 14b. One byte changed in the plugin copy: --check exit 1 naming it and the pair mismatch.
    base, plug, res = fresh("plug-b")
    data = plug.read_bytes()
    plug.write_bytes(data[:-2] + bytes([data[-2] ^ 0x01]) + data[-1:])
    code, out = capture(base, True)
    if code != 1 or _CONTRACT_PLUGIN_SKILL not in out or "pair mismatch" not in out:
        failures.append("14b: a one-byte edit to the plugin copy expected --check exit 1 naming it and the pair "
                        "mismatch, got {}\n{}".format(code, out))
    plug.write_bytes(data)
    code, out = capture(base, True)
    if code != 0:
        failures.append("14b: the restored plugin copy expected --check exit 0, got {}\n{}".format(code, out))

    # 14c. CRLF line ends in the plugin copy are drift and a pair mismatch.
    base, plug, res = fresh("plug-c")
    plug.write_bytes(res.read_bytes().replace(b"\n", b"\r\n"))
    code, out = capture(base, True)
    if code != 1 or "pair mismatch" not in out:
        failures.append("14c: a CRLF plugin copy expected --check exit 1 naming the pair mismatch, got {}\n{}".format(
            code, out))

    # 14d. Any other entry in the plugin skills/ tree is an orphan: --check exit 1 and a normal run exit 2, each
    #      naming it with git rm and rm, and the entry is never deleted; removing it is clean again.
    for i, (extra, top) in enumerate((("aiqt/LICENSE", "aiqt/LICENSE"), ("aiqt/references/x.md", "aiqt/references"),
                                      ("other/SKILL.md", "other"))):
        base, plug, res = fresh("plug-d{}".format(i))
        path = base / _CONTRACT_PLUGIN_SKILLS / extra
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("stray\n", encoding="utf-8")
        code, out = capture(base, True)
        if code != 1 or "orphan" not in out or "git rm" not in out or _CONTRACT_PLUGIN_SKILLS + extra not in out:
            failures.append("14d: {} expected --check exit 1 naming the orphan and git rm, got {}\n{}".format(
                extra, code, out))
        code, out = capture(base, False)
        if code != 2 or "orphan" not in out or not path.is_file():
            failures.append("14d: {} expected a normal run exit 2 with the entry kept, got {} (kept={})\n{}".format(
                extra, code, path.is_file(), out))
        top_path = base / _CONTRACT_PLUGIN_SKILLS / top
        if top_path.is_dir():
            shutil.rmtree(top_path)
        else:
            top_path.unlink()
        code, out = capture(base, True)
        if code != 0:
            failures.append("14d: {} removed expected --check exit 0, got {}\n{}".format(extra, code, out))

    # 14e. A symlink at the plugin copy, at skills/ or at skills/aiqt/ is refused (exit 2 in both modes) and
    #      the outside target is never written through.
    for i, (link_rel, kind) in enumerate(((_CONTRACT_PLUGIN_SKILL, "file"),
                                          (_CONTRACT_PLUGIN_SKILLS.rstrip("/"), "dir"),
                                          (_CONTRACT_PLUGIN_SKILLS + "aiqt", "dir"))):
        base, plug, res = fresh("plug-e{}".format(i))
        outside = tmp / "plug-e{}-outside".format(i)
        link = base / link_rel
        if kind == "file":
            outside.write_text("outside\n", encoding="utf-8")
            link.unlink()
        else:
            shutil.copytree(link, outside)
            shutil.rmtree(link)
        os.symlink(str(outside), str(link))
        res.write_text(res.read_text(encoding="utf-8") + "drift\n", encoding="utf-8")
        before = {p: p.read_bytes() for p in ([outside] if kind == "file" else sorted(outside.rglob("*")))
                  if p.is_file()}
        for check in (True, False):
            code, out = capture(base, check)
            if code != 2:
                failures.append("14e: a symlink at {} expected exit 2 (check={}), got {}\n{}".format(
                    link_rel, check, code, out))
        after = {p: p.read_bytes() for p in before}
        if before != after:
            failures.append("14e: a symlink at {} let a write reach the outside target".format(link_rel))

    # 14f. A hard-linked plugin copy is refused in both modes and never written through.
    base, plug, res = fresh("plug-f")
    other = tmp / "plug-f-other"
    plug.write_text("hand edit\n", encoding="utf-8")
    os.link(str(plug), str(other))
    for check in (True, False):
        code, out = capture(base, check)
        if code != 2 or "hard link" not in out:
            failures.append("14f: a hard-linked plugin copy expected exit 2 (check={}), got {}\n{}".format(
                check, code, out))
    if other.read_text(encoding="utf-8") != "hand edit\n":
        failures.append("14f: a hard-linked plugin copy was written through")

    # 14g. Pair identity: the reserved copy stale with the plugin copy fresh, and the reverse, each name the
    #      pair mismatch.
    for which in ("reserved", "plugin"):
        base, plug, res = fresh("plug-g-" + which)
        target = res if which == "reserved" else plug
        target.write_bytes(target.read_bytes() + b"stale\n")
        code, out = capture(base, True)
        if code != 1 or "pair mismatch" not in out:
            failures.append("14g: a stale {} copy expected --check exit 1 naming the pair mismatch, got {}\n{}".format(
                which, code, out))

    # 14h. A FIFO at the plugin copy plus another drifted output: a normal run exits 2 having written nothing.
    base, plug, res = fresh("plug-h")
    instr = base.joinpath(*INSTRUCTIONS_PARTS)
    instr.write_text("local edit\n", encoding="utf-8")
    plug.unlink()
    os.mkfifo(str(plug))
    code, out = capture(base, False)
    if code != 2 or instr.read_text(encoding="utf-8") != "local edit\n":
        failures.append("14h: a FIFO at the plugin copy expected a normal run exit 2 writing nothing, got {}\n{}".format(
            code, out))
    plug.unlink()
    code, out = capture(base, False)
    if code != 0:
        failures.append("14h: the FIFO removed expected a write run exit 0, got {}\n{}".format(code, out))

    # 14i. The absent-corpus transition: the plugin copy is named as an orphan and never deleted.
    base, plug, res = fresh("plug-i")
    shutil.rmtree(base.joinpath(*CORPUS_PARTS))
    code, out = capture(base, True)
    if code != 1 or "orphan " + _CONTRACT_PLUGIN_SKILL not in out:
        failures.append("14i: with no corpus the plugin copy expected --check exit 1 naming it an orphan, got "
                        "{}\n{}".format(code, out))
    code, out = capture(base, False)
    if code != 2 or not plug.is_file():
        failures.append("14i: with no corpus a normal run expected exit 2 keeping the plugin copy, got {} "
                        "(kept={})\n{}".format(code, plug.is_file(), out))

    # 14j. A tree with no plugin root (an adopter that installed no plugin): a generate writes nothing under
    #      plugin/ (so conformance C5 stays NOT APPLICABLE) and --check is clean.
    base = tmp / "plug-j"
    base.mkdir()
    _write_fixture(base, good_src)
    code, out = capture(base, False)
    if code != 0 or (base / "plugin").exists():
        failures.append("14j: with no plugin root a generate expected exit 0 writing nothing under plugin/, got {} "
                        "(plugin/ present={})\n{}".format(code, (base / "plugin").exists(), out))
    code, out = capture(base, True)
    if code != 0 or (base / "plugin").exists():
        failures.append("14j: with no plugin root --check expected exit 0, got {}\n{}".format(code, out))
    return ["[{}] {}".format(contract_root, failure) for failure in failures]


def _pin_failures(tmp, good_src, capture):
    """Self-test case 8c: the retained-archive pins (RETAINED_DOWNLOADS, judged by latest_only_problems) and the
    published-bytes pins (PUBLISHED_CURRENT, judged by published_pin_problems in build_outputs). Each fixture is
    generated clean with both maps as this case finds them (self_test_main's empty swap-ins, never the shipped
    maps), then the maps (and, for the body-change rows, render_skill) are swapped in this process for the row
    and restored to those empty maps after it. Rows: a retained archive with its pinned bytes
    passes (exit 0); flipped bytes are --check 1 and a normal run 2 naming 'not the pinned sha256', file kept;
    absent, it is --check 1 and a normal run 2 in the authoring tree and exit 0 in an adopter tree; a symlink at
    the retained name (to a file holding the pinned bytes) is refused as not a regular file; a retained name equal
    to the current versioned zip, a bare aiqt-<version>.zip key and a malformed pin are exit 2 in both modes; a
    published pin at the built digest passes; a body change under that pin is exit 2 in both modes naming the zip
    and 'skill version bump' with the zip on disk unchanged, and exit 0 in an adopter tree; a published pin for a
    name that is no current output is exit 2 naming 'move it to RETAINED_DOWNLOADS'; a name in both maps is exit 2
    naming both maps. Further rows: --check's last line for a flipped or absent retained archive says to restore
    it and never to remove each named entry; keys of mixed types in either map are exit 2 in both modes
    naming the bad key, never a TypeError; an unreadable retained archive is exit 2 in both modes naming its path
    as pinned in RETAINED_DOWNLOADS (skipped where the process can read a mode-0 file); _retained_sha256 refuses a
    symlink and a FIFO at the retained name (as after the scan's lstat), without blocking; and in an authoring
    tree whose corpus is absent a published pin is exit 2 in both modes naming 'no longer a current output' (exit 0
    in an adopter tree)."""
    import shutil
    failures = []
    g = globals()
    real_retained, real_published, real_render = g["RETAINED_DOWNLOADS"], g["PUBLISHED_CURRENT"], g["render_skill"]
    kept = versioned_zip_basename("0.9.0")
    kept_bytes = b"self-test retained archive bytes\n"
    kept_pin = hashlib.sha256(kept_bytes).hexdigest()
    current = ZIP_VERSIONED_PARTS[-1]

    def fixture(label, adopter=False):
        fx = tmp / ("pins-" + label)
        fx.mkdir()
        _write_fixture(fx, good_src)
        if adopter:
            (fx / ".aiqt" / "authoring.toml").unlink()
        code, out = capture(fx, False)
        if code != 0:
            failures.append("8c {}: the clean first generate expected exit 0, got {}\n{}".format(label, code, out))
        return fx

    def expect(label, fx, wants, phrases=(), absent=()):
        for chk, want in wants:
            try:
                code, out = capture(fx, chk)
            except Exception as exc:  # a TypeError or other raise is a failed row, never a crashed self-test
                code, out = "raised {}".format(type(exc).__name__), str(exc)
            if code != want or any(p not in out for p in phrases) or any(p in out for p in absent):
                failures.append("8c {} ({}): expected exit {} naming {!r} and not {!r}, got {}\n{}".format(
                    label, "--check" if chk else "generate", want, list(phrases), list(absent), code, out))

    def patched_render(data):
        return real_render(data) + "\nself-test body change\n"

    try:
        fx = fixture("authoring")
        dl = fx.joinpath(*ZIP_PARTS[:-1])
        entry = dl / kept
        entry.write_bytes(kept_bytes)
        g["RETAINED_DOWNLOADS"] = {kept: kept_pin}
        expect("retained present with its pinned bytes", fx, ((False, 0), (True, 0)))
        flipped = bytes([kept_bytes[0] ^ 0x01]) + kept_bytes[1:]
        entry.write_bytes(flipped)
        expect("retained byte-flipped", fx, ((True, 1), (False, 2)),
               ("retained archive {} is not the pinned sha256".format(kept),))
        restore_line = "restore each retained archive named above from its published file (never remove it)"
        remove_line = "remove each named entry (git rm if tracked"
        expect("retained byte-flipped, the --check repair line", fx, ((True, 1),), (restore_line,), (remove_line,))
        if entry.read_bytes() != flipped:
            failures.append("8c retained byte-flipped: the file must be kept byte for byte, never rewritten")
        entry.unlink()
        expect("retained missing, authoring tree", fx, ((True, 1), (False, 2)),
               ("retained archive {} is missing".format(kept),))
        expect("retained missing, the --check repair line", fx, ((True, 1),), (restore_line,), (remove_line,))
        holder = fx / "retained-copy.bin"
        holder.write_bytes(kept_bytes)
        os.symlink(str(holder), str(entry))
        expect("retained name is a symlink", fx, ((True, 1), (False, 2)), (kept, "not a regular file"))
        entry.unlink()
        entry.write_bytes(kept_bytes)
        os.chmod(str(entry), 0)
        try:
            if not os.access(str(entry), os.R_OK):  # a process that reads a mode-0 file (root) skips this row
                expect("retained archive unreadable", fx, ((True, 2), (False, 2)),
                       ("cannot read the retained archive {}/{} pinned in RETAINED_DOWNLOADS".format(
                           "/".join(ZIP_PARTS[:-1]), kept),))
        finally:
            os.chmod(str(entry), 0o644)
        entry.unlink()
        # _retained_sha256 itself, on what a swap after the scan's lstat would leave at the name: a symlink (to a
        # file with the pinned bytes) and a FIFO with no writer are each refused as not a regular file, unread.
        probe = fx / "retained-probe"
        probe.mkdir()
        os.symlink(str(holder), str(probe / kept))
        os.mkfifo(str(probe / "fifo.zip"))
        pfd = os.open(str(probe), os.O_RDONLY | os.O_DIRECTORY)
        try:
            for name, what in ((kept, "symlink"), ("fifo.zip", "FIFO")):
                try:
                    got = _retained_sha256(pfd, name, "retained-probe/" + name)
                    failures.append("8c _retained_sha256 on a {} must refuse it as not a regular file, never read "
                                    "it; got digest {}".format(what, got))
                except OSError as exc:
                    if "not a regular file" not in str(exc):
                        failures.append("8c _retained_sha256 on a {} must be refused as not a regular file, got "
                                        "{}".format(what, exc))
        finally:
            os.close(pfd)
        g["RETAINED_DOWNLOADS"] = {kept: kept_pin, 7: kept_pin}
        expect("retained keys of mixed types", fx, ((True, 2), (False, 2)),
               ("RETAINED_DOWNLOADS key 7 is not a versioned skill zip name",))
        g["RETAINED_DOWNLOADS"] = real_retained
        built = hashlib.sha256(fx.joinpath(*ZIP_VERSIONED_PARTS).read_bytes()).hexdigest()
        g["RETAINED_DOWNLOADS"] = {current: built}
        expect("retained name equal to the current versioned zip", fx, ((True, 2), (False, 2)),
               ("RETAINED_DOWNLOADS names {} as a retained archive, but it is a current output".format(current),))
        g["RETAINED_DOWNLOADS"] = {"aiqt-0.9.0.zip": kept_pin}
        expect("retained bare-spelling key", fx, ((True, 2), (False, 2)),
               ("RETAINED_DOWNLOADS key 'aiqt-0.9.0.zip' is not a versioned skill zip name",))
        g["RETAINED_DOWNLOADS"] = {kept: kept_pin.upper()}
        expect("retained malformed pin", fx, ((True, 2), (False, 2)),
               ("RETAINED_DOWNLOADS pin for {} is not 64 lowercase hex".format(kept),))
        g["RETAINED_DOWNLOADS"] = real_retained

        g["PUBLISHED_CURRENT"] = {current: built}
        expect("published pin at the built digest", fx, ((False, 0), (True, 0)))
        before = fx.joinpath(*ZIP_VERSIONED_PARTS).read_bytes()
        g["render_skill"] = patched_render
        expect("published pin, body changed", fx, ((False, 2), (True, 2)),
               ("published skill output {} would change".format(current), "skill version bump"))
        g["render_skill"] = real_render
        if fx.joinpath(*ZIP_VERSIONED_PARTS).read_bytes() != before:
            failures.append("8c published pin, body changed: the refused run must leave the zip on disk unchanged")
        g["PUBLISHED_CURRENT"] = {kept: kept_pin}
        expect("published pin for a name that is no current output", fx, ((False, 2), (True, 2)),
               ("{} is pinned as published but is no longer a current output: move it to "
                "RETAINED_DOWNLOADS".format(kept),))
        g["PUBLISHED_CURRENT"] = {current: built}
        g["RETAINED_DOWNLOADS"] = {current: built}
        expect("the same name in both maps", fx, ((False, 2), (True, 2)),
               ("{} is pinned in both PUBLISHED_CURRENT and RETAINED_DOWNLOADS".format(current),))
        g["PUBLISHED_CURRENT"], g["RETAINED_DOWNLOADS"] = real_published, real_retained
        g["PUBLISHED_CURRENT"] = {current: built, 7: built}
        expect("published keys of mixed types", fx, ((False, 2), (True, 2)),
               ("PUBLISHED_CURRENT key 7 is not a versioned skill zip name",))
        g["PUBLISHED_CURRENT"] = real_published

        # An authoring tree whose corpus is absent builds nothing, so a published pin names no current output.
        for label, adopter, want in (("authoring tree", False, 2), ("adopter tree", True, 0)):
            nc = tmp / ("pins-no-corpus-" + label.split()[0])
            nc.mkdir()
            _write_fixture(nc, good_src)
            if adopter:
                (nc / ".aiqt" / "authoring.toml").unlink()
            shutil.rmtree(str(nc.joinpath(*CORPUS_PARTS)))
            g["PUBLISHED_CURRENT"] = {current: built}
            expect("published pin, corpus absent, " + label, nc, ((False, want), (True, want)),
                   ("{} is pinned as published but is no longer a current output".format(current),) if want else ())
            g["PUBLISHED_CURRENT"] = real_published

        ad = fixture("adopter", adopter=True)
        g["RETAINED_DOWNLOADS"] = {kept: kept_pin}
        expect("retained missing, adopter tree", ad, ((True, 0), (False, 0)))
        g["RETAINED_DOWNLOADS"] = real_retained
        g["PUBLISHED_CURRENT"] = {current: built}
        g["render_skill"] = patched_render
        expect("published pin, body changed, adopter tree", ad, ((False, 0), (True, 0)))
    finally:
        g["RETAINED_DOWNLOADS"], g["PUBLISHED_CURRENT"], g["render_skill"] = (
            real_retained, real_published, real_render)
    return failures


def _nested_zip_failures(tree, skill_md, licence, flat):
    """Case 17: the nested renderer (render_zip_nested), the checksum renderer (render_sha256_file) and the
    contract's top rule (_zip_contract_problems(..., top=...)), none yet wired to an output. tree is the
    download-contract fixture after a clean generate, skill_md and licence its SKILL.md and LICENSE bytes, flat
    its version-numbered zip. The render data is the very data build_outputs hands render_zip for that tree
    (recorded by a stand-in for render_zip, restored after). Each row is judged on its own, and an exception
    in a row (a missing function or parameter among them) is that row's failure."""
    failures = []
    seen = []
    real_render_zip = globals()["render_zip"]

    def recording(data, license_text):
        seen.append((data, license_text))
        return real_render_zip(data, license_text)

    globals()["render_zip"] = recording
    try:
        build_outputs(tree)
    except (ValueError, OSError) as exc:
        return ["17: build_outputs on the download-contract fixture failed ({})".format(exc)]
    finally:
        globals()["render_zip"] = real_render_zip
    if len(seen) != 1:
        return ["17: build_outputs called render_zip {} times, expected once".format(len(seen))]
    data, license_text = seen[0]

    def row(label, judge):
        try:
            problem = judge()
        except Exception as exc:  # a row that raises is that row's failure, never a pass
            problem = "raised {}: {}".format(type(exc).__name__, exc)
        if problem:
            failures.append("17 {}: {}".format(label, problem))

    def flat_passes():
        if real_render_zip(data, license_text) != flat:
            return "render_zip on the recorded data does not give the fixture's zip"
        problems = _zip_contract_problems(flat, skill_md, licence, top=None)
        return "flat contract with top=None found {!r}".format(problems) if problems else None

    def nested_passes():
        problems = _zip_contract_problems(render_zip_nested(data, license_text), skill_md, licence,
                                          top=_CONTRACT_NESTED_TOP)
        return "nested contract with top={!r} found {!r}".format(_CONTRACT_NESTED_TOP, problems) if problems else None

    def nested_render():
        nested = render_zip_nested(data, license_text)
        if render_zip_nested(data, license_text) != nested:
            return "two renders differ (not deterministic)"
        if nested == flat:
            return "the nested bytes equal the flat zip's"
        with zipfile.ZipFile(io.BytesIO(nested)) as zf, zipfile.ZipFile(io.BytesIO(flat)) as zflat:
            names = zf.namelist()
            if names != list(_CONTRACT_NESTED_MEMBERS):
                return "members {!r}, expected exactly {!r} (no directory entry)".format(
                    names, list(_CONTRACT_NESTED_MEMBERS))
            if zf.read(_CONTRACT_NESTED_MEMBERS[1]) != zflat.read(_CONTRACT_MEMBERS[1]):
                return "the nested SKILL.md differs from the flat SKILL.md"
            if zf.read(_CONTRACT_NESTED_MEMBERS[0]) != zflat.read(_CONTRACT_MEMBERS[0]):
                return "the nested LICENSE differs from the flat LICENSE"
        shape = skill_zip_shape_problems(nested)
        return "the nested zip breaks the upload shape: {}".format("; ".join(shape)) if shape else None

    def sha256_text():
        blob = b"hypothetical archive bytes\n"
        got = render_sha256_file("x.zip", blob)
        if got != hashlib.sha256(blob).hexdigest() + "  x.zip\n":
            return "render_sha256_file('x.zip', blob) gave {!r}".format(got)
        for bad in ("", "a/x.zip", "x\\.zip", "x\n.zip", "x\r.zip"):
            try:
                render_sha256_file(bad, blob)
            except ValueError:
                continue
            return "render_sha256_file({!r}, blob) was accepted, expected ValueError".format(bad)
        return None

    row("flat render with top=None", flat_passes)
    row("nested render with top", nested_passes)
    row("nested render twice equal, same SKILL.md and LICENSE as flat, other bytes", nested_render)
    row("render_sha256_file", sha256_text)

    conforming = [(_CONTRACT_NESTED_MEMBERS[0], licence, {}), (_CONTRACT_NESTED_MEMBERS[1], skill_md, {})]
    flat_members = [(_CONTRACT_MEMBERS[0], licence, {}), (_CONTRACT_MEMBERS[1], skill_md, {})]

    def packer_matches():
        if _contract_pack(conforming) != render_zip_nested(data, license_text):
            return "the negative-fixture packer must reproduce the conforming nested archive exactly"
        return None

    row("nested packer baseline", packer_matches)
    negatives = (
        ("flat members", ("member list", "is not directly under the single top folder aiqt/"), flat_members),
        ("a member one folder deeper (aiqt/x/SKILL.md)",
         ("is not directly under the single top folder aiqt/",),
         [conforming[0], ("aiqt/x/SKILL.md", skill_md, {})]),
        ("top folder aiqt-skill/", ("member list", "is not directly under the single top folder aiqt/"),
         [("aiqt-skill/LICENSE", licence, {}), ("aiqt-skill/SKILL.md", skill_md, {})]),
        ("a directory entry aiqt/", ("member list",), [("aiqt/", b"", {})] + conforming),
    )
    for label, findings, entries in negatives:
        def judge(findings=findings, entries=entries):
            problems = _zip_contract_problems(_contract_pack(entries), skill_md, licence, top=_CONTRACT_NESTED_TOP)
            missing = [f for f in findings + ("archive bytes differ",) if not any(f in p for p in problems)]
            return "expected findings {!r} missing, got {!r}".format(missing, problems) if missing else None
        row("nested negative, " + label, judge)

    def unknown_top():
        try:
            _zip_contract_problems(flat, skill_md, licence, top="aiqt-skill")
        except ValueError:
            return None
        return "top='aiqt-skill' was judged, expected ValueError (a caller error)"

    row("unknown top", unknown_top)
    return failures


def self_test_main():
    """The --self-test entry. Every fixture runs with both pin maps (RETAINED_DOWNLOADS, PUBLISHED_CURRENT)
    swapped in this process for fresh empty maps, so no fixture inherits the shipped pins; the rows that test
    the pins (case 8c, _pin_failures) swap in their own maps. The shipped maps are restored after the run and
    never edited."""
    g = globals()
    shipped_pins = (g["RETAINED_DOWNLOADS"], g["PUBLISHED_CURRENT"])
    g["RETAINED_DOWNLOADS"], g["PUBLISHED_CURRENT"] = {}, {}
    try:
        return _self_test_body(shipped_pins)
    finally:
        g["RETAINED_DOWNLOADS"], g["PUBLISHED_CURRENT"] = shipped_pins


def _core_carrier_failures():
    """GS-CORE, the core carrier (render_core, core_problems, _parse_core_ids, core_text). GS-CORE-1: an id with no
    skill paragraph is a ValueError naming it. GS-CORE-2: a duplicate id, a malformed line and an empty section are
    ValueErrors. GS-CORE-3: a source without the section parses (core_ids None; this repository's source with the
    section cut out) and render_core refuses it with words saying the section is missing. GS-CORE-4: a text over
    CORE_MAX_CHARS with its end line is a ValueError naming the cap; the same data without the long paragraph
    renders; a text exactly at CORE_MAX_CHARS with its end line renders, and one character more is refused naming
    its size. GS-CORE-5: core_problems is empty when every paragraph is in the skill text and names the one
    paragraph that is not. GS-CORE-6: both chosen paragraphs are there and follow the skill's order, not the
    section's. GS-CORE-7: this repository's own carrier (core_text) renders within CORE_MAX_CHARS with its end
    line, holds every core-carrier id, its version line names the version passed, and between its header and
    footer it holds exactly body-aiqt, body-rules and each chosen rule's paragraph, one by one, in order. Where
    this repository's skill source is absent, the parse half of GS-CORE-3 and GS-CORE-7 cannot run, and that is a
    failure naming both rows and the path. GS-CORE-8: build_outputs refuses a source without the section by name
    where the tree renders the skill plugin, and still renders it where the tree does not, an adopter tree whose
    hooks manifest has a [skill-plugin] table included."""
    failures = []
    data = {"meta": {"apex-id": "apex01"}, "body_aiqt": "Body aiqt.", "body_rules": "Body rules.",
            "rendered_entries": [("aaaaaa", "Para A."), ("bbbbbb", "Para B."), ("cccccc", "Para C.")],
            "core_ids": ["cccccc", "aaaaaa"]}
    try:
        render_core(dict(data, core_ids=["zzzzzz"]), "1.0.0")
        failures.append("GS-CORE-1: an id with no skill paragraph expected a ValueError")
    except ValueError as exc:
        if "zzzzzz" not in str(exc) or "has no paragraph in the skill" not in str(exc):
            failures.append("GS-CORE-1: the refusal must name the id, got {!r}".format(str(exc)))
    for label, block in (("a duplicate id", "aaaaaa\naaaaaa\n"), ("a malformed line", "aaaaaa extra\n"),
                         ("an empty section", "\n\n")):
        try:
            _parse_core_ids(block)
            failures.append("GS-CORE-2: {} expected a ValueError".format(label))
        except ValueError:
            pass
    if _parse_core_ids("aaaaaa\n\nbbbbbb\n") != ["aaaaaa", "bbbbbb"]:
        failures.append("GS-CORE-2: a well-formed section expected ['aaaaaa', 'bbbbbb']")
    try:
        render_core(dict(data, core_ids=None), "1.0.0")
        failures.append("GS-CORE-3: a source without the core-carrier section expected a ValueError")
    except ValueError as exc:
        if "has no {} section".format(CORE_SECTION) not in str(exc):
            failures.append("GS-CORE-3: the refusal must say the source has no {} section, got {!r}".format(
                CORE_SECTION, str(exc)))
    except Exception as exc:  # a missing refusal must fail by this row's name, not by a crash
        failures.append("GS-CORE-3: a source without the core-carrier section expected a ValueError, got {}".format(
            type(exc).__name__))
    long_data = dict(data, rendered_entries=data["rendered_entries"] + [("dddddd", "x" * CORE_MAX_CHARS)],
                     core_ids=["aaaaaa", "dddddd"])
    try:
        render_core(long_data, "1.0.0")
        failures.append("GS-CORE-4: a carrier over {} characters expected a ValueError".format(CORE_MAX_CHARS))
    except ValueError as exc:
        if "over {}".format(CORE_MAX_CHARS) not in str(exc):
            failures.append("GS-CORE-4: the size refusal must name the cap, got {!r}".format(str(exc)))
    try:
        text = render_core(data, "1.0.0")
    except ValueError as exc:
        failures.append("GS-CORE-4: the well-sized carrier expected to render, got {!r}".format(str(exc)))
        text = ""
    # GS-CORE-4 at the edge: exactly CORE_MAX_CHARS with the end line renders; one character more is refused,
    # naming its size (so the end line's room in the size test is held).
    small = len(render_core(dict(long_data, rendered_entries=data["rendered_entries"] + [("dddddd", "")]),
                            "1.0.0"))
    fill = CORE_MAX_CHARS - CORE_END_CHARS - small
    for extra, label in ((0, "exactly at the cap"), (1, "one character over the cap")):
        edge = dict(long_data, rendered_entries=data["rendered_entries"] + [("dddddd", "x" * (fill + extra))])
        try:
            got = len(render_core(edge, "1.0.0")) + CORE_END_CHARS
            if extra:
                failures.append("GS-CORE-4: a carrier {} expected a ValueError, it rendered {}".format(label, got))
            elif got != CORE_MAX_CHARS:
                failures.append("GS-CORE-4: the edge carrier expected {} characters, got {}".format(
                    CORE_MAX_CHARS, got))
        except ValueError as exc:
            if not extra:
                failures.append("GS-CORE-4: a carrier {} expected to render, got {!r}".format(label, str(exc)))
            elif "is {} characters".format(CORE_MAX_CHARS + 1) not in str(exc):
                failures.append("GS-CORE-4: a carrier {} must be refused naming its size {}, got {!r}".format(
                    label, CORE_MAX_CHARS + 1, str(exc)))
    skill_md = "Body aiqt.\n\nBody rules.\n\nPara A.\n\nPara B.\n\nPara C.\n"
    if core_problems(data, skill_md):
        failures.append("GS-CORE-5: every paragraph in the skill expected no problem, got {!r}".format(
            core_problems(data, skill_md)))
    if core_problems(data, skill_md.replace("Para C.", "Para Z.")) != ["Para C."]:
        failures.append("GS-CORE-5: a paragraph missing from the skill expected ['Para C.'], got {!r}".format(
            core_problems(data, skill_md.replace("Para C.", "Para Z."))))
    if ("Corpus-ids: apex01, aaaaaa, cccccc." not in text or "Para A." not in text or "Para C." not in text
            or text.find("Para A.") > text.find("Para C.")):
        failures.append("GS-CORE-6: the carrier must hold Para A. and Para C., in the skill's order (apex01, "
                        "aaaaaa, cccccc)")
    real = Path(__file__).resolve().parent.parent
    # An absent skill source fails the real-tree rows by name and path; any other error (an unreadable folder) is
    # read below and fails GS-CORE-7 by name, never taken for absence as Path.is_file would take it.
    try:
        os.lstat(real / Path(*SKILL_SRC_PARTS))
        src_there = True
    except FileNotFoundError:
        src_there = False
    except OSError:
        src_there = True
    if not src_there:
        failures.append("GS-CORE-3 and GS-CORE-7: the skill source {} is absent, so the parse half of GS-CORE-3 "
                        "and GS-CORE-7 cannot run".format(real / Path(*SKILL_SRC_PARTS)))
    if src_there:
        try:
            src_text = (real / Path(*SKILL_SRC_PARTS)).read_text(encoding="utf-8")
            src = parse_source_text(src_text)
            # GS-CORE-3, the parse half: the real source with its core-carrier section cut out parses, core_ids None.
            kept, skipping = [], False
            for line in src_text.splitlines(keepends=True):
                m = _SECTION.match(line.rstrip("\r\n"))
                if m:
                    skipping = m.group(1) == CORE_SECTION
                if not skipping:
                    kept.append(line)
            if src["core_ids"] is None or parse_source_text("".join(kept))["core_ids"] is not None:
                failures.append("GS-CORE-3: a source without the {} section expected to parse with core_ids "
                                "None".format(CORE_SECTION))
            real_text = core_text(real, "1.2.3")
            # GS-CORE-7, paragraph by paragraph: body-aiqt, body-rules, then each chosen rule's paragraph in the
            # skill's order, each found after the one before it, and nothing else between header and footer.
            root_fd = _open_root(real)
            try:
                rdata = resolve(parse_source_text(_read_input(root_fd, real, SKILL_SRC_PARTS)),
                                load_corpus(real.joinpath(*CORPUS_PARTS)))
            finally:
                os.close(root_fd)
            chosen_ids = set(rdata["core_ids"])
            want = [rdata["body_aiqt"], rdata["body_rules"]] + [t for c, t in rdata["rendered_entries"]
                                                                  if c in chosen_ids]
            pos = 0
            for i, para in enumerate(want):
                at = real_text.find("\n\n" + para + "\n\n", pos)
                if at < 0:
                    failures.append("GS-CORE-7: the real carrier lacks paragraph {} of {} in its place: {!r}".format(
                        i + 1, len(want), para[:60]))
                    break
                pos = at + len(para) + 2
            if real_text.split("\n\n", 1)[-1] != "\n\n".join(want) + "\n\n" + CORE_FOOTER + "\n":
                failures.append("GS-CORE-7: the real carrier's paragraphs must be exactly body-aiqt, body-rules "
                                "and the {} chosen rules, in order".format(len(want) - 2))
            if len(real_text) + CORE_END_CHARS > CORE_MAX_CHARS:
                failures.append("GS-CORE-7: the real carrier is {} characters with its end line".format(
                    len(real_text) + CORE_END_CHARS))
            if not real_text.startswith("AIQT Guardrails core, version 1.2.3. "):
                failures.append("GS-CORE-7: the real carrier's first line must name the version passed")
            missing = [cid for cid in (src["core_ids"] or ["(no core-carrier section)"]) if cid not in real_text]
            if missing:
                failures.append("GS-CORE-7: the real carrier lacks the ids {!r}".format(missing))
        except Exception as exc:  # any failure to render is this row's, by name
            failures.append("GS-CORE-7: the real carrier expected to render, got {}: {!r}".format(
                type(exc).__name__, str(exc)))
    return failures


def _core_carrier_build_failures(good_src):
    """GS-CORE-8: build_outputs on three fixture trees (_write_fixture, each in its own folder of a fresh temporary
    directory) whose skill source, good_src, has no core-carrier section. With no [skill-plugin] table in the hooks
    manifest the tree renders; with one appended it is a ValueError naming the skill source and the section; with
    one appended and the authoring marker removed (an adopter tree, which renders no skill plugin) it renders, so
    the adopter guard in renders_skill_plugin is held."""
    import shutil
    import tempfile
    marker = "=== {} ===".format(CORE_SECTION)
    if marker in good_src:
        return ["GS-CORE-8: the fixture skill source must have no {} section".format(CORE_SECTION)]
    failures = []
    table = '\n[skill-plugin]\nname = "selftest-skill"\n'
    tmp = Path(tempfile.mkdtemp(prefix="aiqt-gen-skill-core8-"))
    try:
        for label, tail, adopter in (("a tree with no skill plugin", "", False),
                                     ("a tree rendering the skill plugin", table, False),
                                     ("an adopter tree with a [skill-plugin] table", table, True)):
            root = tmp / ("adopter" if adopter else "plugin" if tail else "plain")
            _write_fixture(root, good_src)
            if adopter:
                (root / ".aiqt" / "authoring.toml").unlink()
            manifest = root.joinpath(*IDENTITY_MANIFEST_PARTS)
            manifest.write_text(manifest.read_text(encoding="utf-8") + tail, encoding="utf-8")
            refuse = bool(tail) and not adopter
            try:
                build_outputs(root)
                if refuse:
                    failures.append("GS-CORE-8: a source without the {} section in {} expected a ValueError "
                                    "naming it".format(CORE_SECTION, label))
            except ValueError as exc:
                if not refuse:
                    failures.append("GS-CORE-8: a source without the {} section in {} expected to render, got "
                                    "{!r}".format(CORE_SECTION, label, str(exc)))
                elif ("has no {} section".format(CORE_SECTION) not in str(exc)
                      or "/".join(SKILL_SRC_PARTS) not in str(exc)):
                    failures.append("GS-CORE-8: the refusal in {} must name {} and the {} section, got {!r}".format(
                        label, "/".join(SKILL_SRC_PARTS), CORE_SECTION, str(exc)))
    except Exception as exc:  # a fixture that cannot be built fails this row by name
        failures.append("GS-CORE-8: stopped by {}: {}".format(type(exc).__name__, exc))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return failures


def _self_test_body(shipped_pins):
    import io
    import shutil
    import signal
    import tempfile
    from contextlib import redirect_stdout

    # good_src resolves cleanly (apex plus two distinct security ids). Its version is pinned to the shipped
    # ZIP_VERSIONED_PARTS literal so the build-time version-match assertion passes for a well-formed fixture;
    # a leg below pins a MISMATCHED version to prove the assertion fires. bad_src cites a corpus-id that is
    # not in the fixture corpus, so the anti-fabrication gate must fire.
    good_src = _SKILL_SRC.replace("__ZIPVER__", zip_versioned_version())
    bad_src = good_src.replace("[secres]\n", "[nosuch9]\n")

    # Pin isolation probe: each generate through capture notes a fixture that sees a shipped pin map object, or
    # a non-empty map outside case 8c's own rows (pin_rows), in pin_leaks.
    pin_rows, pin_leaks, pin_runs = [], [], []

    def capture(root, check):
        pin_runs.append(root.name)
        if (RETAINED_DOWNLOADS is shipped_pins[0] or PUBLISHED_CURRENT is shipped_pins[1]
                or (not pin_rows and (RETAINED_DOWNLOADS or PUBLISHED_CURRENT))):
            pin_leaks.append(root.name)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = run_gen(root, check)
        return code, buf.getvalue()

    failures = []
    try:
        tmp = Path(tempfile.mkdtemp(prefix="aiqt-gen-skill-selftest-"))
    except OSError as exc:
        print("SELF-TEST ERROR: no writable temporary directory: {}".format(exc), file=sys.stderr)
        return 2
    try:
        # 1. Well-formed source renders and round-trips clean.
        # 0. A parser overflow in the identity manifest makes tomllib raise
        #    RecursionError (a RuntimeError, not a ValueError); plugin_identity must map it into the ValueError
        #    family run_gen surfaces as exit 2, carrying the overflow.
        #    The overflow is INJECTED (tomllib.loads and tomllib.load raise RecursionError on a marked,
        #    otherwise valid input) rather than provoked by a deeply nested body: the depth at which tomllib
        #    overflows is an interpreter limit, so a fixed body overflows under one recursion limit and parses
        #    (or trips an unrelated refusal) under another.
        deep = tmp / "deep-identity"
        deep.joinpath(*IDENTITY_MANIFEST_PARTS[:-1]).mkdir(parents=True)
        deep.joinpath(*IDENTITY_MANIFEST_PARTS).write_text("[plugin]\ndeep = 1  # injected-overflow\n",
                                                           encoding="utf-8")
        real_loads, real_load = tomllib.loads, tomllib.load

        def overflowing_loads(text, **kwargs):
            if "injected-overflow" in text:
                raise RecursionError("injected parser overflow")
            return real_loads(text, **kwargs)

        tomllib.loads = overflowing_loads
        tomllib.load = lambda fp, **kwargs: overflowing_loads(fp.read().decode("utf-8"), **kwargs)
        try:
            plugin_identity(deep)
            failures.append("an identity manifest parser overflow must fail closed (ValueError -> exit 2)")
        except ValueError as exc:
            if "TOML nesting is too deep to parse (injected parser overflow)" not in str(exc):
                failures.append("an identity manifest parser overflow failed without its finding ({})".format(exc))
        except RecursionError:
            failures.append("an identity manifest parser overflow let a bare RecursionError escape plugin_identity")
        finally:
            tomllib.loads, tomllib.load = real_loads, real_load

        # Memory leg: an injected MemoryError at the parse maps into the same
        # ValueError family but is named as a memory failure, never as nesting.
        def oom_loads(text, **kwargs):
            if "injected-overflow" in text:
                raise MemoryError("injected memory exhaustion")
            return real_loads(text, **kwargs)

        tomllib.loads = oom_loads
        tomllib.load = lambda fp, **kwargs: oom_loads(fp.read().decode("utf-8"), **kwargs)
        try:
            plugin_identity(deep)
            failures.append("an identity manifest memory failure must fail closed (ValueError -> exit 2)")
        except ValueError as exc:
            if "out of memory parsing TOML (injected memory exhaustion)" not in str(exc):
                failures.append(
                    "an identity manifest memory failure must be named a memory failure, not nesting "
                    "({})".format(exc))
        except MemoryError:
            failures.append("an identity manifest memory failure let a bare MemoryError escape plugin_identity")
        finally:
            tomllib.loads, tomllib.load = real_loads, real_load

        # renders_skill_plugin leg: the same two injections through renders_skill_plugin, which reads the
        # same manifest through the shared reader (_read_identity_manifest). The fixture has the authoring
        # marker, so the call reaches the parse; each failure must arrive as the same ValueError.
        plugin_deep = tmp / "deep-identity-plugin"
        plugin_deep.joinpath(*IDENTITY_MANIFEST_PARTS[:-1]).mkdir(parents=True)
        plugin_deep.joinpath(*IDENTITY_MANIFEST_PARTS).write_text("[plugin]\ndeep = 1  # injected-overflow\n",
                                                                  encoding="utf-8")
        (plugin_deep / ".aiqt" / "authoring.toml").write_text(_AUTHORING_MARKER_TEXT, encoding="utf-8")
        for kind, fake, words in (
                ("parser overflow", overflowing_loads, "TOML nesting is too deep to parse (injected parser overflow)"),
                ("memory failure", oom_loads, "out of memory parsing TOML (injected memory exhaustion)")):
            tomllib.loads = fake
            tomllib.load = lambda fp, fake=fake, **kwargs: fake(fp.read().decode("utf-8"), **kwargs)
            plugin_fd = None
            try:
                plugin_fd = _open_root(plugin_deep)
                renders_skill_plugin(plugin_deep, plugin_fd)
                failures.append("an identity manifest {} in renders_skill_plugin must fail closed (ValueError -> "
                                "exit 2), but nothing was raised".format(kind))
            except ValueError as exc:
                if words not in str(exc):
                    failures.append("an identity manifest {} in renders_skill_plugin failed without its finding "
                                    "({})".format(kind, exc))
            except (RecursionError, MemoryError) as exc:
                failures.append("an identity manifest {} let a bare {} escape renders_skill_plugin".format(
                    kind, type(exc).__name__))
            except OSError as exc:
                failures.append("an identity manifest {} in renders_skill_plugin: the fixture could not be "
                                "read ({})".format(kind, exc))
            finally:
                tomllib.loads, tomllib.load = real_loads, real_load
                if plugin_fd is not None:
                    os.close(plugin_fd)

        good = tmp / "good"
        good.mkdir()
        _write_fixture(good, good_src)
        code, out = capture(good, False)
        if code != 0:
            failures.append("well-formed generate expected exit 0, got {}\n{}".format(code, out))
        code, out = capture(good, True)
        if code != 0:
            failures.append("well-formed --check after generate expected exit 0 (clean), got {}\n{}".format(code, out))

        # 1b. The rendered header carries the five-line identity block: four two-space CommonMark hard
        # breaks (Version/Author/Website/GitHub) and NONE on the Licence line. Removing any break (so the
        # header would collapse in a sanitizing viewer) fails here even after regeneration.
        good_md = good.joinpath(*RESERVED_PARTS) / "SKILL.md"
        hdr_lines = [ln for ln in good_md.read_text(encoding="utf-8").splitlines()
                     if ln.split(":", 1)[0] in ("Version", "Author", "Website", "GitHub", "Licence")]

        def _two(ln):
            return ln != ln.rstrip() and ln[len(ln.rstrip()):] == "  "
        breaks = sum(1 for ln in hdr_lines if _two(ln))
        if breaks != 4:
            failures.append("header expected exactly four two-space hard breaks, got {}".format(breaks))
        if any(ln.startswith("Licence:") and _two(ln) for ln in hdr_lines):
            failures.append("the Licence header line must not carry a two-space hard break")

        # 1c. A rule source using the `## Detail` split is read as its full render (gen_rules.full_body: core
        # render, a blank line, detail layer): with every non-apex fixture rule split (a detail-trigger key
        # added, its text kept as the core layer, then the split line and a one-sentence detail layer), every
        # generated file (SKILL.md, the zips, manifest.json and provenance.md, which carry the source-corpus
        # hash) is byte-equal to the one a tree gives whose rules carry that sentence as a final paragraph with
        # no split, and differs from the well-formed tree's, and --check is clean. Red when _rule_body hashes
        # the source text instead of its full render, and red under the previous full_body, which dropped
        # the core layer.
        split, joined = tmp / "split", tmp / "joined"
        detail_sentence = "A self-test detail layer."
        for root in (split, joined):
            root.mkdir()
            _write_fixture(root, good_src)
            corpus_dir = root.joinpath(*CORPUS_PARTS)
            for rel, text in (("security/untrusted-content.md", _SEC), ("security/resource-bounds.md", _SEC2),
                              ("aiqt/no-fabrication.md", _CONDUCT1),
                              ("aiqt/confirm-execution-target.md", _CONDUCT2)):
                head, sep, body = text.partition("\n---\n")
                if root == split:
                    text = (head + "\ndetail-trigger: writing a self-test fixture" + sep + body
                            + "\n## Detail\n\n" + detail_sentence + "\n")
                else:
                    text = text + "\n" + detail_sentence + "\n"
                corpus_dir.joinpath(rel).write_bytes(text.encode("utf-8"))
            split_codes = (capture(root, False)[0], capture(root, True)[0])
            if split_codes != (0, 0):
                failures.append("1c: the {} corpus expected generate then --check exits (0, 0), got {!r}".format(
                    root.name, split_codes))

        def generated(root):
            return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
                    if p.is_file() and not p.is_relative_to(root.joinpath(*CORPUS_PARTS))}

        split_files, joined_files, good_files = generated(split), generated(joined), generated(good)
        if not joined_files or split_files != joined_files:
            failures.append("1c: the outputs from split sources are not byte-equal to the ones from their full "
                            "renders (core then detail); differing: {}".format(sorted(
                                rel for rel in set(split_files) | set(joined_files)
                                if split_files.get(rel) != joined_files.get(rel))))
        if split_files == good_files:
            failures.append("1c: the outputs from split sources equal the well-formed tree's, so the detail "
                            "layer is not in the hashed corpus")

        # 2. Unknown corpus-id fails closed (exit 2): the anti-fabrication gate.
        badid = tmp / "badid"
        badid.mkdir()
        _write_fixture(badid, bad_src)
        code, out = capture(badid, False)
        if code != 2:
            failures.append("unknown-corpus-id source expected exit 2, got {}\n{}".format(code, out))

        # 3. A hand-edited (drifted) SKILL.md makes --check report drift (exit 1).
        drifted = tmp / "drifted"
        drifted.mkdir()
        _write_fixture(drifted, good_src)
        capture(drifted, False)  # generate a clean tree first
        skill_md = drifted.joinpath(*RESERVED_PARTS) / "SKILL.md"
        skill_md.write_text(skill_md.read_text(encoding="utf-8") + "\nlocal edit\n", encoding="utf-8")
        code, out = capture(drifted, True)
        if code != 1:
            failures.append("drifted SKILL.md expected --check exit 1, got {}\n{}".format(code, out))

        # 4. An orphan entry in the reserved output subtree is never deleted: --check exits 1 and a normal
        #    run exits 2, each naming the entry and the git rm to run, and the entry survives both. Red if
        #    the scan deletes again (the old unlink) or is dropped (nothing else sees an orphan).
        orphan = tmp / "orphan"
        orphan.mkdir()
        _write_fixture(orphan, good_src)
        capture(orphan, False)
        stray = orphan.joinpath(*RESERVED_PARTS) / "references"
        stray.mkdir(parents=True)
        (stray / "stale.md").write_text("# orphan\n", encoding="utf-8")
        code, out = capture(orphan, True)
        if code != 1 or "orphan" not in out or "git rm" not in out:
            failures.append("orphan output expected --check exit 1 naming the orphan and git rm, "
                            "got {}\n{}".format(code, out))
        code, out = capture(orphan, False)
        if (code != 2 or "orphan" not in out or "git rm" not in out
                or not (stray / "stale.md").exists()):
            failures.append("orphan output expected a normal run to exit 2 with the orphan kept (never "
                            "deleted), got {} (kept={})\n{}".format(
                                code, (stray / "stale.md").exists(), out))

        # 5. An invalid-UTF-8 reserved target fails closed (exit 2), not a raw UnicodeDecodeError
        #    traceback. run_gen reads each standalone/reserved target as UTF-8, so a non-UTF-8 target
        #    must be caught by the widened (OSError, UnicodeError) arm. A revert to the narrow
        #    OSError-only arm makes this RAISE instead of returning 2, so the case guards the widening.
        badenc = tmp / "badenc"
        badenc.mkdir()
        _write_fixture(badenc, good_src)
        capture(badenc, False)  # generate a clean tree first
        skill_md = badenc.joinpath(*RESERVED_PARTS) / "SKILL.md"
        skill_md.write_bytes(b"\xff\xfe not utf-8")
        try:
            with redirect_stdout(io.StringIO()):
                code = run_gen(badenc, True)
        except Exception as exc:  # a reverted narrow arm raises UnicodeDecodeError here
            code = "raised {}".format(type(exc).__name__)
        if code != 2:
            failures.append("invalid-UTF-8 reserved target expected exit 2 (fail-closed), got {}".format(code))

        # 6. A rule placed in a facet-inappropriate block fails closed (exit 2): the section-facet guard.
        #    Swap the conduct rule (nofabr, ACCUR) with the security rule (secunt, SECI) so each lands in
        #    the wrong block; resolve_group must reject the mismatched facet. Removing the guard makes this
        #    case FAIL rather than pass: with the pre-sort facet validation gone, the sort key raises on the
        #    mismatched facet, so the self-test still fails when the guard is absent (the case guards the guard).
        misfacet = tmp / "misfacet"
        misfacet.mkdir()
        swapped = (good_src.replace("[nofabr]", "[__tmpswap__]")
                           .replace("[secunt]", "[nofabr]")
                           .replace("[__tmpswap__]", "[secunt]"))
        _write_fixture(misfacet, swapped)
        code, out = capture(misfacet, False)
        if code != 2:
            failures.append("facet-misplaced rule expected exit 2 (section-facet guard), got {}\n{}".format(code, out))

        # 7. A skill meta version that does NOT match the shipped ZIP_VERSIONED_PARTS literal fails closed
        #    (exit 2): the version-match assertion. This is the case a skill bump that forgets to update
        #    ZIP_VERSIONED_PARTS would hit. Removing the assertion makes this leg fail.
        mismatch = tmp / "mismatch"
        mismatch.mkdir()
        mm_src = _SKILL_SRC.replace("__ZIPVER__", zip_versioned_version() + "-unbumped")
        _write_fixture(mismatch, mm_src)
        code, out = capture(mismatch, False)
        if code != 2:
            failures.append("skill version mismatched to the versioned-zip literal expected exit 2, "
                            "got {}\n{}".format(code, out))

        # 7b. Skill/pack version alignment. The first pack version is pinned here as a literal, so moving it is a
        #     deliberate edit of this suite too. Below it the skill is independent (VERSION 1.0.5 with the
        #     shipped skill version builds clean, the state of main before the 1.1.1 cut). At or above it, a skill
        #     version that differs from VERSION fails closed (exit 2) in both modes even when the skill source,
        #     the versioned-zip literal and every generated output agree with one another (the tree is generated
        #     clean at VERSION 1.0.5 first, then VERSION moves to 1.1.1), and the outputs are left unchanged. The
        #     equal twin at 1.1.1 builds and checks clean end to end. A malformed, symlinked or hard-linked
        #     VERSION is exit 2, and so is an ABSENT one: VERSION is a declared input, so a missing VERSION is
        #     cannot-evaluate, never a skip that would let deleting VERSION turn the rule off (every fixture
        #     carries VERSION through _write_fixture). Removing the alignment check turns the differing-version
        #     and malformed legs red; treating an absent VERSION as outside the rule turns the absent legs red;
        #     comparing the versions as strings instead of numbers turns the 1.10.0 vector red. A development
        #     VERSION (X.Y.Z-dev) is not judged (7b2); any other suffix stays malformed.
        if PACK_ALIGN_FIRST_VERSION != "1.1.1":
            failures.append("PACK_ALIGN_FIRST_VERSION must be 1.1.1 (the documented first aligned pack "
                            "release), got {!r}".format(PACK_ALIGN_FIRST_VERSION))

        def pack_fixture(label, src):
            fx = tmp / ("pack-align-" + label)
            fx.mkdir()
            _write_fixture(fx, src)
            return fx

        below = pack_fixture("below-first", good_src)
        (below / "VERSION").write_bytes(b"1.0.5\n")
        for chk in (False, True):
            code, out = capture(below, chk)
            if code != 0:
                failures.append("VERSION 1.0.5 with skill {} (below the first aligned release) expected exit 0 "
                                "({}), got {}\n{}".format(zip_versioned_version(), "--check" if chk else "generate",
                                                          code, out))
        def skill_version_off(pack):
            """A skill version that differs from the pack version `pack` by construction (its patch number plus
            one), for the fixtures whose skill must differ from VERSION. Never the shipped ZIP_VERSIONED_PARTS
            literal: the cut moves that literal to VERSION, so a fixture spelled from it stops differing at the
            cut and its exit-2 leg goes red. The caller pins
            ZIP_VERSIONED_PARTS to the returned version too, so the version-match assertion (case 7) passes and
            only the alignment rule can refuse the tree."""
            major, minor, patch = (int(part) for part in pack.split("."))
            return "{}.{}.{}".format(major, minor, patch + 1)

        real_parts = ZIP_VERSIONED_PARTS
        try:
            # The differing twin: generated clean at VERSION 1.0.5, then VERSION moves to 1.1.1. The skill is
            # skill_version_off("1.1.1") with a matching versioned-zip literal, so it differs from VERSION in
            # every tree state, before and after the cut.
            off = skill_version_off("1.1.1")
            globals()["ZIP_VERSIONED_PARTS"] = ("site", "downloads", versioned_zip_basename(off))
            differ = pack_fixture("differ", _SKILL_SRC.replace("__ZIPVER__", off))
            code, out = capture(differ, False)
            if code != 0:
                failures.append("the alignment fixture expected a clean first generate at VERSION 1.0.5, got {}\n{}"
                                .format(code, out))
            before = {p: p.read_bytes() for p in sorted(differ.joinpath(*ZIP_PARTS[:-1]).rglob("*")) if p.is_file()}
            (differ / "VERSION").write_bytes(b"1.1.1\n")
            for chk in (True, False):
                code, out = capture(differ, chk)
                if code != 2 or "skill version '{}' differs from the pack version '1.1.1'".format(off) not in out:
                    failures.append("VERSION 1.1.1 with skill {} (outputs mirroring that source) expected exit 2 "
                                    "naming both versions ({}), got {}\n{}".format(
                                        off, "--check" if chk else "generate", code, out))
            after = {p: p.read_bytes() for p in sorted(differ.joinpath(*ZIP_PARTS[:-1]).rglob("*")) if p.is_file()}
            if after != before:
                failures.append("a refused skill/pack alignment must write nothing")
            globals()["ZIP_VERSIONED_PARTS"] = ("site", "downloads", versioned_zip_basename("1.1.1"))
            equal = pack_fixture("equal", _SKILL_SRC.replace("__ZIPVER__", "1.1.1"))
            (equal / "VERSION").write_bytes(b"1.1.1\n")
            for chk in (False, True):
                code, out = capture(equal, chk)
                if code != 0:
                    failures.append("VERSION 1.1.1 with skill 1.1.1 expected exit 0 ({}), got {}\n{}".format(
                        "--check" if chk else "generate", code, out))
            # 7a1. The plugin release cut's files in site/downloads. At the 1.1.1 cut the release builder writes
            #      the two plugin archives (its freeze run, once changelog.toml records release 1.1.1) and
            #      SHA256SUMS (its run after the archive digests are recorded) beside this generator's outputs,
            #      and the generator sweep that follows must pass. The names are spelled here as RELEASING.md gives
            #      them, never derived, so a rule that drifts from the builder turns a row red: the sweep passes
            #      (both modes exit 0) with exactly the files the builder has written at each point, and fails
            #      (--check exit 1, a normal run exit 2, the entry named) with a stray: a file the builder does
            #      not write at that point, an archive of an unrecorded release or of an unlisted plugin, and any
            #      archive while no packaging release is recorded or the record cannot be read.
            cut_dl = equal.joinpath(*ZIP_PARTS[:-1])
            cut_archives = ("aiqt-plugin-1.1.1.zip", "aiqt-hooks-plugin-1.1.1.zip")
            cut_sums = "SHA256SUMS"
            cut_market = equal / ".claude-plugin" / "marketplace.json"
            cut_market.parent.mkdir(parents=True, exist_ok=True)
            cut_market.write_text(json.dumps({"name": "fx", "owner": {"name": "o"}, "plugins": [
                {"name": "aiqt", "source": "./plugin/aiqt"},
                {"name": "aiqt-hooks", "source": "./plugin/aiqt-hooks"}]}, indent=2) + "\n", encoding="utf-8")

            def cut_record(versions, recorded=()):
                text = "".join('[[release]]\nversion = "{}"\n\n'.format(ver) for ver in versions)
                if recorded:
                    text += "[release.artifacts]\n" + "".join(
                        '"site/downloads/{}" = "sha256:{}"\n'.format(name, "0" * 64) for name in recorded)
                (equal / "changelog.toml").write_text(text, encoding="utf-8")

            def cut_leg(label, present, stray=None):
                for name in present + ((stray,) if stray else ()):
                    (cut_dl / name).write_bytes(b"release builder output\n")
                for chk, want in ((True, 1 if stray else 0), (False, 2 if stray else 0)):
                    code, out = capture(equal, chk)
                    if code != want or (stray and (stray not in out or "not an allowed entry" not in out)):
                        failures.append("the cut's site/downloads ({}{}) expected {} exit {}{}, got {}\n{}".format(
                            label, ", stray " + stray if stray else "", "--check" if chk else "generate", want,
                            " naming the stray" if stray else "", code, out))
                for name in present + ((stray,) if stray else ()):
                    (cut_dl / name).unlink()

            cut_record(("1.0.5", "1.1.1"))
            cut_leg("the freeze run's archives", cut_archives)
            cut_leg("the freeze run's archives before the record", cut_archives, cut_sums)
            cut_record(("1.0.5", "1.1.1"), (versioned_zip_basename("1.1.1"), "aiqt-instructions.md") + cut_archives)
            cut_leg("the archives and SHA256SUMS after the record", cut_archives + (cut_sums,))
            cut_leg("the recorded cut", cut_archives + (cut_sums,), "aiqt-plugin-1.1.0.zip")
            cut_leg("the recorded cut", cut_archives + (cut_sums,), "aiqt-extra-plugin-1.1.1.zip")
            cut_leg("the recorded cut", cut_archives + (cut_sums,), "SHA256SUMS.txt")
            cut_record(("1.0.5",))
            cut_leg("no packaging release recorded", (), cut_archives[0])
            (equal / "changelog.toml").unlink()
            cut_leg("no release record", (), cut_archives[0])
            cut_market.unlink()
            cut_market.parent.rmdir()
            above = pack_fixture("above", _SKILL_SRC.replace("__ZIPVER__", "1.1.1"))
            (above / "VERSION").write_bytes(b"1.2.0\n")
            code, out = capture(above, False)
            if code != 2 or "differs from the pack version '1.2.0'" not in out:
                failures.append("VERSION 1.2.0 with skill 1.1.1 expected exit 2 (the rule holds past the first "
                                "release), got {}\n{}".format(code, out))
            # 7b1. The N5 fixture of packaging change 6: the pre-cut skill version 1.0.6, spelled literally (never
            #      the shipped literal, which the cut itself moves to 1.1.1, so the differ fixture above stops
            #      differing then), with a matching versioned-zip literal, under the first unified pack release:
            #      exit 2 in both modes naming both versions, nothing written; the same tree at 1.1.1-dev (main
            #      before the cut) generates and checks clean. Removing the alignment check turns the first legs red.
            globals()["ZIP_VERSIONED_PARTS"] = ("site", "downloads", versioned_zip_basename("1.0.6"))
            pre_cut = pack_fixture("pre-cut-1.0.6", _SKILL_SRC.replace("__ZIPVER__", "1.0.6"))
            (pre_cut / "VERSION").write_bytes(b"1.1.1\n")
            for chk in (True, False):
                code, out = capture(pre_cut, chk)
                if code != 2 or "skill version '1.0.6' differs from the pack version '1.1.1'" not in out:
                    failures.append("VERSION 1.1.1 with skill 1.0.6 (N5) expected exit 2 naming both versions ({}), "
                                    "got {}\n{}".format("--check" if chk else "generate", code, out))
            if pre_cut.joinpath(*ZIP_PARTS).exists() or pre_cut.joinpath(*RESERVED_PARTS).exists():
                failures.append("a refused skill 1.0.6 under VERSION 1.1.1 (N5) must write nothing")
            (pre_cut / "VERSION").write_bytes(b"1.1.1-dev\n")
            for chk in (False, True):
                code, out = capture(pre_cut, chk)
                if code != 0:
                    failures.append("VERSION 1.1.1-dev with skill 1.0.6 expected exit 0 ({}), got {}\n{}".format(
                        "--check" if chk else "generate", code, out))
        finally:
            globals()["ZIP_VERSIONED_PARTS"] = real_parts
        # 7b2. The development VERSION (test H). Between release cuts main's VERSION is the planned next version
        #      with the fixed -dev suffix, and the alignment rule is a release-time rule, so an authoring tree at
        #      VERSION 1.2.0-dev with the skill at its own version (independent of 1.2.0) generates and checks
        #      clean; the same tree at 1.2.0 (the cut) is exit 2 in both modes naming the pack version, writing
        #      nothing (alignment enforced again); at 1.2.0-rc1 it is exit 2 naming the grammar. Rejecting the
        #      development form turns the first leg red; accepting any suffix turns the 1.2.0-rc1 leg (and the
        #      other-suffix rows below) red.
        dev = pack_fixture("dev", good_src)
        (dev / "VERSION").write_bytes(b"1.2.0-dev\n")
        for chk in (False, True):
            code, out = capture(dev, chk)
            if code != 0:
                failures.append("VERSION 1.2.0-dev with skill {} (a development VERSION between cuts; the rule is "
                                "release-time) expected exit 0 ({}), got {}\n{}".format(
                                    zip_versioned_version(), "--check" if chk else "generate", code, out))
        before = {p: p.read_bytes() for p in sorted(dev.joinpath(*ZIP_PARTS[:-1]).rglob("*")) if p.is_file()}
        (dev / "VERSION").write_bytes(b"1.2.0\n")
        for chk in (True, False):
            code, out = capture(dev, chk)
            if code != 2 or "differs from the pack version '1.2.0'" not in out:
                failures.append("VERSION 1.2.0 (the cut of 1.2.0-dev) with skill {} expected exit 2 naming the pack "
                                "version ({}), got {}\n{}".format(
                                    zip_versioned_version(), "--check" if chk else "generate", code, out))
        (dev / "VERSION").write_bytes(b"1.2.0-rc1\n")
        for chk in (True, False):
            code, out = capture(dev, chk)
            if code != 2 or "not a bare MAJOR.MINOR.PATCH" not in out:
                failures.append("VERSION 1.2.0-rc1 (a suffix other than -dev) expected exit 2 naming the grammar "
                                "({}), got {}\n{}".format("--check" if chk else "generate", code, out))
        after = {p: p.read_bytes() for p in sorted(dev.joinpath(*ZIP_PARTS[:-1]).rglob("*")) if p.is_file()}
        if after != before:
            failures.append("a refused run at VERSION 1.2.0 or 1.2.0-rc1 must write nothing")
        try:
            got = parse_pack_version("1.2.0-dev\n")
        except ValueError as exc:
            got = "raised: {}".format(exc)
        if got != "1.2.0-dev":
            failures.append("parse_pack_version('1.2.0-dev\\n') expected '1.2.0-dev', got {!r}".format(got))
        for raw in ("1.2.0-rc1", "1.2.0-dev.0", "1.2.0-DEV", "1.2.0+dev", "1.2.0-dev1", "1.2.0-dev-dev",
                    "1.2.0-dev\n", "01.2.0-dev"):
            try:
                pack_alignment_problem("skill", "1.2.0", raw)
                failures.append("pack_alignment_problem with pack version {!r} must raise (cannot compare), not "
                                "judge".format(raw))
            except ValueError:
                pass
        for label, raw in (("no-newline", b"1.0.5"), ("crlf", b"1.0.5\r\n"), ("prefixed", b"v1.0.5\n"),
                           ("leading-zero", b"01.0.5\n"), ("two-newlines", b"1.0.5\n\n"),
                           ("prerelease", b"1.0.5-rc1\n"), ("empty", b""),
                           ("dev-counter", b"1.2.0-dev.0\n"), ("dev-number", b"1.2.0-dev1\n"),
                           ("dev-upper", b"1.2.0-DEV\n"), ("dev-build", b"1.2.0+dev\n"),
                           ("dev-no-newline", b"1.2.0-dev"), ("dev-crlf", b"1.2.0-dev\r\n"),
                           ("dev-only", b"-dev\n"), ("dev-leading-zero", b"01.2.0-dev\n")):
            bad = pack_fixture("malformed-" + label, good_src)
            (bad / "VERSION").write_bytes(raw)
            code, out = capture(bad, False)
            if code != 2 or "not a bare MAJOR.MINOR.PATCH" not in out:
                failures.append("a malformed VERSION ({}) expected exit 2 naming its grammar, got {}\n{}".format(
                    label, code, out))
        linked = pack_fixture("symlink", good_src)
        (linked / "VERSION").unlink()
        (tmp / "outside-VERSION").write_bytes(b"1.0.5\n")
        os.symlink(str(tmp / "outside-VERSION"), str(linked / "VERSION"))
        code, out = capture(linked, False)
        if code != 2:
            failures.append("a symlinked VERSION expected exit 2 (never read through), got {}\n{}".format(code, out))
        hard = pack_fixture("hardlink", good_src)
        os.link(str(hard / "VERSION"), str(tmp / "hardlink-VERSION-twin"))
        code, out = capture(hard, False)
        if code != 2 or "hard links" not in out:
            failures.append("a hard-linked VERSION expected exit 2 naming the hard link, got {}\n{}".format(code, out))
        # An absent VERSION cannot be evaluated: exit 2 in both modes, naming the missing input, writing nothing.
        # The tree is generated clean at VERSION 1.0.5 first, so its outputs are drift-clean; deleting VERSION
        # must not turn the rule off.
        absent = pack_fixture("absent", good_src)
        code, out = capture(absent, False)
        if code != 0:
            failures.append("the absent-VERSION fixture expected a clean first generate at VERSION 1.0.5, got "
                            "{}\n{}".format(code, out))
        (absent / "VERSION").unlink()
        before = {p: p.read_bytes() for p in sorted(absent.joinpath(*ZIP_PARTS[:-1]).rglob("*")) if p.is_file()}
        for chk in (True, False):
            code, out = capture(absent, chk)
            if code != 2 or "the pack VERSION file is absent" not in out:
                failures.append("an absent VERSION expected exit 2 (cannot evaluate; {}), got {}\n{}".format(
                    "--check" if chk else "generate", code, out))
        after = {p: p.read_bytes() for p in sorted(absent.joinpath(*ZIP_PARTS[:-1]).rglob("*")) if p.is_file()}
        if after != before:
            failures.append("a refused absent-VERSION run must write nothing")
        for comp, pack, first, want_problem in (
                ("1.1.1", "1.2.0", None, True), ("1.2.0", "1.2.0", None, False), ("1.0.6", "1.1.0", None, False),
                ("1.0.6", "1.1.1", None, True), ("1.1.1", "1.1.1", None, False),
                ("1.0.0", "1.10.0", "1.9.0", True), ("1.0.0", "1.9.9", "1.10.0", False),
                ("1.0.6", "1.2.0-dev", None, False), ("1.2.0", "1.2.0-dev", None, False),
                ("1.0.6", "1.1.1-dev", None, False), ("1.0.0", "1.0.5-dev", None, False)):
            got = pack_alignment_problem("skill", comp, pack, first) is not None
            if got != want_problem:
                failures.append("pack_alignment_problem(skill {}, pack {}, first {}) expected {}, got {}".format(
                    comp, pack, first or PACK_ALIGN_FIRST_VERSION, "a problem" if want_problem else "none",
                    "a problem" if got else "none"))
        for first in (None, "1.9.0"):
            try:
                pack_alignment_problem("skill", "1.0.0", None, first)
                failures.append("pack_alignment_problem with no pack version (first {}) must raise "
                                "(cannot evaluate), not pass".format(first or PACK_ALIGN_FIRST_VERSION))
            except ValueError as exc:
                if "the pack VERSION file is absent" not in str(exc):
                    failures.append("pack_alignment_problem with no pack version raised for another reason: "
                                    "{}".format(exc))

        # 7c. Where the rule applies (resolve_pack_version). The legs above run in authoring trees (the fixture
        #     carries the marker), where the root VERSION is the pack version. The rule is a release-time rule of
        #     the authoring repository, so a tree WITHOUT the marker (an adopter's) is not re-checked and builds
        #     as before the rule existed: with no installed .aiqt/manifest.toml, with one at 1.0.5 or at 1.1.1
        #     (the shipped skill differing from it), or with an unparseable one, and whatever its own root VERSION
        #     is (1.1.1 or 1.2.0, which the skill differs from, another format, CRLF, absent, a dangling symlink,
        #     a directory), it generates and checks clean (red if the adopter's VERSION or manifest is read for
        #     the rule). The authoring tree reads VERSION and never the manifest: VERSION 1.1.1 under a stale
        #     manifest at 1.0.5 is refused.
        def adopter_fixture(label, src, manifest=None):
            fx = pack_fixture("adopter-" + label, src)
            (fx / ".aiqt" / "authoring.toml").unlink()
            if manifest is not None:
                (fx / ".aiqt" / "manifest.toml").write_text(manifest, encoding="utf-8")
            return fx

        for label, raw, manifest in (
                ("no-manifest", b"1.0.5\n", None),
                ("no-manifest-version-1.1.1", b"1.1.1\n", None),
                ("manifest-1.0.5", b"1.0.5\n", _installed_manifest_text("1.0.5")),
                ("manifest-1.1.1", b"0.4.0\n", _installed_manifest_text("1.1.1")),
                ("manifest-unparseable", b"1.0.5\n", "format-version = [\n"),
                ("version-1.2.0", b"1.2.0\n", _installed_manifest_text("1.0.5")),
                ("version-other-format", b"v2.3\n", None),
                ("version-crlf", b"0.4.0\r\n", None),
                ("version-absent", None, None),
                ("version-dangling-symlink", "link", None),
                ("version-directory", "dir", None)):
            fx = adopter_fixture(label, good_src, manifest)
            (fx / "VERSION").unlink()
            if raw == "link":
                os.symlink(str(tmp / "no-such-VERSION"), str(fx / "VERSION"))
            elif raw == "dir":
                (fx / "VERSION").mkdir()
            elif raw is not None:
                (fx / "VERSION").write_bytes(raw)
            for chk in (False, True):
                code, out = capture(fx, chk)
                if code != 0:
                    failures.append("an adopter tree ({}; skill {}) expected exit 0 ({}): the alignment rule is not "
                                    "re-checked outside the authoring tree, got {}\n{}".format(
                                        label, zip_versioned_version(), "--check" if chk else "generate", code, out))
        if resolve_pack_version(tmp / "pack-align-adopter-no-manifest") is not None:
            failures.append("resolve_pack_version must return None (rule not applied) in a tree without the "
                            "authoring marker")
        # The skill here is skill_version_off("1.1.1") with a matching versioned-zip literal, never the shipped
        # literal, so it differs from VERSION 1.1.1 before and after the cut.
        real_parts = ZIP_VERSIONED_PARTS
        try:
            off = skill_version_off("1.1.1")
            globals()["ZIP_VERSIONED_PARTS"] = ("site", "downloads", versioned_zip_basename(off))
            fx = pack_fixture("authoring-stale-manifest", _SKILL_SRC.replace("__ZIPVER__", off))
            (fx / ".aiqt" / "manifest.toml").write_text(_installed_manifest_text("1.0.5"), encoding="utf-8")
            (fx / "VERSION").write_bytes(b"1.1.1\n")
            for chk in (True, False):
                code, out = capture(fx, chk)
                if (code != 2 or "skill version '{}' differs from the pack version '1.1.1' (VERSION)".format(off)
                        not in out):
                    failures.append("an authoring tree at VERSION 1.1.1 with skill {} and a stale installed "
                                    "manifest at 1.0.5 expected exit 2 reading VERSION ({}), got {}\n{}".format(
                                        off, "--check" if chk else "generate", code, out))
        finally:
            globals()["ZIP_VERSIONED_PARTS"] = real_parts

        # 7c2. A deleted marker never switches the authoring repository to adopter mode. The second sign is its git
        #      index (authoring_marker_tracked): an authoring fixture generated clean at VERSION 1.0.5 is made a git
        #      repository with the marker tracked, then the marker is deleted, VERSION moved to 1.1.1 and a stale
        #      installed manifest at 1.0.5 left beside it (the review's MINOR A tree). Both modes are exit 2 naming
        #      the tracked marker, writing nothing (red if the git index is not consulted: the tree then reads as an
        #      adopter's and passes). The twin, the same tree whose git index never tracked the marker (an adopter's
        #      repository), passes in both modes, and a directory that is not a git work tree reads as untracked.
        #      The fixture git calls run under the shared fixture scrub (git_fixture_env: every GIT_* variable
        #      dropped, a scratch HOME and XDG_CONFIG_HOME, global and system config pinned to os.devnull), so an
        #      ambient or system git configuration (a core.excludesFile that ignores VERSION, a hook path) cannot
        #      fail or redirect the fixture's git add.
        if shutil.which("git") is None:
            failures.append("NOT RUN: the deleted-marker legs (no git on PATH)")
        else:
            from _git_fixture_env import git_fixture_env

            def git_fixture(label, track_marker):
                fx = pack_fixture("git-" + label, good_src)
                code, out = capture(fx, False)
                if code != 0:
                    failures.append("the {} git fixture expected a clean first generate at VERSION 1.0.5, got "
                                    "{}\n{}".format(label, code, out))
                tracked = [".aiqt/authoring.toml", "VERSION"] if track_marker else ["VERSION"]
                git_env = git_fixture_env()
                init = subprocess.run(["git", "-c", "init.defaultBranch=main", "-c", "core.fsmonitor=false", "init",
                                       "-q", str(fx)], capture_output=True, timeout=60, env=git_env, check=False)
                if init.returncode != 0:
                    failures.append("the {} git fixture: git init failed ({}): {!r}".format(
                        label, init.returncode, init.stderr))
                add = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(fx), "add", "--", *tracked],
                                     capture_output=True, timeout=60, env=git_env, check=False)
                if add.returncode != 0:
                    failures.append("the {} git fixture: git add failed ({}): {!r}".format(
                        label, add.returncode, add.stderr))
                (fx / ".aiqt" / "authoring.toml").unlink()
                (fx / ".aiqt" / "manifest.toml").write_text(_installed_manifest_text("1.0.5"), encoding="utf-8")
                (fx / "VERSION").write_bytes(b"1.1.1\n")
                return fx

            fx = git_fixture("marker-tracked-deleted", True)
            before = {p: p.read_bytes() for p in sorted(fx.joinpath(*ZIP_PARTS[:-1]).rglob("*")) if p.is_file()}
            for chk in (True, False):
                code, out = capture(fx, chk)
                if (code != 2 or "tracked in this tree's git index but absent on disk" not in out
                        or "git checkout -- .aiqt/authoring.toml" not in out):
                    failures.append("an authoring repository whose tracked marker was deleted (VERSION 1.1.1, skill "
                                    "{}, stale manifest at 1.0.5) expected exit 2 naming the tracked marker ({}), "
                                    "got {}\n{}".format(zip_versioned_version(), "--check" if chk else "generate",
                                                       code, out))
            after = {p: p.read_bytes() for p in sorted(fx.joinpath(*ZIP_PARTS[:-1]).rglob("*")) if p.is_file()}
            if after != before:
                failures.append("a run refused for a deleted tracked marker must write nothing")
            fx = git_fixture("marker-never-tracked", False)
            for chk in (False, True):
                code, out = capture(fx, chk)
                if code != 0:
                    failures.append("an adopter git repository that never tracked the marker (VERSION 1.1.1, skill "
                                    "{}) expected exit 0 ({}), got {}\n{}".format(
                                        zip_versioned_version(), "--check" if chk else "generate", code, out))
            if authoring_marker_tracked(tmp / "pack-align-adopter-no-manifest", ".aiqt/authoring.toml"):
                failures.append("authoring_marker_tracked must be False outside a git work tree")
        # 7d. The pack VERSION is read bounded and echoed cut, and a non-regular one is refused as an input.
        #     An oversized VERSION (a megabyte) is exit 2 naming the bound in a short message (red if it is read
        #     whole and echoed); _echo cuts a long value; a FIFO, a dangling symlink or a
        #     directory at VERSION is refused as an input, never told to git rm it (RELEASING.md), and a directory
        #     there is refused by the regular-file check with its descriptor closed (red if os.fdopen meets it
        #     first: "Is a directory" and a leaked descriptor).
        big = pack_fixture("version-oversized", good_src)
        (big / "VERSION").write_bytes(b"1.0.5\n" + b"0" * 1_000_000)
        for chk in (True, False):
            code, out = capture(big, chk)
            if code != 2 or "over {} bytes".format(PACK_VERSION_MAX_BYTES) not in out or len(out) > 2000:
                failures.append("a 1 MB VERSION expected exit 2 naming the {}-byte bound in a short message ({}), "
                                "got {} with {} characters of output".format(
                                    PACK_VERSION_MAX_BYTES, "--check" if chk else "generate", code, len(out)))
        if len(_echo("x" * 5000)) > _ECHO_MAX_CHARS + 40 or _echo("1.0.5\r\n") != repr("1.0.5\r\n"):
            failures.append("_echo must cut a long value and keep a short one whole")

        def plant_fifo(p):
            os.mkfifo(str(p))

        for label, plant in (("fifo", plant_fifo if hasattr(os, "mkfifo") else None),
                             ("dangling-symlink", lambda p: os.symlink(str(tmp / "no-such-VERSION"), str(p))),
                             ("directory", lambda p: p.mkdir())):
            if plant is None:
                failures.append("NOT RUN: a {} VERSION (no os.mkfifo on this platform)".format(label))
                continue
            fx = pack_fixture("version-input-" + label, good_src)
            (fx / "VERSION").unlink()
            plant(fx / "VERSION")
            for chk in (True, False):
                code, out = capture(fx, chk)
                if (code != 2 or "never git rm an input" not in out or "git rm VERSION" in out
                        or "Is a directory" in out):
                    failures.append("a {} VERSION expected exit 2 refusing it as an input, never git rm ({}), got "
                                    "{}\n{}".format(label, "--check" if chk else "generate", code, out))
        dir_fx = tmp / "pack-align-version-input-directory"
        probe_before = os.open(os.devnull, os.O_RDONLY)
        os.close(probe_before)
        dir_fd = _open_root(dir_fx)
        try:
            for _ in range(3):
                try:
                    _read_output(dir_fd, dir_fx, dir_fx / "VERSION", False, single_link=True, is_input=True)
                    failures.append("_read_output must refuse a directory at an input")
                except OSError:
                    pass
        finally:
            os.close(dir_fd)
        probe_after = os.open(os.devnull, os.O_RDONLY)
        os.close(probe_after)
        if probe_after != probe_before:
            failures.append("_read_output leaked a descriptor refusing a directory (lowest free descriptor {} "
                            "before, {} after)".format(probe_before, probe_after))
        # The pack version source changes no output byte, so no GENSRC_OUTPUTS entry declares it (gen_hooks too).
        for out_decl in GENSRC_OUTPUTS:
            if {"VERSION", ".aiqt/manifest.toml"} & set(out_decl["sources"]):
                failures.append("GENSRC_OUTPUTS {}: the pack version source is a check input, not a content "
                                "source; do not declare it".format(out_decl["target"]))

        # 8. The generator never deletes a file under site/downloads, and the top level is ALLOW-LISTED:
        #    a stale versioned zip, any aiqt-skill variant (case, separator, prefix, suffix, 'v', 'latest',
        #    a hidden or unicode-dash name) and ANY other undeclared entry, whatever its name, fails closed:
        #    a normal run exits 2 BEFORE writing anything (a drifted
        #    instructions file stays drifted), --check exits 1, each names the entry and git rm, and the
        #    entry is kept byte for byte. Removing the allow-list scan makes this leg fail (nothing else
        #    sees an extra entry); removing its normal-run exit-2 path makes the exit-2 assertion fail;
        #    reverting to the old aiqt[-_]skill name-pattern scan fails on the last six names. A name ending
        #    in a newline is not a versioned zip (is_versioned_zip uses fullmatch, since $ admits a final LF).
        foreign = ("aiqt-skill-0.0.0.zip", "aiqt-skill-backup.zip", "aiqt-skill-notes.zip",
                   "AIQT-skill-1.0.5.zip", "aiqt-skill-1.0.5.ZIP", "aiqt_skill-1.0.5.zip",
                   "aiqt-skill-latest.zip", "aiqt-skill-v1.0.5.zip", "aiqt-skill-1.0.5.zip.bak",
                   "aiqt-skill-1.0.5.zip\n", ".aiqt-skill-1.0.5.zip", "aiqtskill-1.0.5.zip",
                   "skill-aiqt-1.0.5.zip", "aiqt skill-1.0.5.zip", "aiqt\u2010skill-1.0.5.zip", "user-notes.txt")
        for i, fn in enumerate(foreign):
            fx = tmp / "foreign{}".format(i)
            fx.mkdir()
            _write_fixture(fx, good_src)
            capture(fx, False)  # generate a clean tree first
            entry = fx.joinpath(*ZIP_PARTS[:-1]) / fn
            entry.write_bytes(b"USER OWNED - NOT GENERATED")
            instr = fx.joinpath(*INSTRUCTIONS_PARTS)
            instr.write_text("local edit\n", encoding="utf-8")
            code, out = capture(fx, False)
            if (code != 2 or "latest-only" not in out or fn not in out or "git rm" not in out
                    or entry.read_bytes() != b"USER OWNED - NOT GENERATED"):
                failures.append("{} must make a normal run fail closed (exit 2, named, git rm, kept), got {} "
                                "(kept={})\n{}".format(fn, code, entry.exists(), out))
            if instr.read_text(encoding="utf-8") != "local edit\n":
                failures.append("{}: a normal run that fails latest-only must write nothing".format(fn))
            code, out = capture(fx, True)
            if code != 1 or "latest-only" not in out or fn not in out or not entry.exists():
                failures.append("{} expected --check exit 1 naming it, got {}\n{}".format(fn, code, out))
            # The strict MAJOR.MINOR.PATCH pattern: only aiqt-skill-0.0.0.zip reads as a stale versioned zip;
            # every other name is an undeclared entry. A loosened pattern misreads these.
            kind = "stale versioned zip" if i == 0 else "not an allowed entry"
            if kind not in out or is_versioned_zip(fn) != (i == 0):
                failures.append("{} expected to be classed as {!r}, got\n{}".format(fn, kind, out))
        # 8b. A stray flat versioned zip is named as a stale versioned zip, and a stray versioned zip's checksum
        #     file as a stale checksum file, each kept and named for git rm (normal run exit 2 writing nothing,
        #     --check exit 1). Narrowing _VERSIONED_ZIP to drop 'flat-', or dropping the is_versioned_sha branch
        #     of latest_only_problems, names the entry as "not an allowed entry" instead and fails here.
        for j, (fn, phrase) in enumerate((("aiqt-skill-flat-1.0.5.zip", "is a stale versioned zip;"),
                                          ("aiqt-skill-1.0.5.zip.sha256", "is a stale versioned zip checksum file"))):
            fx = tmp / "stale-name{}".format(j)
            fx.mkdir()
            _write_fixture(fx, good_src)
            capture(fx, False)  # generate a clean tree first
            entry = fx.joinpath(*ZIP_PARTS[:-1]) / fn
            entry.write_bytes(b"USER OWNED - NOT GENERATED")
            instr = fx.joinpath(*INSTRUCTIONS_PARTS)
            instr.write_text("local edit\n", encoding="utf-8")
            code, out = capture(fx, False)
            if (code != 2 or fn + " " + phrase not in out or "git rm" not in out
                    or entry.read_bytes() != b"USER OWNED - NOT GENERATED"
                    or instr.read_text(encoding="utf-8") != "local edit\n"):
                failures.append("a stray {} expected a normal run to fail closed naming it '{}' (exit 2, git rm, "
                                "kept, nothing written), got {}\n{}".format(fn, phrase, code, out))
            code, out = capture(fx, True)
            if code != 1 or fn + " " + phrase not in out or not entry.exists():
                failures.append("a stray {} expected --check exit 1 naming it '{}', got {}\n{}".format(
                    fn, phrase, code, out))

        # 9. Latest-only scans by lstat and refuses (never skips) a non-regular entry
        #    at a skill zip name; it also names a missing current copy. Each case is red if the scan reverts
        #    to os.path.isfile (a link to a file passes, a directory is skipped) or drops its lstat filter.
        latest = tmp / "latest"
        latest.mkdir()
        _write_fixture(latest, good_src)
        capture(latest, False)
        ldl = latest.joinpath(*ZIP_PARTS[:-1])
        found = versioned_zips(latest)
        if found != [ZIP_VERSIONED_PARTS[-1]]:
            failures.append("a clean tree must hold exactly the current versioned zip, got {}".format(found))
        alias_bytes = latest.joinpath(*ZIP_PARTS).read_bytes()
        cases = (
            ("directory", "aiqt-skill-0.0.1.zip", lambda p: p.mkdir()),
            ("symlink to a directory", "aiqt-skill-0.0.1.zip",
             lambda p: os.symlink(str(latest.joinpath(*RESERVED_PARTS)), str(p))),
            ("dangling symlink", "aiqt-skill-0.0.1.zip", lambda p: os.symlink(str(tmp / "nowhere"), str(p))),
            ("symlink to a regular zip", "aiqt-skill-0.0.1.zip",
             lambda p: os.symlink(str(latest.joinpath(*ZIP_PARTS)), str(p))),
            ("case-variant directory", "AIQT-Skill-0.0.1.ZIP", lambda p: p.mkdir()),
        )
        for label, fn, make in cases:
            entry = ldl / fn
            make(entry)
            for chk, want in ((True, 1), (False, 2)):
                code, out = capture(latest, chk)
                if code != want or "not a regular file" not in out or fn not in out:
                    failures.append("a {} at {} expected exit {} (not a regular file), got {}\n{}".format(
                        label, fn, want, code, out))
            if not os.path.lexists(entry):
                failures.append("a {} at {} must be kept, never deleted".format(label, fn))
            (entry.rmdir if (entry.is_dir() and not entry.is_symlink()) else entry.unlink)()
        # The current versioned zip replaced by a symlink to the alias: the scan names it (exit 1 on --check,
        # not the exit-2 read refusal a scan without lstat would fall through to); a normal run refuses.
        cur = latest.joinpath(*ZIP_VERSIONED_PARTS)
        cur.unlink()
        os.symlink(ZIP_PARTS[-1], str(cur))
        code, out = capture(latest, True)
        if code != 1 or "not a regular file" not in out or ZIP_VERSIONED_PARTS[-1] not in out:
            failures.append("a symlinked current versioned zip expected --check exit 1 (not a regular file), "
                            "got {}\n{}".format(code, out))
        code, out = capture(latest, False)
        if code != 2 or not cur.is_symlink() or latest.joinpath(*ZIP_PARTS).read_bytes() != alias_bytes:
            failures.append("a symlinked current versioned zip expected a normal run to refuse (exit 2, link "
                            "and alias untouched), got {}\n{}".format(code, out))
        cur.unlink()
        code, out = capture(latest, True)
        if code != 1 or "latest-only" not in out or "found 0" not in out:
            failures.append("a missing current versioned zip expected latest-only drift (exit 1, found 0), "
                            "got {}\n{}".format(code, out))
        code, out = capture(latest, False)
        if code != 0 or versioned_zips(latest) != [ZIP_VERSIONED_PARTS[-1]]:
            failures.append("regen expected to restore exactly the current versioned zip, got {}\n{}".format(
                code, out))
        code, out = capture(latest, True)
        if code != 0:
            failures.append("after restoring the current zip, --check expected exit 0, got {}\n{}".format(
                code, out))
        if any(n.endswith(".tmp") for n in os.listdir(ldl)):
            failures.append("a normal run left a temporary file behind: {}".format(sorted(os.listdir(ldl))))

        # 10. No write goes through a link. A symlink at a generated output (the instructions file) or a
        #     symlinked reserved directory, each pointing at a file or directory OUTSIDE the tree, is refused
        #     (exit 2 in both modes) and the outside content is unchanged. Reverting _write_output to
        #     Path.write_text, or dropping the lstat walk, overwrites the outside file and fails here.
        outside = tmp / "outside"
        outside.mkdir()
        victim = outside / "victim.txt"
        victim.write_bytes(b"precious user data")
        wl = tmp / "writelink"
        wl.mkdir()
        _write_fixture(wl, good_src)
        capture(wl, False)
        instr = wl.joinpath(*INSTRUCTIONS_PARTS)
        instr.unlink()
        os.symlink(str(victim), str(instr))
        # The allow-list scan sees the link first (a non-regular entry at a declared name): --check drift
        # (exit 1), a normal run fails closed (exit 2) before writing anything, outside content unchanged.
        for chk, want in ((True, 1), (False, 2)):
            code, out = capture(wl, chk)
            if (code != want or "not a regular file" not in out
                    or victim.read_bytes() != b"precious user data"):
                failures.append("a symlinked output expected exit {} naming it (not a regular file) with "
                                "the outside file unchanged (check={}), got {}\n{}".format(
                                    want, chk, code, out))
        # The writer itself refuses a link (not only the read before it), and leaves no temporary file.
        wl_fd = _open_root(wl)
        try:
            _write_output(wl_fd, wl, instr, "overwrite attempt\n")
            failures.append("_write_output must refuse a symlinked target (OSError)")
        except OSError:
            pass
        finally:
            os.close(wl_fd)
        if victim.read_bytes() != b"precious user data" or not instr.is_symlink():
            failures.append("_write_output wrote through a symlink to a file outside the tree")
        instr.unlink()
        capture(wl, False)
        # The outside directory holds byte-exact copies of the generated reserved files plus a user file, so
        # no reserved write is due and only the reserved-dir lstat guard stops the orphan removal from
        # deleting the user file through the link.
        rdir = wl.joinpath(*RESERVED_PARTS)
        outdir = tmp / "outside-reserved"
        shutil.copytree(str(rdir), str(outdir))
        user_file = outdir / "user-notes.txt"
        user_file.write_bytes(b"precious user data")
        shutil.rmtree(rdir)
        os.symlink(str(outdir), str(rdir))
        for chk in (True, False):
            code, out = capture(wl, chk)
            if code != 2 or "refusing" not in out or user_file.read_bytes() != b"precious user data":
                failures.append("a symlinked reserved directory expected exit 2 with the outside tree unchanged "
                                "(check={}), got {} (user file kept={})\n{}".format(
                                    chk, code, user_file.exists(), out))
        # With the corpus absent there are no outputs to read or write, so the reserved-dir guard alone stops
        # the orphan removal from following the link and deleting every outside file.
        shutil.rmtree(wl.joinpath(*CORPUS_PARTS))
        code, out = capture(wl, False)
        if code != 2 or "refusing" not in out or not user_file.exists():
            failures.append("an absent corpus with a symlinked reserved directory expected exit 2 with the "
                            "outside tree unchanged, got {} (user file kept={})\n{}".format(
                                code, user_file.exists(), out))

        # 11. A symlinked PARENT directory: site/downloads replaced by a symlink to an outside directory
        #     that itself looks like a plausible downloads tree (so the allow-list scan, which lists
        #     through the path, stays clean) with a drifted instructions file. The descriptor walk opens
        #     every component with O_NOFOLLOW, so both modes refuse (exit 2) and the outside victim is
        #     unchanged. Red if the walk binds only the final component or follows a symlinked parent,
        #     or if reads and writes revert to re-resolved paths.
        pswap = tmp / "parentswap"
        pswap.mkdir()
        _write_fixture(pswap, good_src)
        capture(pswap, False)
        dl = pswap.joinpath(*ZIP_PARTS[:-1])
        out_dl = tmp / "outside-downloads"
        shutil.copytree(str(dl), str(out_dl))
        pvictim = out_dl / INSTRUCTIONS_PARTS[-1]
        pvictim.write_bytes(b"precious outside")
        os.rename(str(dl), str(dl) + ".real")
        os.symlink(str(out_dl), str(dl))
        for chk in (True, False):
            code, out = capture(pswap, chk)
            if code != 2 or "refusing" not in out or pvictim.read_bytes() != b"precious outside":
                failures.append("a symlinked site/downloads parent expected exit 2 refusing with the "
                                "outside file unchanged (check={}), got {}\n{}".format(chk, code, out))
        os.unlink(str(dl))
        os.rename(str(dl) + ".real", str(dl))

        # 12. Both reviews' RACE reproduction, pinned at two boundaries. (a) tempfile.mkstemp is patched to
        #     swap site/downloads for a symlink to an outside directory the moment a temporary file is
        #     requested: the shipped writer never asks for a path-resolved temporary file, so the swap never
        #     fires and the regen succeeds; a writer that re-resolves the path at its write boundary (the
        #     raced lstat-then-mkstemp-then-os.replace shape) trips the swap, writes the outside victim and
        #     goes red. (b) _open_dir_fd is wrapped to perform the SAME swap right after the parent
        #     descriptor is handed back: the held descriptor pins the real directory, so the write lands
        #     there and the outside victim stays unchanged even though the path now points outside.
        race = tmp / "race"
        race.mkdir()
        _write_fixture(race, good_src)
        capture(race, False)
        rdl = race.joinpath(*ZIP_PARTS[:-1])
        rout = tmp / "outside-race"
        rout.mkdir()
        rvictim = rout / INSTRUCTIONS_PARTS[-1]
        rvictim.write_bytes(b"precious outside")
        swap_state = dict(done=False)

        def _swap_once():
            if not swap_state["done"] and not os.path.islink(str(rdl)):
                os.rename(str(rdl), str(rdl) + ".real")
                os.symlink(str(rout), str(rdl))
                swap_state["done"] = True

        instr_r = race.joinpath(*INSTRUCTIONS_PARTS)
        instr_r.write_text("stale local edit\n", encoding="utf-8")  # a write is due
        real_mkstemp = tempfile.mkstemp

        def _swapping_mkstemp(*args, **kwargs):
            _swap_once()
            return real_mkstemp(*args, **kwargs)

        tempfile.mkstemp = _swapping_mkstemp
        try:
            code, out = capture(race, False)
        finally:
            tempfile.mkstemp = real_mkstemp
        if rvictim.read_bytes() != b"precious outside":
            failures.append("the mkstemp-boundary parent swap reached the outside victim: a write "
                            "re-resolved a path at its write boundary\n{}".format(out))
        if swap_state["done"]:  # only a path-resolving writer requests a temporary file by path
            os.unlink(str(rdl))
            os.rename(str(rdl) + ".real", str(rdl))
        elif code != 0 or instr_r.read_text(encoding="utf-8") == "stale local edit\n":
            failures.append("the race fixture regen expected exit 0 with the drifted output rewritten, "
                            "got {}\n{}".format(code, out))

        swap_state["done"] = False
        instr_r.write_text("stale local edit\n", encoding="utf-8")
        real_walk = _open_dir_fd

        def _swapping_walk(root_fd_, rel_parts, target_rel, create=False):
            fd = real_walk(root_fd_, rel_parts, target_rel, create=create)
            _swap_once()
            return fd

        race_fd = _open_root(race)
        try:
            globals()["_open_dir_fd"] = _swapping_walk
            _write_output(race_fd, race, instr_r, "generated replacement\n")
        finally:
            globals()["_open_dir_fd"] = real_walk
            os.close(race_fd)
        moved = Path(str(rdl) + ".real") if swap_state["done"] else rdl
        if rvictim.read_bytes() != b"precious outside":
            failures.append("the descriptor-boundary parent swap reached the outside victim")
        if (moved / INSTRUCTIONS_PARTS[-1]).read_text(encoding="utf-8") != "generated replacement\n":
            failures.append("a write with the parent swapped after the descriptor walk must land in the "
                            "pinned real directory, not follow the new path")
        if swap_state["done"]:
            os.unlink(str(rdl))
            os.rename(str(moved), str(rdl))

        # 12c. The same swap fired at the WRITE BOUNDARY itself, whatever call reaches it first: os.open with
        #      O_CREAT, os.replace/os.rename, builtins.open or io.open in a writing mode, or tempfile.mkstemp.
        #      The shipped writer creates its temporary file at the held parent descriptor, so the write lands
        #      in the pinned real directory and the outside victim is unchanged. Red for a path-based writer
        #      of ANY shape (a lstat check then an O_EXCL temporary file by full path and os.replace by path,
        #      Path.write_text, mkstemp), which resolves the swapped path after the swap and writes outside.
        #      This pins descriptor anchoring as a property of the writer; it is not a claim of defence
        #      against a concurrent writer (module docstring, threat model).
        import builtins
        b_state = dict(done=False)
        real_os_open, real_replace, real_rename = os.open, os.replace, os.rename
        real_bopen, real_ioopen, real_mkstemp2 = builtins.open, io.open, tempfile.mkstemp

        def _swap_boundary():
            if not b_state["done"]:
                b_state["done"] = True
                real_rename(str(rdl), str(rdl) + ".real")
                os.symlink(str(rout), str(rdl))

        def _b_os_open(path_, flags, *a, **k):
            if flags & os.O_CREAT:
                _swap_boundary()
            return real_os_open(path_, flags, *a, **k)

        def _b_replace(*a, **k):
            _swap_boundary()
            return real_replace(*a, **k)

        def _b_rename(*a, **k):
            _swap_boundary()
            return real_rename(*a, **k)

        def _b_fopen(real):
            def _f(file, mode="r", *a, **k):
                if any(c in mode for c in "wax+"):
                    _swap_boundary()
                return real(file, mode, *a, **k)
            return _f

        def _b_mkstemp(*a, **k):
            _swap_boundary()
            return real_mkstemp2(*a, **k)

        instr_r.write_text("stale local edit\n", encoding="utf-8")
        race_fd = _open_root(race)
        try:
            os.open, os.replace, os.rename = _b_os_open, _b_replace, _b_rename
            builtins.open, io.open, tempfile.mkstemp = _b_fopen(real_bopen), _b_fopen(real_ioopen), _b_mkstemp
            _write_output(race_fd, race, instr_r, "boundary replacement\n")
        except OSError as exc:
            failures.append("the write-boundary swap made the writer fail: {}".format(exc))
        finally:
            os.open, os.replace, os.rename = real_os_open, real_replace, real_rename
            builtins.open, io.open, tempfile.mkstemp = real_bopen, real_ioopen, real_mkstemp2
            os.close(race_fd)
        moved = Path(str(rdl) + ".real") if b_state["done"] else rdl
        if rvictim.read_bytes() != b"precious outside":
            failures.append("the write-boundary parent swap reached the outside victim: the writer resolved "
                            "a path at its write boundary")
        if (moved / INSTRUCTIONS_PARTS[-1]).read_text(encoding="utf-8") != "boundary replacement\n":
            failures.append("a write with the parent swapped at the write boundary must land in the pinned "
                            "real directory")
        if not b_state["done"]:
            failures.append("the write-boundary swap never fired: the writer created no file")
        else:
            os.unlink(str(rdl))
            os.rename(str(moved), str(rdl))

        # 13. A hard link at a declared output is refused and named in both modes (exit 2), never read and
        #     accepted, whether its content matches (--check must not pass it) or has drifted (a normal
        #     run regenerated it silently); both names keep their bytes. Red if the link-count refusal is
        #     dropped. The writer itself still never writes THROUGH a hard link: it renames a fresh inode over
        #     the directory entry, so the outside name keeps its bytes (and the output drops to one link). Red
        #     for any writer that opens the existing output in place (truncating the shared inode).
        hard = tmp / "hardlink"
        hard.mkdir()
        _write_fixture(hard, good_src)
        capture(hard, False)
        instr_h = hard.joinpath(*INSTRUCTIONS_PARTS)
        fresh = instr_h.read_text(encoding="utf-8")
        outside_h = tmp / "outside-hardlink.txt"
        os.link(str(instr_h), str(outside_h))
        for edit in (None, "stale local edit\n"):  # matching content, then drifted (updates BOTH names)
            if edit is not None:
                instr_h.write_text(edit, encoding="utf-8")
            for chk in (True, False):
                code, out = capture(hard, chk)
                if (code != 2 or "hard links" not in out or INSTRUCTIONS_PARTS[-1] not in out
                        or "remove it with git rm" not in out or "is an input" in out
                        or outside_h.read_text(encoding="utf-8") != (edit or fresh)
                        or os.lstat(str(instr_h)).st_nlink != 2):
                    failures.append("a hard-linked output ({}) expected exit 2 naming it with both names "
                                    "unchanged (check={}), got {}\n{}".format(
                                        "drifted" if edit else "matching", chk, code, out))
        hard_fd = _open_root(hard)
        try:
            _write_output(hard_fd, hard, instr_h, fresh)
        finally:
            os.close(hard_fd)
        if outside_h.read_text(encoding="utf-8") != "stale local edit\n":
            failures.append("the writer wrote through the shared inode of a hard-linked output")
        if instr_h.read_text(encoding="utf-8") != fresh or os.lstat(str(instr_h)).st_nlink != 1:
            failures.append("writing over a hard-linked output must replace the directory entry with a fresh "
                            "single-link inode")

        # 14. The evidence currency gate: docs/evidence.md must name the declared skill version in its
        #     install-page sentence. A stale version or a missing sentence is --check drift (exit 1) naming
        #     docs/evidence.md; the current version is clean. Red if the gate is removed.
        evid = tmp / "evidence"
        evid.mkdir()
        _write_fixture(evid, good_src)
        capture(evid, False)
        ev_md = evid.joinpath(*EVIDENCE_PARTS)
        ev_md.write_text("The chat skill now served from the install page is 0.0.1, under the Apache "
                         "License 2.0.\n", encoding="utf-8")
        code, out = capture(evid, True)
        if code != 1 or "docs/evidence.md" not in out or zip_versioned_version() not in out:
            failures.append("a stale evidence skill version expected --check exit 1 naming docs/evidence.md "
                            "and the declared version, got {}\n{}".format(code, out))
        ev_md.write_text("An unrelated page with no such sentence.\n", encoding="utf-8")
        code, out = capture(evid, True)
        if code != 1 or "docs/evidence.md" not in out:
            failures.append("a missing evidence sentence expected --check exit 1, got {}\n{}".format(
                code, out))
        ver = zip_versioned_version()
        cur_line = "The chat skill now served from the install page is {} under the Apache License 2.0.\n"
        # The canonical-form rule: the raw page must mention 'served from the'
        # exactly once, in the one plain canonical sentence. Each of these is drift (exit 1) naming the page:
        # a second mention, styled, linked or commented; a current sentence with markup or an entity between
        # the phrase and the version, or capitalized, wrapped or commented; and a version followed by anything
        # but a space, tab, newline, the end or a '.' (markup around the whole sentence is out of scope).
        # Red if the gate reads only the first mention, counts only plain or only lower-case mentions (drops
        # re.I), strips comments, models rendering, or relaxes the version's end (a bare '<' or a non-ASCII
        # space after it).
        bad_pages = (
            ("a second conflicting sentence", cur_line.format(ver) + cur_line.format("0.0.1")),
            ("a second sentence wrapped across lines", cur_line.format(ver)
             + "It was\nserved from the install\npage is 0.0.1 before.\n"),
            ("the one sentence wrapped across lines",
             "The chat skill now served from the install\npage is {}.\n".format(ver)),
            ("a trailing version component", cur_line.format(ver + ".9")),
            ("a pre-release suffix", cur_line.format(ver + "-rc1")),
            ("an entity-escaped pre-release suffix", cur_line.format(ver + "&#45;rc1")),
            ("a comma after the version", "The chat skill now served from the install page is {}, under the "
             "Apache License 2.0.\n".format(ver)),
            ("a sentence only inside an HTML comment", "<!-- " + cur_line.format(ver) + " -->\n"),
            ("a sentence only inside an unclosed HTML comment", "<!-- " + cur_line.format(ver)),
            ("a stale mention inside a comment in a later paragraph", cur_line.format(ver)
             + "\nRelease note: served from the install page is {} today <!-- served from the install page is "
               "0.0.1 --> end.\n".format(ver)),
            ("a stale stripped-comment mention before the current sentence",
             "<!-- " + cur_line.format("0.0.1") + " -->\n" + cur_line.format(ver)),
            ("a stale bold mention beside the current one",
             cur_line.format(ver) + "Also served from the install page is <b>0.0.1</b>.\n"),
            ("a stale linked mention beside the current one",
             cur_line.format(ver) + 'served from the <a href="/install">install page</a> is 0.0.1\n'),
            ("a stale strong second sentence", cur_line.format(ver)
             + "The chat skill now served from the install page is <strong>0.0.1</strong>.\n"),
            ("a bold current version", cur_line.format("<b>" + ver + "</b>")),
            ("a code current version", cur_line.format("<code>" + ver + "</code>")),
            ("a strong current version", cur_line.format("<strong>" + ver + "</strong>")),
            ("a Markdown-emphasis current version", cur_line.format("**" + ver + "**")),
            ("a linked install page in the current sentence",
             'The chat skill now served from the <a href="/install">install page</a> is {}.\n'.format(ver)),
            ("a non-breaking-space entity before the version",
             "The chat skill now served from the install page is&nbsp;{}.\n".format(ver)),
            ("a capitalized current sentence", "Served from the install page is {}.\n".format(ver)),
            ("a stale capitalized second sentence beside the current one",
             cur_line.format(ver) + "Served from the install page is 0.0.1.\n"),
            ("a span-wrapped pre-release suffix", cur_line.format(ver + "<span>-rc1</span>")),
            ("an empty-comment pre-release suffix", cur_line.format(ver + "<!---->-rc1")),
            ("a bold pre-release suffix", cur_line.format(ver + "<b>-rc1</b>")),
            ("a hair space before a trailing component", cur_line.format(ver + "\u200a.9")),
            ("a non-breaking space after the version", cur_line.format(ver + "\u00a0")),
            ("a hair space after the sentence dot", cur_line.format(ver + ".\u200a9")),
        )
        for label, text in bad_pages:
            ev_md.write_text(text, encoding="utf-8")
            code, out = capture(evid, True)
            if code != 1 or "docs/evidence.md" not in out or "plain canonical sentence" not in out:
                failures.append("{} on the evidence page expected --check exit 1 naming docs/evidence.md and "
                                "the plain canonical sentence, got {}\n{}".format(label, code, out))
        ev_md.unlink()
        code, out = capture(evid, True)
        if code != 1 or "docs/evidence.md" not in out or "missing" not in out:
            failures.append("a missing evidence page expected --check exit 1 naming it missing, got {}\n{}".format(
                code, out))
        # Clean: the one plain canonical sentence, its version followed by a space, the end of the page or a
        # dot (itself followed by a space, tab, newline, '<' or the end), including the current page's own
        # list item.
        page_li = ('      <li><b style="color:var(--ink)">Version:</b> 1.0.5, the chat-assistant Skill. The chat '
                   'skill now served from the install page is {} under the Apache License 2.0.</li>\n')
        for text in (cur_line.format(ver), page_li.format(ver),
                     "The chat skill now served from the install page is {}.\n".format(ver),
                     "<p>The chat skill now served from the install page is {}.</p>\n".format(ver),
                     "The chat skill now served from the install page is {}".format(ver),
                     "The chat skill now served from the install page is {}\t".format(ver),
                     "The chat skill now served from the install page is {}\n".format(ver)):
            ev_md.write_text(text, encoding="utf-8")
            code, out = capture(evid, True)
            if code != 0:
                failures.append("a current evidence sentence expected --check exit 0, got {} for {!r}\n{}".format(
                    code, text, out))

        # 15. O_EXCL on the temporary file: the name source is patched to return the name of an existing
        #     user file first. The writer must leave that file byte for byte and still write the output under
        #     a fresh name. Red if O_EXCL is dropped (the existing file is opened, overwritten and renamed
        #     over the output).
        coll = tmp / "collision"
        coll.mkdir()
        _write_fixture(coll, good_src)
        capture(coll, False)
        instr_c = coll.joinpath(*INSTRUCTIONS_PARTS)
        planted_name = ".{}.c0111de5.tmp".format(INSTRUCTIONS_PARTS[-1])
        planted = instr_c.parent / planted_name
        planted.write_bytes(b"USER OWNED COLLISION")
        real_temp_name = _temp_name
        names = [planted_name]

        def _colliding_name(name):
            return names.pop(0) if names else real_temp_name(name)

        coll_fd = _open_root(coll)
        try:
            globals()["_temp_name"] = _colliding_name
            _write_output(coll_fd, coll, instr_c, "GENERATED\n")
        except OSError as exc:
            failures.append("a temporary-name collision must be retried, not fail: {}".format(exc))
        finally:
            globals()["_temp_name"] = real_temp_name
            os.close(coll_fd)
        if not planted.exists() or planted.read_bytes() != b"USER OWNED COLLISION":
            failures.append("an existing file at the temporary name was opened or replaced (O_EXCL missing)")
        if instr_c.read_text(encoding="utf-8") != "GENERATED\n":
            failures.append("after a temporary-name collision the output must still be written")

        # 16. O_NOFOLLOW on the reopen after mkdir: os.mkdir is patched so the directory it creates is
        #     replaced by a symlink to an outside directory before the writer reopens it. The writer must
        #     refuse (OSError) with the outside file unchanged. Red if the post-mkdir reopen follows links.
        mk = tmp / "mkdirswap"
        mk.mkdir()
        _write_fixture(mk, good_src)
        capture(mk, False)
        shutil.rmtree(mk.joinpath(*RESERVED_PARTS))
        mk_out = tmp / "outside-mkdir"
        mk_out.mkdir()
        mk_victim = mk_out / "SKILL.md"
        mk_victim.write_bytes(b"PRECIOUS")
        real_mkdir = os.mkdir

        def _swapping_mkdir(path_, mode=0o777, *, dir_fd=None):
            real_mkdir(path_, mode, dir_fd=dir_fd)
            if os.path.basename(str(path_)) == RESERVED_PARTS[-1]:
                os.rmdir(path_, dir_fd=dir_fd)
                os.symlink(str(mk_out), path_, dir_fd=dir_fd)

        mk_fd = _open_root(mk)
        try:
            os.mkdir = _swapping_mkdir
            _write_output(mk_fd, mk, mk.joinpath(*RESERVED_PARTS) / "SKILL.md", "GENERATED\n")
            failures.append("a symlink found at a just-created directory must be refused (OSError)")
        except OSError:
            pass
        finally:
            os.mkdir = real_mkdir
            os.close(mk_fd)
        if mk_victim.read_bytes() != b"PRECIOUS" or len(os.listdir(str(mk_out))) != 1:
            failures.append("the post-mkdir reopen followed a symlink and wrote outside the tree")

        # 17. O_NONBLOCK on every read: a FIFO at a reserved output name must be refused at once (exit 2 in
        #     both modes, the FIFO kept), never block the run. Bounded by a 10 s alarm; red if the read opens
        #     without O_NONBLOCK (the open blocks until the alarm fires).
        if hasattr(os, "mkfifo") and hasattr(signal, "SIGALRM"):
            ff = tmp / "fifo"
            ff.mkdir()
            _write_fixture(ff, good_src)
            capture(ff, False)
            fifo = ff.joinpath(*RESERVED_PARTS) / "SKILL.md"
            fifo.unlink()
            os.mkfifo(str(fifo))

            class _Blocked(Exception):
                pass

            def _on_alarm(signum, frame):
                raise _Blocked()

            prev = signal.signal(signal.SIGALRM, _on_alarm)
            try:
                for chk in (True, False):
                    signal.alarm(10)
                    try:
                        code, out = capture(ff, chk)
                    except _Blocked:
                        code, out = "blocked", "(the read of a FIFO blocked until the alarm)"
                    finally:
                        signal.alarm(0)
                    if code != 2 or "regular file" not in out or not stat.S_ISFIFO(os.lstat(str(fifo)).st_mode):
                        failures.append("a FIFO at a reserved output expected exit 2 at once with the FIFO "
                                        "kept (check={}), got {}\n{}".format(chk, code, out))
            finally:
                signal.signal(signal.SIGALRM, prev)

        # 18. An untracked leftover (an interrupted run's temporary file) is named with BOTH removal commands:
        #     git rm fails on an untracked path. Pinned at the top level and in the reserved tree.
        left = tmp / "leftover"
        left.mkdir()
        _write_fixture(left, good_src)
        capture(left, False)
        for parts in (ZIP_PARTS[:-1], RESERVED_PARTS):
            lf = left.joinpath(*parts) / ".{}.9ec4344a.tmp".format(INSTRUCTIONS_PARTS[-1])
            lf.write_bytes(b"partial")
            lrel = lf.relative_to(left).as_posix()
            code, out = capture(left, False)
            if code != 2 or "rm {} if untracked".format(lrel) not in out or "git rm {}".format(lrel) not in out:
                failures.append("an untracked leftover {} expected exit 2 naming 'git rm ... if tracked, or rm "
                                "... if untracked', got {}\n{}".format(lrel, code, out))
            lf.unlink()

        # 19. Both scans run BEFORE any write: an orphan in the reserved tree makes a normal run exit 2 with a
        #     drifted output left exactly as it was. Red if the orphan scan runs after the write loops.
        ob = tmp / "orphanfirst"
        ob.mkdir()
        _write_fixture(ob, good_src)
        capture(ob, False)
        (ob.joinpath(*RESERVED_PARTS) / ".SKILL.md.deadbeef.tmp").write_bytes(b"orphan")
        instr_o = ob.joinpath(*INSTRUCTIONS_PARTS)
        instr_o.write_text("local edit\n", encoding="utf-8")
        code, out = capture(ob, False)
        if code != 2 or "orphan" not in out or instr_o.read_text(encoding="utf-8") != "local edit\n":
            failures.append("an orphan in the reserved tree expected a normal run to exit 2 having written "
                            "nothing, got {} (output unchanged={})\n{}".format(
                                code, instr_o.read_text(encoding="utf-8") == "local edit\n", out))

        # 20. The repository root is opened ONCE per run and EVERY walk starts from that descriptor: the
        #     fixture's root path is swapped for a symlink to an outside look-alike tree right after the run
        #     opens it. The look-alike differs from the real tree once per walk, so a walk that reopens the
        #     root by path goes red whichever walk it is: its instructions file is
        #     current while the real one is drifted (an output READER that reopens sees no drift and the real
        #     file stays drifted); each input this generator reads differs (its LICENSE, its skill-source.md body
        #     and its hooks-manifest author name, so an input read that reopens renders outside content into
        #     the real outputs); its outputs' inodes are recorded (a WRITER that reopens replaces one); an
        #     orphan sits in its reserved tree (an ORPHAN SCAN that reopens exits 2); an undeclared entry sits in
        #     its site/downloads (an ALLOW-LIST scan that reopens exits 2); and its evidence page names a stale
        #     version, so a second leg runs --check with the same swap on the now current real tree (the
        #     EVIDENCE read that reopens reports drift, exit 1). Each leg also asserts the swap ran, so a run that
        #     bypasses _open_root (and so is never swapped) goes red instead of passing vacuously.
        rp = tmp / "rootpin"
        rp.mkdir()
        _write_fixture(rp, good_src)
        capture(rp, False)
        rp_out = tmp / "outside-root"
        shutil.copytree(str(rp), str(rp_out))
        rp_out.joinpath(*RESERVED_PARTS, "outside-orphan.md").write_bytes(b"outside orphan")
        rp_out.joinpath(*ZIP_PARTS[:-1], "outside-entry.txt").write_bytes(b"outside entry")
        rp_out.joinpath(*LICENSE_PARTS).write_text("OUTSIDE LICENSE TEXT\n", encoding="utf-8")
        rp_out.joinpath(*SKILL_SRC_PARTS).write_text(
            good_src.replace("Self-test AIQT body.", "OUTSIDE SKILL SOURCE BODY."), encoding="utf-8")
        rp_out.joinpath(*IDENTITY_MANIFEST_PARTS).write_text(
            '[plugin]\nauthor-name = "Outside Operator"\nhomepage = "https://outside.test"\n', encoding="utf-8")
        rp_out.joinpath(*EVIDENCE_PARTS).write_text(
            "The chat skill now served from the install page is 0.0.1 under the Apache License 2.0.\n",
            encoding="utf-8")
        rp_inodes = dict(("/".join(p), os.lstat(str(rp_out.joinpath(*p))).st_ino)
                         for p in (INSTRUCTIONS_PARTS, ZIP_PARTS, ZIP_VERSIONED_PARTS, RESERVED_PARTS + ("SKILL.md",)))
        rp_license = rp.joinpath(*LICENSE_PARTS).read_text(encoding="utf-8")
        rp.joinpath(*INSTRUCTIONS_PARTS).write_text("local edit\n", encoding="utf-8")
        real_open_root = _open_root
        rp_state = dict(done=False)

        def _swapping_open_root(root_):
            fd = real_open_root(root_)
            if not rp_state["done"]:
                rp_state["done"] = True
                os.rename(str(rp), str(rp) + ".real")
                os.symlink(str(rp_out), str(rp))
            return fd

        globals()["_open_root"] = _swapping_open_root
        try:
            code, out = capture(rp, False)
        finally:
            globals()["_open_root"] = real_open_root
        if not rp_state["done"]:
            failures.append("the regen never opened its root through _open_root, so the root swap never ran "
                            "(the root-pin leg proves nothing)\n{}".format(out))
        rp_real = Path(str(rp) + ".real") if rp_state["done"] else rp
        for parts in (INSTRUCTIONS_PARTS, RESERVED_PARTS + ("SKILL.md",)):
            rp_text = rp_real.joinpath(*parts).read_text(encoding="utf-8")
            for marker in ("OUTSIDE SKILL SOURCE BODY", "Outside Operator"):
                if marker in rp_text:
                    failures.append("an input read reopened the root by path and rendered {!r} into {}".format(
                        marker, "/".join(parts)))
        moved = [p for p, ino in sorted(rp_inodes.items()) if os.lstat(str(rp_out / p)).st_ino != ino]
        if moved:
            failures.append("a walk reopened the root by path and wrote the outside tree ({})\n{}".format(
                ", ".join(moved), out))
        if code != 0 or rp_real.joinpath(*INSTRUCTIONS_PARTS).read_text(encoding="utf-8") == "local edit\n":
            failures.append("with the root pinned once, the regen expected exit 0 writing the real tree (red if "
                            "a reader, orphan scan or allow-list scan reopens the root by path), got "
                            "{}\n{}".format(code, out))
        with zipfile.ZipFile(str(rp_real.joinpath(*ZIP_PARTS))) as rp_zip:
            if rp_zip.read(LICENSE_MEMBER).decode("utf-8") != rp_license:
                failures.append("an input read reopened the root by path and packed the outside LICENSE")
        # Second leg, --check with the same swap: the real tree is now current, so exit 0; red if the evidence
        # read (or any other --check walk) reopens the root and sees the outside tree.
        if rp_state["done"]:
            os.unlink(str(rp))
            os.rename(str(rp_real), str(rp))
        rp_state["done"] = False
        globals()["_open_root"] = _swapping_open_root
        try:
            code, out = capture(rp, True)
        finally:
            globals()["_open_root"] = real_open_root
        if not rp_state["done"]:
            failures.append("--check never opened its root through _open_root, so the root swap never ran "
                            "(the root-pin leg proves nothing)\n{}".format(out))
        if code != 0:
            failures.append("with the root pinned once, --check on the current real tree expected exit 0 (red if "
                            "the evidence read or another walk reopens the root by path), got {}\n{}".format(
                                code, out))

        # 21. Inputs are read through the descriptor reader too: a symlink at
        #     LICENSE, skill-source.md or the hooks manifest, pointing at an outside file, is refused in both
        #     modes (exit 2, named), never read through or packed into the zip. Red if any of the three is
        #     read by plain path.
        inp = tmp / "inputs"
        inp.mkdir()
        _write_fixture(inp, good_src)
        capture(inp, False)
        inp_zip = inp.joinpath(*ZIP_PARTS).read_bytes()
        for parts in (LICENSE_PARTS, SKILL_SRC_PARTS, IDENTITY_MANIFEST_PARTS):
            target = inp.joinpath(*parts)
            original = target.read_bytes()
            outside_in = tmp / ("outside-input-" + parts[-1])
            outside_in.write_bytes(b"OUTSIDE LICENSE TEXT\n" if parts == LICENSE_PARTS else original)
            target.unlink()
            os.symlink(str(outside_in), str(target))
            for chk in (True, False):
                code, out = capture(inp, chk)
                if (code != 2 or "refusing" not in out or "/".join(parts) not in out
                        or inp.joinpath(*ZIP_PARTS).read_bytes() != inp_zip):
                    failures.append("a symlinked input {} expected exit 2 refusing it with the zip unchanged "
                                    "(check={}), got {}\n{}".format("/".join(parts), chk, code, out))
            target.unlink()
            target.write_bytes(original)
        # A hard link at an input (its other name outside the tree) is refused too, in both modes (exit 2, named
        # with its link count, the zip unchanged), and at the evidence page under --check; the refusal names it
        # an input and says to break the link, never to git rm it. Red if an input or the evidence page is read
        # without single_link or without is_input (the output message's removal hint).
        for parts, modes in ((LICENSE_PARTS, (True, False)), (SKILL_SRC_PARTS, (True, False)),
                             (IDENTITY_MANIFEST_PARTS, (True, False)), (EVIDENCE_PARTS, (True,))):
            target = inp.joinpath(*parts)
            outside_hl = tmp / ("outside-hardlink-" + parts[-1])
            os.link(str(target), str(outside_hl))
            for chk in modes:
                code, out = capture(inp, chk)
                if (code != 2 or "hard links" not in out or "/".join(parts) not in out
                        or "is an input" not in out or "moving the copy over it" not in out
                        or "remove it with git rm" in out
                        or inp.joinpath(*ZIP_PARTS).read_bytes() != inp_zip):
                    failures.append("a hard-linked input {} expected exit 2 refusing it as an input (break the "
                                    "link, never git rm) with the zip unchanged (check={}), got {}\n{}".format(
                                        "/".join(parts), chk, code, out))
            outside_hl.unlink()
        # A FIFO at LICENSE is refused at once in both modes, never blocking the run; and a FIFO at one output
        # plus a drifted other output makes a normal run exit 2 having written nothing (the pre-write pass;
        # so a partial write never lands). Each bounded by a 10 s alarm; red if an input is read by plain path (it blocks)
        # or an output is written before every output's type is checked.
        if hasattr(os, "mkfifo") and hasattr(signal, "SIGALRM"):
            class _Blocked21(Exception):
                pass

            def _on_alarm21(signum, frame):
                raise _Blocked21()

            def _bounded(root_, chk):
                signal.alarm(10)
                try:
                    return capture(root_, chk)
                except _Blocked21:
                    return "blocked", "(a read blocked until the alarm)"
                finally:
                    signal.alarm(0)

            prev21 = signal.signal(signal.SIGALRM, _on_alarm21)
            try:
                lic = inp.joinpath(*LICENSE_PARTS)
                lic_bytes = lic.read_bytes()
                lic.unlink()
                os.mkfifo(str(lic))
                for chk in (True, False):
                    code, out = _bounded(inp, chk)
                    if code != 2 or "LICENSE" not in out or "regular file" not in out:
                        failures.append("a FIFO at LICENSE expected exit 2 at once naming it (check={}), got "
                                        "{}\n{}".format(chk, code, out))
                lic.unlink()
                lic.write_bytes(lic_bytes)
                pw = tmp / "prewrite"
                pw.mkdir()
                _write_fixture(pw, good_src)
                capture(pw, False)
                pw_fifo = pw.joinpath(*RESERVED_PARTS) / "SKILL.md"
                pw_fifo.unlink()
                os.mkfifo(str(pw_fifo))
                pw_instr = pw.joinpath(*INSTRUCTIONS_PARTS)
                pw_instr.write_text("local edit\n", encoding="utf-8")
                code, out = _bounded(pw, False)
                if (code != 2 or "SKILL.md" not in out or pw_instr.read_text(encoding="utf-8") != "local edit\n"
                        or not stat.S_ISFIFO(os.lstat(str(pw_fifo)).st_mode)):
                    failures.append("a FIFO at one output plus a drifted other output expected a normal run to "
                                    "exit 2 having written nothing, got {} (drifted output kept={})\n{}".format(
                                        code, pw_instr.read_text(encoding="utf-8") == "local edit\n", out))
            finally:
                signal.signal(signal.SIGALRM, prev21)

        # 22. A corpus path that is there but is not a directory is refused in both modes (exit 2), never read
        #     as the absent-corpus transition, which on a tree with no outputs yet is a clean exit 0.
        nondir = tmp / "nondir-corpus"
        nondir.joinpath(*CORPUS_PARTS[:-1]).mkdir(parents=True)
        nondir.joinpath(*CORPUS_PARTS).write_text("not a directory\n", encoding="utf-8")
        for chk in (True, False):
            code, out = capture(nondir, chk)
            if code != 2 or "is not a directory" not in out:
                failures.append("a corpus path that is a regular file expected exit 2 naming it (check={}), got "
                                "{}\n{}".format(chk, code, out))

        # 23. A corpus path that is a symlink, on a generated tree: to the corpus moved elsewhere inside the root,
        #     it is read (--check exit 0, in sync); dangling, to a regular file inside the root, or to the corpus
        #     moved outside the root (so following it would be in sync), it is refused in both modes (exit 2),
        #     named, never read as the absent-corpus transition and never followed.
        for shape, want, reason in (("in-root", 0, None), ("dangling", 2, "whose target does not exist"),
                                    ("to-file", 2, "whose target is not a directory"),
                                    ("outside", 2, "whose target resolves outside the repository")):
            linked = tmp / ("linked-corpus-" + shape)
            linked.mkdir()
            _write_fixture(linked, good_src)
            capture(linked, False)
            corpus = linked.joinpath(*CORPUS_PARTS)
            target = {"in-root": linked / "shared" / "rules", "dangling": linked / "absent",
                      "to-file": linked / "file.txt", "outside": tmp / "outside-corpus"}[shape]
            if shape in ("in-root", "outside"):
                target.parent.mkdir(exist_ok=True)
                shutil.move(str(corpus), str(target))
            else:
                shutil.rmtree(corpus)
            if shape == "to-file":
                target.write_text("not a directory\n", encoding="utf-8")
            corpus.symlink_to(target if shape == "outside" else os.path.relpath(target, corpus.parent))
            for chk in ((True,) if want == 0 else (True, False)):
                code, out = capture(linked, chk)
                if code != want or (reason is not None and "is a symbolic link " + reason not in out):
                    failures.append("a corpus path that is a symlink {} expected exit {} (check={}), got {}\n{}".format(
                        shape, want, chk, code, out))

        # 24. The published download contract, the baseline packaging changes must keep. Both zip names sit
        #     in site/downloads, the stable alias and the version-numbered copy; each archive the generator
        #     writes passes _zip_contract_problems against the SKILL.md it wrote and the fixture LICENSE; the
        #     two names hold identical bytes; and with unchanged skill source and licence the archive is byte
        #     identical across a regeneration and a fresh tree, each of which must exit 0 (a failing run that
        #     writes nothing is named by its exit code, not passed on the old bytes). Each negative fixture
        #     breaks one property and must be named for it (and fail the whole-archive comparison); a passing
        #     fixture would mean the contract no longer sees that change, and an exception escaping the
        #     checker is a failure too. Differing aliases are also --check drift (exit 1).
        if ZIP_PARTS != _CONTRACT_DOWNLOADS + (_CONTRACT_LATEST,):
            failures.append("the stable download is {!r}, expected {!r}".format(
                "/".join(ZIP_PARTS), "/".join(_CONTRACT_DOWNLOADS + (_CONTRACT_LATEST,))))
        # The contract name, spelled here independently of versioned_zip_basename: aiqt-skill-<version>.zip
        # for every skill version (RELEASING.md step 2).
        contract_v = zip_versioned_version()
        contract_name = "aiqt-skill-{}.zip".format(contract_v)
        if ZIP_VERSIONED_PARTS != _CONTRACT_DOWNLOADS + (contract_name,):
            failures.append("the version-numbered download is {!r}, expected site/downloads/{} "
                            "(aiqt-skill-<version>.zip for every skill version)".format(
                                "/".join(ZIP_VERSIONED_PARTS), contract_name))
        # The name rule itself, on both sides of the first aligned release: one spelling, the name RELEASING.md
        # step 2 requires, with no change of name at 1.1.1 (never the bare aiqt-<version>.zip).
        for version, want in (("1.0.6", "aiqt-skill-1.0.6.zip"), ("1.1.0", "aiqt-skill-1.1.0.zip"),
                              ("1.1.1", "aiqt-skill-1.1.1.zip"), ("1.2.0", "aiqt-skill-1.2.0.zip"),
                              ("2.0.0", "aiqt-skill-2.0.0.zip")):
            if versioned_zip_basename(version) != want:
                failures.append("versioned_zip_basename({!r}) is {!r}, expected {!r}".format(
                    version, versioned_zip_basename(version), want))
        # The plugin archive names come from the builder's archive_name (one source), so a change of the plugin
        # archive spelling is tested here with no edit; the skill names in this list stay spelled independently,
        # as the contract name above is. The import is lazy, as in _release_builder_downloads; a failed import is
        # a failure, never a skip.
        try:
            import build_plugin_release  # noqa: PLC0415  lazy by design, see the comment above
        except ImportError as exc:
            failures.append("is_versioned_zip: the plugin release builder cannot be imported ({})".format(exc))
            plugin_zips = ()
        else:
            plugin_zips = tuple((build_plugin_release.archive_name(p, "1.1.1"), False) for p in ("aiqt", "aiqt-hooks"))
        # The flat zip's name rule (flat_zip_basename), the flat name read as versioned, the earlier aiqt-<V>.zip
        # still read as versioned (tools/_plugin_release_model.py relies on gen_skill naming a stale zip of that
        # spelling), and no over-widening to an unversioned latest name.
        for version, want in (("1.0.7", "aiqt-skill-flat-1.0.7.zip"), ("1.1.1", "aiqt-skill-flat-1.1.1.zip")):
            if flat_zip_basename(version) != want:
                failures.append("flat_zip_basename({!r}) is {!r}, expected {!r}".format(
                    version, flat_zip_basename(version), want))
        for name, want in (("aiqt-skill-1.1.1.zip", True), ("aiqt-skill-1.0.6.zip", True)) + plugin_zips + (
                ("aiqt-latest.zip", False), ("aiqt-instructions.md", False),
                ("aiqt-skill-flat-1.0.7.zip", True), ("aiqt-1.0.5.zip", True), ("aiqt-skill-latest.zip", False)):
            if is_versioned_zip(name) != want:
                failures.append("is_versioned_zip({!r}) expected {}".format(name, want))
        saved_parts = ZIP_VERSIONED_PARTS
        try:
            for parts, want in ((_CONTRACT_DOWNLOADS + ("aiqt-skill-1.1.1.zip",), "1.1.1"),
                                (_CONTRACT_DOWNLOADS + ("aiqt-skill-1.0.6.zip",), "1.0.6")):
                globals()["ZIP_VERSIONED_PARTS"] = parts
                if zip_versioned_version() != want:
                    failures.append("zip_versioned_version() for {} is {!r}, expected {!r}".format(
                        parts[-1], zip_versioned_version(), want))
        finally:
            globals()["ZIP_VERSIONED_PARTS"] = saved_parts
        dlc = tmp / "download-contract"
        dlc.mkdir()
        _write_fixture(dlc, good_src)
        code, out = capture(dlc, False)
        if code != 0:
            failures.append("download contract fixture expected a clean generate (exit 0), got {}\n{}".format(
                code, out))
        dlc_skill = dlc.joinpath(*RESERVED_PARTS, "SKILL.md").read_bytes()
        dlc_licence = dlc.joinpath(*LICENSE_PARTS).read_bytes()
        dlc_latest = dlc.joinpath(*ZIP_PARTS).read_bytes()
        dlc_versioned = dlc.joinpath(*ZIP_VERSIONED_PARTS).read_bytes()
        for label, blob in (("stable", dlc_latest), ("version-numbered", dlc_versioned)):
            problems = _zip_contract_problems(blob, dlc_skill, dlc_licence)
            if problems:
                failures.append("the {} download breaks the archive contract: {}".format(label, "; ".join(problems)))
        if dlc_latest != dlc_versioned:
            failures.append("the stable and version-numbered downloads must hold identical bytes")

        def regeneration_problems(tree, fresh, expected):
            # Regenerate tree in place, generate the prepared fresh tree, and require each run to exit 0
            # and leave a stable download byte-identical to expected. The exit code is checked on its own
            # because a run that fails without writing leaves the old bytes, which the comparison passes.
            found = []
            for label, root_ in (("in-place regeneration", tree), ("fresh-tree generate", fresh)):
                code_, out_ = capture(root_, False)
                if code_ != 0:
                    found.append("the {} expected exit 0, got {}\n{}".format(label, code_, out_))
                try:
                    same = root_.joinpath(*ZIP_PARTS).read_bytes() == expected
                except OSError as exc:
                    found.append("the {} left no readable stable download ({})".format(label, exc))
                    continue
                if not same:
                    found.append("unchanged skill source and licence must give a byte-identical archive, "
                                 "but the {} changed it".format(label))
            return found

        again = tmp / "download-contract-again"
        again.mkdir()
        _write_fixture(again, good_src)
        for problem in regeneration_problems(dlc, again, dlc_latest):
            failures.append("download contract: " + problem)
        # A regeneration that fails must be named even when it leaves the archive untouched: the in-place
        # tree's skill source is broken after a clean generate (an unknown corpus-id exits 2 writing
        # nothing), and separately the fresh tree's.
        stale = tmp / "download-contract-stale"
        stale.mkdir()
        _write_fixture(stale, good_src)
        code, out = capture(stale, False)
        stale.joinpath(*SKILL_SRC_PARTS).write_text(bad_src, encoding="utf-8")
        stale_fresh = tmp / "download-contract-stale-fresh"
        stale_fresh.mkdir()
        _write_fixture(stale_fresh, good_src)
        broken_fresh = tmp / "download-contract-broken-fresh"
        broken_fresh.mkdir()
        _write_fixture(broken_fresh, bad_src)
        if code != 0:
            failures.append("the failing-regeneration fixture expected a clean first generate, got {}\n{}".format(
                code, out))
        for label, tree, fresh, finding in (
                ("in-place regeneration", stale, stale_fresh, "the in-place regeneration expected exit 0, got 2"),
                ("fresh-tree generate", dlc, broken_fresh, "the fresh-tree generate expected exit 0, got 2")):
            problems = regeneration_problems(tree, fresh, dlc_latest)
            if not any(p.startswith(finding) for p in problems):
                failures.append("a failing {} must be named ({!r}), got {!r}".format(label, finding, problems))
        if stale.joinpath(*ZIP_PARTS).read_bytes() != dlc_latest:
            failures.append("the failing in-place regeneration must leave the old archive (it writes nothing)")
        conforming = [(_CONTRACT_MEMBERS[0], dlc_licence, {}), (_CONTRACT_MEMBERS[1], dlc_skill, {})]
        if _contract_pack(conforming) != dlc_latest:
            failures.append("the negative-fixture packer must reproduce the conforming archive exactly")
        flipped = bytes([dlc_skill[0] ^ 0x01]) + dlc_skill[1:]
        negatives = (
            ("an extra member", "member list",
             conforming + [("NOTICE.md", b"extra\n", {})]),
            ("a prefixed member", "has a directory prefix",
             [("aiqt/" + n, d, o) for n, d, o in conforming]),
            ("a changed member byte", "member 'SKILL.md' bytes differ",
             [conforming[0], (_CONTRACT_MEMBERS[1], flipped, {})]),
            ("unsorted members", "not in sorted order", [conforming[1], conforming[0]]),
            ("a changed timestamp", "timestamp",
             [(n, d, {"date_time": (2026, 1, 1, 0, 0, 0)}) for n, d, o in conforming]),
            ("deflate compression", "compression",
             [(n, d, {"compress_type": zipfile.ZIP_DEFLATED}) for n, d, o in conforming]),
            ("a non-unix creator", "creator", [(n, d, {"create_system": 0}) for n, d, o in conforming]),
            ("executable permissions", "permissions 0755, expected 0644",
             [(n, d, {"external_attr": 0o755 << 16}) for n, d, o in conforming]),
            ("file type bits", "permissions 0644, expected 0644 (other external attribute bits 0o20000000000",
             [(n, d, {"external_attr": 0o100644 << 16}) for n, d, o in conforming]),
            ("an encrypted member", "member 'SKILL.md' is encrypted (flag bit 0 set)",
             [(n, d, {"flag_bits": 0x1}) for n, d, o in conforming]),
            ("an unsupported compression method", "member 'SKILL.md' cannot be decompressed (method 99",
             [(n, d, {"header_method": 99}) for n, d, o in conforming]),
        )
        for label, finding, entries in negatives:
            try:
                problems = _zip_contract_problems(_contract_pack(entries), dlc_skill, dlc_licence)
            except Exception as exc:  # the checker must return a finding, so any escape is itself a failure
                failures.append("an archive with {} let {}: {} escape the contract checker".format(
                    label, type(exc).__name__, exc))
                continue
            if not any(finding in p for p in problems) or not any("archive bytes differ" in p for p in problems):
                failures.append("an archive with {} must break the contract naming {!r} and the whole-archive "
                                "comparison, got {!r}".format(label, finding, problems))
        # 17. The nested and checksum renderers and the contract's top rule, on this fixture before it is changed.
        failures.extend(_nested_zip_failures(dlc, dlc_skill, dlc_licence, dlc_versioned))
        dlc.joinpath(*ZIP_VERSIONED_PARTS).write_bytes(
            _contract_pack([conforming[0], (_CONTRACT_MEMBERS[1], flipped, {})]))
        if dlc.joinpath(*ZIP_PARTS).read_bytes() == dlc.joinpath(*ZIP_VERSIONED_PARTS).read_bytes():
            failures.append("the differing-aliases fixture must leave the two downloads with different bytes")
        code, out = capture(dlc, True)
        if code != 1 or ZIP_VERSIONED_PARTS[-1] not in out:
            failures.append("differing stable and version-numbered downloads expected --check exit 1 naming "
                            "{}, got {}\n{}".format(ZIP_VERSIONED_PARTS[-1], code, out))

        # Case 14 runs once per plugin root that carries a copy (the skill plugin), each in its own directory.
        for contract_root in _CONTRACT_PLUGIN_ROOTS:
            each = tmp / ("plugcase-" + contract_root.rsplit("/", 1)[1])
            each.mkdir()
            failures.extend(_plugin_copy_failures(each, good_src, capture, contract_root))
        nocopy_dir = tmp / "plugcase-hooks-no-copy"
        nocopy_dir.mkdir()
        failures.extend(_hooks_plugin_no_copy_failures(nocopy_dir, good_src, capture))
        failures.extend(_skill_zip_shape_failures(tmp, good_src, capture))
        leftover_dir = tmp / "plugcase-leftover"
        leftover_dir.mkdir()
        failures.extend(_retired_skills_leftover_failures(leftover_dir, good_src, capture))
        pins_dir = tmp / "pins"
        pins_dir.mkdir()
        pin_rows.append("8c")
        try:
            failures.extend(_pin_failures(pins_dir, good_src, capture))
        finally:
            pin_rows.pop()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # Pin isolation (red when self_test_main runs the fixtures with the shipped maps): no generate above may see
    # the shipped RETAINED_DOWNLOADS or PUBLISHED_CURRENT object, nor a non-empty map outside case 8c's rows.
    if not pin_runs or pin_leaks:
        failures.append("pin isolation: every self-test fixture must generate with both pin maps swapped for empty "
                        "ones (only case 8c's rows swap in their own); {} of {} generates saw the shipped maps or "
                        "a non-empty map, first fixtures: {}".format(len(pin_leaks), len(pin_runs),
                                                                     sorted(set(pin_leaks))[:5]))
    # An unknown option is exit 2 with the usage line and runs nothing (red when main()'s guard is reverted):
    # gen_rules._argv_guard_failures drives main() with run_gen and repo_root stood in for, touching no file.
    from gen_rules import _argv_guard_failures
    failures.extend(_argv_guard_failures(globals(), "gen_skill.py", "run_gen"))
    failures.extend(_core_carrier_failures())
    failures.extend(_core_carrier_build_failures(good_src))

    if failures:
        print("SELF-TEST FAIL:")
        for f in failures:
            print("  - " + f)
        return 1
    print("SELF-TEST PASS: an unknown option is exit 2 with the usage line and runs nothing; well-formed "
          "source round-trips clean (SKILL.md and the zips); rule sources using the `## Detail` split "
          "generate every output byte-equal to their full renders' (core then detail); an unknown "
          "corpus-id, an invalid-UTF-8 target, and a version/zip-literal mismatch each fail closed (exit 2); "
          "from pack 1.1.1 on a skill version that differs from VERSION fails closed (exit 2, writing nothing; "
          "the pre-cut skill 1.0.6 spelled literally under VERSION 1.1.1 among them, clean under 1.1.1-dev) "
          "while the equal twin builds clean and a pack below 1.1.1 leaves the skill independent; a development "
          "VERSION (1.2.0-dev) leaves the skill independent while its cut (1.2.0) fails closed and any other "
          "suffix (1.2.0-rc1, -dev.0, -DEV, +dev) is malformed (exit 2); and a "
          "malformed, symlinked, hard-linked or absent VERSION fails closed (exit 2); the rule applies only in "
          "the authoring tree: an adopter tree is not re-checked (no manifest, a manifest at 1.0.5, 1.1.1 or "
          "unparseable, and an own VERSION of 1.1.1, 1.2.0, another format, CRLF, absent, dangling or a "
          "directory all pass), while an authoring repository whose git-tracked marker was deleted is exit 2, "
          "and its never-tracked twin passes; an oversized VERSION is refused bounded and a long value echoed cut; a "
          "FIFO, dangling symlink or directory at VERSION is refused as an input (never git rm), with no "
          "descriptor leaked; "
          "a drifted SKILL.md is caught (exit 1); nothing is ever deleted: an orphan reserved entry and a "
          "stale versioned zip plus fourteen other undeclared top-level entries (the allow-list) are kept "
          "and named for removal, git rm if tracked or rm if untracked (normal run exit 2 writing nothing, "
          "--check exit 1), a stray flat versioned zip named as a stale versioned zip and a stray versioned "
          "zip's .sha256 file as a stale checksum file; the plugin release cut's files (the two plugin archives once release 1.1.1 is "
          "recorded, SHA256SUMS too once their digests are) pass the allow-list by the release builder's rule, "
          "while a stray beside them, SHA256SUMS before the record and an archive with no packaging release or "
          "no readable record are named; the scan refuses by "
          "lstat a directory, a symlink and a symlinked current zip and names a missing current zip; a "
          "symlinked output, reserved directory or PARENT directory is refused with the outside file "
          "unchanged (exit 2); a parent swapped at the write boundary (the raced swap) and a hard-linked "
          "output are never written through (the descriptor pins the directory; the rename replaces the "
          "entry), including a swap at the write boundary itself; a temporary-name collision is retried "
          "(O_EXCL), a link at a just-created directory is refused (O_NOFOLLOW) and a FIFO output is refused "
          "without blocking (O_NONBLOCK), and the root is opened once per run and no walk reopens it by path; a hard-linked output, and a "
          "symlink, hard link or FIFO at LICENSE, skill-source.md or the hooks manifest, and a hard-linked "
          "evidence page, are refused (exit 2); a FIFO at "
          "one output plus a drifted other output exits 2 having written nothing; the evidence page must "
          "mention 'served from the' exactly once, in the one plain canonical sentence naming the declared "
          "version (a second plain-whitespace mention, a stale, capitalized, wrapped or commented sentence, a "
          "longer version or suffix straight after the version, and a missing page are --check drift; "
          "deliberate markup around or inside the phrase or after a '.' is out of scope); a hard-linked input "
          "is refused as an input (break the link, never git rm); a facet-misplaced rule and a corpus path that "
          "is not a directory or a symlink to a directory inside the root fail closed (exit 2), and a corpus "
          "symlinked to a directory inside the root is read; the published download contract holds (both "
          "zip names, exactly LICENSE and SKILL.md at the archive root with the pinned metadata, identical "
          "aliases, and whole-archive bytes equal to an independent packing), and an extra, prefixed, "
          "reordered or changed member, a changed timestamp, compression, creator, mode or file type bits, "
          "an encrypted member, an unsupported compression method, and differing aliases each break it; a "
          "regeneration or fresh generate that fails is named by its exit code even when it wrote nothing; in "
          "the skill plugin (aiqt) skills/aiqt/SKILL.md carries the reserved SKILL.md's exact bytes, a "
          "missing, edited or CRLF copy and a pair mismatch either way are drift, any other entry in the plugin "
          "skills/ tree is an orphan named and never deleted, and a symlink, hard link or FIFO there is refused "
          "writing nothing; a tree with no plugin root gets nothing under plugin/ and --check is clean; the hooks "
          "plugin (aiqt-hooks) gets no copy, beside the skill plugin or alone, and no gensrc target; the "
          "skill-only zip holds exactly one SKILL.md, no .claude-plugin entry and at most 200 files (a second "
          "SKILL.md, none, a .claude-plugin entry, 201 files and non-zip bytes each fail), and a generate whose "
          "rendered zip breaks that shape is exit 2 in both modes with the zips on disk unchanged; a leftover "
          "plugin/aiqt-hooks/skills (the exact earlier copy, that copy with extra entries, an empty directory, a "
          "file, a symlink inside the root or dangling) is named for removal and never deleted (--check exit 1, a "
          "normal run exit 2 writing nothing) and the run is clean once it is removed; with the pin maps swapped "
          "in process, a retained archive with its pinned bytes passes, flipped bytes are --check 1 and a normal "
          "run 2 (kept), an absent one is --check 1 and a normal run 2 in the authoring tree and exit 0 in an "
          "adopter tree, a symlink at its name is refused, and a retained name equal to the current zip, a bare "
          "aiqt-<version>.zip key and a malformed pin are exit 2; a published pin at the built digest passes, a "
          "body change under it is exit 2 in both modes with the zip unchanged (exit 0 in an adopter tree), and a "
          "published pin for a name that is no current output or a name in both maps is exit 2; --check's last "
          "line says to restore a flipped or absent retained archive, never to remove it; keys of mixed types in "
          "either map, an unreadable retained archive (named with its path; not exercised where the run can read "
          "a mode-0 file) and, in an authoring tree with no corpus, a published pin are exit 2 in both modes (an "
          "adopter tree with no corpus passes); a symlink or FIFO reaching the retained reader is "
          "refused unread; the nested zip renderer (not yet wired to an output) gives the same bytes twice, holds "
          "exactly aiqt/LICENSE and aiqt/SKILL.md with the flat zip's member bytes and passes the contract with "
          "top 'aiqt', while flat members, aiqt/x/SKILL.md, an aiqt-skill/ top folder and an aiqt/ directory "
          "entry each break it, and the .sha256 renderer gives the sha256sum line form and refuses a name that "
          "is no bare basename; and every other fixture generates with both pin maps swapped for empty ones, never the "
          "shipped maps.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
