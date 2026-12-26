#!/usr/bin/env python3
"""aiqt_core.py: the always-on core of the aiqt plugin for Claude Code.

Source of plugin/aiqt/hooks/scripts/aiqt_core.py, which tools/gen_hooks.py copies with LF line ends; edit this
file and regenerate. plugin/aiqt/hooks/hooks.json runs it as python3 -I <this script> session|subagent <sha256>
at SessionStart (no matcher: startup, resume, clear, compact and fork) and at SubagentStart.

What it does: it reads ONE file,
hooks/core/aiqt-core.md beside it (at most MAX_BYTES plus one byte), checks that file's sha256 against the digest
hooks.json passes it, and prints one JSON object whose hookSpecificOutput.additionalContext is the text plus the
end line AIQT-CORE-END 1/1 sha256:<digest>. It writes no file, starts no process, makes no network call and
reads no project file. It never reads standard input: the event comes from its first argument, so the event
JSON Claude Code writes there is not needed, and a sender that never closes it cannot hold the script. It never denies or blocks anything: it prints no decision, permissionDecision, continue
or stopReason key, and it exits 0, 1 when it cannot write its output, or 2 below the Python floor. Neither
event can be blocked (the Claude Code hooks reference: "SubagentStart hooks can't block subagent creation";
its exit code table says of exit 2 on SessionStart and on SubagentStart that it cannot block and "Shows stderr
to user only"; that the person sees it was not tested).

Failures are reported, never skipped silently: a missing, unreadable, non-regular, over-long, altered (sha256
not the one hooks.json carries) or non-UTF-8 core file, bad arguments, or any other error prints a
systemMessage for the person ("AIQT core NOT loaded: ...") and a one-line additionalContext for the session,
and an altered text is never injected. A failure to write the output goes to standard error, where that can
be written, and the script then ends at once with exit 1, so that the interpreter's own final flush of the
unwritten output cannot change the exit code.

What the digest check cannot see: someone who changes aiqt-core.md and the digest in hooks.json together. The
check catches a change to the text alone (a hand edit, a damaged copy); it is no defence against a person who
can write both files, and nothing in this script can be.

A resumed or forked session keeps the copy injected at its start; the hook fires again with source resume or
fork. Measured with this plugin in what Claude Code 2.1.355 sends: one copy in each request after a resume, a
fork, /clear and a compaction, also when /compact is the first input after a resume or a fork (at least three
runs each), and in a general-purpose subagent's own request; and, in one run, the old and the new text after a
resume with changed text. Automatic compaction and a signed-in session were not measured. That the client
compares the text is inferred. Measured live with a test plugin on the same version, one run per case: a
plugin's SubagentStart text reached a general-purpose, an Explore and a plugin-defined subagent. Other versions
and other subagent kinds were not measured.

Limits. Below the pack's Python floor (3.14) the guard that opens the script writes a refusal naming the
version it needs to standard error and exits 2: the core is then not loaded, and nothing is held. With no
python3 on PATH nothing of this script starts, so it can say nothing: the hook fails to start and the core
is not loaded; what the person sees then was not observed. The script does not read its standard input, so a
sender that writes more than the pipe holds (over 65536 bytes, measured) meets a pipe closed when the script
ends; how Claude Code reacts to that is not known, and the event it sends is far smaller (inferred from the
documented keys, not measured).
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: aiqt_core.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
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

CORE_PARTS = ("core", "aiqt-core.md")
MAX_CHARS = 8000
MAX_BYTES = 4 * MAX_CHARS
EVENTS = {"session": "SessionStart", "subagent": "SubagentStart"}
END = "AIQT-CORE-END 1/1 sha256:{}"
DIGEST_RE = re.compile(r"[0-9a-f]{64}")


def load(path, want):
    """(text with its end line, None) or (None, the reason it cannot be injected)."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    except FileNotFoundError:
        return None, "the core file is missing"
    except OSError as exc:
        return None, "the core file cannot be read ({})".format(type(exc).__name__)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None, "the core file is not a regular file"
        with os.fdopen(fd, "rb", closefd=False) as fh:
            blob = fh.read(MAX_BYTES + 1)
    except OSError as exc:
        return None, "the core file cannot be read ({})".format(type(exc).__name__)
    finally:
        os.close(fd)
    if len(blob) > MAX_BYTES:
        return None, "the core file is over {} bytes".format(MAX_BYTES)
    digest = hashlib.sha256(blob).hexdigest()
    if digest != want:
        return None, "the core file and the digest hooks.json passes do not match (file sha256 {})".format(digest)
    try:
        text = blob.decode("utf-8")
    except UnicodeDecodeError:
        return None, "the core file is not UTF-8"
    if len(text) + len(END.format(digest)) > MAX_CHARS:
        return None, "the core text is over {} characters".format(MAX_CHARS)
    return text + END.format(digest), None


def main(argv):
    mode = argv[1] if len(argv) > 1 else ""
    event = EVENTS.get(mode, "SessionStart")
    try:
        if len(argv) != 3 or mode not in EVENTS or not DIGEST_RE.fullmatch(argv[2]):
            raise ValueError("bad arguments")
        path = Path(__file__).resolve().parent.parent.joinpath(*CORE_PARTS)
        text, reason = load(path, argv[2])
    except Exception as exc:  # every failure is reported below, never raised
        text, reason = None, "the core handler failed ({})".format(type(exc).__name__)
    if reason is None:
        out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}
    else:
        out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext":
               "The AIQT Guardrails core was not loaded: {}.".format(reason)},
               "systemMessage": "AIQT core NOT loaded: {}. Reinstall or update the aiqt plugin.".format(reason)}
    try:
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()
    except Exception as exc:
        try:
            sys.stderr.write("AIQT core NOT loaded: output failed ({})\n".format(type(exc).__name__))
            sys.stderr.flush()
        except Exception:
            pass
        # The unwritten output is still buffered, and the interpreter would try it again at its own end and then
        # exit 120: end here, at once, with the documented 1.
        os._exit(1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
