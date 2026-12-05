#!/usr/bin/env python3
"""Python-floor gate (PYTHON-FLOOR): the single source .aiqt/core/python-floor.toml names the Python
floor of the pack's executable tooling, and every other statement of that floor agrees with it.

Legs, in order:
  source         the single source parses, carries exactly its declared keys, and names the decided
                 floor (FLOOR below; a change to either is a reviewed change to both).
  switch         the single source keeps documentation-check at its decided value (DOCUMENTATION_CHECK
                 below, true since the declarations unit switched it on), so turning the documentation
                 check off is a finding (exit 1) and a reviewed change to this gate, never a silent pass.
  pins           every `python-version:` interpreter pin in .github/workflows/*.yml, in PIN_FILES (the
                 shipped adopter CI template and its inline copy) and in every local action file (each
                 action.yml or action.yaml under the tree outside SKIPPED_DIR_NAMES, and the target of
                 each `uses: ./PATH`) equals the floor; each PIN_FILES entry must carry at least one
                 pin. A local `uses: ./PATH` with no action file inside the tree is cannot-evaluate.
                 The leg is a conservative line model, not a YAML parser.
                 Each scanned workflow or action file (not the inline Python copy) is held, line by
                 line, to an enumerated plain grammar; any line outside it is cannot-evaluate (exit 2),
                 naming file and line. The grammar: a blank line; a comment; a `---` that opens the
                 file; a plain key ([A-Za-z0-9_][A-Za-z0-9_.-]*, no quotes, no spaces), optional spaces
                 and a colon, then nothing, a plain scalar (no indicator first, no ': '), a one-line
                 quoted scalar (single-quoted with '' escapes, or double-quoted with no backslash), a
                 one-line flow sequence or mapping of such scalars (no nesting, plain keys, each once),
                 or a block scalar indicator (| or > with optional chomping and indentation
                 indicators), whose body is then skipped only by indentation (each following line that
                 is blank or more indented than the key, or than the `-` of a `- |` entry); and a `- `
                 list item holding one of the same. So an explicit key (`?`) and its value line (`:`),
                 a quoted key or one with a space in it, a double-quoted scalar with a backslash, a
                 quoted scalar that does not close on its line, a plain scalar continued on the next
                 line (a `- ` line more indented than the key or entry of a one-line value included),
                 an anchor, alias, tag or merge key, a nested `- -` sequence, a tab in the
                 indentation and a later document marker are each cannot-evaluate, and so is a key
                 repeated at the same indentation in one block mapping (two with: in one step),
                 compared without regard to case. A file under .github/workflows is scanned when its
                 name ends in .yml or .yaml in any case, and an action file is found by its name in
                 any case.
                 Every line of a scanned file that contains the text python-version (in any
                 case) must be one strict pin line (PIN_LINE_RE): optional space indentation, an
                 optional `- ` list marker, the bare key in lower case, optional spaces, a colon, one
                 or more spaces, exactly one plain, single-quoted or double-quoted scalar of
                 [A-Za-z0-9._+-] characters (matching quotes, nothing inside them but those
                 characters), then optional whitespace and an
                 optional `#` comment. Any other line naming the key (a value on the next line or a
                 block scalar, a quoted key, a flow mapping, an empty value, a concatenated or
                 escaped value, a comment that names the key) is cannot-evaluate (exit 2), never a
                 pass. No line is read as script text: a line inside a block scalar (a run: script,
                 for example) that names the key is judged as written, so it fails closed (exit 2,
                 or a finding when it is itself a strict pin of another version), a disclosed
                 over-rejection. The next non-blank line after a pin (blank lines skipped, comment
                 lines included) more indented than the pin's key, or led by a tab, is
                 cannot-evaluate: it would continue the value (a plain 3.14 continued by `|| 3.12`
                 is a range) or nest under it. In a .yml or .yaml file, a value that opens with a
                 quote or a flow indicator and does not close on its own line is cannot-evaluate. A
                 plain (unquoted) pin of a floor whose text ends in 0 is a finding, since YAML reads
                 a plain 3.20 as the number 3.2.
                 Inside a HOST_JOBS job of HOST_WORKFLOW_REL (.github/workflows/quality.yml), and
                 nowhere else, a pin that is a patch release of the floor (MAJOR.MINOR.PATCH, each
                 component at most four digits, HOST_PATCH_RE) passes only when it equals the
                 python-host-patch that HOST_SOURCE_REL names (the host-patch CI jobs, which
                 tools/check_python_host_pin.py also holds to it); that source is read only for such a
                 pin, and a missing, unreadable or malformed one is cannot-evaluate. The job is the
                 nearest job id at indent 2 above the pin under the top-level jobs: key. Every other
                 pin in any workflow, a PIN_FILES entry or a local action file must equal the floor
                 exactly, so a patch-release pin in another job or file is a finding, as is any other
                 release.
                 The key is found without regard to case, since the runner reads an input by its
                 upper-cased name: a strict pin whose key is in any other case is cannot-evaluate,
                 and so is any line, script text included, that names INPUT_PYTHON-VERSION
                 (in any case), the step environment variable that can also set the input.
                 In every scanned file, a line that still carries a carriage return once its one
                 trailing CR is removed, or carries U+0085, U+2028 or U+2029, is cannot-evaluate: a
                 YAML reader may read each as a line break, and the leg splits only on newline.
                 A step that uses actions/setup-python (the name in any case, any version) is a
                 finding unless a strict pin line sets its python-version input: a pin whose parent
                 line (the nearest earlier line whose first key, after any `- ` marker, starts left
                 of the pin's key, comment lines skipped) is the step's own with: key, so a pin at
                 the column of that with: key (a sibling, which leaves with: empty) is not one. The
                 step runs from its `-` marker line (a with: before the uses: line counts) to the
                 next non-blank line at the same or lesser indentation than that marker; a comment
                 line, at any column, never ends it. A uses: line (the key in any
                 case) that is not one plain or quoted literal, a line that names setup-python
                 anywhere else (a comment or a flow mapping included), and a setup-python uses: line
                 whose `-` marker the line model cannot find are cannot-evaluate; a python-version-file
                 input is already cannot-evaluate as a line that names the key. A literal uses: value
                 that names setup-python in any case, or whose path, split on / with empty parts
                 dropped, begins actions/setup-python, is cannot-evaluate unless it is exactly
                 actions/setup-python@REF or actions/setup-python/PATH@REF in some case (no empty, .
                 or .. path part, no leading or trailing slash, no .git suffix), so another spelling
                 the runner may resolve to the action is never passed over. A with: whose body is a
                 block sequence (its next line a `- ` entry) is cannot-evaluate: it holds no input.
                 A line of a workflow or action file holding a flow mapping with a key named uses
                 (after its first `{`, a key spelled uses in any case, plain or quoted) is
                 cannot-evaluate, naming the line: the leg does not read a step written as a flow
                 mapping, so the action it runs (a local ./PATH included) is never scanned or
                 refused as missing. The line is judged as written, script text included, a
                 disclosed over-rejection.
  guard          each guarded-surfaces entrypoint opens with the canonical refusal guard, AST-matched
                 against GUARD_TEMPLATE with the file's own basename, the floor and its refusal exit (1
                 for an entry also listed in nonblocking-surfaces, otherwise 2); only a module
                 docstring and `from __future__` imports may precede its `import sys`. A HOOK_SURFACES
                 entry (a hook whose events differ in the direction an error must fail) carries the
                 hook form instead, HOOK_GUARD_TEMPLATE: a FLOOR_FAIL_OPEN_MODES tuple literal of
                 sorted, unique mode names between `import sys` and the version test, and under the
                 floor a mode in that literal warns (a systemMessage on stdout, exit 0) while any other
                 argv (a PreToolUse handler, an unknown mode, no mode) refuses with the canonical
                 refusal and exit 2, fixed: exit 1 does not block a PreToolUse call, so a HOOK_SURFACES
                 entry listed in nonblocking-surfaces is cannot-evaluate at the source leg. The hook's
                 own self-test holds the literal equal to its fail-open handlers. Both forms
                 wrap each diagnostic write and its explicit flush (the stderr refusal, and the
                 hook form's stdout warning) in try/except BaseException and exit through
                 os._exit, which skips the interpreter-exit flush of the std streams, so the
                 refusal exit depends on no stream's availability, write or flush; the two
                 retired shapes (the bare write before `raise SystemExit`, and the wrapped write
                 that still ended in `raise SystemExit`, whose exit a failing sys.stderr flush at
                 interpreter exit replaced with CPython's own exit 120) do not match and are
                 findings.
  dynamic        each guarded-surfaces entrypoint, run in a child (-I -B plus each of no flag, -O and
                 -OO) from a fresh empty working directory with sys.version_info patched to each of two
                 versions below the floor, exits with its refusal exit (as for the guard leg) with
                 empty stdout and the exact refusal on stderr, and
                 leaves the working directory empty; the guard prefix alone, run at the floor's .0
                 release and at the real interpreter version, continues. A HOOK_SURFACES entry is also
                 run (no flag, the first patched version) with each FLOOR_FAIL_OPEN_MODES mode, which
                 must exit 0 with the exact warning on stdout and the refusal on stderr, and with
                 DENY_PROBE_MODE, a mode outside the literal, which must refuse with exit 2.
                 The refusal exit may not depend on the diagnostic write or its flush: each
                 entrypoint is also run (no flag, the first patched version) under each
                 STDERR_VECTORS condition (sys.stderr set to None, a sys.stderr whose write
                 raises, a sys.stderr whose write succeeds but whose flush raises, and file
                 descriptor 2 closed before the interpreter starts, which leaves sys.stderr
                 None), and must still exit with its refusal exit with empty stdout and stderr;
                 a HOOK_SURFACES entry must also still warn (exit 0, the exact warning on
                 stdout) under each condition with its first FLOOR_FAIL_OPEN_MODES mode.
  fallback       every .py file outside EXCLUDED_TREES (a directory in SKIPPED_DIR_NAMES is not
                 walked): each handler of an import-time try or try/except* whose body holds an
                 import (an import fallback, such as the shared tooling's tomllib fallback) is either
                 the canonical refusal or a plain fallback. The canonical refusal is a grammar,
                 matched statement by statement (is_canonical_fallback):
                     if <exc>.name != "<module>":   optional; only in `except ModuleNotFoundError as
                         raise                      <exc>` or `except ImportError as <exc>` (a named
                                                    handler) of a plain try, not a try/except* (its
                                                    handler receives an ExceptionGroup, which has no
                                                    .name), and only when the try's body is exactly
                                                    `import <module>` with <module> undotted (the
                                                    module it guards)
                     import os                      required: it binds the os that os._exit reads
                     NAME = "<string literal>"      zero or more; NAME is not os, sys, BaseException
                                                    or tuple
                     try:
                         sys.stderr.write(<message>)
                         sys.stderr.flush()
                     except BaseException:
                         pass
                     os._exit(<code>)               <code> the literal 2 or 1
                 The diagnostic try may instead be the version split the shared tooling uses to
                 choose its message: `if tuple(sys.version_info[:2]) < (<int literal>, ...):`, that
                 one comparison (the guard's own), with an if branch and an else branch that are each
                 exactly that try. <message> is a string literal, an f-string whose replacement
                 fields are each a plain {NAME} with no format spec (a conversion such as !r is
                 allowed), a NAME, or a + concatenation of those, each NAME bound by a binding
                 above. The handler's own `as` name, when it has one, is not os, sys, BaseException
                 or tuple, and the module binds sys by a module-level `import sys` statement that
                 ends before the try begins (an aliased import, one inside a function, class, branch
                 or try, and one after the try do not count). The grammar admits no other call,
                 keyword argument, unpacking, operator or name, so while os, sys, tuple and
                 BaseException name what they normally do (the residual below), evaluating the
                 message and the version test calls no user code:
                 neither can end the process, close a stream or raise an error of its own. A plain
                 fallback holds, at import time, no call, raise, try, with, await, yield or assert,
                 no decorated definition and no class with bases or keywords (`NAME = None`, `pass`,
                 an alternative import, an undecorated def). Any other handler is a finding, so within
                 the judged constructs and the residual below, a retired or altered refusal is a
                 finding: `raise SystemExit`, sys.exit, exit or an aliased exit (a sys.stderr whose
                 flush fails at CPython's interpreter-exit flush of the std streams replaces that
                 exit with the interpreter's own exit 120), an unwrapped write or print (with the
                 stream None the call raises out of the handler and the refusal exit is lost), a
                 re-raise in the diagnostic's handler (exit 1), a missing flush or one before the
                 write (os._exit skips the interpreter-exit flush, so the unflushed diagnostic is
                 lost), a missing os._exit (the handler falls through), a message or version test
                 outside the grammar (a call there can exec a clean exit, close sys.stderr or raise),
                 a re-raise naming another module (the guarded module's own import error is
                 re-raised, exit 1), a re-raise in an unnamed handler, after a from-import or under
                 except* (it reads None.name, re-raises every import error, or reads the missing
                 .name of an ExceptionGroup: exit 1), an `as` name that rebinds os, sys,
                 BaseException or tuple, a sys with no module-level `import sys` before the try (a
                 NameError: exit 1 in the version split, a diagnostic lost inside the wrapping try
                 otherwise), a missing `import os` (a NameError, exit 1) and any extra statement.
                 "Import time" follows _import_time_nodes: a class body runs when its class
                 statement runs and is scanned, as are a def's decorators and a def's or lambda's
                 default values; a function or lambda body (a method's included) runs only when
                 called and is not scanned.
  tomllib        always ON: every tomllib.load and tomllib.loads call in every .py file of the tree (.github,
                 the vendored tree and .baseline included; a directory in SKIPPED_DIR_NAMES is not walked), under
                 every spelling the scan resolves (import tomllib, import tomllib as X, from tomllib import
                 load or loads [as Y], the tomllib._parser submodule, and a module re-export such as
                 _opf_store.tomllib or from M import tomllib), is HANDLED or is classified by one row of
                 the recorded table TOMLLIB_TABLE_REL. HANDLED is decided per class, for each of
                 RecursionError, MemoryError and ValueError, by the FIRST handler that would catch that
                 class at runtime, scanning the innermost enclosing try's clauses in source order and then
                 outward (the try statements holding the call in their body, never a handler, else or
                 finally, inside its own function, lambda or generator expression): a bare except, or a
                 readable class the caught class is a subclass of, alone or in a tuple literal. Readable
                 means a builtin exception name the file never rebinds, or tomllib.TOMLDecodeError spelled
                 through a recognized module (it catches none of the three, so a narrower handler before
                 the covering one is honoured). The deciding handler covers only when the scan can
                 establish it disposes of what it caught: its body is not one pass statement alone and
                 holds no bare raise and no raise of its bound name anywhere, a conditional one included.
                 A handler the scan cannot read (an attribute other than tomllib.TOMLDecodeError, a call,
                 a rebound or unknown name) is never skipped and never covers. Table rows: CALLER names a
                 function in the same file that holds a HANDLED call of it, matched by the spelled call
                 name against the full qualified function name, never its last part alone; EXEMPT gives
                 test-code, self-emitted-bytes, already-validated or valueerror-passthrough. A
                 valueerror-passthrough row records call forms only and is verified: every re-raise in the
                 deciding handler must be exactly the single statement of `if isinstance(<bound name>,
                 ValueError): raise` with no else, so only the ValueError family can escape to the callers
                 the site's own docstring binds, and RecursionError and MemoryError are disposed in the
                 handler body. A form the scan cannot follow (a parser or the module saved, passed or read
                 through getattr, an attribute of a recognized module other than load, loads and
                 TOMLDecodeError, such as tomllib.__dict__, tomllib.__getattribute__ or
                 tomllib._parser.parse_key, from tomllib import *, the module named by a string to
                 import_module, __import__ or find_spec or as a key of sys.modules, globals(), vars() or
                 locals()) is a finding unless an EXEMPT row records it. A row whose count differs from
                 the scan, whose CALLER no longer handles the call, whose valueerror-passthrough shape no
                 longer verifies, or whose function holds nothing unhandled is a finding; a table that
                 does not parse or breaks its schema (a non-string class included) is cannot-evaluate.
                 The scan is static. Residuals, disclosed: a parser re-exported through another module
                 under a name the scan does not resolve (from helper import loads; helper.loads; a module
                 re-exported under an attribute name other than tomllib, as in helper.toml.loads) is not
                 seen; a CALLER row is checked only against its named caller, and a call replaced by
                 another call with the same spelling in the same caller is not detected; like the
                 fallback leg, it walks the working tree, so an untracked .py file is scanned too; and
                 at handler sites with no per-site runtime MemoryError vector (listed in the residue of
                 the commits that added them) this static probe is the only MemoryError guard.
  completeness   ON when the source sets completeness-check = true, as it does since the unit that
                 guarded tools/check_entry_guard.py, the last shipped entrypoint, switched it on (off,
                 an unlisted entrypoint is not a finding). The core-hook, preview-hook, adopter-tool
                 and OPF enforcement deny-hook units and tools/check_entry_guard.py are listed. On,
                 every shipped entrypoint, a .py file git tracks (git ls-files -s -z) outside
                 EXCLUDED_TREES with a module-level `if __name__ == "__main__":`, must be listed in
                 guarded-surfaces. An ignored or untracked file is not shipped and is not counted; a
                 listing git cannot give (no repository, an unreadable index) is cannot-evaluate, and
                 so is a gitlink (a submodule) outside EXCLUDED_TREES and SKIPPED_DIR_NAMES, named,
                 since the listing holds its path and never the files inside it. git runs from
                 CHILD_ENV's pinned PATH with the caller's GIT_* variables dropped and the parent of
                 the tree as a ceiling. A tracked path under a directory named in SKIPPED_DIR_NAMES
                 is not counted, as the fallback and tomllib walks do not enter one: such a directory
                 holds a committed environment, package cache or bytecode, not this repository's
                 own entrypoints.
  documentation  ON (documentation-check = true, held by the switch leg): each DECLARATION_FILES entry
                 must contain "Python <floor> or newer" as many times as DECLARATION_COPIES says
                 (once by default), and each "Python <floor> or|and <word>" in it must be that phrase,
                 so changing or removing one of two copies is a finding.
  claims         ON with the documentation leg: no DECLARATION_FILES entry may name a Python version
                 below the floor (OLDER_CLAIM_RE below), so an older claim beside the floor statement
                 is a finding, naming file and line.

  check_python_floor.py              run every leg over this repository
  check_python_floor.py --self-test  fixture trees for every leg, plus red-on-revert: for each leg, a
                                     copy of this gate with that leg's check removed passes the fixture
                                     the intact gate refuses
  check_python_floor.py [--self-test] --execution-report ABS_PATH
                                     the self-test, also writing the executed check ids as JSON for
                                     tools/check_selftest_execution.py

Exit convention: 0 every enabled leg passes; 1 a finding; 2 usage or cannot-evaluate (a missing,
unreadable or malformed source; a listed or scanned file that is missing, not a regular file, not UTF-8
or does not parse; a child launch failure or timeout; unavailable temporary storage).

DISCLOSED RESIDUAL. The dynamic leg patches sys.version_info inside a child of THIS interpreter. It is a
proxy for a real older interpreter, faithful only for a guard that reads sys.version_info, which is why
the guard leg pins the one canonical form. Each file is compiled whole before its guard runs, so an
interpreter too old to parse a later statement stops with a SyntaxError instead of the refusal; the
dynamic leg sees a compile failure only on the interpreter running it. The completeness scan reads the
git index, not the working tree, and a tracked path under a directory named in SKIPPED_DIR_NAMES is not
counted, so an entrypoint committed under such a directory goes uncounted; the fallback and tomllib
scans still walk the working tree, so an untracked or ignored .py file is judged by them too. The
listing comes from the index but each listed file's content is read from the working tree, so an
unstaged edit (a main block added to or removed from a tracked file) can change the local verdict;
CI reads the committed content. The pins leg is a conservative line model, not a YAML parser: it reads
a workflow or action file only through the enumerated grammar, so a YAML form outside it (an escaped,
quoted or explicit key, an anchor, alias, tag or merge key, a multi-line quoted or flow value) stops
the leg (exit 2), never passes. A block scalar's body is skipped by the YAML indentation rule; a reader
that accepts what the YAML specification rejects (a body line less indented than that rule, for
example) is not modelled. Every line that names the key is still judged as written, script text
included, so script text that names it fails closed, a disclosed over-rejection. The leg checks only
the python-version input of a setup-python step: an update-environment: false input, or an if:
condition that skips the step, can leave another interpreter in use by later steps, and is not
judged. Further disclosed over-rejections, each failing closed (exit 2): a step whose `-` marker
stands alone on its line, a matrix or expression pin even when the matrix holds only the floor, and
a file that opens with a byte-order mark. The line model does not check that one mapping's
indentation is consistent, so a workflow the YAML specification rejects can pass; it runs no
interpreter. What remains: the inline Python copy is read only by the pin rule, not the grammar, so a
multi-line flow value around a pin there is not refused, and its lines are read as written, so a
Python string escape there (a backslash x73 for s, for example) that hides a uses: or setup-python
spelling is not decoded (the canonical-copy check in opf/tools/check_opf_doctor.py, which ties that
copy to the shipped github-actions.yml the grammar does read, covers the shipped file); an
INPUT_PYTHON-VERSION variable whose name is built at run time, not written on a line; the action
run as a fork or copy under a name that does not name setup-python, which is not seen as a
setup-python step; and a remote action, a remote reusable workflow
(owner/repo/.github/workflows/x.yml@ref) and a docker:// image, whose content is not in the tree
and is not read, so a setup-python step inside one is not seen. The leg scans only the files named
above. The documentation leg matches the exact phrase, not its meaning: a sentence that negates it
("do not require Python 3.14 or newer") passes, and the phrase reflowed across a line break is a
finding. A floor statement worded another way ("Python 3.14+", "at least 3.14") is caught only
through the copy count, so it passes when it is added beside the declared copies. The claims leg
reads only the forms OLDER_CLAIM_RE names: the word Python, CPython or Py (Py not after a dot, slash
or hyphen; each optionally followed by "version" or "versions" and by an operator such as >=, the
sign U+2265 or their HTML forms) or the interpreter name pythonM.N, followed by a version M.N, or
followed by at least one space and a major version alone ("Python 3", read as 3.0); an operator
followed by 3.N; and a bare 3.N followed by a plus sign, by "or" or "and" and then "newer", "later",
"above", "higher", "greater" or "up", or by "onward" or "onwards". It does not read a version spelled
in words, one separated from the word by markup other than whitespace and a no-break space, a bare
3.N with none of those after it ("runs on 3.12"), the name python3 with no minor version, a bare
version with a major other than 3, or the later end of a range ("Python 3.11 to 3.13" is a finding
for 3.11 only). It judges every older version it reads, whatever the sentence
says about it, so a sentence that names an older version only to say it is refused is also a finding,
a disclosed over-rejection: state the floor without naming older versions. The fallback leg is a static
AST match, a disclosed residual: it judges only a try whose own body holds an import statement, so a
refusal in another import-time construct (a module-level if, a try around a call such as the MAP_KEYS
binding in tools/gen_rules.py, whose refusal that tool's self-test pins by execution instead) is not
judged. It does not resolve names beyond the bindings it names: an os, sys, tuple or BaseException
rebound after the module-level `import sys` and before the handler runs, the try's own body included
(the grammar refuses such a binding only in the handler's body and its `as` clause, and requires that
an `import sys` precede the try, not that nothing rebinds sys after it), a sys.stderr replaced by an
object whose write or flush runs its own code (the grammar fixes the calls, not the stream; the
wrapping try catches what they raise, but one that ends the process is not seen), an implicit
special-method call that runs user code in a plain fallback (an operator, attribute, subscript or
iteration, f-string formatting through __format__ or a truth test through __bool__, among others), a
metaclass hook of a class whose body holds the fallback, and code an imported module runs (the
handler's `import os` included) are not seen.

Run this gate isolated: python3 -I -B tools/check_python_floor.py
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_python_floor.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import builtins
import importlib.util
import json
import os
import re
import stat
import subprocess
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_REL = ".aiqt/core/python-floor.toml"
CHECKS_MANIFEST = ROOT / "tools" / "selftest_checks.toml"
SUITE_ID = "python-floor-selftest"
# The decided floor. The source leg asserts the single source names it; every other leg reads the
# floor from the single source.
FLOOR = (3, 14)
# The decided value of the documentation-check switch. The switch leg asserts the single source keeps
# it, so turning the documentation check off is a finding and a reviewed change to this gate too.
DOCUMENTATION_CHECK = True
SOURCE_KEYS = {"format-version", "python-floor", "guarded-surfaces", "nonblocking-surfaces",
               "completeness-check", "documentation-check"}
WORKFLOWS_REL = ".github/workflows"
PIN_FILES = ("opf/enforcement/ci/github-actions.yml", "opf/tools/check_opf_doctor.py")
PIN_KEY = "python-version"
# The host-patch CI jobs: inside a HOST_JOBS job of HOST_WORKFLOW_REL, and nowhere else, a pin that is a patch
# release of the floor passes only when it equals the python-host-patch this repository-local source names
# (_host_patch_pin). These names are those of tools/check_python_host_pin.py, whose self-test holds them
# equal (HOST_JOBS, WORKFLOW_REL, SOURCE_REL, PATCH_RE there). The jobs are the OPF job, the git-fixture-env
# core job, then each shard job of the three git-fixture-env config lanes in workflow order: HOST_SHARDS maps
# each lane's suite id to its shard count N, and shard K of N runs as job <suite id>-shard-K-host-patch.
HOST_WORKFLOW_REL = WORKFLOWS_REL + "/quality.yml"
HOST_SHARDS = {"git-fixture-env-config-combined": 12, "git-fixture-env-config-malformed": 12,
               "git-fixture-env-config-system": 19}
HOST_JOBS = ("opf-host-patch", "git-fixture-env-core-host-patch",
             *("{}-shard-{}-host-patch".format(lane, shard) for lane, count in HOST_SHARDS.items()
               for shard in range(1, count + 1)))
HOST_SOURCE_REL = ".aiqt/python-host.toml"
HOST_SOURCE_KEYS = {"format-version", "python-host-patch"}
HOST_PATCH_RE = re.compile(r"([1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})")
# A job id under the top-level jobs: key, a plain key at indent 2, then nothing but an optional comment.
HOST_JOB_RE = re.compile(r"  (?P<id>[A-Za-z_][A-Za-z0-9_-]*) *:(?:[ \t]+#.*|[ \t]*)")
# The step environment variable the Actions toolkit reads the input from ("INPUT_" plus the upper-cased
# name). A line naming it can set the input outside a pin.
INPUT_ENV = "INPUT_" + PIN_KEY.upper()
# The one accepted spelling of a line naming PIN_KEY (fullmatch on a "\n"-split line, one trailing "\r"
# removed). The key matches without regard to case, so a strict pin whose key is not spelled in lower
# case is seen and refused (pin_findings), never passed over. A comment may not carry a character a
# YAML 1.1 reader treats as a line break.
PIN_LINE_RE = re.compile(
    r" *(?:- +)?(?P<key>(?i:python-version)) *: +"
    r"(?:(?P<plain>[A-Za-z0-9._+-]+)|'(?P<single>[A-Za-z0-9._+-]+)'|\"(?P<double>[A-Za-z0-9._+-]+)\")"
    r"(?:[ \t]+#[^\r\x85\u2028\u2029]*|[ \t]*)")
# The key of a line that is not a strict pin, read only to word the refusal: after the indentation and
# any list markers, an optionally quoted key and its colon.
KEY_RE = re.compile(r" *(?:- +)*([\"']?)([^\s\"':#{}\[\],][^\"':#{}\[\],]*?)\1 *:(?=[ \t]|$)")
# A node that opens with a quote or a flow indicator: after the indentation, any list markers, an
# optional plain key with its colon, and optional anchor or tag properties.
NODE_START_RE = re.compile(
    r" *(?:- +)*(?:[A-Za-z0-9_][A-Za-z0-9_.-]* *:[ \t]+)?(?:[&!][^ \t]*[ \t]+)*([\"'\[{].*)")
# Characters a YAML reader may read as a line break that the "\n" split does not: a carriage return
# left inside a line, and the next-line, line-separator and paragraph-separator characters a YAML 1.1
# reader also breaks on. A scanned line that carries one is cannot-evaluate (pin_findings).
LINE_BREAKS = {"\r": "a carriage return", "\x85": "U+0085 (next line)",
               "\u2028": "U+2028 (line separator)", "\u2029": "U+2029 (paragraph separator)"}
SETUP_PYTHON = "actions/setup-python"
# The one accepted spelling of a line whose key is uses: optional space indentation, an optional `- `
# list marker, the bare key in lower case, optional spaces, a colon, one or more spaces, exactly one
# plain, single-quoted or double-quoted literal of [A-Za-z0-9._/@:+~-] characters, then optional
# whitespace and an optional `#` comment.
USES_LINE_RE = re.compile(
    r" *(?:- +)?(?P<key>uses) *: +"
    r"(?:(?P<plain>[A-Za-z0-9./][A-Za-z0-9._/@:+~-]*)|'(?P<single>[A-Za-z0-9._/@:+~-]+)'"
    r"|\"(?P<double>[A-Za-z0-9._/@:+~-]+)\")(?:[ \t]+#.*|[ \t]*)")
# A step's input key: with: alone on its line, after an optional `- ` list marker.
WITH_LINE_RE = re.compile(r" *(?:- +)?(?P<key>with) *:(?:[ \t]+#.*|[ \t]*)")
# A block sequence entry's `-` marker and the spaces after it, up to the entry's first key.
STEP_MARKER_RE = re.compile(r" *- +(?=[^\s#])")
# A line's indentation and any `- ` list markers: its end is the column of the line's first key.
LEAD_RE = re.compile(r" *(?:- +)*")
# A key inside a flow mapping, after a `{` or `,`: an optional explicit-key `?`, a double-quoted,
# single-quoted or plain key, then optional spaces and a colon. Read only to refuse a uses key.
FLOW_KEY_RE = re.compile(
    r"[{,][ \t]*(?:\?[ \t]+)?(?:\"(?P<double>[^\"]*)\"|'(?P<single>(?:[^']|'')*)'"
    r"|(?P<plain>[^\s,\[\]{}:'\"#][^,\[\]{}:#]*?))[ \t]*:")
# The rules this line model adds to the strict pin rule. The self-test's red-on-revert loads a copy of
# this gate through importlib, removes one entry, and shows the reproduction that rule refuses passing.
RULES = frozenset({"grammar", "duplicate-key", "comment-span", "action-files", "local-uses-target",
                   "uses-shape", "with-list", "extension-case", "flow-uses", "with-child"})
# The enumerated plain grammar of a workflow or action file (_grammar_check). A key line: a plain key,
# optional spaces, a colon, then nothing or whitespace and the value.
GRAMMAR_KEY_RE = re.compile(r"(?P<key>[A-Za-z0-9_][A-Za-z0-9_.-]*) *:(?:[ \t]+(?P<value>.*))?")
# A block scalar indicator with optional chomping and indentation indicators, then an optional comment.
BLOCK_INDICATOR_RE = re.compile(r"[|>](?:[1-9][+-]?|[+-][1-9]?)?(?:[ \t]+#.*|[ \t]*)")
# One-line quoted scalars: single-quoted with '' escapes, double-quoted with no backslash at all.
QUOTED_RE = re.compile(r"'(?:[^']|'')*'|\"[^\"\\]*\"")
# What may follow a quoted or flow node on its line: whitespace and an optional comment.
TRAILER_RE = re.compile(r"(?:[ \t]+#.*|[ \t]*)")
# One entry of a one-line flow node: an optional plain key with its colon, an optional quoted or plain
# scalar (no nesting), then the separator or the closing bracket.
FLOW_ENTRY_RE = re.compile(
    r"[ \t]*(?:(?P<key>[A-Za-z0-9_][A-Za-z0-9_.-]*) *:[ \t]+)?"
    r"(?P<node>'(?:[^']|'')*'|\"[^\"\\]*\"|[^\s,\[\]{}#'\"][^,\[\]{}#]*?)?[ \t]*(?P<sep>[,\]}])")
# Characters that may not open a plain scalar (a -, ? or : may, before a non-space).
PLAIN_INDICATORS = "-?:,[]{}#&*!|>'\"%@`"
# The action file names of a local action, in the order the runner looks for them.
ACTION_FILES = ("action.yml", "action.yaml")
# Not shipped (repo-only CI) or byte-exact vendored third-party code under a provenance manifest; .baseline/
# is the shared site template's vendored tooling, pinned by SHA-256 and kept byte-identical to the template
# package, so it cannot carry this repository's guard (the tree holds only its two pins and that tool).
EXCLUDED_TREES = (".github/", "opf/tools/_vendor/", ".baseline/")
SKIPPED_DIR_NAMES = {".git", "__pycache__", ".venv", "venv", "node_modules"}
# The git index mode of a gitlink (a submodule's commit), as git ls-files -s prints it.
GITLINK_MODE = b"160000"
# The install page is generated (tools/gen_draft_site.py), an index.html under its page directory.
DECLARATION_FILES = ("README.md", "docs/development.md", "site/development.html", "site/install/index.html",
                     "INSTALL.md", "opf/spec/OPF-QUICKSTART.md", ".preview/README.md")
# How many times a declaration file states the floor phrase, where that is more than once: each copy is
# counted, so changing or removing one of them is a finding.
# .preview/README.md states it once and quotes it once in the hooks' refusal line.
DECLARATION_COPIES = {".preview/README.md": 2}
# A separator the claims leg reads between words: whitespace, or a no-break space and its HTML forms.
CLAIM_SEP = r"(?:\s|&nbsp;|&#160;)"
# A version operator: >=, =>, ~=, ==, >, the sign U+2265, and their HTML forms.
CLAIM_OP = r"(?:>=|=>|~=|==|>|\u2265|&gt;=|&gt;|&ge;|&#8805;|&#x2265;)"
# The word before a version: Python or CPython, or Py when no dot, slash or hyphen precedes it (so a
# file name such as x.py is not read), then optionally "version" or "versions" and an operator.
CLAIM_WORD = (r"(?:(?<![A-Za-z0-9_])c?python|(?<![A-Za-z0-9_./-])py)(?:{0}*versions?)?{0}*(?:{1}{0}*)?v?"
              .format(CLAIM_SEP, CLAIM_OP))
# A Python version a declaration file names (the claims leg): the word, then a version M.N (the
# interpreter name pythonM.N included); the word, at least one separator, then a major version alone
# ("Python 3"); an operator then 3.N; or a bare 3.N followed by a plus sign, an "or newer" style
# phrase or "onward".
OLDER_CLAIM_RE = re.compile(
    r"(?i)" + CLAIM_WORD + r"(?P<major>[0-9]+)\.(?P<minor>[0-9]+)"
    r"|(?:(?<![A-Za-z0-9_])c?python|(?<![A-Za-z0-9_./-])py)(?:" + CLAIM_SEP + r"+versions?)?"
    + CLAIM_SEP + r"+(?:" + CLAIM_OP + CLAIM_SEP + r"*)?v?(?P<only>[0-9]+)(?![0-9]|\.[0-9])"
    r"|" + CLAIM_OP + CLAIM_SEP + r"*v?(?P<op>3)\.(?P<op_minor>[0-9]+)"
    r"|(?<![0-9.])(?P<bare>3)\.(?P<bare_minor>[0-9]+)(?=\+|" + CLAIM_SEP + r"+(?:(?:or|and)" + CLAIM_SEP
    + r"+(?:newer|later|above|higher|greater|up)|onwards?)\b)")
# A repo-relative .py path. Each segment opens with at most one dot (a hidden directory such as .preview
# or the .aiqt/ source tree) and then a letter, digit or underscore, so the pattern itself refuses an
# empty, . or .. segment and a leading /. load_source also refuses a . or .. segment by splitting on /,
# a second layer.
SURFACE_RE = re.compile(r"\.?[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/\.?[A-Za-z0-9_][A-Za-z0-9_.-]*)*\.py")
# At most four digits in each component, as HOST_PATCH_RE: a longer component past CPython's int-string
# limit would make int() raise ValueError, a traceback in place of cannot-evaluate.
FLOOR_RE = re.compile(r"([1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})")
FLAG_SETS = ((), ("-O",), ("-OO",))
CHILD_TIMEOUT = 60
CONTINUED = "CONTINUED"
# The canonical guard. The CLI form: stdout stays empty and the process exits 2 (cannot evaluate). A
# nonblocking-surfaces entry exits 1 instead: it is a hook whose event reads exit 2 as a block (a Stop
# hook's exit 2 blocks the stop, and the guard runs before the hook's own block cap).
REFUSAL_EXIT = 2
NONBLOCKING_EXIT = 1
# The refusal exit survives a failing diagnostic stream end to end. The stderr write and its
# explicit flush are wrapped in try/except BaseException: sys.stderr can be None (Python leaves it
# None when file descriptor 2 is invalid at interpreter startup), its write can raise, and its
# flush can raise; an unwrapped write error escaping the guard once turned the refusal exit into
# exit 1, which a PreToolUse hook event reads as non-blocking (fail open). The exit is os._exit,
# no longer `raise SystemExit`: SystemExit unwinds into CPython's interpreter-exit flush of the std
# streams, and a sys.stderr whose flush fails there replaced the refusal exit with the
# interpreter's own exit 120, so wrapping the write alone still lost the code to a failing flush.
# os._exit skips that exit-time flush, and it loses no buffered output the explicit flush did not
# already hand over: the guard leg pins this guard to the top of the file (only a docstring and
# `from __future__` imports may precede its `import sys`), so when it exits, nothing else has run
# and nothing else has buffered output, and `import sys` and `import os` write nothing. The
# observed exit code is the same under runpy (the dynamic leg's child) and in a plain subprocess
# (how Claude Code runs a hook): neither intercepts os._exit, and neither caught the top-level
# SystemExit either, so the change removes no interception point.
GUARD_TEMPLATE = '''import sys

if tuple(sys.version_info[:2]) < ({major}, {minor}):
    import os
    try:
        sys.stderr.write(
            "error: {name} requires Python {major}.{minor} or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit({code})
'''
# The hook form, for HOOK_SURFACES only: the hook's events differ in the direction an error must fail, so
# a mode named in the FLOOR_FAIL_OPEN_MODES literal (a Stop-type, SessionStart, TeammateIdle,
# UserPromptSubmit, PostToolUse or PostToolUseFailure handler, or a note-only PreToolUse handler) warns on
# exit 0, never blocking, and every other argv (any other PreToolUse handler, an unknown mode, no mode)
# fails closed with the canonical refusal and exit 2. That
# exit is fixed, never {code}: Claude Code reads exit 1 as a non-blocking error and lets a PreToolUse call
# proceed, so load_source refuses a HOOK_SURFACES entry listed in nonblocking-surfaces. Both the
# stderr refusal and the stdout warning are best-effort writes, each flushed inside its own
# try/except BaseException, and both paths exit through os._exit, which skips the interpreter-exit
# flush of the std streams (see the GUARD_TEMPLATE comment; here too nothing runs before the
# guard, so os._exit loses no other buffered output, and the stdout warning is already flushed):
# the exits above hold even when a stream is closed, missing, failing on write or failing on
# flush, and the warning reaches stdout whenever stdout accepts the write and the flush.
HOOK_GUARD_TEMPLATE = '''import sys

FLOOR_FAIL_OPEN_MODES = {modes}

if tuple(sys.version_info[:2]) < ({major}, {minor}):
    import os
    _floor_refusal = (
        "error: {name} requires Python {major}.{minor} or newer; this is Python %d.%d.%d (%s). "
        "Nothing was run (cannot evaluate).\\n"
        % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
    try:
        sys.stderr.write(_floor_refusal)
        sys.stderr.flush()
    except BaseException:
        pass
    if len(sys.argv) > 1 and sys.argv[1] in FLOOR_FAIL_OPEN_MODES:
        try:
            import json
            sys.stdout.write(json.dumps(dict(systemMessage=(
                "AIQT guardrail: the %s check could not run (%s); surfacing a warning rather than blocking "
                "(non-blocking by design on this event)." % (sys.argv[1], _floor_refusal.strip())))) + "\\n")
            sys.stdout.flush()
        except BaseException:
            pass
        os._exit(0)
    os._exit(2)
'''
HOOK_SURFACES = (".aiqt/core/hooks/scripts/aiqt_hooks.py",
                 "plugin/aiqt-hooks/hooks/scripts/aiqt_hooks.py")
MODES_NAME = "FLOOR_FAIL_OPEN_MODES"
MODE_RE = re.compile(r"[a-z][a-z0-9_]*")
DENY_PROBE_MODE = "floor_deny_probe"
# Child programs. sys.version_info is replaced by a plain tuple before the entrypoint (or the guard
# prefix) runs; the guard reads only sys.version_info, so the tuple stands in for an older interpreter.
REFUSAL_CHILD = (
    "import runpy, sys\n"
    "path = sys.argv[1]\n"
    "version = tuple(int(part) for part in sys.argv[2].split('.'))\n"
    "sys.argv = [path] + sys.argv[3:]\n"
    "sys.version_info = version + ('final', 0)\n"
    "runpy.run_path(path, run_name='__main__')\n")
# The guard prefix reaches the boundary child on its standard input, read whole as UTF-8 before the
# prefix runs, never as an argument: a prefix carries the entrypoint's module docstring, and an
# argument over the kernel's per-argument limit (131072 bytes on Linux) or over the total argument
# limit fails the launch itself, so a long docstring once turned this leg into cannot-evaluate.
BOUNDARY_CHILD = (
    "import sys\n"
    "prefix, version = sys.stdin.buffer.read().decode('utf-8'), sys.argv[1]\n"
    "if version != 'real':\n"
    "    sys.version_info = tuple(int(part) for part in version.split('.')) + ('final', 0)\n"
    "exec(compile(prefix, '<guard prefix>', 'exec'), {'__name__': '__main__'})\n"
    "print('" + CONTINUED + "')\n")
# The stderr-unavailable vectors: the refusal exit may not depend on the diagnostic write or on
# the stream's later flush. none runs the entrypoint with sys.stderr set to None (what Python
# leaves when file descriptor 2 is invalid at interpreter startup); raises with a sys.stderr
# whose write raises; flushraises with a sys.stderr whose write succeeds but whose flush raises,
# the stream shape that turned `raise SystemExit` into the interpreter's own exit 120 when CPython
# flushed the std streams at interpreter exit (the guard now flushes inside its try and exits
# through os._exit, which skips that exit-time flush); and closed in a fresh interpreter started
# with file descriptor 2 closed, so Python itself sets sys.stderr to None.
STDERR_VECTORS = ("none", "raises", "flushraises", "closed")
STDERR_VECTOR_LABELS = {"none": "sys.stderr set to None",
                        "raises": "a sys.stderr whose write raises",
                        "flushraises": "a sys.stderr whose write succeeds but whose flush raises",
                        "closed": "file descriptor 2 closed at interpreter startup"}
BROKEN_STDERR_CHILD = (
    "import runpy, sys\n"
    "path, vector = sys.argv[1], sys.argv[3]\n"
    "version = tuple(int(part) for part in sys.argv[2].split('.'))\n"
    "sys.argv = [path] + sys.argv[4:]\n"
    "sys.version_info = version + ('final', 0)\n"
    "class _BrokenStderr:\n"
    "    def write(self, text):\n"
    "        raise OSError('stderr unavailable')\n"
    "    def flush(self):\n"
    "        pass\n"
    "class _FlushRaisesStderr:\n"
    "    def write(self, text):\n"
    "        return len(text)\n"
    "    def flush(self):\n"
    "        raise OSError('stderr flush failed')\n"
    "sys.stderr = None if vector == 'none' else (\n"
    "    _FlushRaisesStderr() if vector == 'flushraises' else _BrokenStderr())\n"
    "runpy.run_path(path, run_name='__main__')\n")
# Closes file descriptor 2, then replaces the process with a fresh interpreter running the -c
# program in argv[1] (REFUSAL_CHILD) with the remaining arguments: that interpreter starts with
# no usable file descriptor 2, so it initializes sys.stderr to None itself.
CLOSED_FD2_CHILD = (
    "import os, sys\n"
    "os.close(2)\n"
    "os.execv(sys.executable, [sys.executable, '-I', '-B', '-c'] + sys.argv[1:])\n")
CHILD_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}


class CannotEvaluate(Exception):
    """An input this gate cannot read or interpret; reported as exit 2, never as a pass."""


def _read_text(path):
    """Read a regular, non-symlink UTF-8 file, or raise CannotEvaluate."""
    try:
        mode = os.lstat(path).st_mode
    except OSError as exc:
        raise CannotEvaluate("{}: cannot stat: {}".format(path, exc))
    if not stat.S_ISREG(mode):
        raise CannotEvaluate("{}: not a regular file".format(path))
    try:
        return Path(path).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CannotEvaluate("{}: cannot read as UTF-8: {}".format(path, exc))


def load_source(root):
    """Parse and schema-check the single source; return its normalized fields."""
    try:
        data = tomllib.loads(_read_text(root / SOURCE_REL))
    except (tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        # tomllib raises a bare ValueError on an over-long integer literal, RecursionError on deep nesting or
        # (CPython 3.14.8 on) a key of more than 1000 dotted parts, and MemoryError on a many-part key under a
        # memory limit: each is exit 2.
        raise CannotEvaluate("{}: does not parse: {}".format(SOURCE_REL, exc))
    if set(data) != SOURCE_KEYS:
        raise CannotEvaluate("{}: keys {} (want exactly {})".format(
            SOURCE_REL, sorted(data), sorted(SOURCE_KEYS)))
    if type(data["format-version"]) is not int or data["format-version"] != 1:
        raise CannotEvaluate("{}: format-version must be the integer 1".format(SOURCE_REL))
    floor_text = data["python-floor"]
    match = FLOOR_RE.fullmatch(floor_text) if isinstance(floor_text, str) else None
    if match is None:
        raise CannotEvaluate("{}: python-floor must be a \"MAJOR.MINOR\" string with at most four digits in "
                             "each component, got {!r:.60}".format(SOURCE_REL, floor_text))
    for key in ("completeness-check", "documentation-check"):
        if type(data[key]) is not bool:
            raise CannotEvaluate("{}: {} must be a boolean".format(SOURCE_REL, key))
    surfaces = data["guarded-surfaces"]
    if not isinstance(surfaces, list) or not all(isinstance(item, str) for item in surfaces):
        raise CannotEvaluate("{}: guarded-surfaces must be a list of strings".format(SOURCE_REL))
    nonblocking = data["nonblocking-surfaces"]
    if not isinstance(nonblocking, list) or not all(isinstance(item, str) for item in nonblocking):
        raise CannotEvaluate("{}: nonblocking-surfaces must be a list of strings".format(SOURCE_REL))
    if nonblocking != sorted(set(nonblocking)) or not set(nonblocking) <= set(surfaces):
        raise CannotEvaluate("{}: nonblocking-surfaces must be sorted, unique and each listed in "
                             "guarded-surfaces".format(SOURCE_REL))
    hooks = sorted(set(nonblocking) & set(HOOK_SURFACES))
    if hooks:
        raise CannotEvaluate("{}: nonblocking-surfaces lists the hook surface(s) {}, whose hook form "
                             "refuses a PreToolUse, unknown or missing mode with exit 2, fixed (exit 1 "
                             "does not block a PreToolUse call)".format(SOURCE_REL, ", ".join(hooks)))
    for item in surfaces:
        if not SURFACE_RE.fullmatch(item) or any(part in (".", "..") for part in item.split("/")):
            raise CannotEvaluate("{}: guarded-surfaces entry {!r} is not a repo-relative .py path"
                                 .format(SOURCE_REL, item))
    if surfaces != sorted(set(surfaces)):
        raise CannotEvaluate("{}: guarded-surfaces must be sorted and unique".format(SOURCE_REL))
    for item in surfaces:
        _read_text(root / item)
    return {"floor": (int(match.group(1)), int(match.group(2))), "surfaces": tuple(surfaces),
            "nonblocking": frozenset(nonblocking), "completeness": data["completeness-check"],
            "documentation": data["documentation-check"]}


def source_findings(source):
    if source["floor"] != FLOOR:
        return ["{}: python-floor is {}.{}, but the decided floor is {}.{}".format(
            SOURCE_REL, *source["floor"], *FLOOR)]
    return []


def switch_findings(source):
    if source["documentation"] != DOCUMENTATION_CHECK:
        return ["{}: documentation-check is {}, but its decided value is {} (DOCUMENTATION_CHECK in "
                "tools/check_python_floor.py); changing it is a reviewed change to this gate".format(
                    SOURCE_REL, *("true" if value else "false"
                                  for value in (source["documentation"], DOCUMENTATION_CHECK)))]
    return []


def load_host_patch(root):
    """The python-host-patch that HOST_SOURCE_REL names, schema-checked: a missing, unreadable or malformed
    source is cannot-evaluate, never a pass."""
    try:
        data = tomllib.loads(_read_text(root / HOST_SOURCE_REL))
    except tomllib.TOMLDecodeError as exc:
        raise CannotEvaluate("{}: does not parse: {}".format(HOST_SOURCE_REL, exc))
    # tomllib also raises a BARE ValueError on an integer literal past CPython's int-string limit, a
    # RecursionError on a deeply nested array or inline table or, in a release that bounds key depth, on a
    # key of more than 1000 dotted parts, and a MemoryError on a source too large for the memory left:
    # each is cannot-evaluate, never a traceback.
    except (ValueError, RecursionError, MemoryError) as exc:
        raise CannotEvaluate("{}: does not parse ({}): {}".format(HOST_SOURCE_REL, type(exc).__name__,
                                                                     exc))
    patch = data.get("python-host-patch")
    if set(data) != HOST_SOURCE_KEYS or type(data["format-version"]) is not int \
            or data["format-version"] != 1 or not isinstance(patch, str) \
            or HOST_PATCH_RE.fullmatch(patch) is None:
        raise CannotEvaluate("{}: want exactly format-version = 1 and python-host-patch = "
                             "\"MAJOR.MINOR.PATCH\"".format(HOST_SOURCE_REL))
    return patch


def _workflow_job(lines):
    """The id of the job the last of lines sits in: the nearest earlier job id at indent 2 (HOST_JOB_RE)
    under a top-level jobs: line, or None when the line sits elsewhere or an indent-2 line above it is not a
    plain job id."""
    job = None
    for text in reversed(lines[:-1]):
        stripped = text.strip(" \t")
        if not stripped or stripped.startswith("#"):
            continue
        indent = _indent(text)
        if indent == 0:
            return job if text.split("#", 1)[0].rstrip(" \t") == "jobs:" else None
        if indent == 2 and job is None:
            header = HOST_JOB_RE.fullmatch(text)
            if header is None:
                return None
            job = header.group("id")
    return None


def _host_patch_pin(root, rel, lines, value, want, host):
    """Whether a pin that differs from the floor is the host patch: rel is HOST_WORKFLOW_REL, the pin, the
    last of lines, sits in a HOST_JOBS job, value is a patch release of the floor, and it equals the
    python-host-patch HOST_SOURCE_REL names. The source is read only here, once per run (cached in host), so
    it is cannot-evaluate only when such a pin needs it."""
    if rel != HOST_WORKFLOW_REL or _workflow_job(lines) not in HOST_JOBS \
            or not value.startswith(want + ".") or HOST_PATCH_RE.fullmatch(value) is None:
        return False
    if "patch" not in host:
        host["patch"] = load_host_patch(root)
    return value == host["patch"]


def pin_findings(root, floor):
    want = "%d.%d" % floor
    try:
        names = sorted(os.listdir(root / WORKFLOWS_REL))
    except OSError as exc:
        raise CannotEvaluate("{}: cannot list: {}".format(WORKFLOWS_REL, exc))
    targets = [(WORKFLOWS_REL + "/" + name, False) for name in names
               if _yaml_name(name)]
    targets += [(rel, True) for rel in PIN_FILES]
    if "action-files" in RULES:
        targets += [(rel, False) for rel in _action_files(root)]
    findings, seen, host = [], set(), {}
    while targets:
        rel, required = targets.pop(0)
        if rel in seen:
            continue
        seen.add(rel)
        pins = 0
        yaml_file = _yaml_name(rel)
        # pin: (key column, line number) of the last strict pin until the next non-blank line is
        # judged. No line is skipped as block scalar text: every line naming the key is judged.
        pin = None
        lines, pin_lines = [], set()
        for number, line in enumerate(_read_text(root / rel).split("\n"), 1):
            line = line[:-1] if line.endswith("\r") else line
            lines.append(line)
            for char, label in LINE_BREAKS.items():
                if char in line:
                    raise CannotEvaluate(
                        "{}:{}: carries {}, which a YAML reader may read as a line break; this line "
                        "model splits only on newline and cannot evaluate the file, so remove it"
                        .format(rel, number, label))
            if not line.strip(" \t"):
                continue
            indent = len(line) - len(line.lstrip(" "))
            deeper = line[indent] == "\t"
            if pin is not None:
                if indent > pin[0] or deeper:
                    raise CannotEvaluate(
                        "{}:{}: more indented than the python-version pin on line {} (a continuation "
                        "or nested value this gate cannot judge); write the pin on one line as "
                        "python-version: 'X.Y'".format(rel, number, pin[1]))
                pin = None
            if not _names(line, PIN_KEY):
                node = NODE_START_RE.fullmatch(line) if yaml_file else None
                if node is not None and not _closes_on_line(node.group(1)):
                    raise CannotEvaluate("{}:{}: a quoted or flow value continues past its line; "
                                         "this line model cannot follow it".format(rel, number))
                continue
            match = PIN_LINE_RE.fullmatch(line)
            if match is None or match.group("key") != PIN_KEY or _names(line, INPUT_ENV):
                raise CannotEvaluate(_refusal(rel, number, line))
            pin = (match.start("key"), number)
            pins += 1
            pin_lines.add(number)
            plain = match.group("plain")
            value = next(group for group in match.group("plain", "single", "double")
                         if group is not None)
            if value != want and not _host_patch_pin(root, rel, lines, value, want, host):
                findings.append("{}:{}: python-version {!r} differs from the floor {!r}".format(
                    rel, number, value, want))
            elif value == want and plain is not None and want.endswith("0"):
                findings.append("{}:{}: python-version {} is unquoted; YAML reads it as a number, so "
                                "quote it as '{}'".format(rel, number, value, want))
        if required and not pins:
            findings.append("{}: carries no python-version pin (want {!r})".format(rel, want))
        findings.extend(_setup_python_findings(rel, lines, pin_lines))
        if yaml_file:
            _flow_uses_check(rel, lines)
            _grammar_check(rel, lines)
            targets += [(target, False) for target in _local_targets(root, rel, lines)]
    return findings


def _yaml_name(name):
    """Whether a file name ends in .yml or .yaml, without regard to case: a file the runner may read as
    a workflow is scanned, never skipped."""
    return (name.lower() if "extension-case" in RULES else name).endswith((".yml", ".yaml"))


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _parent(lines, index):
    """Index of the nearest earlier non-blank, non-comment line less indented than lines[index], or
    None."""
    for back in range(index - 1, -1, -1):
        text = lines[back]
        if text.strip(" \t") and not text.lstrip(" \t").startswith("#") \
                and _indent(text) < _indent(lines[index]):
            return back
    return None


def _key_parent(lines, index):
    """Index of the nearest earlier non-blank, non-comment line whose first key (after any `- `
    marker) starts left of the first key of lines[index], or None: the key lines[index] nests under. A
    key at the same column, on a `- ` line or not, is its sibling in one mapping, never its parent."""
    column = LEAD_RE.match(lines[index]).end()
    for back in range(index - 1, -1, -1):
        text = lines[back]
        if text.strip(" \t") and not text.lstrip(" \t").startswith("#") \
                and LEAD_RE.match(text).end() < column:
            return back
    return None


def _flow_uses_check(rel, lines):
    """Refuse a line that holds a flow mapping with a key named uses (any case, plain or quoted): this
    line model does not read a step written as a flow mapping, so it can neither judge nor scan the
    action that step runs, a local ./PATH included. Every line is judged as written, script text too."""
    if "flow-uses" not in RULES:
        return
    for index, line in enumerate(lines):
        start = line.find("{")
        for key in (FLOW_KEY_RE.finditer(line, start) if start >= 0 else ()):
            name = next(group for group in key.group("double", "single", "plain")
                        if group is not None).strip(" \t")
            if name.lower() == "uses" or name.upper() == "USES":
                raise CannotEvaluate(
                    "{}:{}: a flow mapping with the key {}, a step written as a flow mapping; this "
                    "line model does not read one, so it cannot judge or scan the action it runs (a "
                    "local ./PATH included); write the step as a block mapping, - uses: owner/action@ref"
                    .format(rel, index + 1, name))


def _setup_python_findings(rel, lines, pin_lines):
    """Each step that uses actions/setup-python must set its python-version input on a strict pin line
    (pin_lines, 1-based) whose parent line (_key_parent) is the step's own with: key; a step without one
    is a finding,
    since the action then falls back to another interpreter. What the line model cannot judge is
    cannot-evaluate: a uses: line that is not one plain or quoted literal, a line that names
    setup-python outside such a line, a setup-python uses: line whose `-` marker it cannot find, a uses:
    value that names setup-python in another shape (_setup_python_action), and a with: whose body is a
    block sequence."""
    findings = []
    for index, line in enumerate(lines):
        number = index + 1
        with_key = WITH_LINE_RE.fullmatch(line) if "with-list" in RULES else None
        child = with_key and next((text for text in lines[index + 1:] if text.strip(" \t")
                                   and not text.lstrip(" \t").startswith("#")), None)
        if child and _indent(child) >= with_key.start("key") \
                and (child.lstrip(" ") == "-" or child.lstrip(" ").startswith("- ")):
            raise CannotEvaluate(
                "{}:{}: a with: whose body is a block sequence (a `- ` entry), not a mapping of inputs; "
                "a pin inside it sets no input, so this line model cannot evaluate the step; write "
                "with: then python-version: 'X.Y' with no `- ` marker".format(rel, number))
        key = KEY_RE.match(line)
        uses = key is not None and (key.group(2).lower() == "uses" or key.group(2).upper() == "USES")
        match = USES_LINE_RE.fullmatch(line) if uses else None
        if uses and match is None:
            raise CannotEvaluate(
                "{}:{}: a uses: line that is not one plain or quoted literal (an anchor, alias, tag, "
                "escape, block scalar, empty value or a key in another case); this line model cannot "
                "judge which action it runs, so write it as uses: owner/action@ref".format(rel, number))
        if match is None:
            if _names(line, "setup-python"):
                raise CannotEvaluate(
                    "{}:{}: names setup-python outside a literal uses: line (a comment, a flow mapping, "
                    "a continued value or another key); this line model cannot judge whether a step "
                    "runs it, so name it only in uses: actions/setup-python@REF".format(rel, number))
            continue
        value = next(group for group in match.group("plain", "single", "double") if group is not None)
        if not _setup_python_action(rel, number, value):
            continue
        column = match.start("key")
        if column > _indent(line):
            dash = index
        else:
            dash = _parent(lines, index)
            marker = STEP_MARKER_RE.match(lines[dash]) if dash is not None else None
            if marker is None or marker.end() != column:
                raise CannotEvaluate(
                    "{}:{}: a setup-python uses: line whose step `-` marker this line model cannot "
                    "find; write the step as a block sequence entry".format(rel, number))
        end = next((fwd for fwd in range(index + 1, len(lines)) if lines[fwd].strip(" \t")
                    and not ("comment-span" in RULES and lines[fwd].lstrip(" \t").startswith("#"))
                    and _indent(lines[fwd]) <= _indent(lines[dash])), len(lines))
        pinned = False
        for pin_index in range(dash, end):
            if pin_index + 1 not in pin_lines:
                continue
            parent = _key_parent(lines, pin_index) if "with-child" in RULES \
                else _parent(lines, pin_index)
            with_key = WITH_LINE_RE.fullmatch(lines[parent]) if parent is not None else None
            if parent is not None and parent >= dash and with_key is not None \
                    and with_key.start("key") == column:
                pinned = True
        if not pinned:
            findings.append(
                "{}:{}: a step that uses actions/setup-python sets no python-version input (no strict "
                "pin line directly under the step's with:), so the action falls back to another "
                "interpreter; add python-version: 'X.Y' under its with:".format(rel, number))
    return findings


def _setup_python_action(rel, number, value):
    """Whether a literal uses: value runs actions/setup-python. A value that names setup-python in any
    case, or whose path split on / with empty parts dropped begins actions/setup-python, must be exactly
    actions/setup-python@REF or actions/setup-python/PATH@REF (any case; no empty, . or .. path part, no
    .git suffix) or it is cannot-evaluate: the runner may resolve another spelling to the action."""
    if "uses-shape" not in RULES:
        action = value.split("@", 1)[0].lower()
        return action == SETUP_PYTHON or action.startswith(SETUP_PYTHON + "/")
    path, at, ref = value.partition("@")
    parts, wanted = path.lower().split("/"), SETUP_PYTHON.split("/")
    if not _names(value, "setup-python") and [part for part in parts if part][:2] != wanted:
        return False
    if at and ref and "@" not in ref and parts[:2] == wanted and not path.lower().endswith(".git") \
            and all(part and part not in (".", "..") for part in parts):
        return True
    raise CannotEvaluate(
        "{}:{}: a uses: value {!r} that names setup-python but is not exactly actions/setup-python@REF "
        "or actions/setup-python/PATH@REF (a leading, doubled or trailing slash, a .git suffix, another "
        "owner or name); the runner may resolve it to the action, so this line model cannot evaluate "
        "the step; write uses: actions/setup-python@REF".format(rel, number, value))


def _plain_scalar(text, flow):
    """Whether text (its comment removed) is one plain scalar: it does not open with an indicator, and
    holds no ': ', no trailing colon and, inside a flow node, none of ,[]{}."""
    if not text or text != text.strip(" \t"):
        return False
    if text[0] in PLAIN_INDICATORS and not (text[0] in "-?:" and len(text) > 1 and text[1] not in " \t"):
        return False
    if ": " in text or ":\t" in text or text.endswith(":"):
        return False
    return not (flow and any(char in text for char in ",[]{}"))


def _flow_node(text):
    """Whether text is one single-line flow sequence or mapping of plain or quoted scalars (no nesting,
    no escapes; a mapping entry is keyed by a plain key, each key once), then an optional comment."""
    close, index, keys = "]" if text[0] == "[" else "}", 1, set()
    while True:
        entry = FLOW_ENTRY_RE.match(text, index)
        if entry is None:
            return False
        key, node = entry.group("key"), entry.group("node")
        if close == "]" and key is not None or close != "]" and node is not None and key is None:
            return False
        if key is not None:
            if key.lower() in keys:
                return False
            keys.add(key.lower())
        if node is not None and node[0] not in "'\"" and not _plain_scalar(node.strip(" \t"), True):
            return False
        index = entry.end()
        if entry.group("sep") != ",":
            return entry.group("sep") == close and TRAILER_RE.fullmatch(text, index) is not None


def _value_shape(text):
    """The shape of the value after `key:` or `- ` (no leading whitespace): "empty", "scalar",
    "block" (a block scalar indicator) or None, outside the enumerated grammar."""
    if not text or text.startswith("#"):
        return "empty"
    if text[0] in "|>":
        return "block" if BLOCK_INDICATOR_RE.fullmatch(text) else None
    if text[0] in "'\"":
        quoted = QUOTED_RE.match(text)
        return "scalar" if quoted and TRAILER_RE.fullmatch(text, quoted.end()) else None
    if text[0] in "[{":
        return "scalar" if _flow_node(text) else None
    return "scalar" if _plain_scalar(re.split(r"[ \t]#", text, maxsplit=1)[0].rstrip(" \t"), False) \
        else None


def _grammar_refusal(rel, number, text):
    """The cannot-evaluate error for a line outside the enumerated grammar; text follows any `- `."""
    if text.startswith("?"):
        what = "an explicit key (a line led by ?)"
    elif text.startswith(":"):
        what = "the value line of an explicit key (a line led by :)"
    elif text.startswith(("---", "...")):
        what = "a document marker after the start of the file"
    elif text == "-" or text.startswith(("- ", "-\t")):
        what = "a nested block sequence on one line"
    elif text.startswith("<<"):
        what = "a merge key"
    elif text[:1] in "'\"" and re.match(r"('[^']*'|\"[^\"]*\") *:(?:[ \t]|$)", text):
        what = "a quoted key"
    elif "\\" in text and "\"" in text:
        what = "a double-quoted scalar with a backslash escape"
    elif re.match(r"(?:[&*!]|[^:]*:[ \t]+[&*!])", text):
        what = "an anchor, an alias or a tag"
    elif re.match(r"[^:'\"#]* [^:'\"#]*:(?:[ \t]|$)", text):
        what = "a key with a space in it"
    elif re.search(r"(?:^|[ \t\[{,:])['\"]", text):
        what = "a quoted scalar that does not close on its line"
    else:
        what = "a line outside the enumerated plain grammar"
    return CannotEvaluate(
        "{}:{}: {}; this line model reads only plain keys, one-line plain, quoted or flow values, "
        "and block scalars skipped by indentation, so it cannot evaluate the file".format(
            rel, number, what))


def _grammar_check(rel, lines):
    """Hold every line of a workflow or action file to the enumerated plain grammar (module docstring):
    a block scalar's body is skipped only by indentation, a document marker may only open the file, and
    a key repeated in one block mapping is refused. Any other line is cannot-evaluate."""
    body, stack, started, scalar = None, [], False, None
    for index, line in enumerate(lines):
        number, content = index + 1, line.lstrip(" ")
        indent = len(line) - len(content)
        if body is not None:
            if not content.strip(" \t") or indent > body:
                continue
            body = None
        if not content.strip(" \t") or content.startswith("#"):
            continue
        if "grammar" in RULES and content.startswith("\t"):
            raise CannotEvaluate("{}:{}: a tab in the indentation; this line model cannot evaluate "
                                 "the file".format(rel, number))
        if content.startswith("---") and TRAILER_RE.fullmatch(content, 3) and not started:
            started = True
            continue
        started = True
        column, text, item = indent, content, False
        if "grammar" in RULES and scalar is not None and indent > scalar[0] \
                and (content == "-" or content.startswith("- ")):
            raise CannotEvaluate(
                "{}:{}: a plain scalar continued on the next line (a `- ` line more indented than the "
                "one-line value on line {}); this line model cannot evaluate the file".format(
                    rel, number, scalar[1]))
        scalar = None
        if text == "-" or text.startswith("- "):
            item, text = True, text[1:].lstrip(" ")
            column = len(line) - len(text)
            while "duplicate-key" in RULES and stack and stack[-1][0] > indent:
                stack.pop()
            if not text or text.startswith("#"):
                continue
            if "grammar" in RULES and (text == "-" or text.startswith(("- ", "-\t"))):
                raise _grammar_refusal(rel, number, text)
        key = GRAMMAR_KEY_RE.fullmatch(text)
        if key is not None:
            name = key.group("key").lower()
            while "duplicate-key" in RULES and stack and (stack[-1][0] > column
                                                          or item and stack[-1][0] == column):
                stack.pop()
            if "duplicate-key" in RULES and stack and stack[-1][0] == column:
                if name in stack[-1][1]:
                    raise CannotEvaluate(
                        "{}:{}: the key {} repeats line {} in the same mapping; YAML readers "
                        "keep one of the two or reject the file, so this line model cannot evaluate "
                        "it".format(rel, number, key.group("key"), stack[-1][1][name]))
                stack[-1][1][name] = number
            elif "duplicate-key" in RULES:
                stack.append((column, {name: number}))
            shape = _value_shape(key.group("value") or "")
        else:
            shape = _value_shape(text) if item else None
        if shape is None and "grammar" in RULES:
            raise _grammar_refusal(rel, number, text)
        if shape == "scalar":
            scalar = (column if key is not None else indent, number)
        if shape == "block":
            body = column if key is not None else indent


def _action_files(root):
    """Every local action file (ACTION_FILES) under root, outside SKIPPED_DIR_NAMES, repo-relative."""
    def _fail(exc):
        raise CannotEvaluate("cannot walk the tree for action files: {}".format(exc))

    found = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=_fail):
        dirnames[:] = sorted(name for name in dirnames if name not in SKIPPED_DIR_NAMES)
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        found += [(name if rel_dir == "." else rel_dir + "/" + name) for name in sorted(filenames)
                  if (name.lower() if "extension-case" in RULES else name) in ACTION_FILES]
    return found


def _local_targets(root, rel, lines):
    """The files that the local `uses: ./PATH` lines of a scanned file run: PATH itself when it names a
    .yml or .yaml file (a local reusable workflow), else PATH/action.yml or PATH/action.yaml. A local
    path outside the tree or with no such file is cannot-evaluate."""
    base, found = root.resolve(), []
    for index, line in enumerate(lines):
        match = USES_LINE_RE.fullmatch(line)
        value = None if match is None else next(
            group for group in match.group("plain", "single", "double") if group is not None)
        if value is None or not value.startswith("./"):
            continue
        path = (base / value).resolve()
        inside = path == base or base in path.parents
        if inside and _yaml_name(value):
            candidates = [path] if path.is_file() else []
        else:
            candidates = [path / name for name in ACTION_FILES if inside and (path / name).is_file()]
        if not candidates:
            if "local-uses-target" in RULES:
                raise CannotEvaluate(
                    "{}:{}: uses: {} names a local path with no action file inside this tree; "
                    "this gate cannot evaluate the step it runs".format(rel, index + 1, value))
            continue
        if "action-files" in RULES:
            found += [candidate.relative_to(base).as_posix() for candidate in candidates]
    return found


def _names(line, token):
    """Whether a line names token without regard to case: under Python's lower-casing, or under its
    upper-casing, the fold the Actions runner applies to an input name (which also maps the dotless i
    and the long s onto ASCII letters)."""
    return token.lower() in line.lower() or token.upper() in line.upper()


def _refusal(rel, number, line):
    """The cannot-evaluate message for a line that names the key (or INPUT_ENV) but is not a strict
    lower-case pin. Every such line is exit 2; the message says what the gate cannot judge."""
    where = "{}:{}: ".format(rel, number)
    if _names(line, INPUT_ENV):
        return (where + "names {}, an environment variable that can set the python-version input "
                "outside a pin; this gate cannot evaluate it, so remove it and set the interpreter "
                "only with a literal pin python-version: 'X.Y'".format(INPUT_ENV))
    strict = PIN_LINE_RE.fullmatch(line)
    if strict is not None:
        return (where + "python-version key spelled {!r}; the runner reads an input by its upper-cased "
                "name, so this gate cannot evaluate a key in any other case; spell the key in lower "
                "case as python-version: 'X.Y'".format(strict.group("key")))
    key = KEY_RE.match(line)
    if key is not None and _names(key.group(2), PIN_KEY) and len(key.group(2)) == len(PIN_KEY):
        value = line[key.end():].strip(" \t")
        if value.startswith(("[", "{")) or "${{" in value:
            return (where + "this gate cannot evaluate a matrix or expression pin; write each pinned "
                    "interpreter as a literal single-line pin python-version: 'X.Y'")
    elif key is not None or line.lstrip(" \t").startswith("#"):
        return (where + "the text python-version appears outside a pin (in a comment, a value or "
                "another key) and must not; name it only as the key of a literal single-line pin "
                "python-version: 'X.Y'")
    return where + "unrecognized python-version spelling; write the pin on one line as " \
        "python-version: 'X.Y'"


def _closes_on_line(text):
    """Whether a node that opens with a quote or a flow indicator closes on its own line: a quote
    (double with backslash escapes, single with '' escapes) opens only at a token start, and a `#`
    after whitespace outside quotes ends the line."""
    quote, depth, index = None, 0, 0
    while index < len(text):
        char = text[index]
        if quote == "\"":
            if char == "\\":
                index += 1
            elif char == "\"":
                quote = None
        elif quote == "'":
            if char == "'" and text[index + 1:index + 2] == "'":
                index += 1
            elif char == "'":
                quote = None
        elif char in "\"'" and (index == 0 or text[index - 1] in " \t[{,:"):
            quote = char
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
        elif char == "#" and index and text[index - 1] in " \t":
            break
        index += 1
    return quote is None and depth <= 0


def _parse(root, rel):
    try:
        return ast.parse(_read_text(root / rel), filename=rel)
    except (SyntaxError, ValueError) as exc:
        raise CannotEvaluate("{}: does not parse: {}".format(rel, exc))
    except (MemoryError, RecursionError) as exc:
        # The parser's own limits (too deep a nesting or too long a chain): cannot-evaluate, never a
        # crash that reads as a finding.
        raise CannotEvaluate("{}: too complex to parse: {}: {}".format(rel, type(exc).__name__, exc))


def _dump(node):
    return ast.dump(node, include_attributes=False)


def guard_text(name, floor, modes=None, code=REFUSAL_EXIT):
    """The canonical guard with code as its refusal exit, or with modes (a tuple of mode names) its hook
    form, whose deny exit is fixed at 2 (code is ignored there)."""
    if modes is None:
        return GUARD_TEMPLATE.format(name=name, major=floor[0], minor=floor[1], code=code)
    return HOOK_GUARD_TEMPLATE.format(name=name, major=floor[0], minor=floor[1],
                                      modes=repr(tuple(modes)))


def refusal_exit(rel, nonblocking):
    """The exit the guard and dynamic legs require of rel's refusal: 2, or 1 for a nonblocking-surfaces
    entry; a HOOK_SURFACES entry is always 2 (load_source refuses one listed as nonblocking)."""
    if rel in HOOK_SURFACES:
        return REFUSAL_EXIT
    return NONBLOCKING_EXIT if rel in nonblocking else REFUSAL_EXIT


def _canonical(name, floor, modes=None, code=REFUSAL_EXIT):
    return [_dump(node) for node in ast.parse(guard_text(name, floor, modes, code)).body]


def hook_modes(tree):
    """The FLOOR_FAIL_OPEN_MODES literal of a hook-form guard: the tuple of mode names the second
    statement after the preamble assigns, or None when that statement is not one plain assignment of a
    non-empty, sorted, unique tuple of lower-case identifier strings to that name."""
    start = _preamble_end(tree)
    node = tree.body[start + 1] if len(tree.body) > start + 1 else None
    if not (isinstance(node, ast.Assign) and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name) and node.targets[0].id == MODES_NAME
            and isinstance(node.value, ast.Tuple) and node.value.elts):
        return None
    modes = []
    for elt in node.value.elts:
        if not (isinstance(elt, ast.Constant) and type(elt.value) is str and MODE_RE.fullmatch(elt.value)):
            return None
        modes.append(elt.value)
    return tuple(modes) if modes == sorted(set(modes)) else None


def _preamble_end(tree):
    """Index of the first statement after the module docstring and any `from __future__` imports."""
    body, index = tree.body, 0
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        index = 1
    while index < len(body) and isinstance(body[index], ast.ImportFrom) \
            and body[index].module == "__future__" and body[index].level == 0:
        index += 1
    return index


def _too_complex(rel, exc):
    """A traversal limit (too deep a tree for ast.dump or ast.unparse, or memory): cannot-evaluate,
    never a crash that reads as a finding."""
    return CannotEvaluate("{}: too complex to evaluate: {}: {}".format(rel, type(exc).__name__, exc))


def guard_findings(root, surfaces, floor, nonblocking=()):
    findings = []
    for rel in surfaces:
        tree = _parse(root, rel)
        code = refusal_exit(rel, nonblocking)
        start = _preamble_end(tree)
        try:
            modes = hook_modes(tree) if rel in HOOK_SURFACES else None
            want = None if rel in HOOK_SURFACES and modes is None \
                else _canonical(Path(rel).name, floor, modes, code)
            opens = want is not None \
                and [_dump(node) for node in tree.body[start:start + len(want)]] == want
        except (MemoryError, RecursionError) as exc:
            raise _too_complex(rel, exc)
        if not opens and rel in HOOK_SURFACES:
            findings.append(
                "{}: does not open with the canonical floor guard in its hook form (only a docstring "
                "and `from __future__` imports may precede `import sys`, then a {} tuple of sorted, "
                "unique mode names, then `if tuple(sys.version_info[:2]) < ({}, {}):` warning on exit 0 "
                "for a listed mode and refusing as {} with exit {} otherwise; see HOOK_GUARD_TEMPLATE)"
                .format(rel, MODES_NAME, floor[0], floor[1], Path(rel).name, code))
        elif not opens:
            findings.append(
                "{}: does not open with the canonical floor guard (only a docstring and `from "
                "__future__` imports may precede `import sys` and `if tuple(sys.version_info[:2]) < "
                "({}, {}):`, refusing as {} with exit {}; see GUARD_TEMPLATE)".format(
                    rel, floor[0], floor[1], Path(rel).name, code))
    return findings


def below_floor(floor):
    """The two patched versions the dynamic leg refuses: a late micro release of the previous minor,
    and the .0 release two minors back."""
    return ((floor[0], floor[1] - 1, 9), (floor[0], max(floor[1] - 2, 0), 0))


def expected_refusal(name, floor, version, executable):
    return ("error: %s requires Python %d.%d or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % ((name,) + tuple(floor) + tuple(version) + (executable or "unknown interpreter",)))


def expected_warning(name, floor, version, executable, mode):
    """The hook form's stdout for a fail-open mode under the floor: one systemMessage JSON line."""
    return json.dumps(dict(systemMessage=(
        "AIQT guardrail: the %s check could not run (%s); surfacing a warning rather than blocking "
        "(non-blocking by design on this event)."
        % (mode, expected_refusal(name, floor, version, executable).strip())))) + "\n"


def _child(code, args, flags, cwd, stdin_bytes=None):
    """Run one child; stdin_bytes, when given, is its whole standard input (otherwise it reads none)."""
    try:
        proc = subprocess.run([sys.executable, "-I", "-B", *flags, "-c", code, *args], cwd=cwd,
                              env=CHILD_ENV, stdin=subprocess.DEVNULL if stdin_bytes is None else None,
                              input=stdin_bytes, capture_output=True, timeout=CHILD_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("child launch failed: {}".format(exc))
    return (proc.returncode, proc.stdout.decode("utf-8", "backslashreplace"),
            proc.stderr.decode("utf-8", "backslashreplace"))


def refusal_observed(path, version, flags, args=()):
    """Run one entrypoint at a patched version with the argv args; return (exit, stdout, stderr,
    working-dir entries)."""
    try:
        with tempfile.TemporaryDirectory(prefix="python-floor-cwd-") as cwd:
            rc, out, err = _child(REFUSAL_CHILD, [str(path), "%d.%d.%d" % version, *args], flags, cwd)
            return rc, out, err, sorted(os.listdir(cwd))
    except OSError as exc:
        raise CannotEvaluate("temporary working directory: {}".format(exc))


def boundary_observed(prefix, version, flags):
    """Run a guard prefix at a patched version (or "real"); return (exit, stdout, stderr). The prefix
    goes to the child on stdin, so its size is not bounded by the argument limits."""
    arg = version if version == "real" else "%d.%d.%d" % version
    try:
        source = prefix.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise CannotEvaluate("guard prefix is not encodable as UTF-8: {}".format(exc))
    try:
        with tempfile.TemporaryDirectory(prefix="python-floor-cwd-") as cwd:
            return _child(BOUNDARY_CHILD, [arg], flags, cwd, source)
    except OSError as exc:
        raise CannotEvaluate("temporary working directory: {}".format(exc))


def stderr_vector_observed(path, version, vector, args=()):
    """Run one entrypoint at a patched version with stderr unavailable (one of STDERR_VECTORS);
    return (exit, stdout, stderr, working-dir entries). The guard may be unable to write its
    refusal, so stderr must stay empty and the exit must still be the refusal exit."""
    try:
        with tempfile.TemporaryDirectory(prefix="python-floor-cwd-") as cwd:
            if vector == "closed":
                rc, out, err = _child(CLOSED_FD2_CHILD,
                                      [REFUSAL_CHILD, str(path), "%d.%d.%d" % version, *args],
                                      (), cwd)
            else:
                rc, out, err = _child(BROKEN_STDERR_CHILD,
                                      [str(path), "%d.%d.%d" % version, vector, *args], (), cwd)
            return rc, out, err, sorted(os.listdir(cwd))
    except OSError as exc:
        raise CannotEvaluate("temporary working directory: {}".format(exc))


def guard_prefix(tree, name, floor, modes=None, code=REFUSAL_EXIT):
    """Source of the top-level statements up to and including the canonical guard (with modes, its hook
    form), or None."""
    want = _canonical(name, floor, modes, code)[-1]
    for index, node in enumerate(tree.body):
        if _dump(node) == want:
            return ast.unparse(ast.Module(body=tree.body[:index + 1], type_ignores=[]))
    return None


def dynamic_findings(root, surfaces, floor, nonblocking=()):
    findings = []
    for rel in surfaces:
        name = Path(rel).name
        code = refusal_exit(rel, nonblocking)
        for version in below_floor(floor):
            want = (code, "", expected_refusal(name, floor, version, sys.executable), [])
            for flags in FLAG_SETS:
                got = refusal_observed(root / rel, version, flags)
                if got != want:
                    findings.append(
                        "{} at patched {}.{}.{} under {}: got exit {}, stdout {!r}, stderr "
                        "{!r}, working-dir entries {!r}; want exit {}, empty stdout, the exact refusal "
                        "and an untouched working directory".format(
                            rel, *version, " ".join(flags) or "no flag", *got, code))
        try:
            tree = _parse(root, rel)
            modes = hook_modes(tree) if rel in HOOK_SURFACES else None
            prefix = None if rel in HOOK_SURFACES and modes is None \
                else guard_prefix(tree, name, floor, modes, code)
        except (MemoryError, RecursionError) as exc:
            raise _too_complex(rel, exc)
        version = below_floor(floor)[0]
        refusal = expected_refusal(name, floor, version, sys.executable)
        for mode in modes or ():
            got = refusal_observed(root / rel, version, (), [mode])
            if got != (0, expected_warning(name, floor, version, sys.executable, mode), refusal, []):
                findings.append(
                    "{} at patched {}.{}.{} with the fail-open mode {}: got exit {}, stdout {!r}, stderr "
                    "{!r}, working-dir entries {!r}; want exit 0, the exact warning, the refusal on "
                    "stderr and an untouched working directory".format(rel, *version, mode, *got))
        if modes is not None:
            got = refusal_observed(root / rel, version, (), [DENY_PROBE_MODE])
            if got != (REFUSAL_EXIT, "", refusal, []):
                findings.append(
                    "{} at patched {}.{}.{} with the mode {}, outside {}: got exit {}, stdout {!r}, "
                    "stderr {!r}, working-dir entries {!r}; want exit {}, empty stdout, the exact refusal "
                    "and an untouched working directory".format(
                        rel, *version, DENY_PROBE_MODE, MODES_NAME, *got, REFUSAL_EXIT))
        for vector in STDERR_VECTORS:
            got = stderr_vector_observed(root / rel, version, vector)
            if got != (code, "", "", []):
                findings.append(
                    "{} at patched {}.{}.{} with {}: got exit {}, stdout {!r}, stderr {!r}, "
                    "working-dir entries {!r}; want exit {}, empty stdout and stderr and an "
                    "untouched working directory (the refusal exit may not depend on the "
                    "diagnostic write or its flush)".format(
                        rel, *version, STDERR_VECTOR_LABELS[vector], *got, code))
        for mode in modes[:1] if modes else ():
            warning = expected_warning(name, floor, version, sys.executable, mode)
            for vector in STDERR_VECTORS:
                got = stderr_vector_observed(root / rel, version, vector, [mode])
                if got != (0, warning, "", []):
                    findings.append(
                        "{} at patched {}.{}.{} with the fail-open mode {} and {}: got exit {}, "
                        "stdout {!r}, stderr {!r}, working-dir entries {!r}; want exit 0, the "
                        "exact warning on stdout, empty stderr and an untouched working "
                        "directory".format(
                            rel, *version, mode, STDERR_VECTOR_LABELS[vector], *got))
        if prefix is None:
            findings.append("{}: no canonical guard statement to run at the floor boundary".format(rel))
            continue
        for version in (floor + (0,), "real"):
            label = version if version == "real" else "%d.%d.%d" % version
            for flags in FLAG_SETS:
                rc, out, err = boundary_observed(prefix, version, flags)
                if (rc, out) != (0, CONTINUED + "\n"):
                    findings.append(
                        "{}: the guard prefix at {} under {} did not continue (exit {}, stdout "
                        "{!r}, stderr {!r})".format(rel, label, " ".join(flags) or "no flag", rc, out,
                                                      err))
    return findings


def _excluded(rel):
    return any(rel == tree.rstrip("/") or rel.startswith(tree) for tree in EXCLUDED_TREES)


def _has_main_block(tree):
    for node in tree.body:
        test = node.test if isinstance(node, ast.If) else None
        if isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) \
                and test.left.id == "__name__" and len(test.ops) == 1 \
                and isinstance(test.ops[0], ast.Eq) and len(test.comparators) == 1 \
                and isinstance(test.comparators[0], ast.Constant) \
                and test.comparators[0].value == "__main__":
            return True
    return False


def _python_files(root, every=False):
    """Every repo-relative .py path outside EXCLUDED_TREES (inside them too when every is true),
    directory by directory in sorted order (a directory in SKIPPED_DIR_NAMES is not walked)."""
    def _fail(exc):
        raise CannotEvaluate("cannot walk the tree: {}".format(exc))

    for dirpath, dirnames, filenames in os.walk(root, onerror=_fail):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        prefix = "" if rel_dir == "." else rel_dir + "/"
        dirnames[:] = sorted(name for name in dirnames if name not in SKIPPED_DIR_NAMES
                             and (every or not _excluded(prefix + name + "/")))
        for name in sorted(filenames):
            rel = prefix + name
            if name.endswith(".py") and (every or not _excluded(rel)):
                yield rel


def _counted(rel, directory=False):
    """Whether a tracked path is in the completeness leg's scope: outside EXCLUDED_TREES and under no
    directory named in SKIPPED_DIR_NAMES (a directory path is judged by its own name too)."""
    parts = rel.split("/")
    return not _excluded(rel) and not SKIPPED_DIR_NAMES.intersection(parts if directory else parts[:-1])


def _listing_env(root):
    """The environment of the git ls-files child: the caller's, without its GIT_* variables (an ambient
    GIT_DIR or GIT_INDEX_FILE would list another index), with CHILD_ENV's pinned PATH (a git earlier on
    the caller's PATH is never the one run) and the parent of root as a ceiling (a tree that is not a
    repository is never read through an enclosing one)."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(CHILD_ENV, GIT_CEILING_DIRECTORIES=str(Path(root).parent), GIT_NO_LAZY_FETCH="1")
    return env


def _refuse_gitlinks(modes):
    """A gitlink (mode 160000, a submodule) in scope is cannot-evaluate: the listing holds only its
    path, never the files inside it, so an entrypoint there would go uncounted."""
    links = sorted(rel for rel, mode in modes.items() if mode == GITLINK_MODE and _counted(rel, True))
    if links:
        raise CannotEvaluate("cannot list the tracked files: {} is a gitlink (submodule, mode 160000); "
                             "the files inside it are not in the listing".format(", ".join(links)))


def _tracked_files(root):
    """The sorted repo-relative paths git tracks under root (git ls-files -s -z), the completeness
    leg's file set: an ignored or untracked file is never shipped. The child runs under _listing_env, so
    the read is of root's own repository by the git on the pinned PATH; core.fsmonitor=false keeps a
    configured hook from running. No git, a nonzero exit, a timeout, an empty listing, a record that is
    not mode, object, stage and path, an undecodable path or an in-scope gitlink is cannot-evaluate,
    never an empty set that would read as clean. A gitlink outside scope is left out."""
    try:
        proc = subprocess.run(["git", "-C", str(root), "-c", "core.fsmonitor=false", "-c",
                               "protocol.allow=never", "--no-optional-locks", "ls-files", "-s", "-z"],
                              env=_listing_env(root), stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=CHILD_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("cannot list the tracked files: {}".format(exc))
    if proc.returncode != 0:
        raise CannotEvaluate("cannot list the tracked files: git ls-files exit {}: {}".format(
            proc.returncode, proc.stderr.decode("utf-8", "backslashreplace").strip()))
    modes = {}
    for record in proc.stdout.split(b"\0"):
        if not record:
            continue
        meta, tab, path = record.partition(b"\t")
        if not tab or not path or len(meta.split(b" ")) != 3:
            raise CannotEvaluate("cannot list the tracked files: a record is not mode, object, stage "
                                 "and path: {!r}".format(record))
        try:
            modes[path.decode("utf-8")] = meta.split(b" ")[0]
        except UnicodeDecodeError as exc:
            raise CannotEvaluate("cannot list the tracked files: a path is not UTF-8: {}".format(exc))
    if not modes:
        raise CannotEvaluate("cannot list the tracked files: git ls-files listed none")
    _refuse_gitlinks(modes)
    return sorted(rel for rel, mode in modes.items() if mode != GITLINK_MODE)


def shipped_entrypoints(root):
    """Every tracked .py path outside EXCLUDED_TREES and SKIPPED_DIR_NAMES with a module-level main
    block."""
    return [rel for rel in _tracked_files(root) if rel.endswith(".py") and _counted(rel)
            and _has_main_block(_parse(root, rel))]


def completeness_findings(root, surfaces):
    listed = set(surfaces)
    return ["{}: a shipped entrypoint missing from guarded-surfaces in {}".format(rel, SOURCE_REL)
            for rel in shipped_entrypoints(root) if rel not in listed]


# The tomllib leg (see the module docstring): every tomllib.load and tomllib.loads call is HANDLED in its own
# function or classified by one row of TOMLLIB_TABLE_REL, the one recorded table.
TOMLLIB_TABLE_REL = "tools/tomllib_parse_sites.toml"
TOMLLIB_PARSERS = frozenset(("load", "loads"))
TOMLLIB_COVERED = (RecursionError, MemoryError, ValueError)
TOMLLIB_EXEMPT_REASONS = frozenset(("test-code", "self-emitted-bytes", "already-validated",
                                    "valueerror-passthrough"))
TOMLLIB_ROW_KEYS = {"CALLER": frozenset(("path", "function", "form", "count", "class", "caller")),
                    "EXEMPT": frozenset(("path", "function", "form", "count", "class", "reason"))}
TOMLLIB_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.GeneratorExp)


def _tomllib_module_name(name):
    """True for the module name tomllib or a dotted submodule name under it (tomllib._parser)."""
    return re.fullmatch(r"tomllib(?:\.[A-Za-z_][A-Za-z0-9_]*)*", name) is not None


def _tomllib_bindings(tree):
    """(module names, parser names, unresolved forms) a file binds anywhere in it: the bare name tomllib
    always, `import tomllib [as X]` (a submodule such as tomllib._parser included), `from tomllib import
    load, loads [as Y]`, `from tomllib import _parser [as Z]` and `from M import tomllib [as X]` (a module
    re-export). `from tomllib import *` is an unresolved form."""
    modules, parsers, unresolved = {"tomllib"}, set(), []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.asname or "tomllib" for alias in node.names
                           if _tomllib_module_name(alias.name))
        elif isinstance(node, ast.ImportFrom):
            from_tomllib = node.level == 0 and _tomllib_module_name(node.module or "")
            for alias in node.names:
                if from_tomllib and alias.name == "*":
                    unresolved.append((node, "from {} import *".format(node.module)))
                elif from_tomllib and alias.name in TOMLLIB_PARSERS:
                    parsers.add(alias.asname or alias.name)
                elif alias.name == "tomllib" or (from_tomllib and alias.name == "_parser"):
                    modules.add(alias.asname or alias.name)
    return modules, parsers, unresolved


def _tomllib_module_expr(expr, modules):
    """True when expr names the tomllib module: a bound module name, any `<expr>.tomllib` (a module
    re-export such as _opf_store.tomllib), or the _parser submodule of either."""
    if isinstance(expr, ast.Name):
        return expr.id in modules
    if isinstance(expr, ast.Attribute):
        return expr.attr == "tomllib" or (expr.attr == "_parser" and _tomllib_module_expr(expr.value, modules))
    return False


def _tomllib_namespace(expr):
    """True when expr is a module or name table: X.modules (sys.modules) or a globals(), vars() or locals()
    call."""
    return (isinstance(expr, ast.Attribute) and expr.attr == "modules") or (
        isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id in ("globals", "vars", "locals"))


def _tomllib_by_name(node, parent):
    """True when the string node names the module to a loader or a module or name table: an argument of
    import_module, __import__ or find_spec, a key passed to a method of such a table (sys.modules.get), or
    a subscript of one (sys.modules["tomllib"], globals()["tomllib"])."""
    if isinstance(parent, ast.Subscript):
        return parent.slice is node and _tomllib_namespace(parent.value)
    if not isinstance(parent, ast.Call) or node not in parent.args:
        return False
    func = parent.func
    name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
    return name in ("import_module", "__import__", "find_spec") or (isinstance(func, ast.Attribute)
                                                                   and _tomllib_namespace(func.value))


def _tomllib_rebound(tree):
    """Every name the file binds anywhere: an assignment or deletion target, an import alias, a def,
    class, handler or match-capture name, or a function parameter. A handler clause spelling one of
    these is not readable as the builtin it names, so it never establishes coverage and never resolves
    a first catcher."""
    bound = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            bound.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, ast.alias):
            bound.add(node.asname or node.name.split(".")[0])
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            bound.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            bound.add(node.rest)
    return frozenset(bound)


def _tomllib_catches(handler, kind, modules, rebound):
    """Whether handler would catch kind at runtime: True (a bare except, or a readable class that kind
    is a subclass of, alone or in a tuple literal), False (every class is readable and none catches),
    or None (a class the scan cannot read leaves it unresolved). Readable: a builtin exception name the
    file never rebinds, or tomllib.TOMLDecodeError spelled through a recognized tomllib module, which
    catches none of the three covered classes, so a narrower handler before the covering one is
    honoured, never refused."""
    if handler.type is None:
        return True
    unknown = False
    for name in handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]:
        named = None
        if isinstance(name, ast.Name) and name.id not in rebound:
            named = getattr(builtins, name.id, None)
        elif isinstance(name, ast.Attribute) and name.attr == "TOMLDecodeError" \
                and _tomllib_module_expr(name.value, modules):
            named = tomllib.TOMLDecodeError
        if not (isinstance(named, type) and issubclass(named, BaseException)):
            unknown = True
        elif issubclass(kind, named):
            return True
    return None if unknown else False


def _tomllib_reraises(handler):
    """Every bare `raise` and every raise of the handler's bound name anywhere in its body, a
    conditional one included."""
    return [node for stmt in handler.body for node in ast.walk(stmt)
            if isinstance(node, ast.Raise) and (node.exc is None or (
                isinstance(node.exc, ast.Name) and node.exc.id == handler.name))]


def _tomllib_covers(handler):
    """True when the scan can establish that handler disposes of what it caught: its body is not one
    pass statement alone (an effect this scan does not read as disposal) and holds no bare `raise` and
    no raise of its bound name anywhere, a conditional one included."""
    if len(handler.body) == 1 and isinstance(handler.body[0], ast.Pass):
        return False
    return not _tomllib_reraises(handler)


def _tomllib_guarded_passthrough(handler, rebound):
    """True when every re-raise in handler is exactly the single statement of an
    `if isinstance(<bound name>, ValueError):` with no else (isinstance and ValueError never rebound in
    the file), so only the ValueError family can leave the handler and every other caught class is
    disposed in its body: the shape a valueerror-passthrough row records."""
    if handler.name is None or "isinstance" in rebound or "ValueError" in rebound:
        return False
    if len(handler.body) == 1 and isinstance(handler.body[0], ast.Pass):
        return False
    guarded = set()
    for stmt in handler.body:
        for node in ast.walk(stmt):
            if (isinstance(node, ast.If) and not node.orelse and len(node.body) == 1
                    and isinstance(node.body[0], ast.Raise) and node.body[0].exc is None
                    and isinstance(node.test, ast.Call) and isinstance(node.test.func, ast.Name)
                    and node.test.func.id == "isinstance" and len(node.test.args) == 2
                    and not node.test.keywords
                    and isinstance(node.test.args[0], ast.Name) and node.test.args[0].id == handler.name
                    and isinstance(node.test.args[1], ast.Name) and node.test.args[1].id == "ValueError"):
                guarded.add(node.body[0])
    return all(node in guarded for node in _tomllib_reraises(handler))


def _tomllib_handled(tries, kind, modules, rebound, passthrough=False):
    """Whether the enclosing handlers dispose of kind: the FIRST handler that would catch it, scanning
    the innermost try's clauses in source order and then outward, decides, and it must cover
    (_tomllib_covers). A handler the scan cannot read is never skipped and never covers. With
    passthrough, a deciding handler whose only re-raises are guarded by `if isinstance(<bound name>,
    ValueError): raise` also counts: the valueerror-passthrough row shape."""
    for handlers in tries:
        for handler in handlers:
            catches = _tomllib_catches(handler, kind, modules, rebound)
            if catches is None:
                return False
            if catches:
                return _tomllib_covers(handler) or (passthrough
                                                    and _tomllib_guarded_passthrough(handler, rebound))
    return False


def _tomllib_site(node, parents, modules, rebound):
    """(function, handled, passthrough) for a node: the enclosing def, class, lambda and
    generator-expression names joined by dots (<module> at module level); whether the handlers of the
    try statements that hold the node in their body (never a handler, else or finally), inside the same
    function, lambda or generator expression, dispose of RecursionError, MemoryError and ValueError
    (_tomllib_handled, first-catcher order); and whether RecursionError and MemoryError are disposed
    when ValueError-guarded re-raises are honoured (the shape a valueerror-passthrough row records)."""
    names, tries, scoped, child, cur = [], [], False, node, parents.get(node)
    while cur is not None:
        if not scoped and isinstance(cur, (ast.Try, ast.TryStar)) and child in cur.body:
            tries.append(cur.handlers)
        scoped = scoped or isinstance(cur, TOMLLIB_SCOPES)
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.append(cur.name)
        elif isinstance(cur, ast.Lambda):
            names.append("<lambda>")
        elif isinstance(cur, ast.GeneratorExp):
            names.append("<genexpr>")
        child, cur = cur, parents.get(cur)
    return (".".join(reversed(names)) or "<module>",
            all(_tomllib_handled(tries, kind, modules, rebound) for kind in TOMLLIB_COVERED),
            all(_tomllib_handled(tries, kind, modules, rebound, passthrough=True)
                for kind in (RecursionError, MemoryError)))


def tomllib_sites(tree):
    """(sites, parents) for a parsed file. Each site is (line, function, form, text, handled,
    passthrough): form "call" is a direct call of tomllib.load or tomllib.loads under any spelling
    _tomllib_bindings and _tomllib_module_expr resolve; form "alias" is a form the scan cannot follow,
    never handled: a parser or the module used other than as a direct call (saved, passed, returned,
    read through getattr), any attribute of a recognized module other than load, loads and
    TOMLDecodeError (tomllib.__dict__, tomllib.__getattribute__, tomllib._parser.parse_key),
    `from tomllib import *`, or a string naming the module to a loader or a module or name table
    (_tomllib_by_name: importlib.import_module("tomllib"), sys.modules["tomllib"],
    globals()["tomllib"])."""
    modules, parsers, unresolved = _tomllib_bindings(tree)
    rebound = _tomllib_rebound(tree)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found = [(node, "alias", text) for node, text in unresolved]
    for node in ast.walk(tree):
        parent = parents.get(node)
        load = isinstance(getattr(node, "ctx", None), ast.Load)
        if (isinstance(node, ast.Attribute) and node.attr in TOMLLIB_PARSERS
                and _tomllib_module_expr(node.value, modules)) or (isinstance(node, ast.Name)
                                                                    and node.id in parsers):
            if isinstance(parent, ast.Call) and parent.func is node:
                found.append((parent, "call", ast.unparse(node)))
            elif load:
                found.append((node, "alias", ast.unparse(node) + " used other than as a direct call"))
        elif load and _tomllib_module_expr(node, modules):
            if isinstance(parent, ast.Attribute) and parent.value is node:
                if not (parent.attr in TOMLLIB_PARSERS or parent.attr == "TOMLDecodeError"
                        or _tomllib_module_expr(parent, modules)):
                    found.append((node, "alias", "the attribute {} of the module {} (only load, loads and "
                                  "TOMLDecodeError are followed)".format(parent.attr, ast.unparse(node))))
            else:
                found.append((node, "alias", "the module " + ast.unparse(node) + " used as a value"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and _tomllib_module_name(node.value) and _tomllib_by_name(node, parent):
            found.append((node, "alias", "the module named by the string {!r}".format(node.value)))
    sites = []
    for node, form, text in found:
        function, handled, passthrough = _tomllib_site(node, parents, modules, rebound)
        sites.append((node.lineno, function, form, text, handled and form == "call",
                      passthrough and form == "call"))
    return sorted(sites), parents


def _tomllib_caller_handles(tree, parents, caller, function):
    """True when the function named caller holds a HANDLED call of function, matched by its full
    qualified name as spelled at the call: a plain name call matches an undotted (module-level)
    function, and an attribute call matches only when its dotted spelling equals the qualified name.
    Residual (disclosed in the module docstring): a swap to another call with the same spelling inside
    the same caller is not detected."""
    modules, _parsers, _unresolved = _tomllib_bindings(tree)
    rebound = _tomllib_rebound(tree)
    for node in ast.walk(tree):
        func = node.func if isinstance(node, ast.Call) else None
        if func is None:
            continue
        spelled = func.id if isinstance(func, ast.Name) else (
            ast.unparse(func) if isinstance(func, ast.Attribute) else None)
        if spelled == function and _tomllib_site(node, parents, modules, rebound)[:2] == (caller, True):
            return True
    return False


def _tomllib_table(root):
    """The rows of TOMLLIB_TABLE_REL under root, keyed by (path, function, form). An absent table is an
    empty one, so every unhandled call then fails; a table that does not parse or breaks the schema is
    cannot-evaluate."""
    path = root / TOMLLIB_TABLE_REL
    if not os.path.lexists(path):
        return {}
    try:
        data = tomllib.loads(_read_text(path))
    except (ValueError, RecursionError, MemoryError) as exc:
        raise CannotEvaluate("{}: does not parse: {}".format(TOMLLIB_TABLE_REL, exc))
    if set(data) - {"site"} != {"format-version"} or type(data["format-version"]) is not int \
            or data["format-version"] != 1 or not isinstance(data.get("site", []), list):
        raise CannotEvaluate("{}: want format-version = 1 and [[site]] rows only".format(TOMLLIB_TABLE_REL))
    table = {}
    for index, row in enumerate(data.get("site", []), 1):
        where = "{}: site {}".format(TOMLLIB_TABLE_REL, index)
        kind = row.get("class") if isinstance(row, dict) else None
        if not isinstance(kind, str) or kind not in TOMLLIB_ROW_KEYS or set(row) != TOMLLIB_ROW_KEYS[kind]:
            raise CannotEvaluate("{}: want class CALLER with keys {} or class EXEMPT with keys {}".format(
                where, sorted(TOMLLIB_ROW_KEYS["CALLER"]), sorted(TOMLLIB_ROW_KEYS["EXEMPT"])))
        if type(row["count"]) is not int or row["count"] < 1 or not all(
                isinstance(row[key], str) and row[key] for key in row if key != "count"):
            raise CannotEvaluate("{}: count must be a positive integer and every other field a non-empty "
                                 "string".format(where))
        if row["form"] not in ("call", "alias"):
            raise CannotEvaluate("{}: form must be call or alias".format(where))
        if kind == "EXEMPT" and row["reason"] not in TOMLLIB_EXEMPT_REASONS:
            raise CannotEvaluate("{}: reason {!r} is not one of {}".format(
                where, row["reason"], ", ".join(sorted(TOMLLIB_EXEMPT_REASONS))))
        if kind == "CALLER" and row["form"] != "call":
            raise CannotEvaluate("{}: an alias form cannot be CALLER (the scan cannot follow it to a caller); "
                                 "record it EXEMPT or remove it".format(where))
        if kind == "EXEMPT" and row["reason"] == "valueerror-passthrough" and row["form"] != "call":
            raise CannotEvaluate("{}: an alias form cannot be valueerror-passthrough (the scan verifies the "
                                 "handler shape of a call); give another reason or remove it".format(where))
        key = (row["path"], row["function"], row["form"])
        if key in table:
            raise CannotEvaluate("{}: repeats the row for {} {} {}".format(where, *key))
        table[key] = row
    return table


def tomllib_findings(root):
    """The tomllib leg: each unhandled parse call has a CALLER or EXEMPT row, each unresolved form an
    EXEMPT row, each row the count the scan finds (and, for CALLER, a caller that still handles the
    call), and no row names a function in which the scan finds nothing unhandled."""
    table, findings, seen = _tomllib_table(root), [], set()
    for rel in _python_files(root, every=True):
        tree = _parse(root, rel)
        try:
            sites, parents = tomllib_sites(tree)
            groups = {}
            for line, function, form, text, handled, passthrough in sites:
                if not handled:
                    groups.setdefault((rel, function, form), []).append((line, text, passthrough))
            for key, found in sorted(groups.items()):
                seen.add(key)
                row, (line, text, _passthrough) = table.get(key), found[0]
                if row is None and key[2] == "call":
                    findings.append("{}:{}: {} in {} is not HANDLED (for each of RecursionError, MemoryError "
                                    "and ValueError, the first enclosing handler that would catch it must be "
                                    "readable and unable to re-raise it) and no row of {} classifies it "
                                    "CALLER or EXEMPT".format(rel, line, text, key[1], TOMLLIB_TABLE_REL))
                elif row is None:
                    findings.append("{}:{}: {} in {}: a tomllib form the scan cannot resolve, and no EXEMPT "
                                    "row of {} records it".format(rel, line, text, key[1], TOMLLIB_TABLE_REL))
                elif row["count"] != len(found):
                    findings.append("{}: the row for {} {} {} records {}, but the scan finds {} (lines {})".format(
                        TOMLLIB_TABLE_REL, rel, key[1], key[2], row["count"], len(found),
                        ", ".join(str(item[0]) for item in found)))
                elif row["class"] == "CALLER" and not _tomllib_caller_handles(tree, parents, row["caller"],
                                                                               key[1]):
                    findings.append("{}: the CALLER row for {} {} names {}, which holds no HANDLED call of "
                                    "it".format(TOMLLIB_TABLE_REL, rel, key[1], row["caller"]))
                elif row["class"] == "EXEMPT" and row["reason"] == "valueerror-passthrough" \
                        and not all(item[2] for item in found):
                    findings.append("{}: the valueerror-passthrough row for {} {}: a handler shape there "
                                    "could let RecursionError or MemoryError escape (only an `if "
                                    "isinstance(<name>, ValueError): raise` re-raise is honoured)".format(
                                        TOMLLIB_TABLE_REL, rel, key[1]))
        except (MemoryError, RecursionError) as exc:
            raise _too_complex(rel, exc)
    findings.extend("{}: the row for {} {} {} names a call that no longer exists or is now HANDLED; remove "
                    "it".format(TOMLLIB_TABLE_REL, *key) for key in sorted(set(table) - seen))
    return findings


# The fallback leg's refusal guidance, shared by its findings.
FALLBACK_GUIDANCE = ("refuse only through the canonical grammar: `import os`, then any "
                     "`NAME = \"<string literal>\"` bindings, then try: sys.stderr.write(<message>); "
                     "sys.stderr.flush() except BaseException: pass with nothing else in it (or one "
                     "`if tuple(sys.version_info[:2]) < (<int literals>):` whose if and else branches are "
                     "each that try), then os._exit(2) or os._exit(1), as GUARD_TEMPLATE does; the "
                     "message is a string literal, an f-string or a + concatenation whose parts are "
                     "string literals and names bound to string literals in the handler; sys is "
                     "bound by a module-level `import sys` before the try, and the handler's `as` "
                     "name is not os, sys, BaseException or tuple")
# The names the canonical grammar reads (the exit's os, the stream's sys, the diagnostic handler's
# BaseException and the version test's tuple): a message binding may not rebind one of them.
FALLBACK_SHAPE_NAMES = frozenset(("os", "sys", "BaseException", "tuple"))
# The fixed parts of the canonical grammar, compared as AST dumps: the diagnostic's two callees and the
# left side of the version split's one comparison (the guard's own).
FALLBACK_WRITE = _dump(ast.parse("sys.stderr.write", mode="eval").body)
FALLBACK_FLUSH = _dump(ast.parse("sys.stderr.flush", mode="eval").body)
FALLBACK_VERSION_LEFT = _dump(ast.parse("tuple(sys.version_info[:2])", mode="eval").body)


def _import_time_nodes(nodes):
    """Every AST node under nodes that runs at import time. A class body runs when the class
    statement runs, so the walk descends into it and into its decorators, bases and keywords. A
    function or lambda body runs only when called, so the walk yields a def but does not descend
    into its body (a method's included); it does walk a function's decorators and a function's or
    lambda's default values, which run when the def or lambda is evaluated. Annotations are not
    walked: Python 3.14 evaluates them lazily, on first access."""
    stack = list(nodes)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            yield node
            stack.extend(getattr(node, "decorator_list", ()))
            stack.extend(node.args.defaults)
            stack.extend(default for default in node.args.kw_defaults if default is not None)
            continue
        yield node
        stack.extend(ast.iter_child_nodes(node))


def _expr_call(stmt):
    """The call when stmt is an expression statement holding a call, else None."""
    return stmt.value if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) else None


def _guarded_module(try_node):
    """The module an import fallback guards: X when the try's body is exactly `import X` (one
    undotted name, an alias allowed), else None. A dotted import can fail on its parent package, whose
    import error names the parent, so no re-raise can name the module it guards."""
    body = try_node.body
    if len(body) == 1 and isinstance(body[0], ast.Import) and len(body[0].names) == 1 \
            and "." not in body[0].names[0].name:
        return body[0].names[0].name
    return None


def _is_import_os(stmt):
    """True when stmt is exactly `import os`, which binds the name the exit's os._exit reads."""
    return isinstance(stmt, ast.Import) and [(alias.name, alias.asname)
                                             for alias in stmt.names] == [("os", None)]


def _is_import_sys(stmt):
    """True when stmt is exactly `import sys`, which binds the name the diagnostic and the version
    test read."""
    return isinstance(stmt, ast.Import) and [(alias.name, alias.asname)
                                             for alias in stmt.names] == [("sys", None)]


def _sys_bound_before(tree, try_node):
    """True when a module-level statement of tree that ends before try_node begins is exactly
    `import sys` (_is_import_sys). Module-level statements run in order, and a try nested in one (a
    class body's) runs while that statement runs, so such an import has bound sys by then. An import
    in a function, a class, a branch or a try, an aliased one and one after the try do not count."""
    return any(_is_import_sys(stmt) and stmt.end_lineno < try_node.lineno for stmt in tree.body)


def _literal_binding(stmt):
    """The bound name when stmt is exactly NAME = "<string literal>" with NAME none of
    FALLBACK_SHAPE_NAMES, else None."""
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name) \
            and stmt.targets[0].id not in FALLBACK_SHAPE_NAMES and isinstance(stmt.value, ast.Constant) \
            and type(stmt.value.value) is str:
        return stmt.targets[0].id
    return None


def _is_message(node, bound):
    """True when node is the canonical message: a string literal, an f-string whose every replacement
    field is a plain {NAME} with no format spec, a NAME, or a + concatenation of those, each NAME one
    of bound (bound to a string literal earlier in the handler). Evaluating it only joins and formats
    str values: it calls no user code, so it cannot end the process or close a stream, and the write
    receives a str."""
    stack = [node]
    while stack:
        part = stack.pop()
        if isinstance(part, ast.BinOp) and isinstance(part.op, ast.Add):
            stack.extend((part.left, part.right))
        elif isinstance(part, ast.JoinedStr):
            stack.extend(part.values)
        elif isinstance(part, ast.FormattedValue):
            if part.format_spec is not None or not isinstance(part.value, ast.Name) \
                    or part.value.id not in bound:
                return False
        elif isinstance(part, ast.Name):
            if part.id not in bound:
                return False
        elif not (isinstance(part, ast.Constant) and type(part.value) is str):
            return False
    return True


def _stderr_args(stmt, callee):
    """The positional arguments when stmt is exactly a call of callee (FALLBACK_WRITE or
    FALLBACK_FLUSH) with no keyword argument, else None."""
    call = _expr_call(stmt)
    return call.args if call is not None and _dump(call.func) == callee and not call.keywords else None


def _is_wrapped_diagnostic(stmt, bound):
    """The canonical diagnostic, with nothing else in any part of the try statement:
        try:
            sys.stderr.write(<message>)
            sys.stderr.flush()
        except BaseException:
            pass
    with <message> a canonical message (_is_message) over the names in bound."""
    if not (isinstance(stmt, ast.Try) and len(stmt.body) == 2 and len(stmt.handlers) == 1
            and not stmt.orelse and not stmt.finalbody):
        return False
    write = _stderr_args(stmt.body[0], FALLBACK_WRITE)
    handler = stmt.handlers[0]
    return write is not None and len(write) == 1 and _is_message(write[0], bound) \
        and _stderr_args(stmt.body[1], FALLBACK_FLUSH) == [] \
        and isinstance(handler.type, ast.Name) and handler.type.id == "BaseException" \
        and handler.name is None and len(handler.body) == 1 and isinstance(handler.body[0], ast.Pass)


def _is_version_test(node):
    """True when node is exactly tuple(sys.version_info[:2]) < (<int literal>, ...), the guard's own
    comparison: it reads the version, compares two tuples of ints and calls nothing else."""
    return isinstance(node, ast.Compare) and _dump(node.left) == FALLBACK_VERSION_LEFT \
        and len(node.ops) == 1 and isinstance(node.ops[0], ast.Lt) \
        and isinstance(node.comparators[0], ast.Tuple) and all(
            isinstance(elt, ast.Constant) and type(elt.value) is int for elt in node.comparators[0].elts)


def _is_diagnostic(stmt, bound):
    """The canonical diagnostic, or the version split the shared tooling uses to choose its message:
    an if/else on the canonical version test (_is_version_test) whose two branches are each exactly
    the canonical diagnostic."""
    if isinstance(stmt, ast.If):
        return _is_version_test(stmt.test) and len(stmt.body) == 1 and len(stmt.orelse) == 1 \
            and _is_wrapped_diagnostic(stmt.body[0], bound) and _is_wrapped_diagnostic(stmt.orelse[0], bound)
    return _is_wrapped_diagnostic(stmt, bound)


def _is_os_exit(stmt):
    """True when stmt is exactly os._exit(<the refusal or nonblocking exit, a literal>)."""
    call = _expr_call(stmt)
    return call is not None and isinstance(call.func, ast.Attribute) and call.func.attr == "_exit" \
        and isinstance(call.func.value, ast.Name) and call.func.value.id == "os" and not call.keywords \
        and len(call.args) == 1 and isinstance(call.args[0], ast.Constant) \
        and type(call.args[0].value) is int and call.args[0].value in (REFUSAL_EXIT, NONBLOCKING_EXIT)


def _is_other_module_reraise(stmt, handler, guarded):
    """True when stmt is exactly `if <exc>.name != "<guarded>": raise` in an
    `except ModuleNotFoundError as <exc>` or `except ImportError as <exc>` handler, with guarded the
    module the fallback guards (_guarded_module): it hands an import error for any other module back
    unchanged, so only the guarded module's absence refuses. An unnamed handler and a None guarded
    (no single undotted import, or a try/except*, whose handler receives an ExceptionGroup with no
    .name) never match: the comparison would read None.name, or compare <exc>.name with None."""
    return guarded is not None and handler.name is not None \
        and isinstance(handler.type, ast.Name) and handler.type.id in ("ModuleNotFoundError", "ImportError") \
        and isinstance(stmt, ast.If) and _dump(stmt.test) == _dump(ast.parse(
            "{}.name != {!r}".format(handler.name, guarded), mode="eval").body) \
        and len(stmt.body) == 1 and isinstance(stmt.body[0], ast.Raise) and stmt.body[0].exc is None \
        and not stmt.orelse


def _canonical_departure(handler, guarded, sys_bound):
    """None when an import-fallback handler's body is exactly the canonical refusal: an optional
    re-raise naming the guarded module (_is_other_module_reraise), `import os`, any literal bindings
    (_literal_binding), the canonical diagnostic over the names they bind (_is_diagnostic), then
    os._exit. Otherwise the line of the first statement that departs from it (the handler's last line
    when a required statement is missing), or the handler's own line when its `as` name is one of
    FALLBACK_SHAPE_NAMES or sys_bound (_sys_bound_before) is false. Every statement is matched whole,
    so a re-raise naming another module, a missing `import os`, a message or version test outside the
    grammar, a re-raise in the diagnostic's handler, a flush before the write, a missing flush, a
    write to another stream, an extra statement anywhere or a missing os._exit departs."""
    if handler.name in FALLBACK_SHAPE_NAMES or not sys_bound:
        return handler.lineno
    body = list(handler.body)
    if body and _is_other_module_reraise(body[0], handler, guarded):
        body = body[1:]
    bound = set()
    index = 0
    for matches in (_is_import_os, None, lambda stmt: _is_diagnostic(stmt, bound), _is_os_exit):
        if matches is None:
            while index < len(body) and _literal_binding(body[index]) is not None:
                bound.add(_literal_binding(body[index]))
                index += 1
            continue
        if index == len(body):
            return handler.body[-1].end_lineno
        if not matches(body[index]):
            return body[index].lineno
        index += 1
    return body[index].lineno if index < len(body) else None


def is_canonical_fallback(handler, guarded, sys_bound):
    """True when an import-fallback handler's body is exactly the canonical refusal
    (_canonical_departure); guarded is the module its plain try imports (_guarded_module, None for a
    try/except*) and sys_bound whether a module-level `import sys` precedes the try
    (_sys_bound_before)."""
    return _canonical_departure(handler, guarded, sys_bound) is None


def _fallback_action(handler):
    """The first import-time construct in a non-canonical handler that can end the process, raise
    or write (a call, a raise, a try, a with, an await or yield, an assert, a decorated definition
    or a class with bases or keywords), as (line, description); None for a plain fallback such as
    `NAME = None`, `pass`, an alternative import or an undecorated def."""
    kinds = ((ast.Call, "a call"), (ast.Raise, "a raise"), ((ast.Try, ast.TryStar), "a try statement"),
             ((ast.With, ast.AsyncWith), "a with statement"),
             ((ast.Await, ast.Yield, ast.YieldFrom), "an await or yield"), (ast.Assert, "an assert"))
    found = []
    for node in _import_time_nodes(handler.body):
        for kind, description in kinds:
            if isinstance(node, kind):
                found.append((node.lineno, node.col_offset, description))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.decorator_list:
            found.append((node.lineno, node.col_offset, "a decorated definition"))
        if isinstance(node, ast.ClassDef) and (node.bases or node.keywords):
            found.append((node.lineno, node.col_offset, "a class with bases or keywords"))
    return min(found)[::2] if found else None


def _fallback_handler_findings(rel, handler, guarded, sys_bound):
    """A finding when one import-fallback handler is neither the canonical refusal
    (is_canonical_fallback) nor a plain fallback that cannot end the process (_fallback_action)."""
    departure = _canonical_departure(handler, guarded, sys_bound)
    action = None if departure is None else _fallback_action(handler)
    if action is None:
        return []
    return ["{}:{}: an import fallback departs here from the canonical write-flush-exit refusal, and "
            "it is no plain fallback (it holds {} at line {}); a retired or altered shape can lose "
            "the refusal exit or its diagnostic (`raise SystemExit` or sys.exit becomes exit 120 when "
            "the sys.stderr flush at interpreter exit fails, an unwrapped write raises when "
            "sys.stderr is None, a re-raise turns the refusal into exit 1, an unflushed or "
            "late-flushed write is lost to os._exit, and a call in the message or version test can "
            "end the process, close the stream or raise); {}".format(
                rel, departure, action[1], action[0], FALLBACK_GUIDANCE)]


def fallback_findings(root):
    """The fallback leg: every module-level import fallback in the tree is the canonical refusal or a
    plain fallback, never a retired or altered shape (see the module docstring)."""
    findings = []
    for rel in _python_files(root):
        tree = _parse(root, rel)
        try:
            for node in _import_time_nodes(tree.body):
                if isinstance(node, (ast.Try, ast.TryStar)) and any(
                        isinstance(item, (ast.Import, ast.ImportFrom)) for item in node.body):
                    guarded = _guarded_module(node) if isinstance(node, ast.Try) else None
                    sys_bound = _sys_bound_before(tree, node)
                    for handler in node.handlers:
                        findings.extend(_fallback_handler_findings(rel, handler, guarded, sys_bound))
        except (MemoryError, RecursionError) as exc:
            raise _too_complex(rel, exc)
    return findings


def documentation_findings(root, floor):
    """Each declaration file must state the floor phrase as many times as DECLARATION_COPIES says (once
    by default), and every statement of the floor in the form "Python <floor> or|and <word>" must be
    exactly the phrase."""
    phrase = "Python %d.%d or newer" % floor
    variant_re = re.compile(r"(?i)(?<![A-Za-z0-9_])c?python{0}+{1}(?![0-9]|\.[0-9]){0}+(?:or|and){0}+"
                            r"[A-Za-z]+".format(CLAIM_SEP, re.escape("%d.%d" % floor)))
    found = []
    for rel in DECLARATION_FILES:
        text = _read_text(root / rel)
        count, want = text.count(phrase), DECLARATION_COPIES.get(rel, 1)
        if not count:
            found.append("{}: does not state {!r}".format(rel, phrase))
        elif count != want:
            found.append("{}: states {!r} {} time(s), not the {} in DECLARATION_COPIES".format(
                rel, phrase, count, want))
        found.extend("{}:{}: states the floor as {!r}, not as {!r}".format(
            rel, text.count("\n", 0, match.start()) + 1, match.group(0), phrase)
            for match in variant_re.finditer(text) if match.group(0) != phrase)
    return found


def documentation_claim_findings(root, floor):
    """Each Python version below the floor that a declaration file names, with its line."""
    found = []
    for rel in DECLARATION_FILES:
        text = _read_text(root / rel)
        for match in OLDER_CLAIM_RE.finditer(text):
            parts = next(match.group(*pair) for pair in (("major", "minor"), ("only", "only"),
                                                         ("op", "op_minor"), ("bare", "bare_minor"))
                         if match.group(pair[0]) is not None)
            try:
                version = (int(parts[0]), 0 if match.group("only") is not None else int(parts[1]))
            except ValueError as exc:
                raise CannotEvaluate("{}: a version too long to read: {}".format(rel, exc))
            if version < floor:
                named = parts[0] if match.group("only") is not None else "{}.{}".format(*parts)
                found.append("{}:{}: names Python {}, below the floor {}.{}; a declaration may "
                             "not state an older version".format(
                                 rel, text.count("\n", 0, match.start()) + 1, named, *floor))
    return found


def evaluate(root):
    """Run every enabled leg over root; return (exit code, report lines)."""
    try:
        source = load_source(root)
        floor = source["floor"]
        findings = []
        findings.extend(source_findings(source))
        findings.extend(switch_findings(source))
        findings.extend(pin_findings(root, floor))
        findings.extend(guard_findings(root, source["surfaces"], floor, source["nonblocking"]))
        findings.extend(dynamic_findings(root, source["surfaces"], floor, source["nonblocking"]))
        findings.extend(fallback_findings(root))
        findings.extend(tomllib_findings(root))
        if source["completeness"]:
            findings.extend(completeness_findings(root, source["surfaces"]))
        if source["documentation"]:
            findings.extend(documentation_findings(root, floor))
            findings.extend(documentation_claim_findings(root, floor))
    except CannotEvaluate as exc:
        return 2, ["CANNOT EVALUATE: {}".format(exc)]
    if findings:
        return 1, ["FAIL: " + finding for finding in findings]
    return 0, ["PASS: python floor {}.{} ({}): source, pins, guard, dynamic, fallback and tomllib legs over {} "
               "guarded surface(s); completeness check {}, documentation and claims checks {}".format(
                   floor[0], floor[1], SOURCE_REL, len(source["surfaces"]),
                   "ON" if source["completeness"] else "OFF (completeness-check = false)",
                   "ON" if source["documentation"] else "OFF (documentation-check = false)")]


# ---------------------------------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------------------------------

FAILURES = []
EXECUTED = []
_EXECUTED_SET = set()
# Red-on-revert: each leg's call in evaluate(), removed in a copy of this gate.
REVERT_CALLS = (
    ("source", "source_findings(source)"),
    ("switch", "switch_findings(source)"),
    ("pins", "pin_findings(root, floor)"),
    ("guard", "guard_findings(root, source[\"surfaces\"], floor, source[\"nonblocking\"])"),
    ("dynamic", "dynamic_findings(root, source[\"surfaces\"], floor, source[\"nonblocking\"])"),
    ("fallback", "fallback_findings(root)"),
    ("tomllib", "tomllib_findings(root)"),
    ("completeness", "completeness_findings(root, source[\"surfaces\"])"),
    ("documentation", "documentation_findings(root, floor)"),
    ("claims", "documentation_claim_findings(root, floor)"),
)


def check(name, got, want):
    if name in _EXECUTED_SET:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name), file=sys.stderr)
        sys.exit(2)
    _EXECUTED_SET.add(name)
    EXECUTED.append(name)
    if got != want:
        FAILURES.append("{}: got {!r}, want {!r}".format(name, got, want))


def _source_text(floor="3.14", surfaces=(), completeness=False, documentation=True, extra="",
                 nonblocking=()):
    return ("format-version = 1\npython-floor = {}\nguarded-surfaces = {}\nnonblocking-surfaces = {}\n"
            "completeness-check = {}\ndocumentation-check = {}\n{}".format(
                json.dumps(floor), json.dumps(list(surfaces)), json.dumps(list(nonblocking)),
                "true" if completeness else "false", "true" if documentation else "false", extra))


def _floor_read(base, floor):
    """The (major, minor) load_source reads from a source naming floor, or "cannot-evaluate"."""
    try:
        return load_source(_fixture(base, source=_source_text(floor=floor)))["floor"]
    except CannotEvaluate:
        return "cannot-evaluate"


def _write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _declared(floor_text="3.14"):
    """Every declaration file, stating the floor as many times as DECLARATION_COPIES says."""
    return {rel: "Requires Python {} or newer.\n".format(floor_text) * DECLARATION_COPIES.get(rel, 1)
            for rel in DECLARATION_FILES}


def _track(root):
    """Make root a git repository whose index holds what git add -A takes (an ignored file stays out),
    under a private configuration."""
    _fixture_git(root, "init", "-q")
    _fixture_git(root, "add", "-A")
    return root


def _fixture_git(root, *args):
    """Run git with args in the fixture root under a private configuration; a failure stops the
    self-test as cannot-evaluate."""
    env = dict(CHILD_ENV, HOME=str(root), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    try:
        subprocess.run(["git", "-C", str(root), "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c",
                        "maintenance.auto=false"] + list(args), env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, check=True, timeout=CHILD_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("fixture git launch failed: {}".format(exc))


def _fixture(base, source=None, workflow_pin="3.14", template_pin="3.14", files=None, pin_quote="'",
             declarations=True, job="q", track=False):
    """A clean tree; workflow_pin is the version on quality.yml line 6, in the job named job, or with
    pin_quote="" the whole text after that line's indentation. Every declaration file states the floor
    unless declarations is false; files are written after them. With track, the tree is a git
    repository with every file but an ignored one tracked (the completeness leg reads the index)."""
    root = Path(tempfile.mkdtemp(prefix="tree-", dir=base))
    for rel, text in (_declared() if declarations else {}).items():
        _write(root, rel, text)
    _write(root, SOURCE_REL, _source_text() if source is None else source)
    pin = "python-version: {0}{1}{0}".format(pin_quote, workflow_pin) if pin_quote else workflow_pin
    _write(root, WORKFLOWS_REL + "/quality.yml",
           "jobs:\n  {}:\n    steps:\n      - uses: actions/setup-python@v5\n        with:\n"
           "          {}\n".format(job, pin))
    _write(root, PIN_FILES[0], "      - uses: actions/setup-python@v5\n        with:\n"
           "          python-version: '{}'\n".format(template_pin))
    _write(root, PIN_FILES[1], "TEMPLATE = \"\"\"\n          python-version: '{}'\n\"\"\"\n".format(
        template_pin))
    for rel, text in (files or {}).items():
        _write(root, rel, text)
    return _track(root) if track else root


def _entry(guard, before="", after="open(\"RAN\", \"w\").close()\n"):
    return before + guard + "\n" + after + "\nif __name__ == \"__main__\":\n    pass\n"


def _has(lines, marker):
    return any(marker in line for line in lines)


# Inputs tomllib refuses without a TOMLDecodeError: RecursionError on a value nested past the recursion
# limit and, from CPython 3.14.8, on a key of more than 1000 dotted parts (emulated by _key_part_capped
# on an interpreter without that cap), and a bare ValueError on an integer past the 4300-digit limit.
DEEP_TOML = "deep = " + "[" * 5000 + "]" * 5000 + "\n"
LONG_KEY_TOML = "k" + ".k" * 1000 + " = 1\n"
LONG_INT_TOML = "long = 1" + "0" * 5000 + "\n"


def _key_part_capped(thunk, kind=RecursionError, fired=None):
    """thunk() with tomllib refusing a key of more than 1000 parts by RecursionError, as CPython 3.14.8
    does (or by kind, MemoryError to emulate a many-part key under a memory limit). The requested class
    is injected even when the underlying parse_key refuses the key first (an interpreter with its own
    cap raises RecursionError inside it), so the class a vector asserts never depends on the host.
    fired, when given, is a list the wrapper appends each class it raises to, so a vector asserts what
    it injected. Self-test only: tomllib._parser.parse_key is rebound for the call and then restored; a
    vector asserts the class and the caller's own refusal text, never this message."""
    real = tomllib._parser.parse_key

    def capped(src, pos):
        try:
            pos, key = real(src, pos)
        except (RecursionError, MemoryError):
            if fired is not None:
                fired.append(kind)
            raise kind("emulated key-part cap") from None
        if len(key) > 1000:
            if fired is not None:
                fired.append(kind)
            raise kind("emulated key-part cap")
        return pos, key
    tomllib._parser.parse_key = capped
    try:
        return thunk()
    finally:
        tomllib._parser.parse_key = real


def _raises(text, kind, capped=False):
    """True when tomllib refuses text with exactly the class kind (under the emulated key-part refusal of
    that class when capped), so the vector is live here."""
    def parse():
        try:
            tomllib.loads(text)
        except Exception as exc:  # noqa: BLE001  the class raised is the observation
            return type(exc) is kind
        return False
    return _key_part_capped(parse, kind) if capped else parse()


def _manifest_refusal(base, text, capped=False):
    """(result, stderr) of _expected_check_ids over a manifest holding text; CHECKS_MANIFEST is restored."""
    import contextlib
    import io
    global CHECKS_MANIFEST
    path = Path(tempfile.mkdtemp(prefix="manifest-", dir=base)) / "selftest_checks.toml"
    path.write_text(text, encoding="utf-8")
    saved, CHECKS_MANIFEST = CHECKS_MANIFEST, path
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            got = (_key_part_capped(_expected_check_ids, RecursionError if capped is True else capped) if capped
                   else _expected_check_ids())
    finally:
        CHECKS_MANIFEST = saved
    return got, err.getvalue()


# Fixture modules for the tomllib leg: {head} is one line, so the parse call is on line 4; TOMLLIB_HANDLED_TEXT
# wraps it in a try whose handler clause and body are given.
TOMLLIB_SITE_TEXT = "{head}\n\ndef read(text):\n    return {call}(text)\n"
TOMLLIB_HANDLED_TEXT = ("{head}\n\ndef read(text):\n    try:\n        return {call}(text)\n    except{handler}:\n"
                        "        {body}\n")
def _tomllib_row(function, form="call", count=1, caller=None, reason="test-code", path="tools/site.py"):
    """One [[site]] row of the recorded table, CALLER when caller is given and EXEMPT otherwise."""
    tail = "caller = {}\n".format(json.dumps(caller)) if caller else "reason = {}\n".format(json.dumps(reason))
    return "[[site]]\npath = {}\nfunction = {}\nform = \"{}\"\ncount = {}\nclass = \"{}\"\n{}".format(
        json.dumps(path), json.dumps(function), form, count, "CALLER" if caller else "EXEMPT", tail)


def _tomllib_leg(base, text, *rows, table=None):
    """(code, lines) of evaluate() over a clean fixture holding tools/site.py and, when rows or table
    are given, a recorded table."""
    files = {"tools/site.py": text}
    if rows or table is not None:
        files[TOMLLIB_TABLE_REL] = table if table is not None else "format-version = 1\n" + "".join(rows)
    return evaluate(_fixture(base, files=files))


def _load_path(name, path):
    """A module loaded from path through importlib under name, never run as a script."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tomllib_cases(base):
    """The tomllib leg: each spelling unhandled fails and handled passes; each handler shape that is
    not the three classes or broader fails; each unresolved form fails unless an EXEMPT row records it;
    each table rule; and the production sites this leg found, each under deep nesting and both
    emulated key-part refusals (RecursionError, MemoryError), each asserting the class and the site's own
    refusal text, never a parser message."""
    covered = " (ValueError, RecursionError, MemoryError) as exc"
    for unhandled_id, handled_id, head, call in (
            ("tomllib/spelling-import-unhandled-fails", "tomllib/spelling-import-handled-passes",
             "import tomllib", "tomllib.loads"),
            ("tomllib/spelling-import-load-unhandled-fails", "tomllib/spelling-import-load-handled-passes",
             "import tomllib", "tomllib.load"),
            ("tomllib/spelling-import-as-unhandled-fails", "tomllib/spelling-import-as-handled-passes",
             "import tomllib as t", "t.loads"),
            ("tomllib/spelling-from-import-unhandled-fails", "tomllib/spelling-from-import-handled-passes",
             "from tomllib import loads", "loads"),
            ("tomllib/spelling-from-import-as-unhandled-fails", "tomllib/spelling-from-import-as-handled-passes",
             "from tomllib import loads as parse", "parse"),
            ("tomllib/spelling-from-import-load-as-unhandled-fails", "tomllib/spelling-from-import-load-as-handled-passes",
             "from tomllib import load as read_toml", "read_toml"),
            ("tomllib/spelling-parser-submodule-unhandled-fails", "tomllib/spelling-parser-submodule-handled-passes",
             "import tomllib._parser as p", "p.loads"),
            ("tomllib/spelling-re-export-attribute-unhandled-fails", "tomllib/spelling-re-export-attribute-handled-passes",
             "import helper", "helper.tomllib.loads"),
            ("tomllib/spelling-re-export-from-unhandled-fails", "tomllib/spelling-re-export-from-handled-passes",
             "from helper import tomllib as reexported", "reexported.loads")):
        code, lines = _tomllib_leg(base, TOMLLIB_SITE_TEXT.format(head=head, call=call))
        check(unhandled_id,
              (code, _has(lines, "tools/site.py:4: {} in read is not HANDLED".format(call))), (1, True))
        code, lines = _tomllib_leg(base, TOMLLIB_HANDLED_TEXT.format(head=head, call=call, handler=covered,
                                                                    body="raise SystemExit(2)"))
        check(handled_id, code, 0)
    for check_id, handler, want in (("tomllib/handler-tuple", covered, 0), ("tomllib/handler-exception", " Exception", 0),
                                ("tomllib/handler-base-exception", " BaseException", 0), ("tomllib/handler-bare", "", 0),
                                ("tomllib/handler-runtime-error-base", " (ValueError, RuntimeError, MemoryError)", 0),
                                ("tomllib/handler-no-memory-error", " (ValueError, RecursionError)", 1),
                                ("tomllib/handler-no-recursion-error", " (ValueError, MemoryError)", 1),
                                ("tomllib/handler-decode-error-not-value-error",
                                 " (tomllib.TOMLDecodeError, RecursionError, MemoryError)", 1),
                                ("tomllib/handler-unreadable-class", " ERRORS", 1)):
        code, _lines = _tomllib_leg(base, TOMLLIB_HANDLED_TEXT.format(
            head="import tomllib", call="tomllib.loads", handler=handler, body="raise SystemExit(2)"))
        check(check_id, code, want)
    code, _lines = _tomllib_leg(base, TOMLLIB_HANDLED_TEXT.format(
        head="import tomllib", call="tomllib.loads", handler=" Exception", body="raise"))
    check("tomllib/handler-bare-reraise-fails", code, 1)
    code, _lines = _tomllib_leg(base, "import tomllib\n\n\ndef read(text):\n    try:\n        try:\n"
                                "            return tomllib.loads(text)\n        except ValueError:\n"
                                "            return None\n    except (RecursionError, MemoryError):\n"
                                "        return None\n")
    check("tomllib/handler-nested-union-passes", code, 0)
    code, lines = _tomllib_leg(base, "import tomllib\n\n\ndef read(text):\n    try:\n"
                                     "        return (lambda: tomllib.loads(text))()\n    except Exception:\n"
                                     "        return None\n")
    check("tomllib/lambda-inside-try-fails", (code, _has(lines, "in read.<lambda> is not HANDLED")), (1, True))
    nested = ("import tomllib\n\n\ndef suite():\n    class Tests:\n        def store_manifest(self, text):\n"
              "            return tomllib.loads(text)\n    return Tests\n")
    code, lines = _tomllib_leg(base, nested)
    check("tomllib/nested-class-method-unclassified-fails",
          (code, _has(lines, "in suite.Tests.store_manifest is not HANDLED")), (1, True))
    check("tomllib/nested-class-method-recorded-exempt-passes",
          _tomllib_leg(base, nested, _tomllib_row("suite.Tests.store_manifest"))[0], 0)
    code, _lines = _tomllib_leg(base, "import tomllib\n\n\ndef read(text):\n    try:\n        return 1\n"
                                      "    except Exception:\n        return tomllib.loads(text)\n")
    check("tomllib/call-in-handler-fails", code, 1)
    unresolved = "a tomllib form the scan cannot resolve"
    for fail_id, exempt_id, text, function in (
            ("tomllib/alias-saved-parser-fails", "tomllib/alias-saved-parser-recorded-exempt-passes",
             "import tomllib\n\nparse = tomllib.loads\n", "<module>"),
            ("tomllib/alias-getattr-module-fails", "tomllib/alias-getattr-module-recorded-exempt-passes",
             "import tomllib\n\n\ndef read(text):\n    return getattr(tomllib, \"loads\")(text)\n",
             "read"),
            ("tomllib/alias-module-dict-subscript-fails",
             "tomllib/alias-module-dict-subscript-recorded-exempt-passes",
             "import tomllib\n\n\ndef read(text):\n    return tomllib.__dict__[\"loads\"](text)\n",
             "read"),
            ("tomllib/alias-module-getattribute-fails",
             "tomllib/alias-module-getattribute-recorded-exempt-passes",
             "import tomllib\n\n\ndef read(text):\n    return tomllib.__getattribute__(\"loads\")(text)\n",
             "read"),
            ("tomllib/alias-import-module-string-fails", "tomllib/alias-import-module-string-recorded-exempt-passes",
             "import importlib\n\n\ndef read(text):\n"
             "    return importlib.import_module(\"tomllib\").loads(text)\n", "read"),
            ("tomllib/alias-star-import-fails", "tomllib/alias-star-import-recorded-exempt-passes",
             "from tomllib import *\n", "<module>")):
        code, lines = _tomllib_leg(base, text)
        check(fail_id, (code, _has(lines, unresolved)), (1, True))
        check(exempt_id,
              _tomllib_leg(base, text, _tomllib_row(function, form="alias"))[0], 0)
    helper = ("import tomllib\n\n\ndef parse(text):\n    return tomllib.loads(text)\n\n\ndef main(text):\n"
              "    try:\n        return parse(text)\n    except{}:\n        return None\n")
    check("tomllib/table-caller-handled-passes",
          _tomllib_leg(base, helper.format(covered), _tomllib_row("parse", caller="main"))[0], 0)
    code, lines = _tomllib_leg(base, helper.format(" ValueError"), _tomllib_row("parse", caller="main"))
    check("tomllib/table-caller-unhandled-fails", (code, _has(lines, "which holds no HANDLED call")), (1, True))
    code, lines = _tomllib_leg(base, helper.format(covered), _tomllib_row("parse", caller="absent"))
    check("tomllib/table-caller-missing-fails", (code, _has(lines, "which holds no HANDLED call")), (1, True))
    plain = TOMLLIB_SITE_TEXT.format(head="import tomllib", call="tomllib.loads")
    check("tomllib/table-exempt-passes", _tomllib_leg(base, plain, _tomllib_row("read"))[0], 0)
    code, lines = _tomllib_leg(base, plain, _tomllib_row("read"), _tomllib_row("gone"))
    check("tomllib/table-stale-row-fails", (code, _has(lines, "names a call that no longer exists")), (1, True))
    code, lines = _tomllib_leg(base, TOMLLIB_HANDLED_TEXT.format(
        head="import tomllib", call="tomllib.loads", handler=covered, body="return None"), _tomllib_row("read"))
    check("tomllib/table-row-for-handled-call-fails",
          (code, _has(lines, "names a call that no longer exists or is now HANDLED")), (1, True))
    code, lines = _tomllib_leg(base, plain, _tomllib_row("read", count=2))
    check("tomllib/table-count-mismatch-fails", (code, _has(lines, "records 2, but the scan finds 1")), (1, True))
    for check_id, rows, table in (
            ("tomllib/table-unknown-reason-cannot-evaluate", (_tomllib_row("read", reason="trusted"),), None),
            ("tomllib/table-caller-alias-cannot-evaluate", (_tomllib_row("read", form="alias", caller="main"),), None),
            ("tomllib/table-duplicate-row-cannot-evaluate", (_tomllib_row("read"), _tomllib_row("read")), None),
            ("tomllib/table-unknown-key-cannot-evaluate", ("[[site]]\npath = \"tools/site.py\"\nfunction = \"read\"\nform = \"call\"\n"
                             "count = 1\nclass = \"EXEMPT\"\nreason = \"test-code\"\nnote = \"x\"\n",), None),
            ("tomllib/table-deep-nesting-cannot-evaluate", (), DEEP_TOML), ("tomllib/table-overlong-integer-cannot-evaluate", (), LONG_INT_TOML)):
        code, lines = _tomllib_leg(base, plain, *rows, table=table)
        check(check_id, (code, _has(lines, TOMLLIB_TABLE_REL)), (2, True))
    for check_id, kind in (("tomllib/table-key-1001-parts-RecursionError-cannot-evaluate", RecursionError),
                           ("tomllib/table-key-1001-parts-MemoryError-cannot-evaluate", MemoryError)):
        code, lines = _key_part_capped(lambda: _tomllib_leg(base, plain, table=LONG_KEY_TOML), kind)
        check(check_id,
              (code, _has(lines, TOMLLIB_TABLE_REL + ": does not parse")), (2, True))
    # First-catcher coverage (per class, source order, innermost try first): a handler that can
    # re-raise what it caught, a pass-only body, or a class name the scan cannot read never covers.
    code, lines = _tomllib_leg(base, "import tomllib\n\n\ndef read(text):\n    try:\n"
                               "        return tomllib.loads(text)\n    except RecursionError:\n"
                               "        raise\n    except Exception:\n        return None\n")
    check("tomllib/handler-reraise-before-exception-fails", (code, _has(lines, "is not HANDLED")), (1, True))
    code, _lines = _tomllib_leg(base, TOMLLIB_HANDLED_TEXT.format(
        head="import tomllib", call="tomllib.loads", handler=" Exception as exc",
        body="if isinstance(exc, RecursionError):\n            raise\n        return None"))
    check("tomllib/handler-conditional-reraise-fails", code, 1)
    code, _lines = _tomllib_leg(base, TOMLLIB_HANDLED_TEXT.format(
        head="import tomllib", call="tomllib.loads", handler=" Exception as exc", body="raise exc"))
    check("tomllib/handler-raise-bound-name-fails", code, 1)
    code, _lines = _tomllib_leg(base, TOMLLIB_HANDLED_TEXT.format(
        head="import tomllib", call="tomllib.loads", handler=covered, body="pass"))
    check("tomllib/handler-pass-only-fails", code, 1)
    code, _lines = _tomllib_leg(base, "import tomllib\n\nRecursionError = OSError\n\n\ndef read(text):\n"
                                "    try:\n        return tomllib.loads(text)\n"
                                "    except (ValueError, RecursionError, MemoryError):\n        return None\n")
    check("tomllib/handler-rebound-class-name-fails", code, 1)
    code, _lines = _tomllib_leg(base, "import tomllib\n\n\ndef read(text):\n    try:\n"
                                "        return tomllib.loads(text)\n"
                                "    except tomllib.TOMLDecodeError:\n        return None\n"
                                "    except (ValueError, RecursionError, MemoryError):\n        return None\n")
    check("tomllib/handler-decode-error-first-then-covered-passes", code, 0)
    # The valueerror-passthrough row: verified against the one shape whose only re-raise is the single
    # statement of `if isinstance(<bound name>, ValueError): raise`.
    passthrough = ("import tomllib\n\n\ndef read(text):\n    try:\n        return tomllib.loads(text)\n"
                   "    except (ValueError, RecursionError, MemoryError) as exc:\n"
                   "        if isinstance(exc, ValueError):\n            raise\n"
                   "        raise ValueError(str(exc)) from exc\n")
    code, lines = _tomllib_leg(base, passthrough)
    check("tomllib/handler-valueerror-passthrough-unrecorded-fails",
          (code, _has(lines, "is not HANDLED")), (1, True))
    check("tomllib/table-valueerror-passthrough-passes",
          _tomllib_leg(base, passthrough, _tomllib_row("read", reason="valueerror-passthrough"))[0], 0)
    code, lines = _tomllib_leg(base, passthrough.replace("isinstance(exc, ValueError)", "text"),
                               _tomllib_row("read", reason="valueerror-passthrough"))
    check("tomllib/table-valueerror-passthrough-unguarded-fails",
          (code, _has(lines, "could let RecursionError or MemoryError escape")), (1, True))
    code, lines = _tomllib_leg(base, "import tomllib\n\nparse = tomllib.loads\n",
                               _tomllib_row("<module>", form="alias", reason="valueerror-passthrough"))
    check("tomllib/table-valueerror-passthrough-alias-cannot-evaluate",
          (code, _has(lines, TOMLLIB_TABLE_REL)), (2, True))
    # A non-string class is a named cannot-evaluate, never a TypeError out of the gate.
    for check_id, bad in (("tomllib/table-class-list-cannot-evaluate", "class = []\n"),
                          ("tomllib/table-class-dict-cannot-evaluate", "class = {}\n")):
        code, lines = _tomllib_leg(base, plain, table="format-version = 1\n[[site]]\n" + bad)
        check(check_id, (code, _has(lines, TOMLLIB_TABLE_REL)), (2, True))
    # A CALLER row's callee is matched by its full qualified name: a different function whose last name
    # part is the same never satisfies it.
    same_name = ("import tomllib\n\n\ndef helper(text):\n    def parse(value):\n"
                 "        return tomllib.loads(value)\n    return parse(text)\n\n\ndef parse(text):\n"
                 "    return None\n\n\ndef main(text):\n    try:\n        return parse(helper(text))\n"
                 "    except (ValueError, RecursionError, MemoryError):\n        return None\n")
    code, lines = _tomllib_leg(base, same_name, _tomllib_row("helper.parse", caller="main"))
    check("tomllib/table-caller-same-name-different-function-fails",
          (code, _has(lines, "which holds no HANDLED call")), (1, True))
    # The emulated key-part cap injects the class it is given even when an underlying cap (here the
    # emulation itself, standing in for CPython 3.14.8's own RecursionError cap) refuses the key first.
    check("tomllib/key-cap-emulation-independent-of-underlying-cap",
          _key_part_capped(lambda: _raises(LONG_KEY_TOML, MemoryError, capped=True), RecursionError), True)
    _tomllib_production_cases(base)
    _gen_resource_cases(base)


def _tomllib_production_cases(base):
    """The production sites the tomllib leg found unhandled, each refusing deep nesting and both
    emulated key-part refusals with its own documented result: the NEWTAB contract script exits 2
    with its cannot-read diagnostic, never a traceback, and the deny hook's roster reader returns its
    unparseable reason, so a machine-store manifest it cannot parse is "not a store". Each case also
    asserts the class: natively observed through _raises (deep nesting and the over-long integer, and
    the emulated cap re-run on its own), and, for an emulated cap, the class the production call's own
    emulation injected (fired)."""
    newtab = _fixture(base, files={".github/check_newtab_contract.py":
                                   _read_text(ROOT / ".github" / "check_newtab_contract.py")})
    contract = _load_path("newtab_contract_floor_probe", newtab / ".github" / "check_newtab_contract.py")
    hook = _load_path("pretooluse_deny_floor_probe", ROOT / "opf" / "enforcement" / "claude" / "pretooluse_deny.py")
    import contextlib
    import io
    for newtab_id, deny_id, text, kind, native in (
            ("tomllib/newtab-contract-deep-exit-2", "tomllib/deny-roster-deep-unparseable-not-a-store",
             DEEP_TOML, None, RecursionError),
            ("tomllib/newtab-contract-key-1001-recursion-exit-2", "tomllib/deny-roster-key-1001-recursion-unparseable-not-a-store",
             LONG_KEY_TOML, RecursionError, RecursionError),
            ("tomllib/newtab-contract-key-1001-memory-exit-2", "tomllib/deny-roster-key-1001-memory-unparseable-not-a-store",
             LONG_KEY_TOML, MemoryError, MemoryError),
            ("tomllib/newtab-contract-overlong-integer-exit-2", "tomllib/deny-roster-overlong-integer-unparseable-not-a-store",
             LONG_INT_TOML, None, ValueError)):
        observed = _raises(text, native, capped=bool(kind))
        expected_fired = [kind.__name__] if kind else []
        _write(newtab, ".aiqt/newtab.toml", text)
        err, fired = io.StringIO(), []
        with contextlib.redirect_stderr(err):
            try:
                code = _key_part_capped(contract.main, kind, fired) if kind else contract.main()
            except Exception as exc:  # noqa: BLE001  an escape is the failure under test
                code = "escaped " + type(exc).__name__
        check(newtab_id,
              (code, "error: cannot read NEWTAB repository declaration" in err.getvalue(), observed,
               sorted({k.__name__ for k in fired})), (2, True, True, expected_fired))
        store = Path(tempfile.mkdtemp(prefix="deny-", dir=base))
        _write(store, "m/manifest.toml", text)
        fired = []
        try:
            doc, reason = _key_part_capped(lambda: hook._read_roster_toml(
                str(store / "m" / "manifest.toml"), "the machine-store manifest"), kind, fired) if kind else \
                hook._read_roster_toml(str(store / "m" / "manifest.toml"), "the machine-store manifest")
            not_store = (_key_part_capped(lambda: hook._is_machine_store(str(store), "m"), kind, fired) if kind
                         else hook._is_machine_store(str(store), "m"))
        except Exception as exc:  # noqa: BLE001  an escape is the failure under test
            doc, reason, not_store = "escaped " + type(exc).__name__, "", None
        check(deny_id,
              (doc, "is unreadable or unparseable" in (reason or ""), not_store, observed,
               sorted({k.__name__ for k in fired})), (None, True, False, True, expected_fired))


def _gen_resource_cases(base):
    """_gen_common.load_toml names a MemoryError at the parse (a many-part key under a memory limit) a
    memory failure inside the ValueError family it maps into, never nesting, and keeps the nesting
    wording for RecursionError; each vector asserts the refusal text, the cause class and the class the
    emulation injected."""
    gen_common = _load_path("_gen_common_floor_probe", ROOT / "tools" / "_gen_common.py")
    toml_path = Path(tempfile.mkdtemp(prefix="genc-", dir=base)) / "input.toml"
    toml_path.write_text(LONG_KEY_TOML, encoding="utf-8")
    for check_id, kind, marker in (
            ("tomllib/gen-common-load-toml-memory-resource-not-nesting", MemoryError,
             "out of memory parsing TOML"),
            ("tomllib/gen-common-load-toml-recursion-nesting-message", RecursionError,
             "TOML nesting is too deep to parse")):
        fired = []
        try:
            _key_part_capped(lambda: gen_common.load_toml(toml_path), kind, fired)
            got = "parsed"
        except ValueError as exc:
            got = (marker in str(exc), type(exc.__cause__).__name__, sorted({k.__name__ for k in fired}))
        except Exception as exc:  # noqa: BLE001  an escape is the failure under test
            got = "escaped " + type(exc).__name__
        check(check_id, got, (True, kind.__name__, [kind.__name__]))


def _noflush_guard_text(name, floor, modes=None, code=REFUSAL_EXIT):
    """The retired wrapped-write guard shape, rebuilt from the canonical text by dropping each
    explicit flush and the `import os`, and ending with `raise SystemExit` instead of os._exit:
    the wrapped write held the refusal exit against a failing write, but `raise SystemExit`
    unwinds into CPython's interpreter-exit flush of the std streams, and a sys.stderr whose
    flush fails there replaces the code with the interpreter's own exit 120. Kept only so the
    self-test proves the gate refuses the shape and the flushraises vector catches its exit 120."""
    out = []
    for line in guard_text(name, floor, modes, code).split("\n"):
        stripped = line.strip(" ")
        if stripped in ("import os", "sys.stderr.flush()", "sys.stdout.flush()"):
            continue
        if stripped.startswith("os._exit("):
            line = line.replace("os._exit(", "raise SystemExit(", 1)
        out.append(line)
    return "\n".join(out)


def _old_guard_text(name, floor, modes=None, code=REFUSAL_EXIT):
    """The retired pre-fix guard shape, rebuilt from the wrapped-write text by unwrapping each
    try/except around a diagnostic write: there the write ran bare before `raise SystemExit`, so
    with stderr unavailable the write raised out of the guard and the process exited 1, a
    non-blocking error on PreToolUse (fail open). Kept only so the self-test proves the gate
    refuses the shape and the stderr vectors catch its fail-open."""
    out, dedent, in_handler = [], None, False
    for line in _noflush_guard_text(name, floor, modes, code).split("\n"):
        stripped = line.strip(" ")
        indent = len(line) - len(line.lstrip(" "))
        if stripped == "try:":
            dedent, in_handler = indent, False
            continue
        if dedent is not None and stripped == "except BaseException:" and indent == dedent:
            in_handler = True
            continue
        if in_handler and stripped == "pass" and indent == dedent + 4:
            dedent, in_handler = None, False
            continue
        if dedent is not None and not in_handler and indent > dedent:
            line = line[4:]
        out.append(line)
    return "\n".join(out)


class _ParserMismatch(Exception):
    """tomllib's private key parser does not fit the parse_key(src, pos) -> (pos, key) the injection
    wraps."""


def _key_depth_bounded(real, calls, kind=RecursionError):
    """tomllib's key parser, made to raise RecursionError on a key of more than 1000 dotted parts, as a
    release that bounds key depth does, or kind (MemoryError or ValueError, to inject that class at the
    parse: real memory exhaustion cannot be provoked safely). A RecursionError or MemoryError that the
    real parser raises itself (a release whose own parser bounds key depth refuses such a key inside
    it) is raised as kind too, as _key_part_capped does, so the class a vector asserts never depends on
    the patch release that runs the self-test. calls records each call; a call or a result that does
    not fit parse_key(src, pos) -> (pos, key), pos an int within src and key a tuple of str, raises
    _ParserMismatch."""
    def parse_key(*args, **kwargs):
        calls.append(len(args))
        try:
            result = real(*args, **kwargs)
        except TypeError as exc:
            raise _ParserMismatch("calling it raised TypeError: {}".format(exc))
        except (RecursionError, MemoryError):
            raise kind("injected: the key parser itself refused a key") from None
        src = args[0] if args else kwargs.get("src")
        if not (isinstance(result, tuple) and len(result) == 2):
            raise _ParserMismatch("it returned {} rather than (pos, key)".format(type(result).__name__))
        if not (isinstance(src, str) and type(result[0]) is int and 0 <= result[0] <= len(src)):
            raise _ParserMismatch("it returned the position {!r:.40}, not an int within the source".format(
                result[0]))
        if not (isinstance(result[1], tuple) and all(isinstance(part, str) for part in result[1])):
            raise _ParserMismatch("it returned the key {!r:.60}, not a tuple of str".format(result[1]))
        if len(result[1]) > 1000:
            raise kind("injected: a key of more than 1000 dotted parts")
        return result
    return parse_key


def _capped_parser(real):
    """real, tomllib's key parser, as a release whose own parser bounds key depth runs it: a key of more
    than 1000 dotted parts is refused by a RecursionError from inside the parser (emulated here once the
    real parser returns such a key), so a vector shows what the injection does on such a release
    whatever patch release runs the self-test."""
    def parse_key(*args, **kwargs):
        result = real(*args, **kwargs)
        if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], tuple) \
                and len(result[1]) > 1000:
            raise RecursionError("emulated: a key parser that bounds key depth")
        return result
    return parse_key


def _host_parse_refusal(root, bound, kind=RecursionError, evaluate_tree=None, capped=False):
    """(exit code, whether the report says HOST_SOURCE_REL does not parse) for evaluate_tree (evaluate when
    None) over root, with tomllib's key parser bounded when bound is true (raising kind,
    _key_depth_bounded) and, when capped is true, the parser under that bound refusing such a key itself
    (_capped_parser); "raised NAME" when the exception escapes. The bound
    patches a private tomllib function: on a release where it is missing, has another shape or is never
    called, the result is a text naming that cause, so the case fails cleanly rather than crashing."""
    parser = getattr(tomllib, "_parser", None)
    real = getattr(parser, "parse_key", None)
    if bound and not callable(real):
        return ("tomllib._parser.parse_key is missing or not callable on this release, so the injected "
                "key-depth case cannot run")
    calls = []
    if bound:
        parser.parse_key = _key_depth_bounded(_capped_parser(real) if capped else real, calls, kind)
    try:
        code, lines = (evaluate if evaluate_tree is None else evaluate_tree)(root)
    except (RecursionError, ValueError, MemoryError) as exc:
        return "raised " + type(exc).__name__
    except _ParserMismatch as exc:
        return "tomllib._parser.parse_key does not fit the injection on this release: {}".format(exc)
    finally:
        if bound:
            parser.parse_key = real
    if bound and not calls:
        return "tomllib._parser.parse_key was never called, so the injected key-depth case did not run"
    return code, _has(lines, HOST_SOURCE_REL + ": does not parse")


# A key parser whose (pos, key) result is malformed, each with the words of the mismatch it must raise: the
# bounded parser names each as a mismatch, never a traceback, never the expected refusal.
MALFORMED_RESULTS = {
    "none-position": (lambda src, pos, key: (None, key), "not an int within the source"),
    "negative-position": (lambda src, pos, key: (-1, key), "not an int within the source"),
    "past-end-position": (lambda src, pos, key: (len(src) + 1, key), "not an int within the source"),
    "bool-position": (lambda src, pos, key: (True, key), "not an int within the source"),
    "non-str-key-part": (lambda src, pos, key: (pos, key + (1,)), "not a tuple of str"),
}


def _malformed_host_refusal(root, damage, marker):
    """True when _host_parse_refusal(root, True), run with tomllib's key parser replaced by one whose result
    damage(src, pos, key) rewrites, returns a text naming the mismatch marker words; otherwise what it
    returned or raised."""
    parser = getattr(tomllib, "_parser", None)
    real = getattr(parser, "parse_key", None)
    if not callable(real):
        return "tomllib._parser.parse_key is missing or not callable on this release"

    def parse_key(src, pos):
        pos, key = real(src, pos)
        return damage(src, pos, key)
    parser.parse_key = parse_key
    try:
        got = _host_parse_refusal(root, True)
    except Exception as exc:
        got = "raised " + type(exc).__name__
    finally:
        parser.parse_key = real
    return True if isinstance(got, str) and "does not fit the injection" in got and marker in got else got


def _self_test_cases(base):
    floor = FLOOR
    good = guard_text("demo.py", floor)
    demo = {"tools/demo.py": _entry(
        good, before="\"\"\"Fixture.\"\"\"\nfrom __future__ import annotations\n")}
    listed = _source_text(surfaces=["tools/demo.py"])

    check("fixture/clean-tree-passes", evaluate(_fixture(base))[0], 0)

    root = _fixture(base)
    (root / SOURCE_REL).unlink()
    check("source/missing-cannot-evaluate", evaluate(root)[0], 2)
    check("source/unparseable-cannot-evaluate",
          evaluate(_fixture(base, source="python-floor = \n"))[0], 2)
    code, lines = evaluate(_fixture(base, source=_source_text(extra=DEEP_TOML)))
    check("source/deep-nesting-cannot-evaluate",
          (_raises(DEEP_TOML, RecursionError), code, _has(lines, "does not parse")), (True, 2, True))
    code, lines = _key_part_capped(lambda: evaluate(_fixture(base, source=_source_text(extra=LONG_KEY_TOML))))
    check("source/key-1001-parts-cannot-evaluate",
          (_raises(LONG_KEY_TOML, RecursionError, capped=True), code, _has(lines, "does not parse")),
          (True, 2, True))
    code, lines = evaluate(_fixture(base, source=_source_text(extra=LONG_INT_TOML)))
    check("source/overlong-integer-cannot-evaluate",
          (_raises(LONG_INT_TOML, ValueError), code, _has(lines, "does not parse")), (True, 2, True))
    got, err = _manifest_refusal(base, DEEP_TOML)
    check("harness/manifest-deep-nesting-harness-error",
          (got, "SELF-TEST HARNESS ERROR: cannot read" in err), (None, True))
    got, err = _manifest_refusal(base, LONG_KEY_TOML, capped=True)
    check("harness/manifest-key-1001-parts-harness-error",
          (got, "SELF-TEST HARNESS ERROR: cannot read" in err), (None, True))
    got, err = _manifest_refusal(base, LONG_INT_TOML)
    check("harness/manifest-overlong-integer-harness-error",
          (got, "SELF-TEST HARNESS ERROR: cannot read" in err), (None, True))
    code, lines = _key_part_capped(lambda: evaluate(_fixture(base, source=_source_text(extra=LONG_KEY_TOML))),
                                   MemoryError)
    check("source/key-1001-parts-memory-cannot-evaluate",
          (_raises(LONG_KEY_TOML, MemoryError, capped=True), code, _has(lines, "does not parse")), (True, 2, True))
    got, err = _manifest_refusal(base, LONG_KEY_TOML, capped=MemoryError)
    check("harness/manifest-key-1001-parts-memory-harness-error",
          (got, "SELF-TEST HARNESS ERROR: cannot read" in err), (None, True))
    _tomllib_cases(base)
    check("source/unknown-key-cannot-evaluate",
          evaluate(_fixture(base, source=_source_text(extra="floor-note = \"x\"\n")))[0], 2)
    check("source/bool-format-version-cannot-evaluate", evaluate(_fixture(
        base, source=_source_text().replace("format-version = 1", "format-version = true")))[0], 2)
    check("source/malformed-floor-cannot-evaluate",
          evaluate(_fixture(base, source=_source_text(floor="3.14.0")))[0], 2)
    # The floor's component bound, at each end: four digits are read, five are cannot-evaluate, and so
    # is a 5001-digit component, past CPython's int-string limit, where int() would raise ValueError.
    check("source/floor-component-digit-bound", [_floor_read(base, floor) for floor in (
        "9999.9999", "10000.14", "3.10000", "1" * 5001 + ".14")],
        [(9999, 9999), "cannot-evaluate", "cannot-evaluate", "cannot-evaluate"])
    check("source/non-bool-switch-cannot-evaluate", evaluate(_fixture(
        base, source=_source_text().replace("completeness-check = false", "completeness-check = 0")))[0],
          2)
    check("source/escaping-surface-cannot-evaluate",
          evaluate(_fixture(base, source=_source_text(surfaces=["../demo.py"])))[0], 2)
    check("source/hidden-dir-surface-passes", evaluate(_fixture(
        base, source=_source_text(surfaces=[".preview/demo.py"]),
        files={".preview/demo.py": demo["tools/demo.py"]}))[0], 0)
    # One leading dot per segment, in the first segment and a later one: each tree holds the file, so a
    # pattern that allowed two dots would pass it (exit 0) instead of refusing the entry (exit 2).
    check("source/two-leading-dots-cannot-evaluate", [evaluate(_fixture(
        base, source=_source_text(surfaces=[rel]), files={rel: demo["tools/demo.py"]}))[0]
        for rel in ("..preview/demo.py", "tools/..hidden/demo.py")], [2, 2])
    check("source/nonblocking-not-guarded-cannot-evaluate", evaluate(_fixture(
        base, source=_source_text(nonblocking=["tools/demo.py"]), files=demo))[0], 2)
    check("source/nonblocking-not-list-cannot-evaluate", evaluate(_fixture(
        base, source=_source_text(surfaces=["tools/demo.py"]).replace(
            "nonblocking-surfaces = []", "nonblocking-surfaces = \"tools/demo.py\""), files=demo))[0], 2)
    check("source/unsorted-surfaces-cannot-evaluate", evaluate(_fixture(
        base, source=_source_text(surfaces=["tools/demo.py", "tools/a.py"]),
        files={"tools/a.py": _entry(guard_text("a.py", floor)), **demo}))[0], 2)
    check("source/missing-surface-cannot-evaluate",
          evaluate(_fixture(base, source=_source_text(surfaces=["tools/absent.py"])))[0], 2)
    code, lines = evaluate(_fixture(base, source=_source_text(floor="3.13"), workflow_pin="3.13",
                                    template_pin="3.13"))
    check("source/wrong-floor-finding", (code, _has(lines, "decided floor")), (1, True))

    code, lines = evaluate(_fixture(base, workflow_pin="3.12"))
    check("pins/workflow-mismatch-finding", (code, _has(lines, "quality.yml:6")), (1, True))
    root = _fixture(base)
    _write(root, PIN_FILES[0], "jobs: none\n")
    code, lines = evaluate(root)
    check("pins/template-without-pin-finding", (code, _has(lines, "carries no python-version pin")),
          (1, True))
    unrecognized = "quality.yml:6: unrecognized python-version spelling"
    for check_id, pin in (
            ("pins/block-scalar-value-cannot-evaluate", "python-version:\n            '3.12'"),
            ("pins/block-indicator-cannot-evaluate", "python-version: |\n            3.12"),
            ("pins/json-quoted-key-cannot-evaluate", '"python-version": "3.12"'),
            ("pins/concatenated-quotes-cannot-evaluate", "python-version: '3.14''3.12'"),
            ("pins/empty-value-cannot-evaluate", "python-version:   "),
            ("pins/empty-quoted-value-cannot-evaluate", "python-version: ''"),
            ("pins/flow-mapping-cannot-evaluate", "{python-version: 3.12}"),
            ("pins/mismatched-quotes-cannot-evaluate", "python-version: '3.14\"")):
        code, lines = evaluate(_fixture(base, workflow_pin=pin, pin_quote=""))
        check(check_id, (code, _has(lines, unrecognized)), (2, True))
    for check_id, pin, label in (
            ("pins/line-separator-cannot-evaluate", "python-version: 3.14\u2028.12", "U+2028"),
            ("pins/comment-line-separator-cannot-evaluate",
             "python-version: '3.14' # x\u2028python-version: '3.12'", "U+2028"),
            ("pins/bare-carriage-return-cannot-evaluate",
             "python-version: '3.14'\r          python-version: '3.12'", "a carriage return")):
        code, lines = evaluate(_fixture(base, workflow_pin=pin, pin_quote=""))
        check(check_id, (code, _has(lines, "quality.yml:6: carries " + label)), (2, True))
    # A line break character on a line that does not name the key, after a floor pin.
    for check_id, char in (
            ("pins/mid-line-carriage-return-cannot-evaluate", "\r"),
            ("pins/mid-line-next-line-cannot-evaluate", "\x85"),
            ("pins/mid-line-line-separator-cannot-evaluate", "\u2028"),
            ("pins/mid-line-paragraph-separator-cannot-evaluate", "\u2029")):
        code, lines = evaluate(_fixture(base, workflow_pin="python-version: '3.14'\n          cache: pip"
                                        + char + "x: 1", pin_quote=""))
        check(check_id, (code, _has(lines, "quality.yml:7: carries " + LINE_BREAKS[char])), (2, True))
    # A bare CR inside run: script text carries a whole step that YAML reads as structure.
    code, lines = evaluate(_fixture(base, files={WORKFLOWS_REL + "/attack.yml": (
        "name: attack\non: push\njobs:\n  q:\n    runs-on: ubuntu-latest\n    steps:\n      - run: |\n"
        "          echo hi\r      - uses: actions/setup-python@v5\r        with:\r"
        "          python-version: '3.12'\n")}))
    check("pins/bare-carriage-return-in-script-cannot-evaluate",
          (code, _has(lines, "attack.yml:8: carries a carriage return")), (2, True))
    root = _fixture(base)
    for rel in (WORKFLOWS_REL + "/quality.yml", PIN_FILES[0]):
        _write(root, rel, _read_text(root / rel).replace("\n", "\r\n"))
    check("pins/crlf-file-passes", evaluate(root)[0], 0)
    outside = "quality.yml:6: the text python-version appears outside a pin"
    lower = "spell the key in lower case"
    matrix = "quality.yml:6: this gate cannot evaluate a matrix or expression pin"
    for check_id, pin, marker in (
            ("pins/comment-mention-cannot-evaluate", "# python-version: '3.12'", outside),
            ("pins/version-file-input-cannot-evaluate", "python-version-file: .python-version", outside),
            ("pins/prose-mention-cannot-evaluate", "- name: Show python-version", outside),
            ("pins/title-case-key-cannot-evaluate", "Python-Version: '3.12'", lower),
            ("pins/upper-case-key-cannot-evaluate", "PYTHON-VERSION: '3.12'", lower),
            ("pins/upper-case-floor-key-cannot-evaluate", "- PYTHON-VERSION: '3.14'", lower),
            ("pins/dotless-i-key-cannot-evaluate", "python-vers\u0131on: '3.12'", lower),
            ("pins/long-s-key-cannot-evaluate", "python-ver\u017fion: '3.12'", lower),
            ("pins/case-variant-block-header-cannot-evaluate", "Python-Version: |\n            3.12",
             unrecognized),
            ("pins/case-variant-continuation-cannot-evaluate",
             "PYTHON-VERSION:\n            '3.12'", unrecognized),
            ("pins/matrix-expression-cannot-evaluate", "python-version: ${{ matrix.python-version }}",
             matrix),
            ("pins/matrix-row-cannot-evaluate", "python-version: ['3.14']", matrix),
            ("pins/input-env-cannot-evaluate", "INPUT_PYTHON-VERSION: '3.12'", INPUT_ENV),
            ("pins/input-env-any-case-cannot-evaluate", "- Input_Python-Version: '3.12'", INPUT_ENV)):
        code, lines = evaluate(_fixture(base, workflow_pin=pin, pin_quote=""))
        check(check_id, (code, _has(lines, marker)), (2, True))
    code, lines = evaluate(_fixture(base, workflow_pin=(
        "python-version: '3.14'\n      - run: |\n          echo \"INPUT_PYTHON-VERSION=3.12\" >> "
        "\"$GITHUB_ENV\""), pin_quote=""))
    check("pins/input-env-in-script-cannot-evaluate",
          (code, _has(lines, "quality.yml:8: names " + INPUT_ENV)), (2, True))
    for check_id, pin in (
            ("pins/trailing-comment-passes", "python-version: '3.14'  # the floor"),
            ("pins/double-quoted-passes", 'python-version: "3.14"'),
            ("pins/crlf-line-passes", "python-version: '3.14'\r"),
            ("pins/space-before-colon-passes", "python-version : '3.14'"),
            ("pins/sibling-key-passes", "python-version: 3.14\n          cache: pip")):
        check(check_id, evaluate(_fixture(base, workflow_pin=pin, pin_quote=""))[0], 0)
    # A list-marker pin passes where a block sequence is legitimate (a matrix include row); under a
    # with: it is cannot-evaluate (revert/with-list-pin).
    check("pins/list-marker-passes", evaluate(_fixture(base, files={WORKFLOWS_REL + "/matrix.yml": (
        "jobs:\n  q:\n    strategy:\n      matrix:\n        include:\n"
        "          - python-version: '3.14'\n")}))[0], 0)
    for check_id, pin, marker in (
            ("pins/plain-continuation-cannot-evaluate", "python-version: 3.14\n            || 3.12",
             "quality.yml:7: more indented than the python-version pin on line 6"),
            ("pins/range-continuation-cannot-evaluate", "python-version: 3.14\n            - 3.15",
             "quality.yml:7: more indented than the python-version pin on line 6"),
            ("pins/continuation-after-blank-cannot-evaluate",
             "python-version: 3.14\n\n            || 3.12",
             "quality.yml:8: more indented than the python-version pin on line 6"),
            ("pins/deeper-comment-cannot-evaluate", "python-version: '3.14'\n            # 3.12",
             "quality.yml:7: more indented than the python-version pin on line 6"),
            ("pins/multi-line-quoted-cannot-evaluate",
             "python-version: '3.14'\n          note: \"a\n  b: |\n            \"",
             "quality.yml:7: a quoted or flow value continues past its line"),
            ("pins/multi-line-flow-cannot-evaluate",
             "python-version: '3.14'\n          note: {a: 1,\n            b: 2}",
             "quality.yml:7: a quoted or flow value continues past its line"),
            ("pins/block-scalar-text-cannot-evaluate",
             "python-version: '3.14'\n      - run: |\n          echo python-version\n"
             "      - run: echo done", "quality.yml:8: unrecognized python-version spelling")):
        code, lines = evaluate(_fixture(base, workflow_pin=pin, pin_quote=""))
        check(check_id, (code, _has(lines, marker)), (2, True))
    code, lines = evaluate(_fixture(base, workflow_pin="python-version: 3.12", pin_quote=""))
    check("pins/wrong-single-line-finding",
          (code, _has(lines, "quality.yml:6: python-version '3.12' differs")), (1, True))
    code, lines = evaluate(_fixture(base, workflow_pin=(
        "python-version: '3.14'\n      - run: |\n          python-version: '3.12'\n"
        "      - run: echo done"), pin_quote=""))
    check("pins/block-scalar-pin-finding",
          (code, _has(lines, "quality.yml:8: python-version '3.12' differs")), (1, True))
    # The host-patch jobs: a pin that is a patch release of the floor passes only inside a HOST_JOBS job of
    # HOST_WORKFLOW_REL, and only when it equals the python-host-patch HOST_SOURCE_REL names; every other pin
    # in any workflow must equal the floor exactly.
    host = {HOST_SOURCE_REL: "format-version = 1\npython-host-patch = \"3.14.4\"\n"}
    opf = HOST_JOBS[0]
    check("pins/host-patch-host-job-passes",
          tuple(evaluate(_fixture(base, workflow_pin="3.14.4", files=host, job=job))[0] for job in HOST_JOBS),
          (0,) * len(HOST_JOBS))
    code, lines = evaluate(_fixture(base, workflow_pin="3.14.4", files=host))
    check("pins/host-patch-other-job-finding",
          (code, _has(lines, "quality.yml:6: python-version '3.14.4' differs")), (1, True))
    code, lines = evaluate(_fixture(base, files={**host, WORKFLOWS_REL + "/other.yml": (
        "jobs:\n  " + opf + ":\n    steps:\n      - uses: actions/setup-python@v5\n        with:\n"
        "          python-version: '3.14.4'\n")}))
    check("pins/host-patch-other-workflow-finding",
          (code, _has(lines, "other.yml:6: python-version '3.14.4' differs")), (1, True))
    code, lines = evaluate(_fixture(base, files={**host, HOST_WORKFLOW_REL: (
        "on:\n  " + opf + ":\n    python-version: '3.14.4'\njobs:\n  q:\n    steps:\n"
        "      - uses: actions/setup-python@v5\n        with:\n          python-version: '3.14'\n")}))
    check("pins/host-patch-outside-jobs-finding",
          (code, _has(lines, "quality.yml:3: python-version '3.14.4' differs")), (1, True))
    # A job whose id the grammar reads but HOST_JOB_RE does not (digit-led), below a host-patch job: the pin
    # sits in no known job, so it is a finding, never read as the host-patch job above.
    code, lines = evaluate(_fixture(base, files={**host, HOST_WORKFLOW_REL: (
        "jobs:\n  " + opf + ":\n    steps:\n      - uses: actions/setup-python@v5\n        with:\n"
        "          python-version: '3.14.4'\n  1lint:\n    steps:\n      - uses: actions/setup-python@v5\n"
        "        with:\n          python-version: '3.14.4'\n")}))
    check("pins/host-patch-unplain-job-id-finding",
          (code, _has(lines, "quality.yml:11: python-version '3.14.4' differs"),
           _has(lines, "quality.yml:6: python-version")), (1, True, False))
    # The real workflows with every '3.14' pin moved to the host patch. Only the host-patch jobs' pins
    # pass; each pin that was '3.14' is a finding.
    real = {WORKFLOWS_REL + "/" + name: _read_text(ROOT / WORKFLOWS_REL / name)
            for name in sorted(os.listdir(ROOT / WORKFLOWS_REL)) if _yaml_name(name)}
    floor_pin = "python-version: '3.14'"
    expected = {"{}:{}".format(rel, number) for rel, text in real.items()
                for number, line in enumerate(text.split("\n"), 1) if line.strip(" ") == floor_pin}
    code, lines = evaluate(_fixture(base, files={**host, **{
        rel: text.replace(floor_pin + "\n", "python-version: '3.14.4'\n") for rel, text in real.items()}}))
    found = {line[len("FAIL: "):].split(": python-version", 1)[0] for line in lines
             if line.startswith("FAIL: ") and "differs from the floor" in line}
    check("pins/newest-legs-at-host-patch-finding", (code, found == expected, len(expected) > 0),
          (1, True, True))
    code, lines = evaluate(_fixture(base, workflow_pin="3.14.8", files=host, job=opf))
    check("pins/other-patch-workflow-finding",
          (code, _has(lines, "quality.yml:6: python-version '3.14.8' differs")), (1, True))
    code, lines = evaluate(_fixture(base, template_pin="3.14.4", files=host))
    check("pins/host-patch-template-finding",
          (code, _has(lines, PIN_FILES[0] + ":3: python-version '3.14.4' differs")), (1, True))
    code, lines = evaluate(_fixture(base, workflow_pin="3.14.4", job=opf))
    check("pins/host-patch-source-missing-cannot-evaluate",
          (code, _has(lines, HOST_SOURCE_REL + ": cannot stat")), (2, True))
    for check_id, patch in (("pins/host-patch-source-malformed-cannot-evaluate", "3.14"),
                            ("pins/host-patch-source-long-component-cannot-evaluate", "3.14." + "1" * 5000)):
        code, lines = evaluate(_fixture(base, workflow_pin="3.14.4", job=opf, files={
            HOST_SOURCE_REL: "format-version = 1\npython-host-patch = \"{}\"\n".format(patch)}))
        check(check_id, (code, _has(lines, HOST_SOURCE_REL + ": want exactly")), (2, True))
    code, lines = evaluate(_fixture(base, workflow_pin="3.13.4", job=opf, files={
        HOST_SOURCE_REL: "format-version = 1\npython-host-patch = \"3.13.4\"\n"}))
    check("pins/off-floor-host-patch-finding",
          (code, _has(lines, "quality.yml:6: python-version '3.13.4' differs")), (1, True))
    # tomllib refuses some host sources outside TOMLDecodeError: a RecursionError on deep nesting (a real
    # payload, far past any default recursion limit) and on a key of more than 1000 dotted parts
    # (INJECTED: the running release may not bound key depth, so its key parser is patched to raise as one
    # that does), and a bare ValueError on an over-long integer literal. Each is cannot-evaluate; an
    # exception that escapes evaluate() is recorded as raised, so each case is red when its mapping is
    # removed.
    for check_id, extra, bound in (
            ("pins/host-patch-source-deep-nesting-cannot-evaluate",
             "x = " + "[" * 10000 + "]" * 10000 + "\n", False),
            ("pins/host-patch-source-long-dotted-key-cannot-evaluate", ".".join(["k"] * 1001) + " = 1\n",
             True),
            ("pins/host-patch-source-long-integer-cannot-evaluate", "x = " + "1" * 5000 + "\n", False)):
        root = _fixture(base, workflow_pin="3.14.4", job=opf,
                        files={HOST_SOURCE_REL: host[HOST_SOURCE_REL] + extra})
        check(check_id, _host_parse_refusal(root, bound), (2, True))
    # Each class load_host_patch maps (RecursionError, MemoryError and ValueError), INJECTED at tomllib's
    # key parser on a key of more than 1000 dotted parts (real memory exhaustion cannot be provoked
    # safely), is cannot-evaluate, never a traceback, and escapes the copy whose load_host_patch no
    # longer maps that class (red on revert).
    root = _fixture(base, workflow_pin="3.14.4", job=opf,
                    files={HOST_SOURCE_REL: host[HOST_SOURCE_REL] + ".".join(["k"] * 1001) + " = 1\n"})
    mapping = ("except (ValueError, RecursionError, " + "MemoryError) as exc:\n"
               "        raise CannotEvaluate(\"{}: does not parse ({}): {}\".format(HOST_SOURCE_REL")
    gate = _read_text(Path(__file__).resolve())
    if gate.count(mapping) != 1:
        raise CannotEvaluate("the load_host_patch mapping anchor occurs {} times".format(gate.count(mapping)))
    for check_id, kind, kept in (
            ("pins/host-patch-source-injected-recursion-error-cannot-evaluate", RecursionError,
             "ValueError, MemoryError"),
            ("pins/host-patch-source-injected-memory-error-cannot-evaluate", MemoryError,
             "ValueError, RecursionError"),
            ("pins/host-patch-source-injected-value-error-cannot-evaluate", ValueError,
             "RecursionError, MemoryError")):
        name = "python_floor_without_" + kind.__name__.lower()
        _write(base, name + ".py", gate.replace(mapping, mapping.replace(
            "ValueError, RecursionError, " + "MemoryError", kept)))
        unmapped = _load_path(name, base / (name + ".py"))
        check(check_id, (_host_parse_refusal(root, True, kind),
                         _host_parse_refusal(root, True, kind, unmapped.evaluate)),
              ((2, True), "raised " + kind.__name__))
    # The same injection over a key parser that refuses the key itself first, by RecursionError, as a
    # release that bounds key depth does (_capped_parser emulates one, so these vectors do not depend on
    # the patch release that runs the self-test): MemoryError and ValueError still escape the copy that
    # no longer maps them. Each is red in the copy whose _key_depth_bounded lets the parser's own
    # RecursionError through: the copy that maps RecursionError then reports cannot-evaluate instead of
    # letting the injected class escape.
    passthrough = 'raise kind("injected: the key parser itself ' + 'refused a key") from None'
    if gate.count(passthrough) != 1:
        raise CannotEvaluate("the _key_depth_bounded conversion anchor occurs {} times".format(
            gate.count(passthrough)))
    _write(base, "python_floor_parser_class_passthrough.py", gate.replace(passthrough, "raise"))
    passthrough_copy = _load_path("python_floor_parser_class_passthrough",
                                  base / "python_floor_parser_class_passthrough.py")
    for check_id, kind, kept in (
            ("pins/host-patch-source-capped-parser-injected-memory-error-cannot-evaluate", MemoryError,
             "ValueError, RecursionError"),
            ("pins/host-patch-source-capped-parser-injected-value-error-cannot-evaluate", ValueError,
             "RecursionError, MemoryError")):
        name = "python_floor_capped_without_" + kind.__name__.lower()
        _write(base, name + ".py", gate.replace(mapping, mapping.replace(
            "ValueError, RecursionError, " + "MemoryError", kept)))
        unmapped = _load_path(name, base / (name + ".py"))
        check(check_id, (_host_parse_refusal(root, True, kind, capped=True),
                         _host_parse_refusal(root, True, kind, unmapped.evaluate, capped=True),
                         passthrough_copy._host_parse_refusal(root, True, kind, unmapped.evaluate, capped=True)),
              ((2, True), "raised " + kind.__name__, (2, True)))
    # A key parser whose result breaks the (pos, key) contract: the bounded parser names the mismatch.
    root = _fixture(base, workflow_pin="3.14.4", job=opf, files=host)
    for check_id, name in (
            ("pins/host-patch-parser-none-position-named-failure", "none-position"),
            ("pins/host-patch-parser-negative-position-named-failure", "negative-position"),
            ("pins/host-patch-parser-past-end-position-named-failure", "past-end-position"),
            ("pins/host-patch-parser-bool-position-named-failure", "bool-position"),
            ("pins/host-patch-parser-non-str-key-part-named-failure", "non-str-key-part")):
        check(check_id, _malformed_host_refusal(root, *MALFORMED_RESULTS[name]), True)
    # An explicit-key entry whose value is a quoted scalar over several lines is outside the grammar.
    code, lines = evaluate(_fixture(base, files={WORKFLOWS_REL + "/attack.yml": (
        "name: attack\non: push\njobs:\n  q:\n    runs-on: ubuntu-latest\n    steps:\n"
        "      - ? name\n        : \"start\nfake: |\n          end\"\n"
        "        uses: actions/setup-other@v5\n        with:\n          python-version: '3.12'\n")}))
    check("pins/explicit-key-quoted-value-cannot-evaluate",
          (code, _has(lines, "attack.yml:7: an explicit key")), (2, True))
    def steps(body):
        return {WORKFLOWS_REL + "/steps.yml": "jobs:\n  q:\n    steps:\n" + body}

    no_input = "steps.yml:4: a step that uses actions/setup-python sets no python-version input"
    for check_id, body in (
            ("pins/setup-python-without-with-finding",
             "      - uses: actions/setup-python@v5\n      - run: echo done\n"),
            ("pins/setup-python-without-pin-finding",
             "      - uses: actions/setup-python@v5\n        with:\n          cache: pip\n"),
            ("pins/setup-python-case-variant-finding", "      - uses: Actions/Setup-Python@V5\n"),
            ("pins/setup-python-env-pin-finding",
             "      - uses: actions/setup-python@v5\n        env:\n          python-version: '3.14'\n"),
            ("pins/setup-python-next-step-pin-finding",
             "      - uses: actions/setup-python@v5\n      - uses: actions/checkout@v4\n        with:\n"
             "          python-version: '3.14'\n")):
        code, lines = evaluate(_fixture(base, files=steps(body)))
        check(check_id, (code, _has(lines, no_input)), (1, True))
    # A pin at the column of the with: key is its sibling: the with: is empty and sets no input.
    for check_id, body, number in (
            ("pins/setup-python-with-first-sibling-pin-finding",
             "      - with:\n        python-version: '3.14'\n        uses: actions/setup-python@v5\n", 6),
            ("pins/setup-python-empty-with-sibling-pin-finding",
             "      - uses: actions/setup-python@v5\n        with:\n        python-version: '3.14'\n", 4)):
        code, lines = evaluate(_fixture(base, files=steps(body)))
        check(check_id, (code, _has(lines, no_input.replace(":4:", ":{}:".format(number)))),
              (1, True))
    for check_id, body in (
            ("pins/setup-python-pinned-passes",
             "      - uses: actions/setup-python@v5\n        with:\n          python-version: '3.14'\n"),
            ("pins/setup-python-name-first-passes",
             "      - name: Python\n        # the floor\n        uses: \"actions/setup-python@v5\"  # v5\n"
             "        with:\n          cache: pip\n          python-version: '3.14'\n"
             "      - run: echo done\n"),
            ("pins/setup-python-with-first-passes",
             "      - with:\n          python-version: '3.14'\n        uses: actions/setup-python@v5\n")):
        check(check_id, evaluate(_fixture(base, files=steps(body)))[0], 0)
    literal = "steps.yml:4: a uses: line that is not one plain or quoted literal"
    for check_id, body, marker in (
            ("pins/setup-python-version-file-cannot-evaluate",
             "      - uses: actions/setup-python@v5\n        with:\n"
             "          python-version-file: .python-version\n",
             "steps.yml:6: the text python-version appears outside a pin"),
            ("pins/setup-python-escaped-uses-cannot-evaluate",
             "      - uses: \"actions/setup-\\x70ython@v5\"\n", literal),
            ("pins/setup-python-anchored-uses-cannot-evaluate",
             "      - uses: &a actions/setup-python@v5\n", literal),
            ("pins/setup-python-flow-step-cannot-evaluate",
             "      - {uses: actions/setup-python@v5}\n",
             "steps.yml:4: names setup-python outside a literal uses: line"),
            ("pins/setup-python-unfound-marker-cannot-evaluate", "      uses: actions/setup-python@v5\n",
             "steps.yml:4: a setup-python uses: line whose step `-` marker")):
        code, lines = evaluate(_fixture(base, files=steps(body)))
        check(check_id, (code, _has(lines, marker)), (2, True))
    head = "name: attack\non: push\njobs:\n  q:\n    runs-on: ubuntu-latest\n    steps:\n"
    outside_grammar = "a line outside the enumerated plain grammar"
    for check_id, body, marker in (
            ("grammar/anchor-cannot-evaluate", "      - name: &n x\n", "attack.yml:7: an anchor"),
            ("grammar/alias-cannot-evaluate", "      - *step\n", "attack.yml:7: an anchor"),
            ("grammar/tag-cannot-evaluate", "      - name: !!str x\n", "attack.yml:7: an anchor"),
            ("grammar/merge-key-cannot-evaluate", "      - <<: x\n", "attack.yml:7: a merge key"),
            ("grammar/mid-file-document-marker-cannot-evaluate", "---\n",
             "attack.yml:7: a document marker"),
            ("grammar/unclosed-single-quote-cannot-evaluate", "      - name: 'x\n        y'\n",
             "attack.yml:7: a quoted or flow value continues past its line"),
            ("grammar/plain-continuation-cannot-evaluate", "      - name: x\n          y\n",
             "attack.yml:8: " + outside_grammar),
            ("grammar/nested-sequence-cannot-evaluate", "      - - run: x\n",
             "attack.yml:7: a nested block sequence"),
            ("grammar/dash-continuation-cannot-evaluate",
             "      - uses: actions/checkout@v4\n          - x\n",
             "attack.yml:8: a plain scalar continued on the next line"),
            ("grammar/tab-indentation-cannot-evaluate", "      - run: x\n\t  shell: bash\n",
             "attack.yml:8: a tab in the indentation"),
            ("grammar/nested-flow-cannot-evaluate", "      - run: x\n        env: {A: [1]}\n",
             "attack.yml:8: " + outside_grammar),
            ("grammar/escaped-value-cannot-evaluate", "      - run: \"echo \\x41\"\n",
             "attack.yml:7: a double-quoted scalar with a backslash escape")):
        code, lines = evaluate(_fixture(base, files={WORKFLOWS_REL + "/attack.yml": head + body}))
        check(check_id, (code, _has(lines, marker)), (2, True))
    for check_id, text in (
            ("grammar/block-scalar-body-skipped-passes", head + "      - run: |\n          ? not a key\n"
             "          : \"not closed\n        shell: bash\n"),
            ("grammar/flow-and-quoted-values-pass", head + "      - run: echo \"a\" # c\n"
             "        env: {A: '1', B: \"x\"}\n        with:\n          args: [a, 'b c']\n"
             "          note: 'it''s'\n"),
            ("grammar/leading-document-marker-passes", "---\n" + head + "      - run: x\n")):
        check(check_id, evaluate(_fixture(base, files={WORKFLOWS_REL + "/attack.yml": text}))[0], 0)
    # A step written as a flow mapping with a uses key, whatever its target (a skipped directory, a
    # repository checked out at run time, a missing path), in any case or quoting, is cannot-evaluate.
    attack = WORKFLOWS_REL + "/attack.yml"
    evil = ("runs:\n  using: composite\n  steps:\n    - uses: actions/setup-python@v5\n"
            "      with:\n        python-version: '3.12'\n")
    checkout = ("      - uses: actions/checkout@v4\n        with:\n"
                "          repository: someorg/py312-action\n          path: gen\n")
    flow = "attack.yml:7: a flow mapping with the key "
    gen = "attack.yml:11: a flow mapping with the key uses"
    for check_id, files, marker in (
            ("pins/flow-uses-node-modules-cannot-evaluate", {
                attack: head + "      - {uses: ./node_modules/evil}\n",
                "node_modules/evil/action.yml": evil}, flow + "uses"),
            ("pins/flow-uses-dot-venv-cannot-evaluate", {
                attack: head + "      - {uses: ./.venv/evil}\n", ".venv/evil/action.yml": evil},
             flow + "uses"),
            ("pins/flow-uses-venv-quoted-cannot-evaluate", {
                attack: head + "      - {uses: './venv/evil'}\n", "venv/evil/action.yml": evil},
             flow + "uses"),
            ("pins/flow-uses-pycache-cannot-evaluate", {
                attack: head + "      - {uses: ./__pycache__/evil}\n",
                "__pycache__/evil/action.yml": evil}, flow + "uses"),
            ("pins/flow-uses-checked-out-cannot-evaluate",
             {attack: head + checkout + "      - {uses: ./gen}\n"}, gen),
            ("pins/flow-uses-checked-out-double-quoted-cannot-evaluate",
             {attack: head + checkout + "      - {uses: \"./gen\"}\n"}, gen),
            ("pins/flow-uses-checked-out-named-cannot-evaluate",
             {attack: head + checkout + "      - {name: py, uses: ./gen}\n"}, gen),
            ("pins/flow-uses-absent-cannot-evaluate",
             {attack: head + "      - {uses: ./absent}\n"}, flow + "uses"),
            ("pins/flow-uses-upper-case-key-cannot-evaluate",
             {attack: head + "      - {USES: ./absent}\n"}, flow + "USES"),
            ("pins/flow-uses-quoted-key-cannot-evaluate",
             {attack: head + "      - {'Uses': ./absent}\n"}, flow + "Uses"),
            ("pins/flow-uses-in-flow-sequence-cannot-evaluate",
             {attack: head.replace("steps:\n", "steps: [{uses: ./absent}]\n")},
             "attack.yml:6: a flow mapping with the key uses"),
            ("pins/flow-uses-action-file-cannot-evaluate", {
                "tools/a/action.yml": "runs:\n  using: composite\n  steps:\n"
                "    - {uses: ./node_modules/e}\n",
                "node_modules/e/action.yml": evil.replace("python-version: '3.12'", "cache: pip")},
             "tools/a/action.yml:4: a flow mapping with the key uses")):
        code, lines = evaluate(_fixture(base, files=files))
        check(check_id, (code, _has(lines, marker)), (2, True))
    code, lines = evaluate(_fixture(base, files={"tools/x/action.yml": (
        "runs:\n  using: composite\n  steps:\n    - uses: actions/setup-python@v5\n")}))
    check("pins/unreferenced-action-file-finding",
          (code, _has(lines, "tools/x/action.yml:4: a step that uses actions/setup-python")), (1, True))
    root = _fixture(base, workflow_pin="python-version: 3.10", template_pin="3.10", pin_quote="")
    check("pins/unquoted-trailing-zero-finding",
          [line for line in pin_findings(root, (3, 10)) if "unquoted" in line],
          ["{}/quality.yml:6: python-version 3.10 is unquoted; YAML reads it as a number, so quote it "
           "as '3.10'".format(WORKFLOWS_REL)])

    check("guard/canonical-passes", evaluate(_fixture(base, source=listed, files=demo)), (0, [
        "PASS: python floor 3.14 ({}): source, pins, guard, dynamic, fallback and tomllib legs over 1 "
        "guarded surface(s); completeness check OFF (completeness-check = false), documentation and claims "
        "checks ON".format(SOURCE_REL)]))
    guard_marker = "canonical floor guard"
    for check_id, text in (
            ("guard/absent-finding", _entry("import sys\n")),
            ("guard/wrong-floor-literal-finding",
             _entry(guard_text("demo.py", (floor[0], floor[1] - 1)))),
            ("guard/wrong-basename-finding", _entry(guard_text("other.py", floor))),
            ("guard/late-placement-finding", _entry(good, before="import os\n")),
            ("guard/assert-form-finding",
             _entry("import sys\n\nassert tuple(sys.version_info[:2]) >= (%d, %d)\n" % floor))):
        code, lines = evaluate(_fixture(base, source=listed, files={"tools/demo.py": text}))
        check(check_id, (code, _has(lines, guard_marker)), (1, True))
    # A nonblocking-surfaces entry refuses with exit 1 (guard and dynamic legs); exit 2 there, or exit 1
    # on an entry not listed, is a guard finding.
    nonblocking = _source_text(surfaces=["tools/demo.py"], nonblocking=["tools/demo.py"])
    good_nonblocking = _entry(guard_text("demo.py", floor, code=NONBLOCKING_EXIT))
    check("guard/nonblocking-exit-1-passes",
          evaluate(_fixture(base, source=nonblocking, files={"tools/demo.py": good_nonblocking}))[0], 0)
    for check_id, source, text in (
            ("guard/nonblocking-exit-2-finding", nonblocking, _entry(good)),
            ("guard/unlisted-exit-1-finding", listed, good_nonblocking)):
        code, lines = evaluate(_fixture(base, source=source, files={"tools/demo.py": text}))
        check(check_id, (code, _has(lines, guard_marker)), (1, True))
    # A parser or traversal overflow is INJECTED (ast.parse raising, ast.dump raising on a marked node)
    # rather than provoked by a deeply nested body: the depth at which CPython's parser, its AST
    # construction or ast.dump overflows, and the class it raises, are interpreter implementation limits
    # that move between patch releases, so a real nesting body can parse cleanly (or raise another class)
    # on a newer interpreter and the case would flip. Injected, each case is identical on every
    # interpreter and turns red if its MemoryError/RecursionError mapping is removed.
    real_parse, real_dump = ast.parse, ast.dump
    deep_marker = "injected_deep_tree_marker"

    def parse_overflow(exc_class):
        def parse(source, *args, **kwargs):
            if kwargs.get("filename") == "tools/demo.py":
                raise exc_class("injected parser overflow")
            return real_parse(source, *args, **kwargs)
        return parse

    def dump_overflow(exc_class):
        def dump(node, *args, **kwargs):
            text = real_dump(node, *args, **kwargs)
            if deep_marker in text:
                raise exc_class("injected ast.dump overflow")
            return text
        return dump

    shallow = {"tools/demo.py": "VALUE = 1\n"}
    got = []
    for exc_class in (MemoryError, RecursionError):
        ast.parse = parse_overflow(exc_class)
        try:
            code, lines = evaluate(_fixture(base, source=listed, files=shallow))
            got.append((code, _has(lines, "tools/demo.py: too complex to parse: " + exc_class.__name__)))
        except (MemoryError, RecursionError) as exc:
            got.append("raised " + type(exc).__name__)
        finally:
            ast.parse = real_parse
    check("guard/parser-overflow-cannot-evaluate", got, [(2, True), (2, True)])
    deep = {"tools/demo.py": deep_marker + " = 1\n"}
    got = []
    for exc_class in (MemoryError, RecursionError):
        ast.dump = dump_overflow(exc_class)
        try:
            code, lines = evaluate(_fixture(base, source=listed, files=deep))
            got.append((code, _has(lines, "tools/demo.py: too complex to evaluate: " + exc_class.__name__)))
        except (MemoryError, RecursionError) as exc:
            got.append("raised " + type(exc).__name__)
        finally:
            ast.dump = real_dump
    check("guard/deep-tree-cannot-evaluate", got, [(2, True), (2, True)])

    path = _fixture(base, files=demo) / "tools" / "demo.py"
    version = below_floor(floor)[0]
    check("dynamic/refusal-exact-under-OO", refusal_observed(path, version, ("-OO",)),
          (2, "", expected_refusal("demo.py", floor, version, sys.executable), []))
    check("dynamic/below-floor-vectors", below_floor((3, 14)), ((3, 13, 9), (3, 12, 0)))
    path = _fixture(base, files={"tools/demo.py": good_nonblocking}) / "tools" / "demo.py"
    check("dynamic/nonblocking-refusal-exact", refusal_observed(path, version, ()),
          (1, "", expected_refusal("demo.py", floor, version, sys.executable), []))
    # The refusal exit may not depend on the diagnostic write or its flush: with sys.stderr None
    # (as Python leaves it when file descriptor 2 is closed at interpreter startup), with a
    # sys.stderr whose write raises, with one whose write succeeds but whose flush raises, and
    # with file descriptor 2 closed in the child, the guard still exits with its refusal exit
    # and nothing on stdout or stderr, and a nonblocking-surfaces entry still exits 1.
    vector_path = _fixture(base, files=demo) / "tools" / "demo.py"
    check("dynamic/stderr-none-refusal-exact",
          stderr_vector_observed(vector_path, version, "none"), (2, "", "", []))
    check("dynamic/stderr-raises-refusal-exact",
          stderr_vector_observed(vector_path, version, "raises"), (2, "", "", []))
    check("dynamic/stderr-flush-raises-refusal-exact",
          stderr_vector_observed(vector_path, version, "flushraises"), (2, "", "", []))
    check("dynamic/closed-fd2-refusal-exact",
          stderr_vector_observed(vector_path, version, "closed"), (2, "", "", []))
    vector_path = _fixture(base, files={"tools/demo.py": good_nonblocking}) / "tools" / "demo.py"
    check("dynamic/nonblocking-stderr-vectors-exit-1",
          [stderr_vector_observed(vector_path, version, vector) for vector in STDERR_VECTORS],
          [(1, "", "", [])] * 4)
    # Both retired shapes fail a vector and the guard leg refuses each. The oldest wrote the
    # refusal bare before `raise SystemExit`: with stderr unavailable the write raised and the
    # process exited 1, so a PreToolUse refusal failed open (and the flushraises vector turns its
    # `raise SystemExit` into the interpreter's own exit 120). The wrapped-write shape held the
    # exit against a failing write but still ended in `raise SystemExit`, so the flushraises
    # vector alone turns its refusal exit into exit 120.
    old_shape = {"tools/demo.py": _entry(_old_guard_text("demo.py", floor))}
    check("dynamic/old-shape-stderr-fails-open",
          [stderr_vector_observed(_fixture(base, files=old_shape) / "tools" / "demo.py",
                                  version, vector)[0] for vector in STDERR_VECTORS], [1, 1, 120, 1])
    code, lines = evaluate(_fixture(base, source=listed, files=old_shape))
    check("guard/old-shape-unwrapped-write-finding",
          (code, _has(lines, guard_marker),
           _has(lines, "the refusal exit may not depend on the diagnostic write")),
          (1, True, True))
    noflush_shape = {"tools/demo.py": _entry(_noflush_guard_text("demo.py", floor))}
    check("dynamic/noflush-shape-flush-raises-exit-120",
          [stderr_vector_observed(_fixture(base, files=noflush_shape) / "tools" / "demo.py",
                                  version, vector)[0] for vector in STDERR_VECTORS], [2, 2, 120, 2])
    code, lines = evaluate(_fixture(base, source=listed, files=noflush_shape))
    check("guard/noflush-shape-finding",
          (code, _has(lines, guard_marker),
           _has(lines, "the refusal exit may not depend on the diagnostic write")),
          (1, True, True))
    code, lines = evaluate(_fixture(base, source=listed, files={
        "tools/demo.py": _entry(good, after="return\n")}))
    check("dynamic/compile-failure-finding",
          (code, _has(lines, "at patched"), _has(lines, guard_marker)), (1, True, False))
    prefix = guard_prefix(ast.parse(demo["tools/demo.py"]), "demo.py", floor)
    check("dynamic/boundary-continues-at-floor", boundary_observed(prefix, floor + (0,), ()),
          (0, CONTINUED + "\n", ""))
    check("dynamic/boundary-refuses-below-floor", boundary_observed(prefix, version, ())[:2], (2, ""))
    # A guard prefix over the kernel's per-argument limit (131072 bytes on Linux), carried by its
    # module docstring: launched as an argument, such a prefix failed the child launch itself (E2BIG),
    # so the boundary leg was cannot-evaluate; through stdin it must still continue at the floor.
    arg_strlen = 131072
    oversized = guard_prefix(ast.parse(_entry(good, before='"""' + "x" * (2 * arg_strlen) + '"""\n'
                                              "from __future__ import annotations\n")), "demo.py", floor)
    try:
        got = boundary_observed(oversized, floor + (0,), ())
    except CannotEvaluate as exc:
        got = "cannot evaluate: {}".format(exc)
    check("dynamic/boundary-oversized-prefix-continues-at-floor",
          (len(oversized.encode("utf-8")) > arg_strlen, got), (True, (0, CONTINUED + "\n", "")))
    got = []
    for exc_class in (MemoryError, RecursionError):
        ast.dump = dump_overflow(exc_class)
        try:
            dynamic_findings(_fixture(base, files=deep), ["tools/demo.py"], floor)
            got.append("no exception")
        except CannotEvaluate as exc:
            got.append("too complex to evaluate: " + exc_class.__name__ in str(exc))
        except (MemoryError, RecursionError) as exc:
            got.append("raised " + type(exc).__name__)
        finally:
            ast.dump = real_dump
    check("dynamic/deep-tree-cannot-evaluate", got, [True, True])

    # The hook form (HOOK_SURFACES): a fixture hook at the core hook's path with two demo modes.
    hook_rel, demo_modes = HOOK_SURFACES[0], ("mode_a", "mode_b")
    hook_good = guard_text("aiqt_hooks.py", floor, demo_modes)
    hook = dict([(hook_rel, _entry(hook_good, before='"""Fixture hook."""\n'))])
    hook_listed = _source_text(surfaces=[hook_rel])
    check("guard/hook-form-passes", evaluate(_fixture(base, source=hook_listed, files=hook))[0], 0)
    for check_id, text in (
            ("guard/hook-cli-form-finding", _entry(guard_text("aiqt_hooks.py", floor))),
            ("guard/hook-unsorted-modes-finding",
             _entry(guard_text("aiqt_hooks.py", floor, ("mode_b", "mode_a")))),
            ("guard/hook-duplicate-modes-finding",
             _entry(guard_text("aiqt_hooks.py", floor, ("mode_a", "mode_a")))),
            ("guard/hook-computed-modes-finding", _entry(hook_good.replace(
                "FLOOR_FAIL_OPEN_MODES = ('mode_a', 'mode_b')", "FLOOR_FAIL_OPEN_MODES = tuple(['mode_a'])"))),
            ("guard/hook-blocking-fail-open-finding",
             _entry(hook_good.replace("os._exit(0)", "os._exit(2)")))):
        code, lines = evaluate(_fixture(base, source=hook_listed, files=dict([(hook_rel, text)])))
        check(check_id, (code, _has(lines, "canonical floor guard in its hook form")), (1, True))
    code, lines = evaluate(_fixture(base, source=listed, files=dict(
        [("tools/demo.py", _entry(guard_text("demo.py", floor, demo_modes)))])))
    check("guard/hook-form-on-cli-surface-finding", (code, _has(lines, guard_marker)), (1, True))
    hook_path = _fixture(base, files=hook) / hook_rel
    hook_refusal = expected_refusal("aiqt_hooks.py", floor, version, sys.executable)
    check("dynamic/hook-fail-open-mode-warns", refusal_observed(hook_path, version, (), ["mode_b"]),
          (0, expected_warning("aiqt_hooks.py", floor, version, sys.executable, "mode_b"), hook_refusal, []))
    check("dynamic/hook-other-mode-refuses",
          refusal_observed(hook_path, version, (), [DENY_PROBE_MODE]), (2, "", hook_refusal, []))
    check("dynamic/hook-no-mode-refuses", refusal_observed(hook_path, version, ()),
          (2, "", hook_refusal, []))
    check("dynamic/hook-stderr-vectors-deny-exact",
          [stderr_vector_observed(hook_path, version, vector) for vector in STDERR_VECTORS],
          [(2, "", "", [])] * 4)
    check("dynamic/hook-stderr-vectors-fail-open-warn",
          [stderr_vector_observed(hook_path, version, vector, ["mode_b"])
           for vector in STDERR_VECTORS],
          [(0, expected_warning("aiqt_hooks.py", floor, version, sys.executable, "mode_b"),
            "", [])] * 4)
    old_hook = dict([(hook_rel, _entry(_old_guard_text("aiqt_hooks.py", floor, demo_modes),
                                       before='"""Fixture hook."""\n'))])
    check("dynamic/hook-old-shape-stderr-fails-open",
          [stderr_vector_observed(_fixture(base, files=old_hook) / hook_rel, version, vector,
                                  [mode])[0] for vector in STDERR_VECTORS
           for mode in ("mode_b", DENY_PROBE_MODE)], [1, 1, 1, 1, 120, 120, 1, 1])
    code, lines = evaluate(_fixture(base, source=hook_listed, files=old_hook))
    check("guard/hook-old-shape-unwrapped-write-finding",
          (code, _has(lines, "canonical floor guard in its hook form")), (1, True))
    noflush_hook = dict([(hook_rel, _entry(_noflush_guard_text("aiqt_hooks.py", floor, demo_modes),
                                           before='"""Fixture hook."""\n'))])
    check("dynamic/hook-noflush-shape-flush-raises-exit-120",
          [stderr_vector_observed(_fixture(base, files=noflush_hook) / hook_rel, version, vector,
                                  [mode])[0] for vector in STDERR_VECTORS
           for mode in ("mode_b", DENY_PROBE_MODE)], [0, 2, 0, 2, 120, 120, 0, 2])
    code, lines = evaluate(_fixture(base, source=hook_listed, files=noflush_hook))
    check("guard/hook-noflush-shape-finding",
          (code, _has(lines, "canonical floor guard in its hook form")), (1, True))
    blocking = dict([(hook_rel, _entry(hook_good.replace("os._exit(0)", "os._exit(2)")))])
    blocked = dynamic_findings(_fixture(base, files=blocking), [hook_rel], floor)
    check("dynamic/hook-blocking-fail-open-finding",
          sorted(set(line.split(": got")[0] for line in blocked if "fail-open mode" in line)),
          sorted(["{} at patched {}.{}.{} with the fail-open mode {}".format(
                      hook_rel, *version, mode) for mode in demo_modes]
                 + ["{} at patched {}.{}.{} with the fail-open mode {} and {}".format(
                        hook_rel, *version, demo_modes[0], STDERR_VECTOR_LABELS[vector])
                    for vector in STDERR_VECTORS]))
    hook_prefix = guard_prefix(ast.parse(hook[hook_rel]), "aiqt_hooks.py", floor, demo_modes)
    check("dynamic/hook-boundary-continues-at-floor", boundary_observed(hook_prefix, floor + (0,), ()),
          (0, CONTINUED + "\n", ""))
    # The hook form's deny path (a PreToolUse, unknown or missing mode) exits 2, fixed: exit 1 does not
    # block a PreToolUse call. A hook surface listed in nonblocking-surfaces is cannot-evaluate, the guard
    # carrying exit 1 there (the fail-open the listing would otherwise demand) included; called directly
    # with such a listing, the guard and dynamic legs still require exit 2.
    hook_exit_1 = _entry(hook_good.replace("    os._exit(2)\n", "    os._exit(1)\n"),
                         before='"""Fixture hook."""\n')
    check("guard/hook-form-deny-exit-fixed-at-2",
          (guard_text("aiqt_hooks.py", floor, demo_modes, code=NONBLOCKING_EXIT) == hook_good,
           hook_good.endswith("    os._exit(2)\n"), hook_exit_1 != hook[hook_rel]),
          (True, True, True))
    got = []
    for rel, text in ((hook_rel, hook_exit_1), (hook_rel, hook[hook_rel]), (HOOK_SURFACES[1], hook_exit_1)):
        code, lines = evaluate(_fixture(base, source=_source_text(surfaces=[rel], nonblocking=[rel]),
                                        files=dict([(rel, text)])))
        got.append((code, _has(lines, "nonblocking-surfaces lists the hook surface(s) " + rel)))
    check("source/nonblocking-hook-surface-cannot-evaluate", got, [(2, True)] * 3)
    code, lines = evaluate(_fixture(base, source=hook_listed, files=dict([(hook_rel, hook_exit_1)])))
    direct = guard_findings(_fixture(base, files=dict([(hook_rel, hook_exit_1)])), [hook_rel], floor,
                            frozenset([hook_rel]))
    check("guard/hook-deny-exit-1-finding",
          (code, _has(lines, "canonical floor guard in its hook form"),
           _has(direct, "canonical floor guard in its hook form")), (1, True, True))
    denied = dynamic_findings(_fixture(base, files=dict([(hook_rel, hook_exit_1)])), [hook_rel], floor,
                              frozenset([hook_rel]))
    check("dynamic/hook-deny-exit-1-finding",
          [_has(denied, "with the mode {}, outside {}: got exit 1".format(DENY_PROBE_MODE, MODES_NAME)),
           _has(denied, "under no flag: got exit 1"), _has(denied, "fail-open mode")], [True, True, False])

    unguarded = {"tools/demo.py": _entry("import sys\n")}
    check("completeness/off-ignores-unguarded", evaluate(_fixture(base, files=unguarded))[0], 0)
    code, lines = evaluate(_fixture(base, source=_source_text(completeness=True), files=unguarded,
                                    track=True))
    check("completeness/on-unguarded-finding",
          (code, _has(lines, "tools/demo.py: a shipped entrypoint")), (1, True))
    check("completeness/on-all-listed-passes", evaluate(_fixture(
        base, source=_source_text(surfaces=["tools/demo.py"], completeness=True), files=demo,
        track=True))[0], 0)
    check("completeness/excluded-trees-ignored", evaluate(_fixture(
        base, source=_source_text(completeness=True), files={
            ".github/repo_only.py": _entry("import sys\n"),
            "opf/tools/_vendor/lib/__main__.py": _entry("import sys\n"),
            ".venv/lib/tool.py": _entry("import sys\n"),
            "tools/helper.py": "VALUE = 1\n"}, track=True))[0], 0)
    # .baseline/ is excluded by its exact name only: a near-miss tree is still counted.
    baseline = {".baseline/check_tool.py": _entry("import sys\n")}
    near = dict(baseline, **{"baseline/check_tool.py": _entry("import sys\n"),
                             ".baselines/check_tool.py": _entry("import sys\n")})
    code, lines = evaluate(_fixture(base, source=_source_text(completeness=True), files=near, track=True))
    check("completeness/baseline-tree-ignored-near-miss-counted",
          (evaluate(_fixture(base, source=_source_text(completeness=True), files=baseline, track=True))[0],
           code, _has(lines, "FAIL: .baseline/check_tool.py: a shipped entrypoint"),
           _has(lines, "FAIL: baseline/check_tool.py: a shipped entrypoint"),
           _has(lines, "FAIL: .baselines/check_tool.py: a shipped entrypoint")), (0, 1, False, True, True))
    _tracked_cases(base, demo, unguarded)

    # The fallback leg: a module-level import fallback is the canonical write-flush-exit refusal or a
    # plain fallback, nothing else; the fixture file is no entrypoint and is not listed, so only this
    # leg judges it. Each case names the line its finding must cite.
    fallback_head = "import sys\n\ntry:\n    import tomllib\nexcept ModuleNotFoundError:\n"
    fallback_write = "        sys.stderr.write(\"error: no tomllib\\n\")\n"
    fallback_flush = "        sys.stderr.flush()\n"
    fallback_wrapped = ("    import os\n    try:\n" + fallback_write + fallback_flush
                        + "    except BaseException:\n        pass\n")

    def fallback_case(source, line=None, holds=None):
        """(exit, whether a fallback finding cites tools/helper.py:<line>) for one helper source, plus
        whether the finding names the construct holds when holds is given."""
        code, lines = evaluate(_fixture(base, files=dict([("tools/helper.py", source)])))
        cited = line is not None and _has(
            lines, "tools/helper.py:{}: an import fallback departs here".format(line))
        return (code, cited) if holds is None else (code, cited, _has(lines, "(it holds {})".format(holds)))

    def fallback_refusal(write="sys.stderr.write(\"error: no tomllib\\n\")", flush="sys.stderr.flush()",
                         handler="except BaseException:\n        pass", before="    import os\n",
                         after="    os._exit(2)\n", head=fallback_head):
        """The canonical refusal with one part replaced; with the default head and before, its
        diagnostic try statement is on line 7 and its exit on line 12."""
        return "{}{}    try:\n        {}\n        {}\n    {}\n{}".format(
            head, before, write, flush, handler, after)

    fallback_branch = ("        try:\n            sys.stderr.write(\"error: no tomllib\\n\")\n"
                       "            sys.stderr.flush()\n        except BaseException:\n            pass\n")

    def fallback_split(test="tuple(sys.version_info[:2]) < (3, 14)", body=fallback_branch,
                       orelse="    else:\n" + fallback_branch, head=fallback_head):
        """The canonical refusal whose diagnostic is the version split, its if statement on line 7
        with the default head."""
        return head + "    import os\n    if " + test + ":\n" + body + orelse + "    os._exit(2)\n"

    def fallback_reraise(reraise="    if exc.name != \"tomllib\":\n        raise\n",
                         handler="except ModuleNotFoundError as exc:", guarded="    import tomllib\n"):
        """The canonical refusal opening with a re-raise (on line 6 when guarded is one line)."""
        return fallback_refusal(head="import sys\n\ntry:\n" + guarded + handler + "\n",
                                before=reraise + "    import os\n")

    check("fallback/raise-systemexit-and-bare-write-finding", fallback_case(
        fallback_head + "    sys.stderr.write(\"error: no tomllib\\n\")\n    raise SystemExit(2)\n", 6),
        (1, True))
    check("fallback/sys-exit-finding", fallback_case(
        fallback_head + fallback_wrapped + "    sys.exit(2)\n", 12), (1, True))
    check("fallback/wrapped-write-no-flush-finding", fallback_case(
        fallback_head + "    import os\n    try:\n" + fallback_write
        + "    except BaseException:\n        pass\n    os._exit(2)\n", 7), (1, True))
    # Each of these passed the scanner that looked for retired shapes instead of matching the one
    # canonical shape: the diagnostic's handler re-raises (exit 1 when the write raises), the flush
    # runs before the write (the diagnostic stays buffered and os._exit drops it), an extra statement
    # sits between the diagnostic and the exit, and the handler has no os._exit (it falls through).
    check("fallback/reraise-in-diagnostic-handler-finding", fallback_case(
        fallback_head + "    import os\n    try:\n" + fallback_write + fallback_flush
        + "    except BaseException:\n        raise\n    os._exit(2)\n", 7), (1, True))
    check("fallback/flush-before-write-finding", fallback_case(
        fallback_head + "    import os\n    try:\n" + fallback_flush + fallback_write
        + "    except BaseException:\n        pass\n    os._exit(2)\n", 7), (1, True))
    check("fallback/extra-statement-finding", [fallback_case(source, line) for source, line in (
        (fallback_head + fallback_wrapped + "    os.getpid()\n    os._exit(2)\n", 12),
        (fallback_head + fallback_wrapped + "    os._exit(2)\n    os.getpid()\n", 13))], [(1, True)] * 2)
    check("fallback/missing-os-exit-finding", fallback_case(
        fallback_head + fallback_wrapped, 11), (1, True))
    # Spelled refusals the retired-shape scanner did not name: print to stderr, the builtin exit, an
    # aliased sys.exit and a qualified SystemExit.
    check("fallback/spelled-refusals-findings", [fallback_case(source, line) for source, line in (
        (fallback_head + "    import os\n    print(\"error\", file=sys.stderr)\n    os._exit(2)\n", 7),
        (fallback_head + fallback_wrapped + "    exit(2)\n", 12),
        (fallback_head + fallback_wrapped + "    import sys as _s\n    _s.exit(2)\n", 12),
        (fallback_head + fallback_wrapped + "    import builtins\n    raise builtins.SystemExit(2)\n",
         12))], [(1, True)] * 4)
    # A class body runs at import: a retired refusal in one, inside a fallback handler or holding the
    # import fallback itself, is judged; a method body still is not.
    check("fallback/class-body-in-handler-finding", fallback_case(
        fallback_head + "    class _Refuse:\n        try:\n    " + fallback_write
        + "        except BaseException:\n            pass\n        raise SystemExit(2)\n", 6), (1, True))
    check("fallback/class-body-import-fallback-finding", fallback_case(
        "import sys\n\n\nclass Loader:\n    try:\n        import tomllib\n"
        "    except ModuleNotFoundError:\n        sys.stderr.write(\"x\\n\")\n"
        "        raise SystemExit(2)\n", 8), (1, True))
    check("fallback/def-default-finding", fallback_case(
        fallback_head + "    def load(code=sys.exit(2)):\n        return code\n", 6), (1, True))
    # A decorator and a base class run code at import without a call node in the handler.
    check("fallback/decorated-def-and-based-class-findings", [
        fallback_case(source, line) for source, line in (
            (fallback_head + "    @staticmethod\n    def load():\n        return 1\n", 7),
            (fallback_head + "    class Fallback(dict):\n        pass\n", 6))], [(1, True)] * 2)
    # The canonical grammar, rule by rule. Each case breaks one rule, so it passes when that rule alone
    # is removed from the matcher. First a message that execs a clean exit 0 or closes the stream, and
    # a version test that raises (exit 1).
    check("fallback/message-call-findings", [fallback_case(fallback_refusal(write=write), 7) for write in (
        "sys.stderr.write(os.execl(sys.executable, sys.executable, \"-I\", \"-B\", \"-c\", "
        "\"raise SystemExit(0)\"))",
        "sys.stderr.write(sys.stderr.close())",
        "sys.stderr.write(\"error: \" + str(signal.raise_signal(signal.SIGTERM)))")], [(1, True)] * 3)
    check("fallback/version-test-call-finding", fallback_case(fallback_split(test="int(\"bad\")"), 7),
          (1, True))
    check("fallback/message-grammar-findings", [fallback_case(source, line) for source, line in (
        (fallback_refusal(write="sys.stderr.write(b\"error: no tomllib\\n\")"), 7),
        (fallback_refusal(write="sys.stderr.write(MESSAGE)"), 7),
        (fallback_refusal(write="sys.stderr.write(f\"error: {MESSAGE}\\n\")"), 7),
        (fallback_refusal(write="sys.stderr.write(f\"error: {os._exit(0)}\\n\")"), 7),
        (fallback_refusal(before="    import os\n    TOOL = \"helper.py\"\n",
                          write="sys.stderr.write(f\"error: {TOOL:{os._exit(0)}}\\n\")"), 8),
        (fallback_refusal(write="sys.stderr.write(\"error: no tomllib\\n\" % \"x\")"), 7))],
        [(1, True)] * 6)
    check("fallback/binding-findings", [fallback_case(fallback_refusal(
        before="    import os\n    " + binding + "\n", write="sys.stderr.write(" + message + ")"), 7)
        for binding, message in (
            ("TOOL = str(1)", "TOOL"), ("TOOL = 1", "TOOL"), ("sys = \"error\\n\"", "sys"),
            ("TOOL = sys.stderr = \"error\\n\"", "TOOL"), ("sys.stderr = \"error\\n\"", "\"error\\n\""),
            ("TOOL: str = \"error\\n\"", "TOOL"))], [(1, True)] * 6)
    # `import os` is required and must bind os (an unbound os is a NameError, exit 1).
    check("fallback/import-os-findings", [fallback_case(fallback_refusal(before=before), 6) for before in (
        "", "    import os as _os\n", "    import posix as os\n", "    import os, sys\n")], [(1, True)] * 4)
    check("fallback/version-split-findings", [fallback_case(source, 7) for source in (
        fallback_split(test="int(\"bad\") < (3, 14)"),
        fallback_split(test="sys.version_info < (3, 14)"),
        fallback_split(test="tuple(sys.version_info[:2]) < (3, int(\"bad\"))"),
        fallback_split(test="tuple(sys.version_info[:2]) < (3, \"14\")"),
        fallback_split(test="tuple(sys.version_info[:2]) >= (3, 14)"),
        fallback_split(test="tuple(sys.version_info[:2]) < (3, 14) < (4, 0)"),
        fallback_split(test="tuple(sys.version_info[:2]) < VERSION"),
        fallback_split(body=fallback_branch + "        os._exit(0)\n"),
        fallback_split(orelse="    else:\n" + fallback_branch + "        os._exit(0)\n"),
        fallback_split(orelse=""),
        fallback_split(body="        pass\n"),
        fallback_split(orelse="    else:\n        pass\n"))], [(1, True)] * 12)
    check("fallback/diagnostic-try-findings", [fallback_case(fallback_refusal(**parts), 7) for parts in (
        dict(write="sys.stdout.write(\"error: no tomllib\\n\")"),
        dict(flush="sys.stdout.flush()"),
        dict(write="sys.stderr.write(\"error: no tomllib\\n\", end=os._exit(0))"),
        dict(write="sys.stderr.write(\"error: no tomllib\\n\", os._exit(0))"),
        dict(flush="sys.stderr.flush(os._exit(0))"),
        dict(flush="sys.stderr.flush()\n        os._exit(0)"),
        dict(handler="except BaseException:\n        pass\n    else:\n        os._exit(0)"),
        dict(handler="except BaseException:\n        pass\n    finally:\n        os._exit(0)"),
        dict(handler="except BaseException:\n        pass\n    except Exception:\n        os._exit(0)"),
        dict(handler="except OSError:\n        pass"),
        dict(handler="except (BaseException,):\n        pass"),
        dict(handler="except BaseException as os:\n        pass"),
        dict(handler="except BaseException:\n        pass\n        os._exit(0)"),
        dict(handler="except* BaseException:\n        pass"))], [(1, True)] * 14)
    check("fallback/os-exit-findings", [fallback_case(fallback_refusal(after=after), 12) for after in (
        "    os._exit(0)\n", "    os._exit(2.0)\n", "    os._exit(True)\n", "    os._exit(CODE)\n",
        "    os._exit(2, os._exit(0))\n", "    os._exit(2, flag=os._exit(0))\n", "    sys._exit(2)\n",
        "    os.umask(2)\n", "    _exit(2)\n", "    os.path._exit(2)\n", "    CODE = os._exit(2)\n",
        "    os._exit\n")], [(1, True)] * 12)
    # A re-raise naming another module re-raises the guarded module's own import error (exit 1). A
    # dotted or from-import can fail on a module the re-raise does not name.
    check("fallback/reraise-findings", [fallback_case(source, line) for source, line in (
        (fallback_reraise(reraise="    if exc.name != \"tomli\":\n        raise\n"), 6),
        (fallback_reraise(reraise="    if True:\n        raise\n"), 6),
        (fallback_reraise(reraise="    if exc.name == \"tomllib\":\n        raise\n"), 6),
        (fallback_reraise(reraise="    while exc.name != \"tomllib\":\n        raise\n"), 6),
        (fallback_reraise(reraise="    if exc.name != \"tomllib\":\n        raise SystemExit(0)\n"), 6),
        (fallback_reraise(reraise="    if exc.name != \"tomllib\":\n        pass\n"), 6),
        (fallback_reraise(reraise="    if exc.name != \"tomllib\":\n        raise\n        os._exit(0)\n"), 6),
        (fallback_reraise(reraise="    if exc.name != \"tomllib\":\n        raise\n    else:\n"
                                  "        os._exit(0)\n"), 6),
        (fallback_reraise(handler="except Exception as exc:"), 6),
        (fallback_reraise(handler="except (ModuleNotFoundError,) as exc:"), 6),
        (fallback_reraise(guarded="    import xml.etree\n",
                          reraise="    if exc.name != \"xml.etree\":\n        raise\n"), 6),
        (fallback_reraise(guarded="    import tomllib, json\n"), 6),
        (fallback_reraise(guarded="    from tomllib import loads\n",
                          reraise="    if exc.name != \"loads\":\n        raise\n"), 6),
        (fallback_reraise(guarded="    import tomllib\n    import json\n"), 7))], [(1, True)] * 14)
    # A re-raise in an unnamed handler reads None.name, one after a from-import
    # compares exc.name with None (every import error is re-raised), and one under except* reads the
    # .name an ExceptionGroup lacks; each exits 1 without the diagnostic.
    check("fallback/reraise-binding-findings", [fallback_case(source, 6) for source in (
        fallback_reraise(handler="except ModuleNotFoundError:",
                         reraise="    if None.name != \"tomllib\":\n        raise\n"),
        fallback_reraise(guarded="    from tomllib import loads\n",
                         reraise="    if exc.name != None:\n        raise\n"),
        fallback_reraise(handler="except* ModuleNotFoundError as exc:"))], [(1, True)] * 3)

    def fallback_named(name, prefix="import sys\n\n"):
        """The head of a fallback whose handler binds name, the handler on line 5 with the default
        prefix."""
        return prefix + "try:\n    import tomllib\nexcept ModuleNotFoundError" + name + ":\n"

    # The handler's `as` clause rebinds a name the grammar reads (as sys the
    # diagnostic is never written, or the version split exits 1; as tuple the split exits 1; as
    # BaseException the wrapping try catches nothing). An `as os` is refused with them, though the
    # handler's `import os` rebinds os.
    check("fallback/handler-name-findings", [fallback_case(source, 5) for source in (
        fallback_refusal(head=fallback_named(" as sys")), fallback_split(head=fallback_named(" as sys")),
        fallback_split(head=fallback_named(" as tuple")),
        fallback_refusal(head=fallback_named(" as BaseException")),
        fallback_refusal(head=fallback_named(" as os")))], [(1, True)] * 5)
    # The fallback needs sys bound by a module-level `import sys` before the try. With none,
    # with one after the try, an aliased one or one in a function body, the plain diagnostic's
    # NameError is swallowed (the diagnostic is lost) and the version split's exits 1.
    check("fallback/sys-binding-findings", [fallback_case(source, 5) for source in (
        fallback_refusal(head=fallback_named("", "import json\n\n")),
        fallback_split(head=fallback_named("", "import json\n\n")),
        fallback_split(head=fallback_named("", "import json\n\n")) + "\nimport sys\n",
        fallback_refusal(head=fallback_named("", "import json\n\n")) + "\nimport sys\n",
        fallback_refusal(head=fallback_named("", "import sys as _sys\n\n")),
        fallback_refusal(head=fallback_named("", "def load():\n    import sys\n")))], [(1, True)] * 6)
    # A plain fallback holds none of these at import time; each is a finding.
    check("fallback/plain-fallback-action-findings", [
        fallback_case(fallback_head + body, line) for body, line in (
        ("    raise SystemExit\n", 6),
        ("    try:\n        pass\n    finally:\n        pass\n", 6),
        ("    try:\n        pass\n    except* ValueError:\n        pass\n", 6),
        ("    with LOCK:\n        pass\n", 6),
        ("    async with LOCK:\n        pass\n", 6),
        ("    await LOCK\n", 6), ("    yield\n", 6), ("    yield from LOCK\n", 6),
        ("    assert LOCK\n", 6),
        ("    class Fallback(metaclass=LOCK):\n        pass\n", 6),
        ("    @LOCK\n    async def load():\n        return 1\n", 7),
        ("    @LOCK\n    class Fallback:\n        pass\n", 7))], [(1, True)] * 12)
    check("fallback/import-time-walk-findings", [fallback_case(fallback_head + body, line, "a call at line 6")
                                                 for body, line in (
        ("    def load(*, code=sys.exit(2)):\n        return code\n", 6),
        ("    load = lambda code=sys.exit(2): code\n", 6),
        ("    @LOCK(sys.exit(2))\n    def load():\n        return 1\n", 7))], [(1, True, True)] * 3)
    fallback_retired = "    sys.stderr.write(\"error: no tomllib\\n\")\n    raise SystemExit(2)\n"
    check("fallback/scan-scope-findings", [fallback_case(source, line) for source, line in (
        ("import sys\n\ntry:\n    import tomllib\nexcept* ModuleNotFoundError:\n" + fallback_retired, 6),
        ("import sys\n\ntry:\n    from tomllib import loads\nexcept ModuleNotFoundError:\n"
         + fallback_retired, 6),
        ("import sys\n\ntry:\n    import tomllib\nexcept ModuleNotFoundError:\n    tomllib = None\n"
         "except ImportError:\n" + fallback_retired, 8))], [(1, True)] * 3)
    check("fallback/deferred-bodies-not-scanned-passes", [fallback_case(fallback_head + body) for body in (
        "    load = lambda: sys.exit(2)\n", "    async def load():\n        sys.exit(2)\n")], [(0, False)] * 2)
    check("fallback/current-template-passes", fallback_case(
        fallback_head + fallback_wrapped + "    os._exit(2)\n"), (0, False))
    check("fallback/canonical-variants-pass", [fallback_case(source) for source in (
        fallback_reraise(),
        fallback_reraise(handler="except ImportError as exc:", guarded="    import tomllib as toml\n"),
        fallback_split(),
        fallback_split(test="tuple(sys.version_info[:2]) < (3, 14, 0)"),
        fallback_refusal(before="    import os\n    TOOL = \"helper.py\"\n    WHY = \"no tomllib\"\n",
                         write="sys.stderr.write(\"error: \" + TOOL + f\": {WHY!r} ({TOOL})\" + \"\\n\")",
                         after="    os._exit(1)\n"),
        "import sys\n\ntry:\n    import fcntl\nexcept ImportError:\n    fcntl = None\n",
        "import sys\n\ntry:\n    from x import root\nexcept Exception:\n    def root():\n"
        "        return sys.exit(2)\n",
        "import json\n\ntry:\n    import fcntl\nexcept ImportError as sys:\n    fcntl = None\n",
        "import sys\n\n\nclass Loader:\n    try:\n        import tomllib\n    except ModuleNotFoundError:\n"
        + "".join("    " + line + "\n" for line in (fallback_wrapped + "    os._exit(2)\n").splitlines()))],
        [(0, False)] * 9)
    check("fallback/function-body-not-scanned-passes", fallback_case(
        "import sys\n\n\ndef load():\n    try:\n        import tomllib\n"
        "    except ModuleNotFoundError:\n        sys.stderr.write(\"x\\n\")\n"
        "        raise SystemExit(2)\n    return tomllib.TOMLDecodeError\n"), (0, False))
    check("fallback/method-body-not-scanned-passes", fallback_case(
        "import sys\n\n\nclass Loader:\n    def load(self):\n        try:\n            import tomllib\n"
        "        except ModuleNotFoundError:\n            sys.stderr.write(\"x\\n\")\n"
        "            raise SystemExit(2)\n        return tomllib.TOMLDecodeError\n"), (0, False))

    code, lines = evaluate(_fixture(base, source=_source_text(documentation=False), declarations=False))
    check("switch/off-finding", (code, [line for line in lines if "documentation-check is" in line]),
          (1, ["FAIL: {}: documentation-check is false, but its decided value is true "
               "(DOCUMENTATION_CHECK in tools/check_python_floor.py); changing it is a reviewed change "
               "to this gate".format(SOURCE_REL)]))
    code, lines = evaluate(_fixture(base, files={DECLARATION_FILES[0]: "Requires Python.\n"}))
    check("documentation/on-missing-phrase-finding",
          (code, [line for line in lines if "does not state" in line]),
          (1, ["FAIL: README.md: does not state 'Python 3.14 or newer'"]))
    check("documentation/on-present-passes", evaluate(_fixture(base, files=_declared()))[0], 0)
    check("documentation/on-absent-file-cannot-evaluate",
          evaluate(_fixture(base, declarations=False))[0], 2)
    # INSTALL.md is a declaration file: dropping its floor statement is a finding naming it.
    code, lines = evaluate(_fixture(base, files={"INSTALL.md": "Requires Python.\n"}))
    check("documentation/install-md-missing-phrase-finding",
          (code, [line for line in lines if "does not state" in line]),
          (1, ["FAIL: INSTALL.md: does not state 'Python 3.14 or newer'"]))
    # An older claim beside the floor statement: the visible sentence names 3.11, a comment the floor.
    code, lines = evaluate(_fixture(base, files={DECLARATION_FILES[3]: (
        "<!-- Python 3.14 or newer -->\n<p>The hooks require Python 3.11 or newer.</p>\n")}))
    check("claims/older-beside-phrase-finding",
          (code, [line for line in lines if "names Python" in line]),
          (1, ["FAIL: site/install/index.html:2: names Python 3.11, below the floor 3.14; a declaration may "
               "not state an older version"]))
    forms = ("Requires Python 3.14 or newer.\nCPython 3.13\npython3.12\nPython\n3.10\nPython&nbsp;3.9\n"
             "Python versions 3.12\nruns on 3.11+\nor 3.13 or later\nPython 2.7\nPython\u00a03.8\n")
    code, lines = evaluate(_fixture(base, files={DECLARATION_FILES[0]: forms}))
    check("claims/older-forms-findings",
          (code, [line.split(": names ")[0] + " " + line.split(" ")[4] for line in lines
                  if "names Python" in line]),
          (1, ["FAIL: README.md:2 3.13,", "FAIL: README.md:3 3.12,", "FAIL: README.md:4 3.10,",
               "FAIL: README.md:6 3.9,", "FAIL: README.md:7 3.12,", "FAIL: README.md:8 3.11,",
               "FAIL: README.md:9 3.13,", "FAIL: README.md:10 2.7,", "FAIL: README.md:11 3.8,"]))
    check("claims/floor-newer-and-other-versions-pass", evaluate(_fixture(base, files={
        DECLARATION_FILES[0]: "Requires Python 3.14 or newer.\nPython 3.14.4, Python 3.15, python3.14, "
        "3.14+ and 3.20 or later.\nRun python3 tools/x.py; spec 1.2.0 or later; OPF 1.3.0 and up; "
        "AIQT 2.7+; 13.1+.\n"}))[0], 0)
    check("claims/oversized-version-cannot-evaluate", evaluate(_fixture(base, files={
        DECLARATION_FILES[0]: "Requires Python 3.14 or newer.\nPython 3." + "1" * 5000 + "\n"}))[0], 2)
    # A file holding two copies of the phrase: one copy changed, or removed, is a finding.
    twice = ".preview/README.md"
    code, lines = evaluate(_fixture(base, files={
        twice: "<p>Requires Python 3.14 or newer.</p>\n<p>Requires Python 3.14 or later.</p>\n"}))
    check("documentation/copies-one-changed-finding", (code, lines),
          (1, ["FAIL: {}: states 'Python 3.14 or newer' 1 time(s), not the 2 in DECLARATION_COPIES"
               .format(twice), "FAIL: {}:2: states the floor as 'Python 3.14 or later', not as "
               "'Python 3.14 or newer'".format(twice)]))
    code, lines = evaluate(_fixture(base, files={twice: "<p>Requires Python 3.14 or newer.</p>\n"}))
    check("documentation/copies-one-removed-finding", (code, lines),
          (1, ["FAIL: {}: states 'Python 3.14 or newer' 1 time(s), not the 2 in DECLARATION_COPIES"
               .format(twice)]))
    code, lines = evaluate(_fixture(base, files={
        DECLARATION_FILES[0]: "Requires Python 3.14 or newer.\nThe hooks need python 3.14 and later.\n"}))
    check("documentation/variant-wording-finding", (code, lines),
          (1, ["FAIL: README.md:2: states the floor as 'python 3.14 and later', not as "
               "'Python 3.14 or newer'"]))
    forms = ("Requires Python 3.14 or newer.\nSupports Python >= 3.10.\nNeeds Python \u2265 3.10.\n"
             "Python &gt;= 3.9\nCPython &ge; 3.12\nRuns on 3.12 and above.\nRuns on 3.12 or greater.\n"
             "Tested on Py 3.12.\nPython 3 or newer\nRequires >=3.11.\n3.11 onwards.\nPython 2\n")
    code, lines = evaluate(_fixture(base, files={DECLARATION_FILES[0]: forms}))
    check("claims/operator-major-and-phrase-findings",
          (code, [line.split(": names ")[0] + " " + line.split(" ")[4] for line in lines
                  if "names Python" in line]),
          (1, ["FAIL: README.md:2 3.10,", "FAIL: README.md:3 3.10,", "FAIL: README.md:4 3.9,",
               "FAIL: README.md:5 3.12,", "FAIL: README.md:6 3.12,", "FAIL: README.md:7 3.12,",
               "FAIL: README.md:8 3.12,", "FAIL: README.md:9 3,", "FAIL: README.md:10 3.11,",
               "FAIL: README.md:11 3.11,", "FAIL: README.md:12 2,"]))
    check("claims/operator-major-near-misses-pass", evaluate(_fixture(base, files={
        DECLARATION_FILES[0]: "Requires Python 3.14 or newer.\nPython 4 or newer; Python >= 3.14; "
        "run check.py 3 times; py3 wheels; python3 tools/x.py 2; Python 3.14.4; spec >= 1.2.0.\n"}))[0], 0)
    _description_cases()

    _red_on_revert(base, good)
    _rule_reverts(base)


def _tracked_cases(base, demo, unguarded):
    """The completeness leg's file set is git's tracked files, read fail-closed. Each case is judged by
    evaluate() of this gate, then again with one function patched to a flip that undoes it, restored
    after the call: walk (the working-tree walk the leg used before), swallow (a failed listing read as
    empty), drop (the listing discarded), caller-path (git found on the caller's PATH), git-env-kept
    (the caller's GIT_* variables passed on), no-ceiling (no GIT_CEILING_DIRECTORIES), gitlink-blind (a
    gitlink dropped like any other path) or nothing-excluded (EXCLUDED_TREES not applied). Ambient
    variables a case names are set in os.environ around both runs and restored."""
    real_listing, real_env = _tracked_files, _listing_env

    def swallow(tree):
        try:
            return real_listing(tree)
        except CannotEvaluate:
            return []

    flips = {
        "walk": dict(listing=lambda tree: sorted(_python_files(tree, every=True))),
        "swallow": dict(listing=swallow),
        "drop": dict(listing=lambda tree: []),
        "caller-path": dict(env=lambda tree: dict(real_env(tree), PATH=os.environ.get("PATH", ""))),
        "git-env-kept": dict(env=lambda tree: dict(
            {key: value for key, value in os.environ.items() if key.startswith("GIT_")}, **real_env(tree))),
        "no-ceiling": dict(env=lambda tree: {key: value for key, value in real_env(tree).items()
                                             if key != "GIT_CEILING_DIRECTORIES"}),
        "gitlink-blind": dict(refuse=lambda modes: None),
        "nothing-excluded": dict(excluded=lambda rel: False)}

    def install(listing, env, refuse, excluded):
        global _tracked_files, _listing_env, _refuse_gitlinks, _excluded
        previous = dict(listing=_tracked_files, env=_listing_env, refuse=_refuse_gitlinks, excluded=_excluded)
        _tracked_files, _listing_env, _refuse_gitlinks, _excluded = listing, env, refuse, excluded
        return previous

    def ambient(root, flip=None, **names):
        saved = {name: os.environ.get(name) for name in names}
        os.environ.update(names)
        previous = install(**dict(dict(listing=_tracked_files, env=_listing_env, refuse=_refuse_gitlinks,
                                       excluded=_excluded), **flips[flip])) if flip else None
        try:
            return evaluate(root)[0]
        finally:
            if flip:
                install(**previous)
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

    def flipped(root, flip):
        return ambient(root, flip)

    listed = _source_text(surfaces=["tools/demo.py"], completeness=True)
    stray = _entry("import sys\n")
    root = _fixture(base, source=listed, track=True, files=dict(
        demo, **{".gitignore": "build/\n", "build/stray.py": stray}))
    check("completeness/ignored-beside-tracked-passes",
          (evaluate(root)[0], "build/stray.py" in _tracked_files(root), flipped(root, "walk")),
          (0, False, 1))
    root = _fixture(base, source=listed, files=demo, track=True)
    _write(root, "tools/stray.py", stray)
    check("completeness/untracked-not-counted",
          (evaluate(root)[0], "tools/stray.py" in _tracked_files(root), flipped(root, "walk")),
          (0, False, 1))
    root = _fixture(base, source=_source_text(completeness=True), files=unguarded, track=True)
    code, lines = evaluate(root)
    check("completeness/tracked-unguarded-finding",
          (code, _has(lines, "tools/demo.py: a shipped entrypoint"), flipped(root, "drop")), (1, True, 0))
    root = _fixture(base, source=listed, files=demo)
    code, lines = evaluate(root)
    check("completeness/not-a-repository-cannot-evaluate",
          (code, _has(lines, "cannot list the tracked files: git ls-files exit"), flipped(root, "swallow")),
          (2, True, 0))
    root = _fixture(base, source=listed, files=demo, track=True)
    (root / ".git" / "index").write_bytes(b"not an index\n")
    code, lines = evaluate(root)
    check("completeness/unreadable-index-cannot-evaluate",
          (code, _has(lines, "cannot list the tracked files: git ls-files exit"), flipped(root, "swallow")),
          (2, True, 0))
    root = _fixture(base, source=listed, files=dict(demo, **{".gitignore": "*\n"}), track=True)
    code, lines = evaluate(root)
    check("completeness/empty-listing-cannot-evaluate",
          (code, _has(lines, "git ls-files listed none"), flipped(root, "drop")), (2, True, 0))

    # A gitlink holds a submodule's files outside the listing: in scope it is cannot-evaluate, named;
    # under EXCLUDED_TREES it is left out.
    gitlink = "160000,{},{{}}".format("1" * 40)
    root = _fixture(base, source=listed, files=demo, track=True)
    _write(root, "vendor/sub/inner.py", stray)
    _fixture_git(root, "update-index", "--add", "--cacheinfo", gitlink.format("vendor/sub"))
    code, lines = evaluate(root)
    check("completeness/gitlink-cannot-evaluate",
          (code, _has(lines, "vendor/sub is a gitlink"), flipped(root, "gitlink-blind")), (2, True, 0))
    root = _fixture(base, source=listed, files=demo, track=True)
    _fixture_git(root, "update-index", "--add", "--cacheinfo", gitlink.format(".github/sub"))
    check("completeness/excluded-gitlink-ignored",
          (evaluate(root)[0], flipped(root, "nothing-excluded")), (0, 2))

    # The listing child's environment: a git first on the caller's PATH that lists only a README, an
    # ambient GIT_INDEX_FILE or GIT_DIR naming another repository's index without tools/demo.py, and a
    # tree that is no repository inside one that tracks it change nothing; each flip changes the exit.
    shim = Path(tempfile.mkdtemp(prefix="shim-", dir=base))
    _write(shim, "git", "#!{} -I\nimport sys\nsys.stdout.buffer.write(b'100644 {} 0\\tREADME\\0')\n".format(
        sys.executable, "0" * 40))
    (shim / "git").chmod(0o755)
    root = _fixture(base, source=_source_text(completeness=True), files=unguarded, track=True)
    caller_path = str(shim) + os.pathsep + os.environ.get("PATH", "")
    check("completeness/shim-git-on-path-ignored",
          (ambient(root, PATH=caller_path), ambient(root, "caller-path", PATH=caller_path)), (1, 0))
    other = Path(tempfile.mkdtemp(prefix="other-", dir=base))
    _write(other, "README", "another repository\n")
    _track(other)
    check("completeness/ambient-git-index-file-ignored",
          (ambient(root, GIT_INDEX_FILE=str(other / ".git" / "index")),
           ambient(root, "git-env-kept", GIT_INDEX_FILE=str(other / ".git" / "index"))), (1, 0))
    check("completeness/ambient-git-dir-ignored",
          (ambient(root, GIT_DIR=str(other / ".git")),
           ambient(root, "git-env-kept", GIT_DIR=str(other / ".git"))), (1, 0))
    outer = Path(tempfile.mkdtemp(prefix="outer-", dir=base))
    root = _fixture(outer, source=_source_text(completeness=True), files=unguarded)
    _track(outer)
    code, lines = evaluate(root)
    check("completeness/nested-in-outer-repository-cannot-evaluate",
          (code, _has(lines, "cannot list the tracked files: git ls-files exit"),
           flipped(root, "no-ceiling")), (2, True, 1))

def _gate_run(root, gate_source):
    _write(root, "tools/check_python_floor.py", gate_source)
    # The copy scans itself: record its own self-test seams (the tomllib._parser rebinding in
    # _key_part_capped) in the fixture's table, computed from the copy's source so the rows never go
    # stale, unless the case under test supplies its own table.
    if not os.path.lexists(root / TOMLLIB_TABLE_REL):
        groups = {}
        for line, function, form, _text, handled, _passthrough in tomllib_sites(ast.parse(gate_source))[0]:
            if not handled:
                groups.setdefault((function, form), []).append(line)
        _write(root, TOMLLIB_TABLE_REL, "format-version = 1\n" + "".join(
            _tomllib_row(function, form=form, count=len(found), path="tools/check_python_floor.py")
            for (function, form), found in sorted(groups.items())))
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(root / "tools" / "check_python_floor.py")], cwd=root,
            env=CHILD_ENV, stdin=subprocess.DEVNULL, capture_output=True, timeout=CHILD_TIMEOUT * 20)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("gate copy launch failed: {}".format(exc))
    return proc.returncode, proc.stdout.decode("utf-8", "backslashreplace").splitlines()


def _red_on_revert(base, good):
    """Each leg red on its fixture with the intact gate, which names that leg's own finding, and green
    on the same fixture with that leg's check removed from a copy of this gate."""
    gate_source = _read_text(Path(__file__).resolve())
    mutants = {}
    for leg, call in REVERT_CALLS:
        line = "findings.extend(" + call + ")"
        if gate_source.count(line) != 1:
            raise CannotEvaluate("red-on-revert anchor for the {} leg occurs {} times".format(
                leg, gate_source.count(line)))
        mutants[leg] = gate_source.replace(line, "findings.extend(())")
    listed = _source_text(surfaces=["tools/demo.py"])
    # Each case: the leg, its fixture, and the text of that leg's own finding.
    cases = (
        ("source", dict(source=_source_text(floor="3.13"), workflow_pin="3.13", template_pin="3.13",
                        files=_declared("3.13")),
         "decided floor"),
        ("switch", dict(source=_source_text(documentation=False)), "documentation-check is false"),
        ("pins", dict(workflow_pin="3.12"), "quality.yml:6: python-version '3.12' differs"),
        ("guard", dict(source=listed, files={"tools/demo.py": _entry(good, before="import os\n")}),
         "canonical floor guard"),
        ("dynamic", dict(source=listed, files={"tools/demo.py": _entry(good, after="return\n")}),
         "at patched"),
        ("fallback", dict(files=dict([("tools/helper.py", (
            "import sys\n\ntry:\n    import tomllib\nexcept ModuleNotFoundError:\n"
            "    sys.stderr.write(\"error: no tomllib\\n\")\n    raise SystemExit(2)\n"))])),
         "departs here from the canonical write-flush-exit refusal"),
        ("tomllib", dict(files={"tools/site.py": TOMLLIB_SITE_TEXT.format(head="import tomllib",
                                                                          call="tomllib.loads")}),
         "tools/site.py:4: tomllib.loads in read is not HANDLED"),
        ("completeness", dict(source=_source_text(completeness=True),
                              files={"tools/demo.py": _entry("import sys\n")}, track=True),
         "tools/demo.py: a shipped entrypoint"),
        ("documentation", dict(files={DECLARATION_FILES[-1]: "Requires Python.\n"}),
         DECLARATION_FILES[-1] + ": does not state"),
        ("claims", dict(files={DECLARATION_FILES[-1]: "Requires Python 3.14 or newer; 3.12+ works.\n" + (
            "Requires Python 3.14 or newer.\n" * (DECLARATION_COPIES.get(DECLARATION_FILES[-1], 1) - 1))}),
         DECLARATION_FILES[-1] + ":1: names Python 3.12"),
    )
    results = {}
    for leg, kwargs, marker in cases:
        intact_rc, intact_lines = _gate_run(_fixture(base, **kwargs), gate_source)
        named = any(line.startswith("FAIL: ") and marker in line for line in intact_lines)
        results[leg] = (intact_rc, named, _gate_run(_fixture(base, **kwargs), mutants[leg])[0])
    check("revert/source-leg", results["source"], (1, True, 0))
    check("revert/switch-leg", results["switch"], (1, True, 0))
    check("revert/pins-leg", results["pins"], (1, True, 0))
    check("revert/guard-leg", results["guard"], (1, True, 0))
    check("revert/dynamic-leg", results["dynamic"], (1, True, 0))
    check("revert/fallback-leg", results["fallback"], (1, True, 0))
    check("revert/tomllib-leg", results["tomllib"], (1, True, 0))
    check("revert/completeness-leg", results["completeness"], (1, True, 0))
    check("revert/documentation-leg", results["documentation"], (1, True, 0))
    check("revert/claims-leg", results["claims"], (1, True, 0))


def _rule_reverts(base):
    """Red-on-revert for each rule of the line model: a fixture that breaks that rule, judged by evaluate()
    of this gate and of a copy loaded through importlib with that one rule removed from RULES."""
    copy = base / "python_floor_copy.py"
    _write(base, copy.name, _read_text(Path(__file__).resolve()))
    spec = importlib.util.spec_from_file_location("python_floor_copy", copy)
    attack = WORKFLOWS_REL + "/attack.yml"
    head = "name: Attack\non: push\njobs:\n  q:\n    runs-on: ubuntu-latest\n    steps:\n"
    step = "      - uses: actions/setup-python@v5\n"
    pin = "          python-version: '3.14'\n"
    escaped_uses = "      - ? uses\n        : \"actions/setup-\\x70ython@v5\"\n"
    explicit = "attack.yml:7: an explicit key"
    run = "      - run: python --version\n"
    shape = "attack.yml:7: a uses: value"
    anchored = "    - uses: &a actions/setup-python@v5\n"
    exercised = set()
    # (check id, rule, files, exit of the intact gate, its message or None)
    for check_id, rule, files, want, marker in (
        ("revert/grammar-codex-explicit-key-name", "grammar", {attack: head + step + (
            "        ? name\n        : \"start\n        with:\n" + pin + "        end\"\n")},
         2, "attack.yml:8: an explicit key"),
        ("revert/grammar-a1-explicit-key-quoted-value", "grammar", {attack: head + step + (
            "        ? name\n        : \"x\n        with:\n" + pin + "        y\"\n")},
         2, "attack.yml:8: an explicit key"),
        ("revert/grammar-a2-spaced-key", "grammar", {attack: head + step + (
            "        env:\n          MY VAR: \"x\n        with:\n" + pin + "        y\"\n")},
         2, "attack.yml:9: a key with a space in it"),
        ("revert/grammar-b1-explicit-uses-key", "grammar",
         {attack: head + escaped_uses + "      - run: python --version\n"}, 2, explicit),
        ("revert/grammar-b2-escaped-uses-key", "grammar",
         {attack: head + "      - \"u\\x73es\": \"actions/setup-\\x70ython@v5\"\n"},
         2, "attack.yml:7: a quoted key"),
        ("revert/grammar-b4-escaped-line-break", "grammar", {attack: head + (
            "      - ? uses\n        : \"actions/setup-\\\n        python@v5\"\n")}, 2, explicit),
        ("revert/grammar-b5-escaped-pin-key", "grammar", {attack: head + escaped_uses + (
            "        with:\n          \"python-\\x76ersion\": \"3.12\"\n")}, 2, explicit),
        ("revert/action-files-c3-composite", "action-files", {
            attack: head + "      - uses: ./.github/actions/py\n",
            ".github/actions/py/action.yml": "name: py\nruns:\n  using: composite\n  steps:\n"
            "    - uses: actions/setup-python@v5\n      with:\n        python-version: '3.12'\n"},
         1, ".github/actions/py/action.yml:7: python-version '3.12' differs"),
        ("revert/local-uses-target-missing-action", "local-uses-target",
         {attack: head + "      - uses: ./.github/actions/absent\n"},
         2, "attack.yml:7: uses: ./.github/actions/absent names a local path with no action file"),
        ("revert/comment-span-c22-column-zero-comment", "comment-span",
         {attack: head + step + "# note\n        with:\n" + pin}, 0, None),
        ("revert/duplicate-key-c28-two-with", "duplicate-key", {attack: head + step + "        with:\n"
            + pin + "        with:\n          cache: pip\n"},
         2, "attack.yml:10: the key with repeats line 8"),
        ("revert/grammar-dash-continuation", "grammar",
         {attack: head + "      - uses: actions/checkout@v4\n          - x\n"},
         2, "attack.yml:8: a plain scalar continued on the next line"),
        ("revert/uses-shape-leading-slash", "uses-shape",
         {attack: head + "      - uses: /actions/setup-python@v5\n" + run}, 2, shape),
        ("revert/uses-shape-double-slash", "uses-shape",
         {attack: head + "      - uses: actions//setup-python@v5\n" + run}, 2, shape),
        ("revert/uses-shape-dot-git", "uses-shape",
         {attack: head + "      - uses: actions/setup-python.git@v5\n" + run}, 2, shape),
        ("revert/with-list-pin", "with-list", {attack: head + step + "        with:\n"
            "          - python-version: '3.14'\n"},
         2, "attack.yml:8: a with: whose body is a block sequence"),
        ("revert/flow-uses-checked-out", "flow-uses", {attack: head + (
            "      - uses: actions/checkout@v4\n        with:\n"
            "          repository: someorg/py312-action\n          path: gen\n"
            "      - {uses: ./gen}\n")},
         2, "attack.yml:11: a flow mapping with the key uses"),
        ("revert/flow-uses-missing-target", "flow-uses",
         {attack: head + "      - {uses: ./absent}\n"},
         2, "attack.yml:7: a flow mapping with the key uses"),
        ("revert/with-child-sibling-pin", "with-child", {attack: head + (
            "      - with:\n        python-version: '3.14'\n        uses: actions/setup-python@v5\n")},
         1, "attack.yml:9: a step that uses actions/setup-python sets no python-version input"),
        ("revert/extension-case-upper-yml", "extension-case",
         {WORKFLOWS_REL + "/x.YML": head + anchored},
         2, "x.YML:7: a uses: line that is not one plain or quoted literal"),
        ("revert/extension-case-mixed-yaml", "extension-case",
         {WORKFLOWS_REL + "/x.Yaml": head + anchored},
         2, "x.Yaml:7: a uses: line that is not one plain or quoted literal"),
        ("revert/extension-case-action-file", "extension-case",
         {"tools/x/Action.YML": "runs:\n  using: composite\n  steps:\n" + anchored},
         2, "tools/x/Action.YML:4: a uses: line that is not one plain or quoted literal")):
        exercised.add(rule)
        root = _fixture(base, files=files)
        code, lines = evaluate(root)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.RULES = RULES - {rule}
        check(check_id, (code, marker is None or _has(lines, marker), module.evaluate(root)[0]),
              (want, True, 1 if want == 0 else 0))
    check("revert/every-rule-exercised", exercised == RULES, True)


# The gates manifest whose python-floor row describes, in its residue, the trees this gate skips: the one
# phrase "outside the excluded trees (A, B and C)" must name exactly EXCLUDED_TREES (the two once drifted).
GATES_MANIFEST_REL = ".aiqt/core/gates/manifest.toml"
GATE_SCRIPT_REL = "tools/check_python_floor.py"
EXCLUDED_PHRASE_RE = re.compile(r"outside the excluded trees \(([^()]*)\)")
# Every introduction of a parenthesised excluded-trees list, parsed by EXCLUDED_PHRASE_RE or not (nested
# parentheses, odd spacing or capitals), so a second malformed occurrence counts toward "exactly once".
EXCLUDED_PHRASE_START_RE = re.compile(r"outside\s+the\s+excluded\s+trees\s*\(", re.IGNORECASE)
# The one list grammar: "A", "A and B" or "A, B and C" (more names add ", N" before " and "), a single
# space after each comma and around "and", no comma before "and", and nothing else inside the parentheses.
EXCLUDED_LIST_RE = re.compile(r"[^\s,]+(?:(?:, [^\s,]+)* and [^\s,]+)?")


def _gate_residue(root):
    """The residue of the one GATES_MANIFEST_REL gate row whose script is this gate, or CannotEvaluate."""
    try:
        data = tomllib.loads(_read_text(root / GATES_MANIFEST_REL))
    except (tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        raise CannotEvaluate("{}: does not parse: {}".format(GATES_MANIFEST_REL, exc))
    gates = data.get("gate")
    rows = [row for row in gates if isinstance(row, dict) and row.get("script") == GATE_SCRIPT_REL] \
        if isinstance(gates, list) else []
    if len(rows) != 1 or not isinstance(rows[0].get("residue"), str):
        raise CannotEvaluate("{}: want one gate row for {} with a string residue, found {}".format(
            GATES_MANIFEST_REL, GATE_SCRIPT_REL, len(rows)))
    return rows[0]["residue"]


def _described_list(residue):
    """The text inside the residue's one excluded-trees phrase, or None when the residue introduces that
    phrase (EXCLUDED_PHRASE_START_RE) other than once or its one introduction does not parse."""
    found = EXCLUDED_PHRASE_RE.findall(residue)
    if len(found) != 1 or len(EXCLUDED_PHRASE_START_RE.findall(residue)) != 1:
        return None
    return found[0]


def _list_items(listed):
    """The names a list in EXCLUDED_LIST_RE's grammar holds, sorted, or None when listed is not in it."""
    if not EXCLUDED_LIST_RE.fullmatch(listed):
        return None
    return sorted(re.split(r", | and ", listed))


def _described_trees(residue):
    """The trees the residue's one excluded-trees phrase names ("A", "A and B" or "A, B and C"), sorted,
    or None when the residue introduces that phrase other than once or lists them in another form."""
    listed = _described_list(residue)
    return None if listed is None else _list_items(listed)


def _excluded_trees_phrase(trees):
    """The excluded-trees phrase naming trees, in the residue's list form; CannotEvaluate when trees is
    empty (so a one-tree EXCLUDED_TREES, which leaves nothing to name once its tree is dropped, refuses)."""
    names = list(trees)
    if not names:
        raise CannotEvaluate("the excluded-trees phrase needs at least one tree: the dropped-tree rows need "
                             "EXCLUDED_TREES to name two or more, found {}".format(len(EXCLUDED_TREES)))
    listed = names[0] if len(names) < 2 else "{} and {}".format(", ".join(names[:-1]), names[-1])
    return "outside the excluded trees ({})".format(listed)


def excluded_trees_drift(residue, trees):
    """Findings when the residue's excluded-trees phrase names other trees than trees (EXCLUDED_TREES).
    Every introduction of the phrase counts, parsed or not, so a second malformed one is refused. A list
    outside EXCLUDED_LIST_RE's grammar ("A", "A and B" or "A, B and C", single spaces: so not all commas,
    not "A and B and C", no Oxford comma, no "or") is refused as a list form not understood. Limit: only
    the one parenthesised phrase is read; a second list of trees worded another way elsewhere in the
    residue is not found and not checked."""
    listed = _described_list(residue)
    if listed is None:
        return ["{}: the {} residue does not hold the phrase 'outside the excluded trees (...)' exactly "
                "once".format(GATES_MANIFEST_REL, GATE_SCRIPT_REL)]
    described = _list_items(listed)
    if described is None:
        return ["{}: the {} residue lists the excluded trees as ({}), a list form this check does not "
                "understand; write 'A', 'A and B' or 'A, B and C'".format(
                    GATES_MANIFEST_REL, GATE_SCRIPT_REL, listed)]
    if described != sorted(trees):
        return ["{}: the {} residue names the excluded trees {}, but EXCLUDED_TREES is {}".format(
            GATES_MANIFEST_REL, GATE_SCRIPT_REL, described, sorted(trees))]
    return []


def _description_cases():
    """The python-floor gate row's description of the skipped trees agrees with EXCLUDED_TREES, and the
    comparison is red, on fixture text rather than the live description, when one tree is dropped from
    either side or renamed in the description."""
    residue = _gate_residue(ROOT)
    check("description/excluded-trees-match-gate-row", excluded_trees_drift(residue, EXCLUDED_TREES), [])
    check("description/parser-list-forms",
          [_described_trees("x " + _excluded_trees_phrase(trees) + " y")
           for trees in (("a/",), ("b/", "a/"), ("c/", "a/", "b/"))],
          [["a/"], ["a/", "b/"], ["a/", "b/", "c/"]])
    fixture = "x " + _excluded_trees_phrase(EXCLUDED_TREES) + " y"
    dropped_description = []
    dropped_trees = []
    renamed_description = []
    for tree in EXCLUDED_TREES:
        rest = tuple(item for item in EXCLUDED_TREES if item != tree)
        shortened = "x " + _excluded_trees_phrase(rest) + " y"
        dropped_description.append(bool(excluded_trees_drift(shortened, EXCLUDED_TREES)))
        dropped_trees.append(bool(excluded_trees_drift(fixture, rest)))
        renamed = tuple(item.rstrip("/") + "s/" if item == tree else item for item in EXCLUDED_TREES)
        renamed_description.append(bool(excluded_trees_drift(
            "x " + _excluded_trees_phrase(renamed) + " y", EXCLUDED_TREES)))
    check("description/tree-dropped-from-description-red", dropped_description,
          [True] * len(EXCLUDED_TREES))
    check("description/tree-dropped-from-excluded-trees-red", dropped_trees, [True] * len(EXCLUDED_TREES))
    check("description/tree-renamed-same-count-red", renamed_description, [True] * len(EXCLUDED_TREES))
    check("description/phrase-absent-or-repeated-red",
          [bool(excluded_trees_drift(text, EXCLUDED_TREES)) for text in (
              "no phrase", 2 * (_excluded_trees_phrase(EXCLUDED_TREES) + ". "))], [True, True])
    check("description/list-form-not-understood-red",
          [any("list form this check does not understand" in finding
               for finding in excluded_trees_drift("x outside the excluded trees ({}) y".format(listed),
                                                   ("a/", "b/", "c/")))
           for listed in ("a/, b/, and c/", "a/, b/ or c/", "a/ or b/ or c/", "a/, b/, c/",
                          "a/ and b/ and c/")], [True, True, True, True, True])
    check("description/phrase-repeated-malformed-red",
          [bool(excluded_trees_drift(fixture + " " + second, EXCLUDED_TREES)) for second in (
              "outside the excluded trees (wrong/(nested)/)", "outside the excluded trees  (x/)",
              "Outside the excluded trees (x/)")], [True, True, True])
    check("description/tree-named-twice-red", bool(excluded_trees_drift(
        "x " + _excluded_trees_phrase((EXCLUDED_TREES[0],) + EXCLUDED_TREES) + " y", EXCLUDED_TREES)), True)
    check("description/trailing-slash-dropped-red", bool(excluded_trees_drift(
        "x " + _excluded_trees_phrase(tuple(tree.rstrip("/") for tree in EXCLUDED_TREES)) + " y",
        EXCLUDED_TREES)), True)
    check("description/list-grammar-literal-forms",
          [_described_trees("x outside the excluded trees ({}) y".format(listed)) for listed in (
              "a/", "a/ and b/", "b/, c/ and a/", "a/, b/, c/ and d/", "a/, b/, c/", "a/ and b/ and c/",
              "a/, b/ and c/ and d/", "a/,b/ and c/", "a/, b/  and c/", "a/\tand b/", " a/ and b/",
              "a/ and b/ ", "a/ b/", "")],
          [["a/"], ["a/", "b/"], ["a/", "b/", "c/"], ["a/", "b/", "c/", "d/"]] + [None] * 10)
    try:
        empty_phrase = _excluded_trees_phrase(())
    except Exception as exc:  # the row names what an empty list raises; only CannotEvaluate is clean
        empty_phrase = type(exc).__name__
    check("description/empty-tree-list-refused", empty_phrase, "CannotEvaluate")


def _expected_check_ids():
    try:
        manifest = tomllib.loads(_read_text(CHECKS_MANIFEST))
    except (CannotEvaluate, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        print("SELF-TEST HARNESS ERROR: cannot read {}: {}".format(CHECKS_MANIFEST, exc),
              file=sys.stderr)
        return None
    for row in manifest.get("suite", []):
        if isinstance(row, dict) and row.get("id") == SUITE_ID:
            ids = row.get("expected-check-ids")
            if isinstance(ids, list) and all(isinstance(item, str) for item in ids) \
                    and len(set(ids)) == len(ids):
                return set(ids)
            break
    print("SELF-TEST HARNESS ERROR: missing or malformed suite {!r} in {}".format(
        SUITE_ID, CHECKS_MANIFEST), file=sys.stderr)
    return None


def self_test(report_path=None):
    if report_path is not None:
        # The execution report is finalized at interpreter exit, after this run's cleanup
        # (tools/_selftest_exit_report.py); nothing writes it in band. Imported only here: the
        # red-on-revert legs run a copy of this gate in a fixture root that does not carry it.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import _selftest_exit_report
        _selftest_exit_report.arm(report_path, SUITE_ID, EXECUTED)
    try:
        with tempfile.TemporaryDirectory(prefix="python-floor-selftest-") as raw:
            _self_test_cases(Path(raw))
    except (CannotEvaluate, OSError) as exc:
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
    print("SELF-TEST PASS: {} unique checks executed (each leg red on its fixture and green with its "
          "check removed); execution set reconciled against tools/selftest_checks.toml".format(
              len(EXECUTED)))
    return 0


def main(argv):
    if not argv:
        code, lines = evaluate(ROOT)
        for line in lines:
            print(line, file=sys.stderr if code == 2 else sys.stdout)
        return code
    rest = argv[1:] if argv[0] == "--self-test" else list(argv)
    report_path = None
    if len(rest) == 2 and rest[0] == "--execution-report" and os.path.isabs(rest[1]):
        report_path, rest = rest[1], []
    if rest or (argv[0] != "--self-test" and report_path is None):
        print("usage: check_python_floor.py [--self-test] [--execution-report ABS_PATH] "
              "(the report path must be absolute)", file=sys.stderr)
        return 2
    return self_test(report_path)


if __name__ == "__main__":
    _code = main(sys.argv[1:])
    _finalizer = sys.modules.get("_selftest_exit_report")
    (sys.exit if _finalizer is None else _finalizer.exit_with)(_code)
