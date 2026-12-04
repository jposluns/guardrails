"""Delivery figure check: a line of a record or a PR body that names exactly one worker delivery and
states key=integer figures is checked, field by field, against the integer fields of the same names on
line 1 of that delivery.

Usage:
  check_delivery_figures.py --text FILE --delivery-root DIR
  check_delivery_figures.py --self-test [--execution-report ABS_PATH]
  check_delivery_figures.py --execution-report ABS_PATH        (the self-test, as the execution gate runs it)

Exit codes:
  0  every figure on every tied line agrees with line 1 of its delivery (or no line is tied)
  1  a figure differs from line 1, or states a key line 1 does not hold as an integer (refused)
  2  cannot evaluate: the text is not UTF-8; a named delivery cannot be opened, is not a regular file,
     is a symbolic link, cannot be read, or its line 1 is empty, over LINE1_CAP bytes, not UTF-8, not the
     harness status-line grammar or repeats a key; a tied line names two distinct deliveries; an
     absolute path on a tied line is outside the delivery root; the delivery root is not absolute and
     canonical or does not open as a directory while a tied line exists; a line that names a
     delivery, tied or not, holds a character outside printable ASCII or a markup character (the
     gate, below); a key=value token on a tied line holds a digit but is not a canonical key=digits
     figure (a key written with a capital letter included); an
     integer on a tied line or on line 1 has more than INT_DIGIT_CAP digits; a tied line mentions an
     integer key of its delivery's line 1 outside a canonical figure (key mentions, below); the
     --text file cannot be read; or the command line is not one of the forms above (a bare launch
     prints this usage and exits 2, never 0)

Approach. Fail closed without normalizing: hostile text is never stripped, decoded, folded or
otherwise rewritten into something to compare. A line that names a delivery is either plain ASCII
with no markup, and then parsed as written, or cannot-evaluate.

Rules. Lines end at LF only (CR, VT, FF, U+0085, U+2028 and U+2029 stay inside a line, where the gate
then refuses them). A line names a delivery when NAME_RE matches on it (a basename of the form
name-NNNN.txt, bare or under an absolute path). The gate: a line that names a delivery and holds any
character outside printable ASCII (U+0020 to U+007E: so a tab, a CR, and every bidirectional, format,
zero-width, combining, lookalike or other non-ASCII character) or any markup character (MARKUP_CHARS:
backtick, * ~ < > & backslash $ [ ], and an underscore that is not a single underscore between two
ASCII letters or digits, so HTML tags and comments, character references, code spans, emphasis,
strikethrough, escapes, LaTeX and links) is cannot-evaluate (exit 2), the finding naming the line and
the offending code point and column; nothing on that line is parsed. The gate applies to every line
that names a delivery, whether or not it states a figure, so a line whose only numeral is non-ASCII
(rc then U+00B9) is cannot-evaluate, never untied. The gate reads the line with its
delivery names blanked, so underscores in a delivery's directory part are not markup. A line that
passes the gate is tied when it holds a key=value token (FIGURE_RE, its key in either ASCII letter
case) or an ASCII digit outside its delivery names and canonical figures. A canonical figure is
key=digits: a FIGURE_RE match whose key is written in lower case (the harness's own spelling of every
line-1 key) and whose value, a trailing full stop aside, is a well-formed integer (INT_RE) of at most
INT_DIGIT_CAP digits, with no letter or digit after it inside the same whitespace-delimited token
(rc=3(0) is not canonical); canonical figures are compared exactly. A key=value token on a tied line
whose token holds an ASCII digit but is not canonical (rc=00, rc=+1, rc=-0, rc=1.5, rc=.5, rc==1,
rc="1", rc=(1), rc=x1, quote_total=110/112, RC=1, Rc=1, quoteTotal=110, QUOTE_TOTAL=5) is
cannot-evaluate, whatever its key; no value is unwrapped. The delivery root is flat: a basename
resolves only to ROOT/basename, an absolute path is inside the root only when its directory part
equals ROOT as a string, and the delivery is opened under the root's descriptor non-blocking and
without following a symbolic link, its opened descriptor proving a regular file before anything is
read. Only line 1 counts. A refusal names the line number, the delivery basename, the key, the stated
integer and the delivered one; no other record text is echoed.

Key mentions. On a tied line that binds one delivery, every integer key of that delivery's line 1 must
appear only inside canonical figures; any other mention of it is cannot-evaluate (exit 2), the finding
naming the line, the delivery and the keys. Mentions are matched in the line's own ASCII text with its
delivery names and canonical figures blanked, ignoring ASCII letter case: the key's letters in order
(its underscores are not required), with no ASCII letter right before them and no ASCII letter right
after them (only a letter ends a mention: an underscore, a digit or any other joiner next to the key
does not, so rc1, 1rc, rc_1, 1_rc, quote_total_110 and k2_rc count and src and rcx do not), and any
run of non-alphanumeric characters, spaces and underscores included, or none, allowed between any two
of its letters. So every spelling of a line-1 key other than its exact lower-case key=digits figure
that keeps its letters in order and puts no letter or digit among them is a mention: RC=1, rc 1,
r c 1, r.c, rc1, 1rc, rc_1, 1_rc, rc=zero, rc=O, rc=..5, quote_total = 110, quote_total_110, quote
total, quotetotal, quoteTotal, QUOTE-TOTAL and negunbacked are cannot-evaluate whenever the key is an
integer field of line 1 (or refused, exit 1, when a canonical figure on the same line differs, which
wins as always). The residual is N-20.

Enforcement points. E1: tools/orch_register.py append runs check_namespace on every caller-supplied
text field before anything is written, when the registry file it reads declares delivery_root (an
append that is not armed prints one notice line on stderr). E2: the orchestrator runs this CLI on a PR
body file before posting it; nothing forces that run.

Residuals (stated, not closed):
  N-1   No PreToolUse hook: E2 holds only when the orchestrator runs this CLI.
  N-2   Commit messages and PR titles are not checked, nor a PR body this CLI was not given.
  N-3   Records written by an editor tool rather than orch_register.py append are not checked.
  N-4   Only figures copied from line 1 of a delivery are checked; figures from any other producer
        (a verifier report, a severity tally, check counts, counts in a delivery's body) are not. A
        swapped pair such as quote_total and quote_verified is refused only when line 1 carries both
        keys as integers, the text states them as key=N on a line that names that delivery and no
        other, the text reached this check, the delivery lies flat in the armed canonical root under a
        recognized name, line 1 still holds what the harness wrote, and the stated values differ.
        Prose forms that name no line-1 key (110/112 verified, 110 of 112) pass unchecked; spaced
        forms and other key mentions on a tied line are cannot-evaluate (key mentions, F-6), and the
        form quote_total=110/112 is cannot-evaluate (F-3). Which integer fields a codex line 1 carries is
        unknown; the check compares whatever integer fields line 1 holds.
  N-5   Non-integer line-1 fields (the status word, exec, evidence, model and so on) are not checked.
  N-6   A figure on a different line from its delivery name, or in a different register field, is
        untied and passes, as does a sum over deliveries; there is no restatement marker.
  N-7   Non-figures are not compared. They pass when the key-mention rule does not reach them: a
        key line 1 does not hold as an integer, in any form but a key=value token whose value holds
        a digit (alpha-0001.txt quote_total = 5 when line 1 has no quote_total; a key=value token
        holding a digit is a figure or, not canonical, cannot-evaluate, in either letter case); a key
        run into other letters (src 1, rcx 2 against the key rc); and the forms N-20 lists. A
        line-1 integer key in a non-figure form on a tied line (spaced, upper-case, run together,
        joined by an underscore, rc 0, rc_1, k2_rc=1, rc=..5, rc=zero) is cannot-evaluate, and any
        non-ASCII or markup character on a line
        that names a delivery is cannot-evaluate (F-7).
  N-8   The check proves agreement with the delivery as it reads now, not that the delivery is
        authentic; a same-user edit of the delivery defeats it.
  N-9   Text edited after an append or a post is never re-checked.
  N-10  False-positive rates are not measured before arming.
  N-11  gh pr comment, gh pr merge --body/--subject, gh api -f body=, git merge -m and git tag -m are
        not checked.
  N-12  A body gh composes itself (--fill, -e, -w) is never a file this CLI checks.
  N-13  Unrecognized names pass untied: no .txt suffix; outside the basename grammar; a relative path
        with a directory; characters outside [A-Za-z0-9._-]; a name preceded by _, ., /, =, ?, &, -
        or a letter or digit (so _name_ emphasis is untied); a name followed by .word.
  N-14  CI runs only this self-test, never real deliveries; the parser-driven rows use the real
        append parser but not a real registry.
  N-15  Deliveries outside the flat root (another directory, a subdirectory of the root, a symbolic
        link) are cannot-evaluate and never checked.
  N-16  --text FILE is read with a plain open; a FIFO there blocks this CLI (the orchestrator's own
        file, stated, not hardened).
  N-17  An append that is not armed is announced on stderr, not refused: the registry file that is
        read has no delivery_root, and the other registry file is confirmed absent or is a readable
        JSON object without the key. An other registry file that is present but cannot be
        inspected or read, is not UTF-8 or JSON, is nested too deeply or is not a JSON object
        refuses the append (exit 2), since it may declare the key.
  N-18  A direct launch of this file carries no child-status guard (it is listed in
        check_child_status_coverage.py DIRECT_LAUNCH_RESIDUAL). Check mode starts no child; only the
        self-test's child launch (the bare-launch row) reads a child's status, and CI reaches the
        self-test through the guarded execution gate.
  N-19  The git-fixture-env configuration lanes never launch this runner bare nor run its self-test
        directly (CONFIG_SUITE_STEP_ONLY); its self-test reads no git configuration.
  N-20  Fail-closed residual. The gate and the key-mention rule read plain ASCII as written and
        interpret nothing, so these pass: a line that names no delivery, whatever it holds (N-6),
        including a line whose only delivery name is itself disguised or touched by a non-ASCII or
        markup character so that NAME_RE does not match it (alpha&#45;0001.txt, a zero-width space
        inside the name; N-13); a key spelled with other letters (another word, an abbreviation, a
        typo, a letter or digit inserted among its letters), split by a line break (N-6), or run
        into leading or trailing letters (xrc, rcx; an underscore or digit next to the key does
        not hide it, so rc_1 and k2_rc are mentions); number words, emoji
        shortcodes (:one:) and other words that read as a numeral, which tie no line (alpha-0001.txt
        rc one passes); and renderer syntax outside MARKUP_CHARS (| tables, # headings, the ^ == ++
        extensions, bare autolinks), read as the plain text it is. A line that names two or more
        deliveries is cannot-evaluate whenever it is tied, so no key is bound there. Keys line 1 does
        not hold as integers are never mentions (N-5).
  F-1  Any key=integer on a line that names a delivery is compared (pytest rc=1, timeout=600000):
        a key line 1 lacks or holds as a different integer is refused; the only workaround is to move
        the figure to another line, which is the N-6 hole.
  F-2   Any token on a tied line that matches the delivery-name grammar must exist in the root.
  F-3   A key=value token on a tied line whose token holds a digit but is not a canonical figure is
        cannot-evaluate (exit 2) even when it agrees, whatever its key (rc=.5, rc==1, rc=--1, rc=+-1,
        rc="0", rc=(0), quote_total=110/112), and so is a key written with a capital letter (RC=0,
        PATH=1, quoteTotal=112); a wrapped value is never unwrapped, and the wrapped
        forms of earlier rounds (rc=**0**, rc=`0`, rc=_0_) carry markup and meet the gate (F-7).
  F-4   While no registry declares delivery_root, every append prints one notice line on stderr in
        every adopter repository; its exit code and the register bytes are unchanged.
  F-5   An integer longer than INT_DIGIT_CAP digits, stated or on line 1, is cannot-evaluate (exit
        2), even when it agrees.
  F-6   An ASCII digit or a key=value token (exec=unverified included) outside the names and
        canonical figures ties a line that names a delivery, so that line must then name one
        delivery that is inside the root and reads (a date, a count or a second delivery name on
        that line is cannot-evaluate otherwise); and on a tied line any mention of a line-1 integer
        key outside a canonical figure, prose included (the rc field, the quote total), is
        cannot-evaluate even when no figure is wrong. The workaround is to write the figure plainly
        or to move the text to another line, which is the N-6 hole.
  F-7   The gate is coarse by design: on a line that names a delivery, even one that states no
        figure and holds no digit, any non-ASCII character (an
        accented word, a curly quote, an en or em dash, an emoji), a tab, a CR (so every named line
        of a CRLF text) and any markup character (emphasis or a code span around the delivery name
        itself, **alpha-0001.txt**, an & in a URL, a [link]) is cannot-evaluate even when every
        figure agrees. The workaround is to write that line in plain ASCII with no markup, or to move
        the other text to another line (the N-6 hole).

SELF-TEST COVERAGE: every row of the plan's table runs through check_text() (or check_namespace) on a
flat temporary root of synthetic deliveries, with a flip/ check per row that patches the guarded rule
out and asserts the outcome the revert gives; the parser-driven rows read tools/orch_register.py's
real append parser.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_delivery_figures.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import contextlib
import fcntl
import os
import re
import stat
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

LINE1_CAP = 1048576
REGISTER_TEXT_FIELDS = ("id", "mistake", "evidence", "rule", "guardrail", "status", "commit", "check_ref",
                        "prefix", "klass", "ref")
HEADER_TOKEN = "WORKER" + "_STATUS"
_V = r"[^\s,()]+"
STATUS_LINE_RE = re.compile(HEADER_TOKEN + r": [A-Z][A-Z_]* \((?P<fields>account=" + _V + r", rc=" + _V
                            + r", family=" + _V + r", model=" + _V + r", effort=" + _V
                            + r"(?:, [a-z][a-z_]*=" + _V + r")*)\)")
INT_RE = re.compile(r"0|-?[1-9][0-9]*")
_DIGITS = "0123456789"
_FIG_LEFT = "A-Za-z0-9_.=/?&-"
_FIG_VALUE = r"""(?P<val>[^\s,;:()\[\]{}<>"'`*|~!?]*)"""
# The whole whitespace-delimited token after the equals sign, captured without consuming it, so the
# figure scan still resumes right after the value.
_FIG_RAW = r"(?=(?P<raw>\S*))"
# The longest integer compared: CPython's default int conversion limit, stated so the check never
# depends on the interpreter's setting and never raises past it.
INT_DIGIT_CAP = 4300
# The gate: printable ASCII is U+0020 to U+007E; these characters are markup on a line that names a
# delivery (an underscore is markup too unless it is a single underscore between two ASCII letters
# or digits, _LONE_UNDERSCORE_RE).
PRINTABLE_LOW, PRINTABLE_HIGH = " ", "~"
MARKUP_CHARS = "`*~<>&\\$[]"
_LONE_UNDERSCORE_RE = re.compile(r"(?<=[A-Za-z0-9])_(?=[A-Za-z0-9])")


def _figure_re(left=_FIG_LEFT, key=r"(?P<key>[A-Za-z][A-Za-z_]*)", sep="="):
    return re.compile(r"(?<![" + left + r"])" + key + sep + _FIG_RAW + _FIG_VALUE)


# A key=value token's key is matched in either ASCII letter case; only a key written in lower case
# (the harness's own spelling of every line-1 key) can make a canonical figure (_canonical).
FIGURE_RE = _figure_re()
_CANONICAL_KEY_RE = re.compile(r"[a-z][a-z_]*")
_NAME_LEFT = "A-Za-z0-9_./=?&-"
_NAME_RIGHT = r"(?![A-Za-z0-9_/-]|\.[A-Za-z0-9_])"


def _name_re(left=_NAME_LEFT, right=_NAME_RIGHT):
    return re.compile(r"(?<![" + left + r"])(?P<path>(?:/[A-Za-z0-9._-]+)*/)?"
                      r"(?P<base>[a-z0-9][a-z0-9-]*-[0-9]+\.txt)" + right)


NAME_RE = _name_re()
BARE_EXIT = 2
UNREADABLE_TEXT_EXIT = 2
USAGE = ("usage: check_delivery_figures.py --text FILE --delivery-root DIR\n"
         "       check_delivery_figures.py --self-test [--execution-report ABS_PATH]\n"
         "       check_delivery_figures.py --execution-report ABS_PATH")
# Behaviour switches: each is the shipped rule, and only a self-test flip/ check sets one otherwise.
_CHECK_REALPATH = True
_ROOT_OPEN_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_DELIVERY_OPEN_FLAGS = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
_REFUSE_DUPLICATE_KEYS = True
_REFUSE_NONCANONICAL = True
_TIE_TO_EARLIER_NAME = False
_STOP_AFTER_FIRST_TIED = False
_STOP_AT_FIRST_CANNOT = False
_BIND_FIRST_NAME = False
_COUNT_NAME_MATCHES = False
_UNNAMED_FIGURES_CANNOT = False
_REQUIRE_REGULAR = True
_REFUSE_EMPTY_LINE1 = True
_REFUSE_NON_ASCII = True
_REFUSE_MARKUP = True
_HIDDEN_KEYS_CANNOT = True
_CHECK_FIGURE_TAIL = True
_REFUSE_CASED_KEYS = True
_GATE_UNTIED_LINES = True


class CannotEvaluate(Exception):
    """The figure check cannot be evaluated (exit 2)."""


def _to_int(value):
    """int(value) for an INT_RE string; CannotEvaluate (never a raise of ValueError) when it has more
    than INT_DIGIT_CAP digits or the interpreter refuses the conversion."""
    digits = len(value) - value.startswith("-")
    if digits > INT_DIGIT_CAP:
        raise CannotEvaluate("an integer of {} digits is longer than the {}-digit cap".format(
            digits, INT_DIGIT_CAP))
    try:
        return int(value)
    except ValueError:
        raise CannotEvaluate("an integer of {} digits cannot be converted".format(digits))


def root_problem(root):
    """None when root is an absolute, normalized path with no symbolic link in it; else the reason."""
    if not isinstance(root, str) or not root:
        return "the delivery root is not a non-empty string"
    if not os.path.isabs(root) or os.path.normpath(root) != root:
        return "the delivery root is not an absolute, normalized path"
    if _CHECK_REALPATH and os.path.realpath(root) != root:
        return "the delivery root is not canonical (a component is a symbolic link)"
    return None


def open_root(root):
    problem = root_problem(root)
    if problem is not None:
        raise CannotEvaluate(problem)
    try:
        return os.open(root, _ROOT_OPEN_FLAGS)
    except OSError as exc:
        raise CannotEvaluate("the delivery root does not open as a directory ({})".format(exc.strerror))


def _over_cap(size):
    return size > LINE1_CAP


def read_line1(root_fd, base):
    """The bytes of line 1 of ROOT/base (before the first LF), read non-blocking from a descriptor
    whose own fstat proves a regular file."""
    try:
        fd = os.open(base, _DELIVERY_OPEN_FLAGS, dir_fd=root_fd)
    except OSError as exc:
        raise CannotEvaluate("{} cannot be opened ({})".format(base, exc.strerror))
    try:
        try:
            mode = os.fstat(fd).st_mode
        except OSError as exc:
            raise CannotEvaluate("{} cannot be inspected ({})".format(base, exc.strerror))
        if _REQUIRE_REGULAR and not stat.S_ISREG(mode):
            raise CannotEvaluate("{} is not a regular file".format(base))
        try:
            fcntl.fcntl(fd, fcntl.F_SETFL, fcntl.fcntl(fd, fcntl.F_GETFL) & ~os.O_NONBLOCK)
            buf = bytearray()
            while True:
                end = buf.find(b"\n")
                if end >= 0:
                    del buf[end:]
                    break
                if _over_cap(len(buf)):
                    break
                chunk = os.read(fd, 1 << 16)
                if not chunk:
                    break
                buf += chunk
        except OSError as exc:
            raise CannotEvaluate("{} cannot be read ({})".format(base, exc.strerror))
    finally:
        os.close(fd)
    if _over_cap(len(buf)):
        raise CannotEvaluate("{} has a line 1 longer than {} bytes".format(base, LINE1_CAP))
    return bytes(buf)


def parse_line1(raw, base):
    """{key: int or None} for line 1's fields (None for a value that is not a well-formed integer)."""
    if not raw and _REFUSE_EMPTY_LINE1:
        raise CannotEvaluate("{} has an empty line 1".format(base))
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise CannotEvaluate("{} has a line 1 that is not UTF-8".format(base))
    match = STATUS_LINE_RE.fullmatch(text)
    if match is None:
        raise CannotEvaluate("{} has a line 1 outside the harness status-line grammar".format(base))
    fields = {}
    for item in match.group("fields").split(", "):
        key, _, value = item.partition("=")
        if key in fields and _REFUSE_DUPLICATE_KEYS:
            raise CannotEvaluate("{} repeats the key {} on line 1".format(base, key))
        if INT_RE.fullmatch(value):
            try:
                fields[key] = _to_int(value)
            except CannotEvaluate as exc:
                raise CannotEvaluate("{} has a line-1 {} value that cannot be compared ({})".format(
                    base, key, exc))
        else:
            fields[key] = None
    return fields


def _blanked(line, spans, fill):
    """line with every character inside spans replaced by fill (lengths and columns kept)."""
    chars = list(line)
    for start, end in spans:
        chars[start:end] = fill * (end - start)
    return "".join(chars)


def _gate_text(line):
    """line as the gate reads it: its delivery names blanked with a letter, so an underscore in a
    name's directory part is never markup (a name holds only ASCII letters, digits and ._-/)."""
    return _blanked(line, [m.span() for m in NAME_RE.finditer(line)], "a")


def _line_problem(line):
    """None when line is printable ASCII with no markup character; else what makes it
    cannot-evaluate, naming the code point and its column (never echoing the line)."""
    text = _gate_text(line)
    if _REFUSE_NON_ASCII:
        for index, ch in enumerate(text):
            if not PRINTABLE_LOW <= ch <= PRINTABLE_HIGH:
                return "a character outside printable ASCII (U+{:04X} at column {})".format(ord(ch), index + 1)
    if _REFUSE_MARKUP:
        for index, ch in enumerate(text):
            if ch in MARKUP_CHARS or (ch == "_" and not _LONE_UNDERSCORE_RE.match(text, index)):
                return "a markup character (U+{:04X} at column {})".format(ord(ch), index + 1)
    return None


def _canonical(match):
    """The value text of a FIGURE_RE match when it is a canonical key=digits figure (a key written in
    lower case, and a value that is, a trailing full stop aside, a well-formed integer with no letter
    or digit after it inside its whitespace-delimited token), else None."""
    if _REFUSE_CASED_KEYS and not _CANONICAL_KEY_RE.fullmatch(match.group("key")):
        return None
    value = match.group("val")
    if value.endswith("."):
        value = value[:-1]
    if not INT_RE.fullmatch(value):
        return None
    if _CHECK_FIGURE_TAIL and any(ch.isalnum() for ch in match.group("raw")[len(value):]):
        return None
    return value


def figures(line):
    """[(key, canonical value text or None)] for every key=value token on line that is a canonical
    figure or whose token holds an ASCII digit (None: not canonical, cannot evaluate)."""
    out = []
    for match in FIGURE_RE.finditer(line):
        value = _canonical(match)
        if value is not None or any(ch in _DIGITS for ch in match.group("raw")):
            out.append((match.group("key"), value))
    return out


def _canonical_spans(line):
    """The spans of the canonical figures on line; only these may hold a line-1 key on a tied line."""
    return [match.span() for match in FIGURE_RE.finditer(line) if _canonical(match) is not None]


def _hidden_text(line):
    """line with every delivery name and every canonical figure blanked out (each character a space)."""
    return _blanked(line, [m.span() for m in NAME_RE.finditer(line)] + _canonical_spans(line), " ")


def _holds_numeral(hidden):
    """Whether hidden text holds an ASCII digit."""
    return any(ch in _DIGITS for ch in hidden)


def _mention_re(key):
    """The pattern of a mention of key: its letters in order (its underscores are not required),
    ASCII case ignored, no ASCII letter right before and no ASCII letter right after, and any run
    of non-alphanumeric characters, spaces and underscores included, or none, between any two of
    its letters. Only a letter ends a mention: an underscore, a digit or any other character next
    to the key joins nothing away, so rc_1, 1_rc, quote_total_110 and k2_rc are mentions like rc1
    and 1rc. So every spelling of the key that keeps its letters in order and inserts no letter or
    digit among them is a mention (quote_total, quotetotal, quoteTotal, QUOTE TOTAL, quote-total,
    r.c, r c, 1rc, rc_1)."""
    letters = [re.escape(ch) for ch in key if ch != "_"]
    return re.compile(r"(?<![A-Za-z])" + r"[^A-Za-z0-9]*".join(letters) + r"(?![A-Za-z])",
                      re.IGNORECASE | re.ASCII)


def _key_mentions(hidden, keys):
    """The keys that hidden text mentions (_mention_re)."""
    return [key for key in keys if _mention_re(key).search(hidden)]


def names(line):
    """[(directory part or None, basename)] for every delivery name on line."""
    return [((m.group("path") or None) and m.group("path")[:-1], m.group("base")) for m in NAME_RE.finditer(line)]


def _name_inside(directory, root):
    return directory == root


def _split_lines(text):
    return text.split("\n")


def _decode_text(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise CannotEvaluate("the text is not UTF-8")


def _judge(fields, key, value):
    """None when line 1 holds key as the same integer; otherwise the refusal reason."""
    if key not in fields:
        return "{} stated {}, line 1 has no such field".format(key, value)
    if fields[key] is None:
        return "{} stated {}, line 1's value is not an integer".format(key, value)
    if fields[key] != value:
        return "{} stated {}, delivered {}".format(key, value, fields[key])
    return None


def _fields_for(state, base):
    """Line 1's fields of base under the root (opened once per check)."""
    if state["fd"] is None:
        state["fd"] = open_root(state["root"])
    return parse_line1(read_line1(state["fd"], base), base)


def check_text(data, root):
    """(exit code, findings) for the text bytes data against the delivery root."""
    try:
        text = _decode_text(data)
    except CannotEvaluate as exc:
        return 2, ["cannot evaluate: {}".format(exc)]
    mismatches, cannots = [], []
    state = {"root": root, "fd": None}
    earlier = []
    try:
        for number, line in enumerate(_split_lines(text), 1):
            found = names(line)
            if _TIE_TO_EARLIER_NAME:
                if found:
                    earlier = found
                else:
                    found = earlier
            if not found:
                if _UNNAMED_FIGURES_CANNOT and figures(line):
                    cannots.append("line {}: cannot evaluate: figures with no delivery name".format(number))
                continue
            problem = _line_problem(line)
            # The gate reaches every line that names a delivery, tied or not: a line whose only
            # numeral is non-ASCII (rc then U+00B9, quote_total then U+FF11 U+FF11 U+FF10) holds
            # no ASCII digit and no key=value token, so it would otherwise pass untied (only a
            # flip/ check turns this off)
            if problem is not None and not _GATE_UNTIED_LINES and FIGURE_RE.search(line) is None \
                    and not _holds_numeral(_hidden_text(line)):
                problem = None
            if problem is not None:
                cannots.append("line {}: cannot evaluate: the line names a delivery and holds {}".format(
                    number, problem))
                if _STOP_AT_FIRST_CANNOT:
                    return 2, cannots
                continue
            figs = figures(line)
            hidden = _hidden_text(line)
            if FIGURE_RE.search(line) is None and not _holds_numeral(hidden):
                continue
            bases = sorted({base for _, base in found})
            if (len(found) if _COUNT_NAME_MATCHES else len(bases)) > 1 and not _BIND_FIRST_NAME:
                cannots.append("line {}: cannot evaluate: the line names {} deliveries".format(
                    number, len(found) if _COUNT_NAME_MATCHES else len(bases)))
            else:
                base = found[0][1]
                outside = [d for d, b in found if d is not None and not _name_inside(d, root)]
                if outside:
                    cannots.append("line {}: {}: cannot evaluate: the path is outside the delivery root".format(
                        number, base))
                else:
                    stated = []
                    for key, value in figs:
                        if value is not None:
                            try:
                                stated.append((key, _to_int(value)))
                            except CannotEvaluate as exc:
                                cannots.append("line {}: {}: cannot evaluate: {}: {}".format(
                                    number, base, key, exc))
                        elif _REFUSE_NONCANONICAL:
                            cannots.append("line {}: {}: cannot evaluate: {} is not a canonical key=digits "
                                           "figure".format(number, base, key))
                    try:
                        fields = _fields_for(state, base)
                    except CannotEvaluate as exc:
                        cannots.append("line {}: {}: cannot evaluate: {}".format(number, base, exc))
                        fields = None
                    if fields is not None:
                        for key, value in stated:
                            reason = _judge(fields, key, value)
                            if reason is not None:
                                mismatches.append("line {}: {}: {}".format(number, base, reason))
                        if _HIDDEN_KEYS_CANNOT:
                            hits = _key_mentions(hidden, sorted(k for k, v in fields.items() if v is not None))
                            if hits:
                                cannots.append("line {}: {}: cannot evaluate: {} appears in a form other "
                                               "than a canonical key=digits figure".format(
                                                   number, base, ", ".join(hits)))
            if cannots and _STOP_AT_FIRST_CANNOT:
                return 2, cannots
            if _STOP_AFTER_FIRST_TIED:
                break
    finally:
        if state["fd"] is not None:
            os.close(state["fd"])
    findings = sorted(mismatches + cannots, key=lambda item: int(item.split(":", 1)[0].split()[1]))
    if mismatches:
        return 1, findings
    if cannots:
        return 2, findings
    return 0, findings


def _encode_field(value):
    return value.encode("utf-8")


def check_fields(mapping, root):
    """(exit code, findings) over the register text fields in mapping, each checked as its own text."""
    code, findings = 0, []
    for field in REGISTER_TEXT_FIELDS:
        value = mapping.get(field)
        if value is None:
            continue
        if not isinstance(value, str):
            got, notes = 2, ["cannot evaluate: the value is not a string"]
        else:
            try:
                data = _encode_field(value)
            except UnicodeEncodeError:
                got, notes = 2, ["cannot evaluate: the value does not encode as UTF-8"]
            else:
                got, notes = check_text(data, root)
        findings += ["--{}: {}".format(field.replace("_", "-"), note) for note in notes]
        code = _combine(code, got)
    return code, findings


def _combine(code, got):
    """The exit over fields so far: a refusal (1) in any field wins over cannot-evaluate (2) in
    another, whatever their order, and either wins over agreement (0)."""
    return got if got == 1 or (got == 2 and code == 0) else code


def _field_value(ns, dest):
    if not hasattr(ns, dest):
        raise CannotEvaluate("the append arguments carry no {} field".format(dest))
    return getattr(ns, dest)


def fields_from_namespace(ns):
    return {dest: _field_value(ns, dest) for dest in REGISTER_TEXT_FIELDS}


def check_namespace(ns, root):
    """(exit code, findings) for the append arguments ns against the delivery root."""
    try:
        mapping = fields_from_namespace(ns)
    except CannotEvaluate as exc:
        return 2, ["cannot evaluate: {}".format(exc)]
    return check_fields(mapping, root)


def append_text_dests(parser):
    """The dests of the parser's options that take a value, --register and --help excluded."""
    return {action.dest for action in parser._actions
            if action.nargs is None and action.const is None and action.dest not in ("help", "register")}


def run_cli(text_path, root):
    try:
        with open(text_path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        print("cannot evaluate: the text file cannot be read ({})".format(exc.strerror), file=sys.stderr)
        return UNREADABLE_TEXT_EXIT
    code, findings = check_text(data, root)
    for finding in findings:
        print(finding)
    print("delivery figures: {}".format({0: "agree", 1: "REFUSED (a figure disagrees with its delivery)",
                                         2: "cannot evaluate"}[code]))
    return code


def main(argv=None):
    if argv is None:
        # The process entry: the command line, ended through the execution-report finalizer when the
        # self-test armed it (tools/_selftest_exit_report.py), otherwise through sys.exit.
        code = main(sys.argv[1:])
        finalizer = sys.modules.get("_selftest_exit_report")
        (sys.exit if finalizer is None else finalizer.exit_with)(code)
    args = list(argv)
    if args == ["--self-test"]:
        return self_test()
    if len(args) == 3 and args[:2] == ["--self-test", "--execution-report"] and os.path.isabs(args[2]):
        return self_test(args[2])
    if len(args) == 2 and args[0] == "--execution-report" and os.path.isabs(args[1]):
        return self_test(args[1])
    if len(args) == 4 and args[0] in ("--text", "--delivery-root") and {args[0], args[2]} == {
            "--text", "--delivery-root"}:
        opts = {args[0]: args[1], args[2]: args[3]}
        return run_cli(opts["--text"], opts["--delivery-root"])
    print(USAGE, file=sys.stderr)
    return BARE_EXIT


# ---------------------------------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------------------------------

SUITE_ID = "delivery-figures-selftest"
CHECKS_MANIFEST = Path(__file__).resolve().parent / "selftest_checks.toml"
FAILURES = []
EXECUTED = []
_EXECUTED_SET = set()
NOT_RUN = []
HDR = HEADER_TOKEN
FIXTURE_LINE1 = {
    "alpha-0001.txt": HDR + ": PASS (account=fixture-a, rc=0, family=fixture, model=fixture-m, effort=high, "
                            "exec=unverified, advisory=true, evidence=DEGRADED)",
    "beta-0002.txt": HDR + ": FAIL (account=a, rc=3, family=f, model=m, effort=e)",
    "gamma-0003.txt": HDR + ": PASS (account=a, rc=0, family=g, model=m, effort=e, exec=unverified, "
                            "quote_total=86, quote_verified=86, quote_claim_failed=0, neg_unbacked=0, exec_flags=0)",
    "delta-0004.txt": HDR + ": PASS (account=a, rc=0, family=g, model=m, effort=e, exec=unverified, "
                            "quote_total=112, quote_verified=110, quote_claim_failed=0, neg_unbacked=1, exec_flags=0)",
    "rcx-0015.txt": HDR + ": PASS (account=a, rc=x, family=f, model=m, effort=e)",
    "dup-0011.txt": HDR + ": PASS (account=a, rc=0, family=f, model=m, effort=e, quote_total=1, quote_total=2)",
    "kappa-0021.txt": HDR + ": PASS (account=a, rc=0, family=f, model=m, effort=e, src=5)",
}


def check(name, got, want):
    if name in _EXECUTED_SET:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name), file=sys.stderr)
        sys.exit(2)
    _EXECUTED_SET.add(name)
    EXECUTED.append(name)
    if got != want:
        FAILURES.append("{}: got {!r}, want {!r}".format(name, got, want))


@contextlib.contextmanager
def _patched(**values):
    """Module globals replaced for the duration of one flip, then restored."""
    space = globals()
    saved = {name: space[name] for name in values}
    space.update(values)
    try:
        yield
    finally:
        space.update(saved)


def _make_fixtures(base):
    root = base / "R"
    root.mkdir()
    for name, line1 in FIXTURE_LINE1.items():
        body = line1 + "\n"
        if name == "alpha-0001.txt":
            body += "quote_total=5\n"
        (root / name).write_text(body, encoding="utf-8")
    alpha = FIXTURE_LINE1["alpha-0001.txt"]
    big = alpha[:-1] + ", pad=" + "x" * LINE1_CAP + ")"
    (root / "big-0005.txt").write_text(big + "\n", encoding="utf-8")
    head = alpha[:-1] + ", pad="
    exact = head + "x" * (LINE1_CAP - len(head.encode("utf-8")) - 1) + ")"
    if len(exact.encode("utf-8")) != LINE1_CAP:
        raise CannotEvaluate("the exact-cap fixture is not {} bytes".format(LINE1_CAP))
    (root / "exact-0006.txt").write_text(exact + "\nbody\n", encoding="utf-8")
    (root / "crlf-0010.txt").write_bytes(alpha.encode("utf-8") + b"\r\n")
    (root / "bad-0012.txt").write_bytes(alpha.encode("utf-8").replace(b"fixture-m", b"fixture-\xff") + b"\n")
    (root / "empty-0013.txt").write_bytes(b"")
    # Line 1 outside the status-line grammar: no harness header at all, and the five leading fields
    # out of order (T43)
    (root / "hand-0030.txt").write_text("notes from a hand edit (rc=1)\n", encoding="utf-8")
    (root / "order-0031.txt").write_text(HDR + ": PASS (rc=1, account=a, family=f, model=m, effort=e)\n",
                                         encoding="utf-8")
    (root / "perm-0014.txt").write_text(alpha + "\n", encoding="utf-8")
    os.chmod(root / "perm-0014.txt", 0)
    (root / "dir-0016.txt").mkdir()
    os.symlink("alpha-0001.txt", root / "link-0017.txt")
    os.mkfifo(root / "fifo-0018.txt")
    os.mkfifo(root / "fifow-0019.txt")
    (root / "huge-0020.txt").write_text(HDR + ": PASS (account=a, rc=0, family=f, model=m, effort=e, "
                                        "quote_total=" + "1" * (INT_DIGIT_CAP + 1) + ")\n", encoding="utf-8")
    os.symlink(str(base), base / "link")
    os.symlink(str(root), base / "rlink")
    (base / "plainfile").write_text("not a directory\n", encoding="utf-8")
    return str(root)


def _fifo_blocking_flip(root):
    """Whether a delivery read with O_NONBLOCK dropped blocks on the FIFO fixture: the read runs in a
    thread that is given 2 seconds, then released by opening the FIFO's write end (no signal is sent)."""
    import threading
    outcome = {}

    def reader():
        try:
            with _patched(_DELIVERY_OPEN_FLAGS=os.O_RDONLY | os.O_NOFOLLOW):
                outcome["result"] = check_text(b"fifo-0018.txt rc=0", root)[0]
        except BaseException as exc:  # recorded, never escaped from the thread
            outcome["result"] = type(exc).__name__

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    thread.join(2)
    blocked = thread.is_alive()
    if blocked:
        writer = os.open(os.path.join(root, "fifo-0018.txt"), os.O_WRONLY | os.O_NONBLOCK)
        os.close(writer)
        thread.join(5)
    return "blocked" if blocked else outcome.get("result")


def _fifo_writer_rows(root):
    """(shipped exit, exit with the regular-file proof patched out) for a FIFO whose open writer has
    already written a valid line 1, the case only that proof refuses (a writerless FIFO reads empty and
    is refused by the empty-line rule anyway). A held read end lets the writer open non-blocking; the
    patched read runs in a thread given 5 seconds, then released by closing the write end (no signal
    is sent)."""
    import threading
    path = os.path.join(root, "fifow-0019.txt")
    holder = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    writer = -1
    try:
        writer = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        os.write(writer, (FIXTURE_LINE1["alpha-0001.txt"] + "\n").encode("utf-8"))
        shipped = check_text(b"fifow-0019.txt rc=0", root)[0]
        outcome = {}

        def reader():
            try:
                outcome["result"] = check_text(b"fifow-0019.txt rc=0", root)[0]
            except BaseException as exc:  # recorded, never escaped from the thread
                outcome["result"] = type(exc).__name__

        with _patched(_REQUIRE_REGULAR=False):
            thread = threading.Thread(target=reader, daemon=True)
            thread.start()
            thread.join(5)
            if thread.is_alive():
                os.close(writer)
                writer = -1
                thread.join(5)
                return shipped, "blocked"
        return shipped, outcome.get("result")
    finally:
        if writer >= 0:
            os.close(writer)
        os.close(holder)


def _self_test_cases(base):
    import argparse
    import subprocess
    root = _make_fixtures(base)

    def run(text, at=root):
        data = text if isinstance(text, bytes) else text.encode("utf-8")
        return check_text(data, at)[0]

    def lines_of(text, at=root):
        code, findings = check_text(text.encode("utf-8"), at)
        return code, [int(item.split(":", 1)[0].split()[1]) for item in findings]

    always_mismatch = lambda fields, key, value: "patched"  # noqa: E731
    always_equal = lambda fields, key, value: None  # noqa: E731
    rc_only = lambda fields, key, value: _judge(fields, key, value) if key == "rc" else None  # noqa: E731

    def values_only(fields, key, value):
        return None if value in {v for v in fields.values() if v is not None} else "patched"

    def skip_unbacked(fields, key, value):
        return None if fields.get(key) is None else _judge(fields, key, value)

    def untied_on_error(state, name):
        try:
            return _fields_for_shipped(state, name)
        except CannotEvaluate:
            return None

    _fields_for_shipped = _fields_for

    # T1, T2: agreement and the plain mismatch (F-1)
    check("t1/agreeing-figure-passes", run("alpha-0001.txt rc=0"), 0)
    with _patched(_judge=always_mismatch):
        check("flip/t1-always-mismatch", run("alpha-0001.txt rc=0"), 1)
    check("t2/differing-figure-refused", lines_of("alpha-0001.txt rc=1"), (1, [1]))
    with _patched(_judge=always_equal):
        check("flip/t2-always-equal", run("alpha-0001.txt rc=1"), 0)
    # T3: the swapped-count incident, in the key=N form
    swapped = "delta-0004.txt: quote_total=110, quote_verified=112"
    code, findings = check_text(swapped.encode("utf-8"), root)
    check("t3/incident-swapped-quote-counts-refused",
          (code, len(findings), all("delivered" in item for item in findings)), (1, 2, True))
    with _patched(_judge=rc_only):
        check("flip/t3-compare-rc-only", run(swapped), 0)
    with _patched(_judge=values_only):
        check("flip/t3-values-without-keys", run(swapped), 0)
    # T4: the true order passes
    check("t4/true-order-passes", run("delta-0004.txt: quote_total=112, quote_verified=110"), 0)
    with _patched(_judge=always_mismatch):
        check("flip/t4-always-mismatch", run("delta-0004.txt: quote_total=112, quote_verified=110"), 1)
    # T5, T6: the long line-1 form
    five_field = re.compile(HEADER_TOKEN + r": [A-Z][A-Z_]* \((?P<fields>account=" + _V + r", rc=" + _V
                            + r", family=" + _V + r", model=" + _V + r", effort=" + _V + r")\)")
    gamma_ok = "gamma-0003.txt quote_total=86 quote_verified=86 neg_unbacked=0 rc=0"
    check("t5/long-line1-agrees", run(gamma_ok), 0)
    with _patched(STATUS_LINE_RE=five_field):
        check("flip/t5-five-field-grammar", run(gamma_ok), 2)
    check("t6/long-line1-differs-refused", run("gamma-0003.txt quote_total=86 quote_verified=85"), 1)
    with _patched(_judge=rc_only):
        check("flip/t6-compare-rc-only", run("gamma-0003.txt quote_total=86 quote_verified=85"), 0)
    # T7: a key line 1 lacks as an integer is unbacked
    for cid, fid, text in (("t7/unbacked-1-refused", "flip/t7-1-skip-unbacked", "alpha-0001.txt quote_total=5"),
                           ("t7/unbacked-2-refused", "flip/t7-2-skip-unbacked", "alpha-0001.txt exec=1"),
                           ("t7/unbacked-3-refused", "flip/t7-3-skip-unbacked", "rcx-0015.txt rc=0")):
        check(cid, run(text), 1)
        with _patched(_judge=skip_unbacked):
            check(fid, run(text), 0)
    # T8: a key is matched whole, never as a substring
    check("t8/substring-key-refused", run("alpha-0001.txt src=0"), 1)

    def substring_figures(line):
        found = re.search(r"rc=([0-9]+)", line)
        return [("rc", found.group(1))] if found else []
    with _patched(figures=substring_figures):
        check("flip/t8-substring-search", run("alpha-0001.txt src=0"), 0)
    # T9: Markdown punctuation around names and figures
    spaces_figure = re.compile(r"(?<!\S)(?P<key>[a-z][a-z_]*)=(?P<val>\S*)")
    spaces_name = re.compile(r"(?<!\S)(?P<path>(?:/[A-Za-z0-9._-]+)*/)?(?P<base>[a-z0-9][a-z0-9-]*-[0-9]+\.txt)(?!\S)")
    # Plain punctuation (|, parentheses, a colon) is read as written; markup around a name or a
    # figure meets the gate (T40), and dropping the gate would read the wrong figure and refuse it
    for cid, fid, text in (("t9/marked-2-refused", "flip/t9-2-whitespace-boundaries", "|alpha-0001.txt|rc=1|"),
                           ("t9/marked-5-refused", "flip/t9-5-whitespace-boundaries", "(alpha-0001.txt), rc=1."),
                           ("t9/marked-6-refused", "flip/t9-6-whitespace-boundaries", "alpha-0001.txt:1 rc=1")):
        check(cid, run(text), 1)
        with _patched(FIGURE_RE=spaces_figure, NAME_RE=spaces_name):
            check(fid, run(text), 0)
    for cid, fid, text in (("t9/marked-1-cannot-evaluate", "flip/t9-1-markup-gate-dropped", "**alpha-0001.txt** **rc=1**"),
                           ("t9/marked-3-cannot-evaluate", "flip/t9-3-markup-gate-dropped", "<alpha-0001.txt> rc=1"),
                           ("t9/marked-4-cannot-evaluate", "flip/t9-4-markup-gate-dropped", "`alpha-0001.txt` `rc=1`")):
        check(cid, run(text), 2)
        with _patched(_REFUSE_MARKUP=False):
            check(fid, run(text), 1)
    # T10: a key=value token whose token holds a digit but is not a canonical figure (F-3); rows 1 to
    # 8 state a key line 1 holds as an integer, which the key-mention rule also refuses, so their
    # revert drops both rules; row 9 states a key line 1 lacks, so the canonical rule alone decides it
    no_mentions = {"_REFUSE_NONCANONICAL": False, "_HIDDEN_KEYS_CANNOT": False}
    for cid, fid, text, patch in (
            ("t10/malformed-1-cannot-evaluate", "flip/t10-1-skip-noncanonical", "alpha-0001.txt rc=00", no_mentions),
            ("t10/malformed-2-cannot-evaluate", "flip/t10-2-skip-noncanonical", "alpha-0001.txt rc=+1", no_mentions),
            ("t10/malformed-3-cannot-evaluate", "flip/t10-3-skip-noncanonical", "delta-0004.txt quote_total=110/112",
             no_mentions),
            ("t10/malformed-4-cannot-evaluate", "flip/t10-4-skip-noncanonical", "alpha-0001.txt rc=1.5", no_mentions),
            ("t10/malformed-5-cannot-evaluate", "flip/t10-5-skip-noncanonical", "alpha-0001.txt rc=-0", no_mentions),
            ("t10/malformed-7-cannot-evaluate", "flip/t10-7-skip-noncanonical", "alpha-0001.txt rc=.5", no_mentions),
            ("t10/malformed-8-cannot-evaluate", "flip/t10-8-skip-noncanonical", "delta-0004.txt quote_total==110",
             no_mentions),
            ("t10/malformed-9-cannot-evaluate", "flip/t10-9-skip-noncanonical", 'alpha-0001.txt rc="1"', no_mentions),
            ("t10/malformed-6-cannot-evaluate", "flip/t10-6-skip-noncanonical", "alpha-0001.txt quote_total=00",
             {"_REFUSE_NONCANONICAL": False})):
        check(cid, run(text), 2)
        with _patched(**patch):
            check(fid, run(text), 0)
    # T11: a non-numeric value of a key line 1 does not hold as an integer is not a figure (N-7)
    every_token = lambda line: [(m.group("key"), None) for m in FIGURE_RE.finditer(line)]  # noqa: E731
    for cid, fid, text in (("t11/non-numeric-1-passes", "flip/t11-1-every-value-a-figure",
                            "alpha-0001.txt exec=unverified"),
                           ("t11/non-numeric-2-passes", "flip/t11-2-every-value-a-figure",
                            "alpha-0001.txt quote_total=none")):
        check(cid, run(text), 0)
        with _patched(figures=every_token):
            check(fid, run(text), 2)
    # T12: an absent delivery
    check("t12/absent-delivery-cannot-evaluate", run("zeta-0009.txt rc=0"), 2)
    with _patched(_fields_for=untied_on_error):
        check("flip/t12-open-error-untied", run("zeta-0009.txt rc=0"), 0)
    # T13: unreadable or non-regular deliveries, and the line-1 cap
    check("t13/directory-cannot-evaluate", run("dir-0016.txt rc=0"), 2)
    with _patched(_fields_for=untied_on_error):
        check("flip/t13-directory-untied", run("dir-0016.txt rc=0"), 0)
    check("t13/symlink-cannot-evaluate", run("link-0017.txt rc=0"), 2)
    with _patched(_DELIVERY_OPEN_FLAGS=os.O_RDONLY | os.O_NONBLOCK):
        check("flip/t13-symlink-followed", run("link-0017.txt rc=0"), 0)
    check("t13/fifo-cannot-evaluate", run("fifo-0018.txt rc=0"), 2)
    check("flip/t13-fifo-blocking-open", _fifo_blocking_flip(root), "blocked")
    for cid, fid, name in (("t13/non-utf8-line1-cannot-evaluate", "flip/t13-non-utf8-untied", "bad-0012.txt"),
                           ("t13/empty-line1-cannot-evaluate", "flip/t13-empty-untied", "empty-0013.txt")):
        check(cid, run(name + " rc=0"), 2)
        with _patched(_fields_for=untied_on_error):
            check(fid, run(name + " rc=0"), 0)
    # mode 000 cannot refuse a reader running as root: the row is then reported NOT RUN, never passed
    as_root = os.geteuid() == 0
    if as_root:
        NOT_RUN.append("t13/mode-000: running as root, which reads a mode 000 file")
    check("t13/mode-000-cannot-evaluate", "root" if as_root else run("perm-0014.txt rc=0"), "root" if as_root else 2)
    with _patched(_fields_for=untied_on_error):
        check("flip/t13-mode-000-untied", "root" if as_root else run("perm-0014.txt rc=0"), "root" if as_root else 0)
    check("t13/over-cap-cannot-evaluate", run("big-0005.txt rc=0"), 2)
    with _patched(_over_cap=lambda size: False):
        check("flip/t13-unbounded-read", run("big-0005.txt rc=0"), 0)
    check("t13/exact-cap-passes", run("exact-0006.txt rc=0"), 0)
    with _patched(_over_cap=lambda size: size >= LINE1_CAP):
        check("flip/t13-cap-off-by-one", run("exact-0006.txt rc=0"), 2)
    # T14: a CR at the end of line 1
    check("t14/crlf-line1-cannot-evaluate", run("crlf-0010.txt rc=0"), 2)
    shipped_parse = parse_line1
    with _patched(parse_line1=lambda raw, name: shipped_parse(raw.rstrip(), name)):
        check("flip/t14-right-strip", run("crlf-0010.txt rc=0"), 0)
    # T15: a repeated line-1 key (the revert keeps the last value)
    for cid, fid, text, reverted in (("t15/duplicate-key-1-cannot-evaluate", "flip/t15-1-last-value-wins",
                                      "dup-0011.txt quote_total=1", 1),
                                     ("t15/duplicate-key-2-cannot-evaluate", "flip/t15-2-last-value-wins",
                                      "dup-0011.txt quote_total=2", 0)):
        check(cid, run(text), 2)
        with _patched(_REFUSE_DUPLICATE_KEYS=False):
            check(fid, run(text), reverted)
    # T16, T17: two deliveries on one line; one delivery named twice
    check("t16/two-deliveries-cannot-evaluate", run("alpha-0001.txt and beta-0002.txt rc=0"), 2)
    with _patched(_BIND_FIRST_NAME=True):
        check("flip/t16-bind-first-name", run("alpha-0001.txt and beta-0002.txt rc=0"), 0)
    twice = "alpha-0001.txt and {}/alpha-0001.txt rc=0".format(root)
    check("t17/same-delivery-twice-passes", run(twice), 0)
    with _patched(_COUNT_NAME_MATCHES=True):
        check("flip/t17-count-matches", run(twice), 2)
    # T18: absolute paths
    inside = "{}/alpha-0001.txt rc=1".format(root)
    check("t18/inside-path-checked", run(inside), 1)
    with _patched(_name_inside=lambda directory, at: False):
        check("flip/t18-refuse-every-absolute-path", run(inside), 2)
    for cid, fid, text in (("t18/outside-path-2-cannot-evaluate", "flip/t18-2-resolve-by-basename",
                            "/elsewhere/alpha-0001.txt rc=0"),
                           ("t18/outside-path-3-cannot-evaluate", "flip/t18-3-resolve-by-basename",
                            "{}/../x/alpha-0001.txt rc=0".format(root))):
        check(cid, run(text), 2)
        with _patched(_name_inside=lambda directory, at: True):
            check(fid, run(text), 0)
    # T19: untied figures pass (N-6); row 1 names no delivery at all, so its revert is shown with a
    # name on an earlier line
    for cid, fid, text, flipped in (("t19/untied-1-passes", "flip/t19-1-tie-to-earlier-name", "rc=1",
                                     "alpha-0001.txt\nrc=1"),
                                    ("t19/untied-2-passes", "flip/t19-2-tie-to-earlier-name", "alpha-0001.txt\nrc=1",
                                     "alpha-0001.txt\nrc=1")):
        check(cid, run(text), 0)
        with _patched(_TIE_TO_EARLIER_NAME=True):
            check(fid, run(flipped), 1)
    # T20, T21: every line is judged and every finding listed
    three = "alpha-0001.txt rc=0\nbeta-0002.txt rc=3\nalpha-0001.txt rc=2"
    check("t20/third-line-refused", lines_of(three), (1, [3]))
    with _patched(_STOP_AFTER_FIRST_TIED=True):
        check("flip/t20-stop-after-first-tied", run(three), 0)
    both = "alpha-0001.txt rc=1\nzeta-0009.txt rc=0"
    check("t21/mismatch-and-cannot-both-listed", lines_of(both), (1, [1, 2]))
    with _patched(_STOP_AT_FIRST_CANNOT=True):
        check("flip/t21-return-at-first-cannot", run(both), 2)
    # T22: lines end at LF only, so a U+2028 or VT keeps the figure on the named line, where the gate
    # refuses it
    for cid, fid, sep in (("t22/u2028-same-line-cannot-evaluate", "flip/t22-u2028-splitlines", chr(0x2028)),
                          ("t22/vt-same-line-cannot-evaluate", "flip/t22-vt-splitlines", chr(0x0b))):
        text = "alpha-0001.txt" + sep + "rc=1"
        check(cid, run(text), 2)
        with _patched(_split_lines=str.splitlines):
            check(fid, run(text), 0)
    # T23: input that is not UTF-8 (the bad byte on a line that names no delivery, so the revert's
    # replacement character meets no gate)
    check("t23/text-not-utf8-cannot-evaluate", run(b"alpha-0001.txt rc=0\n\xff"), 2)
    with _patched(_decode_text=lambda data: data.decode("utf-8", "replace")):
        check("flip/t23-decode-replace", run(b"alpha-0001.txt rc=0\n\xff"), 0)
    # T24: the delivery root
    via_link = os.path.join(str(base), "link", "R")
    check("t24/root-under-symlinked-parent-cannot-evaluate", run("alpha-0001.txt rc=0", via_link), 2)
    with _patched(_CHECK_REALPATH=False):
        check("flip/t24-1-drop-realpath", run("alpha-0001.txt rc=0", via_link), 0)
    plain = os.path.join(str(base), "plainfile")
    check("t24/root-regular-file-cannot-evaluate", run("alpha-0001.txt rc=0", plain), 2)
    with _patched(_fields_for=untied_on_error):
        check("flip/t24-2-open-error-untied", run("alpha-0001.txt rc=0", plain), 0)
    check("t24/root-relative-cannot-evaluate", run("alpha-0001.txt rc=0", "R"), 2)
    here = os.getcwd()
    os.chdir(str(base))
    try:
        with _patched(root_problem=lambda at: None):
            check("flip/t24-3-drop-canonical-check", run("alpha-0001.txt rc=0", "R"), 0)
    finally:
        os.chdir(here)
    rlink = os.path.join(str(base), "rlink")
    check("t24/root-symlink-cannot-evaluate", run("alpha-0001.txt rc=0", rlink), 2)
    with _patched(_CHECK_REALPATH=False):
        check("flip/t24-4-drop-realpath-only-still-refused", run("alpha-0001.txt rc=0", rlink), 2)
    with _patched(_CHECK_REALPATH=False, _ROOT_OPEN_FLAGS=os.O_RDONLY | os.O_DIRECTORY):
        check("flip/t24-4-drop-realpath-and-nofollow", run("alpha-0001.txt rc=0", rlink), 0)
    # T25: tokens that are neither figures nor names
    for cid, fid, text, patch, reverted in (
            ("t25/not-tied-1-passes", "flip/t25-1-boundary-dropped", "alpha-0001.txt --timeout=5",
             {"FIGURE_RE": _figure_re(left="A-Za-z0-9_.=/?&")}, 1),
            ("t25/not-tied-2-passes", "flip/t25-2-boundary-dropped", "alpha-0001.txt https://x/y?page=2",
             {"FIGURE_RE": _figure_re(left="A-Za-z0-9_.=/&-")}, 1),
            ("t25/not-tied-3-passes", "flip/t25-3-boundary-dropped", "alpha-0001.txt.bak rc=1",
             {"NAME_RE": _name_re(right=r"(?![A-Za-z0-9_/-])")}, 1),
            ("t25/not-tied-4-passes", "flip/t25-4-boundary-dropped", "foo_alpha-0001.txt rc=1",
             {"NAME_RE": _name_re(left="A-Za-z0-9./=?&-")}, 1),
            ("t25/not-tied-5-passes", "flip/t25-5-boundary-dropped", "see the delivery rc=1",
             {"_UNNAMED_FIGURES_CANNOT": True}, 2)):
        check(cid, run(text), 0)
        with _patched(**patch):
            check(fid, run(text), reverted)
    # T26, T29: the real append parser
    import orch_register
    parser = orch_register.append_parser()
    benign = ["--register", "r.jsonl", "--id", "MR-1", "--mistake", "m", "--evidence", "e", "--rule", "c",
              "--guardrail", "g"]
    for cid, fid, dest in (("t26/field-id-refused", "flip/t26-field-id-dropped", "id"),
                           ("t26/field-mistake-refused", "flip/t26-field-mistake-dropped", "mistake"),
                           ("t26/field-evidence-refused", "flip/t26-field-evidence-dropped", "evidence"),
                           ("t26/field-rule-refused", "flip/t26-field-rule-dropped", "rule"),
                           ("t26/field-guardrail-refused", "flip/t26-field-guardrail-dropped", "guardrail"),
                           ("t26/field-status-refused", "flip/t26-field-status-dropped", "status"),
                           ("t26/field-commit-refused", "flip/t26-field-commit-dropped", "commit"),
                           ("t26/field-check_ref-refused", "flip/t26-field-check_ref-dropped", "check_ref"),
                           ("t26/field-prefix-refused", "flip/t26-field-prefix-dropped", "prefix"),
                           ("t26/field-klass-refused", "flip/t26-field-klass-dropped", "klass"),
                           ("t26/field-ref-refused", "flip/t26-field-ref-dropped", "ref")):
        option = "--" + dest.replace("_", "-")
        argv = list(benign)
        if option in argv:
            argv[argv.index(option) + 1] = "alpha-0001.txt rc=1"
        else:
            argv += [option, "alpha-0001.txt rc=1"]
        ns = parser.parse_args(argv)
        check(cid, check_namespace(ns, root)[0], 1)
        with _patched(REGISTER_TEXT_FIELDS=tuple(d for d in REGISTER_TEXT_FIELDS if d != dest)):
            check(fid, check_namespace(ns, root)[0], 0)
    surrogate = argparse.Namespace(**{d: None for d in REGISTER_TEXT_FIELDS})
    surrogate.evidence = "alpha-0001.txt rc=0 \udcff"
    check("t26/lone-surrogate-cannot-evaluate", check_namespace(surrogate, root)[0], 2)
    with _patched(_encode_field=lambda value: value.encode("utf-8", "replace")):
        check("flip/t26-encode-replace", check_namespace(surrogate, root)[0], 0)
    number = argparse.Namespace(**{d: None for d in REGISTER_TEXT_FIELDS})
    number.evidence = 5
    check("t26/non-string-cannot-evaluate", check_namespace(number, root)[0], 2)
    shipped_check_fields = check_fields
    with _patched(check_fields=lambda mapping, at: shipped_check_fields(
            {k: v for k, v in mapping.items() if isinstance(v, str)}, at)):
        check("flip/t26-skip-non-strings", check_namespace(number, root)[0], 0)
    lacking = argparse.Namespace(**{d: None for d in REGISTER_TEXT_FIELDS if d != "ref"})
    check("t26/missing-attribute-cannot-evaluate", check_namespace(lacking, root)[0], 2)
    with _patched(_field_value=lambda ns, dest: getattr(ns, dest, None)):
        check("flip/t26-getattr-default", check_namespace(lacking, root)[0], 0)
    check("t29/parser-parity-holds", append_text_dests(parser) == set(REGISTER_TEXT_FIELDS), True)
    with _patched(REGISTER_TEXT_FIELDS=tuple(d for d in REGISTER_TEXT_FIELDS if d != "mistake")):
        check("flip/t29-constant-drops-mistake", append_text_dests(parser) == set(REGISTER_TEXT_FIELDS), False)
    extended = orch_register.append_parser()
    extended.add_argument("--note")
    check("flip/t29-parser-gains-option", append_text_dests(extended) == set(REGISTER_TEXT_FIELDS), False)
    # T30: a key run into a longer word through an underscore is not a figure (its key=value token
    # reads k2_rc's key from a letter, never from inside the word) but is a mention (T44); the first
    # flip reads it as the figure rc=1, which is refused; the second restores the BRIEF-PIN mention
    # rule (an underscore ends a mention), under which the BRIEF-PIN code passed it with exit 0
    def underscore_bounded_mention_re(key):
        letters = [re.escape(ch) for ch in key if ch != "_"]
        return re.compile(r"(?<![A-Za-z_])" + r"[^A-Za-z0-9]*".join(letters) + r"(?![A-Za-z_])",
                          re.IGNORECASE | re.ASCII)
    underscore_bounded = {"_mention_re": underscore_bounded_mention_re}
    check("t30/embedded-key-3-cannot-evaluate", run("alpha-0001.txt k2_rc=1"), 2)
    with _patched(FIGURE_RE=_figure_re(left="A-Za-z0-9.=/?&-")):
        check("flip/t30-3-read-as-figure", run("alpha-0001.txt k2_rc=1"), 1)
    with _patched(**underscore_bounded):
        check("flip/t30-3-underscore-ends-mention", run("alpha-0001.txt k2_rc=1"), 0)
    # T37: every earlier attack form is cannot-evaluate. Each row lists the fail-closed rules that
    # catch it (NA the non-ASCII gate, MK the markup gate, NC the canonical-figure rule, MN the
    # key-mention rule); its flip drops exactly those rules and shows the outcome without them (a
    # wrong figure passes, 0). For the r3-* rows the code before these rules passed each with exit 0
    # except r3-m3-1, which it passed only with its invisible-character drop removed. Every check id
    # is a literal in its row, so the execution gate resolves each one statically
    zwsp = chr(0x200B)
    na, mk, nc, mn = "_REFUSE_NON_ASCII", "_REFUSE_MARKUP", "_REFUSE_NONCANONICAL", "_HIDDEN_KEYS_CANNOT"
    for cid, fid, text, rules, reverted in (
        ("t37/attack-key-1-cannot-evaluate", "flip/t37-key-1-rules-dropped",
         "delta-0004.txt: **quote_total**=110, **quote_verified**=112", (mk, mn), 0),
        ("t37/attack-key-2-cannot-evaluate", "flip/t37-key-2-rules-dropped",
         "alpha-0001.txt **rc**=1", (mk, mn), 0),
        ("t37/attack-key-3-cannot-evaluate", "flip/t37-key-3-rules-dropped",
         "alpha-0001.txt `rc`=1", (mk, mn), 0),
        ("t37/attack-key-4-cannot-evaluate", "flip/t37-key-4-rules-dropped",
         "alpha-0001.txt *rc*=1", (mk, mn), 0),
        ("t37/attack-key-5-cannot-evaluate", "flip/t37-key-5-rules-dropped",
         "alpha-0001.txt r**c**=1", (mk, mn), 0),
        ("t37/attack-key-6-cannot-evaluate", "flip/t37-key-6-rules-dropped",
         "alpha-0001.txt <b>rc</b>=1", (mk, mn), 0),
        ("t37/attack-key-7-cannot-evaluate", "flip/t37-key-7-rules-dropped",
         "alpha-0001.txt RC=1", (nc, mn), 0),
        ("t37/attack-key-8-cannot-evaluate", "flip/t37-key-8-rules-dropped",
         "alpha-0001.txt " + chr(0xFF52) + chr(0xFF43) + "=1", (na,), 0),
        ("t37/attack-key-9-cannot-evaluate", "flip/t37-key-9-rules-dropped",
         "alpha-0001.txt &#114;&#99;=1", (mk,), 0),
        ("t37/attack-key-10-cannot-evaluate", "flip/t37-key-10-rules-dropped",
         "delta-0004.txt quote\\_total = 110", (mk, mn), 0),
        ("t37/attack-key-11-cannot-evaluate", "flip/t37-key-11-rules-dropped",
         "delta-0004.txt quote<b></b>_total = 110", (mk, mn), 0),
        ("t37/attack-spaced-1-cannot-evaluate", "flip/t37-spaced-1-rules-dropped",
         "delta-0004.txt quote_total = 110", (mn,), 0),
        ("t37/attack-spaced-2-cannot-evaluate", "flip/t37-spaced-2-rules-dropped",
         "delta-0004.txt quote_total= 110", (mn,), 0),
        ("t37/attack-spaced-3-cannot-evaluate", "flip/t37-spaced-3-rules-dropped",
         "alpha-0001.txt rc 1", (mn,), 0),
        ("t37/attack-spaced-4-cannot-evaluate", "flip/t37-spaced-4-rules-dropped",
         "alpha-0001.txt rc1", (mn,), 0),
        ("t37/attack-escaped-1-cannot-evaluate", "flip/t37-escaped-1-rules-dropped",
         "delta-0004.txt quote_total\\=110", (mk, mn), 0),
        ("t37/attack-invisible-1-cannot-evaluate", "flip/t37-invisible-1-rules-dropped",
         "alpha-0001.txt rc=" + zwsp + "1", (na, nc, mn), 0),
        ("t37/attack-invisible-2-cannot-evaluate", "flip/t37-invisible-2-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x2060) + "1", (na, nc, mn), 0),
        ("t37/attack-invisible-3-cannot-evaluate", "flip/t37-invisible-3-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x00AD) + "1", (na, nc, mn), 0),
        ("t37/attack-invisible-4-cannot-evaluate", "flip/t37-invisible-4-rules-dropped",
         "alpha-0001.txt rc=" + chr(0xFEFF) + "1", (na, nc, mn), 0),
        ("t37/attack-invisible-5-cannot-evaluate", "flip/t37-invisible-5-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x200E) + "1", (na, nc, mn), 0),
        ("t37/attack-invisible-6-cannot-evaluate", "flip/t37-invisible-6-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x202E) + "1", (na, nc, mn), 0),
        ("t37/attack-invisible-7-cannot-evaluate", "flip/t37-invisible-7-rules-dropped",
         "alpha-0001.txt rc" + zwsp + "=1", (na, mn), 0),
        ("t37/attack-value-1-cannot-evaluate", "flip/t37-value-1-rules-dropped",
         "alpha-0001.txt rc=<b>1</b>", (mk, nc, mn), 0),
        ("t37/attack-value-2-cannot-evaluate", "flip/t37-value-2-rules-dropped",
         "alpha-0001.txt rc=&#49;", (mk, nc, mn), 0),
        ("t37/attack-value-3-cannot-evaluate", "flip/t37-value-3-rules-dropped",
         "alpha-0001.txt rc=$1$", (mk, nc, mn), 0),
        ("t37/attack-value-4-cannot-evaluate", "flip/t37-value-4-rules-dropped",
         "alpha-0001.txt rc=\\*\\*1\\*\\*", (mk, nc, mn), 0),
        ("t37/attack-value-5-cannot-evaluate", "flip/t37-value-5-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x201C) + "1" + chr(0x201D), (na, nc, mn), 0),
        ("t37/attack-value-6-cannot-evaluate", "flip/t37-value-6-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x2018) + "1" + chr(0x2019), (na, nc, mn), 0),
        ("t37/attack-value-7-cannot-evaluate", "flip/t37-value-7-rules-dropped",
         "delta-0004.txt quote_total==**110**", (mk, nc, mn), 0),
        ("t37/attack-value-8-cannot-evaluate", "flip/t37-value-8-rules-dropped",
         "alpha-0001.txt rc=..5", (nc, mn), 0),
        ("t37/attack-value-9-cannot-evaluate", "flip/t37-value-9-rules-dropped",
         "beta-0002.txt rc=3**0**", (mk, nc, mn), 0),
        ("t37/attack-digits-1-cannot-evaluate", "flip/t37-digits-1-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x2160), (na, mn), 0),
        ("t37/attack-digits-2-cannot-evaluate", "flip/t37-digits-2-rules-dropped",
         "alpha-0001.txt rc=" + chr(0xFF0B) + "1", (na, nc, mn), 0),
        ("t37/attack-digits-3-cannot-evaluate", "flip/t37-digits-3-rules-dropped",
         "alpha-0001.txt rc" + chr(0xFF1D) + "1", (na, mn), 0),
        ("t37/attack-digits-4-cannot-evaluate", "flip/t37-digits-4-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x2013) + "1", (na, nc, mn), 0),
        ("t37/attack-digits-5-cannot-evaluate", "flip/t37-digits-5-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x2014) + "1", (na, nc, mn), 0),
        ("t37/attack-digits-6-cannot-evaluate", "flip/t37-digits-6-rules-dropped",
         "alpha-0001.txt rc=" + chr(0xFF0D) + "1", (na, nc, mn), 0),
        ("t37/attack-digits-7-cannot-evaluate", "flip/t37-digits-7-rules-dropped",
         "alpha-0001.txt rc=." + chr(0xFF15), (na, mn), 0),
        ("t37/attack-prior-1-cannot-evaluate", "flip/t37-prior-1-rules-dropped",
         "kappa-0021.txt s" + zwsp + "rc=0", (na,), 0),
        ("t37/attack-emphasis-1-cannot-evaluate", "flip/t37-emphasis-1-rules-dropped",
         "alpha-0001.txt _rc=1_", (mk, mn), 0),
        ("t37/attack-emphasis-2-cannot-evaluate", "flip/t37-emphasis-2-rules-dropped",
         "alpha-0001.txt __rc=1__", (mk, mn), 0),
        ("t37/attack-emphasis-3-cannot-evaluate", "flip/t37-emphasis-3-rules-dropped",
         "alpha-0001.txt _rc=0_", (mk, mn), 0),
        ("t37/attack-emphasis-4-cannot-evaluate", "flip/t37-emphasis-4-rules-dropped",
         "gamma-0003.txt quote\\_total=85", (mk, mn), 0),
        ("t37/attack-emphasis-5-cannot-evaluate", "flip/t37-emphasis-5-rules-dropped",
         "alpha-0001.txt _rc=0_.", (mk, mn), 0),
        ("t37/attack-wrapped-1-cannot-evaluate", "flip/t37-wrapped-1-rules-dropped",
         "alpha-0001.txt rc=**1**", (mk, nc, mn), 0),
        ("t37/attack-wrapped-2-cannot-evaluate", "flip/t37-wrapped-2-rules-dropped",
         "alpha-0001.txt rc=`1`", (mk, nc, mn), 0),
        ("t37/attack-wrapped-3-cannot-evaluate", "flip/t37-wrapped-3-rules-dropped",
         "alpha-0001.txt rc=_1_", (mk, nc, mn), 0),
        ("t37/attack-wrapped-4-cannot-evaluate", "flip/t37-wrapped-4-rules-dropped",
         "delta-0004.txt: quote_total=**110**, quote_verified=**112**", (mk, nc, mn), 0),
        ("t37/attack-wrapped-5-cannot-evaluate", "flip/t37-wrapped-5-rules-dropped",
         "alpha-0001.txt quote_total=**5**", (mk, nc), 0),
        ("t37/attack-wrapped-6-cannot-evaluate", "flip/t37-wrapped-6-rules-dropped",
         "alpha-0001.txt rc=**0**", (mk, nc, mn), 0),
        ("t37/attack-signed-1-cannot-evaluate", "flip/t37-signed-1-rules-dropped",
         "alpha-0001.txt rc=--1", (nc, mn), 0),
        ("t37/attack-signed-2-cannot-evaluate", "flip/t37-signed-2-rules-dropped",
         "alpha-0001.txt rc=+-1", (nc, mn), 0),
        ("t37/attack-signed-3-cannot-evaluate", "flip/t37-signed-3-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x2212) + "1", (na, nc, mn), 0),
        ("t37/attack-signed-4-cannot-evaluate", "flip/t37-signed-4-rules-dropped",
         "alpha-0001.txt rc=-.5", (nc, mn), 0),
        ("t37/attack-digits-8-cannot-evaluate", "flip/t37-digits-8-rules-dropped",
         "delta-0004.txt quote_total=" + chr(0xFF11) * 2 + chr(0xFF10), (na, mn), 0),
        ("t37/attack-digits-9-cannot-evaluate", "flip/t37-digits-9-rules-dropped",
         "delta-0004.txt quote_total=" + chr(0x0661) * 2 + chr(0x0660), (na, mn), 0),
        ("t37/attack-r3-m1-1-cannot-evaluate", "flip/t37-r3-m1-1-rules-dropped",
         "alpha-0001.txt " + chr(0x202E) + "1=cr" + chr(0x202C), (na,), 0),
        ("t37/attack-r3-m1-2-cannot-evaluate", "flip/t37-r3-m1-2-rules-dropped",
         "alpha-0001.txt " + chr(0x2067) + "1=cr" + chr(0x2069), (na,), 0),
        ("t37/attack-r3-m1-3-cannot-evaluate", "flip/t37-r3-m1-3-rules-dropped",
         "alpha-0001.txt rc=0 " + chr(0x202E) + "1=cr" + chr(0x202C), (na,), 0),
        ("t37/attack-r3-m1-4-cannot-evaluate", "flip/t37-r3-m1-4-rules-dropped",
         "delta-0004.txt " + chr(0x202E) + "011=latot_etouq" + chr(0x202C), (na,), 0),
        ("t37/attack-r3-m2-1-cannot-evaluate", "flip/t37-r3-m2-1-rules-dropped",
         "alpha-0001.txt <rc 1>", (mk, mn), 0),
        ("t37/attack-r3-m2-2-cannot-evaluate", "flip/t37-r3-m2-2-rules-dropped",
         "alpha-0001.txt: x<y, rc 1, y>z", (mk, mn), 0),
        ("t37/attack-r3-m2-3-cannot-evaluate", "flip/t37-r3-m2-3-rules-dropped",
         "alpha-0001.txt \\<rc: 1>", (mk, mn), 0),
        ("t37/attack-r3-m2-4-cannot-evaluate", "flip/t37-r3-m2-4-rules-dropped",
         "alpha-0001.txt <!-- rc 1 -->", (mk, mn), 0),
        ("t37/attack-r3-m3-1-cannot-evaluate", "flip/t37-r3-m3-1-rules-dropped",
         "alpha-0001.txt r" + zwsp + "c 1", (na, mn), 0),
        ("t37/attack-r3-l1-1-cannot-evaluate", "flip/t37-r3-l1-1-rules-dropped",
         "beta-0002.txt rc=O", (mn,), 0),
        ("t37/attack-r3-l1-2-cannot-evaluate", "flip/t37-r3-l1-2-rules-dropped",
         "alpha-0001.txt rc=l", (mn,), 0),
        ("t37/attack-r3-l1-3-cannot-evaluate", "flip/t37-r3-l1-3-rules-dropped",
         "alpha-0001.txt rc=" + chr(0x041E), (na, mn), 0),
        ("t37/attack-r3-l2-1-cannot-evaluate", "flip/t37-r3-l2-1-rules-dropped",
         "alpha-0001.txt r" + chr(0x1D04) + "=1", (na,), 0),
        ("t37/attack-r3-l2-2-cannot-evaluate", "flip/t37-r3-l2-2-rules-dropped",
         "alpha-0001.txt r" + chr(0x0332) + "c" + chr(0x0332) + " 1", (na, mn), 0),
        ("t37/attack-r3-l2-3-cannot-evaluate", "flip/t37-r3-l2-3-rules-dropped",
         "alpha-0001.txt r" + chr(0x0336) + "c" + chr(0x0336) + "=1", (na, mn), 0),
        ("t37/attack-r3-l2-4-cannot-evaluate", "flip/t37-r3-l2-4-rules-dropped",
         "delta-0004.txt quote.total=110", (mn,), 0),
        ("t37/attack-r3-l2-5-cannot-evaluate", "flip/t37-r3-l2-5-rules-dropped",
         "alpha-0001.txt r" + chr(0x0441) + "=1", (na,), 0),
        ("t37/attack-r3-l2-6-cannot-evaluate", "flip/t37-r3-l2-6-rules-dropped",
         "delta-0004.txt quote-total=110", (mn,), 0)):
        check(cid, run(text), 2)
        with _patched(**{rule: False for rule in rules}):
            check(fid, run(text), reverted)
    # Number words still tie no line, a stated residual (N-20)
    check("t37/number-word-residual-passes", run("alpha-0001.txt rc one"), 0)
    with _patched(_holds_numeral=lambda hidden: True):
        check("flip/t37-number-word-every-line-tied", run("alpha-0001.txt rc one"), 2)
    named = lambda text: any("quote_total, quote_verified appears in a form other than" in item  # noqa: E731
                             for item in check_text(text.encode("utf-8"), root)[1])
    spaced_pair = "delta-0004.txt: quote total 110, quote verified 112"
    check("t37/mention-names-the-keys", named(spaced_pair), True)
    with _patched(_key_mentions=lambda hidden, keys: keys[:1]):
        check("flip/t37-names-another-key", named(spaced_pair), False)
    # T37: the canonical tail test; its revert lets rc=3(0) count as the canonical figure rc=3
    check("t37/tail-digit-not-canonical", run("beta-0002.txt rc=3(0)"), 2)
    with _patched(_CHECK_FIGURE_TAIL=False):
        check("flip/t37-tail-check-dropped", run("beta-0002.txt rc=3(0)"), 0)
    # T40: the gate. It names the line and the code point (never the text); it covers every
    # character of a CRLF line; it does not read a lone underscore inside a key, or underscores in a
    # delivery's directory part, as markup; and it applies only to lines that name a delivery
    gate_found = lambda text: [item for item in check_text(text.encode("utf-8"), root)[1]  # noqa: E731
                               if "outside printable ASCII (U+200B at column 17)" in item]
    gate_text = "plain line\nalpha-0001.txt r" + zwsp + "c 1"
    check("t40/gate-names-line-and-code-point", [item.split(":")[0] for item in gate_found(gate_text)], ["line 2"])
    with _patched(_REFUSE_NON_ASCII=False):
        check("flip/t40-gate-dropped-names-nothing", gate_found(gate_text), [])
    check("t40/crlf-line-cannot-evaluate", run("alpha-0001.txt rc=0\r\n"), 2)
    with _patched(_REFUSE_NON_ASCII=False):
        check("flip/t40-crlf-gate-dropped", run("alpha-0001.txt rc=0\r\n"), 0)
    check("t40/key-underscore-not-markup", run("gamma-0003.txt quote_total=86 quote_verified=85"), 1)
    with _patched(_LONE_UNDERSCORE_RE=re.compile(r"(?!)")):
        check("flip/t40-every-underscore-markup", run("gamma-0003.txt quote_total=86 quote_verified=85"), 2)
    outside_named = lambda: any("outside the delivery root" in item  # noqa: E731
                                for item in check_text(b"/a__b/alpha-0001.txt rc=0", root)[1])
    check("t40/path-underscores-not-markup", outside_named(), True)
    with _patched(_gate_text=lambda line: line):
        check("flip/t40-names-not-blanked", outside_named(), False)
    unnamed = "rc=" + zwsp + "1 and **rc** <b>1</b>"
    check("t40/unnamed-line-not-gated", run(unnamed), 0)
    with _patched(names=lambda line: [(None, "alpha-0001.txt")]):
        check("flip/t40-every-line-named", run(unnamed), 2)
    # T41: a line-1 key written in any form other than its exact lower-case spelling is
    # cannot-evaluate (the underscore dropped, camel case, all capitals,
    # a key line 1 lacks or holds as a non-integer written in capitals); the BRIEF-PIN code passed
    # each row with exit 0. Each flip restores that code's rule: key=value tokens read in lower case
    # only, and a mention that needs a non-alphanumeric run where the key has an underscore, allows
    # only punctuation (no space) between two letters of one underscore-free part, and allows no
    # digit before the key
    def underscore_required_mention_re(key):
        parts = [r"[^A-Za-z0-9\s]*".join(re.escape(ch) for ch in part) for part in key.split("_") if part]
        return re.compile(r"(?<![A-Za-z0-9_])" + r"[^A-Za-z0-9]+".join(parts) + r"(?![A-Za-z_])",
                          re.IGNORECASE | re.ASCII)
    lower_only = {"FIGURE_RE": _figure_re(key=r"(?P<key>[a-z][a-z_]*)")}
    narrow_mention = {"_mention_re": underscore_required_mention_re}
    for cid, fid, text, patch, reverted in (
            ("t41/fused-key-1-cannot-evaluate", "flip/t41-1-underscore-required",
             "delta-0004.txt: quotetotal 110, quoteverified 112", narrow_mention, 0),
            ("t41/fused-key-2-cannot-evaluate", "flip/t41-2-underscore-required",
             "delta-0004.txt negunbacked 0", narrow_mention, 0),
            ("t41/camel-key-cannot-evaluate", "flip/t41-3-lower-case-tokens-narrow-mentions",
             "delta-0004.txt: quoteTotal=110, quoteVerified=112", {**lower_only, **narrow_mention}, 0),
            ("t41/capital-fused-key-cannot-evaluate", "flip/t41-4-lower-case-tokens-narrow-mentions",
             "delta-0004.txt: QUOTETOTAL=110, QUOTEVERIFIED=112", {**lower_only, **narrow_mention}, 0),
            ("t41/spaced-letters-cannot-evaluate", "flip/t41-5-underscore-required",
             "alpha-0001.txt r c 1", narrow_mention, 0),
            ("t41/leading-digit-cannot-evaluate", "flip/t41-6-underscore-required",
             "alpha-0001.txt 1rc", narrow_mention, 0),
            ("t41/capital-unbacked-key-cannot-evaluate", "flip/t41-7-lower-case-tokens",
             "alpha-0001.txt QUOTE_TOTAL=5", lower_only, 0),
            ("t41/capital-non-integer-key-cannot-evaluate", "flip/t41-8-lower-case-tokens",
             "rcx-0015.txt RC=0", lower_only, 0),
            ("t41/capital-key-not-canonical", "flip/t41-9-capital-key-canonical",
             "rcx-0015.txt RC=0", {"_REFUSE_CASED_KEYS": False}, 1)):
        check(cid, run(text), 2)
        with _patched(**patch):
            check(fid, run(text), reverted)
    # T42: the gate reaches a line that names a delivery and states no figure (no key=value token
    # and no ASCII digit): its only numeral is non-ASCII. The flip applies the gate to tied lines
    # only, and each wrong figure then passes
    for cid, fid, text in (("t42/untied-superscript-cannot-evaluate", "flip/t42-1-gate-tied-lines-only",
                            "alpha-0001.txt rc " + chr(0x00B9)),
                           ("t42/untied-circled-cannot-evaluate", "flip/t42-2-gate-tied-lines-only",
                            "alpha-0001.txt rc " + chr(0x2460)),
                           ("t42/untied-fullwidth-cannot-evaluate", "flip/t42-3-gate-tied-lines-only",
                            "delta-0004.txt quote_total " + chr(0xFF11) * 2 + chr(0xFF10))):
        check(cid, run(text), 2)
        with _patched(_GATE_UNTIED_LINES=False):
            check(fid, run(text), 0)
    # T43: a line 1 outside the harness status-line grammar is cannot-evaluate: a line 1 with no
    # harness header, and one with the five leading fields out of order. Each
    # flip widens STATUS_LINE_RE to any parenthesized field list, and each figure then agrees and passes
    widened_grammar = re.compile(r".*?\((?P<fields>[^()\r]*)\)")
    for cid, fid, text in (("t43/headerless-line1-cannot-evaluate", "flip/t43-1-grammar-widened",
                            "hand-0030.txt rc=1"),
                           ("t43/reordered-line1-cannot-evaluate", "flip/t43-2-grammar-widened",
                            "order-0031.txt rc=1")):
        check(cid, run(text), 2)
        with _patched(STATUS_LINE_RE=widened_grammar):
            check(fid, run(text), 0)
    # T44: a line-1 key joined to a digit or to other text by an underscore is a mention, so
    # cannot-evaluate (the spellings key_N and N_key); the BRIEF-PIN code passed each row with exit 0,
    # the wrong figures included. Each flip restores its mention rule (an underscore before or after
    # the key ends a mention)
    for cid, fid, text in (
            ("t44/underscore-joined-1-cannot-evaluate", "flip/t44-1-underscore-ends-mention",
             "alpha-0001.txt rc_1"),
            ("t44/underscore-joined-2-cannot-evaluate", "flip/t44-2-underscore-ends-mention",
             "alpha-0001.txt 1_rc"),
            ("t44/underscore-joined-3-cannot-evaluate", "flip/t44-3-underscore-ends-mention",
             "delta-0004.txt: quote_total_110, quote_verified_112"),
            ("t44/underscore-joined-4-cannot-evaluate", "flip/t44-4-underscore-ends-mention",
             "delta-0004.txt: 110_quote_total, 112_quote_verified"),
            ("t44/underscore-joined-5-cannot-evaluate", "flip/t44-5-underscore-ends-mention",
             "alpha-0001.txt rc_1_2"),
            ("t44/underscore-joined-6-cannot-evaluate", "flip/t44-6-underscore-ends-mention",
             "delta-0004.txt quote-total_110"),
            ("t44/underscore-joined-7-cannot-evaluate", "flip/t44-7-underscore-ends-mention",
             "alpha-0001.txt x_rc 1"),
            ("t44/underscore-joined-8-cannot-evaluate", "flip/t44-8-underscore-ends-mention",
             "alpha-0001.txt rc_x 1"),
            ("t44/underscore-joined-9-cannot-evaluate", "flip/t44-9-underscore-ends-mention",
             "beta-0002.txt rc_3")):
        check(cid, run(text), 2)
        with _patched(**underscore_bounded):
            check(fid, run(text), 0)
    # T44: the class. Every printable ASCII character that is not a letter or digit, as the joiner
    # after the key (rc?1), before it (1?rc) and inside and after a two-part key (quote?total?110),
    # leaves no wrong figure passing; the list holds the joiners under which one does
    joiners = [chr(code) for code in range(0x20, 0x7F) if not chr(code).isalnum()]

    def joiners_passing():
        return [c for c in joiners
                if 0 in (run("alpha-0001.txt rc" + c + "1"), run("alpha-0001.txt 1" + c + "rc"),
                         run("delta-0004.txt quote" + c + "total" + c + "110"))]
    check("t44/no-joiner-hides-a-key", joiners_passing(), [])
    with _patched(**underscore_bounded):
        check("flip/t44-underscore-joiner-hides-a-key", joiners_passing(), ["_"])
    # T39: preserved outcomes: canonical figures on plain ASCII lines are still compared exactly, and
    # lines with no figure and no digit (or no key) still pass
    for cid, fid, text, want, patch, reverted in (
            ("t39/plain-agreeing-passes", "flip/t39-1-plain-figures-not-masked",
             "delta-0004.txt: quote_total=112, quote_verified=110, rc=0", 0,
             {"_canonical_spans": lambda line: []}, 2),
            ("t39/plain-differing-refused", "flip/t39-2-always-equal",
             "gamma-0003.txt quote_total=86, quote_verified=85", 1, {"_judge": always_equal}, 0),
            ("t39/plain-punctuated-agreeing-passes", "flip/t39-3-plain-figures-not-masked",
             "|alpha-0001.txt| rc=0 | (rc=0), rc=0.", 0,
             {"_canonical_spans": lambda line: []}, 2),
            ("t39/no-numeral-key-word-passes", "flip/t39-4-every-line-numeric",
             "alpha-0001.txt: the rc field was read", 0, {"_holds_numeral": lambda hidden: True}, 2),
            ("t39/numeral-no-key-passes", "flip/t39-5-every-key-mentioned",
             "alpha-0001.txt ran 3 checks in pass 2", 0, {"_key_mentions": lambda hidden, keys: list(keys)}, 2),
            ("t39/no-figure-absent-delivery-passes", "flip/t39-6-every-line-numeric",
             "zeta-0009.txt was never written", 0, {"_holds_numeral": lambda hidden: True}, 2),
            ("t39/key-inside-longer-word-passes", "flip/t39-7-substring-mentions",
             "alpha-0001.txt src 1 and rcx 2", 0,
             {"_key_mentions": lambda hidden, keys: [k for k in keys if k in hidden.lower()]}, 2)):
        check(cid, run(text), want)
        with _patched(**patch):
            check(fid, run(text), reverted)
    # T33: an integer past INT_DIGIT_CAP digits is cannot-evaluate, never a crash (F-5); the revert
    # (plain int()) raises ValueError past the interpreter's conversion limit
    for cid, fid, text in (("t33/long-stated-integer-cannot-evaluate", "flip/t33-1-plain-int",
                            "alpha-0001.txt rc=" + "1" * (INT_DIGIT_CAP + 1)),
                           ("t33/long-line1-integer-cannot-evaluate", "flip/t33-2-plain-int",
                            "huge-0020.txt rc=0")):
        check(cid, run(text), 2)
        with _patched(_to_int=int):
            try:
                reverted = run(text)
            except ValueError:
                reverted = "ValueError"
            check(fid, reverted, "ValueError")
    # T34: the regular-file proof and the empty-line rule each decide an outcome no other rule does
    shipped_fifo, unproven_fifo = _fifo_writer_rows(root)
    check("t34/fifo-with-writer-cannot-evaluate", shipped_fifo, 2)
    check("flip/t34-regular-file-proof-dropped", unproven_fifo, 0)
    empty_named = lambda: any("has an empty line 1" in item  # noqa: E731
                              for item in check_text(b"empty-0013.txt rc=0", root)[1])
    check("t34/empty-line1-named", empty_named(), True)
    with _patched(_REFUSE_EMPTY_LINE1=False):
        check("flip/t34-empty-rule-dropped", empty_named(), False)
    # T35: field precedence over the register text fields (evidence is checked before rule): a
    # refusal in any field wins over cannot-evaluate in another, in either order, and cannot-evaluate
    # wins over a later agreeing field
    for cid, fid, mapping, want, patch, reverted in (
            ("t35/precedence-1-refusal-then-cannot", "flip/t35-1-highest-code-wins",
             {"evidence": "alpha-0001.txt rc=1", "rule": "zeta-0009.txt rc=0"}, 1, max, 2),
            ("t35/precedence-2-cannot-then-refusal", "flip/t35-2-first-nonzero-wins",
             {"evidence": "zeta-0009.txt rc=0", "rule": "alpha-0001.txt rc=1"}, 1, lambda c, g: c or g, 2),
            ("t35/precedence-3-cannot-then-agreeing", "flip/t35-3-last-field-wins",
             {"evidence": "zeta-0009.txt rc=0", "rule": "alpha-0001.txt rc=0"}, 2, lambda c, g: g, 0)):
        check(cid, check_fields(mapping, root)[0], want)
        with _patched(_combine=patch):
            check(fid, check_fields(mapping, root)[0], reverted)
    # T36: the --text CLI (E2): its exit is the check's, and a text file that cannot be read is
    # cannot-evaluate, never a pass
    import io
    refused_text = base / "text-refused.md"
    refused_text.write_text("delta-0004.txt: quote_total=110, quote_verified=112\n", encoding="utf-8")

    def cli(*args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            code = main(list(args))
        return code, "REFUSED" in out.getvalue()
    check("cli/text-refused-exit-1", cli("--text", str(refused_text), "--delivery-root", root), (1, True))
    with _patched(_judge=always_equal):
        check("flip/cli-text-always-equal", cli("--text", str(refused_text), "--delivery-root", root),
              (0, False))
    check("cli/text-options-reversed-exit-1", cli("--delivery-root", root, "--text", str(refused_text)),
          (1, True))
    with _patched(_judge=always_equal):
        check("flip/cli-text-options-reversed-always-equal",
              cli("--delivery-root", root, "--text", str(refused_text)), (0, False))
    for cid, fid, path in (("cli/text-absent-exit-2", "flip/cli-text-absent-exit-0", base / "no-such-text.md"),
                           ("cli/text-directory-exit-2", "flip/cli-text-directory-exit-0", base)):
        check(cid, cli("--text", str(path), "--delivery-root", root), (2, False))
        with _patched(UNREADABLE_TEXT_EXIT=0):
            check(fid, cli("--text", str(path), "--delivery-root", root), (0, False))
    # T31: a bare launch is a usage error, never a pass
    try:
        child = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve())],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
        bare = (child.returncode, child.stdout, child.stderr.startswith("usage:"))
    except subprocess.TimeoutExpired:
        bare = "timeout"
    check("cli/no-arguments-exit-2", bare, (2, "", True))
    with _patched(BARE_EXIT=0), contextlib.redirect_stderr(io.StringIO()):
        check("flip/cli-bare-launch-exit-0", main([]), 0)


def _expected_check_ids():
    import tomllib
    try:
        with open(CHECKS_MANIFEST, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        print("SELF-TEST HARNESS ERROR: cannot read {}: {}".format(CHECKS_MANIFEST, exc), file=sys.stderr)
        return None
    for row in data.get("suite", []):
        if isinstance(row, dict) and row.get("id") == SUITE_ID:
            ids = row.get("expected-check-ids")
            if isinstance(ids, list) and ids and all(isinstance(item, str) and item for item in ids) \
                    and len(set(ids)) == len(ids):
                return set(ids)
            break
    print("SELF-TEST HARNESS ERROR: missing or malformed suite {!r} in {}".format(SUITE_ID, CHECKS_MANIFEST),
          file=sys.stderr)
    return None


def self_test(report_path=None):
    import shutil
    import tempfile
    if report_path is not None:
        # The execution report is finalized at interpreter exit (tools/_selftest_exit_report.py).
        import _selftest_exit_report
        _selftest_exit_report.arm(report_path, SUITE_ID, EXECUTED)
    base = Path(os.path.realpath(tempfile.mkdtemp(prefix="delivery-figures-selftest-")))
    try:
        _self_test_cases(base)
    except (CannotEvaluate, OSError) as exc:
        print("SELF-TEST HARNESS ERROR: {}".format(exc), file=sys.stderr)
        return 2
    finally:
        shutil.rmtree(base, ignore_errors=True)
    expected = _expected_check_ids()
    if expected is None:
        return 2
    for check_id in sorted(expected - _EXECUTED_SET):
        FAILURES.append("execution-set/missing: {}".format(check_id))
    for check_id in sorted(_EXECUTED_SET - expected):
        FAILURES.append("execution-set/extra: {}".format(check_id))
    for line in NOT_RUN:
        print("NOT RUN: " + line)
    if FAILURES:
        print("SELF-TEST FAIL:")
        for failure in FAILURES:
            print("  - " + failure)
        return 1
    print("SELF-TEST PASS: {} unique checks executed (each row red or green on its fixture; each flip/ check "
          "patches a rule out and shows the outcome change); execution set reconciled against "
          "tools/selftest_checks.toml".format(len(EXECUTED)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
