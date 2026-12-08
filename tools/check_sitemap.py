#!/usr/bin/env python3
"""Offline gate for the sitemap.xml and robots.txt Sitemap line of aiqt.ai.

  check_sitemap.py              exit 0 clean, 1 finding, 2 cannot evaluate
  check_sitemap.py --self-test  assert every refusal and a pass over tempdir fixtures
  check_sitemap.py [--self-test] --execution-report ABS_PATH
  any other argument list is refused with exit 2

For each site root (SITE_ROOTS: site/ for aiqt.ai) the indexable pages are every *.html
file under the root except a 404.html and anything under the root's draft/ or downloads/ directory;
a page maps to its served URL (index.html to the directory, x.html to /x). The root's sitemap.xml must
list each indexable page exactly once and nothing else, every <url> with a <loc> on the root's own
https origin and a <lastmod> that is a valid YYYY-MM-DD date, and no draft URL (the path /draft or a
path under /draft/; a path such as /drafty or /drafts/old is not a draft URL and is refused as having
no page). A page held for its Home link (HOME_LINK_PENDING) that the root's index.html does not link is
not indexable yet: listing it is a finding, and once Home links it, it must be listed (home_unlinked and
home_link_path say which links count; a Home that cannot be read, a dangling symlink included, is
cannot-evaluate). The root's robots.txt must carry `Sitemap: https://<host>/sitemap.xml` exactly once. A
missing sitemap or robots file, a sitemap or robots path that is not a regular file, and each of
those defects are findings (exit 1). An input that cannot be stat'ed or read, an unwalkable
directory, a root with no indexable page, an input over MAX_BYTES, a non-UTF-8 input (decoded
strictly), a DOCTYPE, XML that does not parse into a sitemap urlset, a urlset child other than <url>,
and a <url> without exactly one <loc>, exactly one <lastmod> and no other child are cannot-evaluate
(exit 2), never a pass. The gate reads only the repository; it fetches nothing.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_sitemap.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import datetime
import html.parser
import ipaddress
import os
import re
import stat
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 262144
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
SITE_ROOTS = (
    ("site", "aiqt.ai"),
)
# The self-test runs over two fixture roots, so the per-root loop, a wrong origin and an error on each root
# stay exercised; the live gate has one root.
FIXTURE_ROOTS = SITE_ROOTS + (("fixture/site", "fixture.example"),)
# Top-level directories of a site root whose pages are never indexed: the staged draft and the downloads.
UNINDEXED_DIRS = ("draft", "downloads")
# Pages built ahead of their Home link: the provisional About and Details pages (site/draft-src/about.toml
# and details.toml, "linked from no page yet"). The site plan adds their Home cards and their sitemap
# entries in the same step, so while the root's index.html carries no link to one of them the sitemap must
# not list it; once Home links it, it is an indexable page like any other and must be listed.
HOME_LINK_PENDING = ("/about/", "/details/")
# The elements whose href attribute is a followable link (HTML hyperlinks: <a> and <area>).
LINK_TAGS = ("a", "area")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class CannotEvaluate(Exception):
    """An input that cannot be judged: unreadable, oversized, not UTF-8, or not a sitemap urlset."""


def _read_bytes(path):
    """The file's bytes, at most MAX_BYTES + 1 of them (so an oversized file is seen, never read whole)."""
    with open(path, "rb") as handle:
        return handle.read(MAX_BYTES + 1)


def _walk_error(exc):
    raise exc


def page_url_path(rel):
    """The served URL path of a page at rel (a POSIX path relative to its site root)."""
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[:-len("index.html")]
    return "/" + rel[:-len(".html")]


def indexable_pages(site_dir):
    """The sorted URL paths of every indexable page under site_dir; OSError on an unwalkable tree."""
    paths = []
    for current, dirs, files in os.walk(site_dir, onerror=_walk_error):
        rel_dir = os.path.relpath(current, site_dir)
        if rel_dir == ".":
            dirs[:] = [d for d in dirs if d not in UNINDEXED_DIRS]
        dirs.sort()
        for name in sorted(files):
            if not name.endswith(".html") or name == "404.html":
                continue
            rel = name if rel_dir == "." else "{}/{}".format(rel_dir.replace(os.sep, "/"), name)
            paths.append(page_url_path(rel))
    return sorted(paths)


# HTML elements with no content (no end tag follows them).
_VOID_TAGS = frozenset("area base br col embed hr img input link meta source track wbr".split())
# The bounded markup the Home-link reader models (_HomeLinks): the constructs the live Home (site/index.html)
# and the generator's page template (tools/gen_draft_site.py) use, plus a few inline and sectioning elements a
# plausible Home edit adds. Any element outside these sets is cannot-evaluate.
_HOME_HEAD_TAGS = frozenset("meta link title script style".split())
_HOME_BODY_TAGS = frozenset(
    "a article aside b br button code div em figcaption figure footer h1 h2 h3 h4 h5 h6 header i img li main "
    "nav ol p section small span strong ul meta link script".split())
# SVG icon markup: shapes and sprite symbols, none of which is a link or an HTML integration point.
_HOME_SVG_TAGS = frozenset("svg g path circle ellipse line polyline polygon rect defs symbol use".split())
# Start tags (of the modelled ones) whose arrival the HTML parser lets close an open <p> implicitly.
_P_CLOSERS = frozenset(
    "article aside div figcaption figure footer h1 h2 h3 h4 h5 h6 header li main nav ol p section ul".split())
_HEADINGS = frozenset("h1 h2 h3 h4 h5 h6".split())
# Attributes that leave an element's content unrendered until something opens or shows it.
_UNRENDERED_ATTRS = frozenset(("hidden", "popover", "style"))
# A start tag in the plain form html.parser and the HTML tokenizer read alike: a name, then attributes with a
# quoted, unquoted or no value, then > or />.
_PLAIN_STARTTAG_RE = re.compile(
    r"<[A-Za-z][A-Za-z0-9]*(?:\s+[^\s\"'>/=]+(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s\"'=<>`]+))?)*\s*/?>")


class _HomeLinks(html.parser.HTMLParser):
    """The href values of the <a> start tags in a Home page, read by a bounded fail-closed allowlist.

    The reader keeps its own stack of open elements and accepts only markup whose tree it can place exactly as a
    browser does. It reads these constructs, and nothing else:
      - a doctype; an <html> as the first element holding <head> and then <body>, or no such wrappers (the
        parser implies them); <head> content of <meta>, <link>, <title>, <script> and <style>;
      - body content of <a>, <article>, <aside>, <b>, <br>, <button>, <code>, <div>, <em>, <figcaption>,
        <figure>, <footer>, <h1> to <h6>, <header>, <i>, <img>, <li> (as a child of <ol> or <ul> only), <main>,
        <nav>, <ol>, <p>, <section>, <small>, <span>, <strong>, <ul>, and <meta>, <link> and <script>;
      - <svg> icon markup holding only <g>, <path>, <circle>, <ellipse>, <line>, <polyline>, <polygon>, <rect>,
        <defs>, <symbol> and <use> (a self-closing slash honoured there);
      - comments, and text (script text with no <!--; <title>, <script> and <style> content is text);
      - an element carrying hidden, popover or style, whose content is taken as unrendered, provided no <a>
        sits inside it (the live Home's hidden scheme <button> holds two SVG icons and no link).
    Each non-void element must be closed by its own end tag while it is the current element. A link is the
    first href of an <a> outside unrendered content.
    Everything else is cannot-evaluate (unresolved), so no form the reader does not model can pass: any other
    element (<template>, <noscript>, <dialog>, <details>, <table> and its parts, <map>/<area>, <base>, <math>,
    <iframe>, <object>, forms and the rest), any other SVG element (an SVG <a>, <foreignObject>, <desc>,
    <title> or an HTML breakout tag inside SVG), an <a> inside unrendered content, an inert attribute, an end tag
    that does not close the current element, an element still open at the end, a start tag the HTML parser
    would let close an open element implicitly (a <p> closer while a <p> is open, a heading inside a heading, an
    <a> inside an <a>, a <button> inside a <button>, an <li> whose parent is not <ol> or <ul>), text directly in
    <html> or <head>, markup after </body> or </html>, a start tag not in the plain form, a processing
    instruction, and script text holding <!--. (home_unlinked refuses <![ sections and the comment forms the
    two parsers may end apart before this reader runs.) Markup a browser hides only through a stylesheet rule
    (a class) is outside what the reader can see."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hrefs = []
        self.unresolved = []
        # The open elements: (tag, "html") or (tag, "svg").
        self._stack = []
        # The stack depth at which the open unrendered element sits, or None.
        self._region = None
        self._seen = set()
        self._ended = False

    def _refuse(self, reason):
        if reason not in self.unresolved:
            self.unresolved.append(reason)

    def _outside(self, tag, where):
        self._refuse("<{}> {} is outside the markup this reader models".format(tag, where))

    def handle_starttag(self, tag, attrs, slash=False):
        if _PLAIN_STARTTAG_RE.fullmatch(self.get_starttag_text() or "") is None:
            self._refuse("a start tag <{}> not in the plain form".format(tag))
        names = {name for name, _ in attrs}
        current = self._stack[-1] if self._stack else None
        if self._ended:
            self._refuse("<{}> after </body> or </html>".format(tag))
        if "inert" in names:
            self._refuse("an inert attribute, whose inert subtree is not modelled")
        if current is not None and current[1] == "svg":
            if tag not in _HOME_SVG_TAGS:
                self._outside(tag, "in SVG content")
                return
            if not slash:
                self._stack.append((tag, "svg"))
            return
        parent = current[0] if current is not None else None
        if tag == "html":
            if self._seen:
                self._outside(tag, "after other markup")
        elif tag in ("head", "body"):
            if parent != "html" or tag in self._seen or "body" in self._seen:
                self._outside(tag, "outside its place in <html>")
        elif parent == "html":
            self._outside(tag, "directly in <html>")
        elif parent == "head":
            if tag not in _HOME_HEAD_TAGS:
                self._outside(tag, "in <head>")
        elif tag in ("title", "style"):
            if parent is not None:
                self._outside(tag, "in body content")
        elif tag != "svg" and tag not in _HOME_BODY_TAGS:
            self._outside(tag, "in body content")
        else:
            open_tags = {name for name, _ in self._stack}
            if tag in _P_CLOSERS and "p" in open_tags:
                self._refuse("<{}> would close an open <p> implicitly".format(tag))
            if tag in _HEADINGS and open_tags & _HEADINGS:
                self._refuse("<{}> inside a heading would close it implicitly".format(tag))
            if tag in ("a", "button") and tag in open_tags:
                self._refuse("<{0}> inside an open <{0}> would close it implicitly".format(tag))
            if tag == "li" and parent not in ("ol", "ul"):
                self._refuse("<li> outside an <ol> or <ul> parent, whose end may be implied")
        self._seen.add(tag)
        unrendered = self._region is not None or bool(names & _UNRENDERED_ATTRS)
        if tag == "a":
            if unrendered:
                self._refuse("an <a> inside unrendered content (hidden, popover or style)")
            else:
                hrefs = [value for name, value in attrs if name == "href"]
                if hrefs and hrefs[0] is not None:
                    self.hrefs.append(hrefs[0])
        if tag == "svg":
            if not slash:
                if self._region is None and names & _UNRENDERED_ATTRS:
                    self._region = len(self._stack)
                self._stack.append((tag, "svg"))
            return
        if tag in _VOID_TAGS:
            return
        if self._region is None and names & _UNRENDERED_ATTRS:
            self._region = len(self._stack)
        self._stack.append((tag, "html"))

    def handle_startendtag(self, tag, attrs):
        # The HTML parser ignores a self-closing slash on an HTML element and honours it on an SVG one.
        self.handle_starttag(tag, attrs, slash=True)

    def handle_endtag(self, tag):
        if not self._stack or self._stack[-1][0] != tag:
            self._refuse("an end tag </{}> that does not close the current element <{}>".format(
                tag, self._stack[-1][0] if self._stack else ""))
            return
        self._stack.pop()
        if self._region is not None and len(self._stack) <= self._region:
            self._region = None
        if tag in ("body", "html"):
            self._ended = True

    def handle_data(self, data):
        parent = self._stack[-1][0] if self._stack else None
        if data.strip() and (parent in ("html", "head") or self._ended):
            self._refuse("text where the HTML parser would move it (in <html>, <head> or after </body>)")
        if parent == "script" and "<!--" in data:
            self._refuse("script text holding <!--, whose end the HTML parser may move")

    def handle_pi(self, data):
        self._refuse("a processing instruction")

    def close(self):
        super().close()
        if self._stack:
            self._refuse("<{}> still open at the end".format(self._stack[-1][0]))


# WHATWG URL parsing pieces for a reference resolved against https://<host>/: a scheme, the ASCII tab and
# newline the parser removes anywhere, the C0 controls and space it strips at both ends, and the dot segments.
_SCHEME_RE = re.compile(r"([A-Za-z][A-Za-z0-9+.\-]*):")
_TAB_NEWLINE_RE = re.compile(r"[\t\n\r]")
_C0_SPACE = "".join(chr(code) for code in range(0x21))
_PLAIN_HOST_RE = re.compile(r"[a-z0-9.\-]+")
_BRACKET_HOST_RE = re.compile(r"[0-9A-Fa-f:.]+")
_PORT_RE = re.compile(r"(:[0-9]*)?")


def _is_ipv6(text):
    """Whether text (the inside of a bracketed host) is an IPv6 address; a zone or any other form is not."""
    if _BRACKET_HOST_RE.fullmatch(text) is None:
        return False
    try:
        ipaddress.IPv6Address(text)
    except ValueError:
        return False
    return True


def _is_dot(segment, count):
    """Whether a path segment is a single (count 1) or double (count 2) dot segment, %2e forms included."""
    return segment.lower().replace("%2e", ".") == "." * count


def home_link_path(href, host):
    """The URL path an href on the root's Home page (https://<host>/) links on the root's own origin, or None
    for a link elsewhere or an href a browser fails to parse; CannotEvaluate for a form resolved here without
    confidence. The href is resolved as the WHATWG URL standard does for the https scheme (not as RFC 3986):
    C0 controls and spaces are stripped at both ends and every ASCII tab and newline is removed; a backslash
    counts as a slash; an href starting with two slashes or backslashes, or https: followed by them, has an
    authority after every further leading slash and backslash (so ///about/ is the host "about"); https:
    followed by anything else is relative; another scheme is elsewhere; a path-relative href (about/,
    ./about/, ../about/), a root-relative one (/about/), and a query-only or fragment-only one resolve
    against Home's path /. Dot segments (., .., %2e forms) are removed from every path, those of a reference
    with a host included. The origin matches when the host is <host> in any letter case, the port is absent,
    empty or 443 (its digits compared as text with leading zeros stripped, so 0443 is 443 and a port of any
    length is judged without raising), and there is no user information. The ?query and #fragment are
    dropped, and a trailing index.html names its directory. Handled as elsewhere: another scheme, another plain
    ASCII host, a bracketed IPv6 address followed by nothing or a numeric port, a port other than 443, user
    information, and a non-numeric port or an empty host (both parse failures). Residual, cannot-evaluate: a
    host carrying anything but ASCII letters, digits, dots and hyphens (percent-encoding, non-ASCII or IDNA
    forms, which a browser maps), a malformed bracketed host (no closing bracket, an inside that is not an IPv6
    address, or anything but a numeric port after the bracket), and a path holding a percent sign (a server
    may decode it to a pending path)."""
    ref = _TAB_NEWLINE_RE.sub("", href.strip(_C0_SPACE))
    scheme = _SCHEME_RE.match(ref)
    if scheme is not None:
        if scheme.group(1).lower() != "https":
            return None
        ref = ref[scheme.end():]
    rest = ref.replace("\\", "/")
    if rest.startswith("//"):
        rest = rest.lstrip("/")
        end = min([index for index in (rest.find(mark) for mark in "/?#") if index != -1] + [len(rest)])
        authority, rest = rest[:end], rest[end:]
        if "@" in authority:
            return None
        if authority.startswith("["):
            close = authority.find("]")
            if close == -1 or not _is_ipv6(authority[1:close]) \
                    or _PORT_RE.fullmatch(authority[close + 1:]) is None:
                raise CannotEvaluate("Home link {!r}: malformed bracketed host".format(href))
            return None
        name, _, port = authority.partition(":")
        if not name or re.fullmatch(r"[0-9]*", port) is None:
            return None
        # The port's digits are compared as text, leading zeros stripped (0443 is 443), so a port of any
        # length is judged without an integer conversion.
        if port and port.lstrip("0") != "443":
            return None
        if _PLAIN_HOST_RE.fullmatch(name.lower()) is None:
            raise CannotEvaluate("Home link {!r}: host {!r} needs mapping".format(href, name))
        if name.lower() != host.lower():
            return None
        path = rest
    elif rest.startswith("/"):
        path = rest
    else:
        path = "/" + rest
    for mark in "?#":
        path = path.split(mark, 1)[0]
    path = path or "/"
    segments = []
    pieces = path.split("/")[1:]
    for position, segment in enumerate(pieces):
        last = position == len(pieces) - 1
        if _is_dot(segment, 2):
            if segments:
                segments.pop()
            if last:
                segments.append("")
        elif _is_dot(segment, 1):
            if last:
                segments.append("")
        else:
            segments.append(segment)
    path = "/" + "/".join(segments)
    if "%" in path:
        raise CannotEvaluate("Home link {!r}: percent-encoded path {!r}".format(href, path))
    if path.endswith("/index.html"):
        path = path[:-len("index.html")]
    return path


def home_unlinked(site_dir, host, pending, where="index.html"):
    """The paths in pending that the root's index.html does not link: an <a> href that _HomeLinks reads as a
    rendered link, normalized by home_link_path, links a pending /x/ when its path is /x/ or /x (the same
    directory without its trailing slash). Every pending path when index.html does not exist.
    CannotEvaluate on an index.html that cannot be read (a dangling symlink included), is larger than
    MAX_BYTES, is not UTF-8, carries a <![ marked section (such as <![CDATA[), an abrupt comment (<!--> or
    <!--->), --!> or a comment left open to the end, holds markup outside the bounded allowlist _HomeLinks
    reads (each such construct is recorded as unresolved; a <base> and an inert attribute among them), or holds
    an href that home_link_path cannot resolve with confidence."""
    if not pending:
        return []
    home = Path(site_dir) / "index.html"
    try:
        data = _read_bytes(home)
    except FileNotFoundError:
        # open() reports a dangling symlink as missing; only a path with no directory entry is absent.
        try:
            os.lstat(home)
        except FileNotFoundError:
            return list(pending)
        except OSError as exc:
            raise CannotEvaluate("{}: cannot stat ({})".format(where, exc)) from None
        raise CannotEvaluate("{}: unreadable (a symlink to nothing)".format(where))
    except OSError as exc:
        raise CannotEvaluate("{}: unreadable ({})".format(where, exc)) from None
    if len(data) > MAX_BYTES:
        raise CannotEvaluate("{}: larger than {} bytes".format(where, MAX_BYTES))
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CannotEvaluate("{}: not UTF-8 ({})".format(where, exc)) from None
    if "<![" in text:
        # html.parser reads <![CDATA[ to the first ]]>, while a browser ends it in HTML content at the first >.
        raise CannotEvaluate("{}: carries a <![ marked section, which html.parser and a browser end apart".format(
            where))
    if re.search(r"<!---?>|--!>", text) or text.rfind("<!--") > text.rfind("-->"):
        # The abrupt comment forms, --!> and a comment left open to the end, where html.parser and a browser
        # may end a comment apart.
        raise CannotEvaluate("{}: carries a comment form html.parser and a browser may end apart".format(where))
    parser = _HomeLinks()
    parser.feed(text)
    parser.close()
    if parser.unresolved:
        raise CannotEvaluate("{}: {}".format(where, "; ".join(parser.unresolved)))
    linked = set()
    for href in parser.hrefs:
        try:
            path = home_link_path(href, host)
        except CannotEvaluate as exc:
            raise CannotEvaluate("{}: {}".format(where, exc)) from None
        if path is not None:
            linked.update((path, path if path.endswith("/") else path + "/"))
    return [path for path in pending if path not in linked]


def _read_input(path, where, findings):
    """The decoded text of a present regular file, None (with a finding) when absent or non-regular."""
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        findings.append("{}: missing".format(where))
        return None
    except OSError as exc:
        raise CannotEvaluate("{}: cannot stat ({})".format(where, exc)) from None
    if not stat.S_ISREG(mode):
        findings.append("{}: not a regular file".format(where))
        return None
    try:
        data = _read_bytes(path)
    except OSError as exc:
        raise CannotEvaluate("{}: unreadable ({})".format(where, exc)) from None
    if len(data) > MAX_BYTES:
        raise CannotEvaluate("{}: larger than {} bytes".format(where, MAX_BYTES))
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CannotEvaluate("{}: not UTF-8 ({})".format(where, exc)) from None


def parse_sitemap(text, where):
    """The (loc, lastmod) pairs of a sitemap urlset, in file order; CannotEvaluate when it is not one."""
    if "<!DOCTYPE" in text.upper():
        raise CannotEvaluate("{}: carries a DOCTYPE".format(where))
    try:
        top = ET.fromstring(text)
    except ET.ParseError as exc:
        raise CannotEvaluate("{}: not well-formed XML ({})".format(where, exc)) from None
    if top.tag != NS + "urlset":
        raise CannotEvaluate("{}: root element is {!r}, not a sitemap urlset".format(where, top.tag))
    pairs = []
    for child in top:
        if child.tag != NS + "url":
            raise CannotEvaluate("{}: unexpected element {!r} in the urlset".format(where, child.tag))
        locs, mods = child.findall(NS + "loc"), child.findall(NS + "lastmod")
        if len(locs) != 1 or len(mods) != 1 or len(child) != 2:
            raise CannotEvaluate("{}: a <url> needs exactly one <loc> and one <lastmod>".format(where))
        pairs.append(((locs[0].text or "").strip(), (mods[0].text or "").strip()))
    return pairs


def valid_date(value):
    if DATE_RE.fullmatch(value) is None:
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def judge_sitemap(pairs, pages, host, where, held=()):
    """Findings for the sitemap's pairs against the indexable pages; a page in held (built, but not yet
    linked from Home) must not be listed, and is not required."""
    findings = []
    pages = [path for path in pages if path not in held]
    origin = "https://{}".format(host)
    listed = []
    for loc, lastmod in pairs:
        if not loc.startswith(origin + "/"):
            findings.append("{}: {} is not on {}".format(where, loc, origin))
            continue
        path = loc[len(origin):]
        # Only /draft itself and paths under /draft/ are draft URLs; /drafty or /drafts/old is an
        # ordinary URL and still needs a page.
        is_draft = path == "/draft" or path.startswith("/draft/")
        if is_draft:
            findings.append("{}: lists a draft URL {}".format(where, loc))
        if path in listed:
            findings.append("{}: lists {} more than once".format(where, loc))
        listed.append(path)
        if path in held:
            findings.append("{}: lists {}, which Home does not link yet".format(where, loc))
        elif path not in pages and not is_draft:
            findings.append("{}: {} has no page".format(where, loc))
        if not valid_date(lastmod):
            findings.append("{}: lastmod {!r} of {} is not a valid date".format(where, lastmod, loc))
    for path in pages:
        if path not in listed:
            findings.append("{}: indexable page {}{} is missing".format(where, origin, path))
    return findings


def judge_robots(text, host, where):
    line = "Sitemap: https://{}/sitemap.xml".format(host)
    count = text.split("\n").count(line)
    if count == 1:
        return []
    if count == 0:
        return ["{}: lacks the line {!r}".format(where, line)]
    return ["{}: carries {!r} {} times".format(where, line, count)]


def scan(root):
    """(findings, errors) over every site root under root; errors make the run cannot-evaluate."""
    findings, errors = [], []
    for site, host in SITE_ROOTS:
        site_dir = Path(root) / site
        try:
            pages = indexable_pages(site_dir)
        except OSError as exc:
            errors.append("{}: cannot walk ({})".format(site, exc))
            continue
        if not pages:
            errors.append("{}: no indexable page found".format(site))
            continue
        try:
            text = _read_input(site_dir / "sitemap.xml", site + "/sitemap.xml", findings)
            if text is not None:
                pairs = parse_sitemap(text, site + "/sitemap.xml")
                held = [path for path in home_unlinked(site_dir, host, HOME_LINK_PENDING, site + "/index.html")
                        if path in pages]
                findings.extend(judge_sitemap(pairs, pages, host, site + "/sitemap.xml", held))
        except CannotEvaluate as exc:
            errors.append(str(exc))
        try:
            text = _read_input(site_dir / "robots.txt", site + "/robots.txt", findings)
            if text is not None:
                findings.extend(judge_robots(text, host, site + "/robots.txt"))
        except CannotEvaluate as exc:
            errors.append(str(exc))
    return findings, errors


def run_gate(root):
    findings, errors = scan(root)
    for line in errors:
        print("CANNOT EVALUATE: " + line, file=sys.stderr)
    for line in findings:
        print("FAIL: " + line)
    if errors:
        return 2
    if findings:
        return 1
    print("PASS: sitemap.xml and the robots.txt Sitemap line match the indexable pages on {} site roots".format(
        len(SITE_ROOTS)))
    return 0


# The registered execution-suite identity (tools/selftest_checks.toml) and the executed-check-id record
# the instrumented check() helper appends to; the execution gate reconciles the report against the
# registry.
SUITE_ID = "sitemap-selftest"
EXECUTED = []
FAILURES = []


def check(name, ok, detail=""):
    if name in EXECUTED:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name), file=sys.stderr)
        sys.exit(2)
    EXECUTED.append(name)
    if not ok:
        FAILURES.append("{}: {!r}".format(name, detail))


def _sitemap(host, entries):
    rows = "".join("  <url>\n    <loc>https://{}{}</loc>\n    <lastmod>{}</lastmod>\n  </url>\n".format(
        host, path, lastmod) for path, lastmod in entries)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + rows + "</urlset>\n")


def _robots(host):
    return "User-agent: *\nDisallow:\nSitemap: https://{}/sitemap.xml\n".format(host)


# Fixture pages per root: the indexable ones, plus a 404 page, a draft page and a download page.
_PAGES = ("index.html", "about.html", "guide/index.html", "404.html", "draft/index.html",
          "downloads/note.html")
_ENTRIES = (("/", "2026-11-02"), ("/about", "2026-10-01"), ("/guide/", "2026-02-28"))


def _fixture(tmp, overrides=None):
    """A fixture tree under tmp; overrides maps a relative path to a body (str or bytes) or None (absent)."""
    files = {}
    for site, host in SITE_ROOTS:
        for page in _PAGES:
            files["{}/{}".format(site, page)] = "<!doctype html><title>x</title>\n"
        files[site + "/sitemap.xml"] = _sitemap(host, _ENTRIES)
        files[site + "/robots.txt"] = _robots(host)
    files.update(overrides or {})
    for rel, body in files.items():
        if body is None:
            continue
        path = Path(tmp) / rel
        os.makedirs(path.parent, exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(body.encode("utf-8") if isinstance(body, str) else body)
    return tmp


def _scan_case(overrides=None):
    with tempfile.TemporaryDirectory(prefix="sitemap-selftest-") as tmp:
        return scan(_fixture(tmp, overrides))


def _one_finding(result, needle):
    findings, errors = result
    return errors == [] and len(findings) == 1 and needle in findings[0]


def _fixture_cases():
    """The self-test's cases on the fixture roots; _self_test sets SITE_ROOTS to FIXTURE_ROOTS around them."""
    result = _scan_case()
    check("pass/both-roots-exact", result == ([], []), result)

    check("pages/url-path-mapping", page_url_path("guide/index.html") == "/guide/"
          and page_url_path("about.html") == "/about" and page_url_path("index.html") == "/", None)

    # The fixture root also holds a 404.html, a draft/ page and a downloads/ page; none is indexable.
    with tempfile.TemporaryDirectory(prefix="sitemap-selftest-") as tmp:
        got = indexable_pages(Path(_fixture(tmp)) / "site")
    check("pages/excludes-404-draft-downloads", got == ["/", "/about", "/guide/"], got)

    with tempfile.TemporaryDirectory(prefix="sitemap-selftest-") as tmp:
        _fixture(tmp, {"site/sitemap.xml": None})
        os.makedirs(Path(tmp) / "site" / "sitemap.xml")
        result = scan(tmp)
    check("refuse/sitemap-not-regular-file", _one_finding(result, "site/sitemap.xml: not a regular file"),
          result)

    real_lstat = os.lstat

    def _lstat_denied(path, *args, **kwargs):
        if Path(path).name == "sitemap.xml":
            raise PermissionError(13, "stat refused by the self-test", str(path))
        return real_lstat(path, *args, **kwargs)

    with tempfile.TemporaryDirectory(prefix="sitemap-selftest-") as tmp:
        _fixture(tmp)
        os.lstat = _lstat_denied
        try:
            findings, errors = scan(tmp)
        finally:
            os.lstat = real_lstat
    check("refuse/cannot-stat", findings == [] and len(errors) == 2
          and all("cannot stat" in line for line in errors), (findings, errors))

    # os.walk lists each directory through os.scandir; a refused listing of guide/ must stop the scan.
    real_scandir = os.scandir

    def _scandir_denied(path=".", *args, **kwargs):
        if os.path.basename(os.fspath(path)) == "guide":
            raise PermissionError(13, "listing refused by the self-test", os.fspath(path))
        return real_scandir(path, *args, **kwargs)

    with tempfile.TemporaryDirectory(prefix="sitemap-selftest-") as tmp:
        _fixture(tmp)
        os.scandir = _scandir_denied
        try:
            findings, errors = scan(tmp)
        finally:
            os.scandir = real_scandir
    check("refuse/unwalkable-directory", findings == [] and len(errors) == 2
          and all("cannot walk" in line for line in errors), (findings, errors))

    result = _scan_case({"site/index.html": None, "site/about.html": None, "site/guide/index.html": None})
    check("refuse/no-indexable-page", result == ([], ["site: no indexable page found"]), result)

    result = _scan_case({"site/sitemap.xml": _sitemap("aiqt.ai", _ENTRIES[:2])})
    check("refuse/page-missing-from-sitemap", _one_finding(result, "indexable page https://aiqt.ai/guide/"),
          result)

    for name, path in (("refuse/url-without-page", "/gone"), ("refuse/drafty-without-page", "/drafty"),
                       ("refuse/drafts-old-without-page", "/drafts/old")):
        result = _scan_case({"site/sitemap.xml": _sitemap("aiqt.ai", _ENTRIES + ((path, "2026-01-01"),))})
        check(name, _one_finding(result, "https://aiqt.ai{} has no page".format(path)), result)

    result = _scan_case({"site/sitemap.xml": _sitemap("aiqt.ai", _ENTRIES + (("/about", "2026-01-01"),))})
    check("refuse/duplicate-url", _one_finding(result, "more than once"), result)

    result = _scan_case({"fixture/site/sitemap.xml": _sitemap("aiqt.ai", _ENTRIES)})
    check("refuse/wrong-origin", result[1] == [] and len(result[0]) == 6
          and all("not on https://fixture.example" in line or "is missing" in line for line in result[0]), result)

    # The date check at its ends: the last day of February 2026 passes; the next two do not exist.
    for name, value, ok in (("lastmod/2026-02-28", "2026-02-28", True),
                            ("lastmod/2026-02-29", "2026-02-29", False),
                            ("lastmod/2026-02-30", "2026-02-30", False),
                            ("lastmod/unpadded", "2026-2-28", False),
                            ("lastmod/timestamp", "2026-02-28T00:00:00Z", False),
                            ("lastmod/empty", "", False)):
        entries = _ENTRIES[:2] + (("/guide/", value),)
        result = _scan_case({"site/sitemap.xml": _sitemap("aiqt.ai", entries)})
        got = result == ([], []) if ok else _one_finding(result, "is not a valid date")
        check(name, got, result)

    for name, path in (("refuse/draft-bare", "/draft"), ("refuse/draft-root", "/draft/"),
                       ("refuse/draft-page", "/draft/index.html")):
        result = _scan_case({"site/sitemap.xml": _sitemap("aiqt.ai", _ENTRIES + ((path, "2026-01-01"),))})
        check(name, _one_finding(result, "lists a draft URL"), result)

    result = _scan_case({"site/robots.txt": "User-agent: *\nDisallow:\n"})
    check("refuse/robots-lacks-sitemap", _one_finding(result, "site/robots.txt: lacks the line"), result)

    result = _scan_case({"fixture/site/robots.txt": _robots("aiqt.ai")})
    check("refuse/robots-wrong-host", _one_finding(result, "fixture/site/robots.txt: lacks the line"), result)

    result = _scan_case({"site/robots.txt": _robots("aiqt.ai") + "Sitemap: https://aiqt.ai/sitemap.xml\n"})
    check("refuse/robots-duplicate-sitemap", _one_finding(result, "2 times"), result)

    result = _scan_case({"site/sitemap.xml": None})
    check("refuse/sitemap-missing", _one_finding(result, "site/sitemap.xml: missing"), result)

    result = _scan_case({"fixture/site/robots.txt": None})
    check("refuse/robots-missing", _one_finding(result, "fixture/site/robots.txt: missing"), result)

    original = _read_bytes

    def _deny(path):
        raise PermissionError(13, "read refused by the self-test", str(path))

    globals()["_read_bytes"] = _deny
    try:
        findings, errors = _scan_case()
    finally:
        globals()["_read_bytes"] = original
    check("refuse/unreadable-cannot-evaluate", findings == [] and len(errors) == 4
          and all("unreadable" in line for line in errors), (findings, errors))

    for name, body in (("refuse/malformed-not-xml", "<urlset"),
                       ("refuse/malformed-not-urlset", "<foo/>\n"),
                       ("refuse/malformed-doctype",
                        '<!DOCTYPE urlset [<!ENTITY a "b">]>\n' + _sitemap("aiqt.ai", _ENTRIES)),
                       ("refuse/malformed-not-utf8", b"\xff\xfe<urlset/>")):
        findings, errors = _scan_case({"site/sitemap.xml": body})
        check(name, findings == [] and len(errors) == 1, (findings, errors))

    # Each body below is otherwise a valid sitemap (or one a looser parse would accept), so it is refused
    # only by the check its needle names.
    def guide_row(row):
        return _sitemap("aiqt.ai", _ENTRIES[:2])[:-len("</urlset>\n")] + row + "</urlset>\n"

    loc, lastmod = "<loc>https://aiqt.ai/guide/</loc>", "<lastmod>2026-02-28</lastmod>"
    good = _sitemap("aiqt.ai", _ENTRIES)
    for name, body, needle in (
            ("refuse/doctype-after-declaration", good.replace("?>\n", "?>\n<!DOCTYPE urlset>\n", 1),
             "carries a DOCTYPE"),
            ("refuse/not-utf8-strict", good.encode("utf-8").replace(b"<urlset", b"<!-- \xff -->\n<urlset", 1),
             "not UTF-8"),
            ("refuse/unexpected-element", guide_row("  <link>" + loc + lastmod + "</link>\n"),
             "unexpected element"),
            ("refuse/url-extra-child",
             guide_row("  <url>" + loc + lastmod + "<changefreq>daily</changefreq></url>\n"),
             "exactly one <loc> and one <lastmod>"),
            ("refuse/url-two-locs", guide_row("  <url>" + loc + loc + lastmod + "</url>\n"),
             "exactly one <loc> and one <lastmod>"),
            ("refuse/url-no-lastmod", guide_row("  <url>" + loc + "</url>\n"),
             "exactly one <loc> and one <lastmod>")):
        findings, errors = _scan_case({"site/sitemap.xml": body})
        check(name, findings == [] and len(errors) == 1 and needle in errors[0], (findings, errors))

    # The size bound at its ends: one byte under, exactly at, and one byte over MAX_BYTES.
    base = _sitemap("aiqt.ai", _ENTRIES)
    pad = MAX_BYTES - len(base.encode("utf-8"))
    for name, extra, refused in (("bound/size-under", pad - 1, False), ("bound/size-at", pad, False),
                                 ("bound/size-over", pad + 1, True)):
        findings, errors = _scan_case({"site/sitemap.xml": base + " " * extra})
        got = (len(errors) == 1 and "larger than" in errors[0]) if refused else (findings, errors) == ([], [])
        check(name, got, (findings, errors))

    # A page held for its Home link (HOME_LINK_PENDING, /held/ on the fixture roots) is kept out of the
    # sitemap while Home does not link it, and must be listed once Home does (a root-relative link, or one on
    # the root's own origin with a fragment).
    held_page = {"site/held/index.html": "<!doctype html><title>x</title>\n"}
    held_entries = _ENTRIES + (("/held/", "2026-01-01"),)
    linking_home = {"site/index.html": '<!doctype html><title>x</title><a href="/held/">Held</a>\n'}
    result = _scan_case(held_page)
    check("held/unlinked-unlisted-passes", result == ([], []), result)
    result = _scan_case(dict(held_page, **{"site/sitemap.xml": _sitemap("aiqt.ai", held_entries)}))
    check("held/unlinked-listed-refused", _one_finding(result, "/held/, which Home does not link yet"), result)
    result = _scan_case(dict(held_page, **linking_home))
    check("held/linked-unlisted-refused", _one_finding(result, "indexable page https://aiqt.ai/held/ is missing"),
          result)
    result = _scan_case(dict(held_page, **{
        "site/index.html": '<a class="card" href="https://aiqt.ai/held/#top">Held</a>\n',
        "site/sitemap.xml": _sitemap("aiqt.ai", held_entries)}))
    check("held/linked-listed-passes", result == ([], []), result)
    result = _scan_case(dict(held_page, **{
        "site/index.html": '<a href="https://other.example/held/">Held</a>\n',
        "site/sitemap.xml": _sitemap("aiqt.ai", held_entries)}))
    check("held/foreign-link-not-home-link", _one_finding(result, "which Home does not link yet"), result)
    # A malformed bracketed host reaches the gate's cannot-evaluate (exit 2), never a traceback.
    try:
        result = _scan_case(dict(held_page, **{"site/index.html": '<a href="https://[x/">H</a>\n'}))
    except Exception as exc:
        result = "raised: {!r}".format(exc)
    check("held/malformed-href-cannot-evaluate", isinstance(result, tuple) and result[0] == []
          and len(result[1]) == 1 and "site/index.html: Home link" in result[1][0], result)
    # A port longer than Python's integer-string limit is judged, never raised out of scan: 5000 zeros then 443
    # is port 443, so Home links the held page and the sitemap that lists it passes.
    try:
        result = _scan_case(dict(held_page, **{
            "site/index.html": '<a href="https://aiqt.ai:{}443/held/">H</a>\n'.format("0" * 5000),
            "site/sitemap.xml": _sitemap("aiqt.ai", held_entries)}))
    except Exception as exc:
        result = "raised: {!r}".format(exc)
    check("held/long-port-judged", result == ([], []), result)

    # The Home link forms one at a time, through home_unlinked on a lone index.html: each real <a> or <area>
    # link to /held/ on the root's own origin counts, whatever its quoting, case, relative form, port 443,
    # query or index.html; a comment, a data-href, script text, a <link> and another origin do not.
    def home_case(body):
        with tempfile.TemporaryDirectory(prefix="sitemap-selftest-") as tmp:
            home = Path(tmp) / "index.html"
            if body == "dangling symlink":
                os.symlink(Path(tmp) / "nowhere.html", home)
            elif body is not None:
                home.write_bytes(body.encode("utf-8") if isinstance(body, str) else body)
            try:
                return home_unlinked(tmp, "aiqt.ai", ("/held/",))
            except CannotEvaluate as exc:
                return "cannot evaluate: " + str(exc)
            except Exception as exc:
                # A crash fails its row instead of aborting the suite.
                return "raised: {!r}".format(exc)

    for name, body in (("home/root-relative-query", '<a href="/held/?x=1">H</a>'),
                       ("home/relative", '<a href="held/">H</a>'),
                       ("home/dot-relative", '<a href="./held/">H</a>'),
                       ("home/dotdot-relative", '<a href="../held/">H</a>'),
                       ("home/relative-query", '<a href="held/?x=1#y">H</a>'),
                       ("home/protocol-relative", '<a href="//aiqt.ai/held/">H</a>'),
                       ("home/no-trailing-slash", '<a href="/held">H</a>'),
                       ("home/index-html", '<a href="/held/index.html">H</a>'),
                       ("home/single-quoted", "<a class='c' href='/held/'>H</a>"),
                       ("home/unquoted", "<a href=/held/>H</a>"),
                       ("home/uppercase-tag", '<A HREF="/held/">H</A>'),
                       ("home/port-443", '<a href="https://aiqt.ai:443/held/">H</a>'),
                       ("home/uppercase-host", '<a href="https://AIQT.ai/held/">H</a>'),
                       ("home/absolute-dot-segments", '<a href="https://aiqt.ai/one/../held/">H</a>'),
                       ("home/protocol-relative-dot-segments", '<a href="//aiqt.ai/one/./../held/">H</a>'),
                       ("home/encoded-dot-segments", '<a href="https://aiqt.ai/one/%2E%2e/held/">H</a>'),
                       ("home/backslash-root-relative", '<a href="\\held\\">H</a>'),
                       ("home/backslash-protocol-relative", '<a href="\\\\aiqt.ai\\held\\">H</a>'),
                       ("home/https-scheme-relative", '<a href="https:held/">H</a>'),
                       ("home/whitespace-around-href", '<a href=" \n/held/\t ">H</a>'),
                       ("home/tab-inside-href", '<a href="/he\tld/">H</a>'),
                       ("home/first-href-wins", '<a href="/held/" href="/other/">H</a>'),
                       ("home/valueless-href-skipped", '<a href>H</a><a href="/held/">H</a>'),
                       ("home/form-feed-before-href", '<a href="\x0c/held/">H</a>'),
                       ("home/triple-slash-own-host", '<a href="///aiqt.ai/held/">H</a>'),
                       ("home/zero-padded-port", '<a href="https://aiqt.ai:0443/held/">H</a>'),
                       ("home/long-zero-padded-port",
                        '<a href="https://aiqt.ai:{}443/held/">H</a>'.format("0" * 5000)),
                       ("home/link-after-hidden-button",
                        '<button hidden><svg viewBox="0 0 2 2"><path d="M0 0"/></svg>x</button>'
                        '<a href="/held/">H</a>'),
                       # The modelled document shape: html, head and body, as the live Home has them.
                       ("home/full-document-link",
                        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>x</title>'
                        '<script src="/s.js"></script></head>\n<body><header><nav><a href="/held/">H</a></nav>'
                        '</header><main><p>x <em>y</em><br></p><ol><li><a href="/x/"><span>t</span></a></li></ol>'
                        '</main></body>\n</html>\n'),
                       # S9-6: a nested same-tag element and an SVG sprite, each hidden and holding no link.
                       ("home/link-after-hidden-nested-div",
                        '<div hidden><div>x</div></div><a href="/held/">H</a>'),
                       ("home/link-after-hidden-svg-sprite",
                        '<svg hidden><symbol id="i"><path d="M0 0"/></symbol></svg><a href="/held/">H</a>')):
        got = home_case(body)
        check(name, got == [], got)
    for name, body in (("home/comment-not-link", '<!-- <a href="/held/">H</a> -->'),
                       ("home/data-href-not-link", '<a data-href="/held/">H</a>'),
                       ("home/script-text-not-link", "<script>var s = '<a href=\"/held/\">';</script>"),
                       ("home/link-element-not-link", '<link rel="next" href="/held/">'),
                       ("home/http-not-own-origin", '<a href="http://aiqt.ai/held/">H</a>'),
                       ("home/other-port-not-own-origin", '<a href="https://aiqt.ai:8443/held/">H</a>'),
                       ("home/userinfo-not-own-origin", '<a href="https://u@aiqt.ai/held/">H</a>'),
                       ("home/deeper-path-not-link", '<a href="/held/x/">H</a>'),
                       ("home/missing-holds", None),
                       ("home/triple-slash-not-link", '<a href="///held/">H</a>'),
                       ("home/xlink-href-outside-svg-not-link", '<a xlink:href="/held/">H</a>'),
                       ("home/valueless-href-not-link", '<a href>H</a>'),
                       ("home/out-of-range-port-not-link", '<a href="https://aiqt.ai:99999/held/">H</a>'),
                       ("home/non-numeric-port-not-link", '<a href="https://aiqt.ai:x/held/">H</a>'),
                       ("home/long-port-not-link", '<a href="https://aiqt.ai:{}/held/">H</a>'.format("9" * 4301)),
                       ("home/bracketed-ipv6-not-link", '<a href="https://[::1]:443/held/">H</a>'),
                       ("home/self-closing-svg-xlink-not-link", '<svg/><a xlink:href="/held/">H</a>')):
        got = home_case(body)
        check(name, got == ["/held/"], got)
    # Every refusal rule of the bounded reader (_HomeLinks) and of home_unlinked, one row each, plus the forms
    # earlier rounds found read apart from a browser (hidden, noscript, SVG integration points, tables).
    outside = "outside the markup this reader models"
    for name, body, needle in (("home/dangling-symlink-cannot-evaluate", "dangling symlink", "symlink to nothing"),
                               ("home/oversized-cannot-evaluate", " " * (MAX_BYTES + 1), "larger than"),
                               ("home/not-utf8-cannot-evaluate", b'<a href="/held/">\xff</a>', "not UTF-8"),
                               ("home/base-href-cannot-evaluate", '<base href="/x/"><a href="held/">H</a>',
                                "<base> in body content is " + outside),
                               ("home/malformed-bracket-host-cannot-evaluate", '<a href="https://[x/">H</a>',
                                "malformed bracketed host"),
                               ("home/inert-attribute-cannot-evaluate", '<div inert><a href="/held/">H</a></div>',
                                "inert attribute"),
                               ("home/percent-host-cannot-evaluate", '<a href="https://aiqt%2Eai/held/">H</a>',
                                "needs mapping"),
                               ("home/percent-path-cannot-evaluate", '<a href="/h%65ld/">H</a>',
                                "percent-encoded path"),
                               ("home/bracket-not-ipv6-cannot-evaluate", '<a href="https://[deadbeef]/held/">H</a>',
                                "malformed bracketed host"),
                               ("home/bracket-trailing-junk-cannot-evaluate",
                                '<a href="https://[::1]junk/held/">H</a>', "malformed bracketed host"),
                               ("home/cdata-cannot-evaluate", '<![CDATA[ > <a href="/held/">H</a> ]]>',
                                "marked section"),
                               ("home/abrupt-comment-cannot-evaluate", '<!--><a href="/held/">H</a>-->',
                                "comment form"),
                               ("home/unclosed-comment-cannot-evaluate", '<a href="/held/">H</a><!-- x',
                                "comment form"),
                               # Elements outside the allowlist, each refused wherever it sits.
                               ("home/shadow-root-cannot-evaluate",
                                '<div><template shadowrootmode="open"><a href="/held/">H</a></template></div>',
                                "<template> in body content is " + outside),
                               ("home/template-cannot-evaluate",
                                '<template><a href="/other/">O</a></template><a href="/held/">H</a>',
                                "<template> in body content is " + outside),
                               ("home/noscript-cannot-evaluate",
                                '<noscript><p>x</p></noscript><a href="/held/">H</a>',
                                "<noscript> in body content is " + outside),
                               ("home/noscript-attribute-raw-text-cannot-evaluate",
                                '<noscript><i title="</noscript><a href=\'/held/\'>H</a>"></i></noscript>',
                                "<noscript> in body content is " + outside),
                               ("home/noscript-comment-cannot-evaluate",
                                '<noscript><!-- </noscript> --></noscript><a href="/held/">H</a>',
                                "<noscript> in body content is " + outside),
                               ("home/dialog-cannot-evaluate", '<dialog open><a href="/held/">H</a></dialog>',
                                "<dialog> in body content is " + outside),
                               ("home/details-cannot-evaluate",
                                '<details><summary>S</summary><a href="/held/">H</a></details>',
                                "<details> in body content is " + outside),
                               ("home/area-cannot-evaluate", '<map name="m"><area href="/held/" alt="H"></map>',
                                "<map> in body content is " + outside),
                               ("home/table-link-cannot-evaluate", '<table hidden><a href="/held/">H</a></table>',
                                "<table> in body content is " + outside),
                               ("home/math-cannot-evaluate", '<math><a href="/held/">H</a></math>',
                                "<math> in body content is " + outside),
                               # SVG: only icon shapes and sprite symbols are read.
                               ("home/svg-link-cannot-evaluate", '<svg><a xlink:href="/held/"><text>H</text></a></svg>',
                                "<a> in SVG content is " + outside),
                               ("home/svg-template-cannot-evaluate", '<svg><template/></svg><a href="/held/">H</a>',
                                "<template> in SVG content is " + outside),
                               ("home/foreignobject-cannot-evaluate",
                                '<svg><foreignObject><p>x</foreignObject><a xlink:href="/held/">H</a></svg>',
                                "<foreignobject> in SVG content is " + outside),
                               ("home/svg-desc-cannot-evaluate", '<svg><desc><a href="/held/">H</a></desc></svg>',
                                "<desc> in SVG content is " + outside),
                               ("home/svg-breakout-cannot-evaluate", '<svg><p><a xlink:href="/held/">H</a></p>',
                                "<p> in SVG content is " + outside),
                               # Unrendered content holding a link.
                               ("home/hidden-link-cannot-evaluate", '<a hidden href="/held/">H</a>',
                                "inside unrendered content"),
                               ("home/hidden-ancestor-link-cannot-evaluate",
                                '<div hidden><span><a href="/held/">H</a></span></div>', "inside unrendered content"),
                               ("home/popover-link-cannot-evaluate", '<div popover><a href="/held/">H</a></div>',
                                "inside unrendered content"),
                               ("home/style-link-cannot-evaluate",
                                '<div style="display:none"><a href="/held/">H</a></div>', "inside unrendered content"),
                               # Tree shape: every end tag closes the current element, nothing stays open, and
                               # no start tag closes an open element implicitly.
                               ("home/hidden-outer-end-cannot-evaluate",
                                '<div><span hidden>x</div><a href="/held/">H</a>', "does not close the current"),
                               ("home/hidden-span-inner-p-cannot-evaluate",
                                '<span hidden><p>x</span><a href="/held/">H</a></p>', "does not close the current"),
                               ("home/svg-outer-end-cannot-evaluate",
                                '<div><svg></div><a xlink:href="/held/">H</a>', "does not close the current"),
                               ("home/never-closed-cannot-evaluate", '<div><a href="/held/">H</a>',
                                "still open at the end"),
                               ("home/hidden-implied-end-cannot-evaluate",
                                '<p hidden>x<div><a href="/held/">H</a></div>', "would close an open <p>"),
                               ("home/p-implied-end-cannot-evaluate",
                                '<p>x<div>y</div></p><a href="/held/">H</a>', "would close an open <p>"),
                               ("home/heading-in-heading-cannot-evaluate",
                                '<h1>x<h2>y</h2></h1><a href="/held/">H</a>', "inside a heading"),
                               ("home/a-in-a-cannot-evaluate",
                                '<a href="/x/">x<a href="/held/">H</a></a>', "inside an open <a>"),
                               ("home/button-in-button-cannot-evaluate",
                                '<button>x<button>y</button></button><a href="/held/">H</a>', "inside an open <button>"),
                               ("home/li-outside-list-cannot-evaluate",
                                '<div><li>x</li></div><a href="/held/">H</a>', "<li> outside an <ol> or <ul>"),
                               # Document shape: html first, head then body inside it, nothing after them.
                               ("home/late-html-cannot-evaluate", '<p>x</p><html><a href="/held/">H</a></html>',
                                "<html> after other markup is " + outside),
                               ("home/misplaced-body-cannot-evaluate", '<div><body><a href="/held/">H</a></body></div>',
                                "<body> outside its place in <html> is " + outside),
                               ("home/link-in-html-cannot-evaluate", '<html><a href="/held/">H</a></html>',
                                "<a> directly in <html> is " + outside),
                               ("home/link-in-head-cannot-evaluate",
                                '<html><head><a href="/held/">H</a></head></html>', "<a> in <head> is " + outside),
                               ("home/text-in-head-cannot-evaluate",
                                '<html><head>x</head><body><a href="/held/">H</a></body></html>', "text where"),
                               ("home/after-body-cannot-evaluate",
                                '<html><body hidden></body></html><a href="/held/">H</a>', "after </body> or </html>"),
                               # Tokenizer forms html.parser and a browser may read apart.
                               ("home/odd-start-tag-cannot-evaluate", '<a/href="/held/">H</a>', "not in the plain form"),
                               ("home/script-comment-cannot-evaluate",
                                '<script><!--<script></script>--><a href="/held/">H</a></script>', "script text holding"),
                               ("home/processing-instruction-cannot-evaluate", '<?x y?><a href="/held/">H</a>',
                                "processing instruction")):
        got = home_case(body)
        check(name, isinstance(got, str) and got.startswith("cannot evaluate: ") and needle in got, got)

    got = [_main_exit(argv) for argv in (["--bogus"], ["--self-test", "--bogus"],
                                         ["--execution-report", "relative/report"])]
    check("refuse/unrecognized-argument", got == [2, 2, 2], got)


def _self_test():
    global SITE_ROOTS, HOME_LINK_PENDING
    # The fixture cases run on FIXTURE_ROOTS, with /held/ as the page held for its Home link; the live roots
    # and the live held list are restored even when a case raises.
    live_roots, SITE_ROOTS = SITE_ROOTS, FIXTURE_ROOTS
    live_pending, HOME_LINK_PENDING = HOME_LINK_PENDING, ("/held/",)
    try:
        _fixture_cases()
    finally:
        SITE_ROOTS = live_roots
        HOME_LINK_PENDING = live_pending
    got = run_gate(ROOT)
    check("live/real-tree-passes", got == 0, got)
    # The live About and Details pages are built and Home does not link them yet, so the live sitemap lists
    # neither (the plan adds their Home cards and sitemap entries together).
    site_dir = ROOT / "site"
    try:
        held = home_unlinked(site_dir, "aiqt.ai", HOME_LINK_PENDING)
    except CannotEvaluate as exc:
        # A live Home the gate cannot read fails this row instead of aborting the summary.
        held = "cannot evaluate: " + str(exc)
    listed = [loc for loc, _ in parse_sitemap((site_dir / "sitemap.xml").read_text(encoding="utf-8"), "sitemap")]
    check("live/held-pages-unlisted", isinstance(held, list)
          and not any("https://aiqt.ai" + path in listed for path in held), (held, listed))

    if FAILURES:
        print("SELF-TEST FAIL: check_sitemap {} of {} check(s) failed".format(len(FAILURES), len(EXECUTED)))
        for failure in FAILURES:
            print("  - " + failure)
        return 1
    print("SELF-TEST PASS: check_sitemap {} checks (exact sitemaps and robots lines pass, with 404, draft/ "
          "and downloads/ pages not indexed; a page missing from the sitemap, a URL with no page (/drafty "
          "and /drafts/old included), a duplicate URL, a foreign origin, an invalid or non-date lastmod, a "
          "/draft or /draft/ URL, a robots file lacking, mis-hosting or repeating its Sitemap line, a "
          "missing sitemap or robots file and a non-regular sitemap each fail; an input that cannot be "
          "stat'ed or read, an unwalkable directory, a root with no indexable page, XML that does not "
          "parse, a non-urlset root, a DOCTYPE before or after the declaration, a non-UTF-8 body, an "
          "unexpected urlset child and a <url> without exactly one <loc> and one <lastmod> are "
          "cannot-evaluate; an unrecognized argument exits 2; the size bound holds one byte under, at and "
          "over; a page held for its Home link fails when listed before Home links it and when missing "
          "after; Home's <a> links count in every own-origin form (dot segments, backslashes, a leading form "
          "feed, ///<host>/, port 0443 or 443 after 5000 zeros, in a full html/head/body document, and after a "
          "hidden button, nested div or SVG sprite holding no link), while a comment, a data-href, script text, "
          "a <link>, ///x/, another origin, a 4301-digit port and an xlink:href outside SVG do not; a Home that "
          "is a dangling symlink, oversized, not UTF-8, holds a malformed bracketed host, a host needing "
          "mapping or a percent-encoded path, a <![ section or an abrupt or unclosed comment, or markup outside "
          "the bounded allowlist (each refusal rule of the reader, one row each) is cannot-evaluate; the live "
          "tree passes and lists no held page)".format(
              len(EXECUTED)))
    return 0


def _main_exit(argv):
    """main()'s exit code for the argument list argv, its output captured."""
    import contextlib
    import io
    saved = sys.argv
    sys.argv = [saved[0]] + list(argv)
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return main()
    finally:
        sys.argv = saved


def main():
    argv = sys.argv[1:]
    # The execution gate appends `--execution-report ABS_PATH` to the self-test launch; accepted only in
    # that trailing two-token form, with an absolute path, alone or after --self-test.
    report_path = None
    if len(argv) >= 2 and argv[-2] == "--execution-report" and os.path.isabs(argv[-1]) \
            and argv[:-2] in ([], ["--self-test"]):
        report_path, argv = argv[-1], ["--self-test"]
    if argv not in ([], ["--self-test"]):
        print("error: unrecognized arguments {!r}; fail closed".format(argv), file=sys.stderr)
        return 2
    if argv == ["--self-test"]:
        if report_path is not None:
            # Finalized at interpreter exit by tools/_selftest_exit_report.py; nothing writes it in band.
            sys.path.append(str(Path(__file__).resolve().parent))
            import _selftest_exit_report
            _selftest_exit_report.arm(report_path, SUITE_ID, EXECUTED)
        return _self_test()
    return run_gate(ROOT)


if __name__ == "__main__":
    _code = main()
    _finalizer = sys.modules.get("_selftest_exit_report")
    (sys.exit if _finalizer is None else _finalizer.exit_with)(_code)
