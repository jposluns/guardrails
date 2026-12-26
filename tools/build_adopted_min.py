#!/usr/bin/env python3
"""Build a minimal project that has adopted the pack, in one of two forms, for this repository's own tests, and
check that it follows the generators.

The project is invented. Its two forms are two configurations of a project, each built by name:

  own-copy      the project keeps its own copy of the rules: CLAUDE.md, .claude/rules/, .claude/RULES-INDEX.md and
                packing-list.txt
  plugins-only  the project holds CLAUDE.md and packing-list.txt and no .claude/ folder: its rules come from the
                plugins alone

Neither stands for the other. No generated file of the project is tracked a second time: this tool renders it on
demand with the functions that write the repository's own copies. Tracked under tests/fixtures/adopted-min/ are the
hand-written sources (source/), the steps for a person (README.md) and the record this tool writes
(project.sha256): one line for each file of each form, its SHA-256, its form and its path.

  build_adopted_min.py                                write the record of both forms from a fresh build
  build_adopted_min.py --check                        compare a fresh build of both forms with the record, and with
                                                      the repository's own copies
  build_adopted_min.py --form FORM --out DIR          build that form into DIR, a new folder outside this repository
  build_adopted_min.py --check --form FORM --out DIR  compare the project in DIR with a fresh build of that form, in
                                                      both directions, and judge this repository's files too
  build_adopted_min.py --self-test                    run every row of the self-test over synthetic trees

--form and --out go together: one without the other, an option given twice, a word that is no form and an unknown
option each end with exit 2 before anything is read or written.

Where each file of the project comes from (FORMS below is the one table of what belongs to which form):

  .claude/rules/aiqt/, security/  own-copy: gen_rules.load_corpus, read_rule_source and full_body, over
                                  .aiqt/core/rules/
  .claude/RULES-INDEX.md          own-copy: gen_claude.render_indexdoc over the same rules
  .claude/rules/README.md         own-copy: a byte copy of the repository's file of that name, which ships with the
                                  rule tree
  CLAUDE.md                       own-copy: source/own-copy/CLAUDE.md.in, its marked block filled by
                                  gen_claude.replace_block with gen_claude.render_pointer
                                  plugins-only: a byte copy of source/plugins-only/CLAUDE.md.in
  packing-list.txt                both: a byte copy of source/packing-list.txt

Why the plugins-only form has a CLAUDE.md source of its own, with no block: gen_claude writes one block and has no
other form of it, and that block says that the rules are indexed in .claude/RULES-INDEX.md and load from
.claude/rules/. A project without these files would send its reader to nothing. That block, the word RULES-INDEX alone,
or any other mention of .claude/, in the source of a form without rules is refused with exit 2.

Exit 0 when nothing was found (or the project or the record was written), 1 when --check finds something, 2 when the
tool cannot evaluate. An error in this tool or in a generator it calls ends as 2. A failure to write the output itself
can end as another number, and that number is not 0.

What --check compares, with or without DIR, in this repository: the tracked folder holds exactly README.md, the record
and the source files named above, and no link; each rendered rule and the index equal the repository's own copies; the
generated blocks of the repository's CLAUDE.md are those of the own-copy CLAUDE.md, every block of the one and of the
other, by name and text; every other .md file under .claude/rules/ (external/ aside) is a finding; and so is a
generated target under .claude/ in .aiqt/gensrc.json that this tool neither takes nor leaves out by name. So a
generator that starts to write more into a rule, into the index or, as a block of its own, into CLAUDE.md is a finding
here once its output is regenerated. A generated block is what stands from its BEGIN mark to its END mark. A mark is an
HTML comment on one line, with the name of the block before the word BEGIN or END in capitals. A mark with no partner,
a pair with two different names and a mark with an empty name are exit 2.

With no DIR it also compares the record with the record of a fresh build, each form alone and named in the finding. A
line of the record that this tool does not write (no digest, an unknown form, a path named twice for one form) is no
finding: it is exit 2. With DIR it compares the files in DIR in place of the record, so a DIR that is right still
ends with 1 when this repository is not in order. The advice after the findings is for the place they are about: this
repository, DIR, or both. For a block or a target this tool does not know, it says that the tool or its source has to
change first, and it names no run. For any other finding about this repository it says to put the file right or to run
its generator, and that the tool or its source has to change if the generator changes nothing. The finding about a
file in the rule tree for which this tool knows no generator also says to move the file out if it is your own.

Where it writes: the record, or the new folder named by --out, and nowhere else. A link is never followed below the
tracked folder or below DIR: a link there is a finding, and the tool refuses to write through one. A folder that
somebody else changes while the tool writes it is not guarded.

What it does not see: a change of the steps in README.md, other than the name of the rule its second task uses; a
file mode; a file a session loads that is neither under .claude/rules/ nor a generated target under .claude/; a linked
folder added below .claude/rules/, whose files this check does not read (it passes here when its name does not end in
.md, while the instruction-size gate, tools/check_instruction_budget.py, follows it and counts its files); text a
generator writes into CLAUDE.md with no BEGIN and END mark around it, or with two marks that each run over more than
one line or hold the word in lower case; what a plugin (its start hooks included), a client or a folder above DIR
adds to a session, which in the plugins-only form is every rule there is; whether a session loads what this project
holds, and how much that is; and a DIR changed after its check. A checkout that rewrites line endings reads as a
change. A build that fails part way leaves a partial DIR, which --check reports.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: build_adopted_min.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import hashlib
import json
import os
import re
import stat
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import unknown_args_refused  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FOLDER_REL = "tests/fixtures/adopted-min"
RECORD = "project.sha256"
STEPS = "README.md"
LIST_SOURCE = "source/packing-list.txt"

OWN_COPY = "own-copy"
PLUGINS_ONLY = "plugins-only"
# What belongs to which form, and nowhere else. "claude" is the hand-written source of the form's CLAUDE.md.
# "rules" says whether the form keeps its own copy of the rules: the rule tree with its README.md, the rule index,
# and the generated block of CLAUDE.md that points to them. Every form holds packing-list.txt.
FORMS = {
    OWN_COPY: {"claude": "source/own-copy/CLAUDE.md.in", "rules": True},
    PLUGINS_ONLY: {"claude": "source/plugins-only/CLAUDE.md.in", "rules": False},
}
TRACKED = (STEPS, RECORD, *(shape["claude"] for shape in FORMS.values()), LIST_SOURCE)
# One line of the record is digest, form and path with this between them.
RECORD_GAP = "  "

RULES_REL = ".claude/rules"
RULES_README = ".claude/rules/README.md"
CLAUDE_REL = "CLAUDE.md"
LIST_REL = "packing-list.txt"
REGISTRY_REL = ".aiqt/gensrc.json"
# The rule the second task of README.md names. Only the own-copy form has that task. The rule must be in that
# project, and README.md must name it.
NAMED_RULE = "SECP-synthetic-fixture-data"
NAMED_RULE_REL = ".claude/rules/security/" + NAMED_RULE + ".md"
# The generated targets under .claude/ the own-copy form takes, and those no form takes, each with the reason.
TARGETS_TAKEN = (".claude/RULES-INDEX.md", ".claude/rules/aiqt/", ".claude/rules/security/")
TARGETS_LEFT_OUT = {
    ".claude/settings.json": "written in the authoring repository only, never shipped",
    ".claude/worker-pack.md": "put in front of a worker's brief by a dispatcher, not read by a session",
}
# A mark of a generated block: an HTML comment on one line that holds the word BEGIN or END. The words before it are
# the name of the block; _blocks refuses a mark that has none there.
BLOCK_MARK = re.compile(r"<!--((?:(?!-->)[^\n])*?)(?<![A-Za-z0-9])(BEGIN|END)(?![A-Za-z0-9])(?:(?!-->)[^\n])*-->")
# Said wherever a message sends a person to a generator.
MOVE_FIRST = ("Before you run a generator, move your own files out of the folders it writes: in write mode it may "
              "delete files there that it did not write.")
# Said after that, because some findings stay when every generator was run: for example a block that the source has too
# and whose new text a generator wrote, and a rule file of a new target.
NO_CHANGE = ("If its generator changes nothing, this tool or its source has to change. For a block of CLAUDE.md that "
             "source is {}/{}.".format(FOLDER_REL, FORMS[OWN_COPY]["claude"]))
# Said in the finding about a file in the rule tree for which this tool knows no generator.
OWN_FILE = "; if the file is your own, move it out of that tree"
# Said for a block or a target this tool does not know: no run of a generator or of this tool settles that.
UNKNOWN_FIRST = "a block or a target this tool does not know needs a change of the tool or of its source first."
USAGE = "build_adopted_min.py [--check] [--form {} --out DIR] | --self-test".format("|".join(FORMS))


class CannotEvaluate(Exception):
    """An input this tool cannot judge, or a write it refuses: exit 2."""


def _kind(path):
    """What stands at path itself, never what a link there names: absent, link, file, dir or other."""
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return "absent"
    if stat.S_ISLNK(mode):
        return "link"
    if stat.S_ISREG(mode):
        return "file"
    return "dir" if stat.S_ISDIR(mode) else "other"


def _read_plain(base, rel):
    """The bytes of the regular file rel under base; CannotEvaluate when it is absent, no regular file, or reached
    through a link."""
    parts = rel.split("/")
    for depth in range(1, len(parts) + 1):
        here = "/".join(parts[:depth])
        want = "file" if depth == len(parts) else "dir"
        kind = _kind(Path(base) / here)
        if kind != want:
            raise CannotEvaluate("{} is {}, not a {}".format(Path(base) / here, kind, want))
    descriptor = os.open(Path(base) / rel, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb") as handle:
        return handle.read()


def entries(folder):
    """{path: kind} for everything under folder, which must be a real directory. A link is named and not followed."""
    if _kind(folder) != "dir":
        raise CannotEvaluate("{} is {}, not a folder".format(folder, _kind(folder)))
    found = {}
    todo = [""]
    while todo:
        above = todo.pop()
        for name in sorted(os.listdir(Path(folder) / above)):
            rel = above + "/" + name if above else name
            found[rel] = _kind(Path(folder) / rel)
            if found[rel] == "dir":
                todo.append(rel)
    return found


def shape_findings(found, wanted):
    """One line for each path of wanted that found lacks or holds as something other than a file, and for each path
    of found that wanted does not account for."""
    folders = {"/".join(path.split("/")[:depth]) for path in wanted for depth in range(1, path.count("/") + 1)}
    findings = []
    for path in sorted(wanted):
        if path not in found:
            findings.append("missing: " + path)
    for path, kind in sorted(found.items()):
        want = "file" if path in wanted else "dir" if path in folders else None
        if want is None:
            findings.append("added: {} ({})".format(path, kind))
        elif kind != want:
            findings.append("changed: {} is a {}, not a {}".format(path, kind, want))
    return findings


def _generators():
    """The two generator modules. Imported here, so that a failure in one of them is this tool's exit 2."""
    import gen_claude
    import gen_rules
    return gen_rules, gen_claude


def build(root, form):
    """{path: bytes} for every file of the project in that form, rendered from the tree at root. Nothing is
    written."""
    gen_rules, gen_claude = _generators()
    folder = Path(root) / FOLDER_REL
    source_rel = FORMS[form]["claude"]
    claude = _read_plain(folder, source_rel).decode("utf-8")
    project = {}
    if FORMS[form]["rules"]:
        corpus = gen_rules.load_corpus(Path(root) / ".aiqt" / "core" / "rules")
        if not corpus:
            raise CannotEvaluate(".aiqt/core/rules/ holds no rule")
        for source, _frontmatter, rel in corpus:
            text = gen_rules.full_body(gen_rules.read_rule_source(source), source.name)
            project[RULES_REL + "/" + rel] = text.encode("utf-8")
        project[gen_claude.INDEX_PATH] = gen_claude.render_indexdoc(corpus).encode("utf-8")
        project[RULES_README] = _read_plain(root, RULES_README)
        claude = gen_claude.replace_block(claude, gen_claude.render_pointer())
    elif gen_claude.MARKER in claude or ".claude/" in claude:
        raise CannotEvaluate("{} names {} or points to .claude/, which the form {} does not hold".format(
            source_rel, gen_claude.MARKER, form))
    project[CLAUDE_REL] = claude.encode("utf-8")
    project[LIST_REL] = _read_plain(folder, LIST_SOURCE)
    return project


def _digests(project):
    """{path: SHA-256} for each file of the project, sorted by path."""
    return {path: hashlib.sha256(data).hexdigest() for path, data in sorted(project.items())}


def record_text(projects):
    """The record of {form: project}: one line for each file, the forms in their order, the paths sorted."""
    return "".join(RECORD_GAP.join((digest, form, path)) + "\n"
                   for form, project in projects.items() for path, digest in _digests(project).items())


def record_rows(text):
    """{form: {path: digest}} of a record; CannotEvaluate for a line that record_text does not write."""
    rows_of = {form: {} for form in FORMS}
    lines = text.split("\n")
    if lines.pop():
        raise CannotEvaluate("{}: the last line has no line end".format(RECORD))
    for number, line in enumerate(lines, 1):
        digest, form, path = (line.split(RECORD_GAP, 2) + ["", ""])[:3]
        if (len(digest) != 64 or not set(digest) <= set("0123456789abcdef") or form not in rows_of or not path
                or path in rows_of[form]):
            raise CannotEvaluate("{}: line {} is not a line this tool writes: {!r}".format(RECORD, number, line))
        rows_of[form][path] = digest
    return rows_of


def _blocks(data, needed, where):
    """{name: [text]} of every generated block of a CLAUDE.md, marks included; CannotEvaluate for a mark with no
    partner, with another name than its partner or with no name, and when the block named needed is not there."""
    text = data.decode("utf-8")
    found, opened = {}, None
    for mark in BLOCK_MARK.finditer(text):
        name = mark[1].strip(" \t:_-")
        if not name:
            raise CannotEvaluate("{} has a block mark with no name before {}: {}".format(where, mark[2], mark[0]))
        if mark[2] == "BEGIN" and opened is None:
            opened = (name, mark.start())
        elif mark[2] == "END" and opened is not None and opened[0] == name:
            found.setdefault(name, []).append(text[opened[1]:mark.end()])
            opened = None
        else:
            raise CannotEvaluate("{} has a block mark out of place: {}".format(where, mark[0]))
    if opened is not None:
        raise CannotEvaluate("{} has a block mark with no end: {}".format(where, opened[0]))
    if needed not in found:
        raise CannotEvaluate("{} has no {} block".format(where, needed))
    return found


def repository_findings(root, project):
    """(findings, unknown): where the generated files of the own-copy project differ from the repository's own copies,
    or miss one of them. unknown are the findings about a block or a target this tool does not know: the repository
    holds more blocks of that name than the project, or registers a target this tool has no word for."""
    _gen_rules, gen_claude = _generators()
    findings, unknown = [], []
    for path, data in sorted(project.items()):
        if path in (CLAUDE_REL, LIST_REL, RULES_README):
            continue
        if _kind(Path(root) / path) == "absent" or _read_plain(root, path) != data:
            findings.append("the repository's own {} is not what this tool renders".format(path))
    held = _blocks(_read_plain(root, CLAUDE_REL), gen_claude.MARKER, CLAUDE_REL)
    rendered = _blocks(project[CLAUDE_REL], gen_claude.MARKER, FORMS[OWN_COPY]["claude"])
    for name in sorted(set(held) | set(rendered)):
        if held.get(name) != rendered.get(name):
            more = len(held.get(name, ())) > len(rendered.get(name, ()))
            (unknown if more else findings).append("the generated block {} of the repository's own CLAUDE.md is not "
                                                   "what this tool renders".format(name))
    targets = [entry["target"] for entry in json.loads(_read_plain(root, REGISTRY_REL).decode("utf-8"))["generated"]]
    for rel in sorted(entries(Path(root) / RULES_REL)):
        path = RULES_REL + "/" + rel
        if rel.endswith(".md") and not rel.startswith("external/") and path not in project:
            # A file in a target this tool takes would be in the project if a generator this tool knows wrote it. A file
            # at or below another registered target can be a generator's own.
            written = any((path + "/").startswith(target.rstrip("/") + "/")
                          for target in targets if target not in TARGETS_TAKEN)
            findings.append("{} is in the repository's rule tree and not in the project{}".format(
                path, "" if written else OWN_FILE))
    for target in targets:
        if target.startswith(".claude/") and target not in TARGETS_TAKEN and target not in TARGETS_LEFT_OUT:
            unknown.append("{} is a generated target this tool neither takes nor leaves out".format(target))
    return findings, unknown


def record_findings(root, projects):
    """Where the tracked record differs from the record of projects: each form alone, by path."""
    text = _read_plain(Path(root) / FOLDER_REL, RECORD).decode("utf-8")
    held = record_rows(text)
    findings = []
    for form, project in projects.items():
        old, new = held[form], _digests(project)
        findings += ["{}: {}: {} {}".format(RECORD, form, "no row for" if path not in old else "a row too many for"
                                            if path not in new else "another digest for", path)
                     for path in sorted(set(old) | set(new)) if old.get(path) != new.get(path)]
    if not findings and text != record_text(projects):
        findings.append("{}: the lines are not in the order this tool writes".format(RECORD))
    return findings


def steps_findings(root, project):
    """The rule README.md has the second task name must be in the own-copy project and named there."""
    findings = []
    if NAMED_RULE_REL not in project:
        findings.append("{} is not in the project; {} names it".format(NAMED_RULE_REL, STEPS))
    if NAMED_RULE.encode("ascii") not in _read_plain(Path(root) / FOLDER_REL, STEPS):
        findings.append("{} does not name the rule {}".format(STEPS, NAMED_RULE))
    return findings


def folder_findings(folder, project):
    """Where the project in folder differs from project: a file changed, missing or added, or a link."""
    found = entries(folder)
    findings = shape_findings(found, project)
    for path, data in sorted(project.items()):
        above = ["/".join(path.split("/")[:depth]) for depth in range(1, path.count("/") + 1)]
        if found.get(path) == "file" and all(found.get(name) == "dir" for name in above):
            if _read_plain(folder, path) != data:
                findings.append("changed: " + path)
    return findings


def _new_file(path, data, flags):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | flags, 0o644)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)


def write_record(root, projects):
    """Write the record, and nothing else. A link in the place of the record or above it is refused."""
    folder = Path(root)
    for name in FOLDER_REL.split("/"):
        folder = folder / name
        if _kind(folder) != "dir":
            raise CannotEvaluate("{} is {}, not a folder".format(folder, _kind(folder)))
    if _kind(folder / RECORD) not in ("absent", "file"):
        raise CannotEvaluate("{} is not a regular file; nothing was written".format(folder / RECORD))
    _new_file(folder / RECORD, record_text(projects).encode("utf-8"), os.O_TRUNC)


def _outside(root, out):
    """out as a path whose parent is real, outside root; CannotEvaluate otherwise."""
    if not os.path.isabs(out):
        raise CannotEvaluate("--out needs a full path, not {!r}".format(out))
    path = Path(os.path.normpath(out))
    real = Path(os.path.realpath(path.parent)) / path.name
    home = Path(os.path.realpath(root))
    if real == home or home in real.parents:
        raise CannotEvaluate("{} lies in this repository, whose own instruction files a session there would "
                             "read; name a folder outside it".format(out))
    return real


def write_folder(folder, project):
    """Build the project into folder, which must not exist yet."""
    if _kind(folder) != "absent":
        raise CannotEvaluate("{} is there already; name a new folder".format(folder))
    os.mkdir(folder)
    for path, data in sorted(project.items()):
        target = Path(folder) / path
        target.parent.mkdir(parents=True, exist_ok=True)
        _new_file(target, data, os.O_EXCL)


def run(root, check, form=None, out=None):
    """One run over the tree at root: over the folder out in that form, or over the record of both forms when
    neither is given. Returns 0 or 1; raises on whatever it cannot evaluate."""
    folder = None if out is None else _outside(root, out)
    shape = shape_findings(entries(Path(root) / FOLDER_REL), TRACKED)
    if not check:
        # The record is this tool's own output, so its absence is no obstacle to writing it.
        shape = [line for line in shape if line != "missing: " + RECORD]
    # What is found in this repository, what in it this tool does not know and what is found in the folder are kept
    # apart: each has its own advice.
    findings, unknown, in_folder = [FOLDER_REL + ": " + line for line in shape], [], []
    if not findings:
        projects = {name: build(root, name) for name in FORMS}
        findings, unknown = repository_findings(root, projects[OWN_COPY])
        findings += steps_findings(root, projects[OWN_COPY])
        if check and folder is None:
            findings += record_findings(root, projects)
        if check and folder is not None:
            in_folder = [form + ": " + line for line in folder_findings(folder, projects[form])]
    if findings or unknown or in_folder:
        for line in findings + unknown + in_folder:
            print("drift: " + line)
        if not check:
            advice = ["put the named files right, or run their generators, first. " + MOVE_FIRST + " "
                      + NO_CHANGE] if findings else []
            advice += [UNKNOWN_FIRST] if unknown else []
            raise CannotEvaluate("this repository is not in order (above); {} Nothing was written".format(
                " Also, ".join(advice)))
        if unknown:
            print("for this repository: " + UNKNOWN_FIRST)
        if findings:
            print("for this repository: put the named file right, or run its generator, then run "
                  "tools/build_adopted_min.py. " + MOVE_FIRST + " " + NO_CHANGE)
        if in_folder:
            print("for the folder {}: build the project again into a new folder".format(folder))
        return 1
    if not check and folder is None:
        write_record(root, projects)
    if not check and folder is not None:
        write_folder(folder, projects[form])
    print("{}: {}, {}".format(
        folder or FOLDER_REL + "/" + RECORD,
        ", ".join("{} {} files".format(name, len(projects[name])) for name in FORMS if form in (None, name)),
        "as a fresh build" if check else "written"))
    return 0


def guarded(root, check, form=None, out=None):
    """run, with every failure turned into exit 2: a failure must read neither as clean nor as drift."""
    try:
        return run(root, check, form, out)
    except (Exception, SystemExit) as exc:
        print("error: {}: {}; cannot evaluate".format(type(exc).__name__, exc), file=sys.stderr)
        return 2


def _value(argv, option):
    return argv[argv.index(option) + 1] if option in argv else None


def options_fault(argv):
    """What is wrong with a list of known options, in words, or None."""
    for option in ("--check", "--self-test", "--form", "--out"):
        if argv.count(option) > 1:
            return "{} is given more than once".format(option)
    if "--self-test" in argv and len(argv) > 1:
        return "--self-test goes with no other option"
    form, out = _value(argv, "--form"), _value(argv, "--out")
    names = " or ".join("--form " + name for name in FORMS)
    if out is not None and form is None:
        return "--out needs a form: give {}".format(names)
    if form is not None and form not in FORMS:
        return "{!r} is no form: give {}".format(form, names)
    if form is not None and out is None:
        return "--form needs --out; without --out the record of both forms is taken"
    return None


def main(argv=None, root=ROOT):
    argv = sys.argv[1:] if argv is None else argv
    if unknown_args_refused(argv, USAGE, valued=("--form", "--out")):
        return 2
    fault = options_fault(argv)
    if fault is not None:
        print("error: {}; fail closed\nusage: {}".format(fault, USAGE), file=sys.stderr)
        return 2
    if argv == ["--self-test"]:
        return self_test_main()
    return guarded(root, "--check" in argv, _value(argv, "--form"), _value(argv, "--out"))


# --- self-test ----------------------------------------------------------------------------------------
# Synthetic trees in a private temporary folder, never the real tree. Each fixture is made with the generators' own
# run(), so its .claude/ copies are what they write. A row is a function that takes a new folder and returns its
# failure lines; EXPECTED_ROWS names every row, so a row that is dropped or renamed fails the run. A row covers both
# forms wherever both hold what it is about; its docstring says why when one form is enough.

_AIQT_RULE = ("---\ncorpus-id: fixone\norigin: pack\nfamily: aiqt\ntier: 10\nfacet: QUALI\n"
              "slug: fixture-one\n---\n\n# Fixture rule one\n\nA fixture rule.\n")
_SECURITY_RULE = ("---\ncorpus-id: fixtwo\norigin: pack\nfamily: security\nfacet: SECP\n"
                  "slug: synthetic-fixture-data\n---\n\n# Fixture rule two\n\nA fixture rule.\n")
_RULE_REL = ".claude/rules/aiqt/10-QUALI-fixture-one.md"
_INDEX_REL = ".claude/RULES-INDEX.md"
_OWN_SOURCE = FORMS[OWN_COPY]["claude"]
_PLUGINS_SOURCE = FORMS[PLUGINS_ONLY]["claude"]

EXPECTED_ROWS = (
    "clean-build",
    "byte-in-generated-file",
    "byte-in-synthetic-file",
    "file-missing",
    "file-added",
    "rules-in-plugins-only",
    "forms-not-exchanged",
    "link-in-place",
    "record-line-of-one-form",
    "record-form-missing",
    "record-unknown-line",
    "rule-renderer-changes",
    "index-renderer-changes",
    "block-renderer-changes",
    "rule-tree-readme-changes",
    "repository-copy-differs",
    "repository-copy-missing",
    "stray-rule-file",
    "second-block-in-claude-md",
    "block-in-the-source-only",
    "two-blocks-of-one-name",
    "block-mark-out-of-place",
    "block-names-differ",
    "block-name-empty",
    "begin-in-an-open-block",
    "external-rules-left-out",
    "only-external-left-out",
    "new-generated-target",
    "named-rule-gone",
    "pointer-without-rules",
    "cannot-evaluate",
    "empty-corpus",
    "advice-follows-the-finding",
    "advice-for-the-unknown",
    "known-block-changes",
    "rule-file-of-a-new-target",
    "generator-warning",
    "writes-only-its-own",
    "record-written-shorter",
    "record-folder-is-a-link",
    "record-folder-is-a-file",
    "out-through-a-link",
    "repository-through-a-link",
    "out-is-the-repository",
    "option-form-unknown",
    "option-form-twice",
    "option-out-twice",
    "option-out-without-form",
    "option-form-without-out",
    "option-unknown",
    "option-out-without-value",
    "option-self-test-with-check",
)


def _put(base, rel, text):
    path = Path(base) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _quiet(function, *args):
    """(exit, output) of a call that prints; a raised SystemExit is its code."""
    import io
    from contextlib import redirect_stderr, redirect_stdout
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        try:
            code = function(*args)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def _regenerate(root):
    """Write the fixture's own .claude/ copies with the generators' own run()."""
    gen_rules, gen_claude = _generators()
    for generator in (gen_rules, gen_claude):
        code, out = _quiet(generator.run, root, False)
        if code != 0:
            raise RuntimeError("the fixture did not generate: " + out)


def _fixture(tmp):
    """(root, built): a small repository with a written record, and {form: folder} of the projects built from it
    beside it."""
    root, built = tmp / "repository", {form: tmp / ("built-" + form) for form in FORMS}
    _put(root, ".aiqt/core/rules/one.md", _AIQT_RULE)
    _put(root, ".aiqt/core/rules/two.md", _SECURITY_RULE)
    _put(root, REGISTRY_REL, json.dumps({"generated": [{"target": name} for name in
                                                     (*TARGETS_TAKEN, *TARGETS_LEFT_OUT, "NOTICE")]}))
    template = "# {}\n\n<!-- RULES-INDEX:BEGIN (generated) -->\n<!-- RULES-INDEX:END -->\n"
    _put(root, CLAUDE_REL, template.format("Repository"))
    _put(root, RULES_README, "# Rule tree\n")
    _put(root, FOLDER_REL + "/" + _OWN_SOURCE, template.format("Project"))
    _put(root, FOLDER_REL + "/" + _PLUGINS_SOURCE, "# Project\n")
    _put(root, FOLDER_REL + "/" + LIST_SOURCE, "total 1\n")
    _put(root, FOLDER_REL + "/" + STEPS, "Task two names " + NAMED_RULE + ".\n")
    _regenerate(root)
    for form, out in ((None, None), *((form, str(folder)) for form, folder in built.items())):
        code, text = _quiet(guarded, root, False, form, out)
        if code != 0:
            raise RuntimeError("the fixture was not written: " + text)
    return root, built


def _expect(label, root, want, words="", form=None, out=None, never=None):
    """[] when --check over root (over the folder out in that form, when given) exits want, prints words and does
    not print never; else one line."""
    code, text = _quiet(guarded, root, True, form, None if out is None else str(out))
    if code == want and words in text and (never is None or never not in text):
        return []
    return ["{}: expected exit {} with {!r}{}, got {} with {!r}".format(
        label, want, words, "" if never is None else " and without {!r}".format(never), code, text)]


def _other(form):
    return PLUGINS_ONLY if form == OWN_COPY else OWN_COPY


def _record_named(form):
    """How a finding about the record names a form."""
    return "{}: {}: ".format(RECORD, form)


def _flip(path):
    """Change one byte of the file at path."""
    data = bytearray(path.read_bytes())
    data[-2] ^= 1
    path.write_bytes(bytes(data))


def _row_clean_build(tmp):
    root, built = _fixture(tmp)
    failures = _expect("record", root, 0)
    for form, folder in built.items():
        failures += _expect(form, root, 0, form + " ", form, folder)
    held = sorted(entries(built[PLUGINS_ONLY]))
    if held != [CLAUDE_REL, LIST_REL]:
        failures.append("the plugins-only project holds {}".format(", ".join(held)))
    if _quiet(_generators()[0].run, root, True)[0] != 0:
        failures.append("gen_rules does not find its own output clean in the fixture")
    return failures


def _row_byte_in_generated_file(tmp):
    """own-copy only: the plugins-only project holds no generated file."""
    failures = []
    for number, rel in enumerate((_RULE_REL, _INDEX_REL, CLAUDE_REL, RULES_README)):
        root, built = _fixture(tmp / str(number))
        _flip(built[OWN_COPY] / rel)
        failures += _expect(rel, root, 1, OWN_COPY + ": changed: " + rel, OWN_COPY, built[OWN_COPY])
    return failures


def _row_byte_in_synthetic_file(tmp):
    """A changed source is red for each form that takes it, and for no other."""
    failures = []
    for number, (source, rel, forms) in enumerate((
            (LIST_SOURCE, LIST_REL, (OWN_COPY, PLUGINS_ONLY)), (_OWN_SOURCE, CLAUDE_REL, (OWN_COPY,)),
            (_PLUGINS_SOURCE, CLAUDE_REL, (PLUGINS_ONLY,)))):
        root, built = _fixture(tmp / str(number))
        path = root / FOLDER_REL / source
        path.write_bytes(path.read_bytes().replace(b"total 1", b"total 2").replace(b"# Project", b"# Projekt"))
        for form, folder in built.items():
            if form in forms:
                failures += _expect(source, root, 1, _record_named(form) + "another digest for " + rel)
                failures += _expect(source + " against the folder", root, 1, form + ": changed: " + rel, form, folder)
            else:
                failures += _expect(source, root, 1, "", never=_record_named(form))
                failures += _expect(source + " against the folder", root, 0, "", form, folder)
    return failures


def _row_file_missing(tmp):
    failures = []
    for form, rels in ((OWN_COPY, (_RULE_REL, _INDEX_REL, CLAUDE_REL, RULES_README, LIST_REL)),
                       (PLUGINS_ONLY, (CLAUDE_REL, LIST_REL))):
        for number, rel in enumerate(rels):
            root, built = _fixture(tmp / (form + str(number)))
            (built[form] / rel).unlink()
            failures += _expect(rel, root, 1, form + ": missing: " + rel, form, built[form])
    for rel in TRACKED:
        root, _built = _fixture(tmp / ("tracked-" + rel.replace("/", "-")))
        (root / FOLDER_REL / rel).unlink()
        failures += _expect(rel, root, 1, "missing: " + rel)
    return failures


def _row_file_added(tmp):
    failures = []
    for form in FORMS:
        for number, rel in enumerate((".claude/CLAUDE.md", ".claude/settings.json", "AGENTS.md")):
            root, built = _fixture(tmp / (form + str(number)))
            _put(built[form], rel, "more\n")
            failures += _expect(rel, root, 1, "added: " + rel, form, built[form])
        root, built = _fixture(tmp / (form + "-folder"))
        (built[form] / "empty").mkdir()
        failures += _expect("an empty folder", root, 1, "added: empty", form, built[form])
    root, built = _fixture(tmp / "tracked")
    _put(built[OWN_COPY], ".claude/rules/aiqt/more.md", "more\n")
    failures += _expect("a rule more", root, 1, "added: .claude/rules/aiqt/more.md", OWN_COPY, built[OWN_COPY])
    _put(root, FOLDER_REL + "/CLAUDE.md", "more\n")
    return failures + _expect("in the tracked folder", root, 1, "added: CLAUDE.md")


def _row_rules_in_plugins_only(tmp):
    """plugins-only alone: a rule file there is added, even one that is right in the other form."""
    root, built = _fixture(tmp)
    held = (built[OWN_COPY] / _RULE_REL).read_text(encoding="utf-8")
    _put(built[PLUGINS_ONLY], _RULE_REL, held)
    return _expect("a rule file", root, 1, PLUGINS_ONLY + ": added: " + _RULE_REL, PLUGINS_ONLY, built[PLUGINS_ONLY])


def _row_forms_not_exchanged(tmp):
    """A project built in one form is red when it is checked as the other."""
    root, built = _fixture(tmp)
    return (_expect("own-copy as plugins-only", root, 1, "plugins-only: added: " + _RULE_REL, PLUGINS_ONLY,
                    built[OWN_COPY])
            + _expect("plugins-only as own-copy", root, 1, "own-copy: missing: " + _RULE_REL, OWN_COPY,
                      built[PLUGINS_ONLY]))


def _row_link_in_place(tmp):
    failures = []
    for number, (form, rel) in enumerate(((OWN_COPY, _RULE_REL), (OWN_COPY, LIST_REL),
                                          (OWN_COPY, ".claude/rules/aiqt"), (PLUGINS_ONLY, CLAUDE_REL),
                                          (PLUGINS_ONLY, LIST_REL))):
        root, built = _fixture(tmp / str(number))
        # The link names the very same content, so only the link itself can be what is found.
        held = tmp / str(number) / "held"
        (built[form] / rel).rename(held)
        (built[form] / rel).symlink_to(held)
        failures += _expect(rel, root, 1, "changed: {} is a link".format(rel), form, built[form])
    root, _built = _fixture(tmp / "tracked")
    held = tmp / "tracked" / "held"
    (root / FOLDER_REL / LIST_SOURCE).rename(held)
    (root / FOLDER_REL / LIST_SOURCE).symlink_to(held)
    failures += _expect("a tracked link", root, 1, "changed: {} is a link".format(LIST_SOURCE))
    root, built = _fixture(tmp / "whole")
    for form, folder in built.items():
        (tmp / "whole" / ("other-" + form)).symlink_to(folder)
        failures += _expect("the folder is a link", root, 2, "is link, not a folder", form,
                            tmp / "whole" / ("other-" + form))
    return failures


def _record_lines(root):
    """The lines of the fixture's record, line ends included, and a function that writes others in their place."""
    path = root / FOLDER_REL / RECORD
    return path.read_text(encoding="utf-8").splitlines(keepends=True), lambda lines: path.write_bytes(
        "".join(lines).encode("utf-8"))


def _row_record_line_of_one_form(tmp):
    """A changed, a missing and an added line name their own form and never the other; so does no line at all when
    only the order differs."""
    root, _built = _fixture(tmp)
    lines, write = _record_lines(root)
    failures = []
    for form in FORMS:
        number = next(n for n, line in enumerate(lines) if RECORD_GAP + form + RECORD_GAP + CLAUDE_REL in line)
        line, never = lines[number], _record_named(_other(form))
        changed = ("1" if line[0] == "0" else "0") + line[1:]
        for label, new, words in (("a changed line", [changed], "another digest for " + CLAUDE_REL),
                                  ("a missing line", [], "no row for " + CLAUDE_REL),
                                  ("an added line", [line, line.replace(CLAUDE_REL, "MORE.md")],
                                   "a row too many for MORE.md")):
            write(lines[:number] + new + lines[number + 1:])
            failures += _expect(label + " of " + form, root, 1, _record_named(form) + words, never=never)
    write(lines[::-1])
    return failures + _expect("the order", root, 1, "not in the order this tool writes")


def _row_record_form_missing(tmp):
    root, _built = _fixture(tmp)
    lines, write = _record_lines(root)
    failures = []
    for form in FORMS:
        write([line for line in lines if RECORD_GAP + form + RECORD_GAP not in line])
        failures += _expect("no line of " + form, root, 1, _record_named(form) + "no row for " + LIST_REL,
                            never=_record_named(_other(form)))
    return failures


def _row_record_unknown_line(tmp):
    root, _built = _fixture(tmp)
    lines, write = _record_lines(root)
    digest, last = lines[0][:64], lines[-1]
    failures = []
    for label, more in (("an unknown form", RECORD_GAP.join((digest, "third", "CLAUDE.md")) + "\n"),
                        ("a line with no form", RECORD_GAP.join((digest, "CLAUDE.md")) + "\n"),
                        ("a line with no path", RECORD_GAP.join((digest, OWN_COPY, "")) + "\n"),
                        ("a digest that is none", last.replace(last[:64], "z" * 64)),
                        ("a path named twice", last), ("an empty line", "\n"), ("a comment", "# own-copy\n")):
        write(lines + [more])
        failures += _expect(label, root, 2, "is not a line this tool writes")
    write(lines[:-1] + [last.rstrip("\n")])
    return failures + _expect("no last line end", root, 2, "the last line has no line end")


def _renderer_row(tmp, module, name, rel):
    """The output of one generator function changes and the repository is regenerated with it, while the record and
    the built projects stay. The own-copy form must be red in both checks, naming the file; the plugins-only form
    holds no generated file, so it must stay clean and unnamed."""
    root, built = _fixture(tmp)
    kept = getattr(module, name)
    setattr(module, name, lambda *args: kept(*args) + "\nOne line more.\n")
    try:
        _regenerate(root)
        return (_expect("the record", root, 1, _record_named(OWN_COPY) + "another digest for " + rel,
                        never=_record_named(PLUGINS_ONLY))
                + _expect("the folder", root, 1, "changed: " + rel, OWN_COPY, built[OWN_COPY])
                + _expect("the plugins-only folder", root, 0, "", PLUGINS_ONLY, built[PLUGINS_ONLY]))
    finally:
        setattr(module, name, kept)


def _row_rule_renderer_changes(tmp):
    return _renderer_row(tmp, _generators()[0], "full_body", _RULE_REL)


def _row_index_renderer_changes(tmp):
    return _renderer_row(tmp, _generators()[1], "render_indexdoc", _INDEX_REL)


def _row_block_renderer_changes(tmp):
    return _renderer_row(tmp, _generators()[1], "render_pointer", CLAUDE_REL)


def _row_rule_tree_readme_changes(tmp):
    """own-copy is red; plugins-only holds no such file and stays clean."""
    root, built = _fixture(tmp)
    _put(root, RULES_README, "# Rule tree, changed\n")
    return (_expect("the record", root, 1, _record_named(OWN_COPY) + "another digest for " + RULES_README,
                    never=_record_named(PLUGINS_ONLY))
            + _expect("the folder", root, 1, "changed: " + RULES_README, OWN_COPY, built[OWN_COPY])
            + _expect("the plugins-only folder", root, 0, "", PLUGINS_ONLY, built[PLUGINS_ONLY]))


def _row_repository_copy_differs(tmp):
    """The repository's own copies hold what this tool does not render, as after a generator gains a step of its
    own: the record still equals a fresh build, and the check must be red all the same. This is about the
    repository's files, so it is one check for every form."""
    failures = []
    for number, rel in enumerate((_RULE_REL, _INDEX_REL)):
        root, _built = _fixture(tmp / str(number))
        _put(root, rel, (root / rel).read_text(encoding="utf-8") + "\nA new last line.\n")
        failures += _expect(rel, root, 1, "own {} is not what this tool renders".format(rel))
    root, _built = _fixture(tmp / "block")
    text = (root / CLAUDE_REL).read_text(encoding="utf-8")
    _put(root, CLAUDE_REL, text.replace("<!-- RULES-INDEX:END", "A new last line.\n<!-- RULES-INDEX:END"))
    failures += _expect("the block", root, 1, "generated block RULES-INDEX of the repository's own CLAUDE.md")
    root, _built = _fixture(tmp / "more")
    _put(root, ".claude/rules/more.md", "# More\n")
    return failures + _expect("a rule file more", root, 1, "more.md is in the repository's rule tree")


def _row_repository_copy_missing(tmp):
    """A copy the repository itself lacks: a rule file of each of the two folders and the index are a finding, a
    CLAUDE.md is exit 2."""
    failures = []
    for number, (rel, want, words) in enumerate((
            (_RULE_REL, 1, "own {} is not what this tool renders".format(_RULE_REL)),
            (NAMED_RULE_REL, 1, "own {} is not what this tool renders".format(NAMED_RULE_REL)),
            (_INDEX_REL, 1, "own {} is not what this tool renders".format(_INDEX_REL)),
            (CLAUDE_REL, 2, "CLAUDE.md is absent, not a file"))):
        root, _built = _fixture(tmp / str(number))
        (root / rel).unlink()
        failures += _expect(rel, root, want, words)
    return failures


def _row_stray_rule_file(tmp):
    """A file in the rule tree that no generator writes, in a folder a generator writes to or beside it: the finding
    also says to move the file out if it is the reader's own, and without it the check of the record is clean. A file
    at or below a registered target this tool does not know gets the finding without these words, and a rule file that
    differs gets its own finding without them. The words are written out here."""
    failures, own = [], "if the file is your own, move it out"
    for number, rel in enumerate((".claude/rules/more.md", ".claude/rules/mine/more.md", ".claude/rules/aiqt/more.md",
                                  ".claude/rules/security/more.md")):
        root, built = _fixture(tmp / str(number))
        _put(root, rel, "# More\n")
        words = "{} is in the repository's rule tree and not in the project; {} of that tree".format(rel, own)
        failures += _expect(rel, root, 1, words)
        for form, folder in built.items():
            failures += _expect(rel + ", " + form, root, 1, words, form, folder)
        failures += _writing_refused(root, (words,))
        (root / rel).unlink()
        failures += _expect(rel + " moved out", root, 0)
    for number, target in enumerate((".claude/rules/new/", ".claude/rules/new/more.md")):
        root, _built = _fixture(tmp / ("target-" + str(number)))
        _put(root, REGISTRY_REL, json.dumps({"generated": [{"target": target}]}))
        _put(root, ".claude/rules/new/more.md", "# More\n")
        failures += _expect("the target " + target, root, 1, "new/more.md is in the repository's rule tree", never=own)
    root, _built = _fixture(tmp / "differs")
    _flip(root / _RULE_REL)
    return failures + _expect("a rule file that differs", root, 1, "is not what this tool renders", never=own)


_SECOND_BLOCK = "\n<!-- SECOND:BEGIN (generated) -->\nA second block.\n<!-- SECOND:END -->\n"
# The two advices as the rows look for them, written out here so that a message that lost its words is red.
_FIRST = "a block or a target this tool does not know needs a change of the tool or of its source first."
_NO_CHANGE = ("If its generator changes nothing, this tool or its source has to change. For a block of CLAUDE.md that "
              "source is tests/fixtures/adopted-min/source/own-copy/CLAUDE.md.in.")


def _row_second_block_in_claude_md(tmp):
    """A generator starts to write a second block into the repository's CLAUDE.md, beside the one this tool renders,
    and the repository is regenerated. The record and both built projects stay, and every check must be red."""
    root, built = _fixture(tmp)
    _put(root, CLAUDE_REL, (root / CLAUDE_REL).read_text(encoding="utf-8") + _SECOND_BLOCK)
    words = "generated block SECOND of the repository's own CLAUDE.md"
    failures = _expect("the record", root, 1, words, never="block RULES-INDEX")
    for form, folder in built.items():
        failures += _expect("the folder in " + form, root, 1, words, form, folder)
    _put(root, CLAUDE_REL, (root / CLAUDE_REL).read_text(encoding="utf-8").replace(_SECOND_BLOCK, ""))
    return failures + _expect("the block taken out again", root, 0)


def _row_block_in_the_source_only(tmp):
    """A block that only the own-copy source has is named too, in every check, with the advice for the named file, the
    words for a finding that no run of a generator settles included, and not the one for a block this tool does not
    know. The record is written by hand here, since the tool refuses to write one for such a tree."""
    root, built = _fixture(tmp)
    source = root / FOLDER_REL / _OWN_SOURCE
    source.write_bytes(source.read_bytes() + _SECOND_BLOCK.encode("utf-8"))
    _lines, write = _record_lines(root)
    write([record_text({form: build(root, form) for form in FORMS})])
    words = "generated block SECOND of the repository's own CLAUDE.md"
    failures = _expect("the record", root, 1, words, never=RECORD)
    failures += _expect("the advice", root, 1, "generator, then run", never=_FIRST)
    failures += _expect("the advice when nothing changes", root, 1, _NO_CHANGE)
    for form, folder in built.items():
        for text in (words, _NO_CHANGE):
            failures += _expect("the folder in " + form, root, 1, text, form, folder, never=_FIRST)
    return failures


def _row_two_blocks_of_one_name(tmp):
    """A second block of the same name is seen when it stands before the right one as well as after it, and also when
    it is an exact copy of it."""
    failures = []
    block = "<!-- RULES-INDEX:BEGIN (generated) -->\nAnother text.\n<!-- RULES-INDEX:END -->\n"
    for label, before, after in (("before", block, ""), ("after", "", block), ("copy", "", None)):
        root, _built = _fixture(tmp / label)
        held = (root / CLAUDE_REL).read_text(encoding="utf-8")
        _put(root, CLAUDE_REL, before + held + (held[held.index("<!--"):] if after is None else after))
        failures += _expect(label, root, 1, "generated block RULES-INDEX of the repository's own CLAUDE.md")
    return failures


def _row_block_mark_out_of_place(tmp):
    """A mark with no partner hides where a block ends, so it is exit 2 and never clean."""
    failures = []
    for number, text in enumerate(("<!-- SECOND:BEGIN (generated) -->\n", "<!-- SECOND:END -->\n",
                                   "<!-- SECOND:BEGIN (generated) -->\n<!-- THIRD:END -->\n")):
        root, _built = _fixture(tmp / str(number))
        _put(root, CLAUDE_REL, (root / CLAUDE_REL).read_text(encoding="utf-8") + text)
        failures += _expect(repr(text), root, 2, "CLAUDE.md has a block mark ")
    return failures


def _marks_row(tmp, text, words):
    """text put at the end of the repository's CLAUDE.md is exit 2 with words in the check of the record and of both
    folders."""
    root, built = _fixture(tmp)
    _put(root, CLAUDE_REL, (root / CLAUDE_REL).read_text(encoding="utf-8") + text)
    failures = _expect("the record", root, 2, words)
    for form, folder in built.items():
        failures += _expect("the folder in " + form, root, 2, words, form, folder)
    return failures


def _row_block_names_differ(tmp):
    """A BEGIN mark closed by an END mark of another name is no block, also when only the case of a letter differs."""
    return [line for name in ("THIRD", "Second") for line in _marks_row(
        tmp / name, "<!-- SECOND:BEGIN (generated) -->\nText.\n<!-- {}:END -->\n".format(name),
        "CLAUDE.md has a block mark out of place: <!-- {}:END -->".format(name))]


def _row_block_name_empty(tmp):
    """A mark with its name after the word has none before it, so two such marks could close each other. A colon or a
    dash alone is no name."""
    return (_marks_row(tmp / "after", "<!-- BEGIN SECOND -->\nText.\n<!-- END THIRD -->\n",
                       "CLAUDE.md has a block mark with no name before BEGIN: <!-- BEGIN SECOND -->")
            + _marks_row(tmp / "none", "<!-- :BEGIN -->\nText.\n<!-- :END -->\n",
                         "CLAUDE.md has a block mark with no name before BEGIN: <!-- :BEGIN -->")
            + _marks_row(tmp / "dash", "<!-- - BEGIN -->\nText.\n<!-- - END -->\n",
                         "CLAUDE.md has a block mark with no name before BEGIN: <!-- - BEGIN -->"))


def _row_begin_in_an_open_block(tmp):
    """A BEGIN mark inside an open block does not start a block anew, neither that block nor one of another name."""
    return [line for name in ("SECOND", "THIRD") for line in _marks_row(
        tmp / name, "<!-- SECOND:BEGIN -->\nText.\n<!-- {0}:BEGIN (generated) -->\nMore.\n<!-- {0}:END -->\n".format(
            name), "CLAUDE.md has a block mark out of place: <!-- {}:BEGIN (generated) -->".format(name))]


def _row_external_rules_left_out(tmp):
    """external/ is an adopter's own folder in the rule tree: a file there is no finding for any form."""
    root, built = _fixture(tmp)
    _put(root, ".claude/rules/external/more.md", "# More\n")
    failures = _expect("the record", root, 0)
    for form, folder in built.items():
        failures += _expect("the folder in " + form, root, 0, "", form, folder)
    return failures


def _row_only_external_left_out(tmp):
    """Only the folder external/ at the top of the rule tree is an adopter's own: not one whose name begins like it,
    not one of that name in capitals, and not one of that name further down."""
    failures = []
    for number, rel in enumerate(("external-more/more.md", "externals/more.md", "External/more.md",
                                  "aiqt/external/more.md")):
        root, _built = _fixture(tmp / str(number))
        _put(root, RULES_REL + "/" + rel, "# More\n")
        failures += _expect(rel, root, 1, rel + " is in the repository's rule tree and not in the project")
    return failures


def _row_new_generated_target(tmp):
    """About the repository's registry, so it is one check for every form."""
    root, _built = _fixture(tmp)
    _put(root, REGISTRY_REL, json.dumps({"generated": [{"target": ".claude/more.md"}]}))
    return _expect("a new target", root, 1, ".claude/more.md is a generated target")


def _row_named_rule_gone(tmp):
    """own-copy only: the steps give the second task for that form alone."""
    root, _built = _fixture(tmp / "steps")
    _put(root, FOLDER_REL + "/" + STEPS, "Task two names no rule.\n")
    failures = _expect("the steps", root, 1, "does not name the rule")
    root, _built = _fixture(tmp / "rule")
    _put(root, ".aiqt/core/rules/two.md", _SECURITY_RULE.replace("synthetic-fixture-data", "renamed"))
    _regenerate(root)
    return failures + _expect("the rule", root, 1, NAMED_RULE_REL + " is not in the project")


def _row_pointer_without_rules(tmp):
    """plugins-only alone: its CLAUDE.md may not point to files the project does not hold."""
    failures = []
    for number, text in enumerate(("# Project\n\n<!-- RULES-INDEX:BEGIN (generated) -->\n<!-- RULES-INDEX:END -->\n",
                                   "# Project\n\nThe rules are in `.claude/rules/`.\n",
                                   "# Project\n\nThe rules are in the RULES-INDEX.\n")):
        root, _built = _fixture(tmp / str(number))
        _put(root, FOLDER_REL + "/" + _PLUGINS_SOURCE, text)
        failures += _expect("a pointer", root, 2, "names RULES-INDEX or points to .claude/, "
                                                     "which the form plugins-only does not hold")
    return failures


def _row_cannot_evaluate(tmp):
    """The failures of an input end both forms at once, since every run builds both."""
    failures = []
    for label, rel, text in (("a malformed rule", ".aiqt/core/rules/one.md", "no frontmatter\n"),
                             ("a malformed registry", REGISTRY_REL, "{"),
                             ("a CLAUDE.md with no block", CLAUDE_REL, "# Repository\n"),
                             ("an own-copy source with no block", FOLDER_REL + "/" + _OWN_SOURCE, "# Project\n")):
        root, _built = _fixture(tmp / label.replace(" ", "-"))
        _put(root, rel, text)
        failures += _expect(label, root, 2, "cannot evaluate")
    root, _built = _fixture(tmp / "raise")
    module = _generators()[0]
    kept = module.full_body
    for number, error in enumerate((SystemExit(0), KeyError("x"), RecursionError("x"))):
        def broken(*_args, _error=error):
            raise _error
        module.full_body = broken
        try:
            failures += _expect("a renderer that raises {!r}".format(error), root, 2, "cannot evaluate")
        finally:
            module.full_body = kept
    for form in FORMS:
        failures += _expect("an absent folder", root, 2, "cannot evaluate", form, tmp / "absent")
    return failures


def _row_empty_corpus(tmp):
    """No rule at all is a fault of the input and not a project with no rules."""
    root, _built = _fixture(tmp)
    for name in ("one.md", "two.md"):
        (root / ".aiqt/core/rules" / name).unlink()
    return _expect("an empty corpus", root, 2, ".aiqt/core/rules/ holds no rule")


def _row_advice_follows_the_finding(tmp):
    """The advice is for the place the finding is about: the repository, the folder, or both. That for the folder also
    stands beside the one for a block this tool does not know."""
    ours, failures = "for this repository: put the named file right", []
    for form in FORMS:
        root, built = _fixture(tmp / form)
        theirs = "for the folder {}: build the project again into a new folder".format(os.path.realpath(built[form]))
        _put(root, ".claude/rules/more.md", "# More\n")
        failures += _expect("the record", root, 1, ours, never=theirs)
        failures += _expect("the repository alone, " + form, root, 1, ours, form, built[form], never=theirs)
        _put(built[form], "more.md", "more\n")
        for words in (ours, theirs):
            failures += _expect("both, " + form, root, 1, words, form, built[form])
        (root / ".claude/rules/more.md").unlink()
        failures += _expect("the folder alone, " + form, root, 1, theirs, form, built[form], never=ours)
        _put(root, CLAUDE_REL, (root / CLAUDE_REL).read_text(encoding="utf-8") + _SECOND_BLOCK)
        for words in (_FIRST, theirs):
            failures += _expect("the folder and an unknown block, " + form, root, 1, words, form, built[form])
    return failures


def _row_advice_for_the_unknown(tmp):
    """A block or a target this tool does not know, a target in a folder of .claude/ included: the advice names the
    change that has to come first and no run, and it stands beside the other advice when another file is not in order
    too."""
    first, run_it, failures = _FIRST, "generator, then run", []
    copy = "<!-- RULES-INDEX:BEGIN (generated) -->\nMore.\n<!-- RULES-INDEX:END -->\n"
    target = '{{"generated": [{{"target": "{}"}}]}}'.format
    for number, (label, rel, more) in enumerate((
            ("a block", CLAUDE_REL, _SECOND_BLOCK), ("a second block of a known name", CLAUDE_REL, copy),
            ("a target", REGISTRY_REL, target(".claude/more.md")),
            ("a target in a folder", REGISTRY_REL, target(".claude/more/more.md")))):
        root, built = _fixture(tmp / str(number))
        _put(root, rel, ("" if rel == REGISTRY_REL else (root / rel).read_text(encoding="utf-8")) + more)
        failures += _expect(label, root, 1, "for this repository: " + first, never=run_it)
        for form, folder in built.items():
            failures += _expect(label + ", " + form, root, 1, "for this repository: " + first, form, folder,
                                never=run_it)
        code, text = _quiet(guarded, root, False)
        if code != 2 or first not in text or "run their generators" in text:
            failures.append("{}, writing: expected exit 2 with {!r} and no run, got {} with {!r}".format(
                label, first, code, text))
        _put(root, ".claude/rules/more.md", "# More\n")
        for words in (first, run_it):
            failures += _expect(label + " and a rule file more", root, 1, words)
        code, text = _quiet(guarded, root, False)
        if code != 2 or first not in text or "run their generators" not in text:
            failures.append("{} and a rule file more, writing: expected exit 2 with both, got {} with {!r}".format(
                label, code, text))
    return failures


def _writing_refused(root, wanted, never=None):
    """Writing the record, and building each form into a new folder beside root: one line for each that does not end
    with exit 2 and every text of wanted, that prints never, or that makes the folder."""
    failures = []
    for form in (None, *FORMS):
        new = None if form is None else root.parent / ("new-" + form)
        code, text = _quiet(guarded, root, False, form, None if new is None else str(new))
        if (code != 2 or any(words not in text for words in wanted) or (never is not None and never in text)
                or (new is not None and new.exists())):
            failures.append("writing {}: expected exit 2 with {!r}{} and no new folder, got {} with {!r}".format(
                form or "the record", wanted, "" if never is None else " and without {!r}".format(never), code, text))
    return failures


def _way_out(root, folders, finding, never=None):
    """finding in the check of the record, in that of each folder, and when the record or a new folder is to be written,
    each with the words for a finding that no run of a generator settles, and without never."""
    failures = []
    for words in (finding, _NO_CHANGE):
        failures += _expect("the record", root, 1, words, never=never)
        for form, folder in folders.items():
            failures += _expect("the folder in " + form, root, 1, words, form, folder, never=never)
    return failures + _writing_refused(root, (finding, _NO_CHANGE), never)


def _row_known_block_changes(tmp):
    """A second block that the own-copy source has too, and whose text in CLAUDE.md then changes: the advice says what
    has to change when no generator settles it, and names the source. Before the change every check is clean."""
    root, _built = _fixture(tmp)
    for rel in (CLAUDE_REL, FOLDER_REL + "/" + _OWN_SOURCE):
        _put(root, rel, (root / rel).read_text(encoding="utf-8") + _SECOND_BLOCK)
    failures, folders = [], {form: tmp / ("with-" + form) for form in FORMS}
    for form, out in ((None, None), *((form, str(folder)) for form, folder in folders.items())):
        code, text = _quiet(guarded, root, False, form, out)
        if code != 0:
            failures.append("writing before the change: expected exit 0, got {} with {!r}".format(code, text))
        failures += _expect("before the change", root, 0, "", form, out)
    _put(root, CLAUDE_REL, (root / CLAUDE_REL).read_text(encoding="utf-8").replace("A second block.", "New text."))
    return failures + _way_out(root, folders, "generated block SECOND of the repository's own CLAUDE.md", never=_FIRST)


def _row_rule_file_of_a_new_target(tmp):
    """A rule file in a new generated target below .claude/rules/: the target gets the advice for the unknown, and the
    file the one that says what has to change when no generator settles it."""
    root, built = _fixture(tmp)
    _put(root, REGISTRY_REL, json.dumps({"generated": [{"target": ".claude/rules/new/"}]}))
    _put(root, ".claude/rules/new/more.md", "# More\n")
    return (_way_out(root, built, ".claude/rules/new/more.md is in the repository's rule tree and not in the project")
            + _expect("the target", root, 1, "for this repository: " + _FIRST))


def _row_generator_warning(tmp):
    """Each message that sends a person to a generator also says that it may delete a file of their own, in the check
    of the record, in that of a folder, and when the record or a new folder is to be written. The words are written
    out here, so that a warning that lost them is red."""
    words = ("move your own files out of the folders it writes: in write mode it may delete files there that it did "
             "not write.")
    root, built = _fixture(tmp)
    _put(root, ".claude/rules/security/own.md", "# My own rule\n")
    failures = _expect("--check", root, 1, words)
    for form, folder in built.items():
        failures += _expect("--check of the folder in " + form, root, 1, words, form, folder)
    return failures + _writing_refused(root, (words,))


def _state(folder):
    """{path: kind, or the bytes of a file} for everything under folder."""
    return {rel: (folder / rel).read_bytes() if kind == "file" else kind for rel, kind in entries(folder).items()}


def _row_writes_only_its_own(tmp):
    root, built = _fixture(tmp)
    failures, before = [], _state(root)
    (root / FOLDER_REL / RECORD).unlink()
    if _quiet(guarded, root, False)[0] != 0 or _state(root) != before:
        failures.append("writing the record changed another file, or did not write the same record")
    whole = _state(tmp)
    for form in FORMS:
        for label, out in (("a folder that is there", built[form]),
                           ("a folder in the repository", root / "tests" / "new"),
                           ("a path that is not full", "new")):
            code, text = _quiet(guarded, root, False, form, str(out))
            if code != 2 or "cannot evaluate" not in text or _state(tmp) != whole:
                failures.append("{}: {}: expected exit 2 and nothing written, got {} with {!r}".format(
                    form, label, code, text))
    held = tmp / "held"
    held.write_bytes(b"outside\n")
    (root / FOLDER_REL / RECORD).unlink()
    (root / FOLDER_REL / RECORD).symlink_to(held)
    if _quiet(guarded, root, False)[0] != 2 or held.read_bytes() != b"outside\n":
        failures.append("a record that is a link: expected exit 2 and the file it names unchanged")
    return failures


def _refused(label, tmp, root, words, form=None, out=None):
    """[] when a run that writes exits 2 with words and leaves everything under tmp as it was; else one line."""
    before = _state(tmp)
    code, text = _quiet(guarded, root, False, form, None if out is None else str(out))
    if code == 2 and words in text and _state(tmp) == before:
        return []
    return ["{}: expected exit 2 with {!r} and nothing written, got {} with {!r}{}".format(
        label, words, code, text, "" if _state(tmp) == before else ", and something was written")]


def _row_record_written_shorter(tmp):
    """A record that held more lines is written whole: no old line stays behind the new ones."""
    root, _built = _fixture(tmp)
    before = _state(root)
    lines, write = _record_lines(root)
    write(lines + lines)
    code, text = _quiet(guarded, root, False)
    if code == 0 and _state(root) == before:
        return []
    return ["expected exit 0 and the record of a fresh build, got {} with {!r}{}".format(
        code, text, "" if _state(root) == before else ", and old lines stayed")]


def _row_record_folder_is_a_link(tmp):
    """A link in the place of any folder above the record would take the write out of the repository. write_record is
    also called by itself, because run() judges the last of the three folders before it."""
    failures = []
    for number, rel in enumerate(("tests", "tests/fixtures", FOLDER_REL)):
        here = tmp / str(number)
        root, _built = _fixture(here)
        projects = {form: build(root, form) for form in FORMS}
        (root / FOLDER_REL / RECORD).unlink()
        (root / rel).rename(here / "held")
        (root / rel).symlink_to(here / "held")
        words = "{} is link, not a folder".format(root / rel)
        failures += _refused("a link at " + rel, here, root, words)
        before = _state(here)
        try:
            write_record(root, projects)
            said = "no refusal"
        except CannotEvaluate as exc:
            said = str(exc)
        if said != words or _state(here) != before:
            failures.append("write_record with a link at {}: expected {!r} and nothing written, got {!r}".format(
                rel, words, said))
    return failures


def _row_record_folder_is_a_file(tmp):
    """write_record, called by itself, refuses a file in the place of any folder above the record, and names it."""
    failures = []
    for number, rel in enumerate(("tests", "tests/fixtures", FOLDER_REL)):
        root, _built = _fixture(tmp / str(number))
        (root / rel).rename(tmp / str(number) / "held")
        _put(root, rel, "a file\n")
        try:
            write_record(root, {})
            said = "no refusal"
        except (CannotEvaluate, OSError) as exc:
            said = str(exc)
        words = "{} is file, not a folder".format(root / rel)
        if said != words:
            failures.append("a file at {}: expected {!r}, got {!r}".format(rel, words, said))
    return failures


def _row_out_through_a_link(tmp):
    """A path that lies outside by its name and in the repository through a link is refused."""
    root, _built = _fixture(tmp)
    (tmp / "way").symlink_to(root / "tests")
    return [line for form in FORMS for line in _refused("a link into the repository, " + form, tmp, root,
                                                        "lies in this repository", form, tmp / "way" / "new")]


def _row_repository_through_a_link(tmp):
    """A repository that is itself named through a link still refuses a folder inside it."""
    root, _built = _fixture(tmp)
    (tmp / "alias").symlink_to(root)
    return [line for form in FORMS for line in _refused("a new folder in it, " + form, tmp, tmp / "alias",
                                                        "lies in this repository", form, root / "tests" / "new")]


def _row_out_is_the_repository(tmp):
    """The repository itself is no project folder, for the check either."""
    root, _built = _fixture(tmp)
    return [line for form in FORMS for line in
            _refused("writing, " + form, tmp, root, "lies in this repository", form, root)
            + _expect("--check, " + form, root, 2, "lies in this repository", form, root)]


def _option_row(tmp, words, *calls):
    """main() with each argument list of calls, NEW standing for a folder that is not there: exit 2, the words that
    name the fault, and everything under tmp as it was. The record is taken away first, so that writing it would
    show."""
    root, _built = _fixture(tmp)
    (root / FOLDER_REL / RECORD).unlink()
    before, failures = _state(tmp), []
    for call in calls:
        code, text = _quiet(main, [str(tmp / "new") if word == "NEW" else word for word in call.split()], root)
        if code != 2 or words not in text or _state(tmp) != before:
            failures.append("{}: expected exit 2 with {!r} and nothing written, got {} with {!r}{}".format(
                call, words, code, text, "" if _state(tmp) == before else ", and something was written"))
    return failures


def _row_option_form_unknown(tmp):
    return _option_row(tmp, "'both' is no form: give --form own-copy or --form plugins-only",
                       "--form both --out NEW", "--check --form both --out NEW", "--form both")


def _row_option_form_twice(tmp):
    return _option_row(tmp, "--form is given more than once", "--form own-copy --form plugins-only --out NEW",
                       "--form own-copy --form own-copy --out NEW")


def _row_option_out_twice(tmp):
    return _option_row(tmp, "--out is given more than once", "--form own-copy --out NEW --out NEW",
                       "--form plugins-only --out NEW --out NEW")


def _row_option_out_without_form(tmp):
    return _option_row(tmp, "--out needs a form: give --form own-copy or --form plugins-only", "--out NEW",
                       "--check --out NEW")


def _row_option_form_without_out(tmp):
    return _option_row(tmp, "--form needs --out", "--form own-copy", "--check --form plugins-only")


def _row_option_unknown(tmp):
    return _option_row(tmp, "unrecognized option '--formm'", "--formm", "--form own-copy --out NEW --formm")


def _row_option_out_without_value(tmp):
    return _option_row(tmp, "option needs a value: '--out'", "--form own-copy --out", "--form plugins-only --out",
                       "--form own-copy --out --check")


def _row_option_self_test_with_check(tmp):
    return _option_row(tmp, "--self-test goes with no other option", "--check --self-test")


def rows():
    """{row name: function}, read from this module's own _row_ functions."""
    return {name[len("_row_"):].replace("_", "-"): function for name, function in sorted(globals().items())
            if name.startswith("_row_")}


def run_row(name):
    """The failure lines of one row, run alone in a folder of its own."""
    import tempfile
    with tempfile.TemporaryDirectory(prefix="aiqt-adopted-min-selftest-") as tmp:
        try:
            return rows()[name](Path(tmp))
        except (Exception, SystemExit) as exc:
            return ["raised {}: {}".format(type(exc).__name__, exc)]


def self_test_main():
    failures = []
    if sorted(EXPECTED_ROWS) != sorted(rows()):
        failures.append("the rows are not the expected ones: {}".format(
            ", ".join(sorted(set(EXPECTED_ROWS) ^ set(rows()))) or "a name is listed twice"))
    for name in EXPECTED_ROWS:
        failures += ["{}: {}".format(name, line) for line in run_row(name)]
    if failures:
        print("SELF-TEST FAIL:")
        for line in failures:
            print("  - " + line)
        return 1
    print("SELF-TEST PASS: {} rows".format(len(EXPECTED_ROWS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
