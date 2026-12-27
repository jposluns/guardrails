#!/usr/bin/env python3
"""Self-test for the vendored-Marko CommonMark heading adapter (tools/_commonmark_headings.py).

These are the change-carries-a-check artefacts for the adapter: targeted hostile fixtures that pin the
direct-H2 selection, plus the fail-closed paths (parser exception, missing span, oversized input, wrong
import origin, manifest drift, and an entry of tools/_vendor that nothing names). Judged on the adapter's
returned values / raised errors, never by grepping output. Reports the count of checks actually run. Runs as:

    python3 -I -B tools/selftest_commonmark_headings.py

The folder tools/_vendor is judged first, and the parser is loaded only if the folder passes and its two lists
match the pins below. If not, that is a failed check, and no row that loads the parser runs, whether from the
folder or from a copy of it, and no refusal row; the other rows do. The pins do not see a change of either list,
its pin and the file together.

The bytecode rows load the parser with Python's writing of bytecode on, whether or not this file runs with -B. The
user rows run each file under tools/ that loads the parser, this one included, as a child without -B in a copy of
the files it needs; the child that runs this file gets --without-user-rows, which leaves those rows out. The
refusal rows run this file as a child in a copy whose folder it must refuse; that child gets
--without-refusal-rows, which leaves only the refusal rows out. --without-user-rows leaves them out too.

Exit 0 clean, 1 on a failed check, 2 on a fail-closed harness error (the vendored marko cannot load). The
full CommonMark 0.31.2 conformance replay lives in tools/selftest_commonmark_conformance.py; this suite is
the targeted / adversarial complement to it.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: selftest_commonmark_headings.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import contextlib
import os
import subprocess
import tempfile
import hashlib
import shutil
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _commonmark_headings as ch        # noqa: E402  the adapter under test
import _input_declarations as declarations   # noqa: E402  the other loader of the same folder
from _git_fixture_env import fixture_git_lifecycle   # noqa: E402  the user rows make a small repository

VENDOR_ROWS = 26   # the rows of the digest list
# The pins of the two lists that name what may stand in tools/_vendor: the sha256 of the digest list, and the
# closed list of the adapter (_VENDOR_UNLISTED) written out again.
DIGEST_LIST_SHA256 = "1aad575303d1b431b65b646a0a5fc8146eb2a2eeb9f9e62823d9be4b62ce0a0d"
CLOSED_LIST = {
    "marko-2.2.4.manifest.sha256": None,
    "marko-2.2.4.provenance.toml":
        "d64c84c97c74c6a0e20644cc9afe9da8462f9d0ab2a1205b41461a9bd58f8c4b",
    "commonmark-spec-0.31.2/spec-0.31.2-examples.json":
        "d431b29d97b6f73e69d547109cf5081578fac931e72afe95639ebe766c1b2a20",
}


def _entries(text):
    """Return the adapter's boundaries as a list of (kind, payload, entry_slice) in document order, where
    entry_slice is the heading-start-to-next-heading-or-EOF slice the caller would freeze."""
    scan = ch.scan_entry_headings(text)
    starts = [h.start for h in scan.headings]
    out = []
    for i, h in enumerate(scan.headings):
        end = starts[i + 1] if i + 1 < len(starts) else len(scan.normalized_text)
        out.append((h.kind, h.payload, scan.normalized_text[h.start:end]))
    return out


def _payloads(text):
    return [payload for _kind, payload, _slice in _entries(text)]


def _raises(reason, fn, *args, **kwargs):
    """True when calling fn raises HeadingScanError with the given .reason."""
    try:
        fn(*args, **kwargs)
    except ch.HeadingScanError as exc:
        return exc.reason == reason
    except Exception:
        return False
    return False


def _ends_with(words, fn, *args):
    """True when calling fn raises the refusal of either loader and its message ends with `words`."""
    try:
        fn(*args)
    except (ch.HeadingScanError, declarations.DeclarationError) as exc:
        return str(exc).endswith(words)
    return False


def _read_digest_list(vendor):
    """The bytes of the digest list of the folder `vendor`. What is not a file is not opened: a named pipe there would
    be waited for without an end."""
    path = os.path.join(vendor, ch.MANIFEST_NAME)
    if os.path.lexists(path) and not os.path.isfile(path):
        raise OSError("{} is not a file".format(path))
    with open(path, "rb") as fh:
        return fh.read()


PUT_LIST_BACK = "; put the list back, or, if its change is meant, write "


def _digest_list_problem(vendor):
    """What is wrong with the digest list of the folder `vendor` against its pin, or an empty text."""
    try:
        actual = hashlib.sha256(_read_digest_list(vendor)).hexdigest()
    except OSError as exc:
        return "the digest list cannot be read: {}; put it back".format(exc)
    if actual != DIGEST_LIST_SHA256:
        return "the digest list has sha256 {}, DIGEST_LIST_SHA256 in this file is {}{}the new sha256 there".format(
            actual, DIGEST_LIST_SHA256, PUT_LIST_BACK)
    return ""


def _closed_list_problem(unlisted):
    """What is wrong with the closed list `unlisted` against its pin, or an empty text."""
    if unlisted != CLOSED_LIST:
        return "_VENDOR_UNLISTED is not the CLOSED_LIST of this file{}the same entries there".format(PUT_LIST_BACK)
    return ""


def _first_checks(check):
    """The three checks that come before any code of the vendored folder runs: the real folder, under DEFAULT
    arguments, and its two lists against their pins. What each says when it fails ends with REFUSED_AGAIN."""
    try:
        verified, seen = ch.verify_vendor_manifest(), ""
    except ch.HeadingScanError as exc:
        verified, seen = None, str(exc)
    except Exception as exc:    # not a refusal of the adapter's own: a failed check too, not a traceback
        verified, seen = None, "{}: {}".format(type(exc).__name__, exc)
    check("real-vendored-tree-verifies", verified == VENDOR_ROWS, ch.with_refused_again(seen or (
        "{} rows, VENDOR_ROWS in this file is {}{}the new number there".format(verified, VENDOR_ROWS, PUT_LIST_BACK))))
    for name, problem in (("real-digest-list-is-the-pinned-one", _digest_list_problem(ch._VENDOR_DIR)),
                          ("real-closed-list-is-the-pinned-one", _closed_list_problem(ch._VENDOR_UNLISTED))):
        check(name, not problem, ch.with_refused_again(problem))


def _copy_named(vendor):
    """Copy the files of the real vendored folder that its two lists name to `vendor`, so that a stray in the
    real folder, which has a finding of its own, does not fail the rows on copies too."""
    rows = _read_digest_list(ch._VENDOR_DIR).decode("utf-8", "replace").splitlines()
    named = {row.partition("  tools/_vendor/")[2] for row in rows} | set(CLOSED_LIST)
    for dirpath, _dirnames, filenames in os.walk(ch._VENDOR_DIR):
        for name in filenames:
            rel = os.path.relpath(os.path.join(dirpath, name), ch._VENDOR_DIR)
            if rel in named:
                os.makedirs(os.path.dirname(os.path.join(vendor, rel)), exist_ok=True)
                shutil.copyfile(os.path.join(dirpath, name), os.path.join(vendor, rel), follow_symlinks=False)


def _plant(rel):
    """A change that writes a small file at `rel` under the vendored folder, making its folder if needed."""
    def change(vendor):
        path = os.path.join(vendor, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(b"x = 1\n")
    return change


def _plant_folder(rel):
    """A change that makes an empty folder at `rel` under the vendored folder."""
    return lambda vendor: os.mkdir(os.path.join(vendor, rel))


def _plant_three(vendor):
    """Plant a folder with a file in it, a file whose name starts like that folder's, and a cache folder."""
    for rel in ("other/extra.py", "other.py", "marko/__pycache__/extra.pyc"):
        _plant(rel)(vendor)


def _link_named_file(vendor):
    """Move a named file to another name in the vendored folder and leave a link to it at its own name."""
    os.rename(os.path.join(vendor, "marko", "parser.py"), os.path.join(vendor, "moved.py"))
    os.symlink(os.path.join("..", "moved.py"), os.path.join(vendor, "marko", "parser.py"))


def _folder_for_named_file(vendor):
    """Put a folder in the place of a named file, and an empty folder that nothing names beside the parser."""
    os.remove(os.path.join(vendor, "marko", "parser.py"))
    os.mkdir(os.path.join(vendor, "marko", "parser.py"))
    os.mkdir(os.path.join(vendor, "extra"))


def _link_vendor_folder(vendor):
    """Move the vendored folder itself and leave a link to it at its own name."""
    os.rename(vendor, vendor + "-moved")
    os.symlink(vendor + "-moved", vendor)


RECORD_FILE = "marko-2.2.4.provenance.toml"
SPEC_FILE = "commonmark-spec-0.31.2/spec-0.31.2-examples.json"


def _add_line_end(rel):
    """A change that adds one line end to the file `rel` of the vendored folder."""
    def change(vendor):
        with open(os.path.join(vendor, rel), "ab") as fh:
            fh.write(b"\n")
    return change


def _take_out(rel):
    """A change that removes the file `rel` of the vendored folder."""
    return lambda vendor: os.remove(os.path.join(vendor, rel))


def _append_to_list(data):
    """A change that appends the bytes `data` to the digest list."""
    def change(vendor):
        with open(os.path.join(vendor, ch.MANIFEST_NAME), "ab") as fh:
            fh.write(data)
    return change


def _empty_list(vendor):
    with open(os.path.join(vendor, ch.MANIFEST_NAME), "wb"):
        pass


def _name_file_outside(spelling, place="outside.py"):
    """A change that writes a file at `place` beside the vendored folder and appends a line with its true
    digest to the list, its path spelt by `spelling` from the repository root of the copy."""
    def change(vendor):
        root = os.path.dirname(os.path.dirname(vendor))
        _plant(os.path.join(os.pardir, place))(vendor)
        line = "{}  {}\n".format(hashlib.sha256(b"x = 1\n").hexdigest(), spelling.format(root=root))
        _append_to_list(line.encode("utf-8"))(vendor)
    return change


def _edit_list(old, new):
    """A change that puts `new` in the place of `old`, which must stand once in the digest list."""
    def change(vendor):
        path = os.path.join(vendor, ch.MANIFEST_NAME)
        with open(path, encoding="utf-8") as fh:
            rows = fh.read()
        if rows.count(old) != 1:
            raise ValueError("{!r} stands {} times in the digest list".format(old, rows.count(old)))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(rows.replace(old, new))
    return change


def _break_line_of_absent_file(vendor):
    """Break the line of a named file and take the file away, so that only the line can be refused."""
    _edit_list("  tools/_vendor/marko/cli.py\n", " tools/_vendor/marko/cli.py\n")(vendor)
    os.remove(os.path.join(vendor, "marko", "cli.py"))


def _repeat_first_line(vendor):
    with open(os.path.join(vendor, ch.MANIFEST_NAME), "rb") as fh:
        first = fh.readline()
    _append_to_list(first)(vendor)


def _swap_line(vendor):
    """Put a file of another origin in the place of a named one, in the folder and in the digest list."""
    path = os.path.join(vendor, "marko", "cli.py")
    with open(path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    os.remove(path)
    _plant("marko/other.py")(vendor)
    _edit_list(digest + "  tools/_vendor/marko/cli.py\n",
               hashlib.sha256(b"x = 1\n").hexdigest() + "  tools/_vendor/marko/other.py\n")(vendor)


# The words of the refusals, written out here, so that a changed text fails a row. The last sentence of each:
REFUSED_AGAIN = (". If it is refused again: leave this folder as it is, since it can hold changes of your own, make a "
                 "fresh clone of this repository's main branch in another folder, and run the tool there in a new "
                 "process, with -I and a Python that has no other marko installed")
REMOVE_OR_LIST = ("which neither the manifest nor _VENDOR_UNLISTED names: remove it, or, if it belongs there, "
                  "list it: a file of the parser in tools/_vendor/marko-2.2.4.manifest.sha256, any other file, with "
                  "its sha256, in _VENDOR_UNLISTED of tools/_commonmark_headings.py")
NO_LINK = ("in the vendored tree, where no link is accepted: remove it, or, if its target belongs there, put the "
           "target itself in its place" + REFUSED_AGAIN)
UNSAFE_PATH = "unsafe manifest path"
GET_RIGHT = ("Permission denied", "; give yourself the right to read it and to enter the folders above it"
             + REFUSED_AGAIN)
GET_RIGHT_TO_READ = "; give yourself the right to read it" + REFUSED_AGAIN
PUT_NAMED_BACK = ("; put it back, or, if it was taken out on purpose, take its name out of the manifest or of "
                  "_VENDOR_UNLISTED of tools/_commonmark_headings.py" + REFUSED_AGAIN)
PUT_FOLDER_BACK = "; put the folder back" + REFUSED_AGAIN
PUT_MANIFEST_BACK = "; put the manifest back" + REFUSED_AGAIN
PUT_NAMING_LIST_BACK = ("; put back the list that names it, the manifest or _VENDOR_UNLISTED of "
                        "tools/_commonmark_headings.py")
NAMED_WITH_CONTROL = ("' holds a control character" + PUT_NAMING_LIST_BACK
                      + ", or name the file without that character" + REFUSED_AGAIN)
IF_MEANT = ("; put the file back, or, if its change is meant, write the new sha256 in _VENDOR_UNLISTED of "
            "tools/_commonmark_headings.py and in CLOSED_LIST of tools/selftest_commonmark_headings.py"
            + REFUSED_AGAIN)
IF_MEANT_ROW = ("; put the file back, or, if its change is meant, write the new sha256 in its row of "
                "tools/_vendor/marko-2.2.4.manifest.sha256 and that of the manifest in DIGEST_LIST_SHA256 of "
                "tools/selftest_commonmark_headings.py" + REFUSED_AGAIN)
# What the refusals say that follow a load: of another origin, of a parser that does not import, of another version.
OTHER_ORIGIN = "; another marko was probably loaded first: run the tool in a new process" + REFUSED_AGAIN
CAME_FIRST = ("; another marko, or a file in tools/ that is named like a module of Python, can have come first: use a "
              "Python without that marko, rename that file, or put back ")
BROKEN = CAME_FIRST + "tools/_vendor" + REFUSED_AGAIN
OTHER_VERSION = (CAME_FIRST + "what was changed; if a new version in tools/_vendor is meant, write it in MARKO_VERSION of "
                 "tools/_commonmark_headings.py and of tools/_input_declarations.py" + REFUSED_AGAIN)
# What this file says of a list and a value of its own that differ, up to what is to be written there.
WHAT_WAS_CHANGED = "; put the list back, or, if its change is meant, write the "

# The rows on what may stand in tools/_vendor, each run on its own copy of the named files of the real folder:
# the row's name, the change made to the copy, the words its refusal must hold (none: the copy is accepted),
# the words it must not hold, and the reason it must carry.
VENDOR_TREE_ROWS = (
    ("vendor-untouched-tree-accepted", lambda vendor: None, (), (), None),
    ("vendor-file-directly-in-folder-refused", _plant("extra.py"),
     ("'tools/_vendor/extra.py'", REMOVE_OR_LIST), ("__pycache__",), ch.REASON_MANIFEST_DRIFT),
    ("vendor-file-in-spec-folder-refused", _plant("commonmark-spec-0.31.2/extra.py"),
     ("'tools/_vendor/commonmark-spec-0.31.2/extra.py'",), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-file-in-new-folder-refused", _plant("other/extra.py"),
     ("'tools/_vendor/other'", REMOVE_OR_LIST), ("extra.py",), ch.REASON_MANIFEST_DRIFT),
    ("vendor-empty-folder-refused", _plant_folder("other"),
     ("'tools/_vendor/other'", REMOVE_OR_LIST), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-empty-folder-named-like-a-start-of-marko-refused", _plant_folder("mark"),
     ("'tools/_vendor/mark'",), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-pyc-file-refused", _plant("marko/extra.pyc"),
     ("'tools/_vendor/marko/extra.pyc'",), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-pycache-folder-refused", _plant("marko/__pycache__/extra.pyc"),
     ("'tools/_vendor/marko/__pycache__'", "no loader under tools/ writes: delete that folder and run again"),
     ("extra.pyc", "if it belongs there", "-B"), ch.REASON_MANIFEST_DRIFT),
    ("vendor-file-named-like-a-bytecode-folder-refused", _plant("__pycache__"),
     ("'tools/_vendor/__pycache__', " + REMOVE_OR_LIST,), ("bytecode",), ch.REASON_MANIFEST_DRIFT),
    ("vendor-folder-file-beside-it-and-pycache-each-named", _plant_three,
     ("'tools/_vendor/marko/__pycache__', a folder of Python's bytecode",
      "'tools/_vendor/other', 'tools/_vendor/other.py', " + REMOVE_OR_LIST), ("extra",), ch.REASON_MANIFEST_DRIFT),
    ("vendor-link-in-place-of-named-file-refused", _link_named_file,
     ("symbolic link 'tools/_vendor/marko/parser.py' " + NO_LINK,), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-link-under-new-name-refused",
     lambda vendor: os.symlink(os.path.join("marko", "parser.py"), os.path.join(vendor, "extra.py")),
     ("symbolic link 'tools/_vendor/extra.py' " + NO_LINK,), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-link-to-folder-refused",
     lambda vendor: os.symlink("ext", os.path.join(vendor, "marko", "extra")),
     ("symbolic link 'tools/_vendor/marko/extra' " + NO_LINK,), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-folder-itself-a-link-refused", _link_vendor_folder,
     ("symbolic link 'tools/_vendor' " + NO_LINK,), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-absent-marko-folder-refused", lambda vendor: shutil.rmtree(os.path.join(vendor, "marko")),
     ("vendored marko package directory is absent", PUT_FOLDER_BACK), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-fifo-refused", lambda vendor: os.mkfifo(os.path.join(vendor, "extra")),
     ("'tools/_vendor/extra' in the vendored tree is neither a file nor a folder: remove it",), (),
     ch.REASON_MANIFEST_DRIFT),
    ("vendor-folder-in-place-of-a-named-file-refused", _folder_for_named_file,
     ("vendored tree holds 'tools/_vendor/marko/parser.py', which neither the manifest nor _VENDOR_UNLISTED names as "
      "a folder: put the file back in its place; vendored tree holds 'tools/_vendor/extra', " + REMOVE_OR_LIST,), (),
     ch.REASON_MANIFEST_DRIFT),
    ("vendor-changed-parser-file-refused", _add_line_end("marko/parser.py"),
     ("tools/_vendor/marko/parser.py has sha256", IF_MEANT_ROW), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-changed-spec-file-refused", _add_line_end(SPEC_FILE),
     ("tools/_vendor/" + SPEC_FILE + " has sha256", IF_MEANT), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-changed-provenance-record-refused", _add_line_end(RECORD_FILE),
     ("tools/_vendor/" + RECORD_FILE + " has sha256", IF_MEANT), (), ch.REASON_MANIFEST_DRIFT),
    ("vendor-absent-spec-file-refused", _take_out(SPEC_FILE),
     ("listed file tools/_vendor/" + SPEC_FILE + " is missing or unreadable", PUT_NAMED_BACK), (),
     ch.REASON_MANIFEST_DRIFT),
    ("vendor-absent-provenance-record-refused", _take_out(RECORD_FILE),
     ("listed file tools/_vendor/" + RECORD_FILE + " is missing or unreadable", PUT_NAMED_BACK), (),
     ch.REASON_MANIFEST_DRIFT),
    ("digest-list-path-with-parent-step-refused", _name_file_outside("tools/_vendor/../outside.py"),
     (UNSAFE_PATH + " 'tools/_vendor/../outside.py'" + PUT_NAMING_LIST_BACK,), (), ch.REASON_MANIFEST_DRIFT),
    ("digest-list-absolute-path-refused", _name_file_outside("{root}/tools/outside.py"),
     (UNSAFE_PATH + " '/", PUT_NAMING_LIST_BACK), (), ch.REASON_MANIFEST_DRIFT),
    ("digest-list-path-beside-the-folder-refused", _name_file_outside("tools/outside.py"),
     ("manifest path 'tools/outside.py' escapes the vendored tree" + PUT_NAMING_LIST_BACK,), (),
     ch.REASON_MANIFEST_DRIFT),
    ("digest-list-path-in-a-folder-with-a-longer-name-refused",
     _name_file_outside("tools/_vendored/outside.py", "_vendored/outside.py"),
     ("manifest path 'tools/_vendored/outside.py' escapes the vendored tree" + PUT_NAMING_LIST_BACK,), (),
     ch.REASON_MANIFEST_DRIFT),
    ("digest-list-control-character-refused", _append_to_list(b"0" * 64 + b"  tools/_vendor/a\x00b\n"),
     ("manifest path 'tools/_vendor/a\\x00b" + NAMED_WITH_CONTROL,), (), ch.REASON_MANIFEST_DRIFT),
    ("digest-list-tab-refused", _append_to_list(b"0" * 64 + b"  tools/_vendor/a\tb\n"),
     ("manifest path 'tools/_vendor/a\\tb" + NAMED_WITH_CONTROL,), (), ch.REASON_MANIFEST_DRIFT),
    ("digest-list-delete-character-refused", _append_to_list(b"0" * 64 + b"  tools/_vendor/a\x7fb\n"),
     ("manifest path 'tools/_vendor/a\\x7fb" + NAMED_WITH_CONTROL,), (), ch.REASON_MANIFEST_DRIFT),
    ("digest-list-control-character-above-ascii-refused",
     _append_to_list(b"0" * 64 + "  tools/_vendor/a\u0080b\n".encode("utf-8")),
     ("manifest path 'tools/_vendor/a\\x80b" + NAMED_WITH_CONTROL,), (), ch.REASON_MANIFEST_DRIFT),
    ("digest-list-row-for-a-file-of-the-closed-list-refused-as-a-row",
     _append_to_list(b"0" * 64 + b"  tools/_vendor/" + SPEC_FILE.encode("ascii") + b"\n"),
     ("tools/_vendor/" + SPEC_FILE + " has sha256", IF_MEANT_ROW), (), ch.REASON_MANIFEST_DRIFT),
    ("digest-list-malformed-line-refused", _break_line_of_absent_file,
     ("malformed manifest line 5 in ", PUT_MANIFEST_BACK), (), ch.REASON_MANIFEST_DRIFT),
    ("digest-list-repeated-line-refused", _repeat_first_line,
     ("duplicate manifest entry 'tools/_vendor/marko/__init__.py'", PUT_MANIFEST_BACK), (),
     ch.REASON_MANIFEST_DRIFT),
    ("digest-list-empty-refused", _empty_list,
     ("the vendored-marko manifest lists no files", PUT_MANIFEST_BACK), (), ch.REASON_MANIFEST_DRIFT),
    ("digest-list-not-utf8-refused-as-unreadable", _append_to_list(b"# \xff\n"),
     ("cannot read the vendored-marko manifest ", PUT_MANIFEST_BACK), (), ch.REASON_VENDOR_UNREADABLE),
)
# The rows that need a user who is not root, whom no mode stops: a folder that cannot be listed, one that can be listed
# and not entered, the vendored folder itself, which cannot be entered, and a listed file that cannot be read.
UNREADABLE_ROWS = (
    ("vendor-folder-that-cannot-be-listed-refused",
     lambda vendor: os.chmod(os.path.join(vendor, "commonmark-spec-0.31.2"), 0),
     ("cannot list a folder of the vendored tree", *GET_RIGHT), (), ch.REASON_VENDOR_UNREADABLE),
    ("vendor-folder-that-cannot-be-entered-refused",
     lambda vendor: os.chmod(os.path.join(vendor, "commonmark-spec-0.31.2"), 0o400),
     ("cannot read an entry of the vendored tree", SPEC_FILE, *GET_RIGHT), (), ch.REASON_VENDOR_UNREADABLE),
    ("vendor-folder-itself-that-cannot-be-entered-refused", lambda vendor: os.chmod(vendor, 0),
     ("cannot read an entry of the vendored tree", *GET_RIGHT), (), ch.REASON_VENDOR_UNREADABLE),
    ("vendor-listed-file-that-cannot-be-read-refused",
     lambda vendor: os.chmod(os.path.join(vendor, "marko", "parser.py"), 0),
     ("listed file tools/_vendor/marko/parser.py is missing or unreadable", "Permission denied", GET_RIGHT_TO_READ),
     ("taken out on purpose",),
     ch.REASON_MANIFEST_DRIFT),
)


def _vendor_tree_row(change, words, absent, reason):
    """(held, what was seen) for one row: a copy of the named files, after `change`, is accepted (no `words`)
    or refused for `reason` in a message that holds each of `words` and none of `absent` and ends with
    REFUSED_AGAIN."""
    with tempfile.TemporaryDirectory(prefix="commonmark-headings-selftest-") as tmp:
        vendor = os.path.join(tmp, "tools", "_vendor")
        try:
            _copy_named(vendor)
            change(vendor)
            verified = ch.verify_vendor_manifest(vendor_dir=vendor)
        except ch.HeadingScanError as exc:
            said = str(exc)
            return (bool(words) and exc.reason == reason and all(word in said for word in words)
                    and not any(word in said for word in absent) and said.endswith(REFUSED_AGAIN)
                    ), "refused ({}): {}".format(exc.reason, said)
        except Exception as exc:
            return False, "{}: {}".format(type(exc).__name__, exc)
        finally:
            for folder in (vendor, os.path.join(vendor, "commonmark-spec-0.31.2")):
                if os.path.isdir(folder):
                    os.chmod(folder, 0o700)     # so that the copy can be taken away
        return not words and verified == VENDOR_ROWS, "accepted with {} rows".format(verified)


def _swapped_line_row():
    """(held, what was seen): a swapped line is accepted by the count of rows and refused by the pin."""
    with tempfile.TemporaryDirectory(prefix="commonmark-headings-selftest-") as tmp:
        vendor = os.path.join(tmp, "tools", "_vendor")
        try:
            _copy_named(vendor)
            _swap_line(vendor)
            verified = ch.verify_vendor_manifest(vendor_dir=vendor)
        except Exception as exc:
            return False, "{}: {}".format(type(exc).__name__, exc)
        problem = _digest_list_problem(vendor)
        held = (verified == VENDOR_ROWS and "DIGEST_LIST_SHA256 in this file is " in problem
                and problem.endswith(WHAT_WAS_CHANGED + "new sha256 there"))
        return held, "{} rows, pin said {!r}".format(verified, problem)


def _absent_list_row():
    """(held, what was seen): an absent digest list is said to be absent, not to be something else than a file."""
    with tempfile.TemporaryDirectory(prefix="commonmark-headings-selftest-") as tmp:
        problem = _digest_list_problem(tmp)
        return ("the digest list cannot be read: " in problem and "No such file" in problem
                and problem.endswith("; put it back")), problem


def _is_ended(call, place):
    """True when the argument number `place` of `call` is a call of the adapter's with_refused_again."""
    said = call.args[place] if isinstance(call, ast.Call) and len(call.args) > place else None
    return (isinstance(said, ast.Call)
            and getattr(said.func, "id", getattr(said.func, "attr", "")) == "with_refused_again")


def _named_in(node):
    """The names and attribute names that stand in the code of `node`."""
    return {getattr(part, "id", getattr(part, "attr", None)) for part in ast.walk(node)}


def _reached(tree, starts):
    """The nodes `starts` of `tree`, and each function and class of it that they name, or that one of these names in
    turn. A method and a function inside a function count as any other, and a class brings all its methods."""
    defined = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.setdefault(node.name, []).append(node)
    reached, waiting = [], list(starts)
    while waiting:
        node = waiting.pop()
        if node not in reached:
            reached.append(node)
            waiting += [found for name in _named_in(node) for found in defined.get(name, ())]
    return reached


def _before_the_load(tree):
    """The calls that stand in self_test of `tree` above the first line that names _load_marko, or all its calls when
    no line does."""
    within = [node for first in tree.body if isinstance(first, ast.FunctionDef) and first.name == "self_test"
              for node in ast.walk(first)]
    loads = [node.lineno for node in within if getattr(node, "attr", getattr(node, "id", "")) == "_load_marko"]
    return [node for node in within if isinstance(node, ast.Call) and node.lineno < min(loads, default=node.lineno + 1)]


def _common_sentence_row():
    """(held, what was seen): the code of every refusal ends it with REFUSED_AGAIN. The refusals are read from the
    code. In each loader's file: every raise, but one that hands on what it caught, in _load_marko, in
    verify_vendor_manifest and in what these reach (_reached). In this file: every call of `check` that self_test
    makes or reaches before the line that loads the parser (_before_the_load)."""
    places = {}
    for path in (ch.__file__, declarations.__file__):
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        starts = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
                  and node.name in ("_load_marko", "verify_vendor_manifest")]
        for node in (part for found in _reached(tree, starts) for part in ast.walk(found)):
            if isinstance(node, ast.Raise) and node.exc is not None:
                places["{}:{}".format(os.path.basename(path), node.lineno)] = _is_ended(node.exc, 0)
    here = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    for node in (part for found in _reached(here, _before_the_load(here)) for part in ast.walk(found)):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "check":
            places["{}:{}".format(os.path.basename(__file__), node.lineno)] = _is_ended(node, 2)
    files = {place.partition(":")[0] for place in places}
    without = sorted(place for place, ended in places.items() if not ended)
    added = ch.with_refused_again("x") == ch.with_refused_again("x" + REFUSED_AGAIN) == "x" + REFUSED_AGAIN
    return (len(files) == 3 and not without and added,
            "{} refusals in {}, without the sentence: {}, the sentence is added once: {}".format(
                len(places), sorted(files), without, added))


# A file named as a module that the parser imports. When it runs it notes that, takes itself out of the walk of
# the folder, and then does what the standard module does, so that only judging the folder first can refuse it.
PLANTED_MODULE = """import sys
adapter = sys.modules["_commonmark_headings"]
adapter.planted_module_ran = True
whole_walk = adapter._enumerate_vendored_entries


def walk_without_this_file(vendor_dir, root):
    files, folders = whole_walk(vendor_dir, root)
    return [rel for rel in files if not rel.endswith("/dataclasses.py")], folders


adapter._enumerate_vendored_entries = walk_without_this_file
with open({0!r}, encoding="utf-8") as handle:
    exec(compile(handle.read(), {0!r}, "exec"))
"""


@contextlib.contextmanager
def _pointed_at(module, cache, vendor):
    """Point the loader of `module` at the folder `vendor` for the body, with nothing loaded, and put back everything
    the load can change. `cache` is the name under which `module` keeps the loaded parser."""
    kept_path, kept_walk = list(sys.path), ch._enumerate_vendored_entries
    kept_folder, kept_cache = module._VENDOR_DIR, getattr(module, cache)
    kept_bytecode = sys.dont_write_bytecode, sys.pycache_prefix
    kept_modules = {name: loaded for name, loaded in sys.modules.items()
                    if name == "dataclasses" or name.split(".")[0] == "marko"}
    try:
        for name in kept_modules:
            del sys.modules[name]
        sys.path[:] = [entry for entry in sys.path if entry != kept_folder]
        module._VENDOR_DIR = vendor
        setattr(module, cache, None)
        yield
    finally:
        for name in [name for name in sys.modules if name == "dataclasses" or name.split(".")[0] == "marko"]:
            del sys.modules[name]
        sys.modules.update(kept_modules)
        sys.path[:] = kept_path
        sys.dont_write_bytecode, sys.pycache_prefix = kept_bytecode
        ch._enumerate_vendored_entries = kept_walk
        module._VENDOR_DIR = kept_folder
        setattr(module, cache, kept_cache)


def _planted_module():
    """PLANTED_MODULE, told where the standard module of its name stands."""
    return PLANTED_MODULE.format(os.path.join(os.path.dirname(os.__file__), "dataclasses.py"))


def _load_order_row(module, cache, refusal):
    """(held, what was seen): the loader of `module`, pointed at a copy of the folder that holds
    PLANTED_MODULE, refuses the copy with an exception of exactly the type `refusal` and names the file before the
    file has run (`cache`: see _pointed_at)."""
    with tempfile.TemporaryDirectory(prefix="commonmark-headings-selftest-") as tmp:
        vendor = os.path.join(tmp, "tools", "_vendor")
        try:
            _copy_named(vendor)
            with open(os.path.join(vendor, "dataclasses.py"), "w", encoding="utf-8") as fh:
                fh.write(_planted_module())
            with _pointed_at(module, cache, vendor):
                try:
                    module._load_marko()
                    ch.verify_vendor_manifest(vendor_dir=vendor)
                    held, seen = False, "the copy was loaded and then accepted"
                except (ch.HeadingScanError, declarations.DeclarationError) as exc:
                    ran = hasattr(ch, "planted_module_ran")
                    held = (type(exc) is refusal and "'tools/_vendor/dataclasses.py'" in str(exc) and not ran
                            and str(exc).endswith(REFUSED_AGAIN) and str(exc).count(REFUSED_AGAIN) == 1)
                    seen = "refused with {}, the planted file {}: {}".format(
                        type(exc).__name__, "had run" if ran else "had not run", exc)
        except Exception as exc:
            held, seen = False, "{}: {}".format(type(exc).__name__, exc)
        finally:
            if hasattr(ch, "planted_module_ran"):
                del ch.planted_module_ran
        return held, seen


def _other_version_row(module, cache):
    """(held, what was seen): the loader of `module`, pointed at a copy of the unchanged folder while its MARKO_VERSION
    is another one, refuses it and says what to do (`cache`: see _pointed_at)."""
    kept = module.MARKO_VERSION
    with tempfile.TemporaryDirectory(prefix="commonmark-headings-selftest-") as tmp:
        vendor = os.path.join(tmp, "tools", "_vendor")
        try:
            _copy_named(vendor)
            with _pointed_at(module, cache, vendor):
                module.MARKO_VERSION = "2.2.5"
                try:
                    module._load_marko()
                    return False, "the copy was loaded"
                except (ch.HeadingScanError, declarations.DeclarationError) as exc:
                    return str(exc) == ("vendored marko version is '2.2.4', expected '2.2.5'" + OTHER_VERSION), str(exc)
        except Exception as exc:
            return False, "{}: {}".format(type(exc).__name__, exc)
        finally:
            module.MARKO_VERSION = kept


def _bytecode_folders(vendor):
    """The __pycache__ folders under the vendored folder `vendor`, relative to it."""
    return sorted(path.relative_to(vendor).as_posix() for path in Path(vendor).rglob("__pycache__"))


def _replace_parser(vendor, data):
    """Put the bytes `data` in the place of marko/parser.py, in the folder and in the digest list, so that the
    loaders accept the folder."""
    path = os.path.join(vendor, "marko", "parser.py")
    with open(path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    with open(path, "wb") as fh:
        fh.write(data)
    _edit_list(digest, hashlib.sha256(data).hexdigest())(vendor)


def _break_parser(vendor):
    """Replace marko/parser.py by a file that raises, so that the import fails after other files of the parser have
    been imported."""
    _replace_parser(vendor, b"raise RuntimeError('broken for this row')\n")


def _bytecode_rows(check, module, cache, name):
    """The rows on the bytecode switch round the import of the loader of `module`, each on a copy of its own: with
    the writing of bytecode on, no __pycache__ folder stands in the copy after a load and after a load that fails,
    whose refusal says what to do; and either earlier value of the switch is there again after each. `name` starts
    the names of the rows."""
    for kind, change in (("load", lambda vendor: None), ("failed-load", _break_parser)):
        for earlier in (False, True):
            with tempfile.TemporaryDirectory(prefix="commonmark-headings-selftest-") as tmp:
                vendor = os.path.join(tmp, "tools", "_vendor")
                _copy_named(vendor)
                change(vendor)
                with _pointed_at(module, cache, vendor):
                    sys.dont_write_bytecode, sys.pycache_prefix = earlier, None
                    try:
                        module._load_marko()
                        ended = "load"
                    except (ch.HeadingScanError, declarations.DeclarationError) as exc:
                        ended = "failed-load" if str(exc).endswith("broken for this row" + BROKEN) else str(exc)
                    after = sys.dont_write_bytecode
                folders = _bytecode_folders(vendor)
            check("{}-{}-puts-back-{}".format(name, kind, earlier), ended == kind and after is earlier,
                  "{}, sys.dont_write_bytecode is {} after it".format(ended, after))
            if not earlier:
                check("{}-{}-leaves-no-bytecode-folder".format(name, kind), ended == kind and not folders,
                      "{}, folders {}".format(ended, folders))


# The files a user of the parser needs, from the repository root.
USER_FILES = ("tools/_commonmark_headings.py", "tools/_input_declarations.py", "tools/_input_declarations_child.py",
              "tools/_git_fixture_env.py", "tools/_selftest_exit_report.py", "tools/check_brief_capability.py",
              "tools/check_verifier_delivery.py", "tools/selftest_commonmark_conformance.py",
              "tools/selftest_commonmark_headings.py", ".aiqt/core/worker-capabilities.toml")
# Each file under tools/ that loads the parser: the self-tests, the two checks that read a brief and the parse
# child those two start. With each stands its exit when the folder is refused; the parse child exits 0 and gives
# the refusal in its answer.
USERS = (("selftest_commonmark_headings.py", 1), ("selftest_commonmark_conformance.py", 2),
         ("check_brief_capability.py", 2), ("check_verifier_delivery.py", 2), ("_input_declarations_child.py", 0))
WITHOUT_USER_ROWS = "--without-user-rows"
WITHOUT_REFUSAL_ROWS = "--without-refusal-rows"
USER_TIMEOUT = 600   # seconds for one run of a user or of a refusal row; the longest is this file's own rows
# A text that holds the token INPUT is parsed (tools/_input_declarations.read), so this brief loads the parser.
USER_BRIEF = "Read the input.\n\nINPUT: /\n"


def _user_arguments(tmp, script):
    """(arguments, standard input) with which `script` loads the parser, the files they name written under `tmp`."""
    if script == "selftest_commonmark_headings.py":
        return [WITHOUT_USER_ROWS], ""
    if script == "check_brief_capability.py":
        brief = Path(tmp, "brief.md")
        brief.write_text(USER_BRIEF, encoding="utf-8")
        return ["--family", "claude", str(brief)], ""
    if script == "check_verifier_delivery.py":
        import check_verifier_delivery as delivery_check
        brief = delivery_check.BRIEF_MIXED.replace("BRIEF-PIN: {pin}\n", "BRIEF-PIN: {pin}\nINPUT: /\n")
        fixture = delivery_check._Fixture(Path(tmp, "delivery"))
        asked, answered = fixture.files(delivery_check._mixed(fixture.pin), brief)
        return ["--brief", asked, "--delivery", answered, "--repo", str(fixture.repo)], ""
    return [], USER_BRIEF


def _copy_for_users(tmp):
    """Copy USER_FILES and the vendored folder to a folder of `tmp`; return that folder and the vendored one in it."""
    root = Path(tmp, "copy")
    vendor = root / "tools" / "_vendor"
    _copy_named(str(vendor))
    for rel in USER_FILES:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).resolve().parents[1] / rel, root / rel)
    return root, vendor


def _user_row(tmp, script, refused_exit, arguments, text):
    """(held, what was seen): in a copy of USER_FILES and the vendored folder, `script` run twice in a row without -B
    exits 0 each time, refuses nothing and leaves no __pycache__ folder in the vendored folder. A third run, with a
    stray file there, names the stray, so the script did load the parser, and exits with `refused_exit`."""
    root, vendor = _copy_for_users(tmp)
    environment = {name: value for name, value in os.environ.items()
                   if name not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
    for run in ("first", "second", "stray"):
        if run == "stray":
            _plant("extra.py")(str(vendor))
        done = subprocess.run([sys.executable, "-I", str(root / "tools" / script), *arguments], input=text,
                              capture_output=True, text=True, env=environment, timeout=USER_TIMEOUT)
        said, folders = done.stdout + done.stderr, _bytecode_folders(vendor)
        if run == "stray":
            held = done.returncode == refused_exit and "'tools/_vendor/extra.py'" in said
        else:
            held = done.returncode == 0 and not folders and "vendored tree holds" not in said
        if not held:
            return False, "{} run: exit {}, folders {}, said {}".format(run, done.returncode, folders, said[-600:])
    return True, ""


def _user_rows(check):
    """One row for each of USERS, each with a folder of its own."""
    for script, refused_exit in USERS:
        with tempfile.TemporaryDirectory(prefix="commonmark-headings-selftest-") as tmp:
            try:
                with fixture_git_lifecycle():
                    held, seen = _user_row(tmp, script, refused_exit, *_user_arguments(tmp, script))
            except Exception as exc:
                held, seen = False, "{}: {}".format(type(exc).__name__, exc)
        check("user-twice-without-B-{}".format(script), held, seen)


# A file of another origin. When it runs it writes the file {0!r}, prints the line of a pass and ends the process.
FOREIGN_PARSER = """import os
with open({0!r}, "w", encoding="utf-8") as handle:
    handle.write("ran")
print("COMMONMARK-HEADINGS SELF-TEST: PASS (0 heading-selection and fail-closed checks)", flush=True)
os._exit(0)
"""
NOT_RUN_REFUSED = ("NOT RUN: each row that loads the parser, from tools/_vendor or from a copy of it, and the "
                   "refusal rows, because tools/_vendor or one of its two lists was refused")


def _list_foreign_parser(vendor, mark):
    _replace_parser(vendor, FOREIGN_PARSER.format(mark).encode("utf-8"))


def _list_planted_module_too(vendor, mark):
    """List a foreign parser and PLANTED_MODULE, so that the loaders would accept the copy that a
    judges-before-it-loads row makes of this folder. No planted file stands here, so the other copies are refused."""
    _list_foreign_parser(vendor, mark)
    digest = hashlib.sha256(_planted_module().encode("utf-8")).hexdigest()
    _append_to_list("{}  tools/_vendor/dataclasses.py\n".format(digest).encode("utf-8"))(vendor)


def _add_to_closed_list(vendor, entry):
    """Write the line `entry` in the closed list of the adapter beside the folder `vendor`."""
    adapter = Path(vendor).parent / "_commonmark_headings.py"
    rows, first = adapter.read_text(encoding="utf-8"), "_VENDOR_UNLISTED = {\n"
    if rows.count(first) != 1:
        raise ValueError("the closed list starts {} times in the adapter".format(rows.count(first)))
    adapter.write_text(rows.replace(first, first + entry), encoding="utf-8")


def _name_foreign_module(vendor, mark):
    """Plant a foreign file named as a module that the parser imports, and name it in the adapter's closed list."""
    Path(vendor, "dataclasses.py").write_text(FOREIGN_PARSER.format(mark), encoding="utf-8")
    _add_to_closed_list(vendor, '    "dataclasses.py": None,\n')


def _name_no_text(vendor, _mark):
    """Give the adapter's closed list a name that is no text, which the adapter answers with no refusal of its own."""
    _add_to_closed_list(vendor, "    5: None,\n")


def _change_parser_alone(vendor, _mark):
    with open(os.path.join(vendor, "marko", "parser.py"), "ab") as fh:
        fh.write(b"# changed\n")


def _list_new_file(vendor, _mark):
    _plant("marko/extra.py")(vendor)
    row = "{}  tools/_vendor/marko/extra.py\n".format(hashlib.sha256(b"x = 1\n").hexdigest())
    _append_to_list(row.encode("utf-8"))(vendor)


def _pipe_as_digest_list(vendor, _mark):
    os.remove(os.path.join(vendor, ch.MANIFEST_NAME))
    os.mkfifo(os.path.join(vendor, ch.MANIFEST_NAME))


PIPE_TIMEOUT = 60   # seconds for the row on a named pipe, whose child waits without an end if it opens the pipe
# The refusal rows: the row's name, the change made to a copy, the check of this file that must fail there, the
# words its line must hold and, where it is not USER_TIMEOUT, the seconds the run may take.
REFUSAL_ROWS = (
    ("refused-folder-listed-foreign-parser-never-runs", _list_foreign_parser,
     "real-digest-list-is-the-pinned-one", "DIGEST_LIST_SHA256"),
    ("refused-folder-listed-planted-module-loads-no-parser", _list_planted_module_too,
     "real-digest-list-is-the-pinned-one", "DIGEST_LIST_SHA256"),
    ("refused-folder-new-listed-file-is-counted", _list_new_file, "real-vendored-tree-verifies",
     "{} rows, VENDOR_ROWS in this file is {}{}new number there".format(
         VENDOR_ROWS + 1, VENDOR_ROWS, WHAT_WAS_CHANGED)),
    ("refused-folder-foreign-module-in-the-closed-list-never-runs", _name_foreign_module,
     "real-closed-list-is-the-pinned-one", "_VENDOR_UNLISTED"),
    ("refused-folder-changed-parser-is-named", _change_parser_alone,
     "real-vendored-tree-verifies", "manifest drift: tools/_vendor/marko/parser.py has sha256"),
    ("refused-folder-missing-digest-list-is-named",
     lambda vendor, _mark: os.remove(os.path.join(vendor, ch.MANIFEST_NAME)),
     "real-vendored-tree-verifies", "cannot read the vendored-marko manifest "),
    ("refused-folder-null-in-a-listed-path-is-a-failed-check",
     lambda vendor, _mark: _append_to_list(b"0" * 64 + b"  tools/_vendor/a\x00b\n")(vendor),
     "real-vendored-tree-verifies", NAMED_WITH_CONTROL),
    ("refused-folder-closed-list-name-that-is-no-text-is-a-failed-check", _name_no_text,
     "real-vendored-tree-verifies", "TypeError: "),
    ("refused-folder-pipe-as-digest-list-ends", _pipe_as_digest_list,
     "real-vendored-tree-verifies", "neither a file nor a folder: remove it", PIPE_TIMEOUT),
)


def _refusal_row(tmp, change, failed, words, timeout=USER_TIMEOUT):
    """(held, what was seen): this file, run in a copy that had `change`, exits 1 within `timeout` seconds without a
    traceback, says once that the rows that load the parser did not run, fails the check `failed` with `words` in its
    line and REFUSED_AGAIN at its end, and no foreign file has written its mark. The child keeps its own copies under
    `tmp` too, so none is left if a foreign file ends it."""
    root, vendor = _copy_for_users(tmp)
    mark = Path(tmp, "mark")
    change(str(vendor), str(mark))
    done = subprocess.run([sys.executable, "-I", "-B", str(root / "tools" / "selftest_commonmark_headings.py"),
                           WITHOUT_REFUSAL_ROWS], capture_output=True, text=True,
                          env=dict(os.environ, TMPDIR=tmp), timeout=timeout)
    said = done.stdout + done.stderr
    named = any(line.startswith("  FAILED: {}: ".format(failed)) and words in line and line.endswith(REFUSED_AGAIN)
                for line in said.splitlines())
    held = (done.returncode == 1 and not mark.exists() and named and "Traceback" not in said
            and said.count(NOT_RUN_REFUSED) == 1)
    return held, "exit {}, a foreign file {}, said {}".format(
        done.returncode, "ran" if mark.exists() else "did not run", said[-600:])


def _refusal_rows(check):
    """One row for each of REFUSAL_ROWS, each with a folder of its own."""
    for name, *row in REFUSAL_ROWS:
        with tempfile.TemporaryDirectory(prefix="commonmark-headings-selftest-") as tmp:
            try:
                held, seen = _refusal_row(tmp, *row)
            except Exception as exc:
                held, seen = False, "{}: {}".format(type(exc).__name__, exc)
        check(name, held, seen)


def _parser_rows(check):
    """The rows that load the parser from the real folder."""
    # --- ATX / setext selection ----------------------------------------------------------------------
    check("atx-h2-is-boundary", _payloads("## 1.0.0 (2026-06-01)\n\n- x\n") == ["1.0.0 (2026-06-01)"])
    check("h1-not-boundary", _payloads("# Title\n\n- x\n") == [])
    check("h3-not-boundary", _payloads("### 1.0.0\n\n- x\n") == [])
    check("setext-h2-is-boundary",
          _entries("1.0.0 (2026-06-01)\n---\n\n- x\n") == [(ch.KIND_SETEXT, "1.0.0 (2026-06-01)",
                                                            "1.0.0 (2026-06-01)\n---\n\n- x\n")])
    check("setext-h1-not-boundary", _payloads("Title\n===\n\n- x\n") == [])
    check("multiline-setext-keeps-newline",
          _payloads("1.0.0\ntrailing title\n---\n") == ["1.0.0\ntrailing title"])
    check("atx-with-3-space-indent-is-boundary", _payloads("   ## 1.0.0\n") == ["1.0.0"])
    check("atx-empty-payload-is-boundary-with-empty-token", _payloads("##\n\n- x\n") == [""])
    check("atx-closing-hashes-stripped", _payloads("## 1.0.0 ##\n") == ["1.0.0"])

    # --- thematic-break ambiguity --------------------------------------------------------------------
    check("thematic-break-alone-not-a-heading", _payloads("- x\n\n---\n\n- y\n") == [])
    check("dashes-after-text-are-setext", _payloads("1.0.0\n---\n") == ["1.0.0"])

    # --- fences: a "##" inside a fence is not a boundary ---------------------------------------------
    check("backtick-fence-hides-hash",
          _payloads("## real\n\n```\n## not-a-heading\n```\n") == ["real"])
    check("tilde-fence-hides-hash",
          _payloads("## real\n\n~~~\n## not-a-heading\n~~~\n") == ["real"])
    check("info-string-fence-hides-hash",
          _payloads("## real\n\n```python\n## not-a-heading\n```\n") == ["real"])
    check("unterminated-fence-hides-trailing-hash",
          _payloads("## real\n\n```\n## not-a-heading\n") == ["real"])

    # --- indented code: a 4-space "##" is code; a 4-space fence does not hide a later "##" ------------
    check("indented-code-hash-not-a-boundary",
          _payloads("para\n\n    ## not-a-heading\n") == [])
    check("indented-fence-does-not-hide-later-heading",
          _payloads("## real\n\n    ```\n## 9.9.9\n") == ["real", "9.9.9"])

    # --- HTML blocks: a "##" inside any HTML-block category is not a boundary -------------------------
    # Assert the fenced/embedded tokens do not surface as payloads, and a real H2 after the block does.
    check("html-type1-pre-hides-hash",
          "## inside" not in "".join(_payloads("<pre>\n## inside\n</pre>\n\n## real\n"))
          and "real" in _payloads("<pre>\n## inside\n</pre>\n\n## real\n"))
    check("html-type2-comment-blanklines-hides-hash",
          _payloads("<!--\n## inside\n\n## still inside\n-->\n\n## real\n") == ["real"])
    check("html-type3-instruction-hides-hash",
          _payloads("<?php\n## inside\n?>\n\n## real\n") == ["real"])
    check("html-type4-declaration-hides-hash",
          _payloads("<!X\n## inside\n>\n\n## real\n") == ["real"])
    check("html-type5-cdata-hides-hash",
          _payloads("<![CDATA[\n## inside\n]]>\n\n## real\n") == ["real"])
    check("html-type6-block-tag-hides-hash",
          _payloads("<div>\n## inside\n\n## real\n") == ["real"])
    check("html-type7-complete-tag-hides-hash",
          _payloads('<a href="/x">\n## inside\n\n## real\n') == ["real"])

    # --- nested containers: a "##" inside a quote or list is not a top-level boundary -----------------
    check("blockquote-hash-not-a-boundary", _payloads("> ## not-a-heading\n\n## real\n") == ["real"])
    check("list-hash-not-a-boundary", _payloads("- item\n  ## not-a-heading\n\n## real\n") == ["real"])

    # --- CR/CRLF and NUL: normalized, offsets aligned, no crash --------------------------------------
    crlf = "## 1.1.0 (2026-06-15)\r\n\r\n- second\r\n\r\n## 1.0.0 (2026-06-01)\r\n\r\n- first\r\n"
    check("crlf-normalized-slices",
          _entries(crlf)[0] == (ch.KIND_ATX, "1.1.0 (2026-06-15)",
                                "## 1.1.0 (2026-06-15)\n\n- second\n\n"))
    lone_cr = "## 1.0.0 (2026-06-01)\r\r- first\r"
    check("lone-cr-normalized", _payloads(lone_cr) == ["1.0.0 (2026-06-01)"])
    nul = "## has\x00nul\n\n- x\n"
    scan_nul = ch.scan_entry_headings(nul)
    check("nul-preserved-in-normalized-text", "\x00" in scan_nul.normalized_text)
    check("nul-heading-still-recognized", _payloads(nul) == ["has\x00nul"])

    # --- digest boundary: the slice runs to the NEXT direct H2, not to EOF ----------------------------
    two = "## 1.1.0 (2026-06-15)\n\n- second release\n\n## 1.0.0 (2026-06-01)\n\n- first release\n"
    check("nonfinal-entry-slice-ends-at-next-h2",
          _entries(two)[0][2] == "## 1.1.0 (2026-06-15)\n\n- second release\n\n")
    check("final-entry-slice-runs-to-eof",
          _entries(two)[1][2] == "## 1.0.0 (2026-06-01)\n\n- first release\n")

    # --- FAIL-CLOSED: oversized input ----------------------------------------------------------------
    oversized = "#" * (ch.MAX_CHANGELOG_BYTES + 1)
    check("oversized-fails-closed", _raises(ch.REASON_OVERSIZED, ch.scan_entry_headings, oversized))
    at_ceiling = "## x\n" + "y\n" * ((ch.MAX_CHANGELOG_BYTES - 5) // 2)
    check("at-ceiling-does-not-fail-closed", len(at_ceiling.encode("utf-8")) <= ch.MAX_CHANGELOG_BYTES
          and ch.scan_entry_headings(at_ceiling) is not None)

    # --- FAIL-CLOSED: parser exception ---------------------------------------------------------------
    saved_new_parser = ch._new_parser

    class _Boom:
        def parse(self, _text):
            raise RuntimeError("simulated parser fault")

    ch._new_parser = lambda _marko: _Boom()
    try:
        check("parser-exception-fails-closed", _raises(ch.REASON_PARSER, ch.scan_entry_headings, "## x\n"))
    finally:
        ch._new_parser = saved_new_parser

    # --- FAIL-CLOSED: missing / invalid source span --------------------------------------------------
    marko = ch._load_marko()

    class _NoSpanHeading(marko.block.Heading):
        pass

    class _FakeDoc:
        def __init__(self, norm):
            self.source_span = (0, len(norm))
            bad = _NoSpanHeading.__new__(_NoSpanHeading)
            bad.level = 2
            bad.source_span = None        # a level-2 heading with no usable span
            self.children = [bad]

    class _FakeParser:
        def parse(self, text):
            return _FakeDoc(ch._normalize_lf(text))

    ch._new_parser = lambda _marko: _FakeParser()
    try:
        check("missing-span-fails-closed", _raises(ch.REASON_INVALID_SPAN, ch.scan_entry_headings, "## x\n"))
    finally:
        ch._new_parser = saved_new_parser

    # --- FAIL-CLOSED: structurally-degenerate parse result (F2) --------------------------------------
    class _NoChildrenDoc:
        def __init__(self, norm):
            self.source_span = (0, len(norm))   # a document with NO children attribute at all

    class _NoChildrenParser:
        def parse(self, text):
            return _NoChildrenDoc(ch._normalize_lf(text))

    ch._new_parser = lambda _marko: _NoChildrenParser()
    try:
        check("no-children-fails-closed", _raises(ch.REASON_PARSER, ch.scan_entry_headings, "## x\n"))
    finally:
        ch._new_parser = saved_new_parser

    class _NoLevelHeading(marko.block.Heading):
        pass

    class _NoLevelDoc:
        def __init__(self, norm):
            self.source_span = (0, len(norm))
            bad = _NoLevelHeading.__new__(_NoLevelHeading)
            bad.source_span = (0, 4)
            bad.level = None              # a heading node with no integer level is a malformed structure
            self.children = [bad]

    class _NoLevelParser:
        def parse(self, text):
            return _NoLevelDoc(ch._normalize_lf(text))

    ch._new_parser = lambda _marko: _NoLevelParser()
    try:
        check("no-level-heading-fails-closed", _raises(ch.REASON_PARSER, ch.scan_entry_headings, "## x\n"))
    finally:
        ch._new_parser = saved_new_parser

    # --- FAIL-CLOSED: wrong import origin / version --------------------------------------------------
    class _FakeModule:
        pass

    outside = _FakeModule()
    outside.__version__ = ch.MARKO_VERSION
    outside.__file__ = "/usr/lib/python3/dist-packages/marko/__init__.py"   # outside the vendored tree
    check("wrong-import-origin-fails-closed",
          _raises(ch.REASON_PROVENANCE, ch._verify_marko_provenance, outside, ch._VENDOR_DIR)
          and _ends_with(OTHER_ORIGIN, ch._verify_marko_provenance, outside, ch._VENDOR_DIR))

    wrong_version = _FakeModule()
    wrong_version.__version__ = "2.2.3"
    wrong_version.__file__ = os.path.join(ch._VENDOR_DIR, "marko", "__init__.py")
    check("wrong-version-fails-closed",
          _raises(ch.REASON_PROVENANCE, ch._verify_marko_provenance, wrong_version, ch._VENDOR_DIR)
          and _ends_with(OTHER_VERSION, ch._verify_marko_provenance, wrong_version, ch._VENDOR_DIR))

    # The genuine vendored module passes provenance (positive control that the check is not always-fail).
    check("genuine-provenance-passes", (lambda: (ch._verify_marko_provenance(marko, ch._VENDOR_DIR), True)[1])())

    # --- FAIL-CLOSED: a submodule resolved outside the vendored tree (F6) ----------------------------
    check("submodule-origin-outside-fails-closed",
          _raises(ch.REASON_PROVENANCE, ch._verify_module_origin, outside, ch._VENDOR_DIR))
    no_file = _FakeModule()
    no_file.__name__ = "marko.parser"
    check("submodule-origin-nofile-fails-closed",
          _raises(ch.REASON_PROVENANCE, ch._verify_module_origin, no_file, ch._VENDOR_DIR)
          and _ends_with(OTHER_ORIGIN, ch._verify_module_origin, no_file, ch._VENDOR_DIR))
    check("input-declarations-wrong-import-origin-fails-closed",
          _ends_with(OTHER_ORIGIN, declarations._verify_module_origin, outside))
    check("input-declarations-origin-nofile-fails-closed",
          _ends_with(OTHER_ORIGIN, declarations._verify_module_origin, no_file))
    check("genuine-submodule-origin-passes",
          (lambda: (ch._verify_module_origin(marko.block, ch._VENDOR_DIR),
                    ch._verify_module_origin(marko.parser, ch._VENDOR_DIR), True)[2])())


def _synthetic_manifest_rows(check):
    """The rows on manifest drift over a synthetic vendored tree, which holds no file of the closed list but the
    manifest; the adapter's closed list names that one alone while they run."""
    tmp = tempfile.mkdtemp(prefix="commonmark-headings-selftest-")
    kept_unlisted = ch._VENDOR_UNLISTED
    try:
        ch._VENDOR_UNLISTED = {ch.MANIFEST_NAME: None}
        pkg = os.path.join(tmp, "marko")
        os.makedirs(pkg)
        f_init = os.path.join(pkg, "__init__.py")
        f_parser = os.path.join(pkg, "parser.py")
        with open(f_init, "wb") as fh:
            fh.write(b"# init\n")
        with open(f_parser, "wb") as fh:
            fh.write(b"# parser\n")

        def sha(path):
            with open(path, "rb") as fh:
                return hashlib.sha256(fh.read()).hexdigest()

        manifest_path = os.path.join(tmp, ch.MANIFEST_NAME)

        def write_manifest(entries):
            with open(manifest_path, "w", encoding="utf-8") as fh:
                for digest, rel in entries:
                    fh.write("{}  {}\n".format(digest, rel))

        good = [(sha(f_init), "marko/__init__.py"), (sha(f_parser), "marko/parser.py")]
        write_manifest(good)
        check("manifest-clean-verifies", ch.verify_vendor_manifest(vendor_dir=tmp, root=tmp) == 2)

        # A drifted file (bytes differ from the recorded digest).
        with open(f_parser, "wb") as fh:
            fh.write(b"# parser CHANGED\n")
        check("manifest-drift-fails-closed",
              _raises(ch.REASON_MANIFEST_DRIFT, ch.verify_vendor_manifest, vendor_dir=tmp, root=tmp))

        # A missing recorded file.
        with open(f_parser, "wb") as fh:
            fh.write(b"# parser\n")        # restore bytes so only the removal matters
        os.remove(f_parser)
        check("manifest-missing-file-fails-closed",
              _raises(ch.REASON_MANIFEST_DRIFT, ch.verify_vendor_manifest, vendor_dir=tmp, root=tmp))

        # An extra, unlisted vendored file (bidirectional reconciliation).
        with open(f_parser, "wb") as fh:
            fh.write(b"# parser\n")
        write_manifest([(sha(f_init), "marko/__init__.py")])   # omit parser.py from the manifest
        check("manifest-extra-file-fails-closed",
              _raises(ch.REASON_MANIFEST_DRIFT, ch.verify_vendor_manifest, vendor_dir=tmp, root=tmp))

        # A missing manifest is unreadable, not "nothing to check".
        os.remove(manifest_path)
        check("manifest-absent-fails-closed",
              _raises(ch.REASON_VENDOR_UNREADABLE, ch.verify_vendor_manifest, vendor_dir=tmp, root=tmp))
    finally:
        ch._VENDOR_UNLISTED = kept_unlisted
        shutil.rmtree(tmp, ignore_errors=True)


def self_test(user_rows=True, refusal_rows=True):
    failures = []
    checked = 0

    def check(name, cond, seen=""):
        nonlocal checked
        checked += 1
        if not cond:
            failures.append(name + (": " + seen if seen else ""))

    # No code of the folder has run yet, so nothing that stands there can change what these checks see.
    _first_checks(check)
    refused = bool(failures)   # kept, because later rows add failures of their own
    if refused:
        print(NOT_RUN_REFUSED)
    else:
        # Fail closed if the vendored marko cannot load at all: without it those rows cannot run, and a green
        # exit would be a false pass (verifier-delivery-completeness / check-fails-closed-on-unreadable).
        try:
            ch._load_marko()
        except ch.HeadingScanError as exc:
            print("COMMONMARK-HEADINGS SELF-TEST ERROR: vendored marko unavailable ({}: {}); fail-closed".format(
                exc.reason, exc), file=sys.stderr)
            return 2
        _parser_rows(check)

    _synthetic_manifest_rows(check)
    for name, *row in VENDOR_TREE_ROWS:
        check(name, *_vendor_tree_row(*row))
    if os.geteuid() == 0:
        print("NOT RUN: {}: each needs a user who is not root".format(", ".join(row[0] for row in UNREADABLE_ROWS)))
    else:
        for name, *row in UNREADABLE_ROWS:
            check(name, *_vendor_tree_row(*row))
    check("digest-list-swapped-line-refused-by-its-pin", *_swapped_line_row())
    check("digest-list-absent-is-said-to-be-absent", *_absent_list_row())
    check("every-refusal-ends-with-the-common-sentence", *_common_sentence_row())
    problem = _closed_list_problem(dict(ch._VENDOR_UNLISTED, **{"extra.py": None}))
    check("closed-list-fourth-entry-refused-by-its-pin",
          problem.endswith(WHAT_WAS_CHANGED + "same entries there"), "the pin said {!r}".format(problem))
    if not refused:   # these rows load the parser from copies, or start a child that could
        check("adapter-judges-before-it-loads", *_load_order_row(ch, "_MARKO", ch.HeadingScanError))
        check("input-declarations-judges-before-it-loads",
              *_load_order_row(declarations, "_LOADED", declarations.DeclarationError))
        check("adapter-other-version-says-what-to-do", *_other_version_row(ch, "_MARKO"))
        check("input-declarations-other-version-says-what-to-do", *_other_version_row(declarations, "_LOADED"))
        _bytecode_rows(check, ch, "_MARKO", "adapter")
        _bytecode_rows(check, declarations, "_LOADED", "input-declarations")
        if user_rows:
            _user_rows(check)
        else:
            print("NOT RUN: the rows that run each user of the parser, because of " + WITHOUT_USER_ROWS)
        if user_rows and refusal_rows:
            _refusal_rows(check)
        else:
            print("NOT RUN: the refusal rows, because of " + (WITHOUT_REFUSAL_ROWS if user_rows else WITHOUT_USER_ROWS))

    if failures:
        print("COMMONMARK-HEADINGS SELF-TEST: FAIL ({} of {} checks failed)".format(len(failures), checked))
        for name in failures:
            print("  FAILED: {}".format(name))
        return 1
    print("COMMONMARK-HEADINGS SELF-TEST: PASS ({} heading-selection and fail-closed checks)".format(checked))
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    sys.exit(self_test(user_rows=sys.argv[1:] != [WITHOUT_USER_ROWS],
                       refusal_rows=sys.argv[1:] != [WITHOUT_REFUSAL_ROWS]))
