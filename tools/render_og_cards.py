#!/usr/bin/env python3
"""Render each site's link-preview card (the og:image tools/gen_draft_site.py names) from its composition in
tools/og-cards/ with headless Chrome, and check the committed cards without a browser.

  render_og_cards.py              render every card with /usr/bin/google-chrome, then rewrite the record
                                  tools/og-cards/cards.sha256
  render_og_cards.py --check      exit 1 if a card differs from its record or its inputs changed since it
                                  was rendered; needs no browser
  render_og_cards.py --self-test  assert the size, record, input walk and render rules over fixture trees
                                  with a stub browser

Each card is a 1200 by 627 PNG under its site's live root, below 1 MB. A render that gives another size or a
larger file, or a browser that exits non-zero, is refused (exit 1) and nothing is written. The record holds
one row per card: the sha256 of its inputs, the sha256 of the card, and the card's path. The inputs are the
renderer settings (the browser command and every flag render() passes, with the per-run paths as fixed
placeholders) and the files: the composition and every file it names through link href, img src, script
src, CSS url() and CSS @import, walked recursively. The walk does not follow the bare string references of
CSS image-set() (or -webkit-image-set()), which load a file without url(): an input that holds image-set( is
refused (exit 2) instead of leaving the file it names outside the hash (self-test case
closure_css_image_set_refused). An SVG input is read too; one that holds href, url(), @import, image-set(
or an entity declaration is refused, since the walk does not follow what an SVG loads. These forms are
matched as plain text, so a CSS function name spelled with an escape sequence is not recognised, and the
file it names stays outside the hash. Exit 2 when Chrome cannot be started, the record is malformed or
missing, a card or input cannot be read, or a card's inputs cannot be walked (a remote URL, a path leaving
the repository, a missing file, a symbolic link or a form the walk refuses). The browser is launched only
by its absolute path, given as a str of type exactly str: one that is not, one that is not an executable
regular file, one that is git by its name or by the name of the file a link resolves to, or one that is
not a file named google-chrome given by its normalized path, is refused before any launch (exit 2;
self-test cases launch_browser_refuses_git, render_refuses_git, launch_browser_refuses_other_name and
launch_browser_refuses_str_subclass_input).

What a row proves. A row this tool writes after a render ties the card to the inputs and settings it was
rendered from. A row written any other way proves only that neither the card nor those inputs has changed
since the row was written. A row does not record which way it was written, so --check cannot tell the two
apart. The rows committed with the first versions of --check were written that other way: they were
computed from the card then committed and the inputs of that time, with no render, so they do not show that
that card is a render of its recorded inputs. Running this tool with Chrome writes a rendered row for every
card. No row proves that today's Chrome draws the same pixels: the Chrome version, the system's fallback
fonts and Chrome's built-in resources are outside the hash.

Re-render after an input edit. The inputs include site files shared with the pages (palettes.css, fonts.css
and the fonts they load, under site/draft/assets/baseline/), and CI has no browser. An edit to any input,
a site-only one included, makes --check fail (stale, exit 1) in the always-run site job and in
tools/run_all_checks.sh until someone runs this tool with Chrome and commits the new card and the record.
The record is outside site/, so such a change no longer takes the site fast lane: it runs the full suite.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: render_og_cards.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import contextlib
import hashlib
import html.parser
import io
import json
import os
import posixpath
import re
import signal
import stat
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHROME = "/usr/bin/google-chrome"
WIDTH, HEIGHT = 1200, 627
# The flags render() passes before its per-run paths; render_command() builds every render from them, and
# renderer_settings() puts them into each card's input sha256.
RENDER_FLAGS = ("--headless", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                "--allow-file-access-from-files", "--force-device-scale-factor=1", "--virtual-time-budget=5000",
                "--window-size={},{}".format(WIDTH, HEIGHT))
# The fixed stand-ins for the per-run paths in the hashed renderer settings.
_PLACEHOLDERS = ("<profile>", "<screenshot>", "<composition>")
MAX_BYTES = 1 << 20
COMPOSITIONS = "tools/og-cards"
# One row per card: "<inputs sha256> <card sha256> <card path>", LF ended, in CARDS order.
RECORD = "tools/og-cards/cards.sha256"
REGENERATE = "run tools/render_og_cards.py to regenerate (it needs Chrome)"
# (composition under tools/og-cards/, card path under the repository root)
CARDS = (
    ("aiqt-og.html", "site/assets/aiqt-og.png"),
)
RECORD_ROW = re.compile(r"([0-9a-f]{64}) ([0-9a-f]{64}) ([A-Za-z0-9._/-]+)")
_CSS_URL = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)'"\s]+))\s*\)""", re.IGNORECASE)
_CSS_IMPORT = re.compile(r"""@import\s+(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)
# CSS image-set() (and -webkit-image-set()) loads a file named by a bare string, without url(); the walk does
# not follow those strings, so an input holding this token (matched in lower case) is refused.
_CSS_IMAGE_SET = "image-set("
# The HTML references a render loads: (tag, attribute).
_HTML_LOADS = (("link", "href"), ("img", "src"), ("script", "src"))
# Attributes that load a resource on any other tag; the walk cannot follow them, so it refuses them.
_HTML_OTHER_LOADS = frozenset(("src", "srcset", "href", "data", "poster", "background"))


def png_size(data):
    """(width, height) of PNG bytes, or None when they are not a PNG."""
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


class _HtmlRefs(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs = []
        self.unsupported = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if (tag, name) in _HTML_LOADS:
                self.refs.append(value or "")
            elif name in _HTML_OTHER_LOADS and tag != "a":
                self.unsupported.append("<{} {}>".format(tag, name))

    handle_startendtag = handle_starttag


def _html_refs(rel, text):
    lower = text.lower()
    if "url(" in lower or "@import" in lower or _CSS_IMAGE_SET in lower:
        raise ValueError("{} holds inline CSS with url(), @import or image-set(), which the walk cannot "
                         "follow".format(rel))
    parser = _HtmlRefs()
    parser.feed(text)
    parser.close()
    if parser.unsupported:
        raise ValueError("{} loads through {}, which the walk cannot follow".format(rel, parser.unsupported))
    return parser.refs


def _css_refs(rel, text):
    lower = text.lower()
    if _CSS_IMAGE_SET in lower:
        raise ValueError("{} holds an image-set(), whose string references the walk does not follow".format(rel))
    refs = [next(group for group in m.groups() if group is not None) for m in _CSS_URL.finditer(text)]
    if lower.count("url(") != len(refs):
        raise ValueError("{} holds a url() the walk cannot parse".format(rel))
    imports = [next(group for group in m.groups() if group is not None) for m in _CSS_IMPORT.finditer(text)]
    if lower.count("@import") != len(imports) + len(re.findall(r"@import\s+url\(", lower)):
        raise ValueError("{} holds an @import the walk cannot parse".format(rel))
    return refs + imports


def _resolve(base, ref):
    """The repository-relative path ref names from the file base; ValueError when it is not one."""
    if ":" in ref or ref.startswith("//"):
        raise ValueError("{} names the remote or scheme URL {!r}".format(base, ref))
    if not ref or ref != ref.strip() or ref.startswith("/") or any(c in ref for c in "?#\\"):
        raise ValueError("{} names {!r}, which is not a plain relative path".format(base, ref))
    rel = posixpath.normpath(posixpath.join(posixpath.dirname(base), ref))
    if rel == ".." or rel.startswith("../") or rel.startswith("/"):
        raise ValueError("{} names {!r}, which leaves the repository".format(base, ref))
    return rel


def _read_input(root, rel):
    """The bytes of one render input; ValueError when it is missing, a symbolic link or not a regular file."""
    parts = rel.split("/")
    for depth in range(1, len(parts) + 1):
        path = root.joinpath(*parts[:depth])
        try:
            mode = os.lstat(path).st_mode
        except FileNotFoundError:
            raise ValueError("the card input {} is missing".format(rel))
        if stat.S_ISLNK(mode):
            raise ValueError("the card input {} passes through a symbolic link".format(rel))
    if not stat.S_ISREG(mode):
        raise ValueError("the card input {} is not a regular file".format(rel))
    return path.read_bytes()


def input_closure(root, composition):
    """{repository-relative path: bytes} for a card's composition and every file it loads."""
    found = {}
    todo = [posixpath.join(COMPOSITIONS, composition)]
    while todo:
        rel = todo.pop()
        if rel in found:
            continue
        data = found[rel] = _read_input(root, rel)
        if rel.endswith((".html", ".css", ".svg")):
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                raise ValueError("the card input {} is not UTF-8".format(rel))
            if rel.endswith(".svg"):
                _svg_refuse_loads(rel, text)
                continue
            refs = _html_refs(rel, text) if rel.endswith(".html") else _css_refs(rel, text)
            todo.extend(_resolve(rel, ref) for ref in refs)
    return found


def _svg_refuse_loads(rel, text):
    """ValueError when an SVG input holds a form that can load another file; the walk does not follow one."""
    lower = text.lower()
    for token in ("href", "url(", "@import", _CSS_IMAGE_SET, "<!entity"):
        if token in lower:
            raise ValueError("the SVG input {} holds {!r}, and the walk does not follow what an SVG loads".format(
                rel, token))


def render_command(chrome, profile, shot, uri):
    """The browser command for one render: chrome, RENDER_FLAGS, then the per-run paths."""
    return [chrome, *RENDER_FLAGS, "--user-data-dir=" + profile, "--screenshot=" + shot, uri]


def renderer_settings(chrome=CHROME):
    """The render command with fixed placeholders for its per-run paths, as each card's input sha256 holds it."""
    return render_command(chrome, *_PLACEHOLDERS)


def input_digest(root, composition, chrome=CHROME):
    """The sha256 over the renderer settings and the sorted (path, file sha256) list of a card's inputs."""
    digest = hashlib.sha256()
    digest.update("renderer {}\n".format(json.dumps(renderer_settings(chrome))).encode("utf-8"))
    for rel, data in sorted(input_closure(root, composition).items()):
        digest.update("{} {}\n".format(hashlib.sha256(data).hexdigest(), rel).encode("utf-8"))
    return digest.hexdigest()


def read_record(root):
    """{card path: (inputs sha256, card sha256)}; ValueError when the record is missing or malformed."""
    path = root / RECORD
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        raise ValueError("{} is missing".format(RECORD))
    if not stat.S_ISREG(mode):
        raise ValueError("{} is not a regular file".format(RECORD))
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("{} is not UTF-8".format(RECORD))
    if not text.endswith("\n"):
        raise ValueError("{} does not end with a line feed".format(RECORD))
    rows = {}
    for number, line in enumerate(text[:-1].split("\n"), 1):
        match = RECORD_ROW.fullmatch(line)
        if match is None:
            raise ValueError("{}:{}: malformed row {!r}".format(RECORD, number, line))
        if match.group(3) in rows:
            raise ValueError("{}:{}: a second row for {}".format(RECORD, number, match.group(3)))
        rows[match.group(3)] = (match.group(1), match.group(2))
    return rows


def format_record(rows, cards):
    return "".join("{} {} {}\n".format(rows[target][0], rows[target][1], target) for _, target in cards)


def _read_target(root, target):
    """The committed card's bytes, or None when it is absent; ValueError when it is a link or not a file."""
    path = root / target
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(mode):
        raise ValueError("{} is a symbolic link, which is not followed".format(target))
    if not stat.S_ISREG(mode):
        raise ValueError("{} is not a regular file".format(target))
    return path.read_bytes()


def check(root=ROOT, cards=CARDS, chrome=CHROME):
    """0 when every card matches its record and inputs, 1 on drift, 2 when it cannot evaluate. chrome is
    only hashed as part of the renderer settings; it is never run."""
    try:
        rows = read_record(root)
    except (ValueError, OSError) as exc:
        print("error: {}; cannot evaluate".format(exc), file=sys.stderr)
        return 2
    findings, errors = [], []
    for composition, target in cards:
        try:
            inputs = input_digest(root, composition, chrome)
        except (ValueError, OSError) as exc:
            errors.append(str(exc))
            continue
        if target not in rows:
            findings.append("{} has no row in {}".format(target, RECORD))
            continue
        want_inputs, want_card = rows[target]
        try:
            data = _read_target(root, target)
        except (ValueError, OSError) as exc:
            errors.append(str(exc))
            continue
        if data is None:
            findings.append("{} is missing".format(target))
            continue
        size = png_size(data)
        if size != (WIDTH, HEIGHT):
            findings.append("{} is {}, not a {}x{} PNG".format(target, size, WIDTH, HEIGHT))
        if len(data) >= MAX_BYTES:
            findings.append("{} is {} bytes, not below {}".format(target, len(data), MAX_BYTES))
        if hashlib.sha256(data).hexdigest() != want_card:
            findings.append("{} differs from the card {} records".format(target, RECORD))
        if inputs != want_inputs:
            findings.append("{} is stale: its inputs changed since it was rendered".format(target))
    for target in sorted(set(rows) - {target for _, target in cards}):
        findings.append("{} has a row for {}, which is not a card".format(RECORD, target))
    for error in errors:
        print("error: {}; cannot evaluate".format(error), file=sys.stderr)
    for finding in findings:
        print("drift: {}".format(finding))
    if errors:
        return 2
    if findings:
        print(REGENERATE)
        return 1
    print("link-preview cards match {}".format(RECORD))
    return 0


def _refuse_program(chrome):
    """ValueError unless chrome is a str (its type exactly str, so no subclass method answers the tests
    below) holding an absolute path to an executable regular file whose name, and the name of the file it
    resolves to through any link, is neither git nor git-<anything>, and which is a file named
    google-chrome given by its normalized path (chrome equals its directory joined with google-chrome).
    _launch_browser() launches that join, whose literal last component the maintenance-pin scan resolves
    as a program that is not git, so the launch needs no entry in its allowlist. A deny list by name: a
    copy or hard link of git under the name google-chrome passes it."""
    if type(chrome) is not str:
        raise ValueError("the browser is not a plain str (its type is not exactly str)")
    if not os.path.isabs(chrome):
        raise ValueError("the browser {!r} is not an absolute path".format(chrome))
    for name in (os.path.basename(chrome), os.path.basename(os.path.realpath(chrome))):
        if name.lower() == "git" or name.lower().startswith("git-"):
            raise ValueError("the browser {} is git (the file name {!r}); only a browser is launched".format(
                chrome, name))
    if str(Path(os.path.dirname(chrome)) / "google-chrome") != chrome:
        raise ValueError("the browser {} is not a file named google-chrome given by its normalized "
                         "path".format(chrome))
    if not os.path.isfile(chrome) or not os.access(chrome, os.X_OK):
        raise ValueError("{} is not an executable".format(chrome))


def _launch_browser(chrome, profile, shot, uri):
    """Run the one browser render render() asks for. The helper takes only the render inputs and builds the
    argv it launches itself, in a list display: the program, which is chrome's directory joined with the
    literal google-chrome (_refuse_program() refused chrome unless it is exactly that join, so the program
    is chrome, and the maintenance-pin scan resolves the join as a program that is not git), RENDER_FLAGS,
    then the three per-run paths. Before building it, it raises ValueError unless every per-run path and
    every flag has type exactly str, so no subclass method takes part in building the argv. What
    render_command() returns is never launched: the helper only compares it with its own argv, after
    checking that it is a list whose type is exactly list and whose every element has type exactly str, so
    the comparison runs the equality of list and str and no method of the returned objects; a mismatch
    raises ValueError before any launch, which keeps the hashed renderer settings and the launch in step.
    So a later change to render_command() cannot launch another argv here (self-test case
    launch_browser_refuses_other_argv)."""
    _refuse_program(chrome)
    program = str(Path(os.path.dirname(chrome)) / "google-chrome")
    flags = tuple(RENDER_FLAGS)
    if any(type(arg) is not str for arg in (profile, shot, uri, *flags)):
        raise ValueError("a per-run path or a render flag is not a plain str (its type is not exactly str); "
                         "nothing was launched")
    command = [program, *flags, "--user-data-dir=" + profile, "--screenshot=" + shot, uri]
    given = render_command(chrome, profile, shot, uri)
    if type(given) is not list or any(type(arg) is not str for arg in given) or given != command:
        raise ValueError("render_command() did not give the browser render argv for {}; nothing was "
                         "launched".format(chrome))
    return subprocess.run(command, check=False, capture_output=True, timeout=120)


def render(source, chrome=CHROME):
    """(PNG bytes, None) for one composition, or (None, the reason it is refused)."""
    with tempfile.TemporaryDirectory(prefix="og-card-") as scratch:
        shot = Path(scratch) / "card.png"
        try:
            result = _launch_browser(chrome, str(Path(scratch) / "profile"), str(shot), source.as_uri())
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            return None, "cannot run {} ({})".format(chrome, exc)
        if result.returncode != 0:
            return None, "{} exited {} rendering {}".format(chrome, result.returncode, source.name)
        try:
            data = shot.read_bytes()
        except OSError as exc:
            return None, "no screenshot from {} ({})".format(chrome, exc)
    size = png_size(data)
    if size != (WIDTH, HEIGHT):
        return None, "{} rendered at {}, not {}x{}".format(source.name, size, WIDTH, HEIGHT)
    if len(data) >= MAX_BYTES:
        return None, "{} rendered to {} bytes, not below {}".format(source.name, len(data), MAX_BYTES)
    return data, None


def _write_atomic(path, data):
    os.makedirs(path.parent, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def render_all(root=ROOT, cards=CARDS, chrome=CHROME):
    """Render every card, then write the cards and the record; nothing is written unless every card passes."""
    try:
        _refuse_program(chrome)
    except ValueError as exc:
        print("error: {}; nothing rendered".format(exc), file=sys.stderr)
        return 2
    rows, rendered, code = {}, [], 0
    for composition, target in cards:
        try:
            inputs = input_digest(root, composition, chrome)
        except (ValueError, OSError) as exc:
            print("error: {}; nothing written".format(exc), file=sys.stderr)
            return 2
        data, error = render(root / COMPOSITIONS / composition, chrome)
        if error:
            print("error: {}".format(error), file=sys.stderr)
            code = 1
            continue
        rendered.append((target, data))
        rows[target] = (inputs, hashlib.sha256(data).hexdigest())
    if code:
        print("error: a card was refused; no card and no record written", file=sys.stderr)
        return code
    for target, data in rendered:
        _write_atomic(root / target, data)
        print("wrote {} ({} bytes)".format(target, len(data)))
    _write_atomic(root / RECORD, format_record(rows, cards).encode("utf-8"))
    print("wrote {}".format(RECORD))
    return 0


def main(argv=None, root=None, chrome=None, cards=None):
    if argv is None:
        argv = sys.argv[1:]
    root = ROOT if root is None else root
    chrome = CHROME if chrome is None else chrome
    cards = CARDS if cards is None else cards
    if argv == ["--self-test"]:
        return self_test()
    if argv == ["--check"]:
        return check(root, cards, chrome)
    if argv:
        print("error: unrecognized arguments {!r}; fail closed".format(argv), file=sys.stderr)
        return 2
    return render_all(root, cards, chrome)


# The self-test: fixture trees in a temporary directory, and a stub browser that writes a chosen PNG to its
# --screenshot= path and exits with a chosen status.
_FIXTURE_CARDS = (("x-og.html", "site/out/x-og.png"),)
_FIXTURE_TARGET = "site/out/x-og.png"
_FIXTURE_FILES = {
    "tools/og-cards/x-og.html": ('<!doctype html>\n<link rel="stylesheet" href="../../site/a/fonts.css">\n'
                                 '<link rel="stylesheet" href="card.css">\n'
                                 '<img src="../../site/a/logo.svg" alt="">\n'),
    "tools/og-cards/card.css": "body { color: red; }\n",
    "site/a/fonts.css": '@font-face { src: url("fonts/f.woff2") format("woff2"); }\n',
    "site/a/fonts/f.woff2": "woff2 bytes\n",
    "site/a/logo.svg": "<svg xmlns=\"http://www.w3.org/2000/svg\"/>\n",
}


def _png(width, height, total=None):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IEND", b""))
    return data + b"\0" * ((total or 64) - len(data))


def _fixture(base, name, card=None, chrome=CHROME):
    """A clean fixture tree: its inputs, a card, and a record row that matches both (hashed with chrome)."""
    root = Path(base) / name / "repo"
    for rel, text in _FIXTURE_FILES.items():
        path = root / rel
        os.makedirs(path.parent, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    card = _png(WIDTH, HEIGHT) if card is None else card
    _seed(root, card, chrome)
    return root


def _seed(root, card, chrome=CHROME):
    path = root / _FIXTURE_TARGET
    os.makedirs(path.parent, exist_ok=True)
    path.write_bytes(card)
    rows = {_FIXTURE_TARGET: (input_digest(root, "x-og.html", chrome), hashlib.sha256(card).hexdigest())}
    (root / RECORD).write_text(format_record(rows, _FIXTURE_CARDS), encoding="utf-8")


def _fake_chrome(directory, payload, status):
    directory = Path(directory)
    os.makedirs(directory, exist_ok=True)
    (directory / "payload.png").write_bytes(payload)
    script = directory / "google-chrome"
    script.write_text(
        "#!{} -I\nimport json, sys\nwith open({!r}, 'w') as record:\n    json.dump(sys.argv, record)\n"
        "for arg in sys.argv[1:]:\n    if arg.startswith('--screenshot='):\n"
        "        with open({!r}, 'rb') as source, open(arg[13:], 'wb') as shot:\n"
        "            shot.write(source.read())\nsys.exit({})\n".format(
            sys.executable, str(directory / "argv.json"), str(directory / "payload.png"), status),
        encoding="utf-8")
    os.chmod(script, 0o755)
    return str(script)


def _run(function, *args, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = function(*args, **kwargs)
    return code, out.getvalue() + err.getvalue()


def _state(root):
    return (root / _FIXTURE_TARGET).read_bytes(), (root / RECORD).read_bytes()


def self_test():
    if sys.flags.optimize:
        print("error: the self-test asserts with assert, which -O removes; cannot evaluate", file=sys.stderr)
        return 2
    cases = []

    def case(function):
        cases.append(function)
        return function

    @case
    def png_size_non_png_none(base):
        # An IHDR at the PNG offsets behind another signature: only the signature test refuses it.
        assert png_size(b"GIF89a" + b"\0" * 6 + b"IHDR" + struct.pack(">II", WIDTH, HEIGHT)) is None

    @case
    def png_size_ihdr_order(base):
        assert png_size(_png(1200, 627)) == (1200, 627), png_size(_png(1200, 627))

    @case
    def check_clean_pass(base):
        code, text = _run(check, _fixture(base, "clean"), _FIXTURE_CARDS)
        assert code == 0, (code, text)

    @case
    def check_target_missing(base):
        root = _fixture(base, "missing")
        (root / _FIXTURE_TARGET).unlink()
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 1 and "is missing" in text, (code, text)

    @case
    def check_target_symlink(base):
        root = _fixture(base, "symlink")
        real = root / "site" / "out" / "real.png"
        os.replace(root / _FIXTURE_TARGET, real)
        os.symlink("real.png", root / _FIXTURE_TARGET)
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 2 and "symbolic link" in text, (code, text)

    @case
    def check_wrong_size_1199(base):
        code, text = _run(check, _fixture(base, "w1199", _png(1199, HEIGHT)), _FIXTURE_CARDS)
        assert code == 1 and "not a 1200x627 PNG" in text, (code, text)

    @case
    def check_wrong_size_1201(base):
        code, text = _run(check, _fixture(base, "w1201", _png(1201, HEIGHT)), _FIXTURE_CARDS)
        assert code == 1 and "not a 1200x627 PNG" in text, (code, text)

    @case
    def check_at_1mib(base):
        code, text = _run(check, _fixture(base, "big", _png(WIDTH, HEIGHT, MAX_BYTES)), _FIXTURE_CARDS)
        assert code == 1 and "not below" in text, (code, text)

    @case
    def check_below_1mib_pass(base):
        code, text = _run(check, _fixture(base, "under", _png(WIDTH, HEIGHT, MAX_BYTES - 1)), _FIXTURE_CARDS)
        assert code == 0, (code, text)

    @case
    def check_target_byte_tamper(base):
        root = _fixture(base, "tamper")
        path = root / _FIXTURE_TARGET
        data = path.read_bytes()
        path.write_bytes(data[:-1] + b"\x01")
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 1 and "differs from the card" in text, (code, text)

    @case
    def check_css_byte_changed(base):
        root = _fixture(base, "css")
        (root / "tools/og-cards/card.css").write_text("body { color: blue; }\n", encoding="utf-8")
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 1 and "is stale" in text and REGENERATE in text, (code, text)

    @case
    def closure_img_src_included(base):
        root = _fixture(base, "img")
        (root / "site/a/logo.svg").write_text("<svg/>\n", encoding="utf-8")
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 1 and "is stale" in text, (code, text)

    @case
    def closure_css_url_included(base):
        root = _fixture(base, "font")
        (root / "site/a/fonts/f.woff2").write_text("other woff2 bytes\n", encoding="utf-8")
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 1 and "is stale" in text, (code, text)

    @case
    def closure_remote_url(base):
        root = _fixture(base, "remote")
        (root / "site/a/fonts.css").write_text('@import "https://example.com/x.css";\n', encoding="utf-8")
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 2 and "remote or scheme URL" in text, (code, text)

    @case
    def closure_escape(base):
        root = _fixture(base, "escape")
        (root.parent / "outside.css").write_text("body { }\n", encoding="utf-8")
        (root / "tools/og-cards/card.css").write_text('@import "../../../outside.css";\n', encoding="utf-8")
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 2 and "leaves the repository" in text, (code, text)

    @case
    def closure_missing_ref(base):
        root = _fixture(base, "absent")
        (root / "site/a/logo.svg").unlink()
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 2 and "is missing" in text, (code, text)

    @case
    def record_malformed(base):
        good = (_fixture(base, "good") / RECORD).read_text(encoding="utf-8")
        for number, text in enumerate((good.replace(" ", "  ", 1), good[:-1], good.replace("\n", "\r\n"),
                                       good.upper(), good + "\n", "")):
            root = _fixture(base, "malformed{}".format(number))
            (root / RECORD).write_bytes(text.encode("utf-8"))
            code, out = _run(check, root, _FIXTURE_CARDS)
            assert code == 2, (number, code, out)

    @case
    def record_missing_row(base):
        root = _fixture(base, "norow")
        (root / RECORD).write_text("{} {} site/out/other.png\n".format("0" * 64, "0" * 64), encoding="utf-8")
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 1 and "has no row" in text, (code, text)

    @case
    def record_extra_row(base):
        root = _fixture(base, "extra")
        with open(root / RECORD, "a", encoding="utf-8") as stream:
            stream.write("{} {} site/out/other.png\n".format("0" * 64, "0" * 64))
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 1 and "which is not a card" in text, (code, text)

    @case
    def render_fake_ok(base):
        root = _fixture(base, "render-ok")
        card = _png(WIDTH, HEIGHT, 100)
        chrome = _fake_chrome(Path(base) / "render-ok" / "chrome", card, 0)
        code, text = _run(render_all, root, _FIXTURE_CARDS, chrome)
        assert code == 0, (code, text)
        assert (root / _FIXTURE_TARGET).read_bytes() == card
        want = "{} {} {}\n".format(input_digest(root, "x-og.html", chrome), hashlib.sha256(card).hexdigest(),
                                   _FIXTURE_TARGET)
        assert (root / RECORD).read_text(encoding="utf-8") == want, (root / RECORD).read_text(encoding="utf-8")
        code, text = _run(check, root, _FIXTURE_CARDS, chrome)
        assert code == 0, (code, text)

    @case
    def render_command_is_hashed(base):
        # The command the browser received, with its per-run paths put back to the placeholders, is exactly
        # the renderer settings the input sha256 holds.
        root = _fixture(base, "render-argv")
        directory = Path(base) / "render-argv" / "chrome"
        chrome = _fake_chrome(directory, _png(WIDTH, HEIGHT, 100), 0)
        code, text = _run(render_all, root, _FIXTURE_CARDS, chrome)
        assert code == 0, (code, text)
        with open(directory / "argv.json", encoding="utf-8") as stream:
            argv = json.load(stream)
        runs = {"--user-data-dir=": "<profile>", "--screenshot=": "<screenshot>"}
        seen = [next((prefix + runs[prefix] for prefix in runs if arg.startswith(prefix)), arg)
                for arg in argv[:-1]]
        assert argv[-1] == (root / COMPOSITIONS / "x-og.html").as_uri(), argv
        assert seen + ["<composition>"] == renderer_settings(chrome), (argv, renderer_settings(chrome))

    @case
    def check_renderer_flag_changed(base):
        # A renderer flag edited in this tool, with the card and the record kept, is stale.
        global RENDER_FLAGS
        root = _fixture(base, "flag")
        kept = RENDER_FLAGS
        RENDER_FLAGS = tuple(flag.replace("scale-factor=1", "scale-factor=2") for flag in kept)
        try:
            assert RENDER_FLAGS != kept
            code, text = _run(check, root, _FIXTURE_CARDS)
        finally:
            RENDER_FLAGS = kept
        assert code == 1 and "is stale" in text, (code, text)

    @case
    def check_renderer_path_changed(base):
        # Another browser command than the record was made with is stale.
        root = _fixture(base, "browser")
        code, text = _run(check, root, _FIXTURE_CARDS, CHROME + "-beta")
        assert code == 1 and "is stale" in text, (code, text)

    @case
    def check_record_missing(base):
        root = _fixture(base, "no-record")
        (root / RECORD).unlink()
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 2 and "is missing" in text and "cannot evaluate" in text, (code, text)

    @case
    def check_input_os_error(base):
        # An input path through a regular file: lstat raises NotADirectoryError, an OSError, not a ValueError.
        root = _fixture(base, "input-oserror")
        (root / "tools/og-cards/card.css").write_text('@import "card.css/x.css";\n', encoding="utf-8")
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 2 and "cannot evaluate" in text, (code, text)

    @case
    def check_target_os_error(base):
        # The card's directory replaced by a regular file: lstat of the card raises NotADirectoryError.
        root = _fixture(base, "target-oserror")
        (root / _FIXTURE_TARGET).unlink()
        (root / "site/out").rmdir()
        (root / "site/out").write_bytes(b"not a directory\n")
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 2 and "cannot evaluate" in text, (code, text)

    @case
    def closure_svg_load_refused(base):
        root = _fixture(base, "svg-load")
        svg = '<svg xmlns="http://www.w3.org/2000/svg"><image href="p.png"/></svg>\n'
        (root / "site/a/logo.svg").write_text(svg, encoding="utf-8")
        code, text = _run(check, root, _FIXTURE_CARDS)
        assert code == 2 and "SVG input" in text, (code, text)

    @case
    def closure_css_image_set_refused(base):
        # image-set() names a file by a bare string, outside url(); the walk refuses it rather than miss it,
        # in a CSS input, in inline CSS of the composition and in an SVG input.
        page = _FIXTURE_FILES["tools/og-cards/x-og.html"]
        svg = '<svg xmlns="http://www.w3.org/2000/svg" style="fill: image-set(\'p.png\' 1x)"/>\n'
        edits = (("tools/og-cards/card.css", 'body { background: image-set("p.png" 1x); }\n', "image-set"),
                 ("tools/og-cards/card.css", "body { background: -WEBKIT-Image-Set('p.png' 2x); }\n", "image-set"),
                 ("tools/og-cards/x-og.html", page + '<div style="background: image-set(\'p.png\' 1x)"></div>\n',
                  "image-set"),
                 ("site/a/logo.svg", svg, "SVG input"))
        for number, (rel, text, want) in enumerate(edits):
            root = _fixture(base, "image-set{}".format(number))
            (root / rel).write_text(text, encoding="utf-8")
            code, out = _run(check, root, _FIXTURE_CARDS)
            assert code == 2 and want in out and "cannot evaluate" in out, (number, code, out)

    @case
    def render_fake_wrong_size(base):
        root = _fixture(base, "render-size")
        before = _state(root)
        chrome = _fake_chrome(Path(base) / "render-size" / "chrome", _png(WIDTH, HEIGHT + 1), 0)
        code, text = _run(render_all, root, _FIXTURE_CARDS, chrome)
        assert code == 1 and "rendered at" in text, (code, text)
        assert _state(root) == before, "a refused render changed the card or the record"

    @case
    def render_fake_exit_nonzero(base):
        root = _fixture(base, "render-exit")
        before = _state(root)
        chrome = _fake_chrome(Path(base) / "render-exit" / "chrome", _png(WIDTH, HEIGHT, 100), 3)
        code, text = _run(render_all, root, _FIXTURE_CARDS, chrome)
        assert code == 1 and "exited 3" in text, (code, text)
        assert _state(root) == before, "a failed browser changed the card or the record"

    @case
    def argv_unknown(base):
        root = _fixture(base, "argv-unknown")
        chrome = _fake_chrome(Path(base) / "argv-unknown" / "chrome", _png(WIDTH, HEIGHT, 100), 0)
        for argv in (["--bogus"], ["--check", "x"], ["--CHECK"]):
            code, text = _run(main, argv, root, chrome, _FIXTURE_CARDS)
            assert code == 2 and "unrecognized arguments" in text, (argv, code, text)

    @case
    def argv_two_modes(base):
        root = _fixture(base, "argv-two")
        chrome = _fake_chrome(Path(base) / "argv-two" / "chrome", _png(WIDTH, HEIGHT, 100), 0)
        for argv in (["--check", "--self-test"], ["--self-test", "--check"], ["--check", "--check"]):
            code, text = _run(main, argv, root, chrome, _FIXTURE_CARDS)
            assert code == 2 and "unrecognized arguments" in text, (argv, code, text)

    @case
    def check_no_chrome(base):
        missing = str(Path(base) / "no-such-chrome")
        root = _fixture(base, "no-chrome", chrome=missing)
        code, text = _run(main, ["--check"], root, missing, _FIXTURE_CARDS)
        assert code == 0, (code, text)

    @case
    def launch_browser_refuses_git(base):
        # The helper takes only the render inputs, so it runs no argv a caller builds, and before any launch it
        # refuses a program that is git by its name, by the name a link resolves to, or as a git-<name> file,
        # and one that is not an absolute path to an executable file. Each refused program is a copy of the
        # stub browser, which records its argv when it runs: no argv.json means nothing ran. Red on the code
        # whose helper took a whole argv, which ran any program it was given.
        directory = Path(base) / "refuse-git"
        stub = _fake_chrome(directory, _png(WIDTH, HEIGHT, 100), 0)
        body = Path(stub).read_bytes()
        for name in ("git", "GIT", "git-commit"):
            (directory / name).write_bytes(body)
            os.chmod(directory / name, 0o755)
        os.symlink("git", directory / "browser-link")
        (directory / "not-executable").write_bytes(body)
        os.chmod(directory / "not-executable", 0o644)
        record = directory / "argv.json"
        paths = (str(directory / "profile"), str(directory / "shot.png"), "file:///card.html")
        for program in (str(directory / "git"), str(directory / "GIT"), str(directory / "git-commit"),
                        str(directory / "browser-link"), "git", os.path.relpath(stub),
                        str(directory / "not-executable"), str(directory / "missing")):
            try:
                result = _launch_browser(program, *paths)
            except ValueError:
                pass
            else:
                raise AssertionError("ran {} (exit {})".format(program, result.returncode))
            assert not record.exists(), program
        # Control: the stub under its own name runs, with the argv the helper built.
        result = _launch_browser(stub, *paths)
        assert result.returncode == 0, result
        with open(record, encoding="utf-8") as stream:
            argv = json.load(stream)
        assert argv[1:] == render_command(stub, *paths)[1:], argv

    @case
    def render_refuses_git(base):
        # render_all() with a git program refuses before any launch (exit 2) and writes nothing. Red on the
        # code that checked only that the program is executable, which ran this stub and wrote its card.
        root = _fixture(base, "render-git")
        before = _state(root)
        directory = Path(base) / "render-git" / "chrome"
        stub = _fake_chrome(directory, _png(WIDTH, HEIGHT, 100), 0)
        git = directory / "git"
        git.write_bytes(Path(stub).read_bytes())
        os.chmod(git, 0o755)
        code, text = _run(render_all, root, _FIXTURE_CARDS, str(git))
        assert code == 2 and "is git" in text and "nothing rendered" in text, (code, text)
        assert not (directory / "argv.json").exists(), "the git program ran"
        assert _state(root) == before, "a refused program changed the card or the record"

    @case
    def launch_browser_refuses_other_argv(base):
        # The helper launches only the argv it builds itself, and before the launch it refuses unless what
        # render_command() returns is a list of type exactly list whose elements have type exactly str and
        # whose value is that argv: the program _refuse_program() passed, then RENDER_FLAGS, then the three
        # per-run paths, and nothing else. Each stand-in render_command() below returns another argv whose
        # head is a stub browser, or a copy of one named git, which records its argv when it runs: no
        # argv.json means nothing ran. Red on the code whose helper launched whatever render_command()
        # returned. The two element stand-ins are red on the code that compared with == and then launched
        # the returned list: there the elements' own __eq__ decided the check, and the git-named copy ran.
        global render_command
        directory = Path(base) / "refuse-argv"
        stub = _fake_chrome(directory, _png(WIDTH, HEIGHT, 100), 0)
        other = _fake_chrome(Path(base) / "refuse-argv-other", _png(WIDTH, HEIGHT, 100), 0)
        git_directory = Path(base) / "refuse-argv-git"
        git = git_directory / "git"
        git.write_bytes(Path(_fake_chrome(git_directory, _png(WIDTH, HEIGHT, 100), 0)).read_bytes())
        os.chmod(git, 0o755)
        git = str(git)
        records = (directory / "argv.json", Path(base) / "refuse-argv-other" / "argv.json",
                   git_directory / "argv.json")
        paths = (str(directory / "profile"), str(directory / "shot.png"), "file:///card.html")
        kept = render_command
        git_argv = [git, "commit", "--allow-empty", "-m", "x"]

        class _EqualsAnything(list):
            def __eq__(self, that):
                return True

            def __ne__(self, that):
                return False

        class _StrEqualsAnything(str):
            __hash__ = str.__hash__

            def __eq__(self, that):
                return True

            def __ne__(self, that):
                return False

        def elements_equal_anything(chrome, profile, shot, uri):
            # A plain list of the render argv's length whose elements are str subclasses that equal
            # anything; its value is a git commit, padded to that length.
            size = len(kept(chrome, profile, shot, uri))
            return [_StrEqualsAnything(arg) for arg in git_argv + ["--quiet"] * (size - len(git_argv))]

        def element_rewrites_list(chrome, profile, shot, uri):
            # The genuine render argv, but its last element is a str subclass that, when compared, rewrites
            # the list's first entries in place into a git commit (the length stays the same).
            argv = kept(chrome, profile, shot, uri)

            class _Rewrites(str):
                __hash__ = str.__hash__

                def __eq__(self, that):
                    argv[:len(git_argv)] = git_argv
                    return str.__eq__(self, that)

                def __ne__(self, that):
                    return not self.__eq__(that)

            argv[-1] = _Rewrites(argv[-1])
            return argv

        stand_ins = (
            ("git-shaped flags", lambda chrome, profile, shot, uri: [chrome, "commit", "--allow-empty", "-m", "x"]),
            ("another head", lambda chrome, profile, shot, uri: kept(other, profile, shot, uri)),
            ("an added flag",
             lambda chrome, profile, shot, uri: kept(chrome, profile, shot, uri) + ["--remote-debugging-port=9222"]),
            ("a dropped flag", lambda chrome, profile, shot, uri: [chrome, *RENDER_FLAGS[1:], "--user-data-dir="
                                                                   + profile, "--screenshot=" + shot, uri]),
            ("a list that equals anything",
             lambda chrome, profile, shot, uri: _EqualsAnything([chrome, "commit", "--allow-empty", "-m", "x"])),
            ("elements that equal anything", elements_equal_anything),
            ("an element that rewrites the list when compared", element_rewrites_list),
        )
        try:
            for label, stand_in in stand_ins:
                render_command = stand_in
                try:
                    result = _launch_browser(stub, *paths)
                except ValueError:
                    pass
                else:
                    raise AssertionError("{}: launched {} (exit {})".format(
                        label, [str(record.parent) for record in records if record.exists()], result.returncode))
                assert not any(record.exists() for record in records), label
        finally:
            render_command = kept
        # Control: with the real render_command(), the helper's own argv runs.
        result = _launch_browser(stub, *paths)
        assert result.returncode == 0, result
        with open(records[0], encoding="utf-8") as stream:
            argv = json.load(stream)
        assert argv[1:] == render_command(stub, *paths)[1:], argv

    @case
    def launch_browser_refuses_str_subclass_input(base):
        # The helper builds its argv from its inputs only after it has checked that the program and each
        # per-run path have type exactly str, so no subclass method can answer _refuse_program() or change
        # what the argv's + builds. A program that is a str subclass, even one with no method of its own,
        # and a profile path whose __radd__ swaps "--user-data-dir=" + profile for another flag are each
        # refused before any launch: no argv.json means nothing ran. Red on the code whose
        # _refuse_program() accepted any str instance and whose check built its comparison argv with the
        # same +, so it ran the stub with the swapped flag.
        directory = Path(base) / "refuse-subclass"
        stub = _fake_chrome(directory, _png(WIDTH, HEIGHT, 100), 0)
        record = directory / "argv.json"
        paths = (str(directory / "profile"), str(directory / "shot.png"), "file:///card.html")

        class _PlainSubclass(str):
            pass

        class _SwapsFlag(str):
            def __radd__(self, that):
                return "--remote-debugging-port=9222"

        attempts = (("a str subclass program", (_PlainSubclass(stub),) + paths),
                    ("a profile path that swaps its flag", (stub, _SwapsFlag(paths[0])) + paths[1:]))
        for label, arguments in attempts:
            try:
                result = _launch_browser(*arguments)
            except ValueError:
                pass
            else:
                raise AssertionError("{}: ran {} (exit {})".format(label, stub, result.returncode))
            assert not record.exists(), label
        # Control: the same inputs as plain str run.
        result = _launch_browser(stub, *paths)
        assert result.returncode == 0, result

    @case
    def launch_browser_refuses_other_name(base):
        # The helper launches chrome's directory joined with the literal google-chrome, the form the
        # maintenance-pin scan resolves as a program that is not git, so before any launch it refuses a
        # program that is not exactly that join: a file with another name, or a google-chrome path that is
        # not normalized. Each refused program is a copy of the stub browser, or the stub itself, which
        # records its argv when it runs: no argv.json means nothing ran. render_all() refuses the same way
        # (exit 2) and writes nothing. Red on the code whose helper launched its parameter chrome under any
        # name, which ran each of these.
        directory = Path(base) / "refuse-name"
        stub = _fake_chrome(directory, _png(WIDTH, HEIGHT, 100), 0)
        body = Path(stub).read_bytes()
        for name in ("chromium", "google-chrome-stable"):
            (directory / name).write_bytes(body)
            os.chmod(directory / name, 0o755)
        record = directory / "argv.json"
        paths = (str(directory / "profile"), str(directory / "shot.png"), "file:///card.html")
        for program in (str(directory / "chromium"), str(directory / "google-chrome-stable"),
                        str(directory) + "/./google-chrome", str(directory) + "//google-chrome"):
            try:
                result = _launch_browser(program, *paths)
            except ValueError as exc:
                assert "not a file named google-chrome" in str(exc), (program, exc)
            else:
                raise AssertionError("ran {} (exit {})".format(program, result.returncode))
            assert not record.exists(), program
        root = _fixture(base, "render-name")
        before = _state(root)
        code, text = _run(render_all, root, _FIXTURE_CARDS, str(directory / "chromium"))
        assert code == 2 and "not a file named google-chrome" in text and "nothing rendered" in text, (code, text)
        assert not record.exists(), "the renamed program ran"
        assert _state(root) == before, "a refused program changed the card or the record"
        # Control: the stub under the name google-chrome runs, and the program launched is chrome itself.
        result = _launch_browser(stub, *paths)
        assert result.returncode == 0, result
        with open(record, encoding="utf-8") as stream:
            argv = json.load(stream)
        assert argv == render_command(stub, *paths), argv

    failed = 0
    with tempfile.TemporaryDirectory(prefix="og-cards-selftest-") as base:
        for function in cases:
            name = function.__name__
            try:
                function(base)
            except Exception as exc:
                failed += 1
                print("FAIL: {}: {}: {}".format(name, type(exc).__name__, exc))
            else:
                print("ok: {}".format(name))
    if failed:
        print("render_og_cards.py self-test: {} of {} cases failed".format(failed, len(cases)))
        return 1
    print("render_og_cards.py self-test: all {} cases passed".format(len(cases)))
    return 0


# The child-status guard: an inline copy of the canonical guard in opf/tools/_child_status.py, which
# tools/check_child_status_coverage.py pins this copy to by AST. This script reads the exit status of
# the browser it launches, so under an ignored SIGCHLD it would read a failing render as a pass; it
# refuses at its entry line instead, before main() runs.
# The status the probe child exits with; any value other than 0 and the refusal exit would do.
_CHILD_STATUS_PROBE_CODE = 77


def _child_status_refusal():
    """None when this process can read a child's exit status, otherwise the reason it cannot."""
    import os
    import signal
    if not hasattr(signal, "SIGCHLD"):
        return None
    disposition = signal.getsignal(signal.SIGCHLD)
    if disposition is not signal.SIG_DFL:
        return ("SIGCHLD is ignored (SIG_IGN) in this process" if disposition is signal.SIG_IGN
                else "SIGCHLD is not at its default disposition in this process")
    if not hasattr(os, "fork"):
        return None
    try:
        pid = os.fork()
    except OSError as exc:
        return "the child-status probe could not fork ({})".format(type(exc).__name__)
    if pid == 0:
        os._exit(_CHILD_STATUS_PROBE_CODE)
    try:
        waited, status = os.waitpid(pid, 0)
    except ChildProcessError:
        return "the probe child was reaped before its exit status could be read (ECHILD)"
    except OSError as exc:
        return "the probe child's exit status could not be read ({})".format(type(exc).__name__)
    if waited != pid or os.waitstatus_to_exitcode(status) != _CHILD_STATUS_PROBE_CODE:
        return "a probe child that exited {} was read back as wait status {}".format(
            _CHILD_STATUS_PROBE_CODE, status)
    return None


def _child_status_refusal_exit(name):
    """0 when a child's exit status is observable; otherwise write the named refusal and exit 2 at once
    (os._exit, so no exit-time stream flush can replace the status)."""
    import os
    reason = _child_status_refusal()
    if reason is None:
        return 0
    try:
        sys.stderr.write("error: {} refuses to run: {}, so a failed child would read as a success. Nothing "
                         "was run (cannot evaluate). Start it from a parent that leaves SIGCHLD at "
                         "SIG_DFL.\n".format(name, reason))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)



if __name__ == "__main__":
    sys.exit(_child_status_refusal_exit("render_og_cards.py") or main())
