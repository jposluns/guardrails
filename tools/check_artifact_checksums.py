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

ARMED (any release carries `artifacts`), fail-closed once set. Only the LATEST artifacts-carrying release
is hashed against the working tree; older releases' recorded digests are neither re-hashed here nor frozen
by this gate (see RESIDUALS below):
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
therefore fails C1 until the next release records it, the same accepted interplay as a changed recorded
artifact below. Below the threshold the checks above behave as before.
  C2 the target release's version is a plain X.Y.Z; anything else is exit 2 (the archive names and the
     threshold comparison need it). C2 runs for every armed target, below the threshold too, because a
     malformed version cannot be placed against the threshold.
  C1 the recorded set is exactly required_artifacts(<V>): the standard's skill archive
     site/downloads/aiqt-<V>.zip, site/downloads/aiqt-instructions.md, and site/downloads/<plugin>-plugin-<V>.zip
     for each plugin of the repository marketplace (today aiqt and aiqt-hooks); a missing or extra path is
     exit 1, so the old aiqt-skill-<V>.zip spelling is refused. The hosted marketplace (site/marketplace.json)
     is not recorded: it is rendered from this record and checked by L1.
  R2 every EARLIER armed release at or above the threshold keeps the plugin archives it recorded (every
     recorded site/downloads/<plugin>-plugin-<its version>.zip, so a later change of the plugin set does not
     rewrite history): a missing one is exit 2 (a catalog that once named it would point at a dead link),
     changed bytes are exit 1. The standard keeps every versioned plugin zip a catalog has named published;
     the skill zip keeps the latest-only rule of RELEASING.md, so R2 does not cover older skill zips.
  L1 site/marketplace.json names, for each plugin archive the release records, exactly one archive source
     whose url is SITE_ORIGIN + /downloads/<archive> and whose sha256 equals the recorded digest; a mismatch
     or a missing or extra entry is exit 1; an absent or unparseable file is exit 2.
  S1 site/downloads/SHA256SUMS lists exactly the versioned files, in sha256sum format sorted by name: the
     target release's skill zip and plugin archives and every earlier armed release's retained plugin
     archives, each with its recorded digest. An alias (a plugin's or the skill's aiqt-latest.zip) or an
     unversioned file (aiqt-instructions.md) is never listed. A mismatch is exit 1; an absent file is exit 2.
  L2 site/_redirects carries, for each plugin, /downloads/<plugin>-plugin-latest.zip answering 302 (never 301)
     to /downloads/<plugin>-plugin-<V>.zip of the target release, exactly once; anything else is exit 1. The
     skill's /downloads/aiqt-latest.zip line belongs to the 1.1.1 freeze (gen_skill), not to this gate's
     writer: it is accepted, and when present it must be exactly one line answering 302 to
     /downloads/aiqt-<V>.zip of the target release (a 301, a second line or a stale target is exit 1).
  P1 each recorded file appears on the evidence page in one <li> as <code>/downloads/<name></code> followed
     by <code>sha256:<64 lowercase hex></code> equal to its recorded digest, matched after HTML comments are
     removed, with the digest bounded by its element (a longer hex run or an uppercase digest does not match);
     anything else is exit 1. Exactly one pairing per file: the page lists the target release's files only,
     so a previous release's line for the unversioned aiqt-instructions.md left beside the new one is a
     finding (RELEASING.md step 4 replaces the list rather than appending to it).
  B4 a recorded path whose real path (symlinks resolved) leaves site/downloads/ is exit 2, at every version.

Interplay accepted by design: after arming, a change to the bytes of a RECORDED artifact (a skill-source or
rule edit regenerating the deterministic zip) fails this gate until the release protocol runs again with new
digests. That fail-closed behaviour holds only for the artifacts a release actually records; the gate does
not verify the recorded set is complete (see RESIDUALS B3), so a post-freeze change to an artifact the
release omitted is not caught here.

RESIDUALS (this dormant gate, over trusted in-repo release records; closed when the gate arms, tracked as
the LA-2 PR-2 cross-history layer):
  B1 disarm: editing the armed release's OWN [release.artifacts] table out (and resetting evidence.html)
     returns the gate to dormant / exit 0. R1 catches a later release dropping the table, not the armed
     release disarming itself.
  B2 older-release rewrite: only the latest artifacts-carrying release is hashed, and the monotonicity
     gate's identity key is version-only, so rewriting an OLDER release's recorded digests is not caught.
  M1 evidence-comment: the D1/A5 evidence scan matches raw page text, so a digest inside an HTML comment
     can satisfy A5 while the visible page still reads pending.
  M2 bare-hex: D1 keys on the `sha256:` prefix, so a bare 64-hex digest with no prefix is not matched.
  B3 set-completeness: only the artifacts a release RECORDS are hashed, and one recorded path under
     site/downloads/ satisfies the gate; the gate does not know the full published set, so a release that
     records an incomplete set (or only an unrelated file) leaves an omitted, changed artifact unattested.
     Recording the complete set is the release protocol's responsibility, not this gate's.
  B4 symlink: A1's path check is lexical (a prefix and path-parts test) while hashing follows symlinks, so
     a recorded path that is a symlink under site/downloads/ pointing outside the published tree is hashed
     without objection. The portability gate rejects committed symlinks; this gate does not.
  M3 evidence-token: the D1/A5 digest match is a lowercase substring test, neither case-insensitive nor
     token-bounded, so an uppercase digest evades D1 and a digest that is a substring of a longer hex run
     satisfies A5; A5 also tests presence, not adjacency to the correct artifact filename.
The PR-2 arming layer (a cross-history check: a release armed at BASE must be armed at HEAD, and a shipped
release's artifacts table byte-identical base-to-head) closes B1/B2 before the gate arms.
For an armed target release at or above PACKAGING_FIRST_VERSION: C1 closes B3; P1 closes M1 and M3,
including adjacency to the correct filename; R2 closes B2 for the retained plugin archives only (older
recorded digests of the skill zip and the instruction file are still not re-hashed); B4 is closed at every
version by the real-path check. B1 and M2 stay open (M2: D1 still keys on the sha256: prefix). Below the
threshold B3, M1 and M3 stay as described above.

  check_artifact_checksums.py            check the invariants against the working tree
  check_artifact_checksums.py --self-test  deterministic self-test (no wall clock; a random temp-root path suffix does not affect the verdict)

Exit convention (matches the repo's gates):
  0  clean, or a printed NOT APPLICABLE
  1  a real finding (a digest mismatch, a stale/absent evidence claim, or a forward-ratchet break)
  2  malformed input, a missing/unreadable artifact or evidence file, or a read error (fail-closed)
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
import io
import json
import os
import re
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import repo_root, load_toml  # noqa: E402
import build_plugin_release  # noqa: E402  (the archive names and the plugin list: one source)

ARTIFACT_ROOT = "site/downloads/"
EVIDENCE_PATH = "site/evidence.html"
# A well-formed recorded digest: the sha256 algorithm tag and 64 lowercase hex (A2). Apply it with
# fullmatch only: `$` also matches before a final newline, so .match() would admit "sha256:<hex>\n".
DIGEST_RE = re.compile(r"^sha256:([0-9a-f]{64})$")
# A published full digest token on the evidence page (D1 dormant honesty; A5 raw-text match uses the hex).
EVIDENCE_DIGEST_RE = re.compile(r"sha256:[0-9a-f]{64}")

# Packaging (C1, C2, R2, L1, S1, L2, P1). Equal to gen_skill.PACK_ALIGN_FIRST_VERSION and to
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


def version_tuple(text):
    if not isinstance(text, str) or PLAIN_VERSION_RE.fullmatch(text) is None:
        return None
    return tuple(int(p) for p in text.split("."))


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


def load_changelog(root):
    try:
        data = load_toml(root / "changelog.toml")
    except (OSError, ValueError) as exc:
        raise GateError("cannot read changelog.toml: {}".format(exc))
    return extract_releases(data)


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
        raise GateError("armed release version {!r} is not a plain X.Y.Z (C2)".format(version))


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


def check_catalog_link(root, version, digests, plugins):
    """L1. The hosted marketplace names each recorded plugin archive with its recorded digest."""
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


def check_sums(root, version, digests, retained, plugins):
    """S1. SHA256SUMS lists exactly the versioned files with their recorded digests."""
    try:
        text = (root / SUMS_PATH).read_bytes().decode("ascii")
    except (OSError, UnicodeDecodeError) as exc:
        raise GateError("cannot read {} (S1): {}".format(SUMS_PATH, exc))
    want = expected_sums(version, digests, retained, plugins)
    if text != want:
        return ["{} does not list exactly the versioned files with their recorded digests (S1); want:\n{}"
                .format(SUMS_PATH, want.rstrip("\n"))]
    return []


def check_latest_alias(root, version, plugins):
    """L2. Each plugin's latest alias answers 302 to the target release's archive, exactly once. The skill's
    alias (the freeze writes it) is accepted; when present it must answer 302 to the target's skill archive,
    exactly once."""
    try:
        lines = (root / REDIRECTS_PATH).read_text(encoding="utf-8").split("\n")
    except (OSError, ValueError) as exc:
        raise GateError("cannot read {} (L2): {}".format(REDIRECTS_PATH, exc))
    out = []
    wanted = [("/downloads/" + build_plugin_release.latest_name(p), "/downloads/" + plugin_archive(p, version),
               True) for p in plugins]
    wanted.append(("/downloads/" + build_plugin_release.SKILL_LATEST_NAME, "/downloads/" + skill_archive(version),
                   False))
    for alias, target, required in wanted:
        rows = [line.split() for line in lines if line.split()[:1] == [alias]]
        want = [alias, target, "302"]
        if rows != [want] and (required or rows):
            out.append("{} must carry exactly one {!r} (302, never 301), got {!r} (L2)".format(
                REDIRECTS_PATH, " ".join(want), [" ".join(r) for r in rows]))
    return out


def check_evidence_pairing(evidence, digests):
    """P1. Each recorded file is paired with its own digest in one <li>, outside comments, lowercase,
    bounded by its element."""
    visible = _COMMENT_RE.sub("", evidence)
    pairs = {}
    for item in _LI_RE.findall(visible):
        for name, value in _PAIR_RE.findall(item):
            pairs.setdefault(name, []).append(value)
    out = []
    for path, hx in sorted(digests.items()):
        name = path[len(ARTIFACT_ROOT):]
        values = pairs.get(name, [])
        if values != [hx] or HEX64_RE.fullmatch(values[0]) is None:
            out.append("{}: {} is not paired once with <code>sha256:{}</code> in one <li>, got {!r}{} (P1)".format(
                EVIDENCE_PATH, "/downloads/" + name, hx, values,
                "; the page lists the target release's files only, so remove the previous release's line "
                "(RELEASING.md step 4)" if len(values) > 1 else ""))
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


def run(root):
    """Run the gate against `root`. Returns the exit code 0/1/2."""
    try:
        releases = load_changelog(root)
        evidence = load_evidence(root)
        if latest_armed(releases) is None:
            findings = dormant(evidence)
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
    print("PASS: artifact checksums hold (dormant, or every recorded digest matches its file and the "
          "evidence page)")
    return 0


# --- self-test --------------------------------------------------------------------------------------
# Deterministic temp-root fixtures in the house style (no wall clock; the temp-root path suffix is random but the verdict is not): the dormant path, the
# D1 honesty catch, and each armed fail case (A1..A5, R1) run against a throwaway tree where a writable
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


def _pkg_layout(target, earlier=None):
    """A packaging release fixture: ({root-relative path: bytes}, changelog specs). The earlier release, when
    given, keeps only its plugin archives on disk (the skill zip is latest-only)."""
    PLUGINS = _FX_PLUGINS
    files, specs, retained = {}, [], {}
    files[".claude-plugin/marketplace.json"] = _fx_repo_marketplace(PLUGINS)
    for v in ([earlier] if earlier else []) + [target]:
        content = {skill_archive(v): b"skill zip " + v.encode(),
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
    files[EVIDENCE_PATH] = ("<ul>\n" + "".join(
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
        for p in PLUGINS)).encode()
    return files, specs


def _pkg_write(base, files, specs):
    base.mkdir(parents=True, exist_ok=True)
    (base / "changelog.toml").write_text(_changelog_text(specs), encoding="utf-8")
    for rel, data in files.items():
        if data is None:
            continue
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, tuple):
            os.symlink(data[1], p)
        else:
            p.write_bytes(data)
    return base


def _packaging_vectors(base_tmp, failures):
    """The packaging checks (C1, C2, R2, L1, S1, L2, P1, B4): each vector names the exit and the check tag
    its finding must carry, so a check with its part removed fails here even when another check also fires."""
    v = PACKAGING_FIRST_VERSION
    skill, instr = ARTIFACT_ROOT + skill_archive(v), ARTIFACT_ROOT + "aiqt-instructions.md"
    a_zip, h_zip = ARTIFACT_ROOT + plugin_archive("aiqt", v), ARTIFACT_ROOT + plugin_archive("aiqt-hooks", v)

    def vector(label, want_rc, tag, mutate=None, target=v, earlier=None):
        files, specs = _pkg_layout(target, earlier)
        if mutate is not None:
            mutate(files, specs[-1][1], specs)
        root = _pkg_write(base_tmp / ("pkg-" + label), files, specs)
        rc, out = _run_capture(root)
        if rc != want_rc or (tag and "({})".format(tag) not in out):
            failures.append("packaging {}: expected exit {}{} (got exit {}: {})".format(
                label, want_rc, " with a {} finding".format(tag) if tag else "", rc,
                " ".join(out.split())[:300]))

    def drop(path):
        return lambda files, table, specs: table.pop(path)

    def edit(path, old, new):
        def apply(files, table, specs):
            files[path] = files[path].replace(old.encode(), new.encode())
        return apply

    hexes = {p: v2[len("sha256:"):] for p, v2 in _pkg_layout(v)[1][-1][1].items()}
    vector("baseline", 0, None)
    vector("baseline-retained", 0, None, target="1.1.2", earlier=v)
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
    # The old aiqt-skill-<V>.zip spelling is not the standard's aiqt-<V>.zip.
    vector("C1-old-skill-spelling", 1, "C1", renamed_skill("aiqt-skill-{}.zip".format(v)))

    # One source for the plugin list: a third plugin in the repository marketplace needs its own archive.
    def third_plugin(files, table, specs):
        files[".claude-plugin/marketplace.json"] = _fx_repo_marketplace(_FX_PLUGINS + ("aiqt-extra",))
    vector("C1-plugin-list-from-marketplace", 1, "C1", third_plugin)
    vector("C1-plugin-list-unreadable", 2, "C1",
           lambda files, table, specs: files.update({".claude-plugin/marketplace.json": b"{"}))
    vector("C2-version-not-plain", 2, "C2", target="1.1.1-rc1")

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

    # The skill latest alias (the freeze writes it): accepted when it answers 302 to the target's aiqt-<V>.zip.
    def skill_alias(target_name, code, copies=1):
        def apply(files, table, specs):
            files[REDIRECTS_PATH] += "/downloads/{} /downloads/{} {}\n".format(
                build_plugin_release.SKILL_LATEST_NAME, target_name, code).encode() * copies
        return apply
    vector("L2-skill-alias-accepted", 0, None, skill_alias(skill_archive(v), "302"))
    vector("L2-skill-alias-301", 1, "L2", skill_alias(skill_archive(v), "301"))
    vector("L2-skill-alias-stale", 1, "L2", skill_alias(skill_archive("1.1.0"), "302"))
    vector("L2-skill-alias-twice", 1, "L2", skill_alias(skill_archive(v), "302", copies=2))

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

    def symlinked(files, table, specs):
        files["outside.zip"] = files[h_zip]
        files[h_zip] = ("symlink", "../../outside.zip")
    vector("B4-symlink-outside", 2, "B4", symlinked)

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

            # 13. the packaging checks at and above PACKAGING_FIRST_VERSION.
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
          "with the aiqt-<V>.zip skill name and the marketplace's plugin list, C2 version shape, R2 retention "
          "from each release's record, L1 catalog link, S1 SHA256SUMS, L2 latest aliases including the skill's, "
          "P1 evidence "
          "pairing, B4 containment, the threshold constant) all hold; an unavailable temp "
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
