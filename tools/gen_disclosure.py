#!/usr/bin/env python3
"""Generate root DISCLOSURE.md from disclosure.toml.

The site's disclosure page (site/disclosure/index.html) is a template page tools/gen_draft_site.py
generates; this generator renders the repository face only. The overclaim guard is STRUCTURAL, not a lint: every [[row]] must carry a non-empty claim, a
non-empty limitation, and at least one evidence link, so a claim can never render without its paired
limitation and its pointer. The load step fails closed (exit 2) before anything renders on:

  1. an unknown key (top level, row, or evidence entry): a typo like `limitations` can never silently
     drop a guard;
  2. a row missing a non-empty id/topic/claim/limitation or a non-empty evidence array;
  3. an href that is not a well-formed site-internal path or external HTTPS URL: the href is PARSED,
     not prefix-matched, so a hostless "https://" and a scheme-relative "//host/x" both fail closed
     (a prefix match let them render). Backslashes and control/whitespace characters are rejected up
     front, so a browser-normalized "/\\evil" or "/\\/evil" open redirect cannot slip past the
     leading-slash test; any port on an external URL must be numeric. An internal link is one leading
     slash with no scheme and no netloc; an external link is https with a non-empty host. check_site.py
     then validates every internal target and anchor;
  4. a duplicate id, or an id that is not [a-z0-9-]+ (it becomes the HTML id disclosure-<id>);
  5. an en/em dash in any emitted text (check_no_dashes.py does not scan root toml, so this is the dash
     gate for disclosure.toml, exactly as gen_mappings.py:_no_dash is for the manifests);
  6. the literal placeholder marker "[[ARCHITECT" in any emitted text (defense in depth: unapproved
     scaffolding can never render to the public page);
  7. a `pending` key present but empty (a malformed row, not "no marker").
  8. a malformed list: `items` (the bulleted list after the claim) and `detail` (the paragraphs of the
     row's "the full list" section at the end of DISCLOSURE.md) are optional, and each one present must
     be a non-empty array of strings that pass the guards above. A row with a detail needs an evidence
     link to that section's address, so the full list never stands without its link;
  9. a missing or malformed [[code]]/[[noncode]] shipped-path declaration: both arrays required and
     non-empty, every row a table with only its allowed keys and a non-empty whitespace-free prefix
     that is unique across both arrays, and on a [[code]] row a guarded plain-language label;
  10. a what-it-is-made-of row without the [[CODE-PATHS]] marker in its claim or as a detail paragraph of
     its own, or the marker anywhere outside a claim, a limitation or such a paragraph (title, note,
     site_base, topic, pending, items, a detail paragraph with other text, evidence text and href, a
     declared prefix, and a code label all refuse it, each asserted by a marker-naming diagnostic). The
     marker renders to the shipped-code list built from the [[code]] labels (declaration order, distinct
     labels once): joined with semicolons in a sentence, one bullet for each label as a detail paragraph.
     So the public list and the release accounting in tools/check_reference_facts.py share one declared
     source.

The disclosure page has a source of its own, site/draft-src/disclosure.toml. A run also compares its entries
with the rows (page_findings) and exits 1 on a difference in a heading, side-list name, claim, list item,
limitation, evidence text or link target, and on a row with a pending text, for which the page has no place.
The two files write the site's own link targets in different forms, so these are compared without the leading
slash and the slash before the "#". The detail paragraphs stand only in DISCLOSURE.md and are not compared.

Byte-reproducible: no wall-clock timestamp is embedded, so --check is a stable drift gate.

  gen_disclosure.py            regenerate DISCLOSURE.md
  gen_disclosure.py --check    exit 1 if it is out of date or the page source differs; exit 2 on malformed
                               input
  gen_disclosure.py --self-test  assert each fail-closed guard refuses its malformed fixture
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: gen_disclosure.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import html
import re
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import (EVIDENCE_SEPARATOR, evidence_words, load_toml, reconcile, repo_root,  # noqa: E402
                         unknown_args_refused)

EN, EM = "–", "—"
PLACEHOLDER = "[[ARCHITECT"
ID_RE = re.compile(r"^[a-z0-9-]+$")
ALLOWED_TOP = {"title", "note", "site_base", "row", "code", "noncode"}
ALLOWED_ROW = {"id", "topic", "claim", "limitation", "evidence", "pending", "items", "detail"}
ALLOWED_EV = {"text", "href"}
DEFAULT_BASE = "https://aiqt.ai"
PAGE_SOURCE = "site/draft-src/disclosure.toml"

# The what-it-is-made-of row carries this marker; validate() replaces it with the shipped-code list
# built from the [[code]] labels, so the public list and the release accounting share one declared
# source (tools/check_reference_facts.py imports shipped_declaration below and checks the same rows
# against the release manifest). The marker is REQUIRED in that row (in its claim, or alone as a detail
# paragraph), allowed in any claim or limitation and alone as any detail paragraph, and refused anywhere else.
MARKER = "[[CODE-PATHS]]"
CODE_ROW_ID = "what-it-is-made-of"
ALLOWED_CODE = {"prefix", "label"}
ALLOWED_NONCODE = {"prefix"}

# Declares this generator's outputs for the gensrc registry (tools/gen_gensrc.py); additive metadata
# only, it does not affect what this generator produces. The site's disclosure page
# (site/disclosure/index.html) is a template page tools/gen_draft_site.py generates, not a target here.
GENSRC_OUTPUTS = (
    {"target": "DISCLOSURE.md", "kind": "file",
     "sources": ("disclosure.toml",), "regenerate": "python3 tools/gen_disclosure.py"},
)


def _md_text(value):     # markdown link text: neutralize brackets and backslashes
    return value.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def _md_href(value):     # markdown link destination: angle-bracket it when it holds spaces or parens
    if any(ch in value for ch in " ()"):
        return "<" + value.replace("\\", "\\\\").replace("<", "\\<").replace(">", "\\>") + ">"
    return value


def _guard(value, where):
    """A required, emitted string: present, a non-empty non-whitespace str, no placeholder, no dash.
    Fail closed (ValueError) otherwise, so main() exits 2 rather than rendering a malformed value."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("{}: missing or empty required text".format(where))
    if PLACEHOLDER in value:
        raise ValueError("{}: contains the unapproved placeholder marker {!r}".format(where, PLACEHOLDER))
    if EN in value or EM in value:
        raise ValueError("{}: emitted text contains an en/em dash: {!r}".format(where, value))
    return value


def _check_href(href, where):
    """Fail closed unless href is a well-formed site-internal path or external HTTPS URL. Parse it
    (urlsplit), never prefix-match: a prefix check on 'https://' or '/' admits a hostless 'https://'
    and a scheme-relative '//host/x'. An internal link is a single leading slash with no scheme and
    no netloc; an external link is https with a non-empty host and, if a port is present, a numeric
    one. Everything else raises ValueError.

    Backslashes and control/whitespace characters are rejected UP FRONT, before the path/netloc
    tests: a browser normalizes a backslash to '/', so a path like '/\\evil' or '/\\/evil' is a
    scheme-relative '//evil' open redirect in disguise that the leading-slash test alone would pass;
    a control or whitespace character has no place in a static href and can hide such a payload."""
    if "\\" in href:
        raise ValueError(
            "{}: href {!r} contains a backslash (a disguised scheme-relative redirect); "
            "use '/' in an internal path".format(where, href))
    if any(ord(ch) < 0x20 or ord(ch) == 0x7f or ch.isspace() for ch in href):
        raise ValueError(
            "{}: href {!r} contains a control or whitespace character".format(where, href))
    parts = urlsplit(href)
    if parts.scheme:
        if parts.scheme.lower() != "https" or not parts.hostname:
            raise ValueError(
                "{}: href {!r} must be an https URL with a host, or a site-internal '/path'".format(
                    where, href))
        try:
            parts.port  # accessing a non-numeric port raises ValueError; reject it fail-closed
        except ValueError:
            raise ValueError(
                "{}: href {!r} has a non-numeric port".format(where, href)) from None
    elif parts.netloc:
        # a scheme-relative "//host/x" has no scheme but a netloc: not an internal path, fail closed
        raise ValueError("{}: href {!r} is scheme-relative (//host); use https:// or '/path'".format(
            where, href))
    elif not (href.startswith("/") and not href.startswith("//")):
        raise ValueError(
            "{}: href {!r} must be an internal '/path' or an external https URL".format(where, href))
    return href


def shipped_declaration(data):
    """Validated ([[code]] rows, [[noncode]] rows) of the shipped-path declaration, or ValueError.
    Each row carries a non-empty, whitespace-free path prefix, unique across BOTH arrays (a path is
    classified by the LONGEST declared prefix that starts it, so declaring a tree and a subtree is
    unambiguous and no ordering rule exists); each [[code]] row carries a plain-language label under
    the _guard rules, with the marker itself refused. Both arrays are required and non-empty: the
    public sentence renders from [[code]], and the release accounting needs both. Exercised directly
    by --self-test and imported by tools/check_reference_facts.py, so the prose and the gate cannot
    validate two different shapes."""
    if not isinstance(data, dict):
        raise ValueError("top level: expected a table")
    out, seen = [], set()
    for key, allowed in (("code", ALLOWED_CODE), ("noncode", ALLOWED_NONCODE)):
        rows_in = data.get(key)
        if not isinstance(rows_in, list) or not rows_in or not all(isinstance(r, dict) for r in rows_in):
            raise ValueError("{}: expected a non-empty array of [[{}]] tables".format(key, key))
        rows = []
        for pos, row in enumerate(rows_in, 1):
            where = "{} row {}".format(key, pos)
            unknown = set(row) - allowed
            if unknown:
                raise ValueError("{}: unknown key(s): {}".format(where, ", ".join(sorted(unknown))))
            prefix = row.get("prefix")
            if not isinstance(prefix, str) or not prefix or any(ch.isspace() for ch in prefix):
                raise ValueError("{}: prefix must be a non-empty string with no whitespace".format(where))
            if MARKER in prefix:
                raise ValueError("{}: the {} marker belongs only in a row claim, limitation or detail".format(
                    where, MARKER))
            if prefix in seen:
                raise ValueError("{}: duplicate prefix {!r}".format(where, prefix))
            seen.add(prefix)
            entry = {"prefix": prefix}
            if key == "code":
                label = _guard(row.get("label"), where + " label")
                if MARKER in label:
                    raise ValueError("{}: label contains the {} marker".format(where, MARKER))
                entry["label"] = label
            rows.append(entry)
        out.append(rows)
    return out[0], out[1]


def code_labels(code_rows):
    """The [[code]] labels in declaration order, each distinct label once (two prefixes may share one label
    and read as one list item)."""
    return list(dict.fromkeys(row["label"] for row in code_rows))


def code_paths_list(code_rows):
    """The shipped-code list the marker renders to in a sentence: the code_labels, joined with semicolons
    because the labels themselves hold commas."""
    labels = code_labels(code_rows)
    if len(labels) == 1:
        return labels[0]
    return "; ".join(labels[:-1]) + "; and " + labels[-1]


def _guarded_list(row, key, where):
    """The optional array of strings at key, each under the _guard rules, or None when the row has no such key."""
    if key not in row:
        return None
    if not isinstance(row[key], list) or not row[key]:
        raise ValueError("{}: {} must be a non-empty array of strings".format(where, key))
    return [_guard(value, "{} {}[{}]".format(where, key, pos)) for pos, value in enumerate(row[key], 1)]


def detail_heading(topic):
    """The heading of a row's full-list section in DISCLOSURE.md."""
    return topic + ": the full list"


DISCLOSURE_URL = "https://github.com/jposluns/guardrails/blob/main/DISCLOSURE.md"


def heading_anchor(heading):
    """The anchor GitHub gives a heading of ASCII letters, digits, spaces and punctuation: lower case, the
    punctuation dropped, a hyphen for each space (its rule as known here, not read from GitHub by a check)."""
    return re.sub(r"[^a-z0-9 _-]", "", heading.lower()).replace(" ", "-")


def validate(data):
    """Return the validated (title, note, site_base, rows) or raise ValueError. rows is a list of dicts
    with a validated id/topic/claim/limitation, an evidence list of {text, href}, an optional
    pending string, and optional items and detail lists (the marker paragraph of a detail list becomes the
    list of code labels). This is the single fail-closed guard, exercised directly by --self-test."""
    if not isinstance(data, dict):
        raise ValueError("top level: expected a table")
    unknown = set(data) - ALLOWED_TOP
    if unknown:
        raise ValueError("top level: unknown key(s): {}".format(", ".join(sorted(unknown))))
    title = _guard(data.get("title"), "title")
    note = _guard(data.get("note"), "note")
    site_base = data.get("site_base", DEFAULT_BASE)
    _guard(site_base, "site_base")
    rows_in = data.get("row")
    if not isinstance(rows_in, list) or not rows_in:
        raise ValueError("row: expected a non-empty array of [[row]] tables")
    rows, seen_ids = [], set()
    for pos, row in enumerate(rows_in, 1):
        if not isinstance(row, dict):
            raise ValueError("row {}: expected a table".format(pos))
        unknown = set(row) - ALLOWED_ROW
        if unknown:
            raise ValueError("row {}: unknown key(s): {}".format(pos, ", ".join(sorted(unknown))))
        rid = _guard(row.get("id"), "row {} id".format(pos))
        if not ID_RE.fullmatch(rid):
            raise ValueError("row {}: id {!r} must match [a-z0-9-]+".format(pos, rid))
        if rid in seen_ids:
            raise ValueError("row {}: duplicate id {!r}".format(pos, rid))
        seen_ids.add(rid)
        where = "row {} ({})".format(pos, rid)
        topic = _guard(row.get("topic"), where + " topic")
        claim = _guard(row.get("claim"), where + " claim")
        limitation = _guard(row.get("limitation"), where + " limitation")
        ev_in = row.get("evidence")
        if not isinstance(ev_in, list) or not ev_in:
            raise ValueError("{}: evidence must be a non-empty array of links".format(where))
        evidence = []
        for ei, ev in enumerate(ev_in, 1):
            if not isinstance(ev, dict):
                raise ValueError("{}: evidence[{}] must be a table".format(where, ei))
            unknown = set(ev) - ALLOWED_EV
            if unknown:
                raise ValueError("{}: evidence[{}] unknown key(s): {}".format(
                    where, ei, ", ".join(sorted(unknown))))
            etext = _guard(ev.get("text"), "{} evidence[{}] text".format(where, ei))
            href = _guard(ev.get("href"), "{} evidence[{}] href".format(where, ei))
            _check_href(href, "{} evidence[{}] href".format(where, ei))
            evidence.append({"text": etext, "href": href})
        pending = None
        if "pending" in row:
            pending = _guard(row.get("pending"), where + " pending")
        rows.append({"id": rid, "topic": topic, "claim": claim, "limitation": limitation,
                     "evidence": evidence, "pending": pending,
                     "items": _guarded_list(row, "items", where),
                     "detail": _guarded_list(row, "detail", where)})
    code_rows, _ = shipped_declaration(data)
    listing = code_paths_list(code_rows)
    for where, value in (("title", title), ("note", note), ("site_base", site_base)):
        if MARKER in value:
            raise ValueError("{}: the {} marker belongs only in a row claim, limitation or detail".format(
                where, MARKER))
    made_of_has_marker = False
    for row in rows:
        for field in ("topic", "pending"):
            if row[field] and MARKER in row[field]:
                raise ValueError("row {} {}: the {} marker belongs only in a claim, limitation or detail".format(
                    row["id"], field, MARKER))
        for ev in row["evidence"]:
            if MARKER in ev["text"] or MARKER in ev["href"]:
                raise ValueError("row {} evidence: the {} marker belongs only in a claim, limitation "
                                 "or detail".format(row["id"], MARKER))
        if any(MARKER in item for item in row["items"] or ()):
            raise ValueError("row {} items: the {} marker belongs only in a claim, limitation or detail".format(
                row["id"], MARKER))
        if any(MARKER in part and part != MARKER for part in row["detail"] or ()):
            raise ValueError("row {} detail: the {} marker must be a paragraph of its own".format(
                row["id"], MARKER))
        if row["id"] == CODE_ROW_ID and (MARKER in row["claim"] or MARKER in (row["detail"] or ())):
            made_of_has_marker = True
        if row["detail"]:
            target = DISCLOSURE_URL + "#" + heading_anchor(detail_heading(row["topic"]))
            if not any(ev["href"] == target for ev in row["evidence"]):
                raise ValueError("row {}: its detail needs an evidence link to {!r}".format(
                    row["id"], target))
            row["detail"] = [code_labels(code_rows) if part == MARKER else part for part in row["detail"]]
        row["claim"] = row["claim"].replace(MARKER, listing)
        row["limitation"] = row["limitation"].replace(MARKER, listing)
    if not made_of_has_marker:
        raise ValueError("row {}: a claim or detail carrying the {} marker is required, so the public "
                         "shipped-code list renders only from the [[code]] declaration".format(
                             CODE_ROW_ID, MARKER))
    return title, note, site_base, rows


def _plain(value):
    """The page source's inline HTML text as plain text: character references decoded, list items alike."""
    if isinstance(value, list):
        return [_plain(item) for item in value]
    return html.unescape(value) if isinstance(value, str) else value


def _link_key(text, href):
    """What the two sources must share of an evidence link: its text and its target, a target on the site itself
    without its leading slash and the slash before the "#", since the two files write those differently."""
    if isinstance(href, str) and not href.startswith("https://"):
        path, mark, anchor = href.partition("#")
        href = path.removeprefix("/").removesuffix("/") + mark + anchor
    return text, href


def page_findings(rows, page):
    """Each difference between the validated rows and the entry components of the page source, or []. The page
    source writes inline HTML, so its text is compared with character references decoded; markup in it is a
    difference, since a row holds plain text."""
    body = page.get("body")
    entries = [part for part in (body if isinstance(body, list) else ())
               if isinstance(part, dict) and part.get("component") == "entry"]
    topics, headings = [row["topic"] for row in rows], [_plain(entry.get("heading")) for entry in entries]
    if topics != headings:
        return ["the entry headings {!r} are not the row topics {!r}".format(headings, topics)]
    found = []
    for row, entry in zip(rows, entries):
        if row["pending"]:
            found.append("the pending text of the row {!r}: the page has no place for it".format(row["topic"]))
        if "rail" in entry and _plain(entry["rail"]) != row["topic"]:
            found.append("the side-list name of the entry {!r}: not its heading".format(row["topic"]))
        links = entry.get("evidence")
        theirs_links = [_link_key(link.get("text"), link.get("href")) if isinstance(link, dict) else None
                        for link in (links if isinstance(links, list) else ())]
        for key, ours, theirs in (("claim", row["claim"], _plain(entry.get("claim"))),
                                  ("items", row["items"], _plain(entry.get("items"))),
                                  ("limitation", row["limitation"], _plain(entry.get("limitation"))),
                                  ("evidence", [_link_key(ev["text"], ev["href"]) for ev in row["evidence"]],
                                   theirs_links)):
            if ours != theirs:
                found.append("the {} of the entry {!r}: not as in disclosure.toml".format(key, row["topic"]))
    return found


def render_md(title, note, site_base, rows):
    def dest(href):
        return href if href.startswith("https://") else site_base + href

    def link(ev, first):
        before, words, after = evidence_words(ev["text"])
        before = before if first else before.lower()  # "; the log" after the first link, not "; The log"
        return "{}[{}]({}){}".format(_md_text(before), _md_text(words), _md_href(dest(ev["href"])), _md_text(after))
    lines = ["# " + title, "", note, ""]
    for row in rows:
        lines.append("## " + row["topic"])
        lines.append("")
        lines.append("Claim: " + row["claim"])
        lines.append("")
        if row["items"]:
            lines.extend("- " + item for item in row["items"])
            lines.append("")
        lines.append("Limitation: " + row["limitation"])
        lines.append("")
        lines.append("Evidence: " + EVIDENCE_SEPARATOR.join(
            link(ev, pos == 0) for pos, ev in enumerate(row["evidence"])))
        lines.append("")
        if row["pending"]:
            lines.append("Pending: " + row["pending"])
            lines.append("")
    for row in rows:
        if row["detail"]:
            lines.extend(["## " + detail_heading(row["topic"]), ""])
            for part in row["detail"]:
                lines.extend(["- " + label for label in part] if isinstance(part, list) else [part])
                lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# A well-formed disclosure.toml and page for the tree the linked-directory vectors render: the same
# declaration as the in-memory good fixture below, in TOML.
_TREE_TOML = (
    'title = "T"\nnote = "N"\nsite_base = "https://aiqt.ai"\n\n'
    '[[code]]\nprefix = "tools/"\nlabel = "the tooling under tools/"\n\n'
    '[[code]]\nprefix = "site/"\nlabel = "the JavaScript under site/"\n\n'
    '[[noncode]]\nprefix = "README.md"\n\n'
    '[[row]]\nid = "what-it-is-made-of"\ntopic = "A"\nclaim = "C: ' + MARKER + '."\nlimitation = "L"\n'
    'evidence = [{ text = "e", href = "/evidence#release" }]\n'
)
_TREE_PAGE = (
    '[[body]]\ncomponent = "entry"\nheading = "A"\n'
    'claim = "C: the tooling under tools/; and the JavaScript under site/."\nlimitation = "L"\n'
    'evidence = [{ text = "e", href = "/evidence#release" }]\n'
)


def _write_tree(root):
    """A synthetic tree with disclosure.toml and the page source that says the same, for run(root, check)."""
    root = Path(root)
    (root / "disclosure.toml").write_text(_TREE_TOML, encoding="utf-8")
    (root / PAGE_SOURCE).parent.mkdir(parents=True, exist_ok=True)
    (root / PAGE_SOURCE).write_text(_TREE_PAGE, encoding="utf-8")


def _list_self_test():
    """The rows for the lists, the evidence line and the page comparison: one failure line for each that does not
    hold. _self_test calls it; it writes nothing, so it can also be called alone."""
    base = {"title": "T", "note": "N",
            "code": [{"prefix": "tools/", "label": "the tooling"}, {"prefix": "x/", "label": "the tooling"},
                     {"prefix": "site/", "label": "the pages"}],
            "noncode": [{"prefix": "README.md"}]}
    row = {"id": CODE_ROW_ID, "topic": "Made of", "claim": "C & c:", "items": ["one", "two"], "limitation": "L",
           "detail": ["Before.", MARKER, "After."],
           "evidence": [{"text": "The data flow, by tier", "href": "/a#b"},
                        {"text": "Where it stands", "href": DISCLOSURE_URL + "#made-of-the-full-list"}]}
    failures = []

    def expect(name, ok, detail=""):
        if not ok:
            failures.append("{}: {!r}".format(name, detail))

    for name, change, want in (
            ("refuse/items-empty", {"items": []}, "items must be a non-empty array of strings"),
            ("refuse/items-string", {"items": "one"}, "items must be a non-empty array of strings"),
            ("refuse/items-blank", {"items": ["one", " "]}, "items[2]: missing or empty"),
            ("refuse/items-dash", {"items": ["a" + EN + "b"]}, "en/em dash"),
            ("refuse/items-marker", {"items": [MARKER]}, "items: the " + MARKER + " marker"),
            ("refuse/detail-empty", {"detail": []}, "detail must be a non-empty array of strings"),
            ("refuse/detail-marker-in-text", {"detail": ["The code: " + MARKER]}, "a paragraph of its own"),
            ("refuse/detail-without-marker", {"detail": ["Before."]}, "a claim or detail carrying the"),
            ("refuse/detail-without-its-link", {"topic": "Made"}, "link to " + repr(DISCLOSURE_URL + "#made-the-full-list")),
            ("refuse/detail-link-on-another-host", {"evidence": [{
                "text": "Where it stands", "href": "https://x.example/DISCLOSURE.md#made-of-the-full-list"}]},
             "its detail needs an evidence link to")):
        try:
            validate({**base, "row": [{**row, **change}]})
            failures.append("{}: accepted".format(name))
        except ValueError as exc:
            expect(name, want in str(exc), str(exc))
    title, note, site_base, rows = validate({**base, "row": [row]})
    got = render_md(title, note, site_base, rows)
    expect("render/list-links-and-full-list", got == (
        "# T\n\nN\n\n## Made of\n\nClaim: C & c:\n\n- one\n- two\n\nLimitation: L\n\n"
        "Evidence: The [data flow](https://aiqt.ai/a#b), by tier; [Where it stands](" + DISCLOSURE_URL
        + "#made-of-the-full-list)\n\n"
        "## Made of: the full list\n\nBefore.\n\n- the tooling\n- the pages\n\nAfter.\n"), got)
    later = render_md(title, note, site_base, [{**rows[0], "items": None, "detail": None, "evidence": [
        {"text": "The log", "href": "/a"}, {"text": "The flow", "href": "/b"}]}])
    expect("render/lower-case-the-after-the-first-link", later.endswith(
        "Evidence: The [log](https://aiqt.ai/a); the [flow](https://aiqt.ai/b)\n"), later)
    for name, text, want in (("words/whole", "What it is", ("", "What it is", "")),
                             ("words/article-and-tail", "The flow, by tier", ("The ", "flow", ", by tier")),
                             ("words/nothing-left", "The , x", ("", "The , x", ""))):
        expect(name, evidence_words(text) == want, evidence_words(text))
    entry = {"component": "entry", "heading": "Made of", "claim": "C &amp; c:", "items": ["one", "two"],
             "limitation": "L", "evidence": [{"text": "The data flow, by tier", "href": "a/#b"}, row["evidence"][1]]}
    same = page_findings(rows, {"body": [{"component": "label", "text": "x"}, entry]})
    expect("page/same", same == [], same)
    named = page_findings(rows, {"body": [{**entry, "rail": "Made of"}]})
    expect("page/side-list-name-same", named == [], named)
    owed = page_findings([{**rows[0], "pending": "P"}], {"body": [entry]})
    expect("page/pending-has-no-place", len(owed) == 1 and owed[0].startswith("the pending text of"), owed)
    for name, ours, theirs, want in (  # the site's own targets: two forms of one address, then another page or anchor
            ("page/own-target-with-both-slashes", "/a#b", "/a/#b", []),
            ("page/own-target-without-anchor", "/a", "a/", []),
            ("page/own-target-other-page", "/a#b", "c/#b", ["the evidence of"]),
            ("page/own-target-other-anchor", "/a#b", "a/#c", ["the evidence of"]),
            ("page/own-target-anchor-dropped", "/a#b", "a/", ["the evidence of"]),
            ("page/own-target-other-page-in-the-row", "/c#b", "a/#b", ["the evidence of"]),
            ("page/own-target-other-anchor-in-the-row", "/a#c", "a/#b", ["the evidence of"]),
            ("page/own-target-against-another-host", "/a#b", "//a#b", ["the evidence of"])):
        found = page_findings([{**rows[0], "evidence": [{"text": "D", "href": ours}]}],
                              {"body": [{**entry, "evidence": [{"text": "D", "href": theirs}]}]})
        expect(name, [line[:15] for line in found] == want, found)
    for name, change, want in (
            ("page/heading-differs", {"heading": "Other"}, "the entry headings"),
            ("page/side-list-name-differs", {"rail": "Made"}, "the side-list name of"),
            ("page/claim-differs", {"claim": "D"}, "the claim of"),
            ("page/items-differ", {"items": ["one"]}, "the items of"),
            ("page/limitation-differs", {"limitation": "M"}, "the limitation of"),
            ("page/evidence-text-differs", {"evidence": [{"text": "Data", "href": "a/#b"}, row["evidence"][1]]},
             "the evidence of"),
            ("page/evidence-target-differs", {"evidence": [entry["evidence"][0], {
                "text": "Where it stands", "href": "https://x.example/"}]}, "the evidence of")):
        found = page_findings(rows, {"body": [{**entry, **change}]})
        expect(name, len(found) == 1 and found[0].startswith(want), found)
    return failures


def _self_test():
    good = {
        "title": "T", "note": "N", "site_base": "https://aiqt.ai",
        "code": [{"prefix": "tools/", "label": "the tooling under tools/"},
                 {"prefix": "site/", "label": "the JavaScript under site/"}],
        "noncode": [{"prefix": "README.md"}],
        "row": [{"id": "what-it-is-made-of", "topic": "A", "claim": "C: " + MARKER + ".",
                 "limitation": "L",
                 "evidence": [{"text": "e", "href": "/evidence#release"}]}],
    }
    # (label, mutated data[, expected diagnostic substring]) for every guard class. Every marker
    # vector carries a marker-naming expected substring, so the docstring claim that each marker
    # refusal is asserted by a marker-naming diagnostic is pinned by the assertions themselves.
    bad = [
        ("unknown top key", {**good, "extra": 1}),
        ("unknown row key", {**good, "row": [{**good["row"][0], "limitations": "x"}]}),
        ("missing claim", {**good, "row": [{k: v for k, v in good["row"][0].items() if k != "claim"}]}),
        ("empty limitation", {**good, "row": [{**good["row"][0], "limitation": "   "}]}),
        ("missing evidence", {**good, "row": [{k: v for k, v in good["row"][0].items() if k != "evidence"}]}),
        ("empty evidence array", {**good, "row": [{**good["row"][0], "evidence": []}]}),
        ("evidence empty href", {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": ""}]}]}),
        ("bad href scheme", {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": "ftp://x"}]}]}),
        ("hostless https href", {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": "https://"}]}]}),
        ("scheme-relative href", {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": "//evil.example/x"}]}]}),
        ("scheme-relative host-only href", {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": "//cdn.example"}]}]}),
        ("backslash-redirect href", {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": "/\\evil.example"}]}]}),
        ("backslash-slash-redirect href", {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": "/\\/evil.example"}]}]}),
        ("control-char href", {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": "/ok\x01path"}]}]}),
        ("non-numeric port href", {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": "https://host:notaport/x"}]}]}),
        ("hostless relative href", {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": "evidence#x"}]}]}),
        ("bad id chars", {**good, "row": [{**good["row"][0], "id": "Bad Id"}]}),
        ("id with a trailing newline", {**good, "row": [good["row"][0], {**good["row"][0], "id": "extra\n"}]},
         "must match [a-z0-9-]+"),
        ("duplicate id", {**good, "row": [good["row"][0], good["row"][0]]}),
        ("en dash", {**good, "row": [{**good["row"][0], "claim": "a" + EN + "b"}]}),
        ("placeholder", {**good, "row": [{**good["row"][0], "topic": PLACEHOLDER + "-D7]]"}]}),
        ("empty pending", {**good, "row": [{**good["row"][0], "pending": ""}]}),
        ("empty row array", {**good, "row": []}),
        ("missing code declaration", {k: v for k, v in good.items() if k != "code"}),
        ("empty code declaration", {**good, "code": []}),
        ("non-table code row", {**good, "code": ["tools/"]}),
        ("code row unknown key", {**good, "code": [{**good["code"][0], "extra": 1}, good["code"][1]]}),
        ("code row empty prefix", {**good, "code": [{"prefix": "", "label": "x"}, good["code"][1]]}),
        ("code row whitespace prefix", {**good, "code": [{"prefix": "to ols/", "label": "x"}, good["code"][1]]}),
        ("code row missing label", {**good, "code": [{"prefix": "tools/"}, good["code"][1]]}),
        ("code row dashed label", {**good, "code": [{"prefix": "tools/", "label": "a" + EN + "b"}, good["code"][1]]}),
        ("marker inside a code label", {**good, "code": [{"prefix": "tools/", "label": "x " + MARKER}, good["code"][1]]},
         "label contains the " + MARKER + " marker"),
        ("duplicate prefix across arrays", {**good, "noncode": [{"prefix": "tools/"}]}),
        ("missing noncode declaration", {k: v for k, v in good.items() if k != "noncode"}),
        ("noncode row with a label", {**good, "noncode": [{"prefix": "README.md", "label": "x"}]}),
        ("made-of claim without the marker", {**good, "row": [{**good["row"][0], "claim": "C"}]},
         "a claim or detail carrying the " + MARKER + " marker is required"),
        ("marker in a topic", {**good, "row": [{**good["row"][0], "topic": "T " + MARKER}]},
         "the " + MARKER + " marker belongs only in a claim, limitation or detail"),
        ("marker in the note", {**good, "note": "N " + MARKER},
         "the " + MARKER + " marker belongs only in a row claim, limitation or detail"),
        ("marker in the title", {**good, "title": "T " + MARKER},
         "the " + MARKER + " marker belongs only in a row claim, limitation or detail"),
        ("marker in site_base", {**good, "site_base": "https://aiqt.ai/" + MARKER},
         "the " + MARKER + " marker belongs only in a row claim, limitation or detail"),
        ("marker in a pending", {**good, "row": [{**good["row"][0], "pending": "P " + MARKER}]},
         "the " + MARKER + " marker belongs only in a claim, limitation or detail"),
        ("marker in an evidence text", {**good, "row": [{**good["row"][0], "evidence": [
         {"text": "e " + MARKER, "href": "/evidence#release"}]}]},
         "the " + MARKER + " marker belongs only in a claim, limitation or detail"),
        ("marker in an evidence href", {**good, "row": [{**good["row"][0], "evidence": [
         {"text": "e", "href": "/evidence" + MARKER}]}]},
         "the " + MARKER + " marker belongs only in a claim, limitation or detail"),
        ("marker in a code prefix", {**good, "code": [{"prefix": "tools/" + MARKER, "label": "x"},
         good["code"][1]]},
         "the " + MARKER + " marker belongs only in a row claim, limitation or detail"),
        ("marker in a noncode prefix", {**good, "noncode": [{"prefix": "README.md" + MARKER}]},
         "the " + MARKER + " marker belongs only in a row claim, limitation or detail"),
    ]
    failures = _list_self_test()
    for entry in bad:
        label, data = entry[0], entry[1]
        expect = entry[2] if len(entry) > 2 else None
        try:
            validate(data)
            failures.append("MALFORMED INPUT ACCEPTED: {}".format(label))
        except ValueError as exc:
            if expect is not None and expect not in str(exc):
                failures.append("{}: refused with {!r}; expected the diagnostic to say {!r}".format(
                    label, str(exc), expect))
    # Positive cases: a good internal link and a good external https link must both validate.
    good_hrefs = [
        ("good internal link", "/evidence#release"),
        ("good external https link", "https://github.com/jposluns/guardrails/blob/main/CHANGELOG.md"),
    ]
    for label, href in good_hrefs:
        variant = {**good, "row": [{**good["row"][0], "evidence": [{"text": "e", "href": href}]}]}
        try:
            validate(variant)
        except ValueError as exc:
            failures.append("well-formed {} REFUSED: {}".format(label, exc))
    try:
        title, note, site_base, rows = validate(good)
        render_md(title, note, site_base, rows)
        want = "C: the tooling under tools/; and the JavaScript under site/."
        if rows[0]["claim"] != want or MARKER in rows[0]["claim"]:
            failures.append("marker substitution rendered {!r}, expected {!r}".format(
                rows[0]["claim"], want))
    except ValueError as exc:
        failures.append("well-formed fixture REFUSED: {}".format(exc))
    # The limitation substitution is behaviour of its own: a limitation carrying the marker must
    # render the same shipped-code list the claim does (deleting the limitation replace line is a
    # mutant this case turns red).
    try:
        lim_fixture = {**good, "row": [{**good["row"][0], "limitation": "L: " + MARKER + "."}]}
        _, _, _, lim_rows = validate(lim_fixture)
        want_lim = "L: the tooling under tools/; and the JavaScript under site/."
        if lim_rows[0]["limitation"] != want_lim or MARKER in lim_rows[0]["limitation"]:
            failures.append("limitation marker substitution rendered {!r}, expected {!r}".format(
                lim_rows[0]["limitation"], want_lim))
    except ValueError as exc:
        failures.append("a limitation carrying the marker REFUSED: {}".format(exc))
    # run() over a synthetic tree: a write run creates DISCLOSURE.md (exit 0), a --check run over it is clean
    # (exit 0), a hand-edited DISCLOSURE.md is --check drift (exit 1), and with DISCLOSURE.md in sync again a page
    # source that says something else is exit 1 and an absent one exit 2.
    import contextlib
    import io
    import shutil
    import tempfile
    try:
        tmp = tempfile.mkdtemp(prefix="aiqt-gen-disclosure-selftest-")
    except OSError as exc:
        print("SELF-TEST ERROR: no writable temporary directory: {}".format(exc), file=sys.stderr)
        return 2
    try:
        tree = Path(tmp)
        _write_tree(tree)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            got_write = run(tree, False)
            got_clean = run(tree, True)
            (tree / "DISCLOSURE.md").write_text("hand edit\n", encoding="utf-8")
            got_drift = run(tree, True)
            run(tree, False)
            (tree / PAGE_SOURCE).write_text(_TREE_PAGE.replace('"L"', '"M"'), encoding="utf-8")
            got_page = run(tree, True)
            (tree / PAGE_SOURCE).unlink()
            got_absent = run(tree, True)
        for label, got, want in (("write run", got_write, 0), ("clean --check", got_clean, 0),
                                 ("hand-edited DISCLOSURE.md --check", got_drift, 1),
                                 ("differing page source --check", got_page, 1),
                                 ("absent page source --check", got_absent, 2)):
            if got != want:
                failures.append("run() {}: expected exit {}, got {}".format(label, want, got))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if failures:
        print("FAIL: gen_disclosure self-test")
        for f in failures:
            print("  " + f)
        return 1
    print("PASS: gen_disclosure self-test ({} refusal classes, {} good hrefs, 2 happy paths, the list "
          "and page rows, and a write, a clean --check, a drifted --check, a differing page source and an absent "
          "one over a synthetic tree)".format(len(bad), len(good_hrefs)))
    return 0


def run(root, check):
    """Reconcile DISCLOSURE.md under root. Exit 0 in sync, 1 on drift (check mode) or, in both modes, on a
    page source that differs from the rows (page_findings), 2 on malformed input.
    Parameterized on root so a caller can drive it against a synthetic tree, never the real repo."""
    try:
        data = load_toml(root / "disclosure.toml")
    except (OSError, ValueError) as exc:
        print("error: cannot read disclosure.toml: {}".format(exc), file=sys.stderr)
        return 2
    try:
        title, note, site_base, rows = validate(data)
        md = render_md(title, note, site_base, rows)
    except ValueError as exc:
        print("error: disclosure.toml: {}".format(exc), file=sys.stderr)
        return 2
    try:
        differs = page_findings(rows, load_toml(root / PAGE_SOURCE))
    except (OSError, ValueError) as exc:
        print("error: cannot read {}: {}".format(PAGE_SOURCE, exc), file=sys.stderr)
        return 2
    for finding in differs:
        print("differs: {}: {}".format(PAGE_SOURCE, finding))
    drift = False
    if reconcile(root / "DISCLOSURE.md", md, check, root):
        print("drift: DISCLOSURE.md")
        drift = True
    if check and drift:
        print("run tools/gen_disclosure.py to regenerate")
        return 1
    return 1 if differs else 0


def main():
    args = sys.argv[1:]
    if unknown_args_refused(args, "gen_disclosure.py [--check | --self-test]"):
        return 2
    if "--self-test" in args:
        return _self_test()
    return run(repo_root(), "--check" in args)


if __name__ == "__main__":
    sys.exit(main())
