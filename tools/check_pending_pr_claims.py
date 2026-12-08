#!/usr/bin/env python3
"""Stale pending pull request claims in TODO.md (pending-pr-claims).

  check_pending_pr_claims.py --check-inputs   validate the format of TODO.md only; never reads any
                                              pull request state. Exit 0 valid, 2 cannot evaluate
  check_pending_pr_claims.py --all --live     validate the format, then read the lifecycle of every
                                              pull request a Status cell names. Exit 0 every one is
                                              open, 1 a finding, 2 cannot evaluate
  check_pending_pr_claims.py --self-test      fixture trees and a stub transport, never the network
  check_pending_pr_claims.py [--self-test] --execution-report ABS_PATH
  any other argument list is refused with exit 2 (no prefix matching, no ignored argument)

THE SURFACE. Only SURFACE (TODO.md at the repository root) is read: opened with O_NOFOLLOW and
O_NONBLOCK, required to be a regular file of at most MAX_BYTES bytes, decoded as strict UTF-8, and then
required to hold only printable ASCII (0x20 to 0x7E) and LF. A symbolic link in the last path
component, a FIFO, a directory, a missing file, an oversized file, a non-UTF-8 byte and any other
character (a tab, a CR, a no-break space, a zero-width character, a look-alike letter) are cannot
evaluate (exit 2), never a pass.

THE LINE FORMAT. The file is read as raw lines, one pass in line order, with no Markdown parser. A table
is the exact HEADER_ROW line, then at once the exact DELIMITER_ROW line, then rows until the first line
that does not start with "|". Each row must fully match ROW_RE (four cells, an upper-case ID) and its
Status cell must fully match STATUS_RE: Not started, Planned, Partly done, or
"In progress (#N)" with one or more numbers joined by ", #", each 1 to 9 digits with no leading zero.
A line starting with "|" anywhere else, a header without its delimiter, and a line not starting with
"|" that holds a "|" outside a backtick span (or an odd number of backticks with a "|") are cannot
evaluate.

THE MARKUP REFUSAL. A line holding "<", "~~", a run of three backticks, "&#" or a named character
reference (MARKUP_RE) is cannot evaluate wherever it sits, so an HTML comment, a processing
instruction, a raw-text element, a strike-through or a fence cannot hide or reshape a row.

THE TRIPWIRE. Outside a parsed Status cell, every "#" followed by a digit must sit in the exact history
form "closed pull request #N" (N 1 to 9 digits, no leading zero, not followed by a digit), and no
"pull/" followed by a digit (any case) may appear. Anything else is cannot evaluate, so a pull request
claim written in prose or in an Item cell is refused rather than silently unread. No cue words are used.

THE LIFECYCLE (--all --live only). The format is validated first, so a format exit 2 stops before any
lookup. The unique numbers are taken in first-seen order; more than _pr_state.MAX_PRS of them is exit 2
before any call. The repository comes from the checkout's origin remote (_pr_state.origin_repo), and
each state from _pr_state.read_states. MERGED or CLOSED is a finding naming the line, the row ID and the
number; UNKNOWN is cannot evaluate with its reason. Exit 2 outranks exit 1, and every finding line is
still printed. A file with no Status reference reads nothing and passes.

RESIDUALS (disclosed): only TODO.md is read; a claim written without "#" and a digit or "pull/" and a
digit (a number in words, say) is not seen; the history form is trusted, so "closed pull request #N"
followed by any wording passes; nothing runs --all --live on a schedule or in CI, so a stale claim is
found only when someone runs it; the repository is the origin remote's, with the residuals that
tools/_pr_state.py discloses (ambient GIT_ variables and url.<base>.insteadOf among them); a symbolic
link in a parent directory of TODO.md is followed; the Status vocabulary is fixed here, so a new Status
word written by the backlog generator fails this gate until the vocabulary is changed.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_pending_pr_claims.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import os
import re
import stat
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _pr_state  # noqa: E402  (the lifecycle reader)

ROOT = Path(__file__).resolve().parents[1]
SURFACE = "TODO.md"
MAX_BYTES = 65536
HEADER_ROW = "| ID | Status | Item | Tags |"
DELIMITER_ROW = "| --- | --- | --- | --- |"
ROW_RE = re.compile(r"\| ([A-Z0-9][A-Z0-9-]*) \| ([^|]*) \| ([^|]*) \| ([^|]*) \|", re.ASCII)
_NUMBER = r"#[1-9][0-9]{0,8}"
STATUS_RE = re.compile(r"Not started|Planned|Partly done|In progress \(({0}(?:, {0})*)\)".format(_NUMBER),
                       re.ASCII)
MARKUP_RE = re.compile(r"<|~~|```|&#|&[A-Za-z][A-Za-z0-9]*;", re.ASCII)
HISTORY_REF_RE = re.compile(r"closed pull request #[1-9][0-9]{0,8}(?![0-9])", re.ASCII)
STRAY_REF_RE = re.compile(r"#[0-9]|pull/[0-9]", re.ASCII | re.IGNORECASE)
# The modules this file may import (the self-test's structure check): no Markdown, HTML, TOML or JSON
# parser reads the surface.
ALLOWED_IMPORTS = frozenset(("sys", "os", "re", "stat", "pathlib", "_pr_state", "_selftest_exit_report",
                             "signal", "ast", "contextlib", "io", "tempfile"))


class CannotEvaluate(Exception):
    def __init__(self, line_no, reason):
        Exception.__init__(self, line_no, reason)
        self.line_no = line_no
        self.reason = reason


def read_surface(root):
    """The text of root/SURFACE, screened; CannotEvaluate on any failure."""
    path = os.path.join(str(root), SURFACE)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as exc:
        raise CannotEvaluate(0, "cannot open it without following a symbolic link ({})".format(
            type(exc).__name__))
    try:
        try:
            info = os.fstat(fd)
        except OSError as exc:
            raise CannotEvaluate(0, "cannot stat it ({})".format(type(exc).__name__))
        if not stat.S_ISREG(info.st_mode):
            raise CannotEvaluate(0, "it is not a regular file")
        chunks = []
        total = 0
        while total <= MAX_BYTES:
            try:
                chunk = os.read(fd, MAX_BYTES + 1 - total)
            except OSError as exc:
                raise CannotEvaluate(0, "cannot read it ({})".format(type(exc).__name__))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(fd)
    data = b"".join(chunks)
    if len(data) > MAX_BYTES:
        raise CannotEvaluate(0, "it is larger than {} bytes".format(MAX_BYTES))
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise CannotEvaluate(0, "it is not UTF-8")
    for line_no, line in enumerate(text.split("\n"), 1):
        for char in line:
            if not " " <= char <= "~":
                raise CannotEvaluate(line_no, "character U+{:04X} is not printable ASCII".format(ord(char)))
    return text


def prose_pipes_ok(line):
    """True when every "|" in a line that does not start with "|" sits inside a backtick span."""
    if "|" not in line:
        return True
    if line.count("`") % 2:
        return False
    in_code = False
    for char in line:
        if char == "`":
            in_code = not in_code
        elif char == "|" and not in_code:
            return False
    return True


def stray_references(line, status_span=None):
    """None, or the reason a pull request reference outside the Status cell is refused."""
    if status_span is not None:
        start, end = status_span
        line = line[:start] + " " * (end - start) + line[end:]
    line = HISTORY_REF_RE.sub(lambda match: " " * len(match.group(0)), line)
    if STRAY_REF_RE.search(line):
        return ("a pull request reference outside the Status field (only the form "
                "'closed pull request #N' is accepted there)")
    return None


def parse_status(cell):
    """The tuple of pull request numbers a Status cell names, or None when the cell is not in the
    vocabulary."""
    match = STATUS_RE.fullmatch(cell)
    if match is None:
        return None
    if match.group(1) is None:
        return ()
    return tuple(int(part[1:]) for part in match.group(1).split(", "))


def scan_lines(text, tripwire=True):
    """(row count, [(line number, row id, number), ...]) for the screened text; CannotEvaluate on the first
    line that breaks the format."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    rows = 0
    refs = []
    state = "prose"
    for line_no, line in enumerate(lines, 1):
        if MARKUP_RE.search(line):
            raise CannotEvaluate(line_no, "markup ('<', '~~', a fence, '&#' or a character reference)")
        if state == "after-header":
            if line != DELIMITER_ROW:
                raise CannotEvaluate(line_no, "the header row is not followed by the exact delimiter row")
            state = "table"
            continue
        if state == "table":
            match = ROW_RE.fullmatch(line)
            if match is not None:
                numbers = parse_status(match.group(2))
                if numbers is None:
                    raise CannotEvaluate(line_no, "row {}: the Status cell is not one of the accepted "
                                                  "forms".format(match.group(1)))
                if tripwire:
                    reason = stray_references(line, match.span(2))
                    if reason is not None:
                        raise CannotEvaluate(line_no, "row {}: {}".format(match.group(1), reason))
                rows += 1
                refs.extend((line_no, match.group(1), number) for number in numbers)
                continue
            if line.startswith("|"):
                raise CannotEvaluate(line_no, "a table line that is not a four-cell row")
            state = "prose"
        if line == HEADER_ROW:
            state = "after-header"
            continue
        if line.startswith("|"):
            raise CannotEvaluate(line_no, "a table line outside a header and delimiter sequence")
        if not prose_pipes_ok(line):
            raise CannotEvaluate(line_no, "a '|' outside a backtick span on a line that is not a row")
        if tripwire:
            reason = stray_references(line)
            if reason is not None:
                raise CannotEvaluate(line_no, reason)
    if state == "after-header":
        raise CannotEvaluate(len(lines), "the header row is not followed by the exact delimiter row")
    return rows, refs


def _cannot(error):
    where = SURFACE if not error.line_no else "{}:{}".format(SURFACE, error.line_no)
    print("CANNOT EVALUATE: {}: {}".format(where, error.reason))
    return 2


def check_inputs(root):
    """0 when the surface is well formed, 2 otherwise; reads no pull request state."""
    try:
        rows, refs = scan_lines(read_surface(root))
    except CannotEvaluate as error:
        return _cannot(error)
    print("PASS: {}: {} rows, {} pull request references; lifecycle not read (--check-inputs)".format(
        SURFACE, rows, len(refs)))
    return 0


def run_live(root, transport=None, git_runner=None):
    """0 when every referenced pull request is open, 1 a finding, 2 cannot evaluate."""
    try:
        rows, refs = scan_lines(read_surface(root))
    except CannotEvaluate as error:
        return _cannot(error)
    numbers = []
    for _line_no, _row_id, number in refs:
        if number not in numbers:
            numbers.append(number)
    if not numbers:
        print("PASS: {}: {} rows and no pull request reference; nothing was read".format(SURFACE, rows))
        return 0
    if len(numbers) > _pr_state.MAX_PRS:
        print("CANNOT EVALUATE: {}: {} pull requests are named, over the limit of {}; none was read".format(
            SURFACE, len(numbers), _pr_state.MAX_PRS))
        return 2
    if git_runner is None:
        repo, why = _pr_state.origin_repo(root)
    else:
        repo, why = _pr_state.origin_repo(root, git_runner)
    if repo is None:
        print("CANNOT EVALUATE: {}: {}".format(SURFACE, why))
        return 2
    states = _pr_state.read_states([(repo, number) for number in numbers], transport=transport)
    worst = 0
    for line_no, row_id, number in refs:
        state, reason, retrieved = states[(repo, number)]
        if state in (_pr_state.MERGED, _pr_state.CLOSED):
            print("FINDING: {}:{}: row {} claims #{} is under review, but it is {} in {} (read {})".format(
                SURFACE, line_no, row_id, number, state, repo, retrieved))
            worst = max(worst, 1)
        elif state != _pr_state.OPEN:
            print("CANNOT EVALUATE: {}:{}: row {} names #{} in {}: {}".format(
                SURFACE, line_no, row_id, number, repo, reason))
            worst = 2
    if worst == 0:
        print("PASS: {}: {} rows; {} pull requests named, each open in {}".format(
            SURFACE, rows, len(numbers), repo))
    return worst


# ---------------------------------------------------------------------------------------------- self-test

# The registered execution-suite identity (tools/selftest_checks.toml) and the executed-check-id record
# the check() helper appends to; the execution gate reconciles the report against the registry.
SUITE_ID = "pending-pr-claims-selftest"
EXECUTED = []
FAILURES = []


def check(name, ok, detail=""):
    if name in EXECUTED:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name), file=sys.stderr)
        sys.exit(2)
    EXECUTED.append(name)
    if not ok:
        FAILURES.append("{}: {!r}".format(name, detail))


F0_HEAD = "# T\n" + HEADER_ROW + "\n" + DELIMITER_ROW + "\n"
F0 = F0_HEAD + "| A-1 | In progress (#17) | x | `[public]` |\n"


def _pr_json(number, state, merged_at, full_name="o/r"):
    merged = "null" if merged_at is None else '"{}"'.format(merged_at)
    return ('{{"number": {0}, "base": {{"repo": {{"full_name": "{1}"}}}}, "html_url": '
            '"https://github.com/o/r/pull/{0}", "state": "{2}", "merged_at": {3}}}'.format(
                number, full_name, state, merged)).encode("ascii")


OPEN_PR = "open"
MERGED_PR = "merged"
CLOSED_PR = "closed"


def _response(kind, number):
    if kind == OPEN_PR:
        return 0, _pr_json(number, "open", None), b""
    if kind == MERGED_PR:
        return 0, _pr_json(number, "closed", "2026-01-02T03:04:05Z"), b""
    if kind == CLOSED_PR:
        return 0, _pr_json(number, "closed", None), b""
    return kind


class StubTransport:
    """A transport callable: answers from a table (number to a kind or a (code, out, err) triple, or an
    exception to raise), with a default for numbers not in it, and counts its calls."""

    def __init__(self, table=None, default=OPEN_PR):
        self.table = dict(table or {})
        self.default = default
        self.calls = 0

    def __call__(self, repo, number, timeout):
        self.calls += 1
        answer = self.table.get(number, self.default)
        if isinstance(answer, BaseException):
            raise answer
        return _response(answer, number)


def _git_ok(root):
    return 0, b"https://github.com/o/r\n"


def _git_missing(root):
    return 2, b""


def _quiet(fn, *args, **kwargs):
    """(fn's return value, its captured stdout and stderr)."""
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        result = fn(*args, **kwargs)
    return result, out.getvalue()


class _Fixture:
    """A temporary root holding one TODO.md."""

    def __init__(self):
        import tempfile
        self._dir = tempfile.TemporaryDirectory()
        self.root = self._dir.name

    def write(self, content):
        data = content.encode("utf-8") if isinstance(content, str) else content
        Path(self.root, SURFACE).write_bytes(data)
        return self.root

    def close(self):
        self._dir.cleanup()


def _inputs(content):
    fixture = _Fixture()
    try:
        return _quiet(check_inputs, fixture.write(content))
    finally:
        fixture.close()


def _live(content, table=None, default=OPEN_PR, git_runner=_git_ok):
    """(exit, output, transport calls) of run_live over a fixture holding content."""
    fixture = _Fixture()
    stub = StubTransport(table, default)
    try:
        code, out = _quiet(run_live, fixture.write(content), stub, git_runner)
    finally:
        fixture.close()
    return code, out, stub.calls


def _row(status, item="x"):
    return F0_HEAD + "| A-1 | {} | {} | `[public]` |\n".format(status, item)


def _cannot_both(content):
    """True when --check-inputs and --all --live both exit 2 and the live run makes no call."""
    code_in, _out = _inputs(content)
    code_live, _out, calls = _live(content, default=MERGED_PR)
    return code_in == 2 and code_live == 2 and calls == 0, (code_in, code_live, calls)


def _no_tripwire(content):
    """The --check-inputs exit for content with the tripwire switched off."""
    try:
        scan_lines(content, tripwire=False)
    except CannotEvaluate:
        return 2
    return 0


def _states():
    code, out, calls = _live(F0, {17: MERGED_PR})
    check("state/merged", code == 1 and "{}:4".format(SURFACE) in out and "A-1" in out and "#17" in out
          and "MERGED" in out and calls == 1, (code, out, calls))
    code, out, calls = _live(F0, {17: CLOSED_PR})
    check("state/closed", code == 1 and "CLOSED" in out and "#17" in out, (code, out))
    code, out, calls = _live(F0, {17: OPEN_PR})
    check("state/open", code == 0 and "FINDING" not in out and calls == 1, (code, out, calls))
    # gh missing: the real transport with a search path holding no gh.
    import tempfile
    with tempfile.TemporaryDirectory() as empty:
        fixture = _Fixture()
        try:
            code, out = _quiet(run_live, fixture.write(F0), _pr_state.GhTransport(search_path=empty), _git_ok)
        finally:
            fixture.close()
    check("state/unknown-gh-missing", code == 2 and "could not be launched" in out, (code, out))
    code, out, _calls = _live(F0, {17: (1, b"", b"gh: Not Found (HTTP 404)")})
    check("state/unknown-404", code == 2 and "HTTP 404" in out, (code, out))
    timeout = _pr_state.subprocess.TimeoutExpired(cmd="gh", timeout=1)
    code, out, calls = _live(F0, {17: timeout})
    check("state/unknown-timeouts", code == 2 and "timed out" in out and calls == 2, (code, out, calls))
    code, out, _calls = _live(F0, {17: (0, b"{not json", b"")})
    check("state/unknown-malformed-json", code == 2 and "not one JSON object" in out, (code, out))
    code, out, _calls = _live(F0, {17: (0, _pr_json(17, "open", None, full_name="x/y"), b"")})
    check("state/unknown-wrong-base", code == 2 and "base repository" in out, (code, out))
    code, out, _calls = _live(F0, {17: (0, _pr_json(18, "open", None), b"")})
    check("state/unknown-wrong-number", code == 2 and "is not the requested 17" in out, (code, out))
    code, out, _calls = _live(_row("In progress (#17, #18)"), {17: OPEN_PR, 18: MERGED_PR})
    check("member/one-stale", code == 1 and "#18" in out and "#17" not in out, (code, out))
    code, out, _calls = _live(_row("In progress (#17, #18)"), {17: MERGED_PR, 18: (1, b"", b"HTTP 404")})
    check("exit/precedence", code == 2 and "FINDING" in out and "#17" in out, (code, out))
    code, out, calls = _live(F0, {17: MERGED_PR}, git_runner=_git_missing)
    check("origin/missing", code == 2 and calls == 0 and "no origin remote" in out, (code, out, calls))


def _status_grammar():
    ok, got = _cannot_both(_row("in progress (#17)"))
    check("status/grammar-lowercase", ok, got)
    ok, got = _cannot_both(_row("In progress #17"))
    check("status/grammar-no-parens", ok, got)
    ok, got = _cannot_both(_row("In progress (o/r#17)"))
    check("status/grammar-qualified", ok, got)
    ok, got = _cannot_both(_row("In progress (#017)"))
    check("status/grammar-leading-zero", ok, got)
    ok, got = _cannot_both(_row("In progress (#17,#18)"))
    check("status/grammar-no-space", ok, got)
    ok, got = _cannot_both(_row("In progress ()"))
    check("status/grammar-empty", ok, got)
    ok, got = _cannot_both(_row("In progress (#1234567890)"))
    check("status/grammar-too-long", ok, got)
    ok, got = _cannot_both(_row("Done"))
    check("status/grammar-done", ok, got)
    ok, got = _cannot_both(_row("In progress (#17) "))
    check("status/grammar-trailing-space", ok, got)
    ok, got = _cannot_both(_row("In progress (#17) <?x >"))
    check("status/markup-pi", ok, got)
    ok, got = _cannot_both(_row("In progress (&#35;17)"))
    check("status/markup-entity", ok, got)
    ok, got = _cannot_both(_row("Planned", "PR #​17 is pending"))
    check("ascii/zero-width", ok, got)
    ok, got = _cannot_both(_row("Іn progress (#17)"))
    check("ascii/cyrillic", ok, got)
    ok, got = _cannot_both(_row("Planned", "a b"))
    check("ascii/nbsp", ok, got)


def _markup_and_rows():
    pi = F0 + "\nIntro <?x > PR #17 is pending. ?>\n"
    ok, got = _cannot_both(pi)
    check("review/pi-hidden", ok, got)
    check("review/pi-hidden-sole-markup", _no_tripwire(pi) == 2, pi)
    attr = F0 + "\n<p title=\"x\">\nPR #17 is pending.\n</p>\n"
    ok, got = _cannot_both(attr)
    check("review/attr-paragraph", ok, got)
    xmp = ("<xmp>\n" + HEADER_ROW + "\n" + DELIMITER_ROW + "\n| A-2 | In progress (#18) | x | y |\n</xmp>\n"
           "~~" + "\n" + F0)
    ok, got = _cannot_both(xmp)
    check("review/xmp-strike", ok, got)
    check("review/xmp-sole-markup", _no_tripwire(xmp) == 2, xmp)
    style = F0 + "\n<style>\nPR #17 is pending.\n</style>\n"
    ok, got = _cannot_both(style)
    check("review/style", ok, got)
    hidden = "# T\n<!--\n" + HEADER_ROW + "\n" + DELIMITER_ROW + "\n| A-1 | In progress (#17) | x | y |\n-->\n"
    ok, got = _cannot_both(hidden)
    check("rows/hidden-comment", ok, got)
    fenced = "# T\n```\n" + HEADER_ROW + "\n" + DELIMITER_ROW + "\n| A-1 | In progress (#17) | x | y |\n```\n"
    ok, got = _cannot_both(fenced)
    check("rows/hidden-fence", ok, got)
    ok, got = _cannot_both(F0 + "\nX | In progress (#17) | a | b\n")
    check("rows/no-leading-pipe", ok, got)
    ok, got = _cannot_both(F0 + "\n  | A-1 | In progress (#17) | x | y |\n")
    check("rows/indented", ok, got)
    check("rows/no-leading-pipe-sole-prose-pipes", _no_tripwire(F0 + "\nX | Planned | a | b\n") == 2)
    code, _out = _inputs("# T\n| ID | State | Item | Tags |\n" + DELIMITER_ROW + "\n| A-1 | Planned | x | y |\n")
    check("header/wrong-name", code == 2, code)
    code, _out = _inputs("# T\n| ID | Status | Item | Tags | More |\n" + DELIMITER_ROW + "\n")
    check("header/fifth-column", code == 2, code)
    code, _out = _inputs("# T\n" + HEADER_ROW + "\n| A-1 | Planned | x | y |\n")
    check("header/missing-delimiter", code == 2, code)
    code, _out = _inputs("# T\n" + HEADER_ROW + "\n|---|---|---|---|\n| A-1 | Planned | x | y |\n")
    check("header/compact-delimiter", code == 2, code)
    code, _out = _inputs(F0 + "\n| A-2 | Planned | x | y |\n")
    check("header/row-without-header", code == 2, code)


def _bounds():
    table = HEADER_ROW + "\n" + DELIMITER_ROW + "\n| A-1 | In progress (#17) | x | y |\n"
    pad = MAX_BYTES - len("# T\n") - len("\n") - len(table)
    at = "# T\n" + "y" * pad + "\n" + table
    code, out = _inputs(at)
    check("bound/size-at", len(at.encode("ascii")) == MAX_BYTES and code == 0, (len(at), code, out))
    over = "# T\n" + "y" * (pad + 1) + "\n" + table
    code, out = _inputs(over)
    check("bound/size-over", len(over.encode("ascii")) == MAX_BYTES + 1 and code == 2, (len(over), code, out))
    fixture = _Fixture()
    try:
        real = Path(fixture.root, "real.md")
        real.write_text(F0, encoding="ascii")
        os.symlink(str(real), os.path.join(fixture.root, SURFACE))
        code, out = _quiet(check_inputs, fixture.root)
        check("bound/symlink", code == 2, (code, out))
    finally:
        fixture.close()
    fixture = _Fixture()
    try:
        os.mkfifo(os.path.join(fixture.root, SURFACE))
        code, out = _quiet(check_inputs, fixture.root)
        check("bound/fifo", code == 2 and "not a regular file" in out, (code, out))
    finally:
        fixture.close()
    fixture = _Fixture()
    try:
        os.mkdir(os.path.join(fixture.root, SURFACE))
        code, out = _quiet(check_inputs, fixture.root)
        check("bound/directory", code == 2, (code, out))
        code, out = _quiet(check_inputs, os.path.join(fixture.root, "absent"))
        check("bound/missing", code == 2, (code, out))
    finally:
        fixture.close()
    code, out = _inputs(F0.encode("ascii") + b"\xff\n")
    check("bound/not-utf8", code == 2 and "not UTF-8" in out, (code, out))
    over_limit = F0_HEAD + "".join("| A-{0} | In progress (#{0}) | x | y |\n".format(n) for n in range(1, 102))
    code, out, calls = _live(over_limit)
    check("limit/over-refuses-before-read", code == 2 and "100" in out and calls == 0, (code, out, calls))
    at_limit = F0_HEAD + "".join("| A-{0} | In progress (#{0}) | x | y |\n".format(n) for n in range(1, 101))
    code, out, calls = _live(at_limit)
    check("limit/at-reads", code == 0 and calls == 100, (code, out, calls))


def _tripwire():
    code, out = _inputs(F0 + "\nPR #17 is pending.\n")
    check("trip/prose-pending", code == 2 and "{}:6".format(SURFACE) in out
          and "outside the Status field" in out, (code, out))
    code, out = _inputs(_row("Planned", "waiting on #17"))
    check("trip/item-waiting", code == 2, (code, out))
    code, out = _inputs(_row("Planned", "see https://github.com/o/r/pull/17"))
    check("trip/item-pull-url", code == 2, (code, out))
    code, out = _inputs(_row("Not started", "an earlier attempt, closed pull request #0206, was not merged"))
    check("trip/history-leading-zero", code == 2, (code, out))
    history = ("| WAIT-UTIL-RULE | Not started | Hooks that enforce the rule on doing ready work while waiting "
               "for a result, a rule that already ships (starting over after the 1.1.1 release: an earlier "
               "attempt, closed pull request #206, was not merged) (H, L) | `[public]` `[corpus]` |\n")
    code, out = _inputs(F0_HEAD + history)
    check("trip/history-form-passes", code == 0, (code, out))


def _structure():
    import ast
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add((node.module or "").split(".")[0])
    check("structure/imports", names <= ALLOWED_IMPORTS
          and not names & {"html", "markdown", "marko", "tomllib", "json"}, sorted(names))


def _command_line():
    for_cli = []
    for argv in ([], ["--all"], ["--live"], ["--check-inputs", "--live"], ["--draft"], ["--staged"],
                 ["--check-input"], ["--self-test", "--bogus"]):
        for_cli.append(_quiet(main, argv)[0])
    check("cli/refused", for_cli == [2] * 8, for_cli)

    class CountingTransport:
        made = 0

        def __init__(self, search_path=None):
            CountingTransport.made += 1

    saved = _pr_state.GhTransport
    _pr_state.GhTransport = CountingTransport
    try:
        code, out = _inputs(F0)
    finally:
        _pr_state.GhTransport = saved
    check("cli/inputs-no-lookup", code == 0 and CountingTransport.made == 0
          and "1 rows, 1 pull request references" in out, (code, out, CountingTransport.made))


def _self_test():
    _states()
    _status_grammar()
    _markup_and_rows()
    _bounds()
    _tripwire()
    _structure()
    _command_line()
    code, out = _quiet(check_inputs, ROOT)
    check("live/real-tree-passes", code == 0, (code, out))
    if FAILURES:
        print("SELF-TEST FAIL: check_pending_pr_claims {} of {} check(s) failed".format(
            len(FAILURES), len(EXECUTED)))
        for failure in FAILURES:
            print("  - " + failure)
        return 1
    print("SELF-TEST PASS: check_pending_pr_claims {} checks (merged and closed are findings, open passes, "
          "every unknown lifecycle is cannot-evaluate; the Status grammar, markup, non-ASCII, hidden or "
          "misplaced rows, header, size, file type, lookup limit, tripwire, imports and command line are "
          "each refused before any lookup; exit 2 outranks 1; the repository TODO.md passes "
          "--check-inputs)".format(len(EXECUTED)))
    return 0


def main(argv=None):
    if argv is None:
        # The process entry: the command line, ended through the execution-report finalizer when the
        # self-test armed it.
        _code = main(sys.argv[1:])
        _finalizer = sys.modules.get("_selftest_exit_report")
        (sys.exit if _finalizer is None else _finalizer.exit_with)(_code)
    # The execution gate appends `--execution-report ABS_PATH` to the self-test launch; accepted only in
    # that trailing two-token form, with an absolute path, alone or after --self-test.
    report_path = None
    if len(argv) >= 2 and argv[-2] == "--execution-report" and os.path.isabs(argv[-1]) \
            and argv[:-2] in ([], ["--self-test"]):
        report_path, argv = argv[-1], ["--self-test"]
    if argv == ["--check-inputs"]:
        return check_inputs(ROOT)
    if argv == ["--all", "--live"]:
        return run_live(ROOT)
    if argv != ["--self-test"]:
        print("error: unrecognized arguments {!r}; fail closed".format(argv), file=sys.stderr)
        return 2
    if report_path is not None:
        # Finalized at interpreter exit by tools/_selftest_exit_report.py; nothing writes it in band.
        import _selftest_exit_report
        _selftest_exit_report.arm(report_path, SUITE_ID, EXECUTED)
    return _self_test()


# The child-status guard: an inline copy of the canonical guard in opf/tools/_child_status.py, which
# tools/check_child_status_coverage.py pins this copy to by AST. The lifecycle leg starts gh and git and
# reads their exit statuses (subprocess, through tools/_pr_state.py), so under an ignored SIGCHLD a failing
# child would read as a pass; the guard runs at the entry line, before main() dispatches.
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
    sys.exit(_child_status_refusal_exit("check_pending_pr_claims.py") or main())
