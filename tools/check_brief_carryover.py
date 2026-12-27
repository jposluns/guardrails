#!/usr/bin/env python3
"""Brief carry-over lint (BRIEF-CARRYOVER-LINT): refuse a rendered worker brief that still carries a token of
the brief it was copied from, and resolve every pin line it holds against a named checkout.

  check_brief_carryover.py --old FILE --old-sha256 HEX --new FILE [--keep FILE] [--checkout DIR]
      carry-over mode, for a brief copied from another: scan the new brief for tokens of the old one, and
      resolve its pin lines
  check_brief_carryover.py --pins-only --new FILE --checkout DIR
      pin mode, for a brief drafted with no copy source: resolve its pin lines only
  check_brief_carryover.py
      validate this tool's own static tables; no brief is evaluated, no input is read and no git is run
  check_brief_carryover.py --self-test [--execution-report ABS_PATH]
      the self-test (suite brief-carryover-selftest)

Exit: 0 clean (carry-over mode: no unkept carried token and every pin line resolved; pin mode: at least one
pin line and every pin value resolved); 1 a carried token that no keep entry exempts (carry-over mode only);
2 cannot evaluate (usage, an unreadable, missing, non-regular, oversized, non-UTF-8 or blank input, a copy
source whose digest is not the recorded one, a bad keep file, any pin failure, a count or round number over
COUNT_DIGITS_MAX digits, an unexpected error, a summary line that stdout refuses). Exit 2 takes precedence over
exit 1; every HARD and INFO line found is still printed, within the output bounds below, except when the
arguments, an input, the keep file or an over-long number stops the run first.

Bounds. A brief that names no pin label (below) runs no pin reader; one that names any runs them all, and when
the sum of the squared lengths of its lines, in its decoded text or in its raw text, is over PIN_WORK_MAX (12
times PIN_LINE_MAX squared) that is a pin failure, exit 2, with no pin line read. At most PIN_VALUES_MAX (64)
distinct pin values are looked up, and no git read starts once more than PIN_RESOLVE_SECONDS (60) seconds have
passed since resolution started; the pin value that meets either bound is a pin failure, exit 2, and no later
value is resolved. After a git read that fails for the whole checkout (git not launched or timed out, or
refusing the checkout for its ownership), no later pin value is resolved. A keep reason over
KEEP_REASON_MAX characters is a bad keep file. A count or round number over COUNT_DIGITS_MAX digits is exit 2.
Each kept key prints one INFO line, so the report is at most one line per HARD occurrence and one per kept key,
after two lines that name the old and the new brief's paths once; HARD and INFO lines name the briefs as "old
brief line N" and "new brief line N", never by path. Output is bounded: every line that a lint run, a usage
error or a bare launch writes is cut to at most LINE_BYTES_MAX (8192) bytes and its newline, and report lines past DIAG_LINES_MAX (200) lines or DIAG_BYTES_MAX (65536) bytes
in all are left out, counted by one line before the summary; the exit and the summary count them as before.

Rules.
  Copy-source binding: --old-sha256 is the SHA-256 the sender recorded when it made the copy; the --old bytes
    must hash to it.
  Tokens, read from every line of the old brief and every line of the new one (prose, code and fences alike):
    FILE   a word (a run of characters other than space and tab), the text after its first "=", with quotes,
           backticks, "*", and a leading "(", "[" or "<" stripped, then a possessive "'s" and a line citation
           (":72", ":72-:74", ":12:5", backticked or with U+2013) stripped, these strips repeated until none
           applies; its last path part, stripped the same way, must hold an ASCII letter and either end in a
           short file suffix with a digit in the stem, or end in "-" and 3 or more digits with a digit before
           that hyphen. Compared by that last part, exactly.
    HEX    a bounded run of 7 to 40 or exactly 64 hex characters holding a digit and a letter a to f, bounded
           meaning that the character before it is not a letter, digit, "_" or "-" and the character after it is
           not a letter, digit or "_"; two match when one is a prefix of the other (case folded).
    LINES  a number then "lines" (line counts), compared by value.
    ROUND  a round, gate, plan, leg or fix noun and its number, an ordinal word or number before the noun, or
           the joined plan-and-number shape; compared by noun and number.
    PATH   an absolute path with a part holding a digit, starting a word or right after its first "=", stripped
           as FILE strips its word; a new path that equals an old one or extends it by whole parts matches.
  Keep file (carry-over mode): line 1 is "RENDER-SHA256: <the new brief's SHA-256>"; every later non-blank line
    that does not start with "#" is CLASS<TAB>TOKEN<TAB>REASON<TAB>LINE. TOKEN is the class's key as written
    above (a line count as its number alone, a round phrase as its noun, one space and its number, a FILE or
    PATH key that holds "=", read after an earlier "=" of its word, whole, as it is reported; the strips run
    until none applies, so a FILE or PATH key is accepted as TOKEN exactly as a HARD line reports it), and
    LINE is the exact raw text of a new-brief line. An entry exempts an occurrence only of its class, with its
    exact key, on a line whose whole raw text is LINE. A malformed, duplicate or unused entry, or a LINE that is
    no line of the new brief, or a REASON over KEEP_REASON_MAX characters, is exit 2. Each kept key prints one
    INFO line after the scan, at its first occurrence, with the count of the occurrences it kept.
  Pin lines (both modes): every line the existing lint's P3 reads as a pin, a pin label with a bad value or a
    look-alike, every line its P9 reader reads or refuses as a hand-back base declaration, and every line that
    opens with BRIEF-PIN, REVIEWED HEAD, REVIEW-PIN or ORCH-RESULT-BASE once folded (NFKC, dashes read as "-",
    case ignored) and once markup, backticks, table pipes, emphasis and whitespace are skipped. The tool's own
    canonical pattern and label helper read the brief's decoded text, the text P3 reads. Only a column-zero
    "<LABEL>: <value>" line, read with the same value by the reader its label has, is resolved; every other such
    line is exit 2. BRIEF-PIN and REVIEWED HEAD take 7 to 40 or 64 lower-case hex digits and the resolved commit
    must begin with the value; ORCH-RESULT-BASE takes P9's form and its equality test; REVIEW-PIN takes exactly
    40 or 64 lower-case hex digits that equal the commit they resolve to. BRIEF-PIN lines agree with each other,
    REVIEWED HEAD lines with the first BRIEF-PIN line (P3's own rules) and, with no BRIEF-PIN line, with each
    other; ORCH-RESULT-BASE and REVIEW-PIN lines each agree with their first line. A pin line with no --checkout,
    and in pin mode a brief with no canonical pin line, is exit 2. --checkout must be an absolute directory that
    holds a ".git" entry and that git confirms as its own top level.

Sender contract. Run the tool once for each rendered leg, on the exact bytes that are queued, after the last
edit to them: the final per-family text, wrapper included, never the body before it is wrapped. --old is the
earlier leg's final per-family text as it was sent, with the digest recorded when it was sent, before the new leg
was copied from it. Use carry-over mode whenever the leg was copied from an earlier brief, and pin mode only for a
leg drafted with no copy source. Write the keep file after the final bytes exist, entry by entry by hand with its
own reason; never derive keep entries from this tool's HARD lines. A bare launch is not a lint: it evaluates no
brief, and its OK line says so. Queue only on exit 0; exits 1 and 2, and any other status, stop the leg.

Residual. In carry-over mode it compares two texts. It does not know which values are right for this run. It
misses:
- a stale token that is not in the brief passed as --old (copied from an older brief, typed from memory, or the
  wrong old brief passed);
- a stale fact restated in other words, a cardinal written as words (plan forty-seven), the ordinals first and
  second, an all-digit or all-letter commit id, a token split across a line break, and a shape outside the five
  classes;
- among those shapes: a plural round noun followed by its number, a round noun joined to its number by a hyphen
  or a "#", a round noun joined by a hyphen to the word before it (fix-round or QA-gate, then a space and the
  number), a file name in "_" emphasis, a file name or path glued to a character it does not strip (it strips
  quotes, backticks, "*", "(", "[" and "<" at the start of a word only, and quotes, backticks, "*" and
  ".,;:)!?]>" at its end), among them a bare file name as the target of a Markdown inline link, [text](name):
  "](" is inside the word, so its key, when it is one, is the whole text](name and matches only that same text
  (a target that holds a "/" is still read by its last path part), and a bare
  worktree name such as a hypothetical wt-demo-r4 that is neither an absolute path nor a file name; a token split
  across a line break in one brief only is missed too;
- a hex id glued to the text around it, so that the run is not bounded: a letter, digit, "_" or "-" right before
  it, or a letter, digit or "_" right after it. Among these are the diff file name shape
  demo-cum-<id>-<head>.diff, which is read only as one whole FILE token, so a stale <id> beside an updated <head>
  is missed, and the git-describe shape v1.1-12-g<id>, which no class reads (<id> stands for the hex id);
- a new path that names a parent directory of an old path: only a new path equal to an old one or below it by
  whole parts matches, so with a hypothetical old /srv/demo/wt-r08/tools/x.py the new /srv/demo/wt-r08 is missed;
- for the two word classes, FILE and PATH, a token joined to the word before or after it by a space other than
  space or tab (a no-break space, for example): the joined text is one word. Where the other brief writes the
  token apart, it is missed. Where both briefs hold the same joined text, it is caught only if the joined word is
  itself a file name the tool reads, as when a word is joined before a file name; a file name joined to the word
  after it and a path joined to the word before it are missed even when both briefs hold them. HEX, LINES and
  ROUND are bounded matches, not words, so such a space next to them does not hide them; but a round word joined
  to its number that way, and a line count whose number and "lines" are joined that way, are missed, since those
  classes need a space or tab inside the token. A path that holds a space is read only up to the space, and a
  line count written with a malformed comma group is missed;
- in the old brief, a token glued to another word by a line separator other than LF: the old brief is not read
  with the new brief's reader, so such a separator is read as an ordinary character;
- a token in the old brief that holds a format character inside code: the new brief is read with that character
  removed and the old brief is not, so the two keys differ;
- a claim made without reading the code, and a hand-merge regression.

It over-refuses a legitimate value that equals the old one until it is kept. Standing text that holds a token in
every run (a worktree path with a digit, a seed file name, a count such as 4 lines, a review pin that has not
moved, or a shared name such as a hypothetical notes2026.md) is refused every time unless kept again. The old
brief is the earlier leg's sent text, wrapper included, so standing wrapper text is refused the same way. Keeps
are bound to one render, so this costs a fresh keep file for each rendered leg; that is the price of keeps that
cannot be copied forward.

Keep entries are trusted. Each names one exact line text, and every kept key prints an INFO line. A reason
can still be wrong, and this tool cannot tell an entry written by hand from one generated from its own HARD
lines; the sender must never generate them. An entry covers every line that has exactly its text, so a kept line
repeated word for word is kept wherever it stands. That includes a line whose text stands both in a fenced
example and outside it. Two lines that differ only by a format character inside code are different lines for a
keep. A keep token is written as the class's key: a line count as its number alone, a round phrase as its noun,
one space and its number.

The copy-source digest proves only that --old is the file whose digest the caller supplied. If the caller computes
that digest from the same wrong file at lint time, it proves nothing.

Pin mode (--pins-only) checks the pin lines only and scans for no carried token. The caller chooses the mode: a
caller that runs pin mode on a brief that was in fact copied skips the carry-over scan, and nothing in this tool
can tell. Pin mode on a brief with no pin line is exit 2, never a pass.

The pin check proves that a value resolves, as a commit id, to a commit in the named checkout. It does not prove
that this is the intended commit:
- a short value that resolves to the wrong commit with the same prefix passes;
- a wrong --checkout that happens to hold the commit passes;
- a stale value that still names a commit in the checkout passes the pin check; only the carry-over scan, in
  carry-over mode, finds it, and only when the old brief holds it.

--checkout must be a directory that holds a .git entry and that git confirms as its own top level, so a
subdirectory of a checkout, a directory whose .git entry git does not accept, and a bare repository are exit 2,
whether or not the brief has a pin line.

The pin reads are hermetic against system and global git configuration, not against the checkout's own. The one
read that confirms --checkout as a top level is not: it keeps the caller's home, its configuration directory and
its on-disk git configuration, so the caller's git configuration can change whether a checkout is confirmed.

Only column-zero BRIEF-PIN:, REVIEWED HEAD:, REVIEW-PIN: and ORCH-RESULT-BASE: lines are resolved. Every other
line that the existing lint's P3 or P9 reads as a pin, or that opens with one of those labels once folded and once
its markup is skipped, is exit 2:
- a bold or italic label, a list bullet, a numbered or heading marker, no colon, "=" for the colon, or text after
  the value: P3 accepts each of these for its labels, and each is exit 2 here;
- a pin value in upper-case hex: P3 reads it, and it is exit 2 here;
- a REVIEW-PIN value that is not a full 40 or 64 hex id: no existing lint reads that label, so its rule is this
  tool's own;
- the four labels are compared with each other only where the existing lint compares them: REVIEWED HEAD with the
  first BRIEF-PIN line (and, with none, with the other REVIEWED HEAD lines); BRIEF-PIN, REVIEW-PIN and
  ORCH-RESULT-BASE are not compared with each other, and REVIEWED HEAD is not compared with REVIEW-PIN or
  ORCH-RESULT-BASE;
- a label spelt another way (BRIEF_PIN, Brief pin, REVIEW_PIN) is not read;
- a new brief the existing lint's reader refuses (a carriage return or another line separator than LF, a format
  character outside code, or text its shared declaration parser cannot read) is exit 2 here too.

The pin readers run only on a brief that names a pin label: one of the four labels, in any case, in the decoded or
the raw text, as it is or folded as above (REVIEWED HEAD with any whitespace between its words). Each reader here
matches one of those labels in its line, so a brief that names none runs none of them, the existing lint's
PreflightText included; in pin mode it is then exit 2 for want of a pin line, as before. That the hint finds
every line a reader reads is checked by the self-test on its fixture lines and folded look-alikes only. A brief that names one, even in
prose (the reviewed head), runs them all, and then a decoded or raw text whose squared line lengths sum to over
PIN_WORK_MAX is exit 2. A line of 28377 characters (the integer square root of PIN_WORK_MAX) fits that budget
when the squared lengths of the other lines sum to at most 52239.

A pin line is read alone. A pin whose value is wrapped onto the next line is judged by the part on the pin line.
For BRIEF-PIN and REVIEWED HEAD, if that part is 7 to 40 lower-case hex digits that resolve as a commit id and that
the resolved commit begins with, the line passes and the rest of the value is not read, so a wrong full value
wrapped after a correct short prefix passes. For REVIEW-PIN and ORCH-RESULT-BASE the part must itself be a full id
equal to the commit it resolves to. A pin line left with no value is exit 2.

After the first ORCH-RESULT-BASE line the existing lint's P9 reader refuses, no ORCH-RESULT-BASE line is resolved
and the later ones get no verdict of their own from P9; the run is exit 2 either way.

Exit 0 here does not mean the verifier delivery checker accepts the brief. That checker reads the same BRIEF-PIN
with a narrower rule: exactly one line, a repeated identical line refused too, holding a full 40-hex id. This tool
follows P3, which allows 7 to 40 or 64 hex digits and repeated agreeing lines, so such a brief passes here and is
CANNOT_EVALUATE there. That checker reads no REVIEW-PIN line.

A summary line that stdout refuses (a pipe with no reader, for example) is exit 2: the stream is first pointed at
the null device, so the interpreter's final flush of the unwritten line does not replace the exit. If the null
device cannot be opened, that final flush can still fail and end the process with Python's own exit 120. A
usage error whose message stderr refuses, and a bare launch whose one line its stream refuses, are exit 2 the
same way.

It protects only briefs it is run on, on the bytes that are sent: the final text of each leg, wrapper included. No
launcher in this repository calls it. Run alone, it is advisory; it blocks only where the sender refuses to send
on exit 1 or 2.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_brief_carryover.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import bisect
import contextlib
import hashlib
import io
import itertools
import math
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import check_brief_capability as cbc  # noqa: E402  (P3's and P9's readers, the brief reader, the git read)
    import _selftest_exit_report  # noqa: E402,F401  (the execution report; unarmed, exit_with is sys.exit)
    import _git_fixture_env  # noqa: E402,F401  (the self-test's fixture git lifecycle)
    import check_mistakes_register  # noqa: E402  (confirmed_root, the checkout top-level confirmation)
except Exception:  # an import failure is never exit 1, which is kept for a carry-over
    import os
    try:
        sys.stderr.write("error: check_brief_carryover.py cannot import its sibling modules. Nothing was run "
                         "(cannot evaluate).\n")
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

EXIT_OK, EXIT_REFUSE, EXIT_CANNOT_EVALUATE = cbc.EXIT_OK, cbc.EXIT_REFUSE, cbc.EXIT_CANNOT_EVALUATE
MAX_BYTES = cbc.MAX_BYTES
CannotEvaluate = cbc.CannotEvaluate
NAME = "check_brief_carryover"
CLASSES = ("FILE", "HEX", "LINES", "ROUND", "PATH")
PIN_LABELS = ("BRIEF-PIN", "REVIEWED HEAD", "REVIEW-PIN", "ORCH-RESULT-BASE")
VALUE_FLAGS = ("--old", "--old-sha256", "--new", "--keep", "--checkout")
SHA256_RE = re.compile(r"[0-9a-f]{64}", re.ASCII)
RENDER_RE = re.compile(r"RENDER-SHA256: ([0-9a-f]{64})", re.ASCII)
SHORT_PIN_RE = re.compile(r"[0-9a-f]{7,40}|[0-9a-f]{64}", re.ASCII)
FULL_ID_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}", re.ASCII)
LINE_OF_RE = re.compile(r"line ([0-9]+):", re.ASCII)
EXCERPT = 160
# The tool's global work and output bounds. The pin check reads no text whose squared line lengths sum to
# over PIN_WORK_MAX, judged on the decoded and on the raw text apart (the readers it shares with the existing
# lint are slower than linear in a line's length, so the budget is quadratic; it is the sum for 12 lines of
# PIN_LINE_MAX characters, no more than the earlier per-line cap of PIN_LINE_MAX allowed within the brief
# ceiling decode_brief enforces, and the production code now reads PIN_LINE_MAX only as that unit and by that
# earlier cap, which the self-test's revert rows restore; the self-test also sizes and filters its fixtures by
# it); a keep reason holds at most
# KEEP_REASON_MAX characters (each kept key prints it once); a count or round number holds at most
# COUNT_DIGITS_MAX digits (640 is the least limit an interpreter can set on int() of a digit string, so int()
# never refuses a number this tool reads). Each bound is exit 2 that names it, never a partial read.
PIN_LINE_MAX = 8192
PIN_WORK_MAX = 12 * PIN_LINE_MAX * PIN_LINE_MAX
KEEP_REASON_MAX = 200
COUNT_DIGITS_MAX = 640
# The pin resolution's aggregate bounds. decode_brief refuses a text over 102400 bytes (MAX_TEXT_BYTES,
# tools/_input_declarations.py), which leaves room for 5389 BRIEF-PIN lines of 19 bytes (the label, a space, 7
# hex digits and LF), each a distinct value and so one git read with its own timeout (GIT_READ_TIMEOUT in
# tools/check_brief_capability.py). At most PIN_VALUES_MAX distinct pin values are looked up, and no git read
# starts once more than PIN_RESOLVE_SECONDS have passed since resolution started; the value that meets either
# bound is a pin failure at its line, and no later pin value is resolved.
# After a read that fails for the whole checkout (_checkout_wide), no later pin value is resolved either. Pin
# lines are resolved in line order and the summary names the first failure by line, so that stop leaves the
# summary as it was: the rest of the loop could only add failures at later lines. A cap or deadline stop is a new
# failure at its line, which the summary names when no failure is recorded at an earlier line.
PIN_VALUES_MAX = 64
PIN_RESOLVE_SECONDS = 60
# The output bounds. Every line that a lint run, a usage error or a bare launch writes (_write and _render), on
# stdout or stderr, is cut to at most LINE_BYTES_MAX bytes of the stream's encoding (exact for an encoding without
# state, such as UTF-8; see _render), its newline excluded; a cut line ends with a note of how many of its bytes
# it kept, and the note counts within LINE_BYTES_MAX. The report
# lines of a lint run (the two lines that name the old and the new brief's paths, written once before the first
# HARD or INFO line, and the HARD and INFO lines) are printed while they number at most DIAG_LINES_MAX and their
# bytes, newlines included, sum to at most DIAG_BYTES_MAX; from the first report line that would pass either
# bound on, every report line is left out, and one line before the summary counts them. A line left out still
# counts for the exit and the summary, so a cut report exits as the whole report would. No HARD or INFO line
# repeats either path. So a lint run's stdout holds at most DIAG_BYTES_MAX bytes of report lines, then at most
# the left-out line and the summary, each at most LINE_BYTES_MAX bytes and a newline.
LINE_BYTES_MAX = 8192
DIAG_LINES_MAX = 200
DIAG_BYTES_MAX = 1 << 16
# A text that may hold a pin line: a pin label, in any case (the case-insensitive pattern and the upper-cased
# text, each on the text as it is and folded as label_opens folds a line), with any whitespace in REVIEWED
# HEAD. Every reader the pin check runs needs one of these in its line, so a text with none skips the pin
# check, the existing lint's readers included.
PIN_HINT_RE = re.compile("|".join(re.escape(label).replace(r"\ ", r"\s+") for label in PIN_LABELS),
                         re.IGNORECASE)

# Token classes. Bounded: the character before is not in [A-Za-z0-9_-] and the character after is not in
# [A-Za-z0-9_]. No pattern uses a word-character class; horizontal whitespace is written [ \t].
HEX_RE = re.compile(r"(?<![A-Za-z0-9_-])([0-9A-Fa-f]{64}|[0-9A-Fa-f]{7,40})(?![A-Za-z0-9_])", re.ASCII)
LINES_RE = re.compile(r"(?<![A-Za-z0-9_,.-])([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)[ \t]+lines(?![A-Za-z0-9_])",
                      re.ASCII | re.IGNORECASE)
LINES_LOOSE_RE = re.compile(r"(?<![A-Za-z0-9_-])([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)[ \t]+lines(?![A-Za-z0-9_])",
                            re.ASCII | re.IGNORECASE)
NOUNS = "round|gate|plan|legs|leg|fix"
# The leading zeros of a round number: an atomic group of each "0" that a digit follows, never given back, so
# the number group starts where "0*" before it would leave it, and a digit run that the lookahead after it
# refuses is read once, not split every way between the two quantifiers.
ZEROS = r"(?>(?:0(?=[0-9]))*)"
ROUND_RE = re.compile(r"(?<![A-Za-z0-9_-])(" + NOUNS + r")[ \t]+" + ZEROS + r"([0-9]+)(?![A-Za-z0-9_])",
                      re.ASCII | re.IGNORECASE)
ROUND_LOOSE_RE = re.compile(r"(" + NOUNS + r")[ \t]+" + ZEROS + r"([0-9]+)(?![A-Za-z0-9_])",
                            re.ASCII | re.IGNORECASE)
PLAN_JOINED_RE = re.compile(r"(?<![A-Za-z0-9_-])plan" + ZEROS + r"([0-9]+)(?![A-Za-z0-9_])",
                            re.ASCII | re.IGNORECASE)
# The same three patterns with "0*" before the number: a run of zeros that the lookahead refuses is split every
# way between "0*" and "[0-9]+", so it costs time quadratic in its length. They are read only with the
# digit-run-linear seam off and by the self-test's equivalence rows.
ROUND_ZEROS_RE = re.compile(r"(?<![A-Za-z0-9_-])(" + NOUNS + r")[ \t]+0*([0-9]+)(?![A-Za-z0-9_])",
                            re.ASCII | re.IGNORECASE)
ROUND_LOOSE_ZEROS_RE = re.compile(r"(" + NOUNS + r")[ \t]+0*([0-9]+)(?![A-Za-z0-9_])", re.ASCII | re.IGNORECASE)
PLAN_JOINED_ZEROS_RE = re.compile(r"(?<![A-Za-z0-9_-])plan0*([0-9]+)(?![A-Za-z0-9_])",
                                  re.ASCII | re.IGNORECASE)
_UNIT_ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth")
_TEENS = ("tenth", "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth",
          "eighteenth", "nineteenth")
_TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_TENS_ORDINALS = ("twentieth", "thirtieth", "fortieth", "fiftieth", "sixtieth", "seventieth", "eightieth",
                  "ninetieth")


def _ordinal_words():
    """{word: number} for the ordinal words third to ninety-ninth."""
    words = {}
    for number, word in enumerate(_UNIT_ORDINALS[2:], 3):
        words[word] = number
    for number, word in enumerate(_TEENS, 10):
        words[word] = number
    for index, tens in enumerate(_TENS):
        words[_TENS_ORDINALS[index]] = 20 + 10 * index
        for unit, word in enumerate(_UNIT_ORDINALS, 1):
            words["{}-{}".format(tens, word)] = 20 + 10 * index + unit
    return words


ORDINAL_WORDS = _ordinal_words()
ORDINAL_RE = re.compile(r"(?<![A-Za-z0-9_-])(" + "|".join(sorted(ORDINAL_WORDS, key=len, reverse=True))
                        + r"|[0-9]+(?:st|nd|rd|th))[ \t]+(round|gate|legs|leg|fix)(?![A-Za-z0-9_])",
                        re.ASCII | re.IGNORECASE)
SUFFIX_RE = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,5}$", re.ASCII)
# The serial-stem rule as a pattern: searched unanchored, it retries ".*-" from every digit, so a stem with a
# long digit run and no hyphen costs time quadratic in its length. It is read only with the serial-stem-linear
# seam off and by the self-test's equivalence row; _serial_stem gives its verdict in linear time.
SERIAL_STEM_RE = re.compile(r"[0-9].*-[0-9]{3,}$", re.ASCII)
SERIAL_TAIL_RE = re.compile(r"[0-9]{3,}", re.ASCII)
CITATION_RE = re.compile(r":[0-9]+(?:`?[-\N{EN DASH}]`?:?[0-9]+)?$", re.ASCII)
LEAD_STRIP = "\"'`*\N{LEFT SINGLE QUOTATION MARK}\N{LEFT DOUBLE QUOTATION MARK}"
TRAIL_STRIP = "\"'`*.,;:)!?\N{RIGHT SINGLE QUOTATION MARK}\N{RIGHT DOUBLE QUOTATION MARK}"
ATTACHED_LEAD = "([<"
ATTACHED_TRAIL = "]>"
WORD_SPLIT_RE = re.compile(r"[ \t]+")
# Keep tokens in each class's written key form.
KEY_FORMS = {
    "HEX": re.compile(r"(?=[0-9a-f]*[0-9])(?=[0-9a-f]*[a-f])(?:[0-9a-f]{64}|[0-9a-f]{7,40})", re.ASCII),
    "LINES": re.compile(r"0|[1-9][0-9]*", re.ASCII),
    "ROUND": re.compile(r"(?:round|gate|plan|leg|fix) (?:0|[1-9][0-9]*)", re.ASCII),
}

# The mutation seams the self-test's revert cases switch off, one name per rule or composed decision.
MUTATIONS = frozenset((
    "file-class", "hex-class", "lines-class", "round-class", "path-class", "ordinal", "plan-joined",
    "hex-prefix", "round-boundary", "lines-comma-boundary", "attached-strip", "citation-strip",
    "possessive-strip", "emphasis-strip", "old-cr-strip", "keep", "keep-line-binding", "keep-exact-token",
    "keep-raw-line", "keep-key-form", "render-binding", "old-digest", "blank-guard", "new-reader",
    "pin-resolution", "pin-prefix-check", "pin-agreement", "reviewed-head-self-agreement", "review-pin-label",
    "review-pin-agreement", "review-pin-form", "review-pin-equality", "result-base-equality", "result-base-p9",
    "label-helper", "pin-fold", "legacy-pin-rule", "pinmode-require-pin", "pinmode-exclusive", "checkout-root",
    "checkout-confirm", "pin-defer", "p9-raise-caught", "label-readers-on-decoded", "keep-key-after-equals",
    "scan-index", "strip-fixpoint", "usage-write-guard", "keep-index", "serial-stem-linear",
    "summary-write-guard", "strip-linear", "digit-run-linear", "pin-skip", "pin-line-cap", "keep-reason-cap",
    "kept-once", "count-digits-cap", "bare-write-guard", "pinmode-skip-scan", "pin-work-budget",
    "pin-checkout-stop", "pin-values-cap", "pin-deadline", "report-usage-write-guard",
    "line-bytes-cap", "report-lines-cap", "report-bytes-cap", "paths-once",
))
_DISABLED = frozenset()


def _on(name):
    return name not in _DISABLED


# Seams bound at module level so the self-test can patch each one out.
_resolve_revision = cbc.resolve_revision
_confirmed_root = check_mistakes_register.confirmed_root
_decode_brief = cbc.decode_brief
_monotonic = time.monotonic


def _read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read(MAX_BYTES + 1)


def _scan_lines(new_lines, old_index, keep_entries, raw_lines):
    """Seam for the scan of steps 5 and 6 (patched by the injected-exception case)."""
    return _scan(new_lines, old_index, keep_entries, raw_lines)


class Usage(Exception):
    pass


# ---------------------------------------------------------------------------------------------- inputs

def _read_input(path, what):
    """The bytes of one input: a regular file of at most MAX_BYTES, or CannotEvaluate."""
    try:
        info = os.stat(path)
    except OSError as exc:
        raise CannotEvaluate("{}: cannot be read ({})".format(what, type(exc).__name__))
    if not stat.S_ISREG(info.st_mode):
        raise CannotEvaluate("{}: not a regular file".format(what))
    if info.st_size > MAX_BYTES:
        raise CannotEvaluate("{}: larger than {} bytes".format(what, MAX_BYTES))
    try:
        data = _read_bytes(path)
    except OSError as exc:
        raise CannotEvaluate("{}: cannot be read ({})".format(what, type(exc).__name__))
    if len(data) > MAX_BYTES:
        raise CannotEvaluate("{}: larger than {} bytes".format(what, MAX_BYTES))
    return data


def _decode_plain(data, what):
    """An old brief or keep file as strict UTF-8, refused when blank by the existing lint's own predicate."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CannotEvaluate("{}: not valid UTF-8 ({})".format(what, exc.reason))
    if _on("blank-guard") and all(cbc._blank_character(ch) for ch in text):
        raise CannotEvaluate("{}: blank".format(what))
    return text


def _old_lines(text):
    """(line number, line) pairs split at LF, one trailing CR removed from each line."""
    out = []
    for number, line in enumerate(text.split("\n"), 1):
        if _on("old-cr-strip") and line.endswith("\r"):
            line = line[:-1]
        out.append((number, line))
    return out


# ---------------------------------------------------------------------------------------------- tokens

def _strip_sets():
    """The leading and trailing characters the word classes strip."""
    lead, trail = LEAD_STRIP, TRAIL_STRIP
    if not _on("emphasis-strip"):
        lead, trail = lead.replace("*", ""), trail.replace("*", "")
    if _on("attached-strip"):
        lead, trail = lead + ATTACHED_LEAD, trail + ATTACHED_TRAIL
    return lead, trail


def _stripped(word):
    """A word with its quotes, backticks, emphasis, attached brackets, possessive and line citation stripped,
    the strips repeated until none applies, so that the result is its own stripped form. It is written to give
    the result of _stripped_rounds (the self-test's equivalence row compares the two) by moving one end index:
    every strip after the first round's leading strip keeps a prefix, whose first character the leading strip
    already kept, and every change ends on a trailing strip, so a round reads the characters it removes and the
    citation it tries, not the whole word."""
    if not _on("strip-linear"):
        return _stripped_rounds(word)
    lead, trail = _strip_sets()
    text = word.lstrip(lead).rstrip(trail)
    before, end = len(word), len(text)
    while True:
        if _on("possessive-strip") and text.endswith(("'s", "\N{RIGHT SINGLE QUOTATION MARK}s"), 0, end):
            end = _trail_end(text, end - 2, trail)
        if _on("citation-strip"):
            start = _citation_start(text, end)
            if start is not None:
                end = _trail_end(text, start, trail)
        if end == before or not _on("strip-fixpoint"):
            return text[:end]
        before = end


def _trail_end(text, end, trail):
    """len(text[:end].rstrip(trail)), read back from end."""
    while end and text[end - 1] in trail:
        end -= 1
    return end


def _digits_start(text, end):
    """Where the run of ASCII digits that ends at end starts (end itself when there is none)."""
    while end and "0" <= text[end - 1] <= "9":
        end -= 1
    return end


def _citation_start(text, end):
    """Where CITATION_RE.search(text[:end]) starts its match, or None, read back from the end. "$" matches at the
    end or before one final LF. Each digit run of a match is a whole run, as the character before it is not a
    digit, and each optional mark is taken when present, as no later item can match it, so the only candidates
    are the two-part citation and the one-part citation, and the leftmost of those that matches is the one."""
    stop = end - 1 if end and text[end - 1] == "\n" else end
    run = _digits_start(text, stop)
    if run == stop:
        return None
    single = run - 1 if run and text[run - 1] == ":" else None
    pos = run
    if pos and text[pos - 1] == ":":
        pos -= 1
    if pos and text[pos - 1] == "`":
        pos -= 1
    if pos and text[pos - 1] in "-\N{EN DASH}":
        pos -= 1
        if pos and text[pos - 1] == "`":
            pos -= 1
        first = _digits_start(text, pos)
        if first < pos and first and text[first - 1] == ":":
            return first - 1
    return single


def _stripped_rounds(word):
    """_stripped as rounds over the whole word: each round searches CITATION_RE over the whole word, so a word of
    many citations costs time quadratic in its length. It is read only with the strip-linear seam off and by the
    self-test's equivalence row."""
    lead, trail = _strip_sets()
    while True:
        before = word
        word = word.lstrip(lead).rstrip(trail)
        if _on("possessive-strip"):
            for tail in ("'s", "\N{RIGHT SINGLE QUOTATION MARK}s"):
                if word.endswith(tail):
                    word = word[:-2].rstrip(trail)
                    break
        if _on("citation-strip"):
            match = CITATION_RE.search(word)
            if match:
                word = word[:match.start()].rstrip(trail)
        if word == before or not _on("strip-fixpoint"):
            return word


def _candidate(word):
    """A word with its "=" prefix removed and then stripped (_stripped), the text the FILE and PATH classes
    read."""
    if _on("attached-strip") and "=" in word:
        word = word.split("=", 1)[1]
    return _stripped(word)


def is_file_key(part):
    """Whether one last path part is a FILE token: an ASCII letter and either a short suffix with a digit in
    the stem, or a stem ending in "-" and 3 or more digits with a digit before that hyphen."""
    if not part or not any("A" <= ch <= "Z" or "a" <= ch <= "z" for ch in part):
        return False
    suffix = SUFFIX_RE.search(part)
    stem = part[:suffix.start()] if suffix else part
    if suffix and any("0" <= ch <= "9" for ch in stem):
        return True
    return _serial_stem(stem)


def _serial_stem(stem):
    """Whether SERIAL_STEM_RE.search(stem) matches, worked out in a fixed number of linear passes. "$" matches at
    the end or before one final LF; the digits before it hold no "-", so the hyphen is the last one of the text
    before that; "." crosses no LF, so the digit before the hyphen is read after the last LF ahead of it."""
    if not _on("serial-stem-linear"):
        return bool(SERIAL_STEM_RE.search(stem))
    body = stem[:-1] if stem.endswith("\n") else stem
    head, hyphen, tail = body.rpartition("-")
    return bool(hyphen and SERIAL_TAIL_RE.fullmatch(tail)
                and any("0" <= ch <= "9" for ch in head.rsplit("\n", 1)[-1]))


def is_path_key(path):
    return path.startswith("/") and any(any("0" <= ch <= "9" for ch in part) for part in path.split("/"))


def _round_pattern():
    """The round-phrase pattern the seams select."""
    if _on("round-boundary"):
        return ROUND_RE if _on("digit-run-linear") else ROUND_ZEROS_RE
    return ROUND_LOOSE_RE if _on("digit-run-linear") else ROUND_LOOSE_ZEROS_RE


def _number(digits):
    """The value of a digit string, or CannotEvaluate past COUNT_DIGITS_MAX digits, judged before int()."""
    if _on("count-digits-cap") and len(digits) > COUNT_DIGITS_MAX:
        raise CannotEvaluate("a count or round number of {} digits, over the cap of {} digits "
                             "(COUNT_DIGITS_MAX)".format(len(digits), COUNT_DIGITS_MAX))
    return int(digits)


def _line_tokens_at(line, what, number):
    """line_tokens of one numbered line of a brief, a refusal named with the brief and the line."""
    try:
        return line_tokens(line)
    except CannotEvaluate as exc:
        raise CannotEvaluate("{} line {}: {}".format(what, number, exc))


def line_tokens(line):
    """[(class, key, written)] for every token of one line."""
    out = []
    for word in WORD_SPLIT_RE.split(line):
        if not word:
            continue
        candidate = _candidate(word)
        part = candidate.rsplit("/", 1)[-1]
        if _on("strip-fixpoint"):
            part = _stripped(part)  # a leading quote or bracket after the last "/" is stripped too
        if _on("file-class") and is_file_key(part):
            out.append(("FILE", part, part))
        if _on("path-class") and is_path_key(candidate):
            out.append(("PATH", candidate, candidate))
    if _on("hex-class"):
        for match in HEX_RE.finditer(line):
            run = match.group(1)
            if any("0" <= ch <= "9" for ch in run) and any(ch in "abcdefABCDEF" for ch in run):
                out.append(("HEX", run.lower(), run))
    if _on("lines-class"):
        for match in (LINES_RE if _on("lines-comma-boundary") else LINES_LOOSE_RE).finditer(line):
            out.append(("LINES", str(_number(match.group(1).replace(",", ""))), match.group(0)))
    if _on("round-class"):
        for match in _round_pattern().finditer(line):
            noun = match.group(1).lower()
            out.append(("ROUND", "{} {}".format("leg" if noun == "legs" else noun, _number(match.group(2))),
                        match.group(0)))
        if _on("ordinal"):
            for match in ORDINAL_RE.finditer(line):
                word, noun = match.group(1).lower(), match.group(2).lower()
                number = ORDINAL_WORDS.get(word)
                if number is None:
                    number = _number(re.match(r"[0-9]+", word, re.ASCII).group(0))
                out.append(("ROUND", "{} {}".format("leg" if noun == "legs" else noun, number), match.group(0)))
        if _on("plan-joined"):
            for match in (PLAN_JOINED_RE if _on("digit-run-linear") else PLAN_JOINED_ZEROS_RE).finditer(line):
                out.append(("ROUND", "plan {}".format(_number(match.group(1))), match.group(0)))
    return out


def _matches(cls, new_key, old_key):
    if cls == "HEX":
        if not _on("hex-prefix"):
            return new_key == old_key
        return new_key.startswith(old_key) or old_key.startswith(new_key)
    if cls == "PATH":
        return new_key == old_key or new_key.startswith(old_key.rstrip("/") + "/")
    return new_key == old_key


def _key_form_ok(cls, token):
    # A FILE or PATH key is read from the text after its word's first "=", so a key that itself holds "=" (the
    # key archive=notes2026.md of a hypothetical --out=archive=notes2026.md) is tested as that text: it is in key
    # form when the reader, given "=" and the key, reads back the key unchanged. Every reported key is its own
    # stripped form (_stripped), so the reader reads it back unchanged.
    word = "=" + token if _on("attached-strip") and _on("keep-key-after-equals") else token
    if cls == "FILE":
        return "/" not in token and not WORD_SPLIT_RE.search(token) and _candidate(word) == token \
            and is_file_key(token)
    if cls == "PATH":
        return not WORD_SPLIT_RE.search(token) and _candidate(word) == token and is_path_key(token)
    return bool(KEY_FORMS[cls].fullmatch(token))


# ---------------------------------------------------------------------------------------------- keep file

def _parse_keep(data, new_bytes, new_line_set):
    """The keep entries, or CannotEvaluate."""
    text = _decode_plain(data, "keep file")
    if "\r" in text:
        raise CannotEvaluate("keep file: a carriage return; only LF ends a line")
    lines = text.split("\n")
    header = RENDER_RE.fullmatch(lines[0])
    if _on("render-binding") and (header is None
                                  or header.group(1) != hashlib.sha256(new_bytes).hexdigest()):
        raise CannotEvaluate("keep file is bound to another render (line 1 must be RENDER-SHA256: <the new "
                             "brief's SHA-256>)")
    entries, seen = [], set()
    for number, line in enumerate(lines[1:], 2):
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t", 3)
        if len(parts) != 4 or parts[0] not in CLASSES:
            raise CannotEvaluate("keep file line {}: not CLASS<TAB>TOKEN<TAB>REASON<TAB>LINE".format(number))
        cls, token, reason, bound = parts
        if not reason.strip():
            raise CannotEvaluate("keep file line {}: empty reason".format(number))
        if _on("keep-reason-cap") and len(reason) > KEEP_REASON_MAX:
            raise CannotEvaluate("keep file line {}: a reason of {} characters, over the cap of {} characters "
                                 "(KEEP_REASON_MAX)".format(number, len(reason), KEEP_REASON_MAX))
        if not _key_form_ok(cls, token):
            raise CannotEvaluate("keep file line {}: {!r} is not a {} token in its written key form".format(
                number, token, cls))
        if (cls, token, bound) in seen:
            raise CannotEvaluate("keep file line {}: duplicate entry".format(number))
        seen.add((cls, token, bound))
        if bound not in new_line_set:
            raise CannotEvaluate("keep file line {}: its LINE is not the whole text of any new-brief "
                                 "line".format(number))
        entries.append({"cls": cls, "token": token, "reason": reason, "line": bound, "at": number, "used": 0})
    return entries


def _keep_index(entries):
    """The keep entries by (class, token, line), or None when a seam makes the lookup other than exact. The
    keep file refuses a duplicate entry, so each such triple names at most one entry."""
    if not all(_on(name) for name in ("keep-index", "keep-key-form", "keep-exact-token", "keep-line-binding")):
        return None
    return {(entry["cls"], entry["token"], entry["line"]): entry for entry in entries}


def _keep_for(entries, cls, key, written, bound_line, index=None):
    """The keep entry that exempts one occurrence, or None: one lookup in the index when there is one,
    otherwise a walk of the entries in keep-file order."""
    if index is not None:
        _KEEP_WORK[0] += 1
        return index.get((cls, key, bound_line))
    for entry in entries:
        _KEEP_WORK[0] += 1
        if entry["cls"] != cls:
            continue
        if not _on("keep-key-form"):
            same = entry["token"] == written
        elif not _on("keep-exact-token") and cls == "HEX":
            same = key.startswith(entry["token"]) or entry["token"].startswith(key)
        else:
            same = entry["token"] == key
        if same and (not _on("keep-line-binding") or entry["line"] == bound_line):
            return entry
    return None


# ---------------------------------------------------------------------------------------------- pins

def label_opens(line, label, fold=True):
    """Whether a line opens with label once folded (NFKC, every Pd dash read as -), after its markup
    (MarkupEnds) and any backticks, table pipes, emphasis and whitespace, in any case as a whole word: no
    letter, digit, _ or - right after it. near_result_base with the label as a parameter."""
    if fold and _on("pin-fold") and not line.isascii():
        line = "".join("-" if unicodedata.category(ch) in cbc.NEAR_PIN_DASHES else ch
                       for ch in unicodedata.normalize(cbc.NEAR_PIN_FORM, line))
    position = cbc.MarkupEnds(line)(0)
    while position < len(line) and (line[position] in "`|*_" or line[position].isspace()):
        position += 1
    if label == "REVIEWED HEAD":
        match = re.match(r"REVIEWED\s+HEAD", line[position:], re.IGNORECASE)
        if match is None:
            return False
        end = position + match.end()
    else:
        end = position + len(label)
        if line[position:end].upper() != label:
            return False
    return not (end < len(line) and (line[end].isalnum() or line[end] in "_-"))


def _labels():
    return tuple(label for label in PIN_LABELS if label != "REVIEW-PIN" or _on("review-pin-label"))


def _canonical_re():
    return re.compile(r"(" + "|".join(re.escape(label) for label in _labels()) + r"): ([^ \t]*)")


class _Failures:
    def __init__(self):
        self.items = []

    def add(self, line, message, order=0):
        if not _on("pin-defer"):
            raise CannotEvaluate(message if message.startswith("line ") or line is None
                                 else "line {}: {}".format(line, message))
        self.items.append((line, order, message))

    def first(self):
        if not self.items:
            return None
        line, _order, message = sorted(self.items, key=lambda item: (item[0] is None, item[0] or 0, item[1]))[0]
        return message if message.startswith("line ") or line is None else "line {}: {}".format(line, message)


def _p9(raw, failures):
    """P9's declarations, or None once P9 has refused a line (recorded as a failure at that line)."""
    try:
        return cbc.result_base_declarations(raw)
    except CannotEvaluate as exc:
        if not _on("p9-raise-caught"):
            raise
        found = LINE_OF_RE.match(str(exc))
        failures.add(int(found.group(1)) if found else 0, str(exc))
        return None


def _legacy_union(lines):
    """The earlier pin-line reading: the canonical pattern plus a column-zero mixed-case look-alike."""
    union = set()
    for number, line in enumerate(lines, 1):
        for label in _labels():
            if line[:len(label)].upper() == label and line[len(label):len(label) + 1] == ":":
                union.add(number)
    return union


def _folded(text):
    """The text folded as label_opens folds a line (NFKC, every Pd dash read as -); ASCII is its own fold."""
    if text.isascii():
        return text
    return "".join("-" if unicodedata.category(ch) in cbc.NEAR_PIN_DASHES else ch
                   for ch in unicodedata.normalize(cbc.NEAR_PIN_FORM, text))


def may_hold_pin(text, raw):
    """Whether the decoded or the raw brief may hold a pin line: a pin label (PIN_HINT_RE, or a label in the
    upper-cased text), in the text as it is or folded. Each reader of step 4 matches a label in its line, so on
    False none of them is run; the self-test row fixture/pin-hint-superset checks that on every fixture line and
    on folded look-alikes, not on every text."""
    for source in (text, raw):
        for form in (source, _folded(source)):
            upper = form.upper()
            if PIN_HINT_RE.search(form) or any(label in upper for label in PIN_LABELS):
                return True
    return False


def check_pins(text, raw, checkout, pins_only, failures):
    """Step 4: find, check and resolve every pin line of the new brief. Returns the number of distinct pin
    values resolved. Failures are recorded, not raised (unless the defer seam is off). A brief that may hold no
    pin line (may_hold_pin) runs no reader, and a brief whose decoded or raw text has squared line lengths that
    sum to over PIN_WORK_MAX runs none either: that text is a failure. With the pin-work-budget seam off, the
    earlier per-line cap (pin-line-cap) is read instead. Resolution stops at the bounds PIN_VALUES_MAX and
    PIN_RESOLVE_SECONDS (_resolution_stop) and after a failure for the whole checkout (_checkout_wide)."""
    if _on("pin-skip") and not may_hold_pin(text, raw):
        if pins_only and _on("pinmode-require-pin"):
            failures.add(None, "no BRIEF-PIN, REVIEWED HEAD, REVIEW-PIN or ORCH-RESULT-BASE line to check")
        return 0
    lines = text.split("\n")
    if _on("pin-work-budget"):
        for what, source in (("decoded", lines), ("raw", raw.split("\n"))):
            work = sum(len(line) * len(line) for line in source)
            if work > PIN_WORK_MAX:
                failures.add(None, "a brief that names a pin label, whose {} lines have squared lengths that "
                                   "sum to {}, over the pin check's work budget of {} (PIN_WORK_MAX); no pin "
                                   "line was read".format(what, work, PIN_WORK_MAX))
                return 0
    elif _on("pin-line-cap"):
        for source in (lines, raw.split("\n")):
            for number, line in enumerate(source, 1):
                if len(line) > PIN_LINE_MAX:
                    failures.add(number, "a line of {} characters in a brief that names a pin label, over the "
                                         "cap of {} characters on a line the pin check reads (PIN_LINE_MAX); no "
                                         "pin line was read".format(len(line), PIN_LINE_MAX))
                    return 0
    reader_lines = lines if _on("label-readers-on-decoded") else raw.split("\n")
    names = cbc.PreflightText(text, raw)
    canonical = _canonical_re()
    declarations = None
    legacy = not _on("legacy-pin-rule")
    if not legacy:
        union = set(number for number, _ in names.pins) | set(names.bad_pins) | set(
            number for number, _ in names.near_pins)
        if _on("result-base-p9"):
            declarations = _p9(raw, failures)
        if _on("label-helper"):
            for number, line in enumerate(reader_lines, 1):
                if any(label_opens(line, label) for label in _labels()):
                    union.add(number)
    else:
        union = _legacy_union(reader_lines)
        if _on("result-base-p9"):
            declarations = []
    p3_pins = set(names.pins)
    p9_values = set(declarations) if isinstance(declarations, list) else set()
    pins, canonical_count = [], 0
    for number in sorted(union):
        line = reader_lines[number - 1] if number - 1 < len(reader_lines) else ""
        match = canonical.fullmatch(line)
        if match is None:
            failures.add(number, "a pin line not in the form <LABEL>: <value>")
            continue
        canonical_count += 1
        label, value = match.group(1), match.group(2)
        if label in ("BRIEF-PIN", "REVIEWED HEAD") or (label == "ORCH-RESULT-BASE"
                                                       and not _on("result-base-p9")):
            if label != "ORCH-RESULT-BASE" and not legacy and (number, value) not in p3_pins:
                failures.add(number, "a pin line not in the form <LABEL>: <value>")
                continue
            if not SHORT_PIN_RE.fullmatch(value):
                failures.add(number, "the {} value {!r} is not 7 to 40 or 64 lower-case hex digits".format(
                    label, value[:80]))
                continue
            pins.append((number, label, value, "prefix"))
        elif label == "ORCH-RESULT-BASE":
            if declarations is None:
                continue  # P9 has refused an earlier line: no result-base line is resolved
            if not legacy and (number, value) not in p9_values:
                failures.add(number, "a pin line not in the form <LABEL>: <value>")
                continue
            pins.append((number, label, value, "equal" if _on("result-base-equality") else "prefix"))
        else:
            if _on("review-pin-form"):
                if not FULL_ID_RE.fullmatch(value):
                    failures.add(number, "the REVIEW-PIN value {!r} is not a full 40 or 64 hex id".format(
                        value[:80]))
                    continue
                pins.append((number, label, value, "equal" if _on("review-pin-equality") else "prefix"))
            else:
                if not SHORT_PIN_RE.fullmatch(value):
                    failures.add(number, "the REVIEW-PIN value {!r} is not 7 to 40 or 64 lower-case hex "
                                         "digits".format(value[:80]))
                    continue
                pins.append((number, label, value, "prefix"))
    if _on("pin-agreement") and not legacy:
        for conflict in (cbc.brief_pin_conflict(names), cbc.reviewed_head_conflict(names)):
            if conflict is not None:
                failures.add(conflict[2], "the {} value {} does not agree with the BRIEF-PIN value {} on line "
                                          "{}".format(conflict[3], conflict[4], conflict[1], conflict[0]))
    if _on("reviewed-head-self-agreement") and not legacy and not names.brief_pins and names.reviewed_heads:
        first_line, first = names.reviewed_heads[0]
        for other, value in names.reviewed_heads[1:]:
            if not cbc.pins_agree(value, first):
                failures.add(other, "the REVIEWED HEAD value {} does not agree with the REVIEWED HEAD value {} on "
                                    "line {}".format(value, first, first_line))
    for label in ("ORCH-RESULT-BASE", "REVIEW-PIN") + (("BRIEF-PIN",) if legacy else ()):
        if label == "REVIEW-PIN" and not _on("review-pin-agreement"):
            continue
        same = [(number, value) for number, kind, value, _rule in pins if kind == label]
        for number, value in same[1:]:
            if value != same[0][1]:
                failures.add(number, "the {} value {} does not agree with the {} value {} on line {}".format(
                    label, value, label, same[0][1], same[0][0]))
    if pins_only and canonical_count == 0 and _on("pinmode-require-pin"):
        failures.add(None, "no BRIEF-PIN, REVIEWED HEAD, REVIEW-PIN or ORCH-RESULT-BASE line to check")
    if union and checkout is None:
        failures.add(min(union), "a pin line and no --checkout to resolve it in")
        return 0
    resolved, cache = set(), {}
    started = _monotonic()
    for number, label, value, rule in pins:
        if _on("pin-resolution"):
            if value not in cache:
                stop = _resolution_stop(len(cache), _monotonic() - started)
                if stop is not None:
                    failures.add(number, stop)
                    break
                try:
                    cache[value] = _resolve_revision(checkout, value)
                except CannotEvaluate as exc:
                    cache[value] = exc
                    if _on("pin-checkout-stop") and _checkout_wide(exc, checkout):
                        failures.add(number, str(exc))
                        break
            commit = cache[value]
            if isinstance(commit, CannotEvaluate):
                failures.add(number, str(commit))
                continue
            if rule == "prefix" and _on("pin-prefix-check") and not commit.startswith(value):
                failures.add(number, "{} resolves through a ref, not as a commit id".format(value))
                continue
            if rule == "equal" and commit != value:
                failures.add(number, "the declared hand-back base {} does not resolve to that commit".format(value)
                             if label == "ORCH-RESULT-BASE"
                             else "the review pin {} does not resolve to that commit".format(value))
                continue
        resolved.add(value)
    return len(resolved)


def _resolution_stop(values, elapsed):
    """The failure that stops pin resolution before one more distinct value is looked up, or None: values is the
    number of distinct pin values already looked up (resolved or failed), elapsed the seconds since resolution
    started."""
    if _on("pin-values-cap") and values >= PIN_VALUES_MAX:
        return ("more than {} distinct pin values, over the pin check's cap (PIN_VALUES_MAX); no later pin value "
                "was resolved".format(PIN_VALUES_MAX))
    if _on("pin-deadline") and elapsed > PIN_RESOLVE_SECONDS:
        return ("pin resolution ran past its {} second deadline (PIN_RESOLVE_SECONDS); no later pin value was "
                "resolved".format(PIN_RESOLVE_SECONDS))
    return None


def _checkout_wide(exc, checkout):
    """Whether a pin value's resolution failure applies to the whole checkout: every failure resolve_revision
    gives other than its one per-value refusal (the value does not resolve to a commit), that is git that
    cannot be launched or times out, git refusing the checkout for its ownership, and any message it may add."""
    return not str(exc).endswith(" does not resolve to a commit in {}".format(checkout))


# ---------------------------------------------------------------------------------------------- scan

# The comparison work of the last scan: one unit per old token compared (the traversal) or per index probe.
_SCAN_WORK = [0]
# The keep lookup work of the last scan: one unit per index lookup or per keep entry walked.
_KEEP_WORK = [0]


def _range_min_table(values):
    """A sparse table over values: row j, item i is the least of values[i:i + 2 ** j]."""
    table, width = [list(values)], 1
    while 2 * width <= len(values):
        last = table[-1]
        table.append([min(last[index], last[index + width]) for index in range(len(last) - width)])
        width *= 2
    return table


def _range_min(table, low, high):
    """The least of values[low:high] (high > low) from its sparse table."""
    level = (high - low).bit_length() - 1
    row = table[level]
    return min(row[low], row[high - (1 << level)])


class _OldIndex:
    """The old brief's tokens, indexed by class. origin() gives what the traversal of the old list in order
    gives, the line of the first old token that _matches the new one (the least such line, as the list is in
    line order), with a number of probes bounded by the new key's length, not by the number of old tokens:
    FILE, LINES and ROUND by an exact lookup; HEX by an exact lookup of each prefix of the new key (an old key
    that the new one extends) and a range-least query over the sorted old keys that start with the new key (an
    old key that extends the new one); PATH by an exact lookup and a walk of a tree of old paths split at "/"
    (an old path the new one extends by whole parts)."""

    def __init__(self, old_index):
        self.first = {}
        for cls, pairs in old_index.items():
            table = self.first.setdefault(cls, {})
            for key, line in pairs:
                table.setdefault(key, line)
        ordered = sorted(self.first.get("HEX", {}).items())
        self.hex_keys = [key for key, _line in ordered]
        self.hex_lines = _range_min_table([line for _key, line in ordered])
        self.paths = [None, {}]
        for key, line in old_index.get("PATH", ()):
            node = self.paths
            for part in key.rstrip("/").split("/"):
                node = node[1].setdefault(part, [None, {}])
            if node[0] is None:
                node[0] = line

    def origin(self, cls, key):
        first = self.first.get(cls, {})
        lines = []
        if cls == "HEX" and _on("hex-prefix"):
            for end in range(1, len(key) + 1):
                _SCAN_WORK[0] += 1
                if key[:end] in first:
                    lines.append(first[key[:end]])
            _SCAN_WORK[0] += 1
            low = bisect.bisect_left(self.hex_keys, key)
            high = bisect.bisect_left(self.hex_keys, key + "g", low)  # "g" sorts after every lower-case hex digit
            if high > low:
                lines.append(_range_min(self.hex_lines, low, high))
        else:
            _SCAN_WORK[0] += 1
            if key in first:
                lines.append(first[key])
        if cls == "PATH":
            parts, node = key.split("/"), self.paths
            for depth, part in enumerate(parts):
                _SCAN_WORK[0] += 1
                node = node[1].get(part)
                if node is None:
                    break
                if node[0] is not None and depth + 1 < len(parts):
                    lines.append(node[0])
        return min(lines) if lines else None


def _traversal_origin(old_index, cls, key):
    """The first old line whose token _matches the new one, by comparing every old token of the class in order
    (the scan before the index; kept as the index's reference)."""
    for old_key, old_line in old_index.get(cls, ()):
        _SCAN_WORK[0] += 1
        if _matches(cls, key, old_key):
            return old_line
    return None


def _scan(new_lines, old_index, keep_entries, raw_lines):
    """Steps 5 and 6: [(line, severity, class, key, detail, excerpt)] for every new-brief occurrence that matches
    an old-brief token; the detail is the old line of a HARD occurrence and the keep entry of an INFO one."""
    found = []
    _SCAN_WORK[0] = _KEEP_WORK[0] = 0
    index = _OldIndex(old_index) if _on("scan-index") else None
    keep_index = _keep_index(keep_entries)
    # Each new line a keep entry names is looked up as the entry's own string, so a keep lookup compares it by
    # identity, not character by character, however many occurrences the line holds.
    keep_lines = {entry["line"]: entry["line"] for entry in keep_entries}
    for number, line in enumerate(new_lines, 1):
        bound = raw_lines[number - 1] if _on("keep-raw-line") else line
        bound = keep_lines.get(bound, bound)
        for cls, key, written in _line_tokens_at(line, "new brief", number):
            origin = index.origin(cls, key) if index is not None else _traversal_origin(old_index, cls, key)
            if origin is None:
                continue
            entry = _keep_for(keep_entries, cls, key, written, bound, keep_index)
            if entry is None:
                found.append((number, "HARD", cls, key, origin, line))
            else:
                entry["used"] += 1
                found.append((number, "INFO", cls, key, entry, line))
    return found


# ---------------------------------------------------------------------------------------------- run

def _parse_args(argv):
    options, pins_only, index = {}, False, 0
    while index < len(argv):
        flag = argv[index]
        if flag == "--pins-only":
            if pins_only:
                raise Usage("repeated flag --pins-only")
            pins_only, index = True, index + 1
        elif flag in VALUE_FLAGS:
            if flag in options:
                raise Usage("repeated flag {}".format(flag))
            if index + 1 >= len(argv):
                raise Usage("flag {} needs a value".format(flag))
            options[flag], index = argv[index + 1], index + 2
        else:
            raise Usage("unknown argument {!r}".format(flag[:80]))
    if pins_only:
        if "--new" not in options or "--checkout" not in options:
            raise Usage("--pins-only needs --new and --checkout")
        mixed = [flag for flag in ("--old", "--old-sha256", "--keep") if flag in options]
        if mixed and _on("pinmode-exclusive"):
            raise Usage("{} cannot be given with --pins-only".format(", ".join(mixed)))
    else:
        missing = [flag for flag in ("--old", "--old-sha256", "--new") if flag not in options]
        if missing:
            raise Usage("carry-over mode needs {}".format(", ".join(missing)))
    return options, pins_only


def _check_checkout(checkout):
    if not os.path.isabs(checkout):
        raise CannotEvaluate("--checkout {!r} is not an absolute path".format(checkout[:200]))
    if _on("checkout-root"):
        if not (os.path.isdir(checkout) and os.path.lexists(os.path.join(checkout, ".git"))):
            raise CannotEvaluate("--checkout {} is not a directory holding a .git entry".format(checkout))
        if _on("checkout-confirm") and not _confirmed_root(checkout):
            raise CannotEvaluate("--checkout {} is not a checkout git confirms as its own top level".format(
                checkout))


def lint(argv, out):
    """The lint: (exit code, summary line); HARD lines are written to out as they are found, and one INFO line
    per kept key after the scan, the two paths-once lines before the first of them; run()'s out bounds them."""
    options, pins_only = _parse_args(argv)
    old_path, new_path = options.get("--old"), options["--new"]
    keep_path, checkout = options.get("--keep"), options.get("--checkout")
    if pins_only:
        old_path, keep_path = None, None
    if not pins_only:
        if not SHA256_RE.fullmatch(options["--old-sha256"]):
            raise Usage("--old-sha256 is not 64 lower-case hex digits")
        if os.path.realpath(old_path) == os.path.realpath(new_path):
            raise CannotEvaluate("--old and --new name the same file")
    if checkout is not None:
        _check_checkout(checkout)
    old_data = _read_input(old_path, "old brief") if old_path is not None else None
    new_data = _read_input(new_path, "new brief")
    keep_data = _read_input(keep_path, "keep file") if keep_path is not None and _on("keep") else None
    if _on("new-reader"):
        text = _decode_brief(new_data)
    else:
        text = new_data.decode("utf-8", "replace")
    raw = new_data.decode("utf-8", "replace")
    old_index, total = {}, 0
    if old_data is not None:
        old_text = _decode_plain(old_data, "old brief")
        if _on("old-digest") and hashlib.sha256(old_data).hexdigest() != options["--old-sha256"]:
            raise CannotEvaluate("--old is not the recorded copy source (its SHA-256 differs from --old-sha256)")
        for number, line in _old_lines(old_text):
            for cls, key, _written in _line_tokens_at(line, "old brief", number):
                old_index.setdefault(cls, []).append((key, number))
                total += 1
    raw_lines, new_lines = raw.split("\n"), text.split("\n")
    entries = []
    if keep_data is not None:
        entries = _parse_keep(keep_data, new_data,
                              set(raw_lines if _on("keep-raw-line") else new_lines))
    failures = _Failures()
    resolved = check_pins(text, raw, checkout, pins_only, failures)
    hard = kept = 0
    if not pins_only or not _on("pinmode-skip-scan"):
        # Each path is written once, before the first HARD or INFO line, and those lines name the briefs by role.
        if _on("paths-once"):
            new_at, old_at, named = "new brief line ", "old brief line ", []
        else:
            new_at, old_at, named = new_path + ":", "{}:".format(old_path), [True]

        def report(line):
            if not named:
                named.append(True)
                out("{}: the old brief is {}".format(NAME, old_path))
                out("{}: the new brief is {}".format(NAME, new_path))
            out(line)
        # A kept key prints one INFO line after the scan, at its first occurrence, with its occurrence count:
        # {(keep entry, class, key): [first line, excerpt, count]} in first-occurrence order.
        groups = {}
        for number, severity, cls, key, detail, excerpt in _scan_lines(new_lines, old_index, entries, raw_lines):
            if severity == "HARD":
                hard += 1
                report("{}{}: HARD CARRY-{}: {} carried from {}{}: {}".format(
                    new_at, number, cls, key, old_at, detail, excerpt[:EXCERPT]))
            elif _on("kept-once"):
                kept += 1
                groups.setdefault((id(detail), cls, key), [number, detail, excerpt, 0])[3] += 1
            else:
                kept += 1
                report("{}{}: INFO KEPT-{}: {} kept ({}): {}".format(
                    new_at, number, cls, key, detail["reason"], excerpt[:EXCERPT]))
        for (_entry, cls, key), (number, entry, excerpt, count) in groups.items():
            report("{}{}: INFO KEPT-{}: {} kept ({}): {} occurrence{}, the first: {}".format(
                new_at, number, cls, key, entry["reason"], count, "" if count == 1 else "s", excerpt[:EXCERPT]))
        for entry in entries:
            if not entry["used"]:
                failures.add(None, "keep file line {}: the entry exempted no occurrence".format(entry["at"]),
                             order=entry["at"])
    reason = failures.first()
    if reason is not None:
        return EXIT_CANNOT_EVALUATE, "CANNOT_EVALUATE: {}".format(reason)
    if hard:
        return EXIT_REFUSE, "REFUSE: {} carried".format(hard)
    if pins_only:
        return EXIT_OK, "OK: pins only, {} pin values resolved".format(resolved)
    return EXIT_OK, "OK: {} old-brief tokens, {} kept".format(total, kept)


def run(argv, stdout=None, stderr=None):
    """One lint run with its output written (backslash escapes for what the stream cannot carry)."""
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    out = _Report(stdout)
    try:
        code, summary = lint(argv, out)
    except Usage as exc:
        try:
            _write(stderr, "{}: CANNOT_EVALUATE: usage: {}".format(NAME, exc))
            _write(stderr, USAGE)
        except Exception:  # a usage error the caller never read is still exit 2
            if not _on("usage-write-guard"):
                raise
            _discard_unwritten(stderr)
        return EXIT_CANNOT_EVALUATE
    except CannotEvaluate as exc:
        code, summary = EXIT_CANNOT_EVALUATE, "CANNOT_EVALUATE: {}".format(exc)
    except Exception as exc:  # any unexpected error is exit 2, never 0
        code, summary = EXIT_CANNOT_EVALUATE, "CANNOT_EVALUATE: unexpected error ({}: {})".format(
            type(exc).__name__, exc)
    try:
        out.close()
        _write(stdout, "{}: {}".format(NAME, summary))
    except Exception as exc:  # a summary the caller never received is exit 2, whatever the lint found
        if not _on("summary-write-guard"):
            raise
        _discard_unwritten(stdout)
        try:
            _write(stderr, "{}: CANNOT_EVALUATE: the summary could not be written to stdout ({})".format(
                NAME, type(exc).__name__))
        except Exception:
            _discard_unwritten(stderr)
        return EXIT_CANNOT_EVALUATE
    return code


def _discard_unwritten(stream):
    """Point a stream whose write failed at the null device, so the interpreter's final flush of the data still
    buffered cannot fail again and replace the exit code with Python's own 120 (the shape of
    tools/orch_dispatch_marker.py). When the stream's descriptor was closed, the open reuses that very number;
    it is then the stream's new target and is kept open. A stream with no descriptor is left as it is."""
    try:
        fd = stream.fileno()
    except (AttributeError, OSError, ValueError):
        return
    try:
        null = os.open(os.devnull, os.O_WRONLY)
    except OSError:
        return
    try:
        if null != fd:
            os.dup2(null, fd)
    except OSError:
        pass
    finally:
        if null != fd:
            os.close(null)


def _render(stream, line):
    """(text, size): the text _write writes for one line, newline included, and its size in bytes of the stream's
    encoding. What the encoding cannot carry is a backslash escape; a line whose bytes are over LINE_BYTES_MAX is
    cut to its first LINE_BYTES_MAX bytes less room for the widest note (and less a character the cut splits),
    then the note on how many bytes it kept. The sizes are exact for an ASCII-compatible encoding without state,
    such as UTF-8 or Latin-1 (a stateful encoding, such as UTF-16 with its byte order mark, is measured per line
    and can differ)."""
    encoding = getattr(stream, "encoding", None) or "utf-8"
    data = line.encode(encoding, "backslashreplace")
    if len(data) > LINE_BYTES_MAX and _on("line-bytes-cap"):
        widest = " [line cut: {} of its {} bytes kept]".format(LINE_BYTES_MAX, len(data))
        head = data[:LINE_BYTES_MAX - len(widest)].decode(encoding, "ignore").encode(encoding, "backslashreplace")
        data = head + " [line cut: {} of its {} bytes kept]".format(len(head), len(data)).encode(encoding)
    data += "\n".encode(encoding)
    return data.decode(encoding, "replace"), len(data)


def _write(stream, line):
    stream.write(_render(stream, line)[0])
    stream.flush()


class _Report:
    """A lint run's report lines, written to stream while they number at most DIAG_LINES_MAX and their bytes sum
    to at most DIAG_BYTES_MAX; from the first line that would pass either bound on, each is counted and left
    out, and close() writes one line that says how many were."""

    def __init__(self, stream):
        self.stream, self.lines, self.size, self.left = stream, 0, 0, 0

    def __call__(self, line):
        if self.left or (_on("report-lines-cap") and self.lines >= DIAG_LINES_MAX):
            self.left += 1
            return
        text, size = _render(self.stream, line)
        if _on("report-bytes-cap") and self.size + size > DIAG_BYTES_MAX:
            self.left += 1
            return
        self.stream.write(text)
        self.stream.flush()
        self.lines, self.size = self.lines + 1, self.size + size

    def close(self):
        if self.left:
            _write(self.stream, "{}: {} more report line{} left out (at most {} report lines of {} bytes in all "
                                "are printed: DIAG_LINES_MAX, DIAG_BYTES_MAX); the exit and the summary are "
                                "those of the whole report".format(NAME, self.left, "" if self.left == 1 else "s", DIAG_LINES_MAX,
                                              DIAG_BYTES_MAX))


USAGE = ("usage: check_brief_carryover.py --old FILE --old-sha256 HEX --new FILE [--keep FILE] [--checkout DIR]\n"
         "       check_brief_carryover.py --pins-only --new FILE --checkout DIR\n"
         "       check_brief_carryover.py [--self-test] [--execution-report ABS_PATH]")
# The bare run's probes of the static tables: (name, text, whether it must be read as a token or match).
STATIC_PROBES = (
    ("FILE", "plandemo07.md", True), ("FILE", "qademo05s-3001", True), ("FILE", "python3", False),
    ("FILE", "check_brief_capability.py", False), ("FILE", "1.0.5", False), ("FILE", "D-417", False),
    ("HEX", "a1b2c3d", True), ("HEX", "defaced", False), ("HEX", "1039504", False),
    ("LINES", "212 lines", True), ("LINES", "12,34 lines", False), ("ROUND", "gate 03", True),
    ("ROUND", "fourteenth gate", True), ("ROUND", "aggregate 3", False), ("PATH", "/srv/demo/wt-r08", True),
    ("PATH", "/srv/demo/wt", False),
)


def _static_config_problems():
    problems = []
    for cls, text, want in STATIC_PROBES:
        got = any(kind == cls for kind, _key, _written in line_tokens(text))
        if got != want:
            problems.append("{} {} {!r}".format(cls, "misses" if want else "reads", text))
    if len(ORDINAL_WORDS) != 97 or ORDINAL_WORDS.get("ninety-ninth") != 99 or ORDINAL_WORDS.get("third") != 3:
        problems.append("ORDINAL_WORDS does not hold third to ninety-ninth")
    if not (_canonical_re().fullmatch("REVIEW-PIN: " + "a1" * 20) and not _canonical_re().fullmatch("BRIEF-PIN x")):
        problems.append("the canonical pin pattern does not hold <LABEL>: <value>")
    return problems


def _bare_run():
    """The bare launch: its one line, and exit 2 when that line cannot be written (the stream is then pointed
    at the null device, as run() does, so the interpreter's final flush does not make the exit 120)."""
    problems = _static_config_problems()
    if problems:
        stream, code = sys.stderr, EXIT_CANNOT_EVALUATE
        line = "{}: CANNOT_EVALUATE: static configuration invalid: {}".format(NAME, "; ".join(problems))
    else:
        stream, code = sys.stdout, EXIT_OK
        line = ("{}: OK: static tables valid ({} probes); no brief was evaluated; lint a copied brief with "
                "check_brief_carryover.py --old FILE --old-sha256 HEX --new FILE [--keep FILE] [--checkout DIR], or "
                "a brief drafted with no copy source with check_brief_carryover.py --pins-only --new FILE "
                "--checkout DIR".format(NAME, len(STATIC_PROBES)))
    if not _on("bare-write-guard"):
        print(line, file=stream)
        return code
    try:
        _write(stream, line)
    except Exception as exc:  # a line the caller never received is exit 2, whatever the tables hold
        _discard_unwritten(stream)
        if stream is sys.stdout:
            try:
                _write(sys.stderr, "{}: CANNOT_EVALUATE: the bare run's line could not be written to stdout "
                                   "({})".format(NAME, type(exc).__name__))
            except Exception:
                _discard_unwritten(sys.stderr)
        return EXIT_CANNOT_EVALUATE
    return code


def main(argv=None):
    if argv is None:
        # The process entry: the command line, ended through the execution-report finalizer when the
        # self-test armed it (unarmed, exit_with is sys.exit).
        _code = main(sys.argv[1:])
        _finalizer = sys.modules.get("_selftest_exit_report")
        (sys.exit if _finalizer is None else _finalizer.exit_with)(_code)
    if not argv:
        return _bare_run()
    if argv[0] in ("--self-test", "--execution-report"):
        rest = argv[1:] if argv[0] == "--self-test" else list(argv)
        if not rest:
            return self_test()
        if len(rest) == 2 and rest[0] == "--execution-report" and os.path.isabs(rest[1]):
            return self_test(rest[1])
        if not _on("report-usage-write-guard"):
            print(USAGE, file=sys.stderr)
            return EXIT_CANNOT_EVALUATE
        try:
            _write(sys.stderr, USAGE)
        except Exception:  # a usage error the caller never read is still exit 2, as in run()
            _discard_unwritten(sys.stderr)
        return EXIT_CANNOT_EVALUATE
    return run(argv)


# SELF-TEST: production code ends here. Every fixture below is synthetic (no real brief text, path, or
# commit id): commit ids are made up or made at run time in throwaway repositories.

SUITE_ID = "brief-carryover-selftest"
CHECKS_MANIFEST = Path(__file__).resolve().parent / "selftest_checks.toml"
FAILURES = []
EXECUTED = []
_EXECUTED_SET = set()
_SEEN_LINES = []
# A round word next to a digit is assembled at run time, so no such text sits in this source.
RW = "ro" + "und"
# Made-up hex values: each holds a digit and a letter a to f within the part a case uses.
HEX40 = "a1b2c3d4" * 5
HEX64 = "c0ffee12" * 8
DIGEST64 = "9f8e7d6c" * 8
MADE40 = "b4d5e6f7" * 5
TAIL32 = "5e6f7a8b" * 4
OLD_PLAIN = "Synthetic earlier brief.\nNothing named here.\n"
HANDBACK = "HAND-BACK: copy plandemo07.md to the hand-back file."


def check(name, got, want):
    if name in _EXECUTED_SET:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name), file=sys.stderr)
        sys.exit(2)
    _EXECUTED_SET.add(name)
    EXECUTED.append(name)
    if got != want:
        FAILURES.append("{}: got {!r}, want {!r}".format(name, got, want))


def _without(names, thunk):
    """thunk() with the named mutation seams switched off, restored afterwards."""
    global _DISABLED
    names = frozenset([names] if isinstance(names, str) else names)
    if not names <= MUTATIONS:
        raise RuntimeError("self-test switches off an unknown seam {}".format(sorted(names - MUTATIONS)))
    saved = _DISABLED
    _DISABLED = saved | names
    try:
        return thunk()
    finally:
        _DISABLED = saved


def _patched(module, name, replacement, thunk):
    if not hasattr(module, name):
        raise RuntimeError("self-test patches an unknown attribute {}".format(name))
    saved = getattr(module, name)
    setattr(module, name, replacement)
    try:
        return thunk()
    finally:
        setattr(module, name, saved)


class _Result:
    def __init__(self, code, out, err):
        self.code, self.out, self.err = code, out, err

    def has(self, *needles):
        return all(needle in self.out or needle in self.err for needle in needles)

    def hard(self):
        return sum(1 for line in self.out.split("\n") if ": HARD CARRY-" in line)

    def info(self):
        return sum(1 for line in self.out.split("\n") if ": INFO KEPT-" in line)


class _Fixture:
    def __init__(self, base):
        self.base = Path(base)
        self.count = 0
        self.repo = self.repo2 = self.bare = self.sha_repo = None
        self.c = self.d = self.e = None

    def file(self, data, name="input.txt"):
        self.count += 1
        path = self.base / "f{:04d}-{}".format(self.count, name)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return str(path)

    def keep(self, new, entries, render=None):
        data = new if isinstance(new, bytes) else new.encode("utf-8")
        head = "RENDER-SHA256: {}\n".format(render or hashlib.sha256(data).hexdigest())
        return head + "".join("\t".join(entry) + "\n" for entry in entries)

    def lint(self, new, old=OLD_PLAIN, keep=None, checkout=None, pins_only=False, old_sha=None, extra=()):
        argv = list(extra)
        new_bytes = new if isinstance(new, bytes) else new.encode("utf-8")
        if isinstance(new, str):
            _SEEN_LINES.extend(new.split("\n"))
        argv += ["--new", self.file(new_bytes, "new.txt")]
        if pins_only:
            argv.insert(0, "--pins-only")
        else:
            old_bytes = old if isinstance(old, bytes) else old.encode("utf-8")
            argv += ["--old", self.file(old_bytes, "old.txt"),
                     "--old-sha256", old_sha or hashlib.sha256(old_bytes).hexdigest()]
            if keep is not None:
                argv += ["--keep", self.file(keep, "keep.txt")]
        if checkout is not None:
            argv += ["--checkout", str(checkout)]
        return _invoke(argv)


def _invoke(argv):
    out, err = io.StringIO(), io.StringIO()
    code = run(argv, out, err)
    return _Result(code, out.getvalue(), err.getvalue())


def _git(cwd, *args):
    probe = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, timeout=60)
    if probe.returncode != 0:
        raise RuntimeError("fixture git {} failed: {}".format(args[0], probe.stderr.strip()[:300]))
    return probe.stdout.strip()


def _make_repo(path, commits=1, object_format=None):
    """A throwaway repository with its own commits: the content names the repository, so two fixture
    repositories made in the same second never share a commit id."""
    os.makedirs(path)
    _git(path, "init", "-q", *(["--object-format=" + object_format] if object_format else []))
    ids = []
    for index in range(commits):
        Path(path, "f.txt").write_text("fixture {} {}\n".format(Path(path).name, index), encoding="utf-8")
        _git(path, "add", "f.txt")
        _git(path, "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "-c",
             "commit.gpgsign=false", "commit", "-q", "-m", "fixture {}".format(index))
        ids.append(_git(path, "rev-parse", "HEAD"))
    return ids


def _completed(commit):
    """The commit's first 8 hex digits plus 32 made-up ones that differ from the rest of it."""
    tail = TAIL32 if commit[8:40] != TAIL32 else TAIL32[::-1]
    return commit[:8] + tail


def _outcome(result, code, *needles, hard=None, info=None):
    """(got, want) for check(): want is (code, True, True, True); got is the result's exit code, whether every
    needle is in its output, and whether its HARD and INFO line counts are hard and info (when given). A
    mismatch carries the tail of the result's output, so a failure shows what the run printed. Every call site
    writes its check id as a string literal or a for-loop literal, check("<id>", *_outcome(...)), so the
    execution gate's static layer resolves it."""
    got = (result.code, result.has(*needles), hard is None or result.hard() == hard,
           info is None or result.info() == info)
    want = (code, True, True, True)
    return (got if got == want else (got, result.out[-400:], result.err[-300:])), want


def _processor_seconds():
    """The processor time, user and system, of this process and of its children that ended and were waited
    for, in seconds."""
    spent = os.times()
    return time.process_time() + spent.children_user + spent.children_system


def _cost(name, budget, want, work, tries=3, read=_processor_seconds):
    """(work(), whether it cost less than budget, (name, readings, budget)): the processor seconds of one run of
    work are one reading. One reading can come out far over what the same work costs in the next, so work is run
    again after a reading that is not under budget, until tries readings are taken; work that is slow each time
    is over budget in all of them. A result other than want ends the runs at once: it is given back, and its
    reading is the last one."""
    readings = []
    while True:
        start = read()
        got = work()
        readings.append(read() - start)
        if got != want or readings[-1] < budget or len(readings) >= tries:
            return got, readings[-1] < budget, (name, readings, budget)


def _ratio(name, want, normal, slow, read=_processor_seconds):
    """(slow(), whether it cost at least RATIO_MIN times what normal() costs, the text a red row prints). Both
    are read in this process, one after the other, so a faster processor makes both smaller. A normal reading
    can come out far too high, which would make the ratio small, so normal is run three times and its smallest
    reading counts, as NORMAL_FLOOR when it is smaller than that. A smallest reading of zero is refused. A result
    of normal other than want ends the runs at once: it is given back with False and a text whose last reading is
    its own."""
    readings = []
    for work in (normal, normal, normal, slow):
        start = read()
        got = work()
        readings.append(read() - start)
        if got != want and len(readings) < 4:
            return got, False, "{}: normal form {} s of processor time, the last with a wrong result".format(
                name, " then ".join("{:.6f}".format(reading) for reading in readings))
    cost, least = readings.pop(), min(readings)
    counted = max(least, NORMAL_FLOOR)
    text = "{}: normal form {} s, counted as {:.6f} s, slow form {:.6f} s of processor time, ratio {:.6f}, wanted {}"
    return got, least > 0 and cost / counted >= RATIO_MIN, text.format(
        name, " then ".join("{:.6f}".format(reading) for reading in readings), counted, cost, cost / counted, RATIO_MIN)


def _costed(want, got, *costs):
    """(got, want) for check() of a row that judges a cost: costs holds the last part of each _cost or _ratio
    result. A mismatch carries each of them, so a red row says what it measured."""
    if got != want:
        got = (got, [cost if isinstance(cost, str) else "{}: {} s of processor time, budget {} s".format(
            cost[0], " then ".join("{:.6f}".format(reading) for reading in cost[1]), cost[2]) for cost in costs])
    return got, want


def _cases_record(fx):
    c, f = fx.c, _completed(fx.c)
    pair = HANDBACK + "\n"
    check("carry/handback-file", *_outcome(fx.lint("New brief.\n" + pair, "Old brief.\n" + pair), 1,
                                           "HARD CARRY-FILE"))
    check("revert/file-class-off", *_outcome(_without("file-class", lambda: fx.lint("New brief.\n" + pair,
                                                                                     "Old brief.\n" + pair)), 0))
    check("fix/handback-corrected", *_outcome(fx.lint("New brief.\n" + pair.replace("07", "09"),
                                                      "Old brief.\n" + pair), 0))
    sizes = "SIZES: 212 lines\n"
    check("carry/sizes-lines", *_outcome(fx.lint(sizes, sizes), 1, "HARD CARRY-LINES"))
    check("revert/lines-class-off", *_outcome(_without("lines-class", lambda: fx.lint(sizes, sizes)), 0))
    named = "It named plan 07 and gate 03 files.\n"
    check("carry/sizes-round", *_outcome(fx.lint(named, named), 1, "HARD CARRY-ROUND: plan 7 carried",
                                         "HARD CARRY-ROUND: gate 3 carried", hard=2))
    check("revert/round-class-off", *_outcome(_without("round-class", lambda: fx.lint(named, named)), 0))
    digest = "The digest was {}.\n".format(DIGEST64)
    check("carry/plan-digest", *_outcome(fx.lint(digest, digest), 1, "HARD CARRY-HEX"))
    check("revert/hex-class-off", *_outcome(_without("hex-class", lambda: fx.lint(digest, digest)), 0))
    for carry_id, revert_id, stale, seam in (
            ("carry/questions-file", "revert/file-class-off/questions-file", "the verifier qademo05v-3001.txt",
             "file-class"),
            ("carry/questions-round", "revert/round-class-off/questions-round", "the " + RW + " 04 verifier",
             "round-class"),
            ("carry/questions-ordinal", "revert/ordinal-off/questions-ordinal", "the fourteenth gate legs",
             "ordinal")):
        old = "ROUND: earlier.\nQUESTIONS (1) Name {}.\n".format(stale)
        new = "ROUND: corrected.\nQUESTIONS (1) Name {}.\n".format(stale)
        check(carry_id, *_outcome(fx.lint(new, old), 1, "HARD CARRY-"))
        check(revert_id, *_outcome(_without(seam, lambda: fx.lint(new, old)), 0))
    for completed_id, revert_id, pinmode_id, revert_pinmode_id, fix_id, fix_pinmode_id, head in (
            ("pin/completed-brief-pin", "revert/pin-resolution-off/completed-brief-pin",
             "pinmode/completed-brief-pin", "revert/pin-resolution-off/pinmode-completed-brief-pin",
             "fix/pin-real-id/brief-pin", "fix/pinmode-real-id/brief-pin", "BRIEF-PIN: {}\n"),
            ("pin/completed-result-base", "revert/pin-resolution-off/completed-result-base",
             "pinmode/completed-result-base", "revert/pin-resolution-off/pinmode-completed-result-base",
             "fix/pin-real-id/result-base", "fix/pinmode-real-id/result-base", "ORCH-RESULT-BASE: {}\n")):
        text = head.format(f)
        good = text.replace(f, c)
        check(completed_id, *_outcome(fx.lint(text, checkout=fx.repo), 2, "does not resolve"))
        check(revert_id, *_outcome(_without("pin-resolution", lambda: fx.lint(text, checkout=fx.repo)), 0))
        check(pinmode_id, *_outcome(fx.lint(text, checkout=fx.repo, pins_only=True), 2, "does not resolve"))
        check(revert_pinmode_id,
              *_outcome(_without("pin-resolution", lambda: fx.lint(text, checkout=fx.repo, pins_only=True)), 0))
        check(fix_id, *_outcome(fx.lint(good, checkout=fx.repo), 0))
        check(fix_pinmode_id, *_outcome(fx.lint(good, checkout=fx.repo, pins_only=True), 0,
                                        "OK: pins only, 1 pin values resolved"))


def _cases_review_pin(fx):
    c, d, f = fx.c, fx.d, _completed(fx.c)
    brief = "Dispatch brief.\nREVIEW-PIN: {}\nAnswer the questions.\n"
    check("pin/review-pin-completed", *_outcome(fx.lint(brief.format(f), checkout=fx.repo), 2, "does not resolve"))
    check("pin/review-pin-completed/pinmode",
          *_outcome(fx.lint(brief.format(f), checkout=fx.repo, pins_only=True), 2, "does not resolve"))
    check("revert/review-pin-label-off/completed",
          *_outcome(_without("review-pin-label", lambda: fx.lint(brief.format(f), checkout=fx.repo)), 0))
    check("revert/review-pin-label-off/completed-pinmode",
          *_outcome(_without("review-pin-label", lambda: fx.lint(brief.format(f), checkout=fx.repo, pins_only=True)),
                    2, "no BRIEF-PIN, REVIEWED HEAD, REVIEW-PIN or ORCH-RESULT-BASE line"))
    check("revert/pin-resolution-off/review-pin-completed",
          *_outcome(_without("pin-resolution", lambda: fx.lint(brief.format(f), checkout=fx.repo)), 0))
    check("revert/pin-resolution-off/review-pin-completed-pinmode",
          *_outcome(_without("pin-resolution", lambda: fx.lint(brief.format(f), checkout=fx.repo, pins_only=True)),
                    0))
    # The old brief is OLD_PLAIN: it holds no HEX token, so C is carried from nothing.
    check("fix/review-pin-real-id", *_outcome(fx.lint(brief.format(c), checkout=fx.repo), 0))
    check("fix/review-pin-real-id/pinmode", *_outcome(fx.lint(brief.format(c), checkout=fx.repo, pins_only=True), 0,
                                                      "OK: pins only, 1 pin values resolved"))
    check("revert/review-pin-label-off/real-id-pinmode",
          *_outcome(_without("review-pin-label", lambda: fx.lint(brief.format(c), checkout=fx.repo, pins_only=True)),
                    2, "no BRIEF-PIN"))
    stale = brief.format(c)
    check("carry/stale-review-pin", *_outcome(fx.lint(stale, stale, checkout=fx.repo), 1, "HARD CARRY-HEX"))
    check("revert/hex-class-off/stale-review-pin",
          *_outcome(_without("hex-class", lambda: fx.lint(stale, stale, checkout=fx.repo)), 0))
    check("fix/review-pin-updated", *_outcome(fx.lint(brief.format(d), stale, checkout=fx.repo), 0))
    check("revert/review-pin-label-off/stale-review-pin",
          *_outcome(_without("review-pin-label", lambda: fx.lint(stale, stale, checkout=fx.repo)), 1,
                    "HARD CARRY-HEX"))
    relabelled_old = "Dispatch brief.\nBRIEF-PIN: {}\n".format(c)
    check("carry/stale-review-pin-relabelled", *_outcome(fx.lint(stale, relabelled_old, checkout=fx.repo), 1,
                                                         "HARD CARRY-HEX"))
    check("revert/hex-class-off/stale-review-pin-relabelled",
          *_outcome(_without("hex-class", lambda: fx.lint(stale, relabelled_old, checkout=fx.repo)), 0))
    keep = fx.keep(stale, [("HEX", c, "the review pin is unchanged on purpose", "REVIEW-PIN: " + c)])
    check("carry/stale-review-pin-kept-unresolvable",
          *_outcome(fx.lint(stale, stale, keep=keep, checkout=fx.repo2), 2, "does not resolve", "INFO KEPT-HEX"))
    check("revert/review-pin-label-off/kept-unresolvable",
          *_outcome(_without("review-pin-label", lambda: fx.lint(stale, stale, keep=keep, checkout=fx.repo2)), 0))
    two = "REVIEW-PIN: {}\nREVIEW-PIN: {}\n".format(c, d)
    check("pin/review-pins-disagree", *_outcome(fx.lint(two, checkout=fx.repo), 2, "does not agree"))
    check("pin/review-pins-disagree/pinmode",
          *_outcome(fx.lint(two, checkout=fx.repo, pins_only=True), 2, "does not agree"))
    check("revert/review-pin-agreement-off",
          *_outcome(_without("review-pin-agreement", lambda: fx.lint(two, checkout=fx.repo, pins_only=True)), 0))
    short = "REVIEW-PIN: {}\n".format(c[:12])
    check("pin/review-pin-short", *_outcome(fx.lint(short, checkout=fx.repo), 2, "not a full 40 or 64 hex id"))
    check("pin/review-pin-short/pinmode",
          *_outcome(fx.lint(short, checkout=fx.repo, pins_only=True), 2, "not a full"))
    check("revert/review-pin-form-off",
          *_outcome(_without("review-pin-form", lambda: fx.lint(short, checkout=fx.repo, pins_only=True)), 0))
    check("cannot/review-pin-no-checkout",
          *_outcome(fx.lint("Dispatch brief.\nREVIEW-PIN: {}\n".format(MADE40)), 2, "no --checkout"))
    check("revert/review-pin-label-off/no-checkout",
          *_outcome(_without("review-pin-label", lambda: fx.lint("Dispatch brief.\nREVIEW-PIN: {}\n".format(MADE40))),
                    0))
    # The tool's own readers read the decoded text: a format character inside code is removed first.
    coded = "Dispatch brief.\n`REVIEW-\N{ZERO WIDTH SPACE}PIN: {}`\n".format(f)
    check("pin/review-pin-format-char-in-code", *_outcome(fx.lint(coded, checkout=fx.repo), 2, "not in the form"))
    check("revert/label-readers-on-raw",
          *_outcome(_without("label-readers-on-decoded", lambda: fx.lint(coded, checkout=fx.repo)), 0))


def _cases_pinform(fx):
    c, f = fx.c, _completed(fx.c)
    forms = (("bullet", "- BRIEF-PIN: {}"), ("numbered", "1. BRIEF-PIN: {}"), ("heading", "# BRIEF-PIN: {}"),
             ("no-colon", "BRIEF-PIN {}"), ("equals", "BRIEF-PIN={}"), ("base-bullet", "- ORCH-RESULT-BASE: {}"),
             ("base-no-colon", "ORCH-RESULT-BASE {}"), ("base-equals", "ORCH-RESULT-BASE={}"))
    # Each row: its five check ids, then the form (forms[index][1]); a result-base form is refused by P9's own
    # reader first, so its carry reason names P9's refusal.
    for carry_id, pinmode_id, commit_id, revert_carry_id, revert_pinmode_id, form, needle in (
            ("pinform/bullet/carry", "pinform/bullet/pinmode", "pinform/bullet/commit-value",
             "revert/legacy-pin-rule/bullet/carry", "revert/legacy-pin-rule/bullet/pinmode", forms[0][1],
             "not in the form"),
            ("pinform/numbered/carry", "pinform/numbered/pinmode", "pinform/numbered/commit-value",
             "revert/legacy-pin-rule/numbered/carry", "revert/legacy-pin-rule/numbered/pinmode", forms[1][1],
             "not in the form"),
            ("pinform/heading/carry", "pinform/heading/pinmode", "pinform/heading/commit-value",
             "revert/legacy-pin-rule/heading/carry", "revert/legacy-pin-rule/heading/pinmode", forms[2][1],
             "not in the form"),
            ("pinform/no-colon/carry", "pinform/no-colon/pinmode", "pinform/no-colon/commit-value",
             "revert/legacy-pin-rule/no-colon/carry", "revert/legacy-pin-rule/no-colon/pinmode", forms[3][1],
             "not in the form"),
            ("pinform/equals/carry", "pinform/equals/pinmode", "pinform/equals/commit-value",
             "revert/legacy-pin-rule/equals/carry", "revert/legacy-pin-rule/equals/pinmode", forms[4][1],
             "not in the form"),
            ("pinform/base-bullet/carry", "pinform/base-bullet/pinmode", "pinform/base-bullet/commit-value",
             "revert/legacy-pin-rule/base-bullet/carry", "revert/legacy-pin-rule/base-bullet/pinmode", forms[5][1],
             "ORCH-RESULT-BASE"),
            ("pinform/base-no-colon/carry", "pinform/base-no-colon/pinmode", "pinform/base-no-colon/commit-value",
             "revert/legacy-pin-rule/base-no-colon/carry", "revert/legacy-pin-rule/base-no-colon/pinmode",
             forms[6][1], "ORCH-RESULT-BASE"),
            ("pinform/base-equals/carry", "pinform/base-equals/pinmode", "pinform/base-equals/commit-value",
             "revert/legacy-pin-rule/base-equals/carry", "revert/legacy-pin-rule/base-equals/pinmode",
             forms[7][1], "ORCH-RESULT-BASE")):
        line = form.format(f)
        pinmode_brief = "BRIEF-PIN: {}\n{}\n".format(c, line)
        check(carry_id, *_outcome(fx.lint(line + "\n", checkout=fx.repo), 2, "line 1: ", needle))
        check(pinmode_id, *_outcome(fx.lint(pinmode_brief, checkout=fx.repo, pins_only=True), 2, "line 2: "))
        check(commit_id, *_outcome(fx.lint(form.format(c) + "\n", checkout=fx.repo), 2))
        check(revert_carry_id, *_outcome(_without("legacy-pin-rule", lambda: fx.lint(line + "\n", checkout=fx.repo)),
                                         0))
        check(revert_pinmode_id,
              *_outcome(_without("legacy-pin-rule", lambda: fx.lint(pinmode_brief, checkout=fx.repo, pins_only=True)),
                        0))
    reviews = (("review-bullet", "- REVIEW-PIN: {}"), ("review-no-colon", "REVIEW-PIN {}"),
               ("review-equals", "REVIEW-PIN={}"), ("review-bold", "**REVIEW-PIN:** {}"))
    # Each row: its four check ids, then the form (reviews[index][1]).
    for carry_id, pinmode_id, revert_carry_id, revert_pinmode_id, form in (
            ("pinform/review-bullet/carry", "pinform/review-bullet/pinmode",
             "revert/review-pin-label-off/review-bullet/carry", "revert/review-pin-label-off/review-bullet/pinmode",
             reviews[0][1]),
            ("pinform/review-no-colon/carry", "pinform/review-no-colon/pinmode",
             "revert/review-pin-label-off/review-no-colon/carry",
             "revert/review-pin-label-off/review-no-colon/pinmode", reviews[1][1]),
            ("pinform/review-equals/carry", "pinform/review-equals/pinmode",
             "revert/review-pin-label-off/review-equals/carry", "revert/review-pin-label-off/review-equals/pinmode",
             reviews[2][1]),
            ("pinform/review-bold/carry", "pinform/review-bold/pinmode",
             "revert/review-pin-label-off/review-bold/carry", "revert/review-pin-label-off/review-bold/pinmode",
             reviews[3][1])):
        line = form.format(f)
        pinmode_brief = "BRIEF-PIN: {}\n{}\n".format(c, line)
        check(carry_id, *_outcome(fx.lint(line + "\n", checkout=fx.repo), 2, "not in the form"))
        check(pinmode_id, *_outcome(fx.lint(pinmode_brief, checkout=fx.repo, pins_only=True), 2))
        check(revert_carry_id,
              *_outcome(_without("review-pin-label", lambda: fx.lint(line + "\n", checkout=fx.repo)), 0))
        check(revert_pinmode_id,
              *_outcome(_without("review-pin-label", lambda: fx.lint(pinmode_brief, checkout=fx.repo,
                                                                     pins_only=True)), 0))
    names = cbc.PreflightText(*(("\n".join(form.format(f) for _, form in forms[:5]),) * 2))
    check("fixture/p3-reads-pin-forms", sorted(number for number, _ in names.pins), [1, 2, 3, 4, 5])
    refused = []
    for _, form in forms[5:]:
        try:
            cbc.result_base_declarations(form.format(f))
            refused.append(False)
        except CannotEvaluate:
            refused.append(True)
    check("fixture/p9-refuses-base-forms", refused, [True, True, True])
    review_lines = ["REVIEW-PIN: " + c] + [form.format(f) for _, form in reviews]
    text = "\n".join(review_lines)
    names = cbc.PreflightText(text, text)
    try:
        declared = cbc.result_base_declarations(text)
    except CannotEvaluate:
        declared = "raised"
    check("fixture/p3-p9-read-no-review-pin", (names.pins, names.bad_pins, names.near_pins, declared),
          ([], [], [], []))


def _cases_pins(fx):
    c, d, f = fx.c, fx.d, _completed(fx.c)
    check("pin/reviewed-head-completed",
          *_outcome(fx.lint("REVIEWED HEAD: {}\n".format(f), checkout=fx.repo), 2, "does not resolve"))
    check("revert/pin-resolution-off/reviewed-head-completed",
          *_outcome(_without("pin-resolution", lambda: fx.lint("REVIEWED HEAD: {}\n".format(f), checkout=fx.repo)),
                    0))
    disagree = "BRIEF-PIN: {}\nREVIEWED HEAD: {}\n".format(c, d[:8])
    check("pin/reviewed-head-disagrees", *_outcome(fx.lint(disagree, checkout=fx.repo), 2, "does not agree"))
    check("revert/pin-agreement-off/reviewed-head-disagrees",
          *_outcome(_without("pin-agreement", lambda: fx.lint(disagree, checkout=fx.repo)), 0))
    heads = "REVIEWED HEAD: {}\nREVIEWED HEAD: {}\n".format(c, d)
    check("pin/reviewed-heads-disagree", *_outcome(fx.lint(heads, checkout=fx.repo), 2, "does not agree"))
    check("pin/reviewed-heads-disagree/pinmode", *_outcome(fx.lint(heads, checkout=fx.repo, pins_only=True), 2))
    check("revert/reviewed-head-self-agreement-off",
          *_outcome(_without("reviewed-head-self-agreement", lambda: fx.lint(heads, checkout=fx.repo,
                                                                             pins_only=True)), 0))
    check("pinmode/reviewed-head-only", *_outcome(fx.lint("REVIEWED HEAD: {}\n".format(c), checkout=fx.repo,
                                                          pins_only=True), 0, "OK: pins only, 1 pin values resolved"))
    check("pinmode/reviewed-head-only-completed",
          *_outcome(fx.lint("REVIEWED HEAD: {}\n".format(f), checkout=fx.repo, pins_only=True), 2))
    check("pin/lookalike-non-hex", *_outcome(fx.lint("Brief-Pin: main\n"), 2, "not in the form"))
    check("revert/label-helper-off", *_outcome(_without("label-helper", lambda: fx.lint("Brief-Pin: main\n")), 0))
    check("pin/text-after-value", *_outcome(fx.lint("BRIEF-PIN: {} (main)\n".format(c), checkout=fx.repo), 2))
    upper = "BRIEF-PIN: {}\n".format(c.upper())
    check("fixture/p3-reads-upper-case-pin", [number for number, _ in cbc.PreflightText(upper, upper).pins], [1])
    check("pin/upper-case-value", *_outcome(fx.lint(upper, checkout=fx.repo), 2))
    check("pin/wrapped-value", *_outcome(fx.lint("BRIEF-PIN: {}\n{}\n".format(c[:8], f[8:]), checkout=fx.repo,
                                                 pins_only=True), 0, "OK: pins only, 1 pin values resolved"))
    check("pin/wrapped-value/empty-label",
          *_outcome(fx.lint("BRIEF-PIN:\n{}\n".format(f), checkout=fx.repo, pins_only=True), 2))
    check("pin/wrapped-value/review-pin",
          *_outcome(fx.lint("REVIEW-PIN: {}\n{}\n".format(c[:8], f[8:]), checkout=fx.repo, pins_only=True), 2))
    pin = "BRIEF-PIN: {}\n".format(c)
    check("pinmode/no-pin-line",
          *_outcome(fx.lint("A fresh brief.\n", checkout=fx.repo, pins_only=True), 2, "no BRIEF-PIN"))
    check("revert/pinmode-require-pin-off",
          *_outcome(_without("pinmode-require-pin", lambda: fx.lint("A fresh brief.\n", checkout=fx.repo,
                                                                    pins_only=True)), 0))
    check("pinmode/no-checkout", *_outcome(_invoke(["--pins-only", "--new", fx.file(pin)]), 2))
    old = fx.file(OLD_PLAIN)
    for check_id, extra in (("pinmode/with-old", ["--old", old]),
                            ("pinmode/with-old-sha256",
                             ["--old-sha256", hashlib.sha256(OLD_PLAIN.encode()).hexdigest()]),
                            ("pinmode/with-keep", ["--keep", fx.file(fx.keep(pin, []))])):
        check(check_id, *_outcome(fx.lint(pin, checkout=fx.repo, pins_only=True, extra=extra), 2, "--pins-only"))
    check("revert/pinmode-exclusive-off",
          *_outcome(_without("pinmode-exclusive", lambda: fx.lint(pin, checkout=fx.repo, pins_only=True,
                                                                  extra=["--old", old])), 0,
                    "OK: pins only, 1 pin values resolved"))
    check("pinmode/lookalike", *_outcome(fx.lint("Brief-Pin: x\n", checkout=fx.repo, pins_only=True), 2))
    check("pinmode/disagree", *_outcome(fx.lint("BRIEF-PIN: {}\nBRIEF-PIN: {}\n".format(c, fx.d), checkout=fx.repo,
                                                pins_only=True), 2, "does not agree"))
    # Pin mode runs no scan: the scan seam is never called (a scan with an empty old index would exit 0 too).
    def scans_in_pinmode():
        calls = []

        def recording(*args):
            calls.append(len(args[0]))
            return _scan(*args)
        result = _patched(sys.modules[__name__], "_scan_lines", recording,
                          lambda: fx.lint(pin + HANDBACK + "\n", checkout=fx.repo, pins_only=True))
        return result.code, result.has("OK: pins only, 1 pin values resolved"), calls
    check("pinmode/carry-not-scanned", scans_in_pinmode(), (0, True, []))
    check("revert/pinmode-skip-scan-off", _without("pinmode-skip-scan", scans_in_pinmode), (0, True, [3]))
    # A brief that names no pin label runs none of the pin check's readers, the existing lint's PreflightText
    # included, so a long line that reader is slow on costs nothing there; a pin label anywhere runs them all.
    def preflights(text, **options):
        built = []

        def counting(*args, **kwargs):
            built.append(1)
            return preflight(*args, **kwargs)
        preflight = cbc.PreflightText
        result = _patched(cbc, "PreflightText", counting, lambda: fx.lint(text, **options))
        return result.code, len(built)
    plus = "Plain brief.\n" + "+" * (4 * PIN_LINE_MAX) + "\n"
    check("pin/no-label-skips-readers", preflights(plus), (0, 0))
    check("revert/pin-skip-off", _without(("pin-skip", "pin-work-budget", "pin-line-cap"), lambda: preflights(plus)),
          (0, 1))
    check("pin/label-word-runs-readers", preflights("The reviewed\N{NO-BREAK SPACE}head moved.\n"), (0, 1))
    # With a pin label, a text whose squared line lengths sum to over PIN_WORK_MAX is exit 2 that names the
    # budget, and the readers are never run; a text exactly at the budget is read. Both texts are the pin line
    # and then lines of "+" of at most PIN_LINE_MAX characters, so the earlier per-line cap (the budget seam off)
    # reads the one over the budget too.
    def at_work(head, work):
        lines, left = [head], work - len(head) * len(head)
        while left:
            size = min(math.isqrt(left), PIN_LINE_MAX)
            lines.append("+" * size)
            left -= size * size
        return "\n".join(lines) + "\n"
    at, over = at_work(pin.rstrip("\n"), PIN_WORK_MAX), at_work(pin.rstrip("\n"), PIN_WORK_MAX + 1)
    check("pin/work-at-budget", preflights(at, checkout=fx.repo), (0, 1))
    check("pin/work-over-budget", preflights(over, checkout=fx.repo), (2, 0))
    check("pin/work-over-budget/reason", *_outcome(fx.lint(over, checkout=fx.repo), 2,
                                                   "CANNOT_EVALUATE: a brief that names a pin label, whose decoded "
                                                   "lines have squared lengths that sum to {}".format(
                                                       PIN_WORK_MAX + 1), "(PIN_WORK_MAX)"))
    check("revert/pin-work-budget-off",
          *_outcome(_without("pin-work-budget", lambda: fx.lint(over, checkout=fx.repo)), 0))
    # One line of 18692 characters beside a pin label (the longest line the O8-1 finding reports) is read; the
    # earlier per-line cap refused it.
    wide = pin + "+" * 18692 + "\n"
    check("pin/long-line-under-budget", preflights(wide, checkout=fx.repo), (0, 1))
    check("revert/pin-work-budget-off/long-line",
          _without("pin-work-budget", lambda: preflights(wide, checkout=fx.repo)), (2, 0))
    branch = next(value for value in ("deadbe12", "facade34", "beaded56") if not c.startswith(value)
                  and not fx.d.startswith(value))
    _git(fx.repo, "branch", branch, c)
    try:
        branch_resolved = _resolve_revision(fx.repo, branch)
    except CannotEvaluate as exc:
        branch_resolved = str(exc)
    check("fixture/short-pin-branch-resolves", branch_resolved, c)
    check("pin/branch-named-like-pin", *_outcome(fx.lint("BRIEF-PIN: {}\n".format(branch), checkout=fx.repo), 2,
                                                 "resolves through a ref"))
    check("revert/pin-prefix-check-off",
          *_outcome(_without("pin-prefix-check", lambda: fx.lint("BRIEF-PIN: {}\n".format(branch),
                                                                 checkout=fx.repo)), 0))
    e = fx.e or "0" * 64
    try:
        resolved = _resolve_revision(fx.sha_repo, e[:40]) if fx.sha_repo else "no sha256 repository"
    except CannotEvaluate as exc:
        resolved = str(exc)
    check("fixture/sha256-abbrev-resolves", (len(e), resolved), (64, e))
    for pin_id, pinmode_id, revert_id, head, flip in (
            ("pin/result-base-40-in-sha256", "pin/result-base-40-in-sha256/pinmode", "revert/result-base-equality-off",
             "ORCH-RESULT-BASE: {}\n", "result-base-equality"),
            ("pin/review-pin-40-in-sha256", "pin/review-pin-40-in-sha256/pinmode", "revert/review-pin-equality-off",
             "REVIEW-PIN: {}\n", "review-pin-equality")):
        text = head.format(e[:40])
        check(pin_id, *_outcome(fx.lint(text, checkout=fx.sha_repo), 2, "does not resolve to that commit"))
        check(pinmode_id, *_outcome(fx.lint(text, checkout=fx.sha_repo, pins_only=True), 2))
        check(revert_id, *_outcome(_without(flip, lambda: fx.lint(text, checkout=fx.sha_repo)), 0))
    check("fix/result-base-full-64", *_outcome(fx.lint("ORCH-RESULT-BASE: {}\n".format(e), checkout=fx.sha_repo), 0))
    check("pin/disagree", *_outcome(fx.lint("BRIEF-PIN: {}\nBRIEF-PIN: {}\n".format(c, fx.d), checkout=fx.repo), 2,
                                    "does not agree"))
    check("revert/pin-agreement-off/disagree",
          *_outcome(_without("pin-agreement", lambda: fx.lint("BRIEF-PIN: {}\nBRIEF-PIN: {}\n".format(c, fx.d),
                                                              checkout=fx.repo)), 0))
    short = "ORCH-RESULT-BASE: {}\n".format(c[:12])
    check("pin/result-base-short", *_outcome(fx.lint(short, checkout=fx.repo), 2))
    check("revert/result-base-p9-off", *_outcome(_without(("result-base-p9", "result-base-equality"),
                                                          lambda: fx.lint(short, checkout=fx.repo)), 0))
    dash = "BRIEF\N{NON-BREAKING HYPHEN}PIN: main\n"
    check("pin/lookalike-pd-dash", *_outcome(fx.lint(dash), 2, "not in the form"))
    check("fixture/p3-misses-folded-non-hex",
          (lambda n: (n.pins, n.bad_pins, n.near_pins))(cbc.PreflightText(dash, dash)), ([], [], []))
    check("revert/pin-fold-off", *_outcome(_without("pin-fold", lambda: fx.lint(dash)), 0))
    dash_hex = "BRIEF\N{NON-BREAKING HYPHEN}PIN: {}\n".format(c)
    check("fixture/p3-near-pins-folded-hex",
          [number for number, _ in cbc.PreflightText(dash_hex, dash_hex).near_pins], [1])
    check("pin/lookalike-pd-dash-hex", *_outcome(fx.lint(dash_hex, checkout=fx.repo), 2))
    wide = "".join(chr(ord(ch) + 0xFEE0) if ch.isalpha() else ch for ch in "BRIEF-PIN")
    check("pin/lookalike-fullwidth", *_outcome(fx.lint(wide + ": x\n"), 2))
    check("pin/lookalike-bold", *_outcome(fx.lint("**BRIEF-PIN:** x\n"), 2))
    check("pin/lookalike-mixed-case", *_outcome(fx.lint("Brief-Pin: x\n"), 2))
    for lookalike_id, revert_id, line in (
            ("pin/lookalike-review-mixed-case", "revert/review-pin-label-off/lookalike-review-mixed-case",
             "Review-Pin: x\n"),
            ("pin/lookalike-review-pd-dash", "revert/review-pin-label-off/lookalike-review-pd-dash",
             "REVIEW\N{NON-BREAKING HYPHEN}PIN: x\n")):
        check(lookalike_id, *_outcome(fx.lint(line), 2))
        check(revert_id, *_outcome(_without("review-pin-label", lambda: fx.lint(line)), 0))
    both = "BRIEF-PIN: {}\n".format(c)
    keep = fx.keep(both, [("HEX", c, "the pin is unchanged on purpose", both.strip())])
    check("pin/kept-carried-pin/no-keep", *_outcome(fx.lint(both, both, checkout=fx.repo), 1, "HARD CARRY-HEX"))
    check("pin/kept-carried-pin/kept",
          *_outcome(fx.lint(both, both, keep=keep, checkout=fx.repo), 0, "INFO KEPT-HEX"))
    check("pin/kept-carried-pin/checkout-lacks-commit",
          *_outcome(fx.lint(both, both, keep=keep, checkout=fx.repo2), 2, "does not resolve"))


def _cases_tokens(fx):
    old = "Base {} named.\n".format(HEX40)
    new = "Base {} named.\n".format(HEX40[:7])
    check("hex/prefix-carried", *_outcome(fx.lint(new, old), 1, "HARD CARRY-HEX"))
    check("revert/hex-prefix-off/prefix", *_outcome(_without("hex-prefix", lambda: fx.lint(new, old)), 0))
    old64, new64 = "Digest {}.\n".format(HEX64), "Digest {}.\n".format(HEX64[:12])
    check("hex/sha256-abbrev", *_outcome(fx.lint(new64, old64), 1, "HARD CARRY-HEX"))
    check("revert/hex-prefix-off/sha256-abbrev", *_outcome(_without("hex-prefix", lambda: fx.lint(new64, old64)), 0))
    word_old, word_new = "the fourteenth gate run\n", "the 14th gate run\n"
    check("round/word-equals-digit", *_outcome(fx.lint(word_new, word_old), 1, "HARD CARRY-ROUND"))
    check("revert/ordinal-off/word-equals-digit",
          *_outcome(_without("ordinal", lambda: fx.lint(word_new, word_old)), 0))
    check("round/case-folded",
          *_outcome(fx.lint(RW + " 04 notes\n", RW.capitalize() + " 04 notes\n"), 1, "CARRY-ROUND"))
    joined = "see plan07 again\n"
    check("round/joined-plan-number", *_outcome(fx.lint(joined, joined), 1, "HARD CARRY-ROUND"))
    check("revert/plan-joined-off", *_outcome(_without("plan-joined", lambda: fx.lint(joined, joined)), 0))
    # Each row: the carry check id, the id of its revert (the seam switched off), the old and new text, the
    # needle and the seam.
    for carry_id, revert_id, old_text, new_text, needle, seam in (
            ("path/descendant-carried", "revert/path-class-off/path-descendant-carried",
             "Work in /srv/demo/wt-r08 now.\n", "Edit /srv/demo/wt-r08/tools/x.py now.\n", "CARRY-PATH",
             "path-class"),
            ("path/quoted-carried", "revert/path-class-off/path-quoted-carried",
             'path: "/srv/demo/wt-r08", next\n', 'path: "/srv/demo/wt-r08", next\n',
             "CARRY-PATH: /srv/demo/wt-r08 ", "path-class"),
            ("path/attached-carried", "revert/attached-strip-off/path-attached-carried",
             "run --checkout=/srv/demo/wt-r08 here\n", "see (/srv/demo/wt-r08) here\n",
             "CARRY-PATH: /srv/demo/wt-r08 ", "attached-strip"),
            ("file/parenthesised-carried", "revert/attached-strip-off/file-parenthesised-carried",
             "a note (plandemo07.md) here\n", "copy plandemo07.md back\n", "CARRY-FILE", "attached-strip"),
            ("file/bracketed-carried", "revert/attached-strip-off/file-bracketed-carried",
             "a note [plandemo07.md] here\n", "a note <plandemo07.md> here\n", "CARRY-FILE", "attached-strip"),
            ("file/after-equals-carried", "revert/attached-strip-off/file-after-equals-carried",
             "run --out=plandemo07.md now\n", "copy plandemo07.md back\n", "CARRY-FILE", "attached-strip"),
            ("file/citation-carried", "revert/citation-strip-off/file-citation-carried",
             "see qademo05v-3001.txt:72 there\n", "see qademo05v-3001.txt:102\N{EN DASH}:104 there\n",
             "CARRY-FILE: qademo05v-3001.txt ", "citation-strip"),
            ("path/citation-carried", "revert/citation-strip-off/path-citation-carried",
             "see /srv/demo/wt-r08/x.py:72 there\n", "see /srv/demo/wt-r08/x.py:9 there\n",
             "CARRY-PATH: /srv/demo/wt-r08/x.py ", "citation-strip"),
            ("file/citation-line-col-carried", "revert/strip-fixpoint-off/file-citation-line-col-carried",
             "Read tools/plandemo07.md first.\n", "Read tools/plandemo07.md:12:5 first.\n",
             "CARRY-FILE: plandemo07.md ", "strip-fixpoint"),
            ("path/citation-line-col-carried", "revert/strip-fixpoint-off/path-citation-line-col-carried",
             "see /srv/demo/wt-r08/x.py there\n", "see /srv/demo/wt-r08/x.py:12:5 there\n",
             "CARRY-PATH: /srv/demo/wt-r08/x.py ", "strip-fixpoint"),
            ("file/backticked-citation-carried", "revert/citation-strip-off/file-backticked-citation-carried",
             "see qademo05v-3001.txt there\n", "see `qademo05v-3001.txt:54`\N{EN DASH}`:55` there\n",
             "CARRY-FILE: qademo05v-3001.txt ", "citation-strip"),
            ("file/possessive-carried", "revert/possessive-strip-off/file-possessive-carried",
             "the verifier qademo05v-3001.txt's line\n", "the verifier qademo05v-3001.txt's line\n", "CARRY-FILE",
             "possessive-strip"),
            ("file/bold-carried", "revert/emphasis-strip-off/file-bold-carried",
             "copy **plandemo07.md** back\n", "copy **plandemo07.md** back\n", "CARRY-FILE", "emphasis-strip"),
            ("carry/nbsp-file-both", "revert/file-class-off/carry-nbsp-file-both",
             "copy\xa0plandemo07.md back\n", "copy\xa0plandemo07.md back\n", "CARRY-FILE", "file-class")):
        check(carry_id, *_outcome(fx.lint(new_text, old_text), 1, needle))
        check(revert_id, *_outcome(_without(seam, lambda: fx.lint(new_text, old_text)), 0))
    curly = "the verifier qademo05v-3001.txt\N{RIGHT SINGLE QUOTATION MARK}s line\n"
    check("file/possessive-carried/curly", *_outcome(fx.lint(curly, curly), 1, "CARRY-FILE"))
    crlf_old = "Old brief.\r\nHAND-BACK: the hand-back file is plandemo07.md\r\n"
    crlf_new = "New brief.\nHAND-BACK: the hand-back file is plandemo07.md\n"
    check("old/crlf-carried", *_outcome(fx.lint(crlf_new, crlf_old), 1, "CARRY-FILE"))
    check("revert/old-cr-strip-off", *_outcome(_without("old-cr-strip", lambda: fx.lint(crlf_new, crlf_old)), 0))


def _cases_keep(fx):
    c = fx.c
    both = "BRIEF-PIN: {}\n".format(c)
    keep = fx.keep(both, [("HEX", c, "the pin is unchanged on purpose", both.strip())])
    check("keep/kept-pin-token",
          *_outcome(fx.lint(both, both, keep=keep, checkout=fx.repo), 0, "INFO KEPT-HEX", info=1))
    check("revert/keep-off",
          *_outcome(_without("keep", lambda: fx.lint(both, both, keep=keep, checkout=fx.repo)), 1, hard=1))
    new = "Earlier plan: plandemo07.md\n{}\n".format(HANDBACK)
    keep = fx.keep(new, [("FILE", "plandemo07.md", "history of the earlier output", "Earlier plan: plandemo07.md")])
    # The history line (line 1) is the kept one and the active hand-back line (line 2) the refused one.
    check("keep/history-and-active-duplicate",
          *_outcome(fx.lint(new, HANDBACK + "\n", keep=keep), 1,
                    "new brief line 1: INFO KEPT-FILE: plandemo07.md kept (history of the earlier output): "
                    "1 occurrence, the first: Earlier plan: ",
                    "new brief line 2: HARD CARRY-FILE: plandemo07.md carried from old brief line 1: ", hard=1,
                    info=1))
    check("revert/keep-line-binding-off",
          *_outcome(_without("keep-line-binding", lambda: fx.lint(new, HANDBACK + "\n", keep=keep)), 0))
    old = "Base {} named.\n".format(HEX40)
    line = "Earlier base: {} (full: {})".format(HEX40[:7], HEX40)
    keep = fx.keep(line + "\n", [("HEX", HEX40[:7], "the short form is history", line)])
    check("keep/prefix-entry-not-family", *_outcome(fx.lint(line + "\n", old, keep=keep), 1, hard=1, info=1))
    check("revert/keep-exact-token-off",
          *_outcome(_without("keep-exact-token", lambda: fx.lint(line + "\n", old, keep=keep)), 0))
    two = both + both
    keep = fx.keep(two, [("HEX", c, "the pin is unchanged on purpose", both.strip())])
    check("keep/repeated-identical-line", *_outcome(fx.lint(two, two, keep=keep, checkout=fx.repo), 0,
                                                    ": 2 occurrences, the first: ", info=1))
    check("keep/repeated-identical-line/no-keep", *_outcome(fx.lint(two, two, checkout=fx.repo), 1, hard=2))
    coded = "Earlier: `plandemo07.md`\nEarlier: `plandemo07.md\N{ZERO WIDTH SPACE}`\n"
    keep = fx.keep(coded, [("FILE", "plandemo07.md", "history", "Earlier: `plandemo07.md`")])
    check("keep/raw-line-binding", *_outcome(fx.lint(coded, HANDBACK + "\n", keep=keep), 1, hard=1, info=1))
    check("revert/keep-decoded-line",
          *_outcome(_without("keep-raw-line", lambda: fx.lint(coded, HANDBACK + "\n", keep=keep)), 0))
    fenced = "```\nEarlier: plandemo07.md\n```\nEarlier: plandemo07.md\n"
    keep = fx.keep(fenced, [("FILE", "plandemo07.md", "history", "Earlier: plandemo07.md")])
    check("keep/identical-line-in-fence", *_outcome(fx.lint(fenced, HANDBACK + "\n", keep=keep), 0,
                                                    ": 2 occurrences, the first: ", info=1))
    # A kept key prints one INFO line with its occurrence count, however many occurrences it has, and a keep
    # reason holds at most KEEP_REASON_MAX characters.
    thrice = "Earlier plandemo07.md, plandemo07.md and plandemo07.md\n"
    keep = fx.keep(thrice, [("FILE", "plandemo07.md", "history", thrice.strip())])
    check("keep/kept-once-per-key", *_outcome(fx.lint(thrice, HANDBACK + "\n", keep=keep), 0,
                                              "new brief line 1: INFO KEPT-FILE: plandemo07.md kept (history): "
                                              "3 occurrences",
                                              info=1))
    check("revert/kept-once-off", *_outcome(_without("kept-once", lambda: fx.lint(thrice, HANDBACK + "\n", keep=keep)),
                                            0, info=3))
    for check_id, size, code in (("keep/reason-at-cap", KEEP_REASON_MAX, 0),
                                 ("keep/reason-over-cap", KEEP_REASON_MAX + 1, 2)):
        keep = fx.keep(thrice, [("FILE", "plandemo07.md", "r" * size, thrice.strip())])
        check(check_id, *_outcome(fx.lint(thrice, HANDBACK + "\n", keep=keep), code,
                                  *(("(KEEP_REASON_MAX)",) if code else ()), info=1 - code // 2))
    keep = fx.keep(thrice, [("FILE", "plandemo07.md", "r" * (KEEP_REASON_MAX + 1), thrice.strip())])
    check("revert/keep-reason-cap-off",
          *_outcome(_without("keep-reason-cap", lambda: fx.lint(thrice, HANDBACK + "\n", keep=keep)), 0, info=1))
    sizes = "SIZES: 212 lines\n"
    keep = fx.keep(sizes, [("LINES", "212", "the size is unchanged", "SIZES: 212 lines")])
    check("keep/lines-key", *_outcome(fx.lint(sizes, sizes, keep=keep), 0, info=1))
    check("keep/lines-key/no-keep", *_outcome(fx.lint(sizes, sizes), 1))
    gates = "named gate 03 files\n"
    keep = fx.keep(gates, [("ROUND", "gate 3", "the gate is unchanged", "named gate 03 files")])
    check("keep/round-key", *_outcome(fx.lint(gates, gates, keep=keep), 0, info=1))
    check("revert/keep-key-form-off",
          *_outcome(_without("keep-key-form", lambda: fx.lint(gates, gates, keep=keep)), 2,
                    "HARD CARRY-ROUND", "keep file line 2: the entry exempted no occurrence"))
    for check_id, entry, text in (
            ("keep/key-not-written-form/lines-with-word", ("LINES", "212 lines", "r", "SIZES: 212 lines"), sizes),
            ("keep/key-not-written-form/lines-leading-zero", ("LINES", "0212", "r", "SIZES: 212 lines"), sizes),
            ("keep/key-not-written-form/round-leading-zero", ("ROUND", "gate 03", "r", "named gate 03 files"),
             gates)):
        check(check_id, *_outcome(fx.lint(text, text, keep=fx.keep(text, [entry])), 2, "written key form"))
    stale = fx.keep(sizes, [("LINES", "212", "the size is unchanged", "SIZES: 212 lines")],
                    render=hashlib.sha256(b"other bytes").hexdigest())
    check("keep/stale-render", *_outcome(fx.lint(sizes, sizes, keep=stale), 2, "bound to another render", hard=0))
    check("revert/render-binding-off",
          *_outcome(_without("render-binding", lambda: fx.lint(sizes, sizes, keep=stale)), 0, info=1))
    for check_id, entries, needle in (
            ("keep/unmatched-entry",
             [("LINES", "212", "r", "SIZES: 212 lines"), ("LINES", "99", "r", "SIZES: 212 lines")],
             "exempted no occurrence"),
            ("keep/duplicate-entry", [("LINES", "212", "r", "SIZES: 212 lines")] * 2, "duplicate entry"),
            ("keep/line-not-in-brief", [("LINES", "212", "r", "SIZES: 213 lines")], "not the whole text"),
            ("keep/no-reason", [("LINES", "212", " ", "SIZES: 212 lines")], "empty reason"),
            ("keep/token-not-whole-class", [("FILE", "notes", "r", "SIZES: 212 lines")], "written key form")):
        check(check_id, *_outcome(fx.lint(sizes, sizes, keep=fx.keep(sizes, entries)), 2, needle))
    # A reported key that holds "=" (read after the word's first "=") is kept by exactly that key. Each row: the
    # kept check id, its revert id, the line, the class and the key.
    for kept_id, revert_id, text, cls, key in (
            ("keep/file-key-holds-equals", "revert/keep-key-after-equals-off/file",
             "Use --out=archive=notes2026.md now.", "FILE", "archive=notes2026.md"),
            ("keep/path-key-holds-equals", "revert/keep-key-after-equals-off/path",
             "Map --from=/srv/demo/a=/srv/demo/wt-r08 now.", "PATH", "/srv/demo/a=/srv/demo/wt-r08")):
        keep = fx.keep(text + "\n", [(cls, key, "the name is unchanged on purpose", text)])
        check(kept_id, *_outcome(fx.lint(text + "\n", text + "\n", keep=keep), 0,
                                 "INFO KEPT-{}: {} kept".format(cls, key), hard=0, info=1))
        check(revert_id, *_outcome(_without("keep-key-after-equals",
                                            lambda: fx.lint(text + "\n", text + "\n", keep=keep)), 2,
                                   "keep file line 2: {!r} is not a {} token in its written key form".format(key, cls),
                                   hard=0, info=0))
    # A key a HARD line reports is kept by exactly that key, whatever strips its word needed: the first run
    # reports the keys, and a keep file of those keys, as reported, keeps every occurrence. Each row: the kept
    # check id, its revert id and the line both briefs hold.
    def reported(result):
        """The (class, key) of every HARD line of a run, in order."""
        return re.findall(r": HARD CARRY-([A-Z]+): ([^ ]+) carried from ", result.out)
    for kept_id, revert_id, text in (
            ("keep/reported-key-kept/path-line-col", "revert/strip-fixpoint-off/reported-path-line-col",
             "See /srv/demo/wt-r08/x1.py:12:5 for it."),
            ("keep/reported-key-kept/file-serial-citations",
             "revert/strip-fixpoint-off/reported-file-serial-citations", "Ship a1-123:4-567:8 now.")):
        def kept_run(text=text):
            first = fx.lint(text + "\n", text + "\n")
            keys = reported(first)
            keep = fx.keep(text + "\n", [(cls, key, "the name is unchanged on purpose", text) for cls, key in keys])
            return first.code, len(keys), fx.lint(text + "\n", text + "\n", keep=keep)
        code, count, second = kept_run()
        got, want = _outcome(second, 0, hard=0, info=count)
        check(kept_id, (code, count > 0, got), (1, True, want))
        code, count, second = _without("strip-fixpoint", kept_run)
        got, want = _outcome(second, 2, "in its written key form", hard=0, info=0)
        check(revert_id, (code, count > 0, got), (1, True, want))
    # The same property over generated words: every FILE and PATH key line_tokens reports from a word built
    # of quotes, brackets, possessives, citations, "=" and file and path parts is in its written key form.
    pieces = ("(", "`", "*", "'", '"', "x1.py", "a1-123", "/srv/d1", "/", ":12", ":5", "-567", "\N{EN DASH}",
              "`:7`", "'s", "\N{RIGHT SINGLE QUOTATION MARK}s", "=", ")", ".", "]")

    def unkeepable():
        emitted, bad = 0, []
        for size in range(1, 5):
            for parts in itertools.product(pieces, repeat=size):
                for cls, key, _written in line_tokens("".join(parts)):
                    if cls in ("FILE", "PATH"):
                        emitted += 1
                        if not _key_form_ok(cls, key):
                            bad.append((cls, key))
        return emitted, bad
    emitted, bad = unkeepable()
    check("keep/every-reported-key-keepable", (emitted > 1000, len(bad), bad[:3]), (True, 0, []))
    emitted, bad = _without("strip-fixpoint", unkeepable)
    check("revert/strip-fixpoint-off/every-reported-key-keepable", (emitted > 1000, len(bad) > 0), (True, True))
    reuse_old, reuse_new = "OUTPUT: write plandemo08.md\n", "Read plandemo08.md as the input.\n"
    check("reuse/intended-reuse/no-keep", *_outcome(fx.lint(reuse_new, reuse_old), 1))
    keep = fx.keep(reuse_new, [("FILE", "plandemo08.md", "the earlier output is this input",
                                reuse_new.strip())])
    check("reuse/intended-reuse/kept", *_outcome(fx.lint(reuse_new, reuse_old, keep=keep), 0, info=1))
    other = hashlib.sha256(b"other bytes").hexdigest()
    check("binding/old-digest-mismatch", *_outcome(fx.lint("New brief.\n", old_sha=other), 2, "recorded copy source"))
    flipped = _without("old-digest", lambda: fx.lint("New brief.\n", old_sha=other))
    check("revert/old-digest-off", *_outcome(flipped, 0, "check_brief_carryover: OK: 0 old-brief tokens, 0 kept",
                                             hard=0, info=0))
    check("binding/old-digest-missing",
          *_outcome(_invoke(["--old", fx.file(OLD_PLAIN), "--new", fx.file("New brief.\n")]), 2))


def _report_lines(result):
    """The report lines of a lint run's stdout: the two paths-once lines and the HARD and INFO lines."""
    heads = ("{}: the old brief is ".format(NAME), "{}: the new brief is ".format(NAME))
    return [line for line in result.out.split("\n")[:-1]
            if line.startswith(heads) or ": HARD CARRY-" in line or ": INFO KEPT-" in line]


def _left_out(result):
    """The count the left-out line of a lint run gives, or 0 when it wrote none."""
    found = re.search(r"^{}: ([0-9]+) more report lines? left out ".format(NAME), result.out, re.MULTILINE)
    return int(found.group(1)) if found else 0


def _line_bytes(lines):
    """The bytes of these lines in UTF-8 (the self-test's streams), each with its newline."""
    return sum(len(line.encode("utf-8")) + 1 for line in lines)


def _cases_output(fx):
    """The output bounds: a line is cut to LINE_BYTES_MAX bytes, the report lines stop at
    DIAG_LINES_MAX lines or DIAG_BYTES_MAX bytes with one left-out line, each caller path is written once, and
    the exit and summary are those of the whole report."""
    def lint(new, old, new_path=None, old_path=None, extra=()):
        old_bytes = old.encode("utf-8")
        return _invoke(["--new", new_path or fx.file(new, "new.txt"), "--old", old_path or fx.file(old, "old.txt"),
                        "--old-sha256", hashlib.sha256(old_bytes).hexdigest(), *extra])
    # Many HARD lines of one size: the line count binds first, after the two paths-once lines; the bytes bound
    # binds instead with the line cap off.
    many = 1000
    new, old = "x1.py " * many + "\n", "x1.py\n"
    result = lint(new, old)
    check("output/report-lines-cap", (result.code, result.hard(), _left_out(result), _summary(result)),
          (1, DIAG_LINES_MAX - 2, many - (DIAG_LINES_MAX - 2), "{}: REFUSE: {} carried".format(NAME, many)))
    result = _without("report-lines-cap", lambda: lint(new, old))
    check("revert/report-lines-cap-off", (result.code, result.hard() > DIAG_LINES_MAX - 2,
                                          _line_bytes(_report_lines(result)) <= DIAG_BYTES_MAX),
          (1, True, True))
    # Long HARD lines: the bytes bound binds before the line count (30 lines of about 3200 bytes; the brief stays
    # under decode_brief's ceiling).
    word = "x" * 3000 + "1.py"
    count = 30
    new, old = (word + "\n") * count, word + "\n"
    result = lint(new, old)
    check("output/report-bytes-cap", (result.code, _line_bytes(_report_lines(result)) <= DIAG_BYTES_MAX,
                                      0 < result.hard() < count, _left_out(result) == count - result.hard(),
                                      _summary(result)),
          (1, True, True, True, "{}: REFUSE: {} carried".format(NAME, count)))
    result = _without("report-bytes-cap", lambda: lint(new, old))
    check("revert/report-bytes-cap-off", (result.code, result.hard(), _left_out(result),
                                          _line_bytes(_report_lines(result)) > DIAG_BYTES_MAX),
          (1, count, 0, True))
    # One line over LINE_BYTES_MAX: a HARD line with a long key, and a summary that names a long --checkout.
    word = "x" * 20000 + "1.py"
    result = lint(word + "\n", word + "\n")
    hard = [line for line in _report_lines(result) if ": HARD CARRY-" in line]
    check("output/line-bytes-cap/hard", (result.code, len(hard), max(map(_line_bytes, [[line] for line in hard])),
                                         "[line cut: " in result.out),
          (1, 1, LINE_BYTES_MAX + 1, True))
    result = _without("line-bytes-cap", lambda: lint(word + "\n", word + "\n"))
    hard = [line for line in _report_lines(result) if ": HARD CARRY-" in line]
    check("revert/line-bytes-cap-off/hard", (result.code, len(hard), _line_bytes(hard) > LINE_BYTES_MAX + 1),
          (1, 1, True))
    checkout = "/" + "d" * 20000
    result = lint("New brief.\n", OLD_PLAIN, extra=("--checkout", checkout))
    check("output/line-bytes-cap/summary", (result.code, _line_bytes([_summary(result)]) <= LINE_BYTES_MAX + 1,
                                            "[line cut: " in _summary(result)),
          (2, True, True))
    result = _without("line-bytes-cap", lambda: lint("New brief.\n", OLD_PLAIN, extra=("--checkout", checkout)))
    check("revert/line-bytes-cap-off/summary", (result.code, _line_bytes([_summary(result)]) > LINE_BYTES_MAX + 1),
          (2, True))
    # The gate's shape ((f)4): a 102001-byte brief of 17000 carried "x1.py" occurrences, named by paths of 1250
    # "./" parts each. Each path is written once, and stdout holds at most DIAG_BYTES_MAX bytes of report lines,
    # the left-out line and the summary.
    many = 17000
    new, old = "x1.py " * many + "\n", "x1.py\n"

    def spelled(path):
        return str(fx.base) + "/." * 1250 + "/" + Path(path).name
    new_path, old_path = spelled(fx.file(new, "new.txt")), spelled(fx.file(old, "old.txt"))
    result = lint(new, old, new_path, old_path)
    check("output/carried-amplification-bounded",
          (result.code, len(new.encode("utf-8")), result.out.count(new_path), result.out.count(old_path),
           len(result.out.encode("utf-8")) <= DIAG_BYTES_MAX + 2 * (LINE_BYTES_MAX + 1),
           _left_out(result), _summary(result)),
          (1, 102001, 1, 1, True, many - (DIAG_LINES_MAX - 2), "{}: REFUSE: {} carried".format(NAME, many)))
    few = 1000
    new = "x1.py " * few + "\n"
    new_path = spelled(fx.file(new, "new.txt"))
    result = _without("paths-once", lambda: lint(new, old, new_path, old_path))
    check("revert/paths-once-off", (result.code, result.out.count(new_path) > 1, result.out.count(old_path) > 1),
          (1, True, True))
    result = _without(("paths-once", "line-bytes-cap", "report-lines-cap", "report-bytes-cap"),
                      lambda: lint(new, old, new_path, old_path))
    check("revert/output-bounds-off", (result.code, result.hard(), _left_out(result),
                                       len(result.out.encode("utf-8")) > few * (len(new_path) + len(old_path))),
          (1, few, 0, True))


def _cases_negative(fx):
    # Each row: the check id, the new text and the old text (the same text but for neg/path-sibling); one check()
    # site, so each id is resolved once.
    hex_embedded = "abc123 {}0 x_{} \n".format(HEX40, HEX40[:8])
    for name, new_text, old_text in (
            ("neg/hand-merge", "and ships under the pack release clause\n",
             "and ships under the pack release clause\n"),
            ("neg/unread-claim", "the lint already uses an encodability-safe output path\n",
             "the lint already uses an encodability-safe output path\n"),
            ("neg/not-round-specific", "python3 -I -B check_brief_capability.py defaced 1039504 D-417\n",
             "python3 -I -B check_brief_capability.py defaced 1039504 D-417\n"),
            ("neg/hex-6-41-embedded", hex_embedded, hex_embedded),
            ("neg/path-sibling", "Work in /srv/demo/wt-r08-extra now.\n", "Work in /srv/demo/wt-r08 now.\n"),
            ("neg/bare-ordinal", "the first item\n", "the first item\n")):
        check(name, *_outcome(fx.lint(new_text, old_text), 0))
    boundary = "prefix 7 and aggregate 3\n"
    check("neg/round-no-boundary", *_outcome(fx.lint(boundary, boundary), 0))
    check("revert/round-boundary-off", *_outcome(_without("round-boundary", lambda: fx.lint(boundary, boundary)), 1))
    comma = "about 12,34 lines\n"
    check("neg/lines-comma-restart", *_outcome(fx.lint(comma, comma), 0))
    check("revert/lines-comma-boundary-off",
          *_outcome(_without("lines-comma-boundary", lambda: fx.lint(comma, comma)), 1))
    split = "the size is 212\nlines long\n"
    check("neg/split-token", *_outcome(fx.lint(split, split), 0))
    check("neg/split-token-one-side", *_outcome((fx.lint(split, "the size is 212 lines long\n").code,
                                                 fx.lint("the size is 212 lines long\n", split).code) == (0, 0)
                                                and _Result(0, "", "") or _Result(1, "", ""), 0))
    shapes = ("{}s 04, {}-04, gate #21, _plandemo07.md_, wt-demo-r4, 212\xa0lines, /srv/demo/wt r08/x\n"
              .format(RW, RW))
    check("neg/residual-shapes", *_outcome(fx.lint(shapes, shapes), 0))
    joined, apart = "copy\xa0plandemo07.md back\n", "copy plandemo07.md back\n"
    check("neg/nbsp-file-one-side", *_outcome(_Result(0 if (fx.lint(apart, joined).code, fx.lint(joined, apart).code)
                                                      == (0, 0) else 1, "", ""), 0))
    nb = "plandemo07.md\xa0back {}\xa037 copy\xa0/srv/demo/wt-r08\n".format(RW)
    check("neg/nbsp-joined-both", *_outcome(fx.lint(nb, nb), 0))
    check("neg/old-separator",
          *_outcome(fx.lint("copy plandemo07.md back\n", "copy\N{LINE SEPARATOR}plandemo07.md back\n"), 0))
    check("neg/no-pins-no-checkout", *_outcome(fx.lint("Plain brief.\n"), 0))


SCAN_PAIR = 1000
SCAN_MIXED = 500
KEEP_PAIR = 500
# The four budgets below are seconds of processor time, judged by _cost. One reading under the budget is enough, so
# none of the four sees work that is slow only in the first or second reading, such as a slow form behind a cache.
# The comments at the budgets below add to this and do not repeat it.
SERIAL_RUN = 1 << 16
# This budget does not see time that the stem reading spends waiting; the reading starts no child.
SERIAL_BUDGET = 0.1
STRIP_RUN = 1 << 11
# This budget does not see time that the strip spends waiting; the strip starts no child.
STRIP_BUDGET = 0.1
DIGIT_RUN = 1 << 13
# This budget does not see time that the line reading spends waiting; the reading starts no child.
DIGIT_BUDGET = 0.1
# The whole-tool bound: each adversarial run (_stress_runs) costs less than STRESS_BUDGET seconds, the git
# children it waited for included, and writes at most STRESS_OUTPUT bytes. The time bound is processor time, so
# it holds only on a host whose processor runs these lints within it.
# This budget does not see time spent waiting, for the disk or for a child, nor a child that was never waited for.
STRESS_BUDGET = 6.0
STRESS_OUTPUT = 1 << 16
STRESS_LONG = 90000
# A slow form judged by _ratio costs at least RATIO_MIN times its normal form.
RATIO_MIN = 10
# The least that _ratio counts for a normal form, in seconds: os.times gives the user and the system time of ended
# children in clock ticks, 0.01 s each at 100 ticks a second.
NORMAL_FLOOR = 0.02


def _stress_runs(commit):
    """[(name, new text, old text, keep entries or None, exit)]: adversarial briefs at a set size, each within
    the new-brief cap, that stress every input path at once. "pinned" names a pin, so every line of it is read
    by the pin check, within PIN_WORK_MAX: lines of PIN_LINE_MAX "+" and of quoted and relative paths (the existing
    lint's slow readers), one kept key on four identical lines of 2048 occurrences each with a reason at
    KEEP_REASON_MAX, zero, digit and count runs, a deep path, a citation chain and 120 carried hex ids; its
    old brief holds 4000 hex ids and a 100000-part path. "unpinned" and "over-cap" hold one line of
    STRESS_LONG "+" characters, without and with a pin. "budget-line" holds a pin and one line of "+" as long as
    PIN_WORK_MAX admits beside it."""
    pin = "BRIEF-PIN: {}\n".format(commit)
    kept = " ".join(["1.a"] * 2048)
    quoted = ('"/a b" p/x ' * (PIN_LINE_MAX // 11)).rstrip()
    carried = ["{:08x}{}".format(index, "c0ffee12" * 4) for index in range(120)]
    new = (pin + ("+" * PIN_LINE_MAX + "\n") * 3 + quoted + "\n" + (kept + "\n") * 4
           + "leg " + "0" * 4000 + "x\n" + "plan" + "0" * 4000 + "x\n"
           + "Sized {} lines.\n".format("9" * COUNT_DIGITS_MAX)
           + "/a1/" + "b/" * 3000 + "\n" + "x1.py" + ":1" * 3000 + "\n" + " ".join(carried) + "\n")
    old = ("Earlier 1.a and {} lines.\n".format("9" * COUNT_DIGITS_MAX)
           + " ".join("{:08x}{}".format(index, "d00dfeed" * 7) for index in range(4000)) + "\n"
           + "/o1/" + "p/" * 100000 + "\n" + " ".join(carried) + "\n")
    keep = [("FILE", "1.a", "r" * KEEP_REASON_MAX, kept)]
    long_line = "+" * STRESS_LONG + "\n"
    budget_line = "+" * math.isqrt(PIN_WORK_MAX - (len(pin) - 1) * (len(pin) - 1)) + "\n"
    return [("pinned", new, old, keep, 1), ("unpinned", "Plain brief.\n" + long_line, OLD_PLAIN, None, 0),
            ("over-cap", pin + long_line, OLD_PLAIN, None, 2), ("budget-line", pin + budget_line, OLD_PLAIN, None, 0)]


def _cases_scan(fx):
    # A large pair of disjoint FILE names: the indexed scan probes once per new token, where the traversal
    # compares every new token with every old token of its class.
    old = " ".join("o{:05d}.md".format(index) for index in range(SCAN_PAIR)) + "\n"
    new = " ".join("n{:05d}.md".format(index) for index in range(SCAN_PAIR)) + "\n"
    summary = "OK: {} old-brief tokens, 0 kept".format(SCAN_PAIR)
    result = fx.lint(new, old)
    check("scan/indexed-work", (result.code, result.has(summary), _SCAN_WORK[0]), (0, True, SCAN_PAIR))
    result = _without("scan-index", lambda: fx.lint(new, old))
    check("revert/scan-index-off", (result.code, result.has(summary), _SCAN_WORK[0]),
          (0, True, SCAN_PAIR * SCAN_PAIR))
    # The same for disjoint HEX and PATH tokens, the classes whose index is more than one exact lookup: an
    # 8-digit HEX key costs 8 prefix probes and 1 range query, and a new path /n/dNNNN beside old paths
    # /o/dNNNN costs 1 exact lookup and 2 tree steps; the traversal compares each with every old token.
    old = " ".join("cd{:05d}e /o/d{:04d}".format(index, index) for index in range(SCAN_MIXED)) + "\n"
    new = " ".join("ab{:05d}c /n/d{:04d}".format(index, index) for index in range(SCAN_MIXED)) + "\n"
    summary = "OK: {} old-brief tokens, 0 kept".format(2 * SCAN_MIXED)
    result = fx.lint(new, old)
    check("scan/indexed-work/hex-and-path", (result.code, result.has(summary), _SCAN_WORK[0]),
          (0, True, 12 * SCAN_MIXED))
    result = _without("scan-index", lambda: fx.lint(new, old))
    check("revert/scan-index-off/hex-and-path", (result.code, result.has(summary), _SCAN_WORK[0]),
          (0, True, 2 * SCAN_MIXED * SCAN_MIXED))
    # Keep lookups: one per kept occurrence with the keep index, where the walk of the keep entries in file
    # order costs 1 + 2 + ... + n for n entries each kept once, in order.
    sizes = "".join("SIZES: {} lines\n".format(index) for index in range(1, KEEP_PAIR + 1))
    keep = fx.keep(sizes, [("LINES", str(index), "the size is unchanged", "SIZES: {} lines".format(index))
                           for index in range(1, KEEP_PAIR + 1)])
    # The kept count is read from the summary: KEEP_PAIR INFO lines are more than DIAG_LINES_MAX lets print.
    def kept(result):
        found = re.search(r", ([0-9]+) kept$", _summary(result))
        return int(found.group(1)) if found else None
    result = fx.lint(sizes, sizes, keep=keep)
    check("scan/keep-indexed-work", (result.code, kept(result), _KEEP_WORK[0]), (0, KEEP_PAIR, KEEP_PAIR))
    result = _without("keep-index", lambda: fx.lint(sizes, sizes, keep=keep))
    check("revert/keep-index-off", (result.code, kept(result), _KEEP_WORK[0]),
          (0, KEEP_PAIR, KEEP_PAIR * (KEEP_PAIR + 1) // 2))
    # The index gives every verdict and origin line the traversal gives: each class, a HEX key and an old key
    # that each extend the other, a path below an old one and one above it, and a token whose first old line is
    # not its only one, with the hex prefix rule on and off.
    old_text = ("A {} and {} digests, plandemo07.md, 212 lines, gate 03, /srv/demo/wt-r08 and "
                "/srv/demo/wt-r09/tools/x.py.\nAgain {} and plandemo07.md and /srv/demo/wt-r08.\n").format(
                    HEX40, HEX64[:12], HEX40)
    new_text = ("Now {} and {}, plandemo07.md, 212 lines, gate 03.\nPaths /srv/demo/wt-r08/tools/y.py and "
                "/srv/demo/wt-r09 and /srv/demo/wt-r08.\nFresh {} and plandemo08.md.\n").format(
                    HEX40[:9], HEX64, MADE40)
    def plain(result):
        """The run's output with its fixture file names, which differ from run to run, made the same."""
        return re.sub(r"f[0-9]{4}-(new|old)\.txt", r"\1.txt", result.out.replace(str(fx.base), ""))
    runs = []
    for flips in ((), ("hex-prefix",)):
        indexed = _without(flips, lambda: fx.lint(new_text, old_text))
        walked = _without(flips + ("scan-index",), lambda: fx.lint(new_text, old_text))
        runs.append((indexed.code, indexed.hard(), plain(indexed) == plain(walked), indexed.code == walked.code))
    check("scan/indexed-equals-traversal", runs, [(1, 7, True, True), (1, 5, True, True)])
    # The serial-stem rule on a stem with a letter and a long digit run and no hyphen: the linear reading
    # (_serial_stem) makes a fixed number of passes over the stem, where the unanchored SERIAL_STEM_RE retries
    # ".*-" from every digit. The bound is processor time, so it holds only on a host whose processor does the
    # linear reading of SERIAL_RUN digits within SERIAL_BUDGET seconds; the verdicts, with and without a "-123"
    # tail, are asserted with it.
    # A revert row of a budget takes one reading: the slow form is over the budget in its first. A stray high reading
    # there can make such a row green although the form is quick.
    stem_want = (False, True)
    def serial_work(tries=3):
        stem = "record" + "1" * SERIAL_RUN
        got, within, cost = _cost("the stem reading", SERIAL_BUDGET, stem_want,
                                  lambda: (is_file_key(stem), is_file_key(stem + "-123")), tries)
        return got + (within,), cost
    check("scan/serial-stem-linear-work", *_costed(stem_want + (True,), *serial_work()))
    check("revert/serial-stem-linear-off",
          *_costed(stem_want + (False,), *_without("serial-stem-linear", lambda: serial_work(1))))
    # The linear reading gives the pattern's verdict on every stem of up to 7 characters drawn from a letter, a
    # digit, "-", LF and a non-ASCII digit, and on named stems around the LF, CR and hyphen rules.
    stems = ["".join(chars) for size in range(8) for chars in itertools.product("a1-\n\N{ARABIC-INDIC DIGIT THREE}",
                                                                                repeat=size)]
    stems += ["qademo05s-3001", "D-417", "a1-12", "x1-123\n", "x1\n-123", "x1-123\n\n", "x1\r-123", "1-2-345",
              "1-234-", "1-234x", "a-1-234", "record" + "1" * 64 + "-123"]
    check("file/serial-stem-equals-pattern",
          (len(stems), [stem for stem in stems if _serial_stem(stem) != bool(SERIAL_STEM_RE.search(stem))]),
          (97668, []))
    # The strip loop on words of STRIP_RUN repeated citations: _stripped moves one end index, where
    # _stripped_rounds searches the whole word once per citation. The bound is processor time, so it holds only
    # on a host whose processor does the linear strip of these words within STRIP_BUDGET seconds; the stripped
    # words are asserted with it.
    strip_want = ("x", "x", "a1-123")
    def strip_work(tries=3):
        got, within, cost = _cost("the strip", STRIP_BUDGET, strip_want, lambda: tuple(_stripped(word) for word in (
            "x" + ":1" * STRIP_RUN, "x" + ":1-2" * STRIP_RUN, "a1-123" + ":4-567:8" * STRIP_RUN)), tries)
        return got + (within,), cost
    check("scan/strip-linear-work", *_costed(strip_want + (True,), *strip_work()))
    check("revert/strip-linear-off",
          *_costed(strip_want + (False,), *_without("strip-linear", lambda: strip_work(1))))
    check("file/strip-linear-equals-rounds", _strip_equivalence(), (272907, 0, []))
    # The three round patterns on a run of DIGIT_RUN zeros: with the atomic zero group each reads the run once,
    # where "0*" before "[0-9]+" splits it every way when the lookahead after it refuses an "x". The bound is
    # processor time, so it holds only on a host whose processor reads these lines within DIGIT_BUDGET seconds;
    # the round keys, with an "x" and with a space after the run, are asserted with it. Each row: the work id,
    # its revert id, the seams the line is read with, the text before the run and the key it gives.
    for work_id, revert_id, seams, head, key in (
            ("scan/round-digits-linear-work", "revert/digit-run-linear-off/round", (), "leg ", "leg 0"),
            ("scan/round-loose-digits-linear-work", "revert/digit-run-linear-off/round-loose", ("round-boundary",),
             "xleg ", "leg 0"),
            ("scan/plan-joined-digits-linear-work", "revert/digit-run-linear-off/plan-joined", (), "plan",
             "plan 0")):
        digit_want = ([], [key])
        def digit_work(tries=3, head=head, want=digit_want):
            run = head + "0" * DIGIT_RUN
            got, within, cost = _cost("the line reading", DIGIT_BUDGET, want, lambda: tuple(
                [found for cls, found, _written in line_tokens(run + end) if cls == "ROUND"]
                for end in ("x", " ")), tries)
            return got + (within,), cost
        check(work_id, *_costed(digit_want + (True,), *_without(seams, digit_work)))
        check(revert_id, *_costed(digit_want + (False,),
                                  *_without(seams + ("digit-run-linear",), lambda: digit_work(1))))
    # Each changed pattern gives the old one's match spans, group spans included, so the same keys.
    for equal_id, new, old in (
            ("round/digits-linear-equals-zeros", ROUND_RE, ROUND_ZEROS_RE),
            ("round/loose-digits-linear-equals-zeros", ROUND_LOOSE_RE, ROUND_LOOSE_ZEROS_RE),
            ("round/plan-joined-linear-equals-zeros", PLAN_JOINED_RE, PLAN_JOINED_ZEROS_RE)):
        check(equal_id, _digit_run_equivalence(new, old), (70108, 0, []))
    # The whole tool on each adversarial run: its exit, and whether it cost less than STRESS_BUDGET seconds of
    # processor time and wrote at most STRESS_OUTPUT bytes (stdout and stderr together, UTF-8). A wrong exit or too
    # many bytes ends the row there, and the runs after it are not made.
    def bounded(result):
        return result.code, len(result.out.encode("utf-8")) + len(result.err.encode("utf-8")) <= STRESS_OUTPUT
    def stress_work(name, new, old, entries, code):
        keep = fx.keep(new, entries) if entries is not None else None
        got, within, cost = _cost(name, STRESS_BUDGET, (code, True),
                                  lambda: bounded(fx.lint(new, old, keep=keep, checkout=fx.repo)))
        return (name, got[0], within, got[1]), cost
    runs, stress = _stress_runs(fx.c), []
    for run in runs:
        stress.append(stress_work(*run))
        if stress[-1][0][1::2] != (run[-1], True):
            break
    check("stress/whole-tool-bounded", *_costed([(run[0], run[-1], True, True) for run in runs],
                                                [got for got, _cost_row in stress],
                                                *[cost_row for _got, cost_row in stress]))
    # With the skip and both caps of the pin check off, its readers read the one long line of the "unpinned" run,
    # at a cost quadratic in its length: the exit is 0 and the size within STRESS_OUTPUT, and the run costs at least
    # RATIO_MIN times what it costs with them on.
    unpinned = [run for run in runs if run[0] == "unpinned"][0]
    unpinned_want = (0, True)
    def unpinned_run():
        return bounded(fx.lint(unpinned[1], unpinned[2], checkout=fx.repo))
    got, slower, cost = _ratio("unpinned", unpinned_want, unpinned_run, lambda: _without(
        ("pin-skip", "pin-work-budget", "pin-line-cap"), unpinned_run))
    check("revert/pin-reader-bounds-off", *_costed(unpinned_want + (True,), got + (slower,), cost))
    # The judge itself, on made-up readings: a stray one is followed by another and the row stays green, work
    # that is under budget in none of the three is refused, also when its last reading is the budget itself, and a
    # red row prints every reading beside the budget.
    def judged(*costs, work=lambda: "got"):
        marks = iter([mark for cost in costs for mark in (0.0, cost)])
        return _cost("made up", 1.0, "got", work, read=lambda: next(marks))
    check("cost/stray-reading-retaken", judged(5.0, 0.5), ("got", True, ("made up", [5.0, 0.5], 1.0)))
    slow = judged(5.0, 1.0, 1.0)
    check("cost/slow-in-every-reading", slow, ("got", False, ("made up", [5.0, 1.0, 1.0], 1.0)))
    check("cost/red-row-says-readings", _costed(True, *slow[1:]), (
        (False, ["made up: 5.000000 then 1.000000 then 1.000000 s of processor time, budget 1.0 s"]), True))
    # A wrong result over the budget, in the first and in the second run: it is given back with its reading, and the
    # results that were not asked for show that no further run was made.
    def asked(judge, *results):
        left = iter(results)
        return judge(lambda: next(left)), list(left)
    wrong = asked(lambda work: judged(5.0, 0.5, work=work), "wrong", "got")
    check("cost/wrong-result-first", wrong, (("wrong", False, ("made up", [5.0], 1.0)), ["got"]))
    check("cost/wrong-result-second", asked(lambda work: judged(5.0, 4.0, 0.5, work=work), "got", "wrong", "got"),
          (("wrong", False, ("made up", [5.0, 4.0], 1.0)), ["got"]))
    # The ratio, on made-up readings, the slow one first: ten times passes and just under it is refused, the
    # smallest normal reading counts, one of zero is refused and one under NORMAL_FLOOR counts as that, and a row
    # that is red after all four runs prints both costs and the ratio.
    def rated(slow_cost, *normal_costs, work=lambda: "normal"):
        marks = iter([mark for cost in normal_costs + (slow_cost,) for mark in (0.0, cost)])
        return _ratio("made up", "normal", work, lambda: "slow", read=lambda: next(marks))
    check("cost/ratio-of-ten", [rated(cost, 1.0, 1.0, 1.0)[:2] for cost in (9.999, 10.0)],
          [("slow", False), ("slow", True)])
    check("cost/ratio-smallest-normal", rated(10.0, 5.0, 1.0, 3.0)[:2], ("slow", True))
    check("cost/ratio-normal-zero", [rated(10.0, *costs)[1] for costs in ((0.0, 0.0, 0.0), (1.0, 0.0, 1.0))],
          [False, False])
    check("cost/ratio-normal-under-floor", [rated(cost, 0.001, 0.001, 0.001)[1] for cost in (0.19, 0.21)],
          [False, True])
    check("cost/red-row-says-ratio", _costed(True, *rated(9.0, 2.0, 1.0, 4.0)[1:]), (
        (False, ["made up: normal form 2.000000 then 1.000000 then 4.000000 s, counted as 1.000000 s, slow form "
                 "9.000000 s of processor time, ratio 9.000000, wanted 10"]), True))
    # A wrong result in each of the three normal runs, and what a red row prints of a wrong result.
    normals = [asked(lambda work: rated(30.0, 1.0, 2.0, 3.0, work=work), *results) for results in (
        ("wrong", "normal", "normal"), ("normal", "wrong", "normal"), ("normal", "normal", "wrong"))]
    said = "made up: normal form {} s of processor time, the last with a wrong result"
    check("cost/ratio-wrong-normal", normals, [
        (("wrong", False, said.format("1.000000")), ["normal", "normal"]),
        (("wrong", False, said.format("1.000000 then 2.000000")), ["normal"]),
        (("wrong", False, said.format("1.000000 then 2.000000 then 3.000000")), [])])
    check("cost/red-row-says-wrong-result", [
        _costed(("got", True), wrong[0][:2], wrong[0][2]),
        _costed(("slow", True), normals[1][0][:2], normals[1][0][2])],
        [((("wrong", False), ["made up: 5.000000 s of processor time, budget 1.0 s"]), ("got", True)),
         ((("wrong", False), [said.format("1.000000 then 2.000000")]), ("slow", True))])
    # The processor time of a child that was waited for counts: this one runs until it has used burn seconds.
    burn = 0.2
    start = _processor_seconds()
    subprocess.run([sys.executable, "-I", "-B", "-c", "import time\nwhile time.process_time() < {}:\n"
                    "    sum(range(10000))".format(burn)], timeout=120, check=True)
    counted = _processor_seconds() - start
    check("cost/child-time-counted", *_costed(
        True, counted >= burn / 2, "a child used {} s of processor time, counted {:.6f} s".format(burn, counted)))


def _digit_run_lines():
    """The lines the digit-run equivalence rows read: the self-test's lines that hold a round phrase or a near
    miss, the static probes, every line of up to 4 pieces drawn from the round nouns, blanks, digits and the
    characters around the boundaries, and long runs of zeros with each kind of end."""
    named = ["It named plan 07 and gate 03 files.", "the " + RW + " 04 verifier", "the fourteenth gate legs",
             "the fourteenth gate run", "the 14th gate run", RW + " 04 notes", RW.capitalize() + " 04 notes",
             "see plan07 again", "named gate 03 files", "prefix 7 and aggregate 3",
             "{}s 04, {}-04, gate #21, _plandemo07.md_, wt-demo-r4, 212\xa0lines, /srv/demo/wt r08/x".format(RW, RW),
             "plandemo07.md\xa0back {}\xa037 copy\xa0/srv/demo/wt-r08".format(RW),
             "A {} and {} digests, plandemo07.md, 212 lines, gate 03, /srv/demo/wt-r08 and".format(
                 HEX40, HEX64[:12])]
    named += [text for _cls, text, _want in STATIC_PROBES]
    pieces = ("leg", "Legs", "PLAN", "plan", RW, "gate", "fix", " ", "\t", "0", "00", "7", "x", "-", "_", ".")
    generated = ["".join(parts) for size in range(1, 5) for parts in itertools.product(pieces, repeat=size)]
    run = 1000
    long = [head + body + end for head in ("leg ", "xleg ", "plan", "gate\t ", RW + " ")
            for body in ("0" * run, "0" * run + "7", "0" * run + "70" * run, "7" + "0" * run,
                         "\t" * run + "0" * run)
            for end in ("", "x", " ", "_", "-", ".", "0x")]
    return named + generated + long


def _digit_run_equivalence(new, old):
    """(lines, differing count, first differing line) of a changed round pattern against its "0*" form, each line
    read as the span of every match and of each of its groups."""
    lines = _digit_run_lines()

    def spans(pattern, line):
        return [tuple(match.span(group) for group in range(pattern.groups + 1)) for match in pattern.finditer(line)]
    bad = [line for line in lines if spans(new, line) != spans(old, line)]
    return len(lines), len(bad), bad[:1]


def _strip_equivalence():
    """(words, differing count, first differing (seams, word)) of _stripped against _stripped_rounds: the words
    of the strip rows, the generated words of keep/every-reported-key-keepable of up to 3 pieces, each with the
    strip seams on and with each switched off; every word of up to 5 characters drawn from the citation, quote,
    possessive and LF characters, with the seams on and with strip-fixpoint off; and long repeated words."""
    named = ["qademo05v-3001.txt:72", "qademo05v-3001.txt:102\N{EN DASH}:104", "/srv/demo/wt-r08/x.py:72",
             "/srv/demo/wt-r08/x.py:9", "tools/plandemo07.md:12:5", "/srv/demo/wt-r08/x.py:12:5",
             "`qademo05v-3001.txt:54`\N{EN DASH}`:55`", "qademo05v-3001.txt's",
             "qademo05v-3001.txt\N{RIGHT SINGLE QUOTATION MARK}s", "**plandemo07.md**", "(plandemo07.md)",
             "[plandemo07.md]", "<plandemo07.md>", "--out=plandemo07.md", '"/srv/demo/wt-r08",',
             "(/srv/demo/wt-r08)", "/srv/demo/wt-r08/x1.py:12:5", "a1-123:4-567:8", "--out=archive=notes2026.md",
             "--from=/srv/demo/a=/srv/demo/wt-r08", "plandemo07.md:", "x:1\n", "x:1-2\n\n", ":1", "`:7`"]
    pieces = ("(", "`", "*", "'", '"', "x1.py", "a1-123", "/srv/d1", "/", ":12", ":5", "-567", "\N{EN DASH}",
              "`:7`", "'s", "\N{RIGHT SINGLE QUOTATION MARK}s", "=", ")", ".", "]")
    generated = ["".join(parts) for size in range(1, 4) for parts in itertools.product(pieces, repeat=size)]
    small = ["".join(chars) for size in range(6) for chars in itertools.product(
        ":1-\N{EN DASH}`'s\na\N{RIGHT SINGLE QUOTATION MARK}", repeat=size)]
    run = 1000
    repeated = ["x" + ":1" * run, "x" + ":1-2" * run, "a1-123" + ":4-567:8" * run, "x" + "'s" * run,
                "x" + ":1's" * run, "x" + "`:7`" * run, "x" + "." * run, "1" * run, ":1" * run, "x:" + "1" * run,
                "x" + "\N{EN DASH}:1" * run, "x" + ":1\N{RIGHT SINGLE QUOTATION MARK}s." * run,
                "**(x" + ":12`-`:3" * run + ")**", "x" + "-:1" * run, "x:" + "1-" * run + "2"]
    seams = ("strip-fixpoint", "possessive-strip", "citation-strip", "emphasis-strip", "attached-strip")
    plan = [(flips, named + generated) for flips in [()] + [(seam,) for seam in seams]]
    plan += [((), small + repeated), (("strip-fixpoint",), small)]
    count, bad = 0, []
    for flips, words in plan:
        count += len(words)
        bad += _without(flips, lambda: [(flips, word) for word in words
                                        if _stripped(word) != _stripped_rounds(word)])
    return count, len(bad), bad[:1]


def _cases_cannot(fx):
    pin_c = "BRIEF-PIN: {}\n".format(fx.c)
    fifo = str(fx.base / "fifo-input")
    os.mkfifo(fifo)
    over = fx.file(b"a" * (MAX_BYTES + 1), "over.txt")
    empty, whitespace = fx.file(b""), fx.file(b" \n\t\n")
    new_ok, old_ok = fx.file("New brief.\n"), fx.file(OLD_PLAIN)
    digest = hashlib.sha256(OLD_PLAIN.encode()).hexdigest()
    # Each row: its three check ids, the input path, whether the path is read for the copy-source digest, and
    # the needle of the old-brief refusal.
    for old_id, new_id, pinmode_id, path, readable, needle in (
            ("cannot/missing/old", "cannot/missing/new", "cannot/missing/new-pinmode", str(fx.base / "no-such-file"),
             False, "cannot be read"),
            ("cannot/empty/old", "cannot/empty/new", "cannot/empty/new-pinmode", empty, True, "blank"),
            ("cannot/whitespace/old", "cannot/whitespace/new", "cannot/whitespace/new-pinmode", whitespace, True,
             "blank"),
            ("cannot/non-utf8/old", "cannot/non-utf8/new", "cannot/non-utf8/new-pinmode", fx.file(b"\xff\xfe x\n"),
             True, "UTF-8"),
            ("cannot/fifo/old", "cannot/fifo/new", "cannot/fifo/new-pinmode", fifo, False, "not a regular file"),
            ("cannot/over-cap/old", "cannot/over-cap/new", "cannot/over-cap/new-pinmode", over, True,
             "larger than")):
        with open(path, "rb") if readable else contextlib.nullcontext() as handle:
            data = handle.read() if handle else b""
        old_digest = hashlib.sha256(data).hexdigest()
        result = _invoke(["--old", path, "--old-sha256", old_digest, "--new", new_ok])
        check(old_id, *_outcome(result, 2, needle))
        check(new_id, *_outcome(_invoke(["--old", old_ok, "--old-sha256", digest, "--new", path]), 2))
        check(pinmode_id, *_outcome(_invoke(["--pins-only", "--new", path, "--checkout", str(fx.repo)]), 2))
    # The two blank inputs: each row holds its five further check ids and the input path.
    for revert_old_id, reason_id, revert_new_id, keep_id, revert_keep_id, path in (
            ("revert/blank-guard-off/old-empty", "cannot/empty/new-reason", "revert/new-reader-off/blank-new-empty",
             "cannot/empty/keep", "revert/blank-guard-off/keep-empty", empty),
            ("revert/blank-guard-off/old-whitespace", "cannot/whitespace/new-reason",
             "revert/new-reader-off/blank-new-whitespace", "cannot/whitespace/keep",
             "revert/blank-guard-off/keep-whitespace", whitespace)):
        with open(path, "rb") as handle:
            old_digest = hashlib.sha256(handle.read()).hexdigest()
        check(revert_old_id, *_outcome(_without("blank-guard", lambda: _invoke(["--old", path, "--old-sha256",
                                                                                old_digest, "--new", new_ok])), 0))
        check(reason_id, *_outcome(_invoke(["--old", old_ok, "--old-sha256", digest, "--new", path]), 2,
                                   "brief: blank"))
        check(revert_new_id, *_outcome(_without("new-reader", lambda: _invoke(["--old", old_ok, "--old-sha256",
                                                                               digest, "--new", path])), 0))
        keep_args = ["--old", old_ok, "--old-sha256", digest, "--new", new_ok, "--keep", path]
        check(keep_id, *_outcome(_invoke(keep_args), 2, "keep file: blank"))
        check(revert_keep_id, *_outcome(_without("blank-guard", lambda: _invoke(keep_args)), 2,
                                        "bound to another render"))

    def failing_read(path):
        raise OSError("injected read failure")
    check("cannot/read-error", *_outcome(_patched(sys.modules[__name__], "_read_bytes", failing_read,
                                                  lambda: fx.lint("New brief.\n")), 2, "cannot be read"))
    crlf = "New brief.\r\nSecond line.\r\n"
    check("cannot/new-crlf", *_outcome(fx.lint(crlf), 2, "brief: line"))
    check("cannot/new-crlf/pinmode", *_outcome(fx.lint(crlf, checkout=fx.repo, pins_only=True), 2, "brief: line"))
    flipped = _without("new-reader", lambda: fx.lint(crlf))
    check("revert/new-reader-off/crlf", *_outcome(flipped, 0, "check_brief_carryover: OK: 0 old-brief tokens, 0 kept",
                                                  hard=0, info=0))
    keep_crlf = fx.keep("New brief.\n", []).replace("\n", "\r\n")
    check("cannot/keep-crlf", *_outcome(fx.lint("New brief.\n", keep=keep_crlf), 2, "carriage return"))
    same = fx.file("Same brief.\n")
    check("cannot/same-file",
          *_outcome(_invoke(["--old", same, "--old-sha256", hashlib.sha256(b"Same brief.\n").hexdigest(),
                             "--new", same]), 2, "same file"))
    check("cannot/pin-no-checkout", *_outcome(fx.lint(pin_c), 2, "no --checkout"))
    plain_dir = fx.base / "not-a-repository"
    plain_dir.mkdir()
    check("cannot/checkout-not-git", *_outcome(fx.lint(pin_c, checkout=plain_dir), 2, ".git entry"))
    sub = Path(fx.repo) / "sub"
    sub.mkdir(exist_ok=True)
    check("cannot/checkout-subdir", *_outcome(fx.lint(pin_c, checkout=sub), 2, ".git entry"))
    check("revert/checkout-root-off", *_outcome(_without("checkout-root", lambda: fx.lint(pin_c, checkout=sub)), 0))
    check("cannot/checkout-missing-no-pin", *_outcome(fx.lint("Plain brief.\n", checkout=fx.base / "absent"), 2))
    check("cannot/checkout-bare", *_outcome(fx.lint(pin_c, checkout=fx.bare), 2, ".git entry"))
    check("cannot/checkout-relative", *_outcome(fx.lint(pin_c, checkout="relative/dir"), 2, "not an absolute path"))
    marker = Path(fx.repo) / "nested"
    (marker / ".git").mkdir(parents=True, exist_ok=True)
    check("fixture/confirmed-root-refuses-marker", (_confirmed_root(str(marker)), _confirmed_root(str(fx.repo))),
          (False, True))
    check("cannot/checkout-empty-git-marker", *_outcome(fx.lint(pin_c, checkout=marker), 2, "top level"))
    check("cannot/checkout-empty-git-marker/pinmode", *_outcome(fx.lint(pin_c, checkout=marker, pins_only=True), 2))
    check("cannot/checkout-empty-git-marker/no-pin", *_outcome(fx.lint("Plain brief.\n", checkout=marker), 2))
    check("revert/checkout-confirm-off",
          *_outcome(_without("checkout-confirm", lambda: fx.lint(pin_c, checkout=marker)), 0))

    def launcher(exc):
        def failing(repo, rev):
            raise exc
        return failing
    check("cannot/git-oserror", *_outcome(_patched(cbc, "_rev_parse", launcher(OSError("injected launch failure")),
                                                   lambda: fx.lint(pin_c, checkout=fx.repo)), 2, "cannot run git"))
    check("cannot/git-timeout",
          *_outcome(_patched(cbc, "_rev_parse", launcher(subprocess.TimeoutExpired(["git"], 1)),
                             lambda: fx.lint(pin_c, checkout=fx.repo)), 2, "cannot run git"))
    _cases_pin_bounds(fx, launcher)

    def boom(*_args):
        raise RuntimeError("injected failure")
    check("cannot/injected-exception", *_outcome(_patched(sys.modules[__name__], "_scan_lines", boom,
                                                          lambda: fx.lint("New brief.\n")), 2, "unexpected error"))
    f = _completed(fx.c)
    carried = HANDBACK + "\n"
    bad_pin = carried + "BRIEF-PIN: {}\n".format(f)
    check("precedence/carry-plus-bad-pin",
          *_outcome(fx.lint(bad_pin, carried, checkout=fx.repo), 2, "does not resolve", hard=1))
    check("revert/pin-defer-off",
          *_outcome(_without("pin-defer", lambda: fx.lint(bad_pin, carried, checkout=fx.repo)), 2, hard=0))
    p9 = carried + "- ORCH-RESULT-BASE: {}\nBRIEF-PIN: {}\n".format(fx.c, f)
    result = fx.lint(p9, carried, checkout=fx.repo)
    check("precedence/p9-raise-plus-carry", *_outcome(result, 2, "CANNOT_EVALUATE: line 2:", hard=1))
    check("revert/p9-raise-at-once",
          *_outcome(_without("p9-raise-caught", lambda: fx.lint(p9, carried, checkout=fx.repo)), 2, hard=0))

    def later_pin_failures():
        """The lines of the recorded failures that name an unresolved pin, read after P9 refused line 2."""
        failures = _Failures()
        check_pins(_decode_brief(p9.encode("utf-8")), p9, str(fx.repo), False, failures)
        return [line for line, _order, message in failures.items if "does not resolve" in message]
    check("precedence/p9-raise-plus-carry/later-pin-recorded", later_pin_failures(), [3])
    try:
        flipped = _without("p9-raise-caught", later_pin_failures)
    except CannotEvaluate:
        flipped = "raised before line 3 was read"
    check("revert/p9-raise-at-once/later-pin-recorded", flipped, "raised before line 3 was read")
    stale = fx.keep("other", [])
    check("precedence/bad-keep-stops-early",
          *_outcome(fx.lint(carried, carried, keep=stale), 2, "bound to another render", hard=0))
    unused_brief = "BRIEF-PIN: {}\nSIZES: 212 lines\n".format(f)
    keep = fx.keep(unused_brief, [("LINES", "99", "r", "SIZES: 212 lines")])
    check("precedence/bad-pin-plus-unused-keep",
          *_outcome(fx.lint(unused_brief, keep=keep, checkout=fx.repo), 2, "CANNOT_EVALUATE: line 1: pinned revision"))
    # A count or round number is judged by its digit count before int() reads it: past COUNT_DIGITS_MAX digits
    # it is exit 2 that names the cap, the brief and the line, in either brief; at the cap it is a token. Past
    # 4300 digits (the interpreter's default int() limit) the run without the cap is an unexpected error.
    huge = "9" * 4301
    for check_id, new_text, old_text, needle in (
            ("cannot/count-over-digit-cap/old", "New brief.\n", "Sized {} lines.\n".format(huge),
             "CANNOT_EVALUATE: old brief line 1: a count or round number of 4301 digits"),
            ("cannot/count-over-digit-cap/new", "Sized {} lines.\n".format(huge), OLD_PLAIN,
             "CANNOT_EVALUATE: new brief line 1: a count or round number of 4301 digits"),
            ("cannot/round-over-digit-cap/new", "named gate {} files\n".format(huge), OLD_PLAIN,
             "CANNOT_EVALUATE: new brief line 1: a count or round number of 4301 digits")):
        check(check_id, *_outcome(fx.lint(new_text, old_text), 2, needle, "(COUNT_DIGITS_MAX)"))
    capped = "Sized {} lines.\n".format("9" * COUNT_DIGITS_MAX)
    check("carry/count-at-digit-cap", *_outcome(fx.lint(capped, capped), 1, "HARD CARRY-LINES", hard=1))
    # The first length past the cap, COUNT_DIGITS_MAX + 1 digits, is exit 2; with the cap off it is read.
    over = "Sized {} lines.\n".format("9" * (COUNT_DIGITS_MAX + 1))
    check("cannot/count-one-over-digit-cap",
          *_outcome(fx.lint(over, over), 2, "a count or round number of {} digits".format(COUNT_DIGITS_MAX + 1),
                    "(COUNT_DIGITS_MAX)"))
    check("revert/count-digits-cap-off/one-over",
          *_outcome(_without("count-digits-cap", lambda: fx.lint(over, over)), 1, "HARD CARRY-LINES", hard=1))
    check("revert/count-digits-cap-off",
          *_outcome(_without("count-digits-cap", lambda: fx.lint("New brief.\n", "Sized {} lines.\n".format(huge))),
                    2, "unexpected error (ValueError"))


def _summary(result):
    """The last line a lint run wrote to its stdout (its summary line)."""
    return result.out.rstrip("\n").rsplit("\n", 1)[-1]


def _cases_pin_bounds(fx, launcher):
    """Pin resolution's aggregate bounds (G3-M1): a failure for the whole checkout stops resolution, at most
    PIN_VALUES_MAX distinct values are resolved, and no git read starts past PIN_RESOLVE_SECONDS. Each row
    counts the git reads (or resolutions) a run makes, so no row depends on the host's speed."""
    tool = sys.modules[__name__]
    candidates = ["{:07x}".format(0xa1b2c30 + index) for index in range(16)]
    distinct = [value for value in candidates if not fx.c.startswith(value) and not fx.d.startswith(value)][:5]
    five = "".join("BRIEF-PIN: {}\n".format(value) for value in distinct)
    owned = ("fatal: detected dubious ownership in repository at '{0}'\nTo add an exception for this directory, "
             "call:\n\n\tgit config --global --add safe.directory {0}\n".format(fx.repo)).encode("utf-8")

    def refused(repo, rev):
        return subprocess.CompletedProcess(["git"], 128, b"", owned)

    def reads(probe, text):
        """(exit, summary line, git reads) of a carry-over lint of text with cbc._rev_parse replaced by a
        counting probe."""
        calls = []

        def counting(repo, rev):
            calls.append(rev)
            return probe(repo, rev)
        result = _patched(cbc, "_rev_parse", counting, lambda: fx.lint(text, checkout=fx.repo))
        return result.code, _summary(result), len(calls)
    # After a git read that fails for the whole checkout (git not launched, timed out, or refusing the checkout
    # for its ownership), no later pin value is read: one git read for five distinct pin values, exit 2 with the
    # first line's reason. With the stop off, every value is read, and the summary line is the same.
    for stop_id, revert_id, probe, needle in (
            ("pin/checkout-wide-stop/oserror", "revert/pin-checkout-stop-off/oserror",
             launcher(OSError("injected launch failure")), "cannot run git"),
            ("pin/checkout-wide-stop/timeout", "revert/pin-checkout-stop-off/timeout",
             launcher(subprocess.TimeoutExpired(["git"], 1)), "cannot run git"),
            ("pin/checkout-wide-stop/ownership", "revert/pin-checkout-stop-off/ownership", refused,
             "dubious ownership")):
        code, summary, count = reads(probe, five)
        check(stop_id, (code, summary.startswith("check_brief_carryover: CANNOT_EVALUATE: line 1: ")
                        and needle in summary, count), (2, True, 1))
        check(revert_id, _without("pin-checkout-stop", lambda: reads(probe, five)), (code, summary, 5))
    # A value that does not resolve is not a failure for the whole checkout: each distinct value is read. Read
    # as one (every failure counted as checkout-wide), the run stops after the first read.
    real = cbc._rev_parse
    check("pin/per-value-failure-reads-every-value", reads(real, five)[::2], (2, 5))
    check("revert/checkout-wide-every-failure",
          _patched(tool, "_checkout_wide", lambda exc, checkout: True, lambda: reads(real, five))[::2], (2, 1))
    # The distinct-pin brief of the finding's shape: 5000 distinct 7-hex BRIEF-PIN values (95000 bytes, inside
    # the brief ceiling) in a checkout git refuses for its ownership. One git read; with the checkout-wide stop
    # off, the PIN_VALUES_MAX cap still holds the reads to 64; with both off, every value is read.
    many = "".join("BRIEF-PIN: {:07x}\n".format(0xa000000 + index) for index in range(5000))
    check("pin/distinct-pins-failing-checkout", reads(refused, many)[::2], (2, 1))
    check("revert/pin-checkout-stop-off/distinct-pins",
          _without("pin-checkout-stop", lambda: reads(refused, many))[::2], (2, PIN_VALUES_MAX))
    check("revert/pin-bounds-off/distinct-pins",
          _without(("pin-checkout-stop", "pin-values-cap"), lambda: reads(refused, many))[::2], (2, 5000))

    def resolutions(values, clock=None):
        """(exit, summary line, resolutions) of a pin-mode lint of one REVIEWED HEAD line per value, each value
        resolved to a made-up commit that begins with it, with the clock replaced when one is given."""
        calls = []

        def made_up(repo, rev):
            calls.append(rev)
            return rev + "0" * (40 - len(rev))
        text = "".join("REVIEWED HEAD: {}\n".format(value) for value in values)

        def run_lint():
            return _patched(tool, "_resolve_revision", made_up,
                            lambda: fx.lint(text, checkout=fx.repo, pins_only=True))
        result = run_lint() if clock is None else _patched(tool, "_monotonic", clock, run_lint)
        return result.code, _summary(result), len(calls)
    # REVIEWED HEAD values that each extend the first agree with it, so the cap is the only failure: at the cap
    # every value is resolved; one distinct value over it is exit 2 at that value's line, with 64 resolutions;
    # a repeated value is resolved once and does not count; with the cap off, every value is resolved.
    extend = ["a1b2c3d"] + ["a1b2c3d{:02x}".format(index) for index in range(PIN_VALUES_MAX)]
    check("pin/values-at-cap", resolutions(extend[:PIN_VALUES_MAX]),
          (0, "check_brief_carryover: OK: pins only, 64 pin values resolved", PIN_VALUES_MAX))
    check("pin/values-over-cap", resolutions(extend),
          (2, "check_brief_carryover: CANNOT_EVALUATE: line 65: more than 64 distinct pin values, over the pin "
              "check's cap (PIN_VALUES_MAX); no later pin value was resolved", PIN_VALUES_MAX))
    check("revert/pin-values-cap-off", _without("pin-values-cap", lambda: resolutions(extend)),
          (0, "check_brief_carryover: OK: pins only, 65 pin values resolved", PIN_VALUES_MAX + 1))
    check("pin/values-cap-counts-distinct", resolutions(extend[:PIN_VALUES_MAX] + extend[:1]),
          (0, "check_brief_carryover: OK: pins only, 64 pin values resolved", PIN_VALUES_MAX))

    def stepping():
        """A clock that starts at 0 and moves PIN_RESOLVE_SECONDS / 2 on each later reading."""
        readings = []

        def clock():
            readings.append(1)
            return (len(readings) - 1) * (PIN_RESOLVE_SECONDS / 2)
        return clock
    # With the clock moving half the deadline per reading, the first value is read at half the deadline and the
    # second exactly at it (the bound is "more than"); the third is past it: exit 2 at line 3 after two
    # resolutions. With the deadline off, all five are resolved.
    check("pin/deadline-stops-resolution", resolutions(extend[:5], stepping()),
          (2, "check_brief_carryover: CANNOT_EVALUATE: line 3: pin resolution ran past its 60 second deadline "
              "(PIN_RESOLVE_SECONDS); no later pin value was resolved", 2))
    check("revert/pin-deadline-off", _without("pin-deadline", lambda: resolutions(extend[:5], stepping())),
          (0, "check_brief_carryover: OK: pins only, 5 pin values resolved", 5))


def _cases_cli(fx, tool):
    bare = io.StringIO()
    with contextlib.redirect_stdout(bare):
        code = main([])
    check("cli/bare-ok-exit-0", (code, "no brief was evaluated" in bare.getvalue()), (0, True))
    check("cli/wrong-args-2", *_outcome(_invoke(["--bogus"]), 2, "usage"))
    check("cli/pins-only-missing-new-2", *_outcome(_invoke(["--pins-only", "--checkout", str(fx.repo)]), 2, "usage"))
    brief = fx.file("BRIEF-PIN: {}\n".format(fx.c))
    work = fx.base / "direct"
    work.mkdir()
    child = subprocess.run([sys.executable, "-I", "-B", str(tool), "--pins-only", "--new", brief, "--checkout",
                            str(fx.repo)], cwd=str(work), capture_output=True, text=True, timeout=120)
    check("cli/direct-isolated-lint", (child.returncode, "OK: pins only" in child.stdout),
          (0, True))
    # The same clean lint with stdout a pipe whose reader is already closed: the summary write fails, and the
    # run is exit 2 with its reason on stderr, not the interpreter's own exit 120.
    reader, writer = os.pipe()
    os.close(reader)
    try:
        child = subprocess.run([sys.executable, "-I", "-B", str(tool), "--pins-only", "--new", brief, "--checkout",
                                str(fx.repo)], cwd=str(work), stdout=writer, stderr=subprocess.PIPE, text=True,
                               timeout=120)
    finally:
        os.close(writer)
    check("cli/broken-stdout-exit-2", (child.returncode, child.stderr),
          (2, "check_brief_carryover: CANNOT_EVALUATE: the summary could not be written to stdout "
              "(BrokenPipeError)\n"))
    # A usage error with stderr refusing the message: exit 2, not an exception (in process) and not the
    # interpreter's own exit 120 (as a child, stderr a pipe whose reader is already closed).

    class Refusing(io.StringIO):
        def write(self, _text):
            raise BrokenPipeError("injected: the reader is gone")

    def usage_run():
        try:
            return run(["--bogus"], io.StringIO(), Refusing())
        except BrokenPipeError:
            return "raised BrokenPipeError"
    check("cli/usage-broken-stderr-exit-2", usage_run(), 2)
    check("revert/usage-write-guard-off", _without("usage-write-guard", usage_run), "raised BrokenPipeError")
    reader, writer = os.pipe()
    os.close(reader)
    try:
        child = subprocess.run([sys.executable, "-I", "-B", str(tool), "--bogus"], cwd=str(work),
                               stdout=subprocess.PIPE, stderr=writer, timeout=120)
    finally:
        os.close(writer)
    check("cli/usage-broken-stderr-exit-2/child", (child.returncode, child.stdout), (2, b""))
    # The same two child runs with each stream guard switched off, so the status is the one the interpreter
    # gives an unhandled refused write, its own exit 120 when the exit-time flush fails too (an interpreter that
    # gave another status would make these rows fail, not pass): a launcher, run with -I -B like the tool,
    # imports this tool from its own
    # directory, switches the seams named in its first argument off (none for an empty argument, the launcher's
    # own control) and runs one lint.
    launcher = fx.base / "seam-off-launcher.py"
    launcher.write_text("import sys\nsys.path.insert(0, {!r})\nimport check_brief_carryover as tool\n"
                        "tool._DISABLED = frozenset(sys.argv[1].split(',')) - {{''}}\n"
                        "sys.exit(tool.run(sys.argv[2:]))\n".format(str(Path(tool).parent)), encoding="utf-8")
    for check_id, seams, want in (
            ("cli/broken-stdout-exit-2/launcher", "", (2, False, True)),
            ("revert/summary-write-guard-off/child", "summary-write-guard", (120, True, False))):
        reader, writer = os.pipe()
        os.close(reader)
        try:
            child = subprocess.run([sys.executable, "-I", "-B", str(launcher), seams, "--pins-only", "--new", brief,
                                    "--checkout", str(fx.repo)], cwd=str(work), stdout=writer,
                                   stderr=subprocess.PIPE, text=True, timeout=120)
        finally:
            os.close(writer)
        check(check_id, (child.returncode, "Traceback" in child.stderr,
                         "CANNOT_EVALUATE: the summary could not be written" in child.stderr), want)
    for check_id, seams, want in (
            ("cli/usage-broken-stderr-exit-2/launcher", "", (2, b"")),
            ("revert/usage-write-guard-off/child", "usage-write-guard", (120, b""))):
        reader, writer = os.pipe()
        os.close(reader)
        try:
            child = subprocess.run([sys.executable, "-I", "-B", str(launcher), seams, "--bogus"], cwd=str(work),
                                   stdout=subprocess.PIPE, stderr=writer, timeout=120)
        finally:
            os.close(writer)
        check(check_id, (child.returncode, child.stdout), want)
    # The --execution-report usage error (a relative report path) with stderr refusing the message: exit 2, in
    # process and as a child with stderr a pipe whose reader is already closed; with its guard off, the refused
    # write raises in process, and the child (through a launcher that runs main) exits with the interpreter's
    # own 120.
    def report_usage_run():
        try:
            with contextlib.redirect_stderr(Refusing()):
                return main(["--execution-report", "relative"])
        except BrokenPipeError:
            return "raised BrokenPipeError"
    check("cli/report-usage-broken-stderr-exit-2", report_usage_run(), 2)
    check("revert/report-usage-write-guard-off", _without("report-usage-write-guard", report_usage_run),
          "raised BrokenPipeError")
    main_launcher = fx.base / "seam-off-main-launcher.py"
    main_launcher.write_text("import sys\nsys.path.insert(0, {!r})\nimport check_brief_carryover as tool\n"
                             "tool._DISABLED = frozenset(sys.argv[1].split(',')) - {{''}}\n"
                             "sys.exit(tool.main(sys.argv[2:]))\n".format(str(Path(tool).parent)), encoding="utf-8")
    for check_id, argv, want in (
            ("cli/report-usage-broken-stderr-exit-2/child", [str(tool)], (2, b"")),
            ("cli/report-usage-broken-stderr-exit-2/launcher", [str(main_launcher), ""], (2, b"")),
            ("revert/report-usage-write-guard-off/child", [str(main_launcher), "report-usage-write-guard"],
             (120, b""))):
        reader, writer = os.pipe()
        os.close(reader)
        try:
            child = subprocess.run([sys.executable, "-I", "-B", *argv, "--execution-report", "relative"],
                                   cwd=str(work), stdout=subprocess.PIPE, stderr=writer, timeout=120)
        finally:
            os.close(writer)
        check(check_id, (child.returncode, child.stdout), want)
    # The bare launch with stdout a pipe whose reader is already closed: exit 2 with its reason on stderr; with
    # its guard off (through a launcher that runs the bare launch), the interpreter's own exit 120.
    bare_launcher = fx.base / "seam-off-bare-launcher.py"
    bare_launcher.write_text("import sys\nsys.path.insert(0, {!r})\nimport check_brief_carryover as tool\n"
                             "tool._DISABLED = frozenset(sys.argv[1].split(',')) - {{''}}\n"
                             "sys.exit(tool.main([]))\n".format(str(Path(tool).parent)), encoding="utf-8")
    for check_id, argv, want in (
            ("cli/bare-broken-stdout-exit-2", [str(tool)], (2, True)),
            ("cli/bare-broken-stdout-exit-2/launcher", [str(bare_launcher), ""], (2, True)),
            ("revert/bare-write-guard-off/child", [str(bare_launcher), "bare-write-guard"], (120, False))):
        reader, writer = os.pipe()
        os.close(reader)
        try:
            child = subprocess.run([sys.executable, "-I", "-B", *argv], cwd=str(work), stdout=writer,
                                   stderr=subprocess.PIPE, text=True, timeout=120)
        finally:
            os.close(writer)
        check(check_id, (child.returncode, "CANNOT_EVALUATE: the bare run's line could not be written to stdout "
                                           "(BrokenPipeError)" in child.stderr), want)
    stub = fx.base / "stub"
    stub.mkdir()
    shutil.copyfile(tool, stub / "check_brief_carryover.py")
    (stub / "check_brief_capability.py").write_text("raise ImportError('fixture: import refused')\n",
                                                    encoding="utf-8")
    child = subprocess.run([sys.executable, "-I", "-B", str(stub / "check_brief_carryover.py"), "--pins-only",
                            "--new", brief, "--checkout", str(fx.repo)], cwd=str(work), capture_output=True,
                           text=True, timeout=120)
    # The import fallback is the canonical write-flush-exit refusal (tools/check_python_floor.py): exit 2 and
    # exactly its one literal line, nothing else on stderr.
    check("cannot/import-failure", (child.returncode, child.stderr),
          (2, "error: check_brief_carryover.py cannot import its sibling modules. Nothing was run (cannot "
              "evaluate).\n"))


def _cases_fixtures(fx):
    values = (HEX40, HEX40[:7], HEX64, HEX64[:12], DIGEST64, MADE40, TAIL32)
    check("fixture/made-up-hex-are-tokens",
          [line_tokens(value) == [("HEX", value, value)] for value in values], [True] * len(values))
    check("fixture/commit-is-hex-token", [line_tokens(value) == [("HEX", value, value)] for value in (fx.c, fx.d)],
          [True, True])
    lines = sorted(set(_SEEN_LINES))
    check("fixture/label-helper-parity",
          [line for line in lines if label_opens(line, "ORCH-RESULT-BASE") != cbc.near_result_base(line)], [])
    # The pin hint is a superset of every line reader of step 4: each line of every fixture, and a set of folded
    # look-alikes, that P3's line readers (as PreflightText applies them), P9's line readers, the label helper or
    # the legacy reading takes for a pin line is a line may_hold_pin finds.
    def read_as_pin(line):
        start = cbc.MarkupEnds(line.rstrip("\r"))(0)
        return bool(cbc.PIN_RE.match(line.rstrip("\r"), start) or cbc.PIN_LABEL_RE.match(line.rstrip("\r"), start)
                    or cbc.near_pin(line) is not None or line.startswith(cbc.RESULT_BASE_LABEL)
                    or cbc.near_result_base(line) or any(label_opens(line, label) for label in PIN_LABELS)
                    or _legacy_union([line]))
    looks = ["Br\N{LATIN SMALL LETTER DOTLESS I}ef-P\N{LATIN SMALL LETTER DOTLESS I}n: x",
             "\N{FULLWIDTH LATIN CAPITAL LETTER B}RIEF-PIN: a1b2c3d", "BRIEF\N{HYPHEN}PIN: x",
             "**Reviewed\N{NO-BREAK SPACE}Head**: a1b2c3d", "| orch-result-base | x |", "> - `review-pin`: x",
             "REVIEWED \t HEAD x", "Orch\N{EN DASH}Result\N{EN DASH}Base: x", "  * __BRIEF-PIN__ = a1b2c3d"]
    read = [line for line in lines + looks if len(line) <= PIN_LINE_MAX and read_as_pin(line)]
    check("fixture/pin-hint-superset", (len(read) > 40, all(read_as_pin(line) for line in looks),
                                        [line for line in read if not may_hold_pin(line, line)]), (True, True, []))


def _self_test_cases(fx, tool):
    fx.c, fx.d = _make_repo(str(fx.base / "repo"), commits=2)
    _make_repo(str(fx.base / "repo2"))
    fx.repo, fx.repo2 = fx.base / "repo", fx.base / "repo2"
    fx.bare = fx.base / "bare"
    _git(fx.base, "init", "-q", "--bare", str(fx.bare))
    try:
        fx.e = _make_repo(str(fx.base / "sha"), object_format="sha256")[0]
        fx.sha_repo = fx.base / "sha"
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print("SELF-TEST NOTE: no sha256 fixture repository: {}".format(exc), file=sys.stderr)
    _cases_record(fx)
    _cases_review_pin(fx)
    _cases_pinform(fx)
    _cases_pins(fx)
    _cases_tokens(fx)
    _cases_keep(fx)
    _cases_negative(fx)
    _cases_scan(fx)
    _cases_output(fx)
    _cases_cannot(fx)
    _cases_cli(fx, tool)
    _cases_fixtures(fx)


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
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if report_path is not None:
        # The execution report is finalized at interpreter exit (tools/_selftest_exit_report.py).
        _selftest_exit_report.arm(report_path, SUITE_ID, EXECUTED)
    from _git_fixture_env import fixture_git_lifecycle
    tool = Path(__file__).resolve()
    try:
        with fixture_git_lifecycle():
            base = tempfile.mkdtemp(prefix="aiqt-brief-carryover-")
            try:
                _self_test_cases(_Fixture(base), tool)
            finally:
                shutil.rmtree(base, ignore_errors=True)
    except (CannotEvaluate, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print("SELF-TEST HARNESS ERROR: {}".format(exc), file=sys.stderr)
        return 2
    expected = _expected_check_ids()
    if expected is None:
        return 2
    for check_id in sorted(expected - _EXECUTED_SET):
        FAILURES.append("execution-set/missing: {}".format(check_id))
    for check_id in sorted(_EXECUTED_SET - expected):
        FAILURES.append("execution-set/extra: {}".format(check_id))
    if FAILURES:
        print("SELF-TEST FAIL:")
        for failure in FAILURES:
            print("  - " + failure)
        return 1
    print("SELF-TEST PASS: {} unique checks executed (each rule red or green on its fixture; a revert/ check "
          "switches a rule off and shows the result change); execution set reconciled against "
          "tools/selftest_checks.toml".format(len(EXECUTED)))
    return 0


# The child-status guard: an inline copy of the canonical guard in tools/_child_status.py, which
# tools/check_child_status_coverage.py pins this copy to by AST. This tool starts git and reads its exit
# status (subprocess), so under an ignored SIGCHLD a failing child would read as a pass; the guard runs at the
# entry line, before main() dispatches.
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
    sys.exit(_child_status_refusal_exit("check_brief_carryover.py") or main())
