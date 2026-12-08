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
# Start tags that end SVG content: the HTML parser pops the SVG elements and inserts these as HTML elements
# (a <font> does so only with a color, face or size attribute).
_SVG_BREAKOUT_TAGS = frozenset(
    "b big blockquote body br center code dd div dl dt em embed h1 h2 h3 h4 h5 h6 head hr i img li listing "
    "menu meta nobr ol p pre ruby s small span strong strike sub sup table tt u ul var".split())
# SVG elements whose content the HTML parser reads as HTML (HTML integration points).
_SVG_HTML_POINTS = frozenset(("foreignobject", "desc", "title"))
# Inside unrendered markup, start tags whose arrival moves or bounds content (scope boundaries and tables),
# so the unrendered element's end can no longer be placed from its own end tag.
_SCOPE_TAGS = frozenset("applet caption html marquee object table td th template select".split() + list(
    _SVG_HTML_POINTS))
# Unrendered elements whose end the HTML parser may imply, or which it may reopen (formatting elements), so
# only text may sit inside them for their end to be placed with confidence.
_FRAGILE_TAGS = frozenset(
    "p li dt dd option optgroup rb rp rt rtc tr td th thead tbody tfoot caption colgroup head body html "
    "h1 h2 h3 h4 h5 h6 a b big code em font i nobr s small strike strong tt u".split())


class _HomeLinks(html.parser.HTMLParser):
    """The href values of the <a> and <area> start tags this reader takes as rendered links, in document order
    (the first href of a tag, as a browser takes it). Not collected: comments, script and style text, other
    attributes such as data-href, an <area> inside SVG content, and the content of a <template> without
    shadowrootmode (inert in the HTML standard). An <a> in SVG content with no href uses its xlink:href; SVG
    content starts at <svg> (unless self-closed) and ends at its end tag, at an HTML breakout start tag (such as
    <p> or <div>), and inside <foreignObject>, <desc> and <title> until their end tag. SVG content and templates
    are tracked inside a template too; a <template> in SVG content is an SVG element, so <svg><template/></svg>
    opens no template.
    Unrendered markup does not count: an element with the hidden attribute, a <noscript> (raw text when
    scripting is on) and a <dialog> without open, with everything inside up to the element's own end tag.
    unresolved holds the reasons the links cannot be read with confidence, each cannot-evaluate: an unrendered
    element holding markup whose end html.parser cannot place (an end tag of an element opened outside it, a
    scope boundary or table start tag, any start tag inside an element whose end may be implied, a comment in
    a <noscript>, a link inside an element still open at the end), a hidden attribute on an SVG element, a
    declarative shadow root (a <template shadowrootmode>, rendered only on a valid host), <math> content, and
    an end tag inside SVG content that closes no SVG element. base_href records whether the page carries a
    <base href>; inert records whether any element carries the inert attribute, whose subtree the HTML standard
    makes inert but whose end html.parser cannot place with confidence (an end tag may be implied)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hrefs = []
        self.base_href = False
        self.inert = False
        self.unresolved = []
        # Each open template: the length of the foreign stack when it opened.
        self._templates = []
        # The open elements from the outermost <svg> in: (tag, "svg") for an SVG element, (tag, "html") for an
        # HTML element inside an HTML integration point.
        self._foreign = []
        # The open unrendered element: its tag, the tags opened inside it, and whether a link sat inside.
        self._region = None

    def _refuse(self, reason):
        if reason not in self.unresolved:
            self.unresolved.append(reason)

    def _in_svg(self):
        return bool(self._foreign) and self._foreign[-1][1] == "svg" and self._foreign[-1][0] not in \
            _SVG_HTML_POINTS

    def handle_starttag(self, tag, attrs, slash=False):
        names = {name for name, _ in attrs}
        svg = self._in_svg()
        if svg and (tag in _SVG_BREAKOUT_TAGS or (tag == "font" and names & {"color", "face", "size"})):
            while self._foreign and self._foreign[-1][1] == "svg" \
                    and self._foreign[-1][0] not in _SVG_HTML_POINTS:
                self._foreign.pop()
            svg = False
        foreign = svg or tag == "svg"
        closed = slash and foreign
        region = self._region
        if region is not None:
            if region["tag"] in _FRAGILE_TAGS or tag == region["tag"] or tag in _SCOPE_TAGS:
                self._refuse("<{}> inside unrendered <{}>, whose end cannot be placed".format(tag, region["tag"]))
            if not closed and tag not in _VOID_TAGS:
                region["inner"].append(tag)
        if tag == "math":
            self._refuse("holds <math> content, whose links are not read")
        if "inert" in names and not self._templates:
            self.inert = True
        if foreign:
            if "hidden" in names:
                self._refuse("a hidden attribute on SVG <{}>".format(tag))
            if not closed:
                self._foreign.append((tag, "svg"))
            if tag == "a" and not self._templates:
                hrefs = [value for name, value in attrs if name == "href"] or \
                    [value for name, value in attrs if name == "xlink:href"]
                self._link(hrefs, region is not None)
            return
        depth = len(self._foreign)
        if self._foreign and tag not in _VOID_TAGS:
            self._foreign.append((tag, "html"))
        if tag == "template":
            if "shadowrootmode" in names:
                self._refuse("a declarative shadow root (<template shadowrootmode>), rendered only on a valid host")
            self._templates.append(depth)
            return
        if self._templates:
            return
        hrefs = [value for name, value in attrs if name == "href"]
        if tag == "base" and hrefs:
            self.base_href = True
        unrendered = "hidden" in names or tag == "noscript" or (tag == "dialog" and "open" not in names)
        if tag in LINK_TAGS:
            self._link(hrefs, region is not None or unrendered)
        if unrendered and region is None and tag not in _VOID_TAGS:
            self._region = {"tag": tag, "inner": [], "link": tag in LINK_TAGS and bool(hrefs)}

    def _link(self, hrefs, unrendered):
        if hrefs and hrefs[0] is not None:
            if unrendered:
                if self._region is not None:
                    self._region["link"] = True
            else:
                self.hrefs.append(hrefs[0])

    def handle_startendtag(self, tag, attrs):
        # The HTML parser ignores a self-closing slash on an HTML element (so <template/> still opens a
        # template) and honours it on a foreign one such as <svg/>.
        self.handle_starttag(tag, attrs, slash=True)

    def handle_endtag(self, tag):
        if tag == "template" and self._templates and not any(
                entry == ("template", "svg") for entry in self._foreign[self._templates[-1]:]):
            del self._foreign[self._templates.pop():]
        elif any(name == tag for name, _ in self._foreign):
            index = max(i for i, (name, _) in enumerate(self._foreign) if name == tag)
            del self._foreign[index:]
        elif self._foreign:
            self._refuse("an end tag </{}> inside SVG content closes no element there".format(tag))
        region = self._region
        if region is not None:
            if tag in region["inner"]:
                del region["inner"][len(region["inner"]) - 1 - region["inner"][::-1].index(tag):]
            elif tag == region["tag"]:
                self._region = None
            else:
                self._refuse("an end tag </{}> inside unrendered <{}>, whose end cannot be placed".format(
                    tag, region["tag"]))

    def handle_comment(self, data):
        if self._region is not None and self._region["tag"] == "noscript":
            self._refuse("a comment inside <noscript>, whose raw text ends at the first </noscript>")

    def close(self):
        super().close()
        if self._region is not None and self._region["link"]:
            self._refuse("a link inside unrendered <{}>, which is never closed".format(self._region["tag"]))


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
    """The paths in pending that the root's index.html does not link: an <a> or <area> href, parsed with
    html.parser and normalized by home_link_path, links a pending /x/ when its path is /x/ or /x (the same
    directory without its trailing slash). Every pending path when index.html does not exist.
    CannotEvaluate on an index.html that cannot be read (a dangling symlink included), is larger than
    MAX_BYTES, is not UTF-8, carries a <![ marked section (such as <![CDATA[), markup _HomeLinks records as
    unresolved, a <base href> (which would change how its relative links resolve) or an inert attribute, or
    holds an href that home_link_path cannot resolve with confidence. Which tags are links, and which content
    (template content, unrendered markup) holds none, is _HomeLinks's."""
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
    parser = _HomeLinks()
    parser.feed(text)
    parser.close()
    if parser.unresolved:
        raise CannotEvaluate("{}: {}".format(where, "; ".join(parser.unresolved)))
    if parser.base_href:
        raise CannotEvaluate("{}: carries a <base href>, so its relative links cannot be resolved".format(where))
    if parser.inert:
        raise CannotEvaluate("{}: carries an inert attribute, whose inert subtree cannot be bounded".format(where))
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
                       ("home/area", '<map name="m"><area href="/held/" alt="H"></map>'),
                       ("home/absolute-dot-segments", '<a href="https://aiqt.ai/one/../held/">H</a>'),
                       ("home/protocol-relative-dot-segments", '<a href="//aiqt.ai/one/./../held/">H</a>'),
                       ("home/encoded-dot-segments", '<a href="https://aiqt.ai/one/%2E%2e/held/">H</a>'),
                       ("home/backslash-root-relative", '<a href="\\held\\">H</a>'),
                       ("home/backslash-protocol-relative", '<a href="\\\\aiqt.ai\\held\\">H</a>'),
                       ("home/https-scheme-relative", '<a href="https:held/">H</a>'),
                       ("home/svg-xlink-href",
                        '<svg><a xlink:href="/held/"><text>H</text></a></svg>'),
                       ("home/whitespace-around-href", '<a href=" \n/held/\t ">H</a>'),
                       ("home/tab-inside-href", '<a href="/he\tld/">H</a>'),
                       ("home/first-href-wins", '<a href="/held/" href="/other/">H</a>'),
                       ("home/valueless-href-skipped", '<a href>H</a><a href="/held/">H</a>'),
                       ("home/template-closed-then-link",
                        '<template><a href="/other/">O</a></template><a href="/held/">H</a>'),
                       ("home/form-feed-before-href", '<a href="\x0c/held/">H</a>'),
                       ("home/triple-slash-own-host", '<a href="///aiqt.ai/held/">H</a>'),
                       ("home/zero-padded-port", '<a href="https://aiqt.ai:0443/held/">H</a>'),
                       ("home/long-zero-padded-port",
                        '<a href="https://aiqt.ai:{}443/held/">H</a>'.format("0" * 5000)),
                       ("home/open-dialog", '<dialog open><a href="/held/">H</a></dialog>'),
                       ("home/link-after-hidden-button",
                        '<button hidden><svg viewBox="0 0 2 2"><path d="M0 0"/></svg>x</button>'
                        '<a href="/held/">H</a>'),
                       ("home/link-after-noscript", '<noscript><p>x</p></noscript><a href="/held/">H</a>'),
                       ("home/link-after-closed-dialog", '<dialog><p>x</p></dialog><a href="/held/">H</a>'),
                       ("home/link-after-svg-template", '<svg><template/></svg><a href="/held/">H</a>'),
                       ("home/svg-xlink-after-foreignobject",
                        '<svg><foreignObject><p>x</p></foreignObject><a xlink:href="/held/">H</a></svg>')):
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
                       ("home/template-not-link", '<template><a href="/held/">H</a></template>'),
                       ("home/self-closing-template-not-link", '<template/><a href="/held/">H</a>'),
                       ("home/triple-slash-not-link", '<a href="///held/">H</a>'),
                       ("home/xlink-href-outside-svg-not-link", '<a xlink:href="/held/">H</a>'),
                       ("home/valueless-href-not-link", '<a href>H</a>'),
                       ("home/out-of-range-port-not-link", '<a href="https://aiqt.ai:99999/held/">H</a>'),
                       ("home/non-numeric-port-not-link", '<a href="https://aiqt.ai:x/held/">H</a>'),
                       ("home/long-port-not-link", '<a href="https://aiqt.ai:{}/held/">H</a>'.format("9" * 4301)),
                       ("home/bracketed-ipv6-not-link", '<a href="https://[::1]:443/held/">H</a>'),
                       ("home/noscript-not-link", '<noscript><a href="/held/">H</a></noscript>'),
                       ("home/hidden-attribute-not-link", '<a hidden href="/held/">H</a>'),
                       ("home/hidden-ancestor-not-link", '<div hidden><span><a href="/held/">H</a></span></div>'),
                       ("home/closed-dialog-not-link", '<dialog><a href="/held/">H</a></dialog>'),
                       ("home/svg-breakout-xlink-not-link", '<svg><p><a xlink:href="/held/">H</a></p>'),
                       ("home/foreignobject-xlink-not-link",
                        '<svg><foreignObject><a xlink:href="/held/">H</a></foreignObject></svg>'),
                       ("home/self-closing-svg-xlink-not-link", '<svg/><a xlink:href="/held/">H</a>')):
        got = home_case(body)
        check(name, got == ["/held/"], got)
    for name, body, needle in (("home/dangling-symlink-cannot-evaluate", "dangling symlink", "symlink to nothing"),
                               ("home/oversized-cannot-evaluate", " " * (MAX_BYTES + 1), "larger than"),
                               ("home/not-utf8-cannot-evaluate", b'<a href="/held/">\xff</a>', "not UTF-8"),
                               ("home/base-href-cannot-evaluate", '<base href="/x/"><a href="held/">H</a>',
                                "<base href>"),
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
                               ("home/shadow-root-cannot-evaluate",
                                '<div><template shadowrootmode="open"><a href="/held/">H</a></template></div>',
                                "declarative shadow root"),
                               ("home/cdata-cannot-evaluate", '<![CDATA[ > <a href="/held/">H</a> ]]>',
                                "marked section"),
                               ("home/hidden-implied-end-cannot-evaluate",
                                '<p hidden>x<div><a href="/held/">H</a></div>', "whose end cannot be placed"),
                               ("home/hidden-outer-end-cannot-evaluate",
                                '<div><span hidden>x</div><a href="/held/">H</a>', "whose end cannot be placed"),
                               ("home/hidden-never-closed-cannot-evaluate",
                                '<div hidden><a href="/held/">H</a>', "never closed"),
                               ("home/noscript-comment-cannot-evaluate",
                                '<noscript><!-- </noscript> --></noscript><a href="/held/">H</a>', "comment inside"),
                               ("home/math-cannot-evaluate", '<math><a href="/held/">H</a></math>', "<math>"),
                               ("home/svg-outer-end-cannot-evaluate",
                                '<div><svg></div><a xlink:href="/held/">H</a>', "inside SVG content")):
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
          "after; Home's <a> and <area> links count in every own-origin form (dot segments, backslashes, a "
          "leading form feed, ///<host>/, port 0443 or 443 after 5000 zeros, and an SVG xlink:href included, "
          "after a closed noscript, dialog or hidden element and after <svg><template/></svg>), while a comment, "
          "a data-href, script text, a <link>, template content, ///x/, another origin, a 4301-digit port, "
          "noscript, hidden and closed-dialog content and an xlink:href after an SVG breakout, inside "
          "foreignObject or after <svg/> do not; a Home that is a dangling symlink, oversized, not UTF-8, "
          "carries a <base href>, an inert attribute, a <![ section, a declarative shadow root, <math>, an "
          "unrendered element whose end cannot be placed or a stray end tag in SVG, or holds a malformed "
          "bracketed host, a host needing mapping or a percent-encoded path is cannot-evaluate; the live tree "
          "passes and lists no held page)".format(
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
