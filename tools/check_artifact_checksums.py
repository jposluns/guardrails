#!/usr/bin/env python3
"""Published-artifact checksum gate for the pack downloads. Offline, stdlib only, fail-closed.

check_site.py:21-22 records the deferral this closes: "Download-artifact checksums are tracked separately
(they need a final content baseline)." The baseline does not exist until the 1.0.5 content freeze, so this
gate ships DORMANT in the GA-3 layer-B pattern: dormancy is decided from the single-source FILE, never by
probing the environment (check_version_monotonicity.py:25-28, the guard-input-soundness rationale).

Where the digests live. In changelog.toml, as an optional per-release sub-table `[release.artifacts]`,
mirroring the optional `tag` key precedent: the sub-table is inert to gen_changelog.render_md (reads
title/version/date/items), check_versions (reads version only), and the version-monotonicity gate (extracts
only version and tag), so all three stay green with and without it. The digests sit beside the version they
attest, whose history GA-3 already freezes append-only. Shape:

    [[release]]
    version = "1.0.5"
    ...
    [release.artifacts]
    "site/downloads/aiqt-skill-<skill version>.zip" = "sha256:<64 lowercase hex>"
    "site/downloads/aiqt-instructions.md" = "sha256:<64 lowercase hex>"

DORMANT (no release carries `artifacts`): print NOT APPLICABLE and contribute exit 0. One dormant-side
honesty invariant still runs, because a page must not claim a baseline that does not yet exist:
  D1 site/evidence.html must not assert any full digest (a `sha256:` followed by 64 lowercase hex) while no release
     records one; a checksum published with no recorded baseline is a finding (exit 1). Today the page
     honestly reads "Checksum: pending", so D1 passes.

ARMED (any release carries `artifacts`), fail-closed once set. The LATEST artifacts-carrying release's
recorded set is hashed in full against the working tree; from PACKAGING_FIRST_VERSION on, R2 also hashes the
retained plugin archives of each earlier armed release that is itself at or above PACKAGING_FIRST_VERSION
(an earlier armed release below it is skipped, even one that records a plugin archive) against the digests
the current checkout records for them (R2 below, on release commits).
No other older recorded digest is re-hashed, and no older release's recorded digests are frozen by this
gate: a rewrite of them across revisions is not caught, except as RESIDUALS B2 below states:
  A1 each artifact key is a repo-relative path under site/downloads/; anything else is malformed (exit 2:
     the gate attests only the published tree).
  A2 each value is exactly sha256: and 64 lowercase hex (a full match, so a trailing newline, which a
     `$` anchor under .match() would admit, is malformed too); a malformed or empty table is exit 2.
  A3 each named file exists and is readable; a missing or unreadable file is exit 2 (a check fails closed
     on input it cannot read, never "nothing to check").
  A4 the computed SHA-256 of the file equals the recorded value; a mismatch is exit 1, naming path,
     expected, and got.
  A5 each recorded digest's 64-hex value appears verbatim in site/evidence.html; absent is exit 1. This
     closes the false-clean where the repo digest matches but the public page still says pending or shows a
     stale value. The page must render the digest unsplit inside one element so the raw-text match holds.
  R1 (forward ratchet): once any release carries `artifacts`, every LATER release must carry it too; a
     newer release without it is exit 1. This constrains later releases only; it does not prevent
     disarming the armed release itself by editing its own table (see RESIDUALS below).

PACKAGING (an armed target release at or above PACKAGING_FIRST_VERSION, 1.1.1, the first release that ships
the plugin archives; equal to gen_skill.PACK_ALIGN_FIRST_VERSION, which the self-test pins). The fleet plugin
distribution standard of 2026-11-15 sets the names; tools/build_plugin_release.py writes
the files. The archive names and the plugin list come from that tool (skill_archive_name, archive_name, and
the plugins of the repository marketplace .claude-plugin/marketplace.json read by its
load_repo_marketplace), so the gate and the builder share one source. Changing the plugin set after a cut
therefore fails C1 on a release commit until that release records it. Between releases (ruling Q1 (b)) C1,
L1, S1 and L2 use the plugin set the record's own archive paths name, and the live comparison with the
repository marketplace runs on release commits only. Below the threshold the checks above behave as before.
  C2 the target release's version is a plain X.Y.Z; anything else is exit 2 (the archive names and the
     threshold comparison need it). C2 runs for every armed target, below the threshold too, because a
     malformed version cannot be placed against the threshold.
  C1 the recorded set is exactly required_artifacts(<V>): the skill archive
     site/downloads/aiqt-skill-<V>.zip, site/downloads/aiqt-instructions.md, and site/downloads/<plugin>-plugin-<V>.zip
     for each plugin of the repository marketplace (today aiqt and aiqt-hooks); a missing or extra path is
     exit 1, so the bare aiqt-<V>.zip spelling is refused. The hosted marketplace (site/marketplace.json)
     is not recorded: it is rendered from this record and checked by L1.
  R2 every EARLIER armed release at or above the threshold keeps the plugin archives it recorded (every
     recorded site/downloads/<plugin>-plugin-<its version>.zip, so a later change of the plugin set does not
     rewrite history): a missing one is exit 2 (a catalog that once named it would point at a dead link),
     changed bytes are exit 1. The standard keeps every versioned plugin zip a catalog has named published;
     the skill zip keeps the latest-only rule of RELEASING.md, so R2 does not cover older skill zips.
  L1 site/marketplace.json names, for each plugin archive the release records, exactly one plugin source
     whose url is SITE_ORIGIN + /downloads/<archive> and whose sha256 equals the recorded digest (L1 reads
     only url and sha256; build_plugin_release.py --check, T7, requires the "archive" source kind); a mismatch
     or a missing or extra entry is exit 1; an absent or unparseable file, or a source url that is not a
     string (a JSON array, object, number or boolean), is exit 2.
  S1 site/downloads/SHA256SUMS lists exactly the versioned files, in sha256sum format sorted by name: the
     target release's skill zip and plugin archives and the retained plugin archives R2 hashes (those of
     each earlier armed release at or above the threshold), each with its recorded digest. An alias (a
     plugin's or the skill's aiqt-latest.zip) or an unversioned file (aiqt-instructions.md) is never
     listed. A mismatch is exit 1; an absent file is exit 2.
  L2 site/_redirects carries, for each plugin, /downloads/<plugin>-plugin-latest.zip answering 302 (never 301)
     to /downloads/<plugin>-plugin-<V>.zip of the target release, exactly once; anything else is exit 1. The
     skill's /downloads/aiqt-latest.zip line is added in the freeze by hand (RELEASING.md step 2 says the
     freeze adds it and step 3 says the builder keeps every line outside its generated block byte for
     byte; the builder in fact keeps that line's text, normalizes only a missing final line feed, refuses a
     carriage return anywhere in the file (exit 2) and writes the generated block last, as
     build_plugin_release.py's redirects_text and render_redirects do; no tool writes it: neither gen_skill
     nor this gate's writer writes it) and is not required: it is accepted, and when present it must be
     exactly one line answering 302 to /downloads/aiqt-skill-<V>.zip of the target release (a 301, a second
     line or a stale target is exit 1); its absence is not a finding.
  P1 each recorded file appears on the evidence page in one <li> as <code>/downloads/<name></code> followed
     by <code>sha256:<64 lowercase hex></code> equal to its recorded digest, matched after HTML comments are
     removed, with the digest bounded by its element (a longer hex run or an uppercase digest does not match);
     anything else is exit 1. Exactly one pairing per recorded file across all <li> elements: a second
     pairing for a recorded file name, such as a previous release's line for the unversioned
     aiqt-instructions.md left beside the new one, is a finding. It reads the recorded files' pairings only:
     several pairs in one <li>, a pair for a file the release does not record (an earlier release's plugin
     archive, for example) and where the items sit on the page are not judged, and a pass does not show
     that stale lines were removed; RELEASING.md step 4 replaces the list rather than appending to it, so
     the page lists the target release's files only, and leaves those to the maintainer.
  P2 (on release commits and between releases) the evidence page names the target release, after HTML
     comments are removed: exactly one <h2> heading
     reading Release <V>, and exactly one Version field (<b ...>Version:</b>) whose value starts with <V>
     (a trailing ',' or '.' ends it), each also counted in any letter case so a second one in another case is
     repeated too, and each <h2> counted by its shown text (tags removed, character references decoded) so a
     second heading holding inline markup is repeated too; a stale, missing or repeated heading or field is
     exit 1, so the target's checksums never sit under an earlier release's heading. It reads these two only;
     the rest of the page (the artifact description included) is RELEASING.md step 4's to update.
  B4 a recorded path whose real path (symlinks resolved) leaves site/downloads/ is exit 2, at every version.

Completeness. On a release commit a change to the bytes of a recorded artifact fails this gate until the
release protocol runs again with new digests (between releases see RELEASE COMMITS ONLY below). That holds
only for the artifacts a release records; below PACKAGING_FIRST_VERSION the gate does not verify the
recorded set is complete (see RESIDUALS B3), so a post-freeze change to an artifact the release omitted is
not caught here. From that version on C1 refuses a missing or extra path, so the recorded set is the
complete one.

RELEASE COMMITS ONLY (maintainer ruling of 2026-12-07, 'Check only at release cuts'). Once armed, the gate
attests the recorded artifacts on release commits only. A tree is a release commit when changelog.toml has
no top-level [unreleased] key (the cut deletes it, the reopen adds it back). On a release commit the gate is
ARMED and runs every check above. With [unreleased] present the gate first requires it to pass the
[unreleased] shape check of check_versions and to name a plain X.Y.Z strictly above the latest release, also
a plain X.Y.Z (anything else is exit 2, tagged "bound": the gate cannot place the tree); it then
hashes no file and compares no value with a recorded digest: A4, the R2 bytes check
and A5 do not run, and L1, S1 and P1 check value format only (64 lowercase hex), with their URL, name and pairing
counts. R1, A1, A2, A3 (presence, without hashing), B4, C2, the R2 record and retained-archive presence, L2
and P2 (it reads the page's release heading and Version field, hashing no file and comparing no digest) run
as on a release commit; C1 and the plugin names of L1, S1 and L2 use the plugin set the record's own
archive paths name, not the repository marketplace (ruling Q1 (b)). That roster must pass the release
builder's own refusals (C3: at least one plugin, each name matching build_plugin_release's name rule), and a
plugin latest alias row in site/_redirects for a plugin the record does not name is a finding (L3). One
waiver (ruling Q3 (b), residual X4): when the recorded skill archive is absent (not unreadable) and a
readable skill archive aiqt-skill-<X>.zip of a higher plain version is present (a non-empty regular file directly
in site/downloads/, opened without following a symlink, whose bytes parse as a ZIP archive with a member), its A3 presence check is skipped; nothing else is
reduced (the skill alias line of L2 is checked against the recorded archive exactly as without the
waiver), and an unreadable recorded skill archive is still exit 2. So a skill-source or rule edit that
regenerates a recorded artifact between releases does not turn this gate red; the next release commit
records new digests and is attested in full. The BETWEEN RELEASES banner is printed only when these
checks report no finding; a run with a finding prints the findings and no banner. What this leaves open
between releases is listed under
RESIDUALS as X1 to X5 and the between-releases P1 residual.

RESIDUALS (this gate, over trusted in-repo release records; which of them arming closes, and which stay
open in this gate after it arms, is stated after the list):
  B1 disarm: editing the armed release's OWN [release.artifacts] table out (and resetting evidence.html)
     returns the gate to dormant / exit 0. R1 catches a later release dropping the table, not the armed
     release disarming itself.
  B2 older-release rewrite: only the latest artifacts-carrying release is hashed in full (at or above
     PACKAGING_FIRST_VERSION a release commit also rehashes by R2 the plugin archives the record retains, at
     the paths and digests it now names, for each earlier armed release that is itself at or above
     PACKAGING_FIRST_VERSION), and the monotonicity gate's identity key is version-only, so
     rewriting an OLDER release's recorded digests goes uncaught, except that on such a release commit R2
     catches a digest-only edit to a retained plugin archive's entry; an edit to both that archive's bytes
     and its recorded digest is not caught: no check here compares a recorded digest with the value an
     earlier revision recorded.
  M1 evidence-comment: the D1/A5 evidence scan matches raw page text, so a digest inside an HTML comment
     can satisfy A5 while the visible page still reads pending.
  M2 bare-hex: D1 keys on the `sha256:` prefix, so a bare 64-hex digest with no prefix is not matched.
  B3 set-completeness, below PACKAGING_FIRST_VERSION only: only the artifacts a release RECORDS are
     hashed, and one recorded path under site/downloads/ satisfies the gate; the gate does not know the
     full published set, so a release before that version that records an incomplete set (or only an
     unrelated file) leaves an omitted, changed artifact unattested, and recording the complete set is the
     release protocol's responsibility there. From PACKAGING_FIRST_VERSION on C1 refuses a missing or extra
     recorded path (exit 1), so an omitted file is a finding, though no recorded bytes exist to hash for it.
  B4 symlink: A1's path check is lexical (a prefix and path-parts test) while hashing follows symlinks;
     the containment check closes this: check_containment resolves each recorded path (target and retained
     archives) before hashing, and a recorded path whose real path (symlinks resolved) leaves
     site/downloads/ is exit 2, in both states and at every version, but a symlink that stays inside it is
     hashed through. The portability gate rejects committed symlinks.
  M3 evidence-token: the D1/A5 digest match is a lowercase substring test, neither case-insensitive nor
     token-bounded, so an uppercase digest evades D1 and a digest that is a substring of a longer hex run
     satisfies A5; A5 also tests presence, not adjacency to the correct artifact filename.
B1 and B2 need a cross-history check this gate does not have: the planned LA-2 PR-2 arming layer (a
release armed at BASE must be armed at HEAD, and a shipped release's artifacts table byte-identical
base-to-head) would close them; until it exists they stay open, armed or not (that layer,
when it lands, closes B1/B2).
For an armed target release at or above PACKAGING_FIRST_VERSION: on release commits C1 closes B3 against the
repository marketplace roster; between releases C1 compares the record only with the plugin set its own
archive paths name (C3 refusing an empty roster or a name the builder refuses), so a plugin archive added to
or dropped from the record together with its catalogue, sums, evidence and alias lines is not seen between
releases; the next release commit compares only its own new record with the live roster, so the edited
roster of this record is never compared with a live roster, and that commit cannot recover the record's
earlier roster or establish that the record is historically authentic (X5, B2); it does check by R2 the
plugin archives this record retains, at the paths and digests the record now names. On release commits P1 closes M1 and M3, including adjacency to the correct
filename; R2 does not close B2: it compares each retained plugin archive's bytes with the digest the
current checkout records for it, so it catches an archive changed under an unchanged record, not a
rewrite of an older release's recorded digest across revisions (with the archive rewritten to match), and
the older recorded digests of the skill zip and the instruction file are not re-hashed at all. Between releases P1 still ignores HTML comments and
requires one pairing per recorded file with a bounded 64 lowercase hex value; only the equality of that
value with the recorded digest goes away, so M1 and M3 reopen for that equality only, and R2 checks only
presence. B4 is closed at every version and in both states by the real-path check. B1, B2 and M2 stay
open in this gate (M2: D1 still keys on the sha256: prefix). Below the threshold B3, M1 and M3 stay as described above.
Between releases (RELEASE COMMITS ONLY above):
  X1 this gate compares no recorded file's bytes and no rendered digest (catalogue, sums, evidence page) with
     the record, so between releases a published digest can differ from the files on main until the next
     release commit; verify a release against its release tag (ruling Q2 (b)).
     Presence, containment, structure, the name and URL sets, the aliases and the value format still hold.
     This is this gate only: tools/build_plugin_release.py --check still compares the hosted catalogue with
     the recorded digests and the archive bytes in every state.
  X2 a reopen landed before RELEASING.md step 6b switches the gate to BETWEEN RELEASES early; only the
     release protocol's freeze guards that.
  X3 from the step 6b merge to the reopen the tree has no [unreleased], so it is attested in full and an edit
     that regenerates a recorded artifact there fails the gate.
  X4 after a skill version bump between releases (ruling Q3 (b)): when the recorded skill archive is absent
     (not unreadable) and a readable higher-version skill archive is present, the recorded archive's presence
     is not checked, and nothing else is reduced: the skill alias line of L2, when present, must still answer
     302 to the recorded archive exactly once, so an existing alias line may answer 302 to the absent recorded
     archive, and a line naming the newer archive is a finding; SHA256SUMS and the evidence page are still
     checked against the recorded name, not the new one. The newer archive qualifies only when its bytes,
     read through the descriptor opened without following a symlink and at most CANDIDATE_READ_LIMIT of them,
     parse as a ZIP archive (end-of-central-directory record and central directory) with at least one
     member; a plain file with an archive's name, a truncated ZIP, a ZIP with no members, one whose
     corruption the central-directory parse detects, or one needing more bytes read does not, and a ZIP the
     standard library refuses as unsupported is exit 2 naming it, even when a qualifying candidate is also
     present (each higher-version candidate is opened, and the first unsupported one in name order ends the
     search). A ZIP whose central directory parses but
     whose member data is damaged does qualify: its member contents
     are not read, and its bytes are compared with no digest. A listing of site/downloads that cannot be read
     waives nothing (exit 2, naming the listing). Only the final path component is refused as a symlink;
     symlinked ancestors of tracked paths are tools/check_portability.py's check, not this gate's.
  X5 a plugin added to or removed from the repository marketplace between releases is not compared with the
     record until the next release commit, which compares only its own new record (ruling Q1 (b)); a record whose plugin entries are edited together
     with the catalogue, sums, evidence and alias lines passes between releases when its roster is non-empty
     and each name passes the builder's rule (C3).
  P1 between releases checks one well-formed pairing per recorded file, not the absence of a pairing for an
     unrecorded name (the same as on release commits), and not the value's equality with the record, so M1
     and M3 reopen for that equality only.
M2 stays open in every state, dormant development trees included.

  check_artifact_checksums.py            check the invariants against the working tree
  check_artifact_checksums.py --self-test  deterministic self-test (no wall clock; a random temp-root path suffix does not affect the verdict)

Exit convention (matches the repo's gates):
  0  clean (ARMED on a release commit, BETWEEN RELEASES between releases), or a printed NOT APPLICABLE
  1  a real finding (a digest mismatch on a release commit, a stale/absent evidence claim on a release
     commit, a malformed or missing value or name between releases, or a forward-ratchet break)
  2  malformed input, a missing/unreadable artifact or evidence file, a read error, or an armed tree whose
     [unreleased] the gate cannot place against the latest release (fail-closed)
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_artifact_checksums.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import hashlib
import html
import io
import json
import os
import re
import stat
import struct
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import repo_root, load_toml  # noqa: E402
import build_plugin_release  # noqa: E402  (the archive names and the plugin list: one source)
from check_versions import unreleased_problem  # noqa: E402  (the one [unreleased] shape check)

ARTIFACT_ROOT = "site/downloads/"
EVIDENCE_PATH = "site/evidence.html"
# A well-formed recorded digest: the sha256 algorithm tag and 64 lowercase hex (A2). Apply it with
# fullmatch only: `$` also matches before a final newline, so .match() would admit "sha256:<hex>\n".
DIGEST_RE = re.compile(r"^sha256:([0-9a-f]{64})$")
# A published full digest token on the evidence page (D1 dormant honesty; A5 raw-text match uses the hex).
EVIDENCE_DIGEST_RE = re.compile(r"sha256:[0-9a-f]{64}")

# Packaging (C1, C2, R2, L1, S1, L2, P1, P2). Equal to gen_skill.PACK_ALIGN_FIRST_VERSION and to
# build_plugin_release.PACKAGING_FIRST_VERSION; the self-test pins all three together.
PACKAGING_FIRST_VERSION = "1.1.1"
SITE_ORIGIN = "https://aiqt.ai"
CATALOG_PATH = "site/marketplace.json"
SUMS_PATH = "site/downloads/SHA256SUMS"
REDIRECTS_PATH = "site/_redirects"
PLAIN_VERSION_RE = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", re.ASCII)
HEX64_RE = re.compile(r"[0-9a-f]{64}", re.ASCII)
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL | re.ASCII)
_LI_RE = re.compile(r"<li\b[^>]*>(.*?)</li>", re.DOTALL | re.ASCII)
_PAIR_RE = re.compile(r"<code>/downloads/([^<\s]+)</code>\s*<code>sha256:([^<]*)</code>", re.ASCII)
# P2: the release heading and the Version field of the evidence page.
_RELEASE_HEADING_RE = re.compile(r"<h2\b[^>]*>\s*Release\s+([^<]*?)\s*</h2>", re.ASCII)
_VERSION_FIELD_RE = re.compile(r"<b\b[^>]*>\s*Version:\s*</b>\s*([^\s<,]*)", re.ASCII)
# P2 counts: the Version field in any letter case (HTML tag names are case-insensitive, so <B> is shown as a field
# too, as <H2> is shown as a heading, counted below). The one the page carries must still match the form above.
_VERSION_FIELD_ANY_RE = re.compile(_VERSION_FIELD_RE.pattern, re.ASCII | re.IGNORECASE)
# The heading count reads each <h2> element in any letter case by its shown text, not by the heading pattern above:
# the element is read up to the next heading start or end tag (an HTML parser ends an open heading at any heading
# end tag, and at a heading start tag directly inside it) or the end of the page, its tags are removed and its
# character references decoded, so inline markup (<h2>Release <em>1.0.5</em></h2>) or an entity space does not hide
# a second release heading. The one the page carries must still match the heading pattern above.
_H2_ELEMENT_RE = re.compile(r"<h2\b[^>]*>(.*?)(?=</?h[1-6]\b|\Z)", re.ASCII | re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]*>", re.ASCII)
_RELEASE_TEXT_RE = re.compile(r"\s*Release\s+(.*?)\s*", re.IGNORECASE | re.DOTALL)


def version_tuple(text):
    if not isinstance(text, str) or PLAIN_VERSION_RE.fullmatch(text) is None:
        return None
    try:
        return tuple(int(p) for p in text.split("."))
    except ValueError:  # a component above the integer-string conversion limit is malformed input
        return None


def _short(value):
    """A bounded repr for a diagnostic: an oversized input is cut, never printed whole."""
    text = repr(value)
    return text if len(text) <= 80 else text[:80] + "...({} chars)".format(len(text))


def packaging_applies(version):
    vt = version_tuple(version)
    return vt is not None and vt >= version_tuple(PACKAGING_FIRST_VERSION)


def plugin_archive(plugin, version):
    return build_plugin_release.archive_name(plugin, version)


def skill_archive(version):
    return build_plugin_release.skill_archive_name(version)


def plugin_names(root):
    """The plugins of the repository marketplace, in its order: the list the builder packs (one source)."""
    try:
        mp = build_plugin_release.load_repo_marketplace(root)
    except build_plugin_release.BuildError as exc:
        raise GateError("cannot read the plugin list (C1): {}".format(exc))
    return tuple(name for name, _rel in build_plugin_release.plugin_roots(mp))


def required_artifacts(version, plugins):
    """The complete recorded set of a packaging release (C1)."""
    return {ARTIFACT_ROOT + skill_archive(version), ARTIFACT_ROOT + "aiqt-instructions.md"} | {
        ARTIFACT_ROOT + plugin_archive(p, version) for p in plugins}


def record_plugins(version, digests):
    """Between releases (ruling Q1 (b)): the plugin set the record itself names, read from its own archive
    paths site/downloads/<plugin>-plugin-<V>.zip, in name order. The repository marketplace is not read, so a
    roster change between releases is not compared with this record; the next release commit compares only
    its own new record with the live roster (X5)."""
    suffix = plugin_archive("p", version)[1:]
    names = (path[len(ARTIFACT_ROOT):] for path in sorted(digests))
    return tuple(n[:-len(suffix)] for n in names
                 if n.endswith(suffix) and len(n) > len(suffix) and plugin_archive(n[:-len(suffix)], version) == n)


def check_record_roster(version, plugins):
    """C3 (between releases): the plugin set the record names must pass what the release builder refuses: at
    least one plugin, and each name matching the builder's own name rule (build_plugin_release._PLUGIN_NAME_RE)."""
    if not plugins:
        return ["release {} records no plugin archive, an empty roster the release builder refuses (C3)".format(
            version)]
    return ["release {} records plugin name {!r}, which the release builder's name rule refuses (C3)".format(
        version, p) for p in plugins if build_plugin_release._PLUGIN_NAME_RE.fullmatch(p) is None]


# X4: at most this many bytes of a candidate are read to judge it a ZIP archive (its end-of-central-directory
# record, at most 22 + 65535 bytes, plus its central directory); a candidate needing more does not qualify.
CANDIDATE_READ_LIMIT = 1048576


class _ReadBoundExceeded(OSError):
    """A candidate needed more than CANDIDATE_READ_LIMIT bytes read to be judged a ZIP archive."""


class _BoundedReader:
    """A read-only file object over an already-open descriptor that refuses to read past a byte budget."""

    def __init__(self, fd, limit):
        self._fd, self._left, self._pos = fd, limit, 0

    def seekable(self):
        return True

    def tell(self):
        return self._pos

    def seek(self, offset, whence=0):
        self._pos = os.lseek(self._fd, offset, whence)
        return self._pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = os.fstat(self._fd).st_size - self._pos
        if n > self._left:
            raise _ReadBoundExceeded("candidate read bound of {} bytes exceeded".format(CANDIDATE_READ_LIMIT))
        data = os.pread(self._fd, n, self._pos) if n > 0 else b""
        self._left -= len(data)
        self._pos += len(data)
        return data


def _open_candidate(path):
    """True when path is a non-empty regular file, opened without following a symlink, whose bytes, read
    through that same descriptor and at most CANDIDATE_READ_LIMIT of them, parse as a ZIP archive (its
    end-of-central-directory record and central directory) with at least one member. Member contents are not
    read or checked. A ZIP the standard library refuses as unsupported (NotImplementedError) is GateError."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return False
    try:
        st = os.fstat(fd)
        if not (stat.S_ISREG(st.st_mode) and st.st_size > 0):
            return False
        with zipfile.ZipFile(_BoundedReader(fd, CANDIDATE_READ_LIMIT)) as archive:
            return len(archive.infolist()) > 0  # a ZIP with no members is not a readable skill archive
    except NotImplementedError as exc:
        raise GateError("X4 candidate {} is a ZIP the standard library cannot read ({}), so no waiver applies "
                        "(A3)".format(ARTIFACT_ROOT + Path(path).name, type(exc).__name__))
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile, ValueError, EOFError, struct.error):
        return False  # unreadable, not a ZIP, corrupt or over the read bound: not a candidate (fail closed)
    finally:
        os.close(fd)


def newer_skill_archive(root, version):
    """Between releases (ruling Q3 (b)): the name of a readable skill archive site/downloads/aiqt-skill-<X>.zip with
    a plain X.Y.Z version X strictly above `version`, or None. A candidate is an entry directly in
    site/downloads that is a non-empty regular file, opened without following a symlink, whose bytes parse
    as a ZIP archive (_open_candidate). A listing of site/downloads that cannot be read is exit 2 (A3, X4):
    no candidate can be judged, so no waiver, and the diagnostic says why. A higher-version candidate the
    standard library refuses as unsupported is exit 2 (A3, X4) naming it, even when another candidate
    qualifies: every higher-version candidate is opened, and the first unsupported one ends the search."""
    base = version_tuple(version)
    try:
        candidates = sorted(p.name for p in (root / ARTIFACT_ROOT).iterdir())
    except OSError as exc:
        raise GateError("recorded {} could not be found and the X4 candidate listing of {} could not be read ({}), so no "
                        "waiver applies (A3)".format(ARTIFACT_ROOT + skill_archive(version), ARTIFACT_ROOT,
                                                     type(exc).__name__))
    prefix = skill_archive("")[:-len(".zip")]  # aiqt-skill-, from skill_archive_name (one source)
    found = []
    for name in candidates:
        if not (name.startswith(prefix) and name.endswith(".zip")):
            continue
        vt = version_tuple(name[len(prefix):-len(".zip")])
        if vt is None or base is None or not vt > base or skill_archive(name[len(prefix):-len(".zip")]) != name:
            continue
        if not _open_candidate(root / ARTIFACT_ROOT / name):
            continue
        found.append((vt, name))
    return max(found)[1] if found else None  # the highest numeric version, never filename order


class GateError(Exception):
    """An input the gate cannot read, parse, or resolve. Caught at run() and reported as exit 2
    (fail-closed): an unreadable or malformed input is never treated as an empty or clean result."""


# --- release and evidence extraction (fail-closed on unreadable or malformed input) -----------------

def extract_releases(data):
    """Return a list of {'version', 'artifacts'} dicts from parsed changelog data, in array order (oldest
    to newest). `artifacts` is the sub-table dict when present, else None. Raises GateError (fail-closed)
    on a missing array, a non-table entry, or an `artifacts` value that is present but not a table."""
    releases = data.get("release")
    if not isinstance(releases, list) or not releases:
        raise GateError("changelog.toml has no [[release]] tables")
    out = []
    for idx, rel in enumerate(releases):
        if not isinstance(rel, dict):
            raise GateError("release #{} is not a table ({!r})".format(idx + 1, rel))
        artifacts = rel.get("artifacts") if "artifacts" in rel else None
        if artifacts is not None and not isinstance(artifacts, dict):
            raise GateError("release #{} has a non-table `artifacts` value ({!r})".format(idx + 1, artifacts))
        out.append({"version": rel.get("version", "?"), "artifacts": artifacts})
    return out


def load_evidence(root):
    """Read site/evidence.html as text. An absent or unreadable page is fail-closed: the evidence check
    (D1 dormant, A5 armed) covers it, so it can never read as nothing to check and pass."""
    try:
        return (root / EVIDENCE_PATH).read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        raise GateError("cannot read {}: {}".format(EVIDENCE_PATH, exc))


# --- pure logic (validation, ratchet, hashing; the value-level checks the self-test pins) -----------

def check_ratchet(releases):
    """R1. Once a release carries `artifacts`, every later release must too. Returns finding strings."""
    armed = [i for i, r in enumerate(releases) if r["artifacts"] is not None]
    if not armed:
        return []
    findings = []
    for i in range(armed[0], len(releases)):
        if releases[i]["artifacts"] is None:
            findings.append("release {} drops the artifacts table a preceding release set; a later release "
                            "cannot silently drop the checksum baseline (forward ratchet)".format(
                                releases[i]["version"]))
    return findings


def latest_armed(releases):
    """The last release carrying `artifacts` (the one attested against the working tree), or None."""
    for rel in reversed(releases):
        if rel["artifacts"] is not None:
            return rel
    return None


def validate_table(version, artifacts):
    """A1/A2. The target release's artifacts table must be non-empty, key every path under site/downloads/,
    and record each value as sha256 + 64 lowercase hex. Returns {path: hex}. Raises GateError (exit 2) on
    any malformed input: a malformed baseline can never be answered, so it fails closed rather than as a
    finding."""
    if not artifacts:
        raise GateError("release {} records an empty [release.artifacts] table; an armed release must name "
                        "at least one artifact and its digest".format(version))
    digests = {}
    for path, value in artifacts.items():
        if path.startswith("/") or ".." in Path(path).parts or not path.startswith(ARTIFACT_ROOT):
            raise GateError("release {} artifact key {!r} is not a repo-relative path under {} (A1)".format(
                version, path, ARTIFACT_ROOT))
        if not isinstance(value, str):
            raise GateError("release {} artifact {!r} has a non-string digest {!r} (A2)".format(
                version, path, value))
        m = DIGEST_RE.fullmatch(value)
        if m is None:
            raise GateError("release {} artifact {!r} digest {!r} is not sha256 + 64 lowercase hex "
                            "(A2)".format(version, path, value))
        digests[path] = m.group(1)
    return digests


def hash_file(root, path):
    """A3. The SHA-256 hex of the artifact at root/path. A missing or unreadable file is fail-closed
    (exit 2): a check that cannot read the artifact it attests reports that, never a clean pass."""
    try:
        data = (root / path).read_bytes()
    except OSError as exc:
        raise GateError("cannot read artifact {} (A3): {}".format(path, exc))
    return hashlib.sha256(data).hexdigest()


def check_containment(root, version, paths):
    """B4. A recorded path whose real path leaves site/downloads/ fails closed (exit 2)."""
    top = os.path.realpath(root / ARTIFACT_ROOT)
    for path in sorted(paths):
        real = os.path.realpath(root / path)
        if os.path.commonpath([top, real]) != top:
            raise GateError("release {} artifact {} resolves to {}, outside {} (B4)".format(
                version, path, real, ARTIFACT_ROOT))


def check_version_shape(version):
    """C2. A packaging gate needs a plain X.Y.Z target version (exit 2 otherwise)."""
    if version_tuple(version) is None:
        raise GateError("armed release version {} is not a plain X.Y.Z (C2)".format(_short(version)))


def check_completeness(version, digests, plugins):
    """C1. The recorded set equals required_artifacts(version, plugins)."""
    want, got = required_artifacts(version, plugins), set(digests)
    out = []
    for path in sorted(want - got):
        out.append("release {} does not record required artifact {} (C1)".format(version, path))
    for path in sorted(got - want):
        out.append("release {} records {}, outside the release artifact set (C1)".format(version, path))
    return out


def earlier_plugin_archives(releases, target):
    """{path: hex} of the plugin archives every earlier armed packaging release records: each recorded
    site/downloads/<plugin>-plugin-<that release's version>.zip, read from its own record (an earlier release
    that records none is exit 2: a packaging release always records its plugin archives)."""
    out = {}
    for rel in releases:
        if rel is target or rel["artifacts"] is None or not packaging_applies(rel["version"]):
            continue
        found = 0
        for path, value in rel["artifacts"].items():
            name = path[len(ARTIFACT_ROOT):] if path.startswith(ARTIFACT_ROOT) else ""
            m = build_plugin_release.ARCHIVE_RE.fullmatch(name)
            if m is None or m.group(2) != rel["version"]:
                continue
            d = DIGEST_RE.fullmatch(value) if isinstance(value, str) else None
            if d is None:
                raise GateError("release {} does not record {} as sha256 + 64 lowercase hex (R2)".format(
                    rel["version"], path))
            out[path] = d.group(1)
            found += 1
        if not found:
            raise GateError("release {} records no plugin archive (R2)".format(rel["version"]))
    return out


def check_retention(root, retained):
    """R2. Every earlier release's plugin archive is still published with its recorded bytes."""
    out = []
    check_containment(root, "earlier", retained)
    for path, expected in sorted(retained.items()):
        try:
            got = hash_file(root, path)
        except GateError as exc:
            raise GateError("retained archive {} is no longer published, so a catalog that named it points at "
                            "a dead link (R2): {}".format(path, exc))
        if got != expected:
            out.append("retained archive {}: recorded sha256:{} but the working tree hashes to sha256:{} "
                       "(R2)".format(path, expected, got))
    return out


def check_present(root, path, label):
    """A3 between releases: the file at root/path exists and is readable. No digest is computed. A missing
    or unreadable file is fail-closed (exit 2)."""
    try:
        with open(root / path, "rb") as fh:
            fh.read(1)
    except OSError as exc:
        raise GateError("cannot read artifact {} ({}): {}".format(path, label, exc))


def check_catalog_link(root, version, digests, plugins, compare_digests=True):
    """L1. The hosted marketplace names each recorded plugin archive with its recorded digest. With
    compare_digests False (between releases) the value must only be 64 lowercase hex."""
    try:
        catalog = json.loads((root / CATALOG_PATH).read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise GateError("cannot read {} (L1): {}".format(CATALOG_PATH, exc))
    entries = catalog.get("plugins") if isinstance(catalog, dict) else None
    if not isinstance(entries, list):
        raise GateError("{} has no plugins array (L1)".format(CATALOG_PATH))
    seen = {}
    for entry in entries:
        src = entry.get("source") if isinstance(entry, dict) else None
        url = src.get("url") if isinstance(src, dict) else None
        if url is not None and not isinstance(url, str):
            raise GateError("{} carries a source url {!r} that is not a string (L1)".format(CATALOG_PATH, url))
        seen.setdefault(url, []).append(src.get("sha256") if isinstance(src, dict) else None)
    out = []
    want_urls = set()
    for p in plugins:
        path = ARTIFACT_ROOT + plugin_archive(p, version)
        url = SITE_ORIGIN + "/downloads/" + plugin_archive(p, version)
        want_urls.add(url)
        hits = seen.get(url, [])
        if len(hits) != 1:
            out.append("{} names {} {} time(s), not once (L1)".format(CATALOG_PATH, url, len(hits)))
        elif not compare_digests:
            if not isinstance(hits[0], str) or HEX64_RE.fullmatch(hits[0]) is None:
                out.append("{}: {} carries sha256 {!r}, not 64 lowercase hex (L1)".format(CATALOG_PATH, url, hits[0]))
        elif hits[0] != digests.get(path):
            out.append("{}: {} carries sha256 {!r}, not the recorded {} (L1)".format(
                CATALOG_PATH, url, hits[0], digests.get(path)))
    for url in sorted(set(seen) - want_urls, key=str):
        out.append("{} names {!r}, which the release does not record (L1)".format(CATALOG_PATH, url))
    return out


def expected_sums(version, digests, retained, plugins):
    """The SHA256SUMS text: the target's versioned zips and every retained plugin archive, sorted by name."""
    versioned = {skill_archive(version)} | {plugin_archive(p, version) for p in plugins}
    names = {path[len(ARTIFACT_ROOT):]: hx for path, hx in retained.items()}
    for path, hx in digests.items():
        if path[len(ARTIFACT_ROOT):] in versioned:
            names[path[len(ARTIFACT_ROOT):]] = hx
    return "".join("{}  {}\n".format(hx, n) for n, hx in sorted(names.items()))


_SUMS_LINE_RE = re.compile(r"([0-9a-f]{64})  (\S+)", re.ASCII)


def check_sums(root, version, digests, retained, plugins, compare_digests=True):
    """S1. SHA256SUMS lists exactly the versioned files with their recorded digests. With compare_digests
    False (between releases) each line must be 64 lowercase hex, two spaces and a name, the names must equal
    the expected names in order, and the file must end with a newline; no digest is compared."""
    try:
        text = (root / SUMS_PATH).read_bytes().decode("ascii")
    except (OSError, UnicodeDecodeError) as exc:
        raise GateError("cannot read {} (S1): {}".format(SUMS_PATH, exc))
    want = expected_sums(version, digests, retained, plugins)
    if not compare_digests:
        want_names = [line.split("  ", 1)[1] for line in want.splitlines()]
        lines = text.split("\n")
        matches = [_SUMS_LINE_RE.fullmatch(line) for line in lines[:-1]]
        if lines[-1] != "" or None in matches or [m.group(2) for m in matches] != want_names:
            return ["{} does not list exactly the versioned files, each with a 64 lowercase hex value, ending "
                    "with a newline; digests are not compared between releases (S1); want the names:\n{}".format(
                        SUMS_PATH, "\n".join(want_names))]
        return []
    if text != want:
        return ["{} does not list exactly the versioned files with their recorded digests (S1); want:\n{}"
                .format(SUMS_PATH, want.rstrip("\n"))]
    return []


_PLUGIN_ALIAS_RE = re.compile(r"/downloads/(\S+)-plugin-latest\.zip", re.ASCII)


def check_latest_alias(root, version, plugins, stale=False):
    """L2. Each plugin's latest alias answers 302 to the target release's archive, exactly once. The skill's
    alias (set by hand in the freeze, RELEASING.md step 2) is accepted; when present it must answer 302 to the
    target's skill archive, exactly once, in every state and under the Q3 (b) waiver too (X4). stale (between releases) makes a
    plugin latest alias row for a plugin the record does not name a finding (L3)."""
    try:
        lines = (root / REDIRECTS_PATH).read_text(encoding="utf-8").split("\n")
    except (OSError, ValueError) as exc:
        raise GateError("cannot read {} (L2): {}".format(REDIRECTS_PATH, exc))
    out = []
    wanted = [("/downloads/" + build_plugin_release.latest_name(p), ["/downloads/" + plugin_archive(p, version)],
               True) for p in plugins]
    wanted.append(("/downloads/" + build_plugin_release.SKILL_LATEST_NAME,
                   ["/downloads/" + skill_archive(version)], False))
    for alias, targets, required in wanted:
        rows = [line.split() for line in lines if line.split()[:1] == [alias]]
        if all(rows != [[alias, target, "302"]] for target in targets) and (required or rows):
            out.append("{} must carry exactly one {} (302, never 301), got {!r} (L2)".format(
                REDIRECTS_PATH, " or ".join(repr(" ".join([alias, t, "302"])) for t in targets),
                [" ".join(r) for r in rows]))
    if stale:
        for line in lines:
            m = _PLUGIN_ALIAS_RE.fullmatch(line.split()[0]) if line.split() else None
            if m is not None and m.group(1) not in plugins:
                out.append("{} carries {!r}, a latest alias for plugin {!r}, which the record does not name "
                           "(L3)".format(REDIRECTS_PATH, line, m.group(1)))
    return out


def check_evidence_pairing(evidence, digests, compare_digests=True):
    """P1. Each recorded file is paired with its own digest in one <li>, outside comments, lowercase,
    bounded by its element. With compare_digests False (between releases) each recorded file must be paired
    exactly once with a 64 lowercase hex value; the value is not compared with the record."""
    visible = _COMMENT_RE.sub("", evidence)
    pairs = {}
    for item in _LI_RE.findall(visible):
        for name, value in _PAIR_RE.findall(item):
            pairs.setdefault(name, []).append(value)
    out = []
    for path, hx in sorted(digests.items()):
        name = path[len(ARTIFACT_ROOT):]
        values = pairs.get(name, [])
        if not compare_digests:
            if len(values) != 1 or HEX64_RE.fullmatch(values[0]) is None:
                out.append("{}: {} is not paired once with a <code>sha256:</code> of 64 lowercase hex in one "
                           "<li>, got {!r}; digests are not compared between releases (P1)".format(
                               EVIDENCE_PATH, "/downloads/" + name, values))
            continue
        if values != [hx] or HEX64_RE.fullmatch(values[0]) is None:
            out.append("{}: {} is not paired once with <code>sha256:{}</code> in one <li>, got {!r}{} (P1)".format(
                EVIDENCE_PATH, "/downloads/" + name, hx, values,
                "; the page lists the target release's files only, so remove the previous release's line "
                "(RELEASING.md step 4)" if len(values) > 1 else ""))
    return out


def check_evidence_release(evidence, version):
    """P2. The evidence page's one release heading and one Version field name the target release, outside
    comments. Each is counted in any letter case, and a heading by its shown text, so a second one in another case
    or holding inline markup is a finding too; the one the page carries must still be the plain form. The operator
    updates both in docs/evidence.md, the page's source."""
    visible = _COMMENT_RE.sub("", evidence)
    out = []
    headings = _RELEASE_HEADING_RE.findall(visible)
    any_headings = []
    for element in _H2_ELEMENT_RE.findall(visible):
        shown = _RELEASE_TEXT_RE.fullmatch(html.unescape(_TAG_RE.sub("", element)))
        if shown is not None:
            any_headings.append(shown.group(1))
    if headings != [version] or len(any_headings) != 1:
        out.append("{}: the release heading must read <h2>Release {}</h2> exactly once, got {!r}; update the release "
                   "heading in docs/evidence.md, its source (P2)".format(
                       EVIDENCE_PATH, version, ["Release " + h for h in any_headings]))
    fields = [value.rstrip(".") for value in _VERSION_FIELD_RE.findall(visible)]
    any_fields = [value.rstrip(".") for value in _VERSION_FIELD_ANY_RE.findall(visible)]
    if fields != [version] or len(any_fields) != 1:
        out.append("{}: the Version field must name {} exactly once, got {!r}; update the Version field in "
                   "docs/evidence.md, its source (P2)".format(EVIDENCE_PATH, version, any_fields))
    return out


def check_evidence_dormant(evidence):
    """D1. While dormant, the evidence page must not assert any published digest. Returns findings."""
    if EVIDENCE_DIGEST_RE.search(evidence):
        return ["{} asserts a published checksum while no release records one; a page must not claim a "
                "baseline before it exists (D1)".format(EVIDENCE_PATH)]
    return []


# --- the two states ---------------------------------------------------------------------------------

def dormant(evidence):
    """No release carries artifacts. Prints the honest NOT APPLICABLE, runs D1, returns findings."""
    print("artifact-checksums: NOT APPLICABLE (no release records artifact checksums; the gate arms with "
          "the first recorded digest at the content freeze)")
    return check_evidence_dormant(evidence)


def armed(root, releases, evidence):
    """A release carries artifacts. Prints its status, returns findings. Raises GateError (exit 2) on any
    malformed input or unreadable artifact (A1/A2/A3); the ratchet (R1), the hash mismatch (A4), and the
    stale-evidence check (A5) are findings (exit 1)."""
    findings = check_ratchet(releases)
    target = latest_armed(releases)
    digests = validate_table(target["version"], target["artifacts"])
    check_containment(root, target["version"], digests)
    check_version_shape(target["version"])
    if packaging_applies(target["version"]):
        version = target["version"]
        plugins = plugin_names(root)
        retained = earlier_plugin_archives(releases, target)
        findings += check_completeness(version, digests, plugins)
        findings += check_retention(root, retained)
        findings += check_catalog_link(root, version, digests, plugins)
        findings += check_sums(root, version, digests, retained, plugins)
        findings += check_latest_alias(root, version, plugins)
        findings += check_evidence_pairing(evidence, digests)
        findings += check_evidence_release(evidence, version)
    for path, expected in sorted(digests.items()):
        got = hash_file(root, path)
        if got != expected:
            findings.append("release {} artifact {}: recorded sha256:{} but the working tree hashes to "
                            "sha256:{} (A4)".format(target["version"], path, expected, got))
        if expected not in evidence:
            findings.append("release {} artifact {}: recorded digest sha256:{} does not appear in {} "
                            "(the public page is stale or still pending) (A5)".format(
                                target["version"], path, expected, EVIDENCE_PATH))
    if not findings:
        print("artifact-checksums: ARMED (release {}: {} artifact(s) hashed and matched, each digest "
              "present in {})".format(target["version"], len(digests), EVIDENCE_PATH))
    return findings


def armed_between(root, releases, evidence):
    """A release carries artifacts and changelog.toml carries [unreleased] (between releases). Runs every
    armed check that hashes no file and compares no value with a recorded digest: R1, A1/A2, B4, C2, C1 against
    the plugin set the record names (ruling Q1 (b): the live roster comparison runs on release commits only),
    the R2 record and retained presence, A3 presence (with the Q3 (b) waiver, X4), L1/S1/P1 format, L2, and P2
    (the evidence page's release heading and Version field name the target release; it hashes no file and
    compares no digest).
    A4, the R2 bytes check and A5 do not run. Prints its status, returns findings; raises GateError (exit 2) as
    armed() does."""
    findings = check_ratchet(releases)
    target = latest_armed(releases)
    digests = validate_table(target["version"], target["artifacts"])
    check_containment(root, target["version"], digests)
    check_version_shape(target["version"])
    waived = None
    if packaging_applies(target["version"]):
        version = target["version"]
        plugins = record_plugins(version, digests)
        retained = earlier_plugin_archives(releases, target)
        findings += check_record_roster(version, plugins)
        findings += check_completeness(version, digests, plugins)
        check_containment(root, "earlier", retained)
        for path in sorted(retained):
            check_present(root, path, "R2")
        skill_path = ARTIFACT_ROOT + skill_archive(version)
        newer = None
        if skill_path in digests and not os.path.lexists(root / skill_path):
            newer = newer_skill_archive(root, version)
            if newer is not None:
                waived = skill_path
        findings += check_catalog_link(root, version, digests, plugins, compare_digests=False)
        findings += check_sums(root, version, digests, retained, plugins, compare_digests=False)
        findings += check_latest_alias(root, version, plugins, stale=True)
        findings += check_evidence_pairing(evidence, digests, compare_digests=False)
        findings += check_evidence_release(evidence, version)
    for path in sorted(digests):
        if path != waived:
            check_present(root, path, "A3")
    if not findings:
        ran = ("record, presence, containment, catalogue, sums, aliases and evidence format"
               if packaging_applies(target["version"]) else "record, presence and containment")
        print("artifact-checksums: BETWEEN RELEASES (release {} armed: {} checked; no digest compared until "
              "the next release commit)".format(target["version"], ran))
        if waived is not None:
            print("artifact-checksums: X4 waiver: recorded {} is absent and the readable higher-version skill "
                  "archive {} is present; only its presence check is skipped, and the skill alias line is "
                  "checked against the recorded archive as without the waiver".format(waived, newer))
    return findings


def select_mode(data, releases):
    """The gate mode from the tree alone: 'dormant' when no release carries artifacts, else 'between' when
    changelog.toml has a top-level [unreleased] key, else 'armed' (a release commit: full attestation)."""
    if latest_armed(releases) is None:
        return "dormant"
    return "between" if "unreleased" in data else "armed"


def check_unreleased_bound(data, releases):
    """Called only when the gate is armed and [unreleased] is present. The [unreleased] table must pass the
    shape check, and its version and the latest release's must be plain X.Y.Z with [unreleased] strictly
    above. Anything else raises GateError (exit 2): the gate cannot place the tree, so it cannot pick a mode."""
    problem = unreleased_problem(data["unreleased"])
    if problem is not None:
        raise GateError("changelog.toml {} (bound)".format(problem))
    planned = version_tuple(data["unreleased"].get("version"))
    latest = version_tuple(releases[-1]["version"])
    if planned is None or latest is None:
        raise GateError("cannot place [unreleased] {} against the latest release {}: both must be a plain "
                        "X.Y.Z (bound)".format(_short(data["unreleased"].get("version")),
                                               _short(releases[-1]["version"])))
    if not planned > latest:
        raise GateError("[unreleased] {} is not strictly above the latest release {} (bound)".format(
            data["unreleased"]["version"], releases[-1]["version"]))


_PASS_LINES = {
    "dormant": "PASS: artifact checksums hold (dormant, or every recorded digest matches its file and the "
               "evidence page)",
    "armed": "PASS: artifact checksums hold (dormant, or every recorded digest matches its file and the "
             "evidence page)",
    "between": "PASS: artifact checksum record holds between releases (attestation runs on release commits)",
}


def run(root):
    """Run the gate against `root`. Returns the exit code 0/1/2."""
    try:
        try:
            data = load_toml(root / "changelog.toml")
        except (OSError, ValueError) as exc:
            raise GateError("cannot read changelog.toml: {}".format(exc))
        releases = extract_releases(data)
        evidence = load_evidence(root)
        mode = select_mode(data, releases)
        if mode == "dormant":
            findings = dormant(evidence)
        elif mode == "between":
            check_unreleased_bound(data, releases)
            findings = armed_between(root, releases, evidence)
        else:
            findings = armed(root, releases, evidence)
    except GateError as exc:
        print("error: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    if findings:
        print("FAIL: {} artifact-checksum finding(s)".format(len(findings)))
        for finding in findings:
            print("  " + finding)
        return 1
    print(_PASS_LINES[mode])
    return 0


# --- self-test --------------------------------------------------------------------------------------
# Deterministic temp-root fixtures in the house style (no wall clock; the temp-root path suffix is random but the verdict is not): the dormant path, the
# D1 honesty catch, and each armed fail case (A1..A5, R1), the between-releases path (each digest-only
# change exit 0 with BETWEEN RELEASES; each [unreleased] shape or bound failure exit 2) run against a throwaway tree where a writable
# tempdir exists; where none does they are a NAMED NOT RUN failure (never a skip beside a PASS). The
# inertness companion (a [release.artifacts] table is inert to gen_changelog and the monotonicity gate;
# check_versions reads only the version, so it is inert by construction and not re-exercised here) is a
# pure in-memory check that ALWAYS runs.

_EVIDENCE_CLEAN = "<html><body><p>Checksum: pending</p></body></html>\n"


def _changelog_text(specs):
    """specs is a list of (version, artifacts_dict_or_None), oldest to newest."""
    lines = ['title = "Changelog: self-test"', 'note = "self-test"', ""]
    for version, artifacts in specs:
        lines += ["[[release]]", 'title = "r"', 'version = "{}"'.format(version),
                  'date = "2026-01-01"', 'items = ["x"]']
        if artifacts is not None:
            lines.append("[release.artifacts]")
            for path, value in artifacts.items():
                lines.append('"{}" = "{}"'.format(path, value))
        lines.append("")
    return "\n".join(lines)


def _build(base, specs, evidence, downloads):
    """Write a throwaway root: changelog.toml from specs, site/evidence.html from evidence text, and each
    name->bytes under site/downloads/. Returns base."""
    base.mkdir(parents=True, exist_ok=True)
    (base / "changelog.toml").write_text(_changelog_text(specs), encoding="utf-8")
    ev = base / EVIDENCE_PATH
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text(evidence, encoding="utf-8")
    dl = base / ARTIFACT_ROOT
    dl.mkdir(parents=True, exist_ok=True)
    for name, data in downloads.items():
        (dl / name).write_bytes(data)
    return base


def _run_quiet(root):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return run(root)


def _run_capture(root):
    """(exit code, stdout and stderr text) of run(root)."""
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        rc = run(root)
    return rc, out.getvalue()


_FX_PLUGINS = ("aiqt", "aiqt-hooks")


def _fx_repo_marketplace(plugins):
    return (json.dumps({"name": "aiqt", "owner": {"name": "o"}, "plugins": [
        {"name": p, "source": "./plugin/" + p} for p in plugins]}, indent=2) + "\n").encode()


def _zip_bytes(text):
    """Real ZIP archive bytes (one stored member, a fixed timestamp), written with the standard library."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr(zipfile.ZipInfo("SKILL.md", date_time=(2026, 1, 1, 0, 0, 0)), text)
    return buf.getvalue()


def _pkg_layout(target, earlier=None):
    """A packaging release fixture: ({root-relative path: bytes}, changelog specs). The earlier release, when
    given, keeps only its plugin archives on disk (the skill zip is latest-only)."""
    PLUGINS = _FX_PLUGINS
    files, specs, retained = {}, [], {}
    files[".claude-plugin/marketplace.json"] = _fx_repo_marketplace(PLUGINS)
    for v in ([earlier] if earlier else []) + [target]:
        content = {skill_archive(v): _zip_bytes(b"skill zip " + v.encode()),
                   "aiqt-instructions.md": b"instructions " + v.encode()}
        for p in PLUGINS:
            content[plugin_archive(p, v)] = "{} plugin archive {}".format(p, v).encode()
        table = {ARTIFACT_ROOT + n: "sha256:" + hashlib.sha256(b).hexdigest() for n, b in content.items()}
        specs.append((v, table))
        for n, b in content.items():
            if v == target or n in {plugin_archive(p, v) for p in PLUGINS}:
                files[ARTIFACT_ROOT + n] = b
        if v != target:
            retained.update({n: hashlib.sha256(b).hexdigest() for n, b in content.items()
                             if n in {plugin_archive(p, v) for p in PLUGINS}})
    table = specs[-1][1]
    hexes = {path[len(ARTIFACT_ROOT):]: value[len("sha256:"):] for path, value in table.items()}
    files[EVIDENCE_PATH] = ("<h2>Release {0}</h2>\n<ul><li><b style=\"color:var(--ink)\">Version:</b> {0}, the "
                            "pack.</li></ul>\n".format(target) + "<ul>\n" + "".join(
        "<li><code>/downloads/{}</code> <code>sha256:{}</code></li>\n".format(n, h)
        for n, h in sorted(hexes.items())) + "</ul>\n").encode()
    files[CATALOG_PATH] = json.dumps({"name": "aiqt", "plugins": [
        {"name": p, "source": {"source": "archive",
                               "url": "https://aiqt.ai/downloads/" + plugin_archive(p, target),
                               "sha256": hexes[plugin_archive(p, target)]}} for p in PLUGINS]}).encode()
    listed = dict(retained)
    listed.update({n: h for n, h in hexes.items() if n.endswith(".zip")})
    files[SUMS_PATH] = "".join("{}  {}\n".format(h, n) for n, h in sorted(listed.items())).encode()
    files[REDIRECTS_PATH] = ("/rule1 /rules/#rule1 301\n" + "".join(
        "/downloads/{} /downloads/{} 302\n".format(build_plugin_release.latest_name(p), plugin_archive(p, target))
        for p in PLUGINS) + "/downloads/{} /downloads/{} 302\n".format(
        build_plugin_release.SKILL_LATEST_NAME, skill_archive(target))).encode()
    return files, specs


def _pkg_write(base, files, specs, unreleased=None):
    """Write a packaging fixture; `unreleased`, when given, is appended to changelog.toml as is (between
    releases)."""
    base.mkdir(parents=True, exist_ok=True)
    text = _changelog_text(specs) + ("\n" + unreleased + "\n" if unreleased is not None else "")
    (base / "changelog.toml").write_text(text, encoding="utf-8")
    for rel, data in files.items():
        if data is None:
            continue
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, tuple) and data[0] == "mode-000":
            p.write_bytes(data[1])
            os.chmod(p, 0)
        elif isinstance(data, tuple):
            os.symlink(data[1], p)
        else:
            p.write_bytes(data)
    return base


def _packaging_vectors(base_tmp, failures):
    """The packaging checks (C1, C2, R2, L1, S1, L2, P1, P2, B4): each vector names the exit and the check tag
    its finding must carry, so a check with its part removed fails here even when another check also fires."""
    v = PACKAGING_FIRST_VERSION
    skill, instr = ARTIFACT_ROOT + skill_archive(v), ARTIFACT_ROOT + "aiqt-instructions.md"
    a_zip, h_zip = ARTIFACT_ROOT + plugin_archive("aiqt", v), ARTIFACT_ROOT + plugin_archive("aiqt-hooks", v)

    def vector(label, want_rc, tag, mutate=None, target=v, earlier=None, unreleased=None, status=None,
               not_status=None):
        """`tag` is the reason a failing vector's output must carry; `status` is the mode line a passing
        vector must print, and `not_status` a text it must not print."""
        files, specs = _pkg_layout(target, earlier)
        if mutate is not None:
            mutate(files, specs[-1][1], specs)
        root = _pkg_write(base_tmp / ("pkg-" + label), files, specs, unreleased)
        try:
            rc, out = _run_capture(root)
        except Exception as exc:  # an escape from run() (a traceback, exit 1 at the command) is this vector's failure
            rc, out = "an uncaught {}".format(type(exc).__name__), str(exc)
        if (rc != want_rc or (tag and "({})".format(tag) not in out) or (status and status not in out)
                or (not_status and not_status in out)):
            failures.append("packaging {}: expected exit {}{}{} (got exit {}: {})".format(
                label, want_rc, " with a {} finding".format(tag) if tag else "",
                " printing {!r}".format(status) if status else "", rc, " ".join(out.split())[:300]))

    def drop(path):
        return lambda files, table, specs: table.pop(path)

    def edit(path, old, new):
        def apply(files, table, specs):
            files[path] = files[path].replace(old.encode(), new.encode())
        return apply

    hexes = {p: v2[len("sha256:"):] for p, v2 in _pkg_layout(v)[1][-1][1].items()}
    vector("baseline", 0, None)
    vector("baseline-retained", 0, None, target="1.1.2", earlier=v)

    # The cut after an armed release: a freeze landed apart from its release record is still refused. At 1.1.2's
    # freeze (folded, not yet recorded) the gate targets the armed 1.1.1 and refuses it three ways: G1 the
    # unrecorded fold (R1), G2 the 1.1.1 skill zip the bump removed (A3), G3 the instruction file the bump
    # regenerated (A4). baseline-retained above is the state with the freeze and its record landed together.
    def split_freeze(skill_removed=False, instructions_changed=False):
        def apply(files, table, specs):
            specs.append(("1.1.2", None))
            if skill_removed:
                files[skill] = None
            if instructions_changed:
                files[instr] = b"instructions 1.1.2"
        return apply
    vector("C-R2-split-freeze-unrecorded", 1, "forward ratchet", split_freeze())
    vector("C-R3-split-freeze-skill-zip-removed", 2, "A3", split_freeze(skill_removed=True))
    vector("C-R4-split-freeze-instructions-regenerated", 1, "A4", split_freeze(instructions_changed=True))
    vector("C1-aiqt-archive-dropped", 1, "C1", drop(a_zip))
    vector("C1-hooks-archive-dropped", 1, "C1", drop(h_zip))
    vector("C1-instructions-dropped", 1, "C1", drop(instr))

    def extra(files, table, specs):
        files[ARTIFACT_ROOT + "extra.txt"] = b"extra"
        table[ARTIFACT_ROOT + "extra.txt"] = "sha256:" + hashlib.sha256(b"extra").hexdigest()
        files[EVIDENCE_PATH] += "<ul><li><code>/downloads/extra.txt</code> <code>sha256:{}</code></li></ul>\n".format(
            hashlib.sha256(b"extra").hexdigest()).encode()
    vector("C1-extra-path", 1, "C1", extra)

    def renamed_skill(new_name):
        def apply(files, table, specs):
            new = ARTIFACT_ROOT + new_name
            files[new] = files.pop(skill)
            table[new] = table.pop(skill)
            files[EVIDENCE_PATH] = files[EVIDENCE_PATH].replace(skill_archive(v).encode(), new_name.encode())
            files[SUMS_PATH] = files[SUMS_PATH].replace(skill_archive(v).encode(), new_name.encode())
        return apply
    vector("C1-stale-skill-name", 1, "C1", renamed_skill(skill_archive("1.1.0")))
    # The bare aiqt-<V>.zip spelling is not the skill archive's aiqt-skill-<V>.zip.
    vector("C1-bare-skill-spelling", 1, "C1", renamed_skill("aiqt-{}.zip".format(v)))

    # One source for the plugin list: a third plugin in the repository marketplace needs its own archive.
    def third_plugin(files, table, specs):
        files[".claude-plugin/marketplace.json"] = _fx_repo_marketplace(_FX_PLUGINS + ("aiqt-extra",))
    vector("C1-plugin-list-from-marketplace", 1, "C1", third_plugin)
    vector("C1-plugin-list-unreadable", 2, "C1",
           lambda files, table, specs: files.update({".claude-plugin/marketplace.json": b"{"}))
    vector("C2-version-not-plain", 2, "C2", target="1.1.1-rc1")
    # An oversized target version on a release commit is exit 2 at C2 with a bounded diagnostic.
    files, specs = _pkg_layout(v)
    specs[-1] = ("1." + "1" * 5000 + ".1", specs[-1][1])
    rc, out = _run_capture(_pkg_write(base_tmp / "pkg-C2-version-oversized", files, specs))
    if rc != 2 or "(C2)" not in out or len(out) > 1000:
        failures.append("packaging C2-version-oversized: expected exit 2 at C2 with a bounded message (got exit "
                        "{}, {} chars: {})".format(rc, len(out), out.strip()[:200]))

    def lose_retained(files, table, specs):
        files[ARTIFACT_ROOT + plugin_archive("aiqt-hooks", v)] = None
    vector("R2-retained-deleted", 2, "R2", lose_retained, target="1.1.2", earlier=v)

    def change_retained(files, table, specs):
        files[ARTIFACT_ROOT + plugin_archive("aiqt", v)] += b"!"
    vector("R2-retained-changed", 1, "R2", change_retained, target="1.1.2", earlier=v)

    # R2 reads an earlier release's plugin archives from its own record, not from today's plugin list: a
    # plugin dropped from the marketplace keeps its published archives.
    def dropped_plugin_deleted(files, table, specs):
        files[".claude-plugin/marketplace.json"] = _fx_repo_marketplace(("aiqt",))
        files[ARTIFACT_ROOT + plugin_archive("aiqt-hooks", v)] = None
    vector("R2-dropped-plugin-retained-deleted", 2, "R2", dropped_plugin_deleted, target="1.1.2", earlier=v)

    def earlier_extra_recorded(files, table, specs):
        specs[0][1][ARTIFACT_ROOT + plugin_archive("aiqt-extra", v)] = "sha256:" + "e" * 64
    vector("R2-earlier-extra-plugin-missing", 2, "R2", earlier_extra_recorded, target="1.1.2", earlier=v)
    vector("L1-catalog-digest-differs", 1, "L1", edit(CATALOG_PATH, hexes[a_zip], "0" * 64))
    vector("L1-catalog-missing", 2, "L1", lambda files, table, specs: files.update({CATALOG_PATH: None}))

    # A source url that is a JSON array or object is malformed input (exit 2, named), never a lookup key
    # that ends the run with a traceback (exit 1).
    def catalog_url_typed(url):
        def apply(files, table, specs):
            doc = json.loads(files[CATALOG_PATH].decode("utf-8"))
            doc["plugins"].append({"name": "extra", "source": {"source": "archive", "url": url, "sha256": "0" * 64}})
            files[CATALOG_PATH] = json.dumps(doc).encode()
        return apply
    vector("L1-catalog-url-array", 2, "L1", catalog_url_typed(["https://aiqt.ai/downloads/x.zip"]))
    vector("L1-catalog-url-object", 2, "L1", catalog_url_typed({"href": "https://aiqt.ai/downloads/x.zip"}))

    def sums_extra(name):
        def apply(files, table, specs):
            files[SUMS_PATH] += "{}  {}\n".format("1" * 64, name).encode()
        return apply
    vector("S1-unversioned-listed", 1, "S1", sums_extra("aiqt-instructions.md"))
    vector("S1-alias-listed", 1, "S1", sums_extra(build_plugin_release.latest_name("aiqt")))
    vector("S1-skill-alias-listed", 1, "S1", sums_extra(build_plugin_release.SKILL_LATEST_NAME))
    vector("S1-retained-omitted", 1, "S1",
           lambda files, table, specs: files.update({SUMS_PATH: b"".join(
               line + b"\n" for line in files[SUMS_PATH].split(b"\n")
               if line and plugin_archive("aiqt", v).encode() not in line)}),
           target="1.1.2", earlier=v)
    vector("S1-missing", 2, "S1", lambda files, table, specs: files.update({SUMS_PATH: None}))
    vector("L2-alias-301", 1, "L2", edit(REDIRECTS_PATH, plugin_archive("aiqt", v) + " 302",
                                         plugin_archive("aiqt", v) + " 301"))
    vector("L2-alias-stale", 1, "L2", edit(REDIRECTS_PATH, "/downloads/" + plugin_archive("aiqt-hooks", v),
                                           "/downloads/" + plugin_archive("aiqt-hooks", "1.1.0")))
    vector("L2-alias-missing", 1, "L2", edit(REDIRECTS_PATH, "/downloads/{} /downloads/{} 302\n".format(
        build_plugin_release.latest_name("aiqt"), plugin_archive("aiqt", v)), ""))

    # The skill latest alias (set by hand in the freeze, RELEASING.md step 2; the fixture carries one good line):
    # accepted as the fixture has it, answering 302 to the target's aiqt-skill-<V>.zip, and accepted when absent. A 301 or a stale
    # target replaces the good line with one bad line; a second good line is appended.
    def skill_line(target_name, code):
        return "/downloads/{} /downloads/{} {}\n".format(build_plugin_release.SKILL_LATEST_NAME, target_name, code)

    def skill_alias(new_text):
        return edit(REDIRECTS_PATH, skill_line(skill_archive(v), "302"), new_text)
    vector("L2-skill-alias-accepted", 0, None)
    vector("L2-skill-alias-301", 1, "L2", skill_alias(skill_line(skill_archive(v), "301")))
    vector("L2-skill-alias-stale", 1, "L2", skill_alias(skill_line(skill_archive("1.1.0"), "302")))
    vector("L2-skill-alias-twice", 1, "L2", skill_alias(skill_line(skill_archive(v), "302") * 2))
    vector("L2-skill-alias-absent-accepted", 0, None, skill_alias(""))

    def swap(files, table, specs):
        a, h = hexes[a_zip], hexes[h_zip]
        files[EVIDENCE_PATH] = files[EVIDENCE_PATH].replace(a.encode(), b"@").replace(
            h.encode(), a.encode()).replace(b"@", h.encode())
    vector("P1-digest-next-to-wrong-file", 1, "P1", swap)

    def commented(files, table, specs):
        line = "<li><code>/downloads/{}</code> <code>sha256:{}</code></li>\n".format(
            plugin_archive("aiqt", v), hexes[a_zip]).encode()
        files[EVIDENCE_PATH] = files[EVIDENCE_PATH].replace(line, b"<!-- " + line + b" -->")
    vector("P1-digest-only-in-comment", 1, "P1", commented)
    vector("P1-uppercase-digest", 1, "P1", edit(EVIDENCE_PATH, hexes[a_zip], hexes[a_zip].upper()))
    vector("P1-longer-hex-run", 1, "P1", edit(EVIDENCE_PATH, hexes[a_zip] + "</code>", hexes[a_zip] + "0</code>"))

    # The page lists the target release's files only: the previous release's line for the unversioned
    # instruction file, left beside the new one, is a finding (RELEASING.md step 4 replaces the list).
    def previous_line_kept(files, table, specs):
        files[EVIDENCE_PATH] += "<ul><li><code>/downloads/aiqt-instructions.md</code> <code>sha256:{}</code></li></ul>\n".format(
            hashlib.sha256(b"instructions 1.1.0").hexdigest()).encode()
    vector("P1-previous-release-line-kept", 1, "P1", previous_line_kept)

    # P2: the target's checksums never sit under an earlier release's heading or Version field (RELEASING.md
    # step 4). The baselines above carry both at the target (coverage, also at 1.1.2); each case below is red
    # with check_evidence_release dropped from armed().
    vector("P2-stale-heading", 1, "P2", edit(EVIDENCE_PATH, "Release " + v, "Release 1.0.5"))
    vector("P2-stale-version-field", 1, "P2", edit(EVIDENCE_PATH, "</b> " + v + ",", "</b> 1.0.5,"))
    vector("P2-stale-heading-at-1.1.2", 1, "P2", edit(EVIDENCE_PATH, "Release 1.1.2", "Release " + v),
           target="1.1.2", earlier=v)
    vector("P2-heading-only-in-comment", 1, "P2", edit(EVIDENCE_PATH, "<h2>Release {}</h2>".format(v),
                                                       "<!-- <h2>Release {}</h2> -->".format(v)))
    vector("P2-second-version-field", 1, "P2", edit(EVIDENCE_PATH, "the pack.</li>",
                                                    "the pack.</li><li><b>Version:</b> 1.0.5</li>"))
    # HTML tag names are case-insensitive, so a second heading or Version field in another letter case is shown on
    # the page too and must be counted; each case below is red with the any-case count dropped.
    vector("P2-second-heading-other-case", 1, "P2", edit(EVIDENCE_PATH, "<h2>Release {}</h2>".format(v),
                                                         "<h2>Release {}</h2>\n<H2>release 1.0.5</H2>".format(v)))
    vector("P2-second-version-field-other-case", 1, "P2", edit(EVIDENCE_PATH, "the pack.</li>",
                                                               "the pack.</li><li><B>version:</B> 1.0.5</li>"))
    # A heading's shown text is its text with the inline tags removed, so a second release heading whose text holds
    # inline markup is shown on the page too and must be counted; each of the six red second-heading cases below is
    # green with the count reverted to the text-only pattern. The canonical page beside a marked-up heading that names
    # no release stays green, and a target heading that holds markup is still not the canonical form (red with the
    # canonical match dropped).
    canonical = "<h2>Release {}</h2>".format(v)
    vector("P2-second-heading-inline-markup", 1, "P2", edit(EVIDENCE_PATH, canonical,
                                                            canonical + "\n<h2>Release <em>1.0.5</em></h2>"))
    vector("P2-second-heading-other-case-markup", 1, "P2", edit(EVIDENCE_PATH, canonical, canonical +
                                                                "\n<H2 CLASS=\"old\"><SPAN>release</SPAN> <EM>1.0.5</EM></H2>"))
    vector("P2-second-heading-markup-across-lines", 1, "P2", edit(EVIDENCE_PATH, canonical, canonical +
                                                                  "\n<h2 id=\"old\">\n<strong>Release</strong>\n1.0.5\n</h2 >"))
    vector("P2-second-heading-entity-space", 1, "P2", edit(EVIDENCE_PATH, canonical,
                                                           canonical + "\n<h2>Release&nbsp;<em>1.0.5</em></h2>"))
    vector("P2-second-heading-closed-by-other-end-tag", 1, "P2", edit(EVIDENCE_PATH, canonical,
                                                                      canonical + "\n<h2>Release <em>1.0.5</em></h3>"))
    vector("P2-second-heading-unclosed", 1, "P2", edit(EVIDENCE_PATH, canonical,
                                                       "<h2>Release <em>1.0.5</em>\n" + canonical))
    vector("P2-canonical-beside-marked-up-other-heading", 0, None, edit(EVIDENCE_PATH, canonical,
                                                                        canonical + "\n<h2>The <em>published</em> files</h2>"))
    vector("P2-target-heading-marked-up", 1, "P2", edit(EVIDENCE_PATH, canonical,
                                                        "<h2>Release <em>{}</em></h2>".format(v)))
    # P2 between releases: P2 hashes no file and compares no digest, so it runs with [unreleased] present too; each
    # case below is green (exit 0, BETWEEN RELEASES) with check_evidence_release dropped from armed_between().
    p2_dev = '[unreleased]\nversion = "1.1.2"\ntitle = "next"\nitems = ["x"]\n'
    vector("dev-P2-stale-heading", 1, "P2", edit(EVIDENCE_PATH, "Release " + v, "Release 1.0.5"), unreleased=p2_dev)
    vector("dev-P2-stale-version-field", 1, "P2", edit(EVIDENCE_PATH, "</b> " + v + ",", "</b> 1.0.5,"),
           unreleased=p2_dev)

    def symlinked(files, table, specs):
        files["outside.zip"] = files[h_zip]
        files[h_zip] = ("symlink", "../../outside.zip")
    vector("B4-symlink-outside", 2, "B4", symlinked)

    # Release commits only (REL-111-CHECKSUM-AT-CUTS): with [unreleased] present the gate is BETWEEN
    # RELEASES, hashes no file and compares no value with a recorded digest; a tree without it (a release
    # commit) keeps full attestation.
    def dev(version="1.1.2", extra=""):
        return '[unreleased]\nversion = "{}"\ntitle = "next"\nitems = ["x"]\n{}'.format(version, extra)

    def grow(path):
        def apply(files, table, specs):
            files[path] = files[path] + b"!"
        return apply
    between = "artifact-checksums: BETWEEN RELEASES (release {} armed".format(v)
    vector("rel-clean-mode", 0, None, status="artifact-checksums: ARMED (release {}:".format(v),
           not_status="BETWEEN RELEASES")
    vector("dev-clean", 0, None, unreleased=dev(), status=between, not_status="ARMED (")
    vector("dev-clean-banner", 0, None, unreleased=dev(), status="armed: record, presence, containment, "
           "catalogue, sums, aliases and evidence format checked;")
    vector("dev-skill-regenerated", 0, None, grow(skill), unreleased=dev(), status=between)
    vector("dev-plugin-changed", 0, None, grow(a_zip), unreleased=dev(), status=between)
    vector("dev-instructions-regenerated", 0, None, grow(instr), unreleased=dev(), status=between)
    vector("dev-retained-changed", 0, None, change_retained, target="1.1.2", earlier=v, unreleased=dev("1.1.3"),
           status="artifact-checksums: BETWEEN RELEASES (release 1.1.2 armed")
    vector("dev-catalog-digest-changed", 0, None, edit(CATALOG_PATH, hexes[a_zip], "0" * 64), unreleased=dev(),
           status=between)
    vector("dev-sums-digest-changed", 0, None, edit(SUMS_PATH, hexes[a_zip], "1" * 64), unreleased=dev(),
           status=between)
    vector("dev-evidence-digest-changed", 0, None, edit(EVIDENCE_PATH, hexes[a_zip], "2" * 64),
           unreleased=dev(), status=between)
    # The bound: an [unreleased] the gate cannot place against the latest release is exit 2, never BETWEEN.
    vector("dev-unreleased-equal", 2, "bound", grow(skill), unreleased=dev(v))
    vector("dev-unreleased-below", 2, "bound", grow(skill), unreleased=dev("1.1.0"))
    vector("dev-unreleased-dev-suffix", 2, "bound", unreleased=dev("1.1.2-dev"))
    vector("dev-unreleased-empty", 2, "bound", unreleased="[unreleased]\n")
    vector("dev-unreleased-extra-key", 2, "bound", unreleased=dev(extra='date = "2026-01-01"\n'))
    vector("dev-latest-malformed", 2, "bound", target="1.1.1-rc1", unreleased=dev())
    # A latest release component above the integer-string conversion limit is exit 2, not a traceback.
    vector("dev-latest-oversized", 2, "bound",
           lambda files, table, specs: specs.append(("1.1." + "1" * 5000, None)), unreleased=dev())
    # Keep-guards between releases: format, names, presence and decoding still fail.
    vector("dev-catalog-digest-malformed", 1, "L1", edit(CATALOG_PATH, hexes[a_zip], "Z" * 64), unreleased=dev())
    vector("dev-sums-name-missing", 1, "S1",
           lambda files, table, specs: files.update({SUMS_PATH: b"".join(
               line + b"\n" for line in files[SUMS_PATH].split(b"\n")
               if line and plugin_archive("aiqt", v).encode() not in line)}), unreleased=dev())
    vector("dev-sums-no-final-newline", 1, "S1",
           lambda files, table, specs: files.update({SUMS_PATH: files[SUMS_PATH].rstrip(b"\n")}), unreleased=dev())
    vector("dev-evidence-digest-malformed", 1, "P1", edit(EVIDENCE_PATH, hexes[a_zip], hexes[a_zip].upper()),
           unreleased=dev())
    vector("dev-skill-missing", 2, "A3", lambda files, table, specs: files.update({skill: None}), unreleased=dev())
    # Q1 (b): between releases the plugin set comes from the record; the live roster runs on release commits.
    vector("dev-roster-changed", 0, None, third_plugin, unreleased=dev(), status=between)
    vector("rel-roster-changed", 1, "C1", third_plugin)
    vector("dev-record-plugin-dropped", 1, "L1", drop(h_zip), unreleased=dev())

    # Q3 (b): the recorded skill archive absent and a readable higher-version one present waives A3 presence
    # for it only (X4): the skill alias line is checked against the recorded archive as without the waiver;
    # a recorded path that is unreadable (dangling link, directory, unreadable file), or no newer archive,
    # stays exit 2.
    def skill_bumped(files, table, specs):
        files[ARTIFACT_ROOT + skill_archive("1.1.2")] = files.pop(skill)
    vector("dev-skill-bumped", 0, None, skill_bumped, unreleased=dev(), status="X4 waiver")

    # With several qualifying candidates the highest numeric version is chosen, never filename order: by
    # name 1.1.10 sorts first and 1.1.9 last, and neither is the highest.
    def three_candidates(files, table, specs):
        data = files.pop(skill)
        for cv in ("1.1.9", "1.1.10", "1.1.100"):
            files[ARTIFACT_ROOT + skill_archive(cv)] = data
    vector("dev-candidate-numeric-order", 0, None, three_candidates, unreleased=dev(),
           status="archive {} is present".format(skill_archive("1.1.100")))
    vector("rel-skill-bumped", 2, "A3", skill_bumped)
    vector("dev-skill-older-only", 2, "A3", lambda files, table, specs: files.update(
        {ARTIFACT_ROOT + skill_archive("1.1.0"): files.pop(skill)}), unreleased=dev())

    def skill_unreadable(files, table, specs):
        skill_bumped(files, table, specs)
        files[skill] = ("symlink", "missing-target.zip")
    vector("dev-skill-unreadable", 2, "A3", skill_unreadable, unreleased=dev())

    def skill_directory(files, table, specs):
        data = files.pop(skill)
        files[ARTIFACT_ROOT + skill_archive("1.1.2")] = data
        files[skill + "/inner"] = data
    vector("dev-skill-recorded-directory", 2, "A3", skill_directory, unreleased=dev())

    # A recorded skill archive the process cannot read is never waived. A mode-000 file is readable by a
    # privileged process, so the vector runs only where this process is refused a read of such a file.
    probe = base_tmp / "mode-000-probe"
    probe.write_bytes(b"x")
    os.chmod(probe, 0)
    try:
        with open(probe, "rb"):
            mode_000_readable = True
    except OSError:
        mode_000_readable = False

    def skill_mode_000(files, table, specs):
        data = files[skill]
        files[ARTIFACT_ROOT + skill_archive("1.1.2")] = data
        files[skill] = ("mode-000", data)
    if not mode_000_readable:
        vector("dev-skill-recorded-unreadable-file", 2, "A3", skill_mode_000, unreleased=dev())
    else:
        print("self-test: dev-skill-recorded-unreadable-file skipped (this process reads a mode-000 file)")

    # A listing of site/downloads that cannot be read waives nothing and says so (exit 2, A3), even with a
    # qualifying candidate present. Like the mode-000 vector it runs only where this process cannot list a
    # mode-0100 directory.
    files, specs = _pkg_layout(v)
    skill_bumped(files, specs[-1][1], specs)
    root = _pkg_write(base_tmp / "pkg-dev-candidate-listing-denied", files, specs, dev())
    downloads = root / ARTIFACT_ROOT
    os.chmod(downloads, 0o100)
    try:
        try:
            os.listdir(downloads)
            listing_denied = False
        except OSError:
            listing_denied = True
        if listing_denied:
            rc, out = _run_capture(root)
            if (rc != 2 or "candidate listing" not in out or "(A3)" not in out or "could not be found" not in out
                    or " is absent and the X4 candidate listing" in out):
                failures.append("packaging dev-candidate-listing-denied: expected exit 2 naming the candidate "
                                "listing (got exit {}: {})".format(rc, out.strip()[:300]))
        else:
            print("self-test: dev-candidate-listing-denied skipped (this process lists a mode-0100 directory)")
    finally:
        os.chmod(downloads, 0o700)

    def plugin_alias_wrong(files, table, specs):
        skill_bumped(files, table, specs)
        files[REDIRECTS_PATH] = files[REDIRECTS_PATH].replace(b" 302\n", b" 301\n", 1)
    vector("dev-skill-bumped-plugin-alias-checked", 1, "L2", plugin_alias_wrong, unreleased=dev())

    # Q3 (b) waives presence only: the skill alias line is checked against the recorded archive exactly as
    # without the waiver (it may answer 302 to the absent recorded archive); a line naming the newer archive
    # is a finding. Outside the waiver it is checked between releases as on a cut.
    def skill_bumped_alias(target_name, code):
        def apply(files, table, specs):
            files[ARTIFACT_ROOT + skill_archive("1.1.2")] = files.pop(skill)
            skill_alias(skill_line(target_name, code))(files, table, specs)
        return apply
    vector("dev-skill-bumped-alias-recorded", 0, None, skill_bumped_alias(skill_archive(v), "302"),
           unreleased=dev(), status="X4 waiver")
    vector("dev-skill-bumped-alias-newer", 1, "L2", skill_bumped_alias(skill_archive("1.1.2"), "302"),
           unreleased=dev())
    vector("dev-skill-bumped-alias-other", 1, "L2", skill_bumped_alias(skill_archive("1.1.0"), "302"),
           unreleased=dev())
    vector("dev-skill-bumped-alias-301", 1, "L2", skill_bumped_alias(skill_archive(v), "301"),
           unreleased=dev())
    vector("dev-skill-alias-stale", 1, "L2", skill_alias(skill_line(skill_archive("1.1.0"), "302")), unreleased=dev())

    # The candidate is a non-empty regular file directly in site/downloads, opened without following a
    # symlink; anything else is not a candidate, so the absent recorded archive stays exit 2 (A3).
    def candidate(kind):
        def apply(files, table, specs):
            data = files.pop(skill)
            new = ARTIFACT_ROOT + skill_archive("1.1.2")
            if kind == "empty":
                files[new] = b""
            elif kind == "inside-link":
                files[ARTIFACT_ROOT + "skill-copy.bin"] = data
                files[new] = ("symlink", "skill-copy.bin")
            elif kind == "outside-link":
                files["outside-skill.zip"] = data
                files[new] = ("symlink", "../../outside-skill.zip")
            else:
                files[new + "/inner"] = data
        return apply
    vector("dev-candidate-empty", 2, "A3", candidate("empty"), unreleased=dev())
    vector("dev-candidate-symlinked", 2, "A3", candidate("inside-link"), unreleased=dev())
    vector("dev-candidate-out-of-tree", 2, "A3", candidate("outside-link"), unreleased=dev())
    vector("dev-candidate-directory", 2, "A3", candidate("directory"), unreleased=dev())

    # The candidate must be a ZIP archive by its bytes: a plain-text file with an archive's name, or a
    # truncated ZIP, or a ZIP whose corruption the central-directory parse detects, is not a candidate (no
    # waiver, exit 2 at A3). Damaged member data is not detected here (the docstring's X4).
    def candidate_bytes(make):
        def apply(files, table, specs):
            files[ARTIFACT_ROOT + skill_archive("1.1.2")] = make(files.pop(skill))
        return apply
    vector("dev-candidate-plain-text", 2, "A3", candidate_bytes(lambda data: b"not an archive\n"),
           unreleased=dev())
    vector("dev-candidate-truncated-zip", 2, "A3", candidate_bytes(lambda data: data[:-10]), unreleased=dev())
    vector("dev-candidate-corrupt-zip", 2, "A3", candidate_bytes(
        lambda data: data.replace(b"PK\x01\x02", b"XX\x01\x02")), unreleased=dev())

    def zip_members(names):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as archive:
            for name in names:
                archive.writestr(zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), b"member\n")
        return buf.getvalue()

    def second_entry_broken(data):
        data = zip_members(["SKILL.md", "README.md"])
        cd = data.index(b"PK\x01\x02")
        second = data.index(b"PK\x01\x02", cd + 4)
        return data[:second] + b"XX" + data[second + 2:]

    def unsupported_version(data):
        cd = data.index(b"PK\x01\x02")
        return data[:cd + 6] + b"\xff\x00" + data[cd + 8:]  # version needed to extract: 25.5
    # Only the second central-directory entry is broken, so zipfile.is_zipfile (first entry only) accepts it;
    # the full parse refuses it. A ZIP with no members is not a readable skill archive. A ZIP the standard
    # library refuses as unsupported is exit 2 naming it, never a traceback. A central directory over
    # CANDIDATE_READ_LIMIT bytes is not read, so that candidate does not qualify.
    vector("dev-candidate-second-entry-corrupt", 2, "A3", candidate_bytes(second_entry_broken), unreleased=dev())
    vector("dev-candidate-no-members", 2, "A3", candidate_bytes(lambda data: zip_members([])), unreleased=dev())
    files, specs = _pkg_layout(v)
    candidate_bytes(unsupported_version)(files, specs[-1][1], specs)
    rc, out = _run_capture(_pkg_write(base_tmp / "pkg-dev-candidate-unsupported-zip", files, specs, dev()))
    if (rc != 2 or "(A3)" not in out or "NotImplementedError" not in out or skill_archive("1.1.2") not in out
            or "Traceback" in out):
        failures.append("packaging dev-candidate-unsupported-zip: expected exit 2 naming the candidate and "
                        "NotImplementedError (got exit {}: {})".format(rc, " ".join(out.split())[:300]))
    # A qualifying 1.1.2 beside an unsupported 1.1.3: the unsupported one still ends the search (exit 2).
    files, specs = _pkg_layout(v)
    data = files.pop(skill)
    files[ARTIFACT_ROOT + skill_archive("1.1.2")] = data
    files[ARTIFACT_ROOT + skill_archive("1.1.3")] = unsupported_version(data)
    rc, out = _run_capture(_pkg_write(base_tmp / "pkg-dev-candidate-unsupported-beside-valid", files, specs, dev()))
    if (rc != 2 or "(A3)" not in out or "NotImplementedError" not in out or skill_archive("1.1.3") not in out
            or "Traceback" in out):
        failures.append("packaging dev-candidate-unsupported-beside-valid: expected exit 2 naming the unsupported "
                        "candidate (got exit {}: {})".format(rc, " ".join(out.split())[:300]))
    vector("dev-candidate-over-read-bound", 2, "A3", candidate_bytes(lambda data: zip_members(
        ["{:03d}".format(i) + "m" * 40000 for i in range(30)])), unreleased=dev())

    # The waiver reduces A3 presence of the recorded skill archive only; the skill alias line is checked
    # against the recorded archive as without the waiver (the vectors above), and S1 and P1 still run.
    def bumped_then(other):
        def apply(files, table, specs):
            skill_bumped(files, table, specs)
            other(files, table, specs)
        return apply
    vector("dev-skill-bumped-evidence-malformed", 1, "P1",
           bumped_then(edit(EVIDENCE_PATH, hexes[a_zip], hexes[a_zip].upper())), unreleased=dev())
    vector("dev-skill-bumped-sums-no-final-newline", 1, "S1", bumped_then(
        lambda files, table, specs: files.update({SUMS_PATH: files[SUMS_PATH].rstrip(b"\n")})), unreleased=dev())

    # Between releases P1 still wants each recorded file paired exactly once, and C1, B4 and R1 still run.
    vector("dev-previous-release-line-kept", 1, "P1", previous_line_kept, unreleased=dev())
    vector("dev-C1-extra-path", 1, "C1", extra, unreleased=dev())
    vector("dev-B4-symlink-outside", 2, "B4", symlinked, unreleased=dev())

    def later_release_unarmed(files, table, specs):
        specs.append(("1.1.2", None))
    vector("dev-R1-later-release-unarmed", 1, "forward ratchet", later_release_unarmed, unreleased=dev("1.1.3"))

    # C3 and L3 (between releases): the record's roster must pass the builder's rule and no stale alias stays.
    def record_rename(old, new):
        def apply(files, table, specs):
            for p in (ARTIFACT_ROOT + plugin_archive(old, v),):
                files[ARTIFACT_ROOT + plugin_archive(new, v)] = files.pop(p)
                table[ARTIFACT_ROOT + plugin_archive(new, v)] = table.pop(p)
            for rel in (EVIDENCE_PATH, CATALOG_PATH, SUMS_PATH, REDIRECTS_PATH):
                files[rel] = files[rel].replace(plugin_archive(old, v).encode(), plugin_archive(new, v).encode())
                files[rel] = files[rel].replace(build_plugin_release.latest_name(old).encode(),
                                                build_plugin_release.latest_name(new).encode())
        return apply
    vector("dev-roster-invalid-name", 1, "C3", record_rename("aiqt-hooks", "Invalid"), unreleased=dev())

    def empty_roster(files, table, specs):
        for p in _FX_PLUGINS:
            table.pop(ARTIFACT_ROOT + plugin_archive(p, v))
            files[ARTIFACT_ROOT + plugin_archive(p, v)] = None
    vector("dev-roster-empty", 1, "C3", empty_roster, unreleased=dev())

    def stale_alias(files, table, specs):
        files[REDIRECTS_PATH] += "/downloads/{} /downloads/{} 302\n".format(
            build_plugin_release.latest_name("aiqt-old"), plugin_archive("aiqt-old", "1.1.0")).encode()
    vector("dev-stale-plugin-alias", 1, "L3", stale_alias, unreleased=dev())

    def catalog_url_not_string(files, table, specs):
        catalog = json.loads(files[CATALOG_PATH])
        catalog["plugins"][0]["source"]["url"] = ["x"]
        files[CATALOG_PATH] = json.dumps(catalog).encode()
    vector("L1-catalog-url-not-string", 2, "L1", catalog_url_not_string)
    vector("dev-catalog-url-not-string", 2, "L1", catalog_url_not_string, unreleased=dev())
    vector("dev-retained-missing", 2, "R2", lose_retained, target="1.1.2", earlier=v, unreleased=dev("1.1.3"))
    vector("dev-evidence-not-utf8", 2, None, lambda files, table, specs: files.update({EVIDENCE_PATH: b"\xff"}),
           unreleased=dev())
    # Release controls: the same digest-only changes on a release commit still fail.
    vector("rel-skill-regenerated", 1, "A4", grow(skill))
    vector("rel-sums-digest-changed", 1, "S1", edit(SUMS_PATH, hexes[a_zip], "1" * 64))
    vector("rel-evidence-digest-changed", 1, "P1", edit(EVIDENCE_PATH, hexes[a_zip], "2" * 64))

    # The threshold must not drift between the three tools that use it.
    import gen_skill
    if not (PACKAGING_FIRST_VERSION == gen_skill.PACK_ALIGN_FIRST_VERSION
            == build_plugin_release.PACKAGING_FIRST_VERSION):
        failures.append("PACKAGING_FIRST_VERSION must equal gen_skill.PACK_ALIGN_FIRST_VERSION and "
                        "build_plugin_release.PACKAGING_FIRST_VERSION")


def _not_run(failures, case, cause):
    """Record a self-test case that could not run as a NAMED failure (a counted cannot-evaluate that
    fails the run), never a printed note beside a PASS: coverage that did not run is not coverage."""
    failures.append("NOT RUN: {}: {}; coverage that did not run FAILS the self-test, never a silent "
                    "PASS".format(case, cause))


_TEMP_ROOT_CASES = ("the dormant and armed temp-root cases (dormant clean, D1, A1..A5, R1, empty table, "
                    "invalid-UTF-8 evidence)")


def _recorded(output, entry):
    """True when entry heads a bullet on the SELF-TEST FAIL list in output: a recorded failure prints as
    "  - <entry>" after that header, so a NOT RUN line that was only printed (never recorded) does not
    count."""
    _head, header, listed = output.partition("SELF-TEST FAIL:\n")
    return bool(header) and "\n  - " + entry in "\n" + listed


def _not_run_vector(failures):
    """Red-on-revert vector for the temp-root skip that printed SELF-TEST PASS (PARTIAL) and exited 0:
    a nested self-test run with an unavailable temp directory (mkdtemp raises OSError) must exit nonzero
    AND carry the temp-root cases' NOT RUN bullet on its failure list (a bare printed line does not count)."""
    def _unavailable(*_args, **_kwargs):
        raise OSError("injected: no writable temp directory")

    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        rc = self_test_main(_mkdtemp=_unavailable, _vectors=False)
    want = "NOT RUN: {}: no writable temp directory".format(_TEMP_ROOT_CASES)
    if rc == 0 or not _recorded(out.getvalue(), want):
        failures.append("(NOT RUN vector) an unavailable temp directory must exit nonzero AND record {!r} on "
                        "the failure list, never a PASS (PARTIAL) exit 0 or a bare printed line (got exit {})"
                        .format(want, rc))


def self_test_main(_mkdtemp=None, _vectors=True):
    failures = []

    # --- always-run inertness companion (pure, no filesystem) --------------------------------------
    # A [release.artifacts] sub-table is provably inert to the two changelog readers exercised here
    # (gen_changelog and the monotonicity gate); check_versions reads only the version and is inert by
    # construction, so it is not re-exercised.
    from gen_changelog import render_md
    from check_version_monotonicity import _releases_from_data
    plain = {"title": "C", "note": "n", "release": [
        {"title": "r", "version": "1.0.0", "date": "2026-01-01", "items": ["x"]}]}
    with_artifacts = {"title": "C", "note": "n", "release": [
        {"title": "r", "version": "1.0.0", "date": "2026-01-01", "items": ["x"],
         "artifacts": {"site/downloads/aiqt-skill.zip": "sha256:" + "0" * 64}}]}
    if render_md(plain) != render_md(with_artifacts):
        failures.append("inertness: gen_changelog.render_md differs with a [release.artifacts] table")
    if _releases_from_data(plain, "head") != _releases_from_data(with_artifacts, "head"):
        failures.append("inertness: the monotonicity gate extracts a different result with artifacts")

    # --- always-run disclosure check (pure, reads this module's own docstring only) ----------------
    # The release-commits-only rule must be disclosed, and the retired claim that a regenerated recorded
    # artifact fails this gate until the next cut must be gone.
    doc = __doc__ or ""
    for phrase in ("RELEASE COMMITS ONLY", "release commits", "BETWEEN RELEASES", "X1", "X2", "X3", "X4", "X5",
                   "ruling Q1 (b)", "ruling Q3 (b)", "verify a release against its release tag",
                   "M2 stays open in every state", "when it lands, closes B1/B2",
                   "as X1 to X5 and the between-releases P1 residual", "reopen for that equality only",
                   "may answer 302 to the absent recorded", "parse as a ZIP archive",
                   "a truncated ZIP, a ZIP with no members, one whose\n     corruption the central-directory parse",
                   "standard library refuses as unsupported is exit 2", "whose member data is damaged does qualify",
                   "its member contents\n     are not read", "tools/check_portability.py",
                   "rehashes by R2 the plugin archives the record retains",
                   "catches a digest-only edit to a retained plugin archive's entry",
                   "is exit 2 naming it, even when a qualifying candidate is also",
                   "establish that the record is historically authentic", "it does check by R2 the",
                   "banner is printed only when these", "(C3", "(L3)"):
        if phrase not in doc:
            failures.append("disclosure: the module docstring must state {!r}".format(phrase))
    # Two retired phrases below are split into adjacent literals (the same strings at run time) so that
    # check_version_monotonicity's whole-file scan of this file does not read them as stated text.
    for stale in ("on release commits and between releases alike", "closes B1/B2 before" " the gate arms",
                  "listed as X1 to X4 under RESIDUALS", "C1 closes B3 in both states", "M1 and M3 are open,",
                  "the skill alias line of L2 is skipped", "is hashed\n     without objection",
                  "either the recorded archive or", "may name that newer archive",
                  "is not seen until\nthe next release commit (X5)", "ZIP structure is not checked",
                  "any non-empty regular file with that name qualifies",
                  "this record is not checked then either", "it then prints\nBETWEEN RELEASES",
                  "a truncated or corrupt ZIP", "recorded digests is not caught.",
                  "refuses as unsupported is exit 2 naming it. A ZIP",
                  "only the latest artifacts-carrying release is hashed" ", and"):
        if stale in doc:
            failures.append("disclosure: the module docstring still states {!r}".format(stale))
    roster_doc = " ".join((record_plugins.__doc__ or "").split())
    if "is compared with the record only on the next release commit" in roster_doc:
        failures.append("disclosure: record_plugins still says a roster change is compared at the next cut")
    if "is not compared with this record; the next release commit compares only its own new record" not in roster_doc:
        failures.append("disclosure: record_plugins must state that the next cut compares only its own record")
    if "Interplay accepted by design: after arming, a change to the bytes of a RECORDED artifact" in doc:
        failures.append("disclosure: the module docstring still says a regenerated recorded artifact fails the "
                        "gate between releases")

    # --- temp-root cases (a NOT RUN failure where no writable tempdir exists) ------------------------
    import shutil
    import tempfile

    content = {"aiqt-skill.zip": b"skill artifact bytes", "aiqt-instructions.md": b"instruction bytes"}
    hx = {name: hashlib.sha256(data).hexdigest() for name, data in content.items()}
    zip_key, md_key = "site/downloads/aiqt-skill.zip", "site/downloads/aiqt-instructions.md"
    good = {zip_key: "sha256:" + hx["aiqt-skill.zip"], md_key: "sha256:" + hx["aiqt-instructions.md"]}
    evidence_armed = "<html><body><code>{}</code><code>{}</code></body></html>\n".format(
        hx["aiqt-skill.zip"], hx["aiqt-instructions.md"])

    try:
        base_tmp = Path((_mkdtemp or tempfile.mkdtemp)(prefix="aiqt-checksums-selftest-"))
    except OSError as exc:
        base_tmp = None
        _not_run(failures, _TEMP_ROOT_CASES, "no writable temp directory ({})".format(exc))

    if base_tmp is not None:
        try:
            # 1. dormant clean: no artifacts, evidence has no digest token -> exit 0.
            r = _build(base_tmp / "dormant-clean", [("1.0.0", None)], _EVIDENCE_CLEAN, content)
            if _run_quiet(r) != 0:
                failures.append("dormant clean expected exit 0")

            # 2. dormant with a digest asserted in evidence.html -> exit 1 (D1).
            r = _build(base_tmp / "dormant-claim", [("1.0.0", None)],
                       "<code>sha256:{}</code>".format("a" * 64), content)
            if _run_quiet(r) != 1:
                failures.append("dormant with an evidence digest expected exit 1 (D1)")

            # 3. armed matching digests, both present on the evidence page -> exit 0.
            r = _build(base_tmp / "armed-match", [("1.0.0", good)], evidence_armed, content)
            if _run_quiet(r) != 0:
                failures.append("armed matching digests expected exit 0")

            # 4. armed mismatch: recorded digest does not match the file bytes -> exit 1 (A4).
            bad = dict(good)
            bad[zip_key] = "sha256:" + ("b" * 64)
            r = _build(base_tmp / "armed-mismatch", [("1.0.0", bad)],
                       evidence_armed + "<code>{}</code>".format("b" * 64), content)
            if _run_quiet(r) != 1:
                failures.append("armed digest mismatch expected exit 1 (A4)")

            # 5. malformed digest (not 64 hex) -> exit 2 (A2).
            r = _build(base_tmp / "armed-malformed", [("1.0.0", {zip_key: "sha256:xyz"})],
                       evidence_armed, content)
            if _run_quiet(r) != 2:
                failures.append("malformed digest expected fail-closed exit 2 (A2)")

            # 6. missing artifact file -> exit 2 (A3).
            r = _build(base_tmp / "armed-missing", [("1.0.0", good)], evidence_armed,
                       {"aiqt-instructions.md": content["aiqt-instructions.md"]})
            if _run_quiet(r) != 2:
                failures.append("missing artifact file expected fail-closed exit 2 (A3)")

            # 7. a path outside site/downloads/ -> exit 2 (A1).
            r = _build(base_tmp / "armed-badpath", [("1.0.0", {"site/other/x": "sha256:" + "c" * 64})],
                       evidence_armed, content)
            if _run_quiet(r) != 2:
                failures.append("artifact path outside site/downloads/ expected fail-closed exit 2 (A1)")

            # 8. a later release drops artifacts after an armed one -> exit 1 (R1).
            r = _build(base_tmp / "armed-disarm", [("1.0.0", good), ("1.1.0", None)],
                       evidence_armed, content)
            if _run_quiet(r) != 1:
                failures.append("forward ratchet (a later release without artifacts) expected exit 1 (R1)")

            # 9. armed with the digest absent from evidence.html -> exit 1 (A5).
            r = _build(base_tmp / "armed-stale", [("1.0.0", good)], _EVIDENCE_CLEAN, content)
            if _run_quiet(r) != 1:
                failures.append("armed with a digest absent from evidence.html expected exit 1 (A5)")

            # 10. an empty artifacts table -> exit 2 (malformed, decided per the plan).
            r = _build(base_tmp / "armed-empty", [("1.0.0", {})], evidence_armed, content)
            if _run_quiet(r) != 2:
                failures.append("an empty artifacts table expected fail-closed exit 2")

            # 11. an unreadable (invalid-UTF-8) evidence.html -> exit 2, fail-closed, never an uncaught
            #     traceback (the check-fails-closed-on-unreadable contract).
            r = _build(base_tmp / "evidence-badutf8", [("1.0.0", None)], _EVIDENCE_CLEAN, content)
            (r / EVIDENCE_PATH).write_bytes(b"<html>\xff\xfe pending</html>")
            if _run_quiet(r) != 2:
                failures.append("invalid-UTF-8 evidence.html expected fail-closed exit 2 (not a traceback)")

            # 12. a correct digest followed by a newline (the TOML escape \n) -> exit 2 (A2). The file
            #     and evidence page match, so a `$`-anchored .match() would pass this armed (exit 0).
            newline = dict(good)
            newline[zip_key] = good[zip_key] + "\\n"
            r = _build(base_tmp / "armed-trailing-newline", [("1.0.0", newline)], evidence_armed, content)
            if _run_quiet(r) != 2:
                failures.append("a digest with a trailing newline expected fail-closed exit 2 (A2)")

            # 13. dormant with a malformed [unreleased] -> exit 0: the bound runs only when armed.
            r = _build(base_tmp / "dormant-dev-malformed", [("1.0.0", None)], _EVIDENCE_CLEAN, content)
            with open(r / "changelog.toml", "a", encoding="utf-8") as fh:
                fh.write('\n[unreleased]\nversion = "1.0.0-dev"\n')
            if _run_quiet(r) != 0:
                failures.append("dormant with a malformed [unreleased] expected exit 0 (the bound runs only when "
                                "armed)")

            # 13b. a clean armed tree below PACKAGING_FIRST_VERSION between releases -> exit 0, and the banner
            #      names only the checks that ran there (no catalogue, sums, aliases or evidence format).
            r = _build(base_tmp / "between-below-threshold", [("1.0.0", good)], evidence_armed, content)
            with open(r / "changelog.toml", "a", encoding="utf-8") as fh:
                fh.write('\n[unreleased]\nversion = "1.0.1"\ntitle = "next"\nitems = ["x"]\n')
            rc, out = _run_capture(r)
            if (rc != 0 or "BETWEEN RELEASES (release 1.0.0 armed: record, presence and containment checked;"
                    not in out or "catalogue" in out):
                failures.append("between releases below the threshold expected exit 0 and a banner naming only "
                                "record, presence and containment (got exit {}: {})".format(
                                    rc, " ".join(out.split())[:300]))

            # 14. the packaging checks at and above PACKAGING_FIRST_VERSION.
            _packaging_vectors(base_tmp, failures)
        finally:
            shutil.rmtree(base_tmp, ignore_errors=True)

    if _vectors:
        _not_run_vector(failures)

    if failures:
        print("SELF-TEST FAIL:")
        for f in failures:
            print("  - " + f)
        return 1
    print("SELF-TEST PASS: the inertness companion, the dormant clean path and D1 honesty catch, and "
          "each armed fail case (A1 path, A2 malformed, A3 missing, A4 mismatch, A5 stale evidence, R1 "
          "forward ratchet), the invalid-UTF-8 evidence fail-closed, and the packaging checks (C1 completeness "
          "with the aiqt-skill-<V>.zip skill name and the marketplace's plugin list, C2 version shape, R2 retention "
          "from each release's record, L1 catalog link, S1 SHA256SUMS, L2 latest aliases including the skill's, "
          "P1 evidence "
          "pairing, P2 evidence release heading and Version field, B4 containment, the split freeze after an armed "
          "release refused by R1, A3 and A4, the threshold constant), the release-commits-only split "
          "(BETWEEN RELEASES "
          "with no digest compared, the [unreleased] bound, the format keep-guards and the release controls) "
          "and the docstring disclosure all hold; an unavailable temp "
          "directory is a NOT RUN failure (nonzero exit), never a PASS (PARTIAL)")
    return 0


def _parse_args(argv):
    self_test = False
    for arg in argv:
        if arg == "--self-test":
            self_test = True
        else:
            print("usage: check_artifact_checksums.py [--self-test]; fail-closed", file=sys.stderr)
            return None
    return (self_test,)


def main():
    parsed = _parse_args(sys.argv[1:])
    if parsed is None:
        return 2
    (self_test,) = parsed
    if self_test:
        return self_test_main()
    return run(repo_root())


if __name__ == "__main__":
    sys.exit(main())
