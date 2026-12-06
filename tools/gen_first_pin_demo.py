#!/usr/bin/env python3
"""Generate the first-pin delivered-prefix-superset demonstration .aiqt/release/first-pin-demonstration.toml.

tools/check_release_build.py --pre-tag applies _first_pin_findings to a genesis candidate; its evidence
names a demonstration TOML inside the candidate tree that carries EXACTLY agents-sha256,
delivered-prefix-obligations and floor-profile-obligations (FIRST_PIN_DEMO_KEYS), bound to the candidate's
AGENTS.md digest, with the delivered list a non-empty subset of the floor list (_demo_superset_findings).
This generator BUILDS that file from the candidate's own AGENTS.md and rule corpus and CHECKS it with the
consumer's own _demo_superset_findings before writing, so the obligation lists are derived, never authored
by hand.

Obligation identifier. An obligation is a RULE, named by its `corpus-id` front-matter field in
.aiqt/core/rules/*.md: the id gen_rules.load_corpus validates as unique (CID_RE), the id
.aiqt/core/clauses.toml rows carry as `corpus-id` to name the rule a clause belongs to, and the id the gate
manifest's `rules` lists cite. A clause-id (for example prjint1.1) names a clause INSIDE a rule, not a
rule, so it is not an obligation identifier here; the slug is a path component, not the id.

Rule span. tools/gen_agents.py renders AGENTS.md as a fixed header followed by each rule's core body
(gen_agents.core_body_of: the rule's core render after the front matter, stripped, its title demoted one
level; for a source with no `## Detail` split that is its whole text) in gen_agents.agents_key order (the
apex, then the rules .aiqt/core/must-deliver.toml lists, then the rest, each group in AIQT priority order;
the list is read through tools/_must_deliver.py, and an absent, malformed or unknown-id list fails
closed), then the detail section (gen_agents.detail_body_of) of every split rule in the same order, all
separated by blank lines; the block registry (.aiqt/core/adapter-blocks.toml, composed by tools/_adapter_compose.py)
may wrap that rule region in an AIQT-RULES block with reviewed blocks before or after it. A rule's span is
the byte range of its core body, UTF-8 encoded, inside the AGENTS.md bytes. It is located only after
AGENTS.md is proven to be the composition of the same corpus and registry: byte-identical to it for a
legacy or composed AGENTS.md (so the file is that rendering and nothing else), and for a managed one its
one AIQT-PACK region byte-identical to the fresh region, the adopter bytes around it never decoded and the
length of those above it added to every offset. The spans are found by an in-order scan of the rule region
alone that requires each core
body to occur EXACTLY ONCE in it and every gap between consecutive spans to be whitespace only, and the
rest of the region after the last core body to be exactly the detail sections, in order, each once, with
whitespace-only gaps; offsets are then made absolute, so a block before the rules moves every span against
the cap. Any other shape is ambiguous and fails closed.

Delivered. A rule is delivered when its WHOLE span (its whole core layer: its whole text when it has no
split) lies inside the first CAP_BYTES bytes, i.e. its end offset (exclusive) is at most CAP_BYTES. A rule
that starts inside the cap but ends past it STRADDLES the cap: a reader capped at CAP_BYTES receives only a
truncated part of its core layer, so its core layer does NOT lie inside the cap and it is NOT delivered
(the decision's wording "full text lies inside", read as the whole core layer for a split rule). A split
rule's detail layer lies after every rule's core and is never measured; a reader capped at CAP_BYTES
receives no detail layer only while the first detail section starts at or past the cap, which holds when
the core layers alone run past it (as for this corpus), a property of the corpus this generator does not
check, not of the layout. The floor
profile is the delivered rules plus the apex rule (the single apex: true rule). A corpus with no apex, or
more than one, is ambiguous and fails closed; so does a demonstration with no delivered rule at all. The
apex must also be the FIRST rule span (gen_agents.agents_key places it first); any other order fails closed.
So in every successful build the apex is delivered and the floor equals the delivered list; obligations()
still adds an apex that is not delivered, and the self-test drives that path directly.

DISCLOSED RESIDUAL (disclose-guard-residuals): the delivered set is computed from AGENTS.md bytes and the
gen_agents layout; it is not a measurement of any particular reader's truncation behaviour, and the
AGENTS.md size premise (larger than the cap) is checked by check_release_build, not here, so an AGENTS.md
under the cap yields a demonstration in which every rule is delivered.

  gen_first_pin_demo.py              regenerate .aiqt/release/first-pin-demonstration.toml
  gen_first_pin_demo.py --check      exit 1 if the committed file differs from a fresh build; write nothing
  gen_first_pin_demo.py --self-test  build synthetic trees and assert each vector is discriminated

Exit convention: 0 clean; 1 drift (--check); 2 an unreadable or ambiguous input (fail-closed).
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: gen_first_pin_demo.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import hashlib
import os
import stat
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import linked_dir_failures, repo_root, reconcile, unknown_args_refused  # noqa: E402
from _standards import dir_or_absent, dir_present, LINK_OUTSIDE_ROOT  # noqa: E402
from gen_rules import load_corpus, CID_RE  # noqa: E402
import gen_agents  # noqa: E402  the AGENTS.md ordering and bodies (agents_key, bodies_of_pairs, HEADER)
import _adapter_compose as adapter_compose  # noqa: E402  the AGENTS.md layout (load_registry, compose)
import _must_deliver  # noqa: E402  the must-deliver list that sets the AGENTS.md order (listed_ids)
# The consumer's contract, single-sourced: the cap, the exact key set, and the superset check it applies.
from check_release_build import (CAP_BYTES, FIRST_PIN_DEMO_KEYS, FIRST_PIN_DEMO_REL,  # noqa: E402
                                 _demo_superset_findings)

DEMO_REL = FIRST_PIN_DEMO_REL  # the only path the consumer's pre-tag step accepts
AGENTS_REL = "AGENTS.md"
RULES_PARTS = (".aiqt", "core", "rules")

# Declares this generator's outputs for the gensrc registry (tools/gen_gensrc.py); additive metadata only,
# it does not affect what this generator produces. No RENDERER_DECL: this is not an adapter renderer.
GENSRC_OUTPUTS = (
    {"target": ".aiqt/release/first-pin-demonstration.toml", "kind": "file",
     "sources": ("AGENTS.md", ".aiqt/core/rules/", ".aiqt/core/adapter-blocks.toml",
                 ".aiqt/core/must-deliver.toml"),
     "regenerate": "python3 tools/gen_first_pin_demo.py"},
)


class DemoError(ValueError):
    """An unreadable or ambiguous input; the caller maps it to exit 2."""


def read_agents(path, utf8=True):
    """The raw AGENTS.md bytes. Absent, a symlink or non-regular entry, unreadable, or (with utf8) not valid
    UTF-8 is a DemoError: the demonstration is bound to these exact bytes, so nothing else may stand in for
    them. measure() reads with utf8 False and applies require_utf8 itself to a legacy or composed AGENTS.md
    only, since a managed one may hold adopter text in any encoding around its AIQT-PACK region."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise DemoError("{} does not exist; the demonstration cannot be bound".format(AGENTS_REL))
    except OSError as exc:
        raise DemoError("cannot stat {} ({})".format(AGENTS_REL, exc))
    if not stat.S_ISREG(st.st_mode):
        raise DemoError("{} is not a regular file (a symlink, directory or special entry)".format(AGENTS_REL))
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise DemoError("{} is unreadable ({})".format(AGENTS_REL, exc))
    if utf8:
        require_utf8(raw)
    return raw


def require_utf8(raw):
    """A DemoError when the AGENTS.md bytes are not valid UTF-8."""
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DemoError("{} is not valid UTF-8 ({})".format(AGENTS_REL, exc))


def rule_spans(agents, rules, details=()):
    """Locate each (rule_id, body_bytes) of `rules` (each rule's core body), in AGENTS.md order, inside
    `agents`; return [(rule_id, start, end)] with end exclusive. Each body must occur exactly once, after the
    previous span, separated from it by whitespace only. After the last rule the rest of `agents` must be
    exactly the (rule_id, detail_bytes) sections of `details`, in order, each occurring exactly once and
    separated by whitespace only, then whitespace only; anything else is ambiguous (DemoError). The detail
    sections are not spans: a rule's span is its core body."""
    spans, cursor = [], 0
    for rid, body in rules:
        if not body.strip():
            raise DemoError("rule {} renders an empty body; its span is undefined".format(rid))
        start = agents.find(body, cursor)
        if start < 0:
            raise DemoError("rule {} body is not found in {} after the previous rule".format(rid, AGENTS_REL))
        if agents.find(body, 0) != start or agents.find(body, start + 1) >= 0:
            raise DemoError("rule {} body occurs more than once in {}; its span is ambiguous".format(
                rid, AGENTS_REL))
        if spans and agents[cursor:start].strip():
            raise DemoError("non-whitespace bytes lie between rule {} and the previous rule".format(rid))
        spans.append((rid, start, start + len(body)))
        cursor = start + len(body)
    for rid, detail in details:
        if not detail.strip():
            raise DemoError("rule {} renders an empty detail section".format(rid))
        start = agents.find(detail, cursor)
        if start < 0 or agents[cursor:start].strip():
            raise DemoError("rule {} detail section does not follow the previous rule or detail section in {} "
                            "with whitespace only between".format(rid, AGENTS_REL))
        if agents.find(detail, 0) != start or agents.find(detail, start + 1) >= 0:
            raise DemoError("rule {} detail section occurs more than once in {}".format(rid, AGENTS_REL))
        cursor = start + len(detail)
    if agents[cursor:].strip():
        raise DemoError("non-whitespace bytes follow the last rule{} in {}".format(
            " detail section" if details else "", AGENTS_REL))
    return spans


def obligations(spans, apex_id, cap):
    """(delivered, floor): delivered is every rule whose whole span ends at or before `cap` (a straddling
    rule is not delivered); floor is delivered plus the apex rule id."""
    delivered = [rid for rid, _start, end in spans if end <= cap]
    floor = list(delivered) if apex_id in delivered else delivered + [apex_id]
    return delivered, floor


def render_demo(agents_sha, delivered, floor, cap):
    def _list(key, ids):
        return ["{} = [".format(key)] + ['  "{}",'.format(i) for i in ids] + ["]"]
    lines = ["# Generated by tools/gen_first_pin_demo.py from AGENTS.md and .aiqt/core/rules/; do not hand-edit.",
             "# The first-pin demonstration read by tools/check_release_build.py: delivered-prefix-obligations",
             "# are the rule ids (corpus-id) whose whole core layer (the full text of a rule with no detail",
             "# layer) lies inside the first {} bytes of AGENTS.md;".format(cap),
             "# floor-profile-obligations are those plus the apex rule id.",
             'agents-sha256 = "{}"'.format(agents_sha)]
    return "\n".join(lines + _list("delivered-prefix-obligations", delivered)
                     + _list("floor-profile-obligations", floor)) + "\n"


def measure(root):
    """Prove AGENTS.md under root is the fresh composition of its own rule corpus and block registry,
    then locate every rule span in it. Returns (agents_bytes, spans, apex_id), where spans is
    [(rule_id, start, end)] in AGENTS.md order with absolute UTF-8 byte offsets and end exclusive.
    The ONE span algorithm this generator and tools/check_must_deliver.py share. Raises DemoError (or
    the corpus loader's ValueError/OSError) on an unreadable or ambiguous input."""
    agents = read_agents(root / AGENTS_REL, utf8=False)
    src_dir = root.joinpath(*RULES_PARTS)
    # dir_or_absent (not is_dir): a corpus that is there but cannot be read as a directory (a
    # regular file, or a symlink that is dangling, whose target is not a directory or resolves outside the
    # root) is never read; a symlink to a directory inside the root is read.
    # dir_present, bound beneath root, then judges every component above it the same way.
    _present, problem = dir_or_absent(src_dir, root)
    if problem is not None:
        raise DemoError("the rule corpus {} {} (cannot evaluate)".format("/".join(RULES_PARTS), problem))
    if not dir_present(src_dir, root=root):
        raise DemoError("the rule corpus {} is absent".format("/".join(RULES_PARTS)))
    pairs = [(src, fm) for src, fm, _ in load_corpus(src_dir)]
    # The list is read after the corpus (so the corpus checks above, and the corpus loader's own errors,
    # come first) and before the sort, from root itself, never through the corpus's resolved path; it
    # sets the order gen_agents composes AGENTS.md in (the apex, the listed rules, then the rest), the
    # core bodies in that order and then the detail sections in that same order (bodies_of_pairs).
    listed = _must_deliver.listed_ids(root / _must_deliver.DECL_REL, [str(fm["corpus-id"]) for _src, fm in pairs])
    pairs.sort(key=lambda pf: gen_agents.agents_key(pf[1], listed))
    registry = adapter_compose.load_registry(root)
    composed = adapter_compose.compose(AGENTS_REL, gen_agents.HEADER, gen_agents.bodies_of_pairs(pairs), registry)
    if composed.layout == "managed":
        # A managed AGENTS.md is judged as gen_agents --check judges it: its one AIQT-PACK region must be
        # the fresh region, and the adopter text above it (never decoded) shifts every span by its length,
        # so rules pushed past the cap by adopter text are not counted as delivered.
        found, reason = adapter_compose.locate_region(agents, registry)
        if reason is not None or found is None or found.region != composed.data:
            raise DemoError("{} does not hold the gen_agents rendering of the rule corpus and the block registry "
                            "as its one {} region (run tools/gen_agents.py){}; the rule spans cannot be located "
                            "unambiguously".format(AGENTS_REL, adapter_compose.REGION_ID,
                                                   ": " + reason if reason else ""))
        offset = len(found.prefix)
    else:
        require_utf8(agents)
        if composed.data != agents:
            raise DemoError("{} is not the gen_agents rendering of the rule corpus and the block registry (run "
                            "tools/gen_agents.py); the rule spans cannot be located unambiguously".format(
                                AGENTS_REL))
        offset = 0
    apexes = [str(fm["corpus-id"]) for _src, fm in pairs if fm.get("apex") is True]
    if len(apexes) != 1:
        raise DemoError("the rule corpus must carry exactly one apex rule, found {}".format(len(apexes)))
    rules, details = [], []
    for src, fm in pairs:
        rid = str(fm["corpus-id"])
        if not CID_RE.match(rid):
            raise DemoError("rule id {!r} is not a well-formed corpus-id".format(rid))
        rules.append((rid, gen_agents.core_body_of(src).encode("utf-8")))
        detail = gen_agents.detail_body_of(src)
        if detail is not None:
            details.append((rid, detail.encode("utf-8")))
    # Spans are located inside the rule region only (the whole file after the header in the legacy layout,
    # the AIQT-RULES inner text when composed), then shifted back to absolute offsets in AGENTS.md, so a
    # block before the rules moves every span and a block after them is never read as rule text. A rule's
    # span is its core body; the detail sections after the last rule are located, never measured. For a
    # managed AGENTS.md the rule region's offsets are into the AIQT-PACK region, so the adopter text above
    # it (offset) is added too.
    base = offset + composed.rules_start
    spans = [(rid, start + base, end + base)
             for rid, start, end in rule_spans(agents[base:offset + composed.rules_end], rules, details)]
    if spans[0][0] != apexes[0]:
        raise DemoError("the apex rule {} is not the first rule in {} (found {} first); the floor profile "
                        "cannot be derived from an unexpected layout".format(apexes[0], AGENTS_REL, spans[0][0]))
    return agents, spans, apexes[0]


def build(root, cap=CAP_BYTES):
    """Build and check the demonstration text for the tree at root. Raises DemoError (or the corpus
    loader's ValueError/OSError) on an unreadable or ambiguous input."""
    agents, spans, apex_id = measure(root)
    delivered, floor = obligations(spans, apex_id, cap)
    if not delivered:
        raise DemoError("no rule lies whole inside the first {} bytes of {}".format(cap, AGENTS_REL))
    agents_sha = hashlib.sha256(agents).hexdigest()
    text = render_demo(agents_sha, delivered, floor, cap)
    demo = tomllib.loads(text)
    findings = _demo_superset_findings(demo, agents_sha, DEMO_REL)
    if set(demo) != FIRST_PIN_DEMO_KEYS or findings:
        raise DemoError("the built demonstration fails its consumer check: {}".format(findings))
    return text


def run(root, check):
    """Reconcile DEMO_REL under root. Exit 0 in sync, 1 on drift (check mode), 2 on an unreadable or
    ambiguous input or a target that does not resolve inside the tree. Parameterized on root so the
    self-test drives it against synthetic trees, never the real repo."""
    try:
        text = build(root)
        out = root / DEMO_REL
        real_root = os.path.realpath(root)
        if os.path.islink(out) or not os.path.realpath(out).startswith(real_root + os.sep):
            raise DemoError("{} does not resolve inside the tree".format(DEMO_REL))
        if not check:
            out.parent.mkdir(parents=True, exist_ok=True)
    except (ValueError, OSError, UnicodeError) as exc:
        print("error: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    if reconcile(out, text, check, root):  # reconcile fail-closes (exit 2) on an OSError or invalid-UTF-8 target
        print("drift: {}".format(DEMO_REL))
        print("run tools/gen_first_pin_demo.py to regenerate")
        return 1
    return 0


def main():
    args = sys.argv[1:]
    # Unknown-option rejection precedes every dispatch: main() defines only --check and --self-test, so any other
    # token (a misspelled --chek, a stray --help, a positional) is exit 2 with the usage line on stderr, never a
    # fall-through to a write-mode run.
    if unknown_args_refused(args, "gen_first_pin_demo.py [--check | --self-test]"):
        return 2
    if "--self-test" in args:
        return self_test_main()
    return run(repo_root(), "--check" in args)


# --- self-test ------------------------------------------------------------------------------------
# Synthetic temp trees only, never the real tree. Each fixture writes a schema-valid rule corpus, a block
# registry, and the AGENTS.md _adapter_compose builds from them, with rule bodies padded to place spans at
# exact offsets against the real CAP_BYTES. Vectors, each asserted on its exact outcome:
#   0. obligations() directly: an apex ending past the cap is not delivered but is added to the floor;
#      a rule ending at CAP_BYTES + 1 is not delivered and one ending at CAP_BYTES is;
#   1. a rule STRADDLING the cap is not delivered, while the rule before it (ending 10 bytes inside) is;
#   2. a rule ending EXACTLY at the cap is delivered (the boundary is inclusive of the last byte), and one
#      ending ONE byte past it (its last byte is byte CAP_BYTES) is not;
#   2b. spans are measured in UTF-8 BYTES, not characters: with two-byte characters in a before-rules block
#      (a rule body is ASCII), a rule whose character span ends inside the cap but whose byte span ends past
#      it is not delivered; a two-byte character straddling the cap is reachable only in a block (a rule
#      body padded with one is refused at the corpus read): after the rules, every rule is delivered; before
#      them, the apex is past the cap and the build fails closed (exit 2, nothing written);
#   2c. an apex that is not the first rule span (a patched gen_agents.agents_key, the patch proven to reach
#      the render by a precondition) fails closed (exit 2);
#   3. AGENTS.md under the cap delivers every rule, in AGENTS.md order, and floor equals delivered;
#   4. a missing apex (the list naming ruleaa, as the corpus has no apex to list) fails closed (exit 2,
#      nothing written), as does an apex that itself straddles the cap;
#   5. a digest mismatch (a hand-edited agents-sha256, or AGENTS.md regenerated after the demonstration)
#      is drift (exit 1), and the consumer's _demo_superset_findings flags the hand-edited binding;
#   6. an unreadable AGENTS.md (mode 000, a directory, absent, invalid UTF-8) and an AGENTS.md that is not
#      the gen_agents rendering each fail closed (exit 2);
#   7. the block registry: a before-rules block shifts every span by exactly the bytes it adds, so a rule
#      delivered in the legacy layout is pushed past the cap and no longer delivered; an after-rules block
#      is not read as rule text (the build passes; spans move only by the AIQT-RULES BEGIN line);
#   8. a rule corpus symlinked to a directory inside the root is read, while one symlinked outside the root
#      fails closed (exit 2) with nothing written;
#   9. .aiqt/release/ symlinked outside the root fails closed (exit 2) in --check and write mode with the
#      demonstration there untouched, while one symlinked inside the root is followed and the file rewritten;
#  10. an unknown option (--chek, --help, a positional) is exit 2 with the usage line and runs nothing;
#  11. a split rule whose core body ends 10 bytes inside the cap, with a detail layer longer than the cap's
#      remaining room, is delivered (its span is its core body, and its detail section is the last text of
#      the rule region, after the straddling rule that follows it); the same tree built with
#      gen_agents.bodies_of_pairs replaced by a mutant rendering the detail at the rule's own place, and by
#      one dropping the core (the previous contract), does not give that outcome.
#  12. rule_spans() over the detail tail directly: the exact tail gives the core spans; a stray
#      non-whitespace byte after the last detail section, a missing detail section, a duplicated one, and
#      a detail section placed before the last rule's core each fail closed (DemoError);
#  13. an AGENTS.md in the listed-first order, which differs from AIQT priority order (rulebb listed, ruleaa
#      not), is exit 0 with the spans in that order (a measure sorting by sort_key alone exits 2);
#  14. a list naming an id that is not a corpus-id is exit 2 naming it, nothing written;
#  15. the fixture helper's write_decl contract: write_decl=False leaves no list (on a new root, on a root
#      that had one, and through _tuned), and the default writes an apex-only list on a new root and leaves
#      a hand-written list byte-identical;
#  16. gen_agents.sort_key patched to sort the apex last, the apex left off the list and rulebb listed: exit 0
#      with the spans prjint1, rulebb, ruleaa (a key without its apex component puts the apex last, exit 2;
#      one without its listed component puts ruleaa before rulebb);
#  17. with no apex and no listed, the default helper refuses (ValueError) rather than write a wrong list;
#  18. two split rules, ruleaa unlisted and rulebb listed, ruleaa first in AIQT priority order: the cores
#      run prjint1, rulebb, ruleaa and the detail sections follow every core in that same order (rulebb's,
#      then ruleaa's), exit 0 delivering all three on their cores (a bodies_of_pairs mutant ordering the
#      detail sections by sort_key, or an agents_key mutant ignoring the list, gives another order).

_APEX = "---\ncorpus-id: prjint1\norigin: pack\nfamily: aiqt\napex: true\nslug: project-integrity\n---\n"
_RULE = "---\ncorpus-id: {cid}\norigin: pack\nfamily: aiqt\ntier: 10\nfacet: ACCUR\nslug: {slug}\n---\n"


def _write_tree(root, specs, registry=None, blocks=(), listed=None, write_decl=True):
    """specs: [(corpus_id, is_apex, pad)] or [(corpus_id, is_apex, pad, detail)], pad an ASCII byte count or a
    literal fill string and detail, when given, the text of a `## Detail` layer (the rule is then split, with
    a detail-trigger key); write the corpus, the block registry (registry text, all targets legacy by
    default) with each block's source (blocks are (id, target, position, order, source, text) rows), the
    must-deliver list, and the AGENTS.md _adapter_compose builds from them. Returns the spans dict
    {corpus_id: (start, end)} of each rule's core body measured on the written AGENTS.md.

    The list (handled after the corpus loads, so the corpus loader's own errors come first): with
    write_decl and no list on disk, a list naming exactly `listed` is written, or, with listed None, one
    naming only the corpus apex (no apex and no listed is a ValueError, so a wrong list is never written
    silently); a list already on disk is left byte-identical and sets the order, and a `listed` whose ids
    differ from it is a ValueError (the render would differ from what measure composes). With write_decl
    False no list is left at the path (a regular file there is removed; any other entry is a ValueError)
    and the order comes from `listed`, or the apex alone. The order key is reached as
    gen_agents.agents_key at call time, so a vector patching it (or gen_agents.sort_key) reaches this
    render and measure alike."""
    rdir = root.joinpath(*RULES_PARTS)
    rdir.mkdir(parents=True, exist_ok=True)
    for old in rdir.iterdir():
        old.unlink()
    for spec in specs:
        cid, is_apex, pad = spec[:3]
        detail = spec[3] if len(spec) > 3 else None
        head = _APEX if is_apex else _RULE.format(cid=cid, slug="fixture-" + cid)
        fill = pad if isinstance(pad, str) else "a" * pad  # an int pads with ASCII; a str is the literal fill
        body = "\n# Rule {}\n\nObligation text {}{}.\n".format(cid, cid, fill)
        if detail is not None:
            head = head[:-4] + "detail-trigger: writing a self-test fixture\n---\n"
            body += "\n## Detail\n\n{}\n".format(detail)
        (rdir / ("{}.md".format(cid))).write_text(head + body, encoding="utf-8")
    reg = root.joinpath(*adapter_compose.REGISTRY_REL.split("/"))
    reg.write_text(adapter_compose.registry_text() if registry is None else registry, encoding="utf-8")
    for _bid, _target, _position, _order, source, text in blocks:
        (root / source).parent.mkdir(parents=True, exist_ok=True)
        (root / source).write_text(text, encoding="utf-8")
    pairs = [(src, fm) for src, fm, _ in load_corpus(rdir)]
    decl = root / _must_deliver.DECL_REL
    apexes = [str(fm["corpus-id"]) for _src, fm in pairs if fm.get("apex") is True]
    if write_decl:
        if os.path.lexists(decl):
            on_disk, _warn, _removals = _must_deliver.read_declared(decl)
            if listed is not None and list(listed) != on_disk:
                raise ValueError("fixture: listed={!r} differs from the list on disk {!r}".format(
                    list(listed), on_disk))
            order = on_disk
        else:
            if listed is None and not apexes:
                raise ValueError("fixture: no apex to list; pass listed=")
            order = list(listed) if listed is not None else apexes[:1]
            decl.write_text(_must_deliver.fixture_text(order), encoding="utf-8")
    else:
        try:
            st = os.lstat(decl)
        except FileNotFoundError:
            st = None
        if st is not None:
            if not stat.S_ISREG(st.st_mode):
                raise ValueError("fixture: {} is not a regular file; write_decl=False will not remove it".format(
                    _must_deliver.DECL_REL))
            decl.unlink()
        if os.path.lexists(decl):
            raise ValueError("fixture: {} is still present with write_decl=False".format(_must_deliver.DECL_REL))
        order = list(listed) if listed is not None else apexes[:1]
    pairs.sort(key=lambda pf: gen_agents.agents_key(pf[1], order))
    raw = adapter_compose.compose(AGENTS_REL, gen_agents.HEADER, gen_agents.bodies_of_pairs(pairs),
                                  adapter_compose.load_registry(root)).data
    (root / AGENTS_REL).write_bytes(raw)
    return {str(fm["corpus-id"]): (raw.find(gen_agents.core_body_of(src).encode("utf-8")),
                                   raw.find(gen_agents.core_body_of(src).encode("utf-8"))
                                   + len(gen_agents.core_body_of(src).encode("utf-8"))) for src, fm in pairs}


def _tuned(root, specs, which, target_end, **kw):
    """Write specs, then re-pad rule `which` so its span ends exactly at target_end (ASCII padding shifts
    the end byte for byte). kw (listed, write_decl) goes to both _write_tree calls. Returns the measured
    spans."""
    spans = _write_tree(root, specs, **kw)
    delta = target_end - spans[which][1]
    specs = [(s[0], s[1], s[2] + delta) + tuple(s[3:]) if s[0] == which else s for s in specs]
    return _write_tree(root, specs, **kw)


def self_test_main():
    import io
    import shutil
    import tempfile
    from contextlib import redirect_stdout, redirect_stderr

    def capture(root, check):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            try:
                code = run(root, check)
            except SystemExit as exc:  # reconcile's fail-closed path raises SystemExit(2)
                return "raised SystemExit({!r})".format(exc.code), buf.getvalue()
        return code, buf.getvalue()

    def demo_of(root):
        return tomllib.loads((root / DEMO_REL).read_text(encoding="utf-8"))

    failures = []
    try:
        tmp = Path(tempfile.mkdtemp(prefix="aiqt-gen-first-pin-selftest-"))
    except OSError as exc:
        print("SELF-TEST ERROR: no writable temporary directory: {}".format(exc), file=sys.stderr)
        return 2
    try:
        # 0. obligations() directly. An apex that ends past the cap is not delivered, so the floor must add
        # it; a rule ending one byte past the cap is not delivered; one ending exactly at it is.
        for label, spans, apex, want in (
                ("apex past the cap", [("ruleaa", 0, 10), ("prjint1", 20, CAP_BYTES + 5)], "prjint1",
                 (["ruleaa"], ["ruleaa", "prjint1"])),
                ("rule ending at cap + 1", [("prjint1", 0, 10), ("ruleaa", 20, CAP_BYTES + 1)], "prjint1",
                 (["prjint1"], ["prjint1"])),
                ("rule ending at the cap", [("prjint1", 0, 10), ("ruleaa", 20, CAP_BYTES)], "prjint1",
                 (["prjint1", "ruleaa"], ["prjint1", "ruleaa"]))):
            got = obligations(spans, apex, CAP_BYTES)
            if got != want:
                failures.append("obligations ({}): expected {}, got {}".format(label, want, got))

        # 1. Straddle: ruleaa ends 10 bytes inside the cap; rulebb starts inside it and ends past it.
        st = tmp / "straddle"
        sp = _tuned(st, [("prjint1", True, 0), ("ruleaa", False, 20000), ("rulebb", False, 400),
                         ("rulecc", False, 30000)], "ruleaa", CAP_BYTES - 10)
        if not (sp["ruleaa"][1] == CAP_BYTES - 10 and sp["rulebb"][0] < CAP_BYTES < sp["rulebb"][1]):
            failures.append("straddle fixture did not place the spans as intended: {}".format(sp))
        code, out = capture(st, False)
        if code != 0:
            failures.append("straddle: generate expected exit 0, got {}\n{}".format(code, out))
        else:
            d = demo_of(st)
            if d.get("delivered-prefix-obligations") != ["prjint1", "ruleaa"]:
                failures.append("straddle: delivered must be [prjint1, ruleaa] (rulebb straddles the cap), "
                                "got {}".format(d.get("delivered-prefix-obligations")))
            if d.get("floor-profile-obligations") != ["prjint1", "ruleaa"]:
                failures.append("straddle: the apex is delivered, so the floor must equal the delivered list "
                                "[prjint1, ruleaa], got {}".format(
                    d.get("floor-profile-obligations")))
            agents_sha = hashlib.sha256((st / AGENTS_REL).read_bytes()).hexdigest()
            if _demo_superset_findings(d, agents_sha, DEMO_REL):
                failures.append("straddle: the consumer check rejects the generated demonstration")
            code, out = capture(st, True)
            if code != 0:
                failures.append("straddle: --check after generate expected exit 0, got {}\n{}".format(code, out))

        # 2. Boundary: ruleaa ends EXACTLY at the cap (its last byte is byte CAP_BYTES - 1): delivered.
        bd = tmp / "boundary"
        sp = _tuned(bd, [("prjint1", True, 0), ("ruleaa", False, 20000), ("rulebb", False, 400)],
                    "ruleaa", CAP_BYTES)
        code, out = capture(bd, False)
        if sp["ruleaa"][1] != CAP_BYTES or code != 0:
            failures.append("boundary: fixture end {} / generate exit {}\n{}".format(sp["ruleaa"][1], code, out))
        elif demo_of(bd).get("delivered-prefix-obligations") != ["prjint1", "ruleaa"]:
            failures.append("boundary: a rule ending exactly at the cap must be delivered, got {}".format(
                demo_of(bd).get("delivered-prefix-obligations")))

        # 2 (cont.). One byte past: ruleaa ends at CAP_BYTES + 1 (its last byte is byte CAP_BYTES, which a
        # reader capped at CAP_BYTES never receives): NOT delivered.
        op = tmp / "onepast"
        sp = _tuned(op, [("prjint1", True, 0), ("ruleaa", False, 20000), ("rulebb", False, 400)],
                    "ruleaa", CAP_BYTES + 1)
        code, out = capture(op, False)
        if sp["ruleaa"][1] != CAP_BYTES + 1 or code != 0:
            failures.append("one past: fixture end {} / generate exit {}\n{}".format(sp["ruleaa"][1], code, out))
        elif (demo_of(op).get("delivered-prefix-obligations") != ["prjint1"]
              or demo_of(op).get("floor-profile-obligations") != ["prjint1"]):
            failures.append("one past: a rule ending one byte past the cap must not be delivered, got {}".format(
                demo_of(op)))

        # 2b. Bytes, not characters. A rule body is printable ASCII (the gen_rules body grammar), so the
        # multi-byte text sits in a before-rules block: 100 U+00E9 (two UTF-8 bytes each) ahead of the rules
        # put ruleaa's CHARACTER end 50 inside the cap while its BYTE end is 50 past it. A generator
        # measuring str offsets would deliver ruleaa; measuring bytes, only the apex is delivered.
        mb = tmp / "multibyte"
        two = "\u00e9"
        mb_block = ("OPF-SELFTEST", AGENTS_REL, "before-rules", 1, "opf/blocks/selftest.md", two * 100 + "\n")
        mb_registry = adapter_compose.registry_text([(AGENTS_REL, "composed")], [mb_block])

        def mb_specs(fill):
            return [("prjint1", True, 0), ("ruleaa", False, fill), ("rulebb", False, 100)]

        sp = _write_tree(mb, mb_specs(20000), mb_registry, [mb_block])
        sp = _write_tree(mb, mb_specs(20000 + CAP_BYTES + 50 - sp["ruleaa"][1]), mb_registry, [mb_block])
        raw = (mb / AGENTS_REL).read_bytes()
        char_end = len(raw[:sp["ruleaa"][1]].decode("utf-8"))
        if not (raw.count(two.encode("utf-8")) == 100 and char_end == CAP_BYTES - 50
                and sp["ruleaa"][1] == CAP_BYTES + 50):
            failures.append("multi-byte fixture did not place the spans as intended: char end {}, byte span "
                            "{}".format(char_end, sp["ruleaa"]))
        code, out = capture(mb, False)
        if code != 0:
            failures.append("multi-byte: generate expected exit 0, got {}\n{}".format(code, out))
        elif (demo_of(mb).get("delivered-prefix-obligations") != ["prjint1"]
              or demo_of(mb).get("floor-profile-obligations") != ["prjint1"]):
            failures.append("multi-byte: spans must be measured in UTF-8 bytes (ruleaa's character span ends "
                            "inside the cap, its byte span past it), got {}".format(demo_of(mb)))

        # 2b (cont.). A two-byte character straddling the cap (its first byte is byte CAP_BYTES - 1, its
        # second byte CAP_BYTES). The composer takes multi-byte text only in a block, never in a rule body:
        #   - a rule body padded with U+00E9 is refused at the corpus read (the body grammar), so the
        #     straddle cannot fall inside a rule span;
        #   - in an after-rules block it lies past every rule: the build passes (exit 0) and every rule is
        #     delivered, the straddle read by no span;
        #   - in a before-rules block it pushes the apex past the cap: fail closed (exit 2), nothing written.
        try:
            _write_tree(tmp / "mbrule", [("prjint1", True, 0), ("ruleaa", False, two * 10)])
        except ValueError as exc:
            if "ruleaa" not in str(exc):
                failures.append("straddle: the refused multi-byte rule body is not named: {}".format(exc))
        else:
            failures.append("straddle: a rule body padded with U+00E9 must be refused at the corpus read")
        for st_label, st_want in (("after-rules", 0), ("before-rules", 2)):
            st = tmp / ("straddle-" + st_label)
            st_block = ("OPF-SELFTEST", AGENTS_REL, st_label, 1, "opf/blocks/selftest.md", two * CAP_BYTES + "\n")
            st_registry = adapter_compose.registry_text([(AGENTS_REL, "composed")], [st_block])
            st_specs = [("prjint1", True, 0), ("ruleaa", False, 10)]
            _write_tree(st, st_specs, st_registry, [st_block])
            st_start = (st / AGENTS_REL).read_bytes().find(two.encode("utf-8"))
            st_lead = (CAP_BYTES - 1 - st_start) % 2        # one ASCII byte aligns a U+00E9 onto the cap
            st_block = st_block[:5] + ("a" * st_lead + two * ((CAP_BYTES - st_start) // 2 + 10) + "\n",)
            st_registry = adapter_compose.registry_text([(AGENTS_REL, "composed")], [st_block])
            sp = _write_tree(st, st_specs, st_registry, [st_block])
            raw = (st / AGENTS_REL).read_bytes()
            placed = raw[CAP_BYTES - 1:CAP_BYTES + 1] == two.encode("utf-8")
            if st_want == 0:
                placed = placed and max(end for _start, end in sp.values()) < CAP_BYTES - 1
            else:
                placed = placed and min(start for start, _end in sp.values()) > CAP_BYTES
            if not placed:
                failures.append("straddle {}: the fixture did not place a U+00E9 across the cap: bytes at the "
                                "cap {!r}, spans {}".format(st_label, raw[CAP_BYTES - 1:CAP_BYTES + 1], sp))
                continue
            code, out = capture(st, False)
            if st_want == 0:
                if code != 0 or demo_of(st).get("delivered-prefix-obligations") != ["prjint1", "ruleaa"]:
                    failures.append("straddle after-rules: expected exit 0 with every rule delivered, got {}\n"
                                    "{}".format(code, out))
            elif code != 2 or (st / DEMO_REL).exists() or "no rule lies whole" not in out:
                failures.append("straddle before-rules: expected exit 2 (the apex past the cap) with nothing "
                                "written, got {}\n{}".format(code, out))

        # 2c. The apex is not the first rule span: fail closed. gen_agents.agents_key always places the apex
        # first (its own leading component), so the fixture patches it (restored in finally) to sort the apex
        # last for both the fixture render and the build. The precondition proves the patch reached the
        # render (a key bound where the patch cannot reach it leaves the apex first).
        real_sort_key = gen_agents.sort_key
        real_agents_key = gen_agents.agents_key
        gen_agents.agents_key = lambda fm, listed: ((3,) + real_sort_key(fm) if fm.get("apex") is True
                                                    else real_agents_key(fm, listed))
        try:
            al = tmp / "apexlast"
            sp = _write_tree(al, [("prjint1", True, 0), ("ruleaa", False, 10)])
            code, out = capture(al, False)
        finally:
            gen_agents.agents_key = real_agents_key
        if not sp["prjint1"][0] > sp["ruleaa"][0]:
            failures.append("2c fixture did not place the apex last: {}".format(sp))
        if code != 2 or (al / DEMO_REL).exists() or "is not the first rule" not in out:
            failures.append("apex not first: expected exit 2 with nothing written, got {}\n{}".format(code, out))

        # 16. The apex's own priority, apart from listed priority: gen_agents.sort_key patched to sort the apex
        # last (as 2c once did), the apex deliberately left off the list and rulebb listed although priority
        # order puts it after ruleaa. The apex still comes first only through agents_key's apex component, and
        # rulebb comes next only through its listed component: exit 0, spans prjint1, rulebb, ruleaa.
        gen_agents.sort_key = lambda fm: (3, 0, 0, "") if fm.get("apex") is True else real_sort_key(fm)
        try:
            ap = tmp / "apexpriority"
            sp = _write_tree(ap, [("prjint1", True, 0), ("ruleaa", False, 10), ("rulebb", False, 10)],
                             listed=("rulebb",))
            on_disk = _must_deliver.read_declared(ap / _must_deliver.DECL_REL)[0]
            code, out = capture(ap, False)
        finally:
            gen_agents.sort_key = real_sort_key
        if on_disk != ["rulebb"]:
            failures.append("row 16 fixture lists the apex (or not exactly rulebb): {}".format(on_disk))
        order16 = [rid for rid, _span in sorted(sp.items(), key=lambda kv: kv[1][0])]
        if code != 0 or order16 != ["prjint1", "rulebb", "ruleaa"]:
            failures.append("apex and listed priority: expected exit 0 with spans prjint1, rulebb, ruleaa, got {} "
                            "and {}\n{}".format(code, order16, out))

        # 13. A listed-first AGENTS.md whose order differs from AIQT priority order: rulebb listed, ruleaa not.
        # Exit 0 with the spans in listed-first order (red when measure sorts by sort_key: its composition is
        # then not the AGENTS.md bytes, exit 2).
        lf = tmp / "listedfirst"
        sp = _write_tree(lf, [("prjint1", True, 0), ("ruleaa", False, 10), ("rulebb", False, 10)],
                         listed=("prjint1", "rulebb"))
        code, out = capture(lf, False)
        order13 = [rid for rid, _span in sorted(sp.items(), key=lambda kv: kv[1][0])]
        if order13 != ["prjint1", "rulebb", "ruleaa"]:
            failures.append("listed-first fixture did not place rulebb before ruleaa: {}".format(order13))
        if code != 0 or demo_of(lf).get("delivered-prefix-obligations") != ["prjint1", "rulebb", "ruleaa"]:
            failures.append("listed-first: expected exit 0 delivering prjint1, rulebb, ruleaa in that order, got "
                            "{}\n{}".format(code, out))

        # 14. A list naming an id that is not a corpus-id: exit 2 naming it, nothing written (red without
        # listed_ids' membership check: the unknown id sorts nowhere and the build passes).
        uk = tmp / "unknownid"
        _write_tree(uk, [("prjint1", True, 0), ("ruleaa", False, 10)])
        (uk / _must_deliver.DECL_REL).write_text(_must_deliver.fixture_text(["prjint1", "zzzzz9"]), encoding="utf-8")
        code, out = capture(uk, False)
        if code != 2 or (uk / DEMO_REL).exists() or "zzzzz9" not in out:
            failures.append("unknown listed id: expected exit 2 naming zzzzz9 with nothing written, got {}\n{}".format(
                code, out))

        # 15. The helper's write_decl contract (T8 and T18 of check_must_deliver rest on it): write_decl=False
        # leaves no list on a new root, removes one already there, and _tuned passes it to both its writes;
        # the default writes an apex-only list on a new root and leaves a hand-written list byte-identical.
        wd_specs = [("prjint1", True, 0), ("ruleaa", False, 10)]
        wd_new = tmp / "wd-new"
        _write_tree(wd_new, wd_specs, write_decl=False)
        wd_old = tmp / "wd-old"
        _write_tree(wd_old, wd_specs)
        _write_tree(wd_old, wd_specs, write_decl=False)
        wd_tuned = tmp / "wd-tuned"
        _tuned(wd_tuned, [("prjint1", True, 0), ("ruleaa", False, 20000)], "ruleaa", CAP_BYTES - 10,
               write_decl=False)
        for label, wd_root in (("a new root", wd_new), ("a root with a list", wd_old), ("_tuned", wd_tuned)):
            if os.path.lexists(wd_root / _must_deliver.DECL_REL):
                failures.append("write_decl=False on {} left a list at {}".format(label, _must_deliver.DECL_REL))
        wd_default = tmp / "wd-default"
        _write_tree(wd_default, wd_specs)
        if not (wd_default / _must_deliver.DECL_REL).is_file() or _must_deliver.read_declared(
                wd_default / _must_deliver.DECL_REL)[0] != ["prjint1"]:
            failures.append("the default write_decl must write an apex-only list on a new root")
        wd_hand = tmp / "wd-hand"
        hand = ("# hand-written\n" + _must_deliver.fixture_text(["prjint1", "ruleaa"])).encode("utf-8")
        (wd_hand / ".aiqt" / "core").mkdir(parents=True)
        (wd_hand / _must_deliver.DECL_REL).write_bytes(hand)
        _write_tree(wd_hand, wd_specs)
        if (wd_hand / _must_deliver.DECL_REL).read_bytes() != hand:
            failures.append("the default write_decl must leave a hand-written list byte-identical")

        # 17. No apex and no listed in the default mode: the helper refuses rather than write a wrong list.
        try:
            _write_tree(tmp / "noapex-default", [("ruleaa", False, 10), ("rulebb", False, 10)])
        except ValueError as exc:
            if "no apex to list" not in str(exc):
                failures.append("no apex, default mode: the helper's refusal does not say so: {}".format(exc))
        else:
            failures.append("no apex, default mode: the helper must refuse to write a list naming no apex")

        # 3. Under the cap: every rule is delivered, in AGENTS.md order; floor equals delivered.
        uc = tmp / "undercap"
        _write_tree(uc, [("rulecc", False, 10), ("prjint1", True, 0), ("ruleaa", False, 10)])
        code, out = capture(uc, False)
        if (uc / AGENTS_REL).stat().st_size >= CAP_BYTES or code != 0:
            failures.append("under-cap: generate expected exit 0 on a small AGENTS.md, got {}\n{}".format(
                code, out))
        else:
            d = demo_of(uc)
            if (d.get("delivered-prefix-obligations") != ["prjint1", "ruleaa", "rulecc"]
                    or d.get("floor-profile-obligations") != ["prjint1", "ruleaa", "rulecc"]):
                failures.append("under-cap: expected every rule delivered and floor == delivered, got {}".format(d))

        # 4. Missing apex: exit 2 and nothing written. An apex that itself straddles the cap: exit 2.
        na = tmp / "noapex"
        _write_tree(na, [("ruleaa", False, 10), ("rulebb", False, 10)], listed=("ruleaa",))
        if _must_deliver.read_declared(na / _must_deliver.DECL_REL)[0] != ["ruleaa"]:
            failures.append("missing apex: the fixture list must name exactly ruleaa")
        code, out = capture(na, False)
        if code != 2 or (na / DEMO_REL).exists() or "exactly one apex" not in out:
            failures.append("missing apex: expected exit 2 with nothing written, got {}\n{}".format(code, out))
        ba = tmp / "bigapex"
        _write_tree(ba, [("prjint1", True, CAP_BYTES), ("ruleaa", False, 10)])
        code, out = capture(ba, False)
        if code != 2 or (ba / DEMO_REL).exists() or "no rule lies whole" not in out:
            failures.append("apex past the cap: expected exit 2 (no rule delivered), got {}\n{}".format(code, out))

        # 5. Digest mismatch. (a) A hand-edited agents-sha256 is drift and the consumer flags the binding.
        dm = tmp / "digest"
        _write_tree(dm, [("prjint1", True, 0), ("ruleaa", False, 10)])
        capture(dm, False)
        real = hashlib.sha256((dm / AGENTS_REL).read_bytes()).hexdigest()
        demo_path = dm / DEMO_REL
        demo_path.write_text(demo_path.read_text(encoding="utf-8").replace(real, "0" * 64), encoding="utf-8")
        code, out = capture(dm, True)
        if code != 1:
            failures.append("hand-edited digest: --check expected exit 1, got {}\n{}".format(code, out))
        if not any("not bound" in f for f in _demo_superset_findings(demo_of(dm), real, DEMO_REL)):
            failures.append("hand-edited digest: the consumer check did not flag the unbound digest")
        # (b) AGENTS.md regenerated from a changed corpus after the demonstration: drift, then clean on regen.
        capture(dm, False)
        _write_tree(dm, [("prjint1", True, 0), ("ruleaa", False, 11)])
        code, out = capture(dm, True)
        if code != 1:
            failures.append("stale binding: --check expected exit 1 after AGENTS.md changed, got {}\n{}".format(
                code, out))
        code, out = capture(dm, False)
        if code != 0 or demo_of(dm).get("agents-sha256") != hashlib.sha256(
                (dm / AGENTS_REL).read_bytes()).hexdigest():
            failures.append("stale binding: regenerate did not rebind the digest ({})\n{}".format(code, out))

        # 6. Unreadable or ambiguous AGENTS.md: each fails closed (exit 2).
        def unreadable(name, mutate, reason):
            ur = tmp / name
            _write_tree(ur, [("prjint1", True, 0), ("ruleaa", False, 10)])
            note = mutate(ur / AGENTS_REL)
            try:
                if note is None:
                    code, out = capture(ur, False)
                    if code != 2 or (ur / DEMO_REL).exists() or reason not in out:
                        failures.append("{}: expected exit 2 ({}) with nothing written, got {}\n{}".format(
                            name, reason, code, out))
            finally:
                if (ur / AGENTS_REL).is_file():
                    os.chmod(ur / AGENTS_REL, 0o644)

        def mode000(p):
            os.chmod(p, 0)
            if os.access(p, os.R_OK):  # root or a DAC bypass: mode 000 is still readable, observed, not assumed
                print("SELF-TEST NOTE: mode-000 vector not applicable (file still readable)")
                return "skipped"
            return None

        def as_dir(p):
            p.unlink()
            p.mkdir()

        def absent(p):
            p.unlink()

        def bad_utf8(p):
            p.write_bytes(p.read_bytes() + b"\xff\n")

        def hand_edited(p):
            p.write_text(p.read_text(encoding="utf-8") + "\nAn appended line.\n", encoding="utf-8")

        for name, mutate, reason in (("mode000", mode000, "is unreadable"),
                                     ("directory", as_dir, "not a regular file"),
                                     ("absent", absent, "does not exist"),
                                     ("invalid-utf8", bad_utf8, "not valid UTF-8"),
                                     ("hand-edited", hand_edited, "not the gen_agents rendering")):
            unreadable(name, mutate, reason)

        # 7. The block registry. (a) A before-rules block moves every span by exactly the bytes it adds (its
        #    segment, one blank line, and the AIQT-RULES BEGIN line plus its LF), so ruleaa, ending 10 bytes
        #    inside the cap in the legacy layout, ends past it and is no longer delivered. (b) An after-rules
        #    block follows the rule region and is never read as rule text.
        specs = [("prjint1", True, 0), ("ruleaa", False, 20000), ("rulebb", False, 400)]
        lg = tmp / "registry-legacy"
        delta = CAP_BYTES - 10 - _write_tree(lg, specs)["ruleaa"][1]
        specs = [(c, a, p + delta if c == "ruleaa" else p) for c, a, p in specs]
        legacy_spans = _write_tree(lg, specs)
        inner = "A reviewed block placed before the rules."
        before = ("OPF-SELFTEST", AGENTS_REL, "before-rules", 1, "opf/blocks/selftest.md", inner + "\n")
        after = ("OPF-SELFTEST", AGENTS_REL, "after-rules", 1, "opf/blocks/selftest.md", inner + "\n")
        cb = tmp / "registry-before"
        composed_spans = _write_tree(cb, specs, adapter_compose.registry_text([(AGENTS_REL, "composed")], [before]),
                                     [before])
        raw = (cb / AGENTS_REL).read_bytes()
        rules_begin = raw[raw.find(b"<!-- AIQT-RULES:BEGIN"):].split(b"\n", 1)[0]
        block_begin = raw[raw.find(b"<!-- OPF-SELFTEST:BEGIN"):].split(b"\n", 1)[0]
        shift = (len(block_begin) + 1 + len(inner.encode("utf-8")) + 1 + len(b"<!-- OPF-SELFTEST:END -->") + 2
                 + len(rules_begin) + 1)
        moved = sorted(set(composed_spans[c][i] - legacy_spans[c][i] for c in legacy_spans for i in (0, 1)))
        if legacy_spans["ruleaa"][1] != CAP_BYTES - 10 or moved != [shift]:
            failures.append("before-rules block: expected every span moved by {} bytes, got {} (legacy ruleaa "
                            "end {})".format(shift, moved, legacy_spans["ruleaa"][1]))
        code, out = capture(lg, False)
        if code != 0 or demo_of(lg).get("delivered-prefix-obligations") != ["prjint1", "ruleaa"]:
            failures.append("before-rules block: the legacy fixture must deliver prjint1 and ruleaa, got {}\n{}".format(
                code, out))
        code, out = capture(cb, False)
        if code != 0 or demo_of(cb).get("delivered-prefix-obligations") != ["prjint1"]:
            failures.append("before-rules block: ruleaa pushed past the cap must not be delivered, got {}\n{}".format(
                code, out))
        # (b) Only the AIQT-RULES BEGIN line precedes the rules, so every span moves by that line alone (which
        # also pushes ruleaa past the cap); the block text after the rules is never read as rule text.
        ab = tmp / "registry-after"
        after_spans = _write_tree(ab, specs, adapter_compose.registry_text([(AGENTS_REL, "composed")], [after]),
                                  [after])
        moved = sorted(set(after_spans[c][i] - legacy_spans[c][i] for c in legacy_spans for i in (0, 1)))
        code, out = capture(ab, False)
        if moved != [len(rules_begin) + 1] or code != 0 or demo_of(ab).get(
                "delivered-prefix-obligations") != ["prjint1"]:
            failures.append("after-rules block: expected spans moved by {} bytes and exit 0 delivering prjint1, "
                            "got {} / {}\n{}".format(len(rules_begin) + 1, moved, code, out))

        # (c) A managed AGENTS.md: ruleaa ends 10 bytes inside the cap in the region alone (delivered). Adopter
        #     text below the region changes no span (exit 0, still delivered); adopter text above it, here not
        #     valid UTF-8 (adopter text is never decoded), shifts every span by its length, so ruleaa is pushed
        #     past the cap and is not delivered (exit 0, and --check then exits 0); an edit inside the region is
        #     exit 2, and so is a file with no region at all (the pack's own legacy rendering, which
        #     locate_region reports with no refusal reason). The adopter text above and below is not valid
        #     UTF-8, so each adopter-text case is exit 2 if measure() compares or decodes the whole file.
        #     AGENTS.md is pack-immutable, so the registry refuses the managed layout (exit 2, below); these
        #     cases admit it for their run alone by emptying PACK_IMMUTABLE_TARGETS, restored in the finally.
        managed_reg = adapter_compose.registry_text([(AGENTS_REL, "managed")])
        saved_immutable = adapter_compose.PACK_IMMUTABLE_TARGETS
        adapter_compose.PACK_IMMUTABLE_TARGETS = frozenset()
        try:
            mg = tmp / "registry-managed"
            mg_spans = _tuned(mg, specs, "ruleaa", CAP_BYTES - 10, registry=managed_reg)
            region = (mg / AGENTS_REL).read_bytes()
            if (not region.startswith(adapter_compose.REGION_BEGIN + b"\n")
                    or mg_spans["ruleaa"][1] != CAP_BYTES - 10):
                failures.append("managed: the fixture is not a managed region with ruleaa ending at the cap - 10: "
                                "{}".format(mg_spans))
            above = b"# Adopter notes \xff\xfe\n\nOur own text.\n\n"
            mg_pairs = [(src, fm) for src, fm, _ in load_corpus(mg.joinpath(*RULES_PARTS))]
            mg_listed = _must_deliver.listed_ids(mg / _must_deliver.DECL_REL,
                                                 [str(fm["corpus-id"]) for _src, fm in mg_pairs])
            mg_pairs.sort(key=lambda pf: gen_agents.agents_key(pf[1], mg_listed))
            mg_legacy = adapter_compose.compose(AGENTS_REL, gen_agents.HEADER,
                                                gen_agents.bodies_of_pairs(mg_pairs),
                                                adapter_compose.load_registry(mg)).legacy
            for label, raw, want_code, want in (
                    ("region alone", region, 0, ["prjint1", "ruleaa"]),
                    ("adopter text below", region + b"\nAdopter footer \xff\xfe.\n", 0, ["prjint1", "ruleaa"]),
                    ("adopter text above", above + region, 0, ["prjint1"]),
                    ("edited region", above + region.replace(adapter_compose.REGION_END,
                                                             b"local edit\n" + adapter_compose.REGION_END, 1),
                     2, None),
                    ("no region (the legacy rendering)", mg_legacy, 2, None)):
                (mg / AGENTS_REL).write_bytes(raw)
                try:
                    code, out = capture(mg, False)
                except Exception as exc:  # noqa: BLE001  measure() must map every input to an exit code
                    code, out = "raised {}: {}".format(type(exc).__name__, exc), ""
                got = demo_of(mg).get("delivered-prefix-obligations") if code == 0 else None
                if code != want_code or got != want:
                    failures.append("managed ({}): expected exit {} delivering {}, got exit {} delivering "
                                    "{}\n{}".format(label, want_code, want, code, got, out))
                elif code == 0:
                    code, out = capture(mg, True)
                    if code != 0:
                        failures.append("managed ({}): --check after generate expected exit 0, got {}\n{}".format(
                            label, code, out))
        finally:
            adapter_compose.PACK_IMMUTABLE_TARGETS = saved_immutable
        # With the shipped policy the same managed region is refused at registry load: exit 2 in both modes.
        (mg / AGENTS_REL).write_bytes(region)
        for check in (False, True):
            try:
                code, out = capture(mg, check)
            except Exception as exc:  # noqa: BLE001  measure() must map every input to an exit code
                code, out = "raised {}: {}".format(type(exc).__name__, exc), ""
            if code != 2 or "pack-immutable" not in out:
                failures.append("managed (pack-immutable, {}): expected exit 2 naming the class, got exit {}\n"
                                "{}".format("--check" if check else "write", code, out))

        # 8. A rule corpus that is a symlink to the corpus moved elsewhere inside the root is read (exit 0, the
        #    demonstration written); one to the corpus moved outside the root (so following it would build
        #    cleanly) fails closed (exit 2) with nothing written, never followed out of the repository.
        for where, want in (("in-root", 0), ("outside", 2)):
            lk = tmp / ("corpus-" + where)
            _write_tree(lk, [("prjint1", True, 0), ("ruleaa", False, 10)])
            corpus = lk.joinpath(*RULES_PARTS)
            target = lk / "shared" / "rules" if where == "in-root" else tmp / "outside-corpus"
            target.parent.mkdir(exist_ok=True)
            shutil.move(str(corpus), str(target))
            corpus.symlink_to(target if where == "outside" else os.path.relpath(target, corpus.parent))
            code, out = capture(lk, False)
            if (code, (lk / DEMO_REL).exists(), LINK_OUTSIDE_ROOT in out) != (want, want == 0, want == 2):
                failures.append("a rule corpus that is a symlink {}: expected exit {} with the demonstration {}, "
                                "got {}\n{}".format(where, want, "written" if want == 0 else "not written", code,
                                                    out))

        # 9. .aiqt/release/ above the demonstration symlinked outside the root fails closed (exit 2) in --check and
        #    write mode with the demonstration there untouched; symlinked inside the root, it is read and rewritten.
        failures.extend(linked_dir_failures(
            tmp / "linked", "release", lambda base: _write_tree(base, [("prjint1", True, 0), ("ruleaa", False, 10)]),
            run, ".aiqt/release", DEMO_REL))

        # 11. A split rule is delivered on its core body: ruleaa's core ends 10 bytes inside the cap and its
        #     detail layer (5000 bytes) goes after rulebb, which straddles the cap. Then the same specs under
        #     two mutants of gen_agents.bodies_of_pairs must not give exit 0 with [prjint1, ruleaa] delivered.
        v11_detail = "Detail text " + "d" * 5000 + "."
        v11_specs = [("prjint1", True, 0), ("ruleaa", False, 20000, v11_detail), ("rulebb", False, 400)]

        def v11_outcome(root):
            try:
                sp = _tuned(root, v11_specs, "ruleaa", CAP_BYTES - 10)
            except Exception as exc:  # noqa: BLE001  a mutant may surface as any exception
                return "fixture raised {!r}".format(exc), None, None
            code, out = capture(root, False)
            delivered = demo_of(root).get("delivered-prefix-obligations") if code == 0 else None
            return code, delivered, (sp, out)

        def v11_detail_in_place(pairs):
            out = []
            for src, _fm in pairs:
                detail = gen_agents.detail_body_of(src)
                core = gen_agents.core_body_of(src)
                out.append(core if detail is None else core + "\n\n" + detail)
            return out

        def v11_core_dropped(pairs):
            out = []
            for src, _fm in pairs:
                detail = gen_agents.detail_body_of(src)
                core = gen_agents.core_body_of(src)
                out.append(core if detail is None else core.split("\n", 1)[0] + "\n\n" + detail.split("\n\n", 1)[1])
            return out

        code, delivered, info = v11_outcome(tmp / "split-delivered")
        raw = (tmp / "split-delivered" / AGENTS_REL).read_bytes() if code == 0 else b""
        if (code, delivered) != (0, ["prjint1", "ruleaa"]):
            failures.append("split rule: a rule whose core ends inside the cap must be delivered and the "
                            "straddling rule after it not; got exit {}, delivered {}, {}".format(code, delivered, info))
        elif not (0 <= raw.find(b"# Rule rulebb") < raw.find(b"Detail text ") and raw.find(b"Detail text ") > CAP_BYTES):
            failures.append("split rule: the detail section must follow the next rule, past the cap")
        real_bodies = gen_agents.bodies_of_pairs
        for mutant_name, mutant in (("detail at the rule's place", v11_detail_in_place),
                                    ("core dropped", v11_core_dropped)):
            gen_agents.bodies_of_pairs = mutant
            try:
                code, delivered, _info = v11_outcome(tmp / ("split-mutant-" + mutant_name.split(" ")[0]))
            finally:
                gen_agents.bodies_of_pairs = real_bodies
            if (code, delivered) == (0, ["prjint1", "ruleaa"]):
                failures.append("split rule: the {} mutant still gives exit 0 with [prjint1, ruleaa] delivered, "
                                "so the vector does not judge the detail placement".format(mutant_name))

        # 12. rule_spans() over the detail tail directly.
        v12_rules = [("prjint1", b"## A\n\nApex."), ("ruleaa", b"## B\n\nCore."), ("rulebb", b"## C\n\nNext.")]
        v12_details = [("ruleaa", b"## B (detail)\n\nMore.")]
        v12_good = b"## A\n\nApex.\n\n## B\n\nCore.\n\n## C\n\nNext.\n\n## B (detail)\n\nMore.\n"
        try:
            got = rule_spans(v12_good, v12_rules, v12_details)
            if [rid for rid, _s, _e in got] != ["prjint1", "ruleaa", "rulebb"] or got[1][2] != v12_good.find(
                    b"Core.") + len(b"Core."):
                failures.append("rule_spans tail: the exact tail must give the three core spans, got {}".format(got))
        except Exception as exc:  # noqa: BLE001
            failures.append("rule_spans tail: the exact tail raised {!r}".format(exc))
        for label, agents, details in (
                ("a stray byte after the last detail section", v12_good + b"x\n", v12_details),
                ("a missing detail section", v12_good.replace(b"\n\n## B (detail)\n\nMore.", b""), v12_details),
                ("a duplicated detail section", v12_good + b"\n## B (detail)\n\nMore.\n", v12_details),
                ("a detail section before the last rule's core",
                 b"## A\n\nApex.\n\n## B\n\nCore.\n\n## B (detail)\n\nMore.\n\n## C\n\nNext.\n", v12_details),
                ("a detail section the corpus does not declare", v12_good, [])):
            try:
                rule_spans(agents, v12_rules, details)
            except DemoError:
                continue
            except Exception as exc:  # noqa: BLE001
                failures.append("rule_spans tail ({}): expected DemoError, raised {!r}".format(label, exc))
                continue
            failures.append("rule_spans tail ({}): expected DemoError, got spans".format(label))

        # 18. The listed-first order with detail layers: ruleaa (unlisted) and rulebb (listed) are both split, and
        #     AIQT priority order puts ruleaa first. The cores run prjint1, rulebb, ruleaa and the detail sections
        #     follow every core in that same order, rulebb's then ruleaa's: exit 0 delivering all three on their
        #     cores. A bodies_of_pairs mutant ordering the detail sections by sort_key, and an agents_key mutant
        #     ignoring the list, each give another order (the fixture and measure share both, so each mutant
        #     still builds; the order it writes is what this row judges).
        v18_specs = [("prjint1", True, 0), ("ruleaa", False, 10, "Detail of ruleaa."),
                     ("rulebb", False, 10, "Detail of rulebb.")]
        v18_marks = (b"Obligation text rulebb", b"Obligation text ruleaa", b"Detail of rulebb.", b"Detail of ruleaa.")

        def v18_outcome(name):
            root = tmp / name
            try:
                _write_tree(root, v18_specs, listed=("prjint1", "rulebb"))
            except Exception as exc:  # noqa: BLE001  a mutant may surface as any exception
                return "fixture raised {!r}".format(exc), None, None
            code, out = capture(root, False)
            raw = (root / AGENTS_REL).read_bytes()
            delivered = demo_of(root).get("delivered-prefix-obligations") if code == 0 else None
            return code, delivered, [raw.find(mark) for mark in v18_marks]

        def v18_good(outcome):
            code, delivered, marks = outcome
            return (code == 0 and delivered == ["prjint1", "rulebb", "ruleaa"]
                    and 0 <= marks[0] < marks[1] < marks[2] < marks[3])

        v18 = v18_outcome("listed-split")
        if not v18_good(v18):
            failures.append("listed split rules: expected exit 0 delivering prjint1, rulebb, ruleaa with the cores in "
                            "that order and then the detail sections of rulebb and ruleaa, got {!r}".format(v18))

        def v18_details_by_priority(pairs):
            by_priority = sorted(pairs, key=lambda pf: gen_agents.sort_key(pf[1]))
            details = [gen_agents.detail_body_of(src) for src, _fm in by_priority]
            return [gen_agents.core_body_of(src) for src, _fm in pairs] + [d for d in details if d is not None]

        real_bodies = gen_agents.bodies_of_pairs
        real_agents_key = gen_agents.agents_key
        for mutant_name, attr, mutant in (
                ("detail sections in AIQT priority order", "bodies_of_pairs", v18_details_by_priority),
                ("the list ignored", "agents_key", lambda fm, listed: real_agents_key(fm, ()))):
            setattr(gen_agents, attr, mutant)
            try:
                v18m = v18_outcome("listed-split-mutant-" + attr)
            finally:
                gen_agents.bodies_of_pairs = real_bodies
                gen_agents.agents_key = real_agents_key
            if v18_good(v18m):
                failures.append("listed split rules: the {} mutant still gives the listed-first order, so the row "
                                "does not judge it".format(mutant_name))
    finally:
        for dirpath, _dirnames, filenames in os.walk(tmp):
            for fn in filenames:
                try:
                    os.chmod(os.path.join(dirpath, fn), 0o644)
                except OSError:
                    pass
        shutil.rmtree(tmp, ignore_errors=True)
    # 10. An unknown option is exit 2 with the usage line and runs nothing (red when main()'s guard is reverted):
    #     gen_rules._argv_guard_failures drives main() with run and repo_root stood in for, touching no file.
    from gen_rules import _argv_guard_failures
    failures.extend(_argv_guard_failures(globals(), "gen_first_pin_demo.py"))

    if failures:
        print("SELF-TEST FAIL:")
        for f in failures:
            print("  - " + f)
        return 1
    print("SELF-TEST PASS: obligations() adds an undelivered apex to the floor; a rule straddling the cap, "
          "or ending one byte past it, is not delivered and one ending exactly at it is; spans are measured "
          "in UTF-8 bytes, not characters, and a two-byte character straddling the cap (only a block can "
          "hold one) leaves every rule delivered after the rules and fails closed before them; an apex that "
          "is not the first rule fails closed (exit 2); an "
          "AGENTS.md under the cap delivers every rule; a missing apex and an apex past the cap fail closed "
          "(exit 2); a digest mismatch is drift (exit 1) and the consumer flags it; an unreadable, absent, "
          "non-regular, non-UTF-8 or hand-edited AGENTS.md fails closed (exit 2); a before-rules block moves "
          "every span by exactly the bytes it adds and can push a rule past the cap, and an after-rules block "
          "is never read as rule text; a managed AGENTS.md is measured in its AIQT-PACK region, adopter text "
          "above it (UTF-8 or not) shifting every span and adopter text below it shifting none, and an edited "
          "region fails closed (exit 2); a rule corpus symlinked inside the root is read, and one symlinked "
          "outside the root fails closed (exit 2) with nothing written; an .aiqt/release/ symlinked outside the "
          "root fails closed (exit 2) with the demonstration there untouched, and one inside the root is followed; "
          "the spans follow the listed-first order (the apex, the listed rules, then the rest), each component "
          "of that order is needed, and a list naming an id outside the corpus fails closed (exit 2); the "
          "fixture helper writes, keeps or omits the list as asked; "
          "an unknown option is exit 2 with the usage line and runs nothing; a split rule whose core ends inside "
          "the cap is delivered with its detail after the next rule, and a mutant placing the detail at the rule "
          "or dropping the core changes that outcome; a stray, missing, duplicated, misplaced or undeclared "
          "detail section fails closed; and the detail sections follow every core in the listed-first order.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
