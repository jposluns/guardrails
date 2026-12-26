#!/usr/bin/env python3
"""Release build/order/attestation gate (VER-CORE Section 2). Offline except git and the maintainer-side
store read, stdlib only, fail-closed.

Stages (2.6): the default no-flag invocation is the routine AUDIT the runners wire (DORMANT while
releases.toml is zero-row, every tag/row/genesis/ordering/chronology layer reporting NOT APPLICABLE and
each layer arming when its input first exists; a present-but-invalid input always FAILS); --pre-tag is
the candidate gate (reproduce, QA retrieval/success/family-set, genesis, prior rows; never chronology);
--post-tag is the armed pre-merge gate on the proposed attestation commit (tag resolution, newest row,
chronology, ordering). The private-store QA retrieval runs only in the maintainer-side stages and audit
mode SAYS so (2.2 residual), never silently skipping. Dormancy keys off the release-order record and the
rows, never `git tag` probing (the layer_b guard-input-soundness lesson).

Release-order row schema (at source; the qa-digest / store-path / timestamp field names are a spec
[VERIFY], defined here and flagged): each [[release]] row carries version, tag, tag_object_sha,
commit_sha (the four anchor fields), and, once attested, qa-sha256 (the attestation digest, 64 hex),
qa-store-path (a LOGICAL store path, never a host-absolute path), and attestation-timestamps (a list of
UTC epoch seconds, integers). The chronology layer compares these recorded timestamps against the tag's
tagger date, both inside the anchored chain, so it needs no private-store read.

QA attestation object schema (2.2; also a [VERIFY], defined here and flagged), exactly what
validate_qa_obj and success_findings enforce: a TOML table whose top-level keys are exactly candidate-sha
(equal to the expected candidate commit) and family, a non-empty array of [[family]] tables; any other
top-level key is a finding (validate_qa_obj). Each [[family]] table carries exactly the FAMILY_KEYS, no
more and no fewer: name, a non-empty string, different on each leg, that is a label only and decides no
family (a leg whose name is unknown still counts by its observed-model); observed-model, the model
observed to run that leg, copied from the leg's run, never the model requested; finished-signal, which
must be the boolean true (a truthy non-boolean such as "yes" or 1 is a finding); verdict, PASS or clean;
unresolved-blockers, the integer 0 (a boolean is a finding); and timestamps-utc, a non-empty list of
integer UTC epoch seconds, none of them a boolean (success_findings).

The family set is counted by vendor, never by name: each leg's vendor is derived from its observed-model
through the closed OBSERVED_MODEL_VENDORS map, and an unknown, missing or malformed observed-model is
refused, never guessed. The set needs at least two distinct vendors, one leg each (two legs of one vendor
are one family, never two). A third or further distinct vendor is accepted, never required, and each
leg, however many, must pass on its own.

DISCLOSED LIMIT (recorded fields only): the gate checks only these recorded fields and cannot see a run
itself. A failed review left out of the object, an observed-model written after the fact, or one that is not
the model that really ran, is the maintainer's misstatement, not something this gate detects. Every prefix of
the map is matched by the beginning of the model id only: a well-formed model id of another maker that begins
with a prefix of the map, bare or behind that prefix's own route, is counted for that prefix's vendor.

DISCLOSED RESIDUAL (maintainer ruling of 2026-12-07): the historical v1.0.5 tag carries no attestation row
and no QA record, and the release-tag coverage layer exempts it, but only while its ref resolves to the
pinned tag object id and that object peels to the pinned commit (UNRECORDED_TAG_EXEMPTION); if either
differs it is refused as before. Every stage that applies the exemption prints a "tag-coverage EXEMPT"
line. While v1.0.5 is itself the in-flight release (the highest annotated tag, above every row) it is not
exempted, so the audit and post-tag print no line for it; --pre-tag judges coverage as it will stand once
the candidate's tag exists, so it checks the pin (and prints the line) before tagging. Every other
unrecorded annotated tag below the highest is still a finding.

Exit: 0 clean or printed NOT APPLICABLE; 1 a content finding (drift, a failed verdict, a family-set
mismatch, chronology violation, a lightweight tag, a genesis violation, an ordering gap); 2 an
unreachable store, an unresolvable tag or SHA, unreadable records, or a git failure.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_release_build.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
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
import shutil
import stat
import subprocess
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # not a version problem: every Python 3.14 ships tomllib
    import os
    try:
        sys.stderr.write(
            "error: check_release_build.py cannot import tomllib, part of the Python standard library; "
            "this installation is incomplete. Nothing was run (cannot evaluate).\n")
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import repo_root, load_toml  # noqa: E402
from check_versions import _parse, DEV_SUFFIX  # noqa: E402
import gen_manifest                           # noqa: E402  the single shared release-row schema (QA #6)
import _release_schema                        # noqa: E402  the ONE shared strict validator set
from _release_schema import SchemaError       # noqa: E402  (round-2 findings 4)

RELEASES_REL = ".aiqt/core/releases.toml"
MANIFEST_REL = ".aiqt/manifest.toml"
# The LIVE generator the fixture helpers launch against a --root fixture, addressed absolutely from
# this file's own directory: the launch must not depend on the caller's working directory (a self-test
# run from outside the repository root reached a path that did not exist and failed as fixture setup).
GEN_MANIFEST_PATH = str(Path(__file__).resolve().parent / "gen_manifest.py")
# The QA attestation's family set is counted by VENDOR (maintainer ruling of 2026-12-07: two or more
# distinct families, each decided by the observed model vendor, a third accepted and never required). Two
# legs of one vendor are one family, never two. A leg's vendor comes from its observed-model, the model
# observed to run the leg (never the model requested), through this ONE closed map of (vendor, route prefix, bare model prefix)
# rows; a leg's name is a label only and decides nothing. An observed-model maps to a row's vendor when it
# is that row's bare model prefix followed by a non-empty model id that starts with a lowercase ASCII letter
# or a digit and holds only lowercase ASCII letters, digits, ".", "_" and "-" (claude-opus-5-5), or that
# row's route prefix followed by exactly such a bare model id of the SAME vendor
# (anthropic/claude-opus-5.5). A route prefix alone never decides the vendor: a route prefix
# followed by anything else, another vendor's model id included (openai/claude-x), is a route/model
# mismatch and is refused. Anything else, an unknown prefix or a different letter case included, is
# unmapped and fails closed. Adding a vendor or prefix is a row here plus a self-test row. One route may
# carry several rows (several bare prefixes of one vendor). observed_vendor tries the rows in map order and
# the FIRST row that matches decides, so a new row for an existing route admits its own ids and leaves every
# other row's ids mapping as before only while no prefix of one vendor, bare or route, starts with any
# prefix, bare or route, of another vendor; under that condition the row order changes no result, and a
# self-test row refuses a map that breaks it. A route that names one vendor in front of a model id of
# another (deepseek/qwen4-35b-a3b-bf16) maps to none: it is refused, never counted for either vendor.
# RESIDUAL, true of every prefix here: a prefix is matched by the beginning of the model id only, so a
# well-formed model id of another maker that begins with it, bare or behind that row's own route, is counted
# for the row's vendor (gpt-j-6b and gpt-neo-2.7b, which are not OpenAI's models, count as openai).
OBSERVED_MODEL_VENDORS = (
    ("anthropic", "anthropic/", "claude-"),
    ("openai", "openai/", "gpt-"),
    ("google", "google/", "gemini-"),
    # This label stands for the maker: another model family of the same maker gets the same label.
    ("qwen", "qwen/", "qwen4-"),
)
_MODEL_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]*")
MIN_FAMILY_VENDORS = 2
# The keys this gate validates for a release-order row: the four anchor fields plus the three attestation
# fields a row gains once QA'd. A self-test binds this to gen_manifest.RELEASE_ROW_ALLOWED so the full
# per-field validator here, read_genesis, and check_release_delta cannot diverge on the schema (QA #6).
BUILD_ROW_ANCHOR = ("version", "tag", "tag_object_sha", "commit_sha")
BUILD_ROW_KEYS = frozenset(BUILD_ROW_ANCHOR + ("qa-sha256", "qa-store-path", "attestation-timestamps"))

# Maintainer ruling of 2026-12-07: the historical v1.0.5 tag has no releases.toml row and none the strict
# schema accepts can be written for it (1.0.5 went through no QA attestation, RELEASING.md step 6), so the
# release-tag coverage finding exempts it as a PINNED identity: (tag name, the annotated tag object id its
# ref must resolve to, the commit that object must peel to). If either id differs the tag is refused as
# before; no other tag is exempt. release_tag_findings reads this at call time (the self-test swaps in its
# fixture's ids and a self-test row binds the shipped value to these exact constants).
V105_TAG = "v1.0.5"
V105_TAG_OBJECT_SHA = "beb339d709dba3bc8d7648de15614d72b4be29f9"
V105_COMMIT_SHA = "c5d77b086040228b11afa33e147ee209d5203919"
UNRECORDED_TAG_EXEMPTION = (V105_TAG, V105_TAG_OBJECT_SHA, V105_COMMIT_SHA)
# The disclosure each stage prints when the exemption lets the tag through (DISCLOSED RESIDUAL).
UNRECORDED_TAG_EXEMPTION_NOTE = (
    "tag-coverage EXEMPT {tag} (maintainer ruling of 2026-12-07: a historical release tag with no "
    "attestation row, accepted only as tag object {tag_object} peeling to commit {commit}; DISCLOSED "
    "RESIDUAL: no attestation row or QA record covers this tag)")


class GateError(Exception):
    """An input the gate cannot read, parse, or resolve. Exit 2 (fail-closed)."""


# --- git plumbing (every return code checked) -------------------------------------------------------

def _git(root, args, binary=False):
    """Run git, always capturing stdout/stderr as BYTES (round-5 finding 3: text-mode capture raised an
    uncaught UnicodeDecodeError on invalid-UTF-8 git output). The `binary` flag is retained for call-site
    readability but no longer changes the capture; callers decode explicitly via _git_out/_git_err. A launch
    failure is a GateError (cannot-evaluate)."""
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    except OSError as exc:
        raise GateError("git is not available: {}".format(exc))


def _git_out(proc, what):
    """Decode git stdout under an EXPLICIT UnicodeDecodeError -> GateError boundary (round-5 finding 3):
    output the gate must interpret (a tag name, an object id, a type) that is not valid UTF-8 is
    cannot-evaluate (exit 2), never an uncaught crash or a silently replaced value."""
    try:
        return proc.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GateError("{}: git output is not valid UTF-8 ({}); fail-closed".format(what, exc))


def _git_err(proc):
    """git stderr for a DIAGNOSTIC message only; replacement decoding is safe here (never interpreted)."""
    return proc.stderr.decode("utf-8", "replace").strip()


def _tag_kind(root, obj):
    """The git object type `obj` names directly: 'tag' for an annotated tag object, 'commit' for a
    lightweight tag ref or a commit. `obj` is whatever the caller wants inspected: a full ref
    ('refs/tags/v1.0.0') for the ambient tag enumeration, or an IMMUTABLE recorded object id when the
    caller has already anchored on one (round-8 #6, so a mutable ref is never re-resolved implicitly).
    GateError if `obj` does not resolve at all (an unfetched or deleted tag: indistinguishable, and
    neither may pass, per the layer_b lesson)."""
    proc = _git(root, ["cat-file", "-t", obj])
    if proc.returncode != 0:
        raise GateError("object {} does not resolve (unfetched or deleted; fetch tags)".format(obj))
    return _git_out(proc, "cat-file -t {}".format(obj)).strip()


def _rev_parse(root, ref):
    proc = _git(root, ["rev-parse", "--verify", "--quiet", ref])
    if proc.returncode != 0:
        raise GateError("cannot resolve {!r}".format(ref))
    return _git_out(proc, "rev-parse {}".format(ref)).strip()


def _object_exists(root, oid):
    """True if oid names an object that exists in the repository (round-3 finding 8). oid is already
    validated as full lowercase hex by the shared strict schema at load, so this only asks existence."""
    return _git(root, ["cat-file", "-e", oid]).returncode == 0


def _tagger_epoch(root, tag_obj):
    """The tagger-date epoch of the annotated tag object `tag_obj`. `tag_obj` is the IMMUTABLE recorded
    tag_object_sha (round-8 #6: chronology is derived from the recorded tag object, never a re-read of the
    mutable ref, so a moved ref cannot create a split view between the resolution and the chronology). None
    if `tag_obj` is not an annotated tag object (a lightweight tag has no tagger date). The tag object is
    read as BYTES and only the ASCII HEADER (up to the first blank line) is parsed, so a non-UTF-8 tag
    MESSAGE cannot raise an uncaught UnicodeDecodeError (round-3 finding 7): a decode failure of the header
    itself is a GateError (cannot-evaluate, exit 2), never a crash reported as exit 1."""
    if _tag_kind(root, tag_obj) != "tag":
        return None
    proc = _git(root, ["cat-file", "tag", tag_obj], binary=True)
    if proc.returncode != 0:
        raise GateError("cannot read tag object {}".format(tag_obj))
    # The header ends at the first blank line; the (possibly non-UTF-8) message follows and is not parsed.
    header = proc.stdout.split(b"\n\n", 1)[0]
    try:
        header_text = header.decode("ascii")
    except UnicodeDecodeError:
        raise GateError("tag object {} has a non-ASCII header; cannot parse the tagger date".format(tag_obj))
    for line in header_text.splitlines():
        if line.startswith("tagger "):
            parts = line.split()
            # "tagger Name <email> <epoch> <tz>": epoch is the second-to-last token.
            try:
                return int(parts[-2])
            except (ValueError, IndexError):
                raise GateError("tag object {} has a malformed tagger line".format(tag_obj))
    return None


def _show_toml(root, ref, path):
    proc = _git(root, ["show", "{}:{}".format(ref, path)], binary=True)
    if proc.returncode != 0:
        raise GateError("git show {}:{} failed".format(ref, path))
    try:
        return tomllib.loads(proc.stdout.decode("utf-8"))
    # ValueError and RecursionError too: tomllib raises a BARE ValueError (not TOMLDecodeError) on an
    # integer literal past CPython's 4300-digit int-string limit, and a RecursionError (a RuntimeError)
    # on a deeply nested array or inline table (F-TOML-BARE-VALUEERROR-CLASS).
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        raise GateError("{} at {} does not parse: {}".format(path, ref, exc))


# --- pure layers (always in --self-test) ------------------------------------------------------------

FAMILY_KEYS = frozenset({"name", "observed-model", "finished-signal", "verdict", "unresolved-blockers",
                         "timestamps-utc"})


def observed_vendor(model):
    """The vendor that the observed-model string `model` maps to through the closed OBSERVED_MODEL_VENDORS
    map, or None when it maps to none (unmapped, a route/model mismatch, fail-closed). A route prefix maps
    only when the model id after it carries that SAME vendor's bare prefix. A non-string is None, never an
    exception."""
    if not isinstance(model, str):
        return None
    # A string that starts with any route prefix is matched only by the rows of that route (its own
    # vendor's bare ids after it), never by a bare prefix. The rows are tried in map order and the first
    # match returns; no row shadows another only while no two vendors' prefixes overlap (a self-test row).
    routed = any(model.startswith(route) for _v, route, _b in OBSERVED_MODEL_VENDORS)
    for vendor, route, bare in OBSERVED_MODEL_VENDORS:
        if routed:
            if not model.startswith(route):
                continue
            body = model[len(route):]
        else:
            body = model
        if body.startswith(bare) and _MODEL_ID_RE.fullmatch(body[len(bare):]):
            return vendor
    return None


def route_mismatch(model):
    """(route prefix, that route's bare prefixes) when the string `model` starts with a route prefix of
    the closed map but the model id after it starts with none of the bare prefixes listed for that route
    (for example openai/claude-x, or a route prefix with nothing after it); None otherwise."""
    if not isinstance(model, str):
        return None
    for _vendor, route, _bare in OBSERVED_MODEL_VENDORS:
        if model.startswith(route):
            bares = tuple(b for _v, r, b in OBSERVED_MODEL_VENDORS if r == route)
            if not any(model[len(route):].startswith(b) for b in bares):
                return route, bares
    return None


def success_findings(families):
    """2.2 SUCCESS + FAMILY-SET, STRICT (finding 5). families is a list of family tables. Each MUST carry
    exactly the FAMILY_KEYS (no unknown or missing field); name MUST be a non-empty string, distinct on
    every leg, and is a label only; observed-model MUST be present, a string, non-empty, and mapped to a
    vendor by OBSERVED_MODEL_VENDORS (a route prefix whose model id is not that vendor's own is a mismatch,
    refused); finished-signal MUST be a real boolean True (the string "yes" is rejected, a truthy non-bool
    no longer passes); verdict MUST be PASS/clean; unresolved-blockers MUST be present and a real integer
    zero; timestamps-utc MUST be a non-empty list of integer epochs. The FAMILY SET is counted by vendor:
    each vendor on at most one leg (two legs of one vendor are one family, never two) and at least
    MIN_FAMILY_VENDORS distinct vendors; a third or further vendor is accepted, never required. Each
    refusal has its own finding text. A permissive or malformed attestation is a FAIL, never a false
    clean."""
    findings = []
    vendor_legs = {}
    for fam in families:
        who = fam.get("name")
        extra = set(fam) - FAMILY_KEYS
        missing = FAMILY_KEYS - set(fam)
        if extra or missing:
            findings.append("family {}: keys are not exactly {} (unexpected {}, missing {})".format(
                who, sorted(FAMILY_KEYS), sorted(extra), sorted(missing)))
        if not isinstance(who, str) or not who:
            findings.append("family {!r}: name must be a non-empty string (a label only; it decides no "
                            "family)".format(who))
        # Five refusals, each with its own finding: missing, not a string, empty, a route/model mismatch,
        # unmapped.
        model = fam.get("observed-model")
        present = "observed-model" in fam
        text = model if isinstance(model, str) and model.strip() else None
        vendor = observed_vendor(text)
        if not present:
            findings.append("family {}: observed-model is missing (each leg records the model observed to "
                            "run it; the vendor is derived from it)".format(who))
        if present and not isinstance(model, str):
            findings.append("family {}: observed-model must be a string, not {!r} (malformed)".format(
                who, model))
        if isinstance(model, str) and not model.strip():
            findings.append("family {}: observed-model is empty (no observed model, so no vendor)".format(
                who))
        mismatch = route_mismatch(text) if text is not None and vendor is None else None
        if mismatch is not None:
            findings.append("family {}: observed-model {!r} has the route prefix {!r} but the prefix of the "
                            "model id after it is not one this route knows (it knows {}) (route/model "
                            "mismatch; refused); see RELEASING.md step 5b".format(
                                who, model, mismatch[0], " or ".join(repr(b) for b in mismatch[1])))
        elif text is not None and vendor is None:
            findings.append("family {}: observed-model {!r} maps to no vendor in the closed "
                            "OBSERVED_MODEL_VENDORS map (unmapped; fail-closed); see RELEASING.md step "
                            "5b".format(who, model))
        if vendor is not None:
            vendor_legs.setdefault(vendor, []).append(who)
        if fam.get("finished-signal") is not True:
            findings.append("family {}: finished-signal must be a real boolean true, not {!r} (a degraded "
                            "or forged delivery is not a verdict)".format(who, fam.get("finished-signal")))
        if fam.get("verdict") not in ("PASS", "clean"):
            findings.append("family {}: verdict {!r} is not clean".format(who, fam.get("verdict")))
        blk = fam.get("unresolved-blockers")
        if not isinstance(blk, int) or isinstance(blk, bool) or blk != 0:
            findings.append("family {}: unresolved-blockers must be the integer 0, not {!r}".format(
                who, blk))
        ts = fam.get("timestamps-utc")
        if not isinstance(ts, list) or not ts or not all(isinstance(t, int) and not isinstance(t, bool)
                                                         for t in ts):
            findings.append("family {}: timestamps-utc must be a non-empty list of integer epochs".format(
                who))
    # A label decides nothing, but each leg's label is still distinct, so a leg written twice under
    # one name is refused as before, whatever its vendors.
    labels = [f.get("name") for f in families if isinstance(f.get("name"), str) and f.get("name")]
    for label in sorted(set(n for n in labels if labels.count(n) > 1)):
        findings.append("family name {!r} is on {} legs: each leg's name must be distinct".format(
            label, labels.count(label)))
    for vendor, legs in sorted(vendor_legs.items()):
        if len(legs) > 1:
            findings.append("vendor {} is observed on {} legs ({}): two legs of one vendor are one family, "
                            "never two".format(vendor, len(legs), ", ".join(str(n) for n in legs)))
    if len(vendor_legs) < MIN_FAMILY_VENDORS:
        findings.append("{} distinct vendor(s) observed ({}): the family set needs at least {} distinct "
                        "vendors".format(
                            len(vendor_legs), ", ".join(sorted(vendor_legs)) or "none", MIN_FAMILY_VENDORS))
    return findings


def chronology_findings(attestation_epochs, tagger_epoch):
    """2.2 CHRONOLOGY: every attestation timestamp strictly earlier than the tagger date; a missing
    tagger date is a FAIL (annotated tags are mandatory)."""
    if tagger_epoch is None:
        return ["release tag carries no tagger date (a lightweight or malformed tag; 2.1 requires an "
                "annotated tag)"]
    return ["attestation timestamp {} is not strictly earlier than the tagger date {}".format(
        t, tagger_epoch) for t in attestation_epochs if not (t < tagger_epoch)]


def genesis_findings(rows_by_tag_genesis):
    """2.5: over all validated rows, exactly one tagged manifest declares genesis = true, and it is the
    first. rows_by_tag_genesis is an ordered list of booleans."""
    findings = []
    count = sum(1 for g in rows_by_tag_genesis if g)
    if rows_by_tag_genesis and count != 1:
        findings.append("{} tagged manifest(s) declare genesis = true; exactly one release ever "
                        "may".format(count))
    if rows_by_tag_genesis and count == 1 and not rows_by_tag_genesis[0]:
        findings.append("genesis = true appears on a non-first release row")
    return findings


def ordering_findings(versions):
    """2.4 ORDERING GATE: the release-order versions are strictly SemVer-increasing (no gap in the
    anchored prefix, no reorder, no duplicate). A predecessor missing its row surfaces as a
    non-increase. versions is a list of version strings in row order."""
    findings = []
    tuples = []
    for v in versions:
        t = _parse(v)
        if t is None:
            findings.append("release-order row version {!r} is not a bare SemVer".format(v))
            return findings
        tuples.append(t)
    for i in range(1, len(tuples)):
        if tuples[i] <= tuples[i - 1]:
            findings.append("release-order row #{} version {} is not strictly greater than the "
                            "preceding {} (a reorder, duplicate, or missing predecessor row)".format(
                                i + 1, versions[i], versions[i - 1]))
    return findings


def _all_release_tags(root, with_oid=False):
    """EVERY tag named 'v<bare SemVer>' in the repo, mapped to its object kind: {version: (tag, kind)} where
    kind is 'tag' (annotated) or 'commit' (lightweight). Round-5 finding 2: a release tag is enumerated
    regardless of kind, so a LIGHTWEIGHT release tag is neither silently discarded (which hid it from
    dormancy and coverage) nor treated as valid. The `git tag -l` output is decoded under the finding-3
    strict boundary, so an invalid-UTF-8 ref is cannot-evaluate (exit 2), not a crash. With with_oid=True
    each value is (tag, kind, oid), oid being the immutable object id the ref was resolved to ONCE, the
    same id the kind was read from (the pinned v1.0.5 exemption compares this id, never a re-read ref)."""
    proc = _git(root, ["tag", "-l", "v*"])
    if proc.returncode != 0:
        raise GateError("cannot list release tags ({})".format(_git_err(proc)))
    out = {}
    for line in _git_out(proc, "git tag -l").splitlines():
        tag = line.strip()
        if not tag.startswith("v") or _parse(tag[1:]) is None:
            continue
        # (round-9 finding 4) Resolve the ref ONCE to its immutable OID and read the kind FROM that OID
        # (round-8 #6 resolve-once), then REQUIRE the OID to peel to a COMMIT. `git tag -a v<x> <tree>`
        # creates an annotated tag whose target is a TREE (cat-file -t still reports 'tag'), which every
        # downstream kind/peel/chronology check treated as a valid in-flight annotated release: the audit
        # returned clean while `refs/tags/v<x>^{commit}` could never resolve. A release ref that names a
        # tree or blob (annotated or lightweight) cannot peel to a commit and is cannot-evaluate (exit 2),
        # never a silent clean audit.
        oid = _rev_parse(root, "refs/tags/" + tag)
        kind = _tag_kind(root, oid)
        try:
            _rev_parse(root, oid + "^{commit}")
        except GateError:
            # Report the TERMINAL target type (the tree/blob the tag ultimately names) rather than the
            # OUTER object kind: an annotated tag's own type is always 'tag', so `oid^{}` peels through
            # the annotation to the ultimate non-tag object for a precise diagnostic. Fall back to the
            # outer kind if the peel itself cannot resolve.
            try:
                target_kind = _tag_kind(root, oid + "^{}")
            except GateError:
                target_kind = kind
            raise GateError("release tag {} does not peel to a commit (its target is a {}; a tree- or "
                            "blob-targeted tag cannot name a release commit); fail-closed".format(
                                tag, target_kind))
        out[tag[1:]] = (tag, kind, oid) if with_oid else (tag, kind)
    return out


def _is_exempt_unrecorded_tag(root, tag, oid):
    """True ONLY for the single pinned exemption (UNRECORDED_TAG_EXEMPTION, maintainer ruling of
    2026-12-07): the tag name is the pinned name, the object id its ref resolved to (once, in
    _all_release_tags) is EXACTLY the pinned tag object id, and that immutable object peels to EXACTLY the
    pinned commit. Any one of the three differing is not exempt, so a moved, re-created or forged tag of
    that name is refused like every other unrecorded tag. A peel failure is cannot-evaluate (GateError)."""
    pin = UNRECORDED_TAG_EXEMPTION
    if pin is None:
        return False
    pin_tag, pin_tag_object, pin_commit = pin
    if tag != pin_tag or oid != pin_tag_object:
        return False
    return _rev_parse(root, oid + "^{commit}") == pin_commit


def release_tag_findings(root, rows, exempted=None, pending=None):
    """2.4 / VER-CORE-SPEC.md:231-235,273 RELEASE-TAG COVERAGE. Over EVERY v<SemVer> tag:
    (a) a LIGHTWEIGHT release tag is disallowed (2.1) and is a finding; (b) EVERY annotated release tag must
    carry an attestation row EXCEPT the single HIGHEST tag overall, which is permitted as the in-flight
    release whose row is appended post-tag (round-6 finding 4: multiple unrecorded annotated tags, or two
    tags with zero rows, previously all passed as in-flight; spec L273 requires row N before release N+1).
    So among the annotated tags, only the maximum may be unrecorded; every OTHER unrecorded annotated tag is
    a missing-attestation-row finding, with ONE pinned exception: the historical v1.0.5 tag (maintainer
    ruling of 2026-12-07; UNRECORDED_TAG_EXEMPTION and _is_exempt_unrecorded_tag), exempt only while its
    tag object id and its commit both equal the pinned constants. When `exempted` is a list, the disclosure
    line for each tag the exemption let through is appended to it, for the stage to print.

    `pending` is the parsed version of a release tag that does not exist yet (pre-tag passes its candidate's
    version). Coverage is then judged as it will stand once that tag exists: the pending version joins the
    annotated tags when the in-flight release is chosen, so an existing tag the new tag displaces from the
    in-flight allowance is judged now (pinned exemption check, disclosure or missing-row finding), not only
    after tagging. Without `pending`, a tag that is the in-flight release is neither exempted nor disclosed."""
    findings = []
    tags = _all_release_tags(root, with_oid=True)
    recorded = {_parse(r["version"]) for r in rows if _parse(r["version"]) is not None}
    newest_recorded = max(recorded) if recorded else None
    annotated = sorted(_parse(v) for v, (_t, kind, _oid) in tags.items() if kind == "tag" and _parse(v))
    if pending is not None:
        annotated = sorted(set(annotated) | {pending})
    # The in-flight release is the single highest annotated tag, but ONLY when it sits above the newest
    # recorded row (or there are no rows); otherwise every unrecorded annotated tag is a skipped predecessor.
    inflight = annotated[-1] if annotated and (newest_recorded is None
                                               or annotated[-1] > newest_recorded) else None
    for ver, (tag, kind, oid) in sorted(tags.items()):
        t = _parse(ver)
        if kind != "tag":
            findings.append("release tag {} is LIGHTWEIGHT; release tags must be annotated (2.1); a "
                            "lightweight release tag is disallowed".format(tag))
            continue
        if t is not None and t not in recorded and t != inflight:
            if _is_exempt_unrecorded_tag(root, tag, oid):
                if exempted is not None:
                    exempted.append(UNRECORDED_TAG_EXEMPTION_NOTE.format(tag=tag, tag_object=oid,
                                                                         commit=UNRECORDED_TAG_EXEMPTION[2]))
                continue
            findings.append("release {} is tagged ({}) but has no attestation row; only the single highest "
                            "release tag may be in-flight, every earlier tagged release must carry its row "
                            "before the next release is accepted (2.4/L273)".format(ver, tag))
    return findings


def validate_qa_obj(obj, expect_candidate_sha):
    """The pure QA-object validation (2.2), STRICT (finding 5): the object carries exactly candidate-sha and
    family (no unknown or missing top-level key), candidate-sha matches, family is an array of tables, and
    the families pass the strict success/schema check, which requires each leg's observed-model and counts
    the family set by the vendor derived from it (success_findings). Returns (findings,
    attestation_epochs) where the epochs are the integer timestamps-utc entries retrieved FROM the object
    (the caller compares THESE, not the row's, against the tagger date)."""
    findings = []
    if not isinstance(obj, dict):
        return ["QA attestation is not a table"], []
    extra = set(obj) - {"candidate-sha", "family"}
    if extra:
        findings.append("QA attestation carries unknown top-level key(s): {}".format(", ".join(sorted(extra))))
    if obj.get("candidate-sha") != expect_candidate_sha:
        findings.append("QA attestation candidate SHA {!r} != expected {!r}".format(
            obj.get("candidate-sha"), expect_candidate_sha))
    fams = obj.get("family", [])
    if not isinstance(fams, list) or not fams or not all(isinstance(f, dict) for f in fams):
        return findings + ["QA attestation [[family]] is not a non-empty array of tables"], []
    findings += success_findings(fams)
    epochs = []
    for f in fams:
        ts = f.get("timestamps-utc")
        if isinstance(ts, list):
            epochs += [t for t in ts if isinstance(t, int) and not isinstance(t, bool)]
    return findings, epochs


# --- maintainer-side QA retrieval -------------------------------------------------------------------

def qa_layers(qa_path, qa_sha256, expect_candidate_sha):
    """Retrieve, hash, parse, and validate the private-store QA object (2.2). Unreachable or unreadable
    is exit 2 (GateError); content mismatches are findings. Returns (findings, attestation_epochs). The
    recorded/supplied qa-sha256 is SYNTAX-validated first (round-4 finding 4): a value that is not 64
    lowercase hex is a malformed control, exit 2, never a mere content mismatch."""
    if not isinstance(qa_sha256, str) or not _release_schema.HEX64_RE.fullmatch(qa_sha256):
        raise GateError("qa-sha256 {!r} is not 64 lowercase hex (malformed control input)".format(qa_sha256))
    try:
        blob = Path(qa_path).read_bytes()
    except OSError as exc:
        raise GateError("QA attestation unreachable at {} ({})".format(qa_path, exc))
    if hashlib.sha256(blob).hexdigest() != qa_sha256:
        return ["QA attestation bytes do not match the recorded digest"], []
    try:
        obj = tomllib.loads(blob.decode("utf-8"))
    # ValueError and RecursionError too: tomllib raises a BARE ValueError (not TOMLDecodeError) on an
    # integer literal past CPython's 4300-digit int-string limit, and a RecursionError (a RuntimeError)
    # on a deeply nested array or inline table (F-TOML-BARE-VALUEERROR-CLASS).
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        raise GateError("QA attestation does not parse: {}".format(exc))
    return validate_qa_obj(obj, expect_candidate_sha)


# --- reproduce gate (pre-tag) -----------------------------------------------------------------------

def _regenerate_check_commands(co):
    """The --check form of every registry generator's regenerate command, plus gen_manifest --check and
    check_manifest, run inside the candidate checkout. Enumerated via gen_gensrc.build_registry (the
    verified house loader), so the reproduce set is the same registry check_gensrc_failclose covers."""
    import gen_gensrc  # the validated registry loader (house import-reuse pattern)
    # build_registry returns the registry JSON TEXT ({"version", "generated": [...]}), not a list of
    # dicts; parse it and iterate the "generated" entries (QA #7: the old code iterated the string and
    # called .get on each character, an AttributeError that crashed every --pre-tag reproduce).
    registry = json.loads(gen_gensrc.build_registry(co)).get("generated", [])
    commands = []
    for entry in registry:
        regen = entry.get("regenerate", "")
        toks = regen.split()
        # Map "python3 tools/gen_x.py [args]" to its --check form; skip a non-python3 regenerate step.
        if len(toks) >= 2 and toks[0] == "python3" and toks[1].startswith("tools/") and "--check" not in toks:
            commands.append(["python3", toks[1], "--check"])
    commands.append(["python3", "tools/gen_manifest.py", "--check"])
    commands.append(["python3", "tools/check_manifest.py"])
    return commands


def _fresh_git_env():
    """A neutralized environment plus a FRESH-repo posture: no inherited GIT_* and no user/global/system
    config, so a re-init'd materialized tree carries NO filter/attribute drivers from the source repo."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_SYSTEM"] = os.devnull
    return env


def _pin_fixture_version(repo, failures, env, version="1.0.0"):
    """Shared normalization for the archive-extracting self-test fixtures: pin an index-tree-
    extracted tree to a CHOSEN release-version (default "1.0.0") so its committed manifest release-version
    is the fixture's chosen version rather than the LIVE pack version. Without the pin, at any non-1.0.0
    live version the tagged/committed tree's manifest release-version tracks the live repo and post-tag
    correctly fails ("tag points at a tree whose manifest release-version is ..."), masking the fixture's
    intended assertion. Writes VERSION + the changelog source at `version`, git-inits and stages the tree
    under the caller's neutralized `env`, then regenerates the fixture manifest via gen_manifest --root
    (gen_manifest enumerates the tracked surface via `git ls-files`, so the tree is init + add'd first;
    the generator is launched by its absolute path, GEN_MANIFEST_PATH, so the self-test does not depend
    on the caller's working directory). A
    gen_manifest FAILURE is a real fixture-setup failure that FAILS the self-test (never a silent pass): it
    appends to `failures` (which makes self_test_main return nonzero, with the child's stderr retained in
    the failure entry) and returns False. Returns True on
    success, with the tree staged and the regenerated manifest ready for the caller to commit."""
    (repo / "VERSION").write_text(version + "\n", encoding="utf-8")
    (repo / "changelog.toml").write_text('[[release]]\nversion = "{}"\n'.format(version), encoding="utf-8")
    for a in (["init", "-q"], ["add", "-A"]):
        if subprocess.run(["git", "-C", str(repo), *a], capture_output=True, env=env).returncode != 0:
            failures.append("fixture setup ({}): could not init/stage the archive-extracted tree for "
                            "version pinning; the archive-backed case cannot be normalized".format(repo.name))
            return False
    gen = subprocess.run(["python3", GEN_MANIFEST_PATH, "--root", str(repo)],
                         capture_output=True, env=env)
    if gen.returncode != 0:
        failures.append("fixture setup ({}): gen_manifest --root failed while pinning to {}; a fixture-setup "
                        "gen failure FAILS the self-test rather than silently passing as the intended "
                        "assertion (stderr: {})".format(
                            repo.name, version, gen.stderr.decode("utf-8", "replace").strip()[-300:]))
        return False
    return True


def _regen_fixture_manifest(root, case, failures, env):
    """Regenerate a fixture's manifest via gen_manifest --root as SELF-TEST SETUP (launched by its
    absolute path, GEN_MANIFEST_PATH, as _pin_fixture_version does), failing CLOSED on a
    nonzero gen exactly as _pin_fixture_version does. A setup gen-failure is a real fixture-setup failure:
    it appends a DISTINCT "fixture setup ... gen_manifest --root failed" entry to `failures` (the child's
    stderr retained) and returns
    False, so the affected fixture does NOT proceed to its verdict assertion, where a coincidental exit
    could otherwise be misread (or misattributed to the behaviour under test) as the intended gate verdict.
    Returns True only when the manifest was actually regenerated."""
    gen = subprocess.run(["python3", GEN_MANIFEST_PATH, "--root", str(root)],
                         capture_output=True, env=env)
    if gen.returncode != 0:
        failures.append("fixture setup ({}): gen_manifest --root failed; a fixture-setup gen failure FAILS "
                        "the self-test rather than silently passing as the intended assertion "
                        "(stderr: {})".format(case, gen.stderr.decode("utf-8", "replace").strip()[-300:]))
        return False
    return True


def _strip_unreleased_table(text):
    """Self-test setup: drop a top-level [unreleased] table (its header line through the line before the
    next table header, or the end of the file) from changelog.toml text, leaving the cut-state source a
    release candidate carries (RELEASING step 1 folds and deletes the table). Text-level, so the fixture
    adds no TOML parse site; the caller checks that the regenerated VERSION is a bare X.Y.Z, so a table
    this misses fails the fixture rather than passing silently."""
    kept, skipping = [], False
    for line in text.splitlines(keepends=True):
        head = line.strip()
        if head == "[unreleased]":
            skipping = True
            continue
        if skipping and head.startswith("["):
            skipping = False
        if not skipping:
            kept.append(line)
    return "".join(kept).rstrip("\n") + "\n"


# The generators whose outputs carry the tree version, in dependency order: VERSION and CHANGELOG.md, the
# site pages (control strip), then the manifest, ROOT and announce snippet, which hash the others.
_FIXTURE_VERSION_GENERATORS = ("tools/gen_changelog.py", "tools/gen_draft_site.py", "tools/gen_manifest.py")


def _regen_fixture_version_outputs(repo, case, failures, env):
    """Self-test setup: regenerate every version-bearing output of an archive-extracted fixture that is
    already git-init'd and staged (gen_manifest enumerates the tracked set), running the fixture's OWN
    generator copies from inside it, as reproduce_gate runs them, so the fixture stays internally
    self-consistent. Each runs isolated (python3 -I -B): no user site, no PYTHON* environment and no
    bytecode written into the fixture. A nonzero generator exit is a fixture-setup failure: it appends a DISTINCT "fixture
    setup" entry to `failures` (the child's stderr retained) and returns None, so the case never reaches
    its verdict assertion. Returns the regenerated VERSION text on success."""
    for script in _FIXTURE_VERSION_GENERATORS:
        gen = subprocess.run(["python3", "-I", "-B", script], cwd=str(repo), capture_output=True, env=env)
        if gen.returncode != 0:
            failures.append("fixture setup ({}): {} exited {} while regenerating the version-bearing "
                            "outputs; a fixture-setup failure FAILS the self-test rather than reaching the "
                            "case's verdict (stderr: {})".format(
                                case, script, gen.returncode,
                                gen.stderr.decode("utf-8", "replace").strip()[-300:]))
            return None
    try:
        return (repo / "VERSION").read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        failures.append("fixture setup ({}): cannot read the regenerated VERSION ({})".format(case, exc))
        return None


def _materialized_check(root, sha, commands_fn, what):
    """Raw-materialize `sha` into a throwaway FRESH git repo and run each check command `commands_fn(co)`
    returns inside it. The tree is materialized from RAW blob bytes (git ls-tree + cat-file, round-4 finding
    1: NO worktree checkout, so no smudge/clean filter can restore old bytes and hide a change), then
    re-init'd as a FRESH git repo (empty config, so the source repo's filter drivers cannot run) purely so
    the git-based commands have a repository. A command exit 1 is a drift/content finding; a launch failure
    or a child exit outside {0,1} is cannot-evaluate and raises GateError -> exit 2 (round-4 finding 4),
    never downgraded to a finding. Returns findings."""
    try:
        tmp = Path(tempfile.mkdtemp(prefix="aiqt-release-{}-".format(what)))
        co = tmp / "co"
        co.mkdir()
    except OSError as exc:
        raise GateError("{}: cannot create a temporary directory ({}); fail-closed".format(what, exc))
    env = _fresh_git_env()
    try:
        try:
            _release_schema.materialize_tree_raw(root, sha, co)
        except SchemaError as exc:
            raise GateError("cannot materialize the tree for {}: {}".format(what, exc))
        # F-367: the staging commit below is maintenance-capable, _fresh_git_env() carries no
        # inherited pin variables, and the PRODUCTION paths here (reproduce_gate /
        # _recompute_branch_integrity) run outside the self-test's scrub and lifecycle PATH
        # wrapper, so an unpinned commit could detach a `git maintenance run --auto` child into
        # the very tree the finally-rmtree below is about to delete. The three pins ride the
        # maintenance-capable add and commit argvs as literal `-c` pairs in option position
        # (the bare `git init -q` is not maintenance-triggering and carries none), and the
        # launches are spelled out one by one (never through a loop variable) so the
        # repo-wide maintenance-pin scan can resolve and enforce them.
        def _staged(r):
            if r.returncode != 0:
                raise GateError("cannot stage the tree for {}: {}".format(
                    what, r.stderr.decode("utf-8", "replace").strip()))
        try:
            _staged(subprocess.run(["git", "-C", str(co), "init", "-q"],
                                   capture_output=True, env=env))
            _staged(subprocess.run(
                ["git", "-C", str(co), "-c", "user.name=aiqt", "-c", "user.email=a@b.invalid",
                 "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c", "maintenance.auto=false",
                 "add", "-A"], capture_output=True, env=env))
            _staged(subprocess.run(
                ["git", "-C", str(co), "-c", "user.name=aiqt", "-c", "user.email=a@b.invalid",
                 "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c", "maintenance.auto=false",
                 "commit", "-q", "-m", what, "--no-verify"], capture_output=True, env=env))
        except OSError as exc:
            raise GateError("cannot launch git to stage the tree for {} ({}); fail-closed".format(
                what, exc))
        try:
            commands = commands_fn(co)
        except Exception as exc:  # noqa: BLE001  a bad registry is cannot-evaluate, not clean
            raise GateError("{}: cannot enumerate the check command set ({})".format(what, exc))
        findings = []
        for argv in commands:
            try:
                # BYTES capture (round-5 finding 3): a generator emitting invalid UTF-8 must not crash the
                # gate; the returncode drives the verdict and the tail is decoded with replacement.
                r = subprocess.run(argv, cwd=str(co), capture_output=True, env=env)
            except OSError as exc:
                raise GateError("{}: {!r} could not launch ({}); fail-closed".format(
                    what, " ".join(argv), exc))
            if r.returncode < 0 or r.returncode > 1:
                diag = (r.stderr or r.stdout).decode("utf-8", "replace").strip()[:300]
                raise GateError("{}: {!r} could not evaluate (rc={}): {}".format(
                    what, " ".join(argv), r.returncode, diag))
            if r.returncode == 1:
                findings.append("{} drift: {!r} rc=1".format(what, " ".join(argv)))
        return findings
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def reproduce_gate(root, sha):
    """2.1 step 4: reproduce the exact candidate SHA and run every registry generator's --check plus
    gen_manifest --check plus check_manifest against it. --check IS a byte comparison against fresh
    regeneration, so any drift is exit 1; a child exit 2 or a launch failure is cannot-evaluate (GateError
    -> exit 2). Returns findings."""
    return _materialized_check(root, sha, _regenerate_check_commands, "reproduce")


# gen_manifest --check regenerates the manifest, ROOT (sha256 over the manifest bytes), and announce-snippet
# and byte-compares them; check_manifest re-verifies the SOURCES set. Together they are the authoritative
# branch-integrity recompute (round-8 #2).
_MANIFEST_INTEGRITY_COMMANDS = (["python3", "tools/gen_manifest.py", "--check"],
                                ["python3", "tools/check_manifest.py"])


def _recompute_branch_integrity(root, commit_oid):
    """(round-8 #2) Materialize the attestation commit and RECOMPUTE the branch-integrity artifacts rather
    than merely schema-validate them: gen_manifest --check regenerates the manifest, ROOT, and
    announce-snippet and byte-compares, and check_manifest re-verifies the SOURCES set, so a TAMPERED
    manifest/root/snippet on the attestation commit is a drift finding (exit 1), not a silent clean. A child
    cannot-evaluate is GateError (exit 2)."""
    return _materialized_check(root, commit_oid,
                               lambda _co: [list(c) for c in _MANIFEST_INTEGRITY_COMMANDS],
                               "attestation-integrity")


# The ONLY paths the post-tag attestation commit may change from the tagged candidate (round-8 #4): the
# appended release row (releases.toml) and the three regenerated branch-integrity artifacts.
# changelog.toml (the tag key) is deliberately absent: it lands after the attestation commit (RELEASING
# step 6b), so a tag-key commit between the tag and the attestation row is an out-of-scope delta.
ALLOWED_ATTESTATION_DELTA = frozenset({RELEASES_REL, MANIFEST_REL, gen_manifest.ROOT_REL,
                                       gen_manifest.SNIPPET_REL})

# (round-4 finding 8) The four required attestation artifacts whose SHAPE is pre-flight-checked at
# the attestation commit before any of them is parsed: the manifest and the releases record (both
# parsed EARLY by load_strict_manifest / _show_toml, before the attestation-delta short-circuit) plus
# the regenerated ROOT and announce-snippet. A tampered shape (symlink, gitlink, delete, or
# file-to-tree) on any of them is a content finding (exit 1), never a parse-time raise reclassified
# to cannot-evaluate (exit 2).
REQUIRED_ATTESTATION_ARTIFACTS = (MANIFEST_REL, RELEASES_REL, gen_manifest.ROOT_REL,
                                  gen_manifest.SNIPPET_REL)


def _attestation_delta_findings(root, candidate_sha, commit_oid):
    """(round-8 #4) The tree delta between the tagged candidate and the attestation commit must touch ONLY
    the appended release row (releases.toml) and the regenerated branch-integrity artifacts (manifest, ROOT,
    announce-snippet); any other changed path is an out-of-scope attestation commit. releases.toml itself
    MUST change (the row is appended). A git failure computing the delta is cannot-evaluate (GateError).

    (round-9 finding 3) The delta is read from a RAW tree diff that carries the src/dst FILE MODES and object
    types (`git diff-tree -r --no-renames --raw -z`), not `git diff --name-only` which lists paths only. A
    name-only delta let a MODE or TYPE change ride an allowed path undetected: `os.chmod(releases.toml,
    0o755)` on the attestation commit changed the mode (100644 -> 100755) while the path stayed within the
    allowed set, so the delta passed post-tag. Each changed allowed path must retain the canonical
    regular-file blob mode 100644; an executable-bit, symlink (120000), gitlink (160000), type, or delete
    (000000) change on an allowed path is a content finding (exit 1)."""
    proc = _git(root, ["diff-tree", "-r", "--no-renames", "--raw", "-z", candidate_sha, commit_oid])
    if proc.returncode != 0:
        raise GateError("cannot diff the tagged candidate {} against the attestation commit {} ({})".format(
            candidate_sha, commit_oid, _git_err(proc)))
    # The -z raw stream is a flat NUL-delimited sequence: for each changed path a metadata token
    # ":<src_mode> <dst_mode> <src_sha> <dst_sha> <status>" is followed by exactly one path token
    # (--no-renames guarantees a single path per record, never the rename/copy two-path form). dst_mode
    # is the mode the path holds ON the attestation commit ("000000" for a deletion).
    tokens = _git_out(proc, "git diff-tree --raw").split("\x00")
    changed_dst_mode = {}
    idx = 0
    while idx < len(tokens):
        meta = tokens[idx]
        if not meta:
            idx += 1
            continue
        if not meta.startswith(":"):
            raise GateError("unexpected git diff-tree --raw record {!r}; fail-closed".format(meta))
        fields = meta[1:].split(" ")
        if len(fields) != 5:
            raise GateError("malformed git diff-tree --raw metadata {!r}; fail-closed".format(meta))
        _src_mode, dst_mode = fields[0], fields[1]
        if idx + 1 >= len(tokens):
            raise GateError("git diff-tree --raw: missing path for record {!r}; fail-closed".format(meta))
        changed_dst_mode[tokens[idx + 1]] = dst_mode
        idx += 2
    changed = set(changed_dst_mode)
    findings = []
    extra = sorted(changed - ALLOWED_ATTESTATION_DELTA)
    if extra:
        findings.append("attestation commit changes paths outside the appended release row and the "
                        "regenerated branch-integrity artifacts {}: {}".format(
                            sorted(ALLOWED_ATTESTATION_DELTA), extra))
    if RELEASES_REL not in changed:
        findings.append("attestation commit does not modify {} (it must append exactly the release "
                        "row)".format(RELEASES_REL))
    for path in sorted(changed & ALLOWED_ATTESTATION_DELTA):
        if changed_dst_mode[path] != "100644":
            findings.append("attestation commit changes {} to mode {} (an allowed path must remain a "
                            "regular-file blob at mode 100644; an executable-bit, symlink, gitlink, type, "
                            "or delete change on an allowed path is out of scope)".format(
                                path, changed_dst_mode[path]))
    return findings


def _attestation_shape_findings(root, commit_oid):
    """(round-4 finding 8) PRE-FLIGHT shape check of the four required attestation artifacts at the
    immutable attestation commit, run BEFORE any of them is parsed. manifest.toml and releases.toml are
    parsed EARLY by load_strict_manifest / _show_toml (before the attestation-delta short-circuit), so a
    symlink (120000), gitlink (160000), delete, or file-to-tree tamper on either made that early parse
    RAISE, which the outer handler reclassified to cannot-evaluate (exit 2), OVERRIDING the exit-1
    content finding the tamper actually is. root.txt and announce-snippet.txt were already correct
    (checked after the delta), but all four are shape-checked here for one uniform content verdict. Each
    required artifact MUST be present as a canonical regular-file blob (mode 100644, type blob) at
    commit_oid; a MISSING entry, or any entry whose mode is not 100644 or whose type is not blob, is a
    CONTENT finding (exit 1). Only an ACTUAL git-inspection failure (ls-tree rc nonzero) is
    cannot-evaluate (GateError, exit 2)."""
    findings = []
    for path in REQUIRED_ATTESTATION_ARTIFACTS:
        proc = _git(root, ["ls-tree", "-z", commit_oid, "--", path])
        if proc.returncode != 0:
            raise GateError("cannot inspect the shape of {} at the attestation commit {} ({}); "
                            "fail-closed".format(path, commit_oid, _git_err(proc)))
        # The -z stream is NUL-terminated "<mode> <type> <object>\t<path>" records; a MISSING path
        # yields an EMPTY stream at rc 0 (the deleted/absent content finding, never a git failure).
        record = _git_out(proc, "git ls-tree {}".format(path)).split("\x00")[0]
        if not record:
            findings.append("attestation commit {} is missing the required attestation artifact {} (a "
                            "deleted or absent required artifact is a content finding, not "
                            "cannot-evaluate)".format(commit_oid, path))
            continue
        meta = record.partition("\t")[0]
        fields = meta.split(" ")
        if len(fields) < 2:
            raise GateError("malformed git ls-tree record {!r} for {}; fail-closed".format(record, path))
        mode, obj_type = fields[0], fields[1]
        if mode != "100644" or obj_type != "blob":
            findings.append("attestation commit {} carries the required attestation artifact {} as mode "
                            "{} type {} (a required attestation artifact must be a regular-file blob at "
                            "mode 100644; a symlink, gitlink, delete, or file-to-tree change is a content "
                            "finding)".format(commit_oid, path, mode, obj_type))
    return findings


# --- row loading ------------------------------------------------------------------------------------

def _strict_releases(data, where):
    """Run the shared strict releases validator and map its SchemaError to this gate's fail-closed
    GateError (exit 2). One conversion point for the working-tree loader AND the arbitrary-commit
    (--post-tag) loader, so both get identical strict validation (round-2 finding 4): format-version == 1,
    the exact top-level keyset, and every complete-record attestation field on every present row, in audit,
    prior-row pre-tag, and post-tag. A present row missing qa-sha256/qa-store-path/attestation-timestamps
    (the round-2 permissive schema) is now exit 2, not a clean pass."""
    try:
        return _release_schema.strict_releases(data, where)
    except SchemaError as exc:
        raise GateError(str(exc))


def load_build_rows(root):
    """The release-order rows the build gate validates, through the ONE shared strict validator. Zero rows
    is the genesis/dormant state; every PRESENT row is a complete post-QA attestation record (2.4/L254).
    Fail-closed on any malformed record, including format-version and unknown top-level keys (finding 4)."""
    try:
        data = load_toml(root / RELEASES_REL)
    except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
        raise GateError("cannot read {} ({})".format(RELEASES_REL, exc))
    return _strict_releases(data, RELEASES_REL)


def load_strict_manifest(root, ref=None, label=None, development_ok=False):
    """Read the manifest from a git `ref` (or the WORKING TREE when ref is None) and strict-validate it
    through the single exhaustive validator (round-6 finding 1, THE INVARIANT): NO build mode reads a
    manifest field, or returns dormant, before this runs. Used by audit (working tree), pre-tag (candidate
    ref), the tagged-row validation (tagged ref), and post-tag (attestation-commit ref).

    release-version must be a plain X.Y.Z unless development_ok is True, which also admits X.Y.Z-dev. Only
    the audit of main's working tree passes True: between release cuts main declares the planned next
    version as X.Y.Z-dev. A candidate, tagged or attestation manifest keeps the default, so a -dev value
    there is exit 2 with the shared validator's "is a development version" refusal."""
    if ref is None:
        try:
            data = load_toml(root / MANIFEST_REL)
        except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
            raise GateError("cannot read {} ({})".format(MANIFEST_REL, exc))
    else:
        data = _show_toml(root, ref, MANIFEST_REL)
    try:
        return _release_schema.strict_manifest(data, label or MANIFEST_REL, development_ok=development_ok)
    except SchemaError as exc:
        raise GateError(str(exc))


CHANGELOG_REL = "changelog.toml"


def _candidate_unreleased_findings(root, candidate_sha):
    """A candidate's changelog.toml must not carry the [unreleased] table. RELEASING step 1 folds
    [unreleased] into a new [[release]] and deletes it, so a candidate tree declares the plain X.Y.Z. A
    present table is a content finding (exit 1). An ABSENT changelog.toml cannot carry the table, so it adds
    no finding here (the reproduce gate covers the file itself). A changelog.toml that is present but not
    UTF-8 TOML, or a git failure reading it, is cannot-evaluate (GateError, exit 2)."""
    raw = _show_bytes(root, candidate_sha, CHANGELOG_REL)
    if raw is None:
        return []
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    # The same parse-failure class as _show_toml (F-TOML-BARE-VALUEERROR-CLASS).
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        raise GateError("candidate {} at {} does not parse: {}".format(CHANGELOG_REL, candidate_sha, exc))
    if "unreleased" not in data:
        return []
    table = data["unreleased"]
    declared = table.get("version") if isinstance(table, dict) else None
    return ["candidate {} still carries [unreleased]{}; RELEASING step 1 folds it into a new [[release]] "
            "and deletes it before the cut, so a candidate tree declares the plain X.Y.Z".format(
                CHANGELOG_REL, " (version {!r})".format(declared) if declared is not None else "")]


def _already_tagged_findings(root, candidate_sha):
    """(round-8 #5) --pre-tag is the BEFORE-TAG stage (2.1 step 4/5, VER-CORE-SPEC.md:324): the candidate
    must NOT already be tagged. Any release tag that already peels to the candidate commit is a stage
    violation (the highest-tag in-flight exception in release_tag_findings is a POST-tag allowance, never a
    licence to run pre-tag on an already-tagged candidate). Enumerates every v<SemVer> tag and peels each to
    its commit; a tag whose peeled commit equals the candidate is reported."""
    findings = []
    for _ver, (tag, _kind) in sorted(_all_release_tags(root).items()):
        try:
            peeled = _rev_parse(root, "refs/tags/" + tag + "^{commit}")
        except GateError:
            continue  # an unpeelable/broken tag is caught by the coverage/row legs, not here
        if peeled == candidate_sha:
            findings.append("release tag {} already peels to the candidate commit {}; --pre-tag is the "
                            "before-tag stage and rejects an already-tagged candidate (2.1/L324)".format(
                                tag, candidate_sha))
    return findings


def _validate_tag_row(root, row, prior_rows):
    """Resolve a row's annotated tag to both recorded SHAs and confirm the tagged tree's manifest AND
    release-order record. Returns (findings, genesis_bool). Unresolvable tag/SHA is GateError. `prior_rows`
    is the list of release rows that PRECEDE this one in the record (round-8 #3)."""
    findings = []
    tag, version = row["tag"], row["version"]
    if tag != "v" + version:
        findings.append("release {} records tag {!r}; expected {!r}".format(version, tag, "v" + version))
    # The recorded objects must EXIST (round-3 finding 8): a syntactically-valid but nonexistent recorded
    # object is cannot-evaluate (exit 2); a resolvable-but-wrong object is the mismatch finding below. A
    # syntactically malformed id was already rejected exit 2 by the shared strict schema at load.
    for key in ("tag_object_sha", "commit_sha"):
        if not _object_exists(root, row[key]):
            raise GateError("release {} records {} {} that does not exist in the repository (2.4)".format(
                version, key, row[key]))
    # (round-8 #6) Resolve the named ref ONCE to an immutable OID and require it to equal the recorded tag
    # object; everything downstream (kind, peel, chronology) then reads the RECORDED immutable tag_object_sha,
    # never the mutable ref, so a moved ref cannot create a split view between the type read, the object read,
    # and the peel. A ref that no longer resolves is cannot-evaluate (GateError, exit 2).
    resolved_tag = _rev_parse(root, "refs/tags/" + tag)
    if resolved_tag != row["tag_object_sha"]:
        findings.append("release {} tag ref {} resolves to {} but the row records tag_object_sha {} (a "
                        "moved or mismatched tag)".format(version, tag, resolved_tag, row["tag_object_sha"]))
    if _tag_kind(root, row["tag_object_sha"]) != "tag":
        findings.append("release {} tag {} is not an annotated tag (a lightweight release tag is "
                        "disallowed, 2.1)".format(version, tag))
    if _rev_parse(root, row["tag_object_sha"] + "^{commit}") != row["commit_sha"]:
        findings.append("release {} commit_sha does not match the recorded tag object's peeled "
                        "commit".format(version))
    # Read the tagged tree's manifest through the ALREADY-VALIDATED IMMUTABLE row["commit_sha"] (round-7
    # finding 5), not through the mutable `tag^{commit}` ref, so a moved ref cannot create a split view; the
    # single invariant loader strict-validates it before any field is read. STRICT (no development_ok): a
    # tagged tree carries the plain X.Y.Z, so a -dev tagged manifest is exit 2.
    tagged_manifest = load_strict_manifest(root, row["commit_sha"],
                                           "tagged manifest for release {}".format(version))
    if tagged_manifest.get("release-version") != version:
        findings.append("release {} tag points at a tree whose manifest release-version is {!r}".format(
            version, tagged_manifest.get("release-version")))
    # (round-8 #3) The tagged tree's releases.toml, strict-loaded through the immutable commit, must equal
    # EXACTLY the rows preceding this release (the prefix); a genesis release (no prior rows) must be ZERO
    # rows. The attestation row for THIS release is appended only in the post-tag attestation commit, so a
    # tagged tree carrying its own (or any extra) row is a forged release-order record (VER-CORE-SPEC.md:302).
    tagged_rows = _strict_releases(_show_toml(root, row["commit_sha"], RELEASES_REL),
                                   "tagged releases.toml for release {}".format(version))
    if tagged_rows != prior_rows:
        findings.append("release {} tag points at a tree whose releases.toml is not exactly the {} row(s) "
                        "preceding this release (genesis must be zero rows; the release's own row is appended "
                        "only in the post-tag attestation commit, 2.4/L302)".format(version, len(prior_rows)))
    return findings, tagged_manifest.get("genesis") is True


# --- run stages -------------------------------------------------------------------------------------

def _print_exempted(exempted):
    """Print the DISCLOSED RESIDUAL line for each tag the pinned v1.0.5 exemption let through, so a stage
    never passes that tag silently (maintainer ruling of 2026-12-07)."""
    for note in exempted:
        print("release-build: " + note)


# The run stages that judge release-tag coverage; each takes it from _stage_tag_coverage only, which the
# self-test checks by reading this file's syntax tree.
TAG_COVERAGE_STAGES = ("run_audit", "run_pre_tag", "run_post_tag")


def _stage_tag_coverage(root, rows, pending=None):
    """release_tag_findings for a run stage: returns its findings and prints the disclosure line for each
    tag the pinned v1.0.5 exemption let through (_print_exempted). `pending` is passed through (pre-tag
    gives its candidate's version, so a tag the candidate's tag will displace is judged before tagging).

    What prints the line: this helper, for every tag the exemption lets through. A tag that is the in-flight
    release (the highest annotated tag above every row, with no pending version above it) is not exempted,
    so no line is printed for it. What the self-test proves: rows read this helper's stdout and the stdout
    of run_audit, run_pre_tag and run_post_tag on fixtures where the exemption applies, and a syntax-tree row
    requires each stage in TAG_COVERAGE_STAGES to call this helper once and never call release_tag_findings
    by name (an alias is not caught by that row, only by the stdout rows)."""
    exempted = []
    findings = release_tag_findings(root, rows, exempted, pending)
    _print_exempted(exempted)
    return findings


def run_audit(root):
    """Default AUDIT (2.6): validate whatever exists. Dormancy requires ZERO release TAGS AND ZERO rows
    (round-5 finding 2, spec 2.6/L324-329): each layer arms when its first tag OR row exists, so a zero-row
    tree that already carries a v<SemVer> tag is armed, and a lightweight or unrecorded tag is caught.

    The audited working tree is main between release cuts, so its manifest release-version may be the
    development form X.Y.Z-dev as well as a plain X.Y.Z. Every TAGGED tree the audit reads (through
    _validate_tag_row) stays strict: a tag never points at a -dev manifest."""
    try:
        # THE INVARIANT (round-6 finding 1): strict-validate the audited (working-tree) manifest BEFORE the
        # dormancy short-circuit, so a zero-row tree with a malformed manifest is exit 2, not a clean audit.
        # development_ok=True for THIS working-tree read only (main declares X.Y.Z-dev between cuts).
        load_strict_manifest(root, development_ok=True)
        rows = load_build_rows(root)
        tags = _all_release_tags(root)
        if not rows and not tags:
            for layer in ("tag-resolution", "genesis-uniqueness", "ordering", "chronology"):
                print("release-build: {} NOT APPLICABLE (zero release tags AND zero rows; arms at the "
                      "first tag or attestation row)".format(layer))
            print("release-build: qa-retrieval MAINTAINER-SIDE (runs under --pre-tag/--post-tag; the "
                  "private store is unreachable from CI, 2.2 residual)")
            return 0
        findings = []
        findings += ordering_findings([r["version"] for r in rows])
        findings += _stage_tag_coverage(root, rows)  # lightweight and missing-row tags
        genesis_flags = []
        for i, row in enumerate(rows):
            row_findings, is_genesis = _validate_tag_row(root, row, rows[:i])
            findings += row_findings
            genesis_flags.append(is_genesis)
        findings += genesis_findings(genesis_flags)
        # Chronology on the newest row (only when a row exists; a tree armed by a TAG but carrying ZERO rows
        # has no attestation row to compare, round-5 finding 2). The strict loader guarantees a present row's
        # timestamps are non-empty (finding 4), so this is a real comparison, never a vacuous clean.
        if rows:
            newest = rows[-1]
            findings += chronology_findings(newest["attestation-timestamps"],
                                            _tagger_epoch(root, newest["tag_object_sha"]))
        print("release-build: qa-retrieval MAINTAINER-SIDE (runs under --pre-tag/--post-tag; the "
              "private store is unreachable from CI, 2.2 residual)")
    except (GateError, OSError, UnicodeError) as exc:
        # A GateError, a stray filesystem OSError, or a stray decode error at a stage boundary is
        # cannot-evaluate, exit 2 (round-5 findings 3/4), never a crash-to-exit-1.
        print("error: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    return _report(findings, "audit")


def run_pre_tag(root, candidate_sha, qa_path, qa_sha256, first_pin, evidence):
    """--pre-tag CANDIDATE mode (2.6): reproduce against committed digests, QA retrieval/success/
    family-set, genesis declaration, prior-row validation. Never chronology (no tag yet).

    The candidate is a cut tree, so its manifest release-version must be the plain X.Y.Z: a development
    X.Y.Z-dev candidate manifest is exit 2 ("is a development version"), and a candidate changelog.toml
    that still carries [unreleased] is a finding (RELEASING step 1 folds it)."""
    try:
        # THE candidate is an IMMUTABLE COMMIT (round-6 finding 5): --candidate-sha must be a full lowercase
        # 40/64-hex object id that resolves to a commit object equal to itself, so a symbolic ref (HEAD), an
        # abbreviation, or a tag object is rejected exit 2 BEFORE any reproduction or QA read. All git reads
        # and the QA-object candidate binding then use this canonical commit id.
        if not _release_schema.OBJECTID_RE.fullmatch(candidate_sha):
            raise GateError("--candidate-sha {!r} is not a full lowercase 40/64-hex object id (a symbolic "
                            "ref, an abbreviation, or a tag name is rejected)".format(candidate_sha))
        if _rev_parse(root, candidate_sha + "^{commit}") != candidate_sha:
            raise GateError("--candidate-sha {!r} does not resolve to a commit object equal to itself (a "
                            "tag object or a non-commit is rejected)".format(candidate_sha))
        findings = []
        # STRICT-LOAD the candidate manifest AND releases record FIRST (round-7 close-out): no field is read,
        # and reproduction and QA do not run, before the candidate's records are strict-validated. The
        # candidate manifest is STRICT (no development_ok): a cut tree carries the plain X.Y.Z, so a -dev
        # candidate is exit 2 here.
        cand_manifest = load_strict_manifest(root, candidate_sha, "candidate " + MANIFEST_REL)
        cand_rows = _strict_releases(_show_toml(root, candidate_sha, RELEASES_REL),
                                     "candidate " + RELEASES_REL)
        # (round-8 #5) --pre-tag is the before-tag stage: reject an already-tagged candidate BEFORE trusting
        # the rest of the pre-tag flow (a tag that already peels to the candidate is a stage violation).
        findings += _already_tagged_findings(root, candidate_sha)
        # RELEASING step 1 folds changelog.toml [unreleased] into a new [[release]]; a candidate still
        # carrying the table was not cut.
        findings += _candidate_unreleased_findings(root, candidate_sha)
        findings += reproduce_gate(root, candidate_sha)
        qa_findings, _epochs = qa_layers(qa_path, qa_sha256, candidate_sha)
        findings += qa_findings
        is_genesis = cand_manifest.get("genesis") is True
        if is_genesis and cand_rows:
            findings.append("candidate declares genesis = true but its releases.toml is not header-only "
                            "(2.5)")
        # Validate the CANDIDATE's rows EXCLUSIVELY, never the ambient worktree (round-3 finding 2: the
        # candidate is the execution target, spec 2.6/L315; an ambient corrected row must not mask a bad
        # prior tag in the candidate). Ordering, predecessor completeness, tag resolution, and genesis
        # uniqueness all run over cand_rows.
        findings += ordering_findings([r["version"] for r in cand_rows])
        # Coverage as it will stand once the candidate's tag exists (pending): an existing tag that tag
        # will displace from the in-flight allowance (v1.0.5 over zero rows) has its pin checked and its
        # disclosure printed now, so a mismatched historical tag is refused before tagging, not after.
        pending = _parse(cand_manifest["release-version"])
        if pending is None:
            raise GateError("candidate {} release-version {!r} does not parse as X.Y.Z".format(
                MANIFEST_REL, cand_manifest["release-version"]))
        findings += _stage_tag_coverage(root, cand_rows, pending)
        cand_genesis_flags = []
        for i, row in enumerate(cand_rows):
            row_findings, g = _validate_tag_row(root, row, cand_rows[:i])
            findings += row_findings
            cand_genesis_flags.append(g)
        findings += genesis_findings(cand_genesis_flags)
        # The first-pin precondition is AUTO-REQUIRED for a genesis / default-switch candidate, whether or
        # not the operator passed --first-pin (round-4 finding 5; the GD-95 default switch IS the genesis
        # release, spec L1051). --first-pin forces it for a non-genesis candidate too.
        if first_pin or is_genesis:
            findings += _first_pin_findings(root, candidate_sha, evidence)
    except (GateError, OSError, UnicodeError) as exc:
        # A GateError, a stray filesystem OSError, or a stray decode error at a stage boundary is
        # cannot-evaluate, exit 2 (round-5 findings 3/4), never a crash-to-exit-1.
        print("error: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    return _report(findings, "pre-tag")


FIRST_PIN_EVIDENCE_KEYS = frozenset({"candidate-sha", "observed-measurement", "cap-bytes",
                                     "prefix-superset", "demonstration", "agents-sha256"})
FIRST_PIN_DEMO_KEYS = frozenset({"agents-sha256", "delivered-prefix-obligations",
                                 "floor-profile-obligations"})
CAP_BYTES = 32768  # the documented Codex default project_doc_max_bytes cap (VER-CORE-SPEC.md:1019)
# The ONLY demonstration path pre-tag accepts: the file tools/gen_first_pin_demo.py derives and CI drift-gates.
FIRST_PIN_DEMO_REL = ".aiqt/release/first-pin-demonstration.toml"


def _show_bytes(root, ref, path):
    """The raw bytes of `path` at `ref`, or None ONLY when the path is genuinely ABSENT from the tree
    (round-4 finding 7). The commit is resolved and the tree inspected SEPARATELY, so an infrastructure or
    resolution failure (an unresolvable ref, a git error) raises GateError -> exit 2 rather than being
    conflated with an absent path and downgraded to a content finding. Never decodes."""
    _rev_parse(root, ref + "^{commit}")   # resolution failure -> GateError (cannot-evaluate)
    ls = _git(root, ["ls-tree", "-r", "-z", "--name-only", ref, "--", path])
    if ls.returncode != 0:
        raise GateError("git ls-tree {}:{} failed ({})".format(ref, path, _git_err(ls)))
    if not ls.stdout.replace(b"\x00", b"").strip():
        return None   # the ref resolves and the tree lists cleanly, but this path is absent
    proc = _git(root, ["show", "{}:{}".format(ref, path)], binary=True)
    if proc.returncode != 0:
        raise GateError("git show {}:{} failed after ls-tree confirmed the path is present".format(
            ref, path))
    return proc.stdout


def _demo_superset_findings(demo, agents_sha, ref):
    """Recompute the referenced prefix-superset demonstration (round-3 finding 5): its schema, its binding
    to the candidate AGENTS.md digest, and that the floor profile is actually a SUPERSET of the delivered
    default-capped prefix obligations. The demonstration artifact (schema a [VERIFY] defined here) is a
    TOML file carrying agents-sha256 plus the two obligation lists, so the superset is machine-checkable
    offline rather than trusted as a boolean."""
    findings = []
    if set(demo) != FIRST_PIN_DEMO_KEYS:
        findings.append("first-pin: demonstration {} keys are not exactly {}".format(
            ref, sorted(FIRST_PIN_DEMO_KEYS)))
    if demo.get("agents-sha256") != agents_sha:
        findings.append("first-pin: demonstration {} agents-sha256 is not bound to the candidate "
                        "AGENTS.md digest".format(ref))
    delivered, floor = demo.get("delivered-prefix-obligations"), demo.get("floor-profile-obligations")
    if not isinstance(delivered, list) or not delivered or not all(isinstance(x, str) for x in delivered):
        findings.append("first-pin: demonstration {} delivered-prefix-obligations must be a non-empty list "
                        "of strings".format(ref))
    elif not isinstance(floor, list) or not all(isinstance(x, str) for x in floor):
        findings.append("first-pin: demonstration {} floor-profile-obligations must be a list of "
                        "strings".format(ref))
    elif not set(delivered) <= set(floor):
        findings.append("first-pin: demonstration {} floor profile is NOT a superset of the delivered "
                        "prefix; missing {}".format(ref, sorted(set(delivered) - set(floor))[:5]))
    return findings


def _first_pin_evidence_findings(root, candidate_sha, evidence):
    """Validate the --first-pin EVIDENCE artifact and BIND it to the candidate's AGENTS.md (round-3 finding
    5; 2.1/6.6/VER-CORE-SPEC.md:1034), not merely its syntax. --evidence is REQUIRED in --first-pin mode.
    The artifact carries EXACTLY FIRST_PIN_EVIDENCE_KEYS. AGENTS.md is retrieved FROM the candidate commit
    and its digest and byte count RECOMPUTED: agents-sha256 must equal the recomputed digest;
    observed-measurement must equal the recomputed byte count; cap-bytes must be the documented default
    (CAP_BYTES); the recomputed size must exceed the cap; prefix-superset must be a real boolean true; and
    the demonstration reference must be EXACTLY FIRST_PIN_DEMO_REL (any other path is a finding), resolve
    in the candidate tree, and have its superset RECOMPUTED via _demo_superset_findings. An
    unreadable/unparseable evidence artifact, an AGENTS.md not retrievable from the candidate, or a
    demonstration that resolves but is not offline-evaluable (does not parse) is exit 2.
    DISCLOSED RESIDUAL (disclose-guard-residuals): the obligation lists in FIRST_PIN_DEMO_REL are DERIVED by
    tools/gen_first_pin_demo.py from the AGENTS.md bytes and rule corpus of the tree it runs on, and its
    --check drift gate fails when the committed file differs from a fresh derivation. Pre-tag itself does
    not re-run that derivation on the candidate: it checks the path, the key set, the digest binding and the
    superset, and takes the obligation lists inside the committed file as authored. URL reachability is not
    tested offline."""
    if evidence is None:
        return ["first-pin: --evidence is REQUIRED in --first-pin mode (the first-pin precondition is owed "
                "delivered evidence, not asserted; L1034)"]
    # lstat first (round-5 finding 5): ONLY a genuine FileNotFoundError (no such path entry) establishes
    # absence, a finding. A path that exists but is a SYMLINK (including a loop), a non-regular file, or is
    # otherwise unusable is cannot-evaluate -> GateError exit 2, never a "does not exist" finding.
    ev_path = Path(evidence)
    try:
        st = os.lstat(ev_path)
    except FileNotFoundError:
        return ["first-pin: the named evidence artifact {} does not exist".format(evidence)]
    except OSError as exc:
        raise GateError("first-pin: cannot stat the evidence artifact {} ({}); fail-closed".format(
            evidence, exc))
    if not stat.S_ISREG(st.st_mode):
        raise GateError("first-pin: the evidence artifact {} is not a regular file (a symlink or special "
                        "entry); fail-closed".format(evidence))
    try:
        raw = ev_path.read_bytes()
    except OSError as exc:
        raise GateError("first-pin: evidence artifact {} is unreadable ({}); fail-closed".format(
            evidence, exc))
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    # ValueError and RecursionError too: tomllib raises a BARE ValueError (not TOMLDecodeError) on an
    # integer literal past CPython's 4300-digit int-string limit, and a RecursionError (a RuntimeError)
    # on a deeply nested array or inline table (F-TOML-BARE-VALUEERROR-CLASS).
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        raise GateError("first-pin: evidence artifact {} does not parse ({}); fail-closed".format(
            evidence, exc))
    agents = _show_bytes(root, candidate_sha, "AGENTS.md")
    if agents is None:
        raise GateError("first-pin: AGENTS.md is not retrievable from the candidate {}; the first-pin "
                        "precondition cannot be bound (exit 2)".format(candidate_sha))
    actual_sha, actual_len = hashlib.sha256(agents).hexdigest(), len(agents)
    findings = []
    extra, missing = set(data) - FIRST_PIN_EVIDENCE_KEYS, FIRST_PIN_EVIDENCE_KEYS - set(data)
    if extra or missing:
        findings.append("first-pin: evidence keys are not exactly {} (unexpected {}, missing {})".format(
            sorted(FIRST_PIN_EVIDENCE_KEYS), sorted(extra), sorted(missing)))
    if data.get("candidate-sha") != candidate_sha:
        findings.append("first-pin: evidence candidate-sha {!r} is not bound to the candidate commit "
                        "{!r}".format(data.get("candidate-sha"), candidate_sha))
    dg = data.get("agents-sha256")
    if not isinstance(dg, str) or not _release_schema.HEX64_RE.fullmatch(dg):
        findings.append("first-pin: evidence agents-sha256 is not a 64-hex digest")
    elif dg != actual_sha:
        findings.append("first-pin: evidence agents-sha256 does not match the candidate's recomputed "
                        "AGENTS.md digest")
    meas, cap = data.get("observed-measurement"), data.get("cap-bytes")
    if not isinstance(meas, int) or isinstance(meas, bool):
        findings.append("first-pin: observed-measurement must be an integer")
    elif meas != actual_len:
        findings.append("first-pin: observed-measurement {} != the candidate AGENTS.md byte count {} "
                        "(the measurement must be recomputed, not asserted)".format(meas, actual_len))
    if cap != CAP_BYTES:
        findings.append("first-pin: cap-bytes must be the documented default cap {} (L1019), not {!r}".format(
            CAP_BYTES, cap))
    if actual_len <= CAP_BYTES:
        findings.append("first-pin: the candidate AGENTS.md is {} bytes and does not exceed the default cap "
                        "{} (the compatibility-contract premise, L1028)".format(actual_len, CAP_BYTES))
    if data.get("prefix-superset") is not True:
        findings.append("first-pin: prefix-superset must be true (the delivered-prefix-superset "
                        "demonstration must succeed, L1029)")
    demo_ref = data.get("demonstration")
    if not isinstance(demo_ref, str) or not demo_ref:
        findings.append("first-pin: demonstration must be a non-empty reference")
    else:
        if demo_ref != FIRST_PIN_DEMO_REL:
            # Fail closed: only the generated, drift-gated file is a derived demonstration. The referenced
            # file is still evaluated below so every defect is reported in one run.
            findings.append("first-pin: demonstration must be the generated {} (tools/gen_first_pin_demo.py), "
                            "not {!r}".format(FIRST_PIN_DEMO_REL, demo_ref))
        demo_bytes = _show_bytes(root, candidate_sha, demo_ref)
        if demo_bytes is None:
            findings.append("first-pin: the demonstration reference {} does not resolve in the candidate "
                            "tree".format(demo_ref))
        else:
            try:
                demo = tomllib.loads(demo_bytes.decode("utf-8"))
            # ValueError and RecursionError too: tomllib raises a BARE ValueError (not TOMLDecodeError) on an
            # integer literal past CPython's 4300-digit int-string limit, and a RecursionError (a RuntimeError)
            # on a deeply nested array or inline table (F-TOML-BARE-VALUEERROR-CLASS).
            except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError):
                raise GateError("first-pin: the demonstration {} resolves but is not offline-evaluable "
                                "(does not parse); adopter-owned evidence that cannot be evaluated is "
                                "exit 2".format(demo_ref))
            findings += _demo_superset_findings(demo, actual_sha, demo_ref)
    return findings


def _first_pin_findings(root, candidate_sha, evidence):
    """--first-pin (2.1/6.6): the step-1 freeze holds in the candidate (check_clauses --genesis passes) AND
    the delivered prefix-superset EVIDENCE is present, valid, and BOUND to the candidate's AGENTS.md
    (round-3 finding 5). The candidate is materialized from RAW blob bytes (round-4 finding 1: no worktree
    checkout, so no smudge/clean filter can restore old bytes), and a check_clauses child exit 2 or a launch
    failure is cannot-evaluate -> GateError exit 2 (round-4 finding 4), never downgraded to a finding."""
    findings = list(_first_pin_evidence_findings(root, candidate_sha, evidence))
    try:
        tmp = Path(tempfile.mkdtemp(prefix="aiqt-release-firstpin-"))
        co = tmp / "co"
        co.mkdir()
    except OSError as exc:
        raise GateError("first-pin: cannot create a temporary directory ({}); fail-closed".format(exc))
    try:
        try:
            _release_schema.materialize_tree_raw(root, candidate_sha, co)
        except SchemaError as exc:
            raise GateError("cannot materialize the candidate for first-pin: {}".format(exc))
        try:
            # BYTES capture (round-5 finding 3): a check_clauses child emitting invalid UTF-8 must not crash.
            r = subprocess.run(["python3", "tools/check_clauses.py", "--genesis", "--root", str(co)],
                               cwd=str(co), capture_output=True)
        except OSError as exc:
            raise GateError("first-pin: cannot launch check_clauses.py ({}); fail-closed".format(exc))
        if r.returncode < 0 or r.returncode > 1:
            diag = (r.stderr or r.stdout).decode("utf-8", "replace").strip()[:300]
            raise GateError("first-pin: check_clauses.py --genesis could not evaluate the candidate "
                            "(rc={}): {}".format(r.returncode, diag))
        if r.returncode == 1:
            findings.append("first-pin: check_clauses.py --genesis fails in the candidate (rc=1); the "
                            "step-1 freeze is not clean")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return findings


def run_post_tag(root, attestation_commit, qa_path):
    """--post-tag ARMED mode (2.6): tag resolution, STRICT full-row validation, the 2.4 ordering
    assertions, the 2.2 chronology layer, AND (QA #8) retrieval + re-hash + family validation of the
    newest row's attestation QA object, against the proposed attestation commit (default HEAD). Required
    pre-merge check on the attestation-commit branch (2.1 step 6). The newest row MUST be fully attested
    (qa-sha256, qa-store-path, attestation-timestamps present) and --qa-path MUST resolve the QA object:
    the armed gate never certifies a release without retrieving and re-hashing its recorded QA evidence,
    and it never defaults a missing field to clean."""
    try:
        # Resolve the attestation commit to ONE immutable commit OID and read everything through it (round-7
        # finding 5): a moved ref cannot create a split view between the manifest read and the releases read.
        # An explicit --attestation-commit MUST be a full commit OID (a symbolic ref, a tag, a tree, or an
        # abbreviation is rejected); the HEAD default is resolved once to its commit OID.
        if attestation_commit is not None:
            if not _release_schema.OBJECTID_RE.fullmatch(attestation_commit) \
                    or _rev_parse(root, attestation_commit + "^{commit}") != attestation_commit:
                raise GateError("--attestation-commit {!r} must be a full commit OID (a symbolic ref, a "
                                "tag, a tree, or an abbreviation is rejected)".format(attestation_commit))
            commit_oid = attestation_commit
        else:
            commit_oid = _rev_parse(root, "HEAD^{commit}")
        # (round-4 finding 8) PRE-FLIGHT: shape-check all four required attestation artifacts BEFORE
        # any is parsed. manifest.toml and releases.toml are parsed early (load_strict_manifest /
        # _show_toml, just below) before the attestation-delta short-circuit, so a
        # symlink/gitlink/delete/file-to-tree tamper on either would make that early parse RAISE and
        # be reclassified to cannot-evaluate (exit 2), hiding the exit-1 content finding. A shape
        # finding here is conclusive: report it and return 1 before the parse. Only a genuine
        # git-inspection failure inside the check is cannot-evaluate (exit 2).
        shape_findings = _attestation_shape_findings(root, commit_oid)
        if shape_findings:
            return _report(shape_findings, "post-tag")
        # THE INVARIANT: strict-validate the attestation-commit manifest before any verdict. STRICT (no
        # development_ok): the attestation commit carries the tagged plain X.Y.Z, never X.Y.Z-dev.
        load_strict_manifest(root, commit_oid, "attestation " + MANIFEST_REL)
        releases = _show_toml(root, commit_oid, RELEASES_REL)
        # Re-validate through the ONE shared strict validator, exactly as the working-tree loader: every
        # present row is a complete attestation record, so post-tag gets the full schema, not just anchor
        # fields (finding 4). A newest row missing qa-sha256/qa-store-path/attestation-timestamps is now
        # exit 2 here, never a default-to-clean.
        norm = _strict_releases(releases, "attestation " + RELEASES_REL)
        if not norm:
            raise GateError("--post-tag: the proposed attestation commit {} has no release rows to "
                            "validate".format(commit_oid))
        findings = ordering_findings([r["version"] for r in norm])
        findings += _stage_tag_coverage(root, norm)  # lightweight and missing-row tags
        genesis_flags = []
        for i, row in enumerate(norm):
            row_findings, is_genesis = _validate_tag_row(root, row, norm[:i])
            findings += row_findings
            genesis_flags.append(is_genesis)
        findings += genesis_findings(genesis_flags)
        newest = norm[-1]
        # Retrieve, re-hash, and validate the recorded QA object against the newest candidate commit, and
        # derive the chronology from the RETRIEVED object (finding 6): the retrieved timestamps are compared
        # against the tagger date, and the row's timestamp list MUST EQUAL the retrieved timestamps, so an
        # early row timestamp cannot forge chronology over a QA object whose real timestamps postdate the tag.
        if qa_path is None:
            raise GateError("--post-tag requires --qa-path to retrieve and re-hash the newest row's "
                            "attestation QA object; the armed gate never certifies without it")
        qa_findings, epochs = qa_layers(qa_path, newest["qa-sha256"], newest["commit_sha"])
        findings += qa_findings
        findings += chronology_findings(epochs, _tagger_epoch(root, newest["tag_object_sha"]))
        # The row's timestamp list must EQUAL the NORMALIZED (sorted, de-duplicated) timestamps retrieved
        # from the hashed QA object, so an early row timestamp cannot forge chronology over a QA object
        # whose real timestamps postdate the tag (round-2 finding 6).
        if sorted(set(newest["attestation-timestamps"])) != sorted(set(epochs)):
            findings.append("newest release row attestation-timestamps {} do not equal the normalized "
                            "timestamps {} retrieved from the hashed QA object (no forging; finding 6)"
                            .format(sorted(set(newest["attestation-timestamps"])), sorted(set(epochs))))
        # (round-8 #4) ATTESTATION-COMMIT ANCESTRY + SCOPE: the proposed attestation commit must DESCEND from
        # the tagged candidate (the newest row's commit_sha), and its tree delta from that candidate must be
        # confined to the appended row plus the regenerated branch-integrity artifacts. The prefix-plus-one
        # append is enforced by the per-row #3 check (the tagged prefix) plus this single-descendant delta.
        candidate = newest["commit_sha"]
        anc = _git(root, ["merge-base", "--is-ancestor", candidate, commit_oid])
        if anc.returncode not in (0, 1):
            raise GateError("cannot determine ancestry between the tagged candidate {} and the attestation "
                            "commit {} ({})".format(candidate, commit_oid, _git_err(anc)))
        if anc.returncode != 0:
            findings.append("attestation commit {} does not descend from the tagged candidate {} (an "
                            "unrelated or orphan commit is not a valid attestation commit, 2.1 step 6)"
                            .format(commit_oid, candidate))
        else:
            findings += _attestation_delta_findings(root, candidate, commit_oid)
        # (round-11 finding 7) EXIT-CODE PRECEDENCE: a conclusive STRUCTURAL finding (a failed ancestry
        # check, or an attestation-delta finding such as a mode/type/scope tamper) is a definite CONTENT
        # finding (exit 1) and is reported BEFORE _recompute_branch_integrity materializes the tree. A
        # symlink (120000), gitlink (160000), delete (000000), or file-to-tree change on an allowed path
        # makes materialization RAISE (a symlink/gitlink is rejected at materialize; gen_manifest --check
        # cannot evaluate a deleted/replaced artifact), which the outer handler would otherwise reclassify
        # to cannot-evaluate (exit 2), OVERRIDING the content finding the delta already produced. Any
        # finding accrued to this point is conclusive, so short-circuit to exit 1; ONLY a within-scope,
        # canonical-100644 delta (no findings yet) proceeds to the recompute, where a byte-level artifact
        # tamper still yields exit 1 (gen_manifest mismatch) and a tree un-evaluable for some OTHER reason
        # yields exit 2.
        if findings:
            return _report(findings, "post-tag")
        # (round-8 #2) RECOMPUTE the regenerated branch-integrity artifacts on the attestation commit: a
        # tampered manifest/root/snippet is rejected, not merely schema-validated.
        findings += _recompute_branch_integrity(root, commit_oid)
    except (GateError, OSError, UnicodeError) as exc:
        # A GateError, a stray filesystem OSError, or a stray decode error at a stage boundary is
        # cannot-evaluate, exit 2 (round-5 findings 3/4), never a crash-to-exit-1.
        print("error: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    return _report(findings, "post-tag")


def _report(findings, stage):
    if findings:
        print("FAIL: {} release-build finding(s) [{}]".format(len(findings), stage))
        for f in findings:
            print("  " + f)
        return 1
    print("PASS: release-build [{}] clean".format(stage))
    return 0


# --- self-test --------------------------------------------------------------------------------------
# Pure predicate cases (success, family-set, chronology, genesis uniqueness, ordering, QA-object
# validation) always run. The git-level cases build a throwaway repo with annotated and lightweight
# tags and are skipped with a printed note (never a false pass) where git or a tempdir is unavailable.

def _run_audit_quiet(root):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return run_audit(root)


def _run_post_tag_quiet(root, attestation_commit, qa_path):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return run_post_tag(root, attestation_commit, qa_path)


def _run_pre_tag_quiet(root, candidate_sha, qa_path, qa_sha256, first_pin, evidence):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return run_pre_tag(root, candidate_sha, qa_path, qa_sha256, first_pin, evidence)


def _run_post_tag_captured(root, attestation_commit, qa_path):
    """run_post_tag with its output captured: returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = run_post_tag(root, attestation_commit, qa_path)
    return rc, out.getvalue(), err.getvalue()


def _with_exemption_pin(pin, run):
    """Return run() with UNRECORDED_TAG_EXEMPTION swapped to `pin` (a fixture's ids), restoring the shipped
    pin afterwards, so a stage can be driven over a fixture tag the exemption lets through."""
    global UNRECORDED_TAG_EXEMPTION
    shipped = UNRECORDED_TAG_EXEMPTION
    UNRECORDED_TAG_EXEMPTION = pin
    try:
        return run()
    finally:
        UNRECORDED_TAG_EXEMPTION = shipped


def _disclosure_lines(stdout, tag):
    """The lines of a stage's stdout that disclose `tag` as let through by the pinned exemption."""
    want = "release-build: tag-coverage EXEMPT {} ".format(tag)
    return [ln for ln in stdout.splitlines() if ln.startswith(want)]


def _run_pre_tag_captured(root, candidate_sha, qa_path, qa_sha256, first_pin, evidence):
    """run_pre_tag with its output captured: returns (exit code, stdout, stderr), so a case can require
    the finding or refusal it tests rather than an exit code another rule could also produce."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = run_pre_tag(root, candidate_sha, qa_path, qa_sha256, first_pin, evidence)
    return rc, out.getvalue(), err.getvalue()


def _unrecorded_tag_exemption_cases(tmp, init, write_records, commit):
    """Self-test rows for the PINNED v1.0.5 exemption (maintainer ruling of 2026-12-07), built with the
    self-test's own fixture helpers (init, write_records, commit) in a real repo: annotated v1.0.5 and v1.1.1
    over zero rows, then an unrecorded annotated v1.0.4. A fixture cannot reproduce the shipped ids, so each
    row swaps the fixture's ids into UNRECORDED_TAG_EXEMPTION (restored afterwards) and drives the real
    release_tag_findings and run_audit. Returns the failures (an empty list when every row holds)."""
    global UNRECORDED_TAG_EXEMPTION
    failures = []
    shipped = UNRECORDED_TAG_EXEMPTION
    if shipped != ("v1.0.5", "beb339d709dba3bc8d7648de15614d72b4be29f9",
                   "c5d77b086040228b11afa33e147ee209d5203919"):
        failures.append("v1.0.5 exemption: the shipped pin {!r} is not exactly v1.0.5 at tag object "
                        "beb339d709dba3bc8d7648de15614d72b4be29f9 and commit "
                        "c5d77b086040228b11afa33e147ee209d5203919 (ruling of 2026-12-07)".format(shipped))
    ex = tmp / "v105exempt"
    init(ex)
    write_records(ex, "format-version = 1\n")
    commit(ex, "first tree")
    (ex / "second.txt").write_text("second\n", encoding="utf-8")
    commit(ex, "second tree")
    tag_env = {"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()}

    def _tag(name, target):
        subprocess.run(["git", "-C", str(ex), "tag", "-a", name, "-m", name, target],
                       check=True, capture_output=True, text=True, env=tag_env)

    def _id(ref):
        return subprocess.run(["git", "-C", str(ex), "rev-parse", ref],
                              check=True, capture_output=True, text=True).stdout.strip()

    first, second = _id("HEAD~1"), _id("HEAD")
    _tag("v1.0.5", second)
    missing_105 = "release 1.0.5 is tagged (v1.0.5) but has no attestation row"
    missing_104 = "release 1.0.4 is tagged (v1.0.4) but has no attestation row"
    # Pre-tag over zero rows while v1.0.5 is the only tag (the 1.1.1 cut before tagging): without a pending
    # version v1.0.5 is the in-flight release, so no pin check runs. With the candidate's version pending
    # (as run_pre_tag passes it) the pin IS checked before tagging: a mismatched tag object id is the
    # missing-row finding and the matching ids are exempt with one disclosure line.
    t105_only = _id("refs/tags/v1.0.5")
    for label, pin, wanted in (("matching ids", ("v1.0.5", t105_only, second), None),
                               ("different tag object id", ("v1.0.5", "0" * 40, second), missing_105),
                               ("different commit", ("v1.0.5", t105_only, first), missing_105)):
        exempted = []
        found = _with_exemption_pin(pin, lambda: release_tag_findings(ex, [], exempted, (1, 1, 1)))
        if wanted is None:
            bad = found or len(exempted) != 1 or "tag-coverage EXEMPT v1.0.5" not in exempted[0]
        else:
            bad = len(found) != 1 or wanted not in found[0] or exempted
        if bad:
            failures.append("v1.0.5 exemption (pre-tag pending 1.1.1, zero rows, {}): expected {}, got {!r} "
                            "and {!r}".format(label, "no finding and one disclosure" if wanted is None
                                              else "exactly the finding {!r}".format(wanted), found, exempted))
    _tag("v1.1.1", second)
    t105, t111 = _id("refs/tags/v1.0.5"), _id("refs/tags/v1.1.1")

    def _run(pin, rows):
        global UNRECORDED_TAG_EXEMPTION
        UNRECORDED_TAG_EXEMPTION = pin
        try:
            exempted = []
            found = release_tag_findings(ex, rows, exempted)
            return found, exempted, _run_audit_quiet(ex)
        finally:
            UNRECORDED_TAG_EXEMPTION = shipped

    def _refused_only(label, found, audit_rc, wanted):
        if len(found) != 1 or wanted not in found[0] or audit_rc != 1:
            failures.append("v1.0.5 exemption ({}): expected exactly the finding {!r} and an audit exit 1, "
                            "got {!r} and exit {}".format(label, wanted, found, audit_rc))

    # Control: with no exemption the tag below v1.1.1 is the existing missing-row refusal.
    found, _ex, rc = _run(None, [])
    _refused_only("no exemption", found, rc, missing_105)
    # v1.0.5 with BOTH its tag object id and its commit equal to the pin passes, disclosed, before and after
    # the v1.1.1 row exists (the window between the tag and the attestation row, and the attested state).
    good = ("v1.0.5", t105, second)
    for rows in ([], [{"version": "1.1.1"}]):
        found, exempted, _rc = _run(good, rows)
        if found or len(exempted) != 1 or "tag-coverage EXEMPT v1.0.5" not in exempted[0] \
                or t105 not in exempted[0]:
            failures.append("v1.0.5 exemption (both ids match, rows {!r}): expected no finding and one "
                            "disclosure, got {!r} and {!r}".format(rows, found, exempted))
    found, _ex, rc = _run(good, [])
    if found or rc != 0:
        failures.append("v1.0.5 exemption (both ids match): expected a clean audit exit 0, got {!r} and exit "
                        "{}".format(found, rc))
    # Every stage prints the disclosure line for the exempt tag, never passing it silently: the stage
    # helper prints it (its stdout is read here, for zero rows and for the v1.1.1 row), the audit's own
    # stdout carries it (read here), run_pre_tag's and run_post_tag's own stdout carry it (read in the
    # archive-backed genesis-candidate and attestation-commit cases of the self-test), and each stage in
    # TAG_COVERAGE_STAGES calls that helper once and never calls release_tag_findings by name (read from
    # this file's syntax tree).
    disclosure = "release-build: tag-coverage EXEMPT v1.0.5"
    UNRECORDED_TAG_EXEMPTION = good
    try:
        for rows in ([], [{"version": "1.1.1"}]):
            helper_out = io.StringIO()
            with redirect_stdout(helper_out):
                helper_found = _stage_tag_coverage(ex, rows)
            helper_lines = [ln for ln in helper_out.getvalue().splitlines() if ln.startswith(disclosure)]
            if helper_found or len(helper_lines) != 1 or t105 not in helper_lines[0]:
                failures.append("v1.0.5 exemption (stage helper, rows {!r}): expected no finding and exactly one "
                                "printed line starting {!r} naming {}, got {!r} and {!r}".format(
                                    rows, disclosure, t105, helper_found, helper_out.getvalue()))
        audit_out = io.StringIO()
        with redirect_stdout(audit_out), redirect_stderr(io.StringIO()):
            audit_rc = run_audit(ex)
    finally:
        UNRECORDED_TAG_EXEMPTION = shipped
    audit_lines = [ln for ln in audit_out.getvalue().splitlines() if ln.startswith(disclosure)]
    if audit_rc != 0 or len(audit_lines) != 1 or t105 not in audit_lines[0]:
        failures.append("v1.0.5 exemption (audit stdout): expected exit 0 and exactly one line starting {!r} "
                        "naming {}, got exit {} and {!r}".format(disclosure, t105, audit_rc, audit_out.getvalue()))
    import ast  # noqa: PLC0415  read-only, for the stage structure row
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    stage_defs = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    for stage in TAG_COVERAGE_STAGES + ("_stage_tag_coverage",):
        node = stage_defs.get(stage)
        called = [c.func.id for c in ast.walk(node) if isinstance(c, ast.Call)
                  and isinstance(c.func, ast.Name)] if node is not None else []
        if stage == "_stage_tag_coverage":
            ok = called.count("release_tag_findings") == 1 and called.count("_print_exempted") == 1
        else:
            ok = called.count("_stage_tag_coverage") == 1 and "release_tag_findings" not in called
        if not ok:
            failures.append("v1.0.5 exemption (stage structure): {} must {} (calls {!r})".format(
                stage, "call release_tag_findings and _print_exempted once each"
                if stage == "_stage_tag_coverage" else
                "take tag coverage from _stage_tag_coverage once and never call release_tag_findings itself",
                sorted(set(called))))
    # A different tag object id (v1.1.1's real tag object) with the right commit is refused.
    found, _ex, rc = _run(("v1.0.5", t111, second), [])
    _refused_only("different tag object id", found, rc, missing_105)
    # The right tag object id with a different commit (the fixture's first commit) is refused.
    found, _ex, rc = _run(("v1.0.5", t105, first), [])
    _refused_only("different commit", found, rc, missing_105)
    # The shipped pin names the real repository's ids, so this fixture's v1.0.5 (other ids) is refused.
    found, _ex, rc = _run(shipped, [])
    _refused_only("shipped pin over other ids", found, rc, missing_105)
    # Another tag with no row stays refused while the exemption lets v1.0.5 through, and the pin's
    # ids alone never exempt another tag name (v1.0.4's own ids under the v1.0.5 name).
    _tag("v1.0.4", first)
    t104 = _id("refs/tags/v1.0.4")
    found, _ex, rc = _run(good, [])
    _refused_only("another tag with no row", found, rc, missing_104)
    found, _ex, rc = _run(("v1.0.5", t104, first), [])
    if len(found) != 2 or not any(missing_104 in f for f in found) \
            or not any(missing_105 in f for f in found) or rc != 1:
        failures.append("v1.0.5 exemption (v1.0.4's ids under the v1.0.5 name): expected both v1.0.4 and "
                        "v1.0.5 refused and an audit exit 1, got {!r} and exit {}".format(found, rc))
    return failures


# Self-test fixture legs: (name, observed-model) pairs. _FIXTURE_LEGS, the clean default, is two vendors
# (a third is accepted, never required); _THIRD_LEG and _FOURTH_LEG are a third and a fourth vendor, used by
# the rows that show a third and a fourth family are accepted. These model ids are labelled hypotheticals
# made up for these fixtures, not records of any real run.
_FIXTURE_LEGS = (("claude", "claude-fixture-model"), ("codex", "gpt-fixture-model"))
_THIRD_LEG = ("gemini", "gemini-fixture-model")
_FOURTH_LEG = ("other", "qwen4-fixture-model")
# Some observed-model ids the dispatch harness has recorded (as of 2026-12-23), as its worker status lines
# spell them (the model= field), each with the vendor it must map to. They are real ids, not hypotheticals:
# the closed map must not reject any id listed in _HARNESS_MODEL_IDS. A recorded id whose route names one
# vendor and whose model id names another stays refused. One such recorded id is in _HARNESS_REFUSED_IDS.
_HARNESS_REFUSED_IDS = ("deepseek/qwen4-35b-a3b-bf16",)
_HARNESS_MODEL_IDS = (
    ("qwen/qwen4-max", "qwen"),
    ("anthropic/claude-opus-5.5", "anthropic"), ("claude-fable-5", "anthropic"),
    ("claude-fable-5-2", "anthropic"), ("claude-opus-5-5", "anthropic"), ("claude-sonnet-5", "anthropic"),
    ("gemini-3.1-pro-high", "google"), ("gemini-3.1-pro-preview", "google"),
    ("gemini-3.7-flash-high", "google"), ("gemini-3.8-flash-high", "google"),
    ("gemini-3.8-flash-medium", "google"), ("gemini-4-argon-high", "google"),
    ("gemini-4-carbon-high", "google"), ("gemini-4-carbon-medium", "google"),
    ("google/gemini-4-carbon", "google"), ("gpt-6-astra", "openai"), ("gpt-6-sol", "openai"),
    ("openai/gpt-6.2-sol", "openai"))


def _vendor_map_overlaps(rows):
    """The pairs of (vendor, route prefix, bare prefix) rows of different vendors where any prefix of the
    one, bare or route, starts with any prefix, bare or route, of the other (empty when none)."""
    found = []
    for vendor, route, bare in rows:
        for other, other_route, other_bare in rows:
            if vendor != other and any(p.startswith(q) for p in (route, bare) for q in (other_route, other_bare)):
                found.append(((vendor, route, bare), (other, other_route, other_bare)))
    return found


def _clean_legs(legs=_FIXTURE_LEGS):
    """Clean [[family]] tables, one per (name, observed-model) pair."""
    return [{"name": n, "observed-model": m, "finished-signal": True, "verdict": "PASS",
             "unresolved-blockers": 0, "timestamps-utc": [5]} for n, m in legs]


def _family_set_cases():
    """The family-set rows of the self-test (the family set counted by vendor), returned as failure
    strings: the set passes for two, three and four distinct vendors, each leg passing, and each refusal is
    red with its own finding text (for an observed-model refusal, the only observed-model finding of that
    leg). They sit in one function so each refusal can be shown failing with its own code removed."""
    failures = []

    def has(findings, text):
        return any(text in f for f in findings)

    def model_findings(findings, who):
        return [f for f in findings if f.startswith("family {}: observed-model".format(who))]

    three = _FIXTURE_LEGS + (_THIRD_LEG,)
    four = three + (_FOURTH_LEG,)
    # GREEN: two distinct vendors (any two), three and four distinct vendors (a third and a fourth family
    # are accepted, never required), and matched route-prefixed ids, the real header ids among them.
    for label, legs in (
            ("two distinct vendors", _FIXTURE_LEGS),
            ("two distinct vendors (anthropic and google)", (_FIXTURE_LEGS[0], _THIRD_LEG)),
            ("three distinct vendors", three),
            ("four distinct vendors", four),
            ("matched route-prefixed observed models", (("a", "anthropic/claude-fixture-model"),
                                                        ("b", "openai/gpt-fixture-model"))),
            ("a matched google route", (("a", "claude-fixture-model"),
                                        ("c", "google/gemini-fixture-model"))),
            ("the real header ids", (("claude", "anthropic/claude-opus-5.5"),
                                     ("codex", "openai/gpt-6.2-sol")))):
        got = success_findings(_clean_legs(legs))
        if got:
            failures.append("family set: {} expected no finding, got {}".format(label, got))
    # GREEN: name is a label only, so a leg whose label names another family still counts by its vendor.
    got = success_findings(_clean_legs((("gemini", "claude-fixture-model"), ("claude", "gpt-fixture-model"))))
    if got:
        failures.append("family set: labels that name other families expected no finding (name is a label "
                        "only), got {}".format(got))
    # GREEN: a name no family uses, on a leg whose observed-model is known, still counts by its vendor.
    got = success_findings(_clean_legs((("unlisted-label", "claude-fixture-model"), _FIXTURE_LEGS[1])))
    if got:
        failures.append("family set: an unknown name with a known observed-model expected no finding (name "
                        "is a label only), got {}".format(got))
    # The closed map, row by row: matched route/model pairs map, and every mismatched pair (a route prefix
    # followed by another vendor's model id, or by no model id of its own vendor) maps to none. The real
    # header ids anthropic/claude-opus-5.5 and openai/gpt-6.2-sol map; the same ids behind another
    # vendor's route do not. Then ids that must not map at all (unknown prefix, upper case anywhere, a model
    # id that does not start with a letter or digit, stray whitespace, a non-string).
    for model, want in (("claude-x", "anthropic"), ("gpt-x", "openai"), ("gemini-x", "google"),
                        ("anthropic/claude-x", "anthropic"), ("openai/gpt-x", "openai"),
                        ("google/gemini-x", "google"),
                        ("anthropic/claude-opus-5.5", "anthropic"), ("openai/gpt-6.2-sol", "openai"),
                        ("anthropic/gpt-x", None), ("anthropic/gemini-x", None), ("anthropic/x", None),
                        ("anthropic/llama-x", None), ("openai/claude-x", None), ("openai/gemini-x", None),
                        ("openai/x", None), ("google/claude-x", None), ("google/gpt-x", None),
                        ("google/x", None), ("openai/claude-opus-5.5", None),
                        ("google/claude-opus-5.5", None), ("anthropic/gpt-6.2-sol", None),
                        ("anthropic/anthropic/claude-x", None), ("anthropic/claude-", None),
                        ("llama-x", None), ("Claude-x", None), ("claude-X", None), ("gpt-OPUS", None),
                        ("anthropic/claude-X", None), ("claude-", None), ("openai/", None),
                        ("claude--", None), ("claude-.x", None), ("claude-x\n", None), (" claude-x", None),
                        (5, None), (None, None),
                        # The qwen row: its ids map bare and routed; behind another vendor's route, another
                        # vendor's id behind its route, its label or its prefix alone, its route alone and
                        # its label followed by a letter and no digit map to none.
                        ("qwen4-max", "qwen"), ("qwen/qwen4-max", "qwen"), ("openai/qwen4-max", None),
                        ("anthropic/qwen4-max", None), ("google/qwen4-max", None),
                        ("qwen/gpt-6.2-sol", None), ("qwen/claude-opus-5-5", None), ("qwen", None),
                        ("qwen/", None), ("Qwen4-max", None), ("qwen4-", None), ("qwenfoo", None),
                        ("qwen/qwenfoo", None)):
        if observed_vendor(model) != want:
            failures.append("observed_vendor({!r}) expected {!r}, got {!r}".format(
                model, want, observed_vendor(model)))
    # The harness-recorded ids listed above all map, each to its own vendor (the closed map rejects none).
    for model, want in _HARNESS_MODEL_IDS:
        if observed_vendor(model) != want:
            failures.append("observed_vendor({!r}) (a harness-recorded id) expected {!r}, got {!r}".format(
                model, want, observed_vendor(model)))
    # A recorded id whose route names one vendor and whose model id names another maps to none, and a leg
    # carrying it is refused by the unmapped finding alone; it counts for neither vendor.
    for model in _HARNESS_REFUSED_IDS:
        legs = _clean_legs()
        legs[0]["observed-model"] = model
        got = model_findings(success_findings(legs), "claude")
        if observed_vendor(model) is not None or len(got) != 1 or not has(got, "maps to no vendor"):
            failures.append("family set: the recorded id {!r} (route of one vendor, model id of another) "
                            "must map to none and be refused as unmapped alone, got {!r} and {}".format(
                                model, observed_vendor(model), got))
    # observed_vendor returns the first row that matches, so the row order changes no result only while no
    # prefix of one vendor, bare or route, starts with any prefix, bare or route, of another vendor. The
    # shipped map must have no such overlap, and the check itself must catch each kind: bare with bare,
    # route with route, and a route with another vendor's bare prefix, in both directions (hypothetical
    # rows made up for this check, never shipped).
    for label, rows, want_overlap in (
            ("the shipped map", OBSERVED_MODEL_VENDORS, False),
            ("bare with bare", (("openai", "openai/", "gpt-"), ("zeta", "zeta/", "gpt-x-")), True),
            ("route with route", (("openai", "openai/", "gpt-"), ("zeta", "openai/x/", "zeta-")), True),
            ("a route with another vendor's bare prefix", (("openai", "openai/", "gpt-"),
                                                           ("zeta", "gpt-7", "zeta-")), True),
            ("a bare prefix with another vendor's route", (("openai", "openai/", "gpt-"),
                                                           ("zeta", "zeta/", "openai/z")), True),
            ("no overlap", (("openai", "openai/", "gpt-"), ("zeta", "zeta/", "zeta-")), False)):
        found = _vendor_map_overlaps(rows)
        if bool(found) != want_overlap:
            failures.append("OBSERVED_MODEL_VENDORS overlap check ({}): expected {}, got {}".format(
                label, "an overlap" if want_overlap else "none", found))
    # A new model prefix for an existing route needs only a map row: a hypothetical openai row for "o4-"
    # (a made-up prefix and id, not a record of any real run), placed after the existing rows and before
    # them, maps its own ids, keeps openai/gpt-6.2-sol and every listed harness id mapping, and still
    # refuses another vendor's id behind the route. The map is restored afterwards.
    saved_map = globals()["OBSERVED_MODEL_VENDORS"]
    extra_row = ("openai", "openai/", "o4-")
    try:
        for where, new_map in (("after", saved_map + (extra_row,)), ("before", (extra_row,) + saved_map)):
            globals()["OBSERVED_MODEL_VENDORS"] = new_map
            for model, want in ((("openai/o4-fixture", "openai"), ("o4-fixture", "openai"),
                                 ("openai/gpt-6.2-sol", "openai"), ("openai/claude-x", None),
                                 ("anthropic/o4-fixture", None)) + _HARNESS_MODEL_IDS):
                if observed_vendor(model) != want:
                    failures.append("map with an openai o4- row {} the others: observed_vendor({!r}) expected "
                                    "{!r}, got {!r}".format(where, model, want, observed_vendor(model)))
            if route_mismatch("openai/o4-fixture") is not None:
                failures.append("map with an openai o4- row {} the others: openai/o4-fixture must not be a "
                                "route/model mismatch".format(where))
        # The mismatch diagnostic names the route and every bare prefix that route carries, in map order. It
        # is checked over a FIXED fixture map (one openai row plus the o4- row), not the shipped map, so a new
        # shipped row needs no edit here.
        fixture_map = (("anthropic", "anthropic/", "claude-"), ("openai", "openai/", "gpt-"))
        for where, new_map in (("after", fixture_map + (extra_row,)), ("before", (extra_row,) + fixture_map)):
            globals()["OBSERVED_MODEL_VENDORS"] = new_map
            bares = {"after": "'gpt-' or 'o4-'", "before": "'o4-' or 'gpt-'"}[where]
            legs = _clean_legs()
            legs[1]["observed-model"] = "openai/claude-x"
            want = ["family codex: observed-model 'openai/claude-x' has the route prefix 'openai/' but the "
                    "prefix of the model id after it is not one this route knows (it knows {}) (route/model "
                    "mismatch; refused); see RELEASING.md step 5b".format(bares)]
            got = model_findings(success_findings(legs), "codex")
            if got != want:
                failures.append("map with an openai o4- row {} the others: the openai/claude-x diagnostic "
                                "expected {}, got {}".format(where, want, got))
    finally:
        globals()["OBSERVED_MODEL_VENDORS"] = saved_map
    # RED: a missing observed-model.
    legs = _clean_legs()
    del legs[0]["observed-model"]
    got = model_findings(success_findings(legs), "claude")
    if len(got) != 1 or not has(got, "observed-model is missing"):
        failures.append("family set: a missing observed-model must be refused by its own finding alone, "
                        "got {}".format(got))
    # RED: an empty observed-model.
    for empty in ("", "   "):
        legs = _clean_legs()
        legs[0]["observed-model"] = empty
        got = model_findings(success_findings(legs), "claude")
        if len(got) != 1 or not has(got, "observed-model is empty"):
            failures.append("family set: an empty observed-model {!r} must be refused by its own finding "
                            "alone, got {}".format(empty, got))
    # RED: an unmapped observed-model (an unknown prefix, a vendor label followed by a letter and no digit,
    # another letter case, no model id, stray space).
    for unmapped in ("llama-fixture-model", "CLAUDE-FIXTURE-MODEL", "claude-FIXTURE-model", "claude-",
                     "claude--fixture", "claude-fixture-model\n", " claude-fixture-model", "qwenfoo"):
        legs = _clean_legs()
        legs[0]["observed-model"] = unmapped
        got = model_findings(success_findings(legs), "claude")
        if len(got) != 1 or not has(got, "maps to no vendor") \
                or not got[0].endswith("; see RELEASING.md step 5b"):
            failures.append("family set: an unmapped observed-model {!r} must be refused by its own "
                            "finding alone, ending with the step to read, got {}".format(unmapped, got))
    # RED: a route/model mismatch (a route prefix whose model id is another vendor's, or none of its own).
    for mismatched in ("openai/claude-fixture-model", "google/claude-fixture-model",
                       "anthropic/gpt-fixture-model", "anthropic/fixture-model", "openai/",
                       "openai/claude-opus-5.5"):
        legs = _clean_legs()
        legs[0]["observed-model"] = mismatched
        got = model_findings(success_findings(legs), "claude")
        if len(got) != 1 or not has(got, "route/model mismatch") \
                or not got[0].endswith("; see RELEASING.md step 5b"):
            failures.append("family set: a route/model mismatch {!r} must be refused by its own finding "
                            "alone, ending with the step to read, got {}".format(mismatched, got))
    # RED: two legs of one model vendor never pass as two families through a route prefix (the ids other
    # than claude-opus-5-5 are hypotheticals).
    for pair in ((("claude", "claude-opus-5-5"), ("codex", "openai/claude-opus-5-5")),
                 (("a", "anthropic/claude-x"), ("b", "google/claude-x")),
                 (("a", "gpt-x"), ("b", "anthropic/gpt-x")),
                 (("a", "anthropic/llama-x"), ("b", "gpt-x"))):
        got = success_findings(_clean_legs(pair))
        if not has(got, "route/model mismatch") or not has(got, "needs at least"):
            failures.append("family set: {} must be refused as a route/model mismatch leaving fewer than "
                            "two vendors, got {}".format(pair, got))
    # RED: a malformed observed-model (not a string).
    for bad in (5, True, None, ["claude-fixture-model"], {"id": "claude-fixture-model"}):
        legs = _clean_legs()
        legs[0]["observed-model"] = bad
        got = model_findings(success_findings(legs), "claude")
        if len(got) != 1 or not has(got, "observed-model must be a string"):
            failures.append("family set: a non-string observed-model {!r} must be refused by its own "
                            "finding alone, got {}".format(bad, got))
    # RED: a malformed name (the label must still be a non-empty string).
    for bad in (7, "", None):
        legs = _clean_legs()
        legs[0]["name"] = bad
        if not has(success_findings(legs), "name must be a non-empty string"):
            failures.append("family set: a malformed name {!r} must be refused with its own finding".format(
                bad))
    # RED: two legs of one vendor, with two distinct vendors still present, so only this refusal applies.
    got = success_findings(_clean_legs((("claude", "claude-fixture-model"), ("codex", "gpt-fixture-model"),
                                        ("claude-2", "anthropic/claude-fixture-model"))))
    if not has(got, "two legs of one vendor") or has(got, "needs at least"):
        failures.append("family set: two legs of one vendor beside a second vendor must be refused by the "
                        "one-vendor-one-leg finding alone, got {}".format(got))
    # RED: two claude legs never count as two families.
    got = success_findings(_clean_legs((("claude", "claude-fixture-model"),
                                        ("claude-b", "claude-other-fixture-model"))))
    if not has(got, "two legs of one vendor"):
        failures.append("family set: two claude legs must be refused as one vendor on two legs")
    if not has(got, "needs at least"):
        failures.append("family set: two claude legs are one vendor, fewer than two, and must be refused")
    # RED: fewer than two vendors (one leg; no leg at all; one mapped leg beside an unmapped one).
    for label, legs in (("one leg", _clean_legs(_FIXTURE_LEGS[:1])), ("no leg", []),
                        ("one mapped leg beside an unmapped one",
                         _clean_legs((_FIXTURE_LEGS[0], ("other", "llama-fixture-model"))))):
        if not has(success_findings(legs), "needs at least"):
            failures.append("family set: {} must be refused as fewer than two vendors".format(label))
    # RED: three vendors pass and a fourth fails its verdict: every leg must pass on its own, however many
    # vendors ran, so the object is refused by that leg's verdict finding alone.
    legs = _clean_legs(four)
    legs[3]["verdict"] = "FAIL"
    got = success_findings(legs)
    if got != ["family other: verdict 'FAIL' is not clean"]:
        failures.append("family set: three passing vendors and a fourth with a failed verdict expected the "
                        "fourth leg's verdict finding alone, got {}".format(got))
    return failures


# Re-entrancy guard for the fail-closed regression of the index tree read, which runs self_test_main
# recursively under a subprocess.run that fails every git call of index_tree_tar (and any literal
# `git archive` launch); the nested run must not re-enter that regression.
_ARCHIVE_FAILCLOSED_REENTRANT = False


def self_test_main():
    # The lifecycle applies the git fixture scrub itself after saving the caller's environment; a
    # scrub before it would make it save, and so restore, the already scrubbed values.
    from _git_fixture_env import fixture_git_lifecycle
    with fixture_git_lifecycle():
        return _self_test_main_isolated()


def _self_test_main_isolated():  # noqa: C901  a flat sequence of independent predicate and fixture cases
    # Hermetic git fixtures (test-hermeticity): every fixture git call below inherits
    # os.environ, where an inherited GIT_INDEX_FILE / GIT_DIR (git exports these to hook
    # children) would redirect the fixture's init/add/commit into the CALLER's repository.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _git_fixture_env import checkout_index_tar, scrub_git_environment
    scrub_git_environment()
    failures = []
    # CANNOT-EVALUATE collection, kept DISTINCT from `failures`: an index tree read
    # that failed or was refused, a setup/fixture that could not be staged, or a caught setup/fixture
    # exception did not reach the case's verdict, so it is a cannot-evaluate, not a content failure. A
    # non-empty `errors`
    # makes the terminal path return 2 (cannot-evaluate, precedence over the 1 that `failures` yields),
    # never a false PASS. An unavailable toolchain is exit 2, never exit 1.
    errors = []

    ok_fams = _clean_legs()
    if success_findings(ok_fams):
        failures.append("success_findings: a clean two-vendor set expected no finding")
    # The family set by vendor: two, three and four vendors pass; a missing, empty, unmapped,
    # route-mismatched or malformed observed-model, two legs of one vendor, fewer than two vendors and a
    # failing leg beside passing ones are each refused with their own finding.
    failures += _family_set_cases()
    # a duplicate leg (the same vendor twice) is one family, never two.
    dup = ok_fams[:2] + [dict(ok_fams[0])]
    if not any("two legs of one vendor" in f for f in success_findings(dup)):
        failures.append("success_findings: a duplicate leg expected the one-vendor-one-leg finding")
    # a name written on two legs of two distinct vendors is still refused, by its own finding alone.
    twice = _clean_legs((("claude", "claude-fixture-model"), ("claude", "gpt-fixture-model")))
    if success_findings(twice) != ["family name 'claude' is on 2 legs: each leg's name must be distinct"]:
        failures.append("success_findings: a name on two legs expected the distinct-name finding alone, got "
                        "{}".format(success_findings(twice)))
    # a failed verdict.
    bad = [dict(f) for f in ok_fams]
    bad[0]["verdict"] = "FAIL"
    if not success_findings(bad):
        failures.append("success_findings: a failed verdict expected a finding")
    # an unresolved blocker.
    blk = [dict(f) for f in ok_fams]
    blk[1]["unresolved-blockers"] = 1
    if not success_findings(blk):
        failures.append("success_findings: an unresolved blocker expected a finding")
    # a false finished-signal (a degraded delivery is not a verdict).
    deg = [dict(f) for f in ok_fams]
    deg[1]["finished-signal"] = False
    if not success_findings(deg):
        failures.append("success_findings: a false finished-signal expected a finding")
    # (finding 5) a STRING "yes" finished-signal is not a real boolean and must be rejected.
    yes = [dict(f) for f in ok_fams]
    yes[0]["finished-signal"] = "yes"
    if not any("real boolean" in f for f in success_findings(yes)):
        failures.append("success_findings: a string 'yes' finished-signal must be rejected (finding 5)")
    # (finding 5) a family missing timestamps-utc, and an unknown family key, are each rejected.
    nots = [dict(f) for f in ok_fams]
    del nots[1]["timestamps-utc"]
    if not any("timestamps-utc" in f for f in success_findings(nots)):
        failures.append("success_findings: a family without timestamps-utc must be rejected (finding 5)")
    # a timestamps-utc that is present but malformed is refused by the finding on its value: an empty list, a
    # list that holds true (a boolean is no epoch) and a list that holds the text 5 (never read as a number).
    for label, bad_times in (("an empty list", []), ("a list that holds true", [True]),
                             ("a list that holds the text 5", ["5"])):
        badts = [dict(f) for f in ok_fams]
        badts[1]["timestamps-utc"] = bad_times
        if not any("must be a non-empty list" in f for f in success_findings(badts)):
            failures.append("success_findings: a timestamps-utc that is {} must be refused as not a non-empty "
                            "list of integer epochs, got {}".format(label, success_findings(badts)))
    unk = [dict(f) for f in ok_fams]
    unk[1]["bogus"] = 1
    if not any("keys are not exactly" in f for f in success_findings(unk)):
        failures.append("success_findings: an unknown family key must be rejected (finding 5)")
    # (finding 5) unresolved-blockers must be a real integer 0, not a bool or a non-zero.
    boolblk = [dict(f) for f in ok_fams]
    boolblk[0]["unresolved-blockers"] = True
    if not any("integer 0" in f for f in success_findings(boolblk)):
        failures.append("success_findings: a boolean unresolved-blockers must be rejected (finding 5)")

    # chronology.
    if chronology_findings([10, 20], 30):
        failures.append("chronology: timestamps before the tagger date expected no finding")
    if not chronology_findings([10, 40], 30):
        failures.append("chronology: a timestamp at/after the tagger date expected a finding")
    if not chronology_findings([10], 30) == [] and not chronology_findings([30], 30):
        failures.append("chronology: a timestamp equal to the tagger date is not strictly earlier")
    if not chronology_findings([10], None):
        failures.append("chronology: a missing tagger date (lightweight tag) expected a finding")

    # genesis uniqueness.
    if genesis_findings([True, False, False]):
        failures.append("genesis: exactly one genesis at the first row expected no finding")
    if not genesis_findings([True, True]):
        failures.append("genesis: two genesis rows expected a finding")
    if not genesis_findings([False, True]):
        failures.append("genesis: genesis on a non-first row expected a finding")
    if genesis_findings([]):
        failures.append("genesis: zero rows expected no finding")

    # ordering.
    if ordering_findings(["1.0.0", "1.1.0", "2.0.0"]):
        failures.append("ordering: a strictly increasing sequence expected no finding")
    if not ordering_findings(["1.0.0", "1.0.0"]):
        failures.append("ordering: a duplicate version expected a finding")
    if not ordering_findings(["1.1.0", "1.0.0"]):
        failures.append("ordering: a reorder/decrease expected a finding")

    # (round-9 finding 1) Unicode-digit SemVer: the shared ASCII-only parser rejects a non-ASCII decimal
    # digit, so a version such as "1٢.0.0" (an Arabic-Indic two) is malformed, never (12, 0, 0). A plain
    # ASCII version still parses. This is the direct-parser leg; the end-to-end zero-row audit leg is a
    # git fixture below.
    if _parse("1٢.0.0") is not None:
        failures.append("(finding 1) _parse must reject a Unicode-digit version (\"1٢.0.0\") as malformed")
    if _parse("1.0.0") is None:
        failures.append("(finding 1) _parse must still accept a plain ASCII bare SemVer")

    # QA-object validation.
    good_obj = {"candidate-sha": "abc", "family": [dict(f, **{"timestamps-utc": [5]}) for f in ok_fams]}
    fnds, epochs = validate_qa_obj(good_obj, "abc")
    if fnds or epochs != [5, 5]:
        failures.append("validate_qa_obj: a clean object expected no finding and its epochs")
    fnds, _e = validate_qa_obj(good_obj, "different")
    if not any("candidate SHA" in f for f in fnds):
        failures.append("validate_qa_obj: a candidate-sha mismatch expected a finding")
    # (finding 5) an unknown top-level key on the QA object is rejected.
    fnds, _e = validate_qa_obj(dict(good_obj, bogus=1), "abc")
    if not any("unknown top-level key" in f for f in fnds):
        failures.append("validate_qa_obj: an unknown object key must be rejected (finding 5)")
    # A two-vendor object cleans (a third family is never required), and an object whose leg lacks its
    # observed-model does not.
    fnds, epochs = validate_qa_obj({"candidate-sha": "abc", "family": ok_fams[:2]}, "abc")
    if fnds or epochs != [5, 5]:
        failures.append("validate_qa_obj: a clean two-vendor object expected no finding, got {}".format(fnds))
    no_model = {"candidate-sha": "abc", "family": [dict(f) for f in ok_fams]}
    del no_model["family"][1]["observed-model"]
    fnds, _e = validate_qa_obj(no_model, "abc")
    if not any("observed-model is missing" in f for f in fnds):
        failures.append("validate_qa_obj: a leg without observed-model must be refused")
    # A three-vendor object cleans with no further table, and an object that adds any other top-level
    # table (a third-family-need table here) is refused as an unknown top-level key.
    three_fams = _clean_legs(_FIXTURE_LEGS + (_THIRD_LEG,))
    fnds, _e = validate_qa_obj({"candidate-sha": "abc", "family": three_fams}, "abc")
    if fnds:
        failures.append("validate_qa_obj: a three-vendor object expected no finding, got {}".format(fnds))
    fnds, _e = validate_qa_obj({"candidate-sha": "abc", "family": three_fams,
                                "third-family-need": {"change": "fixture-change", "recorded-utc": 1}}, "abc")
    if fnds != ["QA attestation carries unknown top-level key(s): third-family-need"]:
        failures.append("validate_qa_obj: an object with a third-family-need table expected the unknown "
                        "top-level key finding alone, got {}".format(fnds))
    # (finding 5) the permissive attestation the round-2 QA flagged: string 'yes' signals and no
    # timestamps must NOT clean.
    permissive = {"candidate-sha": "abc", "family": [
        {"name": n, "observed-model": m, "finished-signal": "yes", "verdict": "PASS",
         "unresolved-blockers": 0}
        for n, m in _FIXTURE_LEGS]}
    fnds, _e = validate_qa_obj(permissive, "abc")
    if not fnds:
        failures.append("validate_qa_obj: a string-'yes'/no-timestamps attestation must not clean "
                        "(finding 5)")

    # --- shared release-row schema drift (QA #6) --------------------------------------------------
    # This gate's validated key universe must EQUAL the single shared schema, so read_genesis,
    # check_release_build, and check_release_delta cannot diverge.
    if BUILD_ROW_KEYS != gen_manifest.RELEASE_ROW_ALLOWED:
        failures.append("release-row schema drift: BUILD_ROW_KEYS {} != gen_manifest.RELEASE_ROW_ALLOWED "
                        "{}".format(sorted(BUILD_ROW_KEYS), sorted(gen_manifest.RELEASE_ROW_ALLOWED)))
    if not set(BUILD_ROW_ANCHOR) <= gen_manifest.RELEASE_ROW_ALLOWED:
        failures.append("release-row schema drift: anchor fields are not within the shared schema")

    # --- reproduce-command enumeration (QA #7) ---------------------------------------------------
    # build_registry returns JSON TEXT; _regenerate_check_commands must parse it and iterate the entries,
    # not iterate the string (the pre-tag crash). Run against the real repo checkout (the real registry).
    try:
        cmds = _regenerate_check_commands(repo_root())
        if not any(c[:1] == ["python3"] and c[-1] == "--check" for c in cmds):
            failures.append("_regenerate_check_commands: expected python3 ... --check commands")
        if ["python3", "tools/gen_manifest.py", "--check"] not in cmds \
                or ["python3", "tools/check_manifest.py"] not in cmds:
            failures.append("_regenerate_check_commands: expected the manifest + check_manifest commands")
    except Exception as exc:  # noqa: BLE001  the QA #7 crash was exactly an exception here
        failures.append("_regenerate_check_commands raised ({}); QA #7 regression".format(exc))

    # --- mode resolver (round-3 finding 6) --------------------------------------------------------
    def _mopts(**over):
        base = {"self_test": False, "pre_tag": False, "post_tag": False, "candidate_sha": None,
                "qa_path": None, "qa_sha256": None, "first_pin": False, "evidence": None,
                "attestation_commit": None}
        base.update(over)
        return base
    _mode_cases = [
        (_mopts(), "audit"),
        (_mopts(self_test=True), "self-test"),
        (_mopts(pre_tag=True, candidate_sha="a", qa_path="q", qa_sha256="h"), "pre-tag"),
        (_mopts(pre_tag=True, candidate_sha="a", qa_path="q", qa_sha256="h", first_pin=True,
                evidence="e"), "pre-tag"),
        (_mopts(post_tag=True, qa_path="q"), "post-tag"),
        # the finding-6 open cases: each must resolve to 'error', never fall through into audit/self-test.
        (_mopts(pre_tag=True, first_pin=True, evidence="/missing"), "error"),   # --first-pin, no candidate
        (_mopts(candidate_sha="deadbeef"), "error"),                            # --candidate-sha alone
        (_mopts(self_test=True, pre_tag=True), "error"),                        # --self-test --pre-tag
        (_mopts(pre_tag=True, candidate_sha="a", qa_path="q", qa_sha256="h", first_pin=True), "error"),
        (_mopts(pre_tag=True, candidate_sha="a", qa_path="q", qa_sha256="h", evidence="e"), "error"),
        (_mopts(post_tag=True), "error"),                                       # --post-tag without --qa-path
        (_mopts(post_tag=True, qa_path="q", candidate_sha="a"), "error"),       # pre-tag arg in post-tag
        (_mopts(pre_tag=True, post_tag=True, candidate_sha="a", qa_path="q", qa_sha256="h"), "error"),
        (_mopts(attestation_commit="x"), "error"),                             # post-tag arg without stage
        (_mopts(qa_path="q"), "error")]                                        # stray --qa-path in audit
    for opts, want in _mode_cases:
        got = _resolve_mode(opts)
        if got != want:
            failures.append("_resolve_mode({}): expected {!r}, got {!r}".format(opts, want, got))

    # --- duplicate-CLI rejection through main() (round-4 finding 6) --------------------------------
    # Tested through the REAL argv/main() path, not just the dict resolver: a repeated option is exit 2
    # BEFORE dispatch (so --self-test --self-test never recurses into a run).
    def _main_rc(argv):
        saved = sys.argv
        sys.argv = ["check_release_build.py"] + argv
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                return main()
        finally:
            sys.argv = saved
    for argv in (["--self-test", "--self-test"],
                 ["--candidate-sha", "x", "--candidate-sha", "y"],
                 ["--pre-tag", "--pre-tag"],
                 ["--qa-path", "a", "--qa-path", "b"]):
        if _main_rc(argv) != 2:
            failures.append("main({}): a duplicate CLI option must be rejected exit 2 (finding 6)".format(
                argv))
    # a non-duplicate error case still resolves through the resolver, not a duplicate parse fault.
    if _main_rc(["--candidate-sha", "x"]) != 2:
        failures.append("main(--candidate-sha alone): expected exit 2 (mode resolver)")

    # --- git-level cases ---------------------------------------------------------------------------
    import shutil as _sh
    git_ok = True
    try:
        if subprocess.run(["git", "--version"], capture_output=True).returncode != 0:
            git_ok = False
    except OSError:
        git_ok = False
    try:
        tmp = Path(tempfile.mkdtemp(prefix="aiqt-release-build-selftest-")) if git_ok else None
    except OSError:
        tmp = None

    if not git_ok or tmp is None:
        print("SELF-TEST NOTE: git or a writable temp directory is unavailable; the git-level cases "
              "(zero-row audit, annotated vs lightweight tag, tag resolution) were SKIPPED (the pure "
              "predicate coverage above still ran)", file=sys.stderr)
        git_ran = False
    else:
        git_ran = True

        def _init(path):
            path.mkdir(parents=True, exist_ok=True)
            for args in (["init", "-q"], ["config", "user.name", "AIQT Self-Test"],
                         ["config", "user.email", "selftest@example.invalid"]):
                subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True)

        def _valid_manifest(genesis="true", release_version="1.0.0"):
            # A STRUCTURALLY valid manifest with the EXACT mandatory top-level keyset (round-5 finding 1:
            # strict_manifest now requires sources and artifacts present); tagged/candidate manifests are
            # strict-validated before any field is read.
            return ('format-version = 1\nrelease-version = "{}"\ngenesis = {}\n'
                    'tree-sha256 = "{}"\nsources = []\nartifacts = []\n'.format(
                        release_version, genesis, "a" * 64))

        def _write_records(path, releases_body, manifest_body=None):
            (path / ".aiqt" / "core").mkdir(parents=True, exist_ok=True)
            (path / RELEASES_REL).write_text(releases_body, encoding="utf-8")
            (path / MANIFEST_REL).write_text(manifest_body or _valid_manifest(), encoding="utf-8")

        def _commit(path, msg):
            subprocess.run(["git", "-C", str(path), "add", "-A"], check=True, capture_output=True, text=True)
            subprocess.run(["git", "-C", str(path), "commit", "-q", "-m", msg],
                           check=True, capture_output=True, text=True)

        try:
            # (audit, zero rows) -> NOT APPLICABLE, exit 0.
            z = tmp / "zero"
            _init(z)
            _write_records(z, "format-version = 1\n")
            _commit(z, "zero-row genesis")
            if _run_audit_quiet(z) != 0:
                failures.append("audit zero-row: expected NOT APPLICABLE exit 0")

            # (annotated tag row) -> clean audit. Build a genesis release: commit the manifest tree,
            # tag it annotated, then record row 1 pointing at it with matching SHAs and a tagger-date-
            # respecting timestamp.
            a = tmp / "annotated"
            _init(a)
            _write_records(a, "format-version = 1\n")
            _commit(a, "genesis release tree")
            subprocess.run(["git", "-C", str(a), "tag", "-a", "v1.0.0", "-m", "release 1.0.0"],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            tag_obj = subprocess.run(["git", "-C", str(a), "rev-parse", "refs/tags/v1.0.0"],
                                     check=True, capture_output=True, text=True).stdout.strip()
            commit_sha = subprocess.run(["git", "-C", str(a), "rev-parse", "refs/tags/v1.0.0^{commit}"],
                                        check=True, capture_output=True, text=True).stdout.strip()
            tagger = _tagger_epoch(a, "v1.0.0")

            def _full_row(tobj, csha, ts, version="1.0.0", tag="v1.0.0", fmt=1):
                # A COMPLETE attestation row (finding 4): every present row carries all seven fields.
                return ('format-version = {}\n\n[[release]]\nversion = "{}"\ntag = "{}"\n'
                        'tag_object_sha = "{}"\ncommit_sha = "{}"\nqa-sha256 = "{}"\n'
                        'qa-store-path = "qa/{}.toml"\nattestation-timestamps = [{}]\n'.format(
                            fmt, version, tag, tobj, csha, "c" * 64, version, ts))

            (a / RELEASES_REL).write_text(_full_row(tag_obj, commit_sha, tagger - 100), encoding="utf-8")
            if _run_audit_quiet(a) != 0:
                failures.append("audit annotated-tag row: expected a clean exit 0")

            # (round-3 finding 9) the same clean row but with a Windows UNC host-absolute qa-store-path:
            # the strict schema rejects it at load -> exit 2, where the pre-round-3 POSIX/drive-only check
            # accepted a UNC path and the run otherwise cleaned to exit 0.
            (a / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                'tag_object_sha = "{}"\ncommit_sha = "{}"\nqa-sha256 = "{}"\n'
                "qa-store-path = '\\\\server\\share\\qa.toml'\n"
                "attestation-timestamps = [{}]\n".format(
                    tag_obj, commit_sha, "c" * 64, tagger - 100), encoding="utf-8")
            if _run_audit_quiet(a) != 2:
                failures.append("audit UNC qa-store-path: expected fail-closed exit 2 (round-3 finding 9)")

            # (finding 4) a committed row missing qa-sha256/qa-store-path is no longer a complete record ->
            # exit 2, not the round-2 clean audit.
            (a / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                'tag_object_sha = "{}"\ncommit_sha = "{}"\nattestation-timestamps = [{}]\n'.format(
                    tag_obj, commit_sha, tagger - 100), encoding="utf-8")
            if _run_audit_quiet(a) != 2:
                failures.append("audit row missing qa-sha256/qa-store-path: expected fail-closed exit 2 "
                                "(finding 4, complete-record schema)")
            # (finding 4) a zero-row releases.toml with an invalid format-version -> exit 2, not NOT
            # APPLICABLE clean.
            (a / RELEASES_REL).write_text("format-version = 999\n", encoding="utf-8")
            if _run_audit_quiet(a) != 2:
                failures.append("audit zero-row format-version=999: expected fail-closed exit 2 (finding 4)")

            # (chronology violation) a timestamp not strictly earlier than the tagger date -> exit 1.
            (a / RELEASES_REL).write_text(_full_row(tag_obj, commit_sha, tagger + 100), encoding="utf-8")
            if _run_audit_quiet(a) != 1:
                failures.append("audit chronology violation: expected exit 1")

            # (lightweight tag) -> a finding (annotated tags are mandatory).
            lw = tmp / "lightweight"
            _init(lw)
            _write_records(lw, "format-version = 1\n")
            _commit(lw, "genesis tree")
            subprocess.run(["git", "-C", str(lw), "tag", "v1.0.0"],  # lightweight (no -a)
                           check=True, capture_output=True, text=True)
            lw_obj = subprocess.run(["git", "-C", str(lw), "rev-parse", "refs/tags/v1.0.0"],
                                    check=True, capture_output=True, text=True).stdout.strip()
            (lw / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                'tag_object_sha = "{}"\ncommit_sha = "{}"\nqa-sha256 = "{}"\n'
                'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [100]\n'.format(
                    lw_obj, lw_obj, "c" * 64), encoding="utf-8")
            if _run_audit_quiet(lw) != 1:
                failures.append("audit lightweight tag: expected exit 1 (annotated tags mandatory)")

            # (finding 8, syntax) a MALFORMED recorded object id ("dead"/"beef", not 40/64 hex) is exit 2 at
            # the strict load, never a mismatch finding.
            nr = tmp / "notag"
            _init(nr)
            _write_records(nr, "format-version = 1\n")
            _commit(nr, "genesis tree")
            (nr / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                'tag_object_sha = "dead"\ncommit_sha = "beef"\nqa-sha256 = "{}"\n'
                'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [100]\n'.format("c" * 64),
                encoding="utf-8")
            if _run_audit_quiet(nr) != 2:
                failures.append("audit malformed recorded object id: expected fail-closed exit 2 "
                                "(finding 8, syntax)")

            # (finding 8, resolution) a real annotated tag but a syntactically-valid NONEXISTENT recorded
            # tag_object_sha ("a"*40): the object does not exist -> exit 2 (cannot-evaluate), where the
            # pre-round-3 gate returned a mismatch finding (exit 1).
            ne = tmp / "noobject"
            _init(ne)
            _write_records(ne, "format-version = 1\n")
            _commit(ne, "genesis tree")
            subprocess.run(["git", "-C", str(ne), "tag", "-a", "v1.0.0", "-m", "release 1.0.0"],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            ne_commit = subprocess.run(["git", "-C", str(ne), "rev-parse", "refs/tags/v1.0.0^{commit}"],
                                       check=True, capture_output=True, text=True).stdout.strip()
            (ne / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                'tag_object_sha = "{a}"\ncommit_sha = "{c}"\nqa-sha256 = "{h}"\n'
                'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [100]\n'.format(
                    a="a" * 40, c=ne_commit, h="c" * 64), encoding="utf-8")
            if _run_audit_quiet(ne) != 2:
                failures.append("audit nonexistent recorded object: expected fail-closed exit 2 "
                                "(finding 8, resolution)")

            # (finding 7) a real annotated tag whose MESSAGE is non-UTF-8: reading the tag object must parse
            # only the ASCII header, so the run completes (clean exit 0) rather than crashing on an uncaught
            # UnicodeDecodeError (which the pre-round-3 text=True read raised, surfacing as exit 1).
            nu = tmp / "nonutf8tag"
            _init(nu)
            _write_records(nu, "format-version = 1\n")
            _commit(nu, "genesis tree")
            (nu / "tagmsg").write_bytes(b"release \xff\xfe non-utf8 message\n")
            subprocess.run(["git", "-C", str(nu), "tag", "-a", "v1.0.0", "-F", str(nu / "tagmsg")],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            nu_tag = subprocess.run(["git", "-C", str(nu), "rev-parse", "refs/tags/v1.0.0"],
                                    check=True, capture_output=True, text=True).stdout.strip()
            nu_commit = subprocess.run(["git", "-C", str(nu), "rev-parse", "refs/tags/v1.0.0^{commit}"],
                                       check=True, capture_output=True, text=True).stdout.strip()
            nu_tagger = _tagger_epoch(nu, "v1.0.0")
            (nu / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                'tag_object_sha = "{t}"\ncommit_sha = "{c}"\nqa-sha256 = "{h}"\n'
                'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [{ts}]\n'.format(
                    t=nu_tag, c=nu_commit, h="c" * 64, ts=nu_tagger - 100), encoding="utf-8")
            try:
                nu_rc = _run_audit_quiet(nu)
            except Exception as exc:  # noqa: BLE001  the finding-7 crash was exactly an uncaught exception
                nu_rc = "raised {}".format(type(exc).__name__)
            if nu_rc != 0:
                failures.append("audit non-UTF-8 tag message: expected clean exit 0 (finding 7: the tag "
                                "header is parsed as ASCII bytes, never an uncaught crash), got {}".format(
                                    nu_rc))

            # (read_genesis accepts a FULL attestation row, QA #6) a one-row record carrying every
            # documented field must be ACCEPTED by gen_manifest.read_genesis (it needs only the count),
            # returning False, not rejected on the tag/qa-*/timestamps keys the old allow-set omitted.
            rg = tmp / "readgenesis"
            (rg / ".aiqt" / "core").mkdir(parents=True)
            (rg / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                'tag_object_sha = "{a}"\ncommit_sha = "{b}"\nqa-sha256 = "{c}"\n'
                'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [100, 200]\n'.format(
                    a="a" * 40, b="b" * 40, c="c" * 64), encoding="utf-8")
            try:
                if gen_manifest.read_genesis(rg) is not False:
                    failures.append("read_genesis: a one-row record must return False (not genesis)")
            except Exception as exc:  # noqa: BLE001  QA #6 was exactly a rejection here
                failures.append("read_genesis rejected a valid full attestation row (QA #6): {}".format(exc))
            (rg / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ncommit_sha = "b"\nbogus = 1\n',
                encoding="utf-8")
            try:
                gen_manifest.read_genesis(rg)
                failures.append("read_genesis: an unknown row key must still be rejected")
            except gen_manifest.GateError:
                pass

            # (post-tag end-to-end, QA #8) a genesis release, annotated tag, an attestation commit whose
            # newest row is FULLY attested, and a matching QA object on disk: run_post_tag retrieves and
            # re-hashes it and validates the families (armed gate clean). Then three fail-closed variants
            # the old default-to-clean code missed.
            pt = tmp / "posttag"
            _init(pt)
            _write_records(pt, "format-version = 1\n")
            # (round-4 finding 8) The pre-flight shape check requires ALL FOUR attestation artifacts
            # present as canonical 100644 blobs, so a shape-valid synthetic attestation commit
            # carries root.txt and announce-snippet.txt too. Their CONTENT is never validated on this
            # synthetic tree (these legs fail closed BEFORE the branch-integrity recompute); the two
            # files exist only to pass the shape gate so the intended fail-closed legs are reached.
            (pt / ".aiqt" / "release").mkdir(parents=True, exist_ok=True)
            (pt / gen_manifest.ROOT_REL).write_text("0" * 64 + "\n", encoding="utf-8")
            (pt / gen_manifest.SNIPPET_REL).write_text("announce\n", encoding="utf-8")
            _commit(pt, "genesis release tree")
            subprocess.run(["git", "-C", str(pt), "tag", "-a", "v1.0.0", "-m", "release 1.0.0"],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            pt_tag = subprocess.run(["git", "-C", str(pt), "rev-parse", "refs/tags/v1.0.0"],
                                    check=True, capture_output=True, text=True).stdout.strip()
            pt_commit = subprocess.run(["git", "-C", str(pt), "rev-parse", "refs/tags/v1.0.0^{commit}"],
                                       check=True, capture_output=True, text=True).stdout.strip()
            pt_tagger = _tagger_epoch(pt, "v1.0.0")
            qa_body = ('candidate-sha = "{}"\n\n'.format(pt_commit) + "".join(
                '[[family]]\nname = "{}"\nobserved-model = "{}"\nfinished-signal = true\nverdict = "PASS"\n'
                'unresolved-blockers = 0\ntimestamps-utc = [{}]\n\n'.format(n, m, pt_tagger - 100)
                for n, m in _FIXTURE_LEGS))
            qa_file = pt / "qa.toml"
            qa_file.write_text(qa_body, encoding="utf-8")
            qa_sha = hashlib.sha256(qa_body.encode("utf-8")).hexdigest()
            good_row = ('format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                        'tag_object_sha = "{}"\ncommit_sha = "{}"\nqa-sha256 = "{}"\n'
                        'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [{}]\n'.format(
                            pt_tag, pt_commit, qa_sha, pt_tagger - 100))
            (pt / RELEASES_REL).write_text(good_row, encoding="utf-8")
            _commit(pt, "attestation commit")
            # NOTE: post-tag now RECOMPUTES the branch-integrity artifacts (round-8 #2), which needs a full
            # pack tree, so the clean / bad-QA-digest / chronology-forge END-TO-END post-tag cases live in the
            # archive-based attestation-commit block below. Here the pt synthetic tree still exercises the
            # legs that fail BEFORE the recompute (a missing --qa-path, a schema-incomplete row, a malformed
            # attestation manifest), each fail-closed exit 2.
            if _run_post_tag_quiet(pt, None, None) != 2:
                failures.append("post-tag: a missing --qa-path must fail closed exit 2 (never certifies "
                                "without retrieving the QA object)")
            # (finding 4) a newest row missing attestation-timestamps is no longer a complete record ->
            # the strict loader fails closed exit 2 (was the round-2 exit-1 default-to-clean chronology).
            nots_row = good_row.replace(
                'attestation-timestamps = [{}]\n'.format(pt_tagger - 100), "")
            (pt / RELEASES_REL).write_text(nots_row, encoding="utf-8")
            _commit(pt, "drop timestamps")
            if _run_post_tag_quiet(pt, None, str(qa_file)) != 2:
                failures.append("post-tag: a newest row without attestation-timestamps must fail closed "
                                "exit 2 (finding 4, complete-record schema)")

            # (finding 7) PREDECESSOR COMPLETENESS via a real 3-annotated-tag repo: a record covering only
            # 1.0.0 and 1.2.0 (skipping the tagged 1.1.0) is flagged; a complete record is not; an in-flight
            # tag ABOVE the newest row is allowed. Driven through the new leg on the real tag enumeration.
            pc = tmp / "predcomplete"
            _init(pc)
            _write_records(pc, "format-version = 1\n")
            _commit(pc, "tree")
            for v in ("1.0.0", "1.1.0", "1.2.0"):
                subprocess.run(["git", "-C", str(pc), "tag", "-a", "v" + v, "-m", v],
                               check=True, capture_output=True, text=True,
                               env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            skipped = [{"version": "1.0.0"}, {"version": "1.2.0"}]
            if not any("no attestation row" in f for f in release_tag_findings(pc, skipped)):
                failures.append("predecessor completeness: a tagged 1.1.0 skipped between rows 1.0.0 and "
                                "1.2.0 expected a finding (finding 7)")
            complete = [{"version": "1.0.0"}, {"version": "1.1.0"}, {"version": "1.2.0"}]
            if release_tag_findings(pc, complete):
                failures.append("predecessor completeness: a complete record expected no finding")
            inflight = [{"version": "1.0.0"}, {"version": "1.1.0"}]  # 1.2.0 tagged but not yet attested
            if release_tag_findings(pc, inflight):
                failures.append("predecessor completeness: an in-flight tag above the newest row must be "
                                "allowed (no finding)")

            # (maintainer ruling of 2026-12-07) the PINNED v1.0.5 exemption: both ids matching
            # passes; a different tag object id, a different commit, the shipped pin over other ids,
            # another unrecorded tag and another tag's ids under the v1.0.5 name are each refused.
            failures += _unrecorded_tag_exemption_cases(tmp, _init, _write_records, _commit)

            # (findings 5/8) FIRST-PIN EVIDENCE bound to the CANDIDATE's AGENTS.md. Build a candidate tree
            # carrying an AGENTS.md larger than the documented cap and a machine-checkable demonstration; the
            # evidence must bind the recomputed digest and byte count, the documented cap, and a recomputed
            # prefix-superset. The pre-fix gate accepted a fake digest, an arbitrary measurement, a cap of 1,
            # and a nonexistent demonstration; the fix rejects each.
            fp = tmp / "firstpin"
            _init(fp)
            (fp / "qa").mkdir(parents=True, exist_ok=True)
            agents_bytes = ("A" * 40000).encode("utf-8")   # 40000 > the documented 32768 cap
            (fp / "AGENTS.md").write_bytes(agents_bytes)
            a_sha = hashlib.sha256(agents_bytes).hexdigest()
            a_len = len(agents_bytes)
            good_demo = ('agents-sha256 = "{}"\ndelivered-prefix-obligations = ["ob1", "ob2"]\n'
                         'floor-profile-obligations = ["ob1", "ob2", "ob3"]\n'.format(a_sha))
            (fp / FIRST_PIN_DEMO_REL).parent.mkdir(parents=True, exist_ok=True)
            (fp / FIRST_PIN_DEMO_REL).write_text(good_demo, encoding="utf-8")
            # The same well-formed content at a path other than the generated one (MINOR-1 of PR #454 QA).
            (fp / "qa" / "demo.toml").write_text(good_demo, encoding="utf-8")
            (fp / "qa" / "badsuperset.toml").write_text(
                'agents-sha256 = "{}"\ndelivered-prefix-obligations = ["ob1", "ob2", "obX"]\n'
                'floor-profile-obligations = ["ob1", "ob2"]\n'.format(a_sha), encoding="utf-8")
            # An integer literal past CPython's 4300-digit int-string limit (F-TOML-BARE-VALUEERROR-CLASS).
            big_text = "over-long = " + "9" * 4400 + "\n"
            (fp / "qa" / "bigint.toml").write_text(big_text, encoding="utf-8")
            # A marked, otherwise valid TOML: the self-test's injected tomllib raises RecursionError on it.
            deep_text = "deep = 1  # injected-overflow\n"
            (fp / "qa" / "deep.toml").write_text(deep_text, encoding="utf-8")
            _write_records(fp, "format-version = 1\n")
            _commit(fp, "candidate with AGENTS.md + demonstration")
            fp_commit = subprocess.run(["git", "-C", str(fp), "rev-parse", "HEAD"],
                                       check=True, capture_output=True, text=True).stdout.strip()

            def _ev(**over):
                body = {"candidate-sha": '"{}"'.format(fp_commit), "observed-measurement": str(a_len),
                        "cap-bytes": "32768", "prefix-superset": "true",
                        "demonstration": '"{}"'.format(FIRST_PIN_DEMO_REL),
                        "agents-sha256": '"{}"'.format(a_sha)}
                body.update(over)
                p = fp / "ev-{}.toml".format(len(list(fp.glob("ev-*.toml"))))
                p.write_text("".join("{} = {}\n".format(k, v) for k, v in body.items()), encoding="utf-8")
                return str(p)

            if _first_pin_evidence_findings(fp, fp_commit, _ev()):
                failures.append("first-pin evidence: a well-formed candidate-bound artifact expected no "
                                "finding (findings 5/8)")
            if not any("REQUIRED" in f for f in _first_pin_evidence_findings(fp, fp_commit, None)):
                failures.append("first-pin evidence: a missing --evidence must be flagged (finding 8)")
            # (finding 5) a fake digest, a wrong measurement, a cap != documented, and a nonexistent
            # demonstration are each caught against the recomputed candidate AGENTS.md.
            if not any("does not match" in f for f in _first_pin_evidence_findings(
                    fp, fp_commit, _ev(**{"agents-sha256": '"{}"'.format("d" * 64)}))):
                failures.append("first-pin evidence: a fake agents-sha256 must be caught against the "
                                "recomputed candidate digest (finding 5)")
            if not any("byte count" in f for f in _first_pin_evidence_findings(
                    fp, fp_commit, _ev(**{"observed-measurement": "999999999"}))):
                failures.append("first-pin evidence: a wrong observed-measurement must be caught against the "
                                "recomputed byte count (finding 5)")
            if not any("documented default cap" in f for f in _first_pin_evidence_findings(
                    fp, fp_commit, _ev(**{"cap-bytes": "1"}))):
                failures.append("first-pin evidence: cap-bytes must equal the documented default (finding 5)")
            # A well-formed demonstration at any path other than the generated one is a finding: pre-tag
            # accepts only the derived, drift-gated FIRST_PIN_DEMO_REL.
            if not any("must be the generated" in f for f in _first_pin_evidence_findings(
                    fp, fp_commit, _ev(**{"demonstration": '"qa/demo.toml"'}))):
                failures.append("first-pin evidence: a demonstration path other than {} must be caught (fail "
                                "closed)".format(FIRST_PIN_DEMO_REL))
            if not any("does not resolve" in f for f in _first_pin_evidence_findings(
                    fp, fp_commit, _ev(**{"demonstration": '"qa/nonexistent.toml"'}))):
                failures.append("first-pin evidence: a nonexistent demonstration reference must be caught "
                                "(finding 5)")
            # (finding 5) a demonstration whose floor is NOT a superset of the delivered prefix is caught.
            if not any("NOT a superset" in f for f in _first_pin_evidence_findings(
                    fp, fp_commit, _ev(**{"demonstration": '"qa/badsuperset.toml"'}))):
                failures.append("first-pin evidence: a floor profile that is not a superset of the delivered "
                                "prefix must be caught (finding 5)")
            # (finding 5) AGENTS.md not retrievable from the candidate -> exit 2 (a GateError).
            try:
                _first_pin_evidence_findings(pt, pt_commit, _ev())
                failures.append("first-pin evidence: a candidate without AGENTS.md must raise (exit 2)")
            except GateError:
                pass

            # (F-TOML-BARE-VALUEERROR-CLASS) an integer literal past CPython's 4300-digit int-string limit
            # makes tomllib raise a BARE ValueError (not TOMLDecodeError). Each of the four gate parse sites
            # (the first-pin evidence artifact, its demonstration, the QA attestation, and a git-shown TOML)
            # must still fail closed as GateError (exit 2); narrowing any one back to (UnicodeDecodeError,
            # TOMLDecodeError) lets the ValueError escape. The digit limit is pinned to the default 4300
            # (test-hermeticity) and restored in finally.
            # The same four sites must fail closed on the class's RecursionError member (a parser overflow), and the
            # refusal must come from that site's parse handler (its message, or the overflow it interpolates).
            # The overflow is INJECTED (tomllib.loads and tomllib.load raise RecursionError on a marked,
            # otherwise valid input) rather than provoked by a deeply nested body: the depth at which tomllib
            # overflows is an interpreter limit, so a fixed body overflows under one recursion limit and parses
            # (or trips an unrelated refusal) under another.
            big_cases = []
            for kind, text, rel in (("over-long integer", big_text, "qa/bigint.toml"),
                                    ("parser overflow", deep_text, "qa/deep.toml")):
                ev_path = fp / "{}-evidence.toml".format(rel[3:-5])
                ev_path.write_text(text, encoding="utf-8")
                ev_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
                needle = "injected parser overflow" if text is deep_text else ""
                big_cases += [
                    (kind + " evidence artifact", needle,
                     lambda ev_path=ev_path: _first_pin_evidence_findings(fp, fp_commit, str(ev_path))),
                    (kind + " demonstration", needle and "is not offline-evaluable (does not parse)",
                     lambda rel=rel: _first_pin_evidence_findings(fp, fp_commit, _ev(**{"demonstration": '"{}"'.format(rel)}))),
                    (kind + " QA attestation", needle,
                     lambda ev_path=ev_path, ev_sha=ev_sha: qa_layers(str(ev_path), ev_sha, fp_commit)),
                    (kind + " git-shown TOML", needle, lambda rel=rel: _show_toml(fp, fp_commit, rel))]
            prev_digits = sys.get_int_max_str_digits()
            sys.set_int_max_str_digits(4300)
            real_loads, real_load = tomllib.loads, tomllib.load

            def overflowing_loads(text, **kwargs):
                if "injected-overflow" in text:
                    raise RecursionError("injected parser overflow")
                return real_loads(text, **kwargs)

            tomllib.loads = overflowing_loads
            tomllib.load = lambda fp, **kwargs: overflowing_loads(fp.read().decode("utf-8"), **kwargs)
            try:
                for big_label, big_needle, big_call in big_cases:
                    try:
                        big_call()
                        failures.append("{}: expected GateError (exit 2), got a result".format(big_label))
                    except GateError as exc:
                        if big_needle not in str(exc):
                            failures.append("{}: GateError without the parse handler's finding ({})".format(big_label, exc))
                    except (ValueError, RecursionError) as exc:
                        failures.append("{}: a bare {} escaped the parse (exit 2 expected)".format(
                            big_label, type(exc).__name__))
            finally:
                tomllib.loads, tomllib.load = real_loads, real_load
                sys.set_int_max_str_digits(prev_digits)

            # (round-4 finding 7) _show_bytes distinguishes a genuinely ABSENT path (None) from a git
            # resolution/infrastructure failure (GateError), so a git error is never downgraded to a finding.
            if _show_bytes(pt, pt_commit, "no/such/path.toml") is not None:
                failures.append("_show_bytes: a genuinely absent path must return None (finding 7)")
            try:
                _show_bytes(pt, "f" * 40, "AGENTS.md")   # a valid-syntax but unresolvable ref
                failures.append("_show_bytes: an unresolvable ref must raise GateError, not return None "
                                "(finding 7)")
            except GateError:
                pass

            # A FULL-PACK genesis candidate built from the staged tree (the index), so a staged change is judged:
            # run_pre_tag
            # WITHOUT --first-pin still AUTO-REQUIRES first-pin evidence (finding 5), and reproduce_gate runs
            # on the RAW-materialized + fresh-init candidate (finding 1, no worktree). The raw materialization
            # and reproduce both exercise the round-4 cannot-evaluate propagation on the real toolchain.
            # A REAL-repository read: checkout_index_tar reads no git configuration of the user or the
            # system and names this checkout as its one trust entry (a foreign-owned one is read too).
            arch, arch_reason = checkout_index_tar(repo_root())
            if arch is None:
                # checkout_index_tar gave no tree: it refused the path or the index (a sparse,
                # unmerged or empty one, or an intent-only entry, say), an object was missing or bad,
                # or a git call failed. That is a SELF-TEST FAILURE, never a silent skip that still
                # reports full PASS.
                errors.append("the index tree read failed ({}); the genesis "
                              "run_pre_tag archive-backed case cannot be verified, so the self-test is "
                              "cannot-evaluate (exit 2) rather than silently skipping it".format(
                                  arch_reason))
            else:
                import tarfile
                gcand = tmp / "genesis-candidate"
                gcand.mkdir()
                try:
                    with tarfile.open(fileobj=io.BytesIO(arch), mode="r:") as tf:
                        tf.extractall(gcand)
                    # test-hermeticity: this candidate is GENESIS (zero-row releases, manifest genesis = true)
                    # and asserts NO 1.0.0 release-order row, so no 1.0.0 pin is needed (pinning it to 1.0.0
                    # would leave a changelog release row against a zero-row releases record, tripping the
                    # candidate's own reproduce checks to cannot-evaluate); only fixtures that assert a fixed
                    # 1.0.0 row are pinned. The verdict does depend on the tree STATE: between release cuts
                    # HEAD is a development tree (VERSION and the manifest release-version X.Y.Z-dev, an open
                    # changelog [unreleased]), and run_pre_tag's strict candidate-manifest read refuses that
                    # exit 2 ("is a development version") before the first-pin auto-require this case tests.
                    # So the archive is normalized to the cut state a real candidate carries (RELEASING step 1
                    # leaves no [unreleased], so VERSION is the newest [[release]], a bare X.Y.Z): the table
                    # is dropped and every version-bearing output is regenerated by the fixture's own
                    # generators, keeping the tree internally self-consistent at whatever state HEAD is in.
                    # The development refusal keeps its OWN case below, on a development tree derived from
                    # this one, so each rule is tested by itself.
                    gchangelog = gcand / "changelog.toml"
                    gchangelog.write_text(_strip_unreleased_table(gchangelog.read_text(encoding="utf-8")),
                                          encoding="utf-8")
                    gcut = None
                    ok = all(subprocess.run(["git", "-C", str(gcand), *a], capture_output=True,
                                            env=_fresh_git_env()).returncode == 0
                             for a in (["init", "-q"],
                                       ["-c", "user.name=t", "-c", "user.email=t@e.invalid", "add", "-A"]))
                    if ok:
                        gver = _regen_fixture_version_outputs(gcand, "genesis cut candidate", failures,
                                                              _fresh_git_env())
                        if gver is not None:
                            gcut = _parse(gver[:-1]) if gver.endswith("\n") else None
                            if gcut is None:
                                failures.append("fixture setup (genesis cut candidate): the normalized "
                                                "archive's VERSION {!r} is not a bare X.Y.Z, so the case "
                                                "would not test a cut candidate".format(gver))
                    if ok and gcut is not None:
                        ok = all(subprocess.run(["git", "-C", str(gcand), *a], capture_output=True,
                                                env=_fresh_git_env()).returncode == 0
                                 for a in (["init", "-q"],
                                           ["-c", "user.name=t", "-c", "user.email=t@e.invalid", "add", "-A"],
                                           ["-c", "user.name=t", "-c", "user.email=t@e.invalid", "commit",
                                            "-q", "-m", "genesis", "--no-verify"]))
                    if ok and gcut is not None:
                        gsha = subprocess.run(["git", "-C", str(gcand), "rev-parse", "HEAD"],
                                              capture_output=True, text=True).stdout.strip()
                        gqa_body = ('candidate-sha = "{}"\n\n'.format(gsha) + "".join(
                            '[[family]]\nname = "{}"\nobserved-model = "{}"\nfinished-signal = true\nverdict = "PASS"\n'
                            'unresolved-blockers = 0\ntimestamps-utc = [100]\n\n'.format(n, m)
                            for n, m in _FIXTURE_LEGS))
                        # The QA object lives outside the candidate tree, so the development commit below
                        # does not pick it up.
                        gqa = tmp / "genesis-qa.toml"
                        gqa.write_text(gqa_body, encoding="utf-8")
                        gqa_sha = hashlib.sha256(gqa_body.encode("utf-8")).hexdigest()
                        # no --first-pin, no evidence: the genesis auto-require makes it exit 1 (REQUIRED),
                        # never exit 0 without that evidence. The REQUIRED finding must be the ONLY
                        # finding, so no other rule failing the candidate can stand in for it.
                        rc, gout, gerr = _run_pre_tag_captured(gcand, gsha, str(gqa), gqa_sha, False, None)
                        if (rc != 1 or "first-pin: --evidence is REQUIRED" not in gout
                                or "FAIL: 1 release-build finding(s) [pre-tag]" not in gout):
                            failures.append("genesis run_pre_tag without --first-pin must AUTO-REQUIRE "
                                            "evidence and fail exit 1 with that as its only "
                                            "finding, on a cut candidate at {}; got {} (stdout: {!r}; "
                                            "stderr: {!r})".format(gver.strip(), rc, gout.strip()[-600:],
                                                                   gerr.strip()[-300:]))
                        # The development refusal, by itself: the same tree reopened for development
                        # (RELEASING step 8: [unreleased] one patch above the newest release, every
                        # version-bearing output regenerated) is refused exit 2 at the strict
                        # candidate-manifest read, naming the development version, before the evidence
                        # requirement or reproduce runs.
                        gnext = "{}.{}.{}".format(gcut[0], gcut[1], gcut[2] + 1)
                        with gchangelog.open("a", encoding="utf-8") as fh:
                            fh.write('\n[unreleased]\nversion = "{}"\n'.format(gnext))
                        dver = _regen_fixture_version_outputs(gcand, "genesis development candidate",
                                                              failures, _fresh_git_env())
                        if dver is not None and dver != gnext + DEV_SUFFIX + "\n":
                            failures.append("fixture setup (genesis development candidate): the reopened "
                                            "tree's VERSION is {!r}, not {!r}".format(
                                                dver, gnext + DEV_SUFFIX + "\n"))
                        elif dver is not None:
                            if not all(subprocess.run(["git", "-C", str(gcand), *a], capture_output=True,
                                                      env=_fresh_git_env()).returncode == 0
                                       for a in (["-c", "user.name=t", "-c", "user.email=t@e.invalid",
                                                  "add", "-A"],
                                                 ["-c", "user.name=t", "-c", "user.email=t@e.invalid",
                                                  "commit", "-q", "-m", "development", "--no-verify"])):
                                errors.append("the genesis development candidate could not be "
                                              "committed; the archive-backed development case cannot be "
                                              "verified, so the self-test is cannot-evaluate (exit 2)")
                            else:
                                dsha = subprocess.run(["git", "-C", str(gcand), "rev-parse", "HEAD"],
                                                      capture_output=True, text=True).stdout.strip()
                                dwant = "candidate {}: release-version '{}' is a development version".format(
                                    MANIFEST_REL, gnext + DEV_SUFFIX)
                                rc, dout, derr = _run_pre_tag_captured(gcand, dsha, str(gqa), gqa_sha,
                                                                       False, None)
                                if rc != 2 or dwant not in derr:
                                    failures.append("genesis run_pre_tag on a development candidate must be "
                                                    "refused exit 2 naming {!r}; got {} (stdout: {!r}; "
                                                    "stderr: {!r})".format(dwant, rc, dout.strip()[-300:],
                                                                           derr.strip()[-300:]))
                                # The pre-tag disclosure, read from run_pre_tag's own stdout: an unrecorded
                                # annotated v0.0.1 (on the development commit, not the candidate) is the
                                # only existing tag, its ids swapped into the pinned exemption. Over zero
                                # rows it would be the in-flight release; pre-tag judges coverage as it
                                # will stand once the candidate's tag exists, so the exemption applies and
                                # exactly one disclosure line is printed, the first-pin requirement staying
                                # the only finding. A pre-tag that drops `pending`, suppresses the helper's
                                # stdout or bypasses the helper fails here.
                                xtag = subprocess.run(["git", "-C", str(gcand), "-c", "user.name=t", "-c",
                                                       "user.email=t@e.invalid", "tag", "-a", "v0.0.1", "-m",
                                                       "v0.0.1", dsha], capture_output=True,
                                                      env=_fresh_git_env())
                                xtobj = subprocess.run(["git", "-C", str(gcand), "rev-parse",
                                                        "refs/tags/v0.0.1"], capture_output=True,
                                                       text=True).stdout.strip()
                                if xtag.returncode != 0 or not xtobj:
                                    errors.append("the pre-tag disclosure fixture tag v0.0.1 could not be "
                                                  "created; the case cannot be verified, so the self-test "
                                                  "is cannot-evaluate (exit 2)")
                                else:
                                    rc, xout, xerr = _with_exemption_pin(
                                        ("v0.0.1", xtobj, dsha),
                                        lambda: _run_pre_tag_captured(gcand, gsha, str(gqa), gqa_sha, False,
                                                                      None))
                                    xlines = _disclosure_lines(xout, "v0.0.1")
                                    if (rc != 1 or len(xlines) != 1 or xtobj not in xlines[0]
                                            or "first-pin: --evidence is REQUIRED" not in xout
                                            or "FAIL: 1 release-build finding(s) [pre-tag]" not in xout):
                                        failures.append("v1.0.5 exemption (pre-tag stdout): run_pre_tag over "
                                                        "an exempt v0.0.1 below the candidate must exit 1 "
                                                        "with the first-pin requirement as its only finding "
                                                        "and print exactly one line starting "
                                                        "'release-build: tag-coverage EXEMPT v0.0.1' naming "
                                                        "{}; got {} (stdout: {!r}; stderr: {!r})".format(
                                                            xtobj, rc, xout.strip()[-600:],
                                                            xerr.strip()[-300:]))
                    elif ok:
                        pass  # a fixture-setup failure is already recorded in `failures`
                    else:
                        errors.append("(finding 2) the genesis archive candidate could not be built "
                                      "(git init/add/commit failed); the archive-backed case cannot be "
                                      "verified, so the self-test is cannot-evaluate (exit 2)")
                except Exception as exc:  # noqa: BLE001
                    # (round-9 finding 2) a caught fixture exception is a SELF-TEST FAILURE, never a silent
                    # skip: the archive-backed case did not reach its verdict.
                    errors.append("(finding 2) the genesis run_pre_tag archive-backed case raised and "
                                  "could not be verified ({}); the self-test is cannot-evaluate (exit 2) "
                                  "rather than silently skipping it".format(exc))

            # (round-4 finding 4) a first-pin candidate whose check_clauses --genesis is CANNOT-EVALUATE
            # (a corrupt inventory, child exit 2) must raise GateError -> exit 2, not append a finding. The
            # candidate carries a valid AGENTS.md + demonstration (so evidence binds) but a clauses.toml with
            # no [[clause]] array (check_clauses load_inventory -> exit 2).
            ce = tmp / "firstpin-cannoteval"
            _init(ce)
            (ce / "qa").mkdir(parents=True, exist_ok=True)
            ce_agents = ("A" * 40000).encode("utf-8")
            (ce / "AGENTS.md").write_bytes(ce_agents)
            ce_sha = hashlib.sha256(ce_agents).hexdigest()
            (ce / FIRST_PIN_DEMO_REL).parent.mkdir(parents=True, exist_ok=True)
            (ce / FIRST_PIN_DEMO_REL).write_text(
                'agents-sha256 = "{}"\ndelivered-prefix-obligations = ["ob1"]\n'
                'floor-profile-obligations = ["ob1"]\n'.format(ce_sha), encoding="utf-8")
            (ce / ".aiqt" / "core").mkdir(parents=True, exist_ok=True)
            (ce / ".aiqt" / "core" / "clauses.toml").write_text("format-version = 1\n", encoding="utf-8")
            (ce / ".aiqt" / "core" / "id-history.toml").write_text("", encoding="utf-8")
            _write_records(ce, "format-version = 1\n")
            _commit(ce, "cannot-eval candidate")
            ce_commit = subprocess.run(["git", "-C", str(ce), "rev-parse", "HEAD"],
                                       check=True, capture_output=True, text=True).stdout.strip()
            ce_ev = ce / "ev.toml"
            ce_ev.write_text(
                'candidate-sha = "{}"\nobserved-measurement = 40000\ncap-bytes = 32768\n'
                'prefix-superset = true\ndemonstration = "{}"\nagents-sha256 = "{}"\n'.format(
                    ce_commit, FIRST_PIN_DEMO_REL, ce_sha), encoding="utf-8")
            try:
                _first_pin_findings(ce, ce_commit, str(ce_ev))
                failures.append("first-pin: a check_clauses cannot-evaluate (child exit 2) must raise "
                                "GateError (exit 2), not append a finding (finding 4)")
            except GateError:
                pass

            # === ROUND-5 build fixtures ==============================================================
            # (finding 2) dormancy requires zero TAGS and zero rows, and a lightweight release tag is
            # disallowed. Zero rows + a LIGHTWEIGHT v1.0.0 arms the gate and is flagged (was exit 0).
            lwz = tmp / "lightweight-zero"
            _init(lwz)
            _write_records(lwz, "format-version = 1\n")   # zero-row releases + a valid manifest
            _commit(lwz, "zero-row")
            subprocess.run(["git", "-C", str(lwz), "tag", "v1.0.0"],  # lightweight
                           check=True, capture_output=True, text=True)
            if _run_audit_quiet(lwz) != 1:
                failures.append("audit zero-row + lightweight v1.0.0 must arm and flag exit 1 (round-5 "
                                "finding 2), not dormant NOT APPLICABLE")

            # (finding 2) a valid attested v1.0.0 row PLUS an UNRECORDED lightweight v0.9.0 -> flagged.
            un = tmp / "unrecorded-lightweight"
            _init(un)
            _write_records(un, "format-version = 1\n")
            _commit(un, "genesis release tree")
            subprocess.run(["git", "-C", str(un), "tag", "-a", "v1.0.0", "-m", "release 1.0.0"],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            subprocess.run(["git", "-C", str(un), "tag", "v0.9.0"],  # unrecorded lightweight
                           check=True, capture_output=True, text=True)
            un_tag = subprocess.run(["git", "-C", str(un), "rev-parse", "refs/tags/v1.0.0"],
                                    check=True, capture_output=True, text=True).stdout.strip()
            un_commit = subprocess.run(["git", "-C", str(un), "rev-parse", "refs/tags/v1.0.0^{commit}"],
                                       check=True, capture_output=True, text=True).stdout.strip()
            un_tagger = _tagger_epoch(un, "v1.0.0")
            (un / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                'tag_object_sha = "{}"\ncommit_sha = "{}"\nqa-sha256 = "{}"\n'
                'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [{}]\n'.format(
                    un_tag, un_commit, "c" * 64, un_tagger - 100), encoding="utf-8")
            if _run_audit_quiet(un) != 1:
                failures.append("audit valid row + unrecorded lightweight v0.9.0 must flag exit 1 "
                                "(round-5 finding 2)")

            # (finding 3) a RAW invalid-UTF-8 release tag ref: git tag -l is decoded under a strict boundary,
            # so cannot-evaluate is exit 2, never an uncaught UnicodeDecodeError crash. Skipped (no false
            # pass) where git rejects the raw byte in a ref name.
            u8 = tmp / "invalid-utf8-tag"
            _init(u8)
            _write_records(u8, "format-version = 1\n")   # zero-row releases + a valid manifest
            _commit(u8, "zero-row")
            u8_commit = subprocess.run(["git", "-C", str(u8), "rev-parse", "HEAD"],
                                       check=True, capture_output=True, text=True).stdout.strip()
            ur = subprocess.run([b"git", b"-C", str(u8).encode(), b"update-ref",
                                 b"refs/tags/v1.0.0\xff", u8_commit.encode()],
                                capture_output=True, env={"GIT_CONFIG_GLOBAL": os.devnull,
                                                          "GIT_CONFIG_SYSTEM": os.devnull})
            if ur.returncode == 0:
                if _run_audit_quiet(u8) != 2:
                    failures.append("audit invalid-UTF-8 release tag must fail closed exit 2, not crash "
                                    "(round-5 finding 3)")
            else:
                print("SELF-TEST NOTE: git rejected a raw invalid-UTF-8 ref; that finding-3 case was "
                      "SKIPPED", file=sys.stderr)
            # _git_out decode boundary (round-5 finding 3): invalid-UTF-8 git output raises GateError.
            class _FakeProc:
                returncode = 0
                stdout = b"\xff\xfe not utf-8"
            try:
                _git_out(_FakeProc(), "unit")
                failures.append("_git_out: invalid-UTF-8 git output must raise GateError (round-5 finding 3)")
            except GateError:
                pass

            # (finding 1) a TAGGED tree whose manifest carries a bogus artifact-row key -> strict_manifest
            # rejects the exact kind-specific keyset, audit exit 2 (was exit 0).
            bm = tmp / "bogus-tagged-manifest"
            _init(bm)
            (bm / ".aiqt" / "core").mkdir(parents=True, exist_ok=True)
            (bm / RELEASES_REL).write_text("format-version = 1\n", encoding="utf-8")
            (bm / MANIFEST_REL).write_text(
                'format-version = 1\nrelease-version = "1.0.0"\ngenesis = true\ntree-sha256 = "{h}"\n'
                'sources = []\n\n[[artifacts]]\nartifact-id = "x"\npath = "p"\nkind = "file"\n'
                'sha256 = "{h}"\nbogus = "y"\n'.format(h="a" * 64), encoding="utf-8")
            _commit(bm, "genesis tree with a bogus artifact key")
            subprocess.run(["git", "-C", str(bm), "tag", "-a", "v1.0.0", "-m", "release 1.0.0"],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            bm_tag = subprocess.run(["git", "-C", str(bm), "rev-parse", "refs/tags/v1.0.0"],
                                    check=True, capture_output=True, text=True).stdout.strip()
            bm_commit = subprocess.run(["git", "-C", str(bm), "rev-parse", "refs/tags/v1.0.0^{commit}"],
                                       check=True, capture_output=True, text=True).stdout.strip()
            bm_tagger = _tagger_epoch(bm, "v1.0.0")
            (bm / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                'tag_object_sha = "{}"\ncommit_sha = "{}"\nqa-sha256 = "{}"\n'
                'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [{}]\n'.format(
                    bm_tag, bm_commit, "c" * 64, bm_tagger - 100), encoding="utf-8")
            if _run_audit_quiet(bm) != 2:
                failures.append("audit tagged manifest with a bogus artifact key must fail closed exit 2 "
                                "(round-5 finding 1)")

            # (finding 4) an injected mkdtemp failure in reproduce_gate is cannot-evaluate -> GateError.
            import tempfile as _tf
            _orig_mkdtemp = _tf.mkdtemp
            _tf.mkdtemp = lambda *a, **k: (_ for _ in ()).throw(OSError("injected: no temp dir"))
            try:
                reproduce_gate(repo_root(), "HEAD")
                failures.append("reproduce_gate: an mkdtemp OSError must raise GateError (round-5 finding 4)")
            except GateError:
                pass
            finally:
                _tf.mkdtemp = _orig_mkdtemp

            # (finding 5) a symlink-LOOP --evidence path is unusable -> GateError (exit 2), not a "does not
            # exist" finding. Only a genuine FileNotFoundError establishes absence.
            loop = tmp / "evidence-loop.toml"
            try:
                os.symlink(loop, loop)   # self-referential loop
                loop_made = True
            except OSError:
                loop_made = False
            if loop_made:
                try:
                    _first_pin_evidence_findings(bm, bm_commit, str(loop))
                    failures.append("first-pin evidence: a symlink-loop path must raise GateError (exit 2), "
                                    "not a finding (round-5 finding 5)")
                except GateError:
                    pass

            # === ROUND-6 build fixtures ==============================================================
            # (finding 1) THE INVARIANT: the manifest is strict-validated in EVERY mode before any verdict.
            # A zero-row audit with a malformed WORKING-TREE manifest is exit 2 (was a dormant exit 0), and a
            # post-tag with a malformed ATTESTATION-COMMIT manifest is exit 2 (post-tag read only releases).
            am = tmp / "audit-bad-manifest"
            _init(am)
            _write_records(am, "format-version = 1\n",
                           _valid_manifest().replace("format-version = 1", "format-version = 999", 1))
            _commit(am, "zero-row with a malformed manifest")
            if _run_audit_quiet(am) != 2:
                failures.append("audit zero-row with a malformed manifest must fail closed exit 2 BEFORE "
                                "dormancy (round-6 finding 1)")
            # post-tag malformed attestation-commit manifest: reuse the clean post-tag repo (pt) but rewrite
            # its manifest to a bogus one and commit, then run post-tag -> exit 2.
            (pt / MANIFEST_REL).write_text(
                _valid_manifest().replace("format-version = 1", "format-version = 999", 1),
                encoding="utf-8")
            _commit(pt, "malformed attestation manifest")
            if _run_post_tag_quiet(pt, None, str(qa_file)) != 2:
                failures.append("post-tag with a malformed attestation-commit manifest must fail closed "
                                "exit 2 (round-6 finding 1)")

            # (finding 4) a zero-row repo with TWO annotated tags (v1.0.0 AND v1.1.0): only the highest is
            # in-flight, so v1.0.0 is a missing-attestation-row finding, exit 1 (was PASS).
            two = tmp / "two-annotated-zero"
            _init(two)
            _write_records(two, "format-version = 1\n")
            _commit(two, "zero-row")
            for v in ("1.0.0", "1.1.0"):
                subprocess.run(["git", "-C", str(two), "tag", "-a", "v" + v, "-m", v],
                               check=True, capture_output=True, text=True,
                               env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            if _run_audit_quiet(two) != 1:
                failures.append("audit zero-row with annotated v1.0.0 AND v1.1.0 must flag v1.0.0 as a "
                                "missing attestation row, exit 1 (round-6 finding 4)")

            # (finding 5) a SYMBOLIC --candidate-sha (HEAD) is rejected exit 2 before any reproduction/QA
            # (an immutable full commit id is required).
            sym = tmp / "symbolic-candidate"
            _init(sym)
            _write_records(sym, "format-version = 1\n")
            _commit(sym, "candidate")
            sym_qa = sym / "qa.toml"
            sym_qa.write_text('candidate-sha = "HEAD"\n', encoding="utf-8")
            if _run_pre_tag_quiet(sym, "HEAD", str(sym_qa),
                                  hashlib.sha256(sym_qa.read_bytes()).hexdigest(), False, None) != 2:
                failures.append("pre-tag with a symbolic --candidate-sha HEAD must be rejected exit 2 "
                                "(round-6 finding 5)")

            # === ROUND-7 build fixtures ==============================================================
            # (finding 1) THE SHARED strict_manifest rejects a non-canonical source path in the build gate
            # too: a working-tree manifest with a "../escape" source path fails the audit exit 2.
            esc = tmp / "audit-escape-path"
            _init(esc)
            (esc / ".aiqt" / "core").mkdir(parents=True, exist_ok=True)
            (esc / RELEASES_REL).write_text("format-version = 1\n", encoding="utf-8")
            (esc / MANIFEST_REL).write_text(
                'format-version = 1\nrelease-version = "1.0.0"\ngenesis = true\ntree-sha256 = "{h}"\n\n'
                '[[sources]]\npath = "../escape"\nbytes = 1\nsha256 = "{h}"\n\nartifacts = []\n'.format(
                    h="a" * 64), encoding="utf-8")
            _commit(esc, "escape path manifest")
            if _run_audit_quiet(esc) != 2:
                failures.append("audit manifest with a ../escape source path must fail closed exit 2 "
                                "(round-7 finding 1)")

            # === ROUND-8 build fixtures (synthetic; the recompute-dependent post-tag cases are in the
            # archive-based attestation-commit block) =================================================
            # (#5) --pre-tag rejects an ALREADY-TAGGED candidate: a release tag that already peels to the
            # candidate commit is a before-tag stage violation. An untagged candidate is not flagged.
            r8t = tmp / "r8-already-tagged"
            _init(r8t)
            _write_records(r8t, "format-version = 1\n")
            _commit(r8t, "candidate tree")
            r8t_cand = subprocess.run(["git", "-C", str(r8t), "rev-parse", "HEAD"],
                                      check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "-C", str(r8t), "tag", "-a", "v1.0.0", "-m", "1.0.0"],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            if not any("already peels" in f for f in _already_tagged_findings(r8t, r8t_cand)):
                failures.append("(#5) an already-tagged candidate must be flagged by pre-tag")
            (r8t / "marker.txt").write_text("x", encoding="utf-8")
            _commit(r8t, "second commit")
            r8t_cand2 = subprocess.run(["git", "-C", str(r8t), "rev-parse", "HEAD"],
                                       check=True, capture_output=True, text=True).stdout.strip()
            if _already_tagged_findings(r8t, r8t_cand2):
                failures.append("(#5) an untagged candidate must NOT be flagged as already-tagged")

            # (#6) SPLIT-VIEW: the kind/peel/chronology are taken from the RECORDED immutable tag_object_sha,
            # never a re-read of the mutable ref. Record tag_object_sha=A2 (an annotated tag object peeling to
            # commit C == the recorded commit_sha) while refs/tags/v1.0.0 points at a DIFFERENT tag A peeling
            # to commit B. The recorded objects are internally consistent, so the fix reports ONLY the ref-vs-
            # recorded mismatch and NOT a spurious commit_sha mismatch; the pre-fix code peeled the REF and
            # wrongly reported a commit_sha mismatch too.
            sv = tmp / "r8-split-view"
            _init(sv)
            _write_records(sv, "format-version = 1\n")
            _commit(sv, "tree A")
            subprocess.run(["git", "-C", str(sv), "tag", "-a", "v1.0.0", "-m", "1.0.0"],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            (sv / "marker.txt").write_text("c", encoding="utf-8")
            _commit(sv, "tree C")
            sv_commitC = subprocess.run(["git", "-C", str(sv), "rev-parse", "HEAD"],
                                        check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "-C", str(sv), "tag", "-a", "v0.9.0", "HEAD", "-m", "0.9.0"],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            sv_a2 = subprocess.run(["git", "-C", str(sv), "rev-parse", "refs/tags/v0.9.0"],
                                   check=True, capture_output=True, text=True).stdout.strip()
            sv_row = {"version": "1.0.0", "tag": "v1.0.0", "tag_object_sha": sv_a2, "commit_sha": sv_commitC}
            sv_findings, _sv_g = _validate_tag_row(sv, sv_row, [])
            if not any("records tag_object_sha" in f for f in sv_findings):
                failures.append("(#6) a ref not matching the recorded tag_object_sha must be flagged")
            if any("commit_sha does not match" in f for f in sv_findings):
                failures.append("(#6) the peel must use the RECORDED tag_object_sha; internally-consistent "
                                "recorded objects must NOT report a commit_sha mismatch")

            # (#3) TAGGED RELEASE-ORDER CONTENTS: a genesis release whose TAGGED tree carries a spurious prior
            # release row (instead of the required zero rows) is flagged. The release's own row is appended
            # only in the post-tag attestation commit. Audit exit 1 (the pre-fix gate read only the tagged
            # manifest and cleaned).
            pfx = tmp / "r8-tagged-prefix"
            _init(pfx)
            (pfx / ".aiqt" / "core").mkdir(parents=True, exist_ok=True)
            (pfx / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "0.9.0"\ntag = "v0.9.0"\n'
                'tag_object_sha = "{a}"\ncommit_sha = "{b}"\nqa-sha256 = "{c}"\n'
                'qa-store-path = "qa/0.9.0.toml"\nattestation-timestamps = [1]\n'.format(
                    a="a" * 40, b="b" * 40, c="c" * 64), encoding="utf-8")
            (pfx / MANIFEST_REL).write_text(_valid_manifest(), encoding="utf-8")
            _commit(pfx, "release tree carrying a spurious prior row")
            subprocess.run(["git", "-C", str(pfx), "tag", "-a", "v1.0.0", "-m", "1.0.0"],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            pfx_tag = subprocess.run(["git", "-C", str(pfx), "rev-parse", "refs/tags/v1.0.0"],
                                     check=True, capture_output=True, text=True).stdout.strip()
            pfx_commit = subprocess.run(["git", "-C", str(pfx), "rev-parse", "refs/tags/v1.0.0^{commit}"],
                                        check=True, capture_output=True, text=True).stdout.strip()
            pfx_tagger = _tagger_epoch(pfx, pfx_tag)
            # the WORKING tree records the real genesis row for v1.0.0 (uncommitted); the tagged tree still
            # carries the spurious 0.9.0 row.
            (pfx / RELEASES_REL).write_text(
                'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                'tag_object_sha = "{}"\ncommit_sha = "{}"\nqa-sha256 = "{}"\n'
                'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [{}]\n'.format(
                    pfx_tag, pfx_commit, "c" * 64, pfx_tagger - 100), encoding="utf-8")
            if _run_audit_quiet(pfx) != 1:
                failures.append("(#3) a tagged tree whose releases.toml carries a spurious prior row (not the "
                                "required zero rows) must be flagged exit 1")

            # (finding 5) --attestation-commit must be a FULL immutable commit OID: a symbolic ref (HEAD) is
            # rejected exit 2 in post-tag.
            if _run_post_tag_quiet(pt, "HEAD", str(qa_file)) != 2:
                failures.append("post-tag with a symbolic --attestation-commit (HEAD) must be rejected "
                                "exit 2 (round-7 finding 5)")

            # === ROUND-9 build fixtures ==============================================================
            # (finding 1, end-to-end) a zero-row audit whose WORKING-TREE manifest carries a Unicode-digit
            # release-version ("1٢.0.0", an Arabic-Indic two) is malformed at the shared ASCII-only SemVer
            # parser -> exit 2, BEFORE the dormancy short-circuit. The pre-fix `\d`-based parser read it as
            # 12 and the zero-row audit returned clean exit 0.
            ud = tmp / "unicode-digit-manifest"
            _init(ud)
            _write_records(ud, "format-version = 1\n", _valid_manifest(release_version="1٢.0.0"))
            _commit(ud, "zero-row with a Unicode-digit release-version")
            if _run_audit_quiet(ud) != 2:
                failures.append("(finding 1) a zero-row audit with a Unicode-digit manifest release-version "
                                "must fail closed exit 2, not a clean dormant audit")

            # (finding 1, read_version) gen_manifest.read_version rejects a non-ASCII-digit VERSION too
            # (str.isdigit() is Unicode-true; .isascii() closes the gap), so a Unicode-digit version can
            # never seed the manifest release-version.
            rv = tmp / "read-version"
            rv.mkdir(parents=True, exist_ok=True)
            (rv / "VERSION").write_text("1٢.0.0\n", encoding="utf-8")
            try:
                gen_manifest.read_version(rv)
                failures.append("(finding 1) read_version must reject a Unicode-digit VERSION (GateError)")
            except gen_manifest.GateError:
                pass
            (rv / "VERSION").write_text("1.2.0\n", encoding="utf-8")
            try:
                if gen_manifest.read_version(rv) != "1.2.0":
                    failures.append("(finding 1) read_version must still accept a plain ASCII bare SemVer")
            except gen_manifest.GateError:
                failures.append("(finding 1) read_version must still accept a plain ASCII bare SemVer")
            # (development version) read_version admits exactly X.Y.Z-dev besides X.Y.Z (main between cuts)
            # and still refuses every other suffix.
            (rv / "VERSION").write_text("1.2.0-dev\n", encoding="utf-8")
            try:
                if gen_manifest.read_version(rv) != "1.2.0-dev":
                    failures.append("(development version) read_version must accept X.Y.Z-dev unchanged")
            except gen_manifest.GateError:
                failures.append("(development version) read_version must accept X.Y.Z-dev")
            for bad_suffix in ("1.2.0-rc1", "1.2.0-dev.0", "1.2.0-DEV", "1.2.0+dev", "1.2.0-dev-dev"):
                (rv / "VERSION").write_text(bad_suffix + "\n", encoding="utf-8")
                try:
                    gen_manifest.read_version(rv)
                    failures.append("(development version) read_version must refuse VERSION {!r} "
                                    "(GateError)".format(bad_suffix))
                except gen_manifest.GateError:
                    pass

            # === DEVELOPMENT-VERSION cases (test D) ==================================================
            # Between release cuts main's working tree declares X.Y.Z-dev. ONLY the audit's working-tree
            # manifest read admits it (development_ok=True); the candidate (pre-tag), tagged and attestation
            # manifests stay strict and refuse it exit 2 with the shared "is a development version" message.
            def _run_capture(fn, *args):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    rc = fn(*args)
                return rc, out.getvalue(), err.getvalue()

            dev_needle = "is a development version"
            # (D1) the shared validator: strict by default, development_ok=True admits exactly X.Y.Z-dev.
            dev_data = tomllib.loads(_valid_manifest(release_version="1.1.1-dev"))
            try:
                _release_schema.strict_manifest(dev_data, "dev manifest")
                failures.append("(D1) strict_manifest must refuse a -dev release-version by default")
            except SchemaError as exc:
                if dev_needle not in str(exc):
                    failures.append("(D1) strict_manifest refused a -dev release-version without the named "
                                    "message ({})".format(exc))
            try:
                _release_schema.strict_manifest(dev_data, "dev manifest", development_ok=True)
            except SchemaError as exc:
                failures.append("(D1) strict_manifest(development_ok=True) must accept X.Y.Z-dev ({})".format(
                    exc))
            try:
                _release_schema.strict_manifest(tomllib.loads(_valid_manifest(release_version="1.1.1-rc1")),
                                                "rc manifest", development_ok=True)
                failures.append("(D1) strict_manifest(development_ok=True) must still refuse -rc1")
            except SchemaError:
                pass

            # (D2) a zero-row audit of a development working tree is exit 0 (dormant); the same tree with a
            # -rc1 release-version stays exit 2 (development_ok admits only -dev).
            dz = tmp / "dev-zero-row"
            _init(dz)
            _write_records(dz, "format-version = 1\n", _valid_manifest(release_version="1.1.1-dev"))
            _commit(dz, "zero-row development tree")
            dz_rc, _o, dz_err = _run_capture(run_audit, dz)
            if dz_rc != 0:
                failures.append("(D2) an audit of a zero-row development tree (release-version 1.1.1-dev) "
                                "must be exit 0, got {} ({})".format(dz_rc, dz_err.strip()[-300:]))
            (dz / MANIFEST_REL).write_text(_valid_manifest(release_version="1.1.1-rc1"), encoding="utf-8")
            if _run_audit_quiet(dz) != 2:
                failures.append("(D2) an audit of a working tree with release-version 1.1.1-rc1 must stay "
                                "exit 2")

            # (D3) an ARMED audit: a development working tree (1.0.1-dev) over a tagged plain 1.0.0 release
            # is exit 0; the same audit where the TAGGED tree's manifest is 1.0.0-dev is exit 2 with the
            # named message (the tagged-tree read stays strict).
            for d3_tagged, d3_want in (("1.0.0", 0), ("1.0.0-dev", 2)):
                d3 = tmp / "dev-armed-{}".format(d3_tagged)
                _init(d3)
                _write_records(d3, "format-version = 1\n", _valid_manifest(release_version=d3_tagged))
                _commit(d3, "release tree")
                subprocess.run(["git", "-C", str(d3), "tag", "-a", "v1.0.0", "-m", "release 1.0.0"],
                               check=True, capture_output=True, text=True,
                               env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
                d3_tag = subprocess.run(["git", "-C", str(d3), "rev-parse", "refs/tags/v1.0.0"],
                                        check=True, capture_output=True, text=True).stdout.strip()
                d3_commit = subprocess.run(["git", "-C", str(d3), "rev-parse", "refs/tags/v1.0.0^{commit}"],
                                           check=True, capture_output=True, text=True).stdout.strip()
                (d3 / RELEASES_REL).write_text(_full_row(d3_tag, d3_commit, _tagger_epoch(d3, "v1.0.0") - 100),
                                               encoding="utf-8")
                (d3 / MANIFEST_REL).write_text(_valid_manifest(genesis="false", release_version="1.0.1-dev"),
                                               encoding="utf-8")
                d3_rc, _o, d3_err = _run_capture(run_audit, d3)
                # The refusal must come from the TAGGED-tree read (its label), not the working-tree read.
                d3_named = "tagged manifest for release 1.0.0: release-version '1.0.0-dev' " + dev_needle
                if d3_rc != d3_want or (d3_want == 2 and d3_named not in d3_err):
                    failures.append("(D3) an audit of a 1.0.1-dev working tree over a tagged tree whose "
                                    "manifest is {} must be exit {}{}, got {} ({})".format(
                                        d3_tagged, d3_want,
                                        " naming '{}'".format(d3_named) if d3_want == 2 else "",
                                        d3_rc, d3_err.strip()[-300:]))

            # (D4) a development pre-tag CANDIDATE (manifest 1.1.1-dev) is exit 2 with the named message,
            # before reproduction or QA.
            dc = tmp / "dev-candidate"
            _init(dc)
            _write_records(dc, "format-version = 1\n",
                           _valid_manifest(genesis="false", release_version="1.1.1-dev"))
            _commit(dc, "development candidate")
            dc_sha = subprocess.run(["git", "-C", str(dc), "rev-parse", "HEAD"],
                                    check=True, capture_output=True, text=True).stdout.strip()
            dc_qa = tmp / "dev-candidate-qa.toml"
            dc_qa.write_text('candidate-sha = "{}"\n'.format(dc_sha), encoding="utf-8")
            dc_rc, _o, dc_err = _run_capture(run_pre_tag, dc, dc_sha, str(dc_qa),
                                             hashlib.sha256(dc_qa.read_bytes()).hexdigest(), False, None)
            dc_named = "candidate {}: release-version '1.1.1-dev' {}".format(MANIFEST_REL, dev_needle)
            if dc_rc != 2 or dc_named not in dc_err:
                failures.append("(D4) a development pre-tag candidate (release-version 1.1.1-dev) must be "
                                "exit 2 naming '{}', got {} ({})".format(dc_named, dc_rc,
                                                                        dc_err.strip()[-300:]))

            # (D5) a candidate whose changelog.toml still carries [unreleased] gives a finding. Direct helper
            # legs: present -> finding; no table -> none; absent file -> none; unparseable -> GateError.
            uc = tmp / "unreleased-candidate"
            _init(uc)
            _write_records(uc, "format-version = 1\n",
                           _valid_manifest(genesis="false", release_version="1.1.1"))
            (uc / CHANGELOG_REL).write_text('[unreleased]\nversion = "1.1.1"\n', encoding="utf-8")
            _commit(uc, "candidate still carrying [unreleased]")
            uc_sha = subprocess.run(["git", "-C", str(uc), "rev-parse", "HEAD"],
                                    check=True, capture_output=True, text=True).stdout.strip()
            if not any("[unreleased]" in f for f in _candidate_unreleased_findings(uc, uc_sha)):
                failures.append("(D5) a candidate changelog.toml carrying [unreleased] must give a finding")
            if _candidate_unreleased_findings(dc, dc_sha):
                failures.append("(D5) a candidate without changelog.toml must give no [unreleased] finding")
            (uc / CHANGELOG_REL).write_text('[[release]]\nversion = "1.1.1"\n', encoding="utf-8")
            _commit(uc, "candidate with [unreleased] folded")
            uc_clean_sha = subprocess.run(["git", "-C", str(uc), "rev-parse", "HEAD"],
                                          check=True, capture_output=True, text=True).stdout.strip()
            if _candidate_unreleased_findings(uc, uc_clean_sha):
                failures.append("(D5) a candidate changelog.toml without [unreleased] must give no finding")
            (uc / CHANGELOG_REL).write_text("unreleased = = 1\n", encoding="utf-8")
            _commit(uc, "candidate with an unparseable changelog")
            uc_bad_sha = subprocess.run(["git", "-C", str(uc), "rev-parse", "HEAD"],
                                        check=True, capture_output=True, text=True).stdout.strip()
            try:
                _candidate_unreleased_findings(uc, uc_bad_sha)
                failures.append("(D5) an unparseable candidate changelog.toml must raise GateError (exit 2)")
            except GateError:
                pass
            # (D5, through run_pre_tag) the finding reaches the pre-tag report. A synthetic tree cannot pass
            # the reproduce gate (it needs the full pack registry, and the commit it materializes with git
            # ls-tree and cat-file carries the committed tooling, not this tree's), so reproduce_gate is
            # STUBBED to no findings for these two
            # runs only. The QA object is a clean two-vendor attestation bound to each candidate, and the
            # candidate is non-genesis, so no first-pin evidence is required: the [unreleased] candidate is
            # exit 1 naming [unreleased], and the folded control candidate is exit 0.
            real_reproduce = globals()["reproduce_gate"]
            globals()["reproduce_gate"] = lambda _root, _sha: []
            try:
                for u_sha, u_want in ((uc_sha, 1), (uc_clean_sha, 0)):
                    u_qa_body = ('candidate-sha = "{}"\n\n'.format(u_sha) + "".join(
                        '[[family]]\nname = "{}"\nobserved-model = "{}"\nfinished-signal = true\nverdict = "PASS"\n'
                        'unresolved-blockers = 0\ntimestamps-utc = [100]\n\n'.format(n, m)
                        for n, m in _FIXTURE_LEGS))
                    u_qa = tmp / "unreleased-qa-{}.toml".format(u_want)
                    u_qa.write_text(u_qa_body, encoding="utf-8")
                    u_rc, u_out, u_err = _run_capture(
                        run_pre_tag, uc, u_sha, str(u_qa),
                        hashlib.sha256(u_qa_body.encode("utf-8")).hexdigest(), False, None)
                    if u_rc != u_want or (u_want == 1 and "[unreleased]" not in u_out):
                        failures.append("(D5) run_pre_tag on a candidate {} [unreleased] must be exit {}, got "
                                        "{} ({})".format("carrying" if u_want else "without", u_want, u_rc,
                                                         (u_out + u_err).strip()[-300:]))
            finally:
                globals()["reproduce_gate"] = real_reproduce

            # (D6) the ATTESTATION-commit manifest stays strict: the pt attestation commit with a 1.0.0-dev
            # manifest is post-tag exit 2 with the named message.
            (pt / MANIFEST_REL).write_text(_valid_manifest(release_version="1.0.0-dev"), encoding="utf-8")
            _commit(pt, "development attestation manifest")
            pt_rc, _o, pt_err = _run_capture(run_post_tag, pt, None, str(qa_file))
            pt_named = "attestation {}: release-version '1.0.0-dev' {}".format(MANIFEST_REL, dev_needle)
            if pt_rc != 2 or pt_named not in pt_err:
                failures.append("(D6) a post-tag attestation commit whose manifest is 1.0.0-dev must be exit 2 "
                                "naming '{}', got {} ({})".format(pt_named, pt_rc, pt_err.strip()[-300:]))

            # (finding 4) a release tag whose ANNOTATED tag object targets a TREE (git tag -a v1.0.0 <tree>)
            # cannot peel to a commit. The pre-fix enumeration read only cat-file -t (still "tag") and the
            # zero-row audit returned clean exit 0 while `refs/tags/v1.0.0^{commit}` could never resolve;
            # the fix resolves the ref once and REQUIRES a commit peel, so this is cannot-evaluate exit 2.
            tt = tmp / "tree-targeted-tag"
            _init(tt)
            _write_records(tt, "format-version = 1\n")
            _commit(tt, "zero-row genesis tree")
            tt_tree = subprocess.run(["git", "-C", str(tt), "rev-parse", "HEAD^{tree}"],
                                     check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "-C", str(tt), "tag", "-a", "v1.0.0", tt_tree, "-m", "tree-targeted"],
                           check=True, capture_output=True, text=True,
                           env={"GIT_COMMITTER_DATE": "2000-01-01T00:00:00", **_env()})
            if _run_audit_quiet(tt) != 2:
                failures.append("(finding 4) a release tag whose annotated object targets a tree must fail "
                                "closed exit 2 (it cannot peel to a commit), not a clean audit")

            # (finding 6) THE ATTESTATION-COMMIT MODEL (maintainer-approved): tag the pre-attestation release
            # tree (immutable ROOT), then in a FOLLOW-UP commit append the attestation row AND regenerate the
            # branch-integrity manifest/root/snippet. Confirm gen_manifest --check AND check_manifest are
            # GREEN on that attestation commit (the required commit merges through the normal gates), and
            # post-tag validates the REGENERATED artifacts. The QA object lives OUTSIDE the tree so it is not
            # a tracked pack path. Skipped (no false pass) if the index tree is unavailable.
            # A REAL-repository read, in the same form as the genesis case.
            arch6, arch6_reason = checkout_index_tar(repo_root())
            if arch6 is None:
                # checkout_index_tar gave no tree: it refused the path or the index (a sparse,
                # unmerged or empty one, or an intent-only entry, say), an object was missing or bad,
                # or a git call failed. That is a SELF-TEST FAILURE, never a silent skip that still
                # reports full PASS.
                errors.append("the index tree read failed ({}); the "
                              "attestation-commit archive-backed cases cannot be verified, so the "
                              "self-test is cannot-evaluate (exit 2) rather than silently skipping "
                              "them".format(arch6_reason))
            else:
                import tarfile
                ac = tmp / "attestation-commit"
                ac.mkdir()
                try:
                    with tarfile.open(fileobj=io.BytesIO(arch6), mode="r:") as tf:
                        tf.extractall(ac)
                    from _git_fixture_env import git_fixture_env
                    ge = git_fixture_env()
                    ge.update({"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e.invalid",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@e.invalid",
                               "GIT_COMMITTER_DATE": "2000-01-01T00:00:00"})
                    # test-hermeticity: the archived tree carries the LIVE repo's release-version, so pin the
                    # extracted tree to the fixture's chosen 1.0.0 via the shared helper (writes VERSION +
                    # changelog, inits, stages, and regenerates the manifest; a gen failure FAILS the self-
                    # test rather than passing silently) before it is committed and tagged v1.0.0. Without the
                    # pin the tagged tree's manifest release-version tracks the live repo (e.g. 1.0.5) and
                    # post-tag correctly fails ("tag points at a tree whose manifest release-version is ...").
                    ok6 = _pin_fixture_version(ac, failures, ge)
                    if ok6:
                        ok6 = all(subprocess.run(["git", "-C", str(ac), *a], capture_output=True,
                                                 env=ge).returncode == 0
                                  for a in (["add", "-A"],
                                            ["commit", "-q", "-m", "release 1.0.0 tree", "--no-verify"]))
                    if ok6:
                        subprocess.run(["git", "-C", str(ac), "tag", "-a", "v1.0.0", "-m", "1.0.0"],
                                       check=True, capture_output=True, env=ge)
                        a_tobj = subprocess.run(["git", "-C", str(ac), "rev-parse", "refs/tags/v1.0.0"],
                                                capture_output=True, text=True, env=ge).stdout.strip()
                        a_csha = subprocess.run(["git", "-C", str(ac), "rev-parse",
                                                 "refs/tags/v1.0.0^{commit}"], capture_output=True,
                                                text=True, env=ge).stdout.strip()
                        a_tagger = _tagger_epoch(ac, "v1.0.0")
                        a_qa_body = ('candidate-sha = "{}"\n\n'.format(a_csha) + "".join(
                            '[[family]]\nname = "{}"\nobserved-model = "{}"\nfinished-signal = true\nverdict = "PASS"\n'
                            'unresolved-blockers = 0\ntimestamps-utc = [{}]\n\n'.format(n, m, a_tagger - 100)
                            for n, m in _FIXTURE_LEGS))
                        a_qa = tmp / "attestation-qa.toml"           # OUTSIDE the tree
                        a_qa.write_text(a_qa_body, encoding="utf-8")
                        a_qa_sha = hashlib.sha256(a_qa_body.encode("utf-8")).hexdigest()
                        (ac / RELEASES_REL).write_text(
                            'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                            'tag_object_sha = "{}"\ncommit_sha = "{}"\nqa-sha256 = "{}"\n'
                            'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [{}]\n'.format(
                                a_tobj, a_csha, a_qa_sha, a_tagger - 100), encoding="utf-8")
                        base_ok = _regen_fixture_manifest(ac, "attestation base commit", failures, ge)
                        subprocess.run(["git", "-C", str(ac), "add", "-A"], capture_output=True, env=ge)
                        subprocess.run(["git", "-C", str(ac), "commit", "-q", "-m",
                                        "attestation commit: append row 1", "--no-verify"],
                                       capture_output=True, env=ge)
                        a_oid = subprocess.run(["git", "-C", str(ac), "rev-parse", "HEAD"],
                                               capture_output=True, text=True, env=ge).stdout.strip()
                        # The attestation-green verdict (finding 6) is meaningful only when the base manifest
                        # was actually regenerated; a setup gen-failure is recorded DISTINCTLY above and must
                        # NOT be misattributed here as a finding-6 non-green result.
                        if base_ok:
                            gmc = subprocess.run(["python3", GEN_MANIFEST_PATH, "--check", "--root",
                                                  str(ac)], capture_output=True)
                            cmc = subprocess.run(["python3", "tools/check_manifest.py"], cwd=str(ac),
                                                 capture_output=True)
                            if gmc.returncode != 0 or cmc.returncode != 0:
                                failures.append("attestation commit is not green under the wired manifest "
                                                "gates (gen_manifest --check rc={}, check_manifest rc={}); "
                                                "round-7 finding 6".format(gmc.returncode, cmc.returncode))
                            if _run_post_tag_quiet(ac, a_oid, str(a_qa)) != 0:
                                failures.append("post-tag must validate the regenerated attestation-commit "
                                                "artifacts, exit 0 (round-7 finding 6)")
                            # The post-tag disclosure, read from run_post_tag's own stdout: an unrecorded
                            # annotated v0.0.1 below the recorded v1.0.0, its ids swapped into the pinned
                            # exemption, passes with exactly one disclosure line (exit 0). A post-tag that
                            # suppresses the helper's stdout or bypasses the helper (an alias of
                            # release_tag_findings) fails here. The tag is deleted again, so the cases
                            # below see the fixture unchanged.
                            ptag = subprocess.run(["git", "-C", str(ac), "tag", "-a", "v0.0.1", "-m", "v0.0.1",
                                                   a_csha], capture_output=True, env=ge)
                            ptobj = subprocess.run(["git", "-C", str(ac), "rev-parse", "refs/tags/v0.0.1"],
                                                   capture_output=True, text=True, env=ge).stdout.strip()
                            if ptag.returncode != 0 or not ptobj:
                                errors.append("the post-tag disclosure fixture tag v0.0.1 could not be "
                                              "created; the case cannot be verified, so the self-test is "
                                              "cannot-evaluate (exit 2)")
                            else:
                                try:
                                    rc, pout, perr = _with_exemption_pin(
                                        ("v0.0.1", ptobj, a_csha),
                                        lambda: _run_post_tag_captured(ac, a_oid, str(a_qa)))
                                finally:
                                    pdel = subprocess.run(["git", "-C", str(ac), "tag", "-d", "v0.0.1"],
                                                          capture_output=True, env=ge)
                                plines = _disclosure_lines(pout, "v0.0.1")
                                if rc != 0 or len(plines) != 1 or ptobj not in plines[0]:
                                    failures.append("v1.0.5 exemption (post-tag stdout): run_post_tag over an "
                                                    "exempt v0.0.1 below the recorded v1.0.0 must exit 0 "
                                                    "and print exactly one line starting 'release-build: "
                                                    "tag-coverage EXEMPT v0.0.1' naming {}; got {} (stdout: "
                                                    "{!r}; stderr: {!r})".format(ptobj, rc, pout.strip()[-600:],
                                                                                 perr.strip()[-300:]))
                                if pdel.returncode != 0:
                                    errors.append("the post-tag disclosure fixture tag v0.0.1 could not be "
                                                  "deleted; the later attestation cases would not see the "
                                                  "fixture unchanged, so the self-test is cannot-evaluate "
                                                  "(exit 2)")

                            # (RELEASING steps 6a/6b) THE RELEASE ORDER. The changelog tag key may land only
                            # AFTER the attestation commit has merged. (i) The old documented order put a
                            # changelog.toml tag-key commit between the tag and the attestation row, so the
                            # attestation delta from the tagged candidate includes changelog.toml, which is
                            # outside ALLOWED_ATTESTATION_DELTA -> post-tag exit 1 naming changelog.toml.
                            # Mutation: adding changelog.toml to ALLOWED_ATTESTATION_DELTA turns (i) green.
                            # (ii) The documented order: the tag-key commit on top of the attestation commit
                            # passes the tag-monotonicity gate against the attestation commit as its base,
                            # ARMED (one tagged release verified); deleting the referenced tag is exit 2.
                            tagged_changelog = '[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                            a_row = subprocess.run(["git", "-C", str(ac), "show", a_oid + ":" + RELEASES_REL],
                                                   capture_output=True, text=True, env=ge).stdout
                            subprocess.run(["git", "-C", str(ac), "reset", "-q", "--hard", a_csha],
                                           capture_output=True, env=ge)
                            (ac / "changelog.toml").write_text(tagged_changelog, encoding="utf-8")
                            old_ok = _regen_fixture_manifest(ac, "old-order tag-key commit", failures, ge)
                            subprocess.run(["git", "-C", str(ac), "commit", "-q", "-a", "-m",
                                            "old order: tag key before attestation", "--no-verify"],
                                           capture_output=True, env=ge)
                            (ac / RELEASES_REL).write_text(a_row, encoding="utf-8")
                            old_ok = old_ok and _regen_fixture_manifest(ac, "old-order attestation commit",
                                                                        failures, ge)
                            subprocess.run(["git", "-C", str(ac), "commit", "-q", "-a", "-m",
                                            "old order: attestation row", "--no-verify"],
                                           capture_output=True, env=ge)
                            old_oid = subprocess.run(["git", "-C", str(ac), "rev-parse", "HEAD"],
                                                     capture_output=True, text=True, env=ge).stdout.strip()
                            if old_ok:
                                old_delta = _attestation_delta_findings(ac, a_csha, old_oid)
                                if (_run_post_tag_quiet(ac, old_oid, str(a_qa)) != 1
                                        or not any("changelog.toml" in f for f in old_delta)):
                                    failures.append("(release order) a changelog.toml tag-key commit before the "
                                                    "attestation row (the old RELEASING order) must make "
                                                    "post-tag exit 1 with an attestation-delta finding naming "
                                                    "changelog.toml (RELEASING step 6b)")
                            subprocess.run(["git", "-C", str(ac), "reset", "-q", "--hard", a_oid],
                                           capture_output=True, env=ge)
                            (ac / "changelog.toml").write_text(tagged_changelog, encoding="utf-8")
                            new_ok = _regen_fixture_manifest(ac, "new-order tag-key commit", failures, ge)
                            subprocess.run(["git", "-C", str(ac), "commit", "-q", "-a", "-m",
                                            "new order: tag key after attestation", "--no-verify"],
                                           capture_output=True, env=ge)
                            if new_ok:
                                mono = subprocess.run(
                                    ["python3", str(ac / "tools" / "check_version_monotonicity.py"),
                                     "--base", a_oid], cwd=str(ac), capture_output=True, text=True, env=ge)
                                if (mono.returncode != 0 or "tag-monotonicity: PASS (1 tagged release(s) "
                                                            "verified)" not in mono.stdout):
                                    failures.append("(release order) the tag-key commit on top of the attestation "
                                                    "commit (RELEASING step 6b) must pass "
                                                    "check_version_monotonicity --base <attestation commit> "
                                                    "ARMED, exit 0 with 'tag-monotonicity: PASS (1 tagged "
                                                    "release(s) verified)' (got rc={}: {})".format(
                                                        mono.returncode, (mono.stdout + mono.stderr).strip()))
                                # Negative control: the same commit with the referenced tag deleted is exit 2.
                                # The tag object stays in the object store, so update-ref restores the ref.
                                subprocess.run(["git", "-C", str(ac), "tag", "-d", "v1.0.0"],
                                               capture_output=True, env=ge)
                                mono_neg = subprocess.run(
                                    ["python3", str(ac / "tools" / "check_version_monotonicity.py"),
                                     "--base", a_oid], cwd=str(ac), capture_output=True, text=True, env=ge)
                                subprocess.run(["git", "-C", str(ac), "update-ref", "refs/tags/v1.0.0", a_tobj],
                                               capture_output=True, env=ge)
                                if mono_neg.returncode != 2:
                                    failures.append("(release order) with the referenced tag v1.0.0 deleted, the "
                                                    "tag-key commit must fail check_version_monotonicity exit 2 "
                                                    "(got rc={})".format(mono_neg.returncode))
                            subprocess.run(["git", "-C", str(ac), "reset", "-q", "--hard", a_oid],
                                           capture_output=True, env=ge)

                            # === ROUND-8 archive-based post-tag cases (need a full pack tree for the #2
                            # branch-integrity recompute) ================================================
                            # A QA object not matching the recorded digest -> exit 1 (the branch-integrity
                            # recompute stays green, so the QA-digest leg drives the verdict).
                            bad_qa8 = tmp / "attestation-bad-qa.toml"
                            bad_qa8.write_text(a_qa_body + "# tampered\n", encoding="utf-8")
                            if _run_post_tag_quiet(ac, a_oid, str(bad_qa8)) != 1:
                                failures.append("(post-tag) a QA object not matching the recorded digest must "
                                                "exit 1")

                            # (#4) an ORPHAN commit carrying the SAME valid attestation tree does not descend
                            # from the tagged candidate -> exit 1 (the pre-fix gate accepted it).
                            a_tree = subprocess.run(["git", "-C", str(ac), "rev-parse", a_oid + "^{tree}"],
                                                    capture_output=True, text=True, env=ge).stdout.strip()
                            orphan_oid = subprocess.run(
                                ["git", "-C", str(ac), "commit-tree", a_tree, "-m", "orphan"],
                                capture_output=True, text=True, env=ge).stdout.strip()
                            if _run_post_tag_quiet(ac, orphan_oid, str(a_qa)) != 1:
                                failures.append("(#4) an orphan attestation commit not descending from the "
                                                "tagged candidate must be rejected exit 1")

                            # (#2) a TAMPERED branch-integrity artifact on the attestation commit is REJECTED by
                            # the recompute, not merely schema-validated. Tamper root.txt (without regenerating)
                            # in a follow-up commit; the delta is still within the allowed set, but the recompute
                            # flags the drift -> exit 1.
                            (ac / ".aiqt" / "release" / "root.txt").write_text("TAMPERED\n", encoding="utf-8")
                            subprocess.run(["git", "-C", str(ac), "add", "-A"], capture_output=True, env=ge)
                            subprocess.run(["git", "-C", str(ac), "commit", "-q", "-m", "tamper root.txt",
                                            "--no-verify"], capture_output=True, env=ge)
                            tamper_oid = subprocess.run(["git", "-C", str(ac), "rev-parse", "HEAD"],
                                                        capture_output=True, text=True, env=ge).stdout.strip()
                            if _run_post_tag_quiet(ac, tamper_oid, str(a_qa)) != 1:
                                failures.append("(#2) a tampered branch-integrity artifact on the attestation "
                                                "commit must be REJECTED by the recompute (exit 1)")

                        # CHRONOLOGY FORGING is BASE-INDEPENDENT so it runs OUTSIDE base_ok (it builds its own
                        # QA object, rewrites the release row, regenerates its OWN manifest via forge_ok and
                        # asserts on forge_oid; it needs the tagged candidate from ok6 but not the base
                        # attestation regeneration or a_oid/a_tree/a_qa). Gating it under base_ok would need-
                        # lessly drop its coverage when only the base setup fails.
                        # CHRONOLOGY FORGING end-to-end on a full pack tree (round-2 finding 6): a QA object
                        # whose retrieved timestamps POSTDATE the tag while the row lists an early timestamp.
                        # The armed gate compares the RETRIEVED epochs against the tag and requires the row
                        # list to equal them, so it fails exit 1 on a branch-integrity-recomputed tree.
                        forge_qa_body = ('candidate-sha = "{}"\n\n'.format(a_csha) + "".join(
                            '[[family]]\nname = "{}"\nobserved-model = "{}"\nfinished-signal = true\nverdict = "PASS"\n'
                            'unresolved-blockers = 0\ntimestamps-utc = [{}]\n\n'.format(n, m, a_tagger + 500)
                            for n, m in _FIXTURE_LEGS))
                        forge_qa = tmp / "attestation-forge-qa.toml"
                        forge_qa.write_text(forge_qa_body, encoding="utf-8")
                        forge_qa_sha = hashlib.sha256(forge_qa_body.encode("utf-8")).hexdigest()
                        (ac / RELEASES_REL).write_text(
                            'format-version = 1\n\n[[release]]\nversion = "1.0.0"\ntag = "v1.0.0"\n'
                            'tag_object_sha = "{}"\ncommit_sha = "{}"\nqa-sha256 = "{}"\n'
                            'qa-store-path = "qa/1.0.0.toml"\nattestation-timestamps = [{}]\n'.format(
                                a_tobj, a_csha, forge_qa_sha, a_tagger - 100), encoding="utf-8")
                        forge_ok = _regen_fixture_manifest(ac, "forge-chronology commit", failures, ge)
                        subprocess.run(["git", "-C", str(ac), "add", "-A"], capture_output=True, env=ge)
                        subprocess.run(["git", "-C", str(ac), "commit", "-q", "-m", "forge chronology",
                                        "--no-verify"], capture_output=True, env=ge)
                        forge_oid = subprocess.run(["git", "-C", str(ac), "rev-parse", "HEAD"],
                                                   capture_output=True, text=True, env=ge).stdout.strip()
                        if forge_ok and _run_post_tag_quiet(ac, forge_oid, str(forge_qa)) != 1:
                            failures.append("(post-tag) a QA object whose retrieved timestamps postdate the "
                                            "tag while the row lists an early timestamp must exit 1 (#6)")

                        if base_ok:
                            # (round-9 finding 3) EXECUTABLE-BIT / MODE SMUGGLE: an attestation commit that
                            # chmods releases.toml to 0o755 rides the ALLOWED releases.toml path under a
                            # name-only delta, but the raw mode/type delta check flags mode 100755 -> exit 1.
                            # The mode is not part of the manifest, so the branch-integrity recompute stays
                            # green and the MODE leg alone drives the verdict. update-index --chmod sets the
                            # index mode explicitly, so the case does not depend on core.fileMode (hermetic).
                            subprocess.run(["git", "-C", str(ac), "reset", "-q", "--hard", a_oid],
                                           capture_output=True, env=ge)
                            subprocess.run(["git", "-C", str(ac), "update-index", "--chmod=+x", RELEASES_REL],
                                           capture_output=True, env=ge)
                            subprocess.run(["git", "-C", str(ac), "commit", "-q", "-m",
                                            "chmod releases.toml 0o755", "--no-verify"],
                                           capture_output=True, env=ge)
                            chmod_oid = subprocess.run(["git", "-C", str(ac), "rev-parse", "HEAD"],
                                                       capture_output=True, text=True, env=ge).stdout.strip()
                            if _run_post_tag_quiet(ac, chmod_oid, str(a_qa)) != 1:
                                failures.append("(finding 3) an attestation commit that chmods releases.toml to "
                                                "0o755 must be rejected by the raw mode/type delta check "
                                                "(exit 1); a name-only delta missed the executable-bit smuggle")

                            # (round-11 finding 7) EXIT-CODE PRECEDENCE: a symlink (120000), gitlink (160000),
                            # delete (000000), or file-to-tree tamper on an ALLOWED branch-integrity artifact is
                            # a definite CONTENT finding (exit 1), reported by the raw mode/type delta BEFORE the
                            # branch-integrity recompute can materialize the tree. Pre-fix, materialization
                            # RAISED (a symlink/gitlink is rejected at materialize; gen_manifest --check cannot
                            # evaluate a deleted/replaced artifact) and the caught GateError reclassified the
                            # verdict to cannot-evaluate (exit 2), OVERRIDING the delta's exit-1 content finding.
                            # The tamper targets root.txt (an allowed artifact NOT loaded before the delta, so
                            # the early strict loads stay clean and the delta leg drives the verdict); each is
                            # constructed purely in the index (cacheinfo/force-remove), so it is hermetic. With
                            # the short-circuit removed, the symlink/gitlink cases return 2 and these fail.
                            root_rel = gen_manifest.ROOT_REL

                            def _run_precedence_tamper(index_ops, msg):
                                subprocess.run(["git", "-C", str(ac), "reset", "-q", "--hard", a_oid],
                                               capture_output=True, env=ge)
                                for op in index_ops:
                                    subprocess.run(["git", "-C", str(ac), *op], capture_output=True, env=ge)
                                subprocess.run(["git", "-C", str(ac), "commit", "-q", "-m", msg, "--no-verify"],
                                               capture_output=True, env=ge)
                                return subprocess.run(["git", "-C", str(ac), "rev-parse", "HEAD"],
                                                      capture_output=True, text=True, env=ge).stdout.strip()

                            # symlink (120000): the blob content is the link target; only the raw dst mode drives
                            # the finding, so the target text is immaterial.
                            link_blob = subprocess.run(
                                ["git", "-C", str(ac), "hash-object", "-w", "--stdin"],
                                input=b"root.txt.target", capture_output=True, env=ge).stdout.strip().decode()
                            sym_oid = _run_precedence_tamper(
                                [["update-index", "--cacheinfo",
                                  "120000,{},{}".format(link_blob, root_rel)]], "symlink root.txt")
                            if _run_post_tag_quiet(ac, sym_oid, str(a_qa)) != 1:
                                failures.append("(finding 7) a symlink (120000) on an allowed artifact is a "
                                                "content finding (exit 1); the branch-integrity recompute must "
                                                "not reclassify it to cannot-evaluate (exit 2)")

                            # gitlink (160000): mode-160000 tree entry naming a commit (a_csha is a real commit).
                            glink_oid = _run_precedence_tamper(
                                [["update-index", "--cacheinfo",
                                  "160000,{},{}".format(a_csha, root_rel)]], "gitlink root.txt")
                            if _run_post_tag_quiet(ac, glink_oid, str(a_qa)) != 1:
                                failures.append("(finding 7) a gitlink (160000) on an allowed artifact is a "
                                                "content finding (exit 1); the branch-integrity recompute must "
                                                "not reclassify it to cannot-evaluate (exit 2)")

                            # delete (000000): the allowed artifact is removed from the tree.
                            del_oid = _run_precedence_tamper(
                                [["update-index", "--force-remove", root_rel]], "delete root.txt")
                            if _run_post_tag_quiet(ac, del_oid, str(a_qa)) != 1:
                                failures.append("(finding 7) a delete (000000) of an allowed artifact is a "
                                                "content finding (exit 1); the branch-integrity recompute must "
                                                "not reclassify it to cannot-evaluate (exit 2)")

                            # file-to-tree: the allowed FILE is replaced by a TREE (a child blob under its path),
                            # so its own dst mode is a delete and an out-of-scope path appears; both are findings.
                            child_blob = subprocess.run(
                                ["git", "-C", str(ac), "hash-object", "-w", "--stdin"],
                                input=b"child\n", capture_output=True, env=ge).stdout.strip().decode()
                            f2t_oid = _run_precedence_tamper(
                                [["update-index", "--force-remove", root_rel],
                                 ["update-index", "--add", "--cacheinfo",
                                  "100644,{},{}/child".format(child_blob, root_rel)]], "file-to-tree root.txt")
                            if _run_post_tag_quiet(ac, f2t_oid, str(a_qa)) != 1:
                                failures.append("(finding 7) a file-to-tree change on an allowed artifact is a "
                                                "content finding (exit 1); the branch-integrity recompute must "
                                                "not reclassify it to cannot-evaluate (exit 2)")

                            # (round-4 finding 8) EARLY-PARSED ARTIFACTS: the SAME four shape tampers on
                            # manifest.toml AND releases.toml. Pre-fix, these two are parsed EARLY
                            # (load_strict_manifest / _show_toml) BEFORE the attestation-delta short-circuit,
                            # so a symlink/gitlink/delete/file-to-tree tamper made the early parse RAISE and
                            # the caught GateError reclassified the exit-1 content finding to cannot-evaluate
                            # (exit 2). The pre-flight shape check now reports each as a content finding
                            # (exit 1) before the parse. Mutation: with the pre-flight removed, at least one
                            # of these manifest.toml/releases.toml mode-type cases returns 2 and fails here.
                            for _early_rel in (MANIFEST_REL, RELEASES_REL):
                                _e_sym = _run_precedence_tamper(
                                    [["update-index", "--cacheinfo",
                                      "120000,{},{}".format(link_blob, _early_rel)]],
                                    "symlink " + _early_rel)
                                if _run_post_tag_quiet(ac, _e_sym, str(a_qa)) != 1:
                                    failures.append("(finding 8) a symlink (120000) on the early-parsed {} "
                                                    "must be a content finding (exit 1); the early parse "
                                                    "must not reclassify it to cannot-evaluate (exit "
                                                    "2)".format(_early_rel))
                                _e_glink = _run_precedence_tamper(
                                    [["update-index", "--cacheinfo",
                                      "160000,{},{}".format(a_csha, _early_rel)]],
                                    "gitlink " + _early_rel)
                                if _run_post_tag_quiet(ac, _e_glink, str(a_qa)) != 1:
                                    failures.append("(finding 8) a gitlink (160000) on the early-parsed {} "
                                                    "must be a content finding (exit 1); the early parse "
                                                    "must not reclassify it to cannot-evaluate (exit "
                                                    "2)".format(_early_rel))
                                _e_del = _run_precedence_tamper(
                                    [["update-index", "--force-remove", _early_rel]],
                                    "delete " + _early_rel)
                                if _run_post_tag_quiet(ac, _e_del, str(a_qa)) != 1:
                                    failures.append("(finding 8) a delete (000000) of the early-parsed {} "
                                                    "must be a content finding (exit 1); the early parse "
                                                    "must not reclassify it to cannot-evaluate (exit "
                                                    "2)".format(_early_rel))
                                _e_f2t = _run_precedence_tamper(
                                    [["update-index", "--force-remove", _early_rel],
                                     ["update-index", "--add", "--cacheinfo",
                                      "100644,{},{}/child".format(child_blob, _early_rel)]],
                                    "file-to-tree " + _early_rel)
                                if _run_post_tag_quiet(ac, _e_f2t, str(a_qa)) != 1:
                                    failures.append("(finding 8) a file-to-tree change on the early-parsed "
                                                    "{} must be a content finding (exit 1); the early parse "
                                                    "must not reclassify it to cannot-evaluate (exit "
                                                    "2)".format(_early_rel))
                    else:
                        # (round-9 finding 2) the archive candidate could not be staged (git init/add/commit
                        # or tag failed): the archive-backed cases cannot be verified, so the self-test fails
                        # closed rather than silently skipping them.
                        errors.append("(finding 2) the attestation-commit archive candidate could not be "
                                      "staged (git init/add/commit failed); the archive-backed cases "
                                      "cannot be verified, so the self-test is cannot-evaluate (exit 2) "
                                      "rather than silently skipping them")
                except Exception as exc:  # noqa: BLE001
                    # (round-9 finding 2) a caught fixture exception is a SELF-TEST FAILURE, never a silent
                    # skip: the archive-backed cases did not reach their verdict.
                    errors.append("(finding 2) the attestation-commit archive-backed cases raised and "
                                  "could not be verified ({}); the self-test is cannot-evaluate (exit 2) "
                                  "rather than silently skipping them".format(exc))
        finally:
            _sh.rmtree(tmp, ignore_errors=True)

    # ARCHIVE FAIL-CLOSED regression: an index tree that cannot be read (index_tree_tar refuses the index,
    # an object is missing or bad, or a git call fails), or a caught fixture exception, in the archive-backed
    # blocks above must FAIL the self-test, never silently skip while still reporting full PASS. Force every
    # git call of the
    # index tree read (index_tree_tar, whose argv alone starts git --no-optional-locks --no-replace-objects)
    # to return nonzero and confirm a nested self_test_main FAILS closed: nonzero exit AND no "SELF-TEST PASS"
    # line. A module-level guard stops the nested run re-entering this regression. Runs only under git_ran (a
    # genuinely git-less host skips the archive cases legitimately, so the regression cannot fire there).
    global _ARCHIVE_FAILCLOSED_REENTRANT
    if git_ran and not _ARCHIVE_FAILCLOSED_REENTRANT:
        _real_run = subprocess.run

        def _archive_failing_run(_argv, *_a, **_k):
            _toks = [str(x) for x in _argv] if isinstance(_argv, (list, tuple)) else [str(_argv)]
            if (_toks[:1] == ["git"] and "archive" in _toks) or _toks[:3] == [
                    "git", "--no-optional-locks", "--no-replace-objects"]:
                return subprocess.CompletedProcess(_argv, 1, b"", b"forced archive failure (finding 2)")
            return _real_run(_argv, *_a, **_k)

        _buf = io.StringIO()
        _ARCHIVE_FAILCLOSED_REENTRANT = True
        subprocess.run = _archive_failing_run
        try:
            with redirect_stdout(_buf), redirect_stderr(io.StringIO()):
                _nested_rc = self_test_main()
        finally:
            subprocess.run = _real_run
            _ARCHIVE_FAILCLOSED_REENTRANT = False
        # (round-10 finding 6) an unavailable toolchain is CANNOT-EVALUATE, so the masked-archive self-test
        # must exit EXACTLY 2 (not merely nonzero: a content-failure exit 1 would misreport an unavailable
        # archive as a content failure), and it must print no PASS line.
        if _nested_rc != 2 or "SELF-TEST PASS" in _buf.getvalue():
            failures.append("with the index tree read forced to fail, the self-test must be "
                            "CANNOT-EVALUATE exit 2 (no PASS line) instead of exit 1 or a silent skip of "
                            "the archive-backed cases; got rc={}".format(_nested_rc))

    # An in-process call of self_test_main() hands the caller's environment back exactly (HOME,
    # XDG_CONFIG_HOME, the GIT_CONFIG_* pins and the caller's own GIT_* variables), with the git
    # fixture scrub in effect inside: the entry point is run in a child around a stand-in main.
    # The nested archive fail-closed run above skips it; the outer run covers it once.
    if not _ARCHIVE_FAILCLOSED_REENTRANT:
        from _entry_restore_selftest import entry_restore_failures
        failures.extend(entry_restore_failures(__file__, "self_test_main", "_self_test_main_isolated"))

    if errors or failures:
        print("SELF-TEST FAIL:")
        for f in errors:
            print("  - [cannot-evaluate] " + f)
        for f in failures:
            print("  - " + f)
        # A cannot-evaluate (errors) takes precedence: exit 2 outranks the exit 1 that content failures
        # yield, so an unavailable toolchain is never reported as a content failure. Either way, never PASS.
        return 2 if errors else 1
    core = ("the 2.2 STRICT success/family-set predicates (two, three and four vendors clean, an unknown "
            "name with a known observed-model clean; a missing, empty, unmapped, route-mismatched or "
            "malformed observed-model, a malformed name, one name on two legs, two legs of one vendor, fewer "
            "than two vendors, a failed fourth leg beside three passing ones and an unknown top-level table "
            "each refused; every listed harness id (as of this change) maps, "
            "also with a new prefix row for an existing route, the listed recorded id whose route and model "
            "name two vendors is refused, the mismatch diagnostic over a fixed fixture map names every "
            "prefix of the route; no prefix of one vendor, bare or route, starts with another vendor's; "
            "failed verdict, unresolved blocker, false/string finished-signal, "
            "unknown/missing family key, boolean blocker count), genesis uniqueness, the 2.4 ordering "
            "predicate, strict QA-object "
            "validation, the shared release-row schema drift binding (#6), the reproduce-command enumeration "
            "(#7), the build-mode RESOLVER rejecting every mixed/incomplete/out-of-mode invocation "
            "(round-3 finding 6), a qa-sha256 syntax control (round-4 finding 4), and DUPLICATE-CLI "
            "rejection through main() (round-4 finding 6)")
    if git_ran:
        print("SELF-TEST PASS: {}; and the git-level cases (zero-row audit NOT APPLICABLE, a zero-row "
              "format-version=999 exit 2 and a row missing qa-sha256/qa-store-path exit 2 (round-2 finding "
              "4), a clean full attestation row, a chronology violation exit 1, a lightweight tag exit 1, a "
              "malformed recorded object-id exit 2 and a NONEXISTENT recorded object exit 2 (round-3 finding "
              "8), a non-UTF-8 tag message handled without a crash (round-3 finding 7), read_genesis "
              "accepting a full attestation row (#6), the post-tag clean/no-qa-path/digest-mismatch/"
              "no-timestamps cases, the chronology-FORGING exit 1 (round-2 finding 6), predecessor-"
              "completeness on a real 3-tag repo (round-2 finding 7), the first-pin evidence bound to the "
              "candidate's AGENTS.md with a recomputed prefix-superset (round-3 finding 5), a strict-manifest "
              "check on every tagged/candidate manifest (round-4 finding 3), _show_bytes absent-vs-git-error "
              "(None vs GateError), a genesis run_pre_tag on a cut candidate auto-requiring first-pin evidence "
              "as its only finding and refusing the same tree reopened for development "
              "exit 2, and a first-pin cannot-evaluate raising exit 2, all over "
              "RAW-materialized (no-worktree) candidate trees (round-4 finding 1); and the round-5 cases "
              "(dormancy needs zero tags AND zero rows with a lightweight/unrecorded tag flagged (finding "
              "2), a raw invalid-UTF-8 release tag exit 2 plus a _git_out decode boundary (finding 3), a "
              "tagged manifest with a bogus artifact key exit 2 (finding 1), an injected mkdtemp OSError "
              "raising GateError (finding 4), and a symlink-loop --evidence raising GateError (finding "
              "5)); and the round-6 cases (THE INVARIANT: a malformed working-tree manifest exit 2 before "
              "dormancy and a malformed attestation-commit manifest exit 2 (finding 1), two annotated tags "
              "with zero rows flag the lower as a missing row exit 1 (finding 4), and a symbolic HEAD "
              "--candidate-sha rejected exit 2 (finding 5)); and the round-7 cases (a manifest with a "
              "../escape source path exit 2 (finding 1), a symbolic --attestation-commit rejected exit 2 "
              "(finding 5), and THE ATTESTATION-COMMIT MODEL: a tagged release tree plus a follow-up "
              "row-append + regenerate commit is GREEN under gen_manifest --check AND check_manifest and "
              "post-tag validates the regenerated artifacts (finding 6)); and the round-8 attestation cases "
              "(post-tag RECOMPUTES the branch-integrity artifacts so a tampered root.txt is exit 1 (#2), a "
              "tagged tree carrying a spurious prior row instead of zero rows is exit 1 (#3), an orphan "
              "attestation commit not descending from the tagged candidate is exit 1 (#4), --pre-tag rejects "
              "an already-tagged candidate (#5), and the tag kind/peel/chronology are taken from the RECORDED "
              "immutable tag_object_sha, never a re-read of the mutable ref (#6)), plus the archive-based "
              "post-tag digest-mismatch and chronology-forge cases on a full pack tree); and the release-"
              "order cases (RELEASING steps 6a/6b: a changelog tag-key commit before the attestation row "
              "makes post-tag exit 1 naming changelog.toml, the tag-key commit after the attestation commit "
              "passes check_version_monotonicity ARMED with one tagged release verified, and the same commit "
              "with the referenced tag deleted is exit 2); and the development-version cases (read_version "
              "admits exactly X.Y.Z-dev, strict_manifest refuses -dev by default and admits it only with "
              "development_ok, a zero-row and an armed audit of a -dev working tree are exit 0, while a -dev "
              "tagged, pre-tag candidate or attestation manifest is exit 2 naming the development version, "
              "and a candidate changelog.toml still carrying [unreleased] is a pre-tag finding); and the "
              "pinned v1.0.5 exemption cases (both ids matching passes with its disclosure line, printed "
              "by the stage helper and the audit, and, with a fixture tag in the pin, exactly once on "
              "run_pre_tag's and run_post_tag's own stdout; every stage takes tag coverage from that helper; a "
              "different tag object id, a different commit, another unrecorded tag and another tag's ids "
              "under the v1.0.5 name are each refused) "
              "hold".format(core))
    else:
        print("SELF-TEST PASS (PARTIAL): {}; the git-level cases were SKIPPED (git or a writable temp "
              "directory unavailable), so those paths are UNVERIFIED this run".format(core))
    return 0


def _env():
    import os
    return {k: v for k, v in os.environ.items()}


def _parse_args(argv):
    """Parse argv, REJECTING any DUPLICATE option (round-4 finding 6): a repeated flag or value option is a
    conflicting/ambiguous invocation and returns None -> exit 2 BEFORE dispatch, never a silent last-wins
    overwrite. Returns the opts dict, or None on an unknown or duplicate option."""
    opts = {"self_test": False, "pre_tag": False, "post_tag": False, "candidate_sha": None,
            "qa_path": None, "qa_sha256": None, "first_pin": False, "evidence": None,
            "attestation_commit": None}
    flags = {"--self-test": "self_test", "--pre-tag": "pre_tag", "--post-tag": "post_tag",
             "--first-pin": "first_pin"}
    single = {"--candidate-sha": "candidate_sha", "--qa-path": "qa_path", "--qa-sha256": "qa_sha256",
              "--evidence": "evidence", "--attestation-commit": "attestation_commit"}
    seen = set()

    def _usage():
        print("usage: check_release_build.py [--pre-tag --candidate-sha SHA --qa-path PATH "
              "--qa-sha256 HEX [--first-pin --evidence PATH]] [--post-tag --qa-path PATH "
              "[--attestation-commit REF]] | --self-test (no option may be repeated)", file=sys.stderr)

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in flags:
            if arg in seen:
                print("error: duplicate option {}".format(arg), file=sys.stderr)
                return None
            seen.add(arg)
            opts[flags[arg]] = True
            i += 1
        elif arg in single and i + 1 < len(argv):
            if arg in seen:
                print("error: duplicate option {}".format(arg), file=sys.stderr)
                return None
            seen.add(arg)
            opts[single[arg]] = argv[i + 1]
            i += 2
        else:
            _usage()
            return None
    return opts


def _resolve_mode(opts):
    """Classify an option set into exactly one dispatch mode BEFORE any work runs, so a mixed, incomplete,
    or out-of-mode invocation can never fall through into audit or self-test (round-3 finding 6). Returns
    one of 'self-test', 'audit', 'pre-tag', 'post-tag', 'error'. --self-test runs ALONE; --pre-tag requires
    --candidate-sha/--qa-path/--qa-sha256 (and --evidence iff --first-pin) and rejects post-tag-only args;
    --post-tag requires --qa-path and rejects pre-tag-only args; a stage option without its stage, or the
    two stages together, is an error."""
    pretag_only = opts["candidate_sha"] or opts["qa_sha256"] or opts["first_pin"] or opts["evidence"]
    posttag_only = opts["attestation_commit"]
    if opts["self_test"]:
        if opts["pre_tag"] or opts["post_tag"] or pretag_only or posttag_only or opts["qa_path"]:
            return "error"
        return "self-test"
    if opts["pre_tag"] and opts["post_tag"]:
        return "error"
    if opts["pre_tag"]:
        if not (opts["candidate_sha"] and opts["qa_path"] and opts["qa_sha256"]) or posttag_only:
            return "error"
        if opts["first_pin"] and not opts["evidence"]:
            return "error"
        if opts["evidence"] and not opts["first_pin"]:
            return "error"
        return "pre-tag"
    if opts["post_tag"]:
        if not opts["qa_path"] or pretag_only:
            return "error"
        return "post-tag"
    # audit (no stage): any stage-specific option present is a mixed/out-of-mode invocation.
    if pretag_only or posttag_only or opts["qa_path"]:
        return "error"
    return "audit"


def main():
    opts = _parse_args(sys.argv[1:])
    if opts is None:
        return 2
    mode = _resolve_mode(opts)
    if mode == "error":
        print("error: a mixed, incomplete, or out-of-mode invocation is rejected fail-closed. --self-test "
              "runs alone; --pre-tag requires --candidate-sha, --qa-path, --qa-sha256 (and --evidence with "
              "--first-pin); --post-tag requires --qa-path; a stage-specific option needs its stage",
              file=sys.stderr)
        return 2
    if mode == "self-test":
        return self_test_main()
    root = repo_root()
    if mode == "pre-tag":
        return run_pre_tag(root, opts["candidate_sha"], opts["qa_path"], opts["qa_sha256"],
                           opts["first_pin"], opts["evidence"])
    if mode == "post-tag":
        return run_post_tag(root, opts["attestation_commit"], opts["qa_path"])
    return run_audit(root)


if __name__ == "__main__":
    sys.exit(main())
