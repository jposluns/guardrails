#!/usr/bin/env python3
"""The repository-owned merge entry point (merge-pr): land ONE pull request, by squash only, onto the
commit the caller checked; the one exception is THE RELEASE-CUT MERGE-COMMIT MODE below.

  merge_pr.py --pr N --head SHA --base main --method squash --expect-base SHA (--train | --not-train)
              [--require-status CONTEXT] [--repair-red-main]
  merge_pr.py --pr N --head SHA --base main --method merge --release-cut-tag vX.Y.Z --expect-base SHA
              (--train | --not-train) [--require-status CONTEXT]
  merge_pr.py --self-test [--execution-report ABS_PATH]
  any other argument list is refused (exit 2) before any read

Exit: 0 merged, every landing property below confirmed after the merge, main's push run for it green, and
main's tip, read after that run, containing the landing commit;
1 refused (a method other than squash, or other than merge in the release-cut mode, a base other than
main, squash disabled on the hosting service (merge commits disabled, in that mode), a
pull request that is not the one named, the RELEASING.md step 6a attestation pull request outside that mode
and any other pull request in it, a release tag that is lightweight or does not peel to the base, in that
mode also --not-train and a head commit whose message holds an AI attribution line or whose author or
committer is not the maintainer identity, a base commit
other than --expect-base, an empty pull request body, a pull request title, body or squash message holding
an AI attribution line, a red gate or an API rejection, and with
--repair-red-main also --not-train, a green main, a train tree with a failed Quality run or no successful
one, or a main tip other than the checked base commit, a red main being no refusal in that mode only;
nothing was merged), or merged but the post-merge check found a landing property that does not hold,
main red, or main's tip no longer containing the landing (one RESULT line per property that fails); 2
cannot evaluate (a usage error, settings or state that cannot be read or are malformed, an identity
mismatch, an interruption or unexpected error before the request; nothing was merged), or an UNKNOWN
merge outcome (the request was sent and its result could not be read, or an interruption or unexpected
error ended the run once it was sent), or merged with main's push run for it, or main's tip, not evaluable.

THE LANDING PROPERTIES. What this tool claims about a landing, each checked before the request where it
can be and after it always (the self-test drives a refusal row and its flip for each):
  head     before: the pull request read names --head, and the head commit read is that commit;
           the request pins it (sha). After: the pull request reads back merged at --head.
  base     before: --base is main (tools/ci-status.sh --main-health reads only main), the pull request
           targets it, and the compare read's base commit is --expect-base. After: the pull request
           reads back with base main.
  parent   before: the head is up to date with --expect-base (behind_by 0, that commit the merge base).
           After: the landing commit has exactly one parent, and it is --expect-base (a moved parent is
           reported on its own line; whether the tree is the checked one is judged apart, below).
  tree     before: the head commit's tree is read and recorded. After: the landing commit's tree is it.
  message  before: the squash title is the pull request title and number, "TITLE (#N)", and the squash
           message its body (CRLF line ends as LF, trailing white space dropped; an empty body is refused),
           both the same in the read before the gates and the read after them, and none of the title, the
           body and the composed message holding an AI attribution line (THE AI ATTRIBUTION REFUSAL); the
           request sends them as commit_title and commit_message. After: the landing commit's message is
           "TITLE (#N)", a blank
           line and that body (trailing line feeds ignored).
  method   before: an explicit --method squash, squash allowed by the settings, asserted again
           immediately before the request. After: the landing commit is a new commit (not the head) with
           one parent, the head's tree and the fixed message; a merge commit or a fast-forward does not
           produce that, and a rebase produces it only when the head's single commit already carried that
           exact message (the hosting service's own record of the method is not read).
  on main  after: main's push run for the landing commit is green (tools/ci-status.sh --main-health
           --merge-commit), and then main's tip, read fresh (GET git/ref/heads/main), contains the
           landing commit (the compare read LANDING...TIP has behind_by 0 and the landing as its merge
           base); a green run alone is history and does not show that main still holds the landing.

THE ATTESTATION PULL REQUEST. RELEASING.md step 6a lands the commit check_release_build.py --post-tag
certified, unchanged, with the tagged commit as its parent; a squash writes a new commit instead. So the
step 6a pull request, the one that appends a [[release]] row to .aiqt/core/releases.toml (any pull request
whose compare read lists that path, as filename or previous_filename, is treated as it), is refused (exit
1, the message points to RELEASING.md step 6a) on every path but the release-cut mode; a compare read
whose file list is missing, malformed or 300 or more entries long is cannot-evaluate (exit 2; the hosting
service lists at most 300 files, so the path could be hidden).

THE RELEASE-CUT MERGE-COMMIT MODE (--release-cut-tag vX.Y.Z with --method merge). RELEASING.md step 6a
requires the commit check_release_build.py --post-tag certified to land unchanged, with the tagged commit
as its parent (no squash or rebase), so that one landing is a merge commit while every other pull request
lands by squash (RELEASING.md, the merge route before step 1). The mode lands that one attestation pull
request as a merge commit whose first parent is the tagged commit and whose second parent is the certified
commit, and refuses every other pull request. It lands only when all of these hold, each checked in both
reads before the request (a change between them is a refusal):
  method   --method merge (squash or rebase with the option is refused, exit 1, before any read, and so
           are --repair-red-main and --not-train: the head CI gate needs a green Quality run on the head,
           and Quality runs its heavy jobs, which its aggregate requires, only on a merge-train-* head
           branch of this repository, so --train is required and its check of step (2) applies); the
           settings allow merge commits (allow_merge_commit true; false is refused, exit 1); the final
           assertion before the request is merge;
  tag      the tag ref refs/tags/vX.Y.Z (GET git/ref/tags/vX.Y.Z) names an annotated tag object (a
           lightweight tag is refused), that object (GET git/tags/OID) names the tag vX.Y.Z and a
           commit, and that commit is --expect-base, which the compare read already requires to be
           main's commit the head is up to date with (another commit is refused, a missing or malformed
           read cannot-evaluate);
  change   the compare read lists .aiqt/core/releases.toml, and every entry is a modification of one of
           the four files step 6a commits (releases.toml, .aiqt/manifest.toml, .aiqt/release/root.txt,
           .aiqt/release/announce-snippet.txt) with no previous_filename; any other path, an added,
           removed or renamed entry, or a list without releases.toml is refused;
  head     the head is exactly one commit ahead of main (ahead_by 1), and the head commit read names
           exactly one parent, --expect-base (the tagged commit);
  identity the head commit itself lands on main as the merge's second parent, so its own record must
           pass what the pull request text passes: its message (the head commit read's commit.message),
           read line by line with the same predicate (THE AI ATTRIBUTION REFUSAL), holds no AI attribution
           line, and its author and its committer (commit.author and commit.committer, name and email)
           are each exactly the maintainer identity, MAINTAINER_NAME and MAINTAINER_EMAIL below, which
           CLAUDE.md names for every commit ("Commits are authored `NAME <EMAIL>`, with NO AI author,
           committer, or co-author trailer"; the commit-identity rule,
           .aiqt/core/rules/integ-commit-identity.md, requires the human maintainer's own identity as
           author and no AI as author, committer or co-author). Another name or email, an AI identity
           included, is refused (exit 1); a missing or malformed message, author or committer is
           cannot-evaluate (exit 2). The match is exact (case and spacing included), never a pattern;
  after    the landing commit has exactly two parents, the checked base first and the head second (one
           parent, or the head itself, is NOT A MERGE COMMIT; another first parent a MOVED BASE; another
           second parent MERGED ANOTHER COMMIT), the head's tree, and the pull request title and body as
           its message (the request sends them as commit_title and commit_message), each reported on its
           own RESULT line.
The rest of the normal path applies unchanged: the binding and the origin read; the pull request read
(open, not a draft, the named number, head and base, a head branch of this repository, the --train check);
the composed title and message, the empty-body refusal and THE AI ATTRIBUTION REFUSAL on the pull request
title, body and composed message; the compare's behind_by 0, merge base and --expect-base; the head
commit's tree; the gates of step (4) (main green, the head CI gate, --require-status when given); the
fresh reads of step (5) with their refusal of a changed title, body, base, tree or tag; the one request
pinned to the head; and every post-merge read: the pull request read back, the tree, the message, main's
push run and main's tip containing the landing. What the mode replaces: the method and the setting
(merge, allow_merge_commit, in place of squash, allow_squash_merge), the attestation pull request refusal
(in place of it, the change, head and identity conditions above) and the one-parent landing shape (in
place of it, the two-parent shape above). Neither path reads the landing commit's own author or
committer, which the hosting service writes for the merge or squash it makes. The mode is printed as a
MODE line after the BOUNDARY line and noted on the MERGED line. Whether check_release_build.py --post-tag
and the release-delta gate passed on the head is the caller's step (RELEASING.md step 6a); this tool does
not run them, and it does not read releases.toml, so it does not tie the tag it is given to the appended
row's tag (post-tag checks that row against its own tag ref).

THE AI ATTRIBUTION REFUSAL (the commit-identity rule; the maintainer's decision of 2026-11-26: leave the
history on main as it is, enforce from now on). A squash writes the pull request title and body into the
landing commit message, so before any write, in each read of step (2) (before the gates and again in the
fresh read after them), the pull request title, its body and the composed squash message are each read
line by line, and a pull request where any of them holds an AI attribution line is refused (exit 1,
nothing merged): a line that starts "Generated with" (or "Generated by") whose generator, the token after
the phrase and any marks, straight, typographic, angle and other listed quotes, dashes, a robot face or
sparkles emoji, a Markdown image, an HTML tag with or without attributes, underscore emphasis or articles,
past any vendor and product words (GitHub, Google, Microsoft, Azure, Amazon, AWS, Bedrock, Vertex, Cursor,
Office, 365, VS Code, Visual Studio, AI), is an AI tool: it starts with an AI name, or after a vendor word
with its product Q, CodeWhisperer, Bard or Duet ("Generated with GitHub Copilot", "Generated with Microsoft
365 Copilot", "Generated with _Claude Code_", "Generated with Amazon Q"), or it is a web address or dotted
name whose part before the first slash holds an AI name ("Generated with
<https://claude.com/claude-code>", "Generated with https://chat.openai.com", "Generated with
chat.openai.com"), and one exception set, the same at every site that reads an AI name or product, does
not except it. After a vendor word an HTML tag named by an AI name or a product is no mark, so "Generated
with Amazon <Q>" is refused. The exceptions: a snake_case name (claude_rules); Q joined by &, a hyphen, #,
a slash or + to a word that is no product (Google Q&A, Azure Q#; not Amazon Q/CodeWhisperer or Amazon
Q&Bard); a name within one directory or one base-name part of a file name or path with a listed extension,
read past underscore emphasis, or of a dot directory path ending in its slash (CLAUDE.md, codex.py,
copilot-instructions.md, claude/rules.md, CLAUDE.md.in, config.gemini.yaml, Amazon Q.py, .claude/,
backquoted or not; not a bare AI name before txt or lua, such as copilot.lua or _copilot.lua_, not a GPT
model name before an extension, not a name with an empty dot part, and not .claude/Claude or
.claude/agents/reviewer); or a name ending its token and followed, past closing Markdown marks, by the word
adapter, template, config, configuration, generator, renderer, instructions or settings, directly or after
a list of further AI names, products and vendor words ("the Claude, Gemini and Cursor adapters", "Google
_Bard_ adapters"), whose first item holds no vendor word (Anthropic and OpenAI included, since one there
can be the name's own vendor: "GitHub Copilot and VS Code settings" is refused) and, when it is the one
item, is joined without a comma ("ChatGPT, OpenAI templates" is refused). Such an excepted generator names
a file, script or part of the project and lands unless the rest of the line holds an AI name, or a product
after any of those vendor words (read with the whole token holding it, so "tools/Google-Bard.txt" is a
path), that the same exceptions do not except ("Generated with CLAUDE.md and Claude Code", "Generated with
CLAUDE.md and Azure Q" and "Generated with claude_rules and Claude Code" are refused); that read costs time
linear in the line's length; a co-author trailer, in every
spelling of its name the commit-identity hook reads (Co-Authored-By, Co-authored by, Coauthored-by and the
like, with or without the colon), whose value names an AI outside its <...> parts or in them (an AI local
part, the GitHub bot noreply address with an AI name such as claude[bot]@users.noreply.github.com, a
domain naming an AI vendor; a bot address naming no AI is read as any other address, as the hook reads
it), the value read both to its line's end and as the hook reads it, so a trailer name that ends its line
takes its value from the next line holding more than white space and a colon (parity with the hook's
reading, wider than git's fold: git reads a folded trailer only where the colon ends the name's line and
the very next line starts with white space, and reads none after a blank line, an unindented value line
or a colon on the next line, which are refused here all the same), named at the trailer-name line, and
every line that starts, after the marks below, with a trailer the hook refuses is refused, while a human
co-author whose name and address name no AI lands, prose naming an AI on the line after it included; and
the robot-emoji (or :robot: shortcode) "Generated with" line. A line ends only at a line feed, where git
ends one, so a line or paragraph separator, a form feed, a vertical tab or the like is inside the line,
and the text after each such character is read too. The refusal names each such line once, by its field
and one-based line position (a title or body line is not named again as a squash message line; at most
five, then a count), and never echoes a line. A line is read from its first character after leading
white space, Markdown quote, list, heading, emphasis, strikethrough and table marks, ordered-list numbers,
task-list boxes, a link's opening bracket and HTML tags with or without attributes (self-closing ones such
as <br/> and <br / >, a hyphenated name such as <my-el/> and white space after the opening bracket
included) or comment openers, so a form quoted as code (in backquotes within the line) or standing later
in a sentence is prose and lands. The predicate is tools/check_msg_leaks.py's ai_attribution_lines,
imported, not copied, the one the pull-request check runs on the title and body, so the two cannot
disagree; an import of it that fails runs nothing (cannot evaluate, exit 2, no traceback). Its names,
over-reads and limits are stated there (another wording, a name or product word outside its lists, a
"Generated with/by" line whose AI name stands after a generator that is no AI name or whose generator is
excepted with nothing unexcepted later (a project-part word, a snake_case name, Q joined by a hyphen), a web
address whose host has no label naming an AI, a form later
in a line, a trailer whose value starts on its own line and goes on to the next (which the hook does not
refuse either), any other form split across lines, a zero-width or look-alike character are not read; a
line starting with a trailer-name spelling, colon or not, that names an AI, a trailer name ending its line
whose next line holding more than white space names an AI, a "Generated with/by" line whose first word is
an AI name used as a noun (the Claude prompt included) or starting a file name with an unlisted extension,
a bare AI name before txt or lua, an AI-named directory with no leading dot and no file, a dot directory
path without its closing slash, a vendor product joined by a hyphen (Google Bard-era), an AI name followed
by a vendor word or by one further name and a comma before a project word (Claude and AWS Bedrock
settings), an HTML tag named by a product after a vendor word, an excepted file followed later in its line by an AI name or product
the exceptions do not except, a form inside a fenced code block, since git can still read a fenced trailer as a real trailer of the squash
message, a form quoted with an HTML tag such as <code>, a robot-face "Generated with/by" line whatever it
names, and a person's trailer at an AI vendor's domain, are refused).
This tool cannot refuse a merge made outside it, and the commit messages already on main are not read.

THE BINDING. Every read and the one action are bound to one validated target, fixed before the first
read and never re-derived: the repository is the one this checkout's origin remote names (read with
`git remote get-url --all origin` in the checkout this file lives in, accepted only as
https://github.com/OWNER/REPO, ssh://git@github.com/OWNER/REPO or git@github.com:OWNER/REPO, each
optionally ending in .git, the same forms tools/ci-status.sh accepts; an absent, unreadable, repeated or
other origin is cannot-evaluate); the API host is github.com, passed to every `gh api` call as
--hostname, so GH_HOST and gh's configured default host select nothing; every endpoint spells the
validated OWNER/REPO, so GH_REPO and gh's {owner}/{repo} placeholders select nothing; tools/ci-status.sh,
whose reads decide the gates, is bound to the same target: it is started with --api-host github.com
(which makes it pass --hostname github.com to every gh api call it makes) in an environment built from
this process's with GH_HOST set to github.com, GH_REPO removed and CI_STATUS_REPO set to the validated
OWNER/REPO (ci-status.sh exits 2 unless its own origin names exactly that); a repository this tool did
not validate starts no gate (cannot evaluate), and a ci-status.sh that does not accept --api-host exits
2, a cannot-evaluate, never an unbound read; the pull request
number, the base branch, the full head commit id and the full expected base commit id are the caller's,
validated as they are consumed (--pr decimal with no leading zero, --head and --expect-base 40 or 64
lowercase hex, --base a plain branch name and then only main, refused otherwise with exit 1). Exactly
one of --train and --not-train is required, so train eligibility is never left out by omission. The
repository read must return that OWNER/REPO as its full_name, and the pull request read that number,
that base branch of that repository, that head commit and a head branch of that same repository; any
other value is a refusal or a cannot-evaluate, never a substitution.

THE POLICY (evaluate_policy, the table the self-test drives). The requested method is judged first,
before any read: only an explicit --method squash is accepted; merge and rebase are refused (exit 1)
whatever the hosting settings say; a missing, repeated or unknown method is a usage refusal (exit 2).
Then the repository read (GET repos/OWNER/REPO) must carry allow_squash_merge, allow_merge_commit and
allow_rebase_merge, each a JSON boolean (a missing field, null, a string, a number or a malformed
response is cannot-evaluate, never a default). Squash disabled: refused (exit 1). Squash enabled and
merge commits or rebase merges enabled too: a WARNING names the repository and each extra method,
states that those methods stay available outside this tool and recommends disabling them in the
repository settings; the settings then let the run go on to its remaining checks, and it sends the squash
request only if every check before the request passes (a WARNING is not a landing). The post-merge checks
run after the landing: their failure is exit 1 or 2 after a merge (see Exit above), so only exit 0
confirms a landing that satisfies them all, and a nonzero exit does not show that nothing landed.
Nothing here changes a hosting setting.

THE SEQUENCE. Before any read the argument list is validated: the method and the base (a missing,
unknown or malformed value is a usage refusal, exit 2; merge, rebase and a base other than main are
refused, exit 1); exactly one of --train and --not-train (neither or both given is a usage refusal,
exit 2); and --repair-red-main or --release-cut-tag with --not-train (refused, exit 1). (1) Bind the target
and read the settings; (2) read the pull request and require it open, not a draft, not merged, at the
named head and base, its head branch in this repository (with --train, also a merge-train-* head branch
carrying the merge-train label), compose the squash title and message from it and refuse an AI
attribution line in the title, the body or that message (THE AI ATTRIBUTION REFUSAL); (3) require the head
to be up to date with the base (the compare read's behind_by is 0, its base_commit and merge_base_commit
the same full commit id, and that id --expect-base, recorded as the checked base commit), require the
compare's file list not to name the attestation path, and read the head commit's tree; (4) run the
existing gates in this checkout, in this order:
`tools/ci-status.sh --main-health` (main must be green; only THE RED-MAIN REPAIR MODE below requires it
red instead, refuses a green main and prints a NOTE line after the gate's own MAIN IS RED output), then
`tools/ci-status.sh HEAD --require-base BASE`, plus `--pr N --require-status CONTEXT` when
--require-status is given (its MERGE-SHA line must name the head), then, in the repair mode only,
`tools/ci-status.sh --match-tree --head HEAD` (exit 0 with its COMMIT line naming the head); (5) read the
settings, the pull request, the compare and the head commit again and require the same decision, the
same head, base commit, tree, title and body: a change is a refusal that asks for fresh checks, never an
authorization carried over; then, in the repair mode only, read main's tip (GET git/ref/heads/main) and
require it to be the checked base commit (another tip is a refusal, an unreadable one cannot-evaluate);
(6) assert the method is squash and send
exactly one PUT repos/OWNER/REPO/pulls/N/merge with {"merge_method": "squash", "sha": HEAD,
"commit_title": TITLE, "commit_message": BODY}, so a head that moved after the last read is rejected by
the hosting service itself; (7) require merged true and a full landing commit id, read the pull request
back and the landing commit and check every landing property above, then run `tools/ci-status.sh
--main-health --merge-commit SHA` and, when that is green, read main's tip again and require it to contain
the landing commit. The request pins only the head, so a base that advanced between the
last read and the merge is not refused by the hosting service unless its branch protection requires an
up-to-date branch; --expect-base narrows that window to the last read, and this tool detects the rest
after the landing (exit 1, the RESULT line says so) and cannot undo it. A rejection (HTTP 405, 409 or 422 with a message)
is exit 1 with no fallback to another method and no retry; any other failure after the request was sent,
an unexpected error included, is an UNKNOWN outcome (exit 2): reconcile by reading the pull request
before any further landing, never by sending the request again. An unexpected error or an interruption
(KeyboardInterrupt, SystemExit, any BaseException) before the request is cannot-evaluate (exit 2,
nothing was merged), and from the moment the request is handed to the API it is an UNKNOWN outcome (exit
2, reconcile), never a traceback; a second interruption that arrives while that line is being written can
still end the process by Python's own handling (a non-zero exit, never 0). Deferred landing (auto-merge, a merge
queue) and an administrator bypass are not offered: no option reaches them.

THE RED-MAIN REPAIR MODE (--repair-red-main, RELEASING.md's red-main repair route). Without the option
the main-health gate of step (4) refuses every landing while main is red, so the train that fixes a red
main could never land through this tool. With it, and only with it, a red main is not a refusal; the
option is the only way to land while main is red, and it lands only when all of these hold:
  train    the pull request is a merge-train pull request: --train is required (--repair-red-main with
           --not-train is refused, exit 1, before any read) and the --train check of step (2) applies,
           so the head is a merge-train-* branch of this repository carrying the merge-train label;
  red      main's newest completed push run is red: `tools/ci-status.sh --main-health` exits 1, which it
           does when the first completed Quality push run on main in its listing (the newest 500 runs)
           concluded anything but success; a newer push run still in progress neither passes nor blocks,
           and a schedule or workflow_dispatch run never decides. A green main (exit 0) is refused (exit 1,
           land through the normal path instead) and an unevaluable one (any other exit) is
           cannot-evaluate;
  green    the train's own Quality run on the exact head is green: the head gate of step (4),
           `tools/ci-status.sh HEAD --require-base BASE`, unchanged; and the train's tree has a successful
           Quality run and no failed one among the runs `tools/ci-status.sh --match-tree --head HEAD` reads:
           it must exit 0 with its COMMIT line naming the head (exit 1 is a refusal, any other exit
           cannot-evaluate). That read's window is limited: it sees the latest attempt of each run only (a
           failed attempt later re-run to success is not seen), the newest 500 runs listed only, the trees
           of the newest 20 distinct head commits of completed Quality runs only, and no schedule or
           workflow_dispatch run, so a failed run on the same tree outside that window does not refuse;
           and it refuses a green train whose successful run is listed after a run on a further head
           commit (past those 20);
  tip      the pull request's base is main's current tip: after the fresh reads of step (5), main's tip
           is read (GET git/ref/heads/main) and must be the checked base commit, which is --expect-base
           (another tip is a refusal, an unreadable one cannot-evaluate). This read narrows the window
           before the request but does not close it: the request pins only the head, as on the normal
           path, so a main that moves after this read is not prevented and is detected after the landing
           (MERGED ONTO A MOVED BASE, exit 1);
  the rest every other check and gate the normal path applies, before and after the request, applies
           unchanged (the settings, the pull request, the compare, the step 6a refusal, the message, the
           fresh reads with their refusal of a base or head tree that changed while the gates ran, the
           --require-status gate when given, the one pinned squash request and every post-merge check).
The mode is recorded in the output: a MODE line after the BOUNDARY line, a NOTE line right after the
main-health gate's echoed output when that gate exits 1 (the gate's own output is shown unchanged; its
advice to merge nothing else onto main holds for every other pull request, while this train is the
repair), and a note on the MERGED line.
The post-merge `tools/ci-status.sh --main-health --merge-commit SHA` still runs and reports: the repair
is exit 0 only when main's push run for the landing commit is green, and a repair that leaves main red is
exit 1 (RESULT: LANDED, MAIN IS RED), as on the normal path. Without the option nothing changes: the
normal path refuses a red main exactly as before, and nothing it refuses is accepted outside the
conditions above. Whether the train actually fixes what made main red is the caller's judgment; this
tool reads only that main's newest completed push run is red and that the train is green within the
windows above.

THE ENFORCEMENT BOUNDARY (printed as the BOUNDARY line of every landing run). This tool makes squash the
only method a landing THROUGH IT can use. It cannot stop anyone with write access, or other automation,
from merging by another method through the hosting service's web interface or API while the
repository settings still allow it; only those settings (squash the one allowed method) and restricting
who can merge close that, and this tool warns while they are wider. Linear-history protection alone does
not tell a squash from a rebase. Through this tool the landing commit message is the pull request's
title, number and body as read before the request; the tool cannot show that a person reviewed that
text, only that the landing carries it.

Disclosed residuals: the origin is read as git configuration resolves it (a url.<base>.insteadOf rewrite
or GIT_CONFIG_* in the environment can map it to another accepted URL, as for a fetch); gh's own
authentication decides which account acts (GH_HOST is fixed to github.com for the gate, but a token in
the environment, such as GH_TOKEN, is passed through as it is); and the gates run are this checkout's
tools/ci-status.sh, whose own header states what it reads and does not.
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: merge_pr.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import contextlib
import io
import json
import os
import re
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# The AI attribution predicate is the one the pull-request check (tools/check_msg_leaks.py) runs, imported,
# never copied, so the landing tool and that check cannot disagree on a line. An import that fails (the
# module or its own import of check_leaks absent, unreadable or broken) runs nothing: cannot evaluate (exit
# 2), named on one line, never a traceback. The handler is the canonical write-flush-exit refusal that
# tools/check_python_floor.py's fallback leg requires, so its message is a fixed literal (it does not name
# the exception's type, since a call there could raise, end the process or close the stream).
try:
    from check_msg_leaks import ai_attribution_lines  # noqa: E402
except BaseException:
    import os
    try:
        sys.stderr.write(
            "error: merge_pr.py cannot load the AI attribution predicate from tools/check_msg_leaks.py. "
            "Nothing was run (cannot evaluate).\n")
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

ROOT = Path(__file__).resolve().parents[1]
CI_STATUS_REL = "tools/ci-status.sh"
API_HOST = "github.com"
API_HEADERS = ("Accept: application/vnd.github+json", "X-GitHub-Api-Version: 2022-11-28")
READ_TIMEOUT = 60
GATE_TIMEOUT = 1800
ALLOWED_METHOD = "squash"
REFUSED_METHODS = ("merge", "rebase")
SETTINGS_FIELDS = ("allow_squash_merge", "allow_merge_commit", "allow_rebase_merge")
EXTRA_METHODS = (("allow_merge_commit", "merge commits"), ("allow_rebase_merge", "rebase merges"))
TRAIN_PREFIX = "merge-train-"
TRAIN_LABEL = "merge-train"
ALLOWED_BASE = "main"
ATTESTATION_PATH = ".aiqt/core/releases.toml"
# THE RELEASE-CUT MERGE-COMMIT MODE: the one landing by merge commit, of the step 6a attestation pull
# request only, whose change is confined to the four files RELEASING.md step 6a commits.
RELEASE_CUT_OPTION = "--release-cut-tag"
RELEASE_CUT_METHOD = "merge"
RELEASE_CUT_PATHS = (ATTESTATION_PATH, ".aiqt/manifest.toml", ".aiqt/release/root.txt",
                     ".aiqt/release/announce-snippet.txt")
# The maintainer identity every commit carries as author and committer, exactly as CLAUDE.md's Git and
# writing conventions name it ("Commits are authored `NAME <EMAIL>`, with NO AI author, committer, or
# co-author trailer"; the commit-identity rule, .aiqt/core/rules/integ-commit-identity.md). The release-cut
# mode requires it on the head commit, which lands on main unchanged; the self-test row
# cut/maintainer-identity-is-claude-md-line fails when these drift from that CLAUDE.md line.
MAINTAINER_NAME = "Jeff Posluns"
MAINTAINER_EMAIL = "jeff@posluns.ca"
MAINTAINER_SOURCE_REL = "CLAUDE.md"
COMPARE_FILE_CAP = 300
ATTRIBUTION_SHOWN = 5
REJECTED_HTTP = ("405", "409", "422")
# The gate child (tools/ci-status.sh) is bound to the same target as this tool's own reads: the option
# makes it pass --hostname API_HOST to every gh api call, GH_HOST is set to API_HOST, GH_REPO is removed
# and CI_STATUS_REPO is set to the validated OWNER/REPO, which ci-status.sh requires its own origin to equal.
GATE_HOST_OPTION = "--api-host"
GATE_ENV_REMOVED = ("GH_REPO",)
EXIT_OK, EXIT_REFUSED, EXIT_CANNOT = 0, 1, 2
BOUNDARY = ("BOUNDARY: this tool lands a pull request by squash only; it cannot stop a merge by another "
            "method made outside it (the hosting service's web interface or API) while the repository "
            "settings allow that method.")

# The character classes are spelled out, never ranges, so the match does not depend on the locale.
_ALNUM = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
OWNER_RE = re.compile("[{0}](?:[{0}-]{{0,37}}[{0}])?".format(_ALNUM))
REPO_RE = re.compile("[{0}._-]{{1,100}}".format(_ALNUM))
PR_RE = re.compile("[123456789][0123456789]{0,8}")
SHA_RE = re.compile("[0123456789abcdef]{40}|[0123456789abcdef]{64}")
BRANCH_RE = re.compile("[{0}_](?:[{0}._/-]{{0,198}}[{0}_])?".format(_ALNUM))
CONTEXT_RE = re.compile("[{0}][{0}._/:-]{{0,99}}".format(_ALNUM))
HTTP_STATUS_RE = re.compile(r"\(HTTP ([0-9]{3})\)")
ORIGIN_PREFIXES = ("https://github.com/", "ssh://git@github.com/", "git@github.com:")
VALUE_OPTIONS = ("--pr", "--head", "--base", "--method", "--expect-base", "--require-status",
                 RELEASE_CUT_OPTION)
# A release tag: v and a bare X.Y.Z, each part 0 or a number with no leading zero.
_VERSION_PART = "(?:0|[123456789][0123456789]{0,8})"
RELEASE_TAG_RE = re.compile("v" + _VERSION_PART + "[.]" + _VERSION_PART + "[.]" + _VERSION_PART)
# THE RED-MAIN REPAIR MODE: the only option under which a red main is not a refusal.
REPAIR_OPTION = "--repair-red-main"
FLAG_OPTIONS = ("--train", "--not-train", REPAIR_OPTION)
REPAIR_MODE_LINE = ("MODE: REPAIR-RED-MAIN (--repair-red-main): lands only while main's newest completed push "
                    "run is red, only a merge-train pull request whose own Quality run on this head is green and "
                    "whose tree has a successful Quality run and no failed one within the window "
                    "tools/ci-status.sh --match-tree reads (latest attempts, the newest 500 runs, the newest 20 "
                    "head commits, no schedule or workflow_dispatch run), only on main's tip as read before the "
                    "request (the request pins only the head, as on the normal path), and every other gate of the "
                    "normal path applies unchanged.")
# Printed right after the main-health gate's echoed output when that gate exits 1 in the repair mode: the
# gate's own MAIN IS RED line is shown unchanged, and this line says how it bears on this run.
REPAIR_RED_NOTE = ("NOTE: REPAIR-RED-MAIN (--repair-red-main): the main-health result above is the gate's own "
                   "output, shown unchanged; in this mode a red main is the condition for landing this one "
                   "merge-train pull request, not a refusal, and the run goes on to its remaining gates and "
                   "reads. The gate's advice holds for every other pull request: merge nothing else onto main "
                   "until it is green.")
RELEASE_CUT_MODE_LINE = ("MODE: RELEASE-CUT-MERGE (--release-cut-tag): lands only the RELEASING.md step 6a "
                         "attestation pull request, by one merge commit whose first parent is the commit the "
                         "named annotated tag peels to (main's tip, --expect-base) and whose second parent is "
                         "the head, the one certified commit on it; its change must be releases.toml within the "
                         "four files step 6a commits, the head commit's message must hold no AI attribution line "
                         "and its author and committer must be the maintainer identity, and the rest of the "
                         "normal path's checks and gates apply unchanged.")


class CannotEvaluate(Exception):
    """A read or input that cannot be judged: nothing is merged, exit 2."""


class Refused(Exception):
    """A judged refusal: nothing is merged, exit 1."""


def _shown(text, limit=200):
    """text as a printable, bounded, quoted string (API and git values are never echoed raw)."""
    shown = json.dumps(str(text), ensure_ascii=True)
    return shown if len(shown) <= limit else shown[:limit] + '..."'


# ---------- the target binding ----------

def repo_from_origin(raw):
    """OWNER/REPO from the raw bytes `git remote get-url --all origin` printed; CannotEvaluate otherwise.
    Exactly one URL, ended by exactly one line feed, in one of the accepted forms."""
    if not isinstance(raw, bytes) or not raw.endswith(b"\n") or raw.count(b"\n") != 1 or raw == b"\n":
        raise CannotEvaluate("the origin remote has no URL, more than one URL, or a URL holding a line "
                             "break, so the repository to merge into is ambiguous")
    try:
        url = raw[:-1].decode("ascii")
    except UnicodeDecodeError:
        raise CannotEvaluate("the origin remote URL is not ASCII") from None
    for prefix in ORIGIN_PREFIXES:
        if url.startswith(prefix):
            path = url[len(prefix):]
            break
    else:
        raise CannotEvaluate("the origin remote URL is not one of https://github.com/OWNER/REPO, "
                             "ssh://git@github.com/OWNER/REPO or git@github.com:OWNER/REPO (each optionally "
                             "ending in .git)")
    if path.endswith(".git"):
        path = path[:-4]
    owner, sep, name = path.partition("/")
    if not sep or not OWNER_RE.fullmatch(owner) or not REPO_RE.fullmatch(name) or name in (".", ".."):
        raise CannotEvaluate("the origin remote URL does not name exactly one OWNER/REPO")
    return owner + "/" + name


def parse_args(argv):
    """{option: value} for a landing argument list; (EXIT_CANNOT or EXIT_REFUSED, message) when refused.
    Every value is validated as it is consumed; a repeated option is refused, never read last-wins."""
    options = {}
    index = 0
    while index < len(argv):
        name = argv[index]
        if name in FLAG_OPTIONS:
            if name in options:
                return EXIT_CANNOT, "{} is given more than once".format(name)
            options[name] = True
            index += 1
            continue
        if name not in VALUE_OPTIONS:
            return EXIT_CANNOT, ("unknown argument {} (only --pr N, --head SHA, --base main, --method squash, "
                                 "--expect-base SHA, --train or --not-train, --require-status CONTEXT, "
                                 "--repair-red-main and, with --method merge, --release-cut-tag vX.Y.Z are "
                                 "accepted; no option is passed through)".format(_shown(name)))
        if name in options:
            return EXIT_CANNOT, "{} is given more than once; a repeated option is refused".format(name)
        if index + 1 >= len(argv):
            return EXIT_CANNOT, "{} needs a value and none was given".format(name)
        value = argv[index + 1]
        if not value or value.startswith("-"):
            return EXIT_CANNOT, "{} needs a value; an empty or hyphen-led value is refused".format(name)
        options[name] = value
        index += 2
    method = options.get("--method")
    if method is None:
        return EXIT_CANNOT, "an explicit --method squash is required; no default method is assumed"
    if RELEASE_CUT_OPTION in options:
        # THE RELEASE-CUT MERGE-COMMIT MODE: merge only, and only with a well-formed release tag.
        if not RELEASE_TAG_RE.fullmatch(options[RELEASE_CUT_OPTION]):
            return EXIT_CANNOT, "{} needs a release tag vX.Y.Z (a bare version, no leading zero)".format(
                RELEASE_CUT_OPTION)
        if method not in REFUSED_METHODS + (ALLOWED_METHOD,):
            return EXIT_CANNOT, "unknown merge method {}; only merge is accepted with {}".format(
                _shown(method), RELEASE_CUT_OPTION)
        if method != RELEASE_CUT_METHOD:
            return EXIT_REFUSED, ("REFUSED: merge method {} is refused with {}; that mode lands the RELEASING.md "
                                  "step 6a attestation pull request by merge commit only".format(
                                      method, RELEASE_CUT_OPTION))
    elif method in REFUSED_METHODS:
        return EXIT_REFUSED, ("REFUSED: merge method {} is refused; this repository lands pull requests by "
                              "squash only".format(method))
    elif method != ALLOWED_METHOD:
        return EXIT_CANNOT, "unknown merge method {}; only squash is accepted".format(_shown(method))
    for name, pattern, what in (("--pr", PR_RE, "a pull-request number (decimal, no leading zero)"),
                                ("--head", SHA_RE, "the full head commit id (40 or 64 lowercase hex)"),
                                ("--base", BRANCH_RE, "a plain base branch name"),
                                ("--expect-base", SHA_RE, "the full commit id of the base the head was checked "
                                                          "on (40 or 64 lowercase hex)")):
        if name not in options:
            return EXIT_CANNOT, "{} is required ({})".format(name, what)
        if not pattern.fullmatch(options[name]) or ".." in options[name] or "//" in options[name]:
            return EXIT_CANNOT, "{} needs {}".format(name, what)
    if ("--train" in options) == ("--not-train" in options):
        return EXIT_CANNOT, ("exactly one of --train and --not-train is required; train eligibility is never "
                             "assumed or skipped by omission")
    if "--require-status" in options and not CONTEXT_RE.fullmatch(options["--require-status"]):
        return EXIT_CANNOT, "--require-status needs a status context name"
    if options["--base"] != ALLOWED_BASE:
        return EXIT_REFUSED, ("REFUSED: base {} is refused; this tool lands only into {} (tools/ci-status.sh "
                              "--main-health reads only main's push runs)".format(_shown(options["--base"]),
                                                                                  ALLOWED_BASE))
    if REPAIR_OPTION in options and "--not-train" in options:
        return EXIT_REFUSED, ("REFUSED: {} lands only a merge-train pull request (--train); a pull request that "
                              "is not a train cannot land while main is red".format(REPAIR_OPTION))
    if REPAIR_OPTION in options and RELEASE_CUT_OPTION in options:
        return EXIT_REFUSED, ("REFUSED: {} and {} are refused together; the release-cut merge lands only on a "
                              "green main".format(REPAIR_OPTION, RELEASE_CUT_OPTION))
    if "--not-train" in options and RELEASE_CUT_OPTION in options:
        return EXIT_REFUSED, ("REFUSED: --not-train is refused with {}; the head CI gate needs a green Quality run "
                              "on the head, which Quality gives only a merge-train-* head branch of this "
                              "repository: push the attestation commit to such a branch, label the pull request "
                              "{} and run with --train (RELEASING.md step 6a)".format(RELEASE_CUT_OPTION,
                                                                                    TRAIN_LABEL))
    return options


# ---------- the JSON reads ----------

def _no_duplicates(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("duplicate key {}".format(_shown(key)))
        seen[key] = value
    return seen


def _json(text, what):
    try:
        return json.loads(text, object_pairs_hook=_no_duplicates)
    except (ValueError, TypeError, RecursionError) as exc:
        raise CannotEvaluate("{}: the response is not valid JSON ({})".format(what, exc)) from None


def read_json(api, endpoint, what):
    """The JSON object a GET of endpoint returns; CannotEvaluate on a failed, timed-out or malformed read."""
    try:
        rc, out, _err = api.get(endpoint)
    except subprocess.TimeoutExpired:
        raise CannotEvaluate("{}: the read timed out".format(what)) from None
    except OSError as exc:
        raise CannotEvaluate("{}: the read could not start ({})".format(what, type(exc).__name__)) from None
    if rc != 0:
        raise CannotEvaluate("{}: the read failed (gh exit {}); authentication, permission, rate limit or "
                             "network, it is not judged".format(what, rc))
    doc = _json(out, what)
    if not isinstance(doc, dict):
        raise CannotEvaluate("{}: the response is not a JSON object".format(what))
    return doc


def evaluate_policy(method, settings, repo, release_cut=False):
    """(verdict, extras, message) for the requested method and the repository read: verdict is permit,
    warn, refuse or cannot; extras the enabled methods beyond squash. The method is judged first. With
    release_cut (THE RELEASE-CUT MERGE-COMMIT MODE) only merge is accepted and the settings must allow
    merge commits; squash need not be allowed for that one landing."""
    if release_cut:
        if method != RELEASE_CUT_METHOD:
            return "refuse", (), "merge method {} is refused in the release-cut mode; only merge is accepted".format(
                _shown(method))
    elif method != ALLOWED_METHOD:
        return "refuse", (), "merge method {} is refused; only squash is accepted".format(_shown(method))
    if not isinstance(settings, dict):
        return "cannot", (), "the repository settings are not a JSON object"
    if settings.get("full_name") != repo:
        return "cannot", (), ("the repository read names {}, not {}; refusing to judge another repository's "
                              "settings".format(_shown(settings.get("full_name")), repo))
    for field in SETTINGS_FIELDS:
        if field not in settings:
            return "cannot", (), "the repository settings carry no {} field".format(field)
        if type(settings[field]) is not bool:
            return "cannot", (), "the repository setting {} is not a JSON boolean ({})".format(
                field, _shown(settings[field], 40))
    if release_cut:
        if settings["allow_merge_commit"] is not True:
            return "refuse", (), ("merge commits are disabled for {}, so the release-cut merge commit cannot land; "
                                  "allow merge commits in the repository settings for this landing (RELEASING.md "
                                  "step 6a)".format(repo))
        return "permit", (), ("merge commits are allowed for {}; this run sends one merge-commit request, for the "
                              "release-cut attestation pull request only".format(repo))
    if settings["allow_squash_merge"] is not True:
        return "refuse", (), "squash merging is disabled for {}, so no landing is possible".format(repo)
    extras = tuple(label for field, label in EXTRA_METHODS if settings[field] is True)
    if extras:
        return "warn", extras, (
            "WARNING: {} also allows {}. Those methods stay available to anyone merging outside this tool; "
            "disable them in the repository settings so squash is the only allowed method. These settings "
            "let this run go on to its remaining checks; it sends a squash request only, and only if every "
            "check before the request passes; a check after the merge can still fail (exit 1 or 2 after a "
            "merge), so only exit 0 confirms the landing.".format(repo, " and ".join(extras)))
    return "permit", (), "squash is the only merge method {} allows".format(repo)


def judge_pr(pr, repo, opts):
    """None when the pull request read is exactly the named one; Refused or CannotEvaluate otherwise."""
    number = int(opts["--pr"])
    try:
        got_number = pr["number"]
        state, draft, merged = pr["state"], pr["draft"], pr["merged"]
        base, head = pr["base"], pr["head"]
        base_ref, base_repo = base["ref"], base["repo"]["full_name"]
        head_sha, head_ref = head["sha"], head["ref"]
        head_repo = head["repo"]["full_name"] if head["repo"] is not None else None
        labels = [label["name"] for label in pr["labels"]]
    except (KeyError, TypeError):
        raise CannotEvaluate("the pull request read is missing a field it must carry") from None
    if type(got_number) is not int or got_number != number:
        raise CannotEvaluate("the pull request read names another pull request")
    for value in (state, base_ref, base_repo, head_sha, head_ref) + tuple(labels):
        if not isinstance(value, str):
            raise CannotEvaluate("the pull request read carries a malformed field")
    if type(draft) is not bool or type(merged) is not bool:
        raise CannotEvaluate("the pull request read carries a malformed draft or merged field")
    if base_repo != repo:
        raise CannotEvaluate("the pull request's base repository is {}, not {}".format(_shown(base_repo), repo))
    if merged or state != "open":
        raise Refused("pull request #{} is not open (state {}, merged {})".format(number, _shown(state), merged))
    if draft:
        raise Refused("pull request #{} is a draft".format(number))
    if base_ref != opts["--base"]:
        raise Refused("pull request #{} targets {}, not {}".format(number, _shown(base_ref), opts["--base"]))
    if head_sha != opts["--head"]:
        raise Refused("pull request #{} is at head {}, not the checked head {}; run the checks on the new "
                      "head".format(number, _shown(head_sha), opts["--head"]))
    if head_repo != repo:
        raise Refused("pull request #{}'s head branch is not in {}".format(number, repo))
    if opts.get("--train") and (not head_ref.startswith(TRAIN_PREFIX) or TRAIN_LABEL not in labels):
        raise Refused("pull request #{} is not a labelled {}* train (head branch {}, label {} {})".format(
            number, TRAIN_PREFIX, _shown(head_ref), TRAIN_LABEL, "present" if TRAIN_LABEL in labels else "absent"))


def squash_text(pr, opts):
    """(commit title, commit message) for the squash: "TITLE (#N)" and the pull request body (CRLF as LF,
    trailing white space dropped); Refused for an empty body, CannotEvaluate for a malformed title or body.
    A title holding any line boundary str.splitlines reads (a line feed, a carriage return, a line or
    paragraph separator, a form feed and the like) is malformed: stripping one at the start would shift the
    title's line positions in the composed message."""
    title, body = pr.get("title"), pr.get("body")
    if not isinstance(title, str) or not title.strip() or title.splitlines() != [title]:
        raise CannotEvaluate("the pull request read carries no usable one-line title for the squash commit")
    if body is not None and not isinstance(body, str):
        raise CannotEvaluate("the pull request read carries a malformed body")
    message = (body or "").replace("\r\n", "\n").rstrip()
    if not message:
        raise Refused("pull request #{} has an empty body, so the landing commit message would carry no "
                      "reviewed text; describe the change in the pull request body and run again".format(opts["--pr"]))
    if "\r" in message:
        raise CannotEvaluate("the pull request body holds a carriage return that is not part of a CRLF line end")
    return "{} (#{})".format(title.strip(), opts["--pr"]), message


def expected_message(text):
    """The landing commit message the squash request asks for: the title, a blank line, the message."""
    return text[0] + "\n\n" + text[1]


def judge_attribution(pr, text, opts):
    """None when neither the pull request title, nor its body, nor the composed squash message (text, from
    squash_text) holds an AI attribution line; Refused otherwise, naming each such line by its field and
    one-based position (at most ATTRIBUTION_SHOWN of them, then a count) and never echoing a line. Each line
    counts once: the composed message is the squash title's one line, a blank line and the body's lines, so a
    line already named in the title or the body is not named again as a squash message line. squash_text
    admits only a one-line title and a body with no lone carriage return, so today the composed read finds
    no line the title and body reads miss; it stays as a backstop on the exact text the request sends, and
    no self-test row can reach it (a mutant that drops it passes the self-test). The predicate is
    check_msg_leaks.ai_attribution_lines, the one the pull-request check runs."""
    title_lines = ai_attribution_lines(pr.get("title"))
    body_lines = ai_attribution_lines(pr.get("body") or "")
    found = ["the pull request title line {} ({})".format(position, label) for position, label in title_lines]
    found += ["the pull request body line {} ({})".format(position, label) for position, label in body_lines]
    offset = len(text[0].splitlines()) + 1
    named = set(title_lines) | {(position + offset, label) for position, label in body_lines}
    for position, label in ai_attribution_lines(expected_message(text)):
        if (position, label) not in named:
            found.append("the squash message line {} ({})".format(position, label))
    if found:
        more = len(found) - ATTRIBUTION_SHOWN
        raise Refused("pull request #{} carries an AI attribution line, which the commit-identity rule forbids in "
                      "the landing commit message: {}{}; remove it from the pull request and run again".format(
                          opts["--pr"], "; ".join(found[:ATTRIBUTION_SHOWN]),
                          "; and {} more".format(more) if more > 0 else ""))


def squash_payload(opts, checked):
    """The merge request body: squash, pinned to the head, with the fixed title and message."""
    return {"merge_method": ALLOWED_METHOD, "sha": opts["--head"], "commit_title": checked["text"][0],
            "commit_message": checked["text"][1]}


def _sha_at(doc, *keys):
    """The full commit id at doc[keys[0]][keys[1]]...; None when absent or not a full lowercase id."""
    for key in keys:
        if not isinstance(doc, dict):
            return None
        doc = doc.get(key)
    return doc if isinstance(doc, str) and SHA_RE.fullmatch(doc) else None


def judge_compare(doc, opts):
    """The checked base commit id: the head is up to date with it (behind_by 0, and the compare's base
    commit is the merge base), it is --expect-base, and the change is not the RELEASING.md step 6a
    attestation pull request; Refused or CannotEvaluate otherwise."""
    behind = doc.get("behind_by")
    if type(behind) is not int or behind < 0:
        raise CannotEvaluate("the compare read carries no usable behind_by")
    if behind != 0:
        raise Refused("the head is {} commit(s) behind {}; update the pull request and check it again".format(
            behind, opts["--base"]))
    base_sha = _sha_at(doc, "base_commit", "sha")
    if base_sha is None or _sha_at(doc, "merge_base_commit", "sha") != base_sha:
        raise CannotEvaluate("the compare read does not name one full base commit that is also the merge "
                             "base, so the base the head is checked against is unknown")
    if base_sha != opts["--expect-base"]:
        raise Refused("{} is at {}, not the expected base {}; check the head on the current {} and run again "
                      "with that --expect-base".format(opts["--base"], base_sha, opts["--expect-base"],
                                                       opts["--base"]))
    files = doc.get("files")
    if not isinstance(files, list) or len(files) >= COMPARE_FILE_CAP:
        raise CannotEvaluate("the compare read carries no complete file list (missing, malformed, or {} or more "
                             "entries, which the hosting service may have cut short), so the step 6a "
                             "attestation pull request cannot be ruled out".format(COMPARE_FILE_CAP))
    release_cut = RELEASE_CUT_OPTION in opts
    changed = []
    for entry in files:
        names = (entry.get("filename"), entry.get("previous_filename", "")) if isinstance(entry, dict) else (None,)
        if not all(isinstance(name, str) for name in names) or not names[0]:
            raise CannotEvaluate("the compare read's file list carries a malformed entry")
        if release_cut:
            # THE RELEASE-CUT MERGE-COMMIT MODE: only a modification of one of the four step 6a files.
            if names[1] or names[0] not in RELEASE_CUT_PATHS or entry.get("status") != "modified":
                raise Refused("pull request #{} changes {} (status {}), which the RELEASING.md step 6a attestation "
                              "commit never does: it only modifies {}; {} lands that pull request only".format(
                                  opts["--pr"], _shown(names[1] or names[0]), _shown(entry.get("status")),
                                  ", ".join(RELEASE_CUT_PATHS), RELEASE_CUT_OPTION))
            changed.append(names[0])
        elif ATTESTATION_PATH in names:
            raise Refused("pull request #{} changes {}, so it is the RELEASING.md step 6a attestation pull "
                          "request; this tool never lands it by squash: follow RELEASING.md step 6a, which lands "
                          "it with {} as a merge commit".format(opts["--pr"], ATTESTATION_PATH, RELEASE_CUT_OPTION))
    if release_cut:
        if ATTESTATION_PATH not in changed:
            raise Refused("pull request #{} does not change {}, so it is not the RELEASING.md step 6a attestation "
                          "pull request, the only one {} lands".format(opts["--pr"], ATTESTATION_PATH,
                                                                        RELEASE_CUT_OPTION))
        ahead = doc.get("ahead_by")
        if type(ahead) is not int or ahead < 0:
            raise CannotEvaluate("the compare read carries no usable ahead_by")
        if ahead != 1:
            raise Refused("the head is {} commit(s) ahead of {}; {} lands only the one certified attestation commit "
                          "made on the tagged commit".format(ahead, opts["--base"], RELEASE_CUT_OPTION))
    return base_sha


def judge_head_commit(doc, opts):
    """The head commit's full tree id, from a read that names the head itself; CannotEvaluate otherwise."""
    if _sha_at(doc, "sha") != opts["--head"]:
        raise CannotEvaluate("the head commit read names another commit than {}".format(opts["--head"]))
    tree = _sha_at(doc, "commit", "tree", "sha")
    if tree is None:
        raise CannotEvaluate("the head commit read carries no full tree id")
    return tree


def judge_cut_head_parent(doc, opts):
    """THE RELEASE-CUT MERGE-COMMIT MODE: None when the head commit read names exactly one parent and it
    is --expect-base (the tagged commit); Refused or CannotEvaluate otherwise."""
    parents = doc.get("parents")
    if not isinstance(parents, list) or not parents:
        raise CannotEvaluate("the head commit read carries no parents list")
    parent_ids = [_sha_at(parent, "sha") for parent in parents]
    if None in parent_ids:
        raise CannotEvaluate("the head commit read carries a parent with no full commit id")
    if parent_ids != [opts["--expect-base"]]:
        raise Refused("the head commit {} has parent(s) {}, not the one tagged commit {}; {} lands only the "
                      "attestation commit made directly on the tagged commit".format(
                          opts["--head"], ", ".join(parent_ids), opts["--expect-base"], RELEASE_CUT_OPTION))


def judge_cut_head_identity(doc, opts):
    """THE RELEASE-CUT MERGE-COMMIT MODE: None when the head commit, which lands on main unchanged as the
    merge's second parent, carries no AI attribution line in its message (check_msg_leaks'
    ai_attribution_lines, the predicate the pull request text is read with) and names the maintainer
    identity (MAINTAINER_NAME, MAINTAINER_EMAIL) as both its author and its committer; Refused otherwise,
    CannotEvaluate when the message, the author or the committer is missing or malformed. The message
    lines are named by their one-based position and never echoed."""
    commit = doc.get("commit")
    message = commit.get("message") if isinstance(commit, dict) else None
    if not isinstance(message, str):
        raise CannotEvaluate("the head commit read carries no commit message")
    found = []
    for role in ("author", "committer"):
        person = commit.get(role)
        name = person.get("name") if isinstance(person, dict) else None
        email = person.get("email") if isinstance(person, dict) else None
        if not isinstance(name, str) or not isinstance(email, str):
            raise CannotEvaluate("the head commit read carries no {} name and email".format(role))
        if (name, email) != (MAINTAINER_NAME, MAINTAINER_EMAIL):
            found.append("its {} is {} <{}>, not the maintainer identity {} <{}> ({})".format(
                role, _shown(name, 80), _shown(email, 80), MAINTAINER_NAME, MAINTAINER_EMAIL,
                MAINTAINER_SOURCE_REL))
    lines = ai_attribution_lines(message)
    if lines:
        more = len(lines) - ATTRIBUTION_SHOWN
        found.append("its message carries an AI attribution line, which the commit-identity rule forbids: {}{}"
                     .format("; ".join("the head commit message line {} ({})".format(position, label)
                                       for position, label in lines[:ATTRIBUTION_SHOWN]),
                             "; and {} more".format(more) if more > 0 else ""))
    if found:
        raise Refused("the head commit {} lands on main unchanged in {}, and {}; recommit it as the maintainer, "
                      "with no AI attribution line, and run again".format(
                          opts["--head"], RELEASE_CUT_OPTION, "; ".join(found)))


def judge_release_tag(ref_doc, tag_doc, opts):
    """THE RELEASE-CUT MERGE-COMMIT MODE's tag binding: the full id of the annotated tag object, when the
    ref read names refs/tags/TAG pointing at a tag object, the tag object read names that object, the tag
    TAG and a commit, and that commit is --expect-base. A lightweight tag or another commit is Refused; a
    malformed read is CannotEvaluate. tag_doc is None when the ref read is to be judged alone."""
    tag = opts[RELEASE_CUT_OPTION]
    obj = ref_doc.get("object")
    if ref_doc.get("ref") != "refs/tags/" + tag or not isinstance(obj, dict) or _sha_at(obj, "sha") is None:
        raise CannotEvaluate("the read of the release tag {} does not name refs/tags/{} with a full object id".format(
            tag, tag))
    if obj.get("type") == "commit":
        raise Refused("release tag {} is lightweight; RELEASING.md step 6 applies an annotated tag, so {} is "
                      "refused".format(tag, RELEASE_CUT_OPTION))
    if obj.get("type") != "tag":
        raise CannotEvaluate("release tag {} names a {}, not a tag object".format(tag, _shown(obj.get("type"))))
    tag_oid = obj["sha"]
    if tag_doc is None:
        return tag_oid
    target = tag_doc.get("object")
    if _sha_at(tag_doc, "sha") != tag_oid or tag_doc.get("tag") != tag or not isinstance(target, dict):
        raise CannotEvaluate("the tag object read for {} does not name tag object {} and the tag {}".format(
            tag, tag_oid, tag))
    if target.get("type") != "commit" or _sha_at(target, "sha") is None:
        raise Refused("release tag {} does not point directly at a commit (its target is a {}); {} lands only on "
                      "the commit an annotated release tag names".format(tag, _shown(target.get("type")),
                                                                        RELEASE_CUT_OPTION))
    if target["sha"] != opts["--expect-base"]:
        raise Refused("release tag {} peels to {}, not the expected base {}; {} lands the attestation commit only "
                      "onto the tagged commit main is frozen at".format(tag, target["sha"], opts["--expect-base"],
                                                                       RELEASE_CUT_OPTION))
    return tag_oid


def judge_branch_tip(doc, branch):
    """The full commit id refs/heads/BRANCH points at, from a ref read that names that ref and a commit;
    CannotEvaluate otherwise."""
    obj = doc.get("object")
    if doc.get("ref") != "refs/heads/" + branch or not isinstance(obj, dict) or obj.get("type") != "commit":
        raise CannotEvaluate("the read of {}'s tip does not name refs/heads/{} pointing at a commit".format(
            branch, branch))
    tip = _sha_at(obj, "sha")
    if tip is None:
        raise CannotEvaluate("the read of {}'s tip carries no full commit id".format(branch))
    return tip


def judge_contains(doc, sha):
    """True when the compare read of SHA...TIP shows SHA an ancestor of TIP (or TIP itself): its base commit
    is SHA, behind_by is 0 and the merge base is SHA; False when behind_by is positive and the merge base
    is another commit; CannotEvaluate for anything else."""
    behind = doc.get("behind_by")
    if _sha_at(doc, "base_commit", "sha") != sha or type(behind) is not int or behind < 0:
        raise CannotEvaluate("the compare read from {} carries no usable base commit or behind_by".format(sha))
    merge_base = _sha_at(doc, "merge_base_commit", "sha")
    if merge_base is None:
        raise CannotEvaluate("the compare read from {} carries no full merge base id".format(sha))
    if behind == 0 and merge_base == sha:
        return True
    if behind > 0 and merge_base != sha:
        return False
    raise CannotEvaluate("the compare read from {} is inconsistent (behind_by {}, merge base {})".format(
        sha, behind, merge_base))


# ---------- the landing ----------

class _Run:
    """One landing run: the bound target, the I/O it goes through, and the lines it writes."""

    def __init__(self, api, gate, origin, out, err):
        self.api, self.gate, self.origin, self.out, self.err = api, gate, origin, out, err
        # Set immediately before the merge request is handed to the API; from then on every way out that
        # is not a read-back result is an UNKNOWN OUTCOME, never "nothing was merged".
        self.request_sent = False

    def snapshot(self, repo, opts):
        """(policy verdict tuple, checked) from fresh reads, checked being what the landing must carry:
        {"base": base commit id, "tree": the head's tree id, "text": (squash title, squash message)};
        raises on anything not landable."""
        release_cut = RELEASE_CUT_OPTION in opts
        settings = read_json(self.api, "repos/{}".format(repo), "repository settings")
        verdict = evaluate_policy(opts["--method"], settings, repo, release_cut=release_cut)
        if verdict[0] == "cannot":
            raise CannotEvaluate(verdict[2])
        if verdict[0] == "refuse":
            raise Refused(verdict[2])
        pr = read_json(self.api, "repos/{}/pulls/{}".format(repo, opts["--pr"]), "pull request")
        judge_pr(pr, repo, opts)
        text = squash_text(pr, opts)
        judge_attribution(pr, text, opts)
        compare = read_json(self.api, "repos/{}/compare/{}...{}".format(repo, opts["--base"], opts["--head"]),
                            "compare")
        base_sha = judge_compare(compare, opts)
        head_doc = read_json(self.api, "repos/{}/commits/{}".format(repo, opts["--head"]), "head commit")
        tree = judge_head_commit(head_doc, opts)
        checked = {"base": base_sha, "tree": tree, "text": text}
        if release_cut:
            # THE RELEASE-CUT MERGE-COMMIT MODE: the head sits on the tagged commit, and the named annotated
            # tag peels to that commit; the tag object is recorded, so a tag moved while the gates ran refuses.
            judge_cut_head_parent(head_doc, opts)
            judge_cut_head_identity(head_doc, opts)
            tag = opts[RELEASE_CUT_OPTION]
            ref_doc = read_json(self.api, "repos/{}/git/ref/tags/{}".format(repo, tag), "release tag ref")
            tag_oid = judge_release_tag(ref_doc, None, opts)
            tag_doc = read_json(self.api, "repos/{}/git/tags/{}".format(repo, tag_oid), "release tag object")
            checked["tag"] = judge_release_tag(ref_doc, tag_doc, opts)
        return verdict, checked

    def run_gate(self, repo, args, what):
        """tools/ci-status.sh with args, bound to the validated repo (the gate binds the API host)."""
        try:
            rc, text = self.gate(repo, args)
        except subprocess.TimeoutExpired:
            raise CannotEvaluate("{}: tools/ci-status.sh did not finish in time".format(what)) from None
        except OSError as exc:
            raise CannotEvaluate("{}: tools/ci-status.sh could not start ({})".format(
                what, type(exc).__name__)) from None
        for line in text.splitlines():
            self.out("  | " + line)
        return rc, text.splitlines()

    def gates(self, repo, opts):
        rc, _lines = self.run_gate(repo, ["--main-health"], "main health")
        if opts.get(REPAIR_OPTION):
            # THE RED-MAIN REPAIR MODE: main must be red; green is a refusal, anything else cannot evaluate.
            if rc == 0:
                raise Refused("main is green (tools/ci-status.sh --main-health exit 0); {} lands only while "
                              "main is red: land through the normal path, without {}".format(
                                  REPAIR_OPTION, REPAIR_OPTION))
            if rc != 1:
                raise CannotEvaluate("main's health cannot be evaluated (tools/ci-status.sh --main-health exit "
                                     "{})".format(rc))
            self.out(REPAIR_RED_NOTE)
        else:
            if rc == 1:
                raise Refused("main is red (tools/ci-status.sh --main-health exit 1)")
            if rc != 0:
                raise CannotEvaluate("main's health cannot be evaluated (tools/ci-status.sh --main-health exit "
                                     "{})".format(rc))
        args = [opts["--head"], "--require-base", opts["--base"]]
        if "--require-status" in opts:
            args += ["--pr", opts["--pr"], "--require-status", opts["--require-status"]]
        rc, lines = self.run_gate(repo, args, "head CI")
        if rc == 1:
            raise Refused("the head's CI does not pass (tools/ci-status.sh exit 1)")
        if rc != 0:
            raise CannotEvaluate("the head's CI cannot be evaluated (tools/ci-status.sh exit {})".format(rc))
        if not lines or lines[0] != "COMMIT: " + opts["--head"]:
            raise CannotEvaluate("tools/ci-status.sh did not report the checked head as its COMMIT")
        if "--require-status" in opts and lines[-1] != "MERGE-SHA: " + opts["--head"]:
            raise CannotEvaluate("tools/ci-status.sh did not print MERGE-SHA for the checked head")
        if opts.get(REPAIR_OPTION):
            # The repair mode also requires that no Quality run on the head's tree failed.
            rc, lines = self.run_gate(repo, ["--match-tree", "--head", opts["--head"]], "head tree")
            if rc == 1:
                raise Refused("the train's tree has a failed Quality run or no successful one (tools/ci-status.sh "
                              "--match-tree exit 1); {} lands only a train whose own run on this head is green "
                              "with no failed run on the same tree".format(REPAIR_OPTION))
            if rc != 0:
                raise CannotEvaluate("the train's tree runs cannot be evaluated (tools/ci-status.sh --match-tree "
                                     "exit {})".format(rc))
            if not lines or lines[0] != "COMMIT: " + opts["--head"]:
                raise CannotEvaluate("tools/ci-status.sh --match-tree did not report the checked head as its COMMIT")

    def repair_tip(self, repo, opts, checked):
        """THE RED-MAIN REPAIR MODE's tip condition: main's tip, read now, is the checked base commit."""
        tip = judge_branch_tip(read_json(self.api, "repos/{}/git/ref/heads/{}".format(repo, opts["--base"]),
                                         "main tip (repair)"), opts["--base"])
        if tip != checked["base"]:
            raise Refused("{}'s tip is {}, not the pull request's base {}; {} lands only a train based on main's "
                          "current tip: update the train on it, check it again and run with that "
                          "--expect-base".format(opts["--base"], tip, checked["base"], REPAIR_OPTION))

    def submit(self, repo, opts, checked):
        """The one merge request; returns (exit code, landing sha or None)."""
        # The final assertion, immediately before the request: squash, or merge in the release-cut mode only.
        if RELEASE_CUT_OPTION in opts:
            if opts["--method"] != RELEASE_CUT_METHOD or "tag" not in checked:
                raise Refused("merge method is not merge, or the release tag is unchecked, at submission in the "
                              "release-cut mode")
            payload = dict(squash_payload(opts, checked), merge_method=RELEASE_CUT_METHOD)
        elif opts["--method"] != ALLOWED_METHOD:
            raise Refused("merge method is not squash at submission")
        else:
            payload = squash_payload(opts, checked)
        endpoint = "repos/{}/pulls/{}/merge".format(repo, opts["--pr"])
        self.request_sent = True
        try:
            rc, out, err = self.api.put(endpoint, payload)
        except BaseException as exc:  # a timeout, a failed start, an undecodable reply, an interruption
            # (KeyboardInterrupt, SystemExit): the request may have landed
            self.err("UNKNOWN OUTCOME: the squash request for #{} was sent and did not complete ({}); do not "
                     "retry: read pull request #{} to reconcile before any further landing".format(
                         opts["--pr"], type(exc).__name__, opts["--pr"]))
            return EXIT_CANNOT, None
        try:
            doc = json.loads(out, object_pairs_hook=_no_duplicates)
        except (ValueError, TypeError, RecursionError):
            doc = None
        if rc == 0 and isinstance(doc, dict) and doc.get("merged") is True \
                and isinstance(doc.get("sha"), str) and SHA_RE.fullmatch(doc["sha"]):
            return EXIT_OK, doc["sha"]
        status = HTTP_STATUS_RE.search(err or "")
        if rc != 0 and status and status.group(1) in REJECTED_HTTP and isinstance(doc, dict) \
                and isinstance(doc.get("message"), str) and "merged" not in doc:
            self.err("REFUSED: the hosting service rejected the squash request (HTTP {}: {}); no other method "
                     "is tried and the request is not retried".format(status.group(1), _shown(doc["message"])))
            return EXIT_REFUSED, None
        self.err("UNKNOWN OUTCOME: the squash request for #{} returned no readable success (gh exit {}); do not "
                 "retry: read pull request #{} to reconcile before any further landing".format(
                     opts["--pr"], rc, opts["--pr"]))
        return EXIT_CANNOT, None

    def confirm(self, repo, opts, sha, checked):
        """The post-merge reads and main's health for the landing commit sha, every landing property
        checked against what the last pre-request read recorded (checked); an exit code."""
        release_cut = RELEASE_CUT_OPTION in opts
        try:
            pr = read_json(self.api, "repos/{}/pulls/{}".format(repo, opts["--pr"]), "pull request (after)")
            if pr.get("merged") is not True or pr.get("merge_commit_sha") != sha:
                raise CannotEvaluate("pull request #{} does not read back as merged at {}".format(opts["--pr"], sha))
            pr_head = _sha_at(pr, "head", "sha")
            pr_base = pr.get("base", {}).get("ref") if isinstance(pr.get("base"), dict) else None
            if pr_head is None or not isinstance(pr_base, str):
                raise CannotEvaluate("the pull request read back carries no full head id or base branch")
            commit = read_json(self.api, "repos/{}/commits/{}".format(repo, sha), "landing commit")
            if _sha_at(commit, "sha") != sha:
                raise CannotEvaluate("the landing commit read names another commit than {}".format(sha))
            parents = commit.get("parents")
            if not isinstance(parents, list):
                raise CannotEvaluate("the landing commit read carries no parents list")
            parent_ids = [_sha_at(parent, "sha") for parent in parents]
            landed_tree = _sha_at(commit, "commit", "tree", "sha")
            message = commit.get("commit", {}).get("message") if isinstance(commit.get("commit"), dict) else None
            # A landing commit without exactly one parent is NOT A SQUASH (exit 1) whatever else it
            # carries; a single-parent one must carry every value the remaining properties are judged on.
            # In the release-cut mode the same holds for exactly two parents (NOT A MERGE COMMIT otherwise).
            if len(parents) == (2 if release_cut else 1):
                if None in parent_ids or landed_tree is None or not isinstance(message, str):
                    raise CannotEvaluate("the landing commit read carries no full parent or tree id or no message")
                head_tree = judge_head_commit(read_json(
                    self.api, "repos/{}/commits/{}".format(repo, opts["--head"]), "head commit (after)"), opts)
                if head_tree != checked["tree"]:
                    raise CannotEvaluate("the head commit reads back with another tree than the one recorded")
        except CannotEvaluate as exc:
            self.err("UNKNOWN OUTCOME: merged as {} by the response, but {}; reconcile before any further "
                     "landing".format(sha, exc))
            return EXIT_CANNOT
        failed = []
        if pr_head != opts["--head"]:
            failed.append("MERGED AT ANOTHER HEAD: pull request #{} reads back at head {}, not {}".format(
                opts["--pr"], pr_head, opts["--head"]))
        if pr_base != opts["--base"]:
            failed.append("MERGED INTO ANOTHER BASE: pull request #{} reads back with base {}, not {}".format(
                opts["--pr"], _shown(pr_base), opts["--base"]))
        if release_cut:
            # THE RELEASE-CUT MERGE-COMMIT MODE: exactly two parents, the checked base then the head.
            if sha == opts["--head"] or len(parents) != 2:
                failed.append("MERGED BUT NOT A MERGE COMMIT: landing commit {} is {} with {} parent(s)".format(
                    sha, "the head itself" if sha == opts["--head"] else "a new commit", len(parents)))
            else:
                if parent_ids[0] != checked["base"]:
                    failed.append("MERGED ONTO A MOVED BASE: landing commit {}'s first parent is {}, not the "
                                  "tagged base commit {}".format(sha, parent_ids[0], checked["base"]))
                if parent_ids[1] != opts["--head"]:
                    failed.append("MERGED ANOTHER COMMIT: landing commit {}'s second parent is {}, not the "
                                  "certified head {}".format(sha, parent_ids[1], opts["--head"]))
        elif sha == opts["--head"] or len(parents) != 1:
            failed.append("MERGED BUT NOT A SQUASH: landing commit {} is {} with {} parent(s)".format(
                sha, "the head itself" if sha == opts["--head"] else "a new commit", len(parents)))
        elif parent_ids[0] != checked["base"]:
            # The parent alone: whether the tree is the checked one is judged, and reported, on its own.
            failed.append("MERGED ONTO A MOVED BASE: landing commit {}'s parent is {}, not the checked base "
                          "commit {}".format(sha, parent_ids[0], checked["base"]))
        if landed_tree != checked["tree"]:
            failed.append("MERGED BUT THE TREE DIFFERS: landing commit {} has tree {}, not the head's tree "
                          "{}".format(sha, landed_tree, checked["tree"]))
        if not isinstance(message, str) or message.rstrip("\n") != expected_message(checked["text"]):
            failed.append("MERGED BUT THE MESSAGE DIFFERS: landing commit {}'s message is not the squash title "
                          "and body this tool sent (it begins {})".format(sha, _shown(message, 120)))
        if failed:
            for line in failed:
                self.out("RESULT: " + line)
            return EXIT_REFUSED
        self.out("MERGED: #{} {} onto {} at {} as {}, tree {} (the head's), message {}{}".format(
            opts["--pr"], "merged as a merge commit" if release_cut else "squashed", opts["--base"],
            checked["base"], sha, landed_tree, _shown(checked["text"][0], 120),
            " (red-main repair mode, {}: main was red before the request)".format(REPAIR_OPTION)
            if opts.get(REPAIR_OPTION) else
            " (release-cut mode, {} {}: the head is its second parent)".format(RELEASE_CUT_OPTION,
                                                                              opts[RELEASE_CUT_OPTION])
            if release_cut else ""))
        try:
            rc, _lines = self.run_gate(repo, ["--main-health", "--merge-commit", sha], "post-merge main health")
        except CannotEvaluate as exc:
            self.err("ERROR: cannot evaluate: {}".format(exc))
            return EXIT_CANNOT
        if rc == 1:
            self.out("RESULT: LANDED, MAIN IS RED: main's push run for {} did not pass".format(sha))
            return EXIT_REFUSED
        if rc != 0:
            self.err("ERROR: cannot evaluate main's push run for {} (tools/ci-status.sh exit {})".format(sha, rc))
            return EXIT_CANNOT
        # A green push run is a historical fact; that main contains the landing NOW is read separately,
        # from main's tip as it stands after the wait, so a main rewritten meanwhile is not reported as
        # holding it.
        try:
            tip = judge_branch_tip(read_json(self.api, "repos/{}/git/ref/heads/{}".format(repo, opts["--base"]),
                                             "main tip (after)"), opts["--base"])
            contained = judge_contains(read_json(self.api, "repos/{}/compare/{}...{}".format(repo, sha, tip),
                                                 "main containment (after)"), sha)
        except CannotEvaluate as exc:
            self.err("ERROR: cannot evaluate whether {} still contains {}: {}; main's push run for it is "
                     "green".format(opts["--base"], sha, exc))
            return EXIT_CANNOT
        if not contained:
            self.out("RESULT: LANDED, NOT ON {}: {}'s tip {}, read after main's push run for {} went green, "
                     "does not contain it; read {} again and reconcile before relying on the landing".format(
                         opts["--base"].upper(), opts["--base"], tip, sha, opts["--base"]))
            return EXIT_REFUSED
        self.out("RESULT: LANDED: {} is on {} ({}'s tip {}, read after main's push run for it went green, "
                 "contains it) and main's push run for it is green".format(sha, opts["--base"], opts["--base"],
                                                                           tip))
        return EXIT_OK

    def land(self, opts):
        try:
            repo = repo_from_origin(self.origin())
        except CannotEvaluate as exc:
            self.err("ERROR: cannot evaluate: {}".format(exc))
            return EXIT_CANNOT
        self.out("TARGET: {} pull request #{} into {} at head {} on base commit {}".format(
            repo, opts["--pr"], opts["--base"], opts["--head"], opts["--expect-base"]))
        self.out(BOUNDARY)
        if opts.get(REPAIR_OPTION):
            self.out(REPAIR_MODE_LINE)
        if RELEASE_CUT_OPTION in opts:
            self.out(RELEASE_CUT_MODE_LINE)
        try:
            verdict, first = self.snapshot(repo, opts)
            if verdict[0] == "warn":
                self.err(verdict[2])
            self.gates(repo, opts)
            # The fresh read governs: settings, pull request, compare and head commit are read again after
            # the gates, and what they record is what the landing must carry; a title or body that changed
            # while the gates ran is refused, never sent unreviewed.
            verdict, checked = self.snapshot(repo, opts)
            if verdict[0] == "warn":
                self.err(verdict[2])
            if checked["text"] != first["text"]:
                raise Refused("pull request #{}'s title or body changed while the gates ran; review it and run "
                              "again".format(opts["--pr"]))
            if checked.get("tag") != first.get("tag"):
                raise Refused("release tag {} moved while the gates ran (it names tag object {}, not {}); check "
                              "the tag and run again".format(opts[RELEASE_CUT_OPTION], checked.get("tag"),
                                                             first.get("tag")))
            if checked != first:
                raise Refused("the base commit or the head's tree changed while the gates ran; check again")
            if opts.get(REPAIR_OPTION):
                self.repair_tip(repo, opts, checked)
        except Refused as exc:
            self.err("REFUSED: {}; nothing was merged".format(exc))
            return EXIT_REFUSED
        except CannotEvaluate as exc:
            self.err("ERROR: cannot evaluate: {}; nothing was merged".format(exc))
            return EXIT_CANNOT
        except BaseException as exc:  # an error nothing judged, or an interruption: never a traceback
            return self.interrupted(opts, None, exc)
        sha = None
        try:
            code, sha = self.submit(repo, opts, checked)
            if code != EXIT_OK:
                return code
            return self.confirm(repo, opts, sha, checked)
        except BaseException as exc:  # from the request on: never a traceback, always the unknown outcome
            if isinstance(exc, Refused) and not self.request_sent:  # the final assertion, before the request
                self.err("REFUSED: {}; nothing was merged".format(exc))
                return EXIT_REFUSED
            return self.interrupted(opts, sha, exc)

    def interrupted(self, opts, sha, exc):
        """Exit 2 for an unexpected error or an interruption (KeyboardInterrupt, SystemExit and every other
        BaseException), worded by the phase: nothing merged before the request was sent, an UNKNOWN
        OUTCOME to reconcile from then on."""
        what = type(exc).__name__
        if not self.request_sent:
            self.err("ERROR: cannot evaluate: an unexpected {} before the merge request; nothing was "
                     "merged".format(what))
        elif sha is None:
            self.err("UNKNOWN OUTCOME: the squash request for #{} was sent and an unexpected {} ended its "
                     "handling; do not retry: read pull request #{} to reconcile before any further "
                     "landing".format(opts["--pr"], what, opts["--pr"]))
        else:
            self.err("UNKNOWN OUTCOME: merged as {} by the response, but the post-merge check was ended by an "
                     "unexpected {}; do not retry: read pull request #{} to reconcile before any further "
                     "landing".format(sha, what, opts["--pr"]))
        return EXIT_CANNOT


class _GhApi:
    """The live API: gh api, pinned to github.com, one bounded call per read."""

    def _call(self, args, stdin=None):
        argv = ["gh", "api", "--hostname", API_HOST]
        for header in API_HEADERS:
            argv += ["-H", header]
        proc = subprocess.run(argv + args, input=stdin, capture_output=True, text=True, timeout=READ_TIMEOUT,
                              cwd=str(ROOT), check=False)
        return proc.returncode, proc.stdout, proc.stderr

    def get(self, endpoint):
        return self._call(["--method", "GET", endpoint])

    def put(self, endpoint, payload):
        return self._call(["--method", "PUT", endpoint, "--input", "-"], json.dumps(payload))


def _live_origin():
    try:
        proc = subprocess.run(["git", "-C", str(ROOT), "remote", "get-url", "--all", "origin"],
                              capture_output=True, timeout=READ_TIMEOUT, check=False)
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise CannotEvaluate("git could not read the origin remote URL ({})".format(type(exc).__name__)) from None
    if proc.returncode != 0:
        raise CannotEvaluate("git could not read the origin remote URL (exit {})".format(proc.returncode))
    return proc.stdout


def _gate_env(repo):
    """The gate child's environment: this process's, with the API host fixed to API_HOST (GH_HOST), the
    repository fixed to the validated OWNER/REPO (CI_STATUS_REPO, which ci-status.sh requires its own
    origin to equal, exit 2 otherwise) and GH_REPO removed. CannotEvaluate when repo is not a validated
    OWNER/REPO, so the child is never started on a binding this tool did not establish."""
    owner, sep, name = repo.partition("/") if isinstance(repo, str) else ("", "", "")
    if not sep or not OWNER_RE.fullmatch(owner) or not REPO_RE.fullmatch(name) or name in (".", ".."):
        raise CannotEvaluate("the gate cannot be bound to the validated repository, so tools/ci-status.sh "
                             "is not run")
    env = {key: value for key, value in os.environ.items() if key not in GATE_ENV_REMOVED}
    env["GH_HOST"] = API_HOST
    env["CI_STATUS_REPO"] = repo
    return env


def _live_gate(repo, args):
    """tools/ci-status.sh with args, its every gh api call pinned to API_HOST (GATE_HOST_OPTION) and its
    repository bound to repo (_gate_env)."""
    env = _gate_env(repo)
    proc = subprocess.run(["bash", str(ROOT / CI_STATUS_REL), GATE_HOST_OPTION, API_HOST] + list(args),
                          capture_output=True, text=True, timeout=GATE_TIMEOUT, cwd=str(ROOT), env=env,
                          check=False)
    if proc.stderr:
        sys.stderr.write(proc.stderr)
    return proc.returncode, proc.stdout


def _print_out(line):
    print(line, flush=True)


def _print_err(line):
    print(line, file=sys.stderr, flush=True)


def land_cli(argv, api=None, gate=None, origin=None, out=_print_out, err=_print_err):
    """The landing for argv through the given I/O (the live gh, ci-status.sh and git by default). Every
    way out is an exit code: anything that escapes the landing's own handling (an interruption included)
    is exit 2, worded by whether the merge request was sent."""
    run = None
    try:
        opts = parse_args(argv)
        if isinstance(opts, tuple):
            code, message = opts
            err(message if code == EXIT_REFUSED else "error: " + message + "; nothing was read or merged")
            return code
        # `is None`, never truthiness: a falsy stub must not fall through to the live gh, git or ci-status.sh.
        run = _Run(_GhApi() if api is None else api, _live_gate if gate is None else gate,
                   _live_origin if origin is None else origin, out, err)
        return run.land(opts)
    except CannotEvaluate as exc:
        if run is not None and run.request_sent:
            return run.interrupted(opts, None, exc)
        err("ERROR: cannot evaluate: {}; nothing was merged".format(exc))
        return EXIT_CANNOT
    except BaseException as exc:
        if run is not None:
            return run.interrupted(opts, None, exc)
        err("ERROR: cannot evaluate: an unexpected {} before any read; nothing was read or merged".format(
            type(exc).__name__))
        return EXIT_CANNOT


# ---------- the self-test (offline: recorded API responses, no network, no child process) ----------

SUITE_ID = "merge-pr-selftest"
EXECUTED = []
FAILURES = []
FX_REPO = "aiqt-fixture/guardrails"
FX_HEAD = "ab" * 20
FX_LANDED = "cd" * 20
FX_BASE = "ef" * 20
FX_TREE = "12" * 20
FX_TIP = "34" * 20
FX_ORIGIN = b"https://github.com/aiqt-fixture/guardrails.git\n"
FX_TITLE = "Merge train 20261121a: #5"
FX_BODY = "Train of #5.\r\n\r\nReviewed in #5.\r\n"
FX_SQUASH_TITLE = FX_TITLE + " (#7)"
FX_SQUASH_MESSAGE = "Train of #5.\n\nReviewed in #5."
FX_LANDED_MESSAGE = FX_SQUASH_TITLE + "\n\n" + FX_SQUASH_MESSAGE + "\n"
FX_FILES = [{"filename": "tools/merge_pr.py", "status": "modified"}]


def _argv(pr="7", head=FX_HEAD, base="main", method="squash", expect=FX_BASE, train="--train", extra=()):
    """A landing argument list; a None value leaves its option out."""
    argv = []
    for name, value in (("--pr", pr), ("--head", head), ("--base", base), ("--method", method),
                        ("--expect-base", expect)):
        if value is not None:
            argv += [name, value]
    return argv + ([train] if train is not None else []) + list(extra)


FX_ARGS = _argv()


def check(name, ok, detail=""):
    if name in EXECUTED:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name), file=sys.stderr)
        sys.exit(2)
    EXECUTED.append(name)
    if not ok:
        FAILURES.append("{}: {!r}".format(name, detail))


def _settings(squash=True, merge=False, rebase=False, **changes):
    doc = {"full_name": FX_REPO, "allow_squash_merge": squash, "allow_merge_commit": merge,
           "allow_rebase_merge": rebase}
    doc.update(changes)
    return doc


def _pr(**changes):
    doc = {"number": 7, "state": "open", "draft": False, "merged": False, "title": FX_TITLE, "body": FX_BODY,
           "labels": [{"name": TRAIN_LABEL}],
           "base": {"ref": "main", "repo": {"full_name": FX_REPO}},
           "head": {"sha": FX_HEAD, "ref": "merge-train-20261121a", "repo": {"full_name": FX_REPO}}}
    for key, value in changes.items():
        if key in ("base", "head"):
            doc[key] = dict(doc[key], **value)
        else:
            doc[key] = value
    return doc


class _Recorded:
    """A recording API stub: each endpoint answers from a list of recorded responses, in order (the last
    one repeats); every call is recorded, the PUT with its exact payload."""

    def __init__(self, gets, put=None):
        self.gets = {key: list(value) if isinstance(value, list) else [value] for key, value in gets.items()}
        self.put_answer = put
        self.calls = []

    @staticmethod
    def _answer(answer):
        if isinstance(answer, BaseException):
            raise answer
        if isinstance(answer, tuple):
            return answer
        return 0, json.dumps(answer), ""

    def get(self, endpoint):
        self.calls.append(("GET", endpoint))
        answers = self.gets.get(endpoint)
        if not answers:
            return 1, "", "gh: Not Found (HTTP 404)"
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        return self._answer(answer)

    def put(self, endpoint, payload):
        self.calls.append(("PUT", endpoint, json.dumps(payload, sort_keys=True)))
        return self._answer(self.put_answer)

    def puts(self):
        return [call for call in self.calls if call[0] == "PUT"]


def _compare(behind=0, base=FX_BASE, merge_base=FX_BASE, files=FX_FILES):
    return {"behind_by": behind, "ahead_by": 1, "base_commit": {"sha": base},
            "merge_base_commit": {"sha": merge_base}, "files": files}


FX_MAINTAINER = {"name": MAINTAINER_NAME, "email": MAINTAINER_EMAIL}


def _commit(sha=FX_LANDED, parents=(FX_BASE,), tree=FX_TREE, message=FX_LANDED_MESSAGE, author=FX_MAINTAINER,
            committer=FX_MAINTAINER):
    """A commit read; author or committer None leaves that field out."""
    doc = {"sha": sha, "commit": {"tree": {"sha": tree}, "message": message},
           "parents": [{"sha": parent} for parent in parents]}
    for role, person in (("author", author), ("committer", committer)):
        if person is not None:
            doc["commit"][role] = dict(person)
    return doc


def _tip_ref(sha=FX_TIP, ref="refs/heads/main", kind="commit"):
    return {"ref": ref, "object": {"sha": sha, "type": kind}}


def _contains(behind=0, base=FX_LANDED, merge_base=FX_LANDED):
    """The compare read FX_LANDED...tip: by default the tip contains the landing commit."""
    return {"behind_by": behind, "ahead_by": 2, "base_commit": {"sha": base}, "merge_base_commit": {"sha": merge_base}}


def _gets(settings=None, pr=None, compare=None, after=None, commit=None, head_commit=None, repo=FX_REPO,
          tip=None, contains=None):
    pr_answers = [pr if pr is not None else _pr()]
    if after is not None:
        pr_answers = pr_answers * 2 + [after]
    return {"repos/" + repo: settings if settings is not None else _settings(),
            "repos/{}/pulls/7".format(repo): pr_answers,
            "repos/{}/compare/main...{}".format(repo, FX_HEAD): compare if compare is not None else _compare(),
            "repos/{}/commits/{}".format(repo, FX_LANDED): commit if commit is not None else _commit(),
            "repos/{}/commits/{}".format(repo, FX_HEAD):
                head_commit if head_commit is not None else _commit(FX_HEAD, ("aa" * 20,)),
            "repos/{}/git/ref/heads/main".format(repo): tip if tip is not None else _tip_ref(),
            "repos/{}/compare/{}...{}".format(repo, FX_LANDED, FX_TIP):
                contains if contains is not None else _contains()}


def _gate_fn(calls, main=0, head=0, post=0, commit_line=None, merge_sha_line=None, repos=None, main_raises=None,
             post_raises=None, tree=0, tree_commit_line=None, tree_raises=None):
    """A recording gate stub: calls gets each argument tuple, repos (when given) the repository each call
    was bound to; main_raises and post_raises are raised by the main-health and post-merge calls; tree and
    tree_commit_line answer the repair mode's --match-tree call, and tree_raises is raised by it."""
    def gate(repo, args):
        calls.append(tuple(args))
        if repos is not None:
            repos.append(repo)
        if args == ["--main-health"]:
            if main_raises is not None:
                raise main_raises
            return main, "RESULT: main fixture\n"
        if args[:1] == ["--main-health"]:
            if post_raises is not None:
                raise post_raises
            return post, "RESULT: post-merge fixture\n"
        if args[:1] == ["--match-tree"]:
            if tree_raises is not None:
                raise tree_raises
            return tree, (tree_commit_line or ("COMMIT: " + FX_HEAD)) + "\nRESULT: tree fixture\n"
        lines = [commit_line or ("COMMIT: " + FX_HEAD), "RESULT: head fixture"]
        if "--require-status" in args:
            lines.append(merge_sha_line or ("MERGE-SHA: " + FX_HEAD))
        return head, "\n".join(lines) + "\n"
    return gate


def _land(gets, put=None, argv=None, origin=FX_ORIGIN, **gate_kwargs):
    """(exit code, recorded api, gate calls, stdout lines, stderr lines) for one landing on fixtures."""
    api = _Recorded(gets, put if put is not None else {"merged": True, "sha": FX_LANDED, "message": "ok"})
    gate_calls, out, err = [], [], []

    def read_origin():
        if isinstance(origin, BaseException):
            raise origin
        return origin
    code = land_cli(list(argv if argv is not None else FX_ARGS), api=api, gate=_gate_fn(gate_calls, **gate_kwargs),
                    origin=read_origin, out=out.append, err=err.append)
    return code, api, gate_calls, out, err


def _merged_after():
    return _pr(merged=True, state="closed", merge_commit_sha=FX_LANDED)


def _good_put_payload():
    return json.dumps({"merge_method": "squash", "sha": FX_HEAD, "commit_title": FX_SQUASH_TITLE,
                       "commit_message": FX_SQUASH_MESSAGE}, sort_keys=True)


def _self_test_policy():
    repo = FX_REPO
    # Each row: id, method, settings, expected verdict, expected extras. The rows come in flip pairs: the
    # same settings with one value changed move the verdict across the boundary under test.
    for name, method, settings, verdict, extras in (
            ("policy/squash-only-permit", "squash", _settings(), "permit", ()),
            ("policy/merge-commit-enabled-warns", "squash", _settings(merge=True), "warn", ("merge commits",)),
            ("policy/merge-commit-flip-permit", "squash", _settings(merge=False), "permit", ()),
            ("policy/rebase-enabled-warns", "squash", _settings(rebase=True), "warn", ("rebase merges",)),
            ("policy/rebase-flip-permit", "squash", _settings(rebase=False), "permit", ()),
            ("policy/both-enabled-warns", "squash", _settings(merge=True, rebase=True), "warn",
             ("merge commits", "rebase merges")),
            ("policy/squash-disabled-refused", "squash", _settings(squash=False), "refuse", ()),
            ("policy/squash-disabled-broad-refused", "squash", _settings(squash=False, merge=True, rebase=True),
             "refuse", ()),
            ("policy/squash-disabled-flip-permit", "squash", _settings(squash=True), "permit", ()),
            ("policy/method-merge-refused-narrow", "merge", _settings(), "refuse", ()),
            ("policy/method-merge-refused-broad", "merge", _settings(merge=True, rebase=True), "refuse", ()),
            ("policy/method-rebase-refused-narrow", "rebase", _settings(), "refuse", ()),
            ("policy/method-rebase-refused-broad", "rebase", _settings(merge=True, rebase=True), "refuse", ()),
            ("policy/method-refused-before-settings", "merge", None, "refuse", ()),
            ("policy/method-unknown-refused", "fast-forward", _settings(), "refuse", ()),
            ("policy/settings-not-object-cannot", "squash", [], "cannot", ()),
            ("policy/settings-null-cannot", "squash", None, "cannot", ()),
            ("policy/field-missing-cannot", "squash", {"full_name": FX_REPO, "allow_squash_merge": True,
                                                       "allow_merge_commit": False}, "cannot", ()),
            ("policy/field-null-cannot", "squash", _settings(squash=None), "cannot", ()),
            ("policy/field-string-cannot", "squash", _settings(squash="true"), "cannot", ()),
            ("policy/field-number-cannot", "squash", _settings(merge=0), "cannot", ()),
            ("policy/field-number-flip-permit", "squash", _settings(merge=False), "permit", ()),
            ("policy/identity-mismatch-cannot", "squash", _settings(full_name="other/guardrails"), "cannot", ()),
            ("policy/identity-case-mismatch-cannot", "squash", _settings(full_name="AIQT-fixture/guardrails"),
             "cannot", ()),
            ("policy/identity-flip-permit", "squash", _settings(full_name=FX_REPO), "permit", ())):
        got = evaluate_policy(method, settings, repo)
        check(name, (got[0], got[1]) == (verdict, extras), got)
    got = evaluate_policy("squash", _settings(merge=True, rebase=True), repo)
    check("policy/warning-names-repo-and-methods",
          FX_REPO in got[2] and "merge commits and rebase merges" in got[2] and "outside this tool" in got[2]
          and "disable them" in got[2], got)


def _self_test_binding():
    for name, raw, expected in (
            ("origin/https-accepted", b"https://github.com/aiqt-fixture/guardrails\n", FX_REPO),
            ("origin/https-git-accepted", FX_ORIGIN, FX_REPO),
            ("origin/ssh-url-accepted", b"ssh://git@github.com/aiqt-fixture/guardrails.git\n", FX_REPO),
            ("origin/scp-accepted", b"git@github.com:aiqt-fixture/guardrails.git\n", FX_REPO),
            ("origin/other-host-refused", b"https://github.example.com/aiqt-fixture/guardrails\n", None),
            ("origin/credentials-refused", b"https://token@github.com/aiqt-fixture/guardrails\n", None),
            ("origin/two-urls-refused", FX_ORIGIN + FX_ORIGIN, None),
            ("origin/empty-refused", b"", None),
            ("origin/no-final-newline-refused", FX_ORIGIN[:-1], None),
            ("origin/extra-segment-refused", b"https://github.com/aiqt-fixture/guardrails/extra\n", None),
            ("origin/dot-repo-refused", b"https://github.com/aiqt-fixture/..\n", None),
            ("origin/non-ascii-refused", "https://github.com/aiqt-fixture/guardräils\n".encode("utf-8"), None)):
        try:
            got = repo_from_origin(raw)
        except CannotEvaluate:
            got = None
        check(name, got == expected, (raw, got))

    for name, argv, code in (
            ("args/method-missing-refused", _argv(method=None), EXIT_CANNOT),
            ("args/method-repeated-refused", FX_ARGS + ["--method", "squash"], EXIT_CANNOT),
            ("args/method-conflicting-refused", FX_ARGS + ["--method", "merge"], EXIT_CANNOT),
            ("args/method-merge-refused", _argv(method="merge"), EXIT_REFUSED),
            ("args/method-rebase-refused", _argv(method="rebase"), EXIT_REFUSED),
            ("args/method-unknown-refused", _argv(method="Squash"), EXIT_CANNOT),
            ("args/auto-refused", FX_ARGS + ["--auto"], EXIT_CANNOT),
            ("args/admin-refused", FX_ARGS + ["--admin"], EXIT_CANNOT),
            ("args/passthrough-refused", FX_ARGS + ["--", "--merge"], EXIT_CANNOT),
            ("args/positional-refused", FX_ARGS + ["7"], EXIT_CANNOT),
            ("args/short-head-refused", _argv(head=FX_HEAD[:12]), EXIT_CANNOT),
            ("args/upper-head-refused", _argv(head=FX_HEAD.upper()), EXIT_CANNOT),
            ("args/leading-zero-pr-refused", _argv(pr="07"), EXIT_CANNOT),
            ("args/base-missing-refused", _argv(base=None), EXIT_CANNOT),
            ("args/base-dotdot-refused", _argv(base="a..b"), EXIT_CANNOT),
            ("args/hyphen-value-refused", ["--pr", "7", "--head"] + _argv(pr=None, head=None), EXIT_CANNOT),
            ("args/train-repeated-refused", FX_ARGS + ["--train"], EXIT_CANNOT),
            ("args/base-double-slash-refused", _argv(base="a//b"), EXIT_CANNOT),
            ("args/base-not-main-refused", _argv(base="release"), EXIT_REFUSED),
            ("args/base-not-main-broad-refused", _argv(base="main-next"), EXIT_REFUSED),
            ("args/expect-base-missing-refused", _argv(expect=None), EXIT_CANNOT),
            ("args/expect-base-short-refused", _argv(expect=FX_BASE[:12]), EXIT_CANNOT),
            ("args/expect-base-repeated-refused", FX_ARGS + ["--expect-base", FX_BASE], EXIT_CANNOT),
            ("args/train-choice-missing-refused", _argv(train=None), EXIT_CANNOT),
            ("args/train-and-not-train-refused", FX_ARGS + ["--not-train"], EXIT_CANNOT),
            ("args/not-train-repeated-refused", _argv(train="--not-train", extra=["--not-train"]), EXIT_CANNOT)):
        code_got, api, gate_calls, _out, _err = _land(_gets(), argv=argv)
        check(name, (code_got, api.calls, gate_calls) == (code, [], []), (code_got, api.calls, gate_calls))


def _self_test_landing():
    endpoint_put = "repos/{}/pulls/7/merge".format(FX_REPO)

    # The permitted landing: reads, gates, fresh reads, then exactly one squash request pinned to the head.
    code, api, gates, out, err = _land(_gets(after=_merged_after()))
    order = [call[:2] for call in api.calls]
    expected_order = [("GET", "repos/" + FX_REPO), ("GET", "repos/{}/pulls/7".format(FX_REPO)),
                      ("GET", "repos/{}/compare/main...{}".format(FX_REPO, FX_HEAD)),
                      ("GET", "repos/{}/commits/{}".format(FX_REPO, FX_HEAD)),
                      ("GET", "repos/" + FX_REPO), ("GET", "repos/{}/pulls/7".format(FX_REPO)),
                      ("GET", "repos/{}/compare/main...{}".format(FX_REPO, FX_HEAD)),
                      ("GET", "repos/{}/commits/{}".format(FX_REPO, FX_HEAD)),
                      ("PUT", endpoint_put), ("GET", "repos/{}/pulls/7".format(FX_REPO)),
                      ("GET", "repos/{}/commits/{}".format(FX_REPO, FX_LANDED)),
                      ("GET", "repos/{}/commits/{}".format(FX_REPO, FX_HEAD)),
                      ("GET", "repos/{}/git/ref/heads/main".format(FX_REPO)),
                      ("GET", "repos/{}/compare/{}...{}".format(FX_REPO, FX_LANDED, FX_TIP))]
    check("land/squash-only-one-pinned-request",
          code == 0 and order == expected_order and api.puts() == [("PUT", endpoint_put, _good_put_payload())]
          and gates == [("--main-health",), (FX_HEAD, "--require-base", "main"),
                        ("--main-health", "--merge-commit", FX_LANDED)]
          and not any(line.startswith("WARNING") for line in err), (code, api.calls, gates, err))
    check("land/boundary-stated", BOUNDARY in out and any(line.startswith("TARGET: " + FX_REPO) for line in out), out)

    for name, settings in (("land/broad-merge-warns-and-lands", _settings(merge=True)),
                           ("land/broad-rebase-warns-and-lands", _settings(rebase=True)),
                           ("land/broad-both-warns-and-lands", _settings(merge=True, rebase=True))):
        code, api, _gates, _out, err = _land(_gets(settings=settings, after=_merged_after()))
        check(name, code == 0 and api.puts() == [("PUT", endpoint_put, _good_put_payload())]
              and any(line.startswith("WARNING: " + FX_REPO) for line in err), (code, api.calls, err))

    # Refusals and cannot-evaluates before the request: each sends no merge request.
    for name, gets, gate_kwargs, origin, code_expected in (
            ("land/squash-disabled-no-request", _gets(settings=_settings(squash=False)), {}, FX_ORIGIN, 1),
            ("land/settings-read-failed-cannot", _gets(settings=(1, "", "gh: Bad credentials (HTTP 401)")), {},
             FX_ORIGIN, 2),
            ("land/settings-timeout-cannot", _gets(settings=subprocess.TimeoutExpired("gh", READ_TIMEOUT)), {},
             FX_ORIGIN, 2),
            ("land/settings-not-json-cannot", _gets(settings=(0, "<html>rate limited</html>", "")), {}, FX_ORIGIN, 2),
            ("land/settings-duplicate-key-cannot",
             _gets(settings=(0, '{"full_name": "aiqt-fixture/guardrails", "allow_squash_merge": true, '
                                '"allow_squash_merge": false, "allow_merge_commit": false, '
                                '"allow_rebase_merge": false}', "")), {}, FX_ORIGIN, 2),
            ("land/settings-missing-field-cannot", _gets(settings={"full_name": FX_REPO}), {}, FX_ORIGIN, 2),
            ("land/settings-string-bool-cannot", _gets(settings=_settings(squash="true")), {}, FX_ORIGIN, 2),
            ("land/settings-other-repo-cannot", _gets(settings=_settings(full_name="other/guardrails")), {},
             FX_ORIGIN, 2),
            ("land/origin-ambiguous-cannot", _gets(), {}, FX_ORIGIN + FX_ORIGIN, 2),
            ("land/origin-other-host-cannot", _gets(), {}, b"https://gitlab.com/aiqt-fixture/guardrails\n", 2),
            ("land/origin-unreadable-cannot", _gets(), {}, CannotEvaluate("git could not read the origin"), 2),
            ("land/pr-closed-refused", _gets(pr=_pr(state="closed")), {}, FX_ORIGIN, 1),
            ("land/pr-draft-refused", _gets(pr=_pr(draft=True)), {}, FX_ORIGIN, 1),
            ("land/pr-other-base-refused", _gets(pr=_pr(base={"ref": "release"})), {}, FX_ORIGIN, 1),
            ("land/pr-other-head-refused", _gets(pr=_pr(head={"sha": "ee" * 20})), {}, FX_ORIGIN, 1),
            ("land/pr-fork-head-refused", _gets(pr=_pr(head={"repo": {"full_name": "fork/guardrails"}})), {},
             FX_ORIGIN, 1),
            ("land/pr-base-other-repo-cannot", _gets(pr=_pr(base={"repo": {"full_name": "other/guardrails"}})), {},
             FX_ORIGIN, 2),
            ("land/pr-other-number-cannot", _gets(pr=_pr(number=8)), {}, FX_ORIGIN, 2),
            ("land/pr-malformed-cannot", _gets(pr={"number": 7}), {}, FX_ORIGIN, 2),
            ("land/behind-base-refused", _gets(compare={"behind_by": 2}), {}, FX_ORIGIN, 1),
            ("land/compare-malformed-cannot", _gets(compare={"behind_by": "0"}), {}, FX_ORIGIN, 2),
            ("land/main-red-refused", _gets(), {"main": 1}, FX_ORIGIN, 1),
            ("land/main-unknown-cannot", _gets(), {"main": 2}, FX_ORIGIN, 2),
            ("land/head-ci-red-refused", _gets(), {"head": 1}, FX_ORIGIN, 1),
            ("land/head-ci-unknown-cannot", _gets(), {"head": 2}, FX_ORIGIN, 2),
            ("land/head-ci-other-commit-cannot", _gets(), {"commit_line": "COMMIT: " + "ee" * 20}, FX_ORIGIN, 2),
            ("land/pr-head-repo-null-refused", _gets(pr=_pr(head={"repo": None})), {}, FX_ORIGIN, 1),
            ("land/compare-base-missing-cannot", _gets(compare={"behind_by": 0, "ahead_by": 1}), {}, FX_ORIGIN, 2),
            ("land/compare-base-not-merge-base-cannot", _gets(compare=_compare(merge_base="11" * 20)), {},
             FX_ORIGIN, 2),
            ("land/unexpected-error-before-request-cannot",
             _gets(settings=UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")), {}, FX_ORIGIN, 2)):
        code, api, _gates, _out, _err = _land(gets, origin=origin, **gate_kwargs)
        check(name, code == code_expected and api.puts() == [], (code, api.calls, _err))

    # An adopter checkout: every read and the request spell the adopter's own repository, and recorded
    # answers for another repository are never read in its place.
    adopter = "adopter-org/their-repo"
    adopter_pr = _pr(base={"repo": {"full_name": adopter}}, head={"repo": {"full_name": adopter}})
    adopter_gets = _gets(settings=_settings(full_name=adopter), pr=adopter_pr, after=_merged_after(), repo=adopter)
    for name, gets, code_expected in (("land/adopter-target-only", adopter_gets, 0),
                                      ("land/adopter-never-reads-another-repo", _gets(), 2)):
        code, api, _gates, _out, _err = _land(gets, origin=b"git@github.com:adopter-org/their-repo.git\n")
        check(name, code == code_expected and api.calls != []
              and all(call[1] == "repos/" + adopter or call[1].startswith("repos/" + adopter + "/")
                      for call in api.calls)
              and len(api.puts()) == (1 if code_expected == 0 else 0), (code, api.calls))

    # Flips of the gate rows: the same fixture with the gate green lands.
    code, api, _gates, _out, _err = _land(_gets(after=_merged_after()), main=0, head=0)
    check("land/gates-green-flip-lands", code == 0 and len(api.puts()) == 1, (code, api.calls))

    # Train eligibility (--train): a merge-train-* head carrying the label lands; either missing refuses.
    # The explicit --not-train is the only way to skip it: the same non-train pull request then lands.
    non_train = _pr(head={"ref": "feature-x"}, labels=[])
    for name, pr, argv, code_expected in (
            ("land/train-eligible-lands", _pr(), FX_ARGS, 0),
            ("land/train-wrong-branch-refused", _pr(head={"ref": "feature-x"}), FX_ARGS, 1),
            ("land/train-label-missing-refused", _pr(labels=[]), FX_ARGS, 1),
            ("land/train-non-train-refused", non_train, FX_ARGS, 1),
            ("land/not-train-explicit-flip-lands", non_train, _argv(train="--not-train"), 0)):
        after = dict(pr, merged=True, state="closed", merge_commit_sha=FX_LANDED)
        code, api, _gates, _out, _err = _land(_gets(pr=pr, after=after), argv=argv)
        check(name, code == code_expected and len(api.puts()) == (1 if code_expected == 0 else 0), (code, api.calls))

    # The local-status requirement: forwarded to ci-status.sh, and its MERGE-SHA must name the head.
    argv = FX_ARGS + ["--require-status", "local-quality"]
    code, api, gates, _out, _err = _land(_gets(after=_merged_after()), argv=argv)
    check("land/require-status-forwarded",
          code == 0 and (FX_HEAD, "--require-base", "main", "--pr", "7", "--require-status", "local-quality") in gates,
          (code, gates))
    code, api, _gates, _out, _err = _land(_gets(), argv=argv, merge_sha_line="MERGE-SHA: " + "ee" * 20)
    check("land/require-status-other-sha-cannot", code == 2 and api.puts() == [], (code, api.calls))

    # The fresh read governs: a change between the first reads and the request refuses with no request.
    for name, gets, code_expected in (
            ("land/head-moved-during-gates-refused",
             dict(_gets(), **{"repos/{}/pulls/7".format(FX_REPO): [_pr(), _pr(head={"sha": "ee" * 20})]}), 1),
            ("land/settings-squash-disabled-before-submit-refused",
             dict(_gets(), **{"repos/" + FX_REPO: [_settings(), _settings(squash=False)]}), 1),
            ("land/settings-unreadable-before-submit-cannot",
             dict(_gets(), **{"repos/" + FX_REPO: [_settings(), (1, "", "gh: timeout")]}), 2),
            ("land/base-advanced-before-submit-refused",
             dict(_gets(), **{"repos/{}/compare/main...{}".format(FX_REPO, FX_HEAD):
                              [_compare(), _compare(behind=1)]}), 1)):
        code, api, _gates, _out, _err = _land(gets)
        check(name, code == code_expected and api.puts() == [], (code, api.calls))

    # The request outcome: a rejection is exit 1 with one request and no fallback; anything unreadable is
    # an unknown outcome (exit 2), one request, no retry.
    for name, put, code_expected, needle in (
            ("submit/rejected-405-no-fallback", (1, '{"message": "Base branch was modified"}', "gh: (HTTP 405)"), 1,
             "REFUSED"),
            ("submit/rejected-409-head-moved", (1, '{"message": "Head branch was modified"}', "gh: (HTTP 409)"), 1,
             "REFUSED"),
            ("submit/server-error-unknown", (1, '{"message": "Server Error"}', "gh: (HTTP 502)"), 2, "UNKNOWN OUTCOME"),
            ("submit/timeout-unknown", subprocess.TimeoutExpired("gh", READ_TIMEOUT), 2, "UNKNOWN OUTCOME"),
            ("submit/malformed-success-unknown", (0, "not json", ""), 2, "UNKNOWN OUTCOME"),
            ("submit/merged-false-unknown", {"merged": False, "message": "not merged"}, 2, "UNKNOWN OUTCOME"),
            ("submit/short-sha-unknown", {"merged": True, "sha": "cd" * 4}, 2, "UNKNOWN OUTCOME"),
            ("submit/gh-error-with-merged-body-unknown",
             (1, json.dumps({"merged": True, "sha": FX_LANDED}), "gh: Bad Gateway (HTTP 502)"), 2, "UNKNOWN OUTCOME"),
            ("submit/rejection-body-claims-merged-unknown",
             (1, json.dumps({"message": "conflict", "merged": True}), "gh: conflict (HTTP 409)"), 2, "UNKNOWN OUTCOME"),
            ("submit/undecodable-reply-unknown", UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"), 2,
             "UNKNOWN OUTCOME")):
        code, api, gates, _out, err = _land(_gets(after=_merged_after()), put=put)
        check(name, code == code_expected and len(api.puts()) == 1
              and all(call[0] == "GET" for call in api.calls[api.calls.index(api.puts()[0]) + 1:])
              and not any(args[:2] == ("--main-health", "--merge-commit") for args in gates)
              and any(needle in line for line in err), (code, api.calls, err))

    # After the request: the read-back, the landing commit's parents and main's push run decide.
    for name, gets, post, code_expected, needle in (
            ("after/landed-green", _gets(after=_merged_after()), 0, 0, "RESULT: LANDED:"),
            ("after/not-single-parent-refused",
             _gets(after=_merged_after(), commit=_commit(parents=(FX_BASE, FX_HEAD))), 0, 1, "NOT A SQUASH"),
            ("after/moved-base-refused", _gets(after=_merged_after(), commit=_commit(parents=("11" * 20,))), 0, 1,
             "MOVED BASE"),
            ("after/tree-differs-refused", _gets(after=_merged_after(), commit=_commit(tree="13" * 20)), 0, 1,
             "TREE DIFFERS"),
            ("after/parents-not-list-unknown",
             _gets(after=_merged_after(), commit=dict(_commit(), parents=None)), 0, 2, None),
            ("after/landing-tree-missing-unknown",
             _gets(after=_merged_after(), commit=dict(_commit(), commit={})), 0, 2, None),
            ("after/head-commit-unreadable-unknown",
             _gets(after=_merged_after(), head_commit=[_commit(FX_HEAD, ("aa" * 20,))] * 2
                   + [(1, "", "gh: Not Found (HTTP 404)")]), 0, 2, None),
            ("after/readback-not-merged-unknown", _gets(after=_pr()), 0, 2, None),
            ("after/readback-other-sha-unknown",
             _gets(after=_pr(merged=True, state="closed", merge_commit_sha="11" * 20)), 0, 2, None),
            ("after/unexpected-error-unknown",
             _gets(after=_merged_after(), commit=UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")),
             0, 2, None),
            ("after/main-red-after-merge", _gets(after=_merged_after()), 1, 1, "MAIN IS RED"),
            ("after/main-unknown-after-merge", _gets(after=_merged_after()), 2, 2, None)):
        code, api, _gates, out, err = _land(gets, post=post)
        check(name, code == code_expected and len(api.puts()) == 1
              and (needle is None or any(needle in line for line in out)), (code, out, err))

    # Flip of the final assertion: a run whose options are altered to merge after parsing never sends.
    opts = parse_args(FX_ARGS)
    opts["--method"] = "merge"
    run = _Run(_Recorded(_gets()), _gate_fn([]), lambda: FX_ORIGIN, lambda line: None, lambda line: None)
    try:
        run.submit(FX_REPO, opts, {"base": FX_BASE, "tree": FX_TREE, "text": (FX_SQUASH_TITLE, FX_SQUASH_MESSAGE)})
        refused = False
    except Refused:
        refused = True
    check("submit/final-assertion-refuses-non-squash", refused and run.api.puts() == [], run.api.calls)


def _self_test_properties():
    """Each landing property (head, base, parent, tree, message, method, and the attestation refusal):
    a row where it does not hold, before the request (no request sent) and after it (one request, a
    RESULT line, exit 1), each beside its flip, the same fixture with that one value restored, landing."""
    pulls = "repos/{}/pulls/7".format(FX_REPO)
    after_ok = _merged_after()

    def pr_reads(first, second, after=after_ok):
        return dict(_gets(after=after), **{pulls: [first, second, after]})

    landed_head_put = {"merged": True, "sha": FX_HEAD, "message": "ok"}
    many = [{"filename": "docs/f{}.md".format(index), "status": "added"} for index in range(COMPARE_FILE_CAP)]
    for name, gets, argv, put, code_expected, sent, needle in (
            # head
            ("prop/head-before-pr-other-refused", _gets(pr=_pr(head={"sha": "ee" * 20})), None, None, 1, 0,
             "not the checked head"),
            ("prop/head-before-flip-lands", _gets(pr=_pr(head={"sha": FX_HEAD}), after=after_ok), None, None, 0, 1,
             "RESULT: LANDED:"),
            ("prop/head-before-commit-read-other-cannot", _gets(head_commit=_commit("ee" * 20, ("aa" * 20,))), None,
             None, 2, 0, "another commit"),
            ("prop/head-before-commit-read-flip-lands", _gets(head_commit=_commit(FX_HEAD, ("aa" * 20,)),
                                                              after=after_ok), None, None, 0, 1, "RESULT: LANDED:"),
            ("prop/head-after-other-refused", _gets(after=_pr(merged=True, state="closed", merge_commit_sha=FX_LANDED,
                                                              head={"sha": "ee" * 20})), None, None, 1, 1,
             "MERGED AT ANOTHER HEAD"),
            ("prop/head-after-flip-lands", _gets(after=_pr(merged=True, state="closed", merge_commit_sha=FX_LANDED,
                                                           head={"sha": FX_HEAD})), None, None, 0, 1,
             "RESULT: LANDED:"),
            # base
            ("prop/base-before-expect-differs-refused", _gets(), _argv(expect="11" * 20), None, 1, 0,
             "not the expected base"),
            ("prop/base-before-main-moved-refused", _gets(compare=_compare(base="11" * 20, merge_base="11" * 20)),
             None, None, 1, 0, "not the expected base"),
            ("prop/base-before-expect-flip-lands", _gets(after=after_ok), _argv(expect=FX_BASE), None, 0, 1,
             "RESULT: LANDED:"),
            ("prop/base-before-not-main-refused", _gets(), _argv(base="release"), None, 1, 0, "only into main"),
            ("prop/base-before-main-flip-lands", _gets(after=after_ok), _argv(base="main"), None, 0, 1,
             "RESULT: LANDED:"),
            ("prop/base-after-other-refused", _gets(after=_pr(merged=True, state="closed", merge_commit_sha=FX_LANDED,
                                                              base={"ref": "release"})), None, None, 1, 1,
             "MERGED INTO ANOTHER BASE"),
            ("prop/base-after-flip-lands", _gets(after=_pr(merged=True, state="closed", merge_commit_sha=FX_LANDED,
                                                           base={"ref": "main"})), None, None, 0, 1, "RESULT: LANDED:"),
            # parent
            ("prop/parent-before-behind-refused", _gets(compare=_compare(behind=1)), None, None, 1, 0, "behind"),
            ("prop/parent-before-behind-flip-lands", _gets(compare=_compare(behind=0), after=after_ok), None, None, 0,
             1, "RESULT: LANDED:"),
            ("prop/parent-after-moved-refused", _gets(after=after_ok, commit=_commit(parents=("11" * 20,))), None,
             None, 1, 1, "MOVED BASE"),
            ("prop/parent-after-flip-lands", _gets(after=after_ok, commit=_commit(parents=(FX_BASE,))), None, None,
             0, 1, "RESULT: LANDED:"),
            # tree
            ("prop/tree-before-missing-cannot", _gets(head_commit=dict(_commit(FX_HEAD, ("aa" * 20,)), commit={})),
             None, None, 2, 0, "no full tree id"),
            ("prop/tree-after-differs-refused", _gets(after=after_ok, commit=_commit(tree="13" * 20)), None, None,
             1, 1, "TREE DIFFERS"),
            ("prop/tree-after-flip-lands", _gets(after=after_ok, commit=_commit(tree=FX_TREE)), None, None, 0, 1,
             "RESULT: LANDED:"),
            ("prop/tree-after-head-reread-differs-unknown",
             _gets(after=after_ok, head_commit=[_commit(FX_HEAD, ("aa" * 20,))] * 2
                   + [_commit(FX_HEAD, ("aa" * 20,), tree="13" * 20)]), None, None, 2, 1, "UNKNOWN OUTCOME"),
            # message
            ("prop/message-before-body-empty-refused", _gets(pr=_pr(body="")), None, None, 1, 0, "empty body"),
            ("prop/message-before-body-null-refused", _gets(pr=_pr(body=None)), None, None, 1, 0, "empty body"),
            ("prop/message-before-body-blank-refused", _gets(pr=_pr(body=" \r\n\r\n")), None, None, 1, 0,
             "empty body"),
            ("prop/message-before-body-flip-lands", _gets(pr=_pr(body=FX_BODY), after=after_ok), None, None, 0, 1,
             "RESULT: LANDED:"),
            ("prop/message-before-title-missing-cannot", _gets(pr=_pr(title=None)), None, None, 2, 0, "title"),
            ("prop/message-before-body-lone-cr-cannot", _gets(pr=_pr(body="a\rb")), None, None, 2, 0,
             "carriage return"),
            ("prop/message-before-title-changed-refused", pr_reads(_pr(), _pr(title="Another title")), None, None,
             1, 0, "title or body changed"),
            ("prop/message-before-body-changed-refused", pr_reads(_pr(), _pr(body="Another body")), None, None,
             1, 0, "title or body changed"),
            ("prop/message-before-unchanged-flip-lands", pr_reads(_pr(), _pr()), None, None, 0, 1, "RESULT: LANDED:"),
            ("prop/message-after-differs-refused", _gets(after=after_ok, commit=_commit(message="Squash of #7\n")),
             None, None, 1, 1, "MESSAGE DIFFERS"),
            ("prop/message-after-crlf-body-refused",
             _gets(after=after_ok, commit=_commit(message=FX_SQUASH_TITLE + "\n\n" + FX_BODY)), None, None, 1, 1,
             "MESSAGE DIFFERS"),
            ("prop/message-after-flip-lands", _gets(after=after_ok, commit=_commit(message=FX_LANDED_MESSAGE)), None,
             None, 0, 1, "RESULT: LANDED:"),
            ("prop/message-after-no-trailing-newline-lands",
             _gets(after=after_ok, commit=_commit(message=FX_LANDED_MESSAGE.rstrip("\n"))), None, None, 0, 1,
             "RESULT: LANDED:"),
            ("prop/message-after-missing-unknown",
             _gets(after=after_ok, commit=dict(_commit(), commit={"tree": {"sha": FX_TREE}})), None, None, 2, 1,
             "or no message; reconcile"),
            # method
            ("prop/method-before-merge-refused", _gets(), _argv(method="merge"), None, 1, 0, "squash only"),
            ("prop/method-before-squash-flip-lands", _gets(after=after_ok), _argv(method="squash"), None, 0, 1,
             "RESULT: LANDED:"),
            ("prop/method-after-head-is-landing-refused",
             _gets(after=_pr(merged=True, state="closed", merge_commit_sha=FX_HEAD),
                   head_commit=_commit(FX_HEAD, (FX_BASE,))), None, landed_head_put, 1, 1, "NOT A SQUASH"),
            ("prop/method-after-two-parents-refused", _gets(after=after_ok, commit=_commit(parents=(FX_BASE, FX_HEAD))),
             None, None, 1, 1, "NOT A SQUASH"),
            ("prop/method-after-two-parents-malformed-refused",
             _gets(after=after_ok, commit=dict(_commit(parents=(FX_BASE, FX_HEAD)), commit={})), None, None, 1, 1,
             "NOT A SQUASH"),
            ("prop/method-after-flip-lands", _gets(after=after_ok, commit=_commit()), None, None, 0, 1,
             "RESULT: LANDED:"),
            ("prop/method-after-landing-read-other-sha-unknown", _gets(after=after_ok, commit=_commit(sha="11" * 20)),
             None, None, 2, 1, "UNKNOWN OUTCOME"),
            # the RELEASING.md step 6a attestation pull request is never landed by squash
            ("prop/attestation-pr-refused",
             _gets(compare=_compare(files=FX_FILES + [{"filename": ATTESTATION_PATH, "status": "modified"}])),
             None, None, 1, 0, "step 6a"),
            ("prop/attestation-renamed-from-refused",
             _gets(compare=_compare(files=[{"filename": "x.toml", "previous_filename": ATTESTATION_PATH,
                                            "status": "renamed"}])), None, None, 1, 0, "step 6a"),
            ("prop/attestation-flip-lands",
             _gets(compare=_compare(files=FX_FILES + [{"filename": ".aiqt/manifest.toml", "status": "modified"}]),
                   after=after_ok), None, None, 0, 1, "RESULT: LANDED:"),
            ("prop/attestation-files-missing-cannot",
             _gets(compare={key: value for key, value in _compare().items() if key != "files"}), None, None, 2, 0,
             "file list"),
            ("prop/attestation-files-malformed-cannot", _gets(compare=_compare(files=[{"status": "added"}])), None,
             None, 2, 0, "malformed entry"),
            ("prop/attestation-files-not-list-cannot", _gets(compare=_compare(files={})), None, None, 2, 0,
             "file list"),
            ("prop/attestation-files-at-cap-cannot", _gets(compare=_compare(files=many)), None, None, 2, 0,
             "file list"),
            ("prop/attestation-files-below-cap-flip-lands", _gets(compare=_compare(files=many[1:]), after=after_ok),
             None, None, 0, 1, "RESULT: LANDED:")):
        code, api, _gates, out, err = _land(gets, put=put, argv=argv)
        check(name, code == code_expected and len(api.puts()) == sent
              and (sent == 0 or api.puts()[0][2] == _good_put_payload())
              and any(needle in line for line in out + err), (code, api.calls, out, err))


def _self_test_attribution():
    """The AI attribution refusal (judge_attribution): each refused form, in the body and the title (and so
    the composed squash message), refused before the gates and any request, the line named once by field
    and position and never echoed, at most ATTRIBUTION_SHOWN named and then a count; the co-author trailer
    spellings the commit-identity hook reads and an AI named only in the address (the GitHub bot noreply
    shape with an AI name, a vendor domain) refused; a break git does not end a line at, a self-closing tag
    lead, a fenced example, a Generated with line whose generator is an AI (past typographic and other
    quotes, dashes, emoji, a Markdown image, an HTML tag with attributes, underscore emphasis, an angle
    bracket, vendor and product words or a web address whose host names an AI), a vendor's product, an AI
    tool's own or a contrived file name, an excepted file, snake_case name or joined Q followed by an AI name
    or by a product after any vendor word, a name followed by a vendor word or by one further name and a
    comma before a project word, a product after a joined Q or written as a tag after a vendor word, a dot
    directory path without its closing slash, a trailer folded onto the next line and a spaced or hyphenated
    tag lead refused at their git line positions; prose that only mentions a form, a Generated with line
    naming a file, path, script, adapter or other part of the project as its generator (a vendor's product
    named so included, at the generator or later in the line, inside a path or before closing Markdown marks
    and a project word, a long such line landing in time linear in its length), a dot directory, a list of
    names before a project word,
    a snake_case name, Q joined by &, a hyphen, #, a slash or + after a vendor word, a human co-author whose name and address name no AI (prose naming an AI on the next line
    included), and a bot address naming no AI land; a
    form added while the gates ran is refused by the fresh read; the predicate
    is the pull-request check's own, and its import failing is cannot-evaluate with no traceback; and a
    mutant per predicate branch (that branch dropped from check_msg_leaks.ATTRIBUTION_BRANCHES) lets its
    refused form land, so its refusal row fails."""
    import check_msg_leaks
    robot = "\N{ROBOT FACE}"
    pulls = "repos/{}/pulls/7".format(FX_REPO)
    labels = {branch: label for branch, label, _test in check_msg_leaks.ATTRIBUTION_BRANCHES}
    body_generated = "Train of #5.\r\n\r\nGenerated with [Claude Code](https://claude.com/claude-code)\r\n"
    body_coauthor = "Train of #5.\n\nCo-Authored-By: Claude Opus <noreply@example.com>"
    body_address = "Train of #5.\n\nCo-Authored-By: Bot <209825114+claude[bot]@users.noreply.github.com>"
    body_vendor = "Train of #5.\n\nCo-authored-by: Assistant <noreply@anthropic.com>"
    body_robot = "Train of #5.\n\n" + robot + " Generated with [Claude Code](https://claude.com/claude-code)"
    body_spellings = ("Train of #5.\n\nCo-authored by: Claude <noreply@anthropic.com>\nCoauthored-by: Claude\n"
                      "Co-Authored-By Claude\nCo authored by: Claude")
    body_leads = ("Train of #5.\n\n1. Generated with Claude Code\n- [x] Generated with Claude Code\n"
                  "[Generated with Claude Code](https://claude.com/claude-code)\n"
                  ":robot: Generated with [Claude Code](https://claude.com/claude-code)")
    body_many = "Train of #5.\n\n" + "\n".join("Co-Authored-By: Claude {} <c@x>".format(n) for n in range(7))
    # A break str.splitlines reads and git does not, after the trailer name or before it: one git line each,
    # so each is named at its git line position.
    body_breaks = ("Train of #5.\n\nCo-Authored-By:\N{LINE SEPARATOR}Claude\nCo-Authored-By\x0bClaude <c@x>\n"
                   "Co-authored-by:\x85Claude\nIntro.\x1cCo-Authored-By:\x0cClaude\n"
                   "Intro.\N{PARAGRAPH SEPARATOR}Co-Authored-By: GPT-4o")
    body_self_closing = "Train of #5.\n\n<br/>Co-Authored-By: Claude\n<br />Generated with Claude Code"
    body_fenced = ("Train of #5.\n\n```\nCo-Authored-By: Claude <c@x>\nSigned-off-by: A Maintainer "
                   "<maintainer@example.com>\n```")
    body_generators = ("Train of #5.\n\nGenerated with the help of Claude\nGenerated by: `codex`\n"
                       "*Generated with Copilot*")
    # A trailer name that ends its line takes its value from the next line, as the hook and git read it: the
    # finding is the trailer-name line.
    body_folded = ("Train of #5.\n\nCo-Authored-By:\n Claude <noreply@anthropic.com>\nSigned-off-by: A Maintainer "
                   "<maintainer@example.com>\nCo-authored-by:\n\tGPT-4o <g@example.com>")
    # The generator past typographic quotes, underscore emphasis and an angle bracket, a vendor-prefixed product
    # name and a web address whose host names an AI.
    body_vendor_generators = ("Train of #5.\n\nGenerated with GitHub Copilot\n"
                              "Generated with \N{LEFT DOUBLE QUOTATION MARK}Claude Code\N{RIGHT DOUBLE QUOTATION MARK}\n"
                              "Generated with _Claude Code_\nGenerated with <https://claude.com/claude-code>\n"
                              "Generated with Amazon Q")
    body_tag_spellings = ("Train of #5.\n\n<br / >Co-Authored-By: Claude\n<my-el/>Co-Authored-By: Claude\n"
                          "< br/>Generated with Claude Code")
    # A vendor's product after its vendor word takes the file-name and adapter exceptions an AI name takes:
    # each exception form lands, while the product itself, a name that is no listed file name, a bare product
    # with a refused extension and an exception form followed by the product again are refused.
    vendor_products = ("Amazon Q", "AWS CodeWhisperer", "Google Bard", "Google Duet")
    body_vendor_products = "Train of #5.\n\n" + "\n".join(
        form.format(named) for named in vendor_products
        for form in ("Generated with {}", "Generated by {} Developer", "Generated with {}.ai", "Generated with {}.txt",
                     "Generated with {0} adapter and {0}", "Generated with {0}.py by {0}", "Generated with _{}_"))
    body_vendor_products_excepted = "Train of #5.\n\n" + "\n".join(
        form.format(named) for named in vendor_products
        for form in ("Generated with {} adapter generator", "Generated with {}.py from the schema.",
                     "Generated with {}.json as input.", "Generated by {}'s adapter template",
                     "Generated with {} template", "Generated with `{}.md` in sync"))
    # The generator past further vendor and product words, other quote marks, a dash, a robot face or sparkles
    # emoji, a Markdown image and an HTML tag with attributes; a web address whose host has a label naming an
    # AI; and a file name that is itself an AI tool or contrived, or an excepted file followed by an AI name.
    body_vendor_marks = ("Train of #5.\n\nGenerated with Microsoft 365 Copilot\nGenerated with Azure OpenAI\n"
                         "Generated with VS Code Copilot\nGenerated with Visual Studio Copilot\n"
                         "Generated with Amazon Bedrock (Claude)\nGenerated with Google Vertex AI Gemini\n"
                         "Generated with Cursor (claude-3.5-sonnet)\nGenerated with GitHub & Copilot\n"
                         "Generated with \N{DOUBLE HIGH-REVERSED-9 QUOTATION MARK}Claude Code\n"
                         "Generated with \N{LEFT CORNER BRACKET}Claude\N{RIGHT CORNER BRACKET}\n"
                         "Generated with {Claude}\nGenerated with \N{EN DASH} Claude Code\n"
                         "Generated with \N{EM DASH}Claude Code\nGenerated with " + robot + " Claude Code\n"
                         "Generated with \N{SPARKLES} Claude Code\n"
                         "Generated with ![Claude Code](https://img.shields.io/badge/x-y-z)\n"
                         "Generated with <a href=\"https://claude.com/claude-code\">Claude Code</a>\n"
                         "<p align=\"center\">Generated with Claude Code</p>")
    body_ai_hosts = ("Train of #5.\n\nGenerated with https://chat.openai.com\nGenerated with https://api.anthropic.com\n"
                     "Generated with <https://chat.openai.com/>")
    body_ai_tool_files = ("Train of #5.\n\nGenerated with copilot.lua\nGenerated with Claude.txt\nGenerated by GPT-4o.md\n"
                          "Generated with Claude...md\nGenerated with CLAUDE.md and Claude Code\n"
                          "Generated with CLAUDE.md (Claude Code)\nGenerated with CLAUDE.md, by Claude Code\n"
                          "Generated with Claude.md prompts by Claude")
    # Every site that reads an AI name or a vendor product applies the one exception set: a vendor's product
    # later in the line takes each exception the generator position gives it, and the product itself later in
    # the line is refused.
    body_later_vendor_products_excepted = "Train of #5.\n\n" + "\n".join(
        ["Generated with CLAUDE.md and Amazon Q.py as inputs.",
         "Generated with CLAUDE.md and Google Bard adapter templates."]
        + [form.format(named) for named in vendor_products
           for form in ("Generated with CLAUDE.md and {}.py as inputs.",
                        "Generated with CLAUDE.md and {} adapter templates.",
                        "Generated with CLAUDE.md and {}.json as input.",
                        "Generated with CLAUDE.md and {}'s adapter template",
                        "Generated with CLAUDE.md and `{}.md` in sync",
                        "Generated with codex.py, {0} template and {0}.py",
                        "Generated with the Claude, Gemini and {} adapters")])
    body_later_vendor_products = "Train of #5.\n\n" + "\n".join(
        form.format(named) for named in vendor_products
        for form in ("Generated with CLAUDE.md and {}", "Generated with CLAUDE.md, by {}", "Generated with CLAUDE.md ({})",
                     "Generated with CLAUDE.md and {}.txt", "Generated with CLAUDE.md and {}.ai",
                     "Generated with CLAUDE.md and _{}_", "Generated with CLAUDE.md and {0} adapter and {0}"))
    # The later read takes every vendor word the generator position takes, reads a file name past underscore
    # emphasis, and reads on after a snake_case name or a joined Q; honest lines naming Q#, Q/A or Q+A, a dot
    # directory or a list of names before a project word land.
    later_vendor_words = ("GitHub", "Google", "Microsoft", "Azure", "Amazon", "AWS", "Bedrock", "Vertex", "Cursor",
                          "Office", "365", "VS Code", "Visual Studio", "AI")
    body_later_reads_refused = "Train of #5.\n\n" + "\n".join(
        ["Generated with CLAUDE.md and {} Q".format(vendor) for vendor in later_vendor_words]
        + ["Generated with CLAUDE.md by _copilot.lua_", "Generated with CLAUDE.md by _claude.txt_",
           "Generated with claude_rules and Claude Code", "Generated with Google Q&A and Claude Code",
           "Generated with AWS Q-learning sim by Claude", "Generated with the .claude/ directory and Claude Code",
           "Generated by the Claude, Gemini and Cursor adapters and Claude", "Generated with Google Bard-era scripts",
           "Generated with Amazon Q/Claude", "Generated with codex/GPT-4o.md", "Generated with claude_rules/Claude",
           "Generated with Amazon Q/Google Bard"])
    body_honest_joined_q_directory_list = (
        "Train of #5.\n\nGenerated by the Azure Q# SDK\nGenerated with the VS Code Q# extension\n"
        "Generated with Azure Q# samples\nGenerated with Microsoft Q# compiler\nGenerated with Amazon Q/A tool\n"
        "Generated with Google Q+A sheet\nGenerated with the .claude/ directory\n"
        "Generated with CLAUDE.md and the .claude/ hooks\nGenerated by the Claude, Gemini and Cursor adapters\n"
        "Generated with _claude.md\nGenerated with CLAUDE.md and config.gemini.yaml")
    # A vendor word right after the name is no list item and one item joined with a comma is no list; a product
    # after a joined Q, a dot directory path without its closing slash, and a product written as a tag after a
    # vendor word are read; a product inside a path is read with its path, and closing Markdown marks may stand
    # before a project word.
    body_vendor_qualified_list = "Train of #5.\n\n" + "\n".join((
        "Generated with GitHub Copilot and VS Code settings", "Generated with GPT-4o and Azure OpenAI settings",
        "Generated with Gemini and Vertex AI config", "Generated with Claude and AWS Bedrock settings",
        "Generated with Claude + GitHub instructions", "Generated with ChatGPT, OpenAI templates",
        "Generated with Claude, or Copilot instructions", "Generated with ChatGPT and OpenAI templates",
        "Generated with CLAUDE.md and GitHub Copilot and VS Code settings"))
    body_joined_product_dot_path = "Train of #5.\n\n" + "\n".join((
        "Generated with Amazon Q/CodeWhisperer", "Generated with Amazon Q/Bard", "Generated with Amazon Q&Bard",
        "Generated with .claude/Claude Code", "Generated with .claude/agents/reviewer",
        "Generated with .claude/commands/release", "Generated with CLAUDE.md and .claude/Claude Code"))
    body_product_tag = "Train of #5.\n\n" + "\n".join((
        "Generated with Amazon <Q>", "Generated with Google <Bard>", "Generated with Google <Duet> AI",
        "Generated with CLAUDE.md and Amazon <Q>", "Generated with AWS <CodeWhisperer>"))
    body_product_path_or_closing_mark = "Train of #5.\n\n" + "\n".join((
        "Generated with CLAUDE.md and tools/Google-Bard.txt as inputs.",
        "Generated with CLAUDE.md and tools/Amazon-Q.lua as inputs.",
        "Generated with CLAUDE.md and src/AWS-CodeWhisperer.txt", "Generated with CLAUDE.md and notes/Google-Duet.txt",
        "Generated with CLAUDE.md and Google _Bard_ adapters", "Generated with CLAUDE.md and Google `Bard` adapters",
        "Generated with CLAUDE.md and Amazon _Q_ templates", "Generated with CLAUDE.md and Google **Duet** settings"))
    # The landing reads a long line of many vendor products in one path in time linear in its length: about the
    # CPU time of the same characters as check_msg_leaks._LINEAR_COPIES lines that much shorter.
    copies = check_msg_leaks._LINEAR_COPIES
    long_path = "Generated with CLAUDE.md and " + "Google-Bard/" * (150 * copies) + "x.py"
    body_long_path = "Train of #5.\n\n" + long_path
    body_short_paths = "Train of #5.\n\n" + "\n".join(
        ["Generated with CLAUDE.md and " + "Google-Bard/" * 150 + "x.py"] * copies)

    def land_text(title, body, first=None):
        """One landing whose pull request carries title and body (first, when given, is the read before the
        gates), its landing commit carrying the message the request asks for."""
        message = "{} (#7)\n\n{}\n".format(title.strip(), body.replace("\r\n", "\n").rstrip())
        gets = _gets(pr=_pr(title=title, body=body), after=_merged_after(), commit=_commit(message=message))
        if first is not None:
            gets[pulls] = [first, _pr(title=title, body=body), _merged_after()]
        return _land(gets)

    def refused(result, needles, hidden, absent=("the squash message",)):
        """Refused before any request, every needle named, nothing hidden echoed and, since each line counts
        once, no title or body line named again as a squash message line."""
        code, api, _gates, out, err = result
        text = "\n".join(out + err)
        return (code == 1 and api.puts() == [] and "nothing was merged" in text and hidden not in text.lower()
                and all(needle in text for needle in needles) and not any(word in text for word in absent))

    def body_lines(branch_positions):
        return tuple("the pull request body line {} ({})".format(position, labels[branch])
                     for position, branch in branch_positions)

    check("attribution/predicate-shared-with-msg-leaks",
          ai_attribution_lines is check_msg_leaks.ai_attribution_lines
          and set(labels) == {"generated-with", "co-author-ai-name", "co-author-ai-address",
                              "robot-generated-with"}, sorted(labels))
    for name, title, body, needles, hidden in (
            ("attribution/body-generated-with-refused", FX_TITLE, body_generated,
             body_lines(((3, "generated-with"),)), "claude"),
            ("attribution/body-co-author-ai-name-refused", FX_TITLE, body_coauthor,
             body_lines(((3, "co-author-ai-name"),)), "opus"),
            ("attribution/body-co-author-ai-address-refused", FX_TITLE, body_address,
             body_lines(((3, "co-author-ai-address"),)), "209825114"),
            ("attribution/body-vendor-noreply-refused", FX_TITLE, body_vendor,
             body_lines(((3, "co-author-ai-address"),)), "assistant"),
            ("attribution/vendor-person-address-refused", FX_TITLE,
             "Train of #5.\n\nCo-Authored-By: A Person <a.person@anthropic.com>",
             body_lines(((3, "co-author-ai-address"),)), "a.person"),
            ("attribution/hook-trailer-spellings-refused", FX_TITLE, body_spellings,
             body_lines(((3, "co-author-ai-name"), (4, "co-author-ai-name"), (5, "co-author-ai-name"),
                         (6, "co-author-ai-name"))), "claude"),
            ("attribution/body-lead-marks-refused", FX_TITLE, body_leads,
             body_lines(((3, "generated-with"), (4, "generated-with"), (5, "generated-with"),
                         (6, "robot-generated-with"))), "claude"),
            ("attribution/body-robot-generated-with-refused", FX_TITLE, body_robot,
             body_lines(((3, "robot-generated-with"),)), "claude"),
            ("attribution/title-refused", "Generated with Claude", FX_BODY,
             ("the pull request title line 1 ({})".format(labels["generated-with"]),), "claude"),
            ("attribution/body-quoted-lowercase-refused", FX_TITLE, "Train of #5.\n\n  > co-authored-by: claude <c@x>\n",
             body_lines(((3, "co-author-ai-name"),)), "claude"),
            ("attribution/body-later-line-position-named", FX_TITLE,
             "Train of #5.\n\nReviewed in #5.\n\nNotes.\n\nCo-Authored-By: GPT-4o <x@y>",
             body_lines(((7, "co-author-ai-name"),)), "gpt"),
            ("attribution/at-most-five-then-count", FX_TITLE, body_many,
             body_lines(((7, "co-author-ai-name"),)) + ("; and 2 more;",), "claude"),
            ("attribution/body-break-git-does-not-end-a-line-refused", FX_TITLE, body_breaks,
             body_lines(((3, "co-author-ai-name"), (4, "co-author-ai-name"), (5, "co-author-ai-name"),
                         (6, "co-author-ai-name"), (7, "co-author-ai-name"))), "claude"),
            ("attribution/body-self-closing-tag-lead-refused", FX_TITLE, body_self_closing,
             body_lines(((3, "co-author-ai-name"), (4, "generated-with"))), "claude"),
            ("attribution/body-fenced-example-refused", FX_TITLE, body_fenced,
             body_lines(((4, "co-author-ai-name"),)), "claude"),
            ("attribution/body-generator-named-ai-refused", FX_TITLE, body_generators,
             body_lines(((3, "generated-with"), (4, "generated-with"), (5, "generated-with"))), "codex"),
            ("attribution/body-folded-trailer-refused", FX_TITLE, body_folded,
             body_lines(((3, "co-author-ai-name"), (6, "co-author-ai-name"))), "claude"),
            ("attribution/body-vendor-quoted-generator-refused", FX_TITLE, body_vendor_generators,
             body_lines(((3, "generated-with"), (4, "generated-with"), (5, "generated-with"), (6, "generated-with"),
                         (7, "generated-with"))), "claude"),
            ("attribution/body-tag-spellings-lead-refused", FX_TITLE, body_tag_spellings,
             body_lines(((3, "co-author-ai-name"), (4, "co-author-ai-name"), (5, "generated-with"))), "claude"),
            ("attribution/body-vendor-product-refused", FX_TITLE, body_vendor_products,
             body_lines(tuple((position, "generated-with") for position in range(3, 8))) + ("; and 23 more;",),
             "amazon"),
            ("attribution/body-vendor-word-and-mark-generator-refused", FX_TITLE, body_vendor_marks,
             body_lines(tuple((position, "generated-with") for position in range(3, 8))) + ("; and 13 more;",),
             "claude"),
            ("attribution/body-ai-host-label-refused", FX_TITLE, body_ai_hosts,
             body_lines(((3, "generated-with"), (4, "generated-with"), (5, "generated-with"))), "openai"),
            ("attribution/body-ai-tool-file-name-refused", FX_TITLE, body_ai_tool_files,
             body_lines(tuple((position, "generated-with") for position in range(3, 8))) + ("; and 3 more;",),
             "claude"),
            ("attribution/body-later-vendor-product-refused", FX_TITLE, body_later_vendor_products,
             body_lines(tuple((position, "generated-with") for position in range(3, 8))) + ("; and 23 more;",),
             "amazon"),
            ("attribution/body-later-read-vendor-word-snake-or-joined-q-refused", FX_TITLE, body_later_reads_refused,
             body_lines(tuple((position, "generated-with") for position in range(3, 8))) + ("; and 21 more;",),
             "claude"),
            ("attribution/body-vendor-word-after-name-or-comma-list-refused", FX_TITLE, body_vendor_qualified_list,
             body_lines(tuple((position, "generated-with") for position in range(3, 8))) + ("; and 4 more;",),
             "copilot"),
            ("attribution/body-product-after-joined-q-or-dot-path-name-refused", FX_TITLE,
             body_joined_product_dot_path,
             body_lines(tuple((position, "generated-with") for position in range(3, 8))) + ("; and 2 more;",),
             "bard"),
            ("attribution/body-product-tag-after-vendor-word-refused", FX_TITLE, body_product_tag,
             body_lines(tuple((position, "generated-with") for position in range(3, 8))), "bard")):
        result = land_text(title, body)
        check(name, refused(result, needles, hidden, ("the squash message", "body line 8 (", "body line 9 ("))
              and result[2] == [], (result[0], result[1].calls, result[4]))
    for name, title, body in (
            ("attribution/prose-backquoted-forms-lands", FX_TITLE,
             "Refuse AI attribution lines.\n\nThe commit-identity rule refuses a `Co-Authored-By: Claude` trailer "
             "and a `Generated with [Claude Code]` line.\n`" + robot + " Generated with [Claude Code]` is refused "
             "too.\n"),
            ("attribution/prose-mid-sentence-lands", FX_TITLE,
             "This change makes merge_pr.py refuse a Generated with line naming Claude and a Co-Authored-By "
             "trailer naming an AI."),
            ("attribution/title-prose-lands", "Refuse Generated with lines naming Claude", FX_BODY),
            ("attribution/human-co-author-lands", FX_TITLE,
             "Train of #5.\n\nCo-Authored-By: A Maintainer <maintainer@example.com>"),
            ("attribution/human-co-author-noreply-spelling-lands", FX_TITLE,
             "Train of #5.\n\nCo-authored by: A Maintainer <12345+maintainer@users.noreply.github.com>"),
            ("attribution/generated-naming-no-ai-lands", FX_TITLE,
             "Train of #5.\n\nGenerated with care by the maintainer."),
            ("attribution/robot-without-generated-lands", FX_TITLE,
             "Train of #5.\n\n" + robot + " Reviewed by the maintainer."),
            ("attribution/generator-naming-no-ai-lands", FX_TITLE,
             "Train of #5.\n\nGenerated with tools/gen_claude.py; CLAUDE.md and GEMINI.md regenerated\n"
             "Generated by tools/gen_adapters.py into .github/copilot-instructions.md\n"
             "1. Generated with/by lines naming an AI tool (Claude, Codex) are refused\n"
             "Generated with protoc from schemas stored beside CLAUDE.md."),
            ("attribution/generator-file-or-adapter-lands", FX_TITLE,
             "Train of #5.\n\nGenerated with CLAUDE.md as the source\nGenerated by codex.py from the schema.\n"
             "Generated with copilot-instructions.md in sync\nGenerated with `CLAUDE.md` as input.\n"
             "Generated by the Claude adapter generator (tools/gen_claude.py)\nGenerated with GitHub Actions"),
            ("attribution/vendor-product-file-or-adapter-lands", FX_TITLE, body_vendor_products_excepted),
            ("attribution/later-vendor-product-file-or-adapter-lands", FX_TITLE, body_later_vendor_products_excepted),
            ("attribution/joined-q-dot-directory-or-name-list-lands", FX_TITLE, body_honest_joined_q_directory_list),
            ("attribution/later-product-in-path-or-before-closing-mark-lands", FX_TITLE,
             body_product_path_or_closing_mark),
            ("attribution/generator-project-part-lands", FX_TITLE,
             "Train of #5.\n\nGenerated with the Claude template\nGenerated with the Codex config\n"
             "Generated by the Claude generator (tools/gen_claude.py)\nGenerated by the Copilot instructions generator\n"
             "Generated by Claude settings sync\nGenerated with claude.jsonc\nGenerated with claude.mustache\n"
             "Generated with claude.tf\nGenerated with CLAUDE.md.in\nGenerated with claude.svg\n"
             "Generated with claude/rules.md\nGenerated with Claude/CLAUDE.md\nGenerated with claude_rules\n"
             "Generated by gemini_config template\nGenerated with Google Q&A export\nGenerated with AWS Q-learning sim"),
            ("attribution/honest-trailer-then-ai-prose-lands", FX_TITLE,
             "Train of #5.\n\nCo-Authored-By: A Maintainer <maintainer@example.com>\nClaude wrote the tests."),
            ("attribution/bot-address-naming-no-ai-lands", FX_TITLE,
             "Train of #5.\n\nCo-Authored-By: Helper <12345+helper[bot]@users.noreply.github.com>")):
        code, api, _gates, out, err = land_text(title, body)
        sent = [json.loads(call[2]) for call in api.puts()]
        check(name, code == 0 and len(sent) == 1 and sent[0]["commit_message"] == body.replace("\r\n", "\n").rstrip()
              and sent[0]["commit_title"] == title + " (#7)", (code, api.calls, out, err))
    landed = []
    ratio = check_msg_leaks._cpu_ratio(lambda body: landed.append(land_text(FX_TITLE, body)[0]), body_short_paths,
                                       body_long_path)
    check("attribution/long-path-line-lands-in-linear-time",
          landed == [0] * 6 and ratio <= check_msg_leaks._LINEAR_RATIO_BOUND, (landed, ratio))
    result = land_text(FX_TITLE, body_coauthor, first=_pr())
    check("attribution/added-while-gates-ran-refused",
          refused(result, ("the pull request body line 3 ({})".format(labels["co-author-ai-name"]),), "opus")
          and result[2] == [("--main-health",), (FX_HEAD, "--require-base", "main")], (result[0], result[2], result[4]))
    # A title holding a line boundary other than LF or CR (here a leading LINE SEPARATOR, which str.strip
    # drops, so the title's line would shift in the composed message and be named twice) is malformed:
    # cannot evaluate before any gate or request, and no line is named.
    code, api, gates_run, out, err = land_text(" \N{LINE SEPARATOR}Generated with Claude", FX_BODY)
    shown = "\n".join(out + err)
    check("attribution/title-line-separator-cannot-evaluate",
          code == 2 and api.puts() == [] and gates_run == [] and "no usable one-line title" in shown
          and "line 1 (" not in shown and "line 2 (" not in shown, (code, api.calls, err))
    # The mutants: each branch dropped in turn from the shared predicate; its refused form must then land.
    saved = check_msg_leaks.ATTRIBUTION_BRANCHES
    for name, branch, body in (
            ("attribution/mutant-generated-with-reverted-lands", "generated-with", body_generated),
            ("attribution/mutant-co-author-ai-name-reverted-lands", "co-author-ai-name", body_coauthor),
            ("attribution/mutant-co-author-ai-address-reverted-lands", "co-author-ai-address", body_address),
            ("attribution/mutant-robot-generated-with-reverted-lands", "robot-generated-with", body_robot)):
        mutant = tuple(row for row in saved if row[0] != branch)
        check_msg_leaks.ATTRIBUTION_BRANCHES = mutant
        try:
            code, api, _gates, out, err = land_text(FX_TITLE, body)
        finally:
            check_msg_leaks.ATTRIBUTION_BRANCHES = saved
        check(name, len(mutant) == len(saved) - 1 and code == 0 and len(api.puts()) == 1, (code, api.calls, err))
    # An import of the predicate that fails runs nothing: this file alone in an empty directory (so
    # check_msg_leaks cannot be found) exits 2, cannot evaluate, with no traceback and nothing on stdout.
    import tempfile
    with tempfile.TemporaryDirectory() as alone:
        copy = Path(alone) / "merge_pr.py"
        copy.write_bytes(Path(__file__).read_bytes())
        proc = subprocess.run([sys.executable, "-I", "-B", str(copy), "--self-test"], capture_output=True,
                              encoding="utf-8", errors="replace", timeout=READ_TIMEOUT)
    check("attribution/predicate-import-failure-cannot-evaluate",
          proc.returncode == 2 and proc.stdout == "" and "Traceback" not in proc.stderr
          and "cannot load the AI attribution predicate" in proc.stderr and "(cannot evaluate)" in proc.stderr,
          (proc.returncode, proc.stdout[-300:], proc.stderr[-300:]))


def _self_test_exit_paths():
    """Every exit path bound and checked: an interruption or other BaseException at each phase (before any
    read, before the request, during the gates, during the request, during each post-merge read, during
    the post-merge gate) ends in exit 2 worded by the phase, each beside its flip, the same fixture
    uninterrupted, landing; main must contain the landing commit at its tip as read after the wait; a moved
    parent and a different tree are each reported on their own line; the gates are bound to the validated
    repository; the settings warning does not claim a landing."""
    landed = "repos/{}/commits/{}".format(FX_REPO, FX_LANDED)
    tip_read = "repos/{}/git/ref/heads/main".format(FX_REPO)
    contains_read = "repos/{}/compare/{}...{}".format(FX_REPO, FX_LANDED, FX_TIP)
    nothing = "nothing was merged"
    unknown = "UNKNOWN OUTCOME"
    for name, gets, put, gate_kwargs, origin, code_expected, sent, needle in (
            ("interrupt/origin-read-cannot", _gets(after=_merged_after()), None, {}, KeyboardInterrupt(), 2, 0,
             nothing),
            ("interrupt/settings-read-cannot", _gets(settings=KeyboardInterrupt(), after=_merged_after()), None,
             {}, FX_ORIGIN, 2, 0, nothing),
            ("interrupt/main-gate-cannot", _gets(after=_merged_after()), None, {"main_raises": KeyboardInterrupt()},
             FX_ORIGIN, 2, 0, nothing),
            ("interrupt/before-request-system-exit-cannot",
             dict(_gets(after=_merged_after()), **{"repos/" + FX_REPO: [_settings(), SystemExit(0)]}), None, {},
             FX_ORIGIN, 2, 0, nothing),
            ("interrupt/during-request-unknown", _gets(after=_merged_after()), KeyboardInterrupt(), {}, FX_ORIGIN, 2,
             1, "squash request for #7 was sent"),
            ("interrupt/during-request-system-exit-unknown", _gets(after=_merged_after()), SystemExit(0), {},
             FX_ORIGIN, 2, 1, "squash request for #7 was sent"),
            ("interrupt/readback-unknown",
             dict(_gets(), **{"repos/{}/pulls/7".format(FX_REPO): [_pr(), _pr(), KeyboardInterrupt()]}), None, {},
             FX_ORIGIN, 2, 1, "merged as " + FX_LANDED),
            ("interrupt/landing-read-unknown", dict(_gets(after=_merged_after()), **{landed: KeyboardInterrupt()}),
             None, {}, FX_ORIGIN, 2, 1, "merged as " + FX_LANDED),
            ("interrupt/post-merge-gate-unknown", _gets(after=_merged_after()), None,
             {"post_raises": KeyboardInterrupt()}, FX_ORIGIN, 2, 1, "merged as " + FX_LANDED),
            ("interrupt/main-tip-read-unknown", dict(_gets(after=_merged_after()), **{tip_read: KeyboardInterrupt()}),
             None, {}, FX_ORIGIN, 2, 1, "merged as " + FX_LANDED),
            ("interrupt/containment-read-unknown",
             dict(_gets(after=_merged_after()), **{contains_read: SystemExit(0)}), None, {}, FX_ORIGIN, 2, 1,
             "merged as " + FX_LANDED),
            ("interrupt/flip-uninterrupted-lands", _gets(after=_merged_after()), None, {}, FX_ORIGIN, 0, 1,
             "RESULT: LANDED:"),
            # main must contain the landing at its tip, read after the post-merge gate
            ("after/main-contains-landing-lands", _gets(after=_merged_after(), contains=_contains()), None, {},
             FX_ORIGIN, 0, 1, "contains it) and main's push run for it is green"),
            ("after/main-tip-is-landing-lands",
             dict(_gets(after=_merged_after(), tip=_tip_ref(FX_LANDED)),
                  **{"repos/{}/compare/{}...{}".format(FX_REPO, FX_LANDED, FX_LANDED): _contains(behind=0)}), None,
             {}, FX_ORIGIN, 0, 1, "RESULT: LANDED:"),
            ("after/main-rewritten-not-on-main-refused",
             _gets(after=_merged_after(), contains=_contains(behind=1, merge_base="77" * 20)), None, {}, FX_ORIGIN,
             1, 1, "RESULT: LANDED, NOT ON MAIN"),
            ("after/main-tip-unreadable-cannot", _gets(after=_merged_after(), tip=(1, "", "gh: (HTTP 502)")), None,
             {}, FX_ORIGIN, 2, 1, "still contains"),
            ("after/main-tip-other-ref-cannot", _gets(after=_merged_after(), tip=_tip_ref(ref="refs/heads/dev")),
             None, {}, FX_ORIGIN, 2, 1, "still contains"),
            ("after/main-tip-not-commit-cannot", _gets(after=_merged_after(), tip=_tip_ref(kind="tag")), None, {},
             FX_ORIGIN, 2, 1, "still contains"),
            ("after/containment-unreadable-cannot", _gets(after=_merged_after(), contains=(1, "", "gh: timeout")),
             None, {}, FX_ORIGIN, 2, 1, "still contains"),
            ("after/containment-other-base-cannot", _gets(after=_merged_after(), contains=_contains(base="11" * 20)),
             None, {}, FX_ORIGIN, 2, 1, "still contains"),
            ("after/containment-inconsistent-cannot",
             _gets(after=_merged_after(), contains=_contains(behind=0, merge_base="77" * 20)), None, {}, FX_ORIGIN,
             2, 1, "still contains")):
        code, api, gates, out, err = _land(gets, put=put, origin=origin, **gate_kwargs)
        lines = out + err
        check(name, code == code_expected and len(api.puts()) == sent
              and any(needle in line for line in lines)
              and (code_expected == 0) == any(line.startswith("RESULT: LANDED:") for line in lines)
              and (code_expected != 2 or sent == 0 or any(unknown in line for line in err)
                   or any("ERROR: cannot evaluate whether" in line for line in err)),
              (code, api.calls, gates, out, err))
    # The containment is read only after the post-merge gate is green: a red or unevaluable gate reads no tip.
    for name, post, code_expected in (("after/red-gate-reads-no-tip", 1, 1), ("after/unknown-gate-reads-no-tip", 2, 2),
                                      ("after/green-gate-reads-tip-flip", 0, 0)):
        code, api, _gates, _out, _err = _land(_gets(after=_merged_after()), post=post)
        read_tip = any(call[1] == tip_read for call in api.calls)
        check(name, code == code_expected and read_tip == (code_expected == 0), (code, api.calls))

    # A moved parent and a different tree are separate facts, each on its own RESULT line.
    moved = ("11" * 20,)
    for name, commit, moved_line, tree_line in (
            ("after/moved-parent-same-tree-no-tree-claim", _commit(parents=moved), True, False),
            ("after/moved-parent-other-tree-both-reported", _commit(parents=moved, tree="13" * 20), True, True),
            ("after/checked-parent-other-tree-tree-only", _commit(tree="13" * 20), False, True),
            ("after/checked-parent-same-tree-flip-lands", _commit(), False, False)):
        code, _api, _gates, out, _err = _land(_gets(after=_merged_after(), commit=commit))
        got = (code, any("MOVED BASE" in line for line in out), any("TREE DIFFERS" in line for line in out),
               any("tree was not" in line for line in out))
        check(name, got == (0 if not (moved_line or tree_line) else 1, moved_line, tree_line, False), (got, out))

    # Every gate call is bound to the validated repository, the adopter's own included.
    adopter = "adopter-org/their-repo"
    adopter_pr = _pr(base={"repo": {"full_name": adopter}}, head={"repo": {"full_name": adopter}})
    for name, gets, origin, repo in (
            ("land/gates-bound-to-validated-repo", _gets(after=_merged_after()), FX_ORIGIN, FX_REPO),
            ("land/gates-bound-to-adopter-repo",
             _gets(settings=_settings(full_name=adopter), pr=adopter_pr, after=_merged_after(), repo=adopter),
             b"git@github.com:adopter-org/their-repo.git\n", adopter)):
        repos = []
        code, _api, gates, _out, _err = _land(gets, origin=origin, repos=repos)
        check(name, code == 0 and len(repos) == len(gates) == 3 and set(repos) == {repo}, (code, repos, gates))

    # The settings warning states what the settings permit, not that a landing happened.
    warning = evaluate_policy("squash", _settings(merge=True), FX_REPO)[2]
    check("policy/warning-claims-no-landing",
          "proceeds" not in warning and "lands" not in warning
          and "only if every check before the request passes" in warning
          and "only exit 0 confirms the landing" in warning, warning)


def _self_test_live_argv():
    """The live wrappers' command lines, with subprocess.run replaced by a recorder for the duration (no
    child process starts and nothing reaches the network): every gh call pins --hostname github.com and the
    API headers, the PUT sends the payload on stdin, and the origin read asks git for every URL."""
    recorded = []

    def fake_run(argv, **kwargs):
        recorded.append((list(argv), kwargs.get("input")))
        return subprocess.CompletedProcess(argv, 0, stdout=b"" if not kwargs.get("text") else "", stderr="")
    from unittest import mock
    payload = squash_payload(parse_args(FX_ARGS), {"text": (FX_SQUASH_TITLE, FX_SQUASH_MESSAGE)})
    with mock.patch.object(subprocess, "run", fake_run):
        api = _GhApi()
        api.get("repos/" + FX_REPO)
        api.put("repos/{}/pulls/7/merge".format(FX_REPO), payload)
        _live_origin()
    pinned = ["gh", "api", "--hostname", "github.com", "-H", API_HEADERS[0], "-H", API_HEADERS[1]]
    check("live/gh-calls-pin-hostname-and-headers",
          len(recorded) == 3 and recorded[0][0] == pinned + ["--method", "GET", "repos/" + FX_REPO]
          and recorded[1][0] == pinned + ["--method", "PUT", "repos/{}/pulls/7/merge".format(FX_REPO), "--input", "-"]
          and json.loads(recorded[1][1]) == {"merge_method": "squash", "sha": FX_HEAD,
                                             "commit_title": FX_SQUASH_TITLE,
                                             "commit_message": FX_SQUASH_MESSAGE}, recorded)
    check("live/origin-read-asks-for-every-url",
          len(recorded) == 3 and recorded[2][0][-4:] == ["remote", "get-url", "--all", "origin"], recorded)

    # The gate child: under an ambient environment that names another host and repository, and under one
    # that names none (the flip), its command line pins the host and its environment fixes the host and the
    # validated repository; a repository this tool did not validate starts no child (cannot evaluate).
    gate_runs = []

    def fake_gate_run(argv, **kwargs):
        gate_runs.append((list(argv), kwargs.get("env")))
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
    hostile = {"GH_HOST": "ghe.example.invalid", "GH_REPO": "other/repo", "CI_STATUS_REPO": "other/repo"}
    script = str(ROOT / CI_STATUS_REL)
    for name, ambient, clear in (("live/gate-pins-host-and-repo-over-ambient", hostile, False),
                                 ("live/gate-pins-host-and-repo-flip-clean-env", {}, True)):
        del gate_runs[:]
        with mock.patch.dict(os.environ, ambient, clear=clear), mock.patch.object(subprocess, "run", fake_gate_run):
            _live_gate(FX_REPO, ["--main-health"])
        argv, env = gate_runs[0] if len(gate_runs) == 1 else ([], None)
        check(name, argv == ["bash", script, GATE_HOST_OPTION, API_HOST, "--main-health"] and isinstance(env, dict)
              and env.get("GH_HOST") == API_HOST and "GH_REPO" not in env and env.get("CI_STATUS_REPO") == FX_REPO,
              gate_runs)
    for name, repo, started in (("live/gate-unvalidated-repo-refused", "not a repository", False),
                                ("live/gate-other-host-repo-refused", "ghe.example.invalid/x/y", False),
                                ("live/gate-validated-repo-flip-starts", FX_REPO, True)):
        del gate_runs[:]
        with mock.patch.object(subprocess, "run", fake_gate_run):
            try:
                _live_gate(repo, ["--main-health"])
                refused = False
            except CannotEvaluate:
                refused = True
        check(name, refused != started and len(gate_runs) == (1 if started else 0), (refused, gate_runs))


def _self_test_repair():
    """THE RED-MAIN REPAIR MODE: with --repair-red-main a green train on main's tip lands on a red main;
    it is refused on a green main, a red train run (on the head or on its tree), a base that is not main's
    tip, a pull request that is not a train, and by every other normal gate; the normal path still refuses
    a red main and never runs the repair mode's tree gate or tip read; the post-merge check still reports;
    the repair mode's NOTE line follows the main-health gate's unchanged output only when that gate is red."""
    endpoint_put = "repos/{}/pulls/7/merge".format(FX_REPO)
    tip_read = "repos/{}/git/ref/heads/main".format(FX_REPO)
    tree_gate = ("--match-tree", "--head", FX_HEAD)
    repair = FX_ARGS + [REPAIR_OPTION]
    non_train = _pr(head={"ref": "feature-x"}, labels=[])

    def repair_gets(tip=FX_BASE, **changes):
        """The fixture with main's tip read twice: before the request (the repair mode's tip condition)
        and after the post-merge gate (the containment read)."""
        gets = _gets(after=_merged_after(), **changes)
        gets[tip_read] = [tip if isinstance(tip, (tuple, dict, BaseException)) else _tip_ref(tip), _tip_ref()]
        return gets

    # The repair landing: every normal read and gate, the tree gate, the tip read, then the one request.
    code, api, gates, out, err = _land(repair_gets(), argv=repair, main=1)
    order = [call[:2] for call in api.calls]
    check("repair/green-train-on-red-main-lands",
          code == 0 and api.puts() == [("PUT", endpoint_put, _good_put_payload())]
          and gates == [("--main-health",), (FX_HEAD, "--require-base", "main"), tree_gate,
                        ("--main-health", "--merge-commit", FX_LANDED)]
          and order[8] == ("GET", tip_read) and order[9] == ("PUT", endpoint_put)
          and any(line.startswith("RESULT: LANDED:") for line in out), (code, api.calls, gates, out, err))
    check("repair/mode-recorded-in-output",
          code == 0 and REPAIR_MODE_LINE in out and out.index(REPAIR_MODE_LINE) == out.index(BOUNDARY) + 1
          and any(line.startswith("MERGED: ") and REPAIR_OPTION in line for line in out), out)
    # The main-health gate's echoed output is shown unchanged, and the NOTE line follows it at once.
    check("repair/red-main-note-beside-gate-output",
          code == 0 and "  | RESULT: main fixture" in out and out.count(REPAIR_RED_NOTE) == 1
          and out.index(REPAIR_RED_NOTE) == out.index("  | RESULT: main fixture") + 1, out)
    # --require-status applies unchanged in the repair mode: forwarded to the head gate, before the tree gate.
    code, api, gates, out, err = _land(repair_gets(), argv=repair + ["--require-status", "local-quality"], main=1)
    check("repair/require-status-forwarded-lands",
          code == 0 and api.puts() == [("PUT", endpoint_put, _good_put_payload())]
          and gates == [("--main-health",),
                        (FX_HEAD, "--require-base", "main", "--pr", "7", "--require-status", "local-quality"),
                        tree_gate, ("--main-health", "--merge-commit", FX_LANDED)], (code, api.calls, gates, out, err))
    head_commit = "repos/{}/commits/{}".format(FX_REPO, FX_HEAD)
    head_reads = [_commit(FX_HEAD, ("aa" * 20,), tree="13" * 20), _commit(FX_HEAD, ("aa" * 20,))]
    same_reads = [_commit(FX_HEAD, ("aa" * 20,))] * 2
    interrupted_before = "an unexpected KeyboardInterrupt before the merge request; nothing was merged"

    for name, gets, argv, gate_kwargs, code_expected, sent, needle in (
            # the red condition: main's newest push run must be red
            ("repair/green-main-refused", repair_gets(), repair, {"main": 0}, 1, 0, "main is green"),
            ("repair/main-unknown-cannot", repair_gets(), repair, {"main": 2}, 2, 0, "cannot be evaluated"),
            ("repair/red-main-flip-lands", repair_gets(), repair, {"main": 1}, 0, 1, "RESULT: LANDED:"),
            # the green condition: the train's own run on the head, and no failed run on its tree
            ("repair/train-head-run-red-refused", repair_gets(), repair, {"main": 1, "head": 1}, 1, 0,
             "head's CI does not pass"),
            ("repair/train-head-run-unknown-cannot", repair_gets(), repair, {"main": 1, "head": 2}, 2, 0,
             "head's CI cannot be evaluated"),
            ("repair/train-tree-failed-run-refused", repair_gets(), repair, {"main": 1, "tree": 1}, 1, 0,
             "no failed run on the same tree"),
            ("repair/train-tree-unknown-cannot", repair_gets(), repair, {"main": 1, "tree": 2}, 2, 0,
             "tree runs cannot be evaluated"),
            ("repair/train-tree-other-commit-cannot", repair_gets(), repair,
             {"main": 1, "tree_commit_line": "COMMIT: " + "ee" * 20}, 2, 0, "--match-tree did not report"),
            # a timeout or an interruption in the tree gate: cannot evaluate, nothing sent
            ("repair/train-tree-gate-timeout-cannot", repair_gets(), repair,
             {"main": 1, "tree_raises": subprocess.TimeoutExpired("ci-status.sh", GATE_TIMEOUT)}, 2, 0,
             "head tree: tools/ci-status.sh did not finish in time; nothing was merged"),
            ("repair/train-tree-gate-interrupted-cannot", repair_gets(), repair,
             {"main": 1, "tree_raises": KeyboardInterrupt()}, 2, 0, interrupted_before),
            ("repair/train-tree-green-flip-lands", repair_gets(), repair, {"main": 1, "tree": 0}, 0, 1,
             "RESULT: LANDED:"),
            # the tip condition: the pull request's base is main's current tip
            ("repair/base-not-main-tip-refused", repair_gets(tip="11" * 20), repair, {"main": 1}, 1, 0,
             "not the pull request's base"),
            ("repair/main-tip-unreadable-cannot", repair_gets(tip=(1, "", "gh: (HTTP 502)")), repair, {"main": 1},
             2, 0, "main tip (repair)"),
            ("repair/main-tip-other-ref-cannot", repair_gets(tip=_tip_ref(FX_BASE, ref="refs/heads/dev")), repair,
             {"main": 1}, 2, 0, "does not name refs/heads/main"),
            # a timeout or an interruption in the tip read: cannot evaluate, nothing sent
            ("repair/main-tip-read-timeout-cannot",
             repair_gets(tip=subprocess.TimeoutExpired("gh", READ_TIMEOUT)), repair, {"main": 1}, 2, 0,
             "main tip (repair): the read timed out; nothing was merged"),
            ("repair/main-tip-read-interrupted-cannot", repair_gets(tip=KeyboardInterrupt()), repair, {"main": 1},
             2, 0, interrupted_before),
            ("repair/base-is-main-tip-flip-lands", repair_gets(tip=FX_BASE), repair, {"main": 1}, 0, 1,
             "RESULT: LANDED:"),
            # the train condition
            ("repair/not-train-option-refused", repair_gets(pr=non_train), _argv(train="--not-train",
                                                                                 extra=[REPAIR_OPTION]),
             {"main": 1}, 1, 0, "lands only a merge-train pull request"),
            ("repair/non-train-pr-refused", repair_gets(pr=non_train), repair, {"main": 1}, 1, 0,
             "is not a labelled"),
            ("repair/train-label-missing-refused", repair_gets(pr=_pr(labels=[])), repair, {"main": 1}, 1, 0,
             "is not a labelled"),
            ("repair/train-pr-flip-lands", repair_gets(pr=_pr()), repair, {"main": 1}, 0, 1, "RESULT: LANDED:"),
            # every other gate of the normal path applies unchanged
            ("repair/behind-main-refused", repair_gets(compare=_compare(behind=1)), repair, {"main": 1}, 1, 0,
             "behind"),
            ("repair/expect-base-differs-refused", repair_gets(), _argv(expect="11" * 20, extra=[REPAIR_OPTION]),
             {"main": 1}, 1, 0, "not the expected base"),
            ("repair/attestation-pr-refused",
             repair_gets(compare=_compare(files=FX_FILES + [{"filename": ATTESTATION_PATH, "status": "modified"}])),
             repair, {"main": 1}, 1, 0, "step 6a"),
            ("repair/empty-body-refused", repair_gets(pr=_pr(body="")), repair, {"main": 1}, 1, 0, "empty body"),
            ("repair/squash-disabled-refused", repair_gets(settings=_settings(squash=False)), repair, {"main": 1},
             1, 0, "squash merging is disabled"),
            ("repair/merge-method-refused", repair_gets(), _argv(method="merge", extra=[REPAIR_OPTION]),
             {"main": 1}, 1, 0, "squash only"),
            ("repair/head-moved-during-gates-refused",
             dict(repair_gets(), **{"repos/{}/pulls/7".format(FX_REPO): [_pr(), _pr(head={"sha": "ee" * 20})]}),
             repair, {"main": 1}, 1, 0, "not the checked head"),
            ("repair/require-status-other-sha-cannot", repair_gets(), repair + ["--require-status", "local-quality"],
             {"main": 1, "merge_sha_line": "MERGE-SHA: " + "ee" * 20}, 2, 0, "did not print MERGE-SHA"),
            ("repair/head-tree-changed-during-gates-refused", dict(repair_gets(), **{head_commit: head_reads}),
             repair, {"main": 1}, 1, 0, "the head's tree changed while the gates ran"),
            ("repair/head-tree-unchanged-flip-lands", dict(repair_gets(), **{head_commit: same_reads}), repair,
             {"main": 1}, 0, 1, "RESULT: LANDED:"),
            ("repair/repeated-option-refused", repair_gets(), repair + [REPAIR_OPTION], {"main": 1}, 2, 0,
             "more than once"),
            # the post-merge main-health check still runs and reports
            ("repair/post-merge-main-red-reported", repair_gets(), repair, {"main": 1, "post": 1}, 1, 1,
             "RESULT: LANDED, MAIN IS RED"),
            ("repair/post-merge-main-unknown-reported", repair_gets(), repair, {"main": 1, "post": 2}, 2, 1,
             "cannot evaluate main's push run"),
            # the normal path is unchanged: a red main is refused, with no tree gate, tip read or MODE line
            ("repair/normal-path-red-main-refused", _gets(after=_merged_after()), FX_ARGS, {"main": 1}, 1, 0,
             "main is red"),
            ("repair/normal-path-red-main-not-train-refused", _gets(pr=non_train, after=_merged_after()),
             _argv(train="--not-train"), {"main": 1}, 1, 0, "main is red"),
            ("repair/normal-path-head-tree-changed-refused",
             dict(_gets(after=_merged_after()), **{head_commit: head_reads}), FX_ARGS, {"main": 0}, 1, 0,
             "the head's tree changed while the gates ran"),
            ("repair/normal-path-green-main-flip-lands", _gets(after=_merged_after()), FX_ARGS, {"main": 0}, 0, 1,
             "RESULT: LANDED:")):
        code, api, gates, out, err = _land(gets, argv=argv, **gate_kwargs)
        repairing = REPAIR_OPTION in argv
        parsed = not isinstance(parse_args(argv), tuple)
        tip_reads = [call for call in api.calls[:api.calls.index(api.puts()[0])] if call[1] == tip_read] \
            if api.puts() else [call for call in api.calls if call[1] == tip_read]
        check(name, code == code_expected and len(api.puts()) == sent
              and (sent == 0 or api.puts()[0][2] == _good_put_payload())
              and any(needle in line for line in out + err)
              and (REPAIR_MODE_LINE in out) == (repairing and parsed)
              and (REPAIR_RED_NOTE in out) == (repairing and ("--main-health",) in gates
                                               and gate_kwargs.get("main", 0) == 1)
              and (repairing or (tree_gate not in gates and tip_reads == []))
              and (code_expected == 0) == any(line.startswith("RESULT: LANDED:") for line in out),
              (code, api.calls, gates, out, err))


FX_CUT_TAG = "v1.1.1"
FX_TAG_OBJECT = "56" * 20
FX_CUT_FILES = [{"filename": path, "status": "modified"} for path in RELEASE_CUT_PATHS]
FX_CUT_ARGS = _argv(method="merge", extra=[RELEASE_CUT_OPTION, FX_CUT_TAG])


def _cut_ref(kind="tag", sha=FX_TAG_OBJECT, ref="refs/tags/" + FX_CUT_TAG):
    return {"ref": ref, "object": {"type": kind, "sha": sha}}


def _cut_tag_object(target=FX_BASE, kind="commit", tag=FX_CUT_TAG, sha=FX_TAG_OBJECT):
    return {"sha": sha, "tag": tag, "object": {"type": kind, "sha": target}}


def _cut_gets(ref=None, tag_object=None, **changes):
    """The release-cut fixture: merge commits allowed, the four step 6a files changed, the head on the
    tagged commit FX_BASE, the annotated tag peeling to it, and a two-parent landing commit."""
    changes.setdefault("settings", _settings(merge=True))
    changes.setdefault("compare", _compare(files=FX_CUT_FILES))
    changes.setdefault("head_commit", _commit(FX_HEAD, (FX_BASE,)))
    changes.setdefault("commit", _commit(parents=(FX_BASE, FX_HEAD)))
    changes.setdefault("after", _merged_after())
    gets = _gets(**changes)
    gets["repos/{}/git/ref/tags/{}".format(FX_REPO, FX_CUT_TAG)] = ref if ref is not None else _cut_ref()
    gets["repos/{}/git/tags/{}".format(FX_REPO, FX_TAG_OBJECT)] = (tag_object if tag_object is not None
                                                                   else _cut_tag_object())
    return gets


def _cut_put_payload():
    return json.dumps({"merge_method": "merge", "sha": FX_HEAD, "commit_title": FX_SQUASH_TITLE,
                       "commit_message": FX_SQUASH_MESSAGE}, sort_keys=True)


def _self_test_release_cut():
    """THE RELEASE-CUT MERGE-COMMIT MODE: the step 6a attestation pull request lands as one merge commit on
    the tagged commit; each binding (the method and setting, the four step 6a files with releases.toml
    among them, one commit ahead, the head's one parent, the head commit's message and its author and
    committer identity, the annotated tag peeling to the base, and the two parents after) refuses when it
    does not hold, beside its flip landing; a malformed head parent, head identity, tag object id or
    landing parent is cannot-evaluate; the mode refuses squash, rebase, the repair mode and --not-train
    before any read; and the normal path still refuses the attestation pull request and every merge
    method."""
    endpoint_put = "repos/{}/pulls/7/merge".format(FX_REPO)
    tag_ref = "repos/{}/git/ref/tags/{}".format(FX_REPO, FX_CUT_TAG)

    code, api, gates, out, err = _land(_cut_gets(), argv=FX_CUT_ARGS)
    check("cut/attestation-pr-lands-as-merge-commit",
          code == 0 and api.puts() == [("PUT", endpoint_put, _cut_put_payload())]
          and gates == [("--main-health",), (FX_HEAD, "--require-base", "main"),
                        ("--main-health", "--merge-commit", FX_LANDED)]
          and [call[1] for call in api.calls].count(tag_ref) == 2
          and RELEASE_CUT_MODE_LINE in out and out.index(RELEASE_CUT_MODE_LINE) == out.index(BOUNDARY) + 1
          and any(line.startswith("MERGED: #7 merged as a merge commit") and RELEASE_CUT_OPTION in line
                  for line in out)
          and any(line.startswith("RESULT: LANDED:") for line in out), (code, api.calls, gates, out, err))

    other_file = {"filename": "tools/merge_pr.py", "status": "modified"}
    for name, gets, argv, code_expected, sent, needle in (
            # the method and the setting
            ("cut/merge-commits-disabled-refused", _cut_gets(settings=_settings(merge=False)), FX_CUT_ARGS, 1, 0,
             "merge commits are disabled"),
            ("cut/merge-commits-enabled-flip-lands", _cut_gets(settings=_settings(merge=True)), FX_CUT_ARGS, 0, 1,
             "RESULT: LANDED:"),
            ("cut/squash-disabled-merge-enabled-lands", _cut_gets(settings=_settings(squash=False, merge=True)),
             FX_CUT_ARGS, 0, 1, "RESULT: LANDED:"),
            # the change: releases.toml, within the four step 6a files, each a plain modification
            ("cut/pr-other-change-refused", _cut_gets(compare=_compare(files=FX_FILES)), FX_CUT_ARGS, 1,
             0, "never does"),
            ("cut/pr-without-releases-toml-cut-paths-refused", _cut_gets(compare=_compare(files=FX_CUT_FILES[1:])),
             FX_CUT_ARGS, 1, 0, "not the RELEASING.md step 6a attestation"),
            ("cut/pr-extra-path-refused", _cut_gets(compare=_compare(files=FX_CUT_FILES + [other_file])),
             FX_CUT_ARGS, 1, 0, "never does"),
            ("cut/pr-renamed-entry-refused",
             _cut_gets(compare=_compare(files=[dict(FX_CUT_FILES[0], previous_filename="x.toml", status="renamed")]
                                        + FX_CUT_FILES[1:])), FX_CUT_ARGS, 1, 0, "never does"),
            # a previous_filename alone refuses, whatever the status reads (the renamed row above also has
            # status renamed, so only this row fails when the previous_filename test is dropped)
            ("cut/pr-modified-entry-with-previous-filename-refused",
             _cut_gets(compare=_compare(files=[dict(FX_CUT_FILES[0], previous_filename="x.toml")]
                                        + FX_CUT_FILES[1:])), FX_CUT_ARGS, 1, 0, "never does"),
            ("cut/pr-removed-entry-refused",
             _cut_gets(compare=_compare(files=FX_CUT_FILES[:1] + [dict(FX_CUT_FILES[1], status="removed")])),
             FX_CUT_ARGS, 1, 0, "never does"),
            ("cut/pr-releases-toml-only-flip-lands", _cut_gets(compare=_compare(files=FX_CUT_FILES[:1])),
             FX_CUT_ARGS, 0, 1, "RESULT: LANDED:"),
            # one commit ahead, on the tagged commit
            ("cut/two-commits-ahead-refused", _cut_gets(compare=dict(_compare(files=FX_CUT_FILES), ahead_by=2)),
             FX_CUT_ARGS, 1, 0, "2 commit(s) ahead"),
            ("cut/ahead-malformed-cannot", _cut_gets(compare=dict(_compare(files=FX_CUT_FILES), ahead_by="1")),
             FX_CUT_ARGS, 2, 0, "ahead_by"),
            ("cut/head-parent-not-tagged-refused", _cut_gets(head_commit=_commit(FX_HEAD, ("aa" * 20,))),
             FX_CUT_ARGS, 1, 0, "not the one tagged commit"),
            ("cut/head-two-parents-refused", _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE, "aa" * 20))),
             FX_CUT_ARGS, 1, 0, "not the one tagged commit"),
            ("cut/head-parent-tagged-flip-lands", _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,))), FX_CUT_ARGS,
             0, 1, "RESULT: LANDED:"),
            ("cut/head-parent-malformed-cannot", _cut_gets(head_commit=_commit(FX_HEAD, ("zz",))), FX_CUT_ARGS,
             2, 0, "parent with no full commit id"),
            # the head commit lands on main unchanged: its message and its author and committer identity
            ("cut/head-message-ai-trailer-refused",
             _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,), message="Attest release 1.1.1\n\n"
                                           "Co-Authored-By: Claude <noreply@anthropic.com>\n")), FX_CUT_ARGS, 1, 0,
             "the head commit message line 3"),
            ("cut/head-message-generated-with-refused",
             _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,), message="Attest release 1.1.1\n\n"
                                           "Generated with Claude Code\n")), FX_CUT_ARGS, 1, 0,
             "the head commit message line 3"),
            ("cut/head-message-clean-flip-lands",
             _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,), message="Attest release 1.1.1\n")), FX_CUT_ARGS,
             0, 1, "RESULT: LANDED:"),
            ("cut/head-message-missing-cannot", _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,), message=None)),
             FX_CUT_ARGS, 2, 0, "carries no commit message"),
            ("cut/head-author-ai-refused",
             _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,),
                                           author={"name": "Claude", "email": "noreply@anthropic.com"})),
             FX_CUT_ARGS, 1, 0, "its author is"),
            ("cut/head-author-other-name-refused",
             _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,),
                                           author={"name": "J. Posluns", "email": MAINTAINER_EMAIL})),
             FX_CUT_ARGS, 1, 0, "its author is"),
            ("cut/head-author-other-email-refused",
             _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,),
                                           author={"name": MAINTAINER_NAME, "email": "maintainer@example.invalid"})),
             FX_CUT_ARGS, 1, 0, "its author is"),
            ("cut/head-committer-other-refused",
             _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,),
                                           committer={"name": "GitHub", "email": "noreply@github.com"})),
             FX_CUT_ARGS, 1, 0, "its committer is"),
            ("cut/head-committer-ai-refused",
             _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,),
                                           committer={"name": "Claude", "email": "noreply@anthropic.com"})),
             FX_CUT_ARGS, 1, 0, "its committer is"),
            ("cut/head-author-missing-cannot", _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,), author=None)),
             FX_CUT_ARGS, 2, 0, "no author name and email"),
            ("cut/head-committer-malformed-cannot",
             _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,), committer={"name": 7, "email": MAINTAINER_EMAIL})),
             FX_CUT_ARGS, 2, 0, "no committer name and email"),
            ("cut/head-identity-maintainer-flip-lands",
             _cut_gets(head_commit=_commit(FX_HEAD, (FX_BASE,), author=FX_MAINTAINER, committer=FX_MAINTAINER)),
             FX_CUT_ARGS, 0, 1, "RESULT: LANDED:"),
            # the normal path does not land the head commit itself, so it does not read these
            ("cut/normal-path-head-identity-not-read",
             _gets(head_commit=_commit(FX_HEAD, ("aa" * 20,), author={"name": "Claude",
                                                                    "email": "noreply@anthropic.com"}),
                   after=_merged_after()), FX_ARGS, 0, 1, "RESULT: LANDED:"),
            # the annotated tag peels to the base
            ("cut/tag-lightweight-refused", _cut_gets(ref=_cut_ref(kind="commit", sha=FX_BASE)), FX_CUT_ARGS, 1, 0,
             "is lightweight"),
            ("cut/tag-peels-elsewhere-refused", _cut_gets(tag_object=_cut_tag_object(target="11" * 20)),
             FX_CUT_ARGS, 1, 0, "not the expected base"),
            ("cut/tag-targets-tag-refused", _cut_gets(tag_object=_cut_tag_object(kind="tag")), FX_CUT_ARGS, 1, 0,
             "does not point directly at a commit"),
            ("cut/tag-object-other-name-cannot", _cut_gets(tag_object=_cut_tag_object(tag="v1.1.2")), FX_CUT_ARGS,
             2, 0, "does not name tag object"),
            ("cut/tag-object-other-oid-cannot", _cut_gets(tag_object=_cut_tag_object(sha="57" * 20)), FX_CUT_ARGS,
             2, 0, "does not name tag object"),
            ("cut/tag-missing-cannot", dict(_cut_gets(), **{tag_ref: (1, "", "gh: Not Found (HTTP 404)")}),
             FX_CUT_ARGS, 2, 0, "release tag ref"),
            ("cut/tag-other-tag-argv-cannot", _cut_gets(), _argv(method="merge", extra=[RELEASE_CUT_OPTION, "v1.1.2"]),
             2, 0, "release tag ref"),
            ("cut/tag-moved-during-gates-refused",
             dict(_cut_gets(), **{tag_ref: [_cut_ref(), _cut_ref(sha="57" * 20)],
                                  "repos/{}/git/tags/{}".format(FX_REPO, "57" * 20):
                                      _cut_tag_object(sha="57" * 20)}), FX_CUT_ARGS, 1, 0,
             "release tag v1.1.1 moved while the gates ran"),
            ("cut/tag-peels-to-base-flip-lands", _cut_gets(tag_object=_cut_tag_object(target=FX_BASE)), FX_CUT_ARGS,
             0, 1, "RESULT: LANDED:"),
            # after the request: two parents, the base first and the head second
            ("cut/after-single-parent-refused", _cut_gets(commit=_commit(parents=(FX_BASE,))), FX_CUT_ARGS, 1, 1,
             "NOT A MERGE COMMIT"),
            ("cut/after-fast-forward-refused",
             _cut_gets(after=_pr(merged=True, state="closed", merge_commit_sha=FX_HEAD)), FX_CUT_ARGS, 1, 1,
             "NOT A MERGE COMMIT"),
            ("cut/after-first-parent-moved-refused", _cut_gets(commit=_commit(parents=("11" * 20, FX_HEAD))),
             FX_CUT_ARGS, 1, 1, "MOVED BASE"),
            ("cut/after-second-parent-other-refused", _cut_gets(commit=_commit(parents=(FX_BASE, "11" * 20))),
             FX_CUT_ARGS, 1, 1, "MERGED ANOTHER COMMIT"),
            # a malformed second parent is not judged as another commit: it is an unreadable landing
            ("cut/after-second-parent-malformed-cannot", _cut_gets(commit=_commit(parents=(FX_BASE, "zz"))),
             FX_CUT_ARGS, 2, 1, "carries no full parent or tree id"),
            ("cut/after-tree-differs-refused",
             _cut_gets(commit=_commit(parents=(FX_BASE, FX_HEAD), tree="13" * 20)), FX_CUT_ARGS, 1, 1,
             "TREE DIFFERS"),
            ("cut/after-message-differs-refused",
             _cut_gets(commit=_commit(parents=(FX_BASE, FX_HEAD), message="Merge pull request #7\n")), FX_CUT_ARGS,
             1, 1, "MESSAGE DIFFERS"),
            ("cut/after-two-parents-flip-lands", _cut_gets(commit=_commit(parents=(FX_BASE, FX_HEAD))), FX_CUT_ARGS,
             0, 1, "RESULT: LANDED:"),
            # every other gate of the normal path applies unchanged
            ("cut/main-red-refused", _cut_gets(), FX_CUT_ARGS, 1, 0, "main is red"),
            ("cut/expect-base-differs-refused", _cut_gets(),
             _argv(method="merge", expect="11" * 20, extra=[RELEASE_CUT_OPTION, FX_CUT_TAG]), 1, 0,
             "not the expected base"),
            ("cut/empty-body-refused", _cut_gets(pr=_pr(body="")), FX_CUT_ARGS, 1, 0, "empty body"),
            # the normal path is unchanged: the attestation pull request and a merge method are refused
            ("cut/normal-path-attestation-pr-refused", _cut_gets(settings=_settings(merge=True)), FX_ARGS, 1, 0,
             "step 6a"),
            ("cut/normal-path-merge-method-refused", _cut_gets(), _argv(method="merge"), 1, 0, "squash only")):
        gate_kwargs = {"main": 1} if name == "cut/main-red-refused" else {}
        # A fast-forward lands the head itself: the response names it as the landing commit.
        put = {"merged": True, "sha": FX_HEAD, "message": "ok"} if name == "cut/after-fast-forward-refused" else None
        code, api, _gates, out, err = _land(gets, put=put, argv=argv, **gate_kwargs)
        cutting = RELEASE_CUT_OPTION in argv and not isinstance(parse_args(argv), tuple)
        check(name, code == code_expected and len(api.puts()) == sent
              and (sent == 0 or api.puts()[0][2] == (_cut_put_payload() if cutting else _good_put_payload()))
              and any(needle in line for line in out + err)
              and (RELEASE_CUT_MODE_LINE in out) == cutting
              and (code_expected == 0) == any(line.startswith("RESULT: LANDED:") for line in out),
              (code, api.calls, out, err))

    # Every argument refusal of the mode comes before any read.
    for name, argv, code_expected in (
            ("cut/args-squash-refused", _argv(method="squash", extra=[RELEASE_CUT_OPTION, FX_CUT_TAG]), EXIT_REFUSED),
            ("cut/args-rebase-refused", _argv(method="rebase", extra=[RELEASE_CUT_OPTION, FX_CUT_TAG]), EXIT_REFUSED),
            ("cut/args-unknown-method-cannot", _argv(method="Merge", extra=[RELEASE_CUT_OPTION, FX_CUT_TAG]),
             EXIT_CANNOT),
            ("cut/args-tag-no-v-cannot", _argv(method="merge", extra=[RELEASE_CUT_OPTION, "1.1.1"]), EXIT_CANNOT),
            ("cut/args-tag-leading-zero-cannot", _argv(method="merge", extra=[RELEASE_CUT_OPTION, "v1.01.1"]),
             EXIT_CANNOT),
            ("cut/args-tag-suffix-cannot", _argv(method="merge", extra=[RELEASE_CUT_OPTION, "v1.1.1-rc1"]),
             EXIT_CANNOT),
            ("cut/args-tag-repeated-cannot", FX_CUT_ARGS + [RELEASE_CUT_OPTION, FX_CUT_TAG], EXIT_CANNOT),
            ("cut/args-with-repair-refused", FX_CUT_ARGS + [REPAIR_OPTION], EXIT_REFUSED),
            ("cut/args-not-train-refused",
             _argv(method="merge", train="--not-train", extra=[RELEASE_CUT_OPTION, FX_CUT_TAG]), EXIT_REFUSED)):
        code, api, gate_calls, _out, _err = _land(_cut_gets(), argv=argv)
        check(name, (code, api.calls, gate_calls) == (code_expected, [], []), (code, api.calls, gate_calls))
    check("cut/args-valid-flip-parses", not isinstance(parse_args(FX_CUT_ARGS), tuple), parse_args(FX_CUT_ARGS))

    # The policy table of the mode.
    for name, method, settings, verdict in (
            ("cut/policy-merge-allowed-permit", "merge", _settings(merge=True), "permit"),
            ("cut/policy-merge-disabled-refused", "merge", _settings(merge=False), "refuse"),
            ("cut/policy-squash-refused", "squash", _settings(merge=True), "refuse"),
            ("cut/policy-other-repo-cannot", "merge", _settings(merge=True, full_name="other/guardrails"), "cannot")):
        got = evaluate_policy(method, settings, FX_REPO, release_cut=True)
        check(name, got[0] == verdict, got)

    # The identity the mode requires of the head commit is the one CLAUDE.md names for every commit: this
    # row fails when MAINTAINER_NAME or MAINTAINER_EMAIL drifts from that line (a text row: it holds the
    # line, not every rewording of it).
    try:
        claude_lines = (ROOT / MAINTAINER_SOURCE_REL).read_text(encoding="utf-8").split("\n")
    except (OSError, ValueError) as exc:
        claude_lines = ["cannot read {}: {}".format(MAINTAINER_SOURCE_REL, exc)]
    wanted = "- Commits are authored `{} <{}>`, with NO AI author, committer, or co-author".format(
        MAINTAINER_NAME, MAINTAINER_EMAIL)
    check("cut/maintainer-identity-is-claude-md-line", wanted in claude_lines, (wanted, claude_lines[:1]))
    # The mode's docstring rests on RELEASING.md step 6a's own requirement, not on a dated ruling the tree
    # does not record (a text row).
    doc = __doc__ or ""
    mode_doc = doc[doc.find("THE RELEASE-CUT MERGE-COMMIT MODE ("):doc.find("THE AI ATTRIBUTION REFUSAL (")]
    check("cut/docstring-cites-step-6a-not-a-ruling",
          mode_doc.startswith("THE RELEASE-CUT MERGE-COMMIT MODE (--release-cut-tag vX.Y.Z with --method merge). "
                              "RELEASING.md step 6a\nrequires")
          and "ruling" not in mode_doc and "2026-10-24" not in mode_doc, mode_doc[:200])

    # The final assertion of the mode: a run whose method is altered to squash, or whose tag was never
    # checked, after parsing never sends.
    for name, method, checked_extra in (("cut/final-assertion-refuses-squash", "squash", {"tag": FX_TAG_OBJECT}),
                                        ("cut/final-assertion-refuses-unchecked-tag", "merge", {})):
        opts = parse_args(FX_CUT_ARGS)
        opts["--method"] = method
        run = _Run(_Recorded(_cut_gets()), _gate_fn([]), lambda: FX_ORIGIN, lambda line: None, lambda line: None)
        try:
            run.submit(FX_REPO, opts, dict({"base": FX_BASE, "tree": FX_TREE,
                                            "text": (FX_SQUASH_TITLE, FX_SQUASH_MESSAGE)}, **checked_extra))
            refused = False
        except Refused:
            refused = True
        check(name, refused and run.api.puts() == [], run.api.calls)


def _self_test():
    _self_test_policy()
    _self_test_binding()
    _self_test_landing()
    _self_test_properties()
    _self_test_attribution()
    _self_test_exit_paths()
    _self_test_live_argv()
    _self_test_repair()
    _self_test_release_cut()
    got = [_main_exit(argv) for argv in (["--self-test", "--bogus"], ["--execution-report", "relative/report"],
                                         [])]
    check("cli/unrecognized-arguments-exit-2", got == [2, 2, 2], got)
    if FAILURES:
        print("SELF-TEST FAIL: merge_pr {} of {} check(s) failed".format(len(FAILURES), len(EXECUTED)))
        for failure in FAILURES:
            print("  - " + failure)
        return 1
    print("SELF-TEST PASS: merge_pr {} checks on recorded API responses with no network (the policy table "
          "with its flips: squash-only permits, each wider setting warns and, every other check green, lands "
          "by squash, squash disabled "
          "and merge or rebase are refused under narrow and broad settings, missing, null, wrong-type and "
          "other-repository settings cannot evaluate; the origin binding; every argument refusal before any "
          "read; the landing's request order and exact pinned squash payload; every pre-request refusal "
          "sends no request; a fresh read before submission governs; a rejection is never retried or "
          "replaced by another method; an unreadable or unexpected outcome is unknown; the post-merge reads "
          "(single parent, the checked base commit as that parent, the head's tree) and main's health decide "
          "the result; each landing property (head, base, parent, tree, message, method) refused before the "
          "request and reported after it, each beside its flip; a moved parent and a different tree "
          "reported apart; main's tip, read after the post-merge wait, must contain the landing; a pull "
          "request title, body or squash message holding an AI attribution line (a Generated with line whose "
          "generator is an AI tool, past typographic and other quotes, dashes, emoji, a Markdown image, an "
          "HTML tag with attributes, underscore emphasis, an angle bracket, vendor and product words or a web "
          "address whose host names an AI, a vendor's product, an AI tool's own or a contrived file name, an "
          "excepted file followed by an AI name, a name followed by a vendor word or by one further name and a "
          "comma before a project word, a product after a joined Q or written as a tag after a vendor word, a "
          "dot directory path without its closing slash, a co-author trailer in each spelling the commit-identity hook "
          "reads naming "
          "an AI or with an address naming one, its value folded onto the next line included, the robot-emoji "
          "or :robot: Generated with line, behind list numbers, task boxes, links or a self-closing, spaced "
          "or hyphenated tag, after a break git does not end a line at, or in a fenced code block) refused "
          "before the gates by field and git line position without echoing it, each line counted once and at "
          "most five named then a count, also when added while the gates ran, prose that only mentions a "
          "form, a Generated with line naming a file, path, script, adapter or other part of the project (a "
          "vendor's product named so included, at the generator or later in the line, inside a path or before "
          "closing Markdown marks and a project word, a long such line landing in time linear in its length), "
          "a dot directory, a list "
          "of names before a project word, a snake_case name, Q joined by &, a hyphen, #, a slash or + after a "
          "vendor word, a human co-author (prose naming an "
          "AI on the next line included) and a bot address naming no AI landing, the predicate the "
          "pull-request check's "
          "own, an import failure of it cannot-evaluate with no traceback, and each predicate branch's mutant "
          "letting its form land; an "
          "interruption at each phase is exit 2, nothing merged before the request and an unknown outcome "
          "from it on; the step 6a attestation pull request refused; the live gh and git command lines pin "
          "the host and read every origin URL, and the gate child is bound to the validated host and "
          "repository whatever the ambient environment names; the red-main repair mode lands a green train "
          "on main's tip while main is red and is refused on a green main, a red train run, a base that is "
          "not main's tip and a pull request that is not a train, every other gate applying unchanged "
          "(--require-status and the refusal of a head tree that changed while the gates ran included), while "
          "the normal path still refuses a red main; the release-cut merge-commit mode lands the step 6a "
          "attestation pull request as one merge commit on the tagged commit and refuses a disabled merge "
          "setting, a change outside the four step 6a files or without releases.toml (a previous_filename "
          "alone included), a head not one commit on the tagged commit, a head commit whose message holds "
          "an AI attribution line or whose author or committer is not the maintainer identity CLAUDE.md "
          "names, a lightweight, moved or elsewhere-peeling tag, squash, rebase, the repair mode and "
          "--not-train, and a landing without the base and the head as its two parents, each beside its "
          "flip, a malformed head parent, head identity, tag object id or landing parent cannot-evaluate, "
          "while the normal path still refuses the attestation pull request and every merge "
          "method)".format(
              len(EXECUTED)))
    return 0


def _main_exit(argv):
    """main()'s exit code for the argument list argv, its output captured."""
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return main(list(argv))


def main(argv=None):
    if argv is None:
        # The process entry: the command line, ended through the execution-report finalizer when the
        # self-test armed it.
        _code = main(sys.argv[1:])
        _finalizer = sys.modules.get("_selftest_exit_report")
        (sys.exit if _finalizer is None else _finalizer.exit_with)(_code)
    argv = list(argv)
    # The execution gate appends `--execution-report ABS_PATH` to the self-test launch; accepted only in
    # that trailing two-token form, with an absolute path, alone or after --self-test.
    report_path = None
    if len(argv) >= 2 and argv[-2] == "--execution-report" and os.path.isabs(argv[-1]) \
            and argv[:-2] in ([], ["--self-test"]):
        report_path, argv = argv[-1], ["--self-test"]
    if argv == ["--self-test"]:
        if report_path is not None:
            # Finalized at interpreter exit by tools/_selftest_exit_report.py; nothing writes it in band.
            sys.path.append(str(Path(__file__).resolve().parent))
            import _selftest_exit_report
            _selftest_exit_report.arm(report_path, SUITE_ID, EXECUTED)
        return _self_test()
    if not argv or argv[0] == "--self-test" or "--execution-report" in argv:
        print("error: unrecognized arguments {}; fail closed".format(_shown(argv)), file=sys.stderr)
        return 2
    return land_cli(argv)


# The child-status guard: an inline copy of the canonical guard in opf/tools/_child_status.py, which
# tools/check_child_status_coverage.py pins this copy to by AST. This tool starts gh, git and
# tools/ci-status.sh and reads their exit statuses (subprocess), so under an ignored SIGCHLD a failing gate
# would read as a pass and a merge would follow; the guard runs at the entry line, before main() dispatches.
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
    sys.exit(_child_status_refusal_exit("merge_pr.py") or main())
